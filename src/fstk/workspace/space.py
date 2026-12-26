"""Projected free-space gate with cross-process reservations (invariant 6).

Ported from v38 ``check_space_budget.py`` + ``space_ledger.py``. A stage that will write
large outputs states a *defensible estimate* of its peak additional bytes (never a prior
episode's file size used as a default). The gate passes only if

    free − (live reservations by other stages on that volume) − planned ≥ reserve

A reservation can name the folder its step writes into (``grows_in``). It then counts only what is still to
come: the reserved bytes minus what that folder has grown since, because what is already written is already out
of the free space (Legion 2026-12-16: two Archive downloads kept their whole 457 GiB reserved while writing it, and
S04E05's 0.5 GiB EFM decode waited 2.6 hours as free space rose from 418 to 518 GiB).

Reservations live in one JSON ledger per device, guarded by an OS file lock that is
released automatically if the holder dies; reservations whose owning process is gone (on
this host) are pruned on every access, so a crash never strands space.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import socket
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from fstk.core.errors import SpaceError
from fstk.core.fsio import (
    LockBusyError,
    atomic_write_json,
    pid_alive,
    process_start_time,
    same_host,
    system_lock,
)
from fstk.workspace.volumes import hint_for_space

GIB = 1024 ** 3
LEDGER_NAME = "space-reservations.json"
SCHEMA = "fstk-space-ledger-v1"
LOCK_TIMEOUT_S = 30.0


def volume_key(path: str | os.PathLike) -> str:
    """Stable identifier of the volume holding an existing directory."""
    resolved = Path(path).expanduser().resolve(strict=True)
    if os.name == "nt":
        return (resolved.drive or resolved.anchor).casefold()
    return str(os.stat(resolved).st_dev)


def nearest_existing_dir(path: str | os.PathLike) -> Path:
    p = Path(path).expanduser().absolute()
    while not p.is_dir():
        if p.parent == p:
            raise SpaceError(f"no existing directory above {path}")
        p = p.parent
    return p


@dataclass(frozen=True)
class SpaceCheck:
    ok: bool
    target: Path
    free_bytes: int
    others_bytes: int
    planned_bytes: int
    reserve_bytes: int
    #: Set by a re-check: free bytes at the previous measurement, and when this one was taken (local HH:MM:SS).
    was_free_bytes: int | None = None
    measured_at: str = ""
    #: The folder the previous measurement was of, when known: a re-check after the target moved (a hand-off, a
    #: changed setting) measures another drive and must not read as "free space went from X to Y".
    was_target: str | None = None

    @property
    def projected_bytes(self) -> int:
        return self.free_bytes - self.others_bytes - self.planned_bytes

    def change_note(self) -> str:
        """What a re-check found compared with the last measurement ("" for a first measurement)."""
        if self.was_free_bytes is None:
            return ""
        delta = self.free_bytes - self.was_free_bytes
        when = f"measured again at {self.measured_at}: " if self.measured_at else "measured again: "
        if self.was_target and not _same_volume(self.was_target, self.target):
            return (f"{when}the target is now {self.target} (it was {self.was_target}, with "
                    f"{self.was_free_bytes / GIB:.1f} GiB free); {self.free_bytes / GIB:.1f} GiB is free here")
        if abs(delta) < 16 * 2**20:
            return f"{when}free space is unchanged ({self.free_bytes / GIB:.1f} GiB, same as last time)"
        return f"{when}free space went from {self.was_free_bytes / GIB:.1f} to {self.free_bytes / GIB:.1f} GiB"

    def describe(self) -> str:
        text = (f"SPACE {'PASS' if self.ok else 'FAIL'} | target={self.target} | "
                f"free={self.free_bytes / GIB:.1f} GiB | reserved by others={self.others_bytes / GIB:.1f} GiB | "
                f"planned={self.planned_bytes / GIB:.1f} GiB | projected={self.projected_bytes / GIB:.1f} GiB | "
                f"reserve={self.reserve_bytes / GIB:.1f} GiB")
        note = self.change_note()
        return f"{text} | {note}" if note else text


def asked_for(text: str) -> tuple[Path, float] | None:
    """(folder, GiB) of the write a ``describe`` text says had no room; None when it does not say."""
    m = re.search(r"SPACE FAIL \| target=(.+?) \| free=.*?\| planned=([\d.]+) GiB", text or "")
    return (Path(m.group(1)), float(m.group(2))) if m and float(m.group(2)) > 0 else None


def in_words(text: str) -> str:
    """The same message for a person: "it needs 37 GiB on Z:, where 371 GiB is free and 351 GiB is kept for other work".
    "" when ``text`` is not one."""
    want = asked_for(text)
    if want is None:
        return ""
    figures = {k: float(v) for k, v in re.findall(r"\| (free|reserved by others|reserve)=(-?[\d.]+) GiB", text)}
    kept, always = figures.get("reserved by others", 0.0), figures.get("reserve", 0.0)
    letter = re.match(r"[A-Za-z]:", str(want[0]))
    return (f"it needs {want[1]:,.0f} GiB on {letter[0] if letter else want[0]}, where {figures.get('free', 0.0):,.0f} GiB is free"
            + (f", {kept:,.0f} GiB of it kept for other work" if kept >= 1 else "")
            + (f" ({always:,.0f} GiB always stays free)" if always >= 1 else ""))


def _same_volume(a: str | os.PathLike, b: str | os.PathLike) -> bool:
    """Whether two folders are on one volume. A folder that is not there (the previous machine's drive after a
    hand-off) is compared by its drive letter / mount point as written."""
    try:
        return volume_key(a) == volume_key(b)
    except (OSError, ValueError):
        pa, pb = Path(a), Path(b)
        return (pa.drive or pa.anchor).casefold() == (pb.drive or pb.anchor).casefold() and (
            os.name == "nt" or pa.parts[:2] == pb.parts[:2])


def _planned_bytes(planned_gib: float) -> int:
    if not isinstance(planned_gib, (int, float)) or not math.isfinite(planned_gib) or planned_gib <= 0:
        raise SpaceError("planned space must be a finite, positive, measured estimate in GiB")
    return math.ceil(planned_gib * GIB)


class SpaceLedger:
    def __init__(self, path: str | os.PathLike, *, reserve_gib: float,
                 disk_usage=shutil.disk_usage):
        if not (reserve_gib > 0):
            raise SpaceError("min_free_gb reserve must be positive; it is never lowered automatically")
        self.path = Path(path)
        self.reserve_bytes = math.ceil(reserve_gib * GIB)
        self._disk_usage = disk_usage

    @classmethod
    def for_profile(cls, profile) -> SpaceLedger:
        """The ledger lives beside the machine profile (machine-local, never on a share).

        An older ledger under ``data_root`` is moved there once, reservations intact.
        """
        path = (profile.path.parent if profile.path else profile.data_root) / LEDGER_NAME
        old = profile.data_root / LEDGER_NAME
        if profile.path and old.is_file() and not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            os.replace(old, path)
        return cls(path, reserve_gib=profile.limits.min_free_gb)

    # ------------------------------------------------------------------ locking / IO
    @contextmanager
    def _locked(self) -> Iterator[None]:
        try:
            with system_lock(self.path.with_name(self.path.name + ".lock"), timeout=LOCK_TIMEOUT_S) as held:
                if not held:
                    raise SpaceError(f"the drive of {self.path} offers no file locks; keep the data folder on another one")
                yield
        except LockBusyError as exc:
            raise SpaceError(f"space ledger is locked by another process: {exc}") from None

    def _read(self) -> list[dict]:
        if not self.path.exists():
            return []
        if self.path.is_symlink():
            raise SpaceError(f"space ledger may not be a symlink: {self.path}")
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SpaceError(f"space ledger is unreadable: {self.path}: {exc}") from None
        if data.get("schema") != SCHEMA or not isinstance(data.get("reservations"), list):
            raise SpaceError(f"space ledger has an unexpected format: {self.path}")
        host = socket.gethostname()
        return [r for r in data["reservations"] if isinstance(r, dict)
                and not (same_host(r.get("host"), host) and not pid_alive(int(r.get("pid") or 0), r.get("ptime")))]

    def _write(self, rows: list[dict]) -> None:
        atomic_write_json(self.path, {"schema": SCHEMA, "reservations": rows})

    # ------------------------------------------------------------------ API
    def reservations(self) -> list[dict]:
        with self._locked():
            return self._read()

    def check(self, target_dir: str | os.PathLike, planned_gib: float, *,
              exclude_id: str | None = None) -> SpaceCheck:
        """Read-only check against free space minus other live reservations."""
        planned = _planned_bytes(planned_gib)
        target = nearest_existing_dir(target_dir)
        volume = volume_key(target)
        with self._locked():
            rows = self._read()
        others = sum(still_to_come(r) for r in rows if r.get("volume") == volume and r.get("id") != exclude_id)
        free = self._disk_usage(target).free
        return SpaceCheck(free - others - planned >= self.reserve_bytes, target, free, others, planned,
                          self.reserve_bytes)

    def try_reserve(self, target_dir: str | os.PathLike, planned_gib: float, *, label: str,
                    owner_pid: int | None = None, grows_in: str | os.PathLike | None = None
                    ) -> tuple[str | None, SpaceCheck]:
        planned = _planned_bytes(planned_gib)
        target = nearest_existing_dir(target_dir)
        volume = volume_key(target)
        with self._locked():
            rows = self._read()
            others = sum(still_to_come(r) for r in rows if r.get("volume") == volume)
            free = self._disk_usage(target).free
            check = SpaceCheck(free - others - planned >= self.reserve_bytes, target, free, others,
                               planned, self.reserve_bytes)
            if not check.ok:
                self._write(rows)
                return None, check
            rid = uuid.uuid4().hex
            row = {"id": rid, "volume": volume, "bytes": planned, "pid": owner_pid or os.getpid(),
                   "host": socket.gethostname(), "label": label, "created_epoch": time.time(),
                   "ptime": process_start_time(owner_pid)}
            if grows_in is not None:
                start = folder_bytes(grows_in)
                if start is not None:
                    row.update(grows_in=str(grows_in), grows_from=start)
            rows.append(row)
            self._write(rows)
        return rid, check

    def release(self, reservation_id: str) -> None:
        with self._locked():
            rows = [r for r in self._read() if r.get("id") != reservation_id]
            self._write(rows)

    @contextmanager
    def reserve(self, target_dir: str | os.PathLike, planned_gib: float, *, label: str,
                grows_in: str | os.PathLike | None = None) -> Iterator[SpaceCheck]:
        """Hold a reservation for the duration of a write-heavy step, or raise SpaceError. ``grows_in``: the
        folder the step writes into; the reservation then shrinks by what that folder has grown (module notes)."""
        rid, check = self.try_reserve(target_dir, planned_gib, label=label, grows_in=grows_in)
        if rid is None:
            raise SpaceError(check.describe() + " — make space or move the work root; the reserve is "
                             "never lowered and nothing is deleted without the operator's authorization. "
                             + hint_for_space(check.reserve_bytes / GIB, target_dir))
        try:
            yield check
        finally:
            self.release(rid)


def folder_bytes(folder: str | os.PathLike) -> int | None:
    """The bytes of the files in ``folder`` and below (symlinks not followed); None when it cannot be read."""
    total = 0
    try:
        for root, _dirs, files in os.walk(folder, onerror=_raise):
            for name in files:
                try:
                    st = os.lstat(os.path.join(root, name))
                except FileNotFoundError:
                    continue                                    # gone between listing and reading (a temp file)
                total += st.st_size
    except OSError:
        return None
    return total


def _raise(exc: OSError) -> None:
    raise exc


def still_to_come(row: dict) -> int:
    """What a reservation still holds back: its bytes, less what its folder has grown since it was made. The whole
    reservation counts when the folder cannot be read (the safe side), and never less than nothing."""
    reserved = int(row.get("bytes") or 0)
    if not row.get("grows_in"):
        return reserved
    now = folder_bytes(row["grows_in"])
    if now is None:
        return reserved
    return max(0, reserved - max(0, now - int(row.get("grows_from") or 0)))


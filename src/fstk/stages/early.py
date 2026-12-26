"""Work on a capture as soon as it is downloaded, while the others still are (owner, 2026-12-24; ADR 0032).

Two things depend on one capture alone:

* its digital sound (Orc's EFM decode, which ``efm-decode`` runs for every capture);
* its frame map (Orc's field mapping, nearly all of ``stack-reference``: S03E17 on the Mac, 895 of 899 s).

The final alignment, the choice and repair of the sound and the combine compare the captures with each other and wait
for all of them. What is made here is what those steps would make, by the same code and with the same checks: a
decode is saved like one of an interrupted ``efm-decode``, a frame map in the map store of ``stack-reference``. The
steps then find them done. Nothing here can fail the download: whatever goes wrong is logged, and the step does it.

It runs beside another episode's heavy step (``engine.PREPARING``, ADR 0033), one episode at a time, and lines nothing up
from a drive another episode is being combined from.
"""
from __future__ import annotations

import contextlib
import logging
import secrets
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from fstk.core.errors import FstkError
from fstk.core.timeutil import utc_stamp
from fstk.workspace.local_source import capture_labels
from fstk.workspace.verified import verified_before

LOG = logging.getLogger("fstk.early")
GIB = 1024 ** 3
#: less than this left to fetch: the download is over before a piece of work is, and the steps do it anyway
WORTHWHILE_BYTES = 5 * GIB
SLOT_POLL_S = 2.0
#: behind every run of the queue, whose places are its priorities (engine default 1,000,000)
LAST_IN_LINE = 2_000_000


@dataclass
class Capture:
    label: str
    files: dict[str, dict]                       # tbc/json/efm → {name, bytes, md5}, as the inventory records them
    waiting: set[str] = field(default_factory=set)


def captures_of(files: list[dict], dest: Path) -> list[Capture]:
    """The captures among the files to download, labeled as the inventory will label them (every TBC in the folder
    counts for that, also one that is there already)."""
    by_name = {f["name"]: f for f in files}
    names = {n for n in by_name if n.casefold().endswith(".tbc")}
    with contextlib.suppress(OSError):
        names |= {p.name for p in dest.glob("*.tbc")}
    labels = capture_labels([Path(n).stem for n in sorted(names)])
    out = []
    for name in sorted(names & set(by_name)):
        want = {"tbc": name, "json": f"{name}.json", "efm": f"{Path(name).stem}.efm"}
        have = {k: {"name": n, "bytes": by_name[n]["size"], "md5": by_name[n]["md5"]}
                for k, n in want.items() if n in by_name}
        if "json" in have:
            out.append(Capture(labels[Path(name).stem], have, {f["name"] for f in have.values()}))
    return out


class _Stop:
    """Set by the run being stopped, or by a download that failed."""

    def __init__(self, cancel):
        self.cancel, self.own = cancel, threading.Event()
        self.pause = getattr(cancel, "pause", None)           # paused with the run it belongs to

    def is_set(self) -> bool:
        return self.own.is_set() or (self.cancel is not None and self.cancel.is_set())


class EarlyWork:
    """``verified(name)`` as each file is there and checked; ``finish()`` when the download is done: a piece of work
    under way is completed (the steps need it), no other is begun."""

    def __init__(self, ctx, files: list[dict], dest: Path, *, show: Callable[[str, float, str], None],
                 to_come: Callable[[], int]):
        self.ctx, self.dest, self.show, self.to_come = ctx, Path(dest), show, to_come
        self.job = ""                              # the heavy gate asks its owners for it
        self.done: list[str] = []
        self.doing = ""
        self._stop = _Stop(ctx.cancel)
        self._closing = threading.Event()
        self._changed = threading.Condition()
        self._ready: deque[Capture] = deque()
        self._captures: list[Capture] = []
        self._thread: threading.Thread | None = None
        if to_come() < WORTHWHILE_BYTES:
            return
        try:
            self._captures = captures_of(files, self.dest)
        except (FstkError, OSError, ValueError) as exc:
            LOG.info("early work is off for %s: %s", ctx.episode, exc)
        if len(self._captures) > 1:                # a single capture is complete only when the download is
            self._thread = threading.Thread(target=self._work, name=f"early-{ctx.episode}", daemon=True)
            self._thread.start()

    # ------------------------------------------------------------------ told by the download
    def verified(self, name: str) -> None:
        with self._changed:
            for cap in self._captures:
                if name in cap.waiting:
                    cap.waiting.discard(name)
                    if not cap.waiting:
                        self._ready.append(cap)
                        self._changed.notify_all()

    def finish(self, waiting: Callable[[str], None] = lambda text: None) -> list[str]:
        self._closing.set()
        with self._changed:
            self._changed.notify_all()
        t = self._thread
        while t is not None and t.is_alive():
            t.join(1.0)
            if t.is_alive():
                self.ctx.check_cancel()
                waiting(self.doing)
        return self.done

    def abort(self) -> None:
        """The download failed or was stopped: stop the tool at once, keep what was finished."""
        self._stop.own.set()
        self._closing.set()
        with self._changed:
            self._changed.notify_all()
        if self._thread is not None:
            self._thread.join(30)

    # ------------------------------------------------------------------ the worker
    def _over(self) -> bool:
        return self._closing.is_set() or self._stop.is_set()

    def _work(self) -> None:
        from fstk.workflow.engine import COMBINING, PREPARING, capture_drive

        ep = self.ctx.episode
        try:
            while True:
                with self._changed:
                    while not self._ready and not self._over():
                        self._changed.wait(1.0)
                    if self._over():
                        return
                    cap = self._ready.popleft()
                for what, run in (("decoding the sound of", self._sound), ("lining up", self._frame_map)):
                    # lining up reads this drive hard, as does combining another episode from it (ADR 0033)
                    drive = capture_drive(self.ctx.profile, ep, self.ctx.manifest.doc["sources"])
                    while (run == self._frame_map and COMBINING.on(drive)) or \
                            not PREPARING.try_acquire(self, LAST_IN_LINE, f"{ep} {what} {cap.label}"):
                        if self._closing.wait(SLOT_POLL_S) or self._over():
                            return
                    try:
                        if self._over():
                            return
                        self._one(cap, what, run)
                    finally:
                        PREPARING.release(self)
        except Exception:
            LOG.exception("early work of %s stopped", self.ctx.episode)
        finally:
            PREPARING.forget(self)

    def _one(self, cap: Capture, what: str, run) -> None:
        title = f"{what[:1].upper()}{what[1:]} capture {cap.label}"
        self.doing = f"{what} capture {cap.label}"
        try:
            self.show(title, 0.0, "preparing")
            did = run(cap, lambda f: self.show(title, min(1.0, max(0.0, f or 0.0)), "preparing"))
            if did:
                self.done.append(did)
                LOG.info("early work done episode=%s capture=%s: %s", self.ctx.episode, cap.label, did)
        except Exception as exc:
            if not self._stop.is_set():
                LOG.warning("early work left to its step episode=%s capture=%s (%s): %s", self.ctx.episode, cap.label,
                            what, exc, exc_info=not isinstance(exc, FstkError | OSError))
        finally:
            self.doing = ""
            self.show(title, 1.0, "verified")            # its row goes

    def _checked(self, cap: Capture) -> bool:
        """Every file of the capture is recorded as checked against the Archive, so nobody reads 75 GB again."""
        return all(verified_before(self.dest / f["name"], f["md5"]) for f in cap.files.values())

    # ------------------------------------------------------------------ the two pieces of work
    def _sound(self, cap: Capture, progress) -> str:
        from .efm import EfmDecode

        if "efm" not in cap.files or not self._checked(cap):
            return ""
        return EfmDecode().decode_early(self.ctx, self.dest, cap.label, cap.files, cancel=self._stop,
                                        run=f"{utc_stamp()[:15].lower()}-{secrets.token_hex(3)}",
                                        still_to_come=self.to_come(), progress=progress)

    def _frame_map(self, cap: Capture, progress) -> str:
        from . import framemaps

        m = self.ctx.manifest
        if not self._checked(cap):
            return ""
        with contextlib.suppress(FstkError):
            if m.artifact("stack_project") and cap.label in m.capture_labels and \
                    self.ctx.artifact_path("stack_project", m).is_file():
                return ""                                # lined up before, and measured then
        tbc = self.dest / cap.files["tbc"]["name"]
        system = framemaps.system_of(tbc)
        if framemaps.load(self.ctx, tbc, system) is not None:
            return ""
        framemaps.measure(self.ctx, cap.label, tbc, system, cancel=self._stop,
                          on_progress=lambda p: progress(p.fraction))
        return f"{cap.label} lined up"

"""Which drives this machine has, how much room each one has, and where fstk's folders should live.

Why this exists (v38 run record, execution log §6): the owner's laptop has a 238 GB system SSD with ~30 GiB free
and a 2.2 TB data drive. A work folder left on the system drive could never satisfy the free-space reserve, and the
run stopped at the first space check. The advice here is given *before* work starts, and again whenever the space
gate blocks a step.

Typical needs are measured, not guessed (``workflow/plans.py``, v38 logs):

* an episode's captures (5 TBC captures + audio) are 410–456 GB;
* the stacked master is ~500 KB per frame, ~42 GiB for a 83,000-frame episode, and the working folder also holds
  the decoded EFM audio, the finished encodes and scratch files.

Network drives and removable drives are never *suggested* for heavy work (the owner keeps the SMB USB drive as a
read-only input), but they are listed so the operator sees them.
"""
from __future__ import annotations

import os
import platform
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

GIB = 1024 ** 3
DOWNLOADS_NEED_GIB = 460.0        # one episode's captures (largest measured: 456 GB, S01E03)
WORK_NEED_GIB = 80.0              # stack master + EFM audio + encodes + scratch for one episode
DATA_NEED_GIB = 5.0               # manifests, plans, reports, logs
NETWORK_FSTYPES = frozenset({"nfs", "nfs4", "cifs", "smb3", "smbfs", "sshfs", "fuse.sshfs", "fuse.rclone", "afpfs",
                             "webdav", "davfs", "fuse.davfs2", "9p", "drvfs"})
#: how long all the network drives together may take to say how much room they have: a share that stopped answering
#: never returns, and the app asks on the window's thread
NETWORK_WAIT_S = 2.0


@dataclass(frozen=True)
class Volume:
    mount: str                    # "C:\\" or "/home"
    total: int
    free: int
    kind: str = "local"           # local | removable | network | other
    readonly: bool = False
    fstype: str = ""
    measured: bool = True         # False: mounted, but it did not answer in time (sizes are 0)

    @property
    def free_gib(self) -> float:
        return self.free / GIB

    @property
    def total_gib(self) -> float:
        return self.total / GIB

    @property
    def suggestible(self) -> bool:
        return self.kind == "local" and not self.readonly

    def label(self) -> str:
        kind = "" if self.kind == "local" else f", {self.kind}"
        if not self.measured:
            return f"{self.mount} (not answering{kind})"
        return f"{self.mount} ({self.free_gib:,.0f} GiB free of {self.total_gib:,.0f}{kind})"


def _windows_kind(mount: str) -> str:
    try:
        import ctypes

        t = ctypes.windll.kernel32.GetDriveTypeW(mount)           # type: ignore[attr-defined]
    except Exception:
        return "local"
    return {2: "removable", 4: "network", 3: "local", 5: "other", 6: "other"}.get(t, "local")


def _partitions(psutil) -> list:
    """The mounted drives, network ones included. ``all=False`` means physical devices only, which on Linux and
    macOS leaves out every network mount (Minty 2026-12-21: the captures drive /mnt/DriveE, with 1,356 GiB free, was
    missing from the list, so the drive check judged it by the system drive's 130 GiB)."""
    parts = list(psutil.disk_partitions(all=False))
    if platform.system() != "Windows":
        have = {p.mountpoint for p in parts}
        parts += [p for p in psutil.disk_partitions(all=True)
                  if p.mountpoint not in have and (p.fstype or "").lower() in NETWORK_FSTYPES]
    return parts


def _measure_network(mounts: list[str], usage, wait_s: float) -> dict[str, tuple[int, int] | None]:
    """mount → (total, free), or None when it failed. A mount that has not answered after ``wait_s`` is left out
    of the result; its thread is a daemon, so it never holds up the app."""
    got: dict[str, tuple[int, int] | None] = {}

    def ask(mount: str) -> None:
        try:
            use = usage(mount)
            got[mount] = (use.total, use.free)
        except OSError:
            got[mount] = None

    threads = [threading.Thread(target=ask, args=(m,), name="drive-size", daemon=True) for m in mounts]
    for t in threads:
        t.start()
    until = time.monotonic() + wait_s
    for t in threads:
        t.join(max(0.0, until - time.monotonic()))
    return dict(got)


def list_volumes() -> list[Volume]:
    """Every mounted volume, network ones included. Pseudo file systems (proc, tmpfs, loop) are left out."""
    try:
        import psutil
    except ImportError:  # pragma: no cover
        return []
    out: list[Volume] = []
    seen: set[str] = set()
    network: list[tuple[str, bool, str]] = []
    for part in _partitions(psutil):
        if part.mountpoint in seen:
            continue
        seen.add(part.mountpoint)
        opts = (part.opts or "").split(",")
        fstype = (part.fstype or "").lower()
        if platform.system() == "Windows":
            kind = _windows_kind(part.mountpoint)
            if "cdrom" in opts:
                kind = "other"
        elif fstype in NETWORK_FSTYPES:
            network.append((part.mountpoint, "ro" in opts, fstype))
            continue
        elif fstype in ("squashfs", "overlay", "tmpfs", "devtmpfs", "ramfs", "iso9660", "udf"):
            continue
        else:
            kind = "local"
        try:
            use = psutil.disk_usage(part.mountpoint)
        except OSError:
            continue
        if use.total <= 0:
            continue
        out.append(Volume(part.mountpoint, use.total, use.free, kind, "ro" in opts, fstype))
    sizes = _measure_network([m for m, _ro, _fs in network], psutil.disk_usage, NETWORK_WAIT_S)
    for mount, ro, fstype in network:
        size = sizes.get(mount)
        if size and size[0] > 0:
            out.append(Volume(mount, size[0], size[1], "network", ro, fstype))
        else:                                    # still listed: its folders are not on the drive below it
            out.append(Volume(mount, 0, 0, "network", ro, fstype, measured=False))
    return out


_DESKTOP_MOUNT = re.compile(r"^(/run/user/\d+/gvfs|/(home/[^/]+|root)/\.gvfs)(/|$)")


def desktop_mount(path: str | os.PathLike | None) -> bool:
    """Is this a share opened in the Linux file manager (GVfs)? Those live only as long as the desktop session's
    connection (Minty 2026-12-21: the shared folder dropped out within half an hour) and are not real mounts."""
    return bool(path) and _DESKTOP_MOUNT.match(str(path)) is not None


def desktop_mount_advice(profile) -> list[Advice]:
    """A warning for each of the profile's folders that is a file-manager share instead of a real mount."""
    sources = getattr(profile, "sources", None) or {}
    folders = (("Data folder", profile.data_root), ("Working folder", profile.media_root),
               ("Downloads folder", sources.get("downloads_root")), ("DVD folder", sources.get("dvd_root")),
               ("Shared workspace", getattr(profile, "shared_root", None)))
    return [Advice("warn", what, str(path),
                   f"{what} is a share opened in the file manager ({path}). Those connections drop on their own and "
                   "the app then loses the folder. Mount the share instead (for example under /mnt, in /etc/fstab) "
                   "and choose that folder in Settings → Folders.")
            for what, path in folders if desktop_mount(path)]


def _norm(path: str) -> tuple[str, bool]:
    """(comparable text, windows-style): drive-letter paths compare case-insensitively with ``\\`` separators."""
    text = str(path)
    if len(text) >= 2 and text[1] == ":":
        text = text.replace("/", "\\").rstrip("\\").lower()
        return text, True
    return text.rstrip("/") or "/", False


def volume_of(path: str | os.PathLike, volumes: list[Volume]) -> Volume | None:
    """The volume holding ``path`` (the longest matching mount point), even if the folder is not created yet."""
    text, windows = _norm(str(path) if windows_like(path) else str(Path(path).absolute()))
    best: Volume | None = None
    for v in volumes:
        mount, v_windows = _norm(v.mount)
        if v_windows != windows:
            continue
        sep = "\\" if windows else "/"
        inside = text == mount or text.startswith(mount.rstrip(sep) + sep) or mount in ("/", "")
        if inside and (best is None or len(v.mount) > len(best.mount)):
            best = v
    return best


def windows_like(path: str | os.PathLike) -> bool:
    text = str(path)
    return len(text) >= 2 and text[1] == ":"


@dataclass(frozen=True)
class Advice:
    level: str                    # "ok" | "info" | "warn" | "block"
    what: str                     # which folder: "Working folder", "Downloads", "Data"
    path: str
    text: str
    suggestion: str = ""          # a folder that would work better, or ""


def suggest_folder(volumes: list[Volume], need_gib: float, reserve_gib: float, *, leaf: str = "FromStunToKill",
                   avoid: str | None = None) -> Volume | None:
    """The local volume with the most room that can hold ``need_gib`` and still keep ``reserve_gib`` free."""
    ok = [v for v in volumes if v.suggestible and v.free_gib >= need_gib + reserve_gib
          and (avoid is None or v.mount != avoid)]
    return max(ok, key=lambda v: v.free) if ok else None


def _suggest_path(vol: Volume, leaf: str) -> str:
    return str(Path(vol.mount) / "FromStunToKill" / leaf)


def advise(profile, volumes: list[Volume] | None = None) -> list[Advice]:
    """Check where the profile keeps its folders against the room those drives have."""
    volumes = list_volumes() if volumes is None else volumes
    reserve = float(profile.limits.min_free_gb)
    checks: list[tuple[str, Path | None, float, str]] = [
        ("Data folder", profile.data_root, DATA_NEED_GIB, "data"),
        ("Working folder", profile.media_root, WORK_NEED_GIB, "work"),
    ]
    dl = (profile.sources or {}).get("downloads_root") if hasattr(profile, "sources") else None
    if dl:
        checks.append(("Downloads folder", Path(dl), DOWNLOADS_NEED_GIB, "downloads"))
    out: list[Advice] = []
    for what, path, need, leaf in checks:
        if path is None or desktop_mount(path):           # (a file-manager share: ``desktop_mount_advice``)
            continue
        vol = volume_of(path, volumes)
        if vol is None or not vol.measured:
            out.append(Advice("info", what, str(path), f"{what}: could not measure the drive holding {path}."))
            continue
        better = suggest_folder(volumes, need, reserve, leaf=leaf, avoid=vol.mount)
        sug = _suggest_path(better, leaf) if better else ""
        if vol.free_gib < reserve:
            text = (f"{what} is on {vol.mount}, which has {vol.free_gib:,.0f} GiB free: less than the "
                    f"{reserve:,.0f} GiB reserve, so every step that writes there would be blocked.")
            out.append(Advice("block", what, str(path), text + (f" {better.label()} could hold it." if better else ""), sug))
        elif vol.free_gib < need + reserve:
            text = (f"{what} is on {vol.mount} with {vol.free_gib:,.0f} GiB free; one episode needs about "
                    f"{need:,.0f} GiB plus the {reserve:,.0f} GiB reserve.")
            out.append(Advice("warn", what, str(path), text + (f" {better.label()} has more room." if better else ""), sug))
        elif vol.kind in ("network", "removable"):
            out.append(Advice("info", what, str(path),
                              f"{what} is on {vol.mount}, a {vol.kind} drive: heavy writes there are slow and can "
                              "stall; a local drive is better.", sug))
        else:
            out.append(Advice("ok", what, str(path), f"{what}: {vol.free_gib:,.0f} GiB free on {vol.mount}."))
    return out


def hint_for_space(reserve_gib: float, target: str | os.PathLike, volumes: list[Volume] | None = None) -> str:
    """One sentence to add to a 'blocked by disk space' message: where there is room, and how to move there.
    Never raises: it only decorates a message that is already an error."""
    try:
        text = _hint_for_space(reserve_gib, target, volumes)
    except Exception:
        text = ""
    if sys.platform == "darwin":
        text += (f" On a Mac only space the system can hand over right now counts: files still in the Trash, "
                 f"purgeable space and local Time Machine snapshots do not. In Terminal, `df -h \"{target}\"` shows "
                 f"the number fstk measured.")
    return text.strip()


def _hint_for_space(reserve, target, volumes) -> str:
    volumes = list_volumes() if volumes is None else volumes
    here = volume_of(target, volumes)
    better = suggest_folder(volumes, WORK_NEED_GIB, reserve, avoid=here.mount if here else None)
    if better is None:
        return "No other local drive has room for one episode plus the reserve; free some space or add a bigger drive."
    return (f"{better.label()} has room: set the working folder there in Settings → Folders "
            f"(for example {_suggest_path(better, 'work')}).")


def worst(advice: list[Advice]) -> str:
    order = {"ok": 0, "info": 1, "warn": 2, "block": 3}
    return max((a.level for a in advice), key=lambda x: order[x], default="ok")

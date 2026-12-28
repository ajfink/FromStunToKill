"""Whether a folder is on an SSD or a hard disk, as the system itself says (ADR 0044, CP329).

A hard disk that several episodes are written to at once slows them all; an SSD does not. Only a drive that says it is an
SSD counts as one. Network drives, some USB cases and anything else that does not say give "", and nothing here raises.
"""
from __future__ import annotations

import contextlib
import os
import platform
import re
from pathlib import Path

SSD, HDD, UNKNOWN = "ssd", "hdd", ""


def kind(path: str | Path) -> str:
    """``ssd``, ``hdd`` or "" (it does not say) for the drive ``path`` (or the nearest folder that is there) is on."""
    look = {"Windows": _windows, "Darwin": _macos, "Linux": _linux}.get(platform.system())
    try:
        folder = Path(path)
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return look(folder) if look else UNKNOWN
    except Exception:                                   # whatever a drive or a system answers: it does not say
        return UNKNOWN


# ---------------------------------------------------------------------------------------------------------- Linux
def _linux(folder: Path, sys_root: Path = Path("/sys"), mounts: str = "/proc/self/mountinfo") -> str:
    dev = os.stat(folder).st_dev
    block = sys_root / "dev" / "block" / f"{os.major(dev)}:{os.minor(dev)}"
    if not block.exists():                              # btrfs and others have a number of their own: ask the mount table
        source = _mount_source(folder.resolve(), Path(mounts).read_text(encoding="utf-8", errors="replace"))
        if not source.startswith("/dev/"):
            return UNKNOWN                              # a network drive
        rdev = os.stat(source).st_rdev
        block = sys_root / "dev" / "block" / f"{os.major(rdev)}:{os.minor(rdev)}"
    return _linux_block(block.resolve())


def _mount_source(folder: Path, table: str) -> str:
    """The device mounted at the nearest folder above ``folder`` in ``/proc/self/mountinfo``."""
    best, source = -1, ""
    for line in table.splitlines():
        left, dash, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if not dash or len(fields) < 5 or len(tail) < 2:
            continue
        at = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4]))
        if (folder == at or at in folder.parents) and len(at.parts) >= best:
            best, source = len(at.parts), tail[1]
    return source


def _linux_block(block: Path) -> str:
    """A block device's kind; one made of others (encryption, LVM, RAID) is an SSD when all of them are."""
    if (block / "partition").exists():
        block = block.parent
    under = sorted((block / "slaves").iterdir()) if (block / "slaves").is_dir() else []
    if under:
        kinds = {_linux_block(s.resolve()) for s in under}
        return kinds.pop() if len(kinds) == 1 else HDD if HDD in kinds else UNKNOWN
    return {"0": SSD, "1": HDD}.get((block / "queue" / "rotational").read_text(encoding="ascii").strip(), UNKNOWN)


# ---------------------------------------------------------------------------------------------------------- macOS
def _macos(folder: Path) -> str:
    from fstk.tools import process

    mount = folder.resolve()
    while not os.path.ismount(mount) and mount != mount.parent:
        mount = mount.parent
    res = process.run(["/usr/sbin/diskutil", "info", "-plist", str(mount)], capture_stdout=True, timeout=15)
    return _from_diskutil(res.stdout or b"") if res.returncode == 0 else UNKNOWN


def _from_diskutil(plist: bytes) -> str:
    import plistlib

    said = plistlib.loads(plist).get("SolidState")
    return SSD if said is True else HDD if said is False else UNKNOWN


# -------------------------------------------------------------------------------------------------------- Windows
def _windows(folder: Path) -> str:
    """The drive's own answer to "does seeking cost you time" (no administrator rights needed). USB cases that do not
    pass the question on fail it, which is "it does not say"."""
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)                                 # type: ignore[attr-defined]
    root, volume = ctypes.create_unicode_buffer(1024), ctypes.create_unicode_buffer(64)
    if not k32.GetVolumePathNameW(str(folder), root, 1024) or k32.GetDriveTypeW(root) == 4:       # 4: network
        return UNKNOWN
    if not k32.GetVolumeNameForVolumeMountPointW(root, volume, 64):
        return UNKNOWN
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]
    k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID,
                                    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    # asks only about the device (access 0), shared with everybody
    handle = k32.CreateFileW(volume.value.rstrip("\\"), 0, 0x1 | 0x2, None, 3, 0, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        return UNKNOWN
    try:
        query = (ctypes.c_uint32 * 3)(7, 0, 0)          # StorageDeviceSeekPenaltyProperty, PropertyStandardQuery
        answer, got = ctypes.create_string_buffer(12), wintypes.DWORD(0)
        ok = k32.DeviceIoControl(handle, 0x002D1400, ctypes.byref(query), ctypes.sizeof(query), answer, len(answer),
                                 ctypes.byref(got), None)                               # IOCTL_STORAGE_QUERY_PROPERTY
        if not ok or got.value < 9:
            return UNKNOWN
        return HDD if answer.raw[8] else SSD            # DEVICE_SEEK_PENALTY_DESCRIPTOR: version, size, yes or no
    finally:
        with contextlib.suppress(OSError):
            k32.CloseHandle(handle)

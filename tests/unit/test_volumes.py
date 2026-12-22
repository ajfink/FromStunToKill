"""Network drives in the drive check, and shares opened in the Linux file manager (Minty, 2026-12-21)."""
from __future__ import annotations

import sys
import threading
import time
from types import SimpleNamespace as NS

import pytest

from fstk.workspace import volumes as vol

psutil = pytest.importorskip("psutil")
GIB = vol.GIB


def _linux(monkeypatch, usage):
    root = NS(device="/dev/sda2", mountpoint="/", fstype="ext4", opts="rw")
    every = [root, NS(device="proc", mountpoint="/proc", fstype="proc", opts="rw"),
             NS(device="gvfsd-fuse", mountpoint="/run/user/1000/gvfs", fstype="fuse.gvfsd-fuse", opts="rw"),
             NS(device="//192.168.0.172/DriveE", mountpoint="/mnt/DriveE", fstype="cifs", opts="rw")]
    monkeypatch.setattr(vol.platform, "system", lambda: "Linux")
    monkeypatch.setattr(psutil, "disk_partitions", lambda all=False: every if all else [root])
    monkeypatch.setattr(psutil, "disk_usage", usage)


def _profile(**kw):
    base = {"data_root": "/home/a/FromStunToKill/data", "media_root": "/home/a/FromStunToKill/work",
            "shared_root": None, "sources": {}, "limits": NS(min_free_gb=80.0)}
    return NS(**{**base, **kw})


@pytest.mark.skipif(sys.platform == "win32", reason="Linux mount points are not Windows paths")
def test_a_captures_folder_on_a_network_mount_is_judged_by_that_drive(monkeypatch):
    """The check said /mnt/DriveE (1,356 GiB free) was "on / with 130 GiB free"."""
    sizes = {"/": (160, 130), "/mnt/DriveE": (7452, 1356)}
    _linux(monkeypatch, lambda m: NS(total=sizes[m][0] * GIB, free=sizes[m][1] * GIB))
    assert [(v.mount, v.kind) for v in vol.list_volumes()] == [("/", "local"), ("/mnt/DriveE", "network")]
    dl = next(a for a in vol.advise(_profile(sources={"downloads_root": "/mnt/DriveE"}))
              if a.what == "Downloads folder")
    assert dl.level == "info" and "/mnt/DriveE, a network drive" in dl.text


def test_a_share_that_does_not_answer_never_holds_up_the_check(monkeypatch):
    release = threading.Event()

    def usage(mount):
        if mount != "/":
            release.wait(20)
        return NS(total=160 * GIB, free=130 * GIB)

    _linux(monkeypatch, usage)
    monkeypatch.setattr(vol, "NETWORK_WAIT_S", 0.1)
    try:
        started = time.monotonic()
        found = vol.list_volumes()
        assert time.monotonic() - started < 5
        share = next(v for v in found if v.mount == "/mnt/DriveE")
        assert not share.measured and "not answering" in share.label() and not share.suggestible
        dl = next(a for a in vol.advise(_profile(sources={"downloads_root": "/mnt/DriveE"}), found)
                  if a.what == "Downloads folder")
        assert dl.level == "info" and "could not measure" in dl.text          # not "on / with 130 GiB"
    finally:
        release.set()


def test_a_file_manager_share_is_warned_about_and_a_real_mount_is_not():
    share = "/run/user/1000/gvfs/smb-share:server=192.168.0.172,share=swap%20folder/FSTK Shared"
    assert vol.desktop_mount(share) and vol.desktop_mount("/home/a/.gvfs/x")
    assert not vol.desktop_mount("/mnt/SwapFolder/FSTK Shared") and not vol.desktop_mount(None)
    (a,) = vol.desktop_mount_advice(_profile(shared_root=share))
    assert a.level == "warn" and a.what == "Shared workspace" and "Mount the share" in a.text
    assert vol.desktop_mount_advice(_profile(shared_root="/mnt/SwapFolder/FSTK Shared")) == []
    if sys.platform == "win32":                       # there the folder becomes a Windows path
        return
    here = [vol.Volume("/", 160 * GIB, 130 * GIB)]
    assert "Downloads folder" not in [x.what for x in vol.advise(_profile(sources={"downloads_root": share}), here)]


def test_check_lists_the_file_manager_share():
    from fstk.tools import doctor

    rows = []
    doctor._shared_checks(_profile(sources={"dvd_root": "/run/user/1000/gvfs/smb-share:server=x,share=y"}),
                          lambda *row: rows.append(row))
    assert rows[0][:2] == ("mount", "WARN") and "DVD folder" in rows[0][2]

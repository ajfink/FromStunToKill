"""An SSD takes several downloads at once, a hard disk one (CP329): what a drive says it is, on each system."""
from __future__ import annotations

import os
import plistlib
import time
from pathlib import Path

import pytest

from fstk.workspace import drivekind


def test_the_real_drive_answers_or_does_not_say(tmp_path):
    began = time.monotonic()
    assert drivekind.kind(tmp_path / "not" / "there" / "yet") in ("ssd", "hdd", "")
    assert time.monotonic() - began < 30


def test_a_system_that_fails_does_not_say(monkeypatch, tmp_path):
    monkeypatch.setattr(drivekind.platform, "system", lambda: "Linux")
    monkeypatch.setattr(drivekind, "_linux", lambda folder: 1 / 0)
    assert drivekind.kind(tmp_path) == ""
    monkeypatch.setattr(drivekind.platform, "system", lambda: "Plan 9")
    assert drivekind.kind(tmp_path) == ""


def test_the_mac_says_it_in_a_word():
    assert drivekind._from_diskutil(plistlib.dumps({"SolidState": True})) == "ssd"
    assert drivekind._from_diskutil(plistlib.dumps({"SolidState": False})) == "hdd"
    assert drivekind._from_diskutil(plistlib.dumps({"BusProtocol": "USB"})) == ""


@pytest.mark.skipif(os.name == "nt", reason="links and device numbers as on Linux")
def test_linux_looks_at_the_disk_under_partitions_and_encryption(tmp_path):
    def disk(name: str, rotational: str) -> Path:
        (tmp_path / name / "queue").mkdir(parents=True)
        (tmp_path / name / "queue" / "rotational").write_text(rotational + "\n")
        part = tmp_path / name / f"{name}1"
        part.mkdir()
        (part / "partition").write_text("1\n")
        return part

    fast, slow, other = disk("nvme0n1", "0"), disk("sda", "1"), disk("sdb", "0")
    assert drivekind._linux_block(fast) == "ssd" and drivekind._linux_block(slow) == "hdd"

    def made_of(name: str, *parts: Path) -> Path:
        (tmp_path / name / "slaves").mkdir(parents=True)
        for p in parts:
            (tmp_path / name / "slaves" / p.name).symlink_to(p)
        return tmp_path / name

    assert drivekind._linux_block(made_of("dm-0", fast)) == "ssd"
    assert drivekind._linux_block(made_of("md0", fast, other)) == "ssd"
    assert drivekind._linux_block(made_of("md1", fast, slow)) == "hdd"


def test_the_mount_table_names_the_nearest_drive():
    table = "\n".join(["22 1 0:21 / / rw - btrfs /dev/nvme0n1p2 rw",
                       "30 22 0:44 / /mnt/DriveE rw shared:5 - cifs //LenovoFlex/DriveE rw",
                       "31 22 8:17 / /mnt/My\\040Disk rw - ext4 /dev/sdb1 rw", "a line of another kind"])
    assert drivekind._mount_source(Path("/home/me/dl"), table) == "/dev/nvme0n1p2"
    assert drivekind._mount_source(Path("/mnt/DriveE/DS9"), table) == "//LenovoFlex/DriveE"
    assert drivekind._mount_source(Path("/mnt/My Disk/DS9"), table) == "/dev/sdb1"

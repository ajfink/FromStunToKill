from __future__ import annotations

import json
from collections import namedtuple

import pytest

from fstk.core.errors import SpaceError
from fstk.workspace.space import GIB, SCHEMA, SpaceLedger

Usage = namedtuple("Usage", "total used free")


def ledger(tmp_path, free_gib=100.0, reserve=40.0):
    return SpaceLedger(tmp_path / "ledger.json", reserve_gib=reserve,
                       disk_usage=lambda p: Usage(0, 0, int(free_gib * GIB)))


def test_check_passes_and_fails_on_projected_reserve(tmp_path):
    led = ledger(tmp_path)
    assert led.check(tmp_path, 60).ok
    fail = led.check(tmp_path, 61)
    assert not fail.ok and "SPACE FAIL" in fail.describe()


@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf")])
def test_estimate_must_be_positive_and_finite(tmp_path, bad):
    with pytest.raises(SpaceError, match="measured estimate"):
        ledger(tmp_path).check(tmp_path, bad)


def test_reserve_cannot_be_zero(tmp_path):
    with pytest.raises(SpaceError):
        SpaceLedger(tmp_path / "l.json", reserve_gib=0)


def test_parallel_reservations_count_against_each_other(tmp_path):
    led = ledger(tmp_path)
    with led.reserve(tmp_path, 35, label="stack-render"):
        assert led.check(tmp_path, 25).ok
        assert not led.check(tmp_path, 26).ok  # 100 - 35 - 26 < 40
        with pytest.raises(SpaceError, match="never lowered"):
            with led.reserve(tmp_path, 30, label="efm-decode"):
                pass
    assert led.reservations() == []
    assert led.check(tmp_path, 60).ok


def test_dead_owner_reservations_are_pruned(tmp_path):
    led = ledger(tmp_path)
    import socket

    host = socket.gethostname()
    (tmp_path / "ledger.json").write_text(json.dumps({"schema": SCHEMA, "reservations": [
        {"id": "x", "volume": "v", "bytes": 10 * GIB, "pid": 999999999, "host": host},
        # the same host in another case is still this host (host names are case-insensitive)
        {"id": "y", "volume": "v", "bytes": 10 * GIB, "pid": 999999999, "host": host.upper()}]}))
    assert led.reservations() == []


def test_nonexistent_target_uses_nearest_existing_parent(tmp_path):
    led = ledger(tmp_path)
    check = led.check(tmp_path / "not" / "yet" / "created", 1)
    assert check.ok and check.target == tmp_path


def test_corrupt_ledger_fails_closed(tmp_path):
    (tmp_path / "ledger.json").write_text("{not json")
    with pytest.raises(SpaceError, match="unreadable"):
        ledger(tmp_path).check(tmp_path, 1)


def test_ledger_lives_beside_the_profile_and_migrates_once(tmp_path):
    from fstk.config.profile import SCHEMA as PROFILE_SCHEMA
    from fstk.config.profile import Profile
    from fstk.workspace.space import LEDGER_NAME
    data = tmp_path / "data"
    data.mkdir()
    (data / LEDGER_NAME).write_text('{"old": true}')
    prof = Profile.from_dict({"schema": PROFILE_SCHEMA, "machine": "T", "os": "linux",
                              "data_root": str(data), "media_root": str(tmp_path / "media")},
                             path=tmp_path / "cfg" / "profile.json")
    led = SpaceLedger.for_profile(prof)
    assert led.path == tmp_path / "cfg" / LEDGER_NAME
    assert led.path.read_text() == '{"old": true}' and not (data / LEDGER_NAME).exists()
    # A profile without a file keeps the data_root fallback.
    bare = Profile.from_dict({"schema": PROFILE_SCHEMA, "machine": "T", "os": "linux",
                              "data_root": str(data), "media_root": str(tmp_path / "media")})
    assert SpaceLedger.for_profile(bare).path == data / LEDGER_NAME


def test_a_recheck_of_another_drive_says_the_target_moved_not_that_space_changed(tmp_path):
    """2026-12-01: after a hand-off the download folder moved from D:\\ (0 GiB free) to Z:\\, and the
    re-check said "free space went from 0.0 to 648.6 GiB"."""
    from fstk.workspace.space import SpaceCheck

    c = SpaceCheck(True, tmp_path, 648 * 2**30, 0, 1, 1, was_free_bytes=0, was_target="/elsewhere-not-a-volume",
                   measured_at="16:10:36")
    note = c.change_note()
    assert "target is now" in note and "it was /elsewhere-not-a-volume" in note and "went from" not in note
    same = SpaceCheck(True, tmp_path, 52 * 2**30, 0, 1, 1, was_free_bytes=50 * 2**30, was_target=str(tmp_path))
    assert "went from 50.0 to 52.0 GiB" in same.change_note()


def test_a_download_reservation_shrinks_as_its_folder_fills(tmp_path, monkeypatch):
    """Legion 2026-12-16: two Archive downloads kept their whole reservation while writing it, so what they had
    written counted twice (once out of the free space, once as reserved) and S04E05's 0.5 GiB EFM decode waited
    2.6 hours. A reservation that names the folder it writes into counts only what is still to come."""
    from fstk.workspace import space
    from fstk.workspace.space import still_to_come

    dest = tmp_path / "downloads" / "ep"
    dest.mkdir(parents=True)
    (dest / "old.tbc").write_bytes(b"x" * 1000)                 # already there before the step: not progress
    assert space.folder_bytes(dest) == 1000
    # tens of GiB cannot be written for real (truncate is sparse only on POSIX; it filled a Windows runner's disk):
    # the folder's size is what folder_bytes reports
    size = {"bytes": 1000}
    monkeypatch.setattr(space, "folder_bytes", lambda folder: size["bytes"])
    free = {"gib": 100.0}
    led = SpaceLedger(tmp_path / "ledger.json", reserve_gib=10,
                      disk_usage=lambda p: Usage(0, 0, int(free["gib"] * GIB)))
    with led.reserve(tmp_path, 80, label="download", grows_in=dest):
        row = led.reservations()[0]
        assert row["grows_from"] == 1000 and still_to_come(row) == 80 * GIB
        assert not led.check(tmp_path, 20).ok                    # 100 - 80 - 20 < 10
        size["bytes"] = 1000 + 60 * GIB                          # 60 GiB written ...
        free["gib"] = 40.0                                       # ... and gone from the free space
        assert still_to_come(led.reservations()[0]) == 20 * GIB
        assert led.check(tmp_path, 9.5).ok                       # 40 - 20 - 9.5 ≥ 10: no double count
        assert not led.check(tmp_path, 11).ok
        size["bytes"] = 1000 + 90 * GIB                          # more than planned: never below nothing
        assert still_to_come(led.reservations()[0]) == 0
    assert led.reservations() == []


def test_an_unreadable_growth_folder_keeps_the_whole_reservation(tmp_path):
    from fstk.workspace.space import still_to_come

    row = {"bytes": 5 * GIB, "grows_in": str(tmp_path / "gone"), "grows_from": 0}
    assert still_to_come(row) == 5 * GIB                         # a folder that cannot be read: the whole reservation
    row["grows_in"] = str(tmp_path / "file.txt")
    (tmp_path / "file.txt").write_text("x")
    assert still_to_come(row) == 5 * GIB
    assert still_to_come({"bytes": 7}) == 7                      # old rows without a folder: as before


def test_old_temp_files_from_interrupted_writes_are_swept_and_nothing_else(tmp_path):
    """W:\\FSTK Shared\\devices, 2026-12-16: about 200 '.heartbeat.json.<pid>.<hex>.tmp' files left by writes the
    share interrupted. Only that name pattern, only when an hour old; recursive only when asked."""
    import os
    import time

    from fstk.core.fsio import sweep_stale_temps

    old = time.time() - 7200
    stale = [tmp_path / ".heartbeat.json.20236.14ac722b0764.tmp", tmp_path / ".status.json.1.0123456789ab.tmp"]
    for p in stale:
        p.write_bytes(b"")
        os.utime(p, (old, old))
    fresh = tmp_path / ".heartbeat.json.5256.af6e0480c54c.tmp"     # a write in progress right now
    fresh.write_bytes(b"{}")
    keep = [tmp_path / "heartbeat.json", tmp_path / "notes.tmp", tmp_path / ".heartbeat.json.x.tmp"]
    for p in keep:
        p.write_bytes(b"{}")
        os.utime(p, (old, old))
    sub = tmp_path / "episodes"
    sub.mkdir()
    deep = sub / ".status.json.7.aaaaaaaaaaaa.tmp"
    deep.write_bytes(b"")
    os.utime(deep, (old, old))
    assert sweep_stale_temps(tmp_path) == 2
    assert not any(p.exists() for p in stale) and fresh.exists() and all(p.exists() for p in keep) and deep.exists()
    assert sweep_stale_temps(tmp_path, recursive=True) == 1 and not deep.exists()
    assert sweep_stale_temps(tmp_path / "missing") == 0


def test_claiming_the_device_folder_sweeps_its_old_heartbeat_temps(tmp_path):
    import os
    import time

    from fstk.workspace import device

    ident = device.DeviceIdentity(machine="T", instance_id="abc12345")
    devices = tmp_path / "devices"
    folder = device.claim_folder(devices, ident, os_name="linux")      # first start: marker + heartbeat
    t = folder / ".heartbeat.json.1.0123456789ab.tmp"
    t.write_bytes(b"")
    old = time.time() - 7200
    os.utime(t, (old, old))
    device._SWEPT.clear()
    assert device.claim_folder(devices, ident, os_name="linux") == folder
    assert not t.exists() and (folder / "heartbeat.json").is_file()

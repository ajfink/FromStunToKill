"""Work stopped for disk space goes on by itself when there is room again (Legion 2026-12-25: S02E12 stood blocked at
"Combine captures" beside 365 GiB free, and the computer did nothing until someone pressed Refresh)."""
from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest

from fstk.workflow.queue import BLOCKED, DONE, QUEUED, STOPPED
from fstk.workspace.space import GIB, SpaceCheck, SpaceLedger, asked_for, in_words

Usage = namedtuple("Usage", "total used free")


def blocked_text(target: Path, gib: float, free: float = 20.0, others: float = 0.0) -> str:
    return "big: " + SpaceCheck(False, target, int(free * GIB), int(others * GIB), int(gib * GIB), 5 * GIB).describe()


@pytest.fixture
def desk(tmp_path, monkeypatch):
    """Services of a computer whose drive has ``free["gib"]``, its running queue, and what was measured in full."""
    from fstk.config.profile import SCHEMA, Profile
    from fstk.ui.services import Services

    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m")})
    svc = Services(prof)
    free = {"gib": 20.0}
    ledger = SpaceLedger(tmp_path / "ledger.json", reserve_gib=5, disk_usage=lambda p: Usage(0, 0, int(free["gib"] * GIB)))
    monkeypatch.setattr(SpaceLedger, "for_profile", classmethod(lambda cls, p: ledger))
    monkeypatch.setattr(svc, "frozen_reason", lambda ep: None)
    full = []

    def recheck(episode, job, **kw):
        full.append(job)
        gib = {"j1": 37.0, "j2": 37.0, "grew": 90.0}[job]
        return {"big": ledger.check(tmp_path, gib)}

    monkeypatch.setattr(svc, "recheck_space", recheck)
    store = svc.queue_store()
    store.running = True

    class Runner:
        def __init__(self):
            self.store = store

        running = property(lambda self: store.running)

        def other_runner(self):
            return None

    def add(ep, job, gib=37.0, kind="delivery"):
        it = store.add(ep, kind)
        it.status, it.detail, it.job = BLOCKED, blocked_text(tmp_path, gib), job
        store.save()
        return it

    return svc, Runner(), free, full, add, ledger, tmp_path


def test_it_waits_again_once_there_is_room_and_not_before(desk):
    svc, runner, free, full, add, _ledger, _ = desk
    it = add("DS9:S02E12", "j1")
    said = it.detail
    assert svc.space_is_back(runner) == [] and it.status == BLOCKED
    assert full == [] and it.detail == said                      # nothing planned, nothing written while it cannot fit
    free["gib"] = 365.0
    out = svc.space_is_back(runner)
    assert [r["ok"] for r in out] == [True] and it.status == QUEUED and full == ["j1"]


def test_space_kept_for_a_download_is_not_room_and_counts_once_it_is_let_go(desk):
    svc, runner, free, full, add, ledger, tmp = desk
    free["gib"] = 372.0
    rid, _ = ledger.try_reserve(tmp, 350.0, label="download S01E03")
    it = add("DS9:S02E12", "j1")
    assert svc.space_is_back(runner) == [] and full == []
    ledger.release(rid)                                          # the download was given to another computer
    assert svc.space_is_back(runner)[0]["ok"] and it.status == QUEUED


def test_room_for_one_starts_one(desk):
    svc, runner, free, _full, add, _ledger, _ = desk
    first, second = add("DS9:S02E12", "j1"), add("DS9:S02E13", "j2")
    free["gib"] = 60.0
    svc.space_is_back(runner)
    assert first.status == QUEUED and second.status == BLOCKED
    svc.space_is_back(runner)                                    # the first has not started: its space is still to come
    assert second.status == BLOCKED
    free["gib"] = 100.0
    svc.space_is_back(runner)
    assert second.status == QUEUED


def test_one_that_stops_again_does_not_go_round_every_minute(desk, monkeypatch):
    import fstk.ui.services as services

    svc, runner, free, full, add, _ledger, tmp = desk
    it = add("DS9:S02E12", "grew")                               # it says 37, and planned again it needs 90
    free["gib"] = 60.0
    out = svc.space_is_back(runner)
    assert out[0]["ok"] is False and it.status == BLOCKED and asked_for(it.detail)[1] == 90.0
    free["gib"] = 365.0
    assert svc.space_is_back(runner) == [] and full == ["grew"]  # tried a moment ago
    monkeypatch.setattr(services, "SPACE_AGAIN_S", 0.0)
    assert svc.space_is_back(runner)[0]["ok"] and it.status == QUEUED
    it.status, it.detail = BLOCKED, blocked_text(tmp, 37.0)
    monkeypatch.setattr(services, "SPACE_AGAIN_S", 600.0)
    assert svc.space_is_back(runner) == [] and it.status == BLOCKED


def test_what_the_person_stopped_or_sent_away_is_left_alone(desk, monkeypatch):
    svc, runner, free, full, add, _ledger, _ = desk
    free["gib"] = 365.0
    it = add("DS9:S02E12", "j1")
    runner.store.running = False                                 # the queue is stopped
    assert svc.space_is_back(runner) == []
    runner.store.running = True
    monkeypatch.setattr(runner.__class__, "other_runner", lambda self: "pid 7")
    assert svc.space_is_back(runner) == []                       # another window runs it
    monkeypatch.setattr(runner.__class__, "other_runner", lambda self: None)
    monkeypatch.setattr(svc, "frozen_reason", lambda ep: "handed to the Flex")
    assert svc.space_is_back(runner) == []
    monkeypatch.setattr(svc, "frozen_reason", lambda ep: None)
    for status, detail in ((STOPPED, it.detail), (BLOCKED, "big: something it needs is not there"), (DONE, "")):
        it.status, it.detail = status, detail
        assert svc.space_is_back(runner) == [] and it.status == status
    assert full == []


def test_the_message_is_read_back_and_said_in_words():
    text = ("stack-render: SPACE FAIL | target=Z:\\FSTK Working Folder\\ds9-s02e12 | free=371.7 GiB | reserved by "
            "others=350.2 GiB | planned=38.7 GiB | projected=-17.2 GiB | reserve=5.0 GiB — make space or move the work root")
    where, gib = asked_for(text)
    assert str(where) == "Z:\\FSTK Working Folder\\ds9-s02e12" and gib == 38.7
    assert in_words(text) == ("it needs 39 GiB on Z:, where 372 GiB is free, 350 GiB of it kept for other work "
                              "(5 GiB always stays free)")
    for other in ("", "gate not met", "SPACE FAIL | target=D:\\ | free=1.0 GiB", "SPACE PASS | target=/x | free=1.0 GiB"):
        assert asked_for(other) is None and in_words(other) == ""


@pytest.mark.gui
def test_the_window_looks_every_minute_and_says_what_goes_on(desk, qtbot, monkeypatch):
    from fstk.ui.app import SPACE_LOOK_MS, MainWindow

    svc, _runner, free, _full, add, _ledger, tmp = desk
    monkeypatch.setattr(MainWindow, "_adopt_queue", lambda self: None)
    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    started = []
    monkeypatch.setattr(w.queue_runner, "start", lambda: started.append(1))
    assert w.space_watch.isActive() and w.space_watch.interval() == SPACE_LOOK_MS == 60_000
    w.look_for_space()
    assert not w._space_looking                                  # nothing is stopped for space: no drive is asked
    it = add("DS9:S02E12", "j1")
    words = w._space_message("DS9:S02E12", "Combine captures", it.detail)
    assert words.startswith("Combine captures waits for disk space: it needs 37 GiB on ")
    assert words.endswith("It goes on by itself once there is room.")
    assert w._space_message("DS9:S02E12", "Combine captures", "gate not met") == ""
    w.queue_runner.store.running = False
    assert "by itself" not in w._space_message("DS9:S02E12", "Combine captures", it.detail)
    w.queue_runner.store.running = True
    free["gib"] = 365.0
    w.look_for_space()
    qtbot.waitUntil(lambda: it.status == QUEUED and not w._space_looking and bool(started), timeout=5000)
    assert "enough disk space now" in w.log.toPlainText()


def test_the_real_queue_carries_on_from_the_step_that_had_no_room(tmp_path, monkeypatch):
    """The real engine and queue: the step stops for space, space comes, the same job finishes."""
    import time

    import tests.unit.test_engine as te  # the t-* stages
    from fstk.config.profile import SCHEMA, Profile
    from fstk.core.fsio import atomic_write_json
    from fstk.core.identity import EpisodeId
    from fstk.manifest.model import Manifest
    from fstk.ui.services import Services
    from fstk.workflow.engine import Engine, EpisodeWorkspace, load_plan
    from fstk.workflow.queue import QueueRunner

    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m")})
    free = {"gib": 20.0}
    ledger = SpaceLedger(tmp_path / "ledger.json", reserve_gib=5, disk_usage=lambda p: Usage(0, 0, int(free["gib"] * GIB)))
    monkeypatch.setattr(SpaceLedger, "for_profile", classmethod(lambda cls, p: ledger))
    svc = Services(prof)
    ep = EpisodeId.parse("DS9:S01E20")
    ws = EpisodeWorkspace(prof, ep)
    ws.store.create(Manifest.new(ep), by="t", reason="t")
    plan = ws.state_dir / "plans" / "jq.plan.json"
    atomic_write_json(plan, te.plan("jq", te.step("a", "t-space", gib=45.0)))
    store = svc.queue_store()
    runner = QueueRunner(store, planner=lambda e, k: plan, poll=0.05,
                         engine_factory=lambda path, events=None, priority=0, **kw: Engine(prof, load_plan(path), actor="t",
                                                                                         events=events))
    it = store.add("DS9:S01E20", "delivery")

    def until(ok):
        end = time.monotonic() + 15
        while not ok() and time.monotonic() < end:
            time.sleep(0.05)
        return ok()

    runner.start()
    try:
        assert until(lambda: it.status == BLOCKED) and asked_for(it.detail)[1] == 45.0
        assert svc.space_is_back(runner) == []
        free["gib"] = 100.0
        assert svc.space_is_back(runner)[0]["ok"]
        runner.start()
        assert until(lambda: it.status == DONE), (it.status, it.detail)
    finally:
        runner.shutdown(5)

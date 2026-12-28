"""Pausing one episode holds only that one (ADR 0044). Flex 2026-12-25: S01E04's download was paused, and S01E06 did not
start, the debug bundle hung at its first program, and nothing said why."""
from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.stages.base import REGISTRY, Stage, StepOutput, StepPlan, register
from fstk.tools import process
from fstk.workflow.engine import HEAVY, PLAN_SCHEMA, Engine, EpisodeWorkspace, load_plan
from fstk.workflow.queue import DONE, QUEUED, RUNNING, QueueRunner, QueueStore, status_text

TICKS = "import sys, time\nfor i in range(int(sys.argv[1])):\n    print(i, flush=True)\n    time.sleep(0.03)\n"


def _stage(name: str, kind: str | None):
    @register
    class Ticking(Stage):
        """Runs a real program that counts, as a tool of the run."""
        id = name
        resource = kind

        def plan(self, ctx, params):
            return StepPlan(self.id, params, inputs=[], outputs=[], data={})

        def run(self, ctx, plan):
            process.run([sys.executable, "-c", TICKS, str(plan.params.get("ticks", 40))], cancel=ctx.cancel,
                        poll_interval=0.05, on_line=lambda s, line: ctx.report(None, line))
            ctx.check_cancel()
            return StepOutput()

    return Ticking


for _name, _kind in (("t-tick-heavy", "compute"), ("t-tick-net", "network")):
    if _name not in REGISTRY:
        _stage(_name, _kind)


@pytest.fixture
def desk(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    stages, seen = {}, []

    def add(episode, kind, stage, ticks=40):
        ep = EpisodeId.parse(episode)
        EpisodeWorkspace(prof, ep).store.create(Manifest.new(ep, title="t"), by="t", reason="setup")
        stages[episode] = (stage, ticks)
        return store.add(episode, kind)

    def planner(episode, kind):
        stage, ticks = stages[episode]
        job = f"{kind}-{episode[-6:].lower()}"
        path = tmp_path / f"{job}.plan.json"
        path.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": episode, "job": job, "steps": [
            {"id": "download" if kind == "intake" else "a", "stage": stage, "params": {"ticks": ticks}, "after": []}]}))
        return path

    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=planner, poll=0.05, on_event=lambda i, ev: seen.append((store.get(i).episode, ev)),
                         engine_factory=lambda p, events, priority: Engine(prof, load_plan(p), actor="q", events=events,
                                                                         priority=priority))
    yield prof, store, runner, add, seen
    runner.shutdown(20)


def until(ok, timeout=30):
    end = time.monotonic() + timeout
    while not ok() and time.monotonic() < end:
        time.sleep(0.03)
    return ok()


def ticks(seen, episode):
    return sum(1 for ep, ev in list(seen) if ep == episode and ev.get("kind") == "progress")


def test_another_download_starts_and_runs_while_one_is_paused(desk):
    _prof, store, runner, add, seen = desk
    first = add("DS9:S01E04", "intake", "t-tick-net", ticks=400)
    runner.start()
    assert until(lambda: ticks(seen, "DS9:S01E04") > 3)
    runner.set_paused(first.id, True)
    time.sleep(0.5)
    stood = ticks(seen, "DS9:S01E04")
    second = add("DS9:S01E06", "intake", "t-tick-net")
    assert until(lambda: second.status == DONE), (second.status, second.detail)
    assert ticks(seen, "DS9:S01E04") <= stood + 1 and first.status == RUNNING
    assert status_text(first) == "Paused" and runner.is_paused(first.id)
    runner.set_paused(first.id, False)
    assert until(lambda: ticks(seen, "DS9:S01E04") > stood + 5) and status_text(first) == "Running"


def test_a_paused_heavy_step_gives_up_its_turn_and_goes_on_after_the_other(desk):
    _prof, store, runner, add, seen = desk
    first = add("DS9:S01E04", "delivery", "t-tick-heavy", ticks=60)
    second = add("DS9:S01E06", "delivery", "t-tick-heavy", ticks=60)
    runner.start()
    assert until(lambda: ticks(seen, "DS9:S01E04") > 3)
    assert ticks(seen, "DS9:S01E06") == 0                       # one heavy step at a time
    runner.set_paused(first.id, True)
    assert until(lambda: ticks(seen, "DS9:S01E06") > 3), "the paused episode kept the other from its heavy step"
    stood = ticks(seen, "DS9:S01E04")
    runner.set_paused(first.id, False)                          # its turn comes when the other one is done
    engine = runner.active[first.id][1]
    time.sleep(0.4)
    if second.status == RUNNING:
        assert ticks(seen, "DS9:S01E04") <= stood + 1 and engine.cancel.pause.is_paused and not engine.paused
        assert runner.trackers[first.id].snapshot().resuming
    assert until(lambda: second.status == DONE) and until(lambda: first.status == DONE)
    assert ticks(seen, "DS9:S01E04") >= 60 and HEAVY.holder_label == ""


def test_paused_twice_and_stopped_while_paused(desk):
    _prof, store, runner, add, seen = desk
    it = add("DS9:S01E04", "delivery", "t-tick-heavy", ticks=400)
    runner.start()
    assert until(lambda: ticks(seen, "DS9:S01E04") > 3)
    for _ in range(2):
        runner.set_paused(it.id, True)
        assert until(lambda: HEAVY.holder_label == "")
        runner.set_paused(it.id, False)
        assert until(lambda: HEAVY.holder_label != "")
    runner.set_paused(it.id, True)
    time.sleep(0.3)
    runner.cancel(it.id)
    assert until(lambda: it.status == "stopped"), it.status
    assert not it.paused and HEAVY.holder_label == ""


def test_a_waiting_episode_can_be_paused_and_stays_so_over_a_restart(desk, tmp_path):
    _prof, store, runner, add, seen = desk
    it = add("DS9:S01E04", "delivery", "t-tick-heavy", ticks=5)
    runner.set_paused(it.id, True)
    runner.start()
    time.sleep(0.6)
    assert it.status == QUEUED and status_text(it) == "Paused" and not seen
    again = QueueStore(tmp_path / "queue.json")
    assert again.get(it.id).paused is True
    runner.set_paused(it.id, False)
    assert until(lambda: it.status == DONE)


def test_the_debug_bundle_is_saved_while_an_episode_is_paused(desk, tmp_path):
    from fstk.diagnostics import build_bundle

    prof, store, runner, add, seen = desk
    prof.path = tmp_path / "machine.json"
    it = add("DS9:S01E04", "intake", "t-tick-net", ticks=400)
    runner.start()
    assert until(lambda: ticks(seen, "DS9:S01E04") > 3)
    runner.set_paused(it.id, True)
    out = tmp_path / "bundle.zip"
    t = threading.Thread(target=lambda: build_bundle(prof, out), daemon=True)
    t.start()
    t.join(40)
    assert not t.is_alive() and Path(out).is_file()


def test_downloads_take_turns_on_a_drive_and_a_paused_one_holds_nobody_up(desk):
    _prof, store, runner, add, seen = desk
    drives = {"DS9:S01E03": "E", "DS9:S01E04": "E", "DS9:S01E06": "D"}
    runner.download_queues = lambda ep: ("drive", drives[ep])
    first = add("DS9:S01E03", "intake", "t-tick-net", ticks=400)
    second = add("DS9:S01E04", "intake", "t-tick-net", ticks=400)
    third = add("DS9:S01E06", "intake", "t-tick-net", ticks=10)
    runner.start()
    assert until(lambda: third.status == DONE)                   # its own drive: beside the first
    assert first.status == RUNNING and second.status == QUEUED
    assert second.detail == "waits until DS9:S01E03 is downloaded: one episode at a time on each hard disk"
    runner.set_paused(first.id, True)
    assert until(lambda: second.status == RUNNING)

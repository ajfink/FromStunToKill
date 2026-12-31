"""Episode queue: persistence, ordering, held items, never stalling, restart."""
from __future__ import annotations

import json
import time

import pytest

import tests.unit.test_engine as te  # noqa: F401  (registers the t-* stages)
from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace
from fstk.workflow.queue import BLOCKED, DONE, HELD, QUEUED, REVIEW, QueueRunner, QueueStore, outcome

EPS = ("DS9:S01E20", "DS9:S01E21")


@pytest.fixture
def env(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    for e in EPS:
        ep = EpisodeId.parse(e)
        EpisodeWorkspace(prof, ep).store.create(Manifest.new(ep, title="t"), by="t", reason="setup")
    return prof, tmp_path


def make_runner(env, store, **kw):
    prof, tmp = env
    counter = {"n": 0}

    def planner(episode, kind):
        counter["n"] += 1
        stage = {"intake": "t-compute", "delivery": "t-compute", "reencode": "t-review"}[kind]
        job = f"{kind}-{counter['n']}"
        path = tmp / f"{job}.plan.json"
        path.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": episode, "job": job,
                                    "steps": [{"id": "a", "stage": stage, "params": {}, "after": []}]}))
        return path

    def factory(plan_path, events, priority):
        from fstk.workflow.engine import load_plan

        return Engine(prof, load_plan(plan_path), actor="q", events=events, priority=priority)

    return QueueRunner(store, planner=planner, engine_factory=factory, poll=0.05, **kw)


def wait_for(cond, timeout=20):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


def test_a_blocked_item_names_the_step_that_actually_stopped():
    """CP152: the queue said "blocked audio-quality" when the stack render was what could not start."""
    state = {"steps": {
        "audio-quality": {"status": "blocked", "blocked_by": ["retime"]},
        "remux": {"status": "blocked", "blocked_by": ["encode"]},
        "stack-render": {"status": "blocked",
                         "issues": ["stack-render: prerequisites not met: artifact:stack_project"]},
    }}
    status, detail = outcome(state, cancelled=False)
    assert status == BLOCKED and detail.startswith("stack-render:")


def test_store_edits_persist_and_running_items_resume_after_restart(tmp_path):
    store = QueueStore(tmp_path / "queue.json")
    a = store.add("DS9:S01E20", "intake")
    b = store.add("DS9:S01E21", "intake")
    with pytest.raises(FstkError, match="already in the queue"):
        store.add("DS9:S01E20", "intake")
    store.move(b.id, -1)
    assert [i.id for i in store.items] == [b.id, a.id]
    a.status = "running"
    store.running = True
    store.save()
    again = QueueStore(tmp_path / "queue.json")
    assert again.running is True
    assert [i.status for i in again.items] == [QUEUED, QUEUED]       # the running item goes back to queued
    again.remove(b.id)
    assert [i.id for i in QueueStore(tmp_path / "queue.json").items] == [a.id]


@pytest.mark.usefixtures("reviews_wait")
def test_queue_runs_in_order_holds_later_items_and_never_stalls(env):
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    first = store.add("DS9:S01E20", "reencode")           # ends waiting for a review
    held = store.add("DS9:S01E20", "delivery")            # same episode: waits for the item before it
    other = store.add("DS9:S01E21", "intake")             # another episode: not held up
    finished = []
    runner = make_runner(env, store, on_finished=finished.append)
    runner.start()
    assert wait_for(lambda: first.status == REVIEW and other.status == DONE)
    assert held.status == HELD                             # never ran past the review
    assert "a" in first.detail
    runner.stop()
    runner.shutdown(5)
    assert {i.id for i in finished} == {first.id, other.id}


def test_retry_after_the_review_continues_the_same_job(env):
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    it = store.add("DS9:S01E21", "intake")
    runner = make_runner(env, store)
    runner.start()
    assert wait_for(lambda: it.status == DONE)
    job = it.job
    store.retry(it.id)                                     # a finished item runs again as a new job
    assert it.status == QUEUED and it.plan == ""
    assert wait_for(lambda: it.status == DONE and it.job != job)
    runner.shutdown(5)


def test_stop_starts_nothing_new(env):
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    runner.start()
    runner.stop()
    it = store.add("DS9:S01E20", "intake")
    time.sleep(0.4)
    assert it.status == QUEUED
    runner.start()
    assert wait_for(lambda: it.status == DONE)
    runner.shutdown(5)


def test_queue_tab_adds_runs_and_reports(env, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from fstk.ui.queue_panel import QueuePanel

    app = QApplication.instance() or QApplication([])
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    notes = []
    panel = QueuePanel(runner, current_episode=lambda: "DS9:S01E21", episodes=lambda: list(EPS),
                       notify=lambda title, text: notes.append(title), sleep=lambda: notes.append("slept"))
    panel._fill_add_menu()
    labels = [a.text() for a in panel.add_menu.actions() if a.text()]
    assert labels[0] == "DS9:S01E21: Download and prepare, then make the finished file" and labels[-1] == "Several episodes…"
    panel.add("DS9:S01E21", ("intake", "delivery"))
    assert [i.kind for i in store.items] == ["intake", "delivery"] and panel.table.rowCount() == 2
    panel.sleep_box.setChecked(True)
    panel.toggle_running()
    assert panel.start_button.text() == "Stop queue"

    def settled():
        app.processEvents()
        return all(i.status == DONE for i in store.items) and "Queue finished" in notes

    assert wait_for(settled)
    assert panel.table.item(1, 3).text() == "Done" and panel.sleep_timer.isActive()   # sleeps 1 minute later
    panel.sleep_box.setChecked(False)
    assert not panel.sleep_timer.isActive()                                         # unticking cancels it
    panel._clear()
    assert panel.table.rowCount() == 0
    runner.shutdown(5)


@pytest.mark.gui
def test_queue_intake_row_expands_to_show_each_active_download_file(env, qtbot):
    from fstk.ui.queue_panel import QueuePanel
    from fstk.workflow.progress import ProgressTracker
    from fstk.workflow.queue import RUNNING

    _, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    item = store.add("DS9:S01E20", "intake")
    item.status, item.step = RUNNING, "download: downloading"
    store.save()
    tracker = ProgressTracker({"job": "intake-test", "episode": item.episode,
                               "steps": [{"id": "download", "stage": "archive-download", "after": []}]})
    tracker.on_event({"kind": "step-start", "step": "download"})
    for name, done in (("L1.tbc", 20), ("P1.tbc", 40)):
        tracker.on_event({"kind": "progress", "step": "download",
                          "file_progress": {"name": name, "done": done, "total": 100, "state": "starting"}})
        tracker.on_event({"kind": "progress", "step": "download",
                          "file_progress": {"name": name, "done": done + 1, "total": 100,
                                            "state": "downloading"}})
    runner.trackers[item.id] = tracker
    panel = QueuePanel(runner, current_episode=lambda: item.episode, episodes=lambda: [item.episode])
    qtbot.addWidget(panel)
    panel.refresh()
    try:
        detail = panel.table.item(0, 5).text()
        assert "L1.tbc — 21% · measuring speed" in detail
        assert "P1.tbc — 41% · measuring speed" in detail
        assert panel.table.rowHeight(0) > panel.table.verticalHeader().defaultSectionSize()
        panel.table.selectRow(0)
        assert panel._selected().id == item.id

        tracker.on_event({"kind": "progress", "step": "download",
                          "file_progress": {"name": "L1.tbc", "done": 100, "total": 100, "state": "verified"}})
        panel.refresh()
        detail = panel.table.item(0, 5).text()
        assert "L1.tbc" not in detail and "P1.tbc" in detail
    finally:
        runner.shutdown(5)


def test_sleep_command_per_os():
    from fstk.ui.services import Services

    assert Services.sleep_command("Windows")[0] == "powershell"
    assert Services.sleep_command("Darwin") == ["pmset", "sleepnow"]
    assert Services.sleep_command("Linux") == ["systemctl", "suspend"]


def test_restart_when_idle_stops_after_the_running_step_and_the_relaunch_carries_on(env):
    """Owner 2026-12-01: "Restart when idle" waits for the end of the current stage, not of the whole intake or
    delivery; then work resumes upon relaunch, at the next step of the same job."""
    from fstk.workflow.engine import load_plan

    prof, tmp = env

    def planner(episode, kind):
        path = tmp / f"{kind}-two.plan.json"
        path.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": episode, "job": f"{kind}-two",
                                    "steps": [{"id": "a", "stage": "t-compute", "params": {}, "after": []},
                                              {"id": "b", "stage": "t-compute", "params": {}, "after": ["a"]}]}))
        return path

    def factory(plan_path, events, priority):
        return Engine(prof, load_plan(plan_path), actor="q", events=events, priority=priority)

    store = QueueStore(tmp / "queue.json")
    it = store.add("DS9:S01E20", "intake")
    runner = QueueRunner(store, planner=planner, engine_factory=factory, poll=0.05)
    runner.start()
    def step_a_running():
        engines = [e for _t, e in list(runner.active.values()) if e is not None]
        return any((e.state.get("steps") or {}).get("a", {}).get("status") == "running" for e in engines)

    assert wait_for(step_a_running)
    runner.wind_down()                                     # "Restart when idle", while step a runs
    assert wait_for(lambda: not runner.busy())
    assert it.status == QUEUED and "resumes at b" in it.detail
    time.sleep(0.3)
    assert it.status == QUEUED                             # nothing starts again before the restart
    state = json.loads((EpisodeWorkspace(prof, EpisodeId.parse(it.episode)).job_dir(it.job) / "state.json")
                       .read_text())
    assert state["steps"]["a"]["status"] == "passed" and state["steps"]["b"]["status"] == "interrupted"
    assert runner.shutdown(5)
    relaunched = QueueRunner(QueueStore(tmp / "queue.json"), planner=planner, engine_factory=factory, poll=0.05)
    assert relaunched.running and [i.status for i in relaunched.orphaned()] == [QUEUED]
    relaunched.start()                                     # the window resumes the queue saved as running
    again = relaunched.store.items[0]
    assert wait_for(lambda: again.status == DONE) and again.job == it.job
    relaunched.shutdown(5)


def test_a_blocked_by_space_item_gets_the_refresh_icon_that_requeues_it_when_room_appears(env):
    from PySide6.QtWidgets import QApplication

    from fstk.ui.queue_panel import QueuePanel
    from fstk.workflow.queue import BLOCKED

    QApplication.instance() or QApplication([])
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    calls = []

    def recheck():
        calls.append(1)
        it = store.items[0]
        if len(calls) == 1:                                    # still no room: the fresh numbers
            it.detail = "download: SPACE FAIL | target=D:\\ | free=1.0 GiB"
            return [{"item": it.id, "episode": it.episode, "kind": it.kind, "ok": False, "text": it.detail}]
        store.retry(it.id)                                     # room now
        return [{"item": it.id, "episode": it.episode, "kind": it.kind, "ok": True,
                 "text": "enough space now: waiting in the queue again"}]

    panel = QueuePanel(runner, current_episode=lambda: "DS9:S01E20", episodes=lambda: list(EPS),
                       recheck_space=recheck)
    panel.refresh()
    assert panel.space_refresh.isHidden()                      # nothing blocked, nothing short: no icon
    it = store.add("DS9:S01E20", "intake")
    it.status, it.detail = BLOCKED, "download: SPACE FAIL | target=D:\\ | free=0.0 GiB"
    store.save()
    panel.refresh()
    assert not panel.space_refresh.isHidden() and panel.space_refresh.toolTip()
    panel.space_refresh.click()
    assert len(calls) == 1 and it.status == BLOCKED and "free=1.0 GiB" in panel.table.item(0, 5).text()
    assert "e-checked: S01E20 Intake" in panel.space_line.text()
    panel.space_refresh.click()
    assert it.status == QUEUED and "enough space now" in panel.space_line.text()
    panel.refresh()
    assert panel.space_refresh.isHidden()                      # nothing blocked any more
    runner.shutdown(5)


def test_the_refresh_icon_also_shows_when_the_forecast_says_space_is_short(env):
    from types import SimpleNamespace

    from PySide6.QtWidgets import QApplication

    from fstk.ui.queue_panel import QueuePanel

    QApplication.instance() or QApplication([])
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    state = {"short": True}
    store.add("DS9:S01E20", "intake")
    store.add("DS9:S01E21", "intake")
    fc = lambda: SimpleNamespace(line=lambda: "Space for the waiting work: Z:\\: short", short=state["short"])  # noqa: E731
    panel = QueuePanel(runner, current_episode=lambda: "DS9:S01E20", episodes=lambda: list(EPS), forecast=fc,
                       recheck_space=lambda: [])
    panel.refresh()
    assert not panel.space_refresh.isHidden()
    state["short"] = False
    panel._space_key = None
    panel.refresh()
    assert panel.space_refresh.isHidden()
    panel.space_refresh.click()                                # no item blocked: says so, does nothing else
    assert "no item is blocked by disk space" in panel.space_line.text()
    runner.shutdown(5)


# ---- downloads are limited by disk space, not by max_active (owner 2026-12-01) ---------------------------
class _Alive:
    def is_alive(self):
        return True


class _Eng:
    def __init__(self, download_status=None):
        self.state = {"steps": ({"download": {"status": download_status}} if download_status else {})}


def _active_runner(tmp_path, items):
    """A runner whose ``active`` holds the given (kind, engine) pairs as running items."""
    store = QueueStore(tmp_path / "queue.json")
    eps = ["DS9:S01E20", "DS9:S01E21", "DS9:S01E22", "DS9:S01E23"]
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None, max_active=1)
    ids = []
    for ep, (kind, eng) in zip(eps, items, strict=False):
        it = store.add(ep, kind)
        it.status = "running"
        runner.active[it.id] = (_Alive(), eng)
        ids.append(it.id)
    return runner, store, ids


def test_an_intake_still_downloading_does_not_take_a_place(tmp_path):
    runner, _, ids = _active_runner(tmp_path, [("intake", _Eng("running")), ("intake", None),
                                               ("intake", _Eng("passed")), ("delivery", _Eng())])
    assert [runner.downloading(i) for i in ids] == [True, True, False, False]
    assert runner.slots_used() == 2          # the finished download and the delivery


def test_an_intake_whose_run_has_just_begun_is_downloading(tmp_path):
    """CI on Windows 2026-12-27: before the engine had read its steps, the download counted as over, and the next one to
    the same drive began beside it."""
    begun = _Eng()
    begun.state = {}
    runner, store, ids = _active_runner(tmp_path, [("intake", begun)])
    assert runner.downloading(ids[0]) and runner.slots_used() == 0
    runner.download_queues = lambda ep: ("drive", "E")
    assert "is downloaded" in runner.download_wait(store.add("DS9:S01E21", "intake"))


def test_an_intake_without_a_download_step_counts(tmp_path):
    runner, _, ids = _active_runner(tmp_path, [("intake", _Eng())])
    assert not runner.downloading(ids[0]) and runner.slots_used() == 1


def test_a_full_queue_still_starts_a_download_but_not_a_delivery(tmp_path, monkeypatch):
    runner, store, _ = _active_runner(tmp_path, [("delivery", _Eng())])      # max_active=1: full
    dl = store.add("DS9:S01E21", "intake")
    dv = store.add("DS9:S01E22", "delivery")
    store.running = True
    started = []
    monkeypatch.setattr(runner, "_run_item", lambda it: started.append(it.id))
    runner._dispatch()
    assert started == [dl.id]
    assert store.get(dv.id).status == QUEUED


def test_an_old_run_whose_review_a_newer_one_took_over_leaves_the_queue(tmp_path):
    runner, store, _ = _active_runner(tmp_path, [])
    old, other, stopped = (store.add(e, "delivery") for e in ("DS9:S01E02", "DS9:S01E15", "DS9:S02E04"))
    for it, status in ((old, "needs-review"), (other, "needs-review"), (stopped, "stopped")):
        it.status, it.job = status, f"job-{it.episode}"
    store.save()
    told, changed = [], []
    runner.on_overtaken, runner.on_change = told.append, changed.append
    runner.drop_overtaken()                                                  # nobody to ask: nothing goes
    asked = []

    def overtaken(ep, job):
        asked.append(job)
        if ep == "DS9:S01E15":
            raise OSError("its state cannot be read")
        return True

    runner.overtaken = overtaken
    runner.drop_overtaken("DS9:S01E15")
    assert len(store.items) == 3 and asked == ["job-DS9:S01E15"]
    runner.drop_overtaken()
    assert [i.episode for i in QueueStore(store.path).items] == ["DS9:S01E15", "DS9:S02E04"]
    assert told == ["DS9:S01E02"] and changed == [old.id]


def test_an_item_waiting_for_a_place_says_so_and_not_what_it_waited_for_before(tmp_path, monkeypatch):
    """S02E04, 2026-12-30: "reporting the wrong block reason; there is a DVD selected". Both places were taken, and the reason
    from before the DVD was chosen stood there."""
    runner, store, _ = _active_runner(tmp_path, [("delivery", _Eng())])      # max_active=1: full
    monkeypatch.setattr(runner, "_start_item", lambda it: pytest.fail("there is no place"))
    waiting = store.add("DS9:S02E04", "delivery")
    dvd = {"why": "waits for you: choose its DVD"}
    runner.dvd_gate = lambda _e: dvd["why"]
    store.running = True
    runner._dispatch()
    assert store.get(waiting.id).detail == "waits for you: choose its DVD"
    dvd["why"] = ""                                                          # chosen
    changed = []
    runner.on_change = changed.append
    runner._dispatch()
    assert store.get(waiting.id).detail == "ready; starts when a running one is done: 1 episode is worked on at a time"
    assert store.get(waiting.id).status == QUEUED and QueueStore(store.path).get(waiting.id).detail.startswith("ready;")
    seen = len(changed)
    runner._dispatch()
    assert len(changed) == seen                                              # said once


def test_a_running_item_whose_next_step_waits_its_turn_reads_waiting(tmp_path):
    from fstk.workflow.queue import status_text

    store = QueueStore(tmp_path / "queue.json")
    it = store.add("DS9:S02E11", "intake")
    it.status = "running"
    assert status_text(it) == "Running"
    it.waiting_turn = True
    assert status_text(it) == "Waiting"
    it.status = "blocked"
    assert status_text(it) == "Blocked"                  # a real block still says so


def test_the_runner_marks_an_item_waiting_while_no_step_runs(tmp_path, monkeypatch):
    """The item's flag follows the engine's events: waiting for the heavy slot → waiting; a step starts → running."""
    import threading

    store = QueueStore(tmp_path / "queue.json")
    it = store.add("DS9:S02E11", "intake")
    seen: list[bool] = []
    go = threading.Event()

    class Eng:
        def __init__(self, plan_path, on_event, position):
            self.on_event, self.state, self.job, self.priority = on_event, {"steps": {}}, "intake-x", 0

        def run(self):
            self.on_event({"kind": "step-waiting", "step": "efm", "detail": "waiting for X (one heavy job at a time)"})
            seen.append(it.waiting_turn)
            self.on_event({"kind": "step-start", "step": "efm"})
            seen.append(it.waiting_turn)
            go.set()
            return {"steps": {"efm": {"status": "passed"}}}

    import json

    from fstk.workflow.engine import PLAN_SCHEMA

    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": "DS9:S02E11", "job": "intake-x",
                                "steps": [{"id": "efm", "stage": "efm-decode", "after": [], "params": {}}]}))
    runner = QueueRunner(store, planner=lambda e, k: plan, engine_factory=Eng)
    runner.active[it.id] = (threading.current_thread(), None)       # as the dispatcher registers it
    runner._run_item(it)
    assert seen[:2] == [True, False], seen


def test_the_queue_tab_shows_a_run_waiting_its_turn_as_waiting(tmp_path):
    from PySide6.QtWidgets import QApplication

    from fstk.ui.queue_panel import QueuePanel

    QApplication.instance() or QApplication([])
    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None)
    a, b = store.add("DS9:S02E12", "delivery"), store.add("DS9:S02E11", "intake")
    a.status = b.status = "running"
    b.waiting_turn, b.step = True, "efm-decode: waiting for DS9:S02E12 encode (one heavy job at a time)"
    panel = QueuePanel(runner, current_episode=lambda: "DS9:S02E12", episodes=lambda: ["DS9:S02E11", "DS9:S02E12"])
    panel.refresh()
    assert panel.table.item(0, 3).text() == "Running" and panel.table.item(1, 3).text() == "Waiting"
    assert "1 running" in panel.summary.text() and "1 waiting" in panel.summary.text()


def test_while_a_restart_waits_only_downloads_start_and_they_do_not_hold_it_up(tmp_path, monkeypatch):
    """Owner 2026-12-02: "The S01E16 download shouldn't be waiting to start" (a restart was waiting for a stack
    render). An intake starts (once) for its download; a delivery waits; a running download does not keep the app
    from restarting (it resumes from what is on disk)."""
    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None, max_active=2)
    dl = store.add("DS9:S01E16", "intake")
    dv = store.add("DS9:S02E15", "delivery")
    store.running = True
    runner.wind_down()
    started = []
    monkeypatch.setattr(runner, "_run_item", lambda it: started.append(it.id))
    runner._dispatch()
    assert started == [dl.id] and store.get(dv.id).status == QUEUED
    runner.active.clear()
    store.get(dl.id).status, store.get(dl.id).job = QUEUED, "intake-a"
    runner._note_download(store.get(dl.id), {"steps": {"download": {"status": "passed"}}})
    runner._dispatch()                                   # its download is done: not started again
    assert started == [dl.id] and runner.restart_hold(dl) == "held"

    class Alive:
        def is_alive(self):
            return True

    class Eng:
        def __init__(self):
            import threading

            self.state = {"steps": {"download": {"status": "running"}}}
            self.wind_down = threading.Event()

    runner.active[dl.id] = (Alive(), Eng())
    assert runner.busy() and not runner.busy(ignore_downloads=True)
    runner.resume_new()
    assert runner.restart_hold(dl) == ""


@pytest.mark.parametrize("ended", ["cancelled", "blocked", "failed", "interrupted"])
def test_a_download_that_ended_early_starts_again_while_a_restart_waits(tmp_path, monkeypatch, ended):
    """Owner 2026-12-23: "downloads don't stop and wait for an update before beginning". An item could start only
    once while a restart waited, so a download stopped (or blocked, or cut off) and added again sat in "Waiting for
    restart" behind an encode."""
    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None)
    dl, _ = store.add_plan("DS9:S02E04", "a.plan.json", "intake-a")
    store.running = True
    runner.wind_down()
    started = []
    from fstk.workflow.engine import HEAVY

    def run(it):
        started.append(it.id)
        HEAVY.arrive(it.job)                             # as every real run does, or later runs would wait for it

    monkeypatch.setattr(runner, "_run_item", run)
    runner._dispatch()
    runner.active.clear()
    state = {"steps": {"download": {"status": ended}, "inventory": {"status": "interrupted" if ended == "interrupted" else "blocked"}}}
    dl.status, dl.detail = outcome(state, ended == "cancelled")
    runner._note_download(dl, state)
    if ended == "interrupted":                           # it put itself back in the queue: tried again a little later
        runner._dispatch()
        assert started == [dl.id] and runner.restart_hold(dl) == ""
        runner._held_retry[dl.id] = 0.0
    else:
        again, new = store.add_plan("DS9:S02E04", "a.plan.json", "intake-a")
        assert new and again is dl
    runner._dispatch()
    assert started == [dl.id, dl.id]


def test_a_held_item_reads_waiting_for_restart_and_start_anyway_lets_it_run(tmp_path, monkeypatch):
    """Owner 2026-12-02: say clearly that items wait for a restart, and offer to start one anyway; the restart then
    waits until that item has finished."""
    from PySide6.QtWidgets import QApplication

    from fstk.ui.queue_panel import QueuePanel

    QApplication.instance() or QApplication([])
    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None, max_active=2)
    dv = store.add("DS9:S02E15", "delivery")
    store.running = True
    runner.wind_down()
    assert runner.restart_hold(dv) == "held"
    panel = QueuePanel(runner, current_episode=lambda: "DS9:S02E15", episodes=lambda: ["DS9:S02E15"])
    panel.refresh()
    assert panel.table.item(0, 3).text() == "Paused for app update"
    assert "paused while the app updates itself" in panel.table.item(0, 5).text()
    assert "restart into a newer version is waiting" in panel.summary.text()
    panel.table.selectRow(0)
    assert not panel.buttons["anyway"].isHidden() and panel.buttons["anyway"].isEnabled()
    started = []
    monkeypatch.setattr(runner, "_run_item", lambda it: started.append(it.id))
    panel.buttons["anyway"].click()
    assert runner.restart_hold(dv) == ""
    runner._dispatch()
    assert started == [dv.id]

    class Alive:
        def is_alive(self):
            return True

    runner.active[dv.id] = (Alive(), None)
    assert runner.busy(ignore_downloads=True)          # the restart waits for it
    runner.resume_new()
    panel.refresh()
    assert panel.buttons["anyway"].isHidden()


def test_start_anyway_lets_a_running_item_carry_on_past_its_step(tmp_path):
    import threading

    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None)
    it = store.add("DS9:S02E14", "delivery")
    it.status = "running"

    class Alive:
        def is_alive(self):
            return True

    class Eng:
        def __init__(self):
            self.state = {"steps": {}}
            self.wind_down = threading.Event()

    eng = Eng()
    runner.active[it.id] = (Alive(), eng)
    runner.wind_down()
    assert eng.wind_down.is_set() and runner.restart_hold(it) == "last-step"
    runner.start_despite_restart(it.id)
    assert not eng.wind_down.is_set() and runner.restart_hold(it) == ""
    runner.wind_down()                                   # a second update arriving does not stop it again
    assert not eng.wind_down.is_set()


def test_items_of_an_episode_whose_media_are_still_coming_wait_and_start_once_they_are_here(env):
    """Legion 2026-12-02: a taken-over episode's intake must not plan an Archive download of captures that are on
    their way from the other machine; it waits, says why, and starts by itself when they are here."""
    from fstk.workflow.queue import MEDIA_WAIT, status_text

    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    waiting = store.add("DS9:S01E20", "intake")
    other = store.add("DS9:S01E21", "intake")
    coming = {"DS9:S01E20": MEDIA_WAIT + " from PC"}
    runner = make_runner(env, store)
    runner.media_gate = lambda ep: coming.get(ep, "")
    runner.start()
    assert wait_for(lambda: other.status == DONE)
    assert waiting.status == QUEUED and waiting.detail == MEDIA_WAIT + " from PC"
    assert status_text(waiting) == "Waiting for media"
    coming.clear()
    runner.regate("DS9:S01E20")
    assert wait_for(lambda: waiting.status == DONE)
    runner.stop()
    runner.shutdown(5)


def test_a_failing_media_check_never_holds_work_back(env):
    prof, tmp = env
    runner = make_runner(env, QueueStore(tmp / "queue.json"))

    def broken(ep):
        raise OSError("share gone")

    runner.media_gate = broken
    assert runner.gate("DS9:S01E20") == ""


# ---- a run stuck in its start (Legion 2026-12-03: S02E15 never got past its tool checks after a restart) -------
class _StartingEng(_Eng):
    def __init__(self, phase, since, job="delivery-ds9-s01e20-x"):
        super().__init__()
        self.phase, self.phase_since, self.job, self.thread_id = phase, since, job, None


def test_a_run_stuck_in_its_start_is_reported_once_and_stops_holding_others_back(tmp_path, caplog):
    from fstk.workflow.engine import HEAVY
    from fstk.workflow.queue import STARTUP_STALL_S

    eng = _StartingEng("recording tool versions", 1000.0)
    runner, store, (item_id,) = _active_runner(tmp_path, [("delivery", eng)])
    HEAVY.expect(eng.job, 0)
    try:
        assert runner.check_stalls(now=1000.0 + STARTUP_STALL_S - 1) == []      # a slow start is not stuck yet
        assert runner.busy()
        with caplog.at_level("WARNING", logger="fstk.queue"):
            assert runner.check_stalls(now=1000.0 + STARTUP_STALL_S + 1) == [item_id]
        assert "stuck while starting: recording tool versions" in caplog.text
        assert eng.job not in HEAVY._expected                                   # others may take the heavy slot
        assert not runner.busy()                                                # a waiting restart is not held up
        assert store.get(item_id).detail.startswith("stuck while starting (recording tool versions)")
        assert runner.check_stalls(now=1000.0 + 10 * STARTUP_STALL_S) == []     # reported once
        eng.phase = "verifying"                                                 # it got going after all
        runner.check_stalls(now=1000.0 + 11 * STARTUP_STALL_S)
        assert runner.busy() and store.get(item_id).detail == ""
    finally:
        HEAVY.arrive(eng.job)


def test_verifying_and_running_are_never_called_stuck(tmp_path):
    from fstk.workflow.queue import STARTUP_STALL_S

    runner, _store, _ids = _active_runner(tmp_path, [("delivery", _StartingEng("verifying", 0.0)),
                                                      ("intake", _StartingEng("running", 0.0, job="i"))])
    assert runner.check_stalls(now=100 * STARTUP_STALL_S) == []


def test_the_stuck_report_names_where_the_thread_waits(tmp_path, caplog):
    import threading

    from fstk.workflow.queue import STARTUP_STALL_S

    release = threading.Event()

    def stuck_somewhere_recognisable():
        release.wait(30)

    t = threading.Thread(target=stuck_somewhere_recognisable, daemon=True)
    t.start()
    eng = _StartingEng("taking the job lock", 0.0)
    eng.thread_id = t.ident
    runner, _store, _ids = _active_runner(tmp_path, [("delivery", eng)])
    try:
        with caplog.at_level("WARNING", logger="fstk.queue"):
            runner.check_stalls(now=STARTUP_STALL_S + 1)
        assert "stuck_somewhere_recognisable" in caplog.text
    finally:
        release.set()


def test_a_new_delivery_takes_the_place_of_the_one_waiting_for_the_person(tmp_path):
    """Legion 2026-12-15: S04E03's first delivery stopped at "Programme start" (needs review); choosing the start in
    Reviews queued a new delivery that ran to QC, and the old one stayed "needs review", so the Progress tab showed
    it while Reviews showed the new one's A/V check. A new job of the same work replaces the ones waiting for review."""
    from fstk.workflow.queue import QUEUED, REVIEW

    store = QueueStore(tmp_path / "queue.json")
    old, _ = store.add_plan("DS9:S04E03", tmp_path / "a.plan.json", "delivery-ds9-s04e03-20261215t043851")
    other, _ = store.add_plan("DS9:S04E04", tmp_path / "b.plan.json", "delivery-ds9-s04e04-20261215t043800")
    intake, _ = store.add_plan("DS9:S04E03", tmp_path / "i.plan.json", "intake-ds9-s04e03-20261212t004612")
    for it in (old, other, intake):
        it.status = REVIEW
    store.save()
    new, created = store.add_plan("DS9:S04E03", tmp_path / "c.plan.json", "delivery-ds9-s04e03-20261215t052335")
    assert created and new.status == QUEUED
    ids = [i.id for i in QueueStore(tmp_path / "queue.json").items]
    assert old.id not in ids                                  # the superseded delivery left the queue
    assert other.id in ids and intake.id in ids               # another episode, other work: kept


def test_the_episode_speaks_through_its_newest_waiting_item(tmp_path):
    """A queue saved before CP224 can hold two stopped deliveries of one episode: the newest one speaks for it."""
    from types import SimpleNamespace

    from fstk.ui.services import Services
    from fstk.workflow.queue import Item

    a = Item("a", "DS9:S04E03", "delivery", plan="a", job="delivery-ds9-s04e03-1", added_utc="2026-12-15T04:38:50")
    b = Item("b", "DS9:S04E03", "delivery", plan="b", job="delivery-ds9-s04e03-2", added_utc="2026-12-15T05:23:35")
    a.status = b.status = "needs-review"
    store = SimpleNamespace(items=[a, b], sync=lambda: None)
    svc = SimpleNamespace(queue_store=lambda: store)
    assert Services.queue_item(svc, "DS9:S04E03").id == "b"


def test_an_item_that_stops_after_the_closing_window_gave_up_waiting_resumes_next_time(env):
    """Flex 2026-12-17: downloads stuck on a lost connection stopped 13 s to 2 min after the window closed for a
    restart, after ``shutdown`` had already put stopped items back in the queue; they stayed "stopped" and the new
    window found nothing to resume. Now an item that stops while the queue is shutting down waits again."""
    import threading

    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    release = threading.Event()

    class Slow:
        state_path = tmp / "none.json"

        def __init__(self):
            self.cancel = threading.Event()

        def run(self):
            release.wait(10)                              # stuck in a network read until its timeout
            return {"steps": {"download": {"status": "cancelled"}}}

    plan = tmp / "p.plan.json"
    plan.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": EPS[0], "job": "intake-x",
                                "steps": [{"id": "download", "stage": "t-compute", "params": {}, "after": []}]}))
    runner = QueueRunner(store, planner=lambda e, k: plan, engine_factory=lambda *a: Slow(), poll=0.05)
    it = store.add(EPS[0], "intake")
    runner.start()
    assert wait_for(lambda: store.get(it.id).status == "running")
    assert runner.shutdown(0.2) is False                  # the window closes without waiting longer
    release.set()
    assert wait_for(lambda: not any(t.is_alive() for t, _ in runner.active.values()))
    store.sync()
    assert store.get(it.id).status == QUEUED and "resumes" in store.get(it.id).detail


def test_a_blocked_item_gives_way_to_newer_work_of_its_kind(tmp_path):
    """Minty 2026-12-21: S01E19's intake blocked for space; the captures were then added from their folder and the new
    intake ran, but the queue went on showing the blocked one."""
    from fstk.workflow.queue import BLOCKED, FAILED, QueueStore

    store = QueueStore(tmp_path / "queue.json")
    old, _ = store.add_plan("DS9:S01E19", tmp_path / "a.json", "intake-ds9-s01e19-20261222t051222")
    other, _ = store.add_plan("DS9:S01E20", tmp_path / "b.json", "intake-ds9-s01e20-20261222t051222")
    old.status = other.status = BLOCKED
    old.added_utc = "2026-12-22T05:55:00+00:00"
    store.save()
    before = (tmp_path / "queue.json").read_text()
    new, made = store.add_plan("DS9:S01E19", tmp_path / "c.json", "intake-ds9-s01e19-20261222t060745")
    assert made and [i.id for i in store.items] == [other.id, new.id]
    # a queue saved with both (before CP283) is put right when it is read
    import json

    doc = json.loads(before)
    doc["items"].append({**new.to_dict(), "added_utc": "2026-12-22T06:07:00+00:00"})
    (tmp_path / "queue2.json").write_text(json.dumps(doc))
    again = QueueStore(tmp_path / "queue2.json")
    assert [i.id for i in again.items] == [other.id, new.id]
    again.save()
    assert len(json.loads((tmp_path / "queue2.json").read_text())["items"]) == 2
    new.status = FAILED                                              # a failed one stays: it can be restarted
    store.add_plan("DS9:S01E19", tmp_path / "d.json", "intake-ds9-s01e19-20261222t070000")
    assert new in store.items


def test_one_episode_downloads_at_a_time_unless_started_anyway(tmp_path, monkeypatch):
    """ADR 0035 (owner 2026-12-24, S3). An intake with nothing to download is never held, nor is a finished-file run."""
    import threading

    from fstk.workflow.queue import ONE_AT_A_TIME, RUNNING

    store = QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None, max_active=3)
    first, second, third = (store.add(e, "intake") for e in ("DS9:S02E04", "DS9:S02E09", "DS9:S02E10"))
    local, deliver = store.add("DS9:S02E11", "intake"), store.add("DS9:S01E01", "delivery")
    runner.download_queues = lambda ep: None if ep == "DS9:S02E11" else ONE_AT_A_TIME   # its captures are in a local folder
    store.running = True
    started, over = [], threading.Event()

    def run(it):
        started.append(it.episode)
        over.wait(10)

    monkeypatch.setattr(runner, "_run_item", run)
    runner._dispatch()
    assert sorted(started) == ["DS9:S01E01", "DS9:S02E04", "DS9:S02E11"]
    assert store.get(second.id).detail == "waits until DS9:S02E04 is downloaded: one episode at a time"
    assert store.get(second.id).status == QUEUED and store.get(first.id).status == RUNNING
    runner.start_beside(third.id)
    runner._dispatch()
    assert "DS9:S02E10" in started and "DS9:S02E09" not in started
    assert local and deliver
    monkeypatch.setattr(runner, "downloading", lambda i: False)         # their downloads are done, the runs go on
    runner._dispatch()
    assert store.get(second.id).status == RUNNING or runner.slots_used() >= runner.max_active
    over.set()


def test_downloads_run_together_also_where_the_old_default_was_saved(tmp_path):
    """Owner 2026-12-25: "get rid of the one download at a time default rule"."""
    from types import SimpleNamespace

    from fstk.ui.services import Services

    svc = SimpleNamespace(APP_PREFS=Services.APP_PREFS, RETIRED_PREFS=Services.RETIRED_PREFS,
                          profile=SimpleNamespace(ui={"one_download": True, "downloads_in_turn": True, "auto_share": True}))
    prefs = Services.app_prefs(svc)
    assert prefs["download_turns"] == "drive" and prefs["auto_share"] is True
    assert set(prefs) == set(Services.APP_PREFS)                      # so that the next Settings save is not refused


def test_what_a_download_takes_turns_on(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from fstk.ui.services import Services
    from fstk.workflow import engine
    from fstk.workflow.queue import ONE_AT_A_TIME
    from fstk.workspace import drivekind

    doc, state, prefs, asked = {"archive_item": "x"}, {}, {"download_turns": "drive"}, []
    svc = SimpleNamespace(app_prefs=lambda: prefs, jobs=lambda ep: ["delivery-1", "intake-1", "intake-2"], _drives={},
                          profile=SimpleNamespace(episode_downloads=lambda ep, src: tmp_path / ep.code),
                          workspace=lambda ep: SimpleNamespace(store=SimpleNamespace(load=lambda: SimpleNamespace(
                              doc={"sources": doc}))),
                          job_state=lambda ep, job: state[job])
    monkeypatch.setattr(engine, "capture_drive", lambda prof, ep, src: asked.append(str(ep)) or "E")
    kinds = {}
    monkeypatch.setattr(drivekind, "kind", lambda folder: kinds.get(folder.replace("\\", "/").rsplit("/", 1)[-1], "hdd"))
    state.update({"intake-1": {"steps": {"download": {"status": "passed"}}},
                  "intake-2": {"steps": {"download": {"status": "interrupted"}}}})
    assert Services.download_queues(svc, "DS9:S02E04") == Services.download_queues(svc, "DS9:S02E05") == ("drive", "E")
    Services.download_queues(svc, "DS9:S02E04")
    assert asked == ["DS9:S02E04", "DS9:S02E05"]                    # each folder's drive once: a busy one is slow
    kinds.update(S02E06="ssd", S02E07="")
    assert Services.download_queues(svc, "DS9:S02E06") is None                       # an SSD: beside any other
    assert Services.download_queues(svc, "DS9:S02E07") == ("drive", "E")             # it does not say: as a hard disk
    prefs["download_turns"] = "one"
    assert Services.download_queues(svc, "DS9:S02E04") == Services.download_queues(svc, "DS9:S02E06") == ONE_AT_A_TIME
    state["intake-2"]["steps"]["download"]["status"] = "passed"      # nothing left to fetch: waits for nobody
    assert Services.download_queues(svc, "DS9:S02E04") is None
    state["intake-2"]["steps"]["download"]["status"] = "interrupted"
    prefs["download_turns"] = "all"
    assert Services.download_queues(svc, "DS9:S02E04") is None
    prefs["download_turns"] = "drive"
    doc.clear()
    assert Services.download_queues(svc, "DS9:S02E04") is None


def test_part_two_is_combined_ahead_and_then_both_run_in_order(env):
    """ADR 0038, with real runs: Part I stops after its first step, Part II does its own, and when nobody takes them
    Part I finishes before Part II goes on."""
    _prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    store.pair_resolver = lambda ep: list(EPS)
    runner = make_runner(env, store)

    def planner(episode, kind):
        job = f"delivery-{episode[-2:]}"
        path = tmp / f"{job}.plan.json"
        path.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": episode, "job": job, "steps": [
            {"id": "a", "stage": "t-compute", "params": {}, "after": []},
            {"id": "b", "stage": "t-compute", "params": {}, "after": ["a"]}]}))
        return path

    order, combined = [], set()

    def leave(episode, _stage):
        if episode in combined:
            return False
        combined.add(episode)
        if episode == EPS[0]:
            store.ahead.add(EPS[1])
        else:
            store.ahead.discard(EPS[1])
        return True

    runner.planner, runner.leave_after = planner, leave
    runner.share_gate = lambda ep, kind: "waits while Part II is combined" if store.ahead and ep == EPS[0] else ""
    runner.on_event = lambda item, ev: order.append((store.get(item).episode, ev["step"])) \
        if ev.get("kind") == "step-passed" else None
    store.add(EPS[0], "delivery")
    runner.start()
    assert wait_for(lambda: all(i.status == DONE for i in store.items)), [(i.status, i.detail) for i in store.items]
    assert order == [(EPS[0], "a"), (EPS[1], "a"), (EPS[0], "b"), (EPS[1], "b")]
    runner.stop()


def test_a_run_that_goes_to_another_computer_ends_right_after_that_step(env):
    """ADR 0036: asked as the step passes, before the next one starts; the item then waits, and does not start here
    again while it is on its way."""
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)

    def planner(episode, kind):
        path = tmp / "delivery-x.plan.json"
        path.write_text(json.dumps({"schema": PLAN_SCHEMA, "episode": episode, "job": "delivery-x", "steps": [
            {"id": "a", "stage": "t-compute", "params": {}, "after": []},
            {"id": "b", "stage": "t-compute", "params": {}, "after": ["a"]}]}))
        return path

    runner.planner = planner
    asked, away = [], {"on": False}

    def leave(episode, stage):
        asked.append((episode, stage))
        away["on"] = True
        return True

    runner.leave_after, runner.share_gate = leave, lambda ep, kind: "goes to the Mac" if away["on"] else ""
    it = store.add(EPS[0], "delivery")
    runner.start()
    assert wait_for(lambda: store.get(it.id).detail == "goes to the Mac")
    steps = json.loads((EpisodeWorkspace(prof, EpisodeId.parse(EPS[0])).state_dir / "plans" / "delivery-x" /
                        "state.json").read_text())["steps"]
    assert asked == [(EPS[0], "t-compute")] and steps["a"]["status"] == "passed"
    assert steps["b"]["status"] == "interrupted" and store.get(it.id).status == QUEUED
    away["on"], runner.leave_after = False, None                       # nobody took it: it carries on here
    assert wait_for(lambda: store.get(it.id).status == DONE)
    runner.stop()


def test_an_intake_with_nothing_to_do_lets_the_rest_go_on(env):
    """Legion 2026-12-26: S01E03 came combined from the Flex; an intake added for it wanted to download it all again and
    waited for another download, and its finished file behind it."""
    prof, tmp = env
    store = QueueStore(tmp / "queue.json")
    runner = make_runner(env, store)
    runner.download_queues = lambda ep: "one drive"
    runner.nothing_to_do = lambda ep: "nothing left to do: its captures came here combined" if ep == "DS9:S01E21" else ""
    first, second = store.add("DS9:S01E21", "intake"), store.add("DS9:S01E21", "delivery")
    planned = []
    real = runner.planner
    runner.planner = lambda ep, kind: planned.append((ep, kind)) or real(ep, kind)
    runner.start()
    assert wait_for(lambda: second.status == DONE)
    assert first.status == DONE and "came here combined" in first.detail and planned == [("DS9:S01E21", "delivery")]
    runner.shutdown(5)

"""ADR 0042 (owner 2026-12-25): "Download and prepare" ends with the combined picture, and the episode goes on by itself:
on a faster computer that is free, or in the queue here."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fstk.manifest.model import Manifest
from fstk.manifest.store import ManifestStore
from fstk.ui.services import Services
from fstk.workflow.engine import Engine
from fstk.workflow.plans import delivery_plan, intake_plan
from fstk.workspace.capture_release import captures_needed
from tests.integration.test_auto_share import H, Window, two  # noqa: F401
from tests.integration.test_direct_transfer import setup  # noqa: F401
from tests.integration.test_shared_workspace import EP
from tests.unit.test_stack_stages import EP as DS9
from tests.unit.test_stack_stages import FRAMES, REF, FakeFF, FakeOrc, env, run  # noqa: F401

PREPARED = {"job": "intake-1", "steps": {s: {"stage": s, "status": "passed"} for s in ("capture-inventory", "stack-render")}}


# ------------------------------------------------------------------ what the two runs do
def test_the_first_part_ends_with_the_combined_picture():
    """Combining is the very last step: what a faster computer needs to do it is ready before it (ADR 0043)."""
    steps = {s["id"]: s for s in intake_plan(DS9, download=True)["steps"]}
    assert list(steps) == ["download", "inventory", "stack-reference", "efm-decode", "efm-select", "stack-render"]
    assert steps["stack-render"]["after"] == ["efm-select"] and steps["efm-select"]["after"] == ["stack-reference", "efm-decode"]
    quiet = {s["id"]: s for s in intake_plan(DS9, download=True, include_efm=False)["steps"]}
    assert quiet["stack-render"]["after"] == ["stack-reference"]
    assert "stack-render" not in [s["id"] for s in intake_plan(DS9, download=True, include_stack_reference=False)["steps"]]


class Counted(FakeOrc):
    def __init__(self):
        super().__init__()
        self.renders = []

    def process_project(self, project, **kw):
        self.renders.append(Path(project).read_text())
        return super().process_project(project, **kw)


class Untouched(FakeFF):
    def packet_index(self, path, cancel=None):
        raise AssertionError("the master was made and checked by the first part: it is not read again")


def _combine(env, job, *, setting=False, orc=None):  # noqa: F811
    render = next(s for s in intake_plan(DS9, download=False, include_efm=False, dropouts_every_episode=setting)["steps"]
                  if s["stage"] == "stack-render")
    orc = orc or Counted()
    state = run(env, [{**REF, "id": "stack-reference"}, render], job, orc=orc, ffmpeg=FakeFF())
    assert {s["status"] for s in state["steps"].values()} == {"passed"}, state["steps"]
    return orc


@pytest.mark.parametrize("setting", [False, True])
def test_the_second_part_takes_the_master_over_without_reading_it(env, setting):  # noqa: F811
    prof, ws, ledger = env
    orc = _combine(env, "intake-1", setting=setting)
    assert len(orc.renders) == 1 and ("stage: dropout_correct" in orc.renders[0]) is setting
    with ws.store.transaction(by="t", reason="t") as m:
        m.set("mode.dvd_reference_available", False, by="t", note="t")
    for job in ("delivery-1", "delivery-2"):                        # the second takes it over from the first
        plan = delivery_plan(ws.store.load(), job=job, dropouts_every_episode=setting)
        plan["steps"] = [s for s in plan["steps"] if s["id"] == "stack-render"]
        state = Engine(prof, plan, actor="op", ledger=ledger,
                       tool_overrides={"orc": FakeOrc(), "ffmpeg": Untouched()}).run()
        step = state["steps"]["stack-render"]
        assert step["status"] == "passed" and step["carried_from"] == "intake-1"


def test_a_master_made_from_other_captures_is_made_again(env):  # noqa: F811
    """A capture was added and the master has as many frames as before: it was reused, without the new capture in it."""
    prof, ws, _ledger = env
    _combine(env, "intake-1")
    master = prof.root("prores", DS9) / "S01E20-stack-master.mkv"
    master.write_bytes(b"from three captures")
    folder = prof.episode_downloads(DS9, ws.store.load().doc["sources"])
    for end in (".tbc", ".tbc.json"):
        (folder / f"DS9-S01E20-In the Hands of the Prophets-P9{end}").write_text("{}")
    with ws.store.transaction(by="t", reason="one more") as m:
        m.set_sources({**m.doc["sources"], "captures": [*m.doc["sources"]["captures"], {"label": "P9", "files": {}}]})
    assert len(_combine(env, "intake-2").renders) == 1
    assert master.with_name("S01E20-stack-master.other-captures.mkv").read_bytes() == b"from three captures"
    assert _combine(env, "intake-3").renders == []                                  # and that one is kept


def test_prepared_means_combined(env):  # noqa: F811
    prof, ws, _ledger = env
    svc = Services(prof)
    run(env, [{**REF, "id": "stack-reference"}], "intake-1", orc=FakeOrc())
    assert svc.intake_done(DS9)                                 # prepared by an older version: the second part combines it
    state = ws.job_dir("intake-1") / "state.json"
    doc = json.loads(state.read_text())
    doc["steps"]["stack-render"] = {"stage": "stack-render", "status": "interrupted"}
    state.write_text(json.dumps(doc))
    assert not svc.intake_done(DS9) and not svc.prepared(DS9) and not svc.combined_here(DS9)
    _combine(env, "intake-2")
    assert svc.intake_done(DS9) and svc.prepared(DS9) and svc.combined_here(DS9)


def test_captures_with_analog_sound_are_still_needed_after_combining(env):  # noqa: F811
    _prof, ws, _ledger = env
    _combine(env, "intake-1")
    assert captures_needed(ws.store.load(), master_present=True) is None
    with ws.store.transaction(by="t", reason="analog") as m:
        m.doc["sources"]["captures"][0]["files"] = {"analogue": {"name": "x.pcm"}}
    assert "analog sound" in captures_needed(ws.store.load(), master_present=True)
    with ws.store.transaction(by="t", reason="a DVD: its sound is not used") as m:
        m.set("mode.dvd_reference_available", True, by="t", note="t")
    assert captures_needed(ws.store.load(), master_present=True) is None


# ------------------------------------------------------------------ and then it goes on by itself
@pytest.fixture
def done(two, monkeypatch, tmp_path):  # noqa: F811
    """Two computers; on the slower one an episode whose first part has just ended."""
    a, b = two
    folder = a.services.workspace(EP).job_dir("intake-1")
    folder.mkdir(parents=True)
    (folder / "state.json").write_text(json.dumps(PREPARED))
    (folder / "plan.json").write_text(json.dumps({"steps": [{"id": s, "stage": s} for s in PREPARED["steps"]]}))
    with a.services.workspace(EP).store.transaction(by="t", reason="t") as m:
        m.set("mode.dvd_reference_available", False, by="t", note="t")
    monkeypatch.setattr("fstk.ui.auto_share.load_async", lambda work, then, parent: then(work()))
    a.started = []
    monkeypatch.setattr(a.queue_runner, "start", lambda: a.started.append(1))
    a.queue_runner.store.running = True
    return a, b


def _queue(w):
    return [(i.episode, i.kind) for i in w.queue_runner.store.items]


def test_a_free_faster_computer_gets_the_master_but_not_the_captures(done, qtbot):
    a, b = done
    a.auto.prepared(str(EP))
    assert _queue(a) == [(str(EP), "delivery")] and a.started
    assert a.auto.gate(str(EP), "delivery").startswith("looking whether")   # the queue asks before it starts it
    qtbot.waitUntil(lambda: a.services.handoff_record(EP) is not None, timeout=5000)
    record = a.services.handoff_record(EP)
    sent = {r["artifact"] for r in record["media"] if r["present"] and r.get("needed", True)}
    assert "stack_master" in sent and not [k for k in sent if k.startswith("capture:")]
    assert record["auto"]["captures_gib"] == 0 and _queue(a) == []
    (offer,) = b.services.incoming_handoffs()
    assert b.auto.incoming(offer) and b.taken[0][0] == str(EP)            # (its queue: MainWindow._after_takeover)


def test_the_fastest_computer_goes_on_itself(done, qtbot):
    a, b = done
    for prof in (a, b):
        path = prof.services.profile.data_root / "timings.json"
        doc = json.loads(path.read_text())
        doc["stages"] = {s: [H if prof is a else 3 * H] for s in doc["stages"]}
        path.write_text(json.dumps(doc))
        prof.publish_machine_status()
    a.auto.prepared(str(EP))
    qtbot.waitUntil(lambda: a.auto.gate(str(EP), "delivery") == "", timeout=5000)
    assert _queue(a) == [(str(EP), "delivery")] and a.services.handoff_record(EP) is None


def test_it_waits_where_it_is_with_the_setting_off_or_the_queue_stopped(done):
    a, _b = done
    a.services.save_app_prefs({"auto_share": False})
    a.auto.prepared(str(EP))
    assert _queue(a) == []
    a.services.save_app_prefs({"auto_share": True})
    a.queue_runner.store.running = False
    a.auto.prepared(str(EP))
    assert _queue(a) == [(str(EP), "delivery")] and not a.started
    a.auto.prepared(str(EP))                                              # asked for already: not twice
    assert len(_queue(a)) == 1


def test_without_a_dvd_choice_it_asks_and_then_goes_on(done, monkeypatch):
    a, _b = done
    state = {"state": "unset"}
    monkeypatch.setattr(a.services, "dvd_status", lambda ep: state)
    a.auto.prepared(str(EP))
    assert _queue(a) == [(str(EP), "delivery")] and "Choose its DVD" in a.said[-1]    # its place, also after a restart
    assert "choose its DVD" in a.services.dvd_wait(EP) and a.auto.gate(str(EP)) == ""     # waits for that, not for a look
    state["state"] = "none"
    a.auto.dvd_chosen(str(EP))
    assert _queue(a) == [(str(EP), "delivery")] and a.services.dvd_wait(EP) == ""


def test_finished_work_is_not_replaced_by_itself(done, monkeypatch):
    a, _b = done
    monkeypatch.setattr(a.services, "may_overwrite", lambda ep: True)
    monkeypatch.setattr(a.services, "would_overwrite", lambda path: {"steps": ["encode-final"]})
    a.auto.prepared(str(EP))
    assert _queue(a) == [] and "has finished work already" in a.said[-1]


def test_two_parts_go_on_together_once_both_are_prepared(done, monkeypatch):
    a, _b = done
    other = "VOY:S01E02"
    ready = {str(EP)}
    monkeypatch.setattr("fstk.workspace.episodes.pair_of", lambda m: {"parts": [str(EP), other], "part": 1})
    monkeypatch.setattr(a.services, "prepared", lambda ep: str(ep) in ready)
    state = a.services.profile.episode_state_dir(EP.parse(other)) / "manifest"
    a.auto.prepared(str(EP))
    assert _queue(a) == [] and "the other part, is not on this computer" in a.said[-1]
    state.mkdir(parents=True)
    m = Manifest.new(EP.parse(other), title="Caretaker")
    m.set("mode.dvd_reference_available", False, by="t", note="t")
    m.set("stack.frames", 100, by="t")
    ManifestStore(state).create(m, by="t", reason="t")
    a.auto.prepared(str(EP))
    assert _queue(a) == [] and f"once {other}, the other part, is prepared too" in a.said[-1]
    ready.add(other)
    a.auto.prepared(other)
    assert [e for e, _k in _queue(a)] == [str(EP), other]


def test_an_episode_that_came_combined_is_not_sent_on(done):
    a, _b = done
    (a.services.workspace(EP).job_dir("intake-1") / "state.json").unlink()
    assert "combined already" in a.services.auto_share_offer(EP)[1][0]



@pytest.mark.gui
def test_the_window_goes_on_only_after_a_first_part_that_is_done(done, qtbot, monkeypatch):
    from fstk.ui.app import MainWindow

    a, _b = done
    w = MainWindow(a.services, actor="a")
    qtbot.addWidget(w)
    went, offered = [], []
    monkeypatch.setattr(w.auto_share, "prepared", went.append)
    monkeypatch.setattr(w, "offer_release_captures", lambda ep, passed=None: offered.append(ep))
    for kind, status in (("intake", "failed"), ("delivery", "done"), ("intake", "stopped"), ("intake", "done")):
        w._queue_finished(str(EP), kind, status, "")
    assert went == offered == [str(EP)]


# ------------------------------------------------------------------ before combining, with the captures (ADR 0043)
@pytest.fixture
def ready(done):
    """Downloaded, lined up, its sound chosen; the captures are not combined. This computer is slow at that."""
    a, b = done
    (a.services.profile.root("prores", EP) / "master.mkv").unlink()
    with a.services.workspace(EP).store.transaction(by="t", reason="lined up") as m:
        m.doc["artifacts"].pop("stack_master")
        m.set("stack.frames", 100, by="t")
        m.set("stack.reference", "L1", by="t")
    _steps(a, **{"stack-render": "pending"})
    for w, combine in ((a, 4 * H), (b, H)):
        path = w.services.profile.data_root / "timings.json"
        doc = json.loads(path.read_text())
        doc["stages"]["stack-render"] = [combine]
        path.write_text(json.dumps(doc))
        w.publish_machine_status()
    return a, b


def _steps(w, **changed):
    doc = {"job": "intake-1", "steps": {s: {"stage": s, "status": changed.get(s, "passed")}
                                        for s in ("capture-inventory", "stack-reference", "efm-select", "stack-render")}}
    (w.services.workspace(EP).job_dir("intake-1") / "state.json").write_text(json.dumps(doc))


def test_a_faster_computer_gets_the_captures_before_they_are_combined(ready):
    a, b = ready
    _steps(a, **{"stack-render": "pending", "efm-select": "running"})       # its end is announced before it is saved
    item = a.queue_runner.store.add(str(EP), "intake")
    a.queue_runner.store.add(str(EP), "delivery")                          # asked for already: it goes along
    item.status = "running"
    assert a.auto.decide(str(EP), "stack-reference") is False              # the sound is not chosen yet
    assert a.auto.decide(str(EP), "efm-select") is True, a.said
    a.look()
    assert a.services.handoff_record(EP) is None                           # its run has not ended yet
    item.status = "queued"
    assert a.auto.gate(str(EP), "intake") == "goes to MAC, which finishes it sooner"
    a.look()
    record = a.services.handoff_record(EP)
    assert record["auto"]["captures_gib"] > 0 and _queue(a) == []
    assert [r for r in record["media"] if r.get("capture") and r["present"] and r.get("needed", True)]
    (offer,) = b.services.incoming_handoffs()
    assert b.auto.incoming(offer) and b.taken and b.services.intake_done(EP)    # there it goes on with the finished file


@pytest.mark.parametrize("why", ["flag off here", "flag off there", "no room there", "not faster", "no DVD choice", "finished"])
def test_else_they_are_combined_here(ready, monkeypatch, why):
    a, b = ready
    _steps(a, **{"stack-render": "pending"})
    if why.startswith("flag off"):
        w = a if why.endswith("here") else b
        w.services.save_app_prefs({"auto_share_captures": False})
        w.publish_machine_status()
    elif why == "no room there":
        monkeypatch.setattr("fstk.workspace.auto_share.short_of_room", lambda ms, need, caps=0.0: "400 GiB needed" if caps else "")
    elif why == "not faster":
        b.jobs = ([auto_share_job()], [])
        b.publish_machine_status()
    elif why == "no DVD choice":
        with a.services.workspace(EP).store.transaction(by="t", reason="t") as m:
            m.doc["values"].pop("mode.dvd_reference_available")
    else:
        monkeypatch.setattr(a.services, "may_overwrite", lambda ep: True)
    a.queue_runner.store.add(str(EP), "intake")
    assert a.auto.decide(str(EP), "efm-select") is False
    a.look()
    assert a.services.handoff_record(EP) is None and _queue(a) == [(str(EP), "intake")]


def auto_share_job():
    from fstk.workspace.machines import Job

    return Job("DS9:S02E07", "delivery", "encode")


def test_a_first_part_waiting_for_the_heavy_step_can_still_go(ready, qtbot):
    """Nobody was free when it was lined up; meanwhile another episode is encoded here."""
    a, _b = ready
    item = a.queue_runner.store.add(str(EP), "intake")
    item.status, item.waiting_turn = "running", True
    ended = []
    a.queue_runner.end_waiting = lambda i: ended.append(i) or True
    a.look()
    assert ended == [item.id] and a.auto.going(str(EP))


def test_one_that_was_stopped_there_is_asked_about_before_it_starts_again(ready, qtbot):
    a, _b = ready
    a.queue_runner.store.add(str(EP), "intake")
    assert a.auto.gate(str(EP), "intake").startswith("looking whether")
    qtbot.waitUntil(lambda: a.services.handoff_record(EP) is not None, timeout=5000)


def test_the_run_ends_before_combining_when_it_is_sent(tmp_path, monkeypatch):
    """The real queue and engine: the captures are not touched after the answer, and the episode waits in the queue."""
    import time

    from fstk.config.profile import SCHEMA, Profile
    from fstk.core.fsio import atomic_write_json
    from fstk.workflow.engine import load_plan
    from fstk.workflow.queue import QUEUED, QueueRunner, QueueStore
    from fstk.workspace.episodes import create_from_catalog
    from tests.integration import test_early_work as early
    from tests.integration.test_archive_http import Server

    (tmp_path / "dl").mkdir()
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "sources": {"downloads_root": str(tmp_path / "dl")},
                              "limits": {"min_free_gb": 0.001}})
    index = early.CatalogIndex.load()
    with create_from_catalog(prof, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary()).transaction(
            by="op", reason="test") as m:
        m.set("mode.copies", 2, by="op")
    server = Server(files=early._copies_item())
    tools = {"archive": early.Client(base_url=server.url, retry_delay=0.01, until=lambda: True), "orc": early.Orc(),
             "ffmpeg": FakeFF()}
    path = tmp_path / "plan.json"
    atomic_write_json(path, intake_plan(early.EP, download=True, job="intake-q"))
    asked, store = [], QueueStore(tmp_path / "queue.json")
    runner = QueueRunner(store, planner=lambda e, k: path, poll=0.02, engine_factory=lambda p, events, prio: Engine(
        prof, load_plan(p), actor="op", events=events, priority=prio, tool_overrides=tools))
    runner.leave_after = lambda ep, stage: asked.append(stage) or stage == "efm-select"
    runner.share_gate = lambda ep, kind="": "goes to MAC" if "efm-select" in asked else ""
    item = store.add(str(early.EP), "intake")
    try:
        runner.start()
        end = time.monotonic() + 60
        while time.monotonic() < end and not (item.status == QUEUED and "efm-select" in asked):
            time.sleep(0.05)
    finally:
        runner.shutdown(timeout=10) if hasattr(runner, "shutdown") else runner.stop()
        server.close()
    state = json.loads((Path(prof.episode_state_dir(early.EP)) / "plans" / "intake-q" / "state.json").read_text())
    assert state["steps"]["efm-select"]["status"] == "passed" and state["steps"]["stack-render"]["status"] == "interrupted"
    assert "stack-render" not in asked and item.status == QUEUED and not list(prof.root("prores", early.EP).glob("*.mkv"))

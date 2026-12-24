"""Batch 1 of the deep analysis (owner 2026-12-24): what a stopped run looks like, and messages without internal ids."""
from __future__ import annotations

import json

import pytest

from fstk.stages.base import REGISTRY
from fstk.ui.step_help import FILE_NAMES, STAGE_OF_STEP, STEP_NAMES, plain, step_label
from fstk.workflow.progress import ProgressTracker
from fstk.workflow.stepstate import seen_steps
from fstk.workspace.overview import FAILED, NOT_STARTED, cells
from tests.unit.test_ui import services  # noqa: F401

STEPS = [("stack-render", "stack-render"), ("cadence", "cadence-evidence"), ("ld-audio", "dvd-ld-audio"),
         ("video-quality", "video-quality"), ("encode", "encode-final"), ("qc", "qc-report")]


def stopped(status="failed", **extra):
    """S02E02: only "Combine captures" failed; the run marked what it never reached."""
    steps = {sid: {"stage": stage, "status": "interrupted" if i % 2 else "blocked",
                   **({} if i % 2 else {"blocked_by": ["stack-render"]})} for i, (sid, stage) in enumerate(STEPS)}
    steps["stack-render"] = {"stage": "stack-render", "status": status, "started_utc": "2026-12-23T10:00:00+00:00", **extra}
    return {"steps": steps}


def test_one_failure_is_one_failure():
    seen = seen_steps(stopped(issues=["x"]), live=False)
    assert seen["stack-render"] == "failed" and set(seen.values()) == {"failed", "pending"}
    c = cells(seen)
    assert c["Stack"] == FAILED and {v for k, v in c.items() if k != "Stack"} == {NOT_STARTED}


def test_a_step_that_was_cut_off_is_not_running_unless_a_process_runs_it():
    """S01E20: the app was closed while it encoded; three places still said it was running."""
    state = stopped("running")
    assert seen_steps(state, live=True)["stack-render"] == "running"
    assert seen_steps(state, live=False)["stack-render"] == "interrupted"
    real_block = {"steps": {"a": {"status": "blocked", "blocked_by": ["b"], "issues": ["no room"]}}}
    assert seen_steps(real_block, live=False) == {"a": "blocked"}


def test_the_progress_table_shows_the_rest_as_not_reached():
    plan = {"job": "delivery-1", "episode": "DS9:S02E02",
            "steps": [{"id": sid, "stage": stage, "after": []} for sid, stage in STEPS]}
    t = ProgressTracker(plan)
    t.load_state(stopped(issues=["x"]))
    assert [s.shown_status for s in t.steps.values()] == ["failed"] + ["pending"] * 5


def test_the_episode_list_the_strip_and_all_episodes_agree(services):  # noqa: F811
    ep = str(services.episodes()[0])
    d = services.workspace(ep).job_dir("delivery-20261223t100000")
    d.mkdir(parents=True)
    (d / "plan.json").write_text(json.dumps({"steps": [{"id": a, "stage": b, "after": []} for a, b in STEPS]}))
    (d / "state.json").write_text(json.dumps({"created_utc": "2099-01-01", **stopped("running")}))
    assert "interrupted" in services.episode_status(ep)[0]
    assert services.stage_cells(ep)["Stack"] == FAILED and services.stage_cells(ep)["Encode"] == NOT_STARTED
    row = next(r for r in services.overview_rows() if r.episode == ep)
    assert row.cells["Stack"] == FAILED and row.cells["Encode"] == NOT_STARTED


@pytest.mark.parametrize("raw, shown", [
    ("stack-render: stack-render cannot read the captures: x", "Combine captures: “Combine captures” cannot read the captures: x"),
    ("the trim report is missing: run video-trim again", "the trim report is missing: run “Set start, end and frame map” again"),
    ("cadence: reading frame 5 of 9", "Find the film frames: reading frame 5 of 9"),
    ("measured before (ADR 0024): run it again", "measured before: run it again"),
    ("resumes at encode (stopped between steps for a restart)",
     "resumes at “Encode video” (stopped between steps for a restart)"),
    ("prerequisites not met: value:stack.reference (stack.reference is not measured/recorded yet)",
     "something it needs is not there: “reference” is not measured yet"),
    ("prerequisites not met: artifact:stack_master (missing or empty: E:\\x\\m.mkv)",
     "something it needs is not there: the file “Combined picture” is missing (E:\\x\\m.mkv)"),
    ("E:\\work\\video-quality\\a.json and reports/audio-quality-1.json", None), ("note: kept", None), ("", None),
])
def test_messages_use_the_names_on_screen(raw, shown):
    assert plain(raw) == (raw if shown is None else shown)


def test_every_step_a_plan_can_have_has_a_name():
    assert all(stage in STEP_NAMES for stage in STAGE_OF_STEP.values())
    assert step_label("encode") == "Encode video" and step_label("no-such") == ""
    assert not [k for k, v in FILE_NAMES.items() if "npy" in v.lower() or "_" in v] and REGISTRY


def test_the_files_have_readable_names():
    from fstk.ui.details import readable, set_by

    assert readable("paths.align_npy") == "Match to the DVD, frame by frame"
    assert readable("paths.dvd") == "DVD" and readable("stack.fell_back_to_mean") == "Fell back to mean"
    from types import SimpleNamespace

    assert set_by(SimpleNamespace(set=True, origin="fstk", by="stage:dvd-ld-audio", utc="")) == "fstk · Sync LaserDisc stereo"


@pytest.mark.gui
def test_the_reviews_tab_names_what_waits_in_other_episodes(services, qtbot, monkeypatch):  # noqa: F811
    """U3: "Nothing is waiting for you" while another episode waited for its check."""
    from fstk.ui.app import MainWindow

    ep = str(services.episodes()[0])
    monkeypatch.setattr(services, "awaiting_here", lambda: [
        {"episode": "DS9:S03E17", "review": "delivery", "title": "Check the file"},
        {"episode": ep, "review": "dvd-alignment", "title": "x"}])
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode(ep)
    qtbot.waitUntil(lambda: "S03E17" in w.review_elsewhere.text(), timeout=5000)
    text = w.review_elsewhere.text()
    assert "S03E17 — Sync check and approval" in text and ep.split(":")[1] + " —" not in text
    assert w.review_empty.text() == "Nothing in this episode is waiting for you."
    went = []
    monkeypatch.setattr(w, "select_episode", went.append)
    w.review_elsewhere.linkActivated.emit("DS9:S03E17")
    assert went == ["DS9:S03E17"]

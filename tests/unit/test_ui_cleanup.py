"""The UI clean-up (owner 2026-11-25, project doc UI-ASSESSMENT): nothing lost, said once, in plain words."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fstk.workflow.progress import STATUS_WORDS, ProgressTracker, describe_job_state
from tests.unit.test_ui import EP, review_plan, services  # noqa: F401

PLAN = {"job": "delivery-ds9-s02e02-20261124t213752", "episode": "DS9:S02E02",
        "steps": [{"id": "ld-audio", "stage": "dvd-ld-audio", "after": []},
                  {"id": "retime", "stage": "dvd-retime", "after": ["ld-audio"]},
                  {"id": "encode", "stage": "encode-final", "after": ["retime"]}]}
STATE = {"job": PLAN["job"], "steps": {
    "ld-audio": {"status": "stale", "started_utc": "2026-11-25T07:52:00+00:00",
                 "finished_utc": "2026-11-25T07:53:04+00:00"},
    "retime": {"status": "failed", "issues": ["retimed 5.1 does not line up; see C:/x/report.json"],
               "started_utc": "2026-11-25T07:53:04+00:00", "finished_utc": "2026-11-25T07:55:24+00:00"},
    "encode": {"status": "cancelled"}}}


# ------------------------------------------------------------------ the tracker (no Qt)
def test_the_headline_names_the_step_that_failed_not_one_merely_out_of_date():
    t = ProgressTracker(PLAN)
    t.load_state(STATE)
    snap = t.snapshot()
    assert [s.id for s in snap.failed] == ["retime", "ld-audio"]              # failed before out of date
    assert snap.headline() == "Stopped at retime: it failed"
    assert "retime failed" in describe_job_state(STATE)


def test_a_run_that_starts_by_redoing_a_step_says_where_it_restarts():
    """Owner 2026-12-22 (S01E20): "Stopped at Encode video: it is out of date" while the run was starting there."""
    t = ProgressTracker(PLAN)
    t.load_state({"steps": {"ld-audio": {"status": "passed"}, "retime": {"status": "passed"},
                            "encode": {"status": "passed"}}})
    t.on_event({"kind": "verifying", "detail": "checking the files of finished steps before carrying on"})
    t.on_event({"kind": "step-stale", "step": "encode", "reason": "the color conversion was turned on"})
    assert t.snapshot().headline() == "Restarting at encode: the color conversion was turned on"


RESTARTED = {"job": "frame-fixes-1", "steps": {
    "ld-audio": {"status": "stale", "stale_reason": "restarted from here by op@pc", "started_utc": "2026-12-30T22:13:58+00:00",
                 "finished_utc": "2026-12-30T22:23:55+00:00", "result_note": "only 1 frame(s) had changed"},
    "retime": {"status": "stale", "stale_reason": "upstream ld-audio restarted from here by op@pc", "result_note": "5 frame(s) differ from x.mkv",
               "started_utc": "2026-12-30T22:23:55+00:00", "finished_utc": "2026-12-30T22:26:29+00:00"},
    "encode": {"status": "blocked", "issues": ["the two parts were cropped differently"],
               "started_utc": "2026-12-31T01:09:41+00:00", "finished_utc": "2026-12-31T01:09:41+00:00"}}}


def test_steps_still_to_come_in_a_run_are_no_problem_and_keep_no_old_note():
    """S01E02, 2026-12-30: "Encode video is out of date: 5 frame(s) differ from …" while the run was on its way to it. The words
    were how the encode before had gone, and the join still showed why it had stopped the time before."""
    t = ProgressTracker(PLAN)
    t.load_state(RESTARTED)                                                    # restarted, its run not there yet
    snap = t.snapshot()
    assert snap.headline() == "To run again from ld-audio" and t.steps["ld-audio"].detail == "to run again: restarted from here"
    assert t.steps["retime"].detail.startswith("a step before it runs again") and "op@pc" not in str([s.detail for s in snap.steps])
    t.on_event({"kind": "verifying", "detail": "checking the files of finished steps before carrying on"})
    t.on_event({"kind": "verified"})
    t.on_event({"kind": "step-start", "step": "ld-audio"})
    snap = t.snapshot()
    assert snap.failed == [] and snap.state == "running" and snap.headline() == "Running ld-audio"
    assert [(s.shown_status, s.detail, s.elapsed(0)) for s in snap.steps[1:]] == [("again", "", None)] * 2
    assert STATUS_WORDS["again"] == "will run again"
    # a window opened meanwhile reads the same from the saved state
    other = ProgressTracker(PLAN)
    other.load_state({"steps": {**{k: {**v, "previous_status": v["status"], "status": "pending", "issues": []}
                                   for k, v in RESTARTED["steps"].items()}, "ld-audio": {"status": "running"}}}, live=True)
    assert [(s.shown_status, s.detail, s.took) for s in other.snapshot().steps[1:]] == [("again", "", None)] * 2
    # a problem of this run is one
    t.on_event({"kind": "step-passed", "step": "ld-audio"})
    t.on_event({"kind": "step-start", "step": "retime"})
    t.on_event({"kind": "step-failed", "step": "retime", "issues": ["no room"]})
    assert [(s.id, s.shown_status) for s in t.snapshot().failed] == [("retime", "failed")] and t.steps["encode"].shown_status == "again"


@pytest.mark.gui
def test_the_banner_does_not_call_a_step_the_run_will_do_out_of_date(services, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.tracker = ProgressTracker(PLAN)
    w.tracker.load_state(RESTARTED)
    w.progress_panel.set_tracker(w.tracker)
    rows = [w.progress_panel.row_of(sid) for sid in ("retime", "encode")]
    for carries_on, shown in ((True, False), (False, True)):                  # in the queue, or nothing will run it
        monkeypatch.setattr(w, "_queue_carries_on", lambda _e, on=carries_on: on)
        w.banner.setVisible(False)
        w._needs_you("DS9:S02E02")
        assert w.banner.isHidden() is not shown
    assert "Sync LaserDisc stereo is out of date: to run again" in w.banner.text() and "differ" not in w.banner.text()
    w.tracker.on_event({"kind": "verified"})
    w.progress_panel.refresh()
    assert [w.progress_panel.table.item(r, 1).text() for r in rows] == ["will run again"] * 2
    assert [w.progress_panel.table.item(r, 5).text() for r in rows] == ["", ""]


def test_a_choice_review_is_not_reported_as_a_downstream_block():
    """A Programme Start choice is a waiting review; dependent video/audio steps are not the real blocker."""
    plan = {"job": "choice", "episode": "DS9:S04E04", "steps": [
        {"id": "stack", "stage": "stack-render", "after": []},
        {"id": "programme-start", "stage": "programme-start", "after": ["stack"]},
        {"id": "trim", "stage": "video-trim", "after": ["programme-start"]},
        {"id": "ld-audio", "stage": "dvd-free-audio", "after": ["trim"]},
        {"id": "audio-quality", "stage": "audio-quality", "after": ["ld-audio"]},
    ]}
    state = {"steps": {
        "stack": {"status": "passed"},
        "programme-start": {"status": "awaiting-review"},
        "trim": {"status": "blocked"},
        "ld-audio": {"status": "blocked"},
        "audio-quality": {"status": "blocked"},
    }}
    tracker = ProgressTracker(plan)
    tracker.load_state(state)
    snap = tracker.snapshot()
    assert snap.state == "waiting"
    assert snap.headline() == "Waiting for you: programme-start"
    assert snap.failed == []


def test_an_independent_block_still_outranks_a_waiting_review():
    """A separate disk-space failure is real; only blocked descendants of the review are suppressed."""
    plan = {"job": "choice", "episode": "DS9:S04E04", "steps": [
        {"id": "programme-start", "stage": "programme-start", "after": []},
        {"id": "trim", "stage": "video-trim", "after": ["programme-start"]},
        {"id": "dvd-probe", "stage": "dvd-probe", "after": []},
    ]}
    state = {"steps": {
        "programme-start": {"status": "awaiting-review"},
        "trim": {"status": "blocked"},
        "dvd-probe": {"status": "blocked"},
    }}
    tracker = ProgressTracker(plan)
    tracker.load_state(state)
    snap = tracker.snapshot()
    assert snap.state == "failed"
    assert [step.id for step in snap.failed] == ["dvd-probe"]


def test_a_merge_is_still_a_failure_when_one_branch_is_independently_blocked():
    plan = {"job": "choice", "episode": "DS9:S04E04", "steps": [
        {"id": "programme-start", "stage": "programme-start", "after": []},
        {"id": "trim", "stage": "video-trim", "after": ["programme-start"]},
        {"id": "dvd-probe", "stage": "dvd-probe", "after": []},
        {"id": "merge", "stage": "audio-quality", "after": ["trim", "dvd-probe"]},
    ]}
    state = {"steps": {
        "programme-start": {"status": "awaiting-review"},
        "trim": {"status": "blocked"},
        "dvd-probe": {"status": "blocked"},
        "merge": {"status": "blocked"},
    }}
    tracker = ProgressTracker(plan)
    tracker.load_state(state)
    snap = tracker.snapshot()
    assert snap.state == "failed"
    assert [step.id for step in snap.failed] == ["dvd-probe", "merge"]


def test_saved_durations_and_steps_that_never_began():
    t = ProgressTracker(PLAN)
    t.load_state(STATE)
    assert t.steps["retime"].elapsed(0) == pytest.approx(140.0)               # from the saved start and finish
    assert t.steps["encode"].shown_status == "not-started" and STATUS_WORDS["not-started"] == "pending"
    t.on_event({"kind": "step-start", "step": "encode"})
    t.on_event({"kind": "step-cancelled", "step": "encode", "issues": ["cancelled by operator"]})
    assert t.steps["encode"].shown_status == "cancelled"                       # it did begin this time


# ------------------------------------------------------------------ the Progress panel
@pytest.mark.gui
def test_progress_panel_names_bars_times_and_row_actions(qtbot, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from fstk.ui.progress_panel import ProgressPanel

    panel = ProgressPanel()
    qtbot.addWidget(panel)
    t = ProgressTracker(PLAN)
    t.load_state(STATE)
    panel.set_tracker(t)
    rows = [panel.row_of(sid) for sid in ("ld-audio", "retime", "encode")]
    assert [panel.table.item(r, 0).text() for r in rows] == ["Sync LaserDisc stereo", "Move DVD 5.1 and subtitles",
                                                            "Encode video"]
    assert "(dvd-retime)" in panel.table.item(rows[1], 0).toolTip()
    assert [panel.table.item(r, 1).text() for r in rows] == ["out of date", "failed", "pending"]
    assert panel.table.item(rows[1], 3).text() == "2m 20s"
    # the steps sit under their stages (UI plan #13): Sound, then Encode
    assert panel.table.item(0, 0).text().startswith("▾ Sound") and panel.step_at(0) is None
    assert all(b.isHidden() for b in panel.bars.values())                    # nothing running: no bars
    assert "Move DVD 5.1 and subtitles" in panel.headline.text() and "failed" in panel.headline.text()
    assert panel.pause_button.isHidden() and panel.cancel_button.isHidden()
    t.on_event({"kind": "step-start", "step": "encode"})
    t.on_event({"kind": "progress", "step": "encode", "fraction": 0.25})
    panel.set_running(True)
    panel.refresh()
    assert not panel.bars["encode"].isHidden() and panel.bars["encode"].value() == 250
    assert not panel.pause_button.isHidden() and "elapsed" in panel.detail.text()
    # right-click menu and double-click
    menu = panel.row_menu(rows[1])
    texts = [a.text() for a in menu.actions() if a.text()]
    assert texts[:2] == ["Restart from here…", "Show the full message…"] and "Copy the message" in texts
    shown = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: shown.append(a[2]))
    panel.show_message(rows[1])
    assert "does not line up" in shown[-1]
    panel.set_runs([("j2", "Delivery · 25 Nov"), ("j1", "Delivery · 24 Nov")], "j1")
    assert not panel.runs.isHidden() and panel.runs.currentData() == "j1"
    panel.set_runs([("j2", "Delivery · 25 Nov")], "j2")
    assert panel.runs.isHidden()                                              # one run: no picker


# ------------------------------------------------------------------ the main window
@pytest.mark.gui
def test_menus_run_button_and_theme(services, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.theme import PLUM

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    menus = [a.text().replace("&", "") for a in w.menuBar().actions()]
    assert menus == ["File", "Episode", "Run", "Help"]
    episode_menu = w.menuBar().actions()[1].menu()

    def texts(menu):
        out = set()
        for a in menu.actions():
            if a.menu():
                out |= texts(a.menu())
            elif a.text():
                out.add(a.text())
        return out

    assert texts(episode_menu) >= {
        "Find or add episode…", "Choose DVD…", "Choose the digital sound…", "Sync check and approval…",
        "Hand off to another machine…", "Remove episode…"}
    # grouped for a first-time user (UI plan #17)
    assert [a.text() for a in episode_menu.actions() if a.menu()] == [
        "Disc setup", "Reviews", "Free up space", "Other computers"]
    # the fixture has a stack reference (imported from v38): the Run button offers delivery
    assert w.main_run.defaultAction() is w.deliver_button
    services.intake_done = lambda ep: False
    w.show_episode(str(EP))
    assert w.main_run.defaultAction() is w.intake_button
    assert PLUM in w.window().styleSheet() or PLUM in __import__("PySide6.QtWidgets").QtWidgets.QApplication \
        .instance().styleSheet()
    assert w.main_run.objectName() == "primary"


@pytest.mark.gui
def test_log_strip_banner_actions_and_episode_status(services, tmp_path, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    assert w.log.isHidden() and not w.log_strip.isHidden()                  # the log starts as one line
    w.append_log("hello")
    assert w.log_last.text() == "hello"
    w.append_log("WARNING: something odd")
    w.log_problems.setChecked(True)
    assert "hello" not in w.log.toPlainText() and "something odd" in w.log.toPlainText()
    w.log_problems.setChecked(False)
    # a failed step: the banner says which and offers to show it / restart it; the log opens
    w.on_failed("the worker stopped")
    assert not w.log.isHidden()
    w.set_log_open(False)
    ws = services.workspace(EP)
    job_dir = ws.job_dir("delivery-ds9-s01e20-20261125t000000")
    job_dir.mkdir(parents=True)
    plan = {"job": job_dir.name, "episode": str(EP), "schema": "fstk-plan-v1",
            "steps": [{"id": "retime", "stage": "dvd-retime", "after": [], "params": {}}]}
    (job_dir / "plan.json").write_text(json.dumps(plan))
    (job_dir / "state.json").write_text(json.dumps({"job": job_dir.name, "created_utc": "2026-11-25T00:00:00+00:00",
                                                    "steps": {"retime": STATE["steps"]["retime"]}}))
    w.banner.setVisible(False)
    w.show_episode(str(EP))
    assert w.banner.text().startswith("Move DVD 5.1 and subtitles failed: retimed 5.1 does not line up")
    assert "see C:" not in w.banner.text()                                    # the path is in Show details
    labels = [w.banner.buttons.itemAt(i).widget().text() for i in range(w.banner.buttons.count())]
    assert labels == ["Show details", "Restart from here"]
    assert "Move DVD 5.1 and subtitles failed" in w.episodes.item(0).text()


@pytest.mark.gui
def test_details_tab_groups_and_hides_empty_fields(services, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.details import readable

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    d = w.details
    assert readable("stack.fell_back_to_mean") == "Fell back to mean" and readable("audio.dvd_clock") == "DVD clock"
    assert w.tabs.tabText(w.tabs.indexOf(d)) == "Files and values"
    assert all(r.key.startswith("paths.") for r in d._visible()) and d.show_empty.isHidden()
    d.show_all.setChecked(True)
    shown = d.rowCount()
    d.show_empty.setChecked(True)
    assert d.rowCount() > shown
    heads = [d.table.item(r, 0).text() for r in range(d.table.rowCount()) if d.table.columnSpan(r, 0) > 1]
    assert "Stack" in heads and "Audio" in heads
    assert "stack.frames" in next(d.table.item(r, 0).toolTip() for r in range(d.table.rowCount())
                                  if d.table.item(r, 0).text() == "Frames")


@pytest.mark.gui
def test_reviews_empty_state_and_queue_hint(services, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    assert w.tabs.tabText(w.tabs.indexOf(w.review_page)) == "Reviews"
    assert w.review_controls.isHidden() and not w.review_empty.isHidden()
    # earlier decisions instead of the "Also: …" links (UI plan #16)
    assert w.review_history.count() >= 1 and not w.review_other.isHidden()
    assert w.queue_panel.table.isHidden() and not w.queue_panel.empty_hint.isHidden()


@pytest.mark.gui
def test_dvd_dialog_leads_with_the_recorded_file(services, tmp_path, qtbot):  # noqa: F811
    from fstk.ui.dvd import DvdDialog

    rip = tmp_path / "DS9 S01E20.mkv"
    rip.write_bytes(b"x" * 2048)
    services.set_dvd(EP, rip, "op")
    dlg = DvdDialog(services, str(EP), "op")
    qtbot.addWidget(dlg)
    assert str(rip) in dlg.state.text() and "reachable" in dlg.facts.text()
    assert dlg.chooser.isHidden() and dlg.change_button.text() == "Change DVD…"
    dlg.change_button.click()
    assert not dlg.chooser.isHidden()


# ------------------------------------------------------------------ the finished file (owner, 2026-11-25)
DELIVERY = {"job": "delivery-ds9-s01e20-20261125t120000", "episode": "DS9:S01E20",
            "steps": [{"id": "remux", "stage": "remux", "after": []},
                      {"id": "qc", "stage": "qc-report", "after": ["remux"]}]}


@pytest.mark.gui
def test_a_delivery_run_ends_with_a_finished_file_row_linking_the_file(qtbot, tmp_path):
    from fstk.ui.progress_panel import ProgressPanel

    final = tmp_path / "S01E20-23.976-final-output.mkv"
    panel = ProgressPanel()
    qtbot.addWidget(panel)
    panel.final_file_source = lambda: final
    t = ProgressTracker(DELIVERY)
    t.load_state({"job": DELIVERY["job"], "steps": {"remux": {"status": "pending"}, "qc": {"status": "pending"}}})
    panel.set_tracker(t)
    row = panel.final_row
    assert row == 3 and panel.table.item(row, 0).text() == "Finished file"     # after the Check stage row
    assert panel.table.item(row, 1).text() == "not made yet" and panel.final_link.text() == ""
    assert panel.step_at(row) is None and panel.row_menu(row) is None      # not a step: no step actions
    final.write_bytes(b"x")
    panel.update_final_file()
    assert panel.table.item(row, 1).text() == "made"
    assert final.name in panel.final_link.text() and "show in folder" in panel.final_link.text()
    assert str(final) in panel.final_link.toolTip()
    shown = []
    panel.reveal_file.connect(shown.append)
    panel._final_link_clicked("folder")
    assert shown == [str(final)]
    t.load_state({"job": DELIVERY["job"], "steps": {"remux": {"status": "passed"}, "qc": {"status": "passed"}}})
    panel.refresh()
    assert panel.table.item(row, 1).text() == "✓ ready"
    # a run without a remux (intake) has no such row
    panel.set_tracker(ProgressTracker(PLAN))
    assert panel.final_row is None and panel.table.rowCount() == 5           # 3 steps, 2 stage rows


@pytest.mark.gui
def test_the_end_of_a_delivery_logs_and_opens_the_final_file(services, qtbot, tmp_path, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    final = tmp_path / "S01E20-23.976-final-output.mkv"
    final.write_bytes(b"x")
    monkeypatch.setattr(type(w.services), "final_file", lambda self, e: final)
    opened = []
    monkeypatch.setattr(MainWindow, "reveal_file", lambda self, p: opened.append(p))
    monkeypatch.setattr(MainWindow, "episode", property(lambda self: "DS9:S01E20"))
    w.tracker = ProgressTracker(DELIVERY)
    w.on_finished({"job": DELIVERY["job"], "steps": {"remux": {"status": "passed"}, "qc": {"status": "passed"}}})
    assert opened == [final]
    assert any(f"final output: {final}" in line for line in w.log.toPlainText().splitlines())
    assert "final-output.mkv" in w.banner.text()


@pytest.mark.gui
def test_a_run_shows_only_under_its_own_episode(services, qtbot, monkeypatch):  # noqa: F811
    """PC-A 2026-11-25: S02E01's intake showed as "running" under S01E20 too, as if both had started."""
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    run = ProgressTracker({"job": "intake-ds9-s02e01-20261125t194806", "episode": "DS9:S02E01",
                           "steps": [{"id": "inventory", "stage": "capture-inventory", "after": []}]})
    w.thread, w._running_plan, w.tracker = object(), "plan.json", run
    try:
        assert w.run_episode == "DS9:S02E01"
        w._show_saved_progress("DS9:S01E20")                       # another episode: its own runs, not this one
        assert w.progress_panel.tracker is not run and w.tracker is run
        assert w.progress_panel.pause_button.isHidden()
        assert "DS9:S02E01" in w.progress_panel.detail.text()
        w._show_saved_progress("DS9:S02E01")                       # back to the running one: the live run
        assert w.progress_panel.tracker is run and not w.progress_panel.pause_button.isHidden()
        item = w._find_episode("DS9:S01E20")
        if item is not None:
            w._label_episode(item, "DS9:S01E20")
            assert "running" not in item.text()
    finally:
        w.thread, w._running_plan = None, None


@pytest.mark.gui
def test_an_episode_can_be_removed_while_another_one_runs(services, qtbot, monkeypatch):  # noqa: F811
    """PC-A 2026-11-25: a not-started episode could not be removed while another episode was taking in."""
    from PySide6.QtWidgets import QMessageBox

    from fstk.ui import remove as remove_mod
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    run = ProgressTracker({"job": "intake-ds9-s02e01-20261125t194806", "episode": "DS9:S02E01",
                           "steps": [{"id": "inventory", "stage": "capture-inventory", "after": []}]})
    w.thread, w._running_plan, w.tracker = object(), "plan.json", run
    shown, opened = [], []
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: shown.append(a[2])))

    class Dlg:
        def __init__(self, *a, **k):
            self.removed = []
            opened.append(a[1])

        def exec(self):
            return 0

    monkeypatch.setattr(remove_mod, "RemoveDialog", Dlg)
    try:
        monkeypatch.setattr(MainWindow, "episode", property(lambda self: "DS9:S01E19"))
        w.open_remove()
        assert opened == ["DS9:S01E19"] and not shown               # another episode's run does not stop it
        monkeypatch.setattr(MainWindow, "episode", property(lambda self: "DS9:S02E01"))
        w.open_remove()
        assert opened == ["DS9:S01E19"] and shown                   # the running episode itself is refused
    finally:
        w.thread, w._running_plan = None, None


@pytest.mark.gui
def test_the_opening_pack_result_is_handled_on_the_window_thread(services, qtbot, monkeypatch):  # noqa: F811
    """Mac 2026-11-29: the result handler ran on the pack's own thread, which waited on itself and then opened a
    dialog off the GUI thread: Qt aborted the app in the middle of a delivery."""
    import threading

    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    seen = []
    monkeypatch.setattr(MainWindow, "episode", property(lambda self: "DS9:S01E19"))
    monkeypatch.setattr(services, "opening_pack_target", lambda ep: Path("/nonexistent/pack.npz"))
    monkeypatch.setattr(services, "save_opening_pack",
                        lambda ep, force=False, cancel=None: {"written": True, "pack": "p", "why": ""})
    monkeypatch.setattr(MainWindow, "_pack_done", lambda self, ep, res: seen.append(threading.current_thread()))
    w.save_opening_pack()
    qtbot.waitUntil(lambda: bool(seen), timeout=5000)
    assert seen == [threading.main_thread()]
    w._pack_end()


def test_a_second_run_of_an_episode_is_refused_while_the_queue_or_a_lock_has_it(services, monkeypatch):  # noqa: F811
    from fstk.workflow.queue import QUEUED

    assert services.run_blocker(EP) == ""
    store = services.queue_store()
    store.add(str(EP), "delivery")
    assert any(i.status == QUEUED for i in store.items)
    assert "is already in the queue: delivery, waiting its turn, place 1 of 1" in services.run_blocker(EP)
    # a job of the episode whose lock a live process holds (another window, or the queue in this process)
    store.remove(next(i.id for i in store.items))
    jobdir = services.workspace(EP).job_dir("delivery-x")
    jobdir.mkdir(parents=True)
    import os
    import socket

    from fstk.core.fsio import process_start_time
    from fstk.core.timeutil import utc_now_iso

    (jobdir / ".job.lock").write_text(f"pid={os.getpid()} host={socket.gethostname()} started_utc={utc_now_iso()} "
                                      f"purpose=job:delivery-x ptime={process_start_time():.3f}\n")
    assert services.run_blocker(EP) == ""              # this process's own lock: its queue item speaks for it
    monkeypatch.setattr("fstk.ui.services.os.getpid", lambda: 1)   # the lock is another program's
    assert "being run by another FromStunToKill window or program" in services.run_blocker(EP)


def test_show_in_folder_on_windows_quotes_only_the_path(tmp_path):
    from fstk.ui.reveal import reveal_command

    f = tmp_path / "My Episode" / "S02E05 final.mkv"
    f.parent.mkdir()
    f.write_bytes(b"x")
    program, args, native = reveal_command(f, "win32")
    assert program == "explorer.exe" and args == []
    assert native == f'/select,"{f!s}"'.replace("/", "\\", 0) or native.startswith('/select,"')
    assert native.endswith('S02E05 final.mkv"')


def test_show_in_folder_falls_back_to_the_nearest_folder_that_exists(tmp_path):
    from fstk.ui.reveal import reveal_command

    gone = tmp_path / "unplugged" / "deep" / "final.mkv"
    program, args, _ = reveal_command(gone, "linux")
    assert args == [str(tmp_path)]
    assert reveal_command(gone, "darwin")[1] == [str(tmp_path)]


def test_show_in_folder_copes_with_either_startdetached_result():
    """Legion 2026-11-30: this PySide6 build's QProcess.startDetached() returns a bool, not (bool, pid); the
    end-of-run reveal raised TypeError ("cannot unpack non-iterable bool object")."""
    from fstk.ui.reveal import started

    assert started(True) and started((True, 123))
    assert not started(False) and not started((False, 0))


def test_debug_bundles_carry_the_machine_name(monkeypatch):
    from types import SimpleNamespace

    import fstk.build as build
    from fstk.diagnostics import bundle_name

    monkeypatch.setattr(build, "RUNNING", build.Build())        # unknown build: no checkpoint in the name

    assert bundle_name(SimpleNamespace(machine="LenovoFlex"), 0).startswith("fstk-debug-LenovoFlex-")
    assert bundle_name(SimpleNamespace(machine="Andrews-MacBook-Pro-2.local"), 0).startswith(
        "fstk-debug-Andrews-MacBook-Pro-2-")
    name = bundle_name(None, 0)
    assert name.startswith("fstk-debug-") and name.count("-") == 3


def test_with_no_episode_nothing_that_needs_one_can_be_clicked(tmp_path, qtbot):
    """UI plan #2 (walkthrough 2026-12-17): a first start showed every Episode-menu item enabled, disc-specific ones
    included, and an enabled Run to delivery with nothing selected."""
    from fstk.config.profile import SCHEMA, Profile
    from fstk.ui.app import MainWindow
    from fstk.ui.services import Services

    prof = Profile.from_dict({"schema": SCHEMA, "machine": "PC", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    w = MainWindow(Services(prof), actor="op")
    qtbot.addWidget(w)
    assert w.title.text() == "No episode selected"
    assert not w.main_run.isEnabled() and "Choose or add an episode first" in w.main_run.toolTip()
    assert w.pick_button.isEnabled() and w.add_folder_action.isEnabled()
    assert not any(a.isEnabled() for a in w._episode_only_actions())
    assert not any(a.isVisible() for a in w._disc_specific_actions())
    # the Run button and menu say what the next job is, in plain words (UI plan #4)
    assert w.intake_button.text() == "Download and prepare" and w.deliver_button.text() == "Make the finished file"


def test_approval_messages_name_the_next_steps_in_order_without_the_approved_one():
    """Legion 2026-12-16: "DVD alignment approved — continuing: audio-quality, dvd-alignment, encode and 9 more" —
    ids in dictionary order, the approved step among them (UI plan #5, #6)."""
    from types import SimpleNamespace

    from fstk.ui.app import MainWindow

    order = ["stack-render", "dvd-alignment", "video-trim", "ld-audio", "retime", "encode"]
    stages = {"stack-render": "stack-render", "dvd-alignment": "dvd-alignment", "video-trim": "video-trim",
              "ld-audio": "dvd-ld-audio", "retime": "dvd-retime", "encode": "encode-final"}
    state = {"steps": {sid: {"stage": stages[sid], "status": "passed" if sid == "stack-render" else "pending"}
                       for sid in sorted(order)}}
    svc = SimpleNamespace(job_state=lambda ep, job: state,
                          job_plan=lambda ep, job: {"steps": [{"id": sid} for sid in order]})
    fake = SimpleNamespace(services=svc, episode="DS9:S01E09", REVIEW_NAMES=MainWindow.REVIEW_NAMES,
                           APPROVE_NOTES=MainWindow.APPROVE_NOTES)
    fake._next_steps = lambda job, skip="": MainWindow._next_steps(fake, job, skip)
    assert MainWindow._next_steps(fake, "j", skip="dvd-alignment") == \
        "Set start, end and frame map, Sync LaserDisc stereo and 2 more steps"
    title, label, text = MainWindow.decision_prompt(fake, SimpleNamespace(review="dvd-alignment", job="j",
                                                                          step="dvd-alignment", going_on=False), "APPROVED")
    assert title == "Approve LaserDisc-to-DVD match" and "continues with Set start, end and frame map" in label
    assert text.startswith("Checked the flagged spots")
    title, label, text = MainWindow.decision_prompt(fake, SimpleNamespace(review="cadence-review", job="j", going_on=False,
                                                                          step="cadence"), "REJECTED")
    assert title == "Reject Film frames" and label.startswith("What was wrong?") and text == ""


def test_how_to_look_is_a_numbered_checklist_and_verdicts_do_not_shout():
    from fstk.media.alignment_visual import assess  # noqa: F401  (module loads)
    from fstk.ui.visual import headline_html, how_to_look_html, verdict_words

    html = how_to_look_html("Pick a spot.\nPress Blink.\nSame moment: approve.")
    assert html.count("<li>") == 3 and "What to look for" in html
    assert how_to_look_html("") == "" and "<li>" not in how_to_look_html("One step.")
    assert verdict_words("CHECK THE FLAGGED PLACES") == "Check the flagged places"
    assert ">&nbsp;Looks good&nbsp;<" in headline_html("LOOKS GOOD", "x", "good")


def test_a_first_start_shows_where_to_begin_and_help_explains_the_app(tmp_path, qtbot, monkeypatch):
    """UI plan batch C (walkthrough #1, #10, #25)."""
    from fstk.config.profile import SCHEMA, Profile
    from fstk.ui import guide
    from fstk.ui.app import MainWindow
    from fstk.ui.services import Services

    prof = Profile.from_dict({"schema": SCHEMA, "machine": "PC", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    w = MainWindow(Services(prof), actor="op")
    qtbot.addWidget(w)
    # the welcome panel instead of empty tabs, with three ways in and the eight stages
    assert not w.welcome.isHidden() and w.tabs.isHidden()
    opened = []
    monkeypatch.setattr(w, "open_picker", lambda: opened.append("picker"))
    monkeypatch.setattr(w, "open_settings", lambda page=None: opened.append(page))
    w.welcome.find_btn.click()
    w.welcome.setup_btn.click()
    assert opened == ["picker", "Tools"]
    assert all(name in w.welcome.stages.text() for name, _ in guide.STAGES)
    # Help: How it works, Glossary, Keyboard shortcuts, README, above the log items
    help_menu = w.menuBar().actions()[3].menu()
    assert [a.text() for a in help_menu.actions()][:4] == ["How it works", "Glossary", "Keyboard shortcuts",
                                                          "Open the README"]
    assert "Download and prepare" in guide.how_it_works_html() and "Make the finished file" in guide.how_it_works_html()
    assert "Digital sound" in guide.glossary_html() and "EFM" in guide.glossary_html()
    assert "Ctrl+R" in guide.shortcuts_html(w.findChildren(type(w.deliver_button)))
    # a missing required tool is named at start, with a way to fix it
    monkeypatch.setattr(guide, "missing_tools", lambda profile: ["Decode-Orc"])
    w._check_required_tools()
    assert "Decode-Orc is not set up" in w.banner.text()


def test_the_stage_strip_places_the_episode_in_the_whole_job(qtbot):
    """UI plan batch D (#12, #14, #18): eight stages, the current one first not done, review stops flagged."""
    from fstk.ui.overview import COLUMNS
    from fstk.ui.services import Services
    from fstk.ui.stagestrip import StageStrip
    from fstk.workspace.overview import DONE, NEEDS

    strip = StageStrip()
    qtbot.addWidget(strip)
    assert [b.text() for b in strip.buttons.values()] == [
        "Download", "Combine", "Line up ⚑", "Sound ⚑", "Picture", "Encode", "Check ⚑", "Done"]
    strip.set_cells({"Download": DONE, "Stack": DONE, "Align": NEEDS})
    assert strip.current() == "Line up" and strip.buttons["Line up"].text() == "● Line up ⚑"
    assert "waiting for you" in strip.buttons["Line up"].toolTip()
    clicked = []
    strip.stage_clicked.connect(clicked.append)
    strip.buttons["Sound"].click()
    assert clicked == ["Sound"]
    # the episode list says the stage and the step within it
    steps = {"stack-render": {"status": "passed"}, "dvd-probe": {"status": "passed"},
             "dvd-alignment": {"status": "pending"}, "video-trim": {"status": "pending"}}
    assert Services._stage_progress(None, "x", steps, {}) == "Line up: step 2 of 3"
    # the Overview is "All episodes", its columns the stage names
    assert COLUMNS[3:11] == ["Download", "Combine", "Line up", "Sound", "Picture", "Encode", "Check", "Done"]


@pytest.mark.gui
def test_queue_download_start_refreshes_the_selected_episode_stage_strip(services, qtbot, monkeypatch):  # noqa: F811
    """A queue's live Progress panel and the selected episode's top stage strip must agree."""
    from fstk.ui.app import MainWindow
    from fstk.workflow.engine import PLAN_SCHEMA
    from fstk.workflow.queue import RUNNING, Item
    from fstk.workspace.overview import RUNNING as STAGE_RUNNING

    job = "intake-ds9-s01e20-stage-strip"
    ws = services.workspace(EP)
    job_dir = ws.job_dir(job)
    job_dir.mkdir(parents=True)
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": job,
            "steps": [{"id": "download", "stage": "archive-download", "params": {}, "after": []}]}
    (job_dir / "plan.json").write_text(json.dumps(plan))
    state_path = job_dir / "state.json"
    state_path.write_text(json.dumps({"job": job, "steps": {"download": {"status": "pending"}}}))

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode(str(EP))
    assert w.stage_strip.state_of("Download") == ""

    state_path.write_text(json.dumps({"job": job, "steps": {"download": {"status": "running"}}}))
    monkeypatch.setattr(services, "job_runner", lambda ep, j: 1)      # the queue's run holds the job's lock
    item = Item(id="queue-download", episode=str(EP), job=job, kind="intake", status=RUNNING,
                plan=str(job_dir / "plan.json"), added_utc="2026-12-17T00:00:00+00:00",
                step="download", progress=0.44, waiting_turn=False)
    w.queue_runner.store.items.append(item)
    w._update_delete_button = lambda *args, **kwargs: None
    try:
        w._queue_event(item.id, {"kind": "step-start", "step": "download", "job": job})
        qtbot.wait(10)                                # the queue state was committed before the UI refresh

        assert w.stage_strip.state_of("Download") == STAGE_RUNNING
        assert w.stage_strip.buttons["Download"].text() == "▶ Download"
        assert "running" in w.stage_strip.buttons["Download"].toolTip()
    finally:
        w.queue_runner.store.items.remove(item)


@pytest.mark.gui
def test_progress_rows_sit_under_their_stages_and_finished_stages_fold(qtbot):
    """UI plan batch E (#13), reworked after the owner's look (2026-12-17): one row per stage in stage order, the
    earlier Download-and-prepare run's steps inside their stage (no separate summary lines, no "(continued)"),
    done stages folded (a click opens them) and green."""
    from types import SimpleNamespace

    from fstk.ui.colours import status_colour
    from fstk.ui.progress_panel import ProgressPanel, stage_layout

    steps = [SimpleNamespace(id=i, stage=i) for i in ("stack-render", "cadence", "dvd-alignment", "ld-audio",
                                                       "encode", "audio-quality", "remux", "qc")]
    earlier = [{"id": "download", "stage": "archive-download", "status": "passed", "took": 60.0},
               {"id": "stack-reference", "stage": "stack-reference", "status": "passed", "took": 120.0}]
    lay = [e[1] if e[0] == "stage" else e[1]["id"] if e[0] == "earlier" else e[1].id
           for e in stage_layout(steps, earlier)]
    assert lay == ["Download", "download", "Combine", "stack-reference", "stack-render", "Line up", "cadence",
                   "dvd-alignment", "Sound", "ld-audio", "audio-quality", "Encode", "encode", "Check", "remux", "qc"]
    plan = {"job": "delivery-x", "episode": "DS9:S01E20",
            "steps": [{"id": "stack-render", "stage": "stack-render", "after": []},
                      {"id": "encode", "stage": "encode-final", "after": ["stack-render"]}]}
    t = ProgressTracker(plan)
    t.load_state({"job": "delivery-x", "steps": {"stack-render": {"status": "passed"},
                                                 "encode": {"status": "pending"}}})
    panel = ProgressPanel()
    qtbot.addWidget(panel)
    panel.earlier_source = lambda p: [dict(e, run="Download and prepare, 16 Dec") for e in earlier]
    panel.set_tracker(t)
    texts = [panel.table.item(r, 0).text() for r in range(panel.table.rowCount())]
    assert not any("(continued)" in x for x in texts)
    assert texts[0].startswith("▸ Download   ·   ✓ done · 1m")                          # done: folded, green
    assert panel.table.item(0, 0).foreground().color() == status_colour("passed")
    assert panel.table.isRowHidden(1) and panel.table.item(1, 0).text() == "Download captures"   # the earlier step
    assert panel.table.item(1, 5).text() == "in the Download and prepare, 16 Dec run"
    combine = 2
    assert texts[combine].startswith("▸ Combine   ·   ✓ done · 2m")                        # earlier + this run
    assert panel.table.isRowHidden(3) and panel.table.isRowHidden(panel.row_of("stack-render"))
    assert not panel.table.isRowHidden(panel.row_of("encode"))
    assert panel.table.item(panel.row_of("encode") - 1, 0).foreground().color() != status_colour("passed")
    panel.toggle_stage(combine)                                                            # a click opens it
    assert not panel.table.isRowHidden(3) and not panel.table.isRowHidden(panel.row_of("stack-render"))
    assert panel.table.item(combine, 0).text().startswith("▾ Combine")
    panel.toggle_stage(combine)
    panel.scroll_to_stage("Combine")                                                       # the stage strip
    assert not panel.table.isRowHidden(panel.row_of("stack-render"))


@pytest.mark.gui
def test_download_step_shows_each_active_file_progress_line(qtbot):
    from PySide6.QtWidgets import QProgressBar

    from fstk.ui.progress_panel import ProgressPanel

    tracker = ProgressTracker({"job": "intake-x", "episode": "DS9:S01E20",
                               "steps": [{"id": "download", "stage": "archive-download", "after": []}]})
    tracker.on_event({"kind": "step-start", "step": "download"})
    for name, done, total in (("L1.tbc", 20, 100), ("P1.tbc", 40, 100)):
        tracker.on_event({"kind": "progress", "step": "download", "fraction": 0.3, "message": "downloading",
                          "file_progress": {"name": name, "done": done, "total": total, "state": "starting"}})
        tracker.on_event({"kind": "progress", "step": "download", "fraction": 0.3, "message": "downloading",
                          "file_progress": {"name": name, "done": done + 1, "total": total,
                                            "state": "downloading"}})
    panel = ProgressPanel()
    qtbot.addWidget(panel)
    panel.set_tracker(tracker)
    panel.refresh()

    row = panel.row_of("download")
    assert panel.table.item(row, 5).text() == "2 files downloading"           # the step's row: the summary
    # owner 2026-12-21: each file a row of its own, right below the summary
    for r, label in ((row + 1, "L1.tbc"), (row + 2, "P1.tbc")):
        assert not panel.table.isRowHidden(r)
        assert panel.table.item(r, 0).text().endswith(label)
        assert panel.table.item(r, 1).text() == "downloading"
        assert "measuring speed" in panel.table.item(r, 5).text()
    assert panel.table.cellWidget(row + 1, 2).findChild(QProgressBar).text() == "21%"
    assert panel.table.rowHeight(row) == panel.table.verticalHeader().defaultSectionSize()
    tracker.on_event({"kind": "progress", "step": "download", "fraction": 0.4, "message": "",
                      "file_progress": {"name": "L1.tbc", "done": 100, "total": 100, "state": "verified"}})
    panel.refresh()
    assert panel.table.item(row + 1, 0).text().endswith("P1.tbc") and panel.table.isRowHidden(row + 2)
    stage = next(r for r, v in panel._stage_rows.items() if "download" in v[1])
    panel.toggle_stage(stage, fold=True)
    assert panel.table.isRowHidden(row + 1)                                   # folded with its stage
    panel.toggle_stage(stage, fold=False)
    assert not panel.table.isRowHidden(row + 1)
    tracker.on_event({"kind": "step-passed", "step": "download"})
    panel.refresh()
    assert panel.table.isRowHidden(row + 1) and panel.table.isRowHidden(row + 2)


@pytest.mark.gui
def test_earlier_decisions_are_listed_newest_first_with_who_and_why(services, qtbot, monkeypatch):  # noqa: F811
    """UI plan #16: what was decided before, by whom and why; double-click reads the note or reopens the window."""
    from fstk.ui.app import MainWindow

    rows = [{"review": "dvd-alignment", "decision": "APPROVED", "actor": "owner", "utc": "2026-12-16T22:41:00Z",
             "note": "Checked the flagged spots.", "path": "x", "origin": "fstk"},
            {"review": "delivery", "decision": "REJECTED", "actor": "owner", "utc": "2026-12-15T10:00:00Z",
             "note": "Sound late in act 3.", "path": "y", "origin": "fstk"}]
    monkeypatch.setattr(type(services), "decision_history", lambda self, ep: rows)
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.refresh_reviews(w.episode)
    texts = [w.review_history.item(i).text() for i in range(w.review_history.count())]
    assert "LaserDisc-to-DVD match: approved by owner — Checked the flagged spots." in texts[0]
    assert "Sync check and approval: rejected by owner" in texts[1]
    opened = []
    monkeypatch.setattr(w, "open_delivery_review", lambda: opened.append("delivery"))
    w._open_decision(w.review_history.item(1))
    assert opened == ["delivery"]


@pytest.mark.gui
def test_queue_explains_itself_and_one_computer_shows_no_machines_table(services, qtbot):  # noqa: F811
    """UI plan #22."""
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    assert "Add to queue" in w.queue_panel.explain.text() and "Make the finished file" in w.queue_panel.explain.text()
    assert not services.profile.shared_root
    assert w.machines_view.tree.isHidden() and "Shared folder" in w.machines_view.note.text()


@pytest.mark.gui
def test_a_film_shows_its_title_not_a_code_and_tooltips_start_plainly(qtbot):
    """UI plan #23, #24."""
    import re
    from types import SimpleNamespace

    from PySide6.QtWidgets import QListWidgetItem

    from fstk.ui import step_help
    from fstk.ui.app import MainWindow, _is_film

    assert _is_film("FILM:ALIENS-1986") and not _is_film("DS9:S01E01")
    fake = SimpleNamespace(services=SimpleNamespace(title=lambda ep: "Aliens (1986)",
                                                    episode_status=lambda ep: ("Picture · running 40%", "busy")),
                           run_episode=None, tracker=None, _held_for_update=lambda ep: "",
                           _pausable=lambda ep: None)
    item = QListWidgetItem()
    MainWindow._label_episode(fake, item, "FILM:ALIENS-1986")
    assert item.text().startswith("Aliens (1986)\n") and "ALIENS-1986" not in item.text()
    jargon = re.compile(r"ADR \\d+|PAD|FFV1|IVTC|\\bOrc\\b|EFM|TBC|JSON", re.I)
    for key, (what, _res, _rev) in step_help.STEP_HELP.items():
        assert not jargon.search(what.split(". ")[0]), key        # the first sentence needs no background


def test_earlier_steps_lists_what_download_and_prepare_did_in_its_plan_order(services):  # noqa: F811
    """The finished-file run's Progress tab shows the Download-and-prepare run's own steps (not this run's)."""
    jd = services.workspace(EP).job_dir("intake-ds9-s01e20-20261215t120000")
    jd.mkdir(parents=True, exist_ok=True)
    (jd / "plan.json").write_text(json.dumps({"job": "intake-ds9-s01e20-20261215t120000", "episode": str(EP), "steps": [
        {"id": "download", "stage": "archive-download"}, {"id": "stack-reference", "stage": "stack-reference"},
        {"id": "stack-render", "stage": "stack-render"}]}))
    (jd / "state.json").write_text(json.dumps({"steps": {
        "stack-reference": {"status": "passed"}, "stack-render": {"status": "passed"},
        "download": {"status": "passed", "started_utc": "2026-12-15T12:00:00+00:00",
                     "finished_utc": "2026-12-15T12:44:46+00:00"}}}))
    plan = {"job": "delivery-x", "episode": str(EP), "steps": [{"id": "stack-render", "stage": "stack-render"}]}
    got = services.earlier_steps(plan)
    assert [e["id"] for e in got] == ["download", "stack-reference"]                  # plan order, not this run's
    assert got[0]["stage"] == "archive-download" and got[0]["took"] == 2686.0
    assert got[0]["run"].startswith("Download and prepare, ")
    assert services.earlier_steps({"job": "intake-y", "episode": EP, "steps": []}) == []


def test_the_episode_list_says_when_a_download_has_lost_its_connection(services, monkeypatch):  # noqa: F811
    """Flex 2026-12-17: during an ISP outage the list kept saying "running 42%"."""
    from types import SimpleNamespace

    from fstk.tools.archive_http import OFFLINE

    item = SimpleNamespace(status="running", kind="intake", waiting_turn=False, progress=0.42,
                           step=f"download: {OFFLINE}: the internet seems to be down. Trying again in 8 s (try 3)")
    monkeypatch.setattr(services, "queue_item", lambda ep: item)
    monkeypatch.setattr(services, "current_stage", lambda ep: "Download")
    assert services.episode_status(EP) == ("Download · no internet connection, trying again", "warn")
    item.step = "download: DS9-S01E10-Move Along Home-M1.tbc 28.13/73.92 GiB"
    assert services.episode_status(EP) == ("Download · running 42%", "busy")


def test_file_row_words_for_each_state():
    from fstk.workflow.progress import FileTransferSnapshot, file_row

    gib = 1024 ** 3
    name = "DS9-S01E20-In the Hands of the Prophets-P6.tbc"
    down = file_row(FileTransferSnapshot(name, 28 * gib, 74 * gib, "downloading", 0, 2.9e6, None))
    assert down.label == "P6.tbc" and down.status == "downloading" and "2.9 MB/s" in down.detail
    assert down.left_s == pytest.approx(46 * gib / 2.9e6)
    stalled = file_row(FileTransferSnapshot(name, 28 * gib, 74 * gib, "downloading", 0, 2.9e6, 45.0))
    assert stalled.status == "stalled" and stalled.left_s is None
    check = file_row(FileTransferSnapshot(name, 28 * gib, 74 * gib, "checking", 7 * gib, None, None))
    assert check.status == "checking MD5" and check.fraction == pytest.approx(7 / 74)


@pytest.mark.gui
def test_developer_mode_turns_on_detailed_logging(qtbot, tmp_path):
    import logging
    from types import SimpleNamespace

    from fstk.ui.services import apply_app_prefs

    prof = SimpleNamespace(ui={"developer_mode": True, "log_level": "INFO"})
    before = logging.getLogger("fstk").level
    try:
        apply_app_prefs(prof)
        assert logging.getLogger("fstk").level == logging.DEBUG
        prof.ui["developer_mode"] = False
        apply_app_prefs(prof)
        assert logging.getLogger("fstk").level == logging.INFO
    finally:
        logging.getLogger("fstk").setLevel(before)


@pytest.mark.gui
def test_the_dvd_window_searches_without_freezing(services, tmp_path, qtbot, monkeypatch):  # noqa: F811
    """Minty 2026-12-21: the search ran on the window's thread; a slow share froze the app until Force Quit."""
    import threading

    from fstk.ui import dvd as dvd_ui

    gate = threading.Event()
    real = services.dvd_search

    def slow(episode, folder=None, **kw):
        gate.wait(5)                                   # a share that takes its time
        return real(episode, folder, **kw)

    monkeypatch.setattr(services, "dvd_search", slow)
    rip = tmp_path / "rips" / "DS9 S01E20.mkv"
    rip.parent.mkdir()
    rip.write_bytes(b"x")
    services.set_dvd_root(str(rip.parent))
    dlg = dvd_ui.DvdDialog(services, str(EP), "op")    # opens at once: the search runs in the background
    qtbot.addWidget(dlg)
    assert dlg.status.text().startswith("Searching") and dlg.search_button.text() == "Stop"
    gate.set()
    qtbot.waitUntil(lambda: dlg.found.count() == 1, timeout=5000)
    assert dlg.found.item(0).text() == str(rip) and dlg.search_button.text() == "Search"
    gate.clear()
    dlg.search()                                        # closing during a search stops it and leaves no thread hanging
    dlg.done(0)
    gate.set()
    qtbot.waitUntil(lambda: not dvd_ui._RUNNING, timeout=5000)


def test_the_sound_choice_of_an_earlier_run_can_be_restarted_in_the_finished_file_s_run(services, qtbot,  # noqa: F811
                                                                                        monkeypatch):
    """Owner 2026-12-23: "There's no option to start at the "Choose best digital sound" step"."""
    from PySide6.QtWidgets import QMessageBox

    from fstk.ui.app import MainWindow
    from fstk.workflow.engine import plan_digest

    ws = services.workspace(EP)
    job = "delivery-ds9-s01e20-20261215t150000"
    intake = ws.job_dir("intake-ds9-s01e20-20261215t120000")
    intake.mkdir(parents=True, exist_ok=True)
    (intake / "plan.json").write_text(json.dumps({"job": intake.name, "episode": str(EP), "steps": [
        {"id": "efm-decode", "stage": "efm-decode"}, {"id": "efm-select", "stage": "efm-select"}]}))
    (intake / "state.json").write_text(json.dumps({"steps": {"efm-decode": {"status": "passed"},
                                                             "efm-select": {"status": "passed"}}}))
    plan = {"schema": "fstk-plan-v1", "job": job, "episode": str(EP), "steps": [
        {"id": "video-quality", "stage": "video-quality", "after": [], "params": {}},
        {"id": "ld-audio", "stage": "dvd-ld-audio", "after": [], "params": {}},
        {"id": "retime", "stage": "dvd-retime", "after": ["ld-audio"], "params": {}}]}
    jd = ws.job_dir(job)
    jd.mkdir(parents=True, exist_ok=True)
    saved = ws.state_dir / "plans" / f"{job}.plan.json"
    for p in (jd / "plan.json", saved):
        p.write_text(json.dumps(plan))
    (jd / "state.json").write_text(json.dumps({"job": job, "plan_digest": plan_digest(plan), "steps": {
        s["id"]: {"status": "passed", "stage": s["stage"]} for s in plan["steps"]}}))

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode(str(EP))
    w.tracker = ProgressTracker(plan)
    w.progress_panel.set_tracker(w.tracker)
    assert set(w.progress_panel.earlier_restart) == {"efm-select"}              # not the decode: it needs the captures
    button, texts, started = w.progress_panel.earlier_restart["efm-select"], [], []
    w.progress_panel.set_allow_restart(False)
    assert button.isHidden()
    w.progress_panel.set_allow_restart(True)

    def agree(box):
        texts.append(box.informativeText())
        box.clickedButton = lambda: next(b for b in box.buttons() if b.text() == "Continue")
        return 0

    monkeypatch.setattr(QMessageBox, "exec", agree)
    w.start_plan = lambda path: started.append(path)
    button.click()
    assert "After it: ld-audio, retime" in texts[0] and len(started) == 1
    new, state = json.loads((jd / "plan.json").read_text()), json.loads((jd / "state.json").read_text())
    assert json.loads(saved.read_text()) == new and state["plan_digest"] == plan_digest(new)
    assert [s["id"] for s in new["steps"]] == ["video-quality", "efm-select", "ld-audio", "retime"]
    assert state["steps"]["video-quality"]["status"] == "passed"
    assert {state["steps"][k]["status"] for k in ("efm-select", "ld-audio", "retime")} == {"stale"}
    # "Make the finished file" carries on with this run: the added step does not make it look like another plan
    assert services.resumable_job(EP, {**plan, "job": "delivery-ds9-s01e20-20261216t000000"}) is not None


def test_the_download_row_says_what_is_done_after_the_last_file(qtbot):
    """Owner 2026-12-24: the row read "(stalled)" and "1 file downloading" while the last sound was decoded."""
    from fstk.ui.progress_panel import ProgressPanel
    from fstk.workflow.progress import ProgressTracker

    t = [0.0]
    tr = ProgressTracker({"job": "intake-x", "episode": "DS9:S02E06",
                          "steps": [{"id": "d", "stage": "archive-download", "after": []}]}, clock=lambda: t[0])
    panel = ProgressPanel()
    qtbot.addWidget(panel)
    panel.set_tracker(tr)
    tr.on_event({"kind": "step-start", "step": "d"})
    for done in (10 ** 9, 5 * 10 ** 9):
        t[0] += 30
        tr.on_event({"kind": "progress", "step": "d", "fraction": done / (5 * 10 ** 9), "bytes_done": done,
                     "bytes_total": 5 * 10 ** 9})
    tr.on_event({"kind": "progress", "step": "d", "fraction": 1.0, "file_progress": {
        "name": "Decoding the sound of capture P2", "done": 0, "total": 1000, "state": "preparing"}})
    t[0] += 114
    panel.refresh()
    texts = [panel.table.item(r, c).text() for r in range(panel.table.rowCount())
             for c in range(panel.table.columnCount()) if panel.table.item(r, c)]
    assert not any("stalled" in x or "downloading" in x for x in texts), texts
    assert any("are here · Decoding the sound of capture P2" in x for x in texts), texts


def test_an_episode_that_came_combined_is_where_it_works_not_at_download(services):  # noqa: F811
    """Mac 2026-12-24, S02E04 taken over from the Legion: it was being lined up, and the list said "Download"."""
    from fstk.workspace.overview import DONE, FAILED, NEEDS, RUNNING, current_group, done_before

    came = {"Download": "", "Stack": DONE, "Align": RUNNING, "Audio": "", "Delivered": ""}
    assert current_group(came) == "Align" and done_before(came) == {"Download"}
    assert current_group({**came, "Align": FAILED}) == "Align"          # stopped there, not back at Download
    assert current_group({"Download": RUNNING, "Stack": DONE}) == "Download"      # lined up while the rest downloads
    assert current_group({"Download": DONE, "Stack": DONE, "Align": NEEDS, "Audio": RUNNING}) == "Audio"
    assert current_group({"Download": DONE}) == "Stack" and current_group({"Download": "", "Stack": ""}) == ""
    assert done_before({"Download": "", "Stack": ""}) == set()


@pytest.mark.gui
def test_the_stage_strip_marks_what_was_done_elsewhere(qtbot):
    from fstk.ui.stagestrip import StageStrip
    from fstk.workspace.overview import DONE, RUNNING

    strip = StageStrip()
    qtbot.addWidget(strip)
    strip.set_cells({"Download": "", "Stack": DONE, "Align": RUNNING})
    assert strip.current() == "Line up" and strip.buttons["Download"].text() == "✓ Download"
    assert "before the episode's work started on this computer" in strip.buttons["Download"].toolTip()
    strip.set_cells({})
    assert strip.buttons["Download"].text() == "Download"


@pytest.mark.gui
def test_the_sending_computer_shows_the_transfer_like_the_receiving_one(services, qtbot, monkeypatch):  # noqa: F811
    """Owner 2026-12-24: "match the info on the sending machine as well for further visibility"."""
    from fstk.ui.app import MainWindow
    from fstk.workspace.auto_share import occupied
    from fstk.workspace.machines import SENDING, MachineStatus

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.send_watch.stop()
    published, rows = [], []
    monkeypatch.setattr(w, "publish_machine_status", lambda: published.append(1))
    monkeypatch.setattr(services, "sending_episodes", lambda: [dict(r) for r in rows])
    ep = w._canonical(w.episodes.item(0))
    w.banner.setVisible(False)
    w.show_sending()
    assert not published
    rows.append({"episode": ep, "to": "Mac", "name": "master.mkv", "done": 27, "total": 100, "what": "sending",
                 "line": "9.5 of 35.0 GiB · 118 MB/s · about 4 min left", "left_s": 240.0})
    w.show_sending()
    assert "files being sent 27%" in w.episodes.item(0).text() and published == [1]
    assert w.banner.text().startswith(f"Sending {ep}'s media to Mac: 9.5 of 35.0 GiB · 118 MB/s · about 4 min left (master.mkv).")
    (job,), _after = w._media_transfer_jobs()
    assert (job.kind, job.step) == (SENDING, "9.5 of 35.0 GiB · 118 MB/s to Mac") and job.eta_utc
    assert occupied(MachineStatus("a", "a", running=[job])) == ""       # sending keeps nobody from computing
    monkeypatch.setattr(services, "media_server_sending", lambda: [{"episode": ep, "name": "master.mkv", "peer": "10.0.0.5"}])
    assert w.transfers_here() == [f"sending {ep}'s media to Mac (9.5 of 35.0 GiB · 118 MB/s · about 4 min left)"]
    monkeypatch.setattr(services, "media_server_sending", list)         # (closing would ask about a transfer)
    w.banner.close_button.click()
    rows[0]["line"] = "20.0 of 35.0 GiB"
    w.show_sending()
    assert w.banner.isHidden()                                          # closed by hand: it stays closed
    w._sending_closed.clear()
    w.set_banner("Something else happened.", "warn")
    w.show_sending()
    assert w.banner.text() == "Something else happened."                # and it covers nothing up
    rows[0].update(what="sent", done=100)
    w.show_sending()
    assert "files sent, Mac checks them" in w.episodes.item(0).text()
    rows.clear()
    w.show_sending()
    assert "files" not in w.episodes.item(0).text() and len(published) == 2 and w._media_transfer_jobs()[0] == []

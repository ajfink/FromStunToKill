from __future__ import annotations

import pytest

from fstk.workflow.progress import (
    DEFAULT_SECONDS,
    ProgressTracker,
    Timings,
    file_row,
    file_transfer_line,
    format_duration,
)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def plan():
    return {"steps": [{"id": "a", "stage": "capture-inventory"}, {"id": "b", "stage": "stack-render"},
                      {"id": "c", "stage": "encode-final"}, {"id": "d", "stage": "efm-select"}]}


def test_format_duration():
    assert format_duration(5) == "5s" and format_duration(125) == "2m 05s" and format_duration(7500) == "2h 05m"
    assert format_duration(None) == "–"


def test_weighted_overall_and_counts():
    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    snap = t.snapshot()
    assert snap.total == 4 and snap.done == 0 and snap.overall == 0 and snap.state == "idle"
    t.on_event({"kind": "step-start", "step": "a"})
    clk.t += 60
    t.on_event({"kind": "step-passed", "step": "a"})
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.5, "message": "rendering"})
    snap = t.snapshot()
    total = sum(DEFAULT_SECONDS[s] for s in ("capture-inventory", "stack-render", "encode-final", "efm-select"))
    want = (DEFAULT_SECONDS["capture-inventory"] + 0.5 * DEFAULT_SECONDS["stack-render"]) / total
    assert abs(snap.overall - want) < 1e-9
    assert snap.done == 1 and snap.state == "running" and snap.headline() == "Running b"
    assert snap.current[0].message == "rendering"


def test_step_eta_needs_basis():
    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.5})
    assert t.step_eta("b") is None                      # no time has passed yet: no estimate
    clk.t += 100
    assert abs(t.step_eta("b") - 100) < 1e-6
    t.on_event({"kind": "progress", "step": "b", "fraction": None, "message": "working"})
    assert t.step_eta("b") is None                      # indeterminate step: never an invented ETA


def test_overall_eta_needs_history_and_ignores_other_stages_speed(tmp_path):
    clk = Clock()
    tm = Timings(tmp_path / "t.json")
    for stage in ("capture-inventory", "stack-render", "encode-final", "efm-select"):
        tm.record(stage, 1000)
    t = ProgressTracker(plan(), timings=tm, clock=clk)
    assert t.snapshot().overall_eta == 2000             # three kinds of work, two steps of one kind (ADR 0033)
    chain = {"steps": [{**s, "after": ["abcd"[i - 1]] if i else []} for i, s in enumerate(plan()["steps"])]}
    assert ProgressTracker(chain, timings=tm, clock=clk).snapshot().overall_eta == 4000
    # no history: unknown, and a fast finished step must not make the rest look quick
    t2 = ProgressTracker(plan(), clock=clk)
    assert t2.snapshot().overall_eta is None
    t2.on_event({"kind": "step-start", "step": "a"})
    clk.t += 24                                          # a 24 s inventory against a 600 s default
    t2.on_event({"kind": "step-passed", "step": "a"})
    t2.on_event({"kind": "step-start", "step": "b"})
    t2.on_event({"kind": "progress", "step": "b", "fraction": 0.0, "message": "pass 1"})
    clk.t += 400
    assert t2.snapshot().overall_eta is None
    # a failed/blocked step makes the run unable to finish: no ETA
    t.on_event({"kind": "step-blocked", "step": "b", "issues": ["space"]})
    assert t.snapshot().overall_eta is None


def test_running_step_slower_than_history_gives_no_figure(tmp_path):
    clk = Clock()
    tm = Timings(tmp_path / "t.json")
    tm.record("stack-render", 100)
    p = {"steps": [{"id": "b", "stage": "stack-render"}]}
    t = ProgressTracker(p, timings=tm, clock=clk)
    t.on_event({"kind": "step-start", "step": "b"})
    clk.t += 50
    assert t.snapshot().overall_eta == 50
    clk.t += 100
    assert t.snapshot().overall_eta is None


def test_timings_persist_median_and_ignore_instant_steps(tmp_path):
    p = tmp_path / "x" / "timings.json"
    tm = Timings(p)
    for v in (100, 300, 200):
        tm.record("encode-final", v)
    tm.record("encode-final", 0.2)
    again = Timings(p)
    assert again.median("encode-final") == 200 and len(again.data["encode-final"]) == 3
    (tmp_path / "bad.json").write_text("{nope")
    assert Timings(tmp_path / "bad.json").data == {}


def test_failure_waiting_and_resume_state():
    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    t.load_state({"steps": {"a": {"status": "passed"}, "d": {"status": "awaiting-review"}}})
    snap = t.snapshot()
    assert snap.done == 1 and snap.state == "waiting" and snap.headline() == "Waiting for you: d"
    t.load_state({"steps": {"b": {"status": "running"}}})      # a dead run's "running" is shown as interrupted
    snap = t.snapshot()
    assert t.steps["b"].status == "interrupted" and not snap.current and snap.state == "failed"
    assert "interrupted" in snap.headline()
    t.on_event({"kind": "step-failed", "step": "b", "issues": ["boom"]})
    snap = t.snapshot()
    assert snap.state == "failed" and "boom" in snap.failed[0].detail
    t.on_event({"kind": "step-start", "step": "b"})
    assert t.snapshot().state == "running"
    for sid in "bcd":
        t.on_event({"kind": "step-passed", "step": sid})
    assert t.snapshot().state == "finished" and t.snapshot().overall == 1.0


def test_pause_does_not_count_as_working_time():
    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.5})
    clk.t += 100
    t.on_event({"kind": "paused"})
    clk.t += 5000                                       # a long pause
    assert t.snapshot().paused and t.snapshot().headline() == "Paused"
    assert t.snapshot().steps[1].elapsed(t.paused_at) == 100
    t.on_event({"kind": "resumed"})
    assert not t.snapshot().paused
    assert abs(t.step_eta("b") - 100) < 1e-6            # still 100 s elapsed at 50%: ETA unaffected by the pause


def test_resumed_step_time_left_ignores_what_was_already_done():
    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.5, "start_fraction": 0.5})
    clk.t += 100
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.6, "start_fraction": 0.5})
    # 10 % in 100 s from a start of 50 %: 40 % left is 400 s (not 67 s as if all 60 % had been done in 100 s)
    assert abs(t.step_eta("b") - 400) < 1e-6


def test_a_step_waiting_for_the_heavy_slot_is_waiting_not_interrupted():
    """S02E11 2026-12-02: the saved "interrupted" from before a crash stayed while the new run only waited for the
    heavy slot, and the banner said the step "was interrupted"."""
    from fstk.workflow.progress import STATUS_WORDS

    t = ProgressTracker(plan(), clock=Clock())
    t.load_state({"steps": {"a": {"status": "passed"}, "b": {"status": "running"}}})     # dead run: interrupted
    assert t.snapshot().failed
    t.on_event({"kind": "step-waiting", "step": "b",
                "detail": "waiting for DS9:S02E12 encode (one heavy job at a time)"})
    snap = t.snapshot()
    assert t.steps["b"].status == "queued" and STATUS_WORDS["queued"] == "waiting"
    assert not snap.failed and not snap.current and snap.state != "failed"
    assert snap.headline() == "Waiting to start b: waiting for DS9:S02E12 encode (one heavy job at a time)"
    t.on_event({"kind": "step-start", "step": "b"})
    assert t.snapshot().current and t.snapshot().headline() == "Running b"


def test_steps_left_interrupted_by_a_restart_read_pending_once_the_run_is_going():
    """S02E11 2026-12-02: after a restart, the queue's tracker read the state just before the engine reset the
    left-over "interrupted" steps to pending: they showed "interrupted" and the banner said "Video trim was
    interrupted" while the run was going. They are pending (not reached yet), and not a problem."""
    t = ProgressTracker(plan(), clock=Clock())
    t.load_state({"steps": {"a": {"status": "passed"},
                            "b": {"status": "interrupted", "started_utc": "2026-12-02T10:00:00+00:00"},
                            "c": {"status": "interrupted"}, "d": {"status": "interrupted"}}})
    assert t.snapshot().failed                                  # a stopped run: interrupted is worth a look
    t.on_event({"kind": "verified", "step": ""})               # the first word from the run going now
    snap = t.snapshot()
    assert [t.steps[s].status for s in "bcd"] == ["pending"] * 3 and not snap.failed
    t.on_event({"kind": "step-start", "step": "b"})
    assert t.steps["b"].status == "running" and t.steps["c"].status == "pending"


def test_upcoming_steps_read_pending_and_only_a_real_block_reads_blocked():
    """Owner 2026-12-02: "Pending" for every step not reached yet: never started, or held only because a step before
    it has not passed (still to run, or waiting for a review). A step blocked for a reason of its own stays blocked."""
    from fstk.workflow.progress import STATUS_WORDS

    t = ProgressTracker(plan(), clock=Clock())
    t.load_state({"steps": {"a": {"status": "awaiting-review"},
                            "b": {"status": "blocked", "blocked_by": ["a"]},
                            "c": {"status": "blocked", "issues": ["SPACE FAIL | target=D:\\\\ | free=0.0 GiB"]},
                            "d": {"status": "cancelled"}}})
    shown = {sid: STATUS_WORDS[st.shown_status] for sid, st in t.steps.items()}
    assert shown == {"a": "needs you", "b": "pending", "c": "blocked", "d": "pending"}
    assert STATUS_WORDS["pending"] == "pending" and STATUS_WORDS["queued"] == "waiting"


def test_a_download_reports_bytes_speed_and_time_left_from_its_rate():
    """Owner 2026-12-14 (plan 2026-12-12): a 410 GB download showed nothing for minutes and read "0%"."""
    from fstk.core.rate import GIB, MB
    from fstk.workflow.progress import percent

    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    total = 410 * GIB
    t.on_event({"kind": "step-start", "step": "a"})
    done = 0
    for _ in range(40):
        clk.t += 1
        done += 50 * MB
        t.on_event({"kind": "progress", "step": "a", "fraction": done / total, "message": "x-L1.tbc 2/80 GiB",
                    "bytes_done": done, "bytes_total": total, "phase": "move"})
    assert "of 410.0 GiB · 50 MB/s" in t.transfer_line("a")
    assert t.step_eta("a") == pytest.approx((total - done) / (50 * MB), rel=0.02)   # 0.5% gained: no 3% rule
    assert percent(done / total) == "0.5%" and percent(0.37) == "37%"
    for _ in range(31):                                        # no bytes for half a minute
        clk.t += 1
        t.on_event({"kind": "progress", "step": "a", "fraction": done / total, "bytes_done": done,
                    "bytes_total": total, "phase": "move"})
    assert t.step_eta("a") is None and "stalled" in t.transfer_line("a")


def test_reading_files_already_here_has_its_own_time_left():
    from fstk.core.rate import GIB, MB

    clk = Clock()
    t = ProgressTracker(plan(), clock=clk)
    t.on_event({"kind": "step-start", "step": "a"})
    read = 0
    for _ in range(30):
        clk.t += 1
        read += 400 * MB
        t.on_event({"kind": "progress", "step": "a", "fraction": 0.5, "bytes_done": read, "bytes_total": 80 * GIB,
                    "phase": "check"})
    assert t.transfer_line("a").startswith("checking files already here: about")


def test_archive_download_tracks_each_active_file_and_its_own_speed():
    from fstk.core.rate import MB

    clk = Clock()
    t = ProgressTracker({"steps": [{"id": "download", "stage": "archive-download"}]}, clock=clk)
    total_a, total_b = 300 * MB, 100 * MB
    t.on_event({"kind": "step-start", "step": "download"})
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": 100 * MB, "total": total_a, "state": "starting"}})
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "P1.tbc", "done": 0, "total": total_b, "state": "starting"}})
    clk.t += 1
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": 110 * MB, "total": total_a,
                                  "state": "downloading"}})
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "P1.tbc", "done": 20 * MB, "total": total_b,
                                  "state": "downloading"}})
    clk.t += 11
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": 210 * MB, "total": total_a,
                                  "state": "downloading"}})
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "P1.tbc", "done": 80 * MB, "total": total_b,
                                  "state": "downloading"}})

    files = {f.name: f for f in t.active_file_transfers()}
    assert files["L1.tbc"].done == 210 * MB and files["P1.tbc"].done == 80 * MB
    assert files["L1.tbc"].rate > files["P1.tbc"].rate
    assert "L1.tbc — 70% · 10 MB/s" in file_transfer_line(files["L1.tbc"])
    assert "P1.tbc — 80% · 7.3 MB/s" in file_transfer_line(files["P1.tbc"])

    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": 50 * MB, "total": total_a, "state": "checking"}})
    files = {f.name: f for f in t.active_file_transfers()}
    assert "checking MD5 17%" in file_transfer_line(files["L1.tbc"])
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": 210 * MB, "total": total_a, "state": "waiting"}})
    assert file_transfer_line({f.name: f for f in t.active_file_transfers()}["L1.tbc"]).endswith("retrying")
    t.on_event({"kind": "progress", "step": "download",
                "file_progress": {"name": "L1.tbc", "done": total_a, "total": total_a, "state": "verified"}})
    assert [f.name for f in t.active_file_transfers()] == ["P1.tbc"]
    t.on_event({"kind": "step-passed", "step": "download"})
    assert not t.active_file_transfers()


def test_usual_speeds_are_kept_per_route_beside_the_timings(tmp_path):
    """Owner 2026-12-14 (ETA plan part 3): each machine keeps its usual speed per route; a short or tiny run is no
    basis; a second writer's figures are not lost."""
    from fstk.core.rate import ARCHIVE, DIRECT, MB

    p = tmp_path / "timings.json"
    tm, other = Timings(p), Timings(p)
    tm.record_rate(ARCHIVE, 600 * 50 * MB, 600)
    tm.record_rate(ARCHIVE, 600 * 70 * MB, 600)
    tm.record_rate(ARCHIVE, 10 * MB, 600)                  # too little moved
    tm.record_rate(ARCHIVE, 1000 * MB, 5)                  # too short
    other.record("encode-final", 300)                       # written by another window since it was read
    other.record_rate(DIRECT, 600 * 110 * MB, 600)
    again = Timings(p)
    assert again.usual_rate(ARCHIVE) == 60 * MB and again.usual_rate(DIRECT) == 110 * MB
    assert again.median("encode-final") == 300 and again.usual_rate("to-share") is None


def test_a_download_not_yet_started_is_estimated_from_its_bytes_at_the_usual_speed(tmp_path):
    """Instead of the median of earlier downloads (which differ in size), the bytes left at this machine's usual
    speed; a finished download adds its own speed to the history."""
    from fstk.core.rate import ARCHIVE, MB

    clk = Clock()
    tm = Timings(tmp_path / "t.json")
    tm.record("archive-download", 99999)                    # a duration median that must not be used
    tm.record_rate(ARCHIVE, 600 * 50 * MB, 600)
    p = {"steps": [{"id": "dl", "stage": "archive-download"}]}
    t = ProgressTracker(p, timings=tm, clock=clk)
    t.bytes_hint = {"dl": 360_000 * MB}
    assert t.snapshot().overall_eta == pytest.approx(7200)
    t.bytes_hint = {"dl": 0}                                 # everything already here
    assert t.snapshot().overall_eta == 0
    t.on_event({"kind": "step-start", "step": "dl"})
    done = 0
    for _ in range(120):
        clk.t += 1
        done += 80 * MB
        t.on_event({"kind": "progress", "step": "dl", "fraction": None, "bytes_done": done,
                    "bytes_total": 20_000 * MB, "phase": "move"})
    t.on_event({"kind": "step-passed", "step": "dl"})
    assert Timings(tmp_path / "t.json").rates[ARCHIVE] == [50 * MB, 80 * MB]


def test_without_timing_names_the_steps_that_keep_the_run_estimate_unknown(tmp_path):
    clk = Clock()
    tm = Timings(tmp_path / "t.json")
    tm.record("encode-final", 1000)                          # only encode has run on this machine before
    t = ProgressTracker(plan(), timings=tm, clock=clk)
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.25})
    clk.t += 100
    assert t.step_eta("b") == pytest.approx(300)             # the running step has its own estimate
    assert t.snapshot().overall_eta is None
    assert t.without_timing() == ["a", "d"]                  # b has its rate; c has history


@pytest.mark.gui
def test_the_run_line_gives_the_running_steps_time_and_names_what_has_no_timing(tmp_path, qtbot):
    """Owner 2026-12-17: the line under the headline said "time left: not known yet" while the running step's
    row showed "≈6m 58s left"."""
    from fstk.ui.progress_panel import ProgressPanel

    clk = Clock()
    t = ProgressTracker(plan(), timings=Timings(tmp_path / "t.json"), clock=clk)
    panel = ProgressPanel()
    qtbot.addWidget(panel)
    panel.set_tracker(t)
    t.on_event({"kind": "step-start", "step": "b"})
    t.on_event({"kind": "progress", "step": "b", "fraction": 0.25})
    clk.t += 100
    panel.refresh()
    line = panel.detail.text()
    assert "not known yet (needs timings" not in line
    assert "about 5m 00s left" in line and "whole run: not known yet" in line and "never timed" in line


def test_a_new_byte_counter_does_not_count_its_starting_point_as_speed():
    """Owner 2026-12-21: sidecars (MB) then the item resumed at 300 GiB showed 981 MB/s; the files moved ~7 MB/s."""
    t = [0.0]
    tr = ProgressTracker({"job": "x", "episode": "DS9:S01E20",
                          "steps": [{"id": "d", "stage": "archive-download", "after": []}]}, clock=lambda: t[0])
    tr.on_event({"kind": "step-start", "step": "d"})
    gib = 1024 ** 3
    for i in range(5):
        t[0] += 2
        tr.on_event({"kind": "progress", "step": "d", "fraction": 0.0, "bytes_done": i * 20_000_000,
                     "bytes_total": 100_000_000, "phase": "move"})
    for i in range(30):
        t[0] += 10
        tr.on_event({"kind": "progress", "step": "d", "fraction": 0.6, "bytes_done": 300 * gib + i * 70_000_000,
                     "bytes_total": 459 * gib, "phase": "move"})
    assert tr.steps["d"].rate.rate() == pytest.approx(7e6, rel=0.05)


def test_summary_speed_and_time_left_agree_with_the_files_rows():
    """Minty 2026-12-21 (S03E16): the summary said 6.2 MB/s and 2 h 42 min while its only file said 2.6 MB/s and
    6 h 57 min. The other file had downloaded while this one re-read its partial data, and the step's estimator
    flipped to "check" between every two reports, so download seconds went uncounted."""
    from fstk.workflow.progress import file_row

    t = [0.0]
    gib = 1024 ** 3
    tr = ProgressTracker({"job": "x", "episode": "DS9:S03E16",
                          "steps": [{"id": "d", "stage": "archive-download", "after": []}]}, clock=lambda: t[0])
    tr.on_event({"kind": "step-start", "step": "d"})
    total, small, big, part = int(75.8 * gib), int(2.48 * gib), int(73.32 * gib), int(8 * gib)
    a, checked = 0, 0

    def ev(**kw):
        tr.on_event({"kind": "progress", "step": "d", "fraction": 0.1, **kw})

    ev(bytes_done=part, bytes_total=total, phase="wait", file_progress={"name": "P1.tbc", "done": part, "total": big,
                                                                        "state": "starting"})
    ev(bytes_done=part, bytes_total=total, phase="wait", file_progress={"name": "L1.tbc", "done": 0, "total": small,
                                                                        "state": "starting"})
    while a < small:                         # L1 downloads at 3 MB/s while P1 re-reads its 8 GiB, reports interleaved
        t[0] += 0.25
        checked = min(part, checked + int(3e6))
        ev(bytes_done=checked, bytes_total=part, phase="check",
           file_progress={"name": "P1.tbc", "done": checked, "total": big, "state": "checking"})
        t[0] += 0.75
        a = min(small, a + int(3e6))
        ev(bytes_done=part + a, bytes_total=total, phase="move",
           file_progress={"name": "L1.tbc", "done": a, "total": small, "state": "downloading"})
    ev(bytes_done=part + small, bytes_total=total, phase="move",
       file_progress={"name": "L1.tbc", "done": small, "total": small, "state": "verified"})
    p = part
    for _ in range(1500):                    # only P1 now, at 2.6 MB/s
        t[0] += 1
        p += int(2.6e6)
        ev(bytes_done=p + small, bytes_total=total, phase="move",
           file_progress={"name": "P1.tbc", "done": p, "total": big, "state": "downloading"})
    (only,) = tr.file_transfers("d")
    row = file_row(only)
    assert "2.6 MB/s" in row.detail and tr.transfer_line("d").endswith("2.6 MB/s")
    assert tr.step_eta("d") == pytest.approx(row.left_s, rel=0.01)       # one file left: the same time left


def test_the_last_captures_sound_after_the_download_is_said_and_never_called_stalled():
    """Owner 2026-12-24 (S02E06): "382.3 of 382.3 GiB · stalled 114 s · 1 file downloading" while the last capture's
    sound was being decoded. ""Stalled" is a poor label for this … just say that.\""""
    gib = 1024 ** 3
    t = [0.0]
    tr = ProgressTracker({"job": "intake-x", "episode": "DS9:S02E06",
                          "steps": [{"id": "d", "stage": "archive-download", "after": []}]}, clock=lambda: t[0])
    tr.on_event({"kind": "step-start", "step": "d"})

    def ev(done, name, had, total, state):
        tr.on_event({"kind": "progress", "step": "d", "fraction": done / (100 * gib), "bytes_done": done,
                     "bytes_total": 100 * gib, "file_progress": {"name": name, "done": had, "total": total,
                                                                 "state": state}})

    title = "Decoding the sound of capture P2"
    for i in range(100):
        t[0] += 5
        ev(i * gib, "P1.tbc", i * gib, 100 * gib, "downloading")
        ev(i * gib, title, 0, 1000, "preparing")
    assert tr.finishing("d") == "" and "MB/s" in tr.transfer_line("d")
    other = next(f for f in tr.file_transfers("d") if f.name == title)
    assert "still downloading" in file_row(other).detail
    ev(100 * gib, "P1.tbc", 100 * gib, 100 * gib, "verified")
    t[0] += 114
    ev(100 * gib, title, 400, 1000, "preparing")
    t[0] += 114
    line = tr.transfer_line("d")
    assert line == "All 100.0 GiB are here · Decoding the sound of capture P2 (40%)" and tr.step_eta("d") is None
    (only,) = tr.file_transfers("d")
    assert file_row(only, last=True).detail == "every capture is here; the download step ends when this is done"

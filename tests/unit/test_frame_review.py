"""ADR 0054 (owner 2026-12-29): the frames can be looked at as soon as the picture check is done, and once more after they
were made again as a person asked."""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import ClassVar

import numpy as np
import pytest

from fstk.manifest.model import Manifest
from fstk.quality import framereview as fr
from fstk.stages.base import Stage, StepOutput, StepPlan, get_stage, register
from fstk.ui.services import PendingReview, Services
from fstk.workflow.engine import Engine
from tests.unit.test_carry_on import SLOW
from tests.unit.test_engine import EP, env, plan, step  # noqa: F401
from tests.unit.test_skip_reviews import TFinalCheck  # noqa: F401

RUNS: list[str] = []
FIX = {"first": 24, "last": 24, "action": "interpolate", "note": "a white line"}


def _report(*frames, crop=None):
    return {"raster": [720, 480], "geometry": {"crop": crop or {"left": 8, "top": 4, "right": 0, "bottom": 0}, "sar": "8:9"},
            "dropouts": {"cut_off": 0, "likely_count": len(frames), "residual": [
                {"frame": n, "x": 58, "y": 54, "w": 20, "h": 3, "strength": s, "reason": "no clean surround"} for n, s in frames]}}


# ------------------------------------------------------------------ what waits for a look
def test_what_waits_and_what_was_said_about_it():
    m = Manifest.new(EP, title="t")
    m.set("video.frames", 60, by="t")
    report = _report((24, 5.0), (40, 90.0), (30, 7.0))
    report["dropouts"]["residual"] += [{"frame": 50, "x": 0, "y": 0, "w": 3, "h": 2, "strength": 99.0},      # cut off
                                       {"frame": 51, "x": 60, "y": 60, "w": 3, "h": 2}]                      # movement
    assert [r["frame"] for r in fr.flagged(report)] == [40, 30, 24]                              # the plainest first
    assert [r["frame"] for r in fr.waiting(m, report)[0]] == [40, 30, 24] and fr.waiting(m, report)[1] == []

    m.set("video.manual_fixes", [FIX, {"first": 9, "last": 9, "action": "leave", "note": ""}], by="op")
    m.set(fr.KEY, fr.remember(m, frames=[40]), by="op")
    frames, fixes = fr.waiting(m, report)
    assert [r["frame"] for r in frames] == [30] and fixes == [FIX]           # 24 is seen with its fix; "leave" makes nothing
    assert fr.summary(frames, fixes) == "To look at: 1 frame you had made again and 1 frame that may be damaged."
    m.set(fr.KEY, fr.remember(m, frames=[30], fixes=[FIX]), by="op")
    assert fr.waiting(m, report) == ([], []) and fr.said(m)["frames"] == [30, 40]
    m.set("video.manual_fixes", [{**FIX, "action": "ld-patch", "rect": [50, 50, 20, 4], "src": -1}], by="op")
    assert len(fr.waiting(m, report)[1]) == 1                                # another way: to be seen again
    m.set("video.head_trim", 12, by="t")
    assert fr.said(m) == {"frames": [], "fixes": [], "spots": []}                         # the numbers mean other frames now


# ------------------------------------------------------------------ the run
@register
class TFixes(Stage):
    id = "t-fixes"
    writes_artifacts = ("manualfix_report",)

    def plan(self, ctx, params):
        return StepPlan(self.id, params, outputs=[ctx.root("reports") / f"fixes-{len(RUNS)}.txt"])

    def run(self, ctx, plan):
        RUNS.append("fixes")
        plan.outputs[0].parent.mkdir(parents=True, exist_ok=True)
        plan.outputs[0].write_text(json.dumps(ctx.manifest.get("video.manual_fixes")))
        return StepOutput(artifacts={"manualfix_report": {"root": "reports", "name": plan.outputs[0].name}})


@register
class TPicture(Stage):
    id = "t-picture"
    review = "flagged-frames"
    redo_from = "t-fixes"

    def review_evidence(self, outputs):
        return [p for p in outputs if p.suffix == ".json"]

    def plan(self, ctx, params):
        n = len(RUNS)
        return StepPlan(self.id, params, outputs=[ctx.root("reports") / f"quality-video-{n}.json", ctx.root("work") / f"big-{n}.mkv"])

    def run(self, ctx, plan):
        RUNS.append("picture")
        report = _report((24, 5.0), (40, 90.0))
        for p, text in zip(plan.outputs, (json.dumps(report), "big"), strict=True):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        return StepOutput(needs_review=any(fr.waiting(ctx.manifest, report)))


@register
class THelper(Stage):
    id = "t-helper"
    helps_review_of = "t-final-check"

    def plan(self, ctx, params):
        return StepPlan(self.id, params)

    def run(self, ctx, plan):
        RUNS.append("helper")
        return StepOutput()


@pytest.fixture
def go(env):  # noqa: F811
    prof, ws, _src, ledger = env
    with ws.store.transaction(by="t", reason="setup") as m:
        m.set("video.frames", 60, by="t")
    RUNS.clear()
    SLOW.update(on=False, stopped=0, started=threading.Event())
    events: list[dict] = []
    p = plan("delivery-1", step("fixes", "t-fixes"), step("vq", "t-picture", after=["fixes"]),
             step("encode", "t-slow-carry", after=["vq"]), step("qc", "t-final-check", after=["encode"]),
             step("report", "t-helper", after=["qc"]), step("join", "t-measure", after=["report"], source=str(env[2])))

    def engine():
        return Engine(prof, p, actor="op", ledger=ledger, events=events.append)

    def run(carry_on=True, **ui):
        prof.ui = {"carry_on": carry_on, **ui}
        return engine().run()["steps"]
    run.events, run.prof, run.ws, run.engine, run.svc = events, prof, ws, engine, Services(prof)
    return run


def _review(go) -> PendingReview:
    got = go.svc.frames_review(EP)
    assert got is not None and [Path(p).suffix for p in got.evidence] == [".json"]       # not the big file
    return got


def test_the_look_opens_before_the_encode_and_again_on_what_was_made(go):
    st = go(carry_on=False)
    assert st["vq"]["status"] == "awaiting-review" and st["encode"]["status"] == "blocked"        # nothing encoded yet
    go.svc.change_frames(EP, _review(go), fixes=[FIX], scenes=None, seen=[40], actor="op")
    assert go.svc.frames_review(EP) is None                                                       # answered: not listed any more
    st = go(carry_on=False)
    assert RUNS == ["fixes", "picture"] * 2                                                       # from the fixes on, once
    assert st["vq"]["status"] == "awaiting-review" and st["encode"]["status"] == "blocked"
    assert "note" in json.loads((go.prof.root("reports", EP) / "fixes-2.txt").read_text())[0]
    go.svc.approve_frames(EP, _review(go), actor="op", note="good")
    st = go(carry_on=False)
    assert st["encode"]["status"] == "passed" and RUNS.count("picture") == 2
    assert fr.waiting(go.ws.store.load(), _report((24, 5.0), (40, 90.0))) == ([], [])


def test_the_run_works_on_meanwhile_and_the_encode_starts_again_with_the_new_frames(go):
    SLOW["on"] = True
    engine, out = go.engine(), {}
    go.prof.ui = {"carry_on": True}
    t = threading.Thread(target=lambda: out.update(engine.run()["steps"]))
    t.start()
    assert SLOW["started"].wait(10)
    SLOW["started"].clear()
    time.sleep(0.05)
    go.svc.change_frames(EP, _review(go), fixes=[FIX], scenes=None, seen=[40], actor="op")
    assert SLOW["started"].wait(10) and SLOW["stopped"] == 1 and RUNS == ["fixes", "picture"] * 2
    SLOW["on"] = False
    t.join(20)
    assert out["encode"]["status"] == "passed" and out["vq"]["review_open"]                      # the new frame waits for a look
    assert not any(e["kind"] == "step-failed" for e in go.events)
    assert out["qc"]["status"] == "awaiting-review"


def test_the_final_review_has_its_report_and_nothing_after_it_runs(go):
    st = go()
    assert st["qc"]["status"] == "awaiting-review" and st["report"]["status"] == "passed" and st["join"]["status"] == "blocked"
    p = next(p for p in go.svc.pending_reviews(EP) if p.review == "delivery")
    go.svc.decide(EP, p, decision="APPROVED", note="watched", actor="op")                         # closes the frames' look too
    assert go.svc.pending_reviews(EP) == []
    st = go()
    assert all(s["status"] == "passed" for s in st.values()) and RUNS == ["fixes", "picture", "helper"]


def test_with_reviews_skipped_nothing_waits(go):
    st = go(skip_reviews=True)
    assert all(s["status"] == "passed" for s in st.values()) and st["vq"]["review_skipped"]
    assert go.svc.frames_review(EP) is None


def test_a_picture_made_before_this_review_existed_is_still_taken_over(go):
    go(skip_reviews=True)
    path = go.ws.job_dir("delivery-1") / "state.json"
    doc = json.loads(path.read_text())
    for k in ("review_detail", "review_needed", "review_skipped"):
        doc["steps"]["vq"].pop(k, None)
    path.write_text(json.dumps(doc))
    p = plan("delivery-2", step("fixes", "t-fixes"), step("vq", "t-picture", after=["fixes"]))
    st = Engine(go.prof, p, actor="op", ledger=None).run()["steps"]
    assert st["vq"].get("carried_from") == "delivery-1" and RUNS.count("picture") == 1


def test_a_delivery_takes_over_what_was_made_again_since(go):
    """The Mac 2026-12-29, S01E14: approved with two frames redrawn, and "Make the finished file" made it all once more."""
    go(skip_reviews=True)
    chain = (step("fixes", "t-fixes"), step("vq", "t-picture", after=["fixes"]), step("encode", "t-slow-carry", after=["vq"]))
    Engine(go.prof, plan("frame-fixes-20261230t030956", *chain), actor="op", ledger=go.engine().ledger).run()
    assert RUNS.count("fixes") == 2
    st = Engine(go.prof, plan("delivery-3", *chain), actor="op", ledger=go.engine().ledger).run()["steps"]
    assert {s.get("carried_from") for s in st.values()} == {"frame-fixes-20261230t030956"} and RUNS.count("fixes") == 2


def test_the_real_steps_are_joined_that_way():
    vq = get_stage("video-quality")
    assert vq.redo_from == "frame-fixes" and get_stage("episode-report").helps_review_of == "qc-report"
    names = ["quality-video-1.json", "ivtc-finish-x.vpy", "chain-lossless-x.mkv", "quality-fixes-x.tsv"]
    assert [p.name for p in vq.review_evidence([Path(n) for n in names])] == names[:2]


def test_a_remake_of_a_few_frames_has_times_of_its_own(tmp_path):
    from fstk.workflow.progress import ProgressTracker, Timings

    timings, now = Timings(tmp_path / "t.json"), [0.0]
    for _ in range(3):
        timings.record("video-quality", 3600.0)
    t = ProgressTracker({"job": "j", "steps": [{"id": "vq", "stage": "video-quality", "after": []}]}, timings=timings, clock=lambda: now[0])
    t.on_event({"kind": "step-start", "step": "vq"})
    t.on_event({"kind": "progress", "step": "vq", "message": "m", "fraction": 0.05, "way": "few"})
    now[0] = 90.0
    t.on_event({"kind": "step-passed", "step": "vq"})
    assert timings.median("video-quality") == 3600.0 and timings.median("video-quality/few") == 90.0


# ------------------------------------------------------------------ the window
class _Script:
    """Stands in for VapourSynth: frame n is gray n, with a white line in the damaged ones unless they are mended."""
    mended: set = set()  # noqa: RUF012

    @classmethod
    def from_profile(cls, _profile):
        return cls()

    def info(self, _script):
        return {"width": 712, "height": 476, "frames": 60}

    def frames(self, script, first, last, *, width, height, pix_fmt, cancel=None):
        parts = re.findall(r"_look\[(\d+):(\d+)\]", script.read_text())            # the frames the cut-down script gives
        numbers = [n for a, b in parts for n in range(int(a), int(b))][first:last + 1]
        out = np.stack([np.full((height, width, 3), 40 + n, np.uint8) for n in numbers])
        for i, n in enumerate(numbers):
            if n in {24, 40} - self.mended:
                out[i, 50:53, 50:70] = 255
        return out


@pytest.fixture
def window(tmp_path, qtbot, monkeypatch):
    from PIL import Image

    from fstk.config.profile import SCHEMA, Profile
    from fstk.core.hashing import Fingerprint
    from fstk.tools import vapoursynth
    from fstk.ui import reviews
    from fstk.workflow.engine import EpisodeWorkspace

    monkeypatch.setattr(vapoursynth, "VapourSynth", _Script)
    monkeypatch.setattr(_Script, "mended", set())
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m")})
    ws = EpisodeWorkspace(prof, EP)
    m = Manifest.new(EP, title="t")
    m.set("video.frames", 60, by="t")
    m.set("mode.dvd_reference_available", False, by="op")
    ws.store.create(m, by="t", reason="setup")
    reports, scripts = prof.root("reports", EP), prof.root("scripts", EP)
    reports.mkdir(parents=True)
    scripts.mkdir(parents=True)

    def make(fixed: bool = False):
        """A picture check that has just passed and waits; ``fixed``: with frame 24 made again."""
        run = "2" if fixed else "1"
        report, script = reports / f"quality-video-{run}.json", scripts / f"ivtc-finish-{run}.vpy"
        report.write_text(json.dumps(_report(*([] if fixed else [(24, 5.0)]), (40, 90.0))))
        script.write_text("x")
        if fixed:
            _Script.mended = {24}
            old = np.full((480, 720, 3), 64, np.uint8)
            old[54:57, 58:78] = 255
            Image.fromarray(old).save(reports / "24.png")
            (reports / "frame-fixes-1.json").write_text(json.dumps({"fixes": [
                {**FIX, "status": "applied", "method": "RIFE 4.26, x", "pictures": [{"frame": 24, "captured": "24.png", "redrawn": "24.png"}]}]}))
            with ws.store.transaction(by="t", reason="made") as doc:
                doc.set_artifact("manualfix_report", root="reports", name="frame-fixes-1.json")
        job = ws.job_dir("j")
        job.mkdir(parents=True, exist_ok=True)
        (job / "state.json").write_text(json.dumps({"steps": {"video-quality": {
            "status": "awaiting-review", "stage": "video-quality", "finished_utc": f"2026-12-29T0{run}:00:00+00:00",
            "outputs": [Fingerprint.of(p).to_dict() for p in (report, script)]}}}))
        svc = Services(prof)
        dlg = reviews.DeliveryReview(svc, str(EP), actor="op", frames=svc.frames_review(EP))
        qtbot.addWidget(dlg)
        return dlg
    make.ws, make.prof = ws, prof
    return make


@pytest.mark.gui
def test_the_window_before_the_encode_shows_the_frames_and_takes_both_answers(window, qtbot):
    from tests.unit.test_tooltips import _none_missing

    dlg = window()
    dlg.show()
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)
    assert dlg.place["first"] == 40 and [c["frame"] for c in dlg.around._cells] == [38, 39, 40, 41, 42]      # the plainest
    assert dlg.around._cells[2]["marks"] == [(50, 50, 20, 3)] and dlg.fix_ctx["aspect"] == 8 / 9
    assert not dlg.approve_button.isVisible() and not dlg.play_button.isVisible() and not dlg.tabs.isTabVisible(0)
    assert dlg.keep_frames_button.isVisible() and dlg.keep_frames_button.isEnabled() and not dlg.change_frames_button.isEnabled()
    _none_missing(dlg, "frames before the encode")
    dlg.choose_fix("leave")
    dlg.moments.setCurrentRow(1)
    qtbot.waitUntil(lambda: dlg.choice_buttons["before"].isEnabled(), timeout=20000)      # a spot can be copied once it is seen
    dlg.choose_fix("before")
    assert dlg.change_frames_button.isEnabled() and not dlg.keep_frames_button.isEnabled()
    qtbot.waitUntil(lambda: any("with the fix" in c["label"] for c in dlg.near._cells), timeout=20000)
    with qtbot.waitSignal(dlg.decided):
        dlg.change_frames_button.click()
    m = window.ws.store.load()
    assert [(f["first"], f["action"]) for f in m.get("video.manual_fixes")] == [(24, "ld-patch")]
    assert fr.said(m)["frames"] == [40] and fr.said(m)["spots"] == [[24, [[58, 54, 20, 3]]]] and window.ws.approvals.history("flagged-frames")[-1]["decision"] == "REJECTED"


@pytest.mark.gui
def test_frames_made_again_are_shown_as_captured_and_new_and_can_be_kept_or_taken_back(window, qtbot):
    with window.ws.store.transaction(by="op", reason="x") as m:
        m.set("video.manual_fixes", [FIX], by="op")
        m.set(fr.KEY, fr.remember(m, frames=[40], spots=fr.spots_in(_report((24, 5.0), (40, 9.0)), [FIX])), by="op")
    dlg = window(fixed=True)
    dlg.show()
    assert "1 place made again as you asked" in dlg.fix_intro.text()
    assert "made again" in dlg.moments.item(0).text() and "not looked at yet" in dlg.moments.item(0).text()
    assert "leave as it is" in dlg.moments.item(1).text()                    # answered before: not asked again
    qtbot.waitUntil(lambda: bool(dlg.near._cells), timeout=20000)
    assert [c["label"] for c in dlg.near._cells] == ["24  as captured", "24  new"]
    white = [np.array([dlg._answer[k][24][51, 60, 0]]) for k in ("pictures", "fixed")]
    assert white[0] > 200 and white[1] == 64                                 # the line is in the captured one only
    assert dlg.place["rects"] == [(58, 54, 20, 3)] and dlg.near._cells[0]["image"].width() < 300     # at the marked spot
    assert "RIFE" in dlg.why.text() and dlg.around._cells[2]["label"] == "24  new"
    assert dlg.choice_buttons["keep"].isVisible() and not dlg.choice_buttons["interpolate"].isVisible()
    assert dlg.choice_buttons["leave"].text() == "Go back to the captured frame"

    dlg.choose_fix("leave")
    assert dlg.fix_rows() == [] and "back to the captured frame" in dlg.moments.item(0).text() and dlg.change_frames_button.isEnabled()
    assert [c["label"] for c in dlg.near._cells] == ["23  before", "24  flagged", "25  after"]
    dlg.choose_fix("keep")
    assert [fr.fix_key(f) for f in dlg.fix_rows()] == [fr.fix_key(FIX)] and "keep the new frame" in dlg.moments.item(0).text()
    assert dlg.keep_frames_button.isEnabled() and not dlg.change_frames_button.isEnabled()
    # the Redrawn frames tab opens its frame large too, and flips between captured and new there
    assert dlg.redrawn.table.rowCount() == 1
    dlg._answer = {"pictures": {}, "fixed": {}}                               # as from that tab: nothing read yet
    dlg.redrawn.large_button.click()
    big = dlg._flip_window
    qtbot.waitUntil(lambda: bool(big.cells), timeout=20000)
    assert big.cells[big.at]["frame"] == 24 and big.cells[big.at]["label"] == "Frame 24, new"
    big.step(-1)
    assert big.cells[big.at]["label"] == "Frame 24, as captured"
    big.step(-1)
    assert big.cells[big.at]["frame"] == 23
    big.close()
    with qtbot.waitSignal(dlg.decided):
        dlg.keep_frames_button.click()
    m = window.ws.store.load()
    assert fr.waiting(m, _report((40, 90.0))) == ([], []) and m.get("video.manual_fixes") == [FIX]


@pytest.mark.gui
def test_a_fix_that_could_not_be_made_comes_back_with_the_reason(window, qtbot):
    with window.ws.store.transaction(by="op", reason="x") as m:
        m.set("video.manual_fixes", [FIX], by="op")
        m.set(fr.KEY, fr.remember(m, frames=[24], spots={24: [[58, 54, 20, 3]]}), by="op")
    window(fixed=True).close()
    reports = Services(window.prof).profile.root("reports", EP)
    (reports / "frame-fixes-1.json").write_text(json.dumps({"fixes": [{**FIX, "status": "not made", "why": "it lies beside a cut"}]}))
    svc = Services(window.prof)
    svc.forget_fix_draft(EP)                                                  # of the window above, for the same report
    from fstk.ui import reviews

    dlg = reviews.DeliveryReview(svc, str(EP), actor="op", frames=svc.frames_review(EP))
    qtbot.addWidget(dlg)
    dlg.show()
    assert "could not be made as you asked: it lies beside a cut" in dlg.why.text() and dlg.fix_rows() == []
    assert "not looked at yet" in dlg.moments.item(0).text() and [mo["frame"] for mo in dlg.fix_ctx["moments"]] == [24, 40]
    qtbot.waitUntil(lambda: bool(dlg.near._cells), timeout=20000)
    dlg.choose_fix("after")
    assert dlg.fix_rows()[0]["action"] == "ld-patch" and dlg.change_frames_button.isEnabled()


def test_frames_come_from_the_script_when_there_is_no_file_yet(tmp_path):
    """The real tool, where VapourSynth is installed."""
    import shutil

    from fstk.core.errors import ToolError
    from fstk.quality.look import ScriptFrames, grab
    from fstk.tools.vapoursynth import VapourSynth

    if not shutil.which("vspipe") or not shutil.which("ffmpeg"):
        pytest.skip("needs vspipe and FFmpeg")
    script = tmp_path / "ivtc-finish-x.vpy"
    script.write_text("import vapoursynth as vs\ncore = vs.core\n"
                      "c = [core.std.BlankClip(format=vs.YUV422P10, width=64, height=48, length=1, color=[64 + 40 * n, 512, 512]) for n in range(9)]\n"
                      "core.std.Splice(c).set_output()\n")
    reader = ScriptFrames(VapourSynth(shutil.which("vspipe"), shutil.which("ffmpeg")))
    got = grab(reader, script, 5, 8, 24000 / 1001)
    assert len(got) == 4 and got[0].shape == (48, 64, 3)                     # as many as there are
    want = [40 * n * 255 / 876 for n in (5, 6, 7, 8)]
    assert [abs(float(a[20, 20, 0]) - w) < 1.5 for a, w in zip(got, want, strict=True)] == [True] * 4
    with pytest.raises(ToolError, match="cannot be reached"):
        grab(reader, tmp_path / "gone.vpy", 0, 1, 24.0)


def test_only_the_repairs_near_the_frames_looked_at_are_set_up():
    from fstk.quality import look

    text = ("import vapoursynth as vs\nDROPOUT_FIXES = [(5, 1, 0, -2, 6, 4, 20, 7), (96, 1, 0, -2, 6, 4, 20, 7), (105, -1, 0, 2, 6, 4, 20, 7)]\n"
            "out.set_output()\n")
    few = look.script_for(text, [98, 99, 100, 300])
    assert "DROPOUT_FIXES = [(96, 1, 0, -2, 6, 4, 20, 7)]\n" in few and "Splice([_look[98:101], _look[300:301]])" in few
    assert "DROPOUT_FIXES = []\n" in look.script_for(text, None) and "Splice" not in look.script_for(text, None)
    assert "DROPOUT_FIXES" not in look.script_for("out.set_output()\n", [1])


def test_pictures_made_ready_are_shown_without_the_script(tmp_path):
    from fstk.quality import look

    class Vs:
        asked: ClassVar[list] = []

        def info(self, _script):
            return {"width": 64, "height": 48, "frames": 500}

        def frames(self, script, first, last, **_kw):
            self.asked.append(re.findall(r"\[(\d+):(\d+)\]", script.read_text().splitlines()[-1]))
            return np.stack([np.full((48, 64, 3), int(a) % 251, np.uint8) for x, y in self.asked[-1] for a in range(int(x), int(y))])

    script, work = tmp_path / "scripts" / "ivtc-finish-b.vpy", tmp_path / "work"
    script.parent.mkdir()
    script.write_text("out.set_output()\n")
    old = look.ready_folder(work, tmp_path / "ivtc-finish-a.vpy")
    old.mkdir(parents=True)
    assert look.make_ready(Vs(), script, work, [(100, 100), (300, 301), (0, 0)]) == 14 and not old.exists()
    assert Vs.asked == [[("0", "3"), ("98", "103"), ("298", "304")]]
    reader = look.ScriptFrames(Vs(), work)
    got = look.grab(reader, script, 98, 5, 24.0)
    assert [int(a[0, 0, 0]) for a in got] == [98, 99, 100, 101, 102] and len(Vs.asked) == 1
    # only what is missing is read; a broken picture is read again
    (look.ready_folder(work, script) / "101.png").write_bytes(b"x")
    assert [int(a[0, 0, 0]) for a in look.grab(reader, script, 100, 5, 24.0)] == [100, 101, 102, 103, 104]
    assert Vs.asked[1:] == [[("101", "102"), ("103", "105")]]


@pytest.mark.gui
def test_the_main_window_offers_the_look_and_carries_the_run_on(window, qtbot, monkeypatch):
    from fstk.ui.app import MainWindow

    window().close()
    w = MainWindow(Services(window.prof), actor="op")
    qtbot.addWidget(w)
    w.show_episode(str(EP))
    assert w.tabs.tabText(w.tabs.indexOf(w.review_page)) == "Reviews (1)" and "Look at the frames is waiting" in w.banner.text()
    assert w.approve.text() == "Look at the frames…" and not w.reject.isEnabled()
    went = []
    monkeypatch.setattr(w, "continue_job", lambda job, **kw: went.append((job, kw["what"])))
    opened = []
    real = w.open_frames_review
    monkeypatch.setattr(w, "open_frames_review", lambda: opened.append(real()))
    w.open_first_review()
    w.decide("APPROVED")
    assert len(opened) == 2 and all(d.frames is not None for d in opened)
    opened[0].close()
    opened[1].approve_frames()
    assert went == [("j", "Frames approved")] and w.tabs.tabText(w.tabs.indexOf(w.review_page)) == "Reviews"


@pytest.mark.gui
def test_the_list_is_that_of_the_file_that_plays(tmp_path, qtbot):
    """The Mac 2026-12-29, S01E18: while a remake ran, "Play this moment" played the file from before it beside the new list."""
    from fstk.ui import reviews
    from tests.unit.test_review_windows import _delivery_env

    prof, ws, report = _delivery_env(tmp_path, {"pass": 2, "fail": 0, "failed_gates": [], "unverified_gates": []}, no_dvd=True)
    root, first = report.parent, json.loads(report.read_text())

    def fixes(name, at, *frames):
        (root / f"frame-fixes-{name}.json").write_text(json.dumps({"created_utc": at, "fixes": [
            {**FIX, "first": n, "last": n, "status": "applied"} for n in frames]}))
        with ws.store.transaction(by="t", reason="made") as m:
            m.set_artifact("manualfix_report", root="reports", name=f"frame-fixes-{name}.json")
            m.set("video.frames", 100, by="t")
            m.set("video.manual_fixes", [{**FIX, "first": n, "last": n} for n in frames], by="op")

    def check(name, at):
        (root / f"qc-{name}.json").write_text(json.dumps({**first, "created_utc": at, "deliverable_path": f"/x/{name}.mkv"}))

    report.unlink()
    fixes("1", "2026-12-30T04:01:00+00:00", 24)
    check("1", "2026-12-30T04:17:00+00:00")
    fixes("2", "2026-12-30T04:33:00+00:00", 24, 40)

    def window():
        dlg = reviews.DeliveryReview(Services(prof), str(EP), actor="op")
        qtbot.addWidget(dlg)
        return dlg, [r["first"] for r in dlg.redrawn.rows], [mo["frame"] for mo in dlg.fix_ctx["moments"] if mo.get("made")]

    dlg, listed, asked = window()
    assert dlg.result["deliverable_path"] == "/x/1.mkv" and listed == [24] and asked == [24]
    assert "A newer version is being made" in dlg.redrawn.intro.text()
    check("2", "2026-12-30T05:10:00+00:00")
    dlg, listed, asked = window()
    assert dlg.result["deliverable_path"] == "/x/2.mkv" and listed == [24, 40] and asked == [24, 40]
    assert "newer" not in dlg.redrawn.intro.text() and dlg.tabs.tabText(3) == "Redrawn frames (2)"
    dlg.reports.setCurrentIndex(1)                                            # the earlier file again
    assert [r["first"] for r in dlg.redrawn.rows] == [24] and dlg.tabs.tabText(3) == "Redrawn frames (1)"

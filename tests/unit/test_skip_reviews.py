""""Skip human reviews" (Settings › Processing, off by default; ADR 0031) and the developer's log of each finished
episode (owner, 2026-12-24)."""
from __future__ import annotations

import json
import zipfile

import pytest

from fstk.core.errors import FstkError
from fstk.stages.base import SKIPPED_BY, Stage, StepOutput, StepPlan, register
from fstk.ui.services import Services
from fstk.workflow.engine import Engine
from tests.unit.test_engine import CALLS, EP, env, plan, step  # noqa: F401
from tests.unit.test_ui import services  # noqa: F401


@register
class TFinalCheck(Stage):
    """Stands in for qc-report: the same review, held for a person every time."""
    id = "t-final-check"
    review = "delivery"

    def plan(self, ctx, params):
        return StepPlan(self.id, params, outputs=[ctx.root("reports") / "qc-t.json"])

    def run(self, ctx, plan):
        plan.outputs[0].parent.mkdir(parents=True, exist_ok=True)
        plan.outputs[0].write_text("{}")
        return StepOutput()


def _go(env, p, skip):  # noqa: F811
    prof, _, _, ledger = env
    prof.ui = {**(prof.ui or {}), "skip_reviews": skip}
    return Engine(prof, p, actor="op", ledger=ledger).run()["steps"]


def _plan(env, job="j1"):  # noqa: F811
    return plan(job, step("r", "t-review"), step("m", "t-measure", after=["r"], source=str(env[2])))


def test_off_by_default_and_a_run_waits(env):  # noqa: F811
    assert Services.APP_PREFS["skip_reviews"] is False
    assert _go(env, _plan(env), False)["r"]["status"] == "awaiting-review"


def test_on_the_run_goes_through_records_it_and_stays_so_when_turned_off_again(env):  # noqa: F811
    st = _go(env, _plan(env), True)
    assert st["r"]["status"] == st["m"]["status"] == "passed"
    assert st["r"]["review_skipped"] and "skipped" in st["r"]["review_detail"]
    assert env[1].store.load().get("video.inserts") == 3                       # its values are committed
    st = _go(env, _plan(env), False)
    assert st["r"]["status"] == "passed" and CALLS["review"] == 1               # not asked for afterwards


def test_a_run_already_waiting_goes_on(env):  # noqa: F811
    _go(env, _plan(env), False)
    st = _go(env, _plan(env), True)
    assert st["r"]["status"] == st["m"]["status"] == "passed" and CALLS["review"] == 1


def test_a_new_job_takes_over_a_step_whose_review_was_skipped(env):  # noqa: F811
    _go(env, _plan(env, "delivery-1"), True)
    st = _go(env, _plan(env, "delivery-2"), False)
    assert st["r"]["status"] == "passed" and st["r"]["carried_from"] == "delivery-1" and CALLS["review"] == 1


def test_a_result_the_person_rejected_is_not_waved_through(env):  # noqa: F811
    prof, ws, _, _ = env
    _go(env, _plan(env), False)
    ws.approvals.record(review="t-evidence", decision="REJECTED", note="wrong", actor="op",
                        evidence=[prof.root("evidence", EP) / "sheet.txt"])
    engine = Engine(prof, _plan(env), actor="op", ledger=env[3])
    prof.ui = {"skip_reviews": True}
    engine._load_or_init()
    assert engine._review_ok("r")[0] is False
    # made again, it is another result: the rejection was not about that one (Mac 2026-12-28, S01E13's second file)
    (prof.root("evidence", EP) / "sheet.txt").write_text("made again")
    ok, why = engine._review_ok("r")
    assert ok and "skipped" in why
    prof.ui = {}
    engine.state["steps"]["r"].pop("review_skipped")
    assert engine._review_ok("r")[0] is False                     # and without the setting a person looks at it


def test_errors_still_stop_the_run(env, monkeypatch):  # noqa: F811
    from tests.unit.test_engine import TReview

    monkeypatch.setattr(TReview, "must_be_reviewed", lambda self, outputs: "failed: frame count")
    st = _go(env, _plan(env), True)
    assert st["r"]["status"] == "awaiting-review" and st["m"]["status"] == "blocked"
    assert "frame count" in st["r"]["review_detail"]

    def broken(self, ctx, plan):
        raise FstkError("no picture")

    monkeypatch.setattr(TReview, "run", broken)
    st = _go(env, _plan(env, "j2"), True)
    assert st["r"]["status"] == "failed" and st["m"]["status"] == "blocked"


def test_a_failed_check_of_the_finished_file_is_never_skipped(tmp_path):
    from fstk.stages.base import get_stage

    qc, rep = get_stage("qc-report"), tmp_path / "qc-1.json"
    rep.write_text(json.dumps({"results": [{"name": "frame count", "status": "FAIL"}, {"name": "x", "status": "WARN"}]}))
    assert qc.must_be_reviewed([rep]) == "failed: frame count"
    rep.write_text(json.dumps({"results": [{"name": "x", "status": "WARN"}]}))
    assert qc.must_be_reviewed([rep]) is None
    assert "could not be read" in qc.must_be_reviewed([])


def test_a_51_that_does_not_line_up_waits_for_a_person(tmp_path):
    """S01E08 2026-12-27: waved through at 12:03, encoded, and refused by the final check at 13:20."""
    from fstk.stages.base import get_stage

    retime, rep = get_stage("dvd-retime"), tmp_path / "retime-audio-verification-20261227t220444.json"
    others = [tmp_path / "S01E08-dvd51.flac", tmp_path / "retime-map-20261227t220444.json", rep.with_suffix(".png")]
    rep.write_text(json.dumps({"status": "FAIL", "review_summary": "1 edit(s) do not line up (at 3:03)"}))
    assert "at 3:03" in retime.must_be_reviewed([*others, rep])
    rep.write_text(json.dumps({"status": "PASS"}))
    assert retime.must_be_reviewed([*others, rep]) is None
    assert "could not be read" in retime.must_be_reviewed(others)


def test_the_final_check_stays_open_after_the_episode_is_finished(env):  # noqa: F811
    prof, ws, _, _ = env
    svc = Services(prof)
    st = _go(env, plan("delivery-1", step("al", "t-review"), step("qc", "t-final-check", after=["al"]),
                       step("m", "t-measure", after=["qc"], source=str(env[2]))), True)
    assert all(s["status"] == "passed" for s in st.values())
    (p,) = svc.pending_reviews(EP)                                              # the others are not asked for again
    assert p.review == "delivery" and p.after and svc.skipped_reviews(EP, "delivery-1")[0] == "t-review"
    assert svc.episode_status(EP) == ("finished, not checked by you", "warn")
    assert svc.awaiting_here() == []
    assert not svc.final_output_approved(EP)                                    # nothing is cleared away unseen
    svc.decide(EP, p, decision="APPROVED", note="watched it", actor="op")
    assert svc.pending_reviews(EP) == [] and svc.episode_status(EP)[0] == "delivered"
    assert svc.final_output_approved(EP) and svc.approved_not_continued(EP) == []


def test_choices_the_app_makes_lose_nothing(tmp_path):
    from tests.unit.test_programme_start import FILM, START, TRIM, ThumbFF, _run, _setup

    prof, ws = _setup(tmp_path)
    prof.ui = {"skip_reviews": True}
    st = _run(prof, [{**START, "params": {}}, TRIM], ThumbFF(), "d1")
    assert st["start"]["status"] == st["trim"]["status"] == "passed", st
    m = ws.store.load()
    assert m.get("video.programme_start")["start"] == "all" and m.get("video.programme_start")["by"] == SKIPPED_BY
    assert (prof.root("evidence", FILM) / "programme-start" / "index.json").is_file()     # another can be chosen
    # a choice made afterwards wins over it
    st = _run(prof, [{**START, "params": {"start": "10", "chosen_utc": "2099-01-01T00:00:00+00:00"}}, TRIM], ThumbFF(), "d2")
    assert ws.store.load().get("video.programme_start")["start"] == 10


def test_an_unclear_picture_uses_the_recommendation(tmp_path):
    from tests.unit.test_picture_choice import VIDEO_REPORT, _run, _setup

    prof, ws = _setup(tmp_path, VIDEO_REPORT)
    prof.ui = {"skip_reviews": True}
    assert _run(prof, "p1")["status"] == "passed"
    assert ws.store.load().get("mode.picture") == "video"
    # the person's own choice afterwards wins
    assert _run(prof, "p2", {"choice": "film", "chosen_utc": "2099-01-01T00:00:00Z"})["status"] == "passed"
    assert ws.store.load().get("mode.picture") == "film"


# ------------------------------------------------------------------ the developer's log of each finished episode
def _finished(svc, job="delivery-1", status="passed"):
    folder = svc.workspace(EP).job_dir(job)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "state.json").write_text(json.dumps({"steps": {"qc": {"stage": "qc-report", "status": status}}}))


def test_developer_mode_keeps_a_log_of_each_finished_episode_here_and_in_the_shared_folder(env, tmp_path):  # noqa: F811
    prof, _, _, _ = env
    svc = Services(prof)
    _finished(svc)
    assert svc.save_finished_log(EP, "delivery-1") == []                        # developer mode is off
    prof.ui = {"developer_mode": True}
    (here,) = svc.save_finished_log(EP, "delivery-1")
    assert here.parent == prof.root("work", EP) and "S01E20" in here.name and here.name.startswith("fstk-debug-")
    with zipfile.ZipFile(here) as z:
        assert "episodes/DS9-S01E20/manifest/manifest.json" in z.namelist()
    shared = tmp_path / "shared"
    shared.mkdir()
    prof.shared_root = shared
    out = svc.save_finished_log(EP, "delivery-1")
    assert [p.parent for p in out] == [prof.root("work", EP), shared] and out[1].read_bytes() == out[0].read_bytes()
    prof.shared_root = tmp_path / "gone"                                        # the share is away: only the one here
    assert len(svc.save_finished_log(EP, "delivery-1")) == 1
    _finished(svc, "delivery-2", "failed")
    assert svc.save_finished_log(EP, "delivery-2") == []


def test_developer_mode_keeps_a_record_of_each_finished_episode_with_the_app(env, tmp_path, monkeypatch):  # noqa: F811
    prof, _, _, _ = env
    svc = Services(prof)
    monkeypatch.setattr(Services, "records_root", staticmethod(lambda: tmp_path / "app"))
    _finished(svc)
    assert svc.save_episode_record(EP, "delivery-1") is None                    # developer mode is off
    prof.ui = {"developer_mode": True}
    out = svc.save_episode_record(EP, "delivery-1")
    assert out == tmp_path / "app/episodes/DS9/S01E20" and json.loads((out / "episode.json").read_text())["episode"] == "DS9:S01E20"
    assert not any(out.is_relative_to(r) for r in (prof.data_root, prof.media_root))     # clearing an episode never reaches it
    _finished(svc, "delivery-2", "failed")
    assert svc.save_episode_record(EP, "delivery-2") is None


# ------------------------------------------------------------------ the windows
@pytest.mark.gui
def test_the_setting_warns_before_it_is_turned_on(services, qtbot, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QMessageBox

    from fstk.ui.settings import SettingsDialog

    dlg = SettingsDialog(services)
    qtbot.addWidget(dlg)
    assert dlg.pages["Processing"].isAncestorOf(dlg.skip_reviews) and not dlg.skip_reviews.isChecked()
    texts, press = [], ["Cancel"]

    def answer(box):
        texts.append(box.text())
        box.clickedButton = lambda: next(b for b in box.buttons() if b.text().replace("&", "") == press[0])
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)
    dlg.skip_reviews.click()
    assert "wasted" in texts[0] and not dlg.skip_reviews.isChecked()
    press[0] = "Skip reviews"
    dlg.skip_reviews.click()
    assert dlg.skip_reviews.isChecked()
    dlg.save()
    assert services.app_prefs()["skip_reviews"] is True
    dlg.skip_reviews.click()                                                    # turning it off asks nothing
    assert len(texts) == 2 and not dlg.skip_reviews.isChecked()


@pytest.mark.gui
def test_the_window_offers_the_check_of_a_finished_episode_and_saves_the_log(services, qtbot, monkeypatch, tmp_path):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.services import PendingReview

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode(str(EP))
    p = PendingReview("delivery-1", "qc", "qc-report", "delivery", (), "", after=True)
    monkeypatch.setattr(services, "skipped_reviews", lambda ep, job: ["dvd-alignment"])
    w._pending, w.tracker = [p], None
    w.banner.setVisible(False)
    w._needs_you(str(EP))
    assert "Finished without your check" in w.banner.text() and "Match LaserDisc to DVD" in w.banner.text()

    saved = []
    monkeypatch.setattr(services, "current_job", lambda ep: "delivery-1")
    monkeypatch.setattr(services, "save_finished_log", lambda ep, job: saved.append((ep, job)) or [tmp_path / "x.zip"])
    w._save_finished_log(str(EP), "done")
    assert saved == []                                                          # developer mode is off
    services.save_app_prefs({"developer_mode": True})
    w._save_finished_log(str(EP), "failed")
    w._save_finished_log(str(EP), "done")
    qtbot.waitUntil(lambda: "debug log saved" in w.log.toPlainText(), timeout=3000)
    assert saved == [(str(EP), "delivery-1")]

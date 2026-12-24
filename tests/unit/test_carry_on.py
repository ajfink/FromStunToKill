"""ADR 0034 (owner 2026-12-24): the run works on while a review waits, and does the work again if it is rejected."""
from __future__ import annotations

import threading
import time

import pytest

from fstk.core.errors import FstkError
from fstk.stages.base import Stage, StepOutput, StepPlan, register
from fstk.ui.services import Services
from fstk.workflow.engine import Engine
from tests.unit.test_engine import CALLS, EP, env, plan, step  # noqa: F401
from tests.unit.test_skip_reviews import TFinalCheck  # noqa: F401
from tests.unit.test_ui import services  # noqa: F401

SLOW = {"on": False, "stopped": 0, "started": threading.Event()}


@register
class TSlow(Stage):
    """Works until it is stopped (while SLOW["on"])."""
    id = "t-slow-carry"

    def plan(self, ctx, params):
        return StepPlan(self.id, params, outputs=[ctx.root("reports") / "slow.txt"])

    def run(self, ctx, plan):
        SLOW["started"].set()
        end = time.monotonic() + 15
        while SLOW["on"] and time.monotonic() < end:
            if ctx.cancel.wait(0.02):
                SLOW["stopped"] += 1
                raise FstkError("stopped")
        plan.outputs[0].parent.mkdir(parents=True, exist_ok=True)
        plan.outputs[0].write_text("done")
        return StepOutput()


@pytest.fixture
def go(env):  # noqa: F811
    prof, ws, _src, ledger = env
    prof.ui = {**(prof.ui or {}), "carry_on": True}
    SLOW.update(on=False, stopped=0, started=threading.Event())
    events: list[dict] = []

    def run(p, engine=None):
        return Engine(prof, p, actor="op", ledger=ledger, events=events.append).run()["steps"]
    run.events, run.prof, run.ws, run.ledger = events, prof, ws, ledger
    return run


def decide(go, decision):
    go.ws.approvals.record(review="t-evidence", decision=decision, note="n", actor="op",
                           evidence=[go.prof.root("evidence", EP) / "sheet.txt"])


def the_plan(env, job="delivery-1"):  # noqa: F811
    return plan(job, step("r", "t-review"), step("m", "t-measure", after=["r"], source=str(env[2])),
                step("s", "t-slow-carry", after=["m"]), step("q", "t-final-check", after=["s"]))


def test_it_is_on_unless_turned_off():
    assert Services.APP_PREFS["carry_on"] is True


def test_the_run_works_on_and_only_the_finished_files_check_waits(go, env):  # noqa: F811
    st = go(the_plan(env))
    assert [st[x]["status"] for x in "rmsq"] == ["passed", "passed", "passed", "awaiting-review"]
    assert st["r"]["review_open"] and go.ws.store.load().get("video.inserts") == 3
    assert [e["kind"] for e in go.events if e.get("step") == "r"].count("step-review-open") == 1
    decide(go, "APPROVED")
    st = go(the_plan(env))
    assert "review_open" not in st["r"] and "approved" in st["r"]["review_detail"]
    assert CALLS["review"] == 1 and CALLS["measure"] == 1                              # nothing done twice


def test_a_rejection_does_the_step_and_what_was_made_from_it_again_and_then_waits(go, env):  # noqa: F811
    go(the_plan(env))
    time.sleep(0.01)
    decide(go, "REJECTED")
    st = go(the_plan(env))
    assert CALLS["review"] == 2
    assert st["r"]["status"] == "awaiting-review"                 # a result like the rejected one is not waved on
    assert [st[x]["status"] for x in "msq"] == ["blocked"] * 3


def test_a_rejection_stops_the_work_under_way(go, env):  # noqa: F811
    SLOW["on"] = True
    engine = Engine(go.prof, the_plan(env), actor="op", ledger=go.ledger, events=go.events.append)
    out = {}
    t = threading.Thread(target=lambda: out.update(engine.run()["steps"]))
    t.start()
    assert SLOW["started"].wait(10)
    time.sleep(0.05)
    decide(go, "REJECTED")
    t.join(20)
    assert not t.is_alive() and SLOW["stopped"] == 1 and CALLS["review"] == 2
    assert out["r"]["status"] == "awaiting-review" and out["s"]["status"] == "blocked"
    assert not engine.cancel.is_set() and not any(e["kind"] == "step-failed" for e in go.events)


def test_an_approval_meanwhile_lets_the_run_go_on_undisturbed(go, env):  # noqa: F811
    SLOW["on"] = True
    engine = Engine(go.prof, the_plan(env), actor="op", ledger=go.ledger, events=go.events.append)
    out = {}
    t = threading.Thread(target=lambda: out.update(engine.run()["steps"]))
    t.start()
    assert SLOW["started"].wait(10)
    decide(go, "APPROVED")
    end = time.monotonic() + 10
    while not any(e["kind"] == "review-closed" for e in go.events) and time.monotonic() < end:
        time.sleep(0.02)
    SLOW["on"] = False
    t.join(20)
    assert "review_open" not in out["r"] and out["s"]["status"] == "passed" and SLOW["stopped"] == 0


def test_the_finished_file_counts_as_checked_only_with_the_earlier_reviews_decided(go, env):  # noqa: F811
    go(the_plan(env))
    go.ws.approvals.record(review="delivery", decision="APPROVED", note="n", actor="op",
                           evidence=[go.prof.root("reports", EP) / "qc-t.json"])
    st = go(the_plan(env))
    assert st["q"]["status"] == "awaiting-review"
    decide(go, "APPROVED")
    assert go(the_plan(env))["q"]["status"] == "passed"


def test_a_new_job_takes_the_step_over_with_its_review_still_open(go, env):  # noqa: F811
    go(the_plan(env))
    st = go(the_plan(env, "delivery-2"))
    assert st["r"]["carried_from"] == "delivery-1" and st["r"]["review_open"] and CALLS["review"] == 1


def test_off_it_waits_as_before(go, env):  # noqa: F811
    go.prof.ui = {"carry_on": False}
    st = go(the_plan(env))
    assert st["r"]["status"] == "awaiting-review" and st["m"]["status"] == "blocked"
    go.prof.ui = {"carry_on": True}
    assert go(the_plan(env))["m"]["status"] == "passed"           # turned on: the waiting run goes on


def test_the_app_lists_it_and_refuses_the_final_approval_until_it_is_decided(services, tmp_path):  # noqa: F811
    src = tmp_path / "s.txt"
    src.write_text("a b")
    import json

    p = plan("delivery-ds9-s01e20-20261224t100000", step("r", "t-review"),
             step("m", "t-measure", after=["r"], source=str(src)), step("q", "t-final-check", after=["m"]))
    path = services.workspace(EP).state_dir / "plans" / "x.plan.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(p))
    services.run_plan(path, actor="op")
    first, final = services.pending_reviews(EP)
    assert first.going_on and first.review == "t-evidence" and final.review == "delivery" and not final.going_on
    with pytest.raises(FstkError, match="Decide this first"):
        services.decide(EP, final, decision="APPROVED", note="n", actor="op")
    services.decide(EP, first, decision="APPROVED", note="n", actor="op")
    assert [r.review for r in services.pending_reviews(EP)] == ["delivery"]
    services.decide(EP, final, decision="APPROVED", note="n", actor="op")

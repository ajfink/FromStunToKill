"""ADR 0037 (deep analysis 3, T2-T4; owner 2026-12-24): time left from how a step went before, steadier downloads."""
from __future__ import annotations

import pytest

from fstk.core.rate import GIB, MB, RateEstimator, download_span
from fstk.workflow import learned
from fstk.workflow.learned import PACE, SHAPE, USUAL
from fstk.workflow.progress import ProgressTracker, Timings, rough_duration
from tests.unit.test_rate import Clock, feed


def run(seconds, bar, n=None):
    """A finished run whose bar read ``bar(share of the time gone)``."""
    pts = [(seconds * i / 200, bar(i / 200)) for i in range(201)]
    return {"s": seconds, "n": n, "bar": learned.bar_of(pts, seconds)}


FAST_THEN_SLOW = lambda x: min(1.0, x * 2.1) if x < 1 / 3 else 0.7 + 0.45 * (x - 1 / 3)  # noqa: E731


def test_the_bar_is_read_as_it_moved_before():
    """"Find the film frames" reads 70 % when a third of the time has gone."""
    runs = [run(s, FAST_THEN_SLOW) for s in (900, 1300, 2000)]
    assert learned.left(PACE, runs, 400, 0.70) == pytest.approx(171, abs=2)
    assert learned.left(SHAPE, runs, 400, 0.70) == pytest.approx(800, rel=0.08)          # two thirds still to come
    assert learned.best_ways("cadence-evidence", runs)[0] == SHAPE                      # the lengths differ too much


def test_a_step_that_always_takes_as_long_goes_by_that():
    wild = [run(2000 + d, lambda x, p=p: x ** p) for d, p in ((0, 0.4), (30, 1.0), (-20, 2.5))]
    assert learned.best_ways("stack-render", wild)[0] == USUAL
    t = Timings(None)
    t.runs["stack-render"] = wild
    assert t.left("stack-render", 500, 0.5) == pytest.approx(1500)
    assert t.left("stack-render", 1990, 0.5) is not None                  # past its usual time: another way answers
    assert t.left("stack-render", 1990, 0.5) != pytest.approx(10)


def test_captures_count():
    """T4: lining up one capture (4-5 min) and five (up to 42) went into one figure."""
    runs = [run(300, lambda x: x, 1), run(1450, lambda x: x, 5), run(890, lambda x: x, 3), run(20 * 60, lambda x: x, 4)]
    assert learned.usual_seconds(runs, 5) == pytest.approx(1475, rel=0.05)
    assert learned.usual_seconds(runs, 1) == pytest.approx(295, rel=0.05)
    assert learned.usual_seconds([*runs, run(70, lambda x: x, 0)], 0) == 70                   # all measured before
    t = Timings(None)
    t.data["stack-reference"], t.runs["stack-reference"] = [300, 1450, 890, 1200], runs
    plan = {"steps": [{"id": "ref", "stage": "stack-reference", "after": []}]}
    tr = ProgressTracker(plan, timings=t, clock=Clock())
    tr.size_hint = {"ref": 1}
    assert tr.snapshot().overall_eta == pytest.approx(295, rel=0.05)
    tr.size_hint = {"ref": 5}
    assert tr.snapshot().overall_eta == pytest.approx(1475, rel=0.05)


def test_a_run_is_remembered_from_its_events_and_kept_on_disk(tmp_path):
    c = Clock()
    path = tmp_path / "t.json"
    plan = {"steps": [{"id": "enc", "stage": "stack-render", "after": []}]}

    def go(seconds, start=0.0):
        tr = ProgressTracker(plan, timings=Timings(path), clock=c)
        tr.on_event({"kind": "step-start", "step": "enc"})
        for i in range(1, 100):
            c.step(seconds / 100)
            tr.on_event({"kind": "progress", "step": "enc", "fraction": max(start, i / 100), "start_fraction": start,
                         "size": 5})
        c.step(seconds / 100)
        tr.on_event({"kind": "step-passed", "step": "enc"})

    go(1000)
    (kept,) = Timings(path).runs["stack-render"]
    assert kept["n"] == 5 and kept["s"] == 1000 and kept["bar"][10] == pytest.approx(0.5, abs=0.02)
    go(500, start=0.4)                                                    # a continued run says nothing about the bar
    go(30)                                                                # nor does one of half a minute
    assert len(Timings(path).runs["stack-render"]) == 1
    for _ in range(12):
        go(1000)
    assert len(Timings(path).runs["stack-render"]) == 9
    path.write_text('{"schema": "fstk-timings-v1", "stages": {"x": [3]}, "runs": {"x": [{"s": 3}]}}')
    assert Timings(path).runs == {}                                       # damaged: starts again, never stops a run


def test_the_shipped_shapes_are_whole():
    from fstk.stages.base import REGISTRY

    for stage, bar in learned.SHAPES.items():
        assert stage in REGISTRY and len(bar) == learned.GRID + 1 and bar == sorted(bar) and bar[0] >= 0 and bar[-1] <= 1
    assert Timings(None).left("encode-final", 3600, 0.5) == pytest.approx(3600 * 45 / 55, rel=0.05)


def test_a_downloads_time_left_goes_by_the_last_hour():
    """T3: S02E06's finish time moved by up to 1 h 20 min within minutes."""
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 400 * GIB)
    done = feed(est, c, 0, 6 * MB, 4 * 3600, 400 * GIB, every=5)
    before = est.remaining()
    done = feed(est, c, done, 1 * MB, 120, 400 * GIB, every=5)                     # two bad minutes
    assert est.rate() < 4 * MB                                                      # the shown speed says so at once
    assert est.remaining() == pytest.approx(before, rel=0.05)
    feed(est, c, done, 3 * MB, 3600, 400 * GIB, every=5)                            # an hour at half the speed counts
    assert est.steady() == pytest.approx(3 * MB, rel=0.02)


def test_a_download_shows_a_range_and_the_rest_one_rough_figure():
    assert download_span(4 * 3600) == "3–5½ h" and download_span(3600) == "50–85 min"
    assert download_span(15 * 3600) == "12–21 h" and download_span(3600, after=4 * 3600) == "5–5½ h"
    assert rough_duration(2 * 3600 + 11 * 60 + 14) == "2h 10m" and rough_duration(35 * 60 + 37) == "36m"
    assert rough_duration(383) == "6m 20s"
    c = Clock()
    t = Timings(None)
    t.data["stack-render"] = [1800.0]
    tr = ProgressTracker({"steps": [{"id": "d", "stage": "archive-download", "after": []},
                                    {"id": "r", "stage": "stack-render", "after": ["d"]}]}, timings=t, clock=c)
    tr.on_event({"kind": "step-start", "step": "d"})
    for i in range(400):
        tr.on_event({"kind": "progress", "step": "d", "fraction": i / 4000, "bytes_done": i * 50 * MB,
                     "bytes_total": 4000 * 50 * MB})
        c.step(5)
    assert "–" in tr.time_left("d") and tr.time_left("d").endswith(" h")
    assert "–" in tr.time_left() and tr.time_left() != tr.time_left("d")


def test_the_hints_count_the_captures(tmp_path):
    from types import SimpleNamespace

    from fstk.ui.services import Services

    m = SimpleNamespace(doc={"sources": {"captures": [{}, {}, {}, {}, {}]}}, get=lambda k: None)
    svc = SimpleNamespace(workspace=lambda ep: SimpleNamespace(store=SimpleNamespace(load=lambda: m)))
    steps = [{"id": "stack-reference", "stage": "stack-reference"}, {"id": "stack-render", "stage": "stack-render"},
             {"id": "encode", "stage": "encode-final"}]
    plan = {"episode": "DS9:S02E04", "steps": steps}
    assert Services.size_hints(svc, plan) == {"stack-reference": 5, "stack-render": 5}
    plan["steps"] = [{"id": "download", "stage": "archive-download"}, *steps]
    assert Services.size_hints(svc, plan) == {"stack-reference": 1, "stack-render": 5}      # the rest during the download

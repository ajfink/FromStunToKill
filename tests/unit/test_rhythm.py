"""Film or video, shot by shot (ADR 0048): the measurement, its verdicts, and what the review shows of them."""
from __future__ import annotations

import json

import numpy as np
import pytest

from fstk.media import rhythm

H, W = 480, rhythm.WIDTH


def _scene(kind: str, fields: int, seed: int, *, start: int = 0, still: bool = False, grain: float = 0.0,
           letters: tuple[int, int] | None = None, effect: str = "", fade: bool = False) -> list[np.ndarray]:
    """``fields`` fields (lines x samples) of one shot; ``start`` counts from the tape's first field, bottom field first."""
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    waves = [(rng.uniform(.05, .3), rng.uniform(.01, .08), rng.uniform(0, 6)) for _ in range(5)]
    grains: dict[int, np.ndarray] = {}

    def time(how: str, i: int) -> tuple[float, int]:
        if how == "film":
            c, r = divmod(i, 5)
            n = c * 2 + (r >= 3)
            return n / 23.976, n
        return ((i // 2) / 29.97, i // 2) if how == "30p" else (i / 59.94, i)

    out = []
    for i in range(start, start + fields):
        t, n = time(kind, i)
        shift = 0 if still else 25 * t
        pic = 110 + 16 * sum(np.sin((x + shift) * a + (y + shift / 3) * b + p) for a, b, p in waves)
        if grain:
            if n not in grains:
                grains[n] = np.random.default_rng([seed, n]).normal(0, grain, (H, W))
            pic = pic + grains[n]
        if effect:                                          # a video effect in one part of the picture
            t2, _ = time(effect, i)
            pic[160:300, 60:130] = 110 + 40 * np.sin((x[160:300, 60:130] + 70 * t2) * .25)
        if letters and letters[0] <= i - start < letters[1]:
            up = min(1.0, (i - start - letters[0]) / 30)
            pic[380:420, 40:120] += 80 * up * ((x[380:420, 40:120] // 4) % 2)
        if fade:
            pic = pic * max(0.0, 1 - (i - start) / fields)
        lines = pic[1::2] if i % 2 == 0 else pic[0::2]
        out.append(np.clip(lines + rng.normal(0, .8, lines.shape), 0, 255).astype(np.float32))
    return out


def _measure(fields: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    frames = []
    for k in range(0, len(fields) - 1, 2):
        f = np.empty((H, W), np.float32)
        f[1::2], f[0::2] = fields[k], fields[k + 1]
        frames.append(f)
    rows = np.stack([rhythm.field_numbers(a, b, True) for a, b in zip(frames, frames[1:] + frames[-1:], strict=True)])
    rows = rows.reshape(len(frames) * 2, 3, -1)
    return rows[:, 0], rows[:, 1], rows[:, 2]


def _join(*scenes: tuple[str, int, dict]) -> list[np.ndarray]:
    out: list[np.ndarray] = []
    for i, (kind, n, kw) in enumerate(scenes):
        out += _scene(kind, n, 10 + i, start=len(out), **kw)
    return out


def test_every_shot_gets_the_rhythm_it_was_made_with():
    found = rhythm.shots(*_measure(_join(("film", 120, {}), ("30p", 90, {}), ("60i", 90, {}), ("film", 100, {}))))
    assert [s["kind"] for s in found] == ["film", "30p", "60i", "film"]
    assert [abs(s["first"] - at) <= 2 for s, at in zip(found, (0, 120, 210, 300), strict=True)] == [True] * 4
    doc = rhythm.summary(found)
    assert doc["counts"] == {"film": 2, "30p": 1, "60i": 1}
    assert [(v["kind"], round(v["first"], -1), round(v["last"], -1)) for v in doc["video"]] == [("30p", 60, 100), ("60i", 100, 150)]


def test_a_still_shot_on_film_is_told_by_its_grain():
    found = rhythm.shots(*_measure(_join(("film", 150, {"still": True, "grain": 3.0}), ("60i", 150, {"still": True}))))
    assert found[0]["kind"] == "film" and found[0]["grain"] > rhythm.GRAIN_AT
    assert found[-1]["kind"] == "still" and not rhythm.video_shots(found)


def test_credits_over_film_are_film_and_an_effect_over_film_is_said_to_be_one():
    credits = rhythm.shots(*_measure(_scene("film", 240, 3, still=True, grain=3.0, letters=(60, 100))))
    assert [s["kind"] for s in credits] == ["film"]
    effect = rhythm.shots(*_measure(_scene("film", 240, 4, still=True, grain=3.0, effect="60i")))
    assert effect[0]["kind"] == rhythm.MIXED and rhythm.video_shots(effect)


def test_a_fade_or_flash_is_not_listed():
    found = rhythm.shots(*_measure(_scene("60i", 90, 5, still=True, fade=True)))
    assert not rhythm.video_shots(found)


def test_neighbors_of_one_kind_are_one_scene_and_short_ones_are_left_out():
    base = {"kind": "30p", "film": 0, "p30": .7, "evidence": 20, "grain": 0, "moving": .1, "fade": 0}
    got = rhythm.video_shots([base | {"first": 0, "end": 30}, base | {"first": 31, "end": 90}, base | {"first": 300, "end": 310},
                              base | {"kind": "film", "first": 400, "end": 900}])
    assert [(s["first"], s["end"]) for s in got] == [(0, 90)]


def test_a_measurement_with_holes_is_refused(tmp_path):
    raw = tmp_path / "f.bin"
    a = np.zeros(3 * rhythm.RECORD, "<f2")
    a.tofile(raw)
    change, _, _ = rhythm.load(raw, 3)
    assert change.shape == (6, rhythm.ROWS * rhythm.COLUMNS)
    with pytest.raises(ValueError, match="incomplete"):
        rhythm.load(raw, 4)
    a[5] = np.nan
    a.tofile(raw)
    with pytest.raises(ValueError, match="incomplete"):
        rhythm.load(raw, 3)


def test_the_two_views_are_compared_by_what_they_cover():
    video = [{"first": 100, "last": 199}, {"first": 500, "last": 599}]
    assert rhythm.compare(video, [(110, 190), (900, 950)]) == ([True, False], [True, False])


def test_the_review_shows_what_the_test_finds_with_pictures(tmp_path, qtbot, monkeypatch):
    from fstk.ui import reviews
    from fstk.ui.services import Services
    from tests.integration import test_efm_stages as efm
    from tests.unit.test_review_windows import _delivery_env, _with_stretches

    prof, ws, _report = _delivery_env(tmp_path, {"pass": 2, "fail": 0, "failed_gates": [], "unverified_gates": []}, no_dvd=True)
    _with_stretches(prof, ws, tmp_path)
    dlg = reviews.DeliveryReview(Services(prof), "DS9:S01E20", actor="op")
    qtbot.addWidget(dlg)
    assert dlg.measured_rows == [] and not hasattr(dlg, "measured_head")       # an episode made before the test: nothing new
    path = prof.root("reports", efm.EP) / "film-video.json"
    path.write_text(json.dumps({"video": [{"kind": "30p", "first": 5000, "last": 5099}, {"kind": "60i", "first": 0, "last": 20}]}))
    dlg = reviews.DeliveryReview(Services(prof), "DS9:S01E20", actor="op")
    qtbot.addWidget(dlg)
    # the logo before the program is not listed; the app's own stretch (cycles 100-130) is film to the test
    assert [(r["kind"], r["today"]) for r in dlg.measured_rows] == [("30p", False), ("film", True)]
    assert dlg.measured_rows[0]["start_s"] == pytest.approx((4000 - 40) * 1001 / 24000, abs=.01)
    assert "changes nothing" in dlg.measured_head.text() and "1 of them are treated as film" in dlg.measured_head.text()
    assert "test finds 1 more" in dlg.tabs.tabText(2)
    assert len(dlg.stretch_strips) == len(dlg.stretch_rows) + 2 and len(dlg.stretch_cards) == len(dlg.stretch_rows)
    calls = []
    monkeypatch.setattr(dlg.media, "load", lambda p, keep_position=True: calls.append(p))
    monkeypatch.setattr(dlg.media, "seek_s", lambda s: calls.append(round(s)))
    monkeypatch.setattr(dlg.media, "play", lambda: calls.append("play"))
    dlg.result["deliverable_path"] = "x.mkv"
    dlg._watch(100.4)
    assert calls == ["x.mkv", 99, "play"]
    path.write_text(json.dumps({"problem": "no numpy", "video": []}))
    assert Services(prof).measured_video("DS9:S01E20")["problem"] == "no numpy"

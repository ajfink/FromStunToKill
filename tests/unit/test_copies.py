"""Copies (ADR 0021): every copy's sidecar ranked, the best n used, a count only ever raised."""
from __future__ import annotations

import itertools
import json

import pytest

from fstk.workspace import copies


def sidecar(path, *, fields=1000, wsnr=40.0, drops=2, width=20):
    rows = []
    for i in range(fields):
        row = {"seqNo": i + 1, "vitsMetrics": {"wSNR": wsnr, "bPSNR": wsnr + 2}}
        if i % 10 == 0:
            row["dropOuts"] = {"startx": [100 + 50 * k for k in range(drops)],
                               "endx": [100 + 50 * k + width for k in range(drops)], "fieldLine": [20] * drops}
        rows.append(row)
    path.write_text(json.dumps({"videoParameters": {"system": "NTSC"}, "fields": rows}))
    return path


def test_a_sidecar_is_scored_from_its_fields(tmp_path):
    s = copies.score_sidecar(sidecar(tmp_path / "x-P1.tbc.json", wsnr=41.3), "P1")
    assert (s.fields, s.wsnr_db, s.dropouts, s.dropout_px) == (1000, 41.3, 200, 4000)


def test_bpsnr_stands_in_when_a_capture_has_no_wsnr(tmp_path):
    p = tmp_path / "x-L1.tbc.json"
    p.write_text(json.dumps({"fields": [{"vitsMetrics": {"bPSNR": 39.5}}] * 5}))
    assert copies.score_sidecar(p, "L1").wsnr_db == 39.5


def scores():
    return [copies.CopyScore("L1", 166_400, 38.3, 3000, 60_000),
            copies.CopyScore("L2", 166_350, 38.6, 3100, 62_000),
            copies.CopyScore("M1", 166_380, 38.0, 36_000, 1_400_000),     # S02E01 M1: many dropouts
            copies.CopyScore("P1", 166_390, 41.3, 3200, 55_000),
            copies.CopyScore("P2", 164_000, 41.5, 2900, 50_000),         # 1.4% short: incomplete
            copies.CopyScore("P3", 166_400, 41.0, 2800, 52_000)]


def test_ranking_puts_complete_ordinary_copies_first_by_signal_to_noise():
    ranked = copies.rank(scores())
    assert [s.label for s in ranked] == ["P1", "P3", "L2", "L1", "M1", "P2"]
    assert [s.rank for s in ranked] == [1, 2, 3, 4, 5, 6]
    by = {s.label: s for s in ranked}
    assert by["P2"].incomplete and "incomplete: 2,400 fields fewer" in by["P2"].reason
    assert by["M1"].many_dropouts and "many dropouts" in by["M1"].reason
    assert "41.3 dB signal-to-noise" in by["P1"].reason


def test_choose_keeps_the_copies_already_here_so_a_count_only_adds():
    ranked = copies.rank(scores())
    assert copies.choose(ranked, 3) == ["P1", "P3", "L2"]
    assert copies.choose(ranked, 3, keep=["M1"]) == ["P1", "P3", "M1"]       # M1 is on disk: kept
    assert set(copies.choose(ranked, 2)) <= set(copies.choose(ranked, 4))
    assert copies.choose(ranked, 1, keep=["L1", "M1"]) == ["L1", "M1"]       # never fewer than are here
    assert copies.choose(ranked, None) == [s.label for s in ranked]
    assert copies.choose(ranked, 12) == [s.label for s in ranked]


def test_prediction_falls_with_more_copies_and_flattens_with_noisy_ones():
    ranked = copies.rank(scores())
    curve = copies.curve(ranked)
    noise = [row["noise"] for row in curve]
    assert noise[0] == pytest.approx(1.0, abs=0.01)
    assert all(a >= b for a, b in itertools.pairwise(noise))
    assert 0.55 < noise[4] < 0.7                    # five copies: the measured 0.61 region
    assert noise[2] - noise[4] > noise[4] - noise[5]  # the later, noisier copies add less


def test_the_curve_skips_counts_below_the_copies_already_kept():
    ranked = copies.rank(scores())
    assert [row["n"] for row in copies.curve(ranked, keep=["L1", "M1", "P2"])] == [3, 4, 5, 6]


def test_report_reuses_scores_of_unchanged_sidecars(tmp_path, monkeypatch):
    paths = {lab: sidecar(tmp_path / f"x-{lab}.tbc.json", wsnr=w) for lab, w in (("L1", 38.0), ("P1", 41.0))}
    report = tmp_path / "copy-ranking.json"
    ranked = copies.rank(copies.scores_from(paths, report))
    copies.write_report(report, ranked, count=1, chosen=["P1"])
    doc = copies.read_report(report)
    assert doc["chosen"] == ["P1"] and [c["label"] for c in doc["copies"]] == ["P1", "L1"]
    assert doc["copies"][0]["chosen"] and not doc["copies"][1]["chosen"]
    monkeypatch.setattr(copies, "score_sidecar", lambda *a: pytest.fail("an unchanged sidecar was read again"))
    again = copies.scores_from(paths, report)
    assert {s.label: s.wsnr_db for s in again} == {"L1": 38.0, "P1": 41.0}
    assert [s.label for s in copies.ranked_from_report(doc)] == ["P1", "L1"]


def test_counts_are_one_to_twelve_and_the_stock_default_is_five():
    assert copies.profile_default({}) == 5 and copies.profile_default({"copies_default": 3}) == 3
    assert copies.profile_default({"copies_default": 40}) == 5
    for bad in (0, 13, 2.5, "4", True):
        with pytest.raises(ValueError):
            copies.check_count(bad)


def test_tooltip_carries_the_measured_baseline():
    text = copies.tooltip()
    for line in ("Best 3", "0.69", "Best 4", "0.65", "Best 5", "0.61", "All (up to 12)", "no stacking"):
        assert line in text


def test_tooltip_says_captures_and_says_each_thing_once():
    """Owner 2026-12-17: the intake window's tooltip repeated itself (its own lead-in, then the shared text), and the
    app should say "captures", not "copies"."""
    text = copies.tooltip("A new episode starts at the number in Settings › General.")
    assert "cop" not in text.lower().replace("copy-ranking", "")
    assert text.count("sidecar") == 1 and text.count("raise") == 1 and text.endswith("Settings › General.")

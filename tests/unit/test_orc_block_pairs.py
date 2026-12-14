"""A capture that starts late (or ends early) is missing from the stacker blocks where it has no picture."""
from __future__ import annotations

import json

from fstk.tools.orc import alignment_pads, block_pair_issues, validate_render_evidence

LABELS = ["L1", "M1", "P1", "P2", "P3"]
GROUPS = [{"value": LABELS, "Count": 5}]


def _report(lo, hi, absent=(), pairs=None):
    inputs = [{"input": i, "sigma": None if i in absent else 4.0} for i in range(1, 6)]
    k = 5 - len(absent)
    return "StackerStage report: " + json.dumps({"v": 1, "kind": "weights", "frames": [lo, hi], "inputs": inputs,
                                                 "pairs": k * (k - 1) // 2 if pairs is None else pairs})


def _log(*reports):
    return "\n".join([*(f"tbc_source: Loaded TBC Source {x}" for x in LABELS),
                      "StackerStage: inputs grouped by pressing over 16 frame(s) across the stack: {1,2,3,4,5}",
                      *reports, "Unrecoverable samples: 0", "Successfully wrote 83,288 frames"])


def test_s01e06_a_late_capture_is_absent_from_the_first_block():
    """S01E06 2026-12-14: alignment 3+514; frames 1-500 had 4 inputs and 6 pairs. A good render, failed."""
    amap = "1+1, 2+0, 3+514, 4+28, 5+34"
    assert alignment_pads(amap) == {1: 1, 2: 0, 3: 514, 4: 28, 5: 34}
    text = _log(_report(1, 500, absent=(3,)), _report(501, 1000), _report(1501, 2000))
    res = validate_render_evidence(text, LABELS, 83288, 83288, GROUPS, alignment_map=amap)
    assert res["ok"], res["issues"]
    assert res["pair_count_check"].startswith("pass")


def test_a_capture_missing_inside_its_stretch_still_fails():
    amap = "1+1, 2+0, 3+514, 4+28, 5+34"
    text = _log(_report(1, 500, absent=(3,)), _report(40001, 40500, absent=(2,)))
    res = validate_render_evidence(text, LABELS, 83288, 83288, GROUPS, alignment_map=amap)
    assert not res["ok"] and any("capture 2 has no picture in frames 40001-40500" in i for i in res["issues"])


def test_pairs_must_match_the_captures_that_have_picture():
    issues = block_pair_issues([json.loads(_report(1, 500, absent=(3,), pairs=10).split(": ", 1)[1])], 5, 83288,
                               {3: 514})
    assert issues and "4 capture(s) have picture" in issues[0]


def test_the_last_blocks_may_miss_a_capture_that_ends_early():
    text = _log(_report(82801, 83288, absent=(4,)))
    assert validate_render_evidence(text, LABELS, 83288, 83288, GROUPS, alignment_map="1+0, 2+0, 3+0, 4+0, 5+0")["ok"]

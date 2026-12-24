"""Each tbc_source "Loaded" line of an Orc render counts for exactly one capture (CP170).

Legion DS9 S03E02, 2026-12-09: captures L1, M1, P1, P1B, P2. The render passed in Orc (exit 0, every frame
written), but the evidence check counted P1B's line for P1 as well ("P1" is in "...-P1B.tbc") and failed it.
"""
from __future__ import annotations

from fstk.tools.orc import loaded_label, validate_render_evidence

LABELS = ["P2", "P1", "M1", "L1", "P1B"]
FOLDER = r"Z:\DS9-S03E02-LaserDisc-Copies\DS9-S03E02-The Search, Part II-"


def _loaded(label: str) -> str:
    return (f"[orc-cli] [2026-12-09 14:12:41.007] [core] [info] tbc_source: Loaded '{FOLDER}{label}.tbc' "
            "— NTSC TBC Composite (82937 frames)")


def _render_log(labels) -> str:
    inputs = ",".join(f'{{"input":{i}}}' for i in range(1, len(LABELS) + 1))
    return "\n".join([*(_loaded(label) for label in labels),
                      f'StackerStage report: {{"inputs":[{inputs}],"pairs":10}}',
                      "Unrecoverable samples: 0",
                      "VideoSink: Successfully wrote 82952 frames to: master.partial.mkv"])


def test_a_capture_whose_label_starts_another_labels_is_counted_once():
    assert loaded_label(_loaded("P1B"), LABELS) == "P1B"
    assert loaded_label(_loaded("P1"), LABELS) == "P1"


def test_the_s03e02_render_log_passes_the_loaded_line_check():
    result = validate_render_evidence(_render_log(LABELS), LABELS, 82952, 82952, [])
    assert result["loaded_per_capture"] == dict.fromkeys(LABELS, 1)
    assert not any("every capture was read" in issue for issue in result["issues"]), result["issues"]
    assert result["ok"], result["issues"]


def test_a_missing_capture_is_still_caught_when_a_longer_label_names_it():
    result = validate_render_evidence(_render_log([x for x in LABELS if x != "P1"]), LABELS, 82952, 82952, [])
    assert result["loaded_per_capture"]["P1"] == 0
    assert any("every capture was read" in issue for issue in result["issues"])


def test_older_orc_lines_without_a_path_count_whole_words_only():
    assert loaded_label("tbc_source: Loaded TBC Source P1B", ["P1", "P1B"]) == "P1B"
    assert loaded_label("tbc_source: Loaded TBC Source P1", ["P1", "P1B"]) == "P1"
    assert loaded_label("tbc_source: Loaded TBC Source Q9", ["P1", "P1B"]) is None


def test_a_label_in_the_episode_title_does_not_decide_when_the_file_name_ends_in_one():
    line = r"tbc_source: Loaded 'Z:\x\VOY-S01E01-Caretaker M1 Edition-L1.tbc' — NTSC TBC Composite (10 frames)"
    assert loaded_label(line, ["L1", "M1"]) == "L1"


def test_numbered_captures_are_known_by_their_file():
    """Legion 2026-12-23, S02E02: captures C5-C9, files ending in L1, L3-BAD, M1, P1, P2. The finished render was
    refused with "labels={'C5': 0, ...}"."""
    files = {"C5": "DS9-S02E02-The Circle-L1.tbc", "C6": "DS9-S02E02-The Circle-L3-BAD.tbc",
             "C8": "DS9-S02E02-The Circle-P1.tbc"}
    lines = [f"tbc_source: Loaded 'Z:\\DS9-S02E02-LaserDisc-Copies\\{f}' — NTSC TBC Composite (83146 frames)"
             for f in files.values()]
    assert [loaded_label(line, list(files), files) for line in lines] == list(files)
    assert loaded_label(lines[0], list(files)) is None
    result = validate_render_evidence("\n".join(lines[:2]), list(files), 1, 1, [], files=files)
    assert result["loaded_per_capture"] == {"C5": 1, "C6": 1, "C8": 0}                      # one missing: still said

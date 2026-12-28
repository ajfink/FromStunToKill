"""Pictures no capture has: read from Orc's project, never from how a frame looks (ADR 0047, CP328)."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from fstk.core.errors import ArtifactError
from fstk.media import manual_fix as mf
from fstk.stages import missingpictures as mp
from fstk.tools.orc_project import missing_everywhere, strip_timecode_pads

FIXTURE = Path(__file__).parents[1] / "fixtures" / "orc" / "s01e20-stack-with-timecode-pads.orcprj"


def project(maps: dict[str, str], offsets: dict[int, int]) -> str:
    """A refreshed project as Orc saves it, reduced to what is read here."""
    nodes, edges = [], []
    for i, (label, ranges) in enumerate(maps.items()):
        nodes += [f"    - id: {2 * i + 1}", "      stage: tbc_source", f"      user_label: TBC Source {label}",
                  f"    - id: {2 * i + 2}", "      stage: frame_map", f"      user_label: Frame Map {label}",
                  "      parameters:", "        ranges:", "          type: string", f"          value: {ranges}"]
        edges += [f"    - from: {2 * i + 1}", f"      to: {2 * i + 2}"]
    if offsets:
        nodes += ["    - id: 90", "      stage: source_align", "      parameters:", "        alignmentMap:",
                  "          type: string", "          value: " + ", ".join(f"{k}+{v}" for k, v in offsets.items())]
    return "\n".join(["project:", "  name: t", "  nodes:", *nodes, "  edges:", *edges]) + "\n"


def test_a_picture_is_missing_only_where_every_capture_lost_it():
    text = project({"L1": "0-9,PAD_1,10-20", "P1": "0-7,PAD_2,8-18", "P2": "0-20,PAD_1,21-30"}, {1: 0, 2: 1, 3: 0})
    # L1 lost 10; P1 (one later) lost 9 and 10; P2 has them, and lost 21 where the others have nothing
    assert missing_everywhere(text) == ([], 32)
    alone = project({"L1": "0-9,PAD_1,10-20", "P1": "0-7,PAD_2,8-18"}, {1: 0, 2: 1})
    assert missing_everywhere(alone) == ([10], 22)
    assert missing_everywhere(project({"L1": "0-4,PAD_2,5-9"}, {})) == ([5, 6], 12)
    assert missing_everywhere(project({"L1": "PAD_1,0-9,PAD_1"}, {}))[0] == []          # before or after the program
    with pytest.raises(ArtifactError, match="alignment"):
        missing_everywhere(project({"L1": "0-9", "P1": "0-9"}, {}))
    with pytest.raises(ArtifactError, match="frame map"):
        missing_everywhere(project({"L1": "0-9", "P1": ""}, {1: 0, 2: 0}))


def test_the_real_s01e20_project_misses_nothing():
    """Seven captures of S01E20 lost 13 pictures between them (ADR 0004), and none the same."""
    assert missing_everywhere(strip_timecode_pads(FIXTURE.read_text(encoding="utf-8")).text)[0] == []


def _ctx(tmp_path, text, frames, vs=None):
    (tmp_path / "p.orcprj").write_text(text, encoding="utf-8")
    m = SimpleNamespace(artifact=lambda key: {"name": "p"}, require=lambda key: frames)
    return SimpleNamespace(episode="DS9:S01E20", artifact_path=lambda key, m: tmp_path / "p.orcprj",
                           check_cancel=lambda: None, tool=lambda name: vs), m


def test_a_record_that_does_not_fit_the_master_is_not_used(tmp_path):
    text = project({"L1": "0-4,PAD_1,5-9"}, {})
    assert mp.recorded(*_ctx(tmp_path, text, 11)) == ([5], 1)
    assert mp.recorded(*_ctx(tmp_path, text, 300)) is None
    assert mp.recorded(*_ctx(tmp_path, "nothing", 11)) is None


def test_a_hole_is_darker_than_its_scene_and_near_the_lost_picture():
    assert mp.holes([90, 91, 90, 0, 92, 90, 91, 90, 89], 46, 50) == [49]
    assert mp.holes([90, 91, 90, 88, 45, 41, 91, 90, 89], 46, 50) == [50, 51]
    assert mp.holes([20, 91, 90, 88, 90, 91, 91, 90, 10], 46, 50) == []       # far from it: a flash or a fade
    assert mp.holes([6, 5, 6, 0, 6, 5, 6, 6, 6], 46, 50) == []                # a dark scene: nothing to see


def _episode(tmp_path, monkeypatch, pics, chosen=()):
    import fstk.media.rates as rates
    import fstk.stages.frame_probe as probe

    vs = SimpleNamespace(frames=lambda base, a, b, *, width, height: np.stack(pics))
    ctx, m = _ctx(tmp_path, project({"L1": "0-62,PAD_1,63-99"}, {}), 101, vs)
    monkeypatch.setattr(rates, "project_rates", lambda m: SimpleNamespace(master=1, output=1))
    monkeypatch.setattr(probe, "trim_report", lambda ctx, m: {})
    monkeypatch.setattr(probe, "output_frames", lambda ctx, trim, lost, **kw: [50 for _ in lost])
    return mp.automatic_fixes(ctx, m, "base", list(chosen), frames=80, width=64, height=48)


def _pics(dark=(), cut=None):
    rng = np.random.default_rng(3)
    a, b = (rng.integers(20000, 60000, (48, 64, 3), dtype=np.uint16) for _ in range(2))
    out = [(b if cut is not None and n >= cut else a).copy() for n in range(46, 55)]
    for n in dark:
        out[n - 46][:] = 0
    return out


def test_one_lost_picture_is_redrawn_without_asking(tmp_path, monkeypatch):
    fixes, notes = _episode(tmp_path, monkeypatch, _pics(dark=[50]))
    assert fixes == [mf.Fix(50, 50, mf.INTERPOLATE, note=mp.NOTE)] and notes == []
    assert mf.validate(fixes, frames=80) == []


@pytest.mark.parametrize(("pics", "why"), [(_pics(dark=[49, 50, 51]), "3 frames in a row"),
                                           (_pics(dark=[50], cut=51), "at a cut"),
                                           (_pics(), "no finished frame shows it")])
def test_what_it_will_not_fill_is_said(tmp_path, monkeypatch, pics, why):
    fixes, notes = _episode(tmp_path, monkeypatch, pics)
    assert fixes == [] and len(notes) == 1 and why in notes[0]


def test_the_persons_own_choice_stands(tmp_path, monkeypatch):
    own = mf.Fix(50, 50, mf.LEAVE, note="it is meant to be black")
    assert _episode(tmp_path, monkeypatch, _pics(dark=[50]), [own]) == ([], [])

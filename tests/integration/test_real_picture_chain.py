"""The real picture chain, not a stand-in: field match, a QTGMC repair, decimation, and the frames written losslessly
beside it (ADR 0039). Every other test replaces vspipe, so a plugin release that broke the repair was found by a run on
the owner's machine. Skipped where VapourSynth and its plugins are not installed; GitHub's ``picture-chain`` job sets
``FSTK_REQUIRE_VAPOURSYNTH=1``, and then their absence is a failure."""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np
import pytest

from fstk.core.errors import WorkflowError
from fstk.media.cadence_map import ivtc_vpy_script
from fstk.tools.lossless import SegmentWriter
from fstk.tools.vapoursynth import VapourSynth

REQUIRED = os.environ.get("FSTK_REQUIRE_VAPOURSYNTH") == "1"
FRAMES = 300                # 10 s of 29.97 film with 3:2 pulldown: 240 pictures
RANGE = (100, 109)          # master frames repaired


def _vspipe() -> str | None:
    beside = Path(sys.executable).with_name("vspipe.exe" if os.name == "nt" else "vspipe")
    return str(beside) if beside.is_file() else shutil.which("vspipe")


READY = bool(importlib.util.find_spec("vapoursynth") and importlib.util.find_spec("vsdeinterlace") and _vspipe()
             and shutil.which("ffmpeg"))
pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]


def _master(path: Path, *, combed: bool) -> Path:
    """Film at 23.976 with bottom-field-first pulldown, as FFV1; ``combed``: one stretch is video instead of film."""
    film = "testsrc2=size=320x240:rate=24000/1001:duration=10.02,format=yuv422p10le,telecine=first_field=bottom:pattern=23"
    if combed:
        video = ("testsrc2=size=320x240:rate=60000/1001:duration=0.4,format=yuv422p10le,"
                 "tinterlace=mode=interleave_bottom,fps=30000/1001")
        a, b = RANGE[0] / (30000 / 1001), (RANGE[1] + 1) / (30000 / 1001)
        graph = (f"{film},split[x][y];[x]trim=0:{a},setpts=PTS-STARTPTS[p];[y]trim=start={b},setpts=PTS-STARTPTS[q];"
                 f"{video}[v];[p][v][q]concat=n=3:v=1,setsar=1")
        args = ["-filter_complex", graph]
    else:
        args = ["-filter_complex", film]
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-frames:v", str(FRAMES), "-c:v", "ffv1", "-level", "3",
                    "-r", "30000/1001", str(path)], check=True)
    return path


def _script(tmp_path: Path, master: Path, name: str, ranges, repair: str) -> Path:
    path = tmp_path / f"{name}.vpy"
    path.write_text(ivtc_vpy_script(str(master), 0, 0, 0, ranges, repair, field_order="bff"), encoding="utf-8")
    return path


def test_everything_is_installed():
    assert READY, "VapourSynth, vsdeinterlace, vspipe or FFmpeg is missing"


def test_a_repair_renders_and_changes_only_its_own_frames(tmp_path):
    master = _master(tmp_path / "m.mkv", combed=True)
    vs = VapourSynth(_vspipe(), "ffmpeg", log_dir=tmp_path)
    plain = [p.y.copy() for p in vs.iter_planes(_script(tmp_path, master, "plain", [], "none"))]
    out = tmp_path / "lossless" / "seg-0.mkv"
    tee = SegmentWriter("ffmpeg", out, first_index=0, write_from=0, log=tmp_path / "ffv1.log")
    fixed = [p.y.copy() for p in vs.iter_planes(_script(tmp_path, master, "qtgmc", [RANGE], "qtgmc"), tee=tee)]
    assert tee.close() == 0
    assert len(plain) == len(fixed) == tee.written == FRAMES * 4 // 5
    assert fixed[0].shape == (240, 320)
    changed = [n for n, (a, b) in enumerate(zip(plain, fixed, strict=True)) if not np.array_equal(a, b)]
    lo, hi = RANGE[0] * 4 // 5 - 4, (RANGE[1] + 1) * 4 // 5 + 4
    assert changed and lo <= changed[0] and changed[-1] <= hi, f"repaired pictures {changed}, expected within {lo}..{hi}"

    back = subprocess.run(["ffmpeg", "-v", "error", "-i", str(out), "-pix_fmt", "yuv422p10le", "-f", "rawvideo", "-"],
                          check=True, capture_output=True).stdout
    frames = np.frombuffer(back, "<u2").reshape(len(fixed), -1)
    assert all(np.array_equal(f[:320 * 240].reshape(240, 320) / 4, p) for f, p in zip(frames, fixed, strict=True)), \
        "the lossless copy is the chain's own picture"


def test_a_cancel_stops_the_real_chain(tmp_path):
    master = _master(tmp_path / "m.mkv", combed=False)
    cancel, seen = threading.Event(), 0
    with pytest.raises(WorkflowError, match="canceled"):
        for _ in VapourSynth(_vspipe(), "ffmpeg", log_dir=tmp_path).iter_planes(
                _script(tmp_path, master, "s", [(50, 59)], "qtgmc"), cancel=cancel):
            seen += 1
            if seen == 5:
                cancel.set()
    assert seen <= 6


def test_film_and_video_are_measured_in_the_cadence_pass(tmp_path):
    """The numbers ``media.rhythm`` judges by are written beside TFM's log, for every frame, and change nothing in it (ADR 0048)."""
    from fstk.media import rhythm
    from fstk.tools.vapoursynth import tfm_log_script

    master = _master(tmp_path / "m.mkv", combed=False)
    vs = VapourSynth(_vspipe(), shutil.which("ffmpeg"), log_dir=tmp_path)
    logs = []
    for name, fields in (("plain", None), ("measured", tmp_path / "fields.bin")):
        log, script = tmp_path / f"{name}.txt", tmp_path / f"{name}.vpy"
        script.write_text(tfm_log_script(master, 10, log, field_order="bff", fields=fields), encoding="utf-8")
        done = vs.full_decode(script, name=name)
        assert done.clean and done.frames == FRAMES - 10, done.errors
        logs.append(sorted(log.read_text().splitlines()))
    assert logs[0] == logs[1]
    found = rhythm.shots(*rhythm.load(tmp_path / "fields.bin", FRAMES - 10))
    assert {s["kind"] for s in found} == {"film"} and max(s["film"] for s in found) > .8

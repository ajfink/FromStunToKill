"""A picture no capture has, through the real picture chain and the real RIFE (ADR 0047): the hole it leaves in the
finished frames is redrawn, and no other frame changes. Skipped where VapourSynth is not installed, like
``test_real_picture_chain``."""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import numpy as np
import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.media import manual_fix as mf
from fstk.media.cadence_map import ivtc_vpy_script
from fstk.media.rife import NAME
from fstk.tools.vapoursynth import VapourSynth
from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace
from tests.integration.test_real_picture_chain import READY, REQUIRED, _vspipe
from tests.unit.test_missing_pictures import project

pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
EP = EpisodeId.parse("DS9:S03E04")
FRAMES, W, H = 200, 320, 240


def _film(n: int) -> np.ndarray:
    """A smooth picture with a bright block moving 3 pixels a picture."""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    img = 110 + 40 * np.sin((x + 1.5 * n) / 23) + 30 * np.cos(y / 17)
    at = 20 + 3 * (n % 70)
    img[90:150, at:at + 50] = 215
    return np.clip(img, 16, 235).astype(np.uint8)


def _master(path, lost: int | None):
    """3:2 pulldown, bottom field first; master frame ``lost`` is black."""
    fields = []
    for n in range(FRAMES * 4 // 5 + 4):
        fields += [_film(n)] * (3 if n % 2 else 2)
    raw = bytearray()
    for f in range(FRAMES):
        img = np.empty((H, W), np.uint8)
        img[1::2], img[0::2] = fields[2 * f][1::2], fields[2 * f + 1][0::2]
        raw += (np.full_like(img, 16) if f == lost else img).tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}", "-r",
                    "30000/1001", "-i", "-", "-vf", "scale=out_range=tv:in_range=tv,format=yuv422p10le", "-c:v", "ffv1",
                    "-level", "3", str(path)], input=bytes(raw), check=True)
    return path


@pytest.mark.parametrize("lost", [100, 101, 102, 103, 104])
def test_the_hole_is_redrawn_and_nothing_else_changes(tmp_path, lost):
    total = FRAMES * 4 // 5
    ranges = [(lost - 1, lost + 1)] if lost % 2 else []           # with and without the repair the cadence step may plan
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m")})
    scripts, reports, stack = prof.root("scripts", EP), prof.root("reports", EP), prof.root("stack", EP)
    for folder in (scripts, reports, stack):
        folder.mkdir(parents=True, exist_ok=True)
    args = {"source": str(_master(tmp_path / "holed.mkv", lost)), "pad": 0, "trim_start": 0, "trim_end": 0,
            "ranges": [list(r) for r in ranges], "repair": "qtgmc" if ranges else "none", "expected_frames": total,
            "chroma": "422", "video_cycles": {}, "picture": "ivtc", "field_order": "bff"}

    def script(source: str) -> str:
        return ivtc_vpy_script(source, 0, 0, 0, ranges, args["repair"], expected_frames=total, field_order="bff")

    base = scripts / "encode.vpy"
    base.write_text(script(args["source"]), encoding="utf-8")
    (reports / "video-trim-x.json").write_text(json.dumps({"script": str(base), "script_args": args}), encoding="utf-8")
    (stack / "s.orcprj").write_text(project({"L1": f"0-{lost - 1},PAD_1,{lost}-{FRAMES - 2}"}, {}), encoding="utf-8")
    m = Manifest.new(EP, title="t")
    for k, v in (("video.frames", total), ("video.head_trim", 0), ("audio.pad_frames", 0), ("stack.frames", FRAMES)):
        m.set(k, v, by="t")
    m.set_artifact("encode_script", root="scripts", name=base.name)
    m.set_artifact("stack_project", root="stack", name="s.orcprj")
    ws = EpisodeWorkspace(prof, EP)
    ws.store.create(m, by="t", reason="setup")
    vs = VapourSynth(_vspipe(), "ffmpeg", log_dir=tmp_path)
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "j",
            "steps": [{"id": "ff", "stage": "frame-fixes", "after": [], "params": {}}]}
    st = Engine(prof, plan, actor="t", tool_overrides={"vapoursynth": vs, "ffmpeg": SimpleNamespace(ffmpeg="ffmpeg")}
                ).run()["steps"]["ff"]
    assert st["status"] == "passed", st
    m = ws.store.load()
    rep = json.loads((reports / m.artifact("manualfix_report")["name"]).read_text(encoding="utf-8"))
    whole = tmp_path / "whole.vpy"
    whole.write_text(script(str(_master(tmp_path / "whole.mkv", None))), encoding="utf-8")
    want, holed, got = ([p.y.copy() for p in vs.iter_planes(s)] for s in (
        whole, base, scripts / m.artifact("manualfix_script")["name"]))
    fixed = [n for f in rep["fixes"] for n in range(f["first"], f["last"] + 1)]
    dark = [n for n in range(total) if holed[n].mean() < 0.8 * want[n].mean()]
    assert dark, "the lost picture leaves a hole"
    assert set(dark) <= set(fixed) and len(fixed) <= mf.MAX_INTERPOLATE, (dark, rep)
    assert all(f["automatic"] and f["method"] == NAME for f in rep["fixes"])
    from PIL import Image

    kept = {p["frame"]: p for f in rep["fixes"] for p in f["pictures"]}          # what the Redrawn frames tab shows
    for n in dark:
        before, after = (np.asarray(Image.open(reports / kept[n][k]).convert("L"), np.float32) for k in ("captured", "redrawn"))
        assert after.mean() > before.mean() + 10, n
    for n in range(total):
        if n in fixed:
            assert np.abs(got[n] - want[n]).mean() < 4 < np.abs(holed[n] - want[n]).mean(), n
        else:
            assert np.array_equal(got[n], holed[n]), n

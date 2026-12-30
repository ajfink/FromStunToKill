"""A frame at a cut is taken from the DVD (CP346): through the DVD's own pulldown, with the real tools."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace as NS

import numpy as np
import pytest

from tests.integration.test_real_picture_chain import READY, REQUIRED, _vspipe

cv2 = pytest.importorskip("cv2")
pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
VSPIPE, FFMPEG = _vspipe(), shutil.which("ffmpeg")
CUT, FRAMES = 30, 60
W, H, LW, LH = 720, 480, 768, 484


def _film(n: int) -> np.ndarray:
    """A slow pan over one scene, and from ``CUT`` on over another."""
    rng = np.random.default_rng(1 if n < CUT else 2)
    wide = cv2.resize(rng.integers(20, 235, (12, 26, 3), dtype=np.uint8), (W + 300, H), interpolation=cv2.INTER_CUBIC)
    return np.clip(wide[:, 3 * n:3 * n + W], 16, 235)


def _run(args: list, frames: list[np.ndarray], size: str) -> None:
    subprocess.run([FFMPEG, "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", size, "-r", "24000/1001", "-i", "-",
                    *map(str, args)], input=b"".join(f.tobytes() for f in frames), check=True)


@pytest.mark.parametrize(("first", "last"), [(CUT, CUT), (CUT - 1, CUT)])
def test_a_frame_at_a_cut_comes_from_the_dvd(tmp_path, first, last):
    from fstk.media import manual_fix as mf
    from fstk.stages.framefix import prepare
    from fstk.tools.vapoursynth import VapourSynth

    film = [_film(n) for n in range(FRAMES)]
    dvd, ld_file, base = tmp_path / "dvd.mkv", tmp_path / "ld.mkv", tmp_path / "base.vpy"
    _run(["-vf", "scale=out_color_matrix=smpte170m,format=yuv420p,telecine=pattern=23", "-c:v", "mpeg2video", "-q:v", "2",
          "-flags", "+ildct+ilme", dvd], film, f"{W}x{H}")
    # the LD: as sampled, with its own edges, and a broken frame
    lies = np.array([[13.5e6 / 14318181.8, 0, -15], [0, 1, -5]], np.float32)
    ld = [cv2.warpAffine(f, lies, (LW, LH), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP) for f in film]
    broken = [f.copy() for f in ld]
    for n in range(first, last + 1):
        broken[n][200:215] = 255
    _run(["-vf", "scale=out_color_matrix=smpte170m,format=yuv422p10le", "-c:v", "ffv1", ld_file], broken, f"{LW}x{LH}")
    base.write_text(f"import vapoursynth as vs\ncore = vs.core\nout = core.bs.VideoSource({str(ld_file)!r})\nout.set_output()\n")
    vs = VapourSynth(VSPIPE, FFMPEG)
    acts = {"acts": [{"start_frame": 0, "end_frame": 100, "knots": [0, 100], "values": [2, 2]}]}      # two frames off, as it can be
    ctx = NS(manifest=NS(require=lambda _k: acts), artifact_path=lambda _k, _m=None: dvd, cancel=None, check_cancel=lambda: None,
             tool=lambda name: vs if name == "vapoursynth" else NS(ffmpeg=FFMPEG))
    fix = mf.Fix(first, last, mf.DVD, note="a visible defect")
    payload, slots, details = prepare(ctx, base, [fix], tmp_path / "work", w=LW, h=LH, head=0, pad=0, dvd=True)
    assert details[0]["status"] == "planned", details
    fixed = tmp_path / "fixed.vpy"
    fixed.write_text(mf.manualfix_script(base.read_text(), fixes=[fix], expected_frames=FRAMES, payload=payload, slots=slots))
    got = vs.frames(fixed, first - 1, last + 1, width=LW, height=LH, pix_fmt="rgb24")
    inside = np.s_[30:-30, 60:-60]
    for i, n in enumerate(range(first - 1, last + 2)):
        assert np.abs(got[i][inside].astype(int) - ld[n][inside].astype(int)).mean() < 4, n
    assert Path(payload).is_file()


def test_a_picked_frame_and_the_strip_it_is_picked_from(tmp_path):
    """The number a person picks in the strip is the very picture that is made."""
    from fstk.stages.dvdborrow import dvd_borrow, dvd_place, dvd_strip
    from fstk.tools.vapoursynth import VapourSynth

    film, dvd = [_film(n) for n in range(FRAMES)], tmp_path / "dvd.mkv"
    _run(["-vf", "scale=out_color_matrix=smpte170m,format=yuv420p,telecine=pattern=23", "-c:v", "mpeg2video", "-q:v", "2",
          "-flags", "+ildct+ilme", dvd], film, f"{W}x{H}")
    vs = VapourSynth(VSPIPE, FFMPEG)
    acts = {"acts": [{"start_frame": 0, "end_frame": 100, "knots": [0, 100], "values": [0, 0]}]}
    m = NS(require=lambda _k: acts)
    ctx = NS(manifest=m, artifact_path=lambda _k, _m=None: dvd, tool=lambda _n: vs)
    assert dvd_place(m, 40, head=0, pad=0) == (50, 0) and dvd_place(m, 200, head=0, pad=0)[1] == 150
    strip = dvd_strip(ctx, tmp_path / "w", 50, 10)
    assert 14 <= len(strip) <= 21 and min(strip) >= 40 and max(strip) <= 60
    pick = min(strip, key=lambda k: np.abs(strip[k].astype(int) - film[42].astype(int)).mean())
    ld = {n: cv2.warpAffine(film[n], np.array([[13.5e6 / 14318181.8, 0, -15], [0, 1, -5]], np.float32), (LW, LH),
                            flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP) for n in range(40, 45)}
    got, why = dvd_borrow(ctx, tmp_path / "w", 42, 42, ld, head=0, pad=0, pick=pick)
    assert got is not None, why
    assert np.abs(got.image[30:-30, 60:-60] / 257 - ld[42][30:-30, 60:-60]).mean() < 4


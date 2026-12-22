"""fstk.tools.vapoursynth: the frame reader (vspipe y4m)."""
from __future__ import annotations

import shutil

import pytest

from fstk.core.errors import ToolError
from fstk.tools.vapoursynth import VapourSynth
from tests.fake_tools import fake_tool

W, H = 4, 2   # 4:2:2 8-bit: 4*2 + 2*(2*2) = 16 bytes a frame


def _fake_vspipe(tmp_path, body: str):
    """A runnable cross-platform stand-in that receives the parent process environment."""
    return fake_tool(tmp_path / "vspipe", "import os, sys\n" + body)


def test_the_frame_reader_gives_vspipe_the_whole_environment(tmp_path, monkeypatch):
    """PC-A 2026-11-24 14:51: vspipe got an empty environment and video-quality saw no y4m header at all."""
    monkeypatch.setenv("FSTK_TEST_PARENT_ENV", "yes")
    exe = _fake_vspipe(tmp_path, f"""
if os.environ.get("FSTK_TEST_PARENT_ENV") != "yes":
    sys.stderr.write("Fatal Python error: no environment\\n"); sys.exit(255)
out = sys.stdout.buffer
out.write(b"YUV4MPEG2 W{W} H{H} F30000:1001 Ip A0:0 C422\\n")
for n in range(3):
    out.write(b"FRAME\\n" + bytes([n]) * 16)
""")
    frames = list(VapourSynth(exe, "ffmpeg").iter_planes(tmp_path / "s.vpy"))
    assert len(frames) == 3


def test_a_missing_header_reports_vspipes_own_message_and_exit_code(tmp_path):
    exe = _fake_vspipe(tmp_path, 'sys.stderr.write("Script evaluation failed: boom\\n"); sys.exit(3)\n')
    with pytest.raises(ToolError, match=r"vspipe exit 3: Script evaluation failed: boom"):
        list(VapourSynth(exe, "ffmpeg").iter_planes(tmp_path / "s.vpy"))


def _dies_silently(tmp_path, times: int):
    return _fake_vspipe(tmp_path, f"""
from pathlib import Path
count = Path({str(tmp_path / "starts")!r})
n = len(count.read_text()) if count.exists() else 0
count.write_text("x" * (n + 1))
if n < {times}:
    sys.exit(255)
out = sys.stdout.buffer
out.write(b"YUV4MPEG2 W{W} H{H} F30000:1001 Ip A0:0 C422\\n")
out.write(b"FRAME\\n" + bytes(16))
""")


def test_a_vspipe_that_ends_silently_before_its_first_byte_is_started_again(tmp_path, monkeypatch):
    """Legion 2026-12-21 (S01E20): one frame of the final proof ended with exit 0xFFFFFFFF and no message, and failed a
    finished video-quality pass; the same script read fine before and after."""
    from fstk.tools import vapoursynth as vsm

    monkeypatch.setattr(vsm, "SILENT_START_PAUSE_S", 0.0)
    seen = []
    vs = VapourSynth(_dies_silently(tmp_path, 2), "ffmpeg", log_dir=tmp_path / "logs")
    frames = list(vs.iter_planes(tmp_path / "s.vpy", 22, 22, tee=lambda kind, data: seen.append(kind)))
    assert len(frames) == 1 and seen == ["header", "frame"]                   # nothing handed on twice
    log = (tmp_path / "logs" / "iter-planes.log").read_text()
    assert log.count("range 22..22") == 2 and "free memory" in log


def test_a_vspipe_that_keeps_ending_silently_still_fails(tmp_path, monkeypatch):
    from fstk.tools import vapoursynth as vsm

    monkeypatch.setattr(vsm, "SILENT_START_PAUSE_S", 0.0)
    with pytest.raises(ToolError, match="with no message"):
        list(VapourSynth(_dies_silently(tmp_path, 99), "ffmpeg").iter_planes(tmp_path / "s.vpy"))
    assert len((tmp_path / "starts").read_text()) == vsm.SILENT_START_TRIES


def test_a_vspipe_that_says_why_it_stopped_is_not_started_again(tmp_path):
    exe = _fake_vspipe(tmp_path, f"""
open({str(tmp_path / "starts")!r}, "a").write("x")
sys.stderr.write("Script evaluation failed: boom\\n"); sys.exit(1)
""")
    with pytest.raises(ToolError, match="boom"):
        list(VapourSynth(exe, "ffmpeg").iter_planes(tmp_path / "s.vpy"))
    assert (tmp_path / "starts").read_text() == "x"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not available")
@pytest.mark.parametrize("pix_fmt", ["yuv420p", "yuv422p10le"])
def test_gray_frames_keep_the_clips_own_luma_codes(tmp_path, pix_fmt):
    """minty 2026-12-22: the DVD's 37 was read as 24, so every DVD episode's levels were flagged."""
    import subprocess

    import numpy as np

    scale, dtype = (4, "<u2") if "10" in pix_fmt else (1, "u1")
    c = (32, 64) if "422" in pix_fmt else (32, 32)
    raw = b"".join(np.full(n, v * scale, dtype).tobytes()
                   for v in (16, 37, 235) for n, v in ((64 * 64, v), (c[0] * c[1] * 2, 128)))
    y4m = tmp_path / "in.y4m"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", "64x64", "-i", "-",
                    "-strict", "-1", "-f", "yuv4mpegpipe", str(y4m)], input=raw, check=True)
    vs = VapourSynth("vspipe", "ffmpeg")
    vs.serve = lambda script, first=None, last=None: ["ffmpeg", "-v", "error", "-i", str(y4m), "-strict", "-1",
                                                      "-f", "yuv4mpegpipe", "-"]
    got = vs.frames(tmp_path / "s.vpy", 0, 2, width=64, height=64, pix_fmt="gray")
    assert [int(np.median(f)) for f in got] == pytest.approx([16, 37, 235], abs=1)     # 10-bit rounds down

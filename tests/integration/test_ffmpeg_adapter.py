from __future__ import annotations

import shutil
import subprocess

import pytest

from fstk.core.errors import ArtifactError, ToolError
from fstk.tools.ffmpeg import FFmpeg

pytestmark = pytest.mark.media
HAVE = shutil.which("ffmpeg") and shutil.which("ffprobe")
needs_ffmpeg = pytest.mark.skipif(not HAVE, reason="ffmpeg/ffprobe not on PATH")


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    if not HAVE:
        pytest.skip("ffmpeg missing")
    out = tmp_path_factory.mktemp("media") / "clip.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24000/1001",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-frames:v", "48", "-t", "2.1", "-c:v", "ffv1", "-c:a", "flac", "-shortest", str(out)], check=True)
    return out


@pytest.fixture
def ff(tmp_path):
    return FFmpeg("ffmpeg", "ffprobe", log_dir=tmp_path / "logs")


@needs_ffmpeg
def test_probe_and_count(ff, clip):
    info = ff.probe(clip)
    v = info.only("video")
    assert v.frame_rate.numerator == 24000 and v.frame_rate.denominator == 1001
    assert len(info.of_type("audio")) == 1
    assert ff.count_frames(clip) == 48
    assert ff.count_packets(clip) == 48                      # one picture per packet here: a container read, no decode


@needs_ffmpeg
def test_null_decode_counts_frames(ff, clip):
    res = ff.null_decode(clip)
    assert res.clean and res.frames == 48


@needs_ffmpeg
def test_null_decode_reports_corruption(ff, clip, tmp_path):
    bad = tmp_path / "bad.mkv"
    data = bytearray(clip.read_bytes())
    for off in range(len(data) // 3, len(data) // 3 + 4000, 7):
        data[off] ^= 0x5A
    bad.write_bytes(bytes(data))
    res = ff.null_decode(bad)
    assert not res.clean


@needs_ffmpeg
def test_one_decode_gives_the_count_and_the_sampled_luma(ff, clip, tmp_path):
    """Owner 2026-12-24: the encode's two checks read it once. Same answers as the two decodes."""
    import numpy as np

    v, want = ff.probe(clip).only("video"), [3, 4, 5, 20, 21, 47]
    w, h, scratch = v.raw["width"], v.raw["height"], tmp_path / "x.luma"
    said = []
    res, luma = ff.null_decode_with_luma(clip, want, w, h, scratch, progress=lambda s, line: said.append(line))
    assert res == ff.null_decode(clip) and sorted(luma) == want and not scratch.exists()
    apart = ff.luma_frames(clip, want, w, h)
    assert all(np.array_equal(luma[i], apart[i]) for i in want)
    assert any(x.startswith("frame=") for x in said)


@needs_ffmpeg
def test_one_decode_leaves_the_verdict_on_a_damaged_file_to_the_plain_one(ff, clip, tmp_path):
    bad = tmp_path / "bad.mkv"
    data = bytearray(clip.read_bytes())
    for off in range(len(data) // 3, len(data) // 3 + 4000, 7):
        data[off] ^= 0x5A
    bad.write_bytes(bytes(data))
    v = ff.probe(clip).only("video")
    res, luma = ff.null_decode_with_luma(bad, [1, 2], v.raw["width"], v.raw["height"], tmp_path / "x.luma")
    assert luma is None and not res.clean and res.frames == ff.null_decode(bad).frames
    # past the end: the sample is short, so it is not used; the count still is
    res, luma = ff.null_decode_with_luma(clip, [1, 4000], v.raw["width"], v.raw["height"], tmp_path / "x.luma")
    assert luma is None and res.clean and res.frames == 48


@needs_ffmpeg
def test_seek_requires_monotonic_scan(ff, clip):
    with pytest.raises(ToolError, match="before scan_packets"):
        ff.input_args(clip, start_s=1.0)
    scan = ff.scan_packets(clip)
    assert scan.monotonic and scan.packets == 48
    assert ff.input_args(clip, start_s=1.0)[:2] == ["-ss", "1.000000"]
    assert ff.input_args(clip) == ["-i", str(clip.resolve())]


def test_non_monotonic_source_refuses_seek(monkeypatch, tmp_path):
    ff = FFmpeg("ffmpeg", "ffprobe")
    f = tmp_path / "dvd.mkv"
    f.write_bytes(b"x")
    packets = [{"pts": p, "dts": d} for p, d in [(0, 0), (1001, 1001), (2002, 2002), (1501, 1501), (3003, 3003)]]
    monkeypatch.setattr(ff, "_probe_json", lambda *a, **k: {"packets": packets})
    scan = ff.scan_packets(f)
    assert not scan.monotonic and scan.first_violation_index == 3
    with pytest.raises(ToolError, match="non-monotonic"):
        ff.input_args(f, start_s=10)


def test_missing_timestamps_fail_closed(monkeypatch, tmp_path):
    ff = FFmpeg("ffmpeg", "ffprobe")
    f = tmp_path / "x.mkv"
    f.write_bytes(b"x")
    monkeypatch.setattr(ff, "_probe_json", lambda *a, **k: {"packets": [{"pts": 0, "dts": 0},
                                                                         {"pts": "N/A", "dts": "N/A"}]})
    assert not ff.scan_packets(f).monotonic


@needs_ffmpeg
def test_probe_missing_file(ff, tmp_path):
    with pytest.raises(ArtifactError):
        ff.probe(tmp_path / "nope.mkv")


@pytest.fixture(scope="module")
def two_soundtracks(tmp_path_factory):
    """FFV1 (every picture can be sought to) with two soundtracks of the same sound, their packets of different length."""
    if not HAVE:
        pytest.skip("ffmpeg missing")
    import wave

    import numpy as np

    d = tmp_path_factory.mktemp("two")
    rng = np.random.default_rng(1)
    n = 48000 * 40
    x = (rng.normal(0, 5000, n) * np.repeat(rng.random(n // 2400 + 1), 2400)[:n]).clip(-32000, 32000).astype("<i2")
    with wave.open(str(d / "a.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(x.tobytes())

    def run(*args):
        subprocess.run(["ffmpeg", "-v", "error", *args], check=True)

    run("-i", str(d / "a.wav"), "-ac", "2", "-ar", "44100", "-c:a", "flac", str(d / "ld.flac"))
    run("-i", str(d / "a.wav"), "-c:a", "flac", "-frame_size", "1152", str(d / "five.flac"))
    run("-f", "lavfi", "-i", "testsrc2=size=320x240:rate=24000/1001:duration=40", "-c:v", "ffv1", "-g", "1", str(d / "v.mkv"))
    run("-i", str(d / "v.mkv"), "-i", str(d / "ld.flac"), "-i", str(d / "five.flac"), "-map", "0:v", "-map", "1:a",
        "-map", "2:a", "-c", "copy", str(d / "both.mkv"))
    return d / "both.mkv", x.astype(np.float32)


@needs_ffmpeg
@pytest.mark.parametrize("at_s", [0.5, 11.0, 20.0, 27.7624, 31.3])
def test_a_stretch_of_sound_starts_where_it_was_asked_for(ff, two_soundtracks, at_s):
    """Mac 2026-12-26, S02E13: the sync check read each soundtrack up to 80 ms late, by its own amount, and failed."""
    import numpy as np

    path, whole = two_soundtracks
    for sel in ("0:a:0", "0:a:1"):
        for got in (ff.pcm(path, sel, 48000, start_s=at_s, duration_s=4.0),
                    ff.pcm_f32(path, sel, 1, start_s=at_s, duration_s=4.0, sample_rate=48000)[:, 0]):
            assert abs(len(got) - 4 * 48000) <= 48, (sel, len(got))
            i, m = round(at_s * 48000), 4800
            seg, ref = got[24000:72000], whole[i + 24000 - m:i + 72000 + m]
            c = np.fft.irfft(np.fft.rfft(ref, 1 << 17) * np.conj(np.fft.rfft(seg, 1 << 17)))[:2 * m + 1]
            assert abs(int(np.argmax(c)) - m) <= 48, (sel, (int(np.argmax(c)) - m) / 48)       # within 1 ms

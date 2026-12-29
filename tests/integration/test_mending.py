"""Letters with dots, lines and damage in two frames in a row, through the real chain (ADR 0051): the finished pictures are the
clean ones again, the script gives what the scan decided, and a quick remake equals a whole run."""
from __future__ import annotations

import json

import cv2
import numpy as np
import pytest

from fstk.quality import measure
from tests.integration import test_quick_remake as remake_test
from tests.integration.test_real_picture_chain import READY, REQUIRED
from tests.unit.test_mend import _letters, _notch, _picture

pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
W, H, FRAMES = 320, 240, remake_test.FRAMES
DOTS, LINE, PAIR = (60, 62, 63, 200, 260), (90, 230), (120, 121)


def _clean(n: int) -> np.ndarray:
    return _letters(_picture(n)) if n < 300 else _picture(n, seed=8)


def _damaged(n: int) -> np.ndarray:
    y = _clean(n)
    if n in DOTS:
        y = _notch(y, n, n % 2)[0]
    if n in LINE:
        y[180, 60:110] = 200
        y[180, 110:260] += 20
    if n in PAIR:
        y[200, 90:140] = 190
    y[:4], y[:, :6] = 16, 16
    return np.clip(np.rint(y * 4), 64, 940) / 4


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    import subprocess

    path = tmp_path_factory.mktemp("mend") / "chain.mkv"
    data = []
    for n in range(FRAMES):
        y = _damaged(n) * 4
        c = [512 + 30 * cv2.resize(_picture(0)[:, :W] - 60, (W // 2, H)) / 12 for _ in (0, 1)]
        data.append(b"".join(np.clip(np.rint(p), 64, 940).astype("<u2").tobytes() for p in (y, *c)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv422p10le", "-s", f"{W}x{H}", "-r",
                    "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", str(path)], input=b"".join(data), check=True)
    return path


def _finished(ep) -> dict[int, np.ndarray]:
    crop = ep.ws.store.load().get("quality.crop")
    assert crop["top"] == 4
    return {n: p.y for n, p in enumerate(ep.vs.iter_planes(ep.path("finish_script")))}, crop


def test_the_damage_is_mended_in_the_finished_picture(tmp_path, source):
    ep = remake_test.Episode(tmp_path / "a", source)
    ep.make("first", [])
    rep = json.loads(ep.path("quality_video_report").read_text())
    assert not rep["proof"]["issues"], rep["proof"]
    assert [x["frame"] for x in sorted(rep["dots"]["most"], key=lambda x: x["frame"])] == list(DOTS)
    assert rep["dropouts"]["likely_count"] == 0
    got, c = _finished(ep)
    for n in (*DOTS, *LINE, *PAIR):
        cut = np.s_[c["top"]:H - c["bottom"], c["left"]:W - c["right"]]
        clean, was = _clean(n)[cut], _damaged(n)[cut]
        hit = np.abs(was - clean) > 12
        assert np.abs(got[n] - clean)[hit].mean() < .15 * np.abs(was - clean)[hit].mean(), n
        assert np.abs(got[n] - was)[~cv2.dilate(hit.astype(np.uint8), np.ones((9, 61), np.uint8)).astype(bool)].max() == 0, n
    for n in (59, 61, 64, 89, 91, 119, 122, 150):                   # the frames beside them are left alone
        assert np.array_equal(got[n], _damaged(n)[c["top"]:H - c["bottom"], c["left"]:W - c["right"]]), n

    # a fix beside a frame with dots, and one on such a frame: the quick way equals a whole run
    fix = [{"first": 61, "last": 61, "action": "ld-patch", "rect": [60, 60, 80, 40], "src": -1, "note": "a visible defect"},
           {"first": 200, "last": 200, "action": "interpolate", "note": "a visible defect"}]
    ep.make("second", fix)
    assert json.loads(ep.path("quality_video_report").read_text())["made_again"]["frames"] == [61, 200] and ep.encoded()["spliced"]
    whole = remake_test.Episode(tmp_path / "b", source)
    whole.make("only", fix)
    assert whole.encoded()["spliced"] is None
    assert ep.pictures() == whole.pictures() and ep.report() == whole.report()
    assert measure.MIN_LENGTH == 8

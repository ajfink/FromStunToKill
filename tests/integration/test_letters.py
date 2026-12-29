"""Credits cleaned from their whole card, through the real chain (ADR 0052): the letters are clean in every frame of the card, the
picture behind them is the frame's own, and a quick remake equals a whole run."""
from __future__ import annotations

import json
import subprocess

import cv2
import numpy as np
import pytest

from tests.integration import test_quick_remake as remake_test
from tests.integration.test_real_picture_chain import READY, REQUIRED

pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
W, H, FRAMES = 320, 240, remake_test.FRAMES
FIRST, LAST = 120, 179


def _ink() -> np.ndarray:
    a, x = np.zeros((H, W), np.uint8), 40
    for c in "HERMAN ZIM":
        cv2.putText(a, c, (x, 150), cv2.FONT_HERSHEY_DUPLEX, .9, 255, 3, cv2.LINE_AA)
        x += cv2.getTextSize(c, cv2.FONT_HERSHEY_DUPLEX, .9, 3)[0][0] + 4
    return cv2.GaussianBlur(a.astype(np.float32) / 255, (0, 0), .6)


INK = _ink()
BACK = cv2.GaussianBlur(np.random.default_rng(3).normal(0, 1, (H, W + 500)).astype(np.float32), (0, 0), 7)


def _scene(n: int) -> np.ndarray:
    y = 60 + 14 * BACK[:, n:n + W] / BACK.std() + np.random.default_rng(1000 + n).normal(0, 1.5, (H, W))
    y[:4], y[:, :6] = 16, 16
    return np.rint(y * 4) / 4


def _clean(n: int) -> np.ndarray:
    return _scene(n) * (1 - INK) + 200 * INK if FIRST <= n <= LAST else _scene(n)


def _damaged(n: int) -> np.ndarray:
    y = _clean(n)
    if FIRST <= n <= LAST and n % 3:                       # two frames of three: too many for the frames beside them to help
        hit = (INK > .8) & (np.random.default_rng(n).random(INK.shape) < .3)
        hit[n % 2::2] = False
        y[hit] = 40
    return np.clip(np.rint(y * 4), 64, 940) / 4


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    path = tmp_path_factory.mktemp("letters") / "chain.mkv"
    data = []
    for n in range(FRAMES):
        half = cv2.resize(INK, (W // 2, H), interpolation=cv2.INTER_AREA) * (FIRST <= n <= LAST)
        data.append(b"".join(np.clip(np.rint(p), 64, 940).astype("<u2").tobytes()
                             for p in (_damaged(n) * 4, 512 + 120 * half, 512 - 90 * half)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv422p10le", "-s", f"{W}x{H}", "-r",
                    "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", str(path)], input=b"".join(data), check=True)
    return path


def test_the_letters_are_clean_and_a_quick_remake_is_the_same(tmp_path, source):
    ep = remake_test.Episode(tmp_path / "a", source)
    ep.make("first", [])
    rep = json.loads(ep.path("quality_video_report").read_text())
    assert [(c["first"], c["last"]) for c in rep["cards"]["list"]] == [(FIRST, LAST)] and not rep["proof"]["issues"], rep["proof"]
    crop = ep.ws.store.load().get("quality.crop")
    cut = np.s_[crop["top"]:H - crop["bottom"], crop["left"]:W - crop["right"]]
    got = {n: p.y for n, p in enumerate(ep.vs.iter_planes(ep.path("finish_script")))}
    far = cv2.dilate((INK > .02).astype(np.uint8), np.ones((9, 61), np.uint8))[cut] == 0
    for n in (FIRST, 133, 152, LAST):
        clean, was = _clean(n)[cut], _damaged(n)[cut]
        hit = np.abs(was - clean) > 40
        assert np.abs(got[n] - clean)[INK[cut] > .9].max() < 6 and (not hit.any() or np.abs(got[n] - clean)[hit].mean() < 3), n
        assert np.abs(got[n] - was)[far].max() == 0, n
    for n in (FIRST - 1, LAST + 1, 60):
        assert np.array_equal(got[n], _damaged(n)[cut]), n

    # a frame redrawn inside the card and one far from it: the same as when the whole episode is done with them
    fix = [{"first": 150, "last": 150, "action": "interpolate", "note": "a visible defect"},
           {"first": 300, "last": 300, "action": "interpolate", "note": "a visible defect"}]
    ep.make("second", fix)
    assert json.loads(ep.path("quality_video_report").read_text())["made_again"]["frames"] == [150, 300]
    whole = remake_test.Episode(tmp_path / "b", source)
    whole.make("only", fix)
    assert ep.pictures() == whole.pictures() and ep.report() == whole.report()

"""Replacement frames borrowed from the DVD for operator frame fixes (media.frame_replace)."""
from __future__ import annotations

import cv2
import numpy as np
import pytest

from fstk.media import frame_replace as pr


def scene(seed: int, w=384, h=242) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = rng.integers(0, 255, (h, w, 3), dtype=np.uint8)
    img = cv2.GaussianBlur(img, (0, 0), 6)
    return cv2.normalize(img, None, 40, 215, cv2.NORM_MINMAX)


def shot(seed: int, n: int, w=384, h=242, step=3) -> np.ndarray:
    """Frame ``n`` of a slow pan across one scene."""
    wide = scene(seed, w + 200, h)
    return wide[:, step * n: step * n + w].copy()


def dvd_of(frames: list[np.ndarray], *, turn=0.12) -> np.ndarray:
    """The same frames as a player shows the DVD: 29.97 a second (every fifth is the one before again), another width with
    other edges, and the hue turned."""
    c, s = np.cos(turn), np.sin(turn)
    hue = np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]], np.float32) @ np.diag([0.94, 0.98, 1.03]).astype(np.float32)
    out = []
    for k, f in enumerate(frames):
        small = cv2.resize(cv2.copyMakeBorder(f[:, 8:-4], 0, 0, 10, 6, cv2.BORDER_CONSTANT), (360, 240), interpolation=cv2.INTER_AREA)
        out += [np.clip((small.astype(np.float32) - 120) @ hue.T + 118, 0, 255).astype(np.uint8)] * (2 if k % 4 == 3 else 1)
    return np.stack(out)


CUT = 10
FILM = [shot(10, n) if n < CUT else shot(20, n) for n in range(20)]


def ld_around(n: int, last: int | None = None, damage: bool = True) -> dict[int, np.ndarray]:
    last = n if last is None else last
    ld = {k: FILM[k].copy() for k in range(n - 3, last + 4)}
    if damage:
        for k in range(n, last + 1):
            ld[k][100:112] = 255
    return ld


@pytest.mark.parametrize("n", [5, CUT - 1, CUT, 14])
def test_the_dvd_frame_is_the_very_frame_also_at_a_cut(n):
    got, why = pr.borrow_dvd_frame(ld_around(n), n, n, dvd_of(FILM))
    assert got is not None, why
    img = got.image.astype(float) / 257
    assert got.image.dtype == np.uint16 and img.shape == FILM[n].shape
    inside = np.s_[20:-20, 30:-30]

    def off(k):
        return np.abs(img[inside] - FILM[k][inside].astype(float)).mean()

    assert off(n) < 3.0 and off(n) == min(off(k) for k in range(n - 3, n + 4)), [off(k) for k in range(n - 3, n + 4)]
    assert np.abs(img[98:114, 30:-30] - FILM[n][98:114, 30:-30].astype(float)).mean() < 4.0           # the damage is gone


def test_two_frames_across_a_cut_come_each_from_their_shot():
    got, why = pr.borrow_dvd_frame(ld_around(CUT - 1, CUT), CUT - 1, CUT, dvd_of(FILM))
    assert got is not None, why
    for img, n in zip(got.images, (CUT - 1, CUT), strict=True):
        assert np.abs(img[20:-20, 30:-30] / 257 - FILM[n][20:-20, 30:-30].astype(float)).mean() < 3.0


def test_a_still_shot_is_no_reason_to_give_up():
    film = [scene(10)] * 10 + [scene(20)] * 10
    ld = {k: film[k] for k in range(5, 12)}
    got, why = pr.borrow_dvd_frame(ld, 8, 8, dvd_of(film))
    assert got is not None and np.abs(got.image[20:-20, 30:-30] / 257 - film[8][20:-20, 30:-30].astype(float)).mean() < 3.0, why


def test_borrow_declines_when_the_dvd_has_no_such_frame():
    other = dvd_of([shot(50, n) for n in range(20)])
    got, why = pr.borrow_dvd_frame(ld_around(5), 5, 5, other)
    assert got is None and why
    got, why = pr.borrow_dvd_frame({5: FILM[5], 6: FILM[6]}, 5, 5, dvd_of(FILM))
    assert got is None and "one side" in why


def test_the_dvd_is_laid_on_also_when_the_fine_fitting_gives_up(monkeypatch):
    """S01E18 on the Mac, 2026-12-30: "the DVD's picture could not be laid on the LaserDisc's" in an ordinary shot."""
    monkeypatch.setattr(pr, "register_affine", lambda *_a: None)
    got, why = pr.borrow_dvd_frame(ld_around(14), 14, 14, dvd_of(FILM))
    assert got is not None, why
    assert np.abs(got.image[20:-20, 30:-30] / 257 - FILM[14][20:-20, 30:-30].astype(float)).mean() < 8.0


def test_a_picked_dvd_frame_is_laid_on_and_matched_and_never_refused():
    dvd = dvd_of(FILM)
    ld = ld_around(5)
    got = pr.lay_dvd_frame(ld, 5, dvd[6])                                     # film frame 5: one repeated before it
    assert np.abs(got.image[20:-20, 30:-30] / 257 - FILM[5][20:-20, 30:-30].astype(float)).mean() < 3.0 and got.reference in ("own", "prev")
    other = pr.lay_dvd_frame(ld, 5, dvd_of([shot(50, n) for n in range(4)])[0])
    assert other.image.shape == FILM[5].shape and other.reference == "none"


def test_frames_are_followed_in_their_order():
    like = np.zeros((4, 9))
    for i, j in enumerate((2, 3, 5, 6)):
        like[i, j] = 0.9
    like[1, 7] = 1.0                                     # alike, but out of order
    assert pr.follow(like, [1.0] * 4)[0] == [2, 3, 5, 6]
    assert pr.follow(like[:, :3], [1.0] * 4) == ([], 0.0)


def test_av_proxy_is_h264_8bit_with_aac_and_atomic(tmp_path):
    import shutil
    import subprocess

    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg")
    from fstk.tools.ffmpeg import FFmpeg

    src = tmp_path / "s.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24000/1001",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "4", "-c:v", "libx265",
                    "-pix_fmt", "yuv420p10le", "-x265-params", "log-level=none", "-c:a", "flac", str(src)], check=True)
    ff = FFmpeg("ffmpeg", "ffprobe")
    out = ff.av_proxy(src, 1.0, 2.0, tmp_path / "p" / "chunk-01.mp4")
    info = ff.probe(out)
    v = info.only("video").raw
    assert v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p"
    assert any(s.raw.get("codec_name") == "aac" for s in info.streams)
    assert 1.8 < info.duration_s < 2.3 and not list((tmp_path / "p").glob("*.part*"))

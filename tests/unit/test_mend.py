"""Damage beyond a single spot (ADR 0051): dots in bright lettering, lines, the same spot in two frames; and what is no damage."""
from __future__ import annotations

import cv2
import numpy as np

from fstk.quality import measure, mend
from fstk.stages.quality import _boxes

W, H = 320, 240


def _picture(n: int, shift: int = 0, seed: int = 7) -> np.ndarray:
    b = cv2.GaussianBlur(np.random.default_rng(seed).normal(0, 1, (H, W + 200)).astype(np.float32), (0, 0), 6)
    y = 60 + 12 * b[:, 60 + shift * n:60 + shift * n + W] / b.std()
    return (y + np.random.default_rng(100 + n).normal(0, 1.5, (H, W))).astype(np.float32)


def _letters(y: np.ndarray) -> np.ndarray:
    ink = cv2.GaussianBlur(cv2.putText(np.zeros((H, W), np.uint8), "HERMAN", (30, 130), cv2.FONT_HERSHEY_SIMPLEX, 2.0, 255, 9)
                           .astype(np.float32) / 255, (0, 0), 0.8)
    return y * (1 - ink) + 210 * ink


def _notch(y: np.ndarray, seed: int, field: int = 0) -> tuple[np.ndarray, np.ndarray]:
    """Dark dots at the edges of the bright letters, on every other line."""
    rng, out = np.random.default_rng(seed), y.copy()
    bright = y > 190
    edge = bright & ~(cv2.erode(bright.astype(np.uint8), np.ones((1, 7), np.uint8)) > 0)
    hit = edge & (rng.random(y.shape) < .5)
    hit[1 - field::2] = False
    hit[:, 1:] &= ~hit[:, :-1]
    out[hit] = 70
    return out, hit


def test_dots_in_letters_are_found_and_mended_and_a_clean_frame_is_not_touched():
    clean = [_letters(_picture(n)) for n in range(5)]
    cur, hit = _notch(clean[2], 1)
    m = mend.dots(clean[1], cur, clean[3])
    assert hit.sum() > 100 and (m & hit).sum() > .85 * hit.sum() and not (m & ~hit).any()
    fixed = mend.undot(clean[1], cur, clean[3], mend.marks(m))
    assert np.abs(fixed - clean[2])[m].mean() < 12 < 100 < np.abs(cur - clean[2])[m].mean()
    assert np.array_equal(fixed[mend.marks(m) == 0], cur[mend.marks(m) == 0])
    assert not mend.dots(clean[1], clean[2], clean[3]).any()


def test_the_next_frame_may_have_its_own_dots():
    clean = [_letters(_picture(n)) for n in range(5)]
    (a, hit), (b, _other) = _notch(clean[2], 1), _notch(clean[3], 2)
    m = mend.dots(clean[1], a, b)
    assert (m & hit).sum() > .8 * hit.sum()


def test_a_woven_cloth_that_moves_is_picture():
    """S01E03: dark holes one line high in a bright cloth, moving. They lie a little further along in the next frame."""
    holes = np.full((H, W + 60), 180, np.float32)
    holes[::6, ::8] = holes[3::6, 4::8] = 90
    a, b, c = (holes[:, 3 * k:3 * k + W].copy() for k in range(3))
    assert not mend.dots(a, b, c).any()


def _spots(p, c, n):
    m = measure.dropout_mask(p, c, n)
    return [(b, measure.dropout_strength(p, c, n, m, b)) for b in _boxes(m)], m


def test_a_line_is_mended_along_its_whole_length_in_a_moving_shot():
    p, clean, n = _picture(0, 4), _picture(1, 4), _picture(2, 4)
    c = clean.copy()
    c[100, 80:120] = 200                                       # the plain part
    c[100, 120:260] += 16                                      # and the faint rest of it
    spots, m = _spots(p, c, n)
    box = max(spots, key=lambda s: s[1])[0]
    fixes, why = mend.line(1, c, {-1: (p, measure.dropout_mask(p, p, p)), 1: (n, measure.dropout_mask(n, n, n))}, box, m, max_cost=4.0)
    assert why == "ok" and {(f.dx, f.src) for f in fixes} <= {(4, -1), (-4, 1)}
    assert min(f.x for f in fixes) <= 80 and max(f.x + f.w for f in fixes) >= 250
    out = c.copy()
    for f in fixes:
        out[f.y:f.y + f.h, f.x:f.x + f.w] = {-1: p, 1: n}[f.src][f.y + f.dy:f.y + f.dy + f.h, f.x + f.dx:f.x + f.dx + f.w]
    assert np.abs(out - clean)[100, 80:250].mean() < 3 < 15 < np.abs(c - clean)[100, 80:250].mean()


def test_the_same_line_in_two_frames_in_a_row_is_seen():
    f = [_picture(n) for n in range(6)]
    for k in (2, 3):
        f[k][100, 80:130] += 90
    assert not any(s for k in (2, 3) for _b, s in _spots(f[k - 1], f[k], f[k + 1])[0])       # each hides the other
    both = mend.pair(f[1], f[2], f[3], f[4])
    (box,) = _boxes(both)
    assert box.y <= 100 < box.y + box.h and both[100, 80:130].mean() > .9
    assert measure.dropout_strength(f[1], f[2], f[4], both, box) and measure.dropout_strength(f[1], f[3], f[4], both, box)
    assert not mend.pair(f[0], f[1], f[2], f[3]).any()         # one of the two is clean


def test_a_clean_frame_between_two_damaged_ones_is_not_the_odd_one_out():
    f = [_picture(n) for n in range(5)]
    for k in (1, 3):
        f[k][100, 80:100] += 90
    spots, m = _spots(f[1], f[2], f[3])
    (box, _s), = spots
    assert mend.neighbors_are_off(*f, box, m)
    g = [_picture(n) for n in range(5)]
    g[2][100, 80:100] += 90
    (box, _s), = _spots(g[1], g[2], g[3])[0]
    assert not mend.neighbors_are_off(*g, box, measure.dropout_mask(*g[1:4]))


def test_a_star_that_comes_in_at_the_edge_is_no_dropout():
    """S01E17, 63807: flagged, while the damaged frame was the one before it."""
    sky = [np.full((H, W), 17, np.float32) + np.random.default_rng(n).normal(0, 1, (H, W)).astype(np.float32) for n in range(3)]
    sky[1][60, 300:316] = 200
    sky[1][62, 302:314] = 180
    assert any(s for _b, s in _spots(*sky)[0])                 # by itself it looks like one
    sky[2][64:67, 288:298] = 190                               # but it travels on
    assert not any(s for _b, s in _spots(*sky)[0])


def test_a_star_that_flickers_among_other_stars_is_no_dropout():
    """S01E13, 31990: a star thinner than a line shows in one frame and not in the next. By itself such a streak is a dropout."""
    sky = [np.full((H, W), 4, np.float32) + np.random.default_rng(n).normal(0, 1, (H, W)).astype(np.float32) for n in range(3)]
    sky[1][60, 150:166] = 110
    assert any(s for _b, s in _spots(*sky)[0])
    rng = np.random.default_rng(9)
    for x, y in zip(rng.integers(40, 250, 24), rng.permutation(np.arange(20, 100, 3))[:24], strict=True):
        if abs(y - 60) < 4:
            continue
        for k, f in enumerate(sky):
            f[y, x + 14 * k:x + 14 * k + 12] = 35
    assert not any(s for _b, s in _spots(*sky)[0])


def test_lines_that_slope_are_in_the_picture():
    """S01E18, 10978: a screen on the set shows a half-drawn line of text for one frame. A dropout never slopes."""
    level = [np.full((H, W), 20, np.float32) + np.random.default_rng(n).normal(0, 1, (H, W)).astype(np.float32) for n in range(3)]
    slope = [f.copy() for f in level]
    level[1][60, 60:180] = 130
    for x in range(60, 180):
        slope[1][60 + (x - 60) // 17, x] = 130
    assert any(s for _b, s in _spots(*level)[0])
    assert not any(s for _b, s in _spots(*slope)[0])

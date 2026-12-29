"""Pure-numpy picture measurements (levels, grain, chroma noise, dot crawl, dropouts).

All inputs are ``fstk.quality.frames.Planes`` on the 8-bit code scale. Grain is *measured*, never
modeled: the residual after a small Gaussian blur, taken only in flat regions so picture detail is
not counted as grain.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from fstk.quality.frames import Planes, upsample_chroma

GRAIN_SIGMA = 1.5
FLAT_GRADIENT = 1.2            # max |gradient| of the 5x5 box-smoothed luma for "flat"
MIN_FLAT_PIXELS = 2000


# ------------------------------------------------------------------------------ levels
def level_stats(ys: list[np.ndarray]) -> dict[str, float]:
    """Pooled luma percentiles (8-bit codes) over many frames plus clipping fractions."""
    pooled = np.concatenate([y.ravel()[::7] for y in ys])         # subsample: percentiles are stable
    q = np.percentile(pooled, [0.1, 1, 50, 99, 99.9])
    return {"p0_1": float(q[0]), "p1": float(q[1]), "p50": float(q[2]), "p99": float(q[3]), "p99_9": float(q[4]),
            "frac_below_16": float((pooled < 15.5).mean()), "frac_above_235": float((pooled > 235.5).mean()),
            "frac_floor": float((pooled <= 1.5).mean()), "frac_ceiling": float((pooled >= 254.5).mean())}


def compare_levels(ld: dict[str, float], ref: dict[str, float], *, black_tol: float = 3.0,
                   white_tol: float = 6.0, mid_tol: float = 6.0) -> list[dict]:
    """Findings where the delivered luma differs from the reference (DVD) beyond tolerance.

    Black point = p1, white point = p99. ``mid`` catches a gamma/contrast slip the end points miss.
    The reference is a *measurement target only*; nothing here changes pixels.
    """
    out = []
    for key, tol, label in (("p1", black_tol, "black point"), ("p99", white_tol, "white point"),
                            ("p50", mid_tol, "median luma")):
        d = ld[key] - ref[key]
        out.append({"check": label, "ld": round(ld[key], 2), "reference": round(ref[key], 2), "delta": round(d, 2),
                    "tolerance": tol, "status": "PASS" if abs(d) <= tol else "FLAG"})
    return out


def clipping_findings(stats: dict[str, float], *, floor_limit: float = 0.02, ceiling_limit: float = 0.01) -> list[dict]:
    """Absolute clipping: a lot of pixels pinned to code 0/255 means crushed blacks or blown whites."""
    return [{"check": "crushed blacks (codes <= 1)", "value": round(stats["frac_floor"], 4), "limit": floor_limit,
             "status": "PASS" if stats["frac_floor"] <= floor_limit else "FLAG"},
            {"check": "clipped whites (codes >= 255)", "value": round(stats["frac_ceiling"], 4), "limit": ceiling_limit,
             "status": "PASS" if stats["frac_ceiling"] <= ceiling_limit else "FLAG"}]


# ------------------------------------------------------------------------------ flat areas and grain
def flat_mask(y: np.ndarray, *, gradient: float = FLAT_GRADIENT) -> np.ndarray:
    sm = cv2.blur(y.astype(np.float32), (5, 5))
    gx = np.abs(cv2.Sobel(sm, cv2.CV_32F, 1, 0, ksize=3)) / 8.0
    gy = np.abs(cv2.Sobel(sm, cv2.CV_32F, 0, 1, ksize=3)) / 8.0
    mask = (gx + gy) < gradient
    mask[:4, :] = mask[-4:, :] = False
    mask[:, :4] = mask[:, -4:] = False
    return mask


def _residual(a: np.ndarray, sigma: float = GRAIN_SIGMA) -> np.ndarray:
    a = a.astype(np.float32)
    return a - cv2.GaussianBlur(a, (0, 0), sigma)


def grain_power(y: np.ndarray, mask: np.ndarray | None = None) -> dict[str, float] | None:
    """Luma grain: residual std (codes) in flat areas, and fine/coarse ratio as a grain-*structure* number.

    Returns None when the frame has too little flat area to say anything (the caller skips it).
    """
    mask = flat_mask(y) if mask is None else mask
    if int(mask.sum()) < MIN_FLAT_PIXELS:
        return None
    fine, coarse = _residual(y, 0.8)[mask], _residual(y, 2.5)[mask]
    r = _residual(y)[mask]
    return {"std": float(r.std()), "fine_over_coarse": float(fine.std() / max(coarse.std(), 1e-6)),
            "flat_pixels": int(mask.sum())}


def grain_retention(before: np.ndarray, after: np.ndarray) -> dict[str, float] | None:
    """How much grain a processing step kept: after/before residual std in the *before* frame's flat areas.

    1.0 = unchanged; < 1 = grain lost (smoothing); > 1 = noise added. None if undefined.
    """
    mask = flat_mask(before)
    if int(mask.sum()) < MIN_FLAT_PIXELS:
        return None
    b, a = _residual(before)[mask], _residual(after)[mask]
    if b.std() < 1e-6:
        return None
    return {"ratio": float(a.std() / b.std()), "before_std": float(b.std()), "after_std": float(a.std())}


# ------------------------------------------------------------------------------ chroma noise / dot crawl
def chroma_noise(p: Planes) -> dict[str, float] | None:
    """Chroma residual std (codes) in luma-flat areas, Cb and Cr, plus checkerboard (dot-crawl) energy."""
    mask = flat_mask(p.y)
    if int(mask.sum()) < MIN_FLAT_PIXELS:
        return None
    u, v = upsample_chroma(p)
    ru, rv = _residual(u)[mask], _residual(v)[mask]
    return {"cb_std": float(ru.std()), "cr_std": float(rv.std()),
            "dot_crawl_luma": checker_energy(p.y), "dot_crawl_chroma": max(checker_energy(u), checker_energy(v))}


def still_flicker(prev: Planes, cur: Planes) -> float | None:
    """Mean color change (|ΔCb| + |ΔCr|, codes) between two consecutive frames where luma is still: color noise
    and cross-color flicker, which the chroma cleanup should take away (ADR 0025; the chroma test's measure)."""
    still = cv2.blur(np.abs(cur.y - prev.y).astype(np.float32), (5, 5)) < 1.5
    dc = np.abs(cur.u - prev.u) + np.abs(cur.v - prev.v)
    stc = cv2.resize(still.astype(np.uint8), (dc.shape[1], dc.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    return float(dc[stc].mean()) if int(stc.sum()) > 500 else None


def checker_energy(a: np.ndarray, block: int = 16) -> float:
    """RMS over blocks of the Nyquist-checkerboard component (the signature of composite dot crawl)."""
    h, w = (a.shape[0] // block) * block, (a.shape[1] // block) * block
    x = a[:h, :w].astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    sign = np.where(((yy + xx) & 1) == 0, 1.0, -1.0).astype(np.float32)
    prod = (x - cv2.blur(x, (3, 3))) * sign
    blocks = prod.reshape(h // block, block, w // block, block).mean(axis=(1, 3))
    return float(np.sqrt((blocks ** 2).mean()))


def cross_colour_ratio(p: Planes) -> float | None:
    """Chroma activity where luma has fine detail vs where it is flat; >> 1 means luma detail leaks into colour.

    The flat-area activity is mostly color noise, so the ratio falls when the noise rises (a single capture reads
    lower than a stack) and rises when the noise is cleaned: use ``cross_colour`` for a figure that does not."""
    out = cross_colour(p)
    return None if out is None else out["ratio"]


def cross_colour(p: Planes) -> dict[str, float] | None:
    """Chroma activity where luma has fine detail, as a ratio to flat areas (``ratio``) and as the excess over flat
    areas in 8-bit codes (``excess``, CP217): the color noise is in both areas alike, so the excess is what luma
    detail adds to the color (cross-color, and real color edges), whatever the noise."""
    mask = flat_mask(p.y)
    detail = ~mask
    detail[:4, :] = detail[-4:, :] = False
    detail[:, :4] = detail[:, -4:] = False
    if int(mask.sum()) < MIN_FLAT_PIXELS or int(detail.sum()) < MIN_FLAT_PIXELS:
        return None
    u, v = upsample_chroma(p)
    act = np.abs(_residual(u)) + np.abs(_residual(v))
    flat, busy = float(act[mask].mean()), float(act[detail].mean())
    return {"ratio": busy / max(flat, 1e-3), "excess": busy - flat}


# ------------------------------------------------------------------------------ dropouts
@dataclass
class Dropout:
    x: int
    y: int
    w: int
    h: int
    area: int
    peak: float


def dropout_mask(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, *, threshold: float = 28.0,
                 static: float = 10.0, min_run: int = 5) -> np.ndarray:
    """Pixels of ``cur`` that disagree with both neighbors while those agree with each other.

    LaserDisc dropouts are short horizontal streaks, so a horizontal close (>= ``min_run`` wide) keeps
    them and drops isolated grain peaks. Moving areas (neighbors disagree) are never flagged: a
    real detail change is not a defect.
    """
    p, c, n = (a.astype(np.float32) for a in (prev, cur, nxt))
    med = np.maximum(np.minimum(p, c), np.minimum(np.maximum(p, c), n))    # median of three, without a sort
    candidate = (np.abs(c - med) > threshold) & (np.abs(p - n) < static)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (min_run, 1))
    closed = cv2.morphologyEx(candidate.astype(np.uint8), cv2.MORPH_CLOSE, k)
    opened = cv2.morphologyEx(closed, cv2.MORPH_OPEN, k)
    return opened.astype(bool)


#: What a left-over disc dropout looks like in a finished frame, against movement, sparkle and small lights, which the
#: mask above also picks up. Measured 2026-12-28 (S01E10, 72 frames of which every marked spot was looked at or came from the
#: same shots: 2,343 spots, none passes; dropouts drawn into the same frames: 95 % of those 15 or more pixels wide pass).
ALONE = 0.7                  # it stands out from the lines above and below as much as from the frames around it: a dropout
                             # hits one line of one field, and the lines next to it belong to the other field
OVER_TEXTURE = 1.5           # ... and more than the picture around it varies from line to line
OVER_CHANGE = 2.0            # ... and more than the picture around it changes from frame to frame
NOT_MOVED = 0.5              # the same shape is not found a little to the side in the frame before or after
MIN_LENGTH = 8               # pixels; shorter ones are too small to see for one frame
SLOPE_WIDTH, SLOPE_ROWS, SLOPE_FIT = 60, 4.0, 0.7   # a spot this wide that rises or falls this much along a line
STAR_LENGTH, STAR_DARK = 30, 50.0        # a short bright spot on dark sky is a star when the frame before or after has one ...
STAR_REACH = (48, 14)                    # ... this near: a moving one, or one that comes in at the edge of the picture
STAR_FIELD, STAR_FAINT, STAR_HEIGHT, STARS = (150, 50), 14, 5, 5   # other small points around it, and how many make a star field


def in_picture(x: int, y: int, w: int, h: int, crop: dict, width: int, height: int) -> bool:
    """Whether a spot's box (which has a margin of 4 columns and 2 rows around the spot itself) lies in the picture that is
    delivered. The rows above it carry the disc's caption signal, which comes and goes like a dropout and is cut off."""
    left, top = int(crop.get("left") or 0), int(crop.get("top") or 0)
    right, bottom = width - int(crop.get("right") or 0), height - int(crop.get("bottom") or 0)
    x0, x1 = (x + 4 if x else 0), (x + w - 4 if x + w < width else width)
    y0, y1 = (y + 2 if y else 0), (y + h - 2 if y + h < height else height)
    return x1 > left and x0 < right and y1 > top and y0 < bottom


def dropout_strength(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, mask: np.ndarray, d: Dropout) -> float:
    """How plainly a marked spot is a disc dropout (its difference in 8-bit codes times its length), or 0 when it is more
    likely part of the picture. ``mask``: ``dropout_mask`` of these three frames; ``d``: one spot's box in it."""
    h, w = cur.shape
    y0, y1 = max(1, d.y - 6), min(h - 1, d.y + d.h + 6)
    x0, x1 = max(0, d.x - 10), min(w, d.x + d.w + 10)
    spot = mask[y0:y1, x0:x1]
    length = int(spot.sum(1).max()) if spot.size else 0
    if length < MIN_LENGTH:
        return 0.0
    c = cur[y0 - 1:y1 + 1, x0:x1].astype(np.float32)
    around = (prev[y0:y1, x0:x1].astype(np.float32) + nxt[y0:y1, x0:x1].astype(np.float32)) / 2
    lines = np.abs(c[1:-1] - (c[:-2] + c[2:]) / 2)
    change = np.abs(c[1:-1] - around)
    ring = cv2.dilate(spot.astype(np.uint8), np.ones((3, 5), np.uint8)) == 0
    if not ring.any():
        return 0.0
    line, diff = float(lines[spot].mean()), float(change[spot].mean())
    if (line < ALONE * diff or line < OVER_TEXTURE * max(float(np.percentile(lines[ring], 90)), 1.5)
            or diff < OVER_CHANGE * max(float(np.percentile(change[ring], 90)), 1.5)):
        return 0.0
    ty0, ty1, tx0, tx1 = max(0, d.y - 1), min(h, d.y + d.h + 1), max(0, d.x - 2), min(w, d.x + d.w + 2)
    shape = cur[ty0:ty1, tx0:tx1].astype(np.float32)
    best = here = np.inf
    for other in (prev, nxt):
        area = other[max(0, ty0 - 5):ty1 + 5, max(0, tx0 - 28):tx1 + 28].astype(np.float32)
        best = min(best, float(cv2.matchTemplate(area, shape, cv2.TM_SQDIFF).min()))
        here = min(here, float(((other[ty0:ty1, tx0:tx1].astype(np.float32) - shape) ** 2).sum()))
    if best < NOT_MOVED * max(here, 1.0) or _slopes(spot) or _a_star(prev, cur, nxt, spot, y0, x0, length):
        return 0.0
    return round(diff * length, 1)


def _slopes(spot: np.ndarray) -> bool:
    """Whether the marked pixels follow a sloping line. A dropout runs along the disc's lines exactly; lines that slope are in
    the picture (S01E18, 10978: a half-drawn screen on the set, for one frame)."""
    ys, xs = np.nonzero(spot)
    wide = float(xs.max() - xs.min())
    if wide < SLOPE_WIDTH:
        return False
    slope = float(np.polyfit(xs, ys, 1)[0])
    return abs(slope) * wide >= SLOPE_ROWS and float(np.abs(np.corrcoef(xs, ys)[0, 1])) > SLOPE_FIT


def _a_star(prev, cur, nxt, spot, y0, x0, length) -> bool:
    """Whether a marked spot is one of the bright points that travel over a dark sky (S01E17, 63807: the flag was a star coming
    in at the right edge). Its shape changes from frame to frame, so only a point about as bright is looked for. A star thinner
    than a line shows in one frame and not in the next (S01E13, 31990): among other points it is taken for a star as well."""
    if length > STAR_LENGTH:
        return False
    ys, xs = np.nonzero(spot)
    cy, cx, (rx, ry) = y0 + int(ys.mean()), x0 + int(xs.mean()), STAR_REACH
    area = np.s_[max(0, cy - ry):cy + ry + 1, max(0, cx - rx):cx + rx + 1]
    dark = float(np.median(cur[area]))
    peak = float(cur[y0:y0 + spot.shape[0], x0:x0 + spot.shape[1]][spot].max()) - dark
    if dark > STAR_DARK or peak < 28:
        return False
    if max(float(o[area].max()) - float(np.median(o[area])) for o in (prev, nxt)) > 0.5 * peak:
        return True
    rx, ry = STAR_FIELD
    top, left = max(0, cy - ry), max(0, cx - rx)
    points = (cur[top:cy + ry + 1, left:cx + rx + 1] - dark > STAR_FAINT).astype(np.uint8)
    n, _labels, stats, _ = cv2.connectedComponentsWithStats(points, connectivity=8)
    small = (stats[1:n, 2] <= STAR_LENGTH) & (stats[1:n, 2] >= 3) & (stats[1:n, 3] <= STAR_HEIGHT)
    return int(small.sum()) > STARS and small.mean() > 0.6


def dropouts(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, **kw) -> list[Dropout]:
    mask = dropout_mask(prev, cur, nxt, **kw)
    if not mask.any():
        return []
    # join streaks a few lines apart into one defect, then box them
    grown = cv2.dilate(mask.astype(np.uint8), np.ones((5, 9), np.uint8))
    n, _labels, stats, _ = cv2.connectedComponentsWithStats(grown, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, w, h, _a = stats[i]
        inside = mask[y:y + h, x:x + w]
        if not inside.any():
            continue
        diff = np.abs(cur[y:y + h, x:x + w].astype(np.float32) - prev[y:y + h, x:x + w].astype(np.float32))
        out.append(Dropout(int(x), int(y), int(w), int(h), int(inside.sum()), float(diff[inside].max())))
    return out

"""Repairs for damage the box-by-box copy (``conceal``) cannot judge (ADR 0051). Real pixels of the same LaserDisc, as there.

``dots``   Bright lettering and lit windows come off some discs with dark dots, one or two pixels wide, on single lines of one
           field, in some frames and not in the ones around them. Found where a pixel is darker than the lines above and below
           *and* than the frames before and after, in a place that is bright and stands still, and only in groups.
``line``   A dropout that runs along a line: mended in short pieces along its whole length, each piece from where the lines
           around it are found again in the frame before or after, so a moving camera is no obstacle.
``pair``   The same spot damaged in two frames in a row: each frame hides the other from the usual check, so both are compared
           with the frames before and after the two.

Lumas are float32 in 8-bit code units, as everywhere in ``fstk.quality``.
"""
from __future__ import annotations

import numpy as np

from fstk.quality.conceal import Fix
from fstk.quality.measure import Dropout

DARKER, DARKER_THAN_FRAMES = 20.0, 16.0    # codes below the lines above and below, and below the frames around
BRIGHT = 90.0                              # it happens where the picture is bright (the signal is at its limit there)
STILL = 7.0                                # mean difference of the frames around, in the neighborhood of the dot
TEXTURE = 0.65                             # as many dots in both other frames, by this share: it is how the thing looks
GROUP, GROUP_AREA = 3, (41, 21)            # a dot has others near it
NEAR, WIDE = (7, 3), (9, 5)                # around the dots: luma that is only partly hit; color, which spreads further

PIECE, MARGIN, LINES = 24, 12, 4           # a line is mended in pieces this wide, matched with this margin and lines around it
SHIFT_X, SHIFT_Y = 16, 4
FAR_BELOW = 0.25                           # a piece fits when its surroundings differ by this share of the damage at most ...
AT_MOST = 12.0                             # ... and by no more than this many codes
STANDS_OUT, STANDS_OUT_CODES = 1.5, 2.0    # beyond the marked part the line is mended while it differs this much more
SAME = 10.0                                # codes: two frames show the same at a spot
GAP = 5                                    # ... over at most this many pieces that do not


def _lines_around(a: np.ndarray) -> np.ndarray:
    """The darker of the pixels above and below."""
    import cv2

    return cv2.erode(a, np.array([[1], [0], [1]], np.uint8), borderType=cv2.BORDER_REPLICATE)


def dots(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray) -> np.ndarray:
    import cv2

    none = np.zeros(cur.shape, bool)
    m = (cv2.subtract(_lines_around(cur), cur) > DARKER) & (cv2.subtract(cv2.max(prev, nxt), cur) > DARKER_THAN_FRAMES)
    m[0] = m[-1] = False
    ys, xs = np.nonzero(m)
    if ys.size < GROUP:
        return none
    # a frame next to this one can have its own dots at the same place: they are filled for the comparison
    least = np.minimum(*(np.maximum(o[ys, xs], np.minimum(o[ys - 1, xs], o[ys + 1, xs])) for o in (prev, nxt)))
    ok = (least - cur[ys, xs] > DARKER_THAN_FRAMES) & (least > BRIGHT)
    if ok.sum() < GROUP:
        return none
    m = none
    m[ys[ok], xs[ok]] = True
    p, n = cv2.max(prev, _lines_around(prev)), cv2.max(nxt, _lines_around(nxt))
    # Only where the picture stands still. A rule that also took lit windows in a moving shot mended a few more of them and
    # smeared a glittering one (S01E13, 9765): not worth it.
    m &= cv2.blur(cv2.absdiff(p, n), (15, 7)) < STILL
    if m.sum() < GROUP:
        return np.zeros(cur.shape, bool)
    here = cv2.boxFilter(m.astype(np.float32), -1, GROUP_AREA, normalize=False)
    # as many of them in both other frames: that is how the thing looks (a cloth with holes), not damage to this frame
    theirs = cv2.min(*(cv2.boxFilter(((f - o > DARKER) & (f > BRIGHT)).astype(np.float32), -1, GROUP_AREA, normalize=False)
                       for f, o in ((p, prev), (n, nxt))))
    return m & (here > GROUP - 0.5) & (theirs < TEXTURE * here)


def marks(m: np.ndarray) -> np.ndarray:
    """255 the dots, 170 the luma right around them, 85 where only color is mended (what the finishing script reads)."""
    import cv2

    d = m.astype(np.uint8)
    wide, near = cv2.dilate(d, np.ones(WIDE[::-1], np.uint8)), cv2.dilate(d, np.ones(NEAR[::-1], np.uint8))
    return np.where(d > 0, 255, np.where(near > 0, 170, np.where(wide > 0, 85, 0))).astype(np.uint8)


def _middle(a, b, c):
    return np.maximum(np.minimum(a, b), np.minimum(np.maximum(a, b), c))


def undot(prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, mark: np.ndarray) -> np.ndarray:
    """The luma with its dots mended: the middle one of the frames around and the lines above and below; right around the dots
    the middle one of the three frames. The same arithmetic as ``media.finish``."""
    out = cur.copy()
    near, dot = mark == 170, mark == 255
    out[near] = _middle(prev[near], cur[near], nxt[near])
    lines = (np.roll(cur, 1, 0) + np.roll(cur, -1, 0)) / 2
    out[dot] = _middle(prev[dot], nxt[dot], lines[dot])
    return out


# ------------------------------------------------------------------ lines
def _place(cur, src, bad_src, rows, r0, r1, x0, x1, use):
    """(cost, dx, dy) of the best place for one piece of the rows r0..r1 in ``src``, by the lines around it."""
    h, w = cur.shape
    a, b = max(0, x0 - MARGIN), min(w, x1 + MARGIN)
    rr = np.array(rows)
    ref, ok = cur[rr, a:b], use[rr, a:b]
    if ok.sum() < 40:
        return None
    best = None
    for dy in range(-SHIFT_Y, SHIFT_Y + 1, 2):
        if min(rr[0], r0) + dy < 0 or max(rr[-1], r1) + dy >= h:
            continue
        for dx in range(-SHIFT_X, SHIFT_X + 1, 2):
            if a + dx < 0 or b + dx > w or bad_src[r0 + dy:r1 + 1 + dy, x0 + dx:x1 + dx].any():
                continue
            cost = float(np.abs(src[rr + dy, a + dx:b + dx] - ref)[ok].mean())
            if best is None or cost < best[0]:
                best = (cost, dx, dy)
    return best


def line(frame: int, cur: np.ndarray, sources: dict[int, tuple[np.ndarray, np.ndarray]], box: Dropout, mask: np.ndarray,
         *, max_cost: float) -> tuple[list[Fix], str]:
    """Fixes along the whole damaged line, or ([], why not)."""
    h, w = cur.shape
    ys = np.nonzero(mask[box.y:box.y + box.h, box.x:box.x + box.w].any(1))[0]
    if not ys.size:
        return [], "nothing marked"
    r0, r1 = max(0, box.y + int(ys[0]) - 1), min(h - 1, box.y + int(ys[-1]) + 1)
    rows = [r for r in range(r0 - LINES, r1 + LINES + 1) if 0 <= r < h and not r0 <= r <= r1]
    use = ~mask
    first, last = box.x // PIECE, (min(box.x + box.w, w) - 1) // PIECE

    def piece(i: int):
        x0, x1 = i * PIECE, min(w - w % 2, (i + 1) * PIECE)
        if x1 - x0 < 4:
            return None
        got = [(*g, s) for s, (img, bad) in sources.items() if (g := _place(cur, img, bad, rows, r0, r1, x0, x1, use))]
        if not got:
            return None
        cost, dx, dy, s = min(got)
        off = np.abs(cur[r0:r1 + 1, x0:x1] - sources[s][0][r0 + dy:r1 + 1 + dy, x0 + dx:x1 + dx])
        return cost, float(off.mean(1).max()), Fix(frame, s, dx, dy, x0, r0, x1 - x0, r1 - r0 + 1, cost)

    out = []
    for i in range(first, last + 1):
        got = piece(i)
        if got is None:
            return [], "no undamaged place to take it from"
        cost, off, fix = got
        if cost > max_cost and cost > min(AT_MOST, FAR_BELOW * off):
            return [], f"the lines around it are not found again well enough ({cost:.1f} codes)"
        if off > cost:
            out.append(fix)
    for step, start in ((-1, first - 1), (1, last + 1)):
        i, quiet = start, 0
        while 0 <= i * PIECE < w and quiet <= GAP:
            got = piece(i)
            if got is not None and got[1] > STANDS_OUT * got[0] + STANDS_OUT_CODES and got[0] <= max(max_cost, AT_MOST / 2):
                out.append(got[2])
                quiet = 0
            else:
                quiet += 1
            i += step
    return sorted(out, key=lambda f: f.x), "ok" if out else "nothing differs"


def neighbors_are_off(two_before: np.ndarray, prev: np.ndarray, cur: np.ndarray, nxt: np.ndarray, two_after: np.ndarray,
                      box: Dropout, mask: np.ndarray) -> bool:
    """The frames on both sides of this one are damaged at the same place and this one is not: a clean frame between two
    damaged ones looks like the odd one out (S01E18, 6447: the owner saw the wrong frame marked)."""
    s = np.s_[box.y:box.y + box.h, box.x:box.x + box.w]
    m = mask[s]
    if not m.any():
        return False
    c, far = cur[s][m], (two_before[s][m], two_after[s][m])
    if max(float(np.abs(c - f).mean()) for f in far) > SAME:
        return False
    return min(float(np.abs(x[s][m] - f).mean()) for x in (prev, nxt) for f in far) > 2 * SAME


# ------------------------------------------------------------------ two frames in a row
def pair(before: np.ndarray, one: np.ndarray, two: np.ndarray, after: np.ndarray, *, threshold: float = 28.0,
         static: float = 10.0, min_run: int = 5) -> np.ndarray:
    """Pixels of ``one`` that are off in the same way in ``two``, while the frames before and after the two agree."""
    import cv2

    dark = cv2.subtract(cv2.min(before, after), cv2.max(one, two)) > threshold
    light = cv2.subtract(cv2.min(one, two), cv2.max(before, after)) > threshold
    m = (dark | light) & (cv2.absdiff(before, after) < static)
    if not m.any():
        return m
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (min_run, 1))
    return cv2.morphologyEx(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, k), cv2.MORPH_OPEN, k).astype(bool)

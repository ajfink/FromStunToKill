"""Lettering laid over the picture (credits, titles), cleaned from its whole card (ADR 0052).

A card stands still for seconds while the picture behind it moves. So the middle value of a letter's pixel over the whole card is
that letter without the dots, notches and shimmer that differ from frame to frame. The background is always the frame's own.

``Finder``   reads every third luma as the scan goes by and notes where rows of letters stand still.
``measure``  looks at every frame around such a place and gives the card's exact frames, its letters and how far to use them, or
             why it is left alone: lettering that belongs to the scene (a sign, a screen) never counts.

Lumas are 8-bit code units, as everywhere in ``fstk.quality``. All of it is picture of the same LaserDisc.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

STEP = 3                         # every third frame is enough to see that something stands still
NEAR = 14                        # codes: still the same
SEEN = 8                         # looks (24 frames) it has to stand still for
BRIGHT, ABOVE = 66, 14           # letters are bright, and brighter than the picture around them
HEIGHT, WIDTH, AREA = (7, 46), (2, 70), 12
MARGIN = 0.03                    # share of the width at each side where lettering never stands
IN_A_ROW, LETTERS = 4, 7         # letters of one height on one line; letters of a card
GAP = 2.2                        # letters of a word or line are no further apart than this times their height
BEFORE, AFTER = 78, 42           # frames read around a place: it is seen late, and fades take their time
MATCH, HOLD, TORN = 0.8, 0.5, 0.25   # share of the letters' pixels that are the card's: plainly it; a damaged frame; one inside it
FADED = 3.0                      # codes the letters as a whole are off by: the card is coming or going
LEAST, LONGEST = 24, 480         # frames: a shorter card is not worth it, a longer one would not fit in memory
FADE, FLAT = 40, 0.55            # frames; share of the relief that may be left
CHANGE = 16                      # codes a letter differs by from the picture without it
CRISP = 0.60                     # see ``sharpness``: credits 0.74 to 0.84, a title in relief 0.64, what is filmed 0.31 to 0.55
PIECE_CRISP = 0.42
QUIET = 9                        # codes: the picture around the letters goes on
STILL = 14.0                     # codes: half of the card's frames are this close, however many the damage takes
STEADY = (4.0, 9.0)              # spread of a pixel beside a letter: used fully below, not at all above
ECHO_REACH, ECHO_DARK, ECHO_MOST = 45, (32, 48), 12.0


def _no_dots(y: np.ndarray) -> np.ndarray:
    """Dark dots on single lines filled from the lines above and below."""
    import cv2

    return cv2.max(y, cv2.erode(y, np.array([[1], [0], [1]], np.uint8), borderType=cv2.BORDER_REPLICATE))


@dataclass
class Place:
    """Where the finder saw rows of letters, and in which frames."""
    first: int
    last: int
    letters: int
    mask: np.ndarray             # packed bits
    area: int = 0


@dataclass
class Card:
    first: int
    last: int
    letters: np.ndarray          # bool
    planes: tuple[np.ndarray, np.ndarray, np.ndarray]     # the card's picture
    share: np.ndarray            # 0..1: how much of it a pixel takes
    echo: tuple[np.ndarray, np.ndarray, np.ndarray]       # what is taken off beside the letters
    crisp: float = 0.0


def rows_of_letters(bright: np.ndarray) -> tuple[np.ndarray, int] | None:
    """(the pieces that stand in rows like letters, how many), or None."""
    import cv2

    n, labels, stats, _ = cv2.connectedComponentsWithStats(bright, connectivity=8)
    x, w, h, bottom = stats[:, 0], stats[:, 2], stats[:, 3], stats[:, 1] + stats[:, 3]
    ok = np.flatnonzero((h >= HEIGHT[0]) & (h <= HEIGHT[1]) & (w >= WIDTH[0]) & (w <= WIDTH[1]) & (stats[:, 4] >= AREA)
                        & (x >= MARGIN * bright.shape[1]) & (x + w <= (1 - MARGIN) * bright.shape[1]) & (np.arange(n) > 0))
    keep: set[int] = set()
    if ok.size < IN_A_ROW:
        return None
    for b in np.unique(bottom[ok]):
        row = ok[np.abs(bottom[ok] - b) <= 1]
        if row.size < IN_A_ROW:
            continue
        for tall in np.unique(h[row]):
            q = row[np.abs(h[row] - tall) <= 1]
            if q.size < IN_A_ROW:
                continue
            q = q[np.argsort(x[q])]
            ends = np.flatnonzero(x[q][1:] - (x[q] + w[q])[:-1] > GAP * tall) + 1
            for run in np.split(q, ends):
                if run.size >= IN_A_ROW and np.ptp(w[run]) >= max(2, 0.2 * tall):     # lights in a row are all alike
                    keep.update(int(i) for i in run)
    if not keep:
        return None
    wanted = np.zeros(n, bool)
    wanted[list(keep)] = True
    return wanted[labels], len(keep)


class Finder:
    """Takes the lumas in order; ``places`` holds what was found."""

    def __init__(self):
        self.places: list[Place] = []
        self._same = self._count = None

    def take(self, n: int, luma: np.ndarray) -> None:
        import cv2

        if n % STEP:
            return
        y = _no_dots(luma.astype(np.uint8))
        if self._same is None or self._same.shape != y.shape:
            self._same, self._count = y.copy(), np.zeros_like(y)
            return
        near = cv2.compare(cv2.absdiff(y, self._same), NEAR, cv2.CMP_LT)
        # one bad look costs three good ones: damage passes, movement does not
        self._count = cv2.min(cv2.subtract(cv2.add(self._count, cv2.bitwise_and(near, 1)),
                                           cv2.bitwise_and(cv2.bitwise_not(near), 3)), 14)
        cv2.copyTo(y, cv2.compare(self._count, 0, cv2.CMP_EQ), self._same)
        s = self._same
        m = cv2.bitwise_and(cv2.compare(self._count, SEEN, cv2.CMP_GE), cv2.compare(s, BRIGHT, cv2.CMP_GT))
        if cv2.countNonZero(m) < IN_A_ROW * AREA:
            return
        m = cv2.bitwise_and(m, cv2.compare(cv2.subtract(s, cv2.blur(s, (41, 21))), ABOVE, cv2.CMP_GT))
        got = rows_of_letters(m)
        if got is not None:
            self._note(n, *got)

    def _note(self, n: int, m: np.ndarray, letters: int) -> None:
        area = int(m.sum())
        if self.places and n - self.places[-1].last <= 4 * STEP:
            p = self.places[-1]
            both = int((unpacked(p.mask, m.shape) & m).sum())
            if both > 0.75 * min(area, p.area):              # the next card may have some of its letters at the same place
                p.last = max(p.last, n)                      # a resumed scan reads some frames again
                if letters > p.letters or (letters == p.letters and area > p.area):
                    p.mask, p.letters, p.area = np.packbits(m), letters, area
                return
        self.places.append(Place(n, n, letters, np.packbits(m), area))


def unpacked(bits: np.ndarray, shape) -> np.ndarray:
    return np.unpackbits(bits, count=int(shape[0] * shape[1])).reshape(shape).astype(bool)


def kept(p) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A frame's planes as whole numbers (quarter codes): many of them are held at a time."""
    return tuple(np.rint(np.asarray(a) * 4).astype(np.uint16) for a in (p.y, p.u, p.v))


def _some(rows, most: int) -> list[int]:
    rows = list(rows)
    return [rows[i] for i in np.unique(np.linspace(0, len(rows) - 1, min(len(rows), most)).round().astype(int))]


def _middle_of(planes: list, rows, plane: int = 0, most: int = 41) -> np.ndarray:
    """The middle value of up to ``most`` of the frames ``rows``, spread evenly."""
    return (np.median(np.stack([planes[i][plane] for i in _some(rows, most)]), axis=0) / 4).astype(np.float32)


def _spread_of(planes: list, rows, middle: np.ndarray) -> np.ndarray:
    """How far a pixel usually is from ``middle``. Dots do not count, and a slow change over the card does."""
    rows = list(rows)
    near = np.stack([np.abs(planes[i][0].astype(np.float32) / 4 - middle) for i in _some(rows, 25)])
    third = max(len(rows) // 3, 1)
    early, late = _middle_of(planes, rows[:third], most=9), _middle_of(planes, rows[-third:], most=9)
    return np.maximum(np.median(near, axis=0), np.abs(early - late)).astype(np.float32)


def _edges(y: np.ndarray, letters: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The left and right edges of the letters, and how much of the way from dark to bright each goes within two pixels."""
    import cv2

    t = letters.astype(np.uint8)
    top = cv2.dilate(np.where(letters, y, 0).astype(np.float32), np.ones((1, 9), np.uint8))
    low = cv2.erode(y, np.ones((1, 9), np.uint8))
    edge = letters & (cv2.erode(t, np.ones((1, 3), np.uint8)) == 0)
    step = np.zeros_like(y)
    step[:, 1:-1] = np.abs(y[:, 2:] - y[:, :-2])
    step = cv2.dilate(step, np.ones((1, 3), np.uint8))
    return edge, step[edge] / np.maximum((top - low)[edge], 1)


def sharpness(y: np.ndarray, letters: np.ndarray) -> float:
    _edge, steep = _edges(y, letters)
    return float(np.median(steep)) if steep.size else 0.0


def _letters_of(y: np.ndarray, spread: np.ndarray, seed: np.ndarray, without: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """(what is certainly a letter of the card, what is as bright as one). Letters are bright pieces that stand still, in or beside the rows that were seen, and that come or go with
    them. ``without``: how much every pixel differs from the picture before or after the card."""
    import cv2

    # as bright as the letters that were seen: a hand that holds still beside them is not
    bright = (y > max(BRIGHT - 6, float(np.percentile(y[seed], 10)) - 25)) & (cv2.subtract(y, cv2.blur(y, (41, 21))) > ABOVE - 6)
    m = (bright & (spread < 7) | seed).astype(np.uint8)
    if without:                                            # a hand behind a letter touches it: decided pixel by pixel
        m &= (np.max(without, axis=0) > CHANGE).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    ys, xs = np.nonzero(seed)
    region = np.zeros_like(m)
    region[max(0, ys.min() - 40):ys.max() + 40, max(0, xs.min() - 60):xs.max() + 60] = 1
    inside = np.bincount(labels[region > 0], minlength=n) >= 0.9 * np.maximum(stats[:, 4], 1)
    ok = inside & (stats[:, 4] >= 4) & (stats[:, 3] <= HEIGHT[1] + 6)
    if not without:
        ok &= np.bincount(labels[seed], minlength=n) > 0
    # and with edges like theirs, piece by piece
    edge, steep = _edges(y, m > 0)
    piece = labels[edge]
    total, sharp = np.bincount(piece, minlength=n), np.bincount(piece[steep > PIECE_CRISP], minlength=n)
    ok &= sharp >= 0.5 * np.maximum(total, 1)
    ok[0] = False
    return ok[labels], bright


def _whole_letters(y: np.ndarray, spread: np.ndarray, sure: np.ndarray, bright: np.ndarray) -> np.ndarray:
    """The card's letters, all of them and nothing else, from the pieces that are certainly laid over the picture (``sure``).

    Missing there are strokes that are damaged in more than half of the frames, and letters where the card before and the one
    after have one too, so that nothing seems to come or go (S01E17's credits, 2026-12-29: H, M and J went on flickering among
    clean letters). Too much there are pieces of the scene that hold still while the card is up and change with the shot (a face
    and a wall in S01E15). What tells them apart is that letters stand in lines, and lines near each other."""
    import cv2

    m = cv2.morphologyEx((bright & (spread < STILL) | sure).astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    x, top, w, h, area = (stats[:, k].astype(int) for k in range(5))
    low = top + h
    edge, steep = _edges(y, m > 0)
    piece = labels[edge]
    crisp = np.bincount(piece[steep > PIECE_CRISP], minlength=n) >= 0.5 * np.maximum(np.bincount(piece, minlength=n), 1)
    known = np.bincount(labels[sure], minlength=n) >= 0.25 * np.maximum(area, 1)
    crisp |= known
    size = (h <= HEIGHT[1] + 6) & (w <= np.maximum(WIDTH[1], 9 * h)) & ((w >= 3) | (h < HEIGHT[0])) & (np.arange(n) > 0)       # letters that touch are one piece
    letter = (h >= HEIGHT[0]) & size & (area >= AREA) & crisp
    lines: list[list[int]] = []
    free = set(np.flatnonzero(letter).tolist())
    for base in sorted({int(low[i]) for i in free}, key=lambda b: -sum(abs(low[i] - b) <= 1 for i in free)):
        row = sorted((i for i in free if abs(low[i] - base) <= 1), key=lambda i: x[i])
        run: list[int] = []
        for i in [*row, None]:
            if i is not None and (not run or x[i] - (x[run[-1]] + w[run[-1]]) <= GAP * max(h[i], h[run[-1]])):
                run.append(i)
                continue
            if len(run) >= 3 and np.ptp(w[run]) >= 2:
                lines.append(run)
                free -= set(run)
            run = [i] if i is not None else []
    if not lines:
        return sure
    tall = {k: float(np.percentile(h[r], 80)) for k, r in enumerate(lines)}
    # lines close to each other are of one card; one far from the rest has to be certain by itself
    groups: list[set[int]] = []
    for k in sorted(tall, key=lambda k: low[lines[k]].min()):
        r = lines[k]
        near = [g for g in groups if any(top[r].min() - low[lines[o]].max() <= 3 * max(tall[k], tall[o]) and
                                         low[lines[o]].min() - low[r].max() <= 3 * max(tall[k], tall[o]) for o in g)]
        groups = [g for g in groups if g not in near] + [set().union({k}, *near)]
    light = float(np.median(y[sure]))
    kept_ = np.zeros(n, bool)
    bands, about = np.zeros_like(m), np.zeros_like(m)

    def worth(g: set[int]) -> int:
        return int(sum(np.bincount(labels[sure], minlength=n)[lines[k]].sum() for k in g))
    best = max(groups, key=worth)
    for g in groups:
        pieces = [i for k in g for i in lines[k]]
        if g is not best and (sum(bool(known[i]) for i in pieces) < LETTERS or worth(g) < 0.2 * worth(best)
                              or abs(float(np.median(y[np.isin(labels, pieces)])) - light) > 40):
            continue
        kept_[pieces] = True
        left, right = min(x[i] for i in pieces), max(x[i] + w[i] for i in pieces)
        up, down = min(top[i] for i in pieces), max(low[i] for i in pieces)
        room = int(max(tall[k] for k in g))
        about[max(0, up - 5 * room // 2):down + 5 * room // 2, max(0, left - 8 * room):right + 8 * room] = 1
        for k in g:
            r, t = lines[k], tall[k]
            a, b = int(np.percentile(top[r], 20) - 0.4 * t), int(low[r].max() + 0.45 * t)
            bands[max(0, a):b, max(0, x[r].min() - int(t)):(x[r] + w[r]).max() + int(t)] = 1
        # what is no line of its own: a dot, a comma, a hyphen, "&", "as"
        for i in np.flatnonzero(size & ~kept_ & crisp & (area >= 4)):
            beside = any(top[i] >= np.percentile(top[lines[k]], 20) - 0.4 * tall[k] and low[i] <= low[lines[k]].max() + 0.45 * tall[k]
                         and min(max(x[j] - (x[i] + w[i]), x[i] - (x[j] + w[j])) for j in lines[k])
                         <= (GAP * tall[k] if h[i] >= HEIGHT[0] else 0.3 * tall[k])
                         and (known[i] or h[i] < HEIGHT[0] or min(abs(low[i] - low[j]) for j in lines[k]) <= 1) for k in g)
            between = known[i] and h[i] >= HEIGHT[0] and x[i] >= left and x[i] + w[i] <= right and up <= top[i] and low[i] <= down
            pair = known[i] and h[i] >= HEIGHT[0] and x[i] >= left and x[i] + w[i] <= right and up - 1.5 * h[i] <= top[i] \
                and low[i] <= down + 1.5 * h[i] and any(j != i and known[j] and abs(low[j] - low[i]) <= 1 and abs(h[j] - h[i]) <= 1
                                                       and abs(x[j] - x[i]) <= 3 * h[i] for j in np.flatnonzero(letter))
            if beside or between or pair:
                kept_[i] = True
                if between or pair:
                    bands[top[i]:low[i], x[i]:x[i] + w[i]] = 1
    return kept_[labels] & (bands > 0) | sure & (about > 0)      # what is certain goes only when it is away from the lines


def measure(place: Place, first: int, planes: list) -> tuple[Card | None, str]:
    """``planes``: the frames from ``first`` on (``kept``), from ``BEFORE`` frames before the place to ``AFTER`` after it."""
    import cv2

    total, shape = len(planes), planes[0][0].shape
    seed = unpacked(place.mask, shape)
    if place.letters < LETTERS:
        return None, "too few letters"
    a, b = max(0, place.first - 3 * STEP - first), min(total, place.last + 1 - first)
    if b - a > LONGEST:
        return None, "stands still too long to be worked on"
    middle = _middle_of(planes, range(a, b))

    def luma(i: int) -> np.ndarray:
        return planes[i][0].astype(np.float32) / 4

    def run_of(where: np.ndarray, picture: np.ndarray) -> tuple[int, int, list[float]]:
        off = [_no_dots(p[0])[where] / 4 - picture[where] for p in planes]
        match = [float((np.abs(d) < NEAR).mean()) for d in off]
        good = [m >= HOLD and abs(float(np.median(d))) <= FADED for m, d in zip(match, off, strict=True)]
        plain = [g and m >= MATCH for g, m in zip(good, match, strict=True)]
        ends = []
        for step in (-1, 1):
            i = max(range(a, b), key=lambda k: match[k])
            while 0 <= i + step < total:
                k = i + step
                ahead = range(k + step, k + 4 * step, step)
                if not good[k] and not (match[k] >= TORN and any(0 <= j < total and plain[j] for j in ahead)):
                    break
                i = k
            ends.append(i)
        return ends[0], ends[1], match

    lo, hi, match = run_of(seed, middle)
    if hi - lo + 1 < LEAST:
        return None, f"stands still for {hi - lo + 1} frames only"
    middle = _middle_of(planes, range(lo, hi + 1))
    spread = _spread_of(planes, range(lo, hi + 1), middle)
    seen = seed.astype(np.uint8)
    ring = (cv2.dilate(seen, np.ones((41, 81), np.uint8)) > 0) & (cv2.dilate(seen, np.ones((9, 25), np.uint8)) == 0)

    def moved(one: np.ndarray, other: np.ndarray) -> float:
        """How different the picture around the letters is."""
        return float(np.median(np.abs(cv2.blur(one, (7, 7)) - cv2.blur(other, (7, 7)))[ring]))

    # ---- laid over the picture: the letters come or go while the picture goes on, or stay while it changes
    about = cv2.dilate(seen, np.ones((9, 15), np.uint8)) > 0
    beside = about & (cv2.dilate(seen, np.ones((3, 5), np.uint8)) == 0)
    light = float((middle[about] - np.median(middle[beside])).mean()) if beside.any() else 0.0     # what the letters add

    def relief(y: np.ndarray) -> float:
        """How strongly light and dark alternate there."""
        return float((y - cv2.blur(y, (15, 9)))[about].std())
    stands_out = relief(middle)

    def side(rows: list[int]) -> tuple[float, float, np.ndarray, bool] | None:
        """(share of the letters' pixels that differ, how different the picture around them is, the difference, whether the letters
        are really gone: their light or their relief is, or they are from one frame to the next. A camera that comes to rest does neither)."""
        if not rows:
            return None
        other = _middle_of(planes, rows)
        gone = float((np.abs(other - middle)[seed] > CHANGE).mean())
        apart = np.abs(other - middle)                      # in brightness or in color
        for c in (1, 2):
            now, then = _middle_of(planes, range(lo, hi + 1), c, 15), _middle_of(planes, rows, c)
            apart = np.maximum(apart, 1.6 * cv2.resize(np.abs(now - then), (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST))
        at, step = (lo, -1) if rows[0] < lo else (hi, 1)
        at_once = all(match[at + step * k] < 0.3 for k in (1, 2) if 0 <= at + step * k < total)
        # a fade takes up to a second or so: is there a moment on that side without the letters' light?
        without = [luma(at + step * k) for k in range(3, FADE, 3) if 0 <= at + step * k < total]
        dark = any(float((middle[about] - y[about]).mean()) > 0.6 * light or relief(y) < FLAT * stands_out for y in without)
        return gone, moved(other, luma(at)), apart, at_once or dark

    out_before = [i for i in range(lo) if match[i] < 0.25][-5:]
    out_after = [i for i in range(hi + 1, total) if match[i] < 0.25][:5]
    sides = [s for s in (side(out_before), side(out_after)) if s is not None]
    proof = [diff for gone, rest, diff, really in sides if gone > 0.7 and rest < QUIET and really]
    if not proof:
        inside = moved(luma(lo + 2), luma(hi - 2))
        if inside <= 2 * QUIET:
            told = ", ".join(f"{g:.0%} of it changes and the picture by {r:.0f}" for g, r, *_ in sides)
            return None, f"part of the scene: it does not come or go by itself ({told or 'no frames without it'}; within it {inside:.0f})"
    letters, bright = _letters_of(middle, spread, seed, proof)
    if letters.sum() < 0.5 * seed.sum():
        return None, "too little of it comes and goes with it"
    crisp = sharpness(middle, letters)
    if crisp < CRISP:
        return None, f"filmed, not laid over the picture (edges {crisp:.2f})"
    letters = _whole_letters(middle, spread, letters, bright)
    lo, hi, _match = run_of(letters, middle)
    if hi - lo + 1 < LEAST:
        return None, f"stands still for {hi - lo + 1} frames only"
    card = _picture_of(first, lo, hi, planes, letters)
    card.crisp = crisp
    return card, "ok"


def _picture_of(first: int, lo: int, hi: int, planes: list, letters: np.ndarray) -> Card:
    import cv2

    rows = range(lo, hi + 1)
    y, *color = (_middle_of(planes, rows, k) for k in range(3))
    spread = _spread_of(planes, rows, y)
    t = letters.astype(np.uint8)
    core = cv2.dilate(t, np.ones((3, 3), np.uint8)).astype(np.float32)
    ring = np.maximum(core, cv2.GaussianBlur(cv2.dilate(t, np.ones((5, 9), np.uint8)).astype(np.float32), (5, 5), 0))
    # beside the letters only where the picture behind them stands still as well: a moving one is the frame's own
    steady = np.clip((STEADY[1] - cv2.blur(spread, (3, 3))) / (STEADY[1] - STEADY[0]), 0, 1)
    # the rim of a letter is the letter, too: lighter than what is around it and still, however often it is damaged
    away = (cv2.dilate(t, np.ones((5, 9), np.uint8)) == 0).astype(np.float32)
    behind = cv2.blur(np.minimum(spread, 30) * away, (31, 21)) / np.maximum(cv2.blur(away, (31, 21)), 0.02)      # how much the picture there moves
    rim = (core > 0) & ((spread < STILL) | (behind < STEADY[0])) & (y - cv2.erode(y, np.ones((5, 9), np.uint8)) > ABOVE)
    share = np.maximum(np.maximum(t, rim).astype(np.float32), ring * steady)
    share = cv2.morphologyEx(share, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))      # pinholes where the damage was worst
    near = cv2.GaussianBlur(cv2.dilate(t, np.ones((1, ECHO_REACH), np.uint8)).astype(np.float32), (9, 1), 0) * (1 - t)
    dark = np.clip((ECHO_DARK[1] - y) / (ECHO_DARK[1] - ECHO_DARK[0]), 0, 1) * near * steady
    floor = cv2.blur(cv2.erode(y, np.ones((1, 9), np.uint8)), (9, 1))
    echo = [np.clip(y - floor, 0, ECHO_MOST) * dark]
    for c in color:
        size = (c.shape[1], c.shape[0])
        echo.append(np.clip(c - 128, -2 * ECHO_MOST, 2 * ECHO_MOST) * cv2.resize(dark, size, interpolation=cv2.INTER_AREA))
    return Card(first + lo, first + hi, letters, (y - echo[0], color[0] - echo[1], color[1] - echo[2]), share, tuple(echo))


# ------------------------------------------------------------------ the cards' pictures, as whole numbers for the finishing script
def pictures(card: Card, bits: int, chroma: tuple[int, int]) -> list[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """Three pictures in the chain's own format: the card, the share of it (0 to the format's maximum) and what is taken off (from
    the middle value up and down). ``chroma``: (height, width) of the color planes."""
    import cv2

    top, unit = (1 << bits) - 1, (1 << bits) / 256
    small = cv2.resize(card.share, (chroma[1], chroma[0]), interpolation=cv2.INTER_AREA)

    def whole(a: np.ndarray) -> np.ndarray:
        return np.clip(np.rint(a), 0, top).astype(np.uint16)
    return [tuple(whole(p * unit) for p in card.planes), tuple(whole(s * top) for s in (card.share, small, small)),
            tuple(whole(e * unit + (1 << (bits - 1))) for e in card.echo)]


def laid_on(planes, three: list, bits: int) -> tuple[np.ndarray, ...]:
    """A frame of the card with its letters cleaned, in whole codes: the arithmetic of ``media.finish``."""
    top, zero = (1 << bits) - 1, 1 << (bits - 1)
    out = []
    for p, c, s, e in zip(planes, *three, strict=True):
        p, c, s, e = (a.astype(np.float64) for a in (p, c, s, e))
        out.append(np.clip(np.rint((s * c + (top - s) * (p - (e - zero))) / top), 0, top))
    return tuple(out)


class Collector:
    """Takes frames in order and gives every place its card as soon as the frames around it are there."""

    def __init__(self, places: list[Place], frames: int, shape: tuple[int, int]):
        self.cards: list[Card] = []
        self.refused: list[dict] = []
        self._frames, self._shape = frames, shape
        self._left = sorted((p for p in places if p.letters >= LETTERS), key=lambda p: (p.last, -p.letters))
        self._held: dict[int, tuple] = {}

    @staticmethod
    def span(p: Place, frames: int) -> tuple[int, int]:
        return max(0, p.first - BEFORE), min(frames - 1, p.last + AFTER)

    def wanted(self) -> set[int]:
        return {n for p in self._left for n in range(self.span(p, self._frames)[0], self.span(p, self._frames)[1] + 1)
                if p.last - p.first <= LONGEST}

    def take(self, n: int, planes) -> None:
        self._held[n] = kept(planes)
        for p in [p for p in self._left if self.span(p, self._frames)[1] <= n]:
            self._left.remove(p)
            self._one(p)
        first = min((self.span(p, self._frames)[0] for p in self._left), default=n + 1)
        for old in [k for k in self._held if k < first]:
            del self._held[old]

    def _one(self, p: Place) -> None:
        a, b = self.span(p, self._frames)
        if any(k not in self._held for k in range(a, b + 1)):
            self.refused.append({"first": p.first, "last": p.last, "reason": "stands still too long to be worked on"})
            return
        mask = unpacked(p.mask, self._shape)
        for c in self.cards:                     # a part of a card that was already done, all of it and to its end
            if c.first <= p.first and p.last <= c.last and (c.letters & mask).sum() > 0.95 * mask.sum():
                return
        card, why = measure(p, a, [self._held[k] for k in range(a, b + 1)])
        if card is None:
            self.refused.append({"first": p.first, "last": p.last, "reason": why})
            return
        same = [c for c in self.cards if c.first <= card.last and card.first <= c.last]
        if any(c.letters.sum() >= card.letters.sum() for c in same):
            return
        self.cards = sorted([c for c in self.cards if c not in same] + [card], key=lambda c: c.first)

"""Which shots are film and which are video, measured field by field (report only, CP333).

Film on NTSC repeats one field in five (3:2 pulldown): of five comparisons of a field with the one two fields later, one
drops to almost nothing. Video never repeats a field. Of video, 30 pictures a second comb every other time two neighboring
fields are compared, 60 fields a second comb evenly. That is judged where the picture moves, in 120 blocks, and there is
one verdict per shot, from all of its fields: a two-second shot has about 120, so single bad ones do not count.

Measured 2026-12-28 on the Archive's stacks against the stretches DS9: Redefined marked by hand: 25 of the 28 shots it
converts with RIFE were called video, 3 were too still; 2 of 672 samples of film were called video
(``claude/FINDING-VIDEO-VS-FILM-DETECTION.md``).

``field_numbers`` runs inside the TFM pass of ``cadence-evidence`` (``tools.vapoursynth.tfm_log_script`` copies its source
into the script), so the episode is read once. The rest works on what it wrote. Pure numpy.
"""
from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import numpy as np

ROWS, COLUMNS = 12, 10            # blocks of one field
WIDTH = 190                       # a field's line is measured at this width: grain cancels, movement does not
RECORD = 2 * 3 * ROWS * COLUMNS   # numbers written per frame: two fields; change, combing, brightness; each block

FILM, P30, I60, MIXED, UNCLEAR, STILL = "film", "30p", "60i", "video over film", "unclear", "still"
VIDEO = (P30, I60)
FILM_AT, VIDEO_BELOW, P30_AT = 0.5, 0.3, 0.3     # the film rhythm from which a shot is film, below which it is not; 30p's
MIN_FIELDS = 8                    # a shorter piece between two cuts is no shot
MIN_EVIDENCE = 10.0               # fields' worth of clear movement a verdict needs
MIN_VIDEO_FIELDS = 24             # 0.4 s: a shorter stretch of video is not listed
CLEAR = 25.0                      # movement (codes over noise, summed over blocks) that counts as one clear field
SAME_WAY = 0.75                   # a field's change is a fade or appearing letters when this much of it goes one way
GRAIN_AT, MIN_STILL = 5.0, 10       # how surely the still picture must repeat to be film, and the blocks that takes
EFFECT_AT = 0.25                  # an effect laid over film moves in more of the shot's fields than letters coming and going
FADE_AT = 0.5                     # a stretch that is this much fade or flash is a transition, not a shot
EDGE_ROWS = 1                     # rows of blocks left out at the top (head switching, a top band)
PASSING, AT_CUT = 9.0, 3.0        # what a change of rhythm costs inside a shot and at a cut (log likelihood)


def field_numbers(frame, following, bottom_first):
    """The numbers of one frame's two fields, from two reduced frames (8-bit codes, lines x WIDTH): (2, 3, ROWS, COLUMNS).
    0: change to the field two later, 1: combing against the next field, 2: brightness."""
    import numpy as np

    def halves(x):
        return (x[1::2], x[0::2]) if bottom_first else (x[0::2], x[1::2])

    def blocks(x):
        h, w = x.shape[0] // 12 * 12, x.shape[1] // 10 * 10
        return x[:h, :w].reshape(12, h // 12, 10, w // 10).mean((1, 3))

    def coarse(x):                                       # pairs of lines and samples averaged: less grain
        h, w = x.shape[0] // 2 * 2, x.shape[1] // 2 * 2
        x = x[:h, :w]
        return ((x[0::2, 0::2] + x[1::2, 0::2] + x[0::2, 1::2] + x[1::2, 1::2]) / 4).repeat(2, 0).repeat(2, 1)

    now, then = halves(frame), halves(following)
    out = np.zeros((2, 3, 12, 10), np.float32)
    for k in (0, 1):
        a, b = now[k], (now[1], then[0])[k]
        # the lines of the other field lie half a line lower or higher: compare with the pair around this one
        lower = (k == 0) == bool(bottom_first)
        other = np.concatenate([b[1:], b[-1:]]) if lower else np.concatenate([b[:1], b[:-1]])
        out[k, 0] = blocks(np.abs(coarse(then[k]) - coarse(a)))
        out[k, 1] = blocks(np.abs(a - (b + other) / 2))
        out[k, 2] = blocks(a)
    return out


def load(raw: Path, frames: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Change, combing and brightness, each (fields, blocks), from what the pass wrote; ValueError when a frame is missing."""
    data = np.fromfile(raw, "<f2")
    if data.size != frames * RECORD or np.isnan(data).any():
        raise ValueError(f"the field measurement is incomplete ({data.size // RECORD} of {frames} frames)")
    data = data.reshape(frames * 2, 3, ROWS * COLUMNS).astype(np.float32)
    data[-2:, 0] = 0                                     # there is no field two later
    return data[:, 0], data[:, 1], data[:, 2]


def _ranked(x: np.ndarray, size: int, rank: int) -> np.ndarray:
    """The ``rank``-th smallest of ``size`` values around each, along the first axis."""
    pad = size // 2
    y = np.concatenate([np.repeat(x[:1], pad, 0), x, np.repeat(x[-1:], pad, 0)])
    out = np.empty_like(x)
    for i in range(0, len(x), 4096):                     # in parts: the windows of a whole episode do not fit in memory
        part = np.lib.stride_tricks.sliding_window_view(y[i:i + 4096 + 2 * pad], size, axis=0)
        out[i:i + 4096] = np.partition(part, rank, axis=-1)[..., rank]
    return out


def cuts(change: np.ndarray) -> np.ndarray:
    """True where the whole picture changes at once."""
    m = change.mean(1)
    return m > 4 * _ranked(m, 9, 4) + 6


def evidence(change: np.ndarray, combing: np.ndarray, light: np.ndarray) -> dict[str, np.ndarray]:
    """Per field: ``weight`` 0..1 (how much clear movement there is), ``repeat`` (how much of it vanished in this comparison),
    ``alternate`` (how much more combed than its neighbors), ``one_way`` (a fade or letters appearing: no weight)."""
    skip = EDGE_ROWS * COLUMNS
    d, c, m = change[:, skip:], combing[:, skip:], light[:, skip:]
    noise = float(np.clip(np.percentile(np.median(d, 0), 15), .3, 2.5))
    level = _ranked(d, 11, 6) - noise
    w = np.where(level > max(1.4, 1.5 * noise), np.minimum(level, 10), 0.)
    total = w.sum(1)
    safe = np.maximum(total, 1e-6)
    repeat = (w * (d - noise < .35 * level)).sum(1) / safe
    near = (np.concatenate([c[:1], c[:-1]]) + np.concatenate([c[1:], c[-1:]])) / 2
    alternate = (w * np.clip((c - near) / np.maximum(level, .5), -1.5, 1.5)).sum(1) / safe
    # a fade changes every moving block the same way, by as much as the block's own change; movement does not
    step = np.zeros_like(m)
    step[:-10] = (m[10:] - m[:-10]) / 5                  # over five comparisons, so that repeated fields do not count
    step[-10:] = step[-11:-10] if len(m) > 10 else 0
    one_way = np.abs((w * np.sign(step) * np.minimum(np.abs(step) / np.maximum(_ranked(d, 11, 5), .3), 1)).sum(1)) / safe
    weight = np.clip(total / CLEAR, 0, 1)
    return {"weight": np.where(one_way >= SAME_WAY, 0, weight), "repeat": repeat, "alternate": alternate, "one_way": one_way,
            "moving": (w > 0).mean(1), "still": w <= 0, "change": d}


def grain(ev: dict[str, np.ndarray], cut: np.ndarray, a: int, b: int) -> float:
    """How surely the still parts of the picture repeat like film (a t value; 0 when there are too few). A repeated field
    repeats the film's grain too, so a field over film differs less from it than any other, however still the picture. This is
    what tells credits laid over film, whose letters come and go as video, from an effects shot."""
    still = ev["still"][a:b].mean(0) > .9
    if b - a < 20 or still.sum() < MIN_STILL:
        return 0.0
    x = ev["change"][a:b][:, still].mean(1)
    x = x / np.maximum(_ranked(x[:, None], 11, 5)[:, 0], .05)
    ok, k = ~cut[a:b] & (x < 2), np.arange(a, b) % 5
    best = 0.0
    for p in range(5):
        at, off = x[ok & (k == p)], x[ok & (k != p)]
        if len(at) >= 4:
            best = max(best, float((off.mean() - at.mean()) / np.sqrt(off.var() / len(off) + at.var() / len(at) + 1e-9)))
    return best


def strengths(ev: dict[str, np.ndarray], a: int, b: int) -> tuple[float, float, float]:
    """(film rhythm, 30p rhythm, evidence) of the fields a..b: how much more often the picture repeats at the best of the five
    positions than at the others, and how plainly combing alternates; 0..1 each."""
    k, w = np.arange(a, b), ev["weight"][a:b]
    if w.sum() < 1e-6:
        return 0.0, 0.0, 0.0

    def mean(x, where):
        return float((x[where] * w[where]).sum() / max(w[where].sum(), 1e-6))

    rep, alt = ev["repeat"][a:b], ev["alternate"][a:b]
    film = max(mean(rep, k % 5 == p) - mean(rep, k % 5 != p) for p in range(5))
    p30 = max(mean(alt, (k + q) % 2 == 1) - mean(alt, (k + q) % 2 == 0) for q in (0, 1)) / 2
    return film, p30, float(w.sum())


def verdict(film: float, p30: float, seen: float, still_picture: float = 0.0, fields: int = 1) -> str:
    over_film = still_picture >= GRAIN_AT
    if seen < MIN_EVIDENCE:
        return FILM if over_film else STILL
    if film >= FILM_AT:
        return FILM
    kind = P30 if p30 > P30_AT else I60 if film < VIDEO_BELOW else UNCLEAR
    if over_film:
        return MIXED if kind in VIDEO and seen >= EFFECT_AT * fields else FILM
    return kind


def rhythm(ev: dict[str, np.ndarray], cut: np.ndarray) -> np.ndarray:
    """The likeliest rhythm of every field (0..4 film with the repeat at that position, 5 and 6 30p, 7 60i, 8 cannot tell):
    finds where the rhythm changes inside a shot, at a dissolve for instance."""
    n = len(cut)
    k, w = np.arange(n), ev["weight"]
    rep, alt = np.clip(ev["repeat"], .03, .97), ev["alternate"]
    yes, no = np.log(rep), np.log(1 - rep)

    def near(x, m, s):
        return -.5 * ((x - m) / s) ** 2

    like = np.empty((n, 9))
    for p in range(5):
        like[:, p] = np.where(k % 5 == p, yes, no) + near(alt, 0, .6)
    for q in (0, 1):
        like[:, 5 + q] = no + near(alt, np.where((k + q) % 2 == 0, -.55, .55), .35)
    like[:, 7] = no + near(alt, 0, .35)
    like[:, 8] = -1.35
    like *= w[:, None]
    close = np.convolve(cut, np.ones(7), "same") > 0
    best, back = like[0].copy(), np.zeros((n, 9), np.int8)
    for i in range(1, n):
        j = int(best.argmax())
        other = best[j] - (AT_CUT if close[i] else PASSING)
        back[i] = np.where(best >= other, np.arange(9), j)
        best = np.maximum(best, other) + like[i]
    out = np.zeros(n, np.int8)
    out[-1] = best.argmax()
    for i in range(n - 1, 0, -1):
        out[i - 1] = back[i, out[i]]
    return out


def _judge(ev: dict[str, np.ndarray], cut: np.ndarray, a: int, b: int, start: int) -> dict:
    film, p30, seen = strengths(ev, a, b)
    repeats = grain(ev, cut, a, b)
    return {"first": start + a, "end": start + b, "kind": verdict(film, p30, seen, repeats, b - a), "film": round(film, 2),
            "p30": round(p30, 2), "evidence": round(seen, 1), "grain": round(repeats, 1),
            "moving": round(float(ev["moving"][a:b].mean()), 2), "fade": round(float((ev["one_way"][a:b] >= SAME_WAY).mean()), 2)}


def shots(change: np.ndarray, combing: np.ndarray, light: np.ndarray) -> list[dict]:
    """Every shot with its verdict; ``first`` and ``end`` in fields. ``part``: a stretch of video inside a shot that is film
    otherwise, or that no hard cut ends."""
    n = len(change)
    cut = cuts(change)
    edges = [0]
    for i in np.flatnonzero(cut):
        if i - edges[-1] >= MIN_FIELDS:
            edges.append(int(i) + 2)                     # a cut shows in the comparisons of the two fields before it
        elif len(edges) > 1:
            edges[-1] = int(i) + 1
    edges = [e for e in edges if e < n] + [n]
    out = []
    for a, b in pairwise(edges):
        if b - a < MIN_FIELDS:
            continue
        ev, inside = evidence(change[a:b], combing[a:b], light[a:b]), cut[a:b]
        shot = _judge(ev, inside, 0, b - a, a)
        out.append(shot)
        if shot["kind"] in (FILM, UNCLEAR) and shot["film"] < .9:
            for x, y in _video_runs(rhythm(ev, inside), ev["weight"]):
                part = _judge(ev, inside, x, y, a)
                if part["kind"] in VIDEO:
                    out.append(part | {"part": True})
    return out


def _video_runs(states: np.ndarray, seen: np.ndarray) -> list[tuple[int, int]]:
    """Runs of video, without the still picture or black before and after them."""
    video = np.isin(states, (5, 6, 7)).astype(np.int8)
    step = np.diff(np.concatenate([[0], video, [0]]))
    out = []
    for a, b in zip(np.flatnonzero(step == 1), np.flatnonzero(step == -1), strict=True):
        clear = np.flatnonzero(seen[a:b] > .2)
        if len(clear) and clear[-1] + 1 - clear[0] >= MIN_VIDEO_FIELDS:
            out.append((int(a + clear[0]), int(a + clear[-1] + 1)))
    return out


def video_shots(found: list[dict]) -> list[dict]:
    """The stretches to list as video, neighbors of one kind joined: long enough, and no fade or flash."""
    out: list[dict] = []
    for s in found:
        if s["kind"] not in (*VIDEO, MIXED) or s["fade"] >= FADE_AT:
            continue
        if out and s["kind"] == out[-1]["kind"] and s["first"] - out[-1]["end"] <= 2:
            out[-1] = out[-1] | {"end": s["end"], "evidence": round(out[-1]["evidence"] + s["evidence"], 1)}
        else:
            out.append(dict(s))
    return [s for s in out if s["end"] - s["first"] >= MIN_VIDEO_FIELDS]


def summary(found: list[dict]) -> dict:
    """The counts, and the video stretches in frames of the measured picture (``first`` to ``last``)."""
    counts: dict[str, int] = {}
    for s in found:
        if not s.get("part"):
            counts[s["kind"]] = counts.get(s["kind"], 0) + 1
    return {"counts": counts, "video": [{k: s[k] for k in ("kind", "film", "p30", "evidence", "grain", "moving")}
                                        | {"first": s["first"] // 2, "last": (s["end"] - 1) // 2} for s in video_shots(found)]}


def compare(video: list[dict], ranges: list[tuple[int, int]]) -> tuple[list[bool], list[bool]]:
    """For each measured stretch, whether one of ``ranges`` (first, last) covers half of it; for each range, whether the
    measured stretches cover half of it."""
    def covered(a: int, b: int, others: list[tuple[int, int]]) -> bool:
        return 2 * sum(max(0, min(b, y) - max(a, x) + 1) for x, y in others) >= b - a + 1

    mine = [(v["first"], v["last"]) for v in video]
    return [covered(a, b, ranges) for a, b in mine], [covered(a, b, mine) for a, b in ranges]

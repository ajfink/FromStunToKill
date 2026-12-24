"""How long a step still takes, learned from how it went before (deep analysis 3, T2 and T4; ADR 0037).

A step's bar does not follow the clock: "Find the film frames" reads 70 % when a third of the time has gone. So each
finished run is remembered as its length, its size (captures measured, decoded or combined) and what share of its time
had passed at each twentieth of the bar. Three ways to say what is left follow from that:

* ``pace``: this run so far, taken at the bar's word (the only way without a history);
* ``usual``: the length of earlier runs of that size, less the time already spent;
* ``shape``: this run so far, with the bar read as it moved in earlier runs.

None is best for every step. Replayed on 24 December's logs, ``usual`` was off by 2 % for combining and ``shape`` by 41;
for the encode it was 15 against 3. So the runs themselves decide: each is predicted from the others, and the way that
came closest is used. No I/O and no clock here.
"""
from __future__ import annotations

import statistics
from typing import Any

GRID = 20                       # the bar in twentieths
ENOUGH = 3                      # runs before they decide which way is used
PACE, USUAL, SHAPE = "pace", "usual", "shape"

#: share of the time gone at each twentieth of the bar, for a computer without runs of its own yet: the middle of 23 to 28
#: runs on four computers. Only the steps where the shape did clearly better than a computer's usual time.
SHAPES: dict[str, list[float]] = {
    "audio-quality": [
        0.03, 0.08, 0.11, 0.18, 0.26, 0.34, 0.40, 0.47, 0.53, 0.61, 0.69, 0.76, 0.80, 0.89, 0.93,
        0.93, 0.93, 0.93, 0.93, 0.93, 0.93],
    "encode-final": [
        0.00, 0.06, 0.11, 0.16, 0.22, 0.27, 0.33, 0.38, 0.43, 0.49, 0.55, 0.60, 0.65, 0.71, 0.76,
        0.82, 0.87, 0.92, 0.97, 0.97, 0.97],
    "video-quality": [
        0.00, 0.05, 0.13, 0.19, 0.25, 0.29, 0.34, 0.39, 0.44, 0.47, 0.56, 0.60, 0.66, 0.70, 0.74,
        0.79, 0.89, 0.93, 0.93, 0.93, 0.93],
}


def bar_of(points: list[tuple[float, float]], seconds: float) -> list[float]:
    """[(seconds since the start, bar)] of a finished run → the share of its time gone at each twentieth of the bar."""
    top, mono = 0.0, []
    for t, f in points:
        top = max(top, f)
        mono.append((top, min(1.0, max(0.0, t / seconds))))
    out = []
    for i in range(GRID + 1):
        g = i / GRID
        before = next((s for f, s in reversed(mono) if f <= g), 0.0)
        after = next((s for f, s in mono if f >= g), 1.0)
        out.append(round((before + after) / 2, 4))
    return out


def _share(bar: list[float], fraction: float) -> float:
    x = min(max(fraction, 0.0), 1.0) * GRID
    i = min(GRID - 1, int(x))
    return bar[i] + (bar[i + 1] - bar[i]) * (x - i)


def usual_seconds(runs: list[dict[str, Any]], size: int | None) -> float | None:
    """The usual length for ``size``: per capture where the size is known, else as it was."""
    if not runs:
        return None
    if size:
        each = [r["s"] / r["n"] for r in runs if r.get("n")]
        if each:
            return statistics.median(each) * size
    elif size == 0:
        none = [r["s"] for r in runs if r.get("n") == 0]
        if none:
            return statistics.median(none)
    return statistics.median(r["s"] for r in runs)


def left(way: str, runs: list[dict[str, Any]], elapsed: float, fraction: float, *, size: int | None = None,
         shape: list[float] | None = None) -> float | None:
    """Seconds left by one way, or None when it cannot say."""
    if way == USUAL:
        usual = usual_seconds(runs, size)
        # past its usual time it only says "any moment now": the others know better
        return None if usual is None or elapsed > 0.95 * usual else usual - elapsed
    share = fraction
    if way == SHAPE:
        bars = [r["bar"] for r in runs]
        if len(bars) >= ENOUGH or (bars and shape is None):
            share = _share([statistics.median(b[i] for b in bars) for i in range(GRID + 1)], fraction)
        elif shape is not None:
            share = _share(shape, fraction)
        else:
            return None
    return None if share < 0.02 else elapsed * (1 - share) / share


def error(way: str, runs: list[dict[str, Any]], *, shape: list[float] | None = None) -> float | None:
    """How far off this way would have been on these runs, each predicted from the others (median share of the time
    left); None when it could hardly say anything."""
    off, could = [], 0
    for i, run in enumerate(runs):
        others = runs[:i] + runs[i + 1:]
        for k in range(1, GRID):
            elapsed = run["s"] * run["bar"][k]
            real = run["s"] - elapsed
            if real < 0.05 * run["s"] or elapsed < 0.02 * run["s"]:
                continue
            could += 1
            said = left(way, others, elapsed, k / GRID, size=run.get("n"), shape=shape)
            if said is not None:
                off.append(abs(said - real) / real)
    return statistics.median(off) if off and len(off) >= could / 2 else None


def best_ways(stage: str, runs: list[dict[str, Any]]) -> list[str]:
    """The ways to try, best first."""
    shape = SHAPES.get(stage)
    if len(runs) >= ENOUGH:
        scored = [(e, w) for w in (USUAL, SHAPE, PACE) if (e := error(w, runs, shape=shape)) is not None]
        order = [w for _e, w in sorted(scored, key=lambda x: x[0])]
        return order + [w for w in (SHAPE, PACE) if w not in order]
    return ([SHAPE, PACE] if shape else [USUAL, PACE]) if runs or shape else [PACE]

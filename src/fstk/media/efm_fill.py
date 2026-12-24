"""Fill the digital-sound gaps of one capture from other captures of the same disc (ADR 0029).

A LaserDisc's digital sound is data: wherever two captures read it cleanly they hold the same samples. Measured on DS9
S02E02 (2026-12-23): five captures, 122 million samples each, identical bit for bit at one constant distance except
in 14-23 places, most of them in different places per capture. A typical one is 1,030 samples (23 ms) of silence, where
the disc-time section could not be read.

Only places where the captures differ are looked at. There, each sample goes by what the captures agree on; a capture
that is silent there has no say. Everything else is copied unchanged. Works on slices of files mapped from disk: half
a gigabyte per capture is never held in memory.
"""
from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

RATE = 44100
BLOCK = 1 << 22             # samples compared at a time (about 95 s)
JOIN = 2000                 # differences closer than this are one place (one lost section spreads over ~1,100 samples)
MARGIN = 64                 # samples on both sides of a place
MUTED_RUN = 8               # this many zeros in a row, where another capture has sound: silenced, not quiet
ANCHOR = 48                 # samples that must be equal to line two captures up
SLACK = 3000                # how far from the picture's own alignment the sound may lie (two frames)
MAX_DIFFERENT = 0.01        # a block that differs more than this is not the same sound: that capture has no say in it
HOLE_MS = 1.0               # what is left silent counts from here
FADE_MS = 1.0               # edges of a hole nothing could fill, when longer than FADE_FROM_MS
FADE_FROM_MS = 10.0         # shorter ones are filled by prediction later (audio-quality)
FADE_MAX_MS = 2000.0        # longer ones may be the program's own silence: listed, not touched
HOLE_LEVEL = 10 ** (-70 / 20) * 32768


class NotComparable(ValueError):
    """The two captures' sound could not be lined up."""


def open_sound(path: Path, mode: str = "r") -> np.memmap:
    """The samples of a 16-bit stereo PCM WAV, mapped from disk: (samples, 2)."""
    path = Path(path)
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise ValueError(f"not a WAV file: {path}")
        while True:
            tag = f.read(8)
            if len(tag) < 8:
                raise ValueError(f"no sound data in {path}")
            length = int.from_bytes(tag[4:], "little")
            if tag[:4] == b"data":
                start = f.tell()
                break
            f.seek(length + (length & 1), 1)
    n = min(length, size - start) // 4
    if n <= 0:
        raise ValueError(f"no sound data in {path}")
    return np.memmap(path, dtype="<i2", mode=mode, offset=start, shape=(n, 2))


def find_offset(a: np.ndarray, b: np.ndarray, expected: int, *, points: int = 24) -> int:
    """How far later a sample of ``a`` lies in ``b``: where stretches of ``ANCHOR`` equal samples say so, near
    ``expected`` (from the picture's alignment). At least three stretches, and most of them, must agree."""
    found: list[int] = []
    n = len(a)
    for at in np.linspace(n * 0.02, n * 0.98, points).astype(int):
        at = int(at)
        key = np.asarray(a[at:at + ANCHOR])
        if len(key) < ANCHOR or len(np.unique(key[:, 0])) < ANCHOR // 3:
            continue                                                  # silence or a steady tone fits anywhere
        low = max(0, at + expected - SLACK)
        window = np.asarray(b[low:at + expected + SLACK + ANCHOR]) if at + expected + SLACK > 0 else b[:0]
        if len(window) <= ANCHOR:
            continue
        starts = np.flatnonzero((window[:-ANCHOR] == key[0]).all(axis=1))
        hits = [int(s) for s in starts if np.array_equal(window[s:s + ANCHOR], key)]
        if len(hits) == 1:
            found.append(low + hits[0] - at)
    if len(found) < 3:
        raise NotComparable(f"only {len(found)} stretch(es) of equal sound found")
    values, counts = np.unique(found, return_counts=True)
    best = int(values[counts.argmax()])
    if counts.max() * 3 < len(found) * 2:
        raise NotComparable(f"the distance between them is not constant ({sorted(set(found))[:5]})")
    return best


@dataclass
class Place:
    """One stretch where the captures differ, and what became of it."""

    start: int
    length: int
    silent: int = 0                      # samples the chosen capture had silenced (either channel)
    changed: int = 0                     # samples replaced
    agreed: bool = True                  # every replaced sample had two or more captures behind it
    used: list[str] = field(default_factory=list)

    def row(self) -> dict:
        return {"time_s": round(self.start / RATE, 3), "ms": round(self.length * 1000 / RATE, 1),
                "silent_samples": self.silent, "samples_replaced": self.changed, "agreed": self.agreed,
                "from": self.used}


def _muted(v: np.ndarray) -> np.ndarray:
    """Samples (n, 2) a decoder silenced: zeros, in a channel with a run of them here."""
    out = np.zeros(v.shape, bool)
    for c in range(2):
        zero = v[:, c] == 0
        edges = np.flatnonzero(np.diff(np.r_[False, zero, False].astype(np.int8)))
        if len(edges) and (edges[1::2] - edges[::2]).max() >= MUTED_RUN:
            out[:, c] = zero
    return out


def settle(slices: np.ndarray, present: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The samples of one place. ``slices``: (captures, n, 2), the chosen one first, the others best first;
    ``present``: which captures have a say here. Returns (samples, which capture each is from, votes behind each)."""
    k = len(slices)
    ok = np.stack([~_muted(s) if p else np.zeros(s.shape, bool) for s, p in zip(slices, present, strict=True)])
    votes = np.zeros(slices.shape, np.int16)
    for i in range(k):
        for j in range(k):
            votes[i] += ok[i] & ok[j] & (slices[i] == slices[j])
    best = votes.max(axis=0)
    source = votes.argmax(axis=0)                     # the first (best) capture among equals
    # the chosen capture keeps its sample unless it was silenced or at least two others agree on another one
    keep = (votes[0] == best) | (ok[0] & (best < 2)) | (best == 0)
    source = np.where(keep, 0, source)
    return np.take_along_axis(slices, source[None], axis=0)[0], source, best


def _places(index: np.ndarray, n: int) -> list[tuple[int, int]]:
    if not len(index):
        return []
    cut = np.flatnonzero(np.diff(index) > JOIN)
    return [(int(s), int(e) + 1) for s, e in zip(np.r_[index[0], index[cut + 1]], np.r_[index[cut], index[-1]],
                                                 strict=True) if e < n]


def holes(sound: np.ndarray, *, cancel=None) -> list[tuple[int, int]]:
    """(start, length) of every run of silence in both channels, ``HOLE_MS`` or longer, with sound on both sides."""
    out: list[tuple[int, int]] = []
    least, n, begun = int(RATE * HOLE_MS / 1000), len(sound), None
    for lo in range(0, n, BLOCK):
        if cancel is not None and cancel.is_set():
            return out
        zero = (np.asarray(sound[lo:lo + BLOCK]) == 0).all(axis=1)
        edges = np.flatnonzero(np.diff(np.r_[begun is not None, zero].astype(np.int8)))
        for e in edges:
            at = lo + int(e)
            if begun is None:
                begun = at
            else:
                if at - begun >= least:
                    out.append((begun, at - begun))
                begun = None

    def loud(part) -> bool:
        return len(part) >= 32 and float(np.sqrt((np.asarray(part, np.float64) ** 2).mean())) > HOLE_LEVEL

    return [(s, length) for s, length in out if loud(sound[max(0, s - 480):s]) and
            loud(sound[s + length:s + length + 480])]


def _fades(length: int) -> bool:
    return FADE_FROM_MS < length * 1000 / RATE <= FADE_MAX_MS


def _fade(sound: np.ndarray, start: int, length: int) -> None:
    n = min(int(RATE * FADE_MS / 1000), start, len(sound) - start - length)
    if n < 2:
        return
    ramp = (0.5 + 0.5 * np.cos(np.linspace(0, np.pi, n)))[:, None]
    sound[start - n:start] = np.round(sound[start - n:start] * ramp).astype("<i2")
    end = start + length
    sound[end:end + n] = np.round(sound[end:end + n] * ramp[::-1]).astype("<i2")


def fill(chosen: tuple[str, Path], others: list[tuple[str, Path, int]], out: Path, *, cancel=None,
         progress=None) -> dict:
    """Write ``out``: the chosen capture's WAV with its gaps filled from ``others`` ((label, WAV, expected distance),
    best first). Returns what was done ({} when stopped); ``written`` is False, and there is no file, when nothing had
    to change. A capture that cannot be lined up is left out and named."""
    a = open_sound(chosen[1])
    donors, left_out = [], {}
    for name, other, expected in others:
        try:
            b = open_sound(other)
            donors.append((name, b, find_offset(a, b, expected)))
        except (NotComparable, ValueError, OSError) as exc:
            left_out[name] = str(exc)
    differing: list[np.ndarray] = []
    bad_blocks: dict[str, set[int]] = {name: set() for name, _, _ in donors}
    n = len(a)
    for lo in range(0, n, BLOCK):
        if cancel is not None and cancel.is_set():
            return {}
        mine = np.asarray(a[lo:lo + BLOCK])
        for name, b, off in donors:
            first, last = max(lo, -off), min(lo + len(mine), len(b) - off)
            if last <= first:
                continue
            d = np.flatnonzero((mine[first - lo:last - lo] != b[first + off:last + off]).any(axis=1))
            if len(d) > MAX_DIFFERENT * (last - first) + JOIN:
                bad_blocks[name].add(lo // BLOCK)
                continue
            differing.append(d + first)
        if progress:
            progress(min(1.0, (lo + BLOCK) / n))
    tmp = out.with_name(out.stem + ".tmp" + out.suffix)
    try:
        return _write(chosen, a, donors, left_out, bad_blocks, differing, tmp, out, cancel)
    finally:
        tmp.unlink(missing_ok=True)


def _write(chosen, a, donors, left_out, bad_blocks, differing, tmp: Path, out: Path, cancel) -> dict:
    n = len(a)
    shutil.copyfile(chosen[1], tmp)
    index = np.unique(np.concatenate(differing)) if differing else np.zeros(0, int)
    done: list[Place] = []
    sound = open_sound(tmp, "r+")
    for s, e in _places(index, n):
        lo, hi = max(0, s - MARGIN), min(n, e + MARGIN)
        rows, present = [np.asarray(a[lo:hi])], [True]
        for name, b, off in donors:
            whole = lo + off >= 0 and hi + off <= len(b) and not bad_blocks[name] & {lo // BLOCK, (hi - 1) // BLOCK}
            rows.append(np.asarray(b[lo + off:hi + off]) if whole else np.zeros_like(rows[0]))
            # the same sound right before and after, or it has no say
            present.append(bool(whole and np.array_equal(rows[-1][:s - lo], rows[0][:s - lo])
                                and np.array_equal(rows[-1][e - lo:], rows[0][e - lo:])))
        if not any(present[1:]):
            continue
        new, source, votes = settle(np.stack(rows), np.array(present))
        moved = source > 0
        if not moved.any():
            continue
        sound[lo:hi] = new
        done.append(Place(s, e - s, int(_muted(rows[0]).any(axis=1).sum()), int(moved.any(axis=1).sum()),
                          bool((votes[moved] >= 2).all()), [donors[i - 1][0] for i in np.unique(source[moved])]))
    remaining, faded = holes(sound, cancel=cancel), False
    for s, length in remaining:
        if _fades(length):
            _fade(sound, s, length)
            faded = True
    sound.flush()
    del sound                                  # Windows: a mapped file cannot be renamed
    if cancel is not None and cancel.is_set():
        return {}
    if done or faded:
        tmp.replace(out)
    return {"schema": "fstk-efm-gaps-v1", "capture": chosen[0], "samples": n, "written": bool(done or faded),
            "compared_with": {name: off for name, _, off in donors}, "not_comparable": left_out,
            "different_sound_blocks": {k: len(v) for k, v in bad_blocks.items() if v},
            "filled": [p.row() for p in done],
            "left": [{"time_s": round(s / RATE, 3), "ms": round(length * 1000 / RATE, 1),
                      "edges_faded": _fades(length)} for s, length in remaining]}

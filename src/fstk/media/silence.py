"""Where a soundtrack is silent although the LaserDisc's own sound is not (deep analysis 4, 2026-12-24).

A 5.1 whose DVD could not be read to the end was filled with silence, and the comparison with the LaserDisc's sound left
those stretches out as "too unlike to compare". This looks for them directly: digital silence in one track, sound in the
other, half a second at a time. No I/O; the tracks are mono in 16-bit steps, as ``FFmpeg.pcm`` gives them.
"""
from __future__ import annotations

import numpy as np

WINDOW_S = 0.5
MIN_S = 2.0
SILENT_RMS = 3.0            # about -81 dBFS: nothing recorded; a quiet scene on a DVD has far more
SOUND_RMS = 104.0           # -50 dBFS: clearly something


def window_rms(pcm: np.ndarray, sr: int) -> np.ndarray:
    n = round(WINDOW_S * sr)
    k = len(pcm) // n
    x = np.asarray(pcm[:k * n], np.float32).reshape(k, n)
    return np.sqrt((x * x).mean(axis=1)) if k else np.zeros(0, np.float32)


def silent_stretches(reference: np.ndarray, track: np.ndarray, sr: int, *, min_s: float = MIN_S) -> list[tuple[float, float]]:
    """(start, end) in seconds of every stretch where ``track`` is silent while ``reference`` has sound for at least
    ``min_s`` of it and for half of its length. A track that ends before the reference counts as silent from there."""
    ref, own = window_rms(reference, sr), window_rms(track, sr)
    own = np.concatenate([own, np.zeros(max(0, len(ref) - len(own)), np.float32)])[:len(ref)]
    silent = own < SILENT_RMS
    out, start = [], None
    for i in range(len(ref) + 1):
        if i < len(ref) and silent[i]:
            start = i if start is None else start
        elif start is not None:
            heard = int((ref[start:i] > SOUND_RMS).sum())
            if heard * WINDOW_S >= min_s and heard * 2 >= i - start:
                out.append((start * WINDOW_S, i * WINDOW_S))
            start = None
    return out

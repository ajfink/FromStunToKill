"""Render the retimed DVD 5.1 onto the LD output timeline (streaming, exact-ratio, 24-bit FLAC).

Takes the pieces of a ``retime_map.RetimeMap``:

* **dvd** pieces: the DVD 5.1 between two DVD times, resampled with libsoxr VHQ at that
  piece's exact ratio (≈ 1000:1001). v38's ``atempo`` time-stretch is replaced by resampling,
  which leaves no WSOLA artifacts and shifts pitch by only 1.7 cents. Each piece is pinned to its
  exact output sample span;
* **ld** pieces: LD-only material (edits where the LD has picture the DVD lacks), filled from
  the time-aligned LD stereo track into front left/right, so an edit mid-scene is not a dropout.

The DVD is decoded once, sequentially (never seeked). A decode that ends before the map does stops the render: what is
missing used to be filled with silence and called finished (deep analysis 4, 2026-12-24). Joins get 2 ms raised-cosine fades. The
output is exactly ``round(total_s × 48000)`` samples, written ``.tmp`` first, never overwriting.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from fstk.tools import process

RATE = 48000
FADE_S = 0.002
CHUNK = 1 << 16
BITS = 24
SEED = 0x35315254  # "51RT"
#: a source may end this much before the map: a DVD's sound ends within a few frames of its listed length, and on
#: three of 28 episodes checked the map asked for up to 0.05 s more than that
END_SLACK_S = 0.5


class SourceEndedEarly(RuntimeError):
    """The DVD's or the LaserDisc's sound could not be read as far as the map needs it."""


class _PCMReader:
    """Sequential float32 reader over an FFmpeg decode of one audio stream."""

    def __init__(self, args: list[str], channels: int, *, what: str, log: Path | None = None, cancel=None):
        self.proc = process.Stream(args, log_path=log, cancel=cancel)
        self.channels, self.what, self.cancel = channels, what, cancel
        self.pos = 0                        # samples consumed
        self.came = 0                       # samples the decoder gave
        self.buf = np.zeros((0, channels), np.float32)

    def read_until(self, end: int) -> np.ndarray:
        """Samples [pos, end); advances pos to end. A few frames short of ``end`` is filled with silence; more raises
        ``SourceEndedEarly``."""
        want = max(0, end - self.pos)
        parts = [self.buf] if len(self.buf) else []
        have = len(self.buf)
        while have < want:
            raw = self.proc.read(max(CHUNK, want - have) * self.channels * 4)
            if self.cancel is not None and self.cancel.is_set():
                raise InterruptedError("cancelled")
            raw = raw[:len(raw) - len(raw) % (self.channels * 4)]
            if not raw:
                break
            a = np.frombuffer(raw, "<f4").reshape(-1, self.channels)
            parts.append(a)
            have += len(a)
            self.came += len(a)
        data = np.concatenate(parts) if parts else np.zeros((0, self.channels), np.float32)
        out, self.buf = data[:want], data[want:]
        if len(out) < want:
            missing = (end - self.came) / RATE
            if missing > END_SLACK_S:
                code, said = self.proc.finish(timeout=10), self.proc.said()
                raise SourceEndedEarly(
                    f"{self.what} could be read only up to {_clock(self.came / RATE)}, and it is needed up to at least "
                    f"{_clock(end / RATE)} (the decoder ended with exit {code}{': ' + said[-400:] if said else ', without a message'}). "
                    "Nothing was filled with silence. If the file is on a network drive, check that it can be reached, then "
                    "run the step again")
            out = np.concatenate([out, np.zeros((want - len(out), self.channels), np.float32)])
        self.pos = end
        return out

    def skip_to(self, sample: int) -> None:
        if sample > self.pos:
            self.read_until(sample)


def _clock(seconds: float) -> str:
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m)}:{s:05.2f}"


def _fade(x: np.ndarray, n: int) -> np.ndarray:
    n = min(n, len(x) // 2)
    if n > 0:
        r = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, n, dtype=np.float32))
        x[:n] *= r[:, None]
        x[-n:] *= r[::-1, None]
    return x


def render_51(pieces, *, total_s: float, dvd: Path, dvd_selector: str, layout: str, ld_synced: Path, out: Path,
              ffmpeg: str = "ffmpeg", use_soxr: bool = True, cancel=None, progress=None, log_dir: Path | None = None) -> dict:
    """Write the retimed 5.1 FLAC; returns sample counts, per-piece spans and the PCM hash. ``use_soxr``: this FFmpeg
    has libsoxr (a Mac build may not: asking for it anyway is an error, even when nothing is resampled)."""
    import soxr

    if out.exists() or out.with_name(out.stem + ".tmp.flac").exists():
        raise FileExistsError(f"refusing to overwrite {out}")
    tmp = out.with_name(out.stem + ".tmp.flac")
    total = round(total_s * RATE)
    log = (lambda name: Path(log_dir) / f"retime-{name}.log") if log_dir else (lambda name: None)
    dvd_in = _PCMReader([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(dvd), "-map", dvd_selector,
                         "-ac", "6", "-ar", str(RATE), "-f", "f32le", "-"], 6,
                        what="the DVD's 5.1 sound", log=log("dvd51"), cancel=cancel)
    ld_in = _PCMReader([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(ld_synced), "-map", "0:a:0",
                        "-af", f"aresample={RATE}" + (":resampler=soxr:precision=28" if use_soxr else ""), "-ac", "2", "-f", "f32le", "-"], 2,
                       what="the LaserDisc's sound", log=log("ld"), cancel=cancel)
    enc = process.Stream([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-f", "s32le", "-ar", str(RATE),
                            "-ac", "6", "-channel_layout", layout, "-i", "-", "-c:a", "flac", "-compression_level", "8",
                            "-sample_fmt", "s32", "-bits_per_raw_sample", str(BITS), "-f", "flac", str(tmp)],
                         write=True, log_path=log("encode"), cancel=cancel)
    rng = np.random.default_rng(SEED)
    h = hashlib.sha256()
    written = 0
    spans = []
    clipped = 0

    def emit(block: np.ndarray) -> None:
        nonlocal written, clipped
        scale = float(1 << (BITS - 1))
        d = rng.random(block.shape, dtype=np.float32) - rng.random(block.shape, dtype=np.float32)
        q = np.round(block * scale + d)
        clipped += int(np.count_nonzero((q < -scale) | (q > scale - 1)))
        data = (np.clip(q, -scale, scale - 1).astype(np.int32) << (32 - BITS)).astype("<i4").tobytes()
        enc.write(data)
        h.update(data)
        written += len(block)

    try:
        for i, p in enumerate(sorted(pieces, key=lambda q: q.out_start_s)):
            if cancel is not None and cancel.is_set():
                raise InterruptedError("cancelled")
            o0, o1 = round(max(p.out_start_s, 0.0) * RATE), round(min(p.out_end_s, total_s) * RATE)
            if o0 > written:                       # any hole: silence (should not happen)
                emit(np.zeros((o0 - written, 6), np.float32))
            o0 = max(o0, written)
            n = o1 - o0
            if n <= 0:
                continue
            if p.source == "dvd":
                d0, d1 = round(p.dvd_start_s * RATE), round(p.dvd_end_s * RATE)
                dvd_in.skip_to(d0)
                rs = soxr.ResampleStream(RATE * p.ratio, RATE, 6, dtype="float32", quality="VHQ")
                parts, got, cur = [], 0, d0
                while cur < d1:
                    nxt = min(cur + CHUNK, d1)
                    y = rs.resample_chunk(dvd_in.read_until(nxt), last=nxt >= d1)
                    parts.append(y)
                    got += len(y)
                    cur = nxt
                block = np.concatenate(parts) if parts else np.zeros((0, 6), np.float32)
            else:
                ld_in.skip_to(o0)
                st = ld_in.read_until(o1)
                block = np.zeros((len(st), 6), np.float32)
                block[:, 0], block[:, 1] = st[:, 0], st[:, 1]
            if len(block) < n:                     # pin to the exact span
                block = np.concatenate([block, np.zeros((n - len(block), 6), np.float32)])
            block = _fade(block[:n].copy(), round(FADE_S * RATE))
            spans.append({"piece": i, "source": p.source, "out_samples": [o0, o1], "rendered": int(n)})
            for k in range(0, n, CHUNK):
                emit(block[k:k + CHUNK])
            if progress:
                progress(min(1.0, o1 / total))
        if written < total:
            emit(np.zeros((total - written, 6), np.float32))
    except BaseException as exc:
        enc.kill()
        if isinstance(exc, SourceEndedEarly) or (cancel is not None and cancel.is_set()):
            tmp.unlink(missing_ok=True)                  # known to be short: the next run starts a new one
        if cancel is not None and cancel.is_set() and not isinstance(exc, InterruptedError):
            raise InterruptedError("cancelled") from None
        raise
    finally:
        dvd_in.proc.kill()
        ld_in.proc.kill()
    code = enc.finish()
    if code != 0:
        said = enc.said()
        raise RuntimeError(f"FLAC encoder failed ({code}{': ' + said if said else ''}); partial output kept at {tmp}")
    tmp.rename(out)
    return {"samples": written, "target_samples": total, "rate": RATE, "bits": BITS, "pieces": spans,
            "clipped_samples": clipped, "pcm_sha256": h.hexdigest(),
            "resampler": "libsoxr VHQ (python-soxr), exact ratio per piece; LD fill in FL/FR"}

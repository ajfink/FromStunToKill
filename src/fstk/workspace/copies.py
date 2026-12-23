"""How many copies (captures) of an episode to download and stack, and which ones (ADR 0021).

Every copy's ld-decode sidecar (``.tbc.json``, about 45 MB against about 82 GB for the copy) is downloaded first.
Each sidecar is scored from what ld-decode measured on every field:

* ``fields``: how many fields the capture holds. A copy with more than 1% fewer than the most complete copy of the
  item is *incomplete* (a capture that stopped early or skipped a stretch) and is ranked after every complete one.
* ``wsnr_db``: the median white-flag signal-to-noise of the VITS lines (``vitsMetrics.wSNR``; ``bPSNR`` when a capture
  has no wSNR). It is set mostly by the player: on the DS9 items the P captures measure 2.5-3 dB more than L and M.
* ``dropout_px``: the total length of the dropouts ld-decode marked. A copy with more than three times the item's
  median is ranked after the ordinary ones (S02E01 M1: 1.4 M pixels against 60-140 k for the others).
* A copy its uploader named BAD (``…-L3-BAD``) is ranked after every other complete one.

Complete, ordinary copies are ranked by ``wsnr_db`` (higher first), then fewer dropout pixels. The best ``n`` are
downloaded. Copies already on disk are always kept, so raising ``n`` later only adds copies.

The predicted noise of a stack (``predict``) uses the model fitted to 36 stacked DS9 episodes
(``FINDING-CAPTURE-COUNT``): every copy's noise is noise recorded on the disc, shared by every copy (13% of the best
copy's noise power, the fitted median), plus its own playback noise; Orc weights each copy by the inverse of its
noise. It is an estimate, shown so the person can see what another copy would add.
"""
from __future__ import annotations

import json
import math
import statistics
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from fstk.core.fsio import atomic_write_json, read_json
from fstk.workspace.pressing import marked_bad

DEFAULT_COPIES = 5          # the stock default for a new profile (owner, 2026-12-11)
MAX_COPIES = 12             # the most any Archive item holds
INCOMPLETE_SHARE = 0.01     # a copy this much shorter than the most complete one is incomplete
DROPOUT_OUTLIER = 3.0       # x the item's median dropout pixels
DISC_NOISE_SHARE = 0.13     # the fitted median share of the best copy's noise power that every copy shares
GB_PER_COPY = 82            # a DS9 capture: TBC ~79.6 GB + EFM ~2.5 GB

#: Measured on 36 stacked DS9 episodes (FINDING-CAPTURE-COUNT): noise of the stack against the best single copy.
BASELINE = ((1, 1.00), (3, 0.69), (4, 0.65), (5, 0.61), (12, 0.61))
RANKING_SCHEMA = "fstk-copy-ranking-v1"


def tooltip(note: str = "") -> str:
    """The text shown with every captures setting (the global default and each episode's); ``note`` ends it."""
    rows = "\n".join(f"  {'Best ' + str(n) if n < MAX_COPIES else 'All (up to 12)':<16}{r:.2f}"
                     + ("  (no stacking)" if n == 1 else "") for n, r in BASELINE)
    return ("How many captures of each episode to download and stack.\n\n"
            "Each capture's small sidecar file (about 45 MB) is downloaded first. The captures are ranked from what "
            "it records (signal-to-noise, dropouts, missing fields), and only the best are downloaded "
            f"(about {GB_PER_COPY} GB each). An episode with fewer captures uses all of them.\n\n"
            "Stacked noise against the best single capture (median of 36 DS9 episodes):\n"
            f"{rows}\n\n"
            "Beyond about 5, the extra captures come mostly from noisier players and change almost nothing. With 1 "
            "capture, nothing fills its dropouts.\n\n"
            "An episode takes this number when its download starts. You can raise it later (the extra captures are "
            "downloaded and the stack is made again), but not lower it."
            + (f"\n\n{note}" if note else ""))


# ---------------------------------------------------------------------------------------------- the sidecar
@dataclass
class CopyScore:
    label: str
    fields: int
    wsnr_db: float | None
    dropouts: int
    dropout_px: int
    rank: int = 0
    incomplete: bool = False
    many_dropouts: bool = False
    marked_bad: bool = False               # the uploader wrote BAD in its file name
    reason: str = ""
    source: dict | None = None             # the sidecar's name, size and time when it was read

    @property
    def noise_power(self) -> float | None:
        return None if self.wsnr_db is None else 10 ** (-self.wsnr_db / 10)


def score_sidecar(path: Path, label: str) -> CopyScore:
    """Read one ld-decode ``.tbc.json`` and measure what the ranking needs."""
    with Path(path).open("rb") as stream:
        doc = json.load(stream)
    fields = doc.get("fields") or []
    snr: list[float] = []
    bpsnr: list[float] = []
    count = px = 0
    for f in fields:
        drop = f.get("dropOuts") or {}
        starts, ends = drop.get("startx") or [], drop.get("endx") or []
        count += len(starts)
        px += sum(max(0, int(e) - int(s)) for s, e in zip(starts, ends, strict=False))
        vm = f.get("vitsMetrics") or {}
        if isinstance(vm.get("wSNR"), int | float):
            snr.append(float(vm["wSNR"]))
        if isinstance(vm.get("bPSNR"), int | float):
            bpsnr.append(float(vm["bPSNR"]))
    level = statistics.median(snr) if snr else (statistics.median(bpsnr) if bpsnr else None)
    return CopyScore(label, len(fields), None if level is None else round(level, 2), count, px)


# ---------------------------------------------------------------------------------------------- ranking
def rank(scores: Iterable[CopyScore]) -> list[CopyScore]:
    """Best first; each copy gets its rank and a one-line reason."""
    items = list(scores)
    if not items:
        return []
    most = max(s.fields for s in items)
    drops = statistics.median(s.dropout_px for s in items)
    levels = [s.wsnr_db for s in items if s.wsnr_db is not None]
    typical = statistics.median(levels) if levels else 0.0
    for s in items:
        s.incomplete = s.fields < most * (1 - INCOMPLETE_SHARE)
        s.many_dropouts = drops > 0 and s.dropout_px > DROPOUT_OUTLIER * drops

    def key(s: CopyScore):
        return (s.incomplete, s.marked_bad, s.many_dropouts, -(s.wsnr_db if s.wsnr_db is not None else typical), s.dropout_px,
                s.label)

    out = sorted(items, key=key)
    for i, s in enumerate(out, start=1):
        s.rank = i
        snr = "no signal-to-noise recorded" if s.wsnr_db is None else f"{s.wsnr_db:.1f} dB signal-to-noise"
        bits = [snr, f"{s.dropouts:,} dropouts ({s.dropout_px:,} px)"]
        if s.incomplete:
            bits.append(f"incomplete: {most - s.fields:,} fields fewer than the most complete copy")
        if s.many_dropouts:
            bits.append(f"many dropouts: {s.dropout_px / drops:.1f}x the item's median")
        if s.marked_bad:
            bits.append("its uploader marked it BAD")
        s.reason = "; ".join(bits)
    return out


def choose(ranked: list[CopyScore], n: int | None, keep: Iterable[str] = ()) -> list[str]:
    """The labels to use: every copy in ``keep`` (already on disk), then the best others, up to ``n`` in all (None =
    all). More copies in ``keep`` than ``n`` are all kept: a count is never lowered below what is downloaded."""
    order = [s.label for s in ranked]
    kept = [lab for lab in order if lab.casefold() in {k.casefold() for k in keep}]
    if n is None or n >= len(order):
        return order
    out = list(kept)
    for lab in order:
        if len(out) >= n:
            break
        if lab not in out:
            out.append(lab)
    return [lab for lab in order if lab in out]


# ---------------------------------------------------------------------------------------------- prediction
def predict(ranked: list[CopyScore], labels: Iterable[str]) -> float | None:
    """Estimated noise of a stack of ``labels`` against the top-ranked copy alone (1.0 = that copy)."""
    known = [s.noise_power for s in ranked if s.noise_power is not None]
    if not known:
        return None
    usual = statistics.median(known)
    best = ranked[0].noise_power if ranked[0].noise_power is not None else usual
    disc = DISC_NOISE_SHARE * best
    want = {lab.casefold() for lab in labels}
    total = [s.noise_power if s.noise_power is not None else usual for s in ranked if s.label.casefold() in want]
    if not total:
        return None
    inverse = sum(1 / max(t - disc, 0.05 * best) for t in total)
    return round(math.sqrt((disc + 1 / inverse) / best), 3)


def curve(ranked: list[CopyScore], keep: Iterable[str] = ()) -> list[dict[str, Any]]:
    """For each possible count 1..len(ranked): the copies it would use and its predicted noise."""
    keep = list(keep)
    out = []
    for n in range(1, len(ranked) + 1):
        labels = choose(ranked, n, keep)
        if len(labels) != n:
            continue                       # fewer than the copies already kept: not a choice
        out.append({"n": n, "labels": labels, "noise": predict(ranked, labels)})
    return out


# ---------------------------------------------------------------------------------------------- the report
def scores_from(paths: Mapping[str, Path], cache_path: Path | None = None) -> list[CopyScore]:
    """Score every sidecar (label -> path), reusing a report's scores for files whose size and time are unchanged
    (a sidecar takes a second or two to read)."""
    cached: dict[str, dict] = {}
    if cache_path is not None and Path(cache_path).is_file():
        try:
            doc = read_json(cache_path)
            if doc.get("schema") == RANKING_SCHEMA:
                cached = {c["label"].casefold(): c for c in doc.get("copies") or []}
        except (OSError, ValueError, KeyError):
            cached = {}
    out = []
    for label, path in sorted(paths.items()):
        st = Path(path).stat()
        stamp = {"file": Path(path).name, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns}
        old = cached.get(label.casefold())
        if old and old.get("source") == stamp:
            out.append(CopyScore(label, int(old["fields"]), old.get("wsnr_db"), int(old["dropouts"]),
                                 int(old["dropout_px"]), marked_bad=marked_bad(Path(path).name), source=stamp))
            continue
        score = score_sidecar(path, label)
        score.source, score.marked_bad = stamp, marked_bad(Path(path).name)
        out.append(score)
    return out


def write_report(path: Path, ranked: list[CopyScore], *, count: int | None, chosen: list[str],
                 keep: Iterable[str] = ()) -> dict[str, Any]:
    copies = []
    for s in ranked:
        row = asdict(s)
        row["chosen"] = s.label in chosen
        copies.append(row)
    doc = {"schema": RANKING_SCHEMA, "count": count, "chosen": chosen, "copies": copies,
           "predicted_noise": predict(ranked, chosen), "curve": curve(ranked, keep),
           "model": f"disc noise {DISC_NOISE_SHARE:.0%} of the best copy's noise power; inverse-noise weights "
                    "(FINDING-CAPTURE-COUNT)"}
    atomic_write_json(path, doc)
    return doc


def read_report(path: Path) -> dict[str, Any] | None:
    try:
        doc = read_json(path)
    except (OSError, ValueError):
        return None
    return doc if doc.get("schema") == RANKING_SCHEMA else None


def ranked_from_report(doc: Mapping[str, Any]) -> list[CopyScore]:
    out = []
    for c in doc.get("copies") or []:
        s = CopyScore(c["label"], int(c["fields"]), c.get("wsnr_db"), int(c["dropouts"]), int(c["dropout_px"]),
                      int(c.get("rank") or 0), bool(c.get("incomplete")), bool(c.get("many_dropouts")),
                      bool(c.get("marked_bad")), str(c.get("reason") or ""), c.get("source"))
        out.append(s)
    return sorted(out, key=lambda s: s.rank)


# ---------------------------------------------------------------------------------------------- the episode
def check_count(n: Any) -> int:
    if type(n) is not int or not 1 <= n <= MAX_COPIES:
        raise ValueError(f"copies must be a whole number from 1 to {MAX_COPIES}, got {n!r}")
    return n


def profile_default(prefs: Mapping[str, Any]) -> int:
    try:
        return check_count(int(prefs.get("copies_default", DEFAULT_COPIES)))
    except (TypeError, ValueError):
        return DEFAULT_COPIES


def episode_count(manifest) -> int | None:
    """The episode's copy count (``mode.copies``), or None: use every copy (episodes downloaded before ADR 0021)."""
    value = manifest.get("mode.copies")
    return int(value) if isinstance(value, int) else None


def in_use(manifest) -> int:
    """Copies the episode already uses (its inventoried captures)."""
    return len(manifest.doc["sources"].get("captures") or [])


def report_row(manifest, ranking: Mapping[str, Any] | None) -> dict[str, str]:
    """The episode report's line on the copies it was made from: which, how they were chosen, and a warning when
    there is only one (nothing fills its dropouts)."""
    labels = list(manifest.capture_labels)
    n = len(labels)
    count = episode_count(manifest)
    item = len((ranking or {}).get("copies") or []) or None
    how = (f"best {n} of {item} by sidecar ranking" if ranking and item and n < item
           else ("every capture of the item" if count is None or not item or n >= item else f"{n} captures"))
    detail = f"{n} {'capture' if n == 1 else 'captures'} ({', '.join(labels) or 'none'}): {how}"
    noise = (ranking or {}).get("predicted_noise")
    if noise is not None and n > 1:
        detail += f"; predicted stack noise {noise:.2f} of the best capture alone"
    if n == 1:
        detail = ("Warning: 1 capture, no stacking: its dropouts are not filled and its noise is not averaged. "
                  + detail)
    return {"area": "Source chain", "check": "captures stacked", "status": "NOTE", "detail": detail}

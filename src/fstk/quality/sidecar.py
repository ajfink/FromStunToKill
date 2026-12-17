"""What ld-decode measured on each capture, from its sidecar (``.tbc.json``), for the episode report (CP217).

Per capture:

* signal-to-noise on the VITS lines: white SNR (``vitsMetrics.wSNR``) and black PSNR (``bPSNR``), median and the
  10th/90th percentiles over the fields. For an episode made from one capture this is the master's own SNR: Orc only
  decodes it (noise reduction 0);
* RF dropouts: every region ld-decode flagged (``dropOuts``), and those inside the active picture (the lines and
  samples ``videoParameters`` gives), which are the ones a viewer can see.

Reading a 45 MB sidecar takes some seconds, so the results are kept in ``reports/capture-sidecars.json`` and read
again only when a sidecar's size or time changes.
"""
from __future__ import annotations

import json
import statistics
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from fstk.core.fsio import atomic_write_json, read_json

SCHEMA = "fstk-capture-sidecars-v1"
CACHE_NAME = "capture-sidecars.json"
#: the picture's field lines when a sidecar does not say (ld-decode's sidecars usually don't): ld-chroma-decoder's
#: defaults, the lines Orc decodes as picture
ACTIVE_FIELD_LINES = {"NTSC": (20, 259), "PAL-M": (20, 259), "PAL": (22, 308)}


def _pct(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]


def _level(values: list[float]) -> dict[str, float] | None:
    if not values:
        return None
    return {"median": round(statistics.median(values), 2), "p10": round(_pct(values, 0.1), 2),
            "p90": round(_pct(values, 0.9), 2)}


def summarize(path: Path, label: str) -> dict[str, Any]:
    """One sidecar's signal-to-noise and RF dropouts."""
    with Path(path).open("rb") as stream:
        doc = json.load(stream)
    vp = doc.get("videoParameters") or {}
    first_x, last_x = int(vp.get("activeVideoStart") or 0), int(vp.get("activeVideoEnd") or 10 ** 9)
    lines_default = ACTIVE_FIELD_LINES.get(str(vp.get("system") or "NTSC").upper(), ACTIVE_FIELD_LINES["NTSC"])
    first_line = int(vp.get("firstActiveFieldLine") or lines_default[0])
    last_line = int(vp.get("lastActiveFieldLine") or lines_default[1])
    white: list[float] = []
    black: list[float] = []
    count = samples = pic_count = pic_samples = fields_with = 0
    longest = 0
    fields = doc.get("fields") or []
    for f in fields:
        vm = f.get("vitsMetrics") or {}
        if isinstance(vm.get("wSNR"), int | float):
            white.append(float(vm["wSNR"]))
        if isinstance(vm.get("bPSNR"), int | float):
            black.append(float(vm["bPSNR"]))
        drop = f.get("dropOuts") or {}
        starts, ends = drop.get("startx") or [], drop.get("endx") or []
        lines = drop.get("fieldLine") or [None] * len(starts)
        if starts:
            fields_with += 1
        for s, e, line in zip(starts, ends, lines, strict=False):
            s, e = int(s), int(e)
            count += 1
            samples += max(0, e - s)
            longest = max(longest, e - s)
            if line is not None and first_line <= int(line) <= last_line and e > first_x and s < last_x:
                pic_count += 1
                pic_samples += max(0, min(e, last_x) - max(s, first_x))
    return {"label": label, "fields": len(fields), "white_snr_db": _level(white), "black_psnr_db": _level(black),
            "dropouts": {"count": count, "samples": samples, "in_picture": pic_count,
                         "in_picture_samples": pic_samples, "fields_with": fields_with, "longest_samples": longest}}


def _stamp(path: Path) -> dict[str, Any]:
    st = path.stat()
    return {"name": path.name, "bytes": st.st_size, "mtime_ns": st.st_mtime_ns}


def collect(sidecars: Mapping[str, Path], reports: Path) -> dict[str, Any]:
    """Every capture's summary, from the cache where its sidecar is unchanged. A capture whose sidecar is gone keeps
    its cached summary (a freed download folder must not take the figures with it)."""
    cache_path = Path(reports) / CACHE_NAME
    try:
        cached = read_json(cache_path)
        cached = cached.get("captures") or {} if cached.get("schema") == SCHEMA else {}
    except (OSError, ValueError):
        cached = {}
    out: dict[str, Any] = {}
    changed = False
    for label, path in sidecars.items():
        old = cached.get(label)
        path = Path(path)
        if not path.is_file():
            if old:
                out[label] = old
            continue
        stamp = _stamp(path)
        if old and old.get("source") == stamp:
            out[label] = old
            continue
        out[label] = {**summarize(path, label), "source": stamp}
        changed = True
    if changed or set(out) != set(cached):
        atomic_write_json(cache_path, {"schema": SCHEMA, "captures": out})
    return out


def rows(summaries: Mapping[str, Any], *, labels: list[str], corrected: bool | None,
         stack_gain_db: float | None) -> list[dict[str, str]]:
    """The episode report's lines on what the captures measured: their signal-to-noise and their RF dropouts.

    ``corrected``: the master's render ran Orc's Dropout Correction (None: not known, e.g. no render report).
    ``stack_gain_db``: Orc's estimate of how much cleaner the stack is than its best copy (20·log10 of the ratio of
    the best single copy's noise to the stack's)."""
    have = [summaries[x] for x in labels if x in summaries]
    if not have:
        return []
    out: list[dict[str, str]] = []

    def snr(s):
        w, b = s.get("white_snr_db"), s.get("black_psnr_db")
        bits = []
        if w:
            bits.append(f"white {w['median']:.1f} dB ({w['p10']:.1f}-{w['p90']:.1f})")
        if b:
            bits.append(f"black {b['median']:.1f} dB")
        return f"{s['label']}: " + (", ".join(bits) if bits else "no VITS measurements")

    detail = "; ".join(snr(s) for s in have)
    if len(labels) == 1:
        detail += ". One capture: this is the master's signal-to-noise (Orc decodes it, no noise reduction)"
    elif stack_gain_db is not None:
        best = max((s["white_snr_db"]["median"] for s in have if s.get("white_snr_db")), default=None)
        detail += f". Orc estimates the stack {stack_gain_db:.1f} dB cleaner than the best capture alone"
        if best is not None:
            detail += f" (about {best + stack_gain_db:.1f} dB white)"
    out.append({"area": "Source chain", "check": "capture signal-to-noise (ld-decode, VITS lines)", "status": "NOTE",
                "detail": detail})
    in_pic = sum(int(s["dropouts"]["in_picture"]) for s in have)
    total = sum(int(s["dropouts"]["count"]) for s in have)
    per = ", ".join(f"{s['label']} {int(s['dropouts']['in_picture']):,}" for s in have)
    if len(labels) == 1:
        s = have[0]["dropouts"]
        what = (f"{s['in_picture']:,} in the picture ({s['count']:,} in all, in {s['fields_with']:,} fields; longest "
                f"{s['longest_samples']} samples)")
        if corrected:
            status, how = "PASS", "corrected by Orc's Dropout Correction (interpolated from the nearest clean lines)"
        elif corrected is False:
            status, how = ("FLAG" if s["in_picture"] else "PASS",
                           "not corrected: the master was rendered without Orc's Dropout Correction (deliver the "
                           "episode again to render it with it)")
        else:
            status, how = "NOTE", "whether they were corrected is not recorded"
    else:
        what = f"{in_pic:,} in the picture across the captures ({per}; {total:,} in all)"
        status = "PASS"
        how = "filled from the other captures by the stack"
        how += ("; the few pixels no capture had clean were corrected by Orc's Dropout Correction" if corrected else
                "; pixels no capture had clean are left (Dropout Correction for stacks is off in Settings › General)"
                if corrected is False else "")
    out.append({"area": "Dropouts", "check": "RF dropouts (ld-decode's flags)", "status": status,
                "detail": f"{what}: {how}"})
    return out

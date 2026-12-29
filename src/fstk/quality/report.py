"""The per-episode quality report: one place that says how good the delivered episode is and where to look.

Pure functions over the JSON the quality and QC stages already wrote. Nothing here measures anything; it
collects, ranks and words. A finding is ``PASS``, ``NOTE`` (informational), ``FLAG`` (look at it) or ``FAIL``.
"""
from __future__ import annotations

import re
from typing import Any

from fstk.quality.measure import in_picture

SCHEMA = "fstk-episode-quality-v1"
MAX_MOMENTS = 24
LIKELY, UNREPAIRED = "likely disc dropout left as captured", "one-frame defect left as captured"
#: moments an older report listed that are no reason to look (see ``pick_moments``)
MOVEMENT = re.compile(r"^one-frame defect .*(motion or scene change|concealed from LD neighbor)")


def _subtitle_status(sub: dict) -> str:
    if sub.get("status") == "FLAG" and "source_shift_s" in sub:
        return "FLAG"
    return "PASS" if sub.get("status") == "PASS" else "NOTE"    # nothing to compare with says nothing against the file


def _subtitle_words(sub: dict, off: float | None) -> str:
    """``best_shift_s`` is how much later the cues would have to be: positive means they come up before the speech."""
    if off is None:
        return str(sub.get("reason") or "not measured")

    def when(s: float) -> str:
        return "with the speech" if abs(s) < 0.025 else f"{abs(s):.2f} s {'before' if s > 0 else 'after'} the speech"

    if "source_shift_s" not in sub:
        return f"subtitles come up {when(off)}; the DVD's own timing was not measured, so nothing to compare with"
    return (f"subtitles come up {when(off)}, on the DVD {when(sub['source_shift_s'])} "
            f"(difference {abs(sub['difference_s']):.2f} s, limit {sub.get('limit_s')} s)")


def _row(area: str, check: str, status: str, detail: str) -> dict[str, str]:
    return {"area": area, "check": check, "status": status, "detail": detail}


def _chroma_row(cd: dict) -> dict:
    """The chroma cleanup: what it took away, measured on the same frames before and after (ADR 0025)."""
    applied, eff = cd.get("applied"), cd.get("effect") or {}
    if "trigger" in cd:                                   # a report from before CP223: the static-area filter
        return _row("Chroma", "chroma noise", "NOTE" if applied else "PASS",
                    f"measured {cd.get('measured_chroma_std')} (trigger {cd.get('trigger')}); "
                    + ("denoise applied to chroma only, luma untouched" if applied else "no denoise"))
    if not applied:
        return _row("Chroma", "chroma cleanup", "NOTE", f"off (mode {cd.get('mode')}); color noise "
                                                       f"{cd.get('measured_chroma_std')}")
    if not eff:
        return _row("Chroma", "chroma cleanup", "NOTE", "MVTools Degrain2 on chroma, luma untouched; its effect "
                                                       "was not measured")
    detail = (f"MVTools Degrain2 on chroma, luma untouched: color noise {eff.get('noise_before')} → "
              f"{eff.get('noise_after')} ({eff.get('noise_change_pct'):+}%), still-area color flicker "
              f"{eff.get('flicker_before')} → {eff.get('flicker_after')}"
              + (f" ({eff.get('flicker_change_pct'):+}%)" if eff.get("flicker_change_pct") is not None else "")
              + f", on {eff.get('frames')} frames")
    if eff.get("little_effect"):
        detail += "; it took little away on this episode"
    return _row("Chroma", "chroma cleanup", "NOTE" if eff.get("little_effect") else "PASS", detail)


def _video_rows(v: dict) -> list[dict]:
    rows: list[dict] = []
    lv = v.get("levels", {})
    for f in lv.get("clipping", []):
        rows.append(_row("Levels", f["check"], f["status"], f"{f['value']} (limit {f['limit']})"))
    cmp_ = lv.get("compare")
    if cmp_ is not None:
        bad = [c for c in cmp_ if c.get("status") != "PASS"]
        rows.append(_row("Levels", "black/white/mid vs DVD reference", "FLAG" if bad else "PASS",
                         "; ".join(f"{c['check']}: {c.get('delta')}" for c in bad) if bad else "within tolerance"))
    g = v.get("geometry", {})
    if g:
        rows.append(_row("Geometry", "active area / aspect lock", "NOTE" if g.get("warnings") else "PASS",
                         f"crop {g.get('crop')}, SAR {g.get('sar')}, DAR {g.get('dar')}"
                         + (f"; {'; '.join(g['warnings'])}" if g.get("warnings") else "")))
    cd = v.get("chroma_decision", {})
    if cd:
        rows.append(_chroma_row(cd))
    if v.get("cross_colour_excess") is not None:
        rows.append(_row("Chroma", "cross-color (color activity at luma detail, above the color noise)", "NOTE",
                         f"{v['cross_colour_excess']} codes above flat areas (ratio {v.get('cross_colour_ratio')}, "
                         "which falls as color noise rises)"))
    elif v.get("cross_colour_ratio") is not None:            # a report from before CP217
        rows.append(_row("Chroma", "cross-color ratio (detail to flat areas)", "NOTE",
                         f"{v['cross_colour_ratio']} (falls as color noise rises: compare only at equal noise)"))
    dr = v.get("dropouts", {})
    if dr:
        # fstk's own detector, in the finished frames: not ld-decode's RF dropouts (those have their own row). Most
        # of what it finds is film dirt, sparkle and small motion, so what it leaves is a note, not a fault (CP217).
        resid = dr.get("residual_count", 0)
        likely = (f"; {dr['likely_count']:,} of those look like real disc dropouts" if "likely_count" in dr else "")
        rows.append(_row("Dropouts", "one-frame defects (fstk's detector, finished frames)", "NOTE",
                         f"{dr.get('found', 0):,} found where a pixel differs from both neighboring frames while they "
                         f"agree (dropouts, film dirt, sparkle, some motion); {dr.get('concealed', 0):,} concealed from "
                         f"a neighboring frame, {resid:,} left as they are{likely}"
                         + (f"; {dr['cut_off']:,} more lie in the rows and columns that are cut off (the disc's caption "
                            "signal), and do not count" if dr.get("cut_off") else "")))
    if (dots := v.get("dots") or {}).get("frames"):
        rows.append(_row("Dropouts", "dark dots in bright letters and windows", "NOTE",
                         f"{dots['dots']:,} pixels mended in {dots['frames']:,} frames, from the frames and lines around"))
    if (cards := v.get("cards") or {}).get("count"):
        rows.append(_row("Dropouts", "letters of credits and titles", "NOTE",
                         f"{cards['count']} cards in {cards['frames']:,} frames: each letter from all frames of its card"))
    gr = v.get("grain", {})
    if gr:
        rows.append(_row("Grain", "grain texture (residual std, flat areas)", "NOTE",
                         ", ".join(f"{k} {val}" for k, val in gr.items())))
    pr = v.get("proof", {})
    if pr:
        issues = pr.get("issues", [])
        rows.append(_row("Grain", "finishing proof (luma/grain preserved outside fixes)", "FAIL" if issues else "PASS",
                         "; ".join(issues) if issues else "luma bit-identical outside fixes; grain retained"))
    h = v.get("hybrid", {})
    if h:
        if h.get("status") == "CONVERTED":
            detail = (f"{h['video_segments']} video-origin stretch(es), {h['video_seconds']} s at constant 23.976p "
                      f"(nearest real pictures); "
                      f"{h.get('plate_segments', 0)} film plate(s) under an overlay kept as film")
        else:
            detail = h.get("reason", "all film cadence")
        if drawn := h.get("redrawn"):
            detail += (f"; {len(drawn)} video-shot scene(s) interpolated by RIFE, as chosen: {sum(s['drawn'] for s in drawn):,} "
                       f"pictures drawn, {sum(s['real'] for s in drawn):,} as captured")
        rows.append(_row("Cadence", "video-origin stretches", "NOTE" if h.get("status") == "CONVERTED" else "PASS",
                         f"{h.get('status')}: {detail}"))
    return rows


def _audio_rows(a: dict) -> list[dict]:
    rows: list[dict] = []
    ld = a.get("ld", {})
    if ld:
        if "left_count" in ld:
            left, prog = int(ld["left_count"]), int(ld.get("left_programme_material", 0))
            defects = left - prog                     # long gaps and the rest: what a person should hear
            detail = (f"{ld.get('events_found', 0):,} sudden jumps found by the click detector (any jump the "
                      f"prediction misses, drum hits and consonants included); {ld.get('repaired', 0):,} repaired "
                      f"by prediction; {prog:,} left as program material; defects left: "
                      f"{ld.get('left_long_gaps', 0)} gaps too long to fill, {ld.get('left_other', 0)} other")
        else:                                         # reports before CP192 kept only up to 300 examples
            defects = left = len(ld.get("left_as_captured", []))
            detail = (f"{ld.get('events_found', 0)} found, {ld.get('repaired', 0)} repaired by prediction, "
                      f"{left} left as captured (examples only)")
        rows.append(_row("Audio", "LD clicks/gaps (sudden jumps in the waveform)", "FLAG" if defects else "PASS",
                         detail))
        lo = ld.get("loudness") or {}
        if lo:
            lra = lo.get("lra_lu", lo.get("lra"))
            peak = lo.get("true_peak_dbfs", lo.get("true_peak_dbtp"))
            rows.append(_row("Audio", "loudness (R128, not normalized)", "NOTE",
                             f"{lo.get('integrated_lufs')} LUFS, LRA {lra} LU, true peak {peak} dBTP"))
    for f in a.get("flags", []):
        rows.append(_row("Audio", f.get("check", "channel/phase"), "FLAG", str(f.get("detail", f))))
    f5 = a.get("fiveone", {})
    if f5:
        rows.append(_row("Audio", "DVD 5.1 path", "NOTE", str(f5.get("path", f5.get("codec", "recorded")))))
    sub = a.get("subtitles", {})
    if sub:
        off = sub.get("best_shift_s")
        rows.append(_row("Subtitles", "timing vs the DVD's own", _subtitle_status(sub), _subtitle_words(sub, off)))
    return rows


def efm_row(selection: dict | None) -> dict | None:
    """The disc's own digital-sound errors, as the EFM decode counted them for the capture in use (CP217): what the
    disc lost, where the click count is what a detector heard."""
    if not selection:
        return None
    cap = selection.get("capture")
    q = next((c for c in selection.get("comparison") or [] if c.get("capture") == cap), None)
    if not q:
        return None
    muted, c2 = int(q.get("muted_samples") or 0), int(q.get("c2_uncorrectable") or 0)
    missing = int(q.get("missing_sections") or 0)
    detail = (f"{cap}: {c2:,} uncorrectable C2 frames, {muted:,} samples muted by the decoder, {missing} "
              f"section{'s' if missing != 1 else ''} missing (decoder rating {q.get('assessment', '?')})")
    alternatives = len(selection.get("comparison") or []) - 1
    detail += (f"; chosen from {alternatives + 1} captures decoded" if alternatives > 0 else
               "; the only capture, so there is no other to take sound from")
    status = "NOTE" if muted or missing else "PASS"
    gaps = selection.get("gaps") or {}
    filled, left = gaps.get("filled") or [], gaps.get("left") or []
    if filled:
        names = sorted({c for g in filled for c in g.get("from", [])})
        detail += (f". {len(filled)} damaged place{'s' if len(filled) != 1 else ''} filled with the same sound from "
                   f"{', '.join(names)}: " + _times(filled))
    if left:
        long = [g for g in left if g["ms"] > 10]
        detail += f". Still silent, no capture has the sound: {_times(left)}"
        status = "FLAG" if long else status
    elif filled:
        detail += ". Nothing is left silent"
        status = "PASS"
    return _row("Audio", "digital sound errors on the disc (EFM decode)", status, detail)


def _times(places: list[dict], limit: int = 12) -> str:
    """Where in the finished file (in the capture's own sound, before that is known) and how long."""
    def one(g) -> str:
        t = float(g.get("file_time_s", g["time_s"]))
        sign, t = ("-" if t < 0 else ""), abs(t)
        return f"{sign}{int(t // 60)}:{t % 60:04.1f} ({g['ms']:.0f} ms)"

    more = f" and {len(places) - limit} more" if len(places) > limit else ""
    return ", ".join(one(g) for g in places[:limit]) + more


def place_gaps(selection: dict | None, *, rate_hz: float | None, skip_s: float | None) -> dict | None:
    """The selection report with each place's time in the finished file (``file_time_s``): the sound runs at
    ``rate_hz`` there and starts ``skip_s`` into the capture."""
    if not selection or not selection.get("gaps") or not rate_hz or skip_s is None:
        return selection
    if rate_hz > 60000:                          # older projects record the rate at twice the sample rate
        rate_hz /= 2
    gaps = dict(selection["gaps"])
    for key in ("filled", "left"):
        gaps[key] = [{**g, "file_time_s": round(g["time_s"] * 44100 / rate_hz - skip_s, 3)}
                     for g in gaps.get(key) or []]
    return {**selection, "gaps": gaps}


def _qc_rows(q: dict) -> list[dict]:
    rows = []
    s = q.get("summary", {})
    rows.append(_row("Delivery", "QC gates", "FAIL" if s.get("fail") else ("FLAG" if s.get("warn") else "PASS"),
                     ", ".join(f"{k} {s[k]}" for k in ("pass", "warn", "fail", "skip") if k in s)))
    for g in q.get("results", []):
        if g.get("status") in ("FAIL", "WARN"):
            rows.append(_row("Delivery", g.get("name", g.get("gate", "gate")), "FAIL" if g["status"] == "FAIL" else "FLAG",
                             str(g.get("detail", ""))))
    return rows


def _tag_rows(tags: list[dict]) -> list[dict]:
    return [_row(t.get("area", "Delivered stream"), t["check"], t["status"] if t["status"] in ("FAIL", "FLAG") else "PASS",
                 f"{t['value']} (expected {t['expected']})") for t in tags]


def pick_moments(video: dict | None, audio: dict | None, qc: dict | None, *,
                 duration_s: float, frames: int, limit: int = MAX_MOMENTS,
                 selection: dict | None = None) -> list[dict]:
    """The moments worth a person's look, ranked, spread out so no two are within 2 s: left-over spots that look like real
    disc dropouts (plainest first), QC-flagged intervals, then audio defects left as captured (shown at their picture).

    Not listed (owner 2026-12-28, S01E10: "all of the identified frames look absolutely fine"): spots the repair refused
    because the picture moves there, which used to rank first although movement is what they were; and repaired spots, of
    which there are thousands and none is known to be wrong. The report's Dropouts row counts both.
    """
    spf = duration_s / frames if frames else 1001 / 24000
    cand: list[tuple[float, float, str]] = []
    drop = (video or {}).get("dropouts", {})
    geo, raster = (video or {}).get("geometry") or {}, (video or {}).get("raster") or (0, 0)
    left = [r for r in drop.get("residual", []) if (not geo.get("crop") or not raster[0] or "x" not in r or
                                                    in_picture(r["x"], r["y"], r["w"], r["h"], geo["crop"], *raster))]
    left = [r for r in left if ("likely_count" not in drop and "motion or" not in r.get("reason", ""))
            or r.get("strength")]
    for r in sorted(left, key=lambda r: -(r.get("strength") or 0)):
        cand.append((100.0 + min(r.get("strength") or 0, 1e6) / 1e6, r["frame"] * spf,
                     f"{LIKELY if r.get('strength') else UNREPAIRED} ({r.get('reason', '')})"))
    for iv in (qc or {}).get("review_intervals", []):
        cand.append((90.0, (iv["start_s"] + iv["end_s"]) / 2, f"QC: {iv.get('reason', iv.get('gate', ''))}"))
    for e in (audio or {}).get("ld", {}).get("left_as_captured", []):
        cand.append((40.0, float(e["time_s"]), f"audio {e['kind']} left as captured"))
    for g in ((selection or {}).get("gaps") or {}).get("left") or []:
        if "file_time_s" in g and g["ms"] > 10:
            cand.append((80.0, float(g["file_time_s"]), f"{g['ms']:.0f} ms of silence no capture could fill"))
    cand.sort(key=lambda c: (-c[0], c[1]))
    picked: list[dict] = []
    for score in sorted({c[0] for c in cand}, reverse=True):
        group = [c for c in cand if c[0] == score and 0 <= c[1] <= duration_s]
        # equal rank: spread over the whole episode instead of taking the earliest (they sort by time)
        room = limit - len(picked)
        if room <= 0:
            break
        order = ([group[i * (len(group) - 1) // max(room - 1, 1)] for i in range(room)] if len(group) > room else [])
        for _score, t, why in order + group:
            if len(picked) >= limit:
                break
            if all(abs(t - p["time_s"]) >= 2.0 for p in picked):
                picked.append({"time_s": round(t, 3), "reason": why, "score": score})
    return sorted(picked, key=lambda p: p["time_s"])


def build(episode: str, title: str, *, video: dict | None, audio: dict | None, qc: dict | None,
          fixes: list[dict], duration_s: float, frames: int, tags: list[dict] | None = None,
          operator_fixes: list[dict] | None = None, source_rows: list[dict] | None = None,
          extra_rows: list[dict] | None = None, selection: dict | None = None) -> dict[str, Any]:
    rows = [_row(r["area"], r["check"], r["status"], r["detail"]) for r in source_rows or []]
    rows += (_video_rows(video) if video else [_row("Video", "video-quality", "FLAG", "stage has not run")])
    rows += (_audio_rows(audio) if audio else [_row("Audio", "audio-quality", "FLAG", "stage has not run")])
    rows += [_row(r["area"], r["check"], r["status"], r["detail"]) for r in extra_rows or []]
    rows += (_qc_rows(qc) if qc else [_row("Delivery", "QC gates", "FLAG", "qc-report has not run")])
    rows += _tag_rows(tags or [])
    for f in operator_fixes or []:
        src = {"dvd": "DVD frames (operator choice)", "interpolate": "redrawn from the LD frames either side",
               "ld-patch": "region copied from the neighboring LD frame", "leave": "left as captured"}.get(f["action"], f["action"])
        grain = (f"; grain {f['grain_ratio_vs_neighbour']} of the neighbor's" if "grain_ratio_vs_neighbour" in f else "")
        if f.get("method"):
            src += f" by {f['method']}"
        rows.append(_row("Automatic fixes" if f.get("automatic") else "Operator fixes", f"frames {f['first']}..{f['last']}", "FLAG" if f.get("grain_flag") else "NOTE",
                         f"{src}{' in ' + 'x'.join(map(str, f['rect'][2:])) + ' area' if f.get('rect') else ''}{grain}: "
                         f"{f.get('note', '')}"))
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in ("PASS", "NOTE", "FLAG", "FAIL")}
    verdict = "FAIL" if counts["FAIL"] else ("REVIEW" if counts["FLAG"] else "CLEAN")
    return {"schema": SCHEMA, "episode": episode, "title": title, "verdict": verdict, "counts": counts,
            "rows": rows, "moments": pick_moments(video, audio, qc, duration_s=duration_s, frames=frames,
                                                    selection=selection)}


def render_markdown(rep: dict) -> str:
    c = rep["counts"]
    lines = [f"# Quality report: {rep['episode']} {rep.get('title') or ''}".rstrip(), "",
             f"**Verdict: {rep['verdict']}**  (pass {c['PASS']}, note {c['NOTE']}, flag {c['FLAG']}, fail {c['FAIL']})", "",
             "| Area | Check | Status | Detail |", "|---|---|---|---|"]
    for r in rep["rows"]:
        lines.append(f"| {r['area']} | {r['check']} | {r['status']} | {str(r['detail']).replace('|', '/')} |")
    if rep["moments"]:
        lines += ["", "## Moments worth a look", ""]
        lines += [f"- {m['time_s']:.1f} s: {m['reason']}" for m in rep["moments"]]
    if rep.get("contact_sheet"):
        lines += ["", f"Contact sheet: {rep['contact_sheet']}"]
    return "\n".join(lines) + "\n"

"""Which frames of an episode wait for a person's look, and what a person has already said about them (ADR 0054).

Two kinds wait: frames the picture check flagged (what is left looks like a disc dropout) and frames a person had fixed,
which are to be seen as they came out. What was decided is kept in the manifest (``quality.frame_review``), so that nothing
is asked twice; it counts only for the picture it was said about (``basis``).
"""
from __future__ import annotations

from typing import Any

from fstk.quality.measure import in_picture

KEY = "quality.frame_review"
LEAVE = "leave"


def counts_the_picture_only(report: dict | None) -> bool:
    """The report says what lies in the rows that are cut off (CP334 on), so its likely dropouts are all in the picture."""
    return "cut_off" in ((report or {}).get("dropouts") or {})


def flagged(report: dict | None) -> list[dict[str, Any]]:
    """The frames with left-over spots that look like real disc dropouts, the plainest first: ``frame``, ``strength``,
    ``reason`` and ``rects`` (in the full picture)."""
    doc = report or {}
    crop, raster = (doc.get("geometry") or {}).get("crop"), doc.get("raster") or (0, 0)
    out: dict[int, dict[str, Any]] = {}
    for r in (doc.get("dropouts") or {}).get("residual") or []:
        if not r.get("strength"):
            continue
        box = tuple(int(r[k]) for k in ("x", "y", "w", "h")) if "x" in r else None
        if box and crop and raster[0] and not in_picture(*box, crop, *raster):
            continue
        row = out.setdefault(int(r["frame"]), {"frame": int(r["frame"]), "strength": 0.0, "reason": "", "rects": []})
        if box:
            row["rects"].append(box)
        if float(r["strength"]) > row["strength"]:
            row.update(strength=float(r["strength"]), reason=str(r.get("reason") or ""))
    return sorted(out.values(), key=lambda r: (-r["strength"], r["frame"]))


def basis(m) -> str:
    """What the frame numbers count: another master or another trim makes them other frames."""
    master = m.artifact("stack_master") or {}
    return f"{master.get('name') or master.get('path') or ''}|{m.get('video.head_trim')}|{m.get('video.frames')}"


def fix_key(fix: dict) -> list:
    """One fix without its note: the same frames replaced the same way."""
    rect = fix.get("rect")
    return [int(fix["first"]), int(fix["last"]), str(fix.get("action") or ""), [int(v) for v in rect] if rect else None,
            fix.get("src"), *([int(fix["dvd_frame"])] if fix.get("dvd_frame") is not None else [])]


def said(m) -> dict[str, list]:
    """``frames`` that were looked at, ``fixes`` that were accepted and the ``spots`` that were marked in frames made again
    since ([frame, [rectangles]]), for this picture."""
    doc = m.get(KEY) or {}
    if doc.get("of") != basis(m):
        return {"frames": [], "fixes": [], "spots": []}
    return {"frames": [int(n) for n in doc.get("frames") or []], "fixes": [list(k) for k in doc.get("fixes") or []],
            "spots": [[int(n), [list(map(int, r)) for r in rects]] for n, rects in doc.get("spots") or []]}


def new_fixes(m) -> list[dict]:
    """The person's fixes that nobody has accepted as they came out. "Leave as captured" makes nothing to look at."""
    known = said(m)["fixes"]
    return [f for f in m.get("video.manual_fixes") or [] if f.get("action") != LEAVE and fix_key(f) not in known]


def waiting(m, report: dict | None) -> tuple[list[dict], list[dict]]:
    """(flagged frames nobody has looked at, fixes nobody has looked at). A flagged frame inside a fix is seen with it."""
    fixes = m.get("video.manual_fixes") or []
    seen = set(said(m)["frames"])
    frames = [r for r in flagged(report) if r["frame"] not in seen
              and not any(int(f["first"]) <= r["frame"] <= int(f["last"]) for f in fixes)]
    return frames, new_fixes(m)


def spots_in(report: dict | None, fixes: list[dict]) -> dict[int, list]:
    """Where the frames of these fixes were marked, so that the new frames can be shown there."""
    return {r["frame"]: [list(x) for x in r["rects"]] for r in flagged(report) if r["rects"]
            and any(int(f["first"]) <= r["frame"] <= int(f["last"]) for f in fixes)}


def remember(m, *, frames=(), fixes=(), spots: dict[int, list] | None = None) -> dict[str, Any]:
    """The value of ``quality.frame_review`` with these added."""
    old = said(m)
    kept = old["fixes"] + [k for k in map(fix_key, fixes) if k not in old["fixes"]]
    return {"of": basis(m), "frames": sorted({*old["frames"], *(int(n) for n in frames)}), "fixes": kept,
            "spots": sorted([n, rects] for n, rects in ({n: r for n, r in old["spots"]} | (spots or {})).items())}


def summary(frames: list[dict], fixes: list[dict]) -> str:
    """What there is to look at, in one sentence."""
    parts = []
    if fixes:
        n = sum(int(f["last"]) - int(f["first"]) + 1 for f in fixes)
        parts.append(f"{n} frame{'s' if n != 1 else ''} you had made again")
    if frames:
        parts.append(f"{len(frames)} frame{'s' if len(frames) != 1 else ''} that may be damaged")
    return ("To look at: " + " and ".join(parts) + ".") if parts else "Nothing to look at."

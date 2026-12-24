"""One capture's frame map, measured by Orc's refresh and kept for ``stack-reference`` (ADR 0032).

A capture's frame map depends on that capture alone, not on which one is the reference (2026-12-03). It is measured in
a project of one TBC source and one frame map, whose nodes are the very nodes the stack project gives that capture. The
store (``stack/scratch/frame-maps``) holds one file per capture; an entry counts only while the TBC and its JSON are
the same size and age as when it was measured, by the same Orc, for the same video system.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from fstk.core.errors import ArtifactError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json, read_json
from fstk.core.timeutil import utc_now_iso
from fstk.tools.orc_project import build_single_project, bundled_template, frame_map_ranges, map_frame_count

LOG = logging.getLogger("fstk.stack")
SCHEMA = "fstk-frame-map-v1"
_TOKENS = re.compile(r"(?:\d+-\d+|\d+|PAD_\d+)(?:,(?:\d+-\d+|\d+|PAD_\d+))*")


def store(ctx) -> Path:
    return ctx.root("stack") / "scratch" / "frame-maps"


def _entry(ctx, tbc: Path) -> Path:
    return store(ctx) / (re.sub(r"[^A-Za-z0-9._-]+", "_", tbc.name) + ".json")


def _orc(ctx) -> str:
    orc = ctx.tool("orc")
    return str(orc.version()) if hasattr(orc, "version") else "unknown"


def _made_from(ctx, tbc: Path, system: str | None) -> dict:
    a, b = tbc.stat(), Path(str(tbc) + ".json").stat()
    return {"tbc": [tbc.name, a.st_size, a.st_mtime_ns], "json": [b.st_size, b.st_mtime_ns],
            "system": (system or "NTSC").upper(), "orc": _orc(ctx)}


def system_of(tbc: Path) -> str | None:
    from fstk.media.rates import system_from_json

    return system_from_json(Path(str(tbc) + ".json"))


def load(ctx, tbc: Path, system: str | None) -> str | None:
    """The saved frame map of this very file, or None."""
    path = _entry(ctx, tbc)
    try:
        doc = read_json(path) if path.is_file() else {}
        if doc.get("schema") == SCHEMA and doc.get("made_from") == _made_from(ctx, tbc, system) \
                and _TOKENS.fullmatch(str(doc.get("ranges") or "")):
            return str(doc["ranges"])
    except (OSError, ValueError) as exc:
        LOG.warning("frame map store: %s not used (%s)", path.name, exc)
    return None


def save(ctx, tbc: Path, system: str | None, ranges: str) -> None:
    path = _entry(ctx, tbc)
    path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(path, {"schema": SCHEMA, "made_from": _made_from(ctx, tbc, system), "ranges": ranges,
                             "utc": utc_now_iso()})


def measure(ctx, label: str, tbc: Path, system: str | None, *, cancel=None, on_progress=None) -> str:
    """Have Orc measure one capture's frame map, and keep it."""
    before = _made_from(ctx, tbc, system)
    project = store(ctx) / f"{_entry(ctx, tbc).stem}.orcprj"
    text = build_single_project(bundled_template(system), label, tbc, project.with_suffix(".unused.mkv"),
                                f"{ctx.episode.code} frame map {label}")
    atomic_write_bytes(project, text.encode("utf-8"))
    refreshed = ctx.tool("orc").refresh(project, log_name=f"orc-frame-map-{label}", cancel=cancel,
                                        on_progress=on_progress)
    report = refreshed.report or {}
    failed = [n for n in report.get("nodes") or [] if n.get("status") not in (None, "success")]
    if report.get("completed") is not True or report.get("saved") is not True or failed:
        raise ArtifactError(f"Orc's refresh of capture {label} alone did not complete"
                            + (f" ({failed[0].get('stage')}: {failed[0].get('status')})" if failed else ""))
    ranges = frame_map_ranges(project.read_text(encoding="utf-8")).get(label, "")
    if not _TOKENS.fullmatch(ranges) or map_frame_count(ranges) <= 0:
        raise ArtifactError(f"Orc's refresh gave no usable frame map for capture {label}")
    if _made_from(ctx, tbc, system) != before:
        raise ArtifactError(f"capture {label} changed while its frame map was measured")
    save(ctx, tbc, system, ranges)
    return ranges

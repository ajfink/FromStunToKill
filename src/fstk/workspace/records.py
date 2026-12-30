"""What was decided and measured for a finished episode, for other people to look things up in (ADR 0053).

One folder for each episode, ``episodes/<SERIES>/<CODE>/`` in the app's own folder, so it goes to GitHub with the code:

``episode.json``   the captures (name, size, checksum), the choices, every measured value and how each step ended
``*.json, *.tsv, *.md``  the reports of the timing, the trims, the DVD alignment, the frame and dropout fixes, sound and quality

Text only, no media, and nothing about the people or computers: folders become file names, and names of users and computers
are taken out. A record in which one is still found is not written at all. Written in developer mode when a delivery is
finished; a new one replaces the old. Clearing up an episode does not touch it.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import tempfile
from pathlib import Path

SCHEMA = "fstk-episode-record-v1"
#: report on file (without its time stamp) -> name in the record
REPORTS = {
    "archive-captures.json": "archive-captures.json", "capture-inventory.json": "capture-inventory.json",
    "capture-sidecars.json": "capture-sidecars.json", "stack-reference.json": "stack-reference.json",
    "stack-render.json": "stack-render.json", "efm-selection.json": "sound-selection.json", "dvd-probe.json": "dvd-probe.json",
    "dvd-alignment": "dvd-alignment.json", "dvd-ld-audio": "sound-timing.json", "retime-map": "dvd-retime-map.json",
    "video-trim": "video-trim.json", "cadence.json": "cadence.json", "film-video.json": "film-video.json",
    "frame-fixes": "frame-fixes.json", "manualfix": "manual-fixes.json", "quality-video": "quality-video.json",
    "quality-fixes": "dropout-fixes.tsv", "audio-quality": "quality-sound.json", "encode-final.json": "encode.json",
    "qc": "checks.md", "episode-quality": "quality.md",
}
SUFFIX = {"checks.md": ".md", "quality.md": ".md", "dropout-fixes.tsv": ".tsv"}
LARGEST = 3_000_000                 # bytes; a longer report is left out
LONG = 3000                         # characters; a longer value is in its report
#: who, where and when a file was touched: of no use to anyone else
DROP = {"by", "host", "device", "machine", "user", "actor", "selected_by", "evidence", "mtime_ns", "handoff", "from_device",
        "captures_released", "path_rewrites", "log", "logs", "log_path"}
_STAMP = re.compile(r"-(?:ds9|voy|[a-z0-9]+)-s\d+e\d+|-\d{8}[tT]\d{6,}[zZ]?|-[0-9a-f]{6}$")
_WINDOWS = re.compile(r"(?:\b[A-Za-z]:|\\\\[^\\/\s\"']+)(?:\\\\|[\\/])(?:[^\\/:*?\"<>|\r\n]+(?:\\\\|[\\/]))*([^\\/:*?\"<>|\r\n]*)")
_UNIX = re.compile(r"(?<![\w.:/])(?:~|/(?:Users|home|Volumes|mnt|media|private|root|run|srv|opt|tmp|var))/(?:[^/\r\n\"'<>|]+/)*([^/\r\n\"'<>|]*)")
_USER = "redacteduser"
_PERSON = re.compile(r"(?:<user>|[\w.+-]+)@([\w-]+(?:\.[\w-]+)*)")


def _names_in(doc, out: set[str]) -> None:
    """Users and computers named in ``user@computer`` marks."""
    if isinstance(doc, dict):
        for k, v in doc.items():
            if k in ("by", "selected_by", "actor") and isinstance(v, str) and (m := _PERSON.fullmatch(v.strip())):
                out.update((v.split("@")[0], m.group(1), m.group(1).removesuffix(".local")))
            _names_in(v, out)
    elif isinstance(doc, list):
        for v in doc:
            _names_in(v, out)


def _scrubber(names):
    """(a function that takes people, computers and folders out of a text, the pattern of what must not be left)."""
    words = sorted({n for n in names if n and len(n) > 3 and n not in ("<user>", "stage", "operator")}, key=len, reverse=True)
    known = re.compile("|".join(re.escape(w) for w in words), re.IGNORECASE) if words else None

    def scrub(text: str) -> str:
        text = text.replace("<user>", _USER)                        # a debug bundle has the user's name taken out already
        text = _UNIX.sub(lambda m: m.group(1), _WINDOWS.sub(lambda m: m.group(1), text))
        text = re.sub(r"(?<![/\w])" + _PERSON.pattern, "operator", text).replace(_USER, "operator")
        return known.sub("computer", text) if known else text
    return scrub, known


def _clean(doc, scrub):
    if isinstance(doc, dict):
        return {scrub(k): _clean(v, scrub) for k, v in doc.items() if k not in DROP}
    if isinstance(doc, list):
        return [_clean(v, scrub) for v in doc]
    return scrub(doc) if isinstance(doc, str) else doc


def _newest(folder: Path) -> dict[str, Path]:
    """Name in the record -> the newest report of that kind."""
    out: dict[str, Path] = {}
    for f in sorted(folder.iterdir()) if folder.is_dir() else []:
        if not f.is_file():
            continue
        stem, before = f.stem, None
        while stem != before:                                       # run names and time stamps, in whichever order
            before, stem = stem, _STAMP.sub("", stem)
        name = REPORTS.get(f.name) or REPORTS.get(stem)
        if name is None or f.suffix != SUFFIX.get(name, ".json"):
            continue
        if name not in out or f.name > out[name].name:
            out[name] = f
    return out


def _steps(folder: Path) -> list[dict]:
    """How each step of the newest preparation and delivery ended."""
    from datetime import datetime

    out = []
    for kind in ("intake", "delivery"):
        jobs = sorted((folder / "plans").glob(f"{kind}-*/state.json"))
        if not jobs:
            continue
        try:
            state = json.loads(jobs[-1].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for sid, st in (state.get("steps") or {}).items():
            row = {"job": kind, "step": sid, "stage": st.get("stage"), "status": st.get("status")}
            with contextlib.suppress(KeyError, TypeError, ValueError):
                took = datetime.fromisoformat(st["finished_utc"]) - datetime.fromisoformat(st["started_utc"])
                row["seconds"] = round(took.total_seconds())
            if st.get("result_note"):
                row["note"] = st["result_note"]
            out.append(row)
    return out


def write_record(episode_dir: str | Path, target: str | Path, *, names=(), app: str = "", when: str = "") -> list[str]:
    """Write the record of the episode whose data folder is ``episode_dir`` to the folder ``target``, in place of the one there.
    ``names``: users and computers to take out besides those found in the files. The names of the files written."""
    folder, target = Path(episode_dir), Path(target)
    manifest = json.loads((folder / "manifest" / "manifest.json").read_text(encoding="utf-8"))
    found = set(names)
    _names_in(manifest, found)
    scrub, known = _scrubber(found)
    values = {k: v.get("value") for k, v in (manifest.get("values") or {}).items() if isinstance(v, dict)}
    sources = manifest.get("sources") or {}
    captures = [{"label": c.get("label"), "files": {k: {x: f.get(x) for x in ("name", "bytes", "md5") if f.get(x) is not None}
                                                    for k, f in (c.get("files") or {}).items() if isinstance(f, dict)}}
                for c in sources.get("captures") or [] if isinstance(c, dict)]
    doc = {"schema": SCHEMA, "episode": manifest.get("identity"), "title": manifest.get("title"), "app": app, "written_utc": when,
           "source": {"archive_item": sources.get("archive_item"), "archive_url": sources.get("archive_url"), "captures": captures},
           "choices": {k: v for k, v in values.items() if k.startswith("mode.") or k in ("video.manual_fixes", "video.scene_fixes")},
           "measured": {k: v if len(json.dumps(v)) <= LONG else "see the reports" for k, v in values.items()
                        if not k.startswith("mode.")}, "steps": _steps(folder)}
    texts = {"episode.json": json.dumps(_clean(doc, scrub), indent=1, ensure_ascii=False, sort_keys=False) + "\n"}
    for name, path in _newest(folder / "reports").items():
        if path.stat().st_size > LARGEST:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if path.suffix == ".json":
            try:
                text = json.dumps(_clean(json.loads(text), scrub), separators=(",", ":"), ensure_ascii=False) + "\n"
            except ValueError:
                continue
        else:
            text = scrub(text)
        texts[name] = text
    for name, text in texts.items():
        if (known and known.search(text)) or "<user>" in text:
            raise ValueError(f"{name} still names a person or a computer; the record was not written")
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix=f".{target.name}-", dir=target.parent))
    try:
        for name, text in texts.items():
            (fresh / name).write_bytes(text.encode("utf-8"))
        target.mkdir(exist_ok=True)
        for name in texts:
            os.replace(fresh / name, target / name)
        for old in target.iterdir():                                # what the earlier run had and this one has not
            if old.is_file() and old.name not in texts and old.suffix in (".json", ".tsv", ".md"):
                old.unlink()
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    return sorted(texts)


def record_folder(root: Path, episode) -> Path:
    return Path(root) / "episodes" / str(episode.series) / str(episode.code)

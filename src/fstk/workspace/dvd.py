"""An episode's DVD reference: find candidate files, record the choice (or "no DVD") in the manifest.

Shared by the ``fstk episode dvd`` command and the DVD dialog in the app, so both record exactly the same thing.
"""
from __future__ import annotations

import os
import re
import time
from collections.abc import Callable
from pathlib import Path

from fstk.core.errors import FstkError

VIDEO_EXTENSIONS = frozenset({".mkv", ".mp4", ".m4v", ".mov", ".ts", ".m2ts", ".vob", ".iso"})
_SKIP = 5000                  # a runaway search of a huge share stops listing here
#: DVD rips sit a few folders down (show / season / disc); deeper is someone else's tree
MAX_DEPTH = 6
#: folders never searched: backups and app bundles hold huge numbers of files and never a DVD rip (Minty
#: 2026-12-21: a search of a Time Capsule share froze the DVD window for a minute)
SKIP_DIRS = frozenset(n.casefold() for n in (
    "Backups.backupdb", "$RECYCLE.BIN", "System Volume Information", "lost+found", "node_modules",
    "@eaDir", "#recycle", "Recycled", "RECYCLER", "Photos Library.photoslibrary"))
SKIP_SUFFIXES = (".sparsebundle", ".backupbundle", ".photoslibrary", ".app", ".bundle", ".fcpbundle",
                 ".tmbackup", ".dmg", ".pkg")


def _skip_dir(name: str) -> bool:
    low = name.casefold()
    return name.startswith(".") or low in SKIP_DIRS or low.endswith(SKIP_SUFFIXES)


_CODES = re.compile(r"s(\d{1,2})\s*e(\d{1,3})(?:\s*-\s*e?(\d{1,3}))?", re.IGNORECASE)


def names_episode(name: str, code: str) -> bool:
    """The file name carries this episode's code, alone ("S01E03") or in a range of a file holding several
    ("Deep Space 9 - S01E01-2 - Emissary.mkv" holds S01E01 and S01E02; also "S01E01-E02")."""
    want = _CODES.fullmatch(code.replace(" ", ""))
    if want is None:
        return code.casefold() in name.casefold()
    season, ep = int(want.group(1)), int(want.group(2))
    for m in _CODES.finditer(name):
        first = int(m.group(2))
        last = int(m.group(3)) if m.group(3) else first
        if int(m.group(1)) == season and first <= ep <= max(first, last):
            return True
    return False


class SearchResult(list):
    """``find_dvd``'s files, plus how the search went: ``folders`` looked in, ``stopped`` ("" when complete, else
    why it stopped early: canceled, the time limit, too many files)."""

    folders: int = 0
    stopped: str = ""


def find_dvd(dvd_root: Path, code: str, *, any_video: bool = False, max_depth: int = MAX_DEPTH,
             time_limit_s: float | None = None, cancel: Callable[[], bool] | None = None,
             on_progress: Callable[[int, int], None] | None = None) -> SearchResult:
    """Video files under ``dvd_root`` whose name carries the episode code (S01E20), case-insensitive.

    ``any_video`` lists every video file instead (to pick one whose name does not carry the code). Walks at most
    ``max_depth`` folders down, never into hidden folders, backups or app bundles (``SKIP_DIRS``,
    ``SKIP_SUFFIXES``), never follows links, and stops when ``cancel()`` says so or after ``time_limit_s``;
    ``on_progress(folders, files found)`` is called as it goes. A folder that cannot be read is passed over.
    """
    result = SearchResult()
    started = time.monotonic()
    try:
        if not dvd_root.is_dir():
            return result
    except OSError:
        return result
    stack: list[tuple[str, int]] = [(str(dvd_root), 0)]
    while stack:
        if cancel is not None and cancel():
            result.stopped = "canceled"
            break
        if time_limit_s is not None and time.monotonic() - started >= time_limit_s:
            result.stopped = f"stopped after {time_limit_s:.0f} s"
            break
        folder, depth = stack.pop()
        result.folders += 1
        try:
            with os.scandir(folder) as entries:
                for e in entries:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if depth < max_depth and not _skip_dir(e.name):
                                stack.append((e.path, depth + 1))
                        elif os.path.splitext(e.name)[1].lower() in VIDEO_EXTENSIONS \
                                and (any_video or names_episode(e.name, code)) and e.is_file():
                            result.append(Path(e.path))
                    except OSError:
                        continue
        except OSError:
            continue
        if on_progress is not None:
            on_progress(result.folders, len(result))
        if len(result) >= _SKIP:
            result.stopped = f"stopped at {_SKIP} files"
            break
    result.sort()
    return result


def dvd_status(manifest) -> dict:
    """What is recorded: ``state`` is "set" (a file), "unfiled" (marked available, e.g. by a v38 import, but no
    file recorded), "none" (the owner said there is no DVD) or "unset"."""
    available = manifest.get("mode.dvd_reference_available")
    art = manifest.artifact("dvd") if available else None
    path = (art or {}).get("path") if isinstance(art, dict) else None
    if available is True:
        return {"state": "set", "path": path} if path else {"state": "unfiled", "path": ""}
    return {"state": "none" if available is False else "unset", "path": ""}


NO_DVD_APPROVAL = "the person's recorded no-DVD choice is the approval of the LaserDisc-only route"


def approve_no_dvd(store, actor: str, *, chosen: bool = False) -> bool:
    """The no-DVD route needs ``mode.no_dvd_proceed_approved`` (v38's explicit approval). The person's choice of "no
    DVD" (Episode › Choose DVD…, Run without a DVD, Run to delivery's question, the picker's box, ``episode dvd
    --none``) *is* that approval; until CP185 only the DVD flag was recorded, so the route stopped at video-trim
    (Legion 2026-12-10, S04E15). Records it when the episode has no DVD and it was never recorded (``chosen``: the
    person has just chosen "no DVD", so also over an explicit false); True if it wrote."""
    m = store.load()
    if m.get("mode.dvd_reference_available") is not False or m.get("mode.no_dvd_proceed_approved") is True:
        return False
    if not chosen and m.is_set("mode.no_dvd_proceed_approved"):
        return False                                     # explicitly not approved: left to the person
    with store.transaction(by=actor, reason="no-DVD route approved (the recorded no-DVD choice)") as m:
        m.set("mode.no_dvd_proceed_approved", True, by=actor, note=NO_DVD_APPROVAL)
    return True


def record_dvd(store, actor: str, file: str | Path | None) -> str | None:
    """Record the DVD file, or ``None`` for "this episode has no DVD (LD-only route)", which also approves that route.
    Returns the path or None."""
    current = dvd_status(store.load())
    if file is None:
        if current["state"] != "none":
            with store.transaction(by=actor, reason="operator: no DVD reference for this episode") as m:
                m.set("mode.dvd_reference_available", False, by=actor, note="operator: no DVD")
            _forget_copy(store, actor)
        approve_no_dvd(store, actor, chosen=True)        # already recorded: only the missing approval, if any
        return None
    dvd = Path(file).absolute()
    if not dvd.is_file():
        raise FstkError(f"DVD file not found: {dvd}")
    from .dvdcopy import original_of

    if current["state"] == "set" and (str(dvd) == current["path"] or (
            str(dvd) == original_of(store.load()) and Path(current["path"]).is_file())):
        return current["path"]                           # the same DVD, or the one this episode has a copy of
    with store.transaction(by=actor, reason=f"operator: DVD reference {dvd.name}") as m:
        m.set_artifact("dvd", path=str(dvd))
        m.set("mode.dvd_reference_available", True, by=actor, note=f"operator: {dvd}")
        if m.get("mode.no_dvd_proceed_approved") is True:     # the LD-only approval no longer applies
            m.set("mode.no_dvd_proceed_approved", False, by=actor, note=f"a DVD was chosen: {dvd.name}")
    _forget_copy(store, actor)
    return str(dvd)


def _forget_copy(store, actor: str) -> None:
    from .dvdcopy import forget

    forget(store, actor=actor, reason="the copied DVD is no longer this episode's")

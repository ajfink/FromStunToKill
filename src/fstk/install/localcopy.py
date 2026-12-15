"""Running the app from a copy on this machine (2026-12-12).

Mac 2026-12-12: the app ran straight from the share (``/Volumes/Swap Folder/FromStunToKill``). When the SMB mount went
stale overnight its own code was out of reach: 152 restarts onto an update failed, and any part of the app loaded
later would have failed mid-run. With the local copy on, the launcher (``tools/fstk_launch.py``) copies the app into
this machine's own folder and runs it from there, refreshing the copy from the share whenever the share can be read.

The running app is told where its source is (``FSTK_SOURCE_ROOT``): it watches *that* folder for updates, and a
restart goes back through the launcher, which refreshes the copy first. The setting lives with the launcher's own
files (``launch.json`` in the per-machine folder), never in the profile or the app folder.
"""
from __future__ import annotations

import contextlib
import json
import os
import platform
from pathlib import Path

from fstk.build import ROOT

SETTINGS = "launch.json"
COPY_ERROR = "local-copy-error.json"           # written by tools/fstk_launch.note_refresh


def machine_dir() -> Path:
    """The launcher's per-machine folder (the same rule as ``tools/fstk_launch.machine_dir``)."""
    home = Path.home()
    system = platform.system()
    if system == "Windows":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "fstk"
    if system == "Darwin":
        return home / "Library" / "Application Support" / "FromStunToKill"
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "fstk"


def source_root() -> Path | None:
    """The app folder this copy was made from, when the app runs from a local copy; else None."""
    value = os.environ.get("FSTK_SOURCE_ROOT")
    return Path(value) if value else None


def watched_root() -> Path:
    """The folder whose files say whether a newer version is ready: the source of a local copy, else the app's."""
    return source_root() or ROOT


def readable(root: Path) -> bool:
    try:
        return (root / "src" / "fstk" / "__init__.py").is_file()
    except OSError:
        return False


def launcher() -> Path:
    """The launcher of the code that runs now (a restart from a local copy goes through it to refresh the copy)."""
    return ROOT / "tools" / "fstk_launch.py"


def settings() -> dict:
    with contextlib.suppress(OSError, ValueError):
        doc = json.loads((machine_dir() / SETTINGS).read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    return {}


def refresh_error() -> dict | None:
    """The launcher's last failed refresh of the local copy ({'build', 'error', 'utc'}), if one is recorded."""
    with contextlib.suppress(OSError, ValueError):
        doc = json.loads((machine_dir() / COPY_ERROR).read_text(encoding="utf-8"))
        if isinstance(doc, dict):
            return doc
    return None


def enabled() -> bool:
    return bool(settings().get("local_copy"))


def set_enabled(on: bool) -> dict:
    """Turn the local copy on or off for the next start. The source is the app folder this window came from."""
    doc = settings()
    doc["local_copy"] = bool(on)
    if on:
        doc["source"] = str(watched_root())
    machine_dir().mkdir(parents=True, exist_ok=True)
    tmp = machine_dir() / (SETTINGS + ".partial")
    tmp.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    tmp.replace(machine_dir() / SETTINGS)
    return doc


TOOLTIP = ("Only useful when the app itself runs from a shared network folder (for example the Mac's SMB share), "
           "which most people don't do: leave it off when the app is installed on this computer. When on, the app "
           "runs from a copy on this computer instead of straight from the network folder, so it keeps running when "
           "the share drops now and then; the copy is refreshed from the app folder at each start whenever that "
           "folder can be read. Updates in the app folder are still noticed, and a restart copies them in. Takes "
           "effect the next time the app starts.")

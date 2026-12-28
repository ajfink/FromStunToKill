"""An episode whose own Archive item does not hold its captures, made from the uploader's ready-made stack.

``DS9-S03E04-LaserDisc-Copies`` holds S02E04's captures (``integrity.py``), so nothing of S03E04 "Equilibrium" could be
downloaded. The uploader's season items (``DS9-S03-LaserDisc-1-of-3``) hold one stacked TBC of every episode, S03E04's
too. It runs through the app as one capture. Only an episode without captures of its own uses it: fstk's own stacks are
made from the captures (owner, 2026-12-12).

Two things differ from a capture:

* **Names.** ``…-Equilibrium-v2.tbc`` lies beside ``…-Equilibrium.efm``. The app finds a capture's sound by its name, so
  the files are saved here as ``…-Equilibrium-ST1.*``; ``RemoteFile.remote`` keeps the Archive's name.
* **The sound is of one of the captures, not of the stack.** In 164 of the uploader's 166 stacks the EFM is byte for
  byte one capture's. On three measured (2026-12-28) that capture begins 10 or 20 fields before the stack's picture, or
  12 after it; S03E04's EFM is 14 fields longer than its picture. Against a DVD the start is measured
  (``dvd-ld-audio``). Without one it would be a guess, and ``dvd-free-audio`` refuses S03E04: the lengths differ by more
  than its 2 frames.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import PurePosixPath

from .archive import classify_upload

#: the label of a ready-made stack among an episode's captures
LABEL = "ST1"
_VERSION = re.compile(r"^(?P<stem>.+?)(?:-v(?P<version>\d+))?$", re.IGNORECASE)

NOTE = ("Ready-made stack: this episode's own captures are not on the Archive (its item holds {foreign}'s by mistake), so "
        "the uploader's finished stack of several discs is used. The app has nothing to combine and treats it as one "
        "capture")
DVD_NOTE = ("Needs the DVD: a ready-made stack's sound starts at a slightly different moment than its picture, and the "
            "app measures by how much against the DVD")


def is_stack_item(identifier: str) -> bool:
    """``DS9-S03-LaserDisc-1-of-3``: an item of the uploader's stacks, many episodes in one."""
    return classify_upload(identifier or "")["kind"] == "season-stack"


def local_names(names: Iterable[str], series: str, code: str) -> dict[str, str]:
    """The files of one episode's stack: {name on the Archive: name here}; {} when there is no TBC with its sidecar.
    Of several versions (``-v2``) the newest."""
    names = list(names)
    mine = {n.casefold(): n for n in names
            if PurePosixPath(n).name == n and n.casefold().startswith(f"{series}-{code}-".casefold())}
    found = []
    for low, name in mine.items():
        if low.endswith(".tbc") and f"{low}.json" in mine:
            m = _VERSION.match(name[:-4])
            found.append((int(m["version"] or 1), m["stem"], name))
    if not found:
        return {}
    _, stem, tbc = max(found)
    out = {tbc: f"{stem}-{LABEL}.tbc", mine[f"{tbc}.json".casefold()]: f"{stem}-{LABEL}.tbc.json"}
    for sound in (f"{tbc[:-4]}.efm", f"{stem}.efm", f"{tbc[:-4]}.efm.7z", f"{stem}.efm.7z"):
        if sound.casefold() in mine:
            out[mine[sound.casefold()]] = f"{stem}-{LABEL}{sound[sound.casefold().rindex('.efm'):]}"
            break
    return out


def find(catalog: dict, series: str, season: int, episode: int) -> tuple[dict, dict[str, str]] | None:
    """The catalog's season item with a stack of this episode, and its files as ``local_names``; None without one."""
    code = f"S{season:02d}E{episode:02d}"
    for section in catalog.get("children", []):
        for item in section.get("items", []):
            if (item.get("category"), item.get("series"), item.get("season")) == ("season-stack", series, season):
                names = local_names((str(f.get("name", "")) for f in item.get("files", [])), series, code)
                if names:
                    return item, names
    return None


def selection(client, identifier: str, episode):
    """The item's files to download for ``episode``: all of an episode's own item, and of an item of ready-made stacks
    only this episode's, under the names they get here."""
    if not is_stack_item(identifier):
        return client.selection(identifier)
    from dataclasses import replace

    from fstk.core.errors import GateError

    prefix = f"{episode.series}-{episode.code}-".casefold()
    sel = client.selection(identifier, keep=lambda name: name.casefold().startswith(prefix))
    names = local_names((f.name for f in sel.files), episode.series, episode.code)
    if not names:
        raise GateError(f"the Archive item {identifier} has no stack of {episode} with its .tbc.json; nothing was "
                        "downloaded")
    files = [replace(f, name=names[f.name], remote=f.name) for f in sel.files if f.name in names]
    return replace(sel, files=tuple(sorted(files, key=lambda f: f.name)))

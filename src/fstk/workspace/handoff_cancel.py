"""Canceling a hand-off (ADR 0040; owner 2026-12-24: "We need a mechanism for cancelling handoffs").

Until the other computer has confirmed that every file is there, the sender still has everything, so a hand-off can be
undone without losing anything. Three cases:

* nobody has taken it over: ``SharedTree.reclaim``, at once;
* it is taken over: the sender writes ``handoff-cancel.json`` in its own shared folder and rings. The receiver deletes what
  it received, answers with a decline that says ``gave_back``, and the sender takes the episode back. A receiver that has
  begun to work on it answers no (``handoff-cancel-refused.json``): that work is given up only by somebody there;
* the receiver itself gives it back: the same, without the request.

A receiver that does not answer can be passed over (``reclaim(force=True)``). It finds the request when it runs again and
clears its side then. Nothing can have started there meanwhile when the files came from here: they never got complete.

Each machine writes only in its own shared folder. The receiver deletes nothing unless the sender's own status says at that
moment that the sender still has the episode.
"""
from __future__ import annotations

import contextlib
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fstk.core.errors import FstkError
from fstk.core.fsio import atomic_write_json, read_json
from fstk.core.identity import EpisodeId
from fstk.core.timeutil import utc_now_iso
from fstk.manifest.store import ManifestStore

from .shared import ADOPTED_MARKER, HANDOFF_MARKER, SENT_FILE, SharedError, SharedTree, frozen_marker

REFUSED_FILE = "handoff-cancel-refused.json"
STAY_FILE = "stay-here.json"
#: a received file's own time may be this much before the takeover's (another drive's clock)
CLOCK_SLACK_S = 5.0

GIVEN, REFUSED, WAITING = "given", "refused", "waiting"


def _read(path: Path) -> dict:
    with contextlib.suppress(OSError, ValueError, FstkError):
        doc = read_json(path) if path.is_file() else {}
        return doc if isinstance(doc, dict) else {}
    return {}


# ------------------------------------------------------------------ not sent by itself again
def stays_here(profile, episode: EpisodeId) -> bool:
    return (profile.episode_state_dir(episode) / STAY_FILE).is_file()


def keep_here(profile, episode: EpisodeId, on: bool, *, by: str = "") -> None:
    """``on``: automatic sending passes this episode over from now on. A hand-off by hand ends that."""
    path = profile.episode_state_dir(episode) / STAY_FILE
    if on:
        atomic_write_json(path, {"schema": "fstk-stay-here-v1", "by": by, "utc": utc_now_iso()})
    else:
        path.unlink(missing_ok=True)


# ------------------------------------------------------------------ sender
def cancel(tree: SharedTree, episode: EpisodeId, *, actor: str) -> tuple[str, list[EpisodeId]]:
    """("back", the episodes): it is here again. ("asked", …): the other computer took it over and is asked for it."""
    record = tree.handoff_record(episode)
    if record is None:
        raise SharedError(f"{episode} is not handed off from this computer")
    parts = tree.handed_with(episode)
    records = {ep: tree.handoff_record(ep) for ep in parts}
    if all(tree.received(ep, rec) for ep, rec in records.items()):
        raise SharedError(f"{record['to']} has every file of {' and '.join(map(str, parts))} already, and this computer's "
                          "copy is being removed. Cancel is no longer possible: hand it back from there")
    if not any(tree.adopted_by(ep) for ep in parts):
        return "back", tree.reclaim(episode, actor=actor)
    for ep, rec in records.items():
        atomic_write_json(frozen_marker(tree.profile, ep), {**rec, "cancel": {"by": actor, "utc": utc_now_iso()}})
        tree.write_cancel(ep, rec, actor=actor)
    tree.ring(str(record["to"]), why="handoff-cancel", episode=episode)
    return "asked", parts


def pending(tree: SharedTree) -> list[dict[str, Any]]:
    """The cancels this machine asked for that are still open, one per hand-off: ``episodes``, ``to``, ``state`` (given,
    refused or waiting), ``why``, ``age_s``."""
    out, seen = [], set()
    for marker in sorted((tree.profile.data_root / "episodes").glob(f"*/*/{HANDOFF_MARKER}")):
        with contextlib.suppress(OSError, ValueError, FstkError):
            ep = EpisodeId.parse(f"{marker.parent.parent.name}:{marker.parent.name}")
            rec = tree.handoff_record(ep)
            if ep in seen or not rec or not rec.get("cancel"):
                continue
            parts = tree.handed_with(ep)
            seen.update(parts)
            to, given, refusal = str(rec["to"]), [], {}
            for part in parts:
                r = tree.handoff_record(part) or {}
                given.append(bool(tree.declined(part, tree.device, r, by=to)))
                no = _read(tree.episode_dir(to, part) / REFUSED_FILE)
                if no.get("from") == tree.device and no.get("handoff_utc") == r.get("utc") \
                        and no.get("cancel_utc") == tree.cancel_of(tree.device, part).get("utc"):
                    refusal = no
            age = (datetime.now(UTC) - datetime.fromisoformat(rec["cancel"]["utc"])).total_seconds()
            out.append({"episodes": [str(p) for p in parts], "to": to, "auto": rec.get("auto") is not None,
                        "state": GIVEN if all(given) else REFUSED if refusal else WAITING,
                        "why": str(refusal.get("why") or ""), "age_s": age})
    return out


def withdraw(tree: SharedTree, episode: EpisodeId) -> list[EpisodeId]:
    """The other computer said no: the hand-off stands as before."""
    parts = tree.handed_with(episode)
    for ep in parts:
        rec = dict(tree.handoff_record(ep) or {})
        rec.pop("cancel", None)
        atomic_write_json(frozen_marker(tree.profile, ep), rec)
        tree.drop_cancel(ep)
    return parts


# ------------------------------------------------------------------ receiver
def requests(tree: SharedTree) -> list[dict[str, Any]]:
    """Hand-offs other machines want back from this one, not answered yet: ``episodes``, ``from``, ``cancels`` (episode →
    the request), ``taken`` (those taken over here), ``taken_back`` (the sender did not wait: it has them again)."""
    groups: dict[tuple, dict] = {}
    for source in tree.peers():
        with contextlib.suppress(OSError):
            for path in sorted((tree.folder_of(source) / "episodes").glob("*/*/handoff-cancel.json")):
                with contextlib.suppress(OSError, ValueError, FstkError):
                    ep = EpisodeId.parse(f"{path.parent.parent.name}:{path.parent.name}")
                    c = _read(path)
                    if c.get("to") != tree.device or tree.declined(ep, source, {"utc": c.get("handoff_utc")}):
                        continue
                    if _read(tree.own_episode_dir(ep) / REFUSED_FILE).get("cancel_utc") == c.get("utc"):
                        continue
                    taken = taken_from(tree, ep, source, c)
                    offered = _standing(tree, ep, source, c.get("handoff_utc"))
                    if not taken and not offered:
                        continue                                   # it is back there already and never came here
                    key = (source, *(c.get("parts") or [str(ep)]))
                    g = groups.setdefault(key, {"episodes": [], "from": source, "cancels": {}, "taken": [],
                                                "taken_back": not offered})
                    g["episodes"].append(str(ep))
                    g["cancels"][str(ep)] = c
                    if taken:
                        g["taken"].append(str(ep))
    return list(groups.values())


def taken_from(tree: SharedTree, episode: EpisodeId, source: str, handoff: dict) -> bool:
    """This machine's episode came from that very hand-off (``handoff_utc`` and ``snapshot`` of it)."""
    frm = _read(tree.profile.episode_state_dir(episode) / ADOPTED_MARKER).get("from") or {}
    if frm.get("device") != source or frm.get("fork"):
        return False
    if frm.get("handoff_utc"):
        return frm["handoff_utc"] == handoff.get("handoff_utc")
    return frm.get("snapshot") == handoff.get("snapshot")           # taken over by an app before CP312


def _standing(tree: SharedTree, episode: EpisodeId, source: str, handoff_utc: str | None) -> dict:
    """The sender's own record of that hand-off while it stands ({} = not any more)."""
    status = _read(tree.episode_dir(source, episode) / "status.json")
    h = status.get("handoff") or {}
    return h if status.get("state") == "handed-off" and h.get("to") == tree.device and h.get("utc") == handoff_utc else {}


def unfinished_from(profile, episode: EpisodeId) -> dict[str, Any]:
    """Where this taken-over episode came from, while the sender was not told that every file is here ({} = it was, or it
    was not taken over). From this machine's own records: the shared folder is not read."""
    state = profile.episode_state_dir(episode)
    frm = _read(state / ADOPTED_MARKER).get("from") or {}
    if not frm.get("device") or frm.get("fork") or _read(state / SENT_FILE).get("snapshot") == frm.get("snapshot"):
        return {}
    return frm


def came_from(tree: SharedTree, episode: EpisodeId) -> dict[str, Any]:
    """{"from", "handoff"} while this taken-over episode can still be given back ({} = it cannot): the sender has its copy
    until it is told that every file is here."""
    frm = unfinished_from(tree.profile, episode)
    source = str(frm.get("device") or "")
    if not source:
        return {}
    status = _read(tree.episode_dir(source, episode) / "status.json")
    h = status.get("handoff") or {}
    if status.get("state") != "handed-off" or h.get("to") != tree.device or h.get("snapshot") != frm.get("snapshot") \
            or frm.get("handoff_utc") not in (None, h.get("utc")):
        c = tree.cancel_of(source, episode)                    # taken back there without waiting for this computer
        if status.get("state") == "active" and c.get("to") == tree.device and taken_from(tree, episode, source, c):
            return {"from": source, "handoff": {"utc": c.get("handoff_utc"), "snapshot": c.get("snapshot")}}
        return {}
    return {"from": source, "handoff": h}


def offered(tree: SharedTree, episode: EpisodeId, source: str) -> dict[str, Any]:
    """The standing hand-off of an episode to this machine that was not taken over ({} = none): the other part of a
    two-part story may still be on its way when the first is given back."""
    status = _read(tree.episode_dir(source, episode) / "status.json")
    h = status.get("handoff") or {}
    return h if status.get("state") == "handed-off" and h.get("to") == tree.device else {}


def sender_has_it(tree: SharedTree, episode: EpisodeId, source: str, handoff_utc: str | None) -> bool:
    """Asked right before anything is deleted here: the hand-off stands (the sender keeps its copy while it does), or the
    sender took the episode back without waiting."""
    if _standing(tree, episode, source, handoff_utc):
        return True
    c = tree.cancel_of(source, episode)
    status = _read(tree.episode_dir(source, episode) / "status.json")
    return c.get("handoff_utc") == handoff_utc and status.get("state") in ("active", "handed-off")


def refuse(tree: SharedTree, episode: EpisodeId, *, source: str, request: dict, why: str, actor: str) -> None:
    folder = tree.own_episode_dir(episode)
    folder.mkdir(parents=True, exist_ok=True)
    atomic_write_json(folder / REFUSED_FILE, {
        "schema": "fstk-handoff-cancel-refused-v1", "episode": str(episode), "from": source, "why": why, "by": actor,
        "handoff_utc": request.get("handoff_utc"), "cancel_utc": request.get("utc"), "utc": utc_now_iso()})
    tree.ring(source, why="handoff-cancel-refused", episode=episode)


def _same(a: Path, b: Path) -> bool:
    try:
        return a.resolve(strict=False) == b.resolve(strict=False) or (a.exists() and b.exists() and os.path.samefile(a, b))
    except OSError:
        return True                                            # cannot tell: treated as the sender's, never deleted


def received_files(tree: SharedTree, episode: EpisodeId) -> tuple[list[Path], list[Path]]:
    """(files to delete, files kept) when a taken-over episode is given back. To delete: what was brought over (not here at
    the takeover) and what the work here made in the episode's working folders since. Kept: everything that was here
    before, and any file that is, or may be, the sender's own on a disk both reach (ADR 0041)."""
    from .media_transfer import OwnCopies, is_own
    from .removal import plan_removal

    state = tree.profile.episode_state_dir(episode)
    marker = state / ADOPTED_MARKER
    doc, copies = _read(marker), OwnCopies(state)
    brought = {r.get("artifact"): r for r in _read(state / "media.json").get("media") or []}
    since = datetime.fromisoformat(doc["utc"]).timestamp() - CLOCK_SLACK_S
    delete: dict[str, Path] = {}
    keep: list[Path] = []
    theirs = [Path(p) for r in doc.get("media") or [] if r.get("reachable")
              and (p := tree.pmap.decode_path(str(r["reachable"])))]
    for r in doc.get("media") or []:
        if not r.get("local_path"):
            continue
        own = Path(r["local_path"])
        wrote = copies.wrote(own) or is_own(brought.get(r.get("artifact")) or {})
        if r.get("status") != "missing" or not wrote:           # it was here before, or not written by this app
            if own.is_file():
                keep.append(own)
            continue
        for path in (own, own.with_name(own.name + ".partial")):
            if path.is_file() and not any(_same(path, t) for t in theirs):
                delete[str(path)] = path
    for item in plan_removal(tree.profile, episode).files:
        for path in sorted(p for p in item.path.rglob("*") if p.is_file() or p.is_symlink()):
            if str(path) in delete or path in keep:
                continue
            old = path.lstat().st_mtime < since or ".set-aside-" in path.name
            if old or any(_same(path, t) for t in theirs):
                keep.append(path)
            else:
                delete[str(path)] = path
    return list(delete.values()), keep


def give_back(tree: SharedTree, episode: EpisodeId, *, source: str, handoff: dict, actor: str, why: str = "") -> dict:
    """Delete what this machine received and made of the episode, then tell the sender. ``handoff``: its ``utc`` and
    ``snapshot``. Raises before anything is deleted when the sender does not have the episode any more."""
    from .removal import _delete, _left_behind, _retry, plan_removal, remove_episode, running_jobs
    from .verified import RECORD

    if not sender_has_it(tree, episode, source, handoff.get("utc")):
        raise SharedError(f"{source} does not say that it still has {episode}, so nothing was deleted here")
    if (busy := running_jobs(tree.profile, episode)):
        raise SharedError(f"{episode} is being worked on here: {'; '.join(busy)}")
    files, kept = received_files(tree, episode)
    freed, failed = 0, []
    for path in files:
        with contextlib.suppress(OSError):
            freed += path.lstat().st_size
        failed += _retry(_delete(path), path)
    if failed:
        raise SharedError(f"{len(failed)} file(s) of {episode} could not be deleted here: {_left_behind(failed)}")
    folders = sorted({p.parent for p in files}, key=lambda p: -len(p.parts))
    stop = {tree.profile.media_root.resolve(strict=False), *(Path(v).resolve(strict=False)
                                                             for v in tree.profile.roots.values() if v)}
    with contextlib.suppress(FstkError):
        stop.add(Path(tree.profile.effective_downloads_root()).resolve(strict=False))
    for folder in folders:
        with contextlib.suppress(OSError):
            if [p.name for p in folder.iterdir()] == [RECORD]:    # which of the received captures were checked
                (folder / RECORD).unlink()
        while folder.resolve(strict=False) not in stop:
            try:
                folder.rmdir()                                 # only when it is empty
            except OSError:
                break
            folder = folder.parent
    with contextlib.suppress(FstkError, OSError):              # captures the work here downloaded itself
        manifest = ManifestStore(tree.profile.episode_state_dir(episode) / "manifest").load()
        kept += [i.path for i in plan_removal(tree.profile, episode, manifest).captures if i.exists and not i.chosen]
    remove_episode(tree.profile, episode, {"project"}, actor=actor)
    tree.mark_removed(episode, gave_back=True)
    tree.decline(episode, source=source, handoff=handoff, actor=actor, why=why, gave_back=True)
    return {"episode": str(episode), "to": source, "files": len(files), "bytes": freed, "kept": [str(p) for p in kept]}

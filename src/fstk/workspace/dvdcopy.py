"""An episode's DVD file brought into its working folder (owner, 2026-12-23; Settings › Folders).

The copy starts when the DVD is chosen, and the finished-file run waits for it. Once it is here and checked, the
manifest's ``dvd`` artifact names the copy, so every step of the run reads that one file and the drive or share the
DVD came from is not needed any more. ``sources.dvd_copy`` remembers where it came from: ``{"original", "state":
"wanted" | "here", "path", "bytes", "sha256", "utc"}``. The original is only ever read.

A hand-off takes the copy along like the episode's other working files (``SharedTree``).
"""
from __future__ import annotations

import contextlib
import hashlib
import os
from collections.abc import Callable
from pathlib import Path

from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.core.timeutil import utc_now_iso

KEY = "dvd_copy"
FOLDER = "dvd"
CHUNK = 8 << 20


class CopyStopped(FstkError):
    """Stopped before the copy was complete (another DVD was chosen, or the app closes)."""


def record_of(manifest) -> dict:
    rec = (manifest.doc.get("sources") or {}).get(KEY)
    return dict(rec) if isinstance(rec, dict) else {}


def dvd_path(manifest) -> str:
    return str((manifest.artifact("dvd") or {}).get("path") or "") if manifest.artifact("dvd") else ""


def original_of(manifest) -> str:
    """The DVD file the person chose, whether or not the episode reads a copy of it."""
    rec, now = record_of(manifest), dvd_path(manifest)
    return str(rec["original"]) if rec.get("state") == "here" and rec.get("path") == now and rec.get("original") else now


def same_dvd(mine, theirs) -> bool:
    """Whether two episodes' manifests name the same DVD file. Each part of a two-part story may read its own copy of
    it: one fstk made, or one that came with a hand-off into that part's own folder. So the files are compared, not
    where they are."""
    from fstk.core.hashing import SCOPE_HEAD_TAIL, Fingerprint

    from .media_transfer import own_name

    a, b = original_of(mine), original_of(theirs)
    if not a or not b:
        return False
    if a == b or Path(a) == Path(b):
        return True
    sums = [record_of(m).get("sha256") for m in (mine, theirs) if is_copy(m)]
    if len(sums) == 2 and all(sums):
        return sums[0] == sums[1]
    try:
        one, two = Path(dvd_path(mine)), Path(dvd_path(theirs))
        return one.stat().st_size == two.stat().st_size and (
            Fingerprint.of(one, scope=SCOPE_HEAD_TAIL).sha256 == Fingerprint.of(two, scope=SCOPE_HEAD_TAIL).sha256)
    except OSError:                                    # one is not here (any more): its name is what is left to go by
        return own_name(a).casefold() == own_name(b).casefold()


def is_copy(manifest) -> bool:
    """The DVD the episode reads is a copy fstk made (or brought over from the machine that made it)."""
    rec = record_of(manifest)
    return rec.get("state") == "here" and bool(rec.get("path")) and rec.get("path") == dvd_path(manifest)


def in_episode_folder(profile, episode: EpisodeId, path: str | Path) -> bool:
    from .removal import _inside

    return any(_inside(Path(path), base) for base in (profile.episode_media_dir(episode), profile.root("work", episode)))


def original_there(manifest) -> bool:
    """The chosen file can still be read and is the size it had when it was copied."""
    rec = record_of(manifest)
    try:
        return bool(rec.get("original")) and Path(rec["original"]).stat().st_size == rec.get("bytes")
    except OSError:
        return False


def want(store, *, actor: str) -> None:
    """Note that the recorded DVD is to be copied, so an app closed meanwhile carries on when it is open again."""
    m = store.load()
    now = dvd_path(m)
    if not now or is_copy(m) or record_of(m) == {"original": now, "state": "wanted"}:
        return
    with store.transaction(by=actor, reason=f"DVD to be copied into the working folder: {Path(now).name}") as w:
        w.set_sources({**w.doc["sources"], KEY: {"original": now, "state": "wanted"}})


def forget(store, *, actor: str, reason: str) -> None:
    if KEY in (store.load().doc.get("sources") or {}):
        with store.transaction(by=actor, reason=reason) as w:
            w.set_sources({k: v for k, v in w.doc["sources"].items() if k != KEY})


def use_original(store, *, actor: str, reason: str) -> bool:
    """Point the episode back at the file the person chose (its copy is going, or gone)."""
    m = store.load()
    if not is_copy(m) or not original_there(m):
        return False
    with store.transaction(by=actor, reason=reason) as w:
        w.set_artifact("dvd", path=str(record_of(w)["original"]))
        w.set_sources({k: v for k, v in w.doc["sources"].items() if k != KEY})
    return True


def _sha256(path: Path, stopped: Callable[[], bool]) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            if stopped():
                raise CopyStopped("the DVD copy was stopped")
            digest.update(block)
    return digest.hexdigest()


def bring_here(profile, episode: EpisodeId, store, *, actor: str, stopped: Callable[[], bool] = lambda: False,
               progress: Callable[[int, int], None] | None = None, twin: Path | None = None) -> Path:
    """Copy the recorded DVD into the episode's working folder, check the copy against what was read, and make it the
    episode's DVD. ``twin``: another episode's checked copy of the same file (a two-part story), linked instead of
    copied where the drive allows. Raises FstkError, leaving the episode on the original, when it cannot."""
    from .shared import frozen_reason
    from .space import GIB, SpaceLedger

    m = store.load()
    source = Path(dvd_path(m))
    if is_copy(m) or in_episode_folder(profile, episode, source):
        return source
    try:
        before = source.stat()
    except OSError as exc:
        raise FstkError(f"the DVD file cannot be read: {source} ({exc.strerror or exc})") from None
    target = profile.root("work", episode) / FOLDER / source.name
    part = target.with_name(target.name + ".partial")
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        part.unlink(missing_ok=True)
        sha = ""
        if twin is not None:
            with contextlib.suppress(OSError):
                if twin.stat().st_size == before.st_size:
                    os.link(twin, part)
                    sha = _sha256(part, stopped)
        if not sha:
            with SpaceLedger.for_profile(profile).reserve(target.parent, before.st_size / GIB,
                                                          label=f"DVD copy of {episode}", grows_in=target.parent):
                digest, done = hashlib.sha256(), 0
                with source.open("rb") as src, part.open("wb") as out:
                    while block := src.read(CHUNK):
                        if stopped():
                            raise CopyStopped("the DVD copy was stopped")
                        out.write(block)
                        digest.update(block)
                        done += len(block)
                        if progress:
                            progress(done, before.st_size)
                    out.flush()
                    os.fsync(out.fileno())
                after = source.stat()
                if (after.st_size, after.st_mtime_ns) != (before.st_size, before.st_mtime_ns) or done != before.st_size:
                    raise FstkError(f"the DVD file changed while it was being copied: {source}")
                sha = digest.hexdigest()
                if _sha256(part, stopped) != sha:
                    raise FstkError(f"the copy of the DVD differs from the original: {source.name}")
        reason = frozen_reason(profile, episode)
        if reason:
            raise CopyStopped(reason)
        with store.transaction(by=actor, reason=f"DVD copied into the working folder: {source.name}") as w:
            if dvd_path(w) != str(source):
                raise CopyStopped("another DVD was chosen meanwhile")
            os.replace(part, target)
            w.set_artifact("dvd", path=str(target))
            w.set_sources({**w.doc["sources"], KEY: {"original": str(source), "state": "here", "path": str(target),
                                                     "bytes": before.st_size, "sha256": sha, "utc": utc_now_iso()}})
    except OSError as exc:
        raise FstkError(f"the DVD could not be copied into the working folder: {exc.strerror or exc}") from exc
    finally:
        with contextlib.suppress(OSError):
            part.unlink(missing_ok=True)
    return target


def drop_copy(profile, episode: EpisodeId, rec: dict) -> None:
    """Delete a copy the episode no longer reads (another DVD, or none, was chosen). Only inside its own folder, and
    only while the original can still be read."""
    path = Path(str(rec.get("path") or ""))
    with contextlib.suppress(OSError):
        if rec.get("state") == "here" and path.is_file() and in_episode_folder(profile, episode, path) \
                and Path(str(rec.get("original") or "")).is_file():
            path.unlink()
            path.parent.rmdir()

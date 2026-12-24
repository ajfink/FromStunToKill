"""Clear a finished episode's working files and keep the finished file (owner, 2026-12-23).

Removing an episode "with its working files" takes the finished video too, because the folder for finished files is one
of the working folders. Here only what was used to make it goes: the combined master, the encoded picture, sound,
scripts, probes and previews. Kept, always:

* the finished file, everything that shares its name (its quality report), and whatever else is in the folder for
  finished files (joined pairs, episodes cut from one side), except the encoded picture that was written there
  before CP297;
* the captures and the DVD, wherever they are (a copy of the DVD in the working folder goes when the file it was
  made from can still be read);
* the project: decisions, approvals, reports, logs.

Offered only once the finished file is approved; refused while a job of the episode runs, while its files are handed
to another machine, when the finished file is not there, or when another episode's project uses a file in the folders.
"""
from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass, field
from pathlib import Path

from fstk.core.errors import FstkError
from fstk.core.fsio import read_json
from fstk.core.identity import EpisodeId

from .leftovers import _inside, _roots
from .removal import _delete, _left_behind, _retry, running_jobs


@dataclass
class ClearPlan:
    episode: EpisodeId
    final: Path | None = None
    files: list[Path] = field(default_factory=list)
    folders: list[Path] = field(default_factory=list)            # the episode's own working folders, searched
    by_folder: dict[str, int] = field(default_factory=dict)      # folder → bytes that would go
    bytes: int = 0
    kept_bytes: int = 0                                          # the finished file
    why_not: str = ""


def _artifact(profile, episode: EpisodeId, spec) -> Path | None:
    if not isinstance(spec, dict):
        return None
    try:
        return Path(spec["path"]) if "path" in spec else profile.root(spec["root"], episode) / spec["name"]
    except (KeyError, FstkError):
        return None


def _used_elsewhere(profile, episode: EpisodeId, folders: list[Path]) -> str:
    """Another episode whose project names a file in ``folders`` ("" when none does)."""
    mine = profile.episode_state_dir(episode).resolve(strict=False)
    for path in sorted((profile.data_root / "episodes").glob("*/*/manifest/manifest.json")):
        home = path.parent.parent
        if home.resolve(strict=False) == mine:
            continue
        try:
            doc = read_json(path)
        except (OSError, ValueError, FstkError):
            continue
        for spec in (doc.get("artifacts") or {}).values():
            if isinstance(spec, dict) and spec.get("path") and any(_inside(Path(spec["path"]), f) for f in folders):
                return f"{home.parent.name} {home.name}"
    return ""


def plan_clear(profile, episode: EpisodeId, manifest) -> ClearPlan:
    from fstk.stages.remux import final_stem, is_final_output

    plan = ClearPlan(episode)
    artifacts = manifest.doc.get("artifacts") or {}
    sources = manifest.doc.get("sources") or {}
    key = manifest.get("deliverable.key") or "padfixed"
    plan.final = _artifact(profile, episode, artifacts.get(key))
    if plan.final is None or not plan.final.is_file() or plan.final.stat().st_size == 0:
        plan.why_not = ("the finished file was not found" + (f" ({plan.final})" if plan.final else "")
                        + ", so nothing is cleared: the working files may be all there is")
        return plan
    plan.kept_bytes = plan.final.stat().st_size
    roots = _roots(profile, episode)
    out = profile.root("out", episode)
    plan.folders = [p for _n, p in roots]
    if other := _used_elsewhere(profile, episode, plan.folders):
        plan.why_not = f"{other} uses files in this episode's folders"
        return plan

    encode = _artifact(profile, episode, artifacts.get("padfixed_video"))
    encode = encode.resolve(strict=False) if encode is not None else None
    final = plan.final.resolve(strict=False)
    keep_files = {final} | {p.resolve(strict=False) for k in ("dvd",)
                            if (p := _artifact(profile, episode, artifacts.get(k))) is not None}
    from .dvdcopy import is_copy, original_there

    copy = _artifact(profile, episode, artifacts.get("dvd")) if is_copy(manifest) and original_there(manifest) else None
    if copy is not None:                           # the DVD itself is kept where it came from
        keep_files.discard(copy.resolve(strict=False))
    keep_dirs = []
    with contextlib.suppress(FstkError):
        keep_dirs.append(profile.episode_downloads(episode, sources))
    stem = final_stem(episode, manifest.title, sources.get("identity")) if episode.is_film else None
    # a person may have chosen one folder for finished and working files alike: then only names tell them apart
    own_folder = sum(1 for n in _names(profile) if profile.root(n, episode).resolve(strict=False)
                     == out.resolve(strict=False)) == 1
    named_out = {p.resolve(strict=False) for s in artifacts.values()
                 if isinstance(s, dict) and s.get("root") == "out" and (p := _artifact(profile, episode, s))}

    def kept(p: Path) -> bool:
        real = p.resolve(strict=False)
        if real in keep_files or p.name.startswith(plan.final.stem + ".") or any(_inside(p, d) for d in keep_dirs):
            return True
        if real == encode or "-padfixed-video" in p.name:
            return False
        return (real in named_out or is_final_output(p.name, episode.code, stem)
                or (own_folder and _inside(p, out)))

    seen: set[Path] = set()
    for folder in plan.folders:
        gone = 0
        for cur, _dirs, files in os.walk(folder, followlinks=False):
            for name in files:
                p = Path(cur) / name
                if p in seen or kept(p):
                    continue
                seen.add(p)
                with contextlib.suppress(OSError):
                    gone += p.lstat().st_size
                plan.files.append(p)
        if gone:
            plan.by_folder[str(folder)] = gone
    plan.bytes = sum(plan.by_folder.values())
    return plan


def _names(profile):
    from fstk.config.profile import MEDIA_ROOTS

    return MEDIA_ROOTS


def clear_working_files(profile, episode: EpisodeId, manifest) -> ClearPlan:
    """Delete what ``plan_clear`` lists. Refuses, deleting nothing, for the reasons in this module's description; a
    file another program holds open stays, is named, and the rest still goes."""
    from .shared import frozen_reason

    reason = frozen_reason(profile, episode)
    if reason:
        raise FstkError(reason)
    busy = running_jobs(profile, episode)
    if busy:
        raise FstkError(f"{episode} is being worked on ({'; '.join(busy)}). Nothing was deleted.")
    plan = plan_clear(profile, episode, manifest)
    if plan.why_not:
        raise FstkError(plan.why_not)
    final = plan.final.resolve(strict=False)
    for p in plan.files:
        if p.resolve(strict=False) == final or not any(_inside(p.parent / p.name, f) for f in plan.folders):
            raise FstkError(f"refusing to delete {p}: not one of the episode's working files")
    failed = []
    for p in plan.files:
        failed += _delete(p)
    if failed:
        failed = _retry(failed, plan.folders[0], waits=(0.5, 1.0))
    for folder in plan.folders:
        for cur, _dirs, _files in os.walk(folder, topdown=False, followlinks=False):
            if Path(cur) != folder:
                with contextlib.suppress(OSError):          # not empty: something kept is in it
                    os.rmdir(cur)
    if failed:
        raise FstkError(f"{len(plan.files) - len(failed)} of {len(plan.files)} working files were deleted; "
                        f"{len(failed)} could not be, usually because another program has them open: "
                        f"{_left_behind(failed)}")
    return plan

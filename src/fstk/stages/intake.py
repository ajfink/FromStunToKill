"""Intake stages: Archive download and capture inventory.

``archive-download`` (v38 ``download_archive.ps1`` in Python): live item metadata decides the
file set; the space gate is checked against bytes still missing; every file is size+MD5 verified;
nothing is deleted or overwritten. The catalog snapshot is navigation only.

``capture-inventory`` (v38 ``local_source.py`` + the inventory half of ``init_episode`` /
``init_local_episode``): pairs each TBC with its JSON sidecar (and optional EFM), derives unique
capture labels, confirms the folder's episode/series identity matches this workspace, cross-checks
an existing ``download-manifest.csv`` (sizes + Archive id), and records the capture inventory in
the manifest's ``sources``. Large files are fingerprinted head/tail (v38 "balanced" policy).
"""
from __future__ import annotations

import contextlib
import threading
from pathlib import Path, PurePosixPath

from fstk.catalog import readystack
from fstk.core.errors import ArtifactError, GateError
from fstk.core.fsio import atomic_write_json, read_json
from fstk.core.hashing import SCOPE_HEAD_TAIL
from fstk.core.timeutil import utc_now_iso
from fstk.tools.archive_http import read_download_manifest
from fstk.workspace.local_source import LocalSourceError, build_local_source_report, inspect_local_source
from fstk.workspace.verified import record_verified

from .base import Custom, SpaceNeed, Stage, StepOutput, StepPlan, register
from .early import EarlyWork

GIB = 1024 ** 3


def downloads_folder(ctx, manifest) -> Path:
    return ctx.profile.episode_downloads(ctx.episode, manifest.doc["sources"])


def _has_archive_item(ctx, manifest):
    item = manifest.doc["sources"].get("archive_item")
    return bool(item), f"archive item {item}" if item else "sources.archive_item is not set (local-source episode?)"


def _folder_present(ctx, manifest):
    try:
        folder = downloads_folder(ctx, manifest)
    except Exception as exc:
        return False, str(exc)
    return folder.is_dir(), str(folder) if folder.is_dir() else f"capture folder missing: {folder}"


def archive_mixups(ctx, identifier: str, sel):
    """The live selection, checked for Archive mix-ups before a byte is fetched (catalog/integrity.py): an item whose
    capture files name another episode is refused; captures the catalog shows to be another episode's (byte-identical
    files) are left out, each with its reason in the report."""
    from dataclasses import replace

    from fstk.catalog.index import load
    from fstk.catalog.integrity import foreign_codes, problems

    code = ctx.episode.code
    names = [f.name for f in sel.files]
    other = foreign_codes(names, code)
    if other:
        instead = ""
        with contextlib.suppress(Exception):                 # only a hint: the refusal stands without it
            if readystack.find(load(), ctx.episode.series, ctx.episode.season, ctx.episode.number):
                instead = (" The app can use a ready-made stack of this episode instead: remove the episode from the "
                           "list and add it again.")
        raise GateError(f"the Archive item {identifier} holds {', '.join(other)}'s captures, not {code}'s: every "
                        f"capture file is named {', '.join(other)}. Nothing was downloaded.{instead}")
    try:
        trouble = problems(load()).get(identifier)
    except Exception as exc:                                 # the catalog is navigation; say it, never guess
        ctx.report(None, f"note: Archive mix-up check skipped: the catalog could not be read ({exc})")
        return sel
    if trouble is None or not trouble.excluded:
        return sel
    from fstk.catalog.integrity import capture_label

    kept = tuple(f for f in sel.files if capture_label(f.name) not in trouble.excluded)
    for label, why in sorted(trouble.excluded.items()):
        ctx.report(None, f"capture {label} left out: {why}")
    if not any(f.name.casefold().endswith(".tbc") for f in kept):
        raise GateError(f"every capture of {identifier} is another episode's; nothing to download")
    return replace(sel, files=kept)


COPY_SUFFIXES = (".tbc.json", ".tbc", ".efm.7z", ".efm")


def copy_label(name: str) -> str | None:
    """``DS9-S02E23-Crossover-P2.efm.7z`` → ``P2``; None otherwise. Another pressing's capture and one its uploader
    marked BAD keep that in the label (``JP-P2``, ``L3-BAD``): S02E02's P1 and JP-P1 were taken for one capture."""
    from fstk.workspace import pressing
    from fstk.workspace.local_source import CAPTURE_RE

    base = PurePosixPath(str(name)).name
    for suffix in COPY_SUFFIXES:
        if base.casefold().endswith(suffix):
            full = pressing.label_of(base)
            if full:
                return full
            stem = base[: -len(suffix)]
            label = stem.rsplit("-", 1)[-1] if "-" in stem else ""
            return label if CAPTURE_RE.fullmatch(label) else None
    return None


def copy_groups(files) -> dict[str, list]:
    """The item's files by capture label (each copy's TBC, its sidecar and its EFM)."""
    out: dict[str, list] = {}
    for f in files:
        label = copy_label(f.name)
        if label is not None:
            out.setdefault(label, []).append(f)
    return out


def one_pressing(files, manifest) -> tuple[list, str, dict[str, list[str]]]:
    """Only the files of the pressing this episode uses (ADR 0027): (files, its language, {other language: its TBC
    names}). Files that belong to no capture stay."""
    from fstk.workspace import pressing

    chosen, marks = pressing.choice(manifest)
    names = [f.name for f in files if f.name.casefold().endswith(".tbc")]
    use = pressing.in_use(names, chosen, marks)
    left = {code: rows for code, rows in pressing.groups(names, marks).items() if code != use}
    gone = {pressing.stem(n).casefold() for rows in left.values() for n in rows}
    return [f for f in files if pressing.stem(f.name).casefold() not in gone], use, left


def left_out_text(use: str, left: dict[str, list[str]]) -> str:
    """"uses the English pressing; not used: Japanese (JP-L1, JP-P1), a different disc"; "" when there is only one."""
    from fstk.workspace import pressing

    if not left:
        return ""
    return (f"uses the {pressing.name_of(use)} pressing; not used: "
            + "; ".join(f"{pressing.name_of(code)} ({', '.join(pressing.label_of(n) or pressing.stem(n) for n in rows)})"
                        for code, rows in left.items()) + ", a different disc")


def _row(f) -> dict:
    """A file to download, as the plan keeps it (``remote`` only when its name on the Archive is another)."""
    return {"name": f.name, "size": f.size, "md5": f.md5, **({"remote": f.remote} if f.remote else {})}


def _sidecars(files) -> list:
    return [f for f in files if f.name.casefold().endswith(".tbc.json")]


def _on_disk(dest: Path, groups: dict[str, list]) -> list[str]:
    """Copies whose TBC is already in the folder, whole or in part: always kept (a count never goes down)."""
    return [label for label, fs in groups.items()
            if any(f.is_tbc and (dest / f.name).is_file() and (dest / f.name).stat().st_size > 0 for f in fs)]


def bound_bytes(files: list[tuple[str, int]], count: int | None) -> int:
    """The most a download of ``count`` copies can be, before the sidecars say which (the space checks): every
    sidecar plus the ``count`` largest copies. ``files``: (name, size) of the item's files."""
    groups: dict[str, int] = {}
    total = 0
    for name, size in files:
        label = copy_label(name)
        if name.casefold().endswith(".tbc.json") or label is None:
            total += int(size)
        else:
            groups[label] = groups.get(label, 0) + int(size)
    sizes = sorted(groups.values(), reverse=True)
    return total + sum(sizes if count is None else sizes[:count])


def rank_copies(ctx, dest: Path, groups: dict[str, list], count: int | None) -> tuple[list[str], dict]:
    """Rank the copies from their sidecars (all in ``dest``) and choose ``count`` of them (ADR 0021): the copies
    already on disk first, then the best others. Writes ``reports/copy-ranking.json``."""
    from fstk.workspace import copies

    paths = {}
    for label, fs in groups.items():
        side = next((f for f in fs if f.name.casefold().endswith(".tbc.json")), None)
        if side is not None:
            paths[label] = dest / side.name
    report = ctx.root("reports") / "copy-ranking.json"
    ranked = copies.rank(copies.scores_from(paths, report))
    keep = _on_disk(dest, groups)
    chosen = copies.choose(ranked, count, keep)
    doc = copies.write_report(report, ranked, count=count, chosen=chosen, keep=keep)
    return chosen, {**doc, "path": str(report)}


@register
class ArchiveDownload(Stage):
    id = "archive-download"
    tools = ("archive",)
    carry_over = False      # always planned again: it resumes and re-checks partial downloads
    title = "Download captures from the Internet Archive"
    description = "Live metadata, space gate, resumable size+MD5-verified download of TBC/JSON/EFM files."
    requires = (Custom("archive-item", _has_archive_item),)
    writes_sources = ("archive_item_verified", "download")
    resource = "network"

    def plan(self, ctx, params):
        m = ctx.manifest
        ident = m.doc["sources"]["archive_item"]
        client = ctx.tool("archive")
        sel = archive_mixups(ctx, ident, readystack.selection(client, ident, ctx.episode))
        every_capture = sorted(f.name for f in sel.files if f.is_tbc)
        mine, language, left = one_pressing(sel.files, m)
        if left:
            from dataclasses import replace

            sel = replace(sel, files=tuple(mine))
            ctx.report(None, left_out_text(language, left))
        dest = downloads_folder(ctx, m)
        from fstk.workspace.copies import episode_count

        count = episode_count(m)
        groups = copy_groups(sel.files)
        if count is None and not m.doc["sources"].get("captures"):
            # no number was recorded, on whatever route this was started: a finished download, or the person's own
            # folder, is used as it is and never grown to every copy of the item (Minty 2026-12-21, S01E19)
            here = _on_disk(dest, groups)
            if here and (m.doc["sources"].get("downloads_override") or (dest / "download-manifest.csv").is_file()):
                count = len(here)
        limited = count is not None and count < len(groups)
        files, chosen, note = list(sel.files), None, ""
        if limited:
            sides = _sidecars(sel.files)
            ready = all((dest / f.name).is_file() and (dest / f.name).stat().st_size == f.size for f in sides)
            if ready:                                  # the sidecars are here: the choice is known now
                chosen, _ = rank_copies(ctx, dest, groups, count)
                note = f"best {len(chosen)} of {len(groups)} copies ({', '.join(chosen)})"
            else:                                      # sized for the largest copies; chosen once sidecars arrive
                keep = _on_disk(dest, groups)
                others = sorted((lab for lab in groups if lab not in keep),
                                key=lambda lab: -sum(f.size for f in groups[lab]))
                chosen = keep + others[: max(0, count - len(keep))]
                note = (f"best {max(count, len(keep))} of {len(groups)} copies, chosen from their sidecars "
                        f"(space checked for the largest)")
            want = {lab for lab in chosen}
            files = [f for f in sel.files if f.name.casefold().endswith(".tbc.json") or copy_label(f.name) in want
                     or copy_label(f.name) is None]
        missing = 0
        for f in files:
            p = dest / f.name
            have = p.stat().st_size if p.is_file() else 0
            if have > f.size:
                raise GateError(f"existing file larger than Archive metadata (left untouched): {p}")
            missing += f.size - have
        catalog_labels = (m.doc["sources"].get("catalog") or {}).get("capture_labels")
        if catalog_labels and sorted(catalog_labels) != sel.capture_labels:
            ctx.report(None, f"note: live captures {sel.capture_labels} differ from catalog {catalog_labels}")
        space = None
        if missing > 0:
            space = SpaceNeed("downloads_root", missing / GIB, "live Archive metadata sizes minus bytes present",
                              target=dest, grows_in=dest)
        manifest_path = dest / "download-manifest.csv"
        total = sum(f.size for f in files)
        return StepPlan(self.id, params, outputs=[manifest_path], space=space,
                        summary=f"{len(files)} files, {total / GIB:.1f} GiB "
                                f"({missing / GIB:.1f} GiB to fetch) → {dest}" + (f"; {note}" if note else "")
                                + (f"; {left_out_text(language, left)}" if left else ""),
                        data={"identifier": ident, "dest": str(dest), "manifest": str(manifest_path),
                              "selection": [_row(f) for f in files],
                              "item": [_row(f) for f in sel.files],
                              "copies": count if limited else None, "copies_in_item": len(groups),
                              "title": sel.title, "total": total, "every_capture": every_capture})

    def run(self, ctx, plan):
        from fstk.tools.archive_http import RemoteFile, Selection

        d = plan.data
        client = ctx.tool("archive")
        dest = Path(d["dest"])
        if d.get("every_capture"):                # the pressing window shows also what was not downloaded
            from fstk.workspace.pressing import ITEM_FILE

            atomic_write_json(ctx.root("reports") / ITEM_FILE, {
                "schema": "fstk-archive-captures-v1", "identifier": d["identifier"], "files": d["every_capture"]})
        ranking = None
        if d.get("copies"):                       # ADR 0021: every sidecar first, then the best copies
            item = [RemoteFile(**f) for f in d["item"]]
            sides = _sidecars(item)
            dest.mkdir(parents=True, exist_ok=True)
            side_total = max(1, d["total"])                 # the plan's size until the copies are chosen
            side_done: dict[str, int] = {}
            side_positions: dict[str, int] = {}

            def side_file(name: str, have: int, size: int, state: str) -> None:
                ctx.report(sum(side_done.values()) / side_total,
                           f"Sidecar {state}: {name}", start=0.0,
                           file_progress={"name": name, "done": min(have, size), "total": size, "state": state})

            def side_progress(name: str, have: int, size: int, i=0) -> None:
                side_done[name] = have
                side_positions[name] = have
                got = sum(side_done.values())
                ctx.report(got / side_total, f"Sidecar {i}/{len(sides)}: {name}", start=0.0, bytes_done=got,
                           bytes_total=side_total, phase="move",
                           file_progress={"name": name, "done": min(have, size), "total": size,
                                          "state": "downloading"})

            def side_check(name: str, have: int, size: int) -> None:
                ctx.report(sum(side_done.values()) / side_total,
                           f"Checking sidecar {name} ({have / size:.0%})", start=0.0,
                           bytes_done=have, bytes_total=size, phase="check",
                           file_progress={"name": name, "done": min(have, size), "total": size,
                                          "state": "checking"})

            def side_notice(f, text: str) -> None:
                have = side_positions.get(f.name, 0)
                side_file(f.name, have, f.size, "waiting" if text else "downloading")
                ctx.report(None, text or f"Connection back: {f.name}", start=0.0)

            for i, f in enumerate(sides, start=1):
                ctx.report(sum(side_done.values()) / side_total, f"Sidecar {i}/{len(sides)}: {f.name}", start=0.0)
                existing = dest / f.name
                initial = min(existing.stat().st_size, f.size) if existing.is_file() else 0
                side_positions[f.name] = initial
                side_file(f.name, initial, f.size, "starting")
                how = client.fetch(d["identifier"], f, dest, cancel=ctx.cancel,
                                   progress=lambda name, have, size, i=i: side_progress(name, have, size, i),
                                   checking=side_check,
                                   notice=lambda text, f=f: side_notice(f, text))
                side_file(f.name, f.size, f.size, "verified")
                # remembered at once, like every file of the item: after a restart a finished sidecar is not read
                # again here, nor by the download below (owner 2026-12-17: only the file it stopped in is re-read)
                if how in ("verified", "already-verified"):
                    with contextlib.suppress(OSError, ValueError):
                        record_verified(dest / f.name, f.md5, "downloaded and MD5-checked" if how == "verified"
                                        else "MD5-checked on disk by the download")
            groups = copy_groups(item)
            chosen, ranking = rank_copies(ctx, dest, groups, d["copies"])
            want = set(chosen)
            files = [f for f in item if f.name.casefold().endswith(".tbc.json") or copy_label(f.name) in want
                     or copy_label(f.name) is None]
            ctx.report(0.0, f"Copies ranked from their sidecars: using {', '.join(chosen)} of {len(groups)}")
            d = {**d, "selection": [_row(f) for f in files],
                 "total": sum(f.size for f in files)}
        sel = Selection(d["identifier"], d["title"], tuple(RemoteFile(**f) for f in d["selection"]))
        total = max(1, d["total"])
        done: dict[str, int] = {}
        progress_lock = threading.Lock()
        for f in d["selection"]:                          # a resumed run starts from what is already on disk
            p = dest / f["name"]
            done[f["name"]] = min(p.stat().st_size, f["size"]) if p.is_file() else 0
        start = sum(done.values()) / total
        checked: dict[str, int] = {}
        check_sizes: dict[str, int] = {}

        def progress(name: str, have: int, size: int) -> None:
            with progress_lock:
                done[name] = have
                got = sum(done.values())
                ctx.report(got / total, f"{name} {have / GIB:.2f}/{size / GIB:.2f} GiB", start=start,
                           bytes_done=got, bytes_total=total, phase="move",
                           file_progress={"name": name, "done": min(have, size), "total": size,
                                          "state": "downloading"})

        def checking(name: str, have: int, size: int) -> None:
            with progress_lock:
                checked[name] = have
                check_sizes[name] = size
                got, check_total = sum(checked.values()), sum(check_sizes.values())
                ctx.report(start, f"Checking {name} already on disk ({have / GIB:.2f}/{size / GIB:.2f} GiB read)",
                           start=start, bytes_done=got, bytes_total=check_total, phase="check",
                           file_progress={"name": name, "done": min(have, size), "total": size,
                                          "state": "checking"})

        def file_state(name: str, have: int, size: int, state: str) -> None:
            with progress_lock:
                got = sum(done.values())
                message = {
                    "starting": f"Starting {name}",
                    "waiting": f"Retrying {name}",
                    "downloading": f"Connection back: {name}",
                    "verified": f"Verified {name}",
                    "queued": f"{name} waits its turn and carries on later",
                    "failed": f"Stopped {name}",
                }.get(state, f"{state.title()} {name}")
                ctx.report(got / total, message, start=start, bytes_done=got, bytes_total=total,
                           phase="wait" if state in ("starting", "waiting") else "move",
                           file_progress={"name": name, "done": min(have, size), "total": size,
                                          "state": state})

        def notice(text: str) -> None:
            # a lost connection (owner 2026-12-17): said in the step's message, the queue and the episode list,
            # instead of the last progress line staying up as if bytes still arrived
            with progress_lock:
                got = sum(done.values())
                if text:
                    ctx.report(got / total, text, start=start, bytes_done=got, bytes_total=total, phase="wait")
                else:
                    ctx.report(got / total, "Connection back; downloading again", start=start, bytes_done=got,
                               bytes_total=total, phase="move")

        def files_at_once(text: str) -> None:             # ADR 0035: one file more or fewer, and why
            with progress_lock:
                got = sum(done.values())
                ctx.report(got / total, text[:1].upper() + text[1:], start=start, bytes_done=got, bytes_total=total,
                           phase="move")

        # ADR 0032: each capture's sound and frame map are made as soon as that capture is here
        def beside(title: str, fraction: float, state: str) -> None:
            ctx.report(sum(done.values()) / total, start=start,
                       file_progress={"name": title, "done": round(fraction * 1000), "total": 1000, "state": state})

        def state_and_work(name: str, have: int, size: int, state: str) -> None:
            file_state(name, have, size, state)
            if state == "verified":
                with progress_lock:
                    done[name] = size
                early.verified(name)

        early = EarlyWork(ctx, d["selection"], dest, show=beside, to_come=lambda: max(0, total - sum(done.values())))
        try:
            manifest = client.download_item(
                sel, dest, source_url=f"https://archive.org/details/{d['identifier']}", progress=progress,
                checking=checking, cancel=ctx.cancel, notice=notice, file_state=state_and_work,
                at_once=files_at_once)
            made = early.finish(lambda doing: ctx.report(
                1.0, "Everything is downloaded" + (f"; finishing {doing}" if doing else ""), start=start))
        except BaseException:
            early.abort()
            raise
        out = StepOutput()
        if made:
            out.notes.append("done while the rest was downloading: " + ", ".join(made))
        out.data["selection"] = d["selection"]
        download = {"manifest": str(manifest), "verified_utc": utc_now_iso(), "files": len(sel.files),
                    "bytes": sel.total_bytes, "archive_title": d["title"]}
        if ranking is not None:
            download["copies"] = {"count": d["copies"], "in_item": d.get("copies_in_item"),
                                  "chosen": ranking["chosen"], "ranking": ranking["path"],
                                  "predicted_noise": ranking.get("predicted_noise")}
            out.report = Path(ranking["path"])
        out.sources_update = {"archive_item_verified": True, "download": download}
        return out

    def verify(self, ctx, plan, output):
        rows = read_download_manifest(Path(plan.data["manifest"]))
        want = {(f["name"], f["size"], f["md5"]) for f in (output.data.get("selection") or plan.data["selection"])}
        got = {(r["Name"], int(r["Bytes"]), r["MD5"].lower()) for r in rows}
        issues = [] if want == got else ["download-manifest.csv does not match the live selection"]
        dest = Path(plan.data["dest"])
        for name, size, _ in want:
            p = dest / name
            if not p.is_file() or p.stat().st_size != size:
                issues.append(f"{name} missing or wrong size after download")
        return issues


def folder_disagrees(scan: dict, episode) -> str | None:
    """Why the capture folder's names contradict the project, or None (ADR 0015). Only what the names say is
    checked: a folder that names no series or episode was named by the person when it was added, and a film ignores
    any SxxEyy in its file names."""
    series, code = scan.get("series"), scan.get("episode")
    if series and series != episode.series:
        return f"capture folder names the series {series}, but this project is {episode}"
    if episode.is_film:
        return None
    file_codes = scan.get("file_episode_codes") or []
    if file_codes and episode.code not in file_codes:
        return (f"the capture files are named {', '.join(file_codes)}, not {episode.code}: this folder holds another "
                "episode's captures")
    codes = scan.get("episode_codes") or ([code] if code else [])
    if codes and episode.code not in codes:
        said = ", ".join(f"{series}:{c}" if series else c for c in codes)
        return f"capture folder names {said}, but this project is {episode}"
    if len(codes) > 1:
        return f"capture folder names several episodes ({', '.join(codes)}); one folder is one episode"
    return None


def capture_system(folder: Path, scan: dict) -> str | None:
    """The captures' video system from their ld-decode JSONs (ADR 0016). Captures that disagree are refused; a JSON
    that does not say is left unmeasured (NTSC is then assumed, as before CP178, and the notes say so)."""
    from fstk.media.rates import system_from_json

    found: dict[str, str] = {}
    for cap in scan["captures"]:
        name = cap.get("json_file")
        if not name:
            continue
        try:
            sys_ = system_from_json(folder / name)
        except OSError as exc:
            raise GateError(f"cannot read {name}: {exc}") from None
        if sys_:
            found[cap["label"]] = sys_
    kinds = set(found.values())
    if len(kinds) > 1:
        raise GateError("the captures are not all the same video system: "
                        + ", ".join(f"{k} {v}" for k, v in sorted(found.items())))
    return next(iter(kinds), None)


def _one_pressing_of(ctx, scan: dict) -> tuple[dict, str]:
    """The scan with only the captures of the pressing this episode uses (ADR 0027), and what was left out."""
    from types import SimpleNamespace

    files = [SimpleNamespace(name=c["tbc_file"]) for c in scan["captures"]]
    kept, language, left = one_pressing(files, ctx.manifest)
    if not left:
        return scan, ""
    want = {f.name for f in kept}
    return {**scan, "captures": [c for c in scan["captures"] if c["tbc_file"] in want]}, left_out_text(language, left)


def _copies_in_use(ctx, folder: Path, scan: dict) -> tuple[dict, str]:
    """The captures the episode uses (ADR 0021): all of them when the episode has no copy count (downloaded before
    the count existed) or holds no more than its count; otherwise its count of the best, ranked from their sidecars,
    always keeping the copies it already uses. Copies in the folder with a sidecar but no TBC are never captures."""
    from fstk.workspace import copies

    count = copies.episode_count(ctx.manifest)
    caps = scan["captures"]
    if count is None or len(caps) <= count:
        return scan, (f"{len(caps)} copies: every copy there is (the episode's count is {count})"
                      if count is not None and len(caps) < count else "")
    report = ctx.root("reports") / "copy-ranking.json"
    ranked = copies.rank(copies.scores_from({c["label"]: folder / c["json_file"] for c in caps}, report))
    keep = ctx.manifest.capture_labels
    chosen = copies.choose(ranked, count, keep)
    copies.write_report(report, ranked, count=count, chosen=chosen, keep=keep)
    want = {lab.casefold() for lab in chosen}
    kept = [c for c in caps if c["label"].casefold() in want]
    left = [c["label"] for c in caps if c["label"].casefold() not in want]
    return {**scan, "captures": kept}, (f"best {len(kept)} of {len(caps)} copies: {', '.join(chosen)}; not used: "
                                        f"{', '.join(left)} (reports/copy-ranking.json)")


@register
class CaptureInventory(Stage):
    id = "capture-inventory"
    tools = ()
    title = "Inventory captures"
    description = "Pair TBC/JSON/EFM files, derive capture labels, confirm identity, record the inventory."
    requires = (Custom("capture-folder", _folder_present),)
    writes = ("video.system",)
    writes_sources = ("captures", "source_provenance")
    resource = "prep"

    def still_current(self, step_state: dict) -> str | None:
        """The person picked another pressing, or the captures listed are of several (ADR 0027)."""
        from fstk.workspace.pressing import outdated

        report = next((Path(fp["path"]) for fp in step_state.get("outputs", [])
                       if Path(fp.get("path", "")).name == "capture-inventory.json"), None)
        return outdated(report) if report is not None else None

    def plan(self, ctx, params):
        m = ctx.manifest
        folder = downloads_folder(ctx, m)
        try:
            scan = inspect_local_source(folder)
        except LocalSourceError as exc:
            raise GateError(f"capture folder is not a usable capture set: {exc}") from None
        mismatch = folder_disagrees(scan, ctx.episode)
        if mismatch:
            raise GateError(mismatch)
        scan, pressing_note = _one_pressing_of(ctx, scan)
        scan, copies_note = _copies_in_use(ctx, folder, scan)
        copies_note = "; ".join(t for t in (copies_note, pressing_note) if t)
        files = [folder / c[f"{k}_file"] for c in scan["captures"] for k in ("tbc", "json", "efm", "analogue")
                 if c.get(f"{k}_file")]
        report = ctx.root("reports") / "capture-inventory.json"
        system = capture_system(folder, scan)
        return StepPlan(self.id, params, inputs=files, outputs=[report],
                        input_scope={str(p): SCOPE_HEAD_TAIL for p in files},
                        summary=f"{len(scan['captures'])} captures in {folder}"
                                + (f" ({copies_note})" if copies_note else ""),
                        data={"folder": str(folder), "scan": scan, "report": str(report), "system": system,
                              "copies_note": copies_note})

    def run(self, ctx, plan):
        m = ctx.manifest
        scan = plan.data["scan"]
        folder = Path(plan.data["folder"])
        inventory = build_local_source_report(scan, policy="balanced")
        dl_manifest = folder / "download-manifest.csv"
        archive_item = m.doc["sources"].get("archive_item")
        md5_by_name: dict[str, str] = {}
        mode = "local-inventory"
        if dl_manifest.is_file():
            rows = read_download_manifest(dl_manifest)
            ids = {r["ArchiveId"] for r in rows}
            if archive_item and ids != {archive_item}:
                raise ArtifactError(f"download-manifest.csv names {sorted(ids)}, workspace expects {archive_item}")
            for r in rows:
                p = folder / PurePosixPath(r["Name"]).name
                if p.is_file() and p.stat().st_size != int(r["Bytes"]):
                    raise ArtifactError(f"{p.name} size differs from download-manifest.csv")
                md5_by_name[r["Name"]] = r["MD5"].lower()
            mode = "archive-download"
        captures = []
        for cap in inventory["captures"]:
            files = {}
            for kind, rec in cap["files"].items():
                entry = {"name": rec["name"], "bytes": rec["size_bytes"]}
                if rec["name"] in md5_by_name:
                    entry["md5"] = md5_by_name[rec["name"]]
                files[kind] = entry
            captures.append({"label": cap["label"], "files": files})
        atomic_write_json(plan.data["report"], {**inventory, "fstk_mode": mode,
                                                "download_manifest_cross_checked": bool(md5_by_name)})
        out = StepOutput(report=Path(plan.data["report"]))
        if plan.data.get("copies_note"):
            out.notes.append(plan.data["copies_note"])
        system = plan.data.get("system")
        if system:
            out.measure("video.system", system, note="ld-decode's JSON of every capture (ADR 0016)")
        out.sources_update = {"captures": captures, "source_provenance": {
            "mode": mode, "source_dir": str(folder), "inventory_report": plan.data["report"],
            "archive_id_hint": scan.get("archive_id_hint", ""), "fingerprint_policy": "balanced",
            "created_utc": inventory["created_utc"]}}
        return out

    def verify(self, ctx, plan, output):
        report = read_json(plan.data["report"])
        labels = [c["label"] for c in report["captures"]]
        issues = []
        if not labels or len(set(labels)) != len(labels):
            issues.append("capture labels missing or not unique")
        for cap in report["captures"]:
            if "tbc" not in cap["files"] or "json" not in cap["files"]:
                issues.append(f"{cap['label']}: TBC/JSON pair incomplete")
        return issues

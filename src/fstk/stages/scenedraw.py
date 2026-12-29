"""The pictures of a redrawn scene, made once and used by its preview and by the finished file alike (ADR 0050)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import uuid
from pathlib import Path

import numpy as np

from fstk.core.errors import ArtifactError, FstkError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json, read_json
from fstk.media import hybrid, remake, rife, scenes
from fstk.media.cadence_map import ivtc_vpy_script, parse_ranges

LOG = logging.getLogger("fstk.scenes")
AT_ONCE = 48                       # pictures held in memory at a time
VERSION = "1"                      # of how a scene is drawn: another one draws anew


def chosen(ctx, m) -> list[scenes.Scene]:
    """The scenes a person chose to have redrawn, in order; stretches chosen as interpolated before CP336 included."""
    out = [scenes.Scene.from_dict(x) for x in (m.get("video.scene_redraws") or [])]
    old = {k for k, v in (m.get("video.hybrid_choices") or {}).items() if v == hybrid.INTERPOLATE}
    if old and m.artifact("hybrid_plan"):
        for s in read_json(ctx.artifact_path("hybrid_plan", m))["segments"]:
            seg = hybrid.Segment.from_dict(s)
            if seg.active and str(seg.first_cycle) in old:
                scene = of_segment(seg)
                if all(scene.last < x.first or scene.first > x.last for x in out):
                    out.append(scene)
    return sorted(out, key=lambda s: s.first)


def of_segment(seg: hybrid.Segment) -> scenes.Scene:
    a, b = seg.source_frames
    return scenes.Scene(a, b - 1, scenes.I60 if seg.kind == hybrid.VIDEO_I else scenes.P30)


def known(ctx, m) -> set[tuple[int, int]] | None:
    """(first, last) of the scenes the episode's measurements list now; None when there are none to go by."""
    path = ctx.root("reports") / "film-video.json"
    if not m.artifact("hybrid_plan") or not path.is_file():
        return None
    segs = [hybrid.Segment.from_dict(x) for x in read_json(ctx.artifact_path("hybrid_plan", m))["segments"]]
    return {(r["first"], r["last"]) for r in scenes.offered(read_json(path), segs)} | {
        (s.first, s.last) for s in (of_segment(x) for x in segs if x.active)}


def ingredients(ctx, m) -> dict:
    """What the pictures of any scene of this episode are made from."""
    trims = sorted(ctx.root("reports").glob("video-trim-*.json"))
    return {"master": str(ctx.artifact_path("stack_master", m)), "pad": int(m.require("audio.pad_frames")),
            "head": int(m.require("video.head_trim")), "frames": int(m.require("video.frames")),
            "ranges": parse_ranges(ctx.artifact_path("di_map", m).read_text(encoding="utf-8")) if m.artifact("di_map") else [],
            "repair": read_json(trims[-1])["repair"] if trims else "none", "field_order": m.require("video.field_order")}


def draw(ctx, scene: scenes.Scene, made: dict, *, report=None) -> dict | None:
    """The scene's part for ``scenes.layer`` ({"drawn", "real", "order", "kept"}), from the probe folder when it was drawn
    before. None when no output frame lies in it. Raises when RIFE cannot run here."""
    order = scenes.slots(scene, made["head"], made["frames"])
    if not order:
        return None
    source = ivtc_vpy_script(made["master"], made["pad"], 0, 0, [tuple(r) for r in made["ranges"]], made["repair"],
                             field_order=made["field_order"], stop="fields" if scene.kind == scenes.I60 else "frames")
    st = Path(made["master"]).stat()
    key = hashlib.sha256(json.dumps([VERSION, source, st.st_size, order, rife.SHA256, scenes.LEAST, scenes.SHARE,
                                     scenes.AREA_SHARE]).encode()).hexdigest()[:12]
    folder = ctx.root("probe") / f"scene-{scene.key}-{key}"
    if (part := _kept(folder, key)) is not None:
        return part
    if why := rife.problem():
        raise ArtifactError(f"{rife.NAME} cannot be used on this computer: {why}")
    work = folder.with_name(f"{folder.name}.{uuid.uuid4().hex[:6]}.tmp")
    work.mkdir(parents=True)
    try:
        _make(ctx, order, source, work, key, report or (lambda *_a: None))
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
        os.replace(work, folder)
    except OSError:
        if _kept(folder, key) is None:                   # the preview and the finished file drew it at the same time
            raise
    finally:
        shutil.rmtree(work, ignore_errors=True)
    part = _kept(folder, key)
    if part is None:
        raise ArtifactError(f"the redrawn scene could not be kept in {folder.name}")
    return part


def _kept(folder: Path, key: str) -> dict | None:
    try:
        doc = read_json(folder / "scene.json")
        if doc["key"] != key or any((folder / n).stat().st_size != size for n, size in doc["files"].items()):
            return None
        return {"drawn": str(folder / "drawn.mkv") if "drawn.mkv" in doc["files"] else None,
                "real": str(folder / "real.mkv") if "real.mkv" in doc["files"] else None,
                "order": [tuple(o) for o in doc["order"]], "kept": doc["kept"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _make(ctx, order: list, source: str, work: Path, key: str, report) -> None:
    from fstk.tools import process

    vs, ff = ctx.tool("vapoursynth"), ctx.tool("ffmpeg")
    script = work / "pictures.vpy"
    atomic_write_bytes(script, source.encode("utf-8"))
    info = vs.info(script)
    w, h = int(info["width"]), int(info["height"])
    real = [i for _n, i, share in order if not share]
    files, kept = {}, 0
    if real:
        # the scene's own pictures go straight from the chain into the file, never through RGB
        pick = work / "real.vpy"
        atomic_write_bytes(pick, remake.selection_script(str(script), real).encode("utf-8"))
        res = vs.encode(pick, ["-map", "0:v:0", "-c:v", "ffv1", "-level", "3", "-g", "1", str(work / "real.mkv")],
                        name="scene-real", cancel=ctx.cancel)
        ctx.check_cancel()
        if res.returncode != 0 or not (work / "real.mkv").is_file():
            raise ArtifactError(f"the scene's own pictures could not be written ({res.describe()})")
        files["real.mkv"] = (work / "real.mkv").stat().st_size
    wanted = [(i, share) for _n, i, share in order if share]
    if wanted:
        out = process.Stream([str(ff.ffmpeg), "-y", "-hide_banner", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt",
                              "rgb48le", "-s", f"{w}x{h}", "-r", "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g",
                              "1", "-pix_fmt", "rgb48le", str(work / "drawn.mkv")], write=True, cancel=ctx.cancel)
        try:
            done = 0
            while done < len(wanted):
                ctx.check_cancel()
                first = wanted[done][0]
                now = [x for x in wanted[done:done + 2 * AT_ONCE] if x[0] + 1 - first < AT_ONCE]
                pictures = vs.frames(script, first, now[-1][0] + 1, width=w, height=h, name="scene-pictures", cancel=ctx.cancel)
                got = rife.series(pictures, [(i - first, share) for i, share in now], work=work / "rife", cancel=ctx.cancel,
                                  log_path=ctx.log_dir / "rife.log" if ctx.log_dir else None)
                for (i, share), img in zip(now, got, strict=True):
                    img, part = scenes.guard(img, pictures[i - first], pictures[i - first + 1], share)
                    kept += part > 0
                    out.write(np.ascontiguousarray(img, "<u2").tobytes())
                done += len(now)
                report(done / len(wanted))
            code = out.finish()
        except BaseException:
            out.finish(5.0)
            raise
        if code != 0:
            raise ArtifactError(f"the drawn pictures could not be written (FFmpeg exit {code})")
        files["drawn.mkv"] = (work / "drawn.mkv").stat().st_size
    if (n := sum(ff.count_packets(work / name) for name in files)) != len(order):
        raise ArtifactError(f"the redrawn scene has {n} pictures, expected {len(order)}")
    count = {"r": 0, "d": 0}
    rows = []
    for n, _i, share in order:
        which = "d" if share else "r"
        rows.append([n, which, count[which]])
        count[which] += 1
    shutil.rmtree(work / "rife", ignore_errors=True)
    atomic_write_json(work / "scene.json", {"schema": "fstk-scene-v1", "key": key, "files": files, "order": rows, "kept": kept})


def parts(ctx, m, wanted: list[scenes.Scene], *, report=None) -> tuple[list[dict], list[dict]]:
    """(parts for the script, what became of each scene). A scene that cannot be drawn here stays as it is, and is said to:
    the earlier way (MVTools) broke lines and letters, so it is no stand-in."""
    if not wanted:
        return [], []
    made, out, rows, now = ingredients(ctx, m), [], [], known(ctx, m)
    for k, s in enumerate(wanted):
        row = s.as_dict()
        if now is not None and (s.first, s.last) not in now:
            # chosen for an earlier master: at these frames there may be a cut now
            rows.append(row | {"status": "left as it is", "why": "the scenes were measured again since it was chosen; choose it "
                               "again in the final review"})
            continue
        try:
            got = draw(ctx, s, made, report=(lambda x, k=k: report((k + x) / len(wanted), k)) if report else None)
        except FstkError as exc:
            ctx.check_cancel()
            LOG.warning("scene %s stays as it is: %s", s.key, exc)
            rows.append(row | {"status": "left as it is", "why": str(exc)[:300]})
            continue
        if got is None:
            rows.append(row | {"status": "outside the episode"})
            continue
        out.append(got)
        rows.append(row | {"status": "redrawn", "output": [got["order"][0][0], got["order"][-1][0]],
                           "drawn": sum(o[1] == "d" for o in got["order"]), "real": sum(o[1] == "r" for o in got["order"]),
                           "partly_real": got["kept"], "method": rife.NAME})
    return out, rows

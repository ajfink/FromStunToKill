"""``video-quality``: measure the picture, decide what (if anything) to apply, build the finishing script.

Runs on the resolved chain (the exact frames that would be encoded). Everything it applies is
chosen from measurements and gated by grain retention — original grain is paramount:

* dropout concealment — LD-only: a defect rectangle is copied from the previous/next *LaserDisc* frame
  (real grain), accepted only if the surround matches and the copied grain strength equals the ring's;
* chroma-only temporal denoise — luma (where the grain lives) is never touched; applied only when the
  measured chroma noise exceeds a trigger; the stage proves the luma plane is bit-identical;
* active-area crop and SAR/DAR lock — measured per episode, the DVD (when present) is the aspect reference;
* levels / color — measured and compared with the DVD; reported, never altered.
"""
from __future__ import annotations

import logging
import shutil
import zlib
from fractions import Fraction
from pathlib import Path
from statistics import median

import numpy as np

from fstk.core.errors import ArtifactError, GateError, ToolError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json, read_json
from fstk.core.timeutil import utc_now_iso, utc_stamp
from fstk.media import remake
from fstk.media.finish import CHROMA_CLEANUP, finish_script
from fstk.quality import cards, conceal, framereview, geometry, look, measure, mend

from .base import ArtifactExists, SpaceNeed, Stage, StepOutput, StepPlan, ValueSet, register

LOG = logging.getLogger("fstk.quality")

SCHEMA = "fstk-video-quality-v1"
#: Chroma cleanup modes (ADR 0025): "auto" and "on" both clean every episode (the chroma test found it helped on
#: every stretch of five episodes, stacked and single, so there is no threshold to decide on); "off" leaves chroma.
CHROMA_MODES = ("auto", "on", "off")
CHROMA_LITTLE_EFFECT = 0.10     # the report says so when the cleanup takes less than 10 % of the color noise away
FRAME_DEFECT_CAP = 0.02         # a frame with > 2 % flagged pixels is a flash/scene event, not a dropout
MAX_DEFECT_HEIGHT = 14
CAPTION_ROWS = 6                # the rows of the disc's caption signal: always cut off, never worth a repair
AROUND = 3                      # frames on either side that a decision about a frame looks at
SAMPLE_COUNT = 36
GEOMETRY_SAMPLE_COUNT = 120   # frames kept for the crop measurement (top band, side edges); cheap: every frame is read
METRIC_STRIDE = 24
METRICS = ("grain", "chroma", "cross", "cross_excess")
FULL_SCAN = "video-quality-kept"        # the last whole scan, kept for a remake with a few other frames (ADR 0049)
#: the person's letterbox choice (Episode › Crop the letterbox bars), an input so a change redoes the measurement
LETTERBOX_FILE = "letterbox-choice.json"
GRAIN_SAMPLE_FLOOR = 4


def sample_indices(frames: int, count: int = SAMPLE_COUNT) -> list[int]:
    if frames < 8:
        return list(range(1, max(frames - 1, 1)))
    return sorted({round(v) for v in np.linspace(frames * 0.02, frames * 0.98, count)})


def pix_name(fmt: str | None) -> str:
    return {"YUV422P10": "yuv422p10le", "YUV420P10": "yuv420p10le"}.get(fmt or "", "")


LIKELY_KEPT = 200               # left-over spots that look like real dropouts, plainest first, that the report keeps


def spread(items: list, limit: int) -> list:
    """At most ``limit`` items spread evenly over the list (order kept). The first ``limit`` of 192,603 left-over
    dropouts all lay in the opening 12 s, so the report's "worst moments" never left the first minute (S02E06)."""
    if len(items) <= limit:
        return list(items)
    if limit < 2:
        return items[:max(limit, 0)]
    return [items[i * (len(items) - 1) // max(limit - 1, 1)] for i in range(limit)]


#: The scan saves where it is every this many frames (a few minutes of work at 4–50 frames a second), so an
#: interrupted run continues there instead of reading a three-hour episode again from frame 0.
CHECKPOINT_EVERY = 3000
#: Frames re-read before the resume point: a decision looks at three frames on either side (``_Window``), and still lettering
#: (``cards.Finder``) is seen only after a while.
REPLAY_FRAMES = 240
#: part of the scan's key: another number and a scan kept by an earlier version is not used (2: ADR 0051, 3: ADR 0052)
SCAN_VERSION = 3


def _plain(obj):
    """JSON-ready copy: numpy numbers become Python numbers."""
    if isinstance(obj, dict):
        return {str(k): _plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_plain(v) for v in obj]
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


class ScanCheckpoint:
    """The video-quality scan's saved progress: a JSON of the plain results plus the sampled luma frames (npz).

    Valid only for the same chain script text, frame count and concealment setting; anything else starts over.
    Written atomically (both files, then the JSON naming the npz), removed when the step finishes."""

    def __init__(self, folder: Path, script: Path, d: dict):
        import hashlib

        self.folder = Path(folder)
        text = Path(script).read_bytes() if Path(script).is_file() else b""
        self.key = hashlib.sha256(text + self.settings(d).encode()).hexdigest()

    @staticmethod
    def settings(d: dict) -> str:
        return f"|{SCAN_VERSION}|{d['frames']}|{d['conceal']}|{d['chroma']}|{bool(d.get('lossless_on'))}"

    @property
    def doc(self) -> Path:
        return self.folder / "scan.json"

    def load(self) -> dict | None:
        try:
            doc = read_json(self.doc)
            if doc.get("key") != self.key:
                return None
            with np.load(self.folder / doc["samples"]) as z:
                samples = {int(k[1:]): z[k] for k in z.files if k[0] == "f"}
                spots = {int(k[1:]): z[k] for k in z.files if k[0] == "d"}
                places = [cards.Place(**p, mask=z[f"m{i}"]) for i, p in enumerate(doc["places"])]
            return {"next": int(doc["next"]), "samples_y": samples, "found": int(doc["found"]),
                    "metrics": {k: list(v) for k, v in doc["metrics"].items()}, "flagged": list(doc["flagged"]),
                    "fixes": [conceal.Fix(**f) for f in doc["fixes"]], "residual": list(doc["residual"]),
                    "dots": spots, "places": places, "more": dict(doc.get("more") or {})}
        except Exception:                      # missing, damaged or from another chain: scan from the start
            return None

    def save(self, nxt: int, samples_y, metrics, found, flagged, fixes, residual, dots: dict | None = None,
             places: list | None = None, more: dict | None = None) -> None:
        import contextlib
        import dataclasses
        import io

        self.folder.mkdir(parents=True, exist_ok=True)
        name = f"samples-{nxt}.npz"
        buf = io.BytesIO()
        np.savez(buf, **{f"f{i}": y for i, y in samples_y.items()}, **{f"d{i}": v for i, v in (dots or {}).items()},
                 **{f"m{i}": p.mask for i, p in enumerate(places or [])})
        atomic_write_bytes(self.folder / name, buf.getvalue())
        old = None
        with contextlib.suppress(Exception):
            old = read_json(self.doc).get("samples")
        atomic_write_json(self.doc, _plain({"key": self.key, "next": nxt, "samples": name, "found": found,
                                            "metrics": metrics, "flagged": flagged,
                                            "fixes": [dataclasses.asdict(f) for f in fixes], "residual": residual,
                                            "places": [{"first": p.first, "last": p.last, "letters": p.letters, "area": p.area}
                                                       for p in places or []],
                                            "more": more or {}, "saved_utc": utc_now_iso()}))
        if old and old != name:
            with contextlib.suppress(OSError):
                (self.folder / old).unlink()

    def clear(self) -> None:
        import shutil

        shutil.rmtree(self.folder, ignore_errors=True)


@register
class VideoQuality(Stage):
    id = "video-quality"
    tools = ("ffmpeg", "vapoursynth")
    title = "Picture quality: measure, conceal dropouts, crop/aspect lock, chroma cleanup"
    description = ("One sequential pass over the chain: levels, grain, chroma noise, dropouts, active "
                   "area. Builds the finishing script (LD-only dropout concealment, letters of credits cleaned from their whole card, locked crop, MVTools chroma "
                   "cleanup, ADR 0025) and measures color noise and flicker before and after. Never alters luma "
                   "grain; the DVD is only a measuring reference.")
    requires = (ValueSet("video.frames"), ArtifactExists("encode_script"))
    writes = ("quality.crop", "quality.sar", "quality.dar", "quality.dropouts_found", "quality.dropouts_fixed",
              "quality.chroma_denoise")
    writes_artifacts = ("finish_script", "quality_fixes", "quality_video_report", "lossless_intermediate",
                        "lossless_script")
    resource = "compute"
    review = "flagged-frames"
    review_when = "only when frames look damaged, or when frames were made again as a person asked"
    redo_from = "frame-fixes"

    def review_evidence(self, outputs: list[Path]) -> list[Path]:
        """The report and the script, not the lossless picture beside them (tens of GB, and it may be deleted later)."""
        return [p for p in outputs if (p.name.startswith("quality-video-") and p.suffix == ".json")
                or (p.name.startswith("ivtc-finish-") and p.suffix == ".vpy")]

    def still_current(self, step_state: dict) -> str | None:
        """A picture finished before CP302 can still carry the caption band at the top (S03E17)."""
        for fp in step_state.get("outputs", []):
            path = Path(fp.get("path", ""))
            if path.name.startswith("quality-video-") and path.suffix == ".json":
                try:
                    if geometry.band_was_missed(read_json(path)):
                        return "the caption band at the top of the picture was not cut"
                except (OSError, ValueError):
                    return None
        return None

    def plan(self, ctx, params):
        m = ctx.manifest
        from .framefix import resolve_chain

        base = resolve_chain(ctx, m)     # encode script → operator fixes, each verified
        run = utc_stamp()[:15].lower()
        slug = ctx.episode.slug
        outs = {"script": ctx.root("scripts") / f"ivtc-finish-{slug}-{run}.vpy",
                "fixes": ctx.root("reports") / f"quality-fixes-{slug}-{run}.tsv",
                "report": ctx.root("reports") / f"quality-video-{run}.json",
                "dots": ctx.root("work") / f"dots-{slug}-{run}.mkv", "cards": ctx.root("work") / f"cards-{slug}-{run}.mkv"}
        lossless = m.get("mode.lossless_intermediate") is True
        space = None
        if lossless:
            outs["lossless"] = ctx.root("work") / f"chain-lossless-{slug}-{run}.mkv"
            outs["lossless_script"] = ctx.root("scripts") / f"lossless-source-{slug}-{run}.vpy"
            outs["patch"] = ctx.root("work") / f"chain-patch-{slug}-{run}.mkv"
            frames = int(m.require("video.frames"))
            from fstk.workflow.plans import MASTER_BYTES_PER_STACK_FRAME

            space = SpaceNeed("work", round(frames * MASTER_BYTES_PER_STACK_FRAME / 2**30, 2),
                              f"lossless intermediate: {frames} frames × {MASTER_BYTES_PER_STACK_FRAME} B "
                              "(FFV1, as the stack master measured)")
        for p in outs.values():
            if p.exists():
                raise GateError(f"refusing to overwrite {p}")
        # The lossless intermediate is a speed-up for the encode: when the frames written before an interruption
        # cannot be proven complete, the encode reads the chain instead (same pictures) and the step must not fail
        # for the missing file (Legion 2026-12-03, S02E15: a restart mid-scan failed a finished 38-minute pass).
        optional = [outs[k] for k in ("dots", "cards", "lossless", "lossless_script", "patch") if k in outs]
        letterbox_file = ctx.root("reports") / LETTERBOX_FILE
        extra = [letterbox_file] if letterbox_file.is_file() else []      # a changed choice redoes this step
        data = {"base": str(base), **{k: str(v) for k, v in outs.items()},
                "frames": m.require("video.frames"), "chroma": m.get("mode.chroma_output") or "422",
                "dvd": bool(m.get("mode.dvd_reference_available") is True and m.get("video.dvd_alignment")
                                          and m.artifact("dvd")),
                "chroma_mode": _chroma_mode(params),
                "lossless_on": lossless, "letterbox": m.get("mode.letterbox_crop") is True,
                "conceal": bool(params.get("conceal", True))}
        _store, again = self._full_scan(ctx, base, data) if (ctx.root("work") / FULL_SCAN / "scan.json").is_file() else (None, None)
        if again is not None:                            # nothing large is written: a few frames and the scripts
            data["reserved"], space = False, None
        what = (f"look again at {len(again['changed'])} changed frame(s) + finish script" if again is not None else
                "measure + finish script" + (" + lossless intermediate" if lossless else ""))
        return StepPlan(self.id, params, inputs=[base, *extra], space=space,
                        outputs=[p for p in outs.values() if p not in optional], optional_outputs=optional,
                        summary=what, data=data)

    # ------------------------------------------------------------------ the pass
    def _scan(self, ctx, vs, script: Path, d: dict, info: dict, checkpoint: ScanCheckpoint | None = None,
              lossless: dict | None = None):
        """``lossless``: {"folder": segments, "ffmpeg": exe, "ff": FFmpeg} to write the chain's frames to FFV1 as
        they are read; set to {"ok": bool, "note": str} on return."""
        frames = int(info["frames"])
        want = set(sample_indices(frames)) | set(sample_indices(frames, GEOMETRY_SAMPLE_COUNT))
        samples_y: dict[int, np.ndarray] = {}
        metrics = {"grain": [], "chroma": [], "cross": [], "cross_excess": [], **{f"{k}_at": [] for k in METRICS}}
        found = 0
        flagged_frames: list[dict] = []
        fixes: list[conceal.Fix] = []
        residual: list[dict] = []
        dots: dict[int, np.ndarray] = {}     # frame -> places of its dots in the picture, flattened
        finder = cards.Finder()
        resume_at = 0
        saved = checkpoint.load() if checkpoint is not None else None
        if saved is not None:
            resume_at = saved["next"]
            samples_y, metrics, found = saved["samples_y"], saved["metrics"], saved["found"]
            metrics.setdefault("cross_excess", [])           # a scan saved before CP217
            for k in METRICS:                                # and before CP335: without the places it is not reused
                metrics.setdefault(f"{k}_at", [])
            flagged_frames, fixes, residual, dots = saved["flagged"], saved["fixes"], saved["residual"], saved["dots"]
            finder.places = saved["places"]
            ctx.resume_from(resume_at / max(frames, 1) * 0.8,
                            f"continuing the scan at frame {resume_at}/{frames} (frames before it were scanned by "
                            "the interrupted run; re-reading the last few to rebuild the dropout window)")
        # the frames before the resume point that the first decisions look at are read again, not measured again
        first = max(0, resume_at - REPLAY_FRAMES)
        writer = self._lossless_writer(ctx, lossless, resume_at, first) if lossless else None
        kw = {"tee": writer} if writer is not None else {}
        planes = vs.iter_planes(script, first, None, cancel=ctx.cancel, **kw) if first else \
            vs.iter_planes(script, cancel=ctx.cancel, **kw)
        try:
            result = self._scan_frames(ctx, planes, first, resume_at, frames, want, samples_y, metrics, found,
                                       flagged_frames, fixes, residual, dots, finder, d, checkpoint)
        except BaseException:
            if writer is not None:
                writer.abort()
            raise
        if writer is not None:
            code = writer.close()
            if code != 0:
                lossless.update(ok=False, note=f"the FFV1 writer ended with exit code {code}")
            else:
                lossless.update(ok=True, note="")
        return result

    def _lossless_writer(self, ctx, lossless: dict, resume_at: int, first: int):
        import shutil

        from fstk.tools import lossless as ll

        folder = Path(lossless["folder"])
        done = self._finished_lossless(lossless)
        if done is not None:                          # an earlier run finished it and failed after that
            shutil.rmtree(folder, ignore_errors=True)
            lossless.update(ok=True, note="", finished=str(done))
            return None
        if resume_at and not ll.prepare_resume(lossless["ff"], folder, resume_at):
            shutil.rmtree(folder, ignore_errors=True)
            lossless.update(ok=False, note="the frames the interrupted run wrote could not be proven complete; "
                                           "the encode reads the chain this time")
            return None
        if not resume_at:
            shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        log = (ctx.log_dir / "lossless-writer.log") if ctx.log_dir else None
        if log is not None:
            log.parent.mkdir(parents=True, exist_ok=True)
        return ll.SegmentWriter(lossless["ffmpeg"], folder / f"seg-{resume_at}.mkv", first_index=first,
                                write_from=resume_at, log=log)

    @staticmethod
    def _finished_lossless(lossless: dict) -> Path | None:
        """The whole intermediate an earlier run of this step wrote from the same chain, if it is still there
        unchanged. (Legion 2026-12-21, S01E20: the run failed in the proof after it; the next one found no segments,
        gave the intermediate up and the encode ran the slow chain with 27.6 GB of finished frames beside it.)"""
        try:
            rec = read_json(lossless["done"])
            path = Path(rec["file"])
            st = path.stat()
            same = (rec["key"], rec["bytes"], rec["mtime_ns"]) == (lossless["key"], st.st_size, st.st_mtime_ns)
            return path if same else None
        except Exception:                              # no record, or no file: nothing to reuse
            return None

    def _scan_frames(self, ctx, planes, first, resume_at, frames, want, samples_y, metrics, found, flagged_frames,
                     fixes, residual, dots, finder, d, checkpoint):
        last = first - 1
        # a decision about frame n is made when frame n + 3 was read: those before resume_at - 3 were made
        window = _Window(self, first, frames, metrics, d["conceal"], (fixes, residual, flagged_frames), dots,
                         wanted=lambda n: n >= resume_at - AROUND)
        for i, p in enumerate(planes, start=first):
            last = i
            if d["conceal"]:
                finder.take(i, p.y)
            if i < resume_at:
                window.take(i, p.y)
                continue
            if checkpoint is not None and i > resume_at and i % CHECKPOINT_EVERY == 0:
                checkpoint.save(i, samples_y, metrics, found + window.found, flagged_frames, fixes, residual, dots, finder.places)
            if i % 240 == 0:
                ctx.report(i / max(frames, 1) * 0.8, f"scanning frame {i}/{frames}")
            if i in want:
                samples_y[i] = p.y.copy()
            if i % METRIC_STRIDE == 0:
                for key, v in _metrics_of(p).items():
                    metrics[key].append(v)
                    metrics[f"{key}_at"].append(i)
            window.take(i, p.y)
        ctx.check_cancel()
        if last != frames - 1:
            # the chain ended early: the scan is not of the whole episode, so nothing is decided from it
            raise ArtifactError(f"the scan read frames up to {last}, the chain has {frames}: run video-quality again")
        return samples_y, metrics, found + window.found, fixes, residual, flagged_frames, dots, finder.places

    @staticmethod
    def _decide(jc, frames, y, mask, both_off, grain, fixes, residual, flagged) -> int:
        """What is done about the spots of frame ``jc``; how many spots there were. ``y(n)``: the luma of a frame with its dots
        mended, ``mask(n)``: its spots, ``both_off(n)``: the spots of n and n + 1 at the same place."""
        yc, mc, ym, yn = y(jc), mask(jc), y(jc - 1), y(jc + 1)
        boxes = []
        limit = conceal.expected_cost(grain)
        if mc.any():
            boxes = [b for b in _boxes(mc) if b.h <= MAX_DEFECT_HEIGHT]
            if mc.mean() > FRAME_DEFECT_CAP:
                flagged.append({"frame": jc, "reason": "flash/scene event (defect area cap)", "spots": len(boxes)})
                return len(boxes)
        inside = 1 <= jc < frames - 1
        resid = measure._residual(yc) if boxes else None      # once per frame, not once per defect
        sources = {-1: (ym, mask(jc - 1)), 1: (yn, mask(jc + 1))} if boxes else {}
        for b in boxes:
            if mend.neighbors_are_off(y(jc - 2), ym, yc, yn, y(jc + 2), b, mc):
                residual.append({"frame": jc, "x": b.x, "y": b.y, "w": b.w, "h": b.h, "strength": 0.0,
                                 "reason": "the frames around it are the ones that differ"})
                continue
            fix, why = conceal.plan_fix(jc, yc, sources, b, max_cost=limit, cur_mask=mc, cur_residual=resid)
            strength = measure.dropout_strength(ym, yc, yn, mc, b)
            if strength and inside and b.y + b.h > CAPTION_ROWS:
                # a disc dropout: more of its line is hit than the part that stands out
                mended, why_not = mend.line(jc, yc, sources, b, mc, max_cost=limit)
                if mended:
                    fixes += [f for f in mended if f not in fixes[-200:]]
                    continue
                why = why_not if fix is None else why
            if fix is not None and inside:
                fixes.append(fix)
                continue
            residual.append({"frame": jc, "x": b.x, "y": b.y, "w": b.w, "h": b.h, "reason": why, "strength": strength})
        # the same spot damaged in this frame and the next, or in this one and the one before
        for other in (jc + 1, jc - 1) if inside else ():
            both = both_off(min(jc, other))
            if not both.any() or both.mean() > FRAME_DEFECT_CAP:
                continue
            before, after = y(min(jc, other) - 1), y(max(jc, other) + 1)
            src = -1 if other > jc else 1                       # the undamaged frame next to this one
            for b in _boxes(both):
                if b.h > MAX_DEFECT_HEIGHT or b.y + b.h <= CAPTION_ROWS:
                    continue
                strength = min(measure.dropout_strength(before, x, after, both, b) for x in (yc, y(other)))
                if not strength:
                    continue
                boxes.append(b)
                mended, why = mend.line(jc, yc, {src: (y(jc + src), mask(jc + src))}, b, both, max_cost=limit)
                if mended:
                    fixes += [f for f in mended if f not in fixes[-200:]]
                else:
                    residual.append({"frame": jc, "x": b.x, "y": b.y, "w": b.w, "h": b.h, "strength": strength,
                                     "reason": f"in two frames in a row; {why}"})
        return len(boxes)

    # ------------------------------------------------------------------ a few frames made again (ADR 0049)
    @staticmethod
    def _full_scan(ctx, base: Path, d: dict) -> tuple[ScanCheckpoint, dict | None]:
        """Where the last whole scan is kept, and what it holds when only the operator's frame fixes differ now: its scan,
        its lossless picture and the frames that are different."""
        store = ScanCheckpoint(ctx.root("work") / FULL_SCAN, base, d)
        text = base.read_text(encoding="utf-8")
        parts = remake.fixed_frames(text)
        if parts is None:
            store.key = ""
            return store, None
        store.key = f"{store.settings(d)}|{parts[0]}"
        saved = store.load()
        if saved is None or saved["next"] != int(d["frames"]) or any(f"{k}_at" not in saved["metrics"] or
                len(saved["metrics"][f"{k}_at"]) != len(saved["metrics"][k]) for k in METRICS):
            return store, None
        changed = parts[1] | set(saved["more"].get("fixed") or [])
        if not remake.few(changed, int(d["frames"])):
            return store, None
        kept = saved["more"].get("lossless") or {}
        if d.get("lossless_on"):
            try:
                st = Path(kept["file"]).stat()
                if (st.st_size, st.st_mtime_ns) != (kept["bytes"], kept["mtime_ns"]):
                    return store, None
            except (KeyError, OSError, TypeError):
                return store, None
        return store, {"scan": saved, "changed": sorted(changed), "lossless": kept.get("file") if d.get("lossless_on") else None}

    def _rescan(self, ctx, vs, ff, base: Path, d: dict, info: dict, again: dict):
        """The whole scan's result with the changed frames, and the decisions that look at them, made anew. None when a
        frame that should be the same is not: then nothing of the old scan is used. Also the lossless picture's patch."""
        frames, saved, changed = int(info["frames"]), again["scan"], set(again["changed"])
        metrics, samples_y = {k: list(v) for k, v in saved["metrics"].items()}, dict(saved["samples_y"])
        redo = remake.spread(changed, AROUND, frames)
        for n in changed:                                # a changed frame whose grain was measured sets the limit for a while
            if n % METRIC_STRIDE == 0:
                redo |= set(range(max(0, n - AROUND), min(frames, n + METRIC_STRIDE)))
        writer = None
        if again["lossless"]:
            from fstk.tools import lossless as ll
        if again["lossless"] and changed:
            Path(d["patch"]).parent.mkdir(parents=True, exist_ok=True)
            writer = ll.SegmentWriter(getattr(ff, "ffmpeg", "ffmpeg"), Path(d["patch"]), first_index=0, write_from=0)
        fixes = [f for f in saved["fixes"] if f.frame not in redo]
        residual = [r for r in saved["residual"] if r["frame"] not in redo]
        flagged = [f for f in saved["flagged"] if f["frame"] not in redo]
        dots = {n: v for n, v in saved["dots"].items() if n not in redo}
        runs = remake.ranges(remake.spread(redo, AROUND, frames))
        old_script = None
        if again["lossless"]:
            old_script = Path(d["lossless_script"]).with_suffix(".check.vpy")
            atomic_write_bytes(old_script, ll.source_script(Path(again["lossless"]), "").encode("utf-8"))
        try:
            for r, (lo, hi) in enumerate(runs):
                ctx.check_cancel()
                ctx.report(0.05 + 0.7 * r / len(runs), f"the frames around fix {r + 1} of {len(runs)}", way="few")
                at = {"n": lo}

                def keep(kind, data, at=at):
                    if kind == "header":
                        if writer.header is None:
                            writer("header", data)
                        return
                    if at["n"] in changed:
                        writer("frame", data)
                    at["n"] += 1

                before = vs.iter_planes(old_script, lo, hi, cancel=ctx.cancel) if old_script is not None else None
                now = _Window(self, lo, frames, metrics, d["conceal"], (fixes, residual, flagged), dots, wanted=redo.__contains__)
                n = lo - 1
                for n, p in enumerate(vs.iter_planes(base, lo, hi, cancel=ctx.cancel, **({"tee": keep} if writer else {})),
                                      start=lo):
                    if before is not None:               # the frames around them must be the very ones that were kept
                        q = next(before, None)
                        if q is None or (n not in changed and not (np.array_equal(p.y, q.y) and np.array_equal(p.u, q.u)
                                                                    and np.array_equal(p.v, q.v))):
                            if writer is not None:
                                writer.abort()
                            return None
                    if n in changed and n in samples_y:
                        samples_y[n] = p.y.copy()
                    if n in changed and n % METRIC_STRIDE == 0:
                        _replace_metrics(metrics, n, _metrics_of(p))
                    now.take(n, p.y)
                if n != hi:
                    raise ArtifactError(f"the chain gave the frames {lo}..{n}, not {lo}..{hi}")
        except BaseException:
            if writer is not None:
                writer.abort()
            raise
        finally:
            if old_script is not None:
                old_script.unlink(missing_ok=True)
        if writer is not None:
            code = writer.close()
            if code != 0 or writer.written != len(changed) or ll.frame_count(ff, Path(d["patch"]),
                                                                             expected=len(changed)) != len(changed):
                return None

        def order(x):
            return x.frame if isinstance(x, conceal.Fix) else x["frame"]

        fixes, residual, flagged = sorted(fixes, key=order), sorted(residual, key=order), sorted(flagged, key=order)
        return samples_y, metrics, 0, fixes, residual, flagged, dots, saved["places"]

    def run(self, ctx, plan):
        d = plan.data
        m = ctx.manifest
        vs, ff = ctx.tool("vapoursynth"), ctx.tool("ffmpeg")
        base = Path(d["base"])
        info = vs.info(base)
        if info["frames"] != d["frames"]:
            raise ArtifactError(f"script reports {info['frames']} frames but video.frames={d['frames']}")
        checkpoint = ScanCheckpoint(ctx.root("work") / "video-quality-scan", base, d)
        lossless = ({"folder": checkpoint.folder / "lossless", "ffmpeg": getattr(ff, "ffmpeg", "ffmpeg"), "ff": ff,
                     "done": checkpoint.folder / "lossless-done.json", "key": checkpoint.key}
                    if d.get("lossless_on") else None)
        store, again = self._full_scan(ctx, base, d)
        result, source_text, lossless_report = None, base.read_text(encoding="utf-8"), None
        if again is not None:
            result = self._rescan(ctx, vs, ff, base, d, info, again)
            if result is not None and again["lossless"]:
                source_text, lossless_report = self._patched_lossless(source_text, d, again)
            elif result is None:
                again = None
                if d.get("patch"):
                    Path(d["patch"]).unlink(missing_ok=True)
                LOG.info("frames that should be as before are not: the whole episode is scanned again")
                ctx.report(0.0, "scanning the whole episode again", way="")
        if result is None:
            if lossless is not None and d.get("reserved") is False:
                need = int(d["frames"]) * _lossless_bytes()
                if shutil.disk_usage(ctx.root("work")).free < need:
                    raise ArtifactError(f"the whole episode has to be scanned again, which writes about {need / 2**30:.0f} GiB, "
                                        "and the working drive does not have that much free")
            result = self._scan(ctx, vs, base, d, info, checkpoint, lossless)
            if lossless is not None:
                source_text, lossless_report = self._finish_lossless(ctx, base, d, lossless)
            self._keep_scan(store, base, d, result, lossless_report)
        samples_y, metrics, found, fixes, residual, flagged, dots, places = result
        lettering, refused = self._lettering(ctx, vs, base, d, places, info, source_text, again["changed"] if again else [])
        ctx.report(0.82, "levels, geometry, decisions")

        main = set(sample_indices(info["frames"]))
        geometry_ys = [samples_y[i] for i in sorted(samples_y)]
        samples_y = {i: y for i, y in samples_y.items() if i in main}   # levels and the DVD as before (36 frames)
        ys = list(samples_y.values())
        crop, crop_detail = geometry.ld_crop(geometry_ys)
        # levels are the picture's, without the LD's black side strips and blanked rows (Minty 2026-12-23, S02E05:
        # "crushed blacks" and a black point 15 codes low were the strips)
        ld_levels = measure.level_stats(geometry.cropped(ys, crop))
        report: dict = {"schema": SCHEMA, "created_utc": utc_now_iso(), "episode": str(ctx.episode),
                        "frames": info["frames"], "raster": [info["width"], info["height"]],
                        "levels": {"ld": ld_levels, "clipping": measure.clipping_findings(ld_levels)},
                        "grain": _summ(metrics["grain"], ("std", "fine_over_coarse")),
                        "chroma": _summ(metrics["chroma"], ("cb_std", "cr_std", "dot_crawl_luma", "dot_crawl_chroma")),
                        "cross_colour_ratio": round(float(median(metrics["cross"])), 3) if metrics["cross"] else None,
                        "cross_colour_excess": (round(float(median(metrics["cross_excess"])), 3)
                                                if metrics.get("cross_excess") else None)}

        # ---- DVD as a measuring reference (levels, active area): never a pixel source
        dvd_luma, dvd_sar = {}, None
        if d["dvd"]:
            dvd_luma, dvd_sar, skipped = self._dvd_samples(ctx, vs, ff, sorted(samples_y), d, ld=samples_y)
            report["levels"]["dvd_samples"] = {"taken": len(dvd_luma), "skipped": skipped}
        if dvd_luma:
            dcrop = geometry.active_crop(list(dvd_luma.values()))
            report["levels"]["dvd"] = measure.level_stats(geometry.cropped(list(dvd_luma.values()), dcrop))
            report["levels"]["compare"] = measure.compare_levels(ld_levels, report["levels"]["dvd"])

        # ---- crop + aspect lock (owner 2026-11-30: the top band and the side bars, FINDING-LD-TOP-BAND-AND-SIDE-BARS)
        letterboxed = False
        if d.get("letterbox") and not dvd_luma:
            # the person asked for the letterbox bars to be cut (off by default; ADR 0016 phase 2, B4)
            crop, crop_detail["letterbox"] = geometry.letterbox(geometry_ys, crop)
            letterboxed = bool(crop_detail["letterbox"].get("found"))
        report["geometry_detail"] = crop_detail
        src = ff.probe(Path(ctx.artifact_path("stack_master", m))).only("video")
        master_sar = Fraction(*[int(x) for x in (src.raw.get("sample_aspect_ratio") or "1:1").split(":")])
        dvd_dar, registration = None, None
        if dvd_luma and dvd_sar:
            dvd_h, dvd_w = next(iter(dvd_luma.values())).shape
            dw, dh = dcrop.size(dvd_w, dvd_h)
            dvd_dar = Fraction(dw, dh) * dvd_sar
            registration = geometry.combine_registrations(
                [geometry.register(samples_y[f], dvd_luma[f]) for f in sorted(dvd_luma) if f in samples_y])
            report["geometry_dvd"] = {"crop": dcrop.as_dict(), "dar_measured": float(dvd_dar),
                                      "registration": registration}
            if registration is not None:
                checks = geometry.dvd_cross_check(crop, int(info["width"]), int(info["height"]), registration,
                                                  dcrop, dvd_w, dvd_h, sides=crop_detail.get("sides"))
                report["geometry_dvd"]["checks"] = checks
                geometry_flags = [f"{c['side']}: {c['note']} ({c['difference']:+} px)" for c in checks
                                  if c["status"] != "PASS"]
                report["geometry_dvd"]["flags"] = geometry_flags
        lock = geometry.lock_geometry(master_w=int(info["width"]), master_h=int(info["height"]),
                                      master_sar=master_sar, ld_crop=crop, dvd_dar=dvd_dar,
                                      registration=registration, dvd_sar=dvd_sar, letterboxed=letterboxed)
        lock, pair_note = pair_geometry(ctx, m, lock, master_w=int(info["width"]), master_h=int(info["height"]),
                                        master_sar=master_sar, dvd_dar=dvd_dar, registration=registration,
                                        dvd_sar=dvd_sar, letterboxed=letterboxed)
        if pair_note:
            report["geometry_pair"] = pair_note
        report["geometry"] = lock

        # ---- hybrid cadence plan (advisory: lists video-origin stretches that 5->4 decimation would judder)
        report["hybrid"] = self._hybrid(ctx, m, Path(d["report"]))

        # ---- chroma cleanup (ADR 0025): on unless switched off; what it did is measured in the proof below
        chroma_med = max(report["chroma"].get("cb_std", 0), report["chroma"].get("cr_std", 0))
        mode = d["chroma_mode"]
        denoise = None if mode == "off" else dict(CHROMA_CLEANUP)
        report["chroma_decision"] = {"mode": mode, "measured_chroma_std": round(chroma_med, 3), "applied": denoise}

        # ---- build the finishing script and prove it
        # spots outside the delivered picture are nobody's concern: S01E13's 1,835 "likely dropouts" were the caption signal
        # above it, and the owner had six good frames redrawn for them (Mac 2026-12-28)
        def seen(x, y, w, h):
            return measure.in_picture(x, y, w, h, lock["crop"], int(info["width"]), int(info["height"]))

        everything = _spots(fixes) + len(residual)
        found = everything + sum(int(f.get("spots") or 0) for f in flagged)
        report["made_again"] = {"frames": again["changed"]} if again is not None else None
        fixes = [f for f in fixes if seen(f.x, f.y, f.w, f.h)]
        residual = [r for r in residual if seen(r["x"], r["y"], r["w"], r["h"])]
        cut_off = everything - _spots(fixes) - len(residual)
        found -= cut_off
        # what was left in the letters of a card is gone with the card's own letters
        before = len(residual)
        residual = [r for r in residual if not _in_letters(r, lettering)]
        in_letters = before - len(residual)
        fix_tuples = [(f.frame, f.src, f.dx, f.dy, f.x, f.y, f.w, f.h) for f in fixes]
        dots = _dots_seen(dots, lock["crop"], int(info["width"]), int(info["height"]))
        dot_frames = _write_dots(ff, Path(d["dots"]), dots, int(info["width"]), int(info["height"]), ctx.cancel)
        card_rows = _write_cards(ff, Path(d["cards"]), lettering, info, ctx.cancel)
        text = finish_script(source_text, expected_frames=int(info["frames"]), dots=(d["dots"], dot_frames),
                             cards=(d["cards"], card_rows),
                             crop=lock["crop"], chroma_cleanup=denoise, dropout_fixes=fix_tuples)
        script_out = Path(d["script"])
        atomic_write_bytes(script_out, text.encode("utf-8"))
        proof = self._prove(ctx, vs, base, script_out, info, fixes, lock, bool(denoise), dots, lettering)
        report["proof"] = proof
        report["chroma_decision"]["effect"] = proof.get("chroma_effect")
        if lossless_report is not None:
            report["lossless_intermediate"] = lossless_report
        report["dropouts"] = {"cut_off": cut_off}
        likely = [r for r in residual if r.get("strength")]
        plain = sorted(likely, key=lambda r: -r["strength"])[:LIKELY_KEPT]
        report["dots"] = {"frames": len(dots), "dots": int(sum(v.size for v in dots.values())),
                          "most": [{"frame": n, "dots": int(v.size)} for n, v in
                                   sorted(dots.items(), key=lambda x: (-x[1].size, x[0]))[:40]]}
        report["cards"] = {"count": len(lettering), "frames": sum(c.last - c.first + 1 for c in lettering),
                           "list": [{"first": c.first, "last": c.last, "pixels": int(c.letters.sum()),
                                     "edges": round(c.crisp, 2)} for c in lettering], "left_alone": refused[:200]}
        report["dropouts"] |= {"found": found, "concealed": _spots(fixes) + in_letters, "in_letters": in_letters, "likely_count": len(likely),
                              "residual": plain + spread([r for r in residual if not r.get("strength")], 500 - len(plain)),
                              "residual_count": len(residual), "flash_frames_skipped": flagged[:200]}
        tsv = "frame\tsrc\tdx\tdy\tx\ty\tw\th\tcost\n" + "".join(f.tsv() + "\n" for f in fixes)
        atomic_write_bytes(Path(d["fixes"]), tsv.encode("utf-8"))
        # what a person is asked to look at before the encode (ADR 0054)
        to_see = framereview.waiting(m, report)
        report["review_summary"] = framereview.summary(*to_see)
        atomic_write_json(d["report"], report)
        self._make_ready(ctx, vs, script_out, to_see)

        out = StepOutput(report=Path(d["report"]), needs_review=any(to_see))
        if again is not None:
            out.notes.append(f"only {len(again['changed'])} frame(s) had changed: they and their neighbors were looked at "
                             "again, the rest is kept from the last whole scan")
        out.data["issues"] = proof["issues"]
        for flag in (report.get("geometry_dvd") or {}).get("flags") or []:
            out.notes.append(f"crop against the DVD: {flag}")
        if pair_note and pair_note.get("note"):
            out.notes.append(pair_note["note"])
        out.measure("quality.crop", lock["crop"])
        out.measure("quality.sar", lock["sar"])
        out.measure("quality.dar", lock["dar"])
        out.measure("quality.dropouts_found", int(found))
        out.measure("quality.dropouts_fixed", _spots(fixes) + in_letters)
        out.measure("quality.chroma_denoise", "off" if not denoise else
                    f"{denoise['method']} thsadc {denoise['thsadc']}")
        out.artifacts["finish_script"] = {"root": "scripts", "name": script_out.name}
        out.artifacts["quality_fixes"] = {"root": "reports", "name": Path(d["fixes"]).name}
        out.artifacts["quality_video_report"] = {"root": "reports", "name": Path(d["report"]).name}
        if lossless_report is not None and lossless_report.get("used"):
            out.artifacts["lossless_intermediate"] = {"root": "work", "name": lossless_report["file"]}
            out.artifacts["lossless_script"] = {"root": "scripts", "name": Path(d["lossless_script"]).name}
            out.notes.append(f"lossless intermediate {lossless_report['file']}: the encode reads it instead of the "
                             "chain")
        elif lossless_report is not None:
            out.notes.append(f"lossless intermediate not used: {lossless_report.get('note')}")
        checkpoint.clear()                          # the scan is done: its saved progress is no longer needed
        return out

    @staticmethod
    def _make_ready(ctx, vs, script: Path, to_see: tuple[list, list]) -> None:
        """The pictures of the frames that wait for a look, before anybody opens it. A convenience: never the step's failure."""
        frames, fixes = to_see
        places = [(int(f["first"]), int(f["last"])) for f in fixes] + [(r["frame"], r["frame"]) for r in frames]
        if not places:
            return
        ctx.report(0.99, "the pictures of the frames to look at")
        try:
            look.make_ready(vs, script, ctx.root("work"), places, cancel=ctx.cancel)
        except Exception as exc:
            ctx.check_cancel()
            LOG.warning("the pictures to look at were not made ready: %s", exc)

    @staticmethod
    def _lettering(ctx, vs, base: Path, d: dict, places: list, info: dict, source_text: str, changed: list) -> tuple[list, list]:
        """The cards of credits and titles, from a second look at the frames around the places the scan noted (ADR 0052).
        ``changed``: frames made again since that scan; the places near them are looked for again as well."""
        lossless = Path(d["lossless_script"]) if d.get("lossless_script") else None
        script = lossless if lossless is not None and lossless.is_file() and lossless.read_text(encoding="utf-8") == source_text else base
        near = [p for p in places if any(p.first - cards.BEFORE <= n <= p.last + cards.AFTER for n in changed)]
        if near:
            places = [p for p in places if not any(p is q for q in near)]
            for a, b in remake.ranges({n for p in near for n in range(max(0, p.first - REPLAY_FRAMES), min(
                    int(info["frames"]), p.last + 4 * cards.STEP + 1))}):
                finder = cards.Finder()
                for n, p in enumerate(vs.iter_planes(script, a, b, cancel=ctx.cancel), start=a):
                    finder.take(n, p.y)
                places += [p for p in finder.places if any(p.first <= q.last and q.first <= p.last for q in near)]
            places.sort(key=lambda p: (p.first, p.last))
        look = cards.Collector(places, int(info["frames"]), (int(info["height"]), int(info["width"])))
        runs = remake.ranges(look.wanted())
        if not runs:
            return [], look.refused
        done, total = 0, sum(b - a + 1 for a, b in runs)
        for a, b in runs:
            for n, p in enumerate(vs.iter_planes(script, a, b, cancel=ctx.cancel), start=a):
                look.take(n, p)
                done += 1
                if done % 120 == 0:
                    ctx.check_cancel()
                    ctx.report(0.81 + 0.01 * done / total, f"credits and titles: frame {done} of {total}")
        return look.cards, look.refused

    @staticmethod
    def _keep_scan(store: ScanCheckpoint, base: Path, d: dict, result: tuple, lossless_report: dict | None) -> None:
        """Keep a whole scan for the next time only a few frames change. A convenience: never the step's failure."""
        parts = remake.fixed_frames(base.read_text(encoding="utf-8"))
        if parts is None or not store.key:
            return
        samples_y, metrics, found, fixes, residual, flagged, dots, places = result
        kept = None
        try:
            if lossless_report and lossless_report.get("used"):
                st = Path(d["lossless"]).stat()
                kept = {"file": d["lossless"], "bytes": st.st_size, "mtime_ns": st.st_mtime_ns}
            store.save(int(d["frames"]), samples_y, metrics, found, flagged, fixes, residual, dots, places,
                       more={"fixed": sorted(parts[1]), "lossless": kept})
        except OSError as exc:
            LOG.warning("the scan was not kept for a later remake: %s", exc)

    @staticmethod
    def _patched_lossless(chain_text: str, d: dict, again: dict) -> tuple[str, dict]:
        from fstk.media.frame_replace import base_sha

        sha = base_sha(chain_text)
        text = remake.patched_source(again["lossless"], d["patch"], again["changed"], sha) if again["changed"] else None
        if text is None:
            from fstk.tools import lossless as ll

            text = ll.source_script(Path(again["lossless"]), sha)
        atomic_write_bytes(Path(d["lossless_script"]), text.encode("utf-8"))
        return text, {"used": True, "file": Path(again["lossless"]).name, "bytes": Path(again["lossless"]).stat().st_size,
                      "frames": int(d["frames"]), "chain_sha256": sha, "kept_from_before": True,
                      "patch": Path(d["patch"]).name if again["changed"] else None}

    def _finish_lossless(self, ctx, base: Path, d: dict, lossless: dict) -> tuple[str, dict]:
        """Join the FFV1 segments, prove the frame count, and return (the script the finishing builds on, report).
        Anything unproven falls back to the chain (same pictures, only slower), with the reason recorded."""
        from fstk.media.frame_replace import base_sha
        from fstk.tools import lossless as ll

        chain_text = base.read_text(encoding="utf-8")
        if not lossless.get("ok"):
            return chain_text, {"used": False, "note": lossless.get("note") or "not written"}
        ctx.report(0.81, "joining the lossless intermediate and counting its frames")
        try:
            if lossless.get("finished"):
                out = Path(d["lossless"])
                if ll.frame_count(lossless["ff"], Path(lossless["finished"]), expected=int(d["frames"])) != d["frames"]:
                    raise ArtifactError("the lossless intermediate of the earlier run does not have every frame")
                Path(lossless["finished"]).replace(out)
            else:
                out = ll.join(lossless["ff"], Path(lossless["folder"]), Path(d["lossless"]), int(d["frames"]))
        except (ArtifactError, ToolError, OSError) as exc:
            return chain_text, {"used": False, "note": str(exc)}
        st = out.stat()                                # kept with the scan's progress until the step has passed
        atomic_write_json(lossless["done"], {"key": lossless["key"], "file": str(out), "bytes": st.st_size,
                                             "mtime_ns": st.st_mtime_ns})
        text = ll.source_script(out, base_sha(chain_text))
        atomic_write_bytes(Path(d["lossless_script"]), text.encode("utf-8"))
        return text, {"used": True, "file": out.name, "bytes": out.stat().st_size, "frames": int(d["frames"]),
                      "chain_sha256": base_sha(chain_text)}

    def _hybrid(self, ctx, m, report_path: Path) -> dict:
        """What the delivery does with video-origin stretches (decided in cadence-evidence, applied by video-trim)."""
        from fstk.media import hybrid

        if not m.artifact("hybrid_plan"):
            return {"status": "SKIP", "reason": "no hybrid plan recorded (cadence-evidence predates it)"}
        from fstk.media.rates import project_rates

        rates = project_rates(m)
        if not rates.ivtc:
            return {"status": "NOT NEEDED", "reason": f"no 3:2 pulldown removed ({rates.label})",
                    "video_segments": 0, "video_seconds": 0.0, "segments": []}
        doc = read_json(ctx.artifact_path("hybrid_plan", m))
        info = hybrid.summary([hybrid.Segment.from_dict(x) for x in doc["segments"]])
        if m.artifact("manualfix_report"):
            made = read_json(ctx.artifact_path("manualfix_report", m)).get("scenes") or []
            info["redrawn"] = [s for s in made if s.get("status") == "redrawn"]
        info["status"] = "CONVERTED" if info["video_segments"] else "NOT NEEDED"
        info["plate_tests"] = doc.get("plate_tests", {})
        return info

    def _dvd_samples(self, ctx, vs, ff, indices: list[int], d: dict, ld: dict | None = None):
        """Aligned DVD luma at the sampled output frames (8-bit codes), the DVD's sample aspect ratio, and the
        samples that could not be taken (with why: they are reported, not dropped silently)."""
        import numpy as np

        from fstk.stages.dvdborrow import dvd_window_script as _dvd_window_script
        from fstk.stages.dvdborrow import ld_to_master_frame

        m = ctx.manifest
        rec = m.require("video.dvd_alignment")
        dvd_path = ctx.artifact_path("dvd", m)
        head, pad = int(m.require("video.head_trim")), int(m.require("audio.pad_frames"))
        sar = None
        try:
            raw = ff.probe(dvd_path).only("video").raw.get("sample_aspect_ratio") or ""
            if ":" in raw:
                a, b = (int(x) for x in raw.split(":"))
                sar = Fraction(a, b) if a > 0 and b > 0 else None
        except Exception:
            sar = None
        out = {}
        skipped: list[str] = []
        work = ctx.root("probe") / f"quality-dvd-{ctx.episode.slug}"
        work.mkdir(parents=True, exist_ok=True)
        for f in indices:
            master = ld_to_master_frame(f, head_trim=head, pad=pad)
            act = next((a for a in rec["acts"] if a["start_frame"] <= master <= a["end_frame"]), None)
            if act is None:
                skipped.append(f"frame {f}: no accepted act covers master frame {master}")
                continue
            centre = round(master + float(np.interp(master, act["knots"], act["values"])))
            win = work / f"w{f}.vpy"
            atomic_write_bytes(win, _dvd_window_script(dvd_path, max(0, centre - 4), centre + 4).encode())
            try:
                wi = vs.info(win)
                arr = vs.frames(win, 0, wi["frames"] - 1, width=int(wi["width"]), height=int(wi["height"]),
                                pix_fmt="gray")
            except Exception as exc:
                skipped.append(f"frame {f} (DVD frame {centre}): {str(exc).splitlines()[0][:160]}")
                continue
            frames_ = [a.astype(np.float32) for a in arr]
            out[f] = frames_[_closest(ld[f], frames_)] if ld is not None and f in ld else frames_[len(frames_) // 2]
        return out, sar, skipped

    def _prove(self, ctx, vs, base: Path, finish: Path, info: dict, fixes, lock: dict, denoised: bool,
               dots: dict[int, np.ndarray] | None = None, lettering: list | None = None) -> dict:
        """The finishing script reports the right frame count and size, leaves luma untouched outside the
        concealed rectangles, and each concealed patch keeps the surrounding grain strength."""
        issues: list[str] = []
        fi = vs.info(finish)
        c = lock["crop"]
        want_w, want_h = info["width"] - c["left"] - c["right"], info["height"] - c["top"] - c["bottom"]
        if fi["frames"] != info["frames"]:
            issues.append(f"finishing script reports {fi['frames']} frames, expected {info['frames']}")
        if (fi.get("width"), fi.get("height")) != (want_w, want_h):
            issues.append(f"finishing script raster {fi.get('width')}x{fi.get('height')}, expected {want_w}x{want_h}")
        checked, luma_diff_px, retention = 0, 0, []
        dots = dots or {}
        fix_frames = sorted({f.frame for f in fixes})
        dotted = sorted(sorted(dots, key=lambda n: -dots[n].size)[:4])     # the frames with the most dots mended
        quiet = [n for n in (info["frames"] // 3, info["frames"] // 2, 2 * info["frames"] // 3) if n not in fix_frames and n not in dots]
        lettering = lettering or []

        def card_at(n: int):
            return next((k for k in lettering if k.first <= n <= k.last), None)
        quiet = [n for n in quiet if n >= 1 and card_at(n) is None]
        shown = [(k.first + k.last) // 2 for k in spread(lettering, 3)]
        effect = {"before": [], "after": []}            # color noise and still-area flicker, chain vs finished
        for n in sorted({*fix_frames[:6], *dotted, *shown}) + quiet:
            if n in quiet:
                pa = list(vs.iter_planes(base, n - 1, n))
                pb = list(vs.iter_planes(finish, n - 1, n))
                a, b = pa[-1], pb[-1]
                crop_c = _crop_planes(pa, c, info)
                for key, (prev, cur) in (("before", crop_c), ("after", (pb[0], pb[1]))):
                    effect[key].append((measure.chroma_noise(cur), measure.still_flicker(prev, cur)))
            else:
                a = next(iter(vs.iter_planes(base, n, n)))
                b = next(iter(vs.iter_planes(finish, n, n)))
            ya = a.y[c["top"]:info["height"] - c["bottom"], c["left"]:info["width"] - c["right"]].copy()
            mask = np.zeros_like(ya, bool)
            for f in (x for x in fixes if x.frame == n):
                mask[max(f.y - c["top"], 0):f.y - c["top"] + f.h, max(f.x - c["left"], 0):f.x - c["left"] + f.w] = True
            if n in dots:
                # the script and ``mend.undot`` must give the same picture, but where a spot was mended on top
                three = [p.y for p in vs.iter_planes(base, n - 1, n + 1)]
                want = mend.undot(*three, mend.marks(_as_mask(dots[n], info)))[c["top"]:info["height"] - c["bottom"],
                                                                               c["left"]:info["width"] - c["right"]]
                ya = np.where(np.abs(want - b.y) <= 0.26, b.y, want)       # the middle of two codes is rounded there
            card = card_at(n)
            if card is not None:
                # outside the card the frame is as it was, and its letters are the card's
                share, own, off = (k[c["top"]:info["height"] - c["bottom"], c["left"]:info["width"] - c["right"]]
                                   for k in (card.share, card.planes[0], card.echo[0]))
                wrong = int((np.abs(b.y - own)[share > 0.9995] > 0.6).sum())
                if wrong:
                    issues.append(f"frame {n}: {wrong} px of the letters are not those of the card {card.first} to {card.last}")
                mask |= (share > 0) | (off > 0)
            luma_diff_px += int(((ya != b.y) & ~mask).sum())
            if n in quiet:                     # grain retention is read on frames without a concealed defect
                r = measure.grain_retention(ya, b.y)
                if r:
                    retention.append(r["ratio"])
            checked += 1
        if luma_diff_px:
            issues.append(f"luma changed outside concealed rectangles ({luma_diff_px} px in {checked} frames): "
                          "the finishing script must never touch grain")
        return {"issues": issues, "frames_checked": checked, "luma_changed_outside_fixes_px": luma_diff_px,
                "luma_grain_retention_ratio": [round(r, 4) for r in retention], "chroma_denoise_applied": denoised,
                "chroma_effect": _chroma_effect(effect)}

    def verify(self, ctx, plan, output):
        return list(output.data["issues"])


def _chroma_mode(params) -> str:
    mode = str(params.get("chroma_denoise", "auto"))
    if mode not in CHROMA_MODES:
        raise GateError(f"chroma cleanup mode {mode!r}: expected one of {CHROMA_MODES}")
    return mode


def _crop_planes(planes: list, c: dict, info: dict) -> tuple:
    """The chain's frames cut to the finished raster, so before and after are measured on the same picture."""
    from fstk.quality.frames import Planes

    h, w = info["height"], info["width"]
    out = []
    for p in planes:
        sy, sx = h // p.u.shape[0], w // p.u.shape[1]
        out.append(Planes(p.y[c["top"]:h - c["bottom"], c["left"]:w - c["right"]],
                          p.u[c["top"] // sy:(h - c["bottom"]) // sy, c["left"] // sx:(w - c["right"]) // sx],
                          p.v[c["top"] // sy:(h - c["bottom"]) // sy, c["left"] // sx:(w - c["right"]) // sx]))
    return tuple(out)


def _chroma_effect(effect: dict) -> dict | None:
    """Color noise (larger of Cb/Cr std in luma-flat areas) and still-area flicker, chain vs finished, on the same
    frames; and whether the cleanup took little away (``CHROMA_LITTLE_EFFECT``)."""
    def mean(key, pick):
        vals = [pick(x) for x in effect[key] if pick(x) is not None]
        return round(float(np.mean(vals)), 3) if vals else None

    noise = lambda x: max(x[0]["cb_std"], x[0]["cr_std"]) if x[0] else None    # noqa: E731
    flick = lambda x: x[1]                                                       # noqa: E731
    out = {"noise_before": mean("before", noise), "noise_after": mean("after", noise),
           "flicker_before": mean("before", flick), "flicker_after": mean("after", flick),
           "frames": len(effect["before"])}
    if not out["frames"]:
        return None
    nb, na = out["noise_before"], out["noise_after"]
    out["noise_change_pct"] = round(100 * (na - nb) / nb, 1) if nb and na is not None else None
    fb, fa = out["flicker_before"], out["flicker_after"]
    out["flicker_change_pct"] = round(100 * (fa - fb) / fb, 1) if fb and fa is not None else None
    out["little_effect"] = bool(out["noise_change_pct"] is not None
                                and out["noise_change_pct"] > -100 * CHROMA_LITTLE_EFFECT)
    return out


def _spots(fixes) -> int:
    """How many places were repaired: the pieces of one line are one."""
    return len({(f.frame, f.y, f.h) for f in fixes})


def _as_mask(places: np.ndarray, info: dict) -> np.ndarray:
    m = np.zeros(int(info["width"]) * int(info["height"]), bool)
    m[places] = True
    return m.reshape(int(info["height"]), int(info["width"]))


def _dots_seen(dots: dict[int, np.ndarray], crop: dict, w: int, h: int) -> dict[int, np.ndarray]:
    """The dots inside the delivered picture."""
    out = {}
    for n in sorted(dots):
        ys, xs = np.divmod(dots[n], w)
        inside = dots[n][(ys >= crop["top"]) & (ys < h - crop["bottom"]) & (xs >= crop["left"]) & (xs < w - crop["right"])]
        if inside.size:
            out[n] = inside
    return out


def _write_dots(ff, path: Path, dots: dict[int, np.ndarray], w: int, h: int, cancel) -> list[tuple[int, int]]:
    """The places to mend as a small lossless clip, one picture for each frame that has any; [(frame, checksum of it)]."""
    if not dots:
        return []
    from fstk.tools import process

    path.parent.mkdir(parents=True, exist_ok=True)
    out = process.Stream([str(ff.ffmpeg), "-y", "-hide_banner", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gray",
                          "-s", f"{w}x{h}", "-r", "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", "-pix_fmt",
                          "gray", str(path)], write=True, cancel=cancel)
    rows = []
    try:
        for n, places in dots.items():
            picture = mend.marks(_as_mask(places, {"width": w, "height": h}))
            out.write(picture.tobytes())
            rows.append((int(n), zlib.crc32(picture.tobytes())))
        code = out.finish()
    except BaseException:
        out.finish(5.0)
        raise
    if code != 0 or ff.count_packets(path) != len(rows):
        raise ArtifactError(f"the list of places to mend could not be written (FFmpeg exit {code})")
    return rows


def _in_letters(r: dict, lettering: list) -> bool:
    """Whether a left-over spot lies in the letters of the card on its frame."""
    card = next((c for c in lettering if c.first <= r["frame"] <= c.last), None)
    return card is not None and float(card.share[r["y"]:r["y"] + r["h"], r["x"]:r["x"] + r["w"]].mean()) > 0.5


def _write_cards(ff, path: Path, lettering: list, info: dict, cancel) -> list[tuple[int, int, int]]:
    """The cards as a small lossless clip of the chain's format, three pictures each (``cards.pictures``); [(first frame, last
    frame, checksum)]."""
    if not lettering:
        return []
    from fstk.quality.frames import FORMATS
    from fstk.tools import process

    fmt, w, h = _pix_fmt(info), int(info["width"]), int(info["height"])
    size, cw, ch = FORMATS[fmt]
    path.parent.mkdir(parents=True, exist_ok=True)
    out = process.Stream([str(ff.ffmpeg), "-y", "-hide_banner", "-nostdin", "-v", "error", "-f", "rawvideo", "-pix_fmt", fmt,
                          "-s", f"{w}x{h}", "-r", "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", "-pix_fmt",
                          fmt, str(path)], write=True, cancel=cancel)
    rows = []
    try:
        for c in lettering:
            data = b"".join(plane.astype("<u2" if size == 2 else np.uint8).tobytes()
                            for picture in cards.pictures(c, 10 if size == 2 else 8, (h // ch, w // cw)) for plane in picture)
            out.write(data)
            rows.append((c.first, c.last, zlib.crc32(data)))
        code = out.finish()
    except BaseException:
        out.finish(5.0)
        raise
    if code != 0 or ff.count_packets(path) != 3 * len(rows):
        raise ArtifactError(f"the pictures of the credits could not be written (FFmpeg exit {code})")
    return rows


def _pix_fmt(info: dict) -> str:
    got = {"YUV422P10": "yuv422p10le", "YUV420P10": "yuv420p10le", "YUV422P8": "yuv422p", "YUV420P8": "yuv420p"}.get(
        str(info.get("format") or ""))
    if got is None:
        raise ArtifactError(f"the chain's picture format {info.get('format')!r} is not one the credits can be written in")
    return got


class _Window:
    """The frames around the one that is decided about, a few pictures in memory at a time. Every luma first gets its dots mended
    (``mend.dots``, noted in ``dots``), and the spots are looked for in those: a frame with damaged letters made the clean one
    next to it look like the odd one out. ``wanted(n)``: which frames are decided about."""

    def __init__(self, stage, first, frames, metrics, on, out, dots, *, wanted):
        self.stage, self.first, self.frames, self.metrics, self.on, self.out = stage, first, frames, metrics, on, out
        self.dots, self.wanted, self.found, self.next = dots, wanted, 0, first + AROUND
        self.raw: dict[int, np.ndarray] = {}
        self.clean: dict[int, np.ndarray] = {}
        self.masks: dict[int, np.ndarray] = {}
        self.pairs: dict[int, np.ndarray] = {}

    def take(self, n: int, y: np.ndarray) -> None:
        self.raw[n] = y
        # what a sampled frame up to three later sets as the limit still counts for a frame, whichever way it is read
        while self.on and self.next + AROUND <= n and self.next <= self.frames - 1 - AROUND:
            self._decide(self.next)
            self.next += 1
        for d in (self.raw, self.clean, self.masks, self.pairs):
            for old in [k for k in d if k < n - 2 * AROUND]:
                del d[old]

    def _clean(self, n: int) -> np.ndarray:
        if n not in self.clean:
            if n in (0, self.frames - 1):
                self.clean[n] = self.raw[n]
            else:
                around = self.raw[n - 1], self.raw[n], self.raw[n + 1]
                m = mend.dots(*around)
                if m.any():
                    self.clean[n] = mend.undot(*around, mend.marks(m))
                    if self.wanted(n):
                        self.dots[n] = np.flatnonzero(m).astype(np.int32)
                else:
                    self.clean[n] = self.raw[n]
        return self.clean[n]

    def _mask(self, n: int) -> np.ndarray:
        if n not in self.masks:
            self.masks[n] = measure.dropout_mask(self._clean(n - 1), self._clean(n), self._clean(n + 1))
        return self.masks[n]

    def _both_off(self, n: int) -> np.ndarray:
        if n not in self.pairs:
            self.pairs[n] = mend.pair(*(self._clean(k) for k in range(n - 1, n + 3)))
        return self.pairs[n]

    def _decide(self, n: int) -> None:
        import bisect

        if not self.wanted(n):
            return
        at = bisect.bisect_right(self.metrics["grain_at"], n + AROUND)
        grain = self.metrics["grain"][at - 1]["std"] if at else 3.0
        self.found += self.stage._decide(n, self.frames, self._clean, self._mask, self._both_off, grain, *self.out)


def _lossless_bytes() -> int:
    from fstk.workflow.plans import MASTER_BYTES_PER_STACK_FRAME

    return MASTER_BYTES_PER_STACK_FRAME


def _metrics_of(p) -> dict:
    """The sampled measurements of one frame that could be made."""
    cross = measure.cross_colour(p)
    got = {"grain": measure.grain_power(p.y), "chroma": measure.chroma_noise(p),
           "cross": None if cross is None else cross["ratio"], "cross_excess": None if cross is None else cross["excess"]}
    return {k: v for k, v in got.items() if v is not None}


def _replace_metrics(metrics: dict, n: int, now: dict) -> None:
    """Frame ``n``'s measurements in place of the ones it had."""
    for key in METRICS:
        rows = [(at, v) for at, v in zip(metrics[f"{key}_at"], metrics[key], strict=True) if at != n]
        if key in now:
            rows.append((n, now[key]))
        rows.sort(key=lambda r: r[0])
        metrics[f"{key}_at"], metrics[key] = [r[0] for r in rows], [r[1] for r in rows]


def _boxes(mask: np.ndarray):
    import cv2

    grown = cv2.dilate(mask.astype(np.uint8), np.ones((5, 9), np.uint8))
    n, _labels, stats, _ = cv2.connectedComponentsWithStats(grown, connectivity=8)
    out = []
    for i in range(1, n):
        x, y, w, h, _a = stats[i]
        inside = mask[y:y + h, x:x + w]
        if inside.any():
            out.append(measure.Dropout(int(x), int(y), int(w), int(h), int(inside.sum()), 0.0))
    return out


def _closest(ld, candidates: list) -> int:
    """Which of the DVD frames around the predicted one shows the same picture as the LD frame (small gray NCC): the
    registration and the level comparison want the very same picture, not its neighbour."""
    import cv2
    import numpy as np

    def small(a):
        a = cv2.resize(np.asarray(a, np.float32), (96, 64), interpolation=cv2.INTER_AREA)[4:-4, 6:-6]
        a = a - a.mean()
        return a / (np.sqrt((a * a).sum()) or 1.0)
    ref = small(ld)
    return int(np.argmax([float((small(c) * ref).sum()) for c in candidates]))


def _summ(rows: list[dict], keys) -> dict:
    return {k: round(float(median(r[k] for r in rows)), 4) for k in keys} | {"samples": len(rows)} if rows else {}


SIDES = ("left", "top", "right", "bottom")
#: how much of a part's own black edge may stay in the picture (columns or rows, both sides together) for it to take the
#: other part's size. Emissary: 2 half-dark columns
EDGE_LEFT = 4


def fit_crop(mine: dict, theirs: dict) -> tuple[dict, int]:
    """(crop, how many of this part's black columns or rows stay in): as many columns and rows cut as from the other part,
    placed over this part's own picture. The same picture lies a few columns to the side on another disc side (Emissary:
    3 columns to the right in Part II), so the other part's crop as it stands would show black on one side and cut picture
    on the other. Steps of two keep the color samples and the field order; of equal places, the one nearest the other
    part's."""
    out, black = {}, 0
    for near, far in (("left", "right"), ("top", "bottom")):
        total, own = int(theirs.get(near, 0)) + int(theirs.get(far, 0)), (int(mine.get(near, 0)), int(mine.get(far, 0)))
        at = int(theirs.get(near, 0))

        def left_in(n: int, total=total, own=own) -> int:
            return max(0, own[0] - n) + max(0, own[1] - (total - n))

        best = min(range(at % 2, total + 1, 2), key=lambda n: (left_in(n), abs(n - at)))
        out[near], out[far] = best, total - best
        black = max(black, left_in(best))
    return {k: out[k] for k in SIDES}, black


def pair_geometry(ctx, manifest, lock: dict, *, master_w: int, master_h: int, **lock_args) -> tuple[dict, dict | None]:
    """The two parts of a linked pair are joined into one file without re-encoding (``pair-join``), so both need the
    same raster and aspect (Flex 2026-12-15: Emissary's Part I was cropped to 748 columns, Part II to 746, and the
    join was refused). The part made second takes the size and the pixel shape of the one made first, laid over its own
    picture (``fit_crop``; owner 2026-12-30: "the second half should just inherit the first"). Before that, both took the
    wider crop, and the finished first part had to be made again. Only when more than ``EDGE_LEFT`` black columns or rows
    would stay in is the wider crop taken, and the first part named. ``(lock, note)``; the note is None for anything
    that is not a part of a pair, or when the partner has no crop recorded yet."""
    from fstk.workspace.episodes import pair_of, partner_of, store_for

    if not pair_of(manifest):
        return lock, None
    partner = partner_of(manifest)
    try:
        store = store_for(ctx.profile, partner)
        other = store.load() if store.exists() else None
    except Exception:                                       # an unreadable partner never blocks this part's step
        other = None
    theirs = other.get("quality.crop") if other is not None else None
    if not isinstance(theirs, dict):
        return lock, None
    mine = lock["crop"]
    fit, black = fit_crop(mine, theirs)
    w, h = master_w - fit["left"] - fit["right"], master_h - fit["top"] - fit["bottom"]
    info = {"partner": str(partner), "own_crop": dict(mine), "partner_crop": dict(theirs), "crop": fit}
    sar, dar = other.get("quality.sar"), other.get("quality.dar")
    if black <= EDGE_LEFT and sar and dar:
        try:
            ratio_ok = Fraction(dar.replace(":", "/")) / Fraction(sar.replace(":", "/")) == Fraction(w, h)
        except (ValueError, ZeroDivisionError):
            ratio_ok = False
        if ratio_ok:                                        # the same master raster: take the partner's geometry
            adopted = dict(lock, crop=fit, width=w, height=h, sar=sar, dar=dar,
                           source=f"{partner}'s geometry (one picture for the joined file)")
            info["note"] = (None if fit == mine else
                            f"picture size taken from {partner} ({w} x {h}), so the two parts join without re-encoding: cut "
                            f"{_crop_text(fit)}; this part measured {_crop_text(mine)}")
            info.update(adopted=True, edge_left=black)
            return adopted, info
    union = {k: max(int(mine.get(k, 0)), int(theirs.get(k, 0))) for k in SIDES}
    widened = geometry.lock_geometry(master_w=master_w, master_h=master_h, ld_crop=geometry.Crop(**union),
                                     **lock_args)
    info.update(adopted=False, crop=union)
    info["note"] = (f"crop {_crop_text(union)} covers both parts; {partner} (cropped {_crop_text(theirs)}) needs “Finish the "
                    "picture” run again to take it before the parts can be joined")
    return widened, info


def _crop_text(c: dict) -> str:
    return "/".join(str(int(c.get(k, 0))) for k in ("left", "top", "right", "bottom")) + " (left/top/right/bottom)"


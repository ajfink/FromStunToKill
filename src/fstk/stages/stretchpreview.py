"""``stretch-preview``: side-by-side previews of each video-shot scene, as it is and redrawn.

For every scene the final review offers to redraw (``fstk.media.scenes.offered``) this draws its pictures with RIFE and
renders one short review clip: on the left the scene as the finished file has it, on the right redrawn at even moments, each
labeled, with a second of picture either side. The clips are for judging only (8-bit 4:2:0 x264, never a delivery source).
The drawn pictures are kept: choosing the scene uses them (ADR 0050). Episodes without such scenes pass with nothing rendered.
"""
from __future__ import annotations

from pathlib import Path

from fstk.core.errors import ArtifactError, FstkError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json, read_json
from fstk.core.timeutil import utc_now_iso, utc_stamp
from fstk.media import hybrid, scenes

from . import scenedraw
from .base import ArtifactExists, Stage, StepOutput, StepPlan, ValueSet, register

HANDLE_FRAMES = 24          # one second of picture either side
MAX_PREVIEW_SOURCE = 30 * 30  # a scene of up to 30 s is drawn whole (and used when it is chosen), of a longer one ...
PREVIEW_OF_LONG = 30 * 10     # ... the first 10 s


def memory_note() -> str:
    """Free memory right now, for failure messages."""
    try:
        import psutil

        vm = psutil.virtual_memory()
        return f"free memory {vm.available / 2**30:.1f} of {vm.total / 2**30:.1f} GiB"
    except Exception as exc:  # psutil missing or failing: say so rather than guess
        return f"free memory unknown ({exc.__class__.__name__})"


def encode_preview(ctx, vs, wrapper: Path, clip: Path, scene: str) -> None:
    """x264 review clip of ``wrapper``. PC-A 2026-11-24 14:53: vspipe stopped during script evaluation with no
    message (exit -1) for one preview while two others of the same scripts worked; so one more try, and the free
    memory at each failure goes into the message, so the cause can be measured rather than guessed."""
    failures = []
    for attempt in (1, 2):
        res = vs.encode(wrapper, ["-c:v", "libx264", "-preset", "medium", "-crf", "14", "-r", "24000/1001",
                                  str(clip)], name=f"stretch-preview-{scene}", cancel=ctx.cancel)
        if res.returncode == 0 and clip.is_file():
            if failures:
                ctx.report(None, f"scene {scene}: the first try failed, the second worked "
                                 f"({failures[0][:300]})")
            return
        ctx.check_cancel()
        failures.append(f"try {attempt}: {res.describe()} [{memory_note()}]")
    raise ArtifactError(f"preview of the scene {scene} failed twice:\n" + "\n".join(failures))


def preview_wrapper(now: Path, redrawn: Path, first: int, last: int) -> str:
    """VapourSynth script stacking the scene as it is and redrawn, output frames first..last, labeled."""
    return "\n".join([
        "import vapoursynth as vs",
        "core = vs.core",
        "def _load(p):",
        "    ns = {}",
        "    with open(p, encoding='utf-8') as f:",
        "        exec(compile(f.read(), p, 'exec'), ns)",
        "    vs.clear_outputs()",
        "    return ns['out']",
        f"a = core.std.Trim(_load({str(now)!r}), {first}, {last})",
        f"b = core.std.Trim(_load({str(redrawn)!r}), {first}, {last})",
        "a = core.text.Text(a, 'AS IT IS (real pictures only)', alignment=7)",
        "b = core.text.Text(b, 'INTERPOLATED (even movement)', alignment=7)",
        "out = core.std.StackHorizontal([a, b])",
        "out = core.resize.Bicubic(out, format=vs.YUV420P8, dither_type='error_diffusion')",
        "out.set_output()",
    ]) + "\n"


def shown(scene: scenes.Scene) -> scenes.Scene:
    """The scene, or the beginning of a long one: enough to judge it."""
    return scene if scene.last - scene.first < MAX_PREVIEW_SOURCE else scenes.Scene(
        scene.first, scene.first + PREVIEW_OF_LONG - 1, scene.kind)


@register
class StretchPreview(Stage):
    id = "stretch-preview"
    tools = ("vapoursynth", "ffmpeg")
    title = "Preview video-shot scenes: as they are, and redrawn"
    description = ("Draws each video-shot scene at even moments (RIFE) and renders one side-by-side clip of it for the final "
                   "review. Review-only clips; nothing is delivered unless a scene is chosen there.")
    requires = (ArtifactExists("hybrid_plan"), ArtifactExists("stack_master"), ArtifactExists("di_map"), ArtifactExists("encode_script"),
                ValueSet("audio.pad_frames"), ValueSet("video.head_trim"),
                ValueSet("video.frames"), ValueSet("video.field_order"))
    writes = ()
    writes_artifacts = ("stretch_previews",)
    resource = "side"

    def plan(self, ctx, params):
        m = ctx.manifest
        segs = [hybrid.Segment.from_dict(x) for x in read_json(ctx.artifact_path("hybrid_plan", m))["segments"]]
        inputs = [ctx.artifact_path("hybrid_plan", m)]
        measured = ctx.root("reports") / "film-video.json"
        rows = []
        from fstk.media.rates import project_rates

        if project_rates(m).ivtc:                        # no pulldown removed (ADR 0016): nothing to redraw
            doc = read_json(measured) if measured.is_file() else None
            head, frames = int(m.require("video.head_trim")), int(m.require("video.frames"))
            rows = [r["scene"] for r in scenes.offered(doc, segs) if r["scene"] and scenes.output_range(r["scene"], head, frames)]
        run = utc_stamp()[:15].lower()
        folder = ctx.root("probe") / f"stretch-preview-{ctx.episode.slug}-{run}"
        report = ctx.root("reports") / f"stretch-preview-{run}.json"
        return StepPlan(self.id, params, inputs=inputs, outputs=[report], summary=f"{len(rows)} scene preview(s)",
                        data={"folder": str(folder), "report": str(report), "scenes": [s.as_dict() for s in rows],
                              "script": str(ctx.artifact_path("encode_script", m))})

    def run(self, ctx, plan):
        d = plan.data
        wanted = [scenes.Scene.from_dict(x) for x in d["scenes"]]
        folder = Path(d["folder"])
        previews, notes = [], []
        if wanted:
            folder.mkdir(parents=True, exist_ok=True)
            made = scenedraw.ingredients(ctx, ctx.manifest)
            now = Path(d["script"])
            vs = ctx.tool("vapoursynth")
            for i, whole in enumerate(wanted):
                ctx.check_cancel()
                s = shown(whole)
                a, b = scenes.output_range(s, made["head"], made["frames"]) or (0, 0)
                say = f"drawing the scene at {a * 1001 / 24000:.0f} s ({i + 1} of {len(wanted)})"
                try:
                    part = scenedraw.draw(ctx, s, made, report=lambda x, i=i, say=say: ctx.report((i + 0.9 * x) / len(wanted), say))
                except FstkError as exc:
                    ctx.check_cancel()
                    notes.append(f"no preview of the scene at {a * 1001 / 24000:.0f} s: {str(exc)[:200]}")
                    continue
                if part is None:
                    continue
                redrawn = folder / f"scene-{whole.key}.vpy"
                atomic_write_bytes(redrawn, scenes.layer(now.read_text(encoding="utf-8"), [part]).encode())
                first, last = max(0, a - HANDLE_FRAMES), min(made["frames"] - 1, b + HANDLE_FRAMES)
                wrapper = folder / f"preview-{whole.key}.vpy"
                atomic_write_bytes(wrapper, preview_wrapper(now, redrawn, first, last).encode())
                clip = folder / f"preview-{whole.key}.mkv"
                encode_preview(ctx, vs, wrapper, clip, whole.key)
                previews.append({**whole.as_dict(), "seconds": round((b - a + 1) * 1001 / 24000, 2),
                                 "start_s": round(first * 1001 / 24000, 3), "end_s": round((last + 1) * 1001 / 24000, 3),
                                 "clip": str(clip), "whole": s == whole})
        atomic_write_json(d["report"], {"schema": "fstk-stretch-preview-v2", "created_utc": utc_now_iso(),
                                        "episode": str(ctx.episode), "previews": previews, "notes": notes,
                                        "note": "review clips only (8-bit x264); the delivery is encoded from the master"})
        out = StepOutput(report=Path(d["report"]), notes=notes)
        out.artifacts["stretch_previews"] = {"root": "reports", "name": Path(d["report"]).name}
        return out

"""``episode-report``: the per-episode quality report, saved next to the deliverable.

Collects the video-quality, audio-quality and QC results, ranks the moments worth a look, and renders a contact sheet
of them from the delivered file. It measures nothing and changes nothing; it exists so the final review (and the
owner, later) can see the whole quality picture in one place. Missing inputs are reported, never invented.
"""
from __future__ import annotations

import json
from pathlib import Path

from fstk.core.errors import GateError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json
from fstk.core.timeutil import utc_now_iso, utc_stamp
from fstk.quality import contact, geometry, report
from fstk.workspace import copies

from .base import Stage, StepOutput, StepPlan, ValueSet, register
from .qc import _deliverable_key


def _load(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _fixes(path: Path | None) -> list[dict]:
    if path is None or not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines()[1:]:
        cols = line.split("\t")
        if len(cols) >= 2 and cols[0].isdigit():
            out.append({"frame": int(cols[0])})
    return out


def capture_rows(ctx, m) -> list[dict]:
    """The captures' signal-to-noise and RF dropouts (``quality.sidecar``), and whether the master's render corrected
    the dropouts. Never fatal: a capture folder that is gone leaves the cached figures or none."""
    import math

    from fstk.quality import sidecar

    from .stack import _capture_paths

    try:
        paths = _capture_paths(ctx, m)
    except Exception:                                  # captures moved or freed: the cache may still have them
        paths = {}
    sidecars = {label: p.with_name(p.name + ".json") for label, p in paths.items()}
    for label in m.capture_labels:
        sidecars.setdefault(label, Path("missing") / f"{label}.tbc.json")
    try:
        summaries = sidecar.collect(sidecars, ctx.root("reports"))
    except Exception as exc:                          # an unreadable sidecar is reported, never fatal here
        return [{"area": "Source chain", "check": "capture signal-to-noise (ld-decode, VITS lines)", "status": "NOTE",
                 "detail": f"not read: {exc}"}]
    applied = m.get("stack.dropout_correction")
    corrected = None if applied is None else applied != "off"
    if corrected is None and m.artifact("stack_master"):
        corrected = False                             # rendered before CP216: there was no correction then
    stack, best = m.get("stack.stack_sigma"), m.get("stack.best_single_sigma")
    gain = (20 * math.log10(best / stack) if isinstance(stack, int | float) and isinstance(best, int | float)
            and stack > 0 and best > 0 else None)
    return sidecar.rows(summaries, labels=list(m.capture_labels), corrected=corrected, stack_gain_db=gain)


@register
class EpisodeReport(Stage):
    id = "episode-report"
    tools = ("ffmpeg",)
    title = "Per-episode quality report and contact sheet"
    description = ("Gathers the quality and QC results into one report next to the deliverable, ranks the "
                   "moments worth a look and renders a contact sheet of them. Read-only with respect to the media.")
    requires = (ValueSet("video.frames"), ValueSet("video.duration_s"))
    writes = ("quality.verdict",)
    writes_artifacts = ("episode_quality_report", "episode_contact_sheet")
    helps_review_of = "qc-report"        # the final review shows it, so it does not wait for that review
    resource = "prep"     # 12 s of probing and a contact sheet: light work (owner 2026-12-02)

    def plan(self, ctx, params):
        m = ctx.manifest
        deliverable = ctx.artifact_path(_deliverable_key(m), m)
        if not deliverable.is_file():
            raise GateError(f"deliverable missing: {deliverable}")
        run = utc_stamp()[:15].lower()
        reports = ctx.root("reports")
        qcs = sorted(reports.glob("qc-*.json"))
        outs = {"json": reports / f"episode-quality-{run}.json", "md": reports / f"episode-quality-{run}.md",
                "png": reports / f"episode-contact-{run}.png"}
        beside = deliverable.with_name(deliverable.stem + ".quality.md")
        return StepPlan(self.id, params, inputs=[deliverable], outputs=[outs["json"], outs["md"], beside],
                        summary=f"quality report for {deliverable.name}",
                        data={"deliverable": str(deliverable), "beside": str(beside), "qc": str(qcs[-1]) if qcs else None,
                              **{k: str(v) for k, v in outs.items()}})

    def run(self, ctx, plan):
        d, m = plan.data, ctx.manifest

        def art(key):
            return ctx.artifact_path(key, m) if m.artifact(key) else None
        video = _load(art("quality_video_report"))
        audio = _load(art("audio_quality_report"))
        qc = _load(Path(d["qc"])) if d["qc"] else None
        frames, duration = int(m.require("video.frames")), float(m.require("video.duration_s"))
        try:
            stream = ctx.tool("ffmpeg").probe(Path(d["deliverable"])).only("video").raw
            from fstk.media.rates import project_rates

            tags = geometry.check_colour_tags(stream, expect_dar=m.get("quality.dar"), expect_sar=m.get("quality.sar"),
                                              pal=project_rates(m).pal,
                                              converted=(m.get("deliverable.video_encoding") or {}).get("colour"))
        except Exception as exc:                      # a probe failure is reported, never hidden or fatal here
            tags = [{"check": "ffprobe", "value": str(exc), "expected": "readable", "status": "FAIL"}]
        if m.artifact("stack_master"):
            from .stack import LOSSLESS_MASTER_CODECS
            try:
                codec = ctx.tool("ffmpeg").probe(ctx.artifact_path("stack_master", m)).only("video").raw.get("codec_name")
            except Exception as exc:                  # reported, not fatal: the master may have been archived
                codec = f"unreadable ({exc})"
            tags.append({"area": "Source chain", "check": "stack master is lossless (single lossy generation)",
                         "value": codec, "expected": "/".join(LOSSLESS_MASTER_CODECS),
                         "status": "PASS" if codec in LOSSLESS_MASTER_CODECS else "FLAG"})
        ctx.report(0.1, "reading the captures' ld-decode measurements")
        source_rows = [copies.report_row(m, copies.read_report(ctx.root("reports") / "copy-ranking.json"))]
        source_rows += capture_rows(ctx, m)
        selection = report.place_gaps(_load(ctx.root("reports") / "efm-selection.json"),
                                      rate_hz=m.get("audio.asetrate"), skip_s=m.get("audio.skip_s"))
        digital = (m.get("audio.sound_tracks") or {}).get("main", "digital") == "digital"
        efm = report.efm_row(selection)
        rep = report.build(str(ctx.episode), m.title or "", video=video, audio=audio, qc=qc,
                           fixes=_fixes(art("quality_fixes")), duration_s=duration, frames=frames, tags=tags,
                           operator_fixes=(_load(art("manualfix_report")) or {}).get("fixes", []),
                           source_rows=source_rows, extra_rows=[efm] if efm else [],
                           selection=selection if digital else None)
        rep["delivered_tags"] = tags
        ctx.report(0.3, "contact sheet of the flagged moments")
        n = contact.contact_sheet(ctx.tool("ffmpeg"), Path(d["deliverable"]), rep["moments"], Path(d["png"]))
        if n:
            rep["contact_sheet"] = d["png"]
        rep.update(created_utc=utc_now_iso(), deliverable=d["deliverable"], contact_frames=n)
        atomic_write_json(d["json"], rep)
        text = report.render_markdown(rep).encode("utf-8")
        atomic_write_bytes(Path(d["md"]), text)
        atomic_write_bytes(Path(d["beside"]), text)
        out = StepOutput(report=Path(d["json"]))
        out.data["verdict"] = rep["verdict"]
        out.measure("quality.verdict", rep["verdict"])
        out.artifacts["episode_quality_report"] = {"root": "reports", "name": Path(d["json"]).name}
        if n:
            out.artifacts["episode_contact_sheet"] = {"root": "reports", "name": Path(d["png"]).name}
        return out

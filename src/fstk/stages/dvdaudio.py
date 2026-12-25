"""``dvd-ld-audio``: the LD stereo track for DVD episodes, timed against the DVD.

Replaces v38 ``measure_audio_rate.py`` (a diagnostic only), the manual rate/origin decision, and
``build_ld_synced.py``. The owner wants the time-aligned LD stereo as the default track of every
DVD episode.

1. **Measure the LD audio clock** (``fstk.media.dvd_audio.measure_clock``). Windows of the native
   EFM audio are matched against the DVD stereo track, mapped to master time through the
   accepted picture alignment's act curves, and fitted (center-referenced, robust) to give
   ``master = intercept + slope·wav``. ``rate = 44100 / slope``; ``intercept`` is the master time
   of WAV sample 0.
2. **Accept automatically** only if the fit is precise: enough windows across the episode, origin
   standard error ≤ 5 ms, slope standard error ≤ 5 ppm, and a stable leave-one-out rate.
   Otherwise the stage is blocked with the numbers. Cross-checks are recorded, not gating: the
   origin against the capture-pad geometry (S01E20: +1 frame for both M1 and P2), and the rate
   against 44100·1000/1001.
3. **Build** corrected + sample-exact synced 24-bit FLAC at the exact rate
   (``stages.ldaudio_build``), with ``AudioSkip = video.delta_s − intercept``. Any A/V-check
   correction (``audio.av_correction``) is applied on top: rate ÷ (1 + drift),
   skip·(1 + drift) − offset.

The DVD is decoded sequentially (never seeked).
"""
from __future__ import annotations

import secrets
from pathlib import Path

from fstk.core.errors import GateError
from fstk.core.fsio import atomic_write_json, read_json
from fstk.core.hashing import sha256_file
from fstk.core.timeutil import utc_now_iso, utc_stamp
from fstk.media import dvd_audio as da
from fstk.media.audio_timing import no_dvd_audio_plan_gib
from fstk.qc.dvdfree import corrected_skip, ld_correction, start_sample, target_samples

from .base import ArtifactExists, Custom, SpaceNeed, Stage, StepOutput, StepPlan, ValueIs, ValueSet, register
from .ldaudio_build import build_corrected_and_synced

RATE_METHOD = "dvd-referenced-clock"
REPORT_SCHEMA = "fstk-dvd-ld-audio-v1"
ACCEPT = {"min_windows": 40, "min_coverage": 0.8, "max_intercept_stderr_ms": 5.0, "max_slope_stderr_ppm": 5.0,
          "max_loo_spread_ppm": 5.0}
#: Outer limits of a measurement a person may still approve (CP265). Between ``ACCEPT`` and these, the clock is
#: precise to a fraction of a picture frame (a LaserDisc frame is 33 ms) but not to the automatic standard: the step waits
#: for the ``ld-clock`` review. Past them there is too little to go on and the step stops.
REVIEWABLE = {"min_windows": 20, "min_coverage": 0.5, "max_intercept_stderr_ms": 12.0, "max_slope_stderr_ppm": 12.0,
              "max_loo_spread_ppm": 12.0}
NOMINAL_1001_HZ = 44100.0 * 1000.0 / 1001.0
#: Between ``ACCEPT`` and ``REVIEWABLE`` a clock is accepted without a person when what matters holds (owner
#: 2026-12-21, "do we even need to flag errors like this if they're fine?"): the worst sync error the uncertainty
#: allows anywhere in the episode (start error + rate error x length) stays within one picture frame, and the
#: start agrees with the capture's own geometry. Well-measured episodes sit 0.24 to 1.58 frames past the geometry
#: (S01E01/02/05/08, S03E13, S04E05/06), hence 2 frames. The A/V check on the finished file still follows.
WORST_CASE = {"max_worst_ms": 1000.0 * 1001.0 / 30000.0, "max_geometry_frames": 2.0}


def _alignment_accepted(ctx, manifest):
    rec = manifest.get("video.dvd_alignment") or {}
    ok = bool(rec.get("acts"))
    return ok, "accepted DVD alignment with act curves" if ok else "video.dvd_alignment (accepted) is required"


def reviewable_limits() -> dict:
    """``REVIEWABLE``, never stricter than ``ACCEPT`` (a test or a future change that loosens ACCEPT keeps working)."""
    return {**REVIEWABLE, "min_windows": min(REVIEWABLE["min_windows"], ACCEPT["min_windows"]),
            "min_coverage": min(REVIEWABLE["min_coverage"], ACCEPT["min_coverage"]),
            **{k: max(REVIEWABLE[k], ACCEPT[k]) for k in ("max_intercept_stderr_ms", "max_slope_stderr_ppm",
                                                          "max_loo_spread_ppm")}}


def clock_issues(fit: da.ClockFit, limits: dict | None = None) -> list[str]:
    """What keeps a fit from the given limits (``ACCEPT``, the automatic standard, unless others are passed)."""
    lim = ACCEPT if limits is None else limits
    issues = []
    if fit.windows_used < lim["min_windows"]:
        issues.append(f"only {fit.windows_used} usable windows (need {lim['min_windows']})")
    if fit.coverage < lim["min_coverage"]:
        issues.append(f"windows cover only {fit.coverage:.0%} of the side (need {lim['min_coverage']:.0%})")
    if fit.intercept_stderr_ms > lim["max_intercept_stderr_ms"]:
        issues.append(f"origin standard error {fit.intercept_stderr_ms:.1f} ms (limit {lim['max_intercept_stderr_ms']:.1f})")
    if fit.slope_stderr_ppm > lim["max_slope_stderr_ppm"]:
        issues.append(f"rate standard error {fit.slope_stderr_ppm:.1f} ppm (limit {lim['max_slope_stderr_ppm']:.1f})")
    spread = fit.loo_rate_ppm_range[1] - fit.loo_rate_ppm_range[0]
    if spread > lim["max_loo_spread_ppm"]:
        issues.append(f"leave-one-out rate spread {spread:.1f} ppm (limit {lim['max_loo_spread_ppm']:.1f})")
    return issues


def worst_case_ms(fit: da.ClockFit, duration_s: float) -> float:
    """The largest sync error the measurement's uncertainty allows anywhere in the episode: the start error plus
    the rate error carried to the end (the rate error is the larger of its standard error and half the
    leave-one-out spread)."""
    spread = fit.loo_rate_ppm_range[1] - fit.loo_rate_ppm_range[0]
    rate_ppm = max(fit.slope_stderr_ppm, spread / 2.0)
    return fit.intercept_stderr_ms + rate_ppm * 1e-6 * duration_s * 1000.0


def worst_case_issues(worst_ms: float, geometry_frames: float) -> list[str]:
    """Why a clock between the automatic and the outer limits still needs a person (empty: it does not)."""
    issues = []
    if worst_ms > WORST_CASE["max_worst_ms"]:
        issues.append(f"the sound could be up to {worst_ms:.0f} ms off somewhere in the episode "
                      f"(more than one picture frame, {WORST_CASE['max_worst_ms']:.0f} ms)")
    if abs(geometry_frames) > WORST_CASE["max_geometry_frames"]:
        issues.append(f"the measured start is {geometry_frames:+.2f} frames from where the capture itself puts it "
                      f"(more than {WORST_CASE['max_geometry_frames']:.0f})")
    return issues


def clock_review_view(fit: da.ClockFit, issues: list[str], duration_s: float, chart: str | None = None
                      ) -> tuple[str, dict]:
    """(plain summary, ``review_view``) for a borderline clock: what was measured, why it is held, what to look at
    (the chart of every stretch, and each picture act on the episode bar) and what to decide."""
    from fstk.media.clock_chart import act_tone

    acts = fit.per_act_residual_ms or []
    worst = max(acts, key=lambda a: abs(float(a["mean_ms"])), default=None)
    act_line = ""
    if worst is not None and len(acts) > 1:
        others = [float(a["mean_ms"]) for a in acts if a is not worst]
        act_line = (f" The acts average {', '.join(f'{float(a['mean_ms']):+.1f}' for a in acts)} ms; act "
                    f"{int(worst['act']) + 1} sits furthest out ({float(worst['mean_ms']):+.1f} ms against "
                    f"{min(others):+.1f} to {max(others):+.1f} ms for the rest).")
    summary = (f"The LaserDisc sound was timed against the DVD to ±{fit.intercept_stderr_ms:.1f} ms at the start and "
               f"±{fit.slope_stderr_ppm:.1f} ppm in rate ({fit.windows_used} stretches, {fit.coverage:.0%} of the side). "
               f"Held for you because {'; and '.join(issues)}.{act_line}")
    marks = [{"start_s": float(a["start_s"]), "end_s": float(a["end_s"]), "tone": act_tone(float(a["mean_ms"])),
              "label": f"act {int(a['act']) + 1}: {float(a['mean_ms']):+.1f} ms ({a['windows']} stretches)"}
             for a in acts]
    view = {"verdict": "DECIDE", "tone": "warn", "headline": "the sound timing may be more than a frame off somewhere",
            "reasons": list(issues), "duration_s": duration_s, "timeline": marks, "spots": [],
            "how_to_look": ("In the chart, each dot is one stretch of sound and how far it sits from a single "
                            "steady clock. Look for a flat band near 0: then the clock is right and the wider error "
                            "is just scatter, so Approve. If one act's bar sits apart from the others (the episode "
                            "bar shows it in amber or red), that act's picture match is off: Reject, and check the "
                            "LaserDisc-to-DVD match there. The moved 5.1 check and the A/V check on the finished "
                            "file come later either way.")}
    if chart:
        view["sheet"] = Path(chart).name
    return summary, view


def refresh_review_view(report_path: Path) -> dict:
    """The ``ld-clock`` review view of a report, with its chart: for reports written before the chart existed (CP265),
    the chart is drawn now beside the report from the clock it recorded (the report itself is not changed)."""
    from fstk.media.clock_chart import render_clock_chart

    rep = read_json(report_path)
    view = dict(rep.get("review_view") or {})
    if view.get("sheet") and (report_path.parent / view["sheet"]).is_file():
        return view
    clock = dict(rep["clock"])
    windows = [da.Window(**w) for w in clock.pop("windows", [])]
    fit = da.ClockFit(**clock, windows=windows)
    chart = report_path.with_suffix(".png")
    duration = float(view.get("duration_s") or rep.get("target_samples", 0) / 44100.0)
    render_clock_chart(fit.summary(), chart, title=f"{rep.get('episode', '')}: LaserDisc sound clock against the DVD "
                       "(held for review)", span_s=duration)
    return clock_review_view(fit, list(rep.get("held_for_review") or view.get("reasons") or []), duration,
                             str(chart))[1]


def waived_by_report(report_path: Path) -> str | None:
    """For a clock already waiting for review: the reason it no longer needs one under the worst-case rule, or None.
    (S01E15, 2026-12-21, was held under the earlier rule; it carries on without a decision.)"""
    try:
        rep = read_json(report_path)
        clock = dict(rep["clock"])
        windows = [da.Window(**w) for w in clock.pop("windows", [])]
        fit = da.ClockFit(**clock, windows=windows)
        duration = float(rep["target_samples"]) / 44100.0
        geometry = float(rep["cross_checks"]["origin_minus_pad_geometry_frames"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if clock_issues(fit, reviewable_limits()):
        return None
    worst = worst_case_ms(fit, duration)
    if worst_case_issues(worst, geometry):
        return None
    return (f"accepted without review: at worst {worst:.0f} ms off anywhere in the episode (under one frame), "
            f"start {geometry:+.2f} frames from the capture geometry")


@register
class DvdLdAudio(Stage):
    id = "dvd-ld-audio"
    tools = ("ffmpeg",)
    title = "LD stereo timed against the DVD (rate + origin)"
    description = ("Measures the LD audio clock against the DVD stereo through the picture alignment, "
                   "accepts it automatically when precise, and builds the exact-rate, sample-exact LD track.")
    requires = (ValueIs("mode.dvd_reference_available", True), Custom("dvd-alignment", _alignment_accepted),
                ValueSet("audio.capture"), ValueSet("audio.pad_frames"), ValueSet("video.frames"),
                ValueSet("video.delta_s"), ArtifactExists("ld_native"), ArtifactExists("dvd"))
    writes = ("audio.rate_method", "audio.asetrate", "audio.resampler", "audio.skip_s", "audio.skip_method",
              "audio.wav0_master_frame", "audio.dvd_clock", "audio.corrected_duration_s",
              "deliverable.ld_audio_source")
    writes_artifacts = ("ld_corrected", "ld_synced", "audio_timing_report")
    resource = "side"
    review = "ld-clock"
    def reads_artifacts(self, manifest):
        return ("ld_native",)

    review_when = ("only when the measurement leaves more than one picture frame of possible sync error somewhere in "
                   "the episode, or its start disagrees with the capture geometry by more than 2 frames; far less "
                   "precise stops the step")

    @staticmethod
    def review_waived(outputs: list[Path]) -> str | None:
        report = next((p for p in outputs if p.suffix == ".json"), None)
        return waived_by_report(report) if report is not None else None

    def plan(self, ctx, params):
        m = ctx.manifest
        source, dvd = ctx.artifact_path("ld_native", m), ctx.artifact_path("dvd", m)
        for p in (source, dvd):
            if not p.is_file():
                raise GateError(f"input missing: {p}")
        run = f"{utc_stamp()[:15].lower()}-{secrets.token_hex(3)}"
        audio_dir = ctx.root("audio")
        names = {"corrected": audio_dir / f"{ctx.episode.code}-LD20-dvdref-corrected-{run}.flac",
                 "synced": audio_dir / f"{ctx.episode.code}-LD20-dvdref-synced-{run}.flac",
                 "report": ctx.root("reports") / f"dvd-ld-audio-{run}.json"}
        chart = names["report"].with_suffix(".png")
        return StepPlan(self.id, params, inputs=[source, dvd], outputs=list(names.values()), optional_outputs=[chart],
                        space=SpaceNeed("audio", no_dvd_audio_plan_gib(source.stat().st_size),
                                        "corrected + synced 24-bit FLAC of the native WAV"),
                        summary=f"measure the LD clock against {dvd.name}, then build the synced LD track",
                        data={"source": str(source), "dvd": str(dvd), "run": run,
                              "stream": params.get("dvd_stereo_stream"), "chart": str(chart),
                              **{k: str(v) for k, v in names.items()}})

    def _dvd_stereo(self, ff, dvd: Path, explicit) -> str:
        if explicit is not None:
            return f"0:a:{int(explicit)}"
        streams = ff.probe(dvd).of_type("audio")
        stereo = [i for i, s in enumerate(streams) if int(s.raw.get("channels") or 0) == 2]
        if len(stereo) != 1:
            raise GateError(f"expected one stereo DVD audio stream, found channel counts "
                            f"{[s.raw.get('channels') for s in streams]}; set param dvd_stereo_stream")
        return f"0:a:{stereo[0]}"

    def run(self, ctx, plan):
        d, m = plan.data, ctx.manifest
        ff = ctx.tool("ffmpeg")
        source, dvd = Path(d["source"]), Path(d["dvd"])
        selector = self._dvd_stereo(ff, dvd, d["stream"])
        ctx.report(0.02, "decoding LD audio (mono 8 kHz analysis copy)")
        ld_pcm = ff.pcm(source, "0:a:0", da.SR, cancel=ctx.cancel)
        ctx.report(0.06, "decoding DVD stereo sequentially")
        dvd_pcm = ff.pcm(dvd, selector, da.SR, cancel=ctx.cancel)
        ctx.check_cancel()
        try:
            fit = da.measure_clock(ld_pcm, dvd_pcm, m.require("video.dvd_alignment")["acts"],
                                   progress=lambda f: ctx.report(0.1 + 0.2 * f, "matching LD to DVD audio"))
        except ValueError as exc:
            raise GateError(f"the LD audio clock could not be measured against the DVD: {exc}") from None
        issues = clock_issues(fit)
        too_poor = clock_issues(fit, reviewable_limits())
        if too_poor:
            raise GateError("DVD-referenced LD clock too imprecise to use, even with your approval: "
                            + "; ".join(too_poor) + ". Restarting this step measures the same files again; "
                            "check the picture match (LaserDisc to DVD) first.")
        offset_ms, drift_ppm = ld_correction({"audio.av_correction": m.get("audio.av_correction")})
        rate = fit.rate_hz / (1.0 + drift_ppm * 1e-6)
        base_skip = float(m.require("video.delta_s")) - fit.intercept_s
        skip = corrected_skip(base_skip, offset_ms, drift_ppm)
        frames = int(m.require("video.frames"))
        start, target = start_sample(skip), target_samples(frames)
        built = build_corrected_and_synced(ctx, source, rate_hz=rate, start_sample=start, target_samples=target,
                                           corrected=Path(d["corrected"]), synced=Path(d["synced"]),
                                           base=0.35, span=0.6)
        pad = int(m.require("audio.pad_frames"))
        wav0 = fit.intercept_s * da.FPS
        cross = {"origin_minus_pad_geometry_frames": round(wav0 - pad, 3),
                 "rate_minus_44100x1000/1001_ppm": round((fit.rate_hz / NOMINAL_1001_HZ - 1) * 1e6, 2)}
        report = {"schema": REPORT_SCHEMA, "created_utc": utc_now_iso(), "episode": str(ctx.episode), "run": d["run"],
                  "rate_method": RATE_METHOD, "dvd_stereo_stream": selector, "clock": fit.summary(),
                  "acceptance": ACCEPT, "reviewable_limits": reviewable_limits(),
                  "cross_checks": cross, "video_delta_s": m.get("video.delta_s"),
                  "base_skip_s": base_skip, "av_correction": {"offset_ms": offset_ms, "drift_ppm": drift_ppm},
                  "effective_rate_hz": rate, "skip_s": skip, "start_sample": start, "target_samples": target,
                  "source_audio": str(source), "source_audio_sha256": sha256_file(source), "dvd": str(dvd),
                  "resample": built["resample"], "corrected": built["corrected"], "synced": built["synced"]}
        worst = worst_case_ms(fit, target / 44100.0)
        report["worst_case_ms"], report["worst_case_limits"] = round(worst, 2), WORST_CASE
        accepted_on = "automatic limits"
        if issues:
            why = worst_case_issues(worst, cross["origin_minus_pad_geometry_frames"])
            if why:
                issues = why
            else:
                accepted_on = (f"worst case {worst:.0f} ms (under one frame); outside the automatic limits: "
                               + "; ".join(issues))
                issues = []
        report["accepted_on"] = None if issues else accepted_on
        report["held_for_review"] = issues
        out = StepOutput(report=Path(d["report"]))
        out.needs_review = bool(issues)
        if not issues and accepted_on != "automatic limits":
            out.notes.append(f"LD clock accepted on its {accepted_on}")
        if issues:
            from fstk.media.clock_chart import render_clock_chart

            chart = render_clock_chart(fit.summary(), d["chart"], title=f"{ctx.episode}: LaserDisc sound clock "
                                       "against the DVD (held for review)", span_s=target / 44100.0)
            summary, view = clock_review_view(fit, issues, target / 44100.0, str(chart))
            report["review_summary"], report["review_view"] = summary, view
            out.notes.append(summary)
        atomic_write_json(d["report"], report)
        note = (f"LD clock {fit.rate_hz:.4f} Hz ({fit.rate_ppm:+.1f} ppm ±{fit.slope_stderr_ppm:.1f}), WAV0 at master "
                f"frame {wav0:.2f} (±{fit.intercept_stderr_ms:.1f} ms); {fit.windows_used} windows")
        out.measure("audio.rate_method", RATE_METHOD, note=note)
        out.measure("audio.asetrate", rate, note="exact applied rate (DVD-referenced clock, A/V correction included)")
        out.measure("audio.resampler", built["resample"]["resampler"])
        out.measure("audio.skip_s", skip)
        out.measure("audio.skip_method", "video.delta_s − DVD-referenced WAV0 master time (+ A/V correction)",
                    note="measured by dvd-ld-audio against the DVD stereo through the accepted picture alignment")
        out.measure("audio.wav0_master_frame", wav0, note=note)
        out.measure("audio.dvd_clock", {k: v for k, v in fit.summary().items() if k != "windows"} | {"cross_checks": cross})
        dur = float(built["corrected"]["stream"].get("duration") or 0.0)
        if dur > 0:
            out.measure("audio.corrected_duration_s", dur)
        out.measure("deliverable.ld_audio_source", "ld_synced")
        audio_root, reports_root = ctx.root("audio"), ctx.root("reports")
        out.artifacts["ld_corrected"] = {"root": "audio", "name": Path(d["corrected"]).relative_to(audio_root).as_posix()}
        out.artifacts["ld_synced"] = {"root": "audio", "name": Path(d["synced"]).relative_to(audio_root).as_posix()}
        out.artifacts["audio_timing_report"] = {"root": "reports",
                                                "name": Path(d["report"]).relative_to(reports_root).as_posix()}
        return out

    def verify(self, ctx, plan, output):
        d, rep = plan.data, read_json(plan.data["report"])
        issues = []
        for key in ("corrected", "synced"):
            p = Path(d[key])
            if not p.is_file() or sha256_file(p) != rep[key]["output_sha256"]:
                issues.append(f"{p.name} missing or changed after the report was written")
        if rep["resample"]["synced_samples"] != rep["target_samples"]:
            issues.append("synced sample count differs from the target")
        return issues



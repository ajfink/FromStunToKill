"""dvd-ld-audio end to end: real FFmpeg decodes of a synthetic DVD stereo track and LD EFM WAV."""
from __future__ import annotations

import json
import shutil
import subprocess
import wave

import numpy as np
import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.media import dvd_audio as da
from fstk.stages import dvdaudio
from fstk.tools.ffmpeg import FFmpeg
from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace
from tests.unit.test_dvd_audio import ACTS, ICPT, SLOPE, content

pytestmark = [pytest.mark.media, pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg")]
EP = EpisodeId.parse("DS9:S01E20")
FRAMES = 7000                       # 23.976 output frames ≈ 292 s
DELTA = 5.0


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setitem(dvdaudio.ACCEPT, "min_windows", 12)        # a short synthetic side
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    audio = prof.root("audio", EP)
    audio.mkdir(parents=True)
    sr = 44100
    t = np.arange(int(320 * sr)) / sr
    x = np.clip(content(ICPT + SLOPE * t), -32767, 32767).astype("<i2")
    with wave.open(str(audio / "M1-efm.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.column_stack([x, x]).tobytes())
    amap = da.ActMap(ACTS)
    td = np.arange(325 * 48000) / 48000
    coarse = td[::480]
    m = np.array([amap.dvd_to_master_s(v) if amap.act_of_dvd(v * da.FPS) is not None else np.nan for v in coarse])
    y = np.clip(content(np.interp(td, coarse[np.isfinite(m)], m[np.isfinite(m)])), -32767, 32767).astype("<i2")
    raw = tmp_path / "dvd.s16"
    np.column_stack([y, y]).tofile(raw)
    raw6 = tmp_path / "dvd6.s16"
    np.repeat(y[:, None], 6, axis=1).tofile(raw6)
    srt = tmp_path / "dvd.srt"
    srt.write_text("1\n00:00:20,000 --> 00:00:22,000\nBefore the edit.\n\n"
                   "2\n00:03:00,000 --> 00:03:02,500\nAfter the edit.\n", encoding="utf-8")
    dvd = tmp_path / "dvd.mkv"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "s16le", "-ar", "48000", "-ac", "6", "-channel_layout", "5.1(side)",
                    "-i", str(raw6), "-f", "s16le", "-ar", "48000", "-ac", "2", "-i", str(raw), "-i", str(srt),
                    "-map", "0:a", "-map", "1:a", "-map", "2:s", "-metadata:s:s:0", "language=eng",
                    "-t", "325", "-c:a", "flac", "-c:s", "srt", str(dvd)], check=True, timeout=300)
    mf = Manifest.new(EP, title="In the Hands of the Prophets")
    mf.set("mode.dvd_reference_available", True, by="op")
    mf.set("video.dvd_alignment", {"decision": "AUTO-ACCEPTED", "acts": ACTS}, by="t")
    for key, value in (("audio.capture", "M1"), ("audio.pad_frames", 96), ("video.frames", FRAMES),
                       ("video.delta_s", DELTA)):
        mf.set(key, value, by="t")
    mf.set_artifact("ld_native", root="audio", name="M1-efm.wav")
    mf.set_artifact("dvd", path=str(dvd))
    ws = EpisodeWorkspace(prof, EP)
    ws.store.create(mf, by="t", reason="setup")
    return prof, ws


def run(prof, job):
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": job,
            "steps": [{"id": "audio", "stage": "dvd-ld-audio", "params": {}, "after": []}]}
    return Engine(prof, plan, actor="op", tool_overrides={"ffmpeg": FFmpeg("ffmpeg", "ffprobe")}).run()


def test_measures_the_clock_against_the_dvd_and_builds_the_synced_track(env):
    prof, ws = env
    st = run(prof, "a1")["steps"]["audio"]
    assert st["status"] == "passed", st.get("issues")
    m = ws.store.load()
    assert abs(m.get("audio.wav0_master_frame") / da.FPS - ICPT) < 0.003
    assert abs(m.get("audio.asetrate") - 44100 / SLOPE) < 0.2
    assert abs(m.get("audio.skip_s") - (DELTA - ICPT)) < 0.003
    rep = json.loads((prof.root("reports", EP) / m.artifact("audio_timing_report")["name"]).read_text())
    assert rep["dvd_stereo_stream"] == "0:a:1"                        # the unique 2-channel stream
    assert rep["resample"]["synced_samples"] == round(FRAMES * 1001 * 44100 / 24000)
    assert rep["cross_checks"]["origin_minus_pad_geometry_frames"] == pytest.approx(ICPT * da.FPS - 96, abs=0.1)


def test_av_check_correction_is_applied_on_a_dvd_episode(env):
    prof, ws = env
    assert run(prof, "a1")["steps"]["audio"]["status"] == "passed"
    first = ws.store.load().get("audio.skip_s")
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "fix",
            "steps": [{"id": "fix", "stage": "av-correction", "after": [],
                       "params": {"track": "ld", "verdicts": [{"t_s": t, "verdict": "late"} for t in (40, 120, 250)]}},
                      {"id": "audio", "stage": "dvd-ld-audio", "params": {}, "after": ["fix"]}]}
    state = Engine(prof, plan, actor="op", tool_overrides={"ffmpeg": FFmpeg("ffmpeg", "ffprobe")}).run()
    assert state["steps"]["audio"]["status"] == "passed", state["steps"]
    m = ws.store.load()
    off = m.get("audio.av_correction")["ld"]["current"]["offset_ms"]
    assert off < 0 and abs(m.get("audio.skip_s") - (first - off / 1000)) < 1e-6   # audio now earlier


def test_retime_places_dvd_51_and_subtitles_on_the_ld_timeline(env):
    prof, ws = env
    assert run(prof, "a1")["steps"]["audio"]["status"] == "passed"
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "rt",
            "steps": [{"id": "rt", "stage": "dvd-retime", "params": {}, "after": []}]}
    st = Engine(prof, plan, actor="op", tool_overrides={"ffmpeg": FFmpeg("ffmpeg", "ffprobe")}).run()["steps"]["rt"]
    assert st["status"] == "passed", st.get("issues")
    m = ws.store.load()
    assert m.get("deliverable.mux_tracks") == ["ld", "51", "srt"] and m.get("retime.srt_cues") == 2
    assert isinstance(m.get("retime.srt_source_shift_s"), float)           # the DVD's own subtitle timing
    rmap = json.loads((prof.root("reports", EP) / m.artifact("retime_map")["name"]).read_text())
    # the synthetic LD has 15 frames (0.5 s) the DVD lacks: one switch, filled from the LD
    (sw,) = rmap["switches"]
    assert abs(sw["ld_only_s"] - 15 / da.FPS) < 0.02 and sw["dvd_only_s"] == 0
    assert abs(rmap["ld_fill_seconds"] - 15 / da.FPS) < 0.05
    ver = json.loads((prof.root("reports", EP) / "retime-audio-verification.json").read_text())
    assert ver["status"] == "PASS" and abs(ver["median_offset_ms"]) < 5
    chart = prof.root("reports", EP) / "retime-audio-verification.png"
    assert chart.is_file() and chart.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and ver["chart"] == chart.name
    assert "follows the LD audio" in ver["review_summary"]
    five = FFmpeg("ffmpeg", "ffprobe").probe(prof.root("audio", EP) / m.artifact("retimed_51")["name"]).only("audio")
    assert five.raw["channels"] == 6 and int(five.raw["duration_ts"]) == round(FRAMES * 1001 / 24000 * 48000)
    srt = (prof.root("subs", EP) / m.artifact("retimed_srt")["name"]).read_text()
    # DVD 20.0 s → master 20.0 + 30/FPS → output (master − DELTA) for the first act
    first = 20.0 + 30 / da.FPS - DELTA
    stamp = srt.splitlines()[1].split(" --> ")[0]
    h, mi, rest = stamp.split(":")
    sec, ms = rest.split(",")
    assert abs(int(h) * 3600 + int(mi) * 60 + int(sec) + int(ms) / 1000 - first) < 0.01


def _mute(env, tmp_path, *, both: bool, a: int = 200, b: int = 230) -> dict:
    """Silence ``a``..``b`` in the DVD's 5.1 (``both``: in its stereo as well) once the LaserDisc's sound is lined up, then
    run the retime step."""
    prof, ws = env
    assert run(prof, "a1")["steps"]["audio"]["status"] == "passed"
    dvd = tmp_path / "dvd.mkv"
    new, off = tmp_path / "new.mkv", f"volume=0:enable='between(t,{a},{b})'"
    subprocess.run(["ffmpeg", "-v", "error", "-i", str(dvd), "-map", "0", "-c", "copy", "-c:a", "flac", "-filter:a:0", off,
                    *(["-filter:a:1", off] if both else []), str(new)], check=True, timeout=300)
    new.replace(dvd)
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "rt",
            "steps": [{"id": "rt", "stage": "dvd-retime", "params": {}, "after": []}]}
    return Engine(prof, plan, actor="op", tool_overrides={"ffmpeg": FFmpeg("ffmpeg", "ffprobe")}).run()["steps"]["rt"]


def test_a_hole_in_the_51_alone_stops_the_step(env, tmp_path):
    """Deep analysis 4: the check left the silent part out as "too unlike to compare" and passed."""
    st = _mute(env, tmp_path, both=False)
    assert st["status"] == "failed", st
    assert "silent where the LaserDisc and the DVD have sound" in json.dumps(st)


@pytest.mark.parametrize("skip", [False, True])
def test_silence_the_dvd_itself_has_is_shown_for_review(env, tmp_path, skip):
    """Also with "Skip human reviews" on: the final check refuses such a 5.1 unless a person approved it."""
    prof, _ws = env
    prof.ui = {**(prof.ui or {}), "skip_reviews": skip}
    st = _mute(env, tmp_path, both=True)
    assert st["status"] == "awaiting-review", st
    ver = json.loads((prof.root("reports", EP) / "retime-audio-verification.json").read_text())
    (s,) = ver["silent"]
    assert ver["status"] == "FAIL" and not s["dvd_has_sound"] and 28 <= s["end_s"] - s["start_s"] <= 31
    assert "silent where the LD has sound" in ver["review_summary"]


def _evidence(st):
    from pathlib import Path
    return [Path(fp["path"]) for fp in st["outputs"]]


@pytest.mark.usefixtures("reviews_wait")
def test_a_borderline_clock_waits_for_a_review_and_is_used_once_approved(env, monkeypatch):
    prof, ws = env
    monkeypatch.setitem(dvdaudio.ACCEPT, "max_intercept_stderr_ms", 1e-9)     # every real fit is "a little past it"
    monkeypatch.setitem(dvdaudio.WORST_CASE, "max_worst_ms", 1e-9)           # ... and could be over a frame off
    state = run(prof, "b1")
    st = state["steps"]["audio"]
    assert st["status"] == "awaiting-review", st.get("issues")
    assert ws.store.load().get("audio.rate_method") is None                  # nothing committed before a decision
    rep = json.loads(next(p for p in _evidence(st) if p.suffix == ".json").read_text())
    assert rep["held_for_review"] and "could be up to" in rep["held_for_review"][0]
    assert rep["review_view"]["verdict"] == "DECIDE" and "picture frame" in rep["review_summary"]
    # something to look at (owner 2026-12-21): the chart is evidence, and the acts are marked on the episode bar
    chart = next(p for p in _evidence(st) if p.suffix == ".png")
    assert chart.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and rep["review_view"]["sheet"] == chart.name
    assert rep["review_view"]["timeline"] and all("act" in m["label"] for m in rep["review_view"]["timeline"])
    # a report written before the chart existed (CP265) gets one drawn when the review is opened
    old = next(p for p in _evidence(st) if p.suffix == ".json")
    legacy = old.with_name("legacy-" + old.name)
    doc = json.loads(old.read_text())
    doc["review_view"].pop("sheet")
    doc["review_view"]["timeline"] = []
    legacy.write_text(json.dumps(doc))
    view = dvdaudio.refresh_review_view(legacy)
    assert (legacy.parent / view["sheet"]).is_file() and view["timeline"]
    ws.approvals.record(review="ld-clock", decision="APPROVED", note="well under a frame", actor="op",
                        evidence=_evidence(st), manifest=ws.store.load(), extra={"job": "b1", "step": "audio"})
    # the next run of the same job applies the approval; the step is not measured again
    after = run(prof, "b1")["steps"]["audio"]
    assert after["status"] == "passed", after.get("issues")
    m = ws.store.load()
    assert m.get("audio.rate_method") == "dvd-referenced-clock" and m.artifact("ld_synced")


def test_a_clock_past_the_limits_but_under_a_frame_at_worst_is_accepted_without_review(env, monkeypatch):
    """Owner 2026-12-21: "do we even need to flag errors like this if they're fine?" (S01E15: 6.5 ms start error)."""
    prof, ws = env
    monkeypatch.setitem(dvdaudio.ACCEPT, "max_intercept_stderr_ms", 1e-9)
    st = run(prof, "w1")["steps"]["audio"]
    assert st["status"] == "passed", st.get("issues")
    m = ws.store.load()
    assert m.get("audio.rate_method") == "dvd-referenced-clock"
    rep = json.loads((prof.root("reports", EP) / m.artifact("audio_timing_report")["name"]).read_text())
    assert rep["held_for_review"] == [] and rep["accepted_on"].startswith("worst case")
    assert rep["worst_case_ms"] < dvdaudio.WORST_CASE["max_worst_ms"]


@pytest.mark.usefixtures("reviews_wait")
def test_a_clock_already_waiting_carries_on_once_the_rule_no_longer_asks_for_review(env, monkeypatch):
    """S01E15 was held under the CP265 rule; the next run of its job goes on without a decision."""
    prof, ws = env
    monkeypatch.setitem(dvdaudio.ACCEPT, "max_intercept_stderr_ms", 1e-9)
    monkeypatch.setitem(dvdaudio.WORST_CASE, "max_worst_ms", 1e-9)
    st = run(prof, "h1")["steps"]["audio"]
    assert st["status"] == "awaiting-review"
    monkeypatch.setitem(dvdaudio.WORST_CASE, "max_worst_ms", 33.4)            # the rule as shipped
    after = run(prof, "h1")["steps"]["audio"]
    assert after["status"] == "passed", after.get("issues")
    assert ws.store.load().get("audio.rate_method") == "dvd-referenced-clock"
    assert not ws.approvals.history("ld-clock")                               # nobody had to decide


def test_worst_case_rule_on_s01e15_numbers():
    fit = _fit_like(intercept_stderr_ms=6.52, slope_stderr_ppm=4.02, loo=[-3.84, -2.55])
    worst = dvdaudio.worst_case_ms(fit, 2724.0)
    assert 17 < worst < 18
    assert dvdaudio.worst_case_issues(worst, 0.62) == []
    assert "could be up to" in dvdaudio.worst_case_issues(40.0, 0.62)[0]
    assert "capture itself" in dvdaudio.worst_case_issues(worst, 2.5)[0]


def _fit_like(*, intercept_stderr_ms, slope_stderr_ppm, loo):
    return da.ClockFit(slope=1.0, intercept_s=0.02, rate_hz=44100.0, rate_ppm=0.0, residual_mad_ms=25.0,
                       residual_max_ms=125.0, windows_used=131, windows_total=228, coverage=0.94,
                       loo_rate_ppm_range=loo, intercept_stderr_ms=intercept_stderr_ms,
                       slope_stderr_ppm=slope_stderr_ppm)


def test_a_clock_too_imprecise_even_for_review_still_stops(env, monkeypatch):
    prof, _ws = env
    monkeypatch.setitem(dvdaudio.ACCEPT, "max_intercept_stderr_ms", 1e-9)
    monkeypatch.setitem(dvdaudio.REVIEWABLE, "max_intercept_stderr_ms", 1e-9)
    st = run(prof, "c1")["steps"]["audio"]
    assert st["status"] == "blocked"
    assert "too imprecise to use" in st["issues"][0] and "picture match" in st["issues"][0]

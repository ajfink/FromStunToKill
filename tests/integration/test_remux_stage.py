from __future__ import annotations

import json
import shutil
import subprocess

import numpy as np
import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.tools.ffmpeg import FFmpeg
from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace

pytestmark = [pytest.mark.media, pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg")]
EP = EpisodeId.parse("DS9:S01E20")


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", *args], check=True)


@pytest.fixture
def env(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    out, audio, subs = prof.root("out", EP), prof.root("audio", EP), prof.root("subs", EP)
    for d in (out, audio, subs):
        d.mkdir(parents=True)
    video = out / "S01E20-23.976-padfixed-video.mkv"
    ff("-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24000/1001", "-frames:v", "48", "-c:v", "libx264", str(video))
    # Real LD/5.1 tracks are built to the video's sample budget, so -t never cuts them.
    ff("-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "1.9", "-ac", "2", "-c:a", "flac",
       str(audio / "S01E20-LD20-synced.flac"))
    ff("-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000", "-t", "1.9", "-ac", "6", "-c:a", "ac3",
       str(audio / "dvd-51-retimed.ac3"))
    (subs / "retimed.srt").write_text("1\n00:00:00,500 --> 00:00:01,500\nHello.\n")
    m = Manifest.new(EP, title="In the Hands of the Prophets")
    m.set("video.duration_s", 48 * 1001 / 24000, by="t")
    m.set("audio.capture", "P2", by="t")
    m.set("deliverable.mux_tracks", ["ld", "51", "srt"], by="op")
    m.set("deliverable.ld_audio_source", "ld_synced", by="op")
    m.set_artifact("padfixed_video", root="out", name=video.name)
    m.set_artifact("ld_synced", root="audio", name="S01E20-LD20-synced.flac")
    m.set_artifact("retimed_51", root="audio", name="dvd-51-retimed.ac3")
    m.set_artifact("retimed_srt", root="subs", name="retimed.srt")
    ws = EpisodeWorkspace(prof, EP)
    ws.store.create(m, by="t", reason="setup")
    return prof, ws, video


def run(env, job):
    prof, ws, _ = env
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": job,
            "steps": [{"id": "mux", "stage": "remux", "params": {}, "after": []}]}
    return Engine(prof, plan, actor="op", tool_overrides={"ffmpeg": FFmpeg("ffmpeg", "ffprobe")}).run()


def test_remux_needs_no_review_and_proves_identity(env):
    prof, ws, video = env
    state = run(env, "m1")
    st = state["steps"]["mux"]
    assert st["status"] == "passed", st.get("issues")                     # owner: no remux review
    report = json.loads((prof.root("reports", EP) / "remux.json").read_text())
    assert report["status"] == "PASS" and all(r["match"] for r in report["identity"])
    assert [r["stream"] for r in report["identity"]] == ["video", "LD audio", "DVD 5.1", "compatibility audio"]
    streams = FFmpeg("ffmpeg", "ffprobe").probe(prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv").streams
    audio = [s.raw for s in streams if s.codec_type == "audio"]
    assert audio[0]["disposition"]["default"] == 1 and audio[1]["disposition"]["default"] == 0
    assert audio[2]["codec_name"] == "aac" and audio[2]["disposition"]["default"] == 0   # compatibility track last
    layout = ws.store.load().get("deliverable.audio_layout")
    assert [t["role"] for t in layout] == ["ld", "51", "compat"]
    # an A/V-check rerun remuxes again: a new version, the first one untouched
    first = (prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv").read_bytes()
    assert run(env, "m1-rerun")["steps"]["mux"]["status"] == "passed"
    assert (prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD-r2.mkv").is_file()
    assert (prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv").read_bytes() == first
    assert ws.store.load().artifact("padfixed")["name"] == "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD-r2.mkv"


def test_overlong_track_is_caught_by_packet_identity(env):
    prof, ws, video = env
    ff("-y", "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100", "-t", "3.0", "-ac", "2", "-c:a", "flac",
       str(prof.root("audio", EP) / "S01E20-LD20-synced.flac"))
    st = run(env, "m2")["steps"]["mux"]
    assert st["status"] == "failed" and any("LD audio packet hash changed" in i for i in st["issues"])
    assert not (prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv").exists()


def _pcm(path, stream):
    """One stream as it plays (its timestamps respected), mono 44.1 kHz."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:a:{stream}", "-af",
                          "aresample=async=1:first_pts=0", "-ac", "1", "-ar", "44100", "-f", "f32le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, "<f4")


@pytest.mark.parametrize("past_packet", [1, 30, 572])
def test_lossy_tracks_of_a_full_length_programme_are_whole_and_in_time(env, past_packet):
    """minty 2026-12-22 (DS9 S03E16): sound as long as the picture lost its last AAC packet to -t, and the AAC track
    played 23 ms late. ``past_packet``: samples between the last AAC packet boundary and the end."""
    prof, ws, _ = env
    samples = 86 * 1024 + past_packet
    ff("-y", "-f", "lavfi", "-i", f"anoisesrc=r=44100:a=0.2:seed=3:c=pink,atrim=end_sample={samples}", "-ac", "2",
       "-c:a", "flac", str(prof.root("audio", EP) / "S01E20-LD20-synced.flac"))
    with ws.store.transaction(by="op", reason="settings") as m:
        m.set("video.duration_s", samples / 44100, by="t")
        m.set("deliverable.mux_tracks", ["ld"], by="op")
        m.set("settings.output", {"audio": {"compat": True}}, by="op")
    video = prof.root("out", EP) / "S01E20-23.976-padfixed-video.mkv"
    ff("-y", "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=24000/1001", "-frames:v", "47", "-c:v", "libx264",
       str(video))
    st = run(env, "m-full")["steps"]["mux"]
    assert st["status"] == "passed", st.get("issues")
    out = prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv"
    ld, aac = _pcm(out, 0), _pcm(out, 1)
    n = min(len(ld), len(aac))
    corr = np.fft.irfft(np.fft.rfft(aac[:n], 2 * n) * np.conj(np.fft.rfft(ld[:n], 2 * n)))
    lag = int(corr.argmax())
    lag = lag if lag < n else lag - 2 * n
    assert abs(lag) / 44100 < 0.002, f"the AAC track plays {lag / 44.1:.1f} ms off the LD track"


def test_remux_follows_the_episode_audio_settings(env):
    prof, ws, _ = env
    with ws.store.transaction(by="op", reason="settings") as m:
        m.set("settings.output", {"audio": {"stereo_codec": "opus", "stereo_bitrate": 256, "include_51": False,
                                            "compat": False}}, by="op")
    st = run(env, "m-settings")["steps"]["mux"]
    assert st["status"] == "passed", st.get("issues")
    out = prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv"
    audio = [s.raw for s in FFmpeg("ffmpeg", "ffprobe").probe(out).streams if s.codec_type == "audio"]
    assert [a["codec_name"] for a in audio] == ["opus"]
    report = json.loads((prof.root("reports", EP) / "remux.json").read_text())
    assert all(r["match"] for r in report["identity"])          # identity checked against the encoded file


def test_a_51_compatibility_track_is_made_from_the_dvd_51_and_comes_last(env):
    """Owner 2026-12-15: an optional lossy 5.1 copy for players and receivers without FLAC."""
    prof, ws, _ = env
    with ws.store.transaction(by="op", reason="settings") as m:
        m.set("settings.output", {"audio": {"compat51": True}}, by="op")
    st = run(env, "m-compat51")["steps"]["mux"]
    assert st["status"] == "passed", st.get("issues")
    out = prof.root("out", EP) / "Deep Space 9 - S01E20 - In the Hands of the Prophets - LD.mkv"
    audio = [s.raw for s in FFmpeg("ffmpeg", "ffprobe").probe(out).streams if s.codec_type == "audio"]
    assert [(a["codec_name"], a["channels"]) for a in audio][-1] == ("ac3", 6)
    assert audio[-1]["disposition"]["default"] == 0 and audio[-1]["tags"]["title"] == \
        "DVD 5.1 compatibility (AC-3 640 kb/s)"
    assert int(audio[-1]["bit_rate"]) == 640_000
    layout = ws.store.load().get("deliverable.audio_layout")
    assert [t["role"] for t in layout] == ["ld", "51", "compat", "compat51"]
    report = json.loads((prof.root("reports", EP) / "remux.json").read_text())
    assert report["identity"][-1]["stream"] == "5.1 compatibility audio" and all(r["match"] for r in report["identity"])


def test_delivered_file_names_follow_the_owners_convention():
    """Owner 2026-11-30: "<Series Name> - <SxxEyy> - <Episode Title> - LD.mkv"."""
    from fstk.stages.remux import final_stem, is_final_output

    ep = EpisodeId.parse("DS9:S02E08")
    assert final_stem(ep, "Necessary Evil") == "Deep Space 9 - S02E08 - Necessary Evil - LD"
    assert final_stem(EpisodeId.parse("DS9:S01E01"), "Emissary, Part I") == "Deep Space 9 - S01E01 - Emissary, Part I - LD"
    assert final_stem(EpisodeId.parse("VOY:S01E01"), 'Caretaker: Part "1"?') == "Voyager - S01E01 - Caretaker - Part 1 - LD"
    assert final_stem(ep, "  ") == "Deep Space 9 - S02E08 - LD"
    for name in ("Deep Space 9 - S02E08 - Necessary Evil - LD.mkv", "Deep Space 9 - S02E08 - Necessary Evil - LD-r2.mkv",
                 "S02E08-23.976-final-output.mkv", "S02E08-23.976-final-output-r3.mkv"):
        assert is_final_output(name, "S02E08"), name
    assert not is_final_output("Deep Space 9 - S02E09 - Rivals - LD.mkv", "S02E08")
    assert not is_final_output("S02E08-23.976-padfixed-video.mkv", "S02E08")


def test_a_second_ld_sound_is_muxed_after_the_main_one_with_its_measured_title(env):
    """CP176: a disc with digital and analogue sound, both delivered: the second LD track is non-default, after the
    main one, delivered as built (packet identity), titled as sound-tracks measured it."""
    prof, ws, _ = env
    ff("-f", "lavfi", "-i", "sine=frequency=330:sample_rate=44100", "-t", "1.9", "-ac", "2", "-c:a", "flac",
       str(prof.root("audio", EP) / "S01E20-LD2-synced.flac"))
    with ws.store.transaction(by="op", reason="second sound") as m:
        m.set("deliverable.mux_tracks", ["ld", "ld2", "51", "srt"], by="op")
        m.set_artifact("ld2_synced", root="audio", name="S01E20-LD2-synced.flac")
        m.set("audio.sound_tracks", {"choice": "all", "main": "digital", "extra": "analogue",
                                     "titles": {"ld": "LD digital stereo", "ld2": "LD analogue mono"}}, by="op")
    st = run(env, "m-ld2")["steps"]["mux"]
    assert st["status"] == "passed", st.get("issues")
    report = json.loads((prof.root("reports", EP) / "remux.json").read_text())
    assert [r["stream"] for r in report["identity"]][:3] == ["video", "LD audio", "second LD audio"]
    assert all(r["match"] for r in report["identity"])
    layout = ws.store.load().get("deliverable.audio_layout")
    assert [(t["role"], t["title"], t["default"]) for t in layout[:2]] == [("ld", "LD digital stereo", True),
                                                                          ("ld2", "LD analogue mono", False)]

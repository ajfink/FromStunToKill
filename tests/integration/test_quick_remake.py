"""A file made again for a few frame fixes is, bit for bit, the file a whole new run gives (ADR 0049): the real chain, real
FFmpeg, the real stages. Runs where VapourSynth is installed (GitHub's ``picture-chain`` job)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.media import remake
from fstk.tools.ffmpeg import FFmpeg
from fstk.tools.vapoursynth import VapourSynth
from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace
from tests.integration.test_real_picture_chain import READY, REQUIRED, _vspipe

pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
EP = EpisodeId.parse("DS9:S01E13")
W, H, FRAMES = 320, 240, 420


def _source(path) -> None:
    """A slow pan with grain, one hard cut, and streaks on single lines, some of them beside the frames that get fixed."""
    rng = np.random.default_rng(5)
    big = [cv2.GaussianBlur(np.random.default_rng(s).normal(0, 1, (H + 40, W + 700)).astype(np.float32), (0, 0), 6) for s in (1, 2)]
    out = []
    for n in range(FRAMES):
        b = big[n >= 300]
        y = 440 + 1500 * b[20:20 + H, n:n + W] / b.std() * .12 + rng.normal(0, 9, (H, W))
        if n % 11 == 5 or n in (99, 101, 149, 151, 191, 193):
            row, x = int(rng.integers(12, H - 12)), int(rng.integers(20, W - 80))
            y[row, x:x + 40] = 900
        y[:4], y[:, :6] = 64, 64
        c = [512 + 40 * cv2.resize(b[20:20 + H, n:n + W], (W // 2, H)) + rng.normal(0, 7, (H, W // 2)) for _ in (0, 1)]
        out.append(b"".join(np.clip(p, 64, 940).astype("<u2").tobytes() for p in (y, *c)))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv422p10le", "-s", f"{W}x{H}", "-r",
                    "24000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", str(path)], input=b"".join(out), check=True)


@pytest.fixture(scope="module")
def source(tmp_path_factory):
    path = tmp_path_factory.mktemp("chain") / "chain.mkv"
    _source(path)
    return path


class Episode:
    def __init__(self, root, source, encoder="ffv1", convert=False):
        self.prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(root / "d"),
                                       "media_root": str(root / "m"), "limits": {"min_free_gb": 0.001}})
        self.prof.output = {"video": {"encoder": encoder, "chroma": "422", "mode": "quality", "quality": 0 if encoder == "ffv1" else 20,
                                      "preset": "" if encoder == "ffv1" else "ultrafast",
                                      "tune": "" if encoder == "ffv1" else "grain", "extra": "", "bitrate_kbps": 6000}}
        script = self.prof.root("scripts", EP) / "ivtc-encode.vpy"
        script.parent.mkdir(parents=True)
        script.write_text(f"import vapoursynth as vs\ncore = vs.core\nout = core.bs.VideoSource({str(source)!r})\nout.set_output()\n")
        master = self.prof.root("prores", EP) / "m.mkv"
        master.parent.mkdir(parents=True)
        shutil.copy(source, master)
        m = Manifest.new(EP, title="t")
        for key, value in (("video.frames", FRAMES), ("video.duration_s", FRAMES * 1001 / 24000), ("audio.capture", "P2"),
                           ("mode.dvd_reference_available", False), ("mode.lossless_intermediate", True),
                           ("mode.convert_470m", convert), ("video.head_trim", 0), ("audio.pad_frames", 0)):
            m.set(key, value, by="op", note="test")
        m.set_artifact("encode_script", root="scripts", name=script.name)
        m.set_artifact("stack_master", root="prores", name=master.name)
        self.ws = EpisodeWorkspace(self.prof, EP)
        self.ws.store.create(m, by="t", reason="setup")
        self.vs, self.ff = VapourSynth(_vspipe(), shutil.which("ffmpeg")), FFmpeg("ffmpeg", "ffprobe")
        self.read = []
        real = self.vs.iter_planes

        def counted(script, first=None, last=None, **kw):
            for p in real(script, first, last, **kw):
                self.read.append(1)
                yield p

        self.vs.iter_planes = counted

    def make(self, job, fixes) -> dict:
        with self.ws.store.transaction(by="op", reason="fixes") as m:
            m.set("video.manual_fixes", fixes, by="op")
        self.read.clear()
        plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": job, "steps": [
            {"id": "f", "stage": "frame-fixes", "after": [], "params": {}},
            {"id": "q", "stage": "video-quality", "after": ["f"], "params": {}},
            {"id": "e", "stage": "encode-final", "after": ["q"], "params": {"planned_gib": 0.1, "estimate_basis": "test"}}]}
        steps = Engine(self.prof, plan, actor="op", tool_overrides={"vapoursynth": self.vs, "ffmpeg": self.ff}).run()["steps"]
        assert all(s["status"] == "passed" for s in steps.values()), {k: (s["status"], s.get("issues")) for k, s in steps.items()}
        return steps

    def path(self, key):
        a = self.ws.store.load().artifact(key)
        return self.prof.root(a["root"], EP) / a["name"]

    def pictures(self) -> list[str]:
        out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.path("padfixed_video")), "-map", "0:v:0", "-f", "framemd5", "-"],
                             capture_output=True, check=True, text=True).stdout
        return [line.split(",")[2].strip() + line.split(",")[-1] for line in out.splitlines() if not line.startswith("#")]

    def report(self) -> dict:
        doc = json.loads(self.path("quality_video_report").read_text())
        return {k: v for k, v in doc.items() if k not in ("created_utc", "lossless_intermediate", "made_again")}

    def encoded(self) -> dict:
        return json.loads((self.prof.root("reports", EP) / "encode-final.json").read_text())


def _fix(n, action="interpolate", **kw):
    return {"first": n, "last": n, "action": action, "note": "a visible defect here", **kw}


FIXES = [_fix(100), _fix(150, "ld-patch", rect=[40, 60, 80, 40], src=-1), _fix(192)]      # 192: a frame whose grain is sampled


def test_the_quick_way_gives_the_whole_ways_file(tmp_path, source):
    quick, whole = (Episode(tmp_path / x, source) for x in ("quick", "whole"))
    quick.make("first", [])
    kept = quick.path("lossless_intermediate")
    assert len(quick.read) >= FRAMES and quick.encoded()["spliced"] is None
    steps = quick.make("again", FIXES)
    assert "only 3 frame(s) had changed" in steps["q"]["result_note"] and len(quick.read) < 250
    e = quick.encoded()
    assert e["spliced"] and 3 <= len(e["spliced"]["frames"]) <= 40 and "copied from it" in steps["e"]["result_note"]
    assert quick.path("lossless_intermediate") == kept                       # no second copy of the whole picture
    whole.make("only", FIXES)
    assert whole.encoded()["spliced"] is None
    assert quick.pictures() == whole.pictures()
    assert quick.report() == whole.report()
    assert quick.path("quality_fixes").read_text() == whole.path("quality_fixes").read_text()
    assert quick.report()["dropouts"]["concealed"] > 0
    a, b = (x.ff._probe_json(["-show_streams", "-show_format", "-show_data_hash", "md5"], x.path("padfixed_video"), what="t")
            for x in (quick, whole))
    for d in (a, b):
        d["format"].pop("filename")
        d["format"].pop("tags"), d["streams"][0]["tags"].pop("ENCODER", None)
    assert a == b

    # one fix taken back and another added: the frames of both are made again, from the same whole scan
    second = [FIXES[0], _fix(250)]
    quick.make("third", second)
    assert quick.encoded()["spliced"] and len(quick.read) < 300
    whole2 = Episode(tmp_path / "whole2", source)
    whole2.make("only", second)
    assert quick.pictures() == whole2.pictures() and quick.report() == whole2.report()


def test_the_look_before_the_encode_with_the_real_picture(tmp_path, source):
    """ADR 0054, with the real tools: the run waits before the encode, shows the picture, makes the chosen frame again, shows
    that, and encodes what was approved."""
    from fstk.quality.look import ScriptFrames, grab
    from fstk.ui.services import Services
    from fstk.workflow.engine import Engine

    ep = Episode(tmp_path / "e", source)
    ep.prof.ui = {"carry_on": False}
    with ep.ws.store.transaction(by="op", reason="fixes") as m:
        m.set("video.manual_fixes", [FIXES[1]], by="op")
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "delivery-x", "steps": [
        {"id": "f", "stage": "frame-fixes", "after": [], "params": {}},
        {"id": "q", "stage": "video-quality", "after": ["f"], "params": {}},
        {"id": "e", "stage": "encode-final", "after": ["q"], "params": {"planned_gib": 0.1, "estimate_basis": "test"}}]}
    svc = Services(ep.prof)

    def go():
        return Engine(ep.prof, plan, actor="op", tool_overrides={"vapoursynth": ep.vs, "ffmpeg": ep.ff}).run()["steps"]

    def look():
        p = svc.frames_review(EP)
        ctx, script = svc.fix_context(EP, p), next(x for x in p.evidence if x.endswith(".vpy"))
        return p, ctx, grab(ScriptFrames(ep.vs), Path(script), 99, 3, 24000 / 1001)

    st = go()
    assert st["q"]["status"] == "awaiting-review" and st["e"]["status"] == "blocked"
    p, ctx, before = look()
    assert ctx["made"] == 1 and ctx["moments"][0]["frame"] == 150 and len(before) == 3
    # the frames that wait were made ready with the script, and they and any other are the very pictures of the whole script
    script = next(Path(x) for x in p.evidence if x.endswith(".vpy"))
    reader = svc.frame_reader(str(script), EP)
    text = script.read_text(encoding="utf-8")
    repaired = sorted({n for n, *_rest in eval(next(x for x in text.splitlines() if x.startswith("DROPOUT_FIXES = "))[16:])})
    assert reader._ready(script, 150) is not None and reader._ready(script, 148) is not None and reader._ready(script, 100) is None
    w, h, total = reader.size(script)
    assert total == int(ep.vs.info(script)["frames"])
    for n in (150, 100, repaired[0], repaired[-1]):
        whole = ep.vs.frames(script, n - 2, n + 2, width=w, height=h, pix_fmt="rgb24")
        assert np.array_equal(whole, np.stack(reader.frames(script, n - 2, 5))), n
    svc.change_frames(EP, p, fixes=[FIXES[1], FIXES[0]], scenes=None, kept=[FIXES[1]], actor="op")
    st = go()
    assert st["q"]["status"] == "awaiting-review" and "had changed" in st["q"]["result_note"]
    p, ctx, after = look()
    assert [mo["frame"] for mo in ctx["moments"] if mo.get("made")] == [100] and ctx["moments"][0]["captured"]
    change = [int(np.abs(a.astype(int) - b.astype(int)).mean() * 1000) for a, b in zip(before, after, strict=True)]
    assert 3 * max(change[0], change[2]) < change[1], change                  # the color cleanup looks at the frames around
    svc.approve_frames(EP, p, actor="op", note="good")
    st = go()
    assert all(s["status"] == "passed" for s in st.values()) and svc.pending_reviews(EP) == []


def test_with_the_color_conversion_too(tmp_path, source):
    """The owner's episodes are converted to BT.709 as they are encoded (ADR 0026). FFmpeg's ``colorspace`` dithers on several
    threads and gives slightly other last bits each time (up to 2 of 1,023 between two runs over one file), so two whole
    encodes are not equal either: the frames that did not change must be the first file's, the rest within that."""
    quick, whole = (Episode(tmp_path / x, source, convert=True) for x in ("quick", "whole"))
    quick.make("first", [])
    first = quick.pictures()
    quick.make("again", FIXES[:2])
    whole.make("only", FIXES[:2])
    assert quick.encoded()["spliced"] and quick.encoded()["convert_470m"] and whole.encoded()["spliced"] is None
    assert quick.encoded()["fidelity"]["issues"] == []
    changed = [n for n, (a, b) in enumerate(zip(first, quick.pictures(), strict=True)) if a != b]
    assert changed and set(changed) <= set(quick.encoded()["spliced"]["frames"])

    def raw(ep):
        return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(ep.path("padfixed_video")), "-map", "0:v:0", "-f",
                                             "rawvideo", "-"], capture_output=True, check=True).stdout, "<u2").astype(np.int32)

    assert np.abs(raw(quick) - raw(whole)).max() <= 4


def test_anything_unexpected_does_the_whole_episode(tmp_path, source):
    ep = Episode(tmp_path / "e", source)
    ep.make("first", [])
    kept = ep.prof.root("work", EP) / "video-quality-kept" / "scan.json"
    doc = json.loads(kept.read_text())
    ep.path("lossless_intermediate").touch()                                  # not the file the scan wrote, for all we know
    ep.make("again", FIXES[:1])
    assert len(ep.read) >= FRAMES and ep.encoded()["spliced"] is None
    assert json.loads(kept.read_text())["more"] != doc["more"]
    ep.path("padfixed_video").touch()                                         # the encode is not the recorded one
    ep.make("third", FIXES[1:2])
    assert len(ep.read) < 250 and ep.encoded()["spliced"] is None


def test_an_encoder_that_predicts_frames_is_never_spliced(tmp_path, source):
    ep = Episode(tmp_path / "e", source, encoder="x264-10")
    ep.make("first", [])
    steps = ep.make("again", FIXES[:1])
    assert "had changed" in steps["q"]["result_note"] and ep.encoded()["spliced"] is None


def test_the_changed_frames_are_told_from_the_scripts():
    src = remake.patched_source("/a.mkv", "/p1.mkv", [100, 7], "x")
    assert remake.patch_file(src) == "/p1.mkv" and "PATCH_FRAMES = [7, 100]" in src
    plain = "# fstk-lossless-of-chain-sha256: y\nimport vapoursynth as vs\ncore = vs.core\nout = core.bs.VideoSource('/a.mkv')\n"
    src = src.replace("out.set_output()\n", "")
    tail = "DROPOUT_FIXES = {}\n_clean = core.mv.Degrain2(out)\nout.set_output()\n"
    a, b = plain + tail.format([(50, 1, 0, 0, 2, 2, 8, 4)]), src + tail.format([(8, -1, 0, 0, 2, 2, 8, 4)])
    assert remake.changed_frames(a, b, 1000) == [*range(5, 11), *range(48, 53), *range(98, 103)]
    assert remake.changed_frames(a, a, 1000) == []
    assert remake.changed_frames(a, b.replace("Degrain2(out)", "Degrain2(out, 5)"), 1000) is None
    assert remake.changed_frames(a, b.replace("/a.mkv", "/other.mkv"), 1000) is None
    assert remake.changed_frames("out.set_output()", a, 1000) is None

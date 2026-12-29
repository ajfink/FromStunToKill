"""A video-shot scene chosen in the final review is redrawn at even moments, and nothing else changes (ADR 0050): the real
chain, RIFE, the real stages. Runs where VapourSynth is installed (GitHub's ``picture-chain`` job)."""
from __future__ import annotations

import json
import subprocess

import cv2
import numpy as np
import pytest

from fstk.media import scenes
from fstk.media.cadence_map import ivtc_vpy_script
from tests.integration.test_quick_remake import EP, Episode, H, W
from tests.integration.test_real_picture_chain import READY, REQUIRED

pytestmark = [pytest.mark.media,
              pytest.mark.skipif(not READY and not REQUIRED, reason="needs VapourSynth, its plugins and FFmpeg")]
MASTER, SCENE = 530, scenes.Scene(200, 244)          # 200 frames of film, 45 of video, film again
SPEED = 6.0                                          # pixels a frame, in the video scene
BIG = [cv2.GaussianBlur(np.random.default_rng(s).normal(0, 1, (H + 40, W + 1200)).astype(np.float32), (0, 0), 5) for s in range(3)]


def _picture(kind: int, x: float) -> np.ndarray:
    b = BIG[kind] / BIG[kind].std()
    m = np.float32([[1, 0, -x], [0, 1, -20]])
    y = 440 + 170 * cv2.warpAffine(b, m, (W, H), flags=cv2.INTER_CUBIC)
    y[:4], y[:, :6] = 64, 64
    return y


def _write(path, pictures) -> None:
    data = b"".join(b"".join(np.clip(p, 64, 940).astype("<u2").tobytes()
                             for p in (y, np.full((H, W // 2), 540.), np.full((H, W // 2), 490.))) for y in pictures)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv422p10le", "-s", f"{W}x{H}", "-r",
                    "30000/1001", "-i", "-", "-c:v", "ffv1", "-level", "3", "-g", "1", str(path)], input=data, check=True)


def _film(n: int, kind: int) -> np.ndarray:
    """Master frame n of telecined film, bottom field first: pictures of 2 and 3 fields in turn."""
    out = np.zeros((H, W))
    for k in (0, 1):                                 # field 2n+k; the bottom field (odd lines) comes first
        cycle, part = divmod(2 * n + k, 5)
        out[1 - k::2] = _picture(kind, 2.0 * (2 * cycle + (part >= 2)) % 700)[1 - k::2]
    return out


@pytest.fixture(scope="module")
def master(tmp_path_factory):
    path = tmp_path_factory.mktemp("scene") / "m.mkv"
    _write(path, (_picture(1, SPEED * (n - SCENE.first)) if SCENE.first <= n <= SCENE.last else _film(n, 0 if n < SCENE.first else 2)
                  for n in range(MASTER)))
    return path


@pytest.fixture
def episode(tmp_path, master):
    return _episode(tmp_path / "e", master)


def _episode(root, master):
    ep = Episode(root, master)
    script = ep.path("encode_script")
    script.write_text(ivtc_vpy_script(str(ep.path("stack_master")), 0, 2, 2, [], "none", field_order="bff"), encoding="utf-8")
    frames = int(ep.vs.info(script)["frames"])
    with ep.ws.store.transaction(by="t", reason="setup") as m:
        for key, value in (("video.frames", frames), ("video.duration_s", frames * 1001 / 24000), ("video.head_trim", 2),
                           ("video.field_order", "bff")):
            m.set(key, value, by="t")
    ep.frames = frames
    return ep


def _choose(ep, *wanted) -> None:
    with ep.ws.store.transaction(by="op", reason="scenes") as m:
        m.set("video.scene_redraws", [s.as_dict() for s in wanted], by="op")


def _luma(ep, script=None) -> list[np.ndarray]:
    if script is not None:
        return [p.y.copy() for p in ep.vs.iter_planes(script)]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(ep.path("padfixed_video")), "-map", "0:v:0", "-pix_fmt", "yuv422p10le",
                          "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    return list(np.frombuffer(raw, "<u2").reshape(ep.frames, -1)[:, :W * H].reshape(ep.frames, H, W) / 4)


def test_a_chosen_scene_moves_evenly_and_nothing_else_changes(episode, tmp_path, master):
    ep = episode
    first = ep.make("first", [])
    assert "scene" not in first["f"]["result_note"]
    before = _luma(ep)
    _choose(ep, SCENE)
    steps = ep.make("again", [])
    after = _luma(ep)
    order = scenes.slots(SCENE, 2, ep.frames)
    a, b = order[0][0], order[-1][0]
    changed = [n for n in range(ep.frames) if not np.array_equal(before[n], after[n])]
    assert changed and a <= changed[0] and changed[-1] <= b
    assert ep.encoded()["spliced"] and "drawn by RIFE 4.25" in steps["f"]["result_note"], steps["f"]["result_note"]
    inner = (slice(24, H - 24), slice(40, W - 40))

    def error(pictures):
        """How far each picture is from the one of its moment (8-bit codes)."""
        return [float(np.abs(pictures[n][inner] - _picture(1, SPEED * (i + share - SCENE.first))[inner] / 4).mean())
                for n, i, share in order]

    # the finishing (crop, measured levels) comes after this script; its pictures are the master's own
    old, new = error(_luma(ep, ep.path("encode_script"))), error(_luma(ep, ep.path("manualfix_script")))
    real = [k for k, o in enumerate(order) if not o[2]]
    drawn = [k for k, o in enumerate(order) if o[2]]
    assert max(new[k] for k in real) < 1.0                      # every fourth picture is the captured one
    assert max(new[k] for k in drawn) < 2.5 and np.mean([old[k] for k in drawn]) > 2 * np.mean([new[k] for k in drawn])
    rep = json.loads((ep.path("manualfix_report")).read_text())["scenes"]
    assert rep[0]["status"] == "redrawn" and rep[0]["real"] == len(real) and rep[0]["drawn"] == len(drawn)

    # the quick way gave what a whole run gives, with a frame fix inside the scene as well
    fix = [{"first": a + 9, "last": a + 9, "action": "ld-patch", "rect": [60, 60, 80, 40], "src": -1, "note": "a visible defect"}]
    ep.make("third", fix)
    assert ep.encoded()["spliced"]
    whole = _episode(tmp_path / "whole", master)
    _choose(whole, SCENE)
    whole.make("only", fix)
    assert whole.encoded()["spliced"] is None
    assert ep.pictures() == whole.pictures() and ep.report() == whole.report()

    # and taking the choice back gives the first file again
    _choose(ep)
    ep.make("fourth", [])
    assert all(np.array_equal(x, y) for x, y in zip(before, _luma(ep), strict=True))


def test_a_60_field_scene_is_drawn_from_its_fields(tmp_path):
    fields = scenes.Scene(100, 139, scenes.I60)

    def frame(n):
        out = np.zeros((H, W))
        for k in (0, 1):
            t = 2 * n + k
            out[1 - k::2] = (_picture(1, 2.0 * t) if fields.first <= n <= fields.last else _picture(0, 0))[1 - k::2]
        return out

    path = tmp_path / "m.mkv"
    _write(path, (frame(n) for n in range(260)))
    ep = _episode(tmp_path / "e", path)
    _choose(ep, fields)
    ep.make("first", [])
    got, inner = _luma(ep, ep.path("manualfix_script")), (slice(24, H - 24), slice(40, W - 40))
    order = scenes.slots(fields, 2, ep.frames)
    assert {o[2] for o in order} == {0, .5}
    off = [float(np.abs(got[n][inner] - _picture(1, 2.0 * (i + share))[inner] / 4).mean()) for n, i, share in order]
    assert max(off) < 3.0, off


def test_without_rife_the_scene_stays_and_it_is_said(episode, monkeypatch):
    from fstk.media import rife

    monkeypatch.setattr(rife, "problem", lambda: "no ncnn")
    _choose(episode, SCENE)
    steps = episode.make("first", [])
    rep = json.loads((episode.path("manualfix_report")).read_text())["scenes"]
    assert rep[0]["status"] == "left as it is" and "no ncnn" in rep[0]["why"]
    assert "stays as it is" in steps["f"]["result_note"]


def test_the_preview_draws_what_the_finished_file_then_uses(tmp_path, master, monkeypatch):
    from fstk.media import hybrid, rife
    from fstk.workflow.engine import PLAN_SCHEMA, Engine

    ep = _episode(tmp_path / "e", master)
    probe, reports = ep.prof.root("probe", EP), ep.prof.root("reports", EP)
    for d in (probe, reports):
        d.mkdir(parents=True, exist_ok=True)
    (probe / "plan.json").write_text(json.dumps({"segments": [hybrid.Segment(hybrid.FILM, 0, 106).as_dict()]}))
    (probe / "ranges.txt").write_text("# nothing to repair\n")
    (reports / "film-video.json").write_text(json.dumps({"video": [SCENE.as_dict()]}))
    with ep.ws.store.transaction(by="t", reason="setup") as m:
        m.set_artifact("hybrid_plan", root="probe", name="plan.json")
        m.set_artifact("di_map", root="probe", name="ranges.txt")
    plan = {"schema": PLAN_SCHEMA, "episode": str(EP), "job": "p", "steps": [
        {"id": "p", "stage": "stretch-preview", "after": [], "params": {}}]}
    steps = Engine(ep.prof, plan, actor="op", tool_overrides={"vapoursynth": ep.vs, "ffmpeg": ep.ff}).run()["steps"]
    assert steps["p"]["status"] == "passed", steps["p"]
    row = json.loads(ep.path("stretch_previews").read_text())["previews"][0]
    a, b = scenes.output_range(SCENE, 2, ep.frames)
    assert (row["first"], row["last"], row["whole"]) == (SCENE.first, SCENE.last, True)
    assert ep.ff.count_packets(row["clip"]) == b - a + 1 + 48
    # a choice made for an earlier master, whose scenes lay elsewhere, is not applied blindly
    _choose(ep, scenes.Scene(SCENE.first + 40, SCENE.last + 40))
    assert "choose it again" in ep.make("old", [])["f"]["result_note"]
    # chosen now, nothing is drawn again
    monkeypatch.setattr(rife, "series", None)
    _choose(ep, SCENE)
    ep.make("first", [])
    assert json.loads(ep.path("manualfix_report").read_text())["scenes"][0]["status"] == "redrawn"

"""tools/chroma_test (outside the app): the no-DVD mode (CP219) and the summary."""
from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "chroma_test"


def _load(name):
    spec = importlib.util.spec_from_file_location(f"chroma_test_{name}", TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def _master(path: Path, seconds: int) -> None:
    """A small FFV1 master: a moving pattern, a hard cut at 10 s to colour bars, black from 20 to 24 s, then the
    moving pattern again to the end."""
    rate = "rate=30000/1001"
    subprocess.run(["ffmpeg", "-v", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=size=320x240:{rate}:duration=10",
                    "-f", "lavfi", "-i", f"smptebars=size=320x240:{rate}:duration=10",
                    "-f", "lavfi", "-i", f"color=c=black:size=320x240:{rate}:duration=4",
                    "-f", "lavfi", "-i", f"testsrc2=size=320x240:{rate}:duration={seconds - 24}",
                    "-filter_complex", "[0:v][1:v][2:v][3:v]concat=n=4:v=1[v]", "-map", "[v]",
                    "-c:v", "ffv1", "-g", "1", str(path)], check=True)


@needs_ffmpeg
def test_stretches_without_a_dvd_avoid_scene_cuts_and_black(tmp_path):
    cut = _load("cut_clips")
    master = tmp_path / "master.mkv"
    _master(master, 60)
    assert cut.stretch_problem(master, int(9.5 * cut.FPS), 30).startswith("scene cut")
    assert cut.stretch_problem(master, int(21 * cut.FPS), 30) == "mostly black"
    assert cut.stretch_problem(master, int(3 * cut.FPS), 30) == ""


@needs_ffmpeg
def test_the_cutter_runs_without_a_dvd_and_resumes(tmp_path, monkeypatch):
    cut = _load("cut_clips")
    master = tmp_path / "master.mkv"
    _master(master, 60)
    monkeypatch.setattr(cut, "EDGE", 30)                    # a 60 s test master instead of a 45 min episode
    out = tmp_path / "clips"
    monkeypatch.setattr(sys, "argv", ["cut_clips.py", str(master), str(out), "--count", "4", "--frames", "24"])
    cut.main()
    meta = json.loads((out / "clips.json").read_text())
    clips = {k: v for k, v in meta.items() if not v.get("skipped")}
    assert clips and all(v["dvd_first"] is None and (out / f"{k}.mkv").is_file() for k, v in clips.items())
    for v in clips.values():                                 # never across a cut or in the black
        assert cut.stretch_problem(master, v["master_frame"], 24) == ""
    before = (out / "clips.json").read_text()
    cut.main()                                               # resumable: nothing is cut twice
    assert (out / "clips.json").read_text() == before
    monkeypatch.setattr(sys, "argv", ["cut_clips.py", str(master), "dvd.mkv", "al.tsv", str(out)])
    with pytest.raises(SystemExit):                          # one folder is either with a DVD or without
        cut.main()


def test_the_summary_compares_each_candidate_with_the_master_with_or_without_a_dvd(tmp_path):
    measure = _load("measure")
    row = {"hf_detail": 1.5, "hf_flat": 1.0, "flicker": 1.2, "edge_moving": 0.3, "xc": 1.2, "xc_excess": 0.5}
    (tmp_path / "results.json").write_text(json.dumps({
        "m01500": {"base": row, "mvdeg": {**row, "hf_flat": 0.6, "flicker": 0.5, "edge_moving": 0.36}},
        "m02000": {"base": row, "mvdeg": {**row, "hf_flat": 0.8, "flicker": 0.7, "edge_moving": 0.36}}}))
    s = measure.summarize([tmp_path])[tmp_path.name]
    assert s["with_dvd"] is False and s["detail_over_flat"] == 1.5 and s["dvd_detail_over_flat"] is None
    ch = s["candidates"]["mvdeg"]["change_vs_base_pct"]
    assert ch["hf_flat"] == -30.0 and ch["flicker"] == -50.0 and ch["edge_moving"] == 20.0
    text = measure.summary_markdown({tmp_path.name: s})
    assert "without a DVD" in text and "dvd_err" not in text and "0.7 (-30%)" in text


def test_the_summary_leaves_out_a_stretch_whose_dvd_moment_could_not_be_measured(tmp_path):
    """S01E03's results (2026-12-12) have a stretch with no DVD frames measured ({"hf_detail": null, ...})."""
    measure = _load("measure")
    row = {"hf_detail": 1.5, "hf_flat": 1.0}
    (tmp_path / "results.json").write_text(json.dumps({
        "a": {"dvd": {"hf_detail": 0.4, "hf_flat": 0.4}, "base": row},
        "b": {"dvd": {"hf_detail": None, "hf_flat": None}, "base": row}}))
    s = measure.summarize([tmp_path])[tmp_path.name]
    assert s["with_dvd"] is True and s["dvd_detail_over_flat"] == 1.0


@needs_ffmpeg
def test_an_alignment_with_windows_line_endings_is_read(tmp_path, monkeypatch):
    """S01E01's probe wrote its DVD alignment with CRLF endings: "matched\\r" never matched, so nothing was cut."""
    cut = _load("cut_clips")
    master, dvd = tmp_path / "master.mkv", tmp_path / "dvd.mkv"
    _master(master, 60)
    _master(dvd, 70)
    rows = ["master_frame\tmaster_time_s\tdvd_minus_master_frames\tsubframe_offset\tmodel_offset\tncc\tlocal_margin"
            "\tflat\tstate"]
    rows += [f"{k}\t{k / cut.FPS:.6f}\t300\t300.000\t300.0\t0.97\t0.1\t0\tmatched" for k in range(0, 1800, 15)]
    al = tmp_path / "al.tsv"
    al.write_bytes(("\r\n".join(rows) + "\r\n").encode())
    out = tmp_path / "clips"
    monkeypatch.setattr(sys, "argv", ["cut_clips.py", str(master), str(dvd), str(al), str(out), "--count", "2",
                                      "--frames", "12"])
    monkeypatch.setattr(cut, "EDGE", 30)
    cut.main()
    meta = json.loads((out / "clips.json").read_text())
    assert len(meta) == 2 and all(v["dvd_first"] == v["master_frame"] + 300 - 12 for v in meta.values())
    assert all((out / f"{k}-dvd.mkv").is_file() for k in meta)

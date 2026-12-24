"""A finished episode's working files go, its finished file stays (owner, 2026-12-23)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.ui.services import Services
from fstk.workflow.engine import EpisodeWorkspace
from fstk.workspace.clear import clear_working_files, plan_clear

EP = EpisodeId.parse("DS9:S01E20")
FINAL = "Star Trek Deep Space Nine - S01E20 - Title - LD.mkv"


def make(tmp_path, **roots):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "roots": {k: str(v) for k, v in roots.items()},
                              "sources": {"downloads_root": str(tmp_path / "dl")}, "limits": {"min_free_gb": 0.001}})
    r = {n: prof.root(n, EP) for n in ("out", "work", "audio", "prores", "probe")}
    files = {"final": r["out"] / FINAL, "report": r["out"] / FINAL.replace(".mkv", ".quality.md"),
             "joined": r["out"] / "Two parts joined.mkv", "old_encode": r["out"] / "S01E20-23.976-padfixed-video.mkv",
             "encode": r["work"] / "S01E20-23.976-padfixed-video-r2.mkv", "wav": r["audio"] / "efm" / "x" / "P6-efm.wav",
             "master": r["prores"] / "S01E20-stack-master.mkv", "probe": r["probe"] / "a.npy",
             "capture": tmp_path / "dl" / "c.tbc", "dvd": tmp_path / "dvd.mkv"}
    for p in files.values():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"x" * 10)
    m = Manifest.new(EP, title="Title")
    m.set("deliverable.key", "final", by="t")
    m.set_artifact("final", root="out", name=files["final"].name)
    m.set_artifact("padfixed_video", root="work", name=files["encode"].name)
    m.set_artifact("stack_master", root="prores", name=files["master"].name)
    m.set_artifact("dvd", path=str(files["dvd"]))
    ws = EpisodeWorkspace(prof, EP)
    ws.store.create(m, by="t", reason="setup")
    return prof, ws, files


KEPT = {"final", "report", "joined", "capture", "dvd"}


def left(files):
    return {k for k, p in files.items() if p.exists()}


def test_only_the_working_files_go(tmp_path):
    prof, ws, files = make(tmp_path)
    plan = plan_clear(prof, EP, ws.store.load())
    assert set(plan.files) == {p for k, p in files.items() if k not in KEPT} and plan.bytes == 50
    clear_working_files(prof, EP, ws.store.load())
    assert left(files) == KEPT and ws.store.exists()
    assert not files["wav"].parent.parent.exists() and plan_clear(prof, EP, ws.store.load()).files == []


def test_one_folder_for_finished_and_working_files_keeps_the_finished_ones(tmp_path):
    one = tmp_path / "all"
    prof, ws, files = make(tmp_path, out=one, work=one, audio=one)
    assert files["final"].parent == files["encode"].parent
    clear_working_files(prof, EP, ws.store.load())
    assert files["final"].exists() and files["report"].exists() and not files["encode"].exists()


def test_a_dvd_or_captures_kept_in_the_working_folder_stay(tmp_path):
    prof, ws, files = make(tmp_path)
    inside = prof.root("work", EP) / "dvd.mkv"
    inside.write_bytes(b"d")
    captures = prof.root("work", EP) / "captures"
    captures.mkdir()
    (captures / "a.tbc").write_bytes(b"t")
    with ws.store.transaction(by="t", reason="t") as m:
        m.set_artifact("dvd", path=str(inside))
        m.set_sources({**m.doc["sources"], "downloads_override": str(captures)})
    clear_working_files(prof, EP, ws.store.load())
    assert inside.exists() and (captures / "a.tbc").exists() and not files["encode"].exists()


def test_nothing_goes_without_the_finished_file_or_while_a_job_runs(tmp_path, monkeypatch):
    prof, ws, files = make(tmp_path)
    monkeypatch.setattr("fstk.workspace.clear.running_jobs", lambda p, e: ["delivery (pid 1)"])
    with pytest.raises(FstkError, match="being worked on"):
        clear_working_files(prof, EP, ws.store.load())
    monkeypatch.setattr("fstk.workspace.clear.running_jobs", lambda p, e: [])
    files["final"].unlink()
    with pytest.raises(FstkError, match="finished file was not found"):
        clear_working_files(prof, EP, ws.store.load())
    assert left(files) == set(files) - {"final"}


def test_another_episode_using_a_file_here_stops_it(tmp_path):
    prof, ws, files = make(tmp_path)
    other = EpisodeId.parse("DS9:S01E19")
    m = Manifest.new(other, title="o")
    m.set_artifact("stack_master", path=str(files["master"]))
    EpisodeWorkspace(prof, other).store.create(m, by="t", reason="setup")
    with pytest.raises(FstkError, match="DS9 S01E19 uses files"):
        clear_working_files(prof, EP, ws.store.load())
    assert left(files) == set(files)


def test_the_app_offers_it_only_for_an_approved_episode_and_keeps_a_list(tmp_path, monkeypatch):
    prof, ws, files = make(tmp_path)
    svc = Services(prof)
    monkeypatch.setattr(Services, "episode_status", lambda self, e: ("3 of 9 steps", "quiet"))
    assert "approved" in svc.working_files(EP).why_not
    with pytest.raises(FstkError, match="approved"):
        svc.clear_working_files(EP, actor="op")
    assert left(files) == set(files)
    monkeypatch.setattr(Services, "episode_status", lambda self, e: ("delivered", "good"))
    assert len(svc.working_files(EP).files) == 5
    doc = svc.clear_working_files(EP, actor="op")
    rep = json.loads(Path(doc["report"]).read_text(encoding="utf-8"))
    assert left(files) == KEPT and len(rep["removed"]) == 5 and rep["kept"].endswith(FINAL)

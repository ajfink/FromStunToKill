from __future__ import annotations

from collections import namedtuple
from pathlib import Path

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.ui.services import Services
from fstk.workflow.engine import EpisodeWorkspace
from fstk.workspace.forecast import Need, download_need, forecast
from fstk.workspace.space import GIB, volume_key

Usage = namedtuple("Usage", "total used free")
EP = EpisodeId.parse("DS9:S02E04")


def test_the_first_item_that_does_not_fit_is_named(tmp_path):
    usage = lambda p: Usage(0, 0, 1000 * GIB)          # noqa: E731
    needs = [Need("S02E11 intake", tmp_path, 400), Need("S02E12 intake", tmp_path, 400),
             Need("S02E13 intake", tmp_path, 400)]
    fc = forecast(needs, ["S02E14 delivery"], reserve_gib=80, disk_usage=usage)
    [d] = fc.drives
    assert d.first_short == "S02E13 intake" and d.need_gib == 1200
    assert "runs out at S02E13 intake" in fc.line() and "S02E14 delivery" in fc.line()


def test_running_work_reservations_count(tmp_path):
    usage = lambda p: Usage(0, 0, 500 * GIB)          # noqa: E731
    rows = [{"volume": volume_key(tmp_path), "bytes": 300 * GIB}]
    fc = forecast([Need("S01E01 intake", tmp_path, 150)], [], reserve_gib=80, reservations=rows, disk_usage=usage)
    assert fc.drives[0].first_short == "S01E01 intake"
    fc = forecast([Need("S01E01 intake", tmp_path, 100)], [], reserve_gib=80, reservations=rows, disk_usage=usage)
    assert not fc.short and "fits" in fc.line()


def test_download_need_counts_bytes_already_on_disk(tmp_path):
    (tmp_path / "a-L1.tbc").write_bytes(b"x" * 1024)
    (tmp_path / "download-status.json").write_bytes(b"y" * 4096)       # not a capture: not counted
    assert abs(download_need(GIB, tmp_path) - (GIB - 1024) / GIB) < 1e-9
    assert download_need(GIB, Path(tmp_path / "missing")) == 1.0



# ---- what a finished-file run writes (S02E04, 2026-12-30: sent as 51 GiB to a drive that had to hold 120) ----------
FRAMES = 65_000


@pytest.fixture
def svc(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}}, path=tmp_path / "machine.json")
    m = Manifest.new(EP, title="t")
    m.set("stack.frames", 81_250, by="t")
    m.set("video.frames", FRAMES, by="t")
    m.set("mode.lossless_intermediate", True, by="t")
    m.set("mode.dvd_reference_available", False, by="t")
    m.set("mode.no_dvd_proceed_approved", True, by="t")
    m.set_artifact("stack_master", root="prores", name="S02E04-stack-master.mkv")
    EpisodeWorkspace(prof, EP).store.create(m, by="t", reason="setup")
    return Services(prof)


def _format(svc, encoder):
    with svc.workspace(EP).store.transaction(by="t", reason="format") as m:
        m.set("settings.output", {"video": {"encoder": encoder, "preset": "", "tune": "", "chroma": "422"}}, by="t")
    return svc.workspace(EP).store.load()


def test_a_lossless_file_is_counted_as_large_as_it_is(svc):
    m = _format(svc, "ffv1")
    got = {step: gib for step, _root, gib in svc._delivery_writes(m)}
    assert got == {"video-quality": pytest.approx(FRAMES * 500_000 / GIB, abs=0.02),
                   "encode": pytest.approx(FRAMES * 520_000 / GIB, rel=0.01),
                   "remux": pytest.approx(FRAMES * 520_000 * 1.05 / GIB, rel=0.01)}
    assert 90 < sum(got.values()) < 100                                      # and the 37 GiB that were copied
    assert set(dict((s, g) for s, _r, g in svc._delivery_writes(m, left={"encode-final", "remux"}))) == {"encode", "remux"}
    assert [r for _s, r, _g in svc._delivery_writes(m)] == ["work", "work", "out"]


def test_a_smaller_format_is_counted_as_before(svc):
    with svc.workspace(EP).store.transaction(by="t", reason="off") as m:
        m.set("mode.lossless_intermediate", False, by="t")
    got = {step: gib for step, _root, gib in svc._delivery_writes(svc.workspace(EP).store.load())}
    assert set(got) == {"encode", "remux"} and got["encode"] < 10


def test_what_a_running_episode_will_still_write_counts_too(svc, monkeypatch):
    """Only the step at work has its room reserved; the drive looked emptier than it would be."""
    _format(svc, "ffv1")
    it = svc.queue_store().add(str(EP), "delivery")
    whole = svc.space_forecast().drives[0].need_gib
    it.status, it.job = "running", "delivery-1"
    steps = {"cadence": "passed", "video-quality": "running", "encode": "pending", "remux": "pending"}
    monkeypatch.setattr(svc, "job_state", lambda ep, job: {"steps": {k: {"status": v} for k, v in steps.items()}})
    later = svc.space_forecast().drives[0].need_gib
    assert 60 < later < whole and [n for n, _g in svc.space_forecast().drives[0].items] == ["S02E04 delivery (encode)",
                                                                                         "S02E04 delivery (remux)"]
    it.kind, steps["video-quality"] = "run", "pending"                       # a remake: its working copy is there already
    assert svc.space_forecast().drives[0].need_gib == later
    steps.update({"encode": "passed", "remux": "running", "video-quality": "passed"})
    assert svc.space_forecast().drives == []

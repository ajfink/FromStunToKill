"""The DVD copied into the working folder when it is chosen (owner, 2026-12-23; Settings › Folders)."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.ui.services import Services
from fstk.workflow.engine import EpisodeWorkspace
from fstk.workspace import dvdcopy
from fstk.workspace.clear import plan_clear

EP = EpisodeId.parse("DS9:S01E20")
SIZE = dvdcopy.CHUNK + 1000


@pytest.fixture
def env(tmp_path):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}},
                             path=tmp_path / "machine.json")
    ws = EpisodeWorkspace(prof, EP)
    ws.store.create(Manifest.new(EP, title="T"), by="t", reason="setup")
    dvd = tmp_path / "share" / "DS9 S01E20.mkv"
    dvd.parent.mkdir()
    dvd.write_bytes(b"\x07" * SIZE)
    svc = Services(prof)
    svc.save_app_prefs({"dvd_copy": True})
    return SimpleNamespace(prof=prof, ws=ws, svc=svc, dvd=dvd, here=prof.root("work", EP) / "dvd" / dvd.name)


def settle(svc, ep=EP):
    job = svc.dvd_copies[str(ep)]
    end = time.monotonic() + 10
    while job.active and time.monotonic() < end:
        time.sleep(0.01)
    assert not job.active
    return job


def test_off_by_default_the_dvd_is_read_where_it_is(env):
    env.svc.save_app_prefs({"dvd_copy": False})
    assert Services.APP_PREFS["dvd_copy"] is False and Services.APP_PREFS["delete_captures"] is False
    env.svc.set_dvd(EP, env.dvd, "op")
    assert env.svc.dvd_copies == {} and env.svc.dvd_status(EP)["path"] == str(env.dvd)
    assert env.svc.dvd_wait(EP) == ""


def test_choosing_a_dvd_copies_it_at_once_and_the_episode_reads_the_copy(env):
    env.svc.set_dvd(EP, env.dvd, "op")
    job = settle(env.svc)
    assert job.state == "done", job.error
    m = env.ws.store.load()
    assert env.svc.dvd_status(EP) == {"state": "set", "path": str(env.here)}
    assert env.here.read_bytes() == env.dvd.read_bytes() and dvdcopy.original_of(m) == str(env.dvd)
    assert env.svc.dvd_original(EP) == str(env.dvd) and env.svc.dvd_wait(EP) == ""
    assert [p.name for p in env.here.parent.iterdir()] == [env.dvd.name]
    n = len(env.ws.store.journal())
    env.svc.set_dvd(EP, env.dvd, "op")                       # the same DVD again: nothing is copied twice
    assert len(env.ws.store.journal()) == n and env.svc.dvd_status(EP)["path"] == str(env.here)


def test_another_dvd_or_none_replaces_the_copy_never_the_original(env):
    env.svc.set_dvd(EP, env.dvd, "op")
    settle(env.svc)
    other = env.dvd.with_name("other.mkv")
    other.write_bytes(b"\x08" * 500)
    env.svc.set_dvd(EP, other, "op")
    settle(env.svc)
    assert env.svc.dvd_status(EP)["path"] == str(env.here.with_name("other.mkv")) and not env.here.exists()
    env.svc.set_dvd(EP, None, "op")
    assert env.svc.dvd_status(EP)["state"] == "none" and not env.here.parent.exists()
    assert env.dvd.is_file() and other.is_file() and not dvdcopy.record_of(env.ws.store.load())


def test_a_run_waits_for_the_copy_and_one_cut_off_starts_again(env, monkeypatch):
    dvdcopy_start = env.svc._copy_dvd
    monkeypatch.setattr(env.svc, "_copy_dvd", lambda job, actor: None)               # the app closed meanwhile
    env.svc.set_dvd(EP, env.dvd, "op")
    assert "copied into the working folder" in env.svc.dvd_wait(EP)
    again = Services(env.prof)                                                       # opened again
    assert again.dvd_copy_due(EP) and "copied" in again.dvd_wait(EP)
    assert settle(again).state == "done" and again.dvd_wait(EP) == ""
    assert again.dvd_status(EP)["path"] == str(env.here) and dvdcopy_start


def test_a_dvd_chosen_before_the_setting_is_copied_unless_its_run_has_begun(env, monkeypatch):
    env.svc.save_app_prefs({"dvd_copy": False})
    env.svc.set_dvd(EP, env.dvd, "op")
    env.svc.save_app_prefs({"dvd_copy": True})
    assert env.svc.dvd_copy_due(EP)
    monkeypatch.setattr(env.svc, "jobs", lambda ep: ["delivery-1"])
    monkeypatch.setattr(env.svc, "job_state", lambda ep, j: {"steps": {"dvd-probe": {"status": "passed"}}})
    assert not env.svc.dvd_copy_due(EP) and env.svc.dvd_wait(EP) == ""


def test_a_failed_copy_leaves_the_run_on_the_original(env, monkeypatch):
    env.svc.profile.limits.min_free_gb = 1e9                                          # no room
    env.svc.set_dvd(EP, env.dvd, "op")
    job = settle(env.svc)
    assert job.state == "failed" and job.error and env.svc.dvd_wait(EP) == ""
    assert env.svc.dvd_status(EP)["path"] == str(env.dvd) and not env.here.exists()


def test_a_copy_that_differs_is_refused(env, monkeypatch):
    env.svc.save_app_prefs({"dvd_copy": False})
    env.svc.set_dvd(EP, env.dvd, "op")
    monkeypatch.setattr(dvdcopy, "_sha256", lambda p, stopped: "0" * 64)
    with pytest.raises(FstkError, match="differs from the original"):
        dvdcopy.bring_here(env.prof, EP, env.ws.store, actor="t")
    assert list(env.here.parent.iterdir()) == [] and env.svc.dvd_status(EP)["path"] == str(env.dvd)


def test_choosing_another_dvd_while_copying_never_puts_the_old_one_back(env):
    env.svc.save_app_prefs({"dvd_copy": False})
    env.svc.set_dvd(EP, env.dvd, "op")
    other = env.dvd.with_name("other.mkv")
    other.write_bytes(b"\x08" * 500)
    with pytest.raises(dvdcopy.CopyStopped):
        dvdcopy.bring_here(env.prof, EP, env.ws.store, actor="t",
                           progress=lambda *_: env.svc.set_dvd(EP, other, "op"))
    assert env.svc.dvd_status(EP)["path"] == str(other) and not env.here.exists()


def test_clearing_working_files_takes_the_copy_only_while_the_original_is_there(env):
    env.svc.set_dvd(EP, env.dvd, "op")
    settle(env.svc)
    final = env.prof.root("out", EP) / "S01E20 - LD.mkv"
    final.parent.mkdir(parents=True)
    final.write_bytes(b"f")
    with env.ws.store.transaction(by="t", reason="t") as m:
        m.set("deliverable.key", "final", by="t")
        m.set_artifact("final", root="out", name=final.name)
    assert env.here in plan_clear(env.prof, EP, env.ws.store.load()).files
    moved = env.dvd.rename(env.dvd.with_name("moved.mkv"))
    assert env.here not in plan_clear(env.prof, EP, env.ws.store.load()).files
    moved.rename(env.dvd)
    env.svc.final_output_approved = lambda ep: True
    env.svc.clear_working_files(EP, actor="op")
    assert not env.here.exists() and env.svc.dvd_status(EP)["path"] == str(env.dvd) and final.is_file()


def test_the_queue_holds_only_the_finished_file_run():
    from fstk.workflow.queue import QueueRunner

    fake = SimpleNamespace(dvd_gate=lambda ep: "waiting for its DVD")
    assert QueueRunner._dvd_wait(fake, "x") == "waiting for its DVD"
    fake.dvd_gate = lambda ep: 1 / 0
    assert QueueRunner._dvd_wait(fake, "x") == ""                                    # unknown: not held back


@pytest.mark.gui
def test_both_settings_are_on_the_folders_page_and_the_window_says_how_the_copy_went(env, qtbot):
    from fstk.ui.app import MainWindow
    from fstk.ui.settings import SettingsDialog

    env.svc.save_app_prefs({"dvd_copy": False})
    dlg = SettingsDialog(env.svc)
    qtbot.addWidget(dlg)
    page = dlg.pages["Folders"]
    assert page.isAncestorOf(dlg.dvd_copy) and page.isAncestorOf(dlg.delete_captures)
    assert not dlg.dvd_copy.isChecked() and not dlg.delete_captures.isChecked()
    dlg.dvd_copy.setChecked(True)
    dlg.delete_captures.setChecked(True)
    dlg.save()
    prefs = Services(Profile.load(env.prof.path)).app_prefs()
    assert prefs["dvd_copy"] is True and prefs["delete_captures"] is True

    w = MainWindow(env.svc, actor="op")
    qtbot.addWidget(w)
    w.select_episode(str(EP))
    env.svc.set_dvd(EP, env.dvd, "op")
    settle(env.svc)
    w._follow_dvd_copies()
    assert "the DVD is in the working folder" in w.banner.text() and w.transfers_here() == []
    env.svc.dvd_copies[str(EP)].state = "copying"
    env.svc.dvd_copies[str(EP)].moved(2**30, 4 * 2**30)
    assert "copying the DVD of DS9:S01E20 into its working folder (25%, 1.0 of 4.0 GiB)" in w.transfers_here()[0]
    env.svc.dvd_copies.clear()


def test_the_window_says_where_the_local_copy_is(env, qtbot, monkeypatch):
    """Owner 2026-12-24: note the local copy, and its location, when the Choose DVD window is opened again."""
    from fstk.ui.dvd import DvdDialog

    def words():
        dlg = DvdDialog(env.svc, str(EP), "op")
        qtbot.addWidget(dlg)
        return dlg.facts.text()

    env.svc.save_app_prefs({"dvd_copy": False})
    env.svc.set_dvd(EP, env.dvd, "op")
    assert "Local copy" not in words()                                         # the setting is off
    env.svc.save_app_prefs({"dvd_copy": True})
    with monkeypatch.context() as mp:                                           # turned on later: it starts now
        mp.setattr(env.svc, "start_dvd_copy", lambda *a, **k: None)
        assert "not made yet" in words() and str(env.here) in words()
    text = words()
    assert "Local copy" in text and str(env.here) in text
    qtbot.waitUntil(lambda: str(EP) in env.svc.dvd_copies, timeout=5000)        # started in the background
    settle(env.svc)
    text = words()
    assert f"<b>Local copy:</b> {env.here}" in text and f"Copied from {env.dvd}" in text


def test_the_window_says_when_there_will_be_no_copy(env, monkeypatch):
    env.svc.save_app_prefs({"dvd_copy": False})
    env.svc.set_dvd(EP, env.dvd, "op")
    env.svc.save_app_prefs({"dvd_copy": True})
    monkeypatch.setattr(env.svc, "dvd_copy_due", lambda ep: False)              # a run has read the original
    assert env.svc.dvd_local_copy(EP)["state"] == "late"

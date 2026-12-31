"""Per-episode DVD choice: the shared workspace function, the Services wrappers and the GUI dialog."""
from __future__ import annotations

from pathlib import Path

import pytest

from fstk.core.errors import FstkError
from fstk.ui.tips import missing_tips
from fstk.workspace.dvd import dvd_status, find_dvd, record_dvd
from tests.unit.test_ui import EP, services  # noqa: F401  (fixture)


def _rips(tmp_path):
    root = tmp_path / "Video"
    (root / "D5").mkdir(parents=True)
    hit = root / "D5" / "DS9 S01E20 - In The Hands of the Prophets.mkv"
    other = root / "D5" / "DS9 S01E17 - The Forsaken.mkv"
    odd = root / "D5" / "Title 7.m2ts"
    for f in (hit, other, odd):
        f.write_bytes(b"x")
    (root / "D5" / "notes.txt").write_text("not video")
    return root, hit, other, odd


def test_find_dvd_by_code_and_by_any_video(tmp_path):
    root, hit, other, odd = _rips(tmp_path)
    assert find_dvd(root, "S01E20") == [hit]
    assert find_dvd(root, "s01 e20") == [hit]
    assert sorted(find_dvd(root, "S01E20", any_video=True)) == sorted([hit, other, odd])
    assert find_dvd(tmp_path / "missing", "S01E20") == []


def test_record_dvd_states(services, tmp_path):  # noqa: F811
    root, hit, *_ = _rips(tmp_path)
    store = services.workspace(EP).store
    assert dvd_status(store.load())["state"] == "unfiled"          # the v38 import says "available", names no file
    assert record_dvd(store, "op", hit) == str(hit)
    assert dvd_status(store.load()) == {"state": "set", "path": str(hit)}
    n = len(store.journal())
    assert record_dvd(store, "op", hit) == str(hit)                 # same choice again: nothing new is written
    assert len(store.journal()) == n
    assert record_dvd(store, "op", None) is None
    n = len(store.journal())
    assert record_dvd(store, "op", None) is None and len(store.journal()) == n
    assert dvd_status(store.load())["state"] == "none"
    with pytest.raises(FstkError):
        record_dvd(store, "op", tmp_path / "nope.mkv")
    assert dvd_status(store.load())["state"] == "none"          # a failed record changes nothing


def test_services_dvd_search_uses_profile_root(services, tmp_path):  # noqa: F811
    root, hit, *_ = _rips(tmp_path)
    assert services.dvd_search(EP) == []                        # no dvd_root configured
    services.profile.sources = {"dvd_root": str(root)}
    assert services.dvd_search(EP) == [hit]
    assert services.dvd_search("DS9:S01E20", tmp_path / "elsewhere") == []
    services.set_dvd(EP, hit, "op")
    assert services.dvd_status(EP)["state"] == "set"


@pytest.mark.gui
def test_dvd_dialog_finds_records_and_declines(services, tmp_path, qtbot):  # noqa: F811
    from fstk.ui.dvd import DvdDialog

    root, hit, other, odd = _rips(tmp_path)
    services.profile.sources = {"dvd_root": str(root)}
    dlg = DvdDialog(services, "DS9:S01E20", "op")
    qtbot.addWidget(dlg)
    assert not missing_tips(dlg)
    assert "no file is recorded" in dlg.state.text()
    qtbot.waitUntil(lambda: dlg._search is None, timeout=5000)              # the search runs in the background
    assert dlg.found.count() == 1 and dlg.found.item(0).text() == str(hit)
    dlg.use_selected()                                                       # recorded in the background
    assert dlg.recording and not dlg.use_button.isEnabled()
    qtbot.waitUntil(lambda: not dlg.recording, timeout=5000)
    assert dlg.changed and dlg.use_button.isEnabled() and str(hit) in dlg.state.text()
    assert services.dvd_status(EP) == {"state": "set", "path": str(hit)}
    dlg.every.setChecked(True)
    qtbot.waitUntil(lambda: dlg._search is None and dlg.found.count() == 3, timeout=5000)
    dlg.no_dvd()
    qtbot.waitUntil(lambda: not dlg.recording, timeout=5000)
    assert "no DVD" in dlg.state.text() and services.dvd_status(EP)["state"] == "none"
    dlg.folder.setText(str(tmp_path / "gone"))
    dlg.search()
    qtbot.waitUntil(lambda: "cannot be reached" in dlg.status.text(), timeout=5000)
    assert dlg.found.count() == 0


@pytest.mark.gui
def test_dvd_dialog_without_a_folder_and_main_window_button(services, qtbot):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.dvd import DvdDialog

    dlg = DvdDialog(services, "DS9:S01E20", "op")
    qtbot.addWidget(dlg)
    assert "No DVD folder is set" in dlg.status.text()
    assert not dlg.remember.isEnabled()
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    assert w.dvd_button.text() == "Choose DVD…" and w.dvd_button.toolTip()


@pytest.mark.gui
def test_chosen_file_is_shown_and_its_folder_can_be_remembered(services, tmp_path, qtbot):  # noqa: F811
    from fstk.ui.dvd import DvdDialog

    root, hit, other, odd = _rips(tmp_path)
    dlg = DvdDialog(services, "DS9:S01E20", "op")      # no DVD folder in the profile, nothing recorded yet
    qtbot.addWidget(dlg)
    dlg._record(str(odd))                              # what "Choose a file…" does with the picked path
    qtbot.waitUntil(lambda: not dlg.recording, timeout=5000)
    assert dlg.folder.text() == str(odd.parent)
    assert dlg.found.currentItem().text() == str(odd)  # listed and selected, even though its name has no S01E20
    assert str(odd) in dlg.state.text() and dlg.remember.isEnabled()
    dlg.remember_folder()
    assert services.profile.sources["dvd_root"] == str(odd.parent) and not dlg.remember.isEnabled()
    again = DvdDialog(services, "DS9:S01E20", "op")    # reopened: folder is the profile's, recorded file is visible
    qtbot.addWidget(again)
    assert again.folder.text() == str(odd.parent) and "Recorded DVD" in again.state.text()


def test_choosing_no_dvd_approves_the_laserdisc_only_route(services, tmp_path):  # noqa: F811
    """Legion 2026-12-10 (CP181 bundle, S04E15): "Run without a DVD" recorded only the DVD flag, and the delivery
    stopped at video-trim for ``mode.no_dvd_proceed_approved``, which nothing in the app ever set. The choice is the
    approval (CP185); a DVD chosen later withdraws it; an episode marked before the fix is healed when its delivery
    is planned."""
    from fstk.workspace.dvd import approve_no_dvd

    root, hit, *_ = _rips(tmp_path)
    store = services.workspace(EP).store
    record_dvd(store, "op", None)
    m = store.load()
    assert m.get("mode.dvd_reference_available") is False and m.get("mode.no_dvd_proceed_approved") is True
    n = len(store.journal())
    record_dvd(store, "op", None)
    assert len(store.journal()) == n                                # nothing new when both are on record
    record_dvd(store, "op", hit)
    assert store.load().get("mode.no_dvd_proceed_approved") is False
    # marked "no DVD" the old way (flag only): planning the delivery records the approval
    with store.transaction(by="op", reason="old way") as m:
        m.set("mode.dvd_reference_available", False, by="op")
        m.unset("mode.no_dvd_proceed_approved", by="op", reason="test")
    assert store.load().get("mode.no_dvd_proceed_approved") is None
    services.write_delivery_plan(EP)
    assert store.load().get("mode.no_dvd_proceed_approved") is True
    assert approve_no_dvd(store, "op") is False


def test_any_job_start_records_the_missing_approval(tmp_path):
    """Legion 2026-12-10 (CP185 bundle): "restart from video-trim" re-ran the saved job without planning, so the
    healing in write_delivery_plan never ran and the step blocked again. The engine now records it as a job starts."""
    from fstk.config.profile import SCHEMA, Profile
    from fstk.core.identity import EpisodeId
    from fstk.manifest.model import Manifest
    from fstk.workflow.engine import PLAN_SCHEMA, Engine, EpisodeWorkspace

    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "limits": {"min_free_gb": 0.001}})
    ep = EpisodeId.parse("DS9:S04E15")
    m = Manifest.new(ep, title="t")
    m.set("mode.dvd_reference_available", False, by="op")
    ws = EpisodeWorkspace(prof, ep)
    ws.store.create(m, by="t", reason="marked no DVD before CP185")
    plan = {"schema": PLAN_SCHEMA, "episode": str(ep), "job": "d",
            "steps": [{"id": "video-trim", "stage": "video-trim", "params": {}, "after": []}]}
    st = Engine(prof, plan, actor="op").run()["steps"]["video-trim"]
    assert "no_dvd_proceed_approved" not in " ".join(st.get("issues") or [])
    assert ws.store.load().get("mode.no_dvd_proceed_approved") is True


def test_the_search_skips_backups_hidden_folders_and_deep_trees(tmp_path):
    """Minty 2026-12-21: searching a Time Capsule share walked its backups and froze the DVD window for a minute."""
    root = tmp_path / "share"
    good = root / "DS9" / "Season 3" / "Deep Space 9 - S03E16 - Prophet Motive.mkv"
    good.parent.mkdir(parents=True)
    good.write_bytes(b"x")
    for skipped in ("Backups.backupdb/Mac/2026/DS9 S03E16.mkv", "Laptop.sparsebundle/bands/DS9 S03E16.mkv",
                    ".hidden/DS9 S03E16.mkv", "a/b/c/d/e/f/g/DS9 S03E16.mkv"):
        f = root / skipped
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    found = find_dvd(root, "S03E16")
    assert found == [good] and found.stopped == "" and found.folders >= 3


def test_the_search_stops_when_asked_or_out_of_time(tmp_path):
    for i in range(30):
        (tmp_path / f"d{i}").mkdir()
    seen = []
    stopped = find_dvd(tmp_path, "S01E01", cancel=lambda: len(seen) >= 3, on_progress=lambda n, k: seen.append(n))
    assert stopped.stopped == "canceled" and stopped.folders == 3
    timed = find_dvd(tmp_path, "S01E01", time_limit_s=0.0)
    assert timed.stopped.startswith("stopped after")


@pytest.mark.gui
def test_a_dvd_on_a_slow_drive_never_holds_the_window(services, tmp_path, qtbot, monkeypatch):  # noqa: F811
    """Legion 2026-12-30 14:16: the DVD on another computer's drive, its copy under way: 10 s at a time, for five minutes,
    and on after the window was closed."""
    import threading
    import time

    from fstk.ui.dvd import DvdDialog

    root, hit, *_ = _rips(tmp_path)
    services.set_dvd(EP, hit, "op")
    services.seen.on_change = lambda: None                                   # as with the app's window
    slow, here, real = threading.Event(), threading.current_thread(), Path.stat

    def stat(self, **kw):
        if str(self) == str(hit):
            assert threading.current_thread() is not here, "the window asked the drive itself"
            slow.wait(10)
        return real(self, **kw)

    monkeypatch.setattr(Path, "stat", stat)
    start = time.monotonic()
    dlg = DvdDialog(services, "DS9:S01E20", "op")
    qtbot.addWidget(dlg)
    dlg._refresh_copy()
    dlg._record(str(hit))
    dlg.reject()                                                             # closed meanwhile: it waits for the choice
    assert time.monotonic() - start < 3 and "looking for the file" in dlg.facts.text()
    assert dlg.recording and "closes when that is done" in dlg.status.text() and dlg._copy_timer.isActive()
    slow.set()
    qtbot.waitUntil(lambda: not dlg.recording, timeout=5000)
    assert dlg.changed and not dlg._copy_timer.isActive()                    # closed, and it asks no more


@pytest.mark.gui
def test_a_choice_that_cannot_be_recorded_keeps_the_window_open(services, tmp_path, qtbot, monkeypatch):  # noqa: F811
    from PySide6.QtWidgets import QMessageBox

    from fstk.ui.dvd import DvdDialog

    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[2]))
    dlg = DvdDialog(services, "DS9:S01E20", "op")
    qtbot.addWidget(dlg)
    dlg._record(str(tmp_path / "gone.mkv"))
    dlg.reject()
    qtbot.waitUntil(lambda: not dlg.recording, timeout=5000)
    assert "not found" in told[0] and not dlg.changed and dlg._copy_timer.isActive()

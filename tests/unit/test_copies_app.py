"""Copies in the app (ADR 0021): the global default, each episode's count, raise-only, and the windows that show it."""
from __future__ import annotations

import json

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.ui.services import Services
from fstk.workspace import copies


@pytest.fixture
def svc(tmp_path, monkeypatch):
    (tmp_path / "dl").mkdir()
    s = Services(Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux",
                                    "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m"),
                                    "sources": {"downloads_root": str(tmp_path / "dl")}}))
    monkeypatch.setattr(s.profile, "save", lambda *a, **k: None)
    return s


def _new_episode(svc, season=2, episode=18):
    entry = svc.catalog().find("DS9", season, episode)
    return str(svc.create_from_catalog(entry, actor="op"))


def _folder(svc, ep):
    m = svc.workspace(ep).store.load()
    folder = svc.profile.episode_downloads(m.episode, m.doc["sources"])
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def test_the_stock_default_is_five_and_the_setting_is_validated(svc):
    assert svc.app_prefs()["copies_default"] == 5
    svc.save_app_prefs({"copies_default": 3})
    assert copies.profile_default(svc.app_prefs()) == 3
    for bad in (0, 13):
        with pytest.raises(FstkError, match="1 to 12"):
            svc.save_app_prefs({"copies_default": bad})


def test_a_new_episode_takes_the_default_when_its_intake_starts(svc):
    ep = _new_episode(svc)
    assert svc.copies_status(ep)["count"] is None
    svc.save_app_prefs({"copies_default": 4})
    assert svc.record_copies_choice(ep) == 4
    svc.save_app_prefs({"copies_default": 7})
    assert svc.record_copies_choice(ep) == 4                  # kept: the setting changing later does not move it
    assert svc.workspace(ep).store.load().get("mode.copies") == 4


def _captures(folder, *labels):
    for lab in labels:
        (folder / f"DS9-S02E18-Profit and Loss-{lab}.tbc").write_bytes(b"x" * 10)


def test_captures_another_machine_finished_are_all_the_episode_asks_for(svc):
    """Minty 2026-12-21: S01E19's 6 of 12 captures were on the Flex's shared drive; a project made on Minty had no
    count, which read as "every capture", and asked for 459 GiB: the 6 captures nobody had chosen."""
    ep = _new_episode(svc)
    folder = _folder(svc, ep)
    _captures(folder, "L1", "P1", "P2")
    (folder / "download-manifest.csv").write_text("Name,Bytes,MD5,ArchiveId,Status\n")
    st = svc.copies_status(ep)
    assert st["started"] and st["current"] == 3 and st["minimum"] == 3 and st["on_disk"] == ["L1", "P1", "P2"]
    assert svc.record_copies_choice(ep) == 3
    assert svc.set_copies(ep, 4)                              # more can still be asked for


def test_a_blocked_download_that_is_resumed_takes_the_captures_in_its_folder(svc):
    """Minty 2026-12-21 (CP282): Download and prepare resumed the blocked job, the count was only recorded for a new one,
    and S01E19 asked for the same 459 GiB again."""
    from fstk.core.fsio import atomic_write_json

    ep = _new_episode(svc)
    first = svc.write_intake_plan(ep)
    plan = json.loads(first.read_text())
    ws = svc.workspace(ep)
    atomic_write_json(ws.job_dir(plan["job"]) / "plan.json", plan)
    atomic_write_json(ws.job_dir(plan["job"]) / "state.json", {
        "schema": "fstk-workflow-state-v1", "job": plan["job"], "episode": ep, "plan_digest": "x",
        "steps": {st["id"]: {"status": "blocked", "stage": st["stage"], "issues": ["SPACE FAIL"]}
                  for st in plan["steps"]}})
    doc = json.loads((ws.store.path).read_text())
    doc["values"].pop("mode.copies")                          # as CP279 left it
    atomic_write_json(ws.store.path, doc)
    folder = _folder(svc, ep)
    _captures(folder, "L1", "P1", "P2")
    (folder / "download-manifest.csv").write_text("Name,Bytes,MD5,ArchiveId,Status\n")
    assert svc.write_intake_plan(ep).parent.name == plan["job"]                      # resumed
    assert svc.copies_status(ep)["count"] == 3


def _small_entry(svc, season, episode):
    """The catalog's entry with every file a millionth of its size. An empty file of the real size takes no room on
    Linux and the Mac, but Windows sets it aside: 480 GB filled the CI machine's disk (2026-12-23)."""
    from dataclasses import replace

    index = svc.catalog()
    entry = index.find("DS9", season, episode)
    files = tuple({**f, "size": max(1, int(f["size"]) // 2**20)} for f in entry.selected_files)
    small = replace(entry, selected_files=files, selected_bytes=sum(f["size"] for f in files))
    index.entries[index.entries.index(entry)] = small
    svc.catalog = lambda *a, **k: index
    assert index.find("DS9", season, episode) is small
    return small


def _full_captures(svc, entry, folder, *labels):
    """Every sidecar and the named captures of ``entry`` (``_small_entry``), whole."""
    from fstk.stages.intake import copy_label

    folder.mkdir(parents=True, exist_ok=True)
    for f in entry.selected_files:
        if f["name"].endswith(".tbc.json") or copy_label(f["name"]) in labels:
            with open(folder / f["name"], "wb") as fh:
                fh.truncate(int(f["size"]))


def test_what_a_download_still_needs_counts_what_is_there(svc, tmp_path):
    entry = _small_entry(svc, 1, 19)
    drive = tmp_path / "DriveD"
    folder = svc.profile.downloads_dir(entry.episode_id, drive)
    none = svc.download_need(entry, str(drive), 6)
    assert none["here"] == [] and 0 < none["bytes"] < entry.selected_bytes
    six = ("P1", "P2", "P3", "P4", "P5", "P7")
    _full_captures(svc, entry, folder, *six)
    got = svc.download_need(entry, str(drive), 6)
    assert got["here"] == list(six) and got["bytes"] == 0
    assert svc.download_need(entry, str(drive), 7)["bytes"] > 50 * 2**10


@pytest.mark.gui
def test_the_picker_sees_captures_already_in_the_folder_and_starts_with_them(svc, qtbot, tmp_path):
    """Owner 2026-12-21: "this should see the downloaded captures and start if the capture count lines up"."""
    from types import SimpleNamespace

    from fstk.ui.app import MainWindow
    from fstk.ui.picker import EpisodePicker

    entry = _small_entry(svc, 1, 19)
    drive = tmp_path / "DriveD"
    folder = svc.profile.downloads_dir(entry.episode_id, drive)
    _full_captures(svc, entry, folder, "P1", "P2", "P3", "P4", "P5", "P7")
    (folder / "download-manifest.csv").write_text("Name,Bytes,MD5,ArchiveId,Status\n")
    dlg = EpisodePicker(svc, actor="op")
    qtbot.addWidget(dlg)
    state = SimpleNamespace(state="new")
    dlg.selected = lambda: (entry, state)
    dlg.startable_selection = lambda: [(entry, state)]
    dlg.show_copies(entry, state)
    assert dlg.copies.currentData() == 5                       # the app's default
    dlg.set_download_base(str(drive))
    assert dlg.copies.currentData() == 6
    assert "6 captures are already there; nothing to download" in dlg.dl_label.text()
    dlg.begin_download()
    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    w.apply_copies([str(dlg.chosen)], int(dlg.copies.currentData()), touched=False)
    svc.write_intake_plan(dlg.chosen)
    assert svc.copies_status(dlg.chosen)["count"] == 6


def test_an_unfinished_download_found_in_the_folder_goes_on_to_the_default(svc):
    ep = _new_episode(svc)
    svc.save_app_prefs({"copies_default": 4})
    _captures(_folder(svc, ep), "L1", "P1")                   # no download-manifest.csv: the download never finished
    assert svc.copies_status(ep)["current"] == 4 and svc.copies_status(ep)["minimum"] == 2
    assert svc.record_copies_choice(ep) == 4


def test_a_folder_of_my_own_captures_never_asks_the_archive_for_more(svc, tmp_path):
    ep = _new_episode(svc)
    mine = tmp_path / "mine"
    mine.mkdir()
    _captures(mine, "L1", "P1")
    with svc.workspace(ep).store.transaction(by="op", reason="t") as m:
        m.set_sources({**m.doc["sources"], "downloads_override": str(mine)})
    assert svc.record_copies_choice(ep) == 2


def test_an_older_episode_with_inventoried_captures_keeps_every_copy(svc):
    ep = _new_episode(svc)
    with svc.workspace(ep).store.transaction(by="op", reason="t") as m:
        m.set_sources({**m.doc["sources"], "captures": [{"label": "L1"}, {"label": "P1"}]})
    assert svc.record_copies_choice(ep) is None


def test_the_download_folder_of_an_episode_in_the_list_can_change(svc, tmp_path):
    ep = _new_episode(svc)
    d, e = tmp_path / "DriveD", tmp_path / "DriveE"
    d.mkdir()
    e.mkdir()
    assert svc.set_downloads_base(ep, d) and not svc.set_downloads_base(ep, d)
    assert svc.download_parent(ep) == str(d)
    _captures(_folder(svc, ep), "L1", "P1")
    with pytest.raises(FstkError, match="Move that folder there first"):
        svc.set_downloads_base(ep, e)                         # its captures would be downloaded again
    assert svc.download_parent(ep) == str(d)
    (e / _folder(svc, ep).name).mkdir()
    _captures(e / _folder(svc, ep).name, "L1", "P1")          # moved there by hand: now it can
    assert svc.set_downloads_base(ep, e) and svc.download_parent(ep) == str(e)


@pytest.mark.gui
def test_the_picker_shows_and_changes_the_folder_of_an_episode_in_the_list(svc, qtbot, tmp_path):
    from fstk.ui.picker import EpisodePicker

    d, e = tmp_path / "DriveD", tmp_path / "DriveE"
    d.mkdir()
    e.mkdir()
    ep = _new_episode(svc)
    svc.set_downloads_base(ep, d)
    dlg = EpisodePicker(svc, actor="op")
    qtbot.addWidget(dlg)
    row = next(x for x in svc.catalog().entries if str(x.episode_id) == ep)
    from types import SimpleNamespace

    state = SimpleNamespace(state="workspace")
    dlg.selected = lambda: (row, state)
    dlg.startable_selection = lambda: [(row, state)]
    dlg.update_download_label()
    assert str(d) in dlg.dl_label.text() and "this episode's folder" in dlg.dl_label.text()
    _captures(_folder(svc, ep), "L1", "P1")
    dlg.show_copies(row, state)
    dlg.update_download_label()
    assert "2 captures are already there" in dlg.dl_label.text()
    assert "GiB to download" in dlg.dl_label.text()          # the default, 5: three more
    for p in _folder(svc, ep).iterdir():
        p.unlink()
    dlg.set_download_base(str(e))
    dlg.begin_download()
    assert str(dlg.chosen) == ep and svc.download_parent(ep) == str(e)


def test_before_download_any_count_after_it_only_higher(svc):
    ep = _new_episode(svc)
    assert svc.set_copies(ep, 2) and svc.set_copies(ep, 6) and svc.set_copies(ep, 3)   # nothing here yet
    assert not svc.set_copies(ep, 3)
    folder = _folder(svc, ep)
    for lab in ("L1", "P1"):
        (folder / f"DS9-S02E18-Profit and Loss-{lab}.tbc").write_bytes(b"x" * 10)
    with pytest.raises(FstkError, match="only be raised"):
        svc.set_copies(ep, 2)
    assert svc.set_copies(ep, 4)
    with pytest.raises(FstkError, match="1 to 12"):
        svc.set_copies(ep, 13)


def test_the_queue_forecast_counts_only_the_copies_to_download(svc):
    ep = _new_episode(svc)
    m = svc.workspace(ep).store.load()
    full = int(m.doc["sources"]["catalog"]["selected_bytes"])
    assert svc._copies_bound(m, full) == full                 # no count: every copy
    svc.set_copies(ep, 1)
    one = svc._copies_bound(svc.workspace(ep).store.load(), full)
    assert 0 < one < full


def test_the_episode_report_says_which_copies_and_warns_for_one():
    class M:
        def __init__(self, labels):
            self.capture_labels = labels

        def get(self, key):
            return 1

    row = copies.report_row(M(["P1"]), {"copies": [{}, {}, {}], "predicted_noise": 1.0})
    assert row["check"] == "captures stacked" and row["detail"].startswith("Warning: 1 capture, no stacking")
    assert "best 1 of 3" in row["detail"]
    row = copies.report_row(M(["P1", "P2", "L1"]), {"copies": [{}] * 5, "predicted_noise": 0.66})
    assert "best 3 of 5" in row["detail"] and "0.66" in row["detail"] and "Warning" not in row["detail"]


def test_a_download_manifest_may_grow_but_never_lose_or_change_a_row(tmp_path):
    import hashlib

    from fstk.core.errors import ArtifactError
    from fstk.tools.archive_http import RemoteFile, Selection
    from tests.integration.test_archive_http import FILES, Server

    server = Server()
    try:
        client = server.client()
        files = sorted((RemoteFile(n, len(b), hashlib.md5(b).hexdigest()) for n, b in FILES.items()),
                       key=lambda f: f.name)
        ident = "DS9-S02E18-LaserDisc-Copies"
        client.download_item(Selection(ident, "t", tuple(f for f in files if "L1" in f.name)), tmp_path,
                             source_url="https://archive.org/details/x")
        client.download_item(Selection(ident, "t", tuple(files)), tmp_path, source_url="https://archive.org/details/x")
        with pytest.raises(ArtifactError, match="differs"):
            client.download_item(Selection(ident, "t", tuple(f for f in files if "P1" in f.name)), tmp_path,
                                 source_url="https://archive.org/details/x")
    finally:
        server.close()


# ------------------------------------------------------------------------------------------------ windows

@pytest.mark.gui
def test_settings_general_has_the_copies_default_with_its_tooltip(svc, qtbot):
    from fstk.ui.settings import SettingsDialog

    svc._encoders = {"libx265", "libx264", "libsvtav1", "ffv1"}
    dlg = SettingsDialog(svc, None, None, actor="op")
    qtbot.addWidget(dlg)
    assert dlg.copies.currentData() == 5 and dlg.copies.count() == 12
    tip = dlg.copies.toolTip()
    assert "Best 4" in tip and "0.65" in tip and "All (up to 12)" in tip
    dlg.copies.setCurrentIndex(dlg.copies.findData(4))
    dlg.save()
    assert svc.app_prefs()["copies_default"] == 4


@pytest.mark.gui
def test_the_picker_offers_only_higher_counts_for_an_episode_already_downloaded(svc, qtbot):
    from fstk.ui.picker import EpisodePicker
    from tests.unit.test_picker import _find

    svc.save_app_prefs({"copies_default": 3})
    ep = _new_episode(svc)
    folder = _folder(svc, ep)
    for lab in ("L1", "P1", "P2", "M1"):
        (folder / f"DS9-S02E18-Profit and Loss-{lab}.tbc").write_bytes(b"x" * 10)
    dlg = EpisodePicker(svc, actor="op")
    qtbot.addWidget(dlg)
    dlg.search.setText("DS9 S02E19")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S02E19"))
    assert dlg.copies.currentData() == 3                           # a new episode: the default
    assert "best 3 of" in dlg.detail.toPlainText()
    dlg.search.setText("DS9 S02E18")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S02E18"))
    model = dlg.copies.model()
    assert dlg.copies.currentData() == 4                           # what it already has
    assert [model.item(i).isEnabled() for i in range(5)] == [False, False, False, True, True]
    assert "4 of" in dlg.detail.toPlainText()


@pytest.mark.gui
def test_raising_from_the_picker_applies_and_lowering_is_ignored(svc, qtbot, monkeypatch):
    from fstk.ui.app import MainWindow

    ep = _new_episode(svc)
    folder = _folder(svc, ep)
    for lab in ("L1", "P1"):
        (folder / f"DS9-S02E18-Profit and Loss-{lab}.tbc").write_bytes(b"x" * 10)
    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    w.apply_copies([ep], 1, touched=True)                      # lower: not applied
    assert svc.copies_status(ep)["count"] is None
    w.apply_copies([ep], 5, touched=False)                     # not raised by the person: left alone
    assert svc.copies_status(ep)["count"] is None
    w.apply_copies([ep], 5, touched=True)
    assert svc.copies_status(ep)["count"] == 5
    fresh = _new_episode(svc, 2, 19)
    w.apply_copies([fresh], 2, touched=False)                  # not downloaded yet: takes the box's number
    assert svc.copies_status(fresh)["count"] == 2


@pytest.mark.gui
def test_use_more_copies_lists_each_higher_count_with_its_prediction(svc, qtbot):
    from fstk.ui.copiesdialog import CopiesDialog, choices

    ranked = copies.rank([copies.CopyScore("P1", 1000, 41.2, 10, 100), copies.CopyScore("P2", 1000, 41.0, 10, 100),
                          copies.CopyScore("L1", 1000, 38.3, 10, 100), copies.CopyScore("M1", 1000, 38.0, 10, 100)])
    status = {"current": 2, "minimum": 2, "in_item": 4, "chosen": ["P1", "P2"], "curve": copies.curve(ranked),
              "started": True}
    rows = choices(status)
    assert [n for n, _ in rows] == [3, 4]
    assert "adds L1" in rows[0][1] and "+82 GB" in rows[0][1] and "(now " in rows[0][1]
    assert rows[1][1].endswith("all")
    dlg = CopiesDialog("DS9:S02E18", status)
    qtbot.addWidget(dlg)
    assert dlg.chosen() == 3 and dlg.count.count() == 2
    full = CopiesDialog("DS9:S02E18", {**status, "current": 4, "minimum": 4})
    qtbot.addWidget(full)
    assert full.chosen() is None


@pytest.mark.gui
def test_the_download_step_menu_offers_more_copies(svc, qtbot):
    from fstk.ui.progress_panel import ProgressPanel
    from fstk.workflow.progress import ProgressTracker

    panel = ProgressPanel()
    qtbot.addWidget(panel)
    plan = {"schema": "fstk-plan-v1", "episode": "DS9:S02E18", "job": "intake-x",
            "steps": [{"id": "download", "stage": "archive-download", "params": {}, "after": []},
                      {"id": "inventory", "stage": "capture-inventory", "params": {}, "after": ["download"]}]}
    t = ProgressTracker(plan)
    panel.set_tracker(t)
    act = next(a for a in panel.row_menu(panel.row_of("download")).actions() if a.text() == "Use more captures…")
    assert not act.isEnabled()                                 # the window has not said the item has more
    panel.set_more_copies(True)                                # 5 of 6, even while the download runs (2026-12-11)
    t.on_event({"kind": "step-start", "step": "download"})
    panel.refresh()
    act = next(a for a in panel.row_menu(panel.row_of("download")).actions() if a.text() == "Use more captures…")
    assert act.isEnabled()
    t.load_state({"steps": {"download": {"status": "passed"}, "inventory": {"status": "passed"}}})
    panel.refresh()
    act = next(a for a in panel.row_menu(panel.row_of("inventory")).actions() if a.text() == "Use more captures…")
    assert act.isEnabled()
    panel.set_more_copies(False)                               # every copy in use
    assert not next(a for a in panel.row_menu(panel.row_of("inventory")).actions() if a.text() == "Use more captures…").isEnabled()
    fired = []
    panel.more_copies.connect(lambda: fired.append(1))
    act.trigger()
    assert fired == [1]


@pytest.mark.gui
def test_more_copies_is_offered_while_the_item_has_copies_not_in_use(svc, qtbot):
    from fstk.ui.app import MainWindow

    ep = _new_episode(svc)                                     # S02E18: the catalog lists its copies
    n_item = len(svc.workspace(ep).store.load().doc["sources"]["catalog"]["capture_labels"])
    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    assert not w._more_copies_possible(ep)                     # no number yet (nothing started)
    svc.set_copies(ep, n_item - 1)
    assert w._more_copies_possible(ep)                         # e.g. 5 of 6: offered, download running or not
    svc.set_copies(ep, n_item)
    assert not w._more_copies_possible(ep)


@pytest.mark.gui
def test_raising_while_the_download_runs_stops_it_and_starts_again(svc, qtbot, monkeypatch):
    """Legion 2026-12-11: 5 of 6 copies, download running. The new number is recorded, the running intake is stopped
    and the intake starts again with it (files and finished steps kept)."""
    from types import SimpleNamespace

    from fstk.ui import copiesdialog
    from fstk.ui.app import MainWindow
    from fstk.workflow.queue import RUNNING

    ep = _new_episode(svc)
    svc.set_copies(ep, 2)
    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    monkeypatch.setattr(type(w), "episode", property(lambda self: ep))
    running = SimpleNamespace(id="q1", episode=ep, status=RUNNING, kind="intake")
    real = w.queue_runner.store.items
    w.queue_runner.store.items = [running]
    stopped, after = [], []
    monkeypatch.setattr(w.queue_runner, "cancel", lambda i: stopped.append(i))
    monkeypatch.setattr(w, "_after_stop", lambda i, path, what, tries: after.append((i, path, what)))
    monkeypatch.setattr(w, "run_intake", lambda: pytest.fail("a running intake is not just asked to run"))
    monkeypatch.setattr(copiesdialog.CopiesDialog, "exec", lambda self: 1)
    monkeypatch.setattr(copiesdialog.CopiesDialog, "chosen", lambda self: 3)
    try:
        w.use_more_copies()
    finally:
        w.queue_runner.store.items = real
    assert svc.copies_status(ep)["count"] == 3
    assert stopped == ["q1"] and after and after[0][0] == "q1" and after[0][1].endswith(".plan.json")


@pytest.mark.gui
def test_a_received_note_not_given_is_tried_again_every_few_minutes(svc, qtbot, monkeypatch):
    """Mac 2026-12-12: the note was only tried when a step passed, and steps can be hours apart."""
    import time

    from fstk.ui import app as app_mod
    from fstk.ui.app import MainWindow

    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    calls = []
    monkeypatch.setattr(w, "confirm_handoff", lambda ep, step: calls.append((ep, step)))
    w._receipt_pending()["DS9:S03E09"] = ("download", time.monotonic())
    w._retry_receipts()
    assert calls == []                                          # not yet
    w._receipt_pending()["DS9:S03E09"] = ("download", time.monotonic() - app_mod.RECEIPT_RETRY_S - 1)
    w._retry_receipts()
    assert calls == [("DS9:S03E09", "download")]


def test_a_restart_from_a_local_copy_goes_through_its_launcher(monkeypatch, tmp_path):
    """The launcher refreshes the copy from the app folder first; a plain restart would run the old copy again."""
    import sys

    from fstk.install import localcopy
    from fstk.ui import app as app_mod

    monkeypatch.delenv("FSTK_SOURCE_ROOT", raising=False)
    assert app_mod.restart_command() == [sys.executable, *sys.argv]
    monkeypatch.setenv("FSTK_SOURCE_ROOT", str(tmp_path / "share"))
    assert app_mod.restart_command() == [sys.executable, str(localcopy.launcher())]   # the share cannot be read
    assert localcopy.watched_root() == tmp_path / "share"
    # the share can be read: its own launcher, so a launcher fix applies at once (Mac 2026-12-13)
    share = tmp_path / "share"
    (share / "src" / "fstk").mkdir(parents=True)
    (share / "src" / "fstk" / "__init__.py").write_text("")
    (share / "tools").mkdir()
    (share / "tools" / "fstk_launch.py").write_text("# launcher\n")
    assert app_mod.restart_command() == [sys.executable, str(share / "tools" / "fstk_launch.py")]


@pytest.mark.gui
def test_an_unreachable_source_is_not_taken_for_an_update(svc, qtbot, monkeypatch, tmp_path):
    from fstk.ui.app import MainWindow

    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    monkeypatch.setenv("FSTK_SOURCE_ROOT", str(tmp_path / "gone"))     # the share is stale
    assert w.check_code_updated() is False


def test_the_local_copy_setting_is_kept_with_the_launchers_files(svc, monkeypatch, tmp_path):
    from fstk.install import localcopy

    monkeypatch.setattr(localcopy, "machine_dir", lambda: tmp_path / "machine")
    assert not svc.local_copy_enabled()
    svc.set_local_copy(True)
    doc = json.loads((tmp_path / "machine" / "launch.json").read_text())
    assert doc["local_copy"] is True and doc["source"]
    svc.set_local_copy(False)
    assert not svc.local_copy_enabled()


@pytest.mark.gui
def test_the_sender_is_told_as_soon_as_the_media_are_here(svc, qtbot, monkeypatch):
    """Owner 2026-12-12: not when a step of the work passes (S03E09 waited 9 h in the Mac's queue)."""
    from fstk.ui.app import MainWindow

    w = MainWindow(svc, actor="op")
    qtbot.addWidget(w)
    told = []
    monkeypatch.setattr(w, "confirm_handoff", lambda ep, step: told.append((ep, step)))
    monkeypatch.setattr(svc, "bring_media", lambda ep, progress=None, cancel=None:
                        {"media": [{"artifact": "stack_master", "status": "present"}]})
    w.move_media("bring", "DS9:S03E09")
    qtbot.waitUntil(lambda: bool(told), timeout=5000)
    assert told == [("DS9:S03E09", "media brought over")]


@pytest.mark.gui
def test_settings_general_has_the_local_copy_switch(svc, qtbot, monkeypatch, tmp_path):
    """Owner 2026-12-12: a global setting on the General tab."""
    from fstk.install import localcopy
    from fstk.ui.settings import SettingsDialog

    monkeypatch.setattr(localcopy, "machine_dir", lambda: tmp_path / "machine")
    monkeypatch.setattr("fstk.ui.settings.QMessageBox.information", lambda *a, **k: None)
    svc._encoders = {"libx265", "libx264", "libsvtav1", "ffv1"}
    dlg = SettingsDialog(svc, None, None, actor="op")
    qtbot.addWidget(dlg)
    assert not dlg.local_copy.isChecked() and "shared network folder" in dlg.local_copy.toolTip() and "network share" in dlg.local_copy.text()
    general = dlg.pages["General"]
    assert dlg.local_copy.parentWidget() is general                       # beside the other General settings
    dlg.local_copy.setChecked(True)
    dlg.save()
    assert svc.local_copy_enabled()


@pytest.mark.gui
def test_settings_open_on_general_with_developer_mode_off(svc, qtbot, monkeypatch):
    """Owner 2026-12-12: General opens first; Developer mode (off by default) shows the DVD opening-pack Save icon."""
    from fstk.ui.settings import PAGES, SettingsDialog

    svc._encoders = {"libx265", "libx264", "libsvtav1", "ffv1"}
    monkeypatch.setattr("fstk.ui.settings.QMessageBox.information", lambda *a, **k: None)
    dlg = SettingsDialog(svc, "DS9:S01E01", None, actor="op")
    qtbot.addWidget(dlg)
    assert PAGES[dlg.groups.currentRow()] == "General" and dlg.stack.currentWidget() is dlg.pages["General"]
    assert not dlg.developer.isChecked() and "contributing" in dlg.developer.toolTip()
    assert dlg.developer.parentWidget() is dlg.pages["General"]
    dlg.developer.setChecked(True)
    dlg.save()
    assert svc.app_prefs()["developer_mode"] is True
    with pytest.raises(FstkError):
        svc.save_app_prefs({"developer_mode": "yes"})


@pytest.mark.gui
def test_developer_mode_shows_the_contributors_tools(svc, qtbot, monkeypatch):
    """Owner 2026-12-12: Run a plan file…, commit hashes and editable tool paths only in Developer mode."""
    import fstk.build as build
    from fstk.ui.settings import SettingsDialog

    svc._encoders = {"libx265", "libx264", "libsvtav1", "ffv1"}
    dlg = SettingsDialog(svc, None, None, actor="op")
    qtbot.addWidget(dlg)
    t = dlg.tool_table
    assert t.editTriggers() == t.EditTrigger.NoEditTriggers and not t.cellWidget(0, 2).isEnabled()
    assert not dlg.tools_locked.isHidden()
    dlg.developer.setChecked(True)
    assert t.editTriggers() != t.EditTrigger.NoEditTriggers and t.cellWidget(0, 2).isEnabled()
    assert dlg.tools_locked.isHidden()

    b = build.Build("CP201", "182abd9" + "0" * 33)
    monkeypatch.setattr(build, "SHOW_COMMIT", False)
    assert b.label() == "CP201" and b.text() == "CP201 (182abd9)"
    monkeypatch.setattr(build, "SHOW_COMMIT", True)
    assert b.label() == "CP201 (182abd9)"
    assert build.Build().label() == "unknown build"



def test_settings_save_after_the_drive_check_has_shown_a_warning(svc):
    """Mac 2026-12-12: the start-up drive check wrote volume_advice_seen among the app settings; it was not declared,
    so ticking Developer mode and pressing Save failed with "unknown app setting(s) ['volume_advice_seen']"."""
    svc.profile.ui["volume_advice_seen"] = ["work|/Volumes/Swap Folder"]
    svc.save_app_prefs({"developer_mode": True})
    assert svc.app_prefs()["developer_mode"] is True
    assert svc.app_prefs()["volume_advice_seen"] == ["work|/Volumes/Swap Folder"]          # kept, not dropped
    with pytest.raises(FstkError):
        svc.save_app_prefs({"volume_advice_seen": "x"})


def test_a_restart_goes_through_the_launcher_once_the_local_copy_is_turned_on(monkeypatch, tmp_path):
    """Mac 2026-12-12: the setting was on from 11:21, but the 13:30 restart started the app from the share again
    (it went through the launcher only when already running from a copy); at 16:09 the share went stale and the next
    delivery stopped on its tool check."""
    import sys

    from fstk.install import localcopy
    from fstk.ui import app as app_mod

    monkeypatch.delenv("FSTK_SOURCE_ROOT", raising=False)
    monkeypatch.setattr(localcopy, "machine_dir", lambda: tmp_path / "machine")
    assert app_mod.restart_command() == [sys.executable, *sys.argv]
    localcopy.set_enabled(True)
    assert app_mod.restart_command() == [sys.executable, str(localcopy.launcher())]
    localcopy.set_enabled(False)
    assert app_mod.restart_command() == [sys.executable, *sys.argv]


@pytest.mark.gui
def test_settings_speak_plainly_and_group_processing_choices(svc, qtbot):
    """UI plan #20: Your name; Show developer tools; captures, dropout correction and the saved finished picture
    under Processing; Color detail; tune and extra options only with developer tools; the scope in the title."""
    from fstk.ui.settings import PAGES, SettingsDialog

    dlg = SettingsDialog(svc, None)
    qtbot.addWidget(dlg)
    assert dlg.windowTitle() == "Settings: defaults for every episode"
    general = dlg.pages["General"].layout()
    processing = dlg.pages["Processing"].layout()
    assert general.labelForField(dlg.operator).text() == "Your name:"
    assert general.labelForField(dlg.developer).text() == "Advanced:"
    for w in (dlg.copies, dlg.dropouts_all, dlg.lossless):
        assert processing.labelForField(w) is not None and general.labelForField(w) is None
    assert dlg.video.form.labelForField(dlg.video.chroma).text() == "Color detail:"
    assert not dlg.video.form.isRowVisible(dlg.video.tune)
    dlg.developer.setChecked(True)
    assert dlg.video.form.isRowVisible(dlg.video.tune) and dlg.video.form.isRowVisible(dlg.video.extra)
    assert "General" in PAGES


def test_dropouts_on_stacks_are_corrected_unless_unticked(svc, qtbot):
    """Owner 2026-12-22. "auto" was saved on every computer while off was the default, so it must read as on."""
    from fstk.ui.settings import SettingsDialog

    assert svc.dropouts_every_episode()
    svc.profile.ui = {**(svc.profile.ui or {}), "dropout_correction": "auto"}
    assert svc.dropouts_every_episode()
    dlg = SettingsDialog(svc, None)
    qtbot.addWidget(dlg)
    assert dlg.dropouts_all.isChecked()
    svc.save_app_prefs({"dropout_correction": "single"})
    again = SettingsDialog(svc, None)
    qtbot.addWidget(again)
    assert not again.dropouts_all.isChecked() and not svc.dropouts_every_episode()


def test_replacing_a_project_clears_its_queue_items(svc):
    from fstk.workflow.queue import FAILED

    ep = _new_episode(svc)
    item, _ = svc.enqueue_plan(svc.write_intake_plan(ep))
    item.status = FAILED
    svc.queue_store().save()
    svc.create_from_catalog(svc.catalog().find("DS9", 2, 18), actor="op", existing="replace")
    assert not [i for i in svc.queue_store().items if i.episode == ep]

from __future__ import annotations

import json
from pathlib import Path

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.ui.services import Services
from tests.integration.test_intake_flow import _local_folder

pytestmark = pytest.mark.gui


@pytest.fixture
def services(tmp_path):
    (tmp_path / "dl").mkdir()
    return Services(Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux",
                                       "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m"),
                                       "sources": {"downloads_root": str(tmp_path / "dl")}}))


def _find(tree, code, series="DS9"):
    for i in range(tree.topLevelItemCount()):
        top = tree.topLevelItem(i)
        if top.text(0) != series:
            continue
        for j in range(top.childCount()):
            season = top.child(j)
            for k in range(season.childCount()):
                if season.child(k).text(0) == code:
                    return season.child(k)
    return None


def test_picker_tree_search_and_create(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    assert dlg.tree.topLevelItemCount() == 3
    dlg.search.setText("DS9 season 1 episode 20")
    item = _find(dlg.tree, "S01E20")
    assert item is not None and item.text(1) == "In the Hands of the Prophets" and item.text(5) == "Not downloaded"
    dlg.tree.setCurrentItem(item)
    assert dlg.create_btn.isEnabled() and "918.5 GiB" in dlg.detail.toPlainText()
    dlg.accept_selection()
    assert dlg.chosen.canonical == "DS9:S01E20"
    assert services.episodes()[0].canonical == "DS9:S01E20"


def test_picker_blocks_lookup_only_and_emissary(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.search.setText("TNG S04E21")
    item = _find(dlg.tree, "S04E21", "TNG")
    dlg.tree.setCurrentItem(item)
    assert not dlg.create_btn.isEnabled() and "lookup-only" in dlg.detail.toPlainText()
    dlg.search.setText("DS9 S01E01")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S01E01"))
    text = dlg.detail.toPlainText()
    assert not dlg.create_btn.isEnabled() and "Two-part episode" in text and "S01E01 + S01E02" in text


def test_picker_local_folder_and_main_window_integration(services, qtbot, tmp_path):
    from fstk.ui.app import MainWindow
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.create_local(str(_local_folder(tmp_path)))
    assert dlg.chosen.canonical == "VOY:S01E01"
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode("VOY:S01E01")
    assert w.episode == "VOY:S01E01"
    plan_path = services.write_intake_plan("VOY:S01E01", include_stack_reference=False)
    w.start_plan(str(plan_path))                                  # through the queue (ADR 0009)
    from tests.unit.test_ui import queue_idle

    qtbot.waitUntil(lambda: queue_idle(w), timeout=15000)       # also lets the window take the run's last signals
    job = services.current_job("VOY:S01E01")
    assert services.job_state("VOY:S01E01", job)["steps"]["inventory"]["status"] == "passed"
    assert "step-passed inventory" in w.log.toPlainText()
    dlg2 = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg2)
    dlg2.only_local.setChecked(True)
    dlg2.search.setText("VOY S01E01")
    assert _find(dlg2.tree, "S01E01", "VOY").text(5) == "In your list"


def test_local_folder_dialog_finds_episode_folders_below_a_share(tmp_path, qtbot):
    from fstk.ui.localfolder import LocalFolderDialog
    from fstk.workspace.local_source import find_capture_folders

    root = tmp_path / "share"
    ep = _local_folder(root)
    assert find_capture_folders(root) == [ep] or ep in find_capture_folders(root)
    dlg = LocalFolderDialog(str(root))
    qtbot.addWidget(dlg)
    dlg.scan()
    assert dlg.found.count() >= 1
    dlg.accept_selection()
    assert Path(dlg.chosen).is_dir()
    dlg2 = LocalFolderDialog(str(tmp_path / "nope"))
    qtbot.addWidget(dlg2)
    dlg2.scan()
    assert "cannot be reached" in dlg2.status.text()


def test_picker_downloads_one_episode_to_its_own_folder(services, qtbot, tmp_path):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    big = tmp_path / "bigdrive"
    big.mkdir()
    assert not dlg.dl_default.isEnabled()
    dlg.search.setText("DS9 season 1 episode 20")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S01E20"))
    dlg.set_download_base(str(big))
    text = dlg.dl_label.text()
    assert str(big) in text and "this episode only" in text and "free" in text
    assert "5 captures need 383.1 GiB" in text                       # what the number chosen needs, not all twelve
    dlg.accept_selection()
    sources = services.profile  # the app's folder is untouched
    assert str(big) not in str(sources.sources.get("downloads_root"))
    ep = services.episodes()[0]
    manifest = services.profile.episode_state_dir(ep) / "manifest" / "manifest.json"
    assert json.loads(manifest.read_text(encoding="utf-8"))["sources"]["downloads_base"] == str(big)


def test_special_extended_episode_creates_emissary_as_a_linked_pair(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.search.setText("DS9 S01")
    e1, e2, e3 = (_find(dlg.tree, c) for c in ("S01E01", "S01E02", "S01E03"))
    dlg.tree.setCurrentItem(e2)
    assert "Two-part episode" in dlg.detail.toPlainText()    # the note on Part II too
    dlg.extended.setChecked(True)
    assert dlg.create_btn.text() == "Add the two parts"
    dlg.tree.clearSelection()
    e1.setSelected(True)
    assert not dlg.create_btn.isEnabled() and "1 selected" in dlg.detail.toPlainText()
    e3.setSelected(True)
    assert not dlg.create_btn.isEnabled() and "next to each other" in dlg.detail.toPlainText()
    e3.setSelected(False)
    e2.setSelected(True)
    text = dlg.detail.toPlainText()
    assert dlg.create_btn.isEnabled() and "Part 1: DS9:S01E01" in text and "Part 2: DS9:S01E02" in text
    assert "two parts need" in dlg.dl_label.text()
    dlg.accept_selection()
    assert dlg.chosen.canonical == "DS9:S01E01"
    assert sorted(e.canonical for e in services.episodes()) == ["DS9:S01E01", "DS9:S01E02"]
    assert services.pair_parts("DS9:S01E02") == ["DS9:S01E01", "DS9:S01E02"]
    dlg.extended.setChecked(False)
    assert dlg.create_btn.text() == "Add without downloading"


def test_a_part_whose_partner_was_removed_is_queued_on_its_own(services, qtbot):
    from fstk.catalog.index import CatalogIndex
    from fstk.core.identity import EpisodeId
    from fstk.workspace.removal import remove_episode

    index = CatalogIndex.load()
    services.create_pair(index.find("DS9", 1, 1), index.find("DS9", 1, 2), actor="op")
    remove_episode(services.profile, EpisodeId.parse("DS9:S01E01"), {"project"}, actor="op")
    assert services.pair_parts("DS9:S01E02") is None
    store = services.queue_store()
    store.add("DS9:S01E02", "intake")
    assert [i.episode for i in store.items] == ["DS9:S01E02"] and store.items[0].group == ""


def test_begin_download_needs_a_selection_and_asks_the_app_to_start_intake(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    assert dlg.dl_default.text() == "Use the default folder"
    assert dlg.begin_btn.text() == "Add and start download" and not dlg.begin_btn.isEnabled()
    dlg.search.setText("DS9 season 1 episode 20")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S01E20"))
    assert dlg.begin_btn.isEnabled()
    dlg.begin_download()
    assert dlg.begin and dlg.chosen is not None


def test_begin_download_starts_several_selected_episodes(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    first = _find(dlg.tree, "S01E20")
    second = _find(dlg.tree, "S01E19") or _find(dlg.tree, "S01E21")
    assert first is not None and second is not None
    dlg.tree.setCurrentItem(first)
    second.setSelected(True)
    assert dlg.begin_btn.text() == "Add and start download (2)" and dlg.begin_btn.isEnabled()
    assert "the 2 selected episodes need" in dlg.dl_label.text()
    dlg.begin_download()
    assert dlg.begin and len(dlg.begin_list) == 2



def test_picker_speaks_plainly(services, qtbot):
    """UI plan batch B (walkthrough #7, #8, #21): one main action, plain columns and status words, the facts to
    decide on first and the Archive details last."""
    from fstk.ui.picker import EpisodePicker, plain_warning

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    assert dlg.windowTitle() == "Add an episode"
    head = dlg.tree.headerItem()
    assert [head.text(c) for c in range(7)] == ["Episode", "Title", "Captures", "Digital sound", "Size (GiB)",
                                                "On this computer", "On other computers"]
    assert all(head.toolTip(c) for c in range(7))
    assert dlg.begin_btn.isDefault() and dlg.begin_btn.text() == "Add and start download"
    assert dlg.create_btn.text() == "Add without downloading" and dlg.local_btn.text() == "Use my own captures…"
    assert dlg.adopt_btn.isHidden()                       # no shared folder on this computer
    item = _find(dlg.tree, "S01E20")
    dlg.tree.setCurrentItem(item)
    text = dlg.detail.toPlainText()
    assert text.index("Captures:") < text.index("More details") < text.index("Archive item:")
    assert "On this computer: Not downloaded" in text
    assert plain_warning("raw EFM count (4) differs from TBC count (6); check the audio-stage prerequisites") == \
        "Only 4 of the 6 captures include the digital sound; the best of those 4 is used."


def test_picker_offers_the_color_conversion_for_ds9_and_voyager_only(services, qtbot):
    from fstk.media import convert470m
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    assert dlg.convert.text() == convert470m.LABEL and "change it later" in dlg.convert.toolTip()
    dlg.search.setText("TNG S04E21")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S04E21", "TNG"))
    assert dlg.convert.isHidden()
    dlg.search.setText("DS9 S01E20")
    dlg.tree.setCurrentItem(_find(dlg.tree, "S01E20"))
    assert not dlg.convert.isHidden() and dlg.convert.isChecked()                 # on unless unticked
    dlg.convert.click()
    dlg.accept_selection()
    assert not services.convert_470m("DS9:S01E20")

    again = EpisodePicker(services, actor="op")                  # an episode in the list shows its own setting
    qtbot.addWidget(again)
    again.search.setText("DS9 S01E20")
    again.tree.setCurrentItem(_find(again.tree, "S01E20"))
    assert not again.convert.isChecked()
    again.accept_selection()                                     # not clicked: left as it was
    assert not services.convert_470m("DS9:S01E20")


def test_both_parts_of_a_linked_pair_get_the_same_color_choice(services, qtbot):
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.extended.setChecked(True)
    dlg.search.setText("DS9 S01E0")
    for code in ("S01E01", "S01E02"):
        _find(dlg.tree, code).setSelected(True)
    dlg.convert.click()
    dlg.create_pair()
    assert not services.convert_470m("DS9:S01E01") and not services.convert_470m("DS9:S01E02")
    services.set_convert_470m("DS9:S01E02", True, actor="op")
    assert services.convert_470m("DS9:S01E01")


def test_the_episode_menu_turns_the_conversion_off_later(services, qtbot, tmp_path):
    from fstk.ui.app import MainWindow
    from fstk.ui.picker import EpisodePicker

    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.create_local(str(_local_folder(tmp_path)))
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode("VOY:S01E01")
    assert w.convert_action.isVisible() and w.convert_action.isChecked()
    w.convert_action.trigger()
    assert not services.convert_470m("VOY:S01E01")
    assert "applied at the “Encode video” step" in w.banner.text()


def test_the_color_message_says_what_to_click(services, qtbot, tmp_path, monkeypatch):
    """Owner 2026-12-22: ticking the setting on a finished episode changes nothing until the file is made again."""
    from fstk.ui.app import MainWindow
    from fstk.ui.picker import EpisodePicker

    ep = "VOY:S01E01"
    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    dlg.create_local(str(_local_folder(tmp_path)))
    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode(ep)
    monkeypatch.setattr(services, "intake_done", lambda e: True)
    assert services.convert_470m_needs(ep) == "make"
    ws = services.workspace(ep)
    reports = services.profile.root("reports", ws.episode)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "encode-final.json").write_text(json.dumps({"status": "PASS"}))      # encoded before the option
    with ws.store.transaction(by="t", reason="encoded") as m:
        m.set_artifact("padfixed_video", root="out", name="v.mkv")
    w.show_episode(ep)
    assert not w.convert_action.isChecked()              # made without the conversion: stays so until ticked
    ran = []
    monkeypatch.setattr(w, "run_delivery", lambda: ran.append(1))
    w.convert_action.trigger()
    text = w.banner.text()
    assert "has not changed yet" in text and "Click “Make the finished file”" in text and "restarts at the “Encode video” step" in text
    w.banner.buttons.itemAt(0).widget().click()
    assert ran == [1]
    w.convert_action.trigger()                                                      # back as it was made
    assert "nothing to redo" in w.banner.text()
    monkeypatch.setattr(services, "run_blocker", lambda e: "in the queue")
    w.convert_action.trigger()
    assert "when the run ends" in w.banner.text()
    other = EpisodePicker(services, actor="op")
    qtbot.addWidget(other)
    other.search.setText("DS9 S01E20")
    other.tree.setCurrentItem(_find(other.tree, "S01E20"))
    other.accept_selection()
    w.select_episode("DS9:S01E20")
    assert w.episode == "DS9:S01E20"                     # the message (and its button) was about the other episode
    assert w.banner.isHidden() or "BT.470M" not in w.banner.text()


def test_the_conversion_is_the_default_but_never_puts_a_finished_file_out_of_date(services):
    """Owner 2026-12-22: on for Deep Space Nine and Voyager unless unticked."""
    from fstk.core.identity import EpisodeId
    from fstk.manifest.model import Manifest

    def new(ep, **kw):
        ws = services.workspace(ep)
        m = Manifest.new(EpisodeId.parse(ep), title="t")
        for k, v in kw.items():
            m.set(k.replace("__", "."), v, by="t")
        ws.store.create(m, by="t", reason="t")
        return ws

    new("DS9:S02E03"), new("VOY:S01E05"), new("TNG:S04E21"), new("DS9:S02E05", video__system="PAL")
    assert services.convert_470m("DS9:S02E03") and services.convert_470m("VOY:S01E05")
    assert not services.convert_470m("TNG:S04E21") and not services.convert_470m("DS9:S02E05")
    new("DS9:S02E06", deliverable__video_encoding={"encoder": "x265"})               # made before, without it
    assert not services.convert_470m("DS9:S02E06")
    new("DS9:S02E08", deliverable__video_encoding={"encoder": "x265", "colour": "bt709"})
    assert services.convert_470m("DS9:S02E08")
    assert services.set_convert_470m("DS9:S02E06", True, actor="op") and services.convert_470m("DS9:S02E06")
    # a pair is joined into one file: the part with nothing settled follows the part already made
    link = {"parts": ["DS9:S01E01", "DS9:S01E02"], "title": "Emissary"}
    for part, made in ((1, {"encoder": "x265"}), (2, None)):
        ws = new(link["parts"][part - 1], **({"deliverable__video_encoding": made} if made else {}))
        with ws.store.transaction(by="t", reason="pair") as m:
            m.doc["sources"]["pair"] = {**link, "part": part}
    assert not services.convert_470m("DS9:S01E01") and not services.convert_470m("DS9:S01E02")


def test_the_window_opens_before_a_busy_drive_and_the_shared_folder_have_answered(services, qtbot, monkeypatch):
    """Flex and Legion 2026-12-25: 21 s for the downloads drive, 27 s for the shared folder (ADR 0044)."""
    import threading

    from fstk.catalog.index import LocalStatus
    from fstk.ui import background
    from fstk.ui.picker import EpisodePicker
    from fstk.workspace.shared import Presence

    monkeypatch.setattr(background, "WAIT_S", 0.01)
    drive, shared, real = threading.Event(), threading.Event(), services.local_status

    def status(entry, *, folders=True):
        if folders:
            assert threading.current_thread() is not threading.main_thread()
            drive.wait(10)
            if entry.code == "S01E20" and entry.series == "DS9":
                return LocalStatus("partial", "2 of 6 files")
        return real(entry, folders=folders)

    def presence():
        assert threading.current_thread() is not threading.main_thread()
        shared.wait(10)
        return {"DS9:S01E20": [Presence("MAC-1", "active", "2026-12-25T10:00:00+00:00", "x", None, {}, False)]}

    monkeypatch.setattr(services, "local_status", status)
    monkeypatch.setattr(services, "all_presence", presence)
    dlg = EpisodePicker(services, actor="op")
    qtbot.addWidget(dlg)
    item = _find(dlg.tree, "S01E20")
    assert item.text(5) == "Looking…" and item.text(6) == "Looking…"
    dlg.tree.setCurrentItem(item)
    assert dlg.create_btn.isEnabled() and dlg.begin_btn.isEnabled()          # nothing has to be waited for
    dlg.only_local.setChecked(True)
    assert _find(dlg.tree, "S01E20") is None
    drive.set()
    qtbot.waitUntil(lambda: _find(dlg.tree, "S01E20") is not None, timeout=5000)
    item = _find(dlg.tree, "S01E20")
    assert item.text(5) == "Partly downloaded" and "1 on this computer" in item.parent().text(1)
    assert item.text(6) == "Looking…"
    dlg.tree.setCurrentItem(item)
    shared.set()
    qtbot.waitUntil(lambda: item.text(6) == "MAC (working on it)", timeout=5000)
    assert "On other computers" in dlg.detail.toPlainText() and dlg.tree.currentItem() is item

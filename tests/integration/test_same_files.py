"""S02E08, 2026-12-25: the Flex handed an uncombined episode to Minty, whose capture folder is the Flex's own drive over
the network. Minty found the captures there, said it had every file, and the Flex deleted them: the only copy. A sender now
deletes only what the receiver made its own copy of (ADR 0041)."""
from __future__ import annotations

import json
import os
import shutil

import pytest

from fstk.manifest.store import ManifestStore
from fstk.ui.services import Services
from fstk.workflow.engine import Engine
from fstk.workflow.plans import intake_plan
from fstk.workspace import media_transfer
from fstk.workspace.episodes import create_from_local
from fstk.workspace.shared import SharedTree
from tests.integration.test_direct_transfer import _machine, _stack
from tests.integration.test_intake_flow import _local_folder
from tests.integration.test_shared_workspace import EP


@pytest.fixture
def flex(tmp_path):
    """The Flex with a downloaded, uncombined episode on its drive; the drive is the capture folder of Minty too."""
    shared, drive = tmp_path / "share", tmp_path / "DriveE"
    shared.mkdir()
    drive.mkdir()
    (tmp_path / "mnt").mkdir()
    (tmp_path / "mnt" / "DriveE").symlink_to(drive)
    pc = _machine(tmp_path, "FLEX", shared, downloads=drive)
    minty = _machine(tmp_path, "MINTY", shared, downloads=tmp_path / "mnt" / "DriveE")
    made = _local_folder(tmp_path / "x")
    folder = pc.downloads_dir(EP)
    shutil.move(made, folder)
    create_from_local(pc, folder, actor="a")
    Engine(pc, intake_plan(EP, download=False, job="inv", include_stack_reference=False, include_efm=False),
           actor="a").run()
    with ManifestStore(pc.episode_state_dir(EP) / "manifest").transaction(by="t", reason="downloaded, not chosen") as m:
        m.set_sources({k: v for k, v in m.doc["sources"].items() if k != "downloads_override"})
    return pc, minty, folder


def _hand_over(pc, minty):
    a, b = Services(pc), Services(minty)
    a.shared_tree().handoff(EP, to=SharedTree(minty).device, actor="a", send_media=True)
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    a.stage_media(EP)
    b.bring_media(EP)
    doc, why = b.confirm_handoff_received(EP, step="media brought over", actor="b")
    assert doc and not why
    return a, b, doc


def test_captures_found_on_the_senders_own_drive_are_not_deleted(flex):
    pc, minty, folder = flex
    before = {p.name: p.read_bytes() for p in folder.iterdir()}
    a, _b, doc = _hand_over(pc, minty)
    assert not any(r["own"] for r in doc["media"] if r["artifact"].startswith("capture:"))
    result = a.finish_handoff(EP, actor="a")
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == before
    assert any("did not make its own copy" in k and str(folder) in k for k in result["kept"])
    assert not pc.episode_state_dir(EP).exists()                     # the episode itself is Minty's now
    assert result["bytes"] < sum(map(len, before.values())) + 100_000


def test_a_receipt_of_an_older_version_is_read_the_same_way(flex):
    pc, minty, folder = flex
    a, _b, _doc = _hand_over(pc, minty)
    for path in (pc.episode_state_dir(EP) / "handoff-received.json", SharedTree(minty)._received_path(EP)):
        if path.is_file():
            old = json.loads(path.read_text())
            for r in old["media"]:
                r.pop("own", None)
            path.write_text(json.dumps(old))
    a.finish_handoff(EP, actor="a")
    assert folder.is_dir() and any(p.suffix == ".tbc" for p in folder.iterdir())


def test_captures_that_were_really_copied_still_free_the_room(flex, tmp_path):
    pc, minty, folder = flex
    away = tmp_path / "mintys-own-drive"
    away.mkdir()
    link = tmp_path / "mnt" / "DriveE"
    os.unlink(link)
    link.symlink_to(away)
    names = {p.name for p in folder.iterdir() if media_transfer.is_capture_file(p.name)}
    a, _b, doc = _hand_over(pc, minty)
    assert all(r["own"] for r in doc["media"])
    result = a.finish_handoff(EP, actor="a")
    assert not folder.exists() and result["kept"] == []
    assert names <= {p.name for p in minty.downloads_dir(EP).iterdir()}


def test_a_combined_episodes_captures_are_not_needed_and_go(flex):
    """They are listed as not needed: nobody waits for them, wherever the receiver sees them."""
    pc, minty, folder = flex
    _stack(pc)
    a, _b, _doc = _hand_over(pc, minty)
    a.finish_handoff(EP, actor="a")
    assert not folder.exists() and (minty.root("prores", EP) / "master.mkv").is_file()


def test_a_drive_that_came_back_during_the_copy_is_not_taken_for_a_copy(flex):
    """Not reachable at the takeover ("missing"), there when the files were to be copied: still the sender's own."""
    pc, minty, folder = flex
    link = minty.downloads_dir(EP).parent
    target = os.readlink(link)
    os.unlink(link)
    link.mkdir()
    a, b = Services(pc), Services(minty)
    a.shared_tree().handoff(EP, to=SharedTree(minty).device, actor="a", send_media=True)
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    link.rmdir()
    link.symlink_to(target)
    a.stage_media(EP)
    b.bring_media(EP)
    b.confirm_handoff_received(EP, step="media brought over", actor="b")
    a.finish_handoff(EP, actor="a")
    assert any(p.suffix == ".tbc" for p in folder.iterdir())


def test_a_sender_that_would_not_look_is_not_told(flex):
    """An app before CP313 deletes on the note alone, so it gets none while a file was only found, not copied."""
    pc, minty, folder = flex
    a, b = Services(pc), Services(minty)
    tree = a.shared_tree()
    tree.handoff(EP, to=SharedTree(minty).device, actor="a", send_media=True)
    status = tree.own_episode_dir(EP) / "status.json"
    doc = json.loads(status.read_text())
    del doc["handoff"]["keeps_shared"]
    status.write_text(json.dumps(doc))
    b.adopt(EP, source=tree.device, actor="b")
    a.stage_media(EP)
    b.bring_media(EP)
    sent, why = b.confirm_handoff_received(EP, step="media brought over", actor="b")
    assert sent is None and "older version of the app" in why
    assert tree.completed_handoffs() == [] and folder.is_dir()


@pytest.mark.parametrize("away", [False, True], ids=["there at the takeover", "came back during the copy"])
def test_canceling_never_deletes_what_was_only_found(flex, away):
    from fstk.workspace import handoff_cancel

    pc, minty, folder = flex
    before = {p.name for p in folder.iterdir()}
    link = minty.downloads_dir(EP).parent
    target = os.readlink(link)
    if away:
        os.unlink(link)
        link.mkdir()
    a, b = Services(pc), Services(minty)
    a.shared_tree().handoff(EP, to=SharedTree(minty).device, actor="a", send_media=True)
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    if away:
        link.rmdir()
        link.symlink_to(target)
    a.stage_media(EP)
    b.bring_media(EP)
    delete, _keep = handoff_cancel.received_files(b.shared_tree(), EP)
    assert not [p for p in delete if p.name in before]

"""ADR 0040 (owner 2026-12-24: "We need a mechanism for cancelling handoffs"): two simulated computers."""
from __future__ import annotations

import os
import time

import pytest

from fstk.core.errors import FstkError
from fstk.manifest.store import ManifestStore
from fstk.ui.services import Services
from fstk.workspace import handoff_cancel as hc
from fstk.workspace.shared import SharedTree
from tests.integration.test_auto_share import two  # noqa: F401
from tests.integration.test_direct_transfer import _apart, _stack, serving, setup  # noqa: F401
from tests.integration.test_pair_share import BOTH, P1, P2, pair, sent  # noqa: F401
from tests.integration.test_shared_workspace import EP


@pytest.fixture
def moved(serving):  # noqa: F811
    """The PC's combined episode, taken over by the Mac; nothing copied yet."""
    pc, mac, folder, _tree, _server = serving
    master = _stack(pc)
    a, b = Services(pc), Services(mac)
    a.shared_tree().handoff(EP, to=SharedTree(mac).device, actor="a", send_media=True, via="direct")
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    return a, b, master, folder


def _untouched(a, master, folder, before):
    assert master.is_file() and sorted(p.name for p in folder.iterdir()) == before
    assert a.frozen_reason(EP) is None and ManifestStore(a.profile.episode_state_dir(EP) / "manifest").exists()


def test_not_taken_over_yet_it_is_back_at_once(setup):  # noqa: F811
    pc, mac, _folder = setup
    a, b = Services(pc), Services(mac)
    a.handoff(EP, to=SharedTree(mac).device, actor="a")
    item, = b.incoming_handoffs()
    assert a.handoff_side(EP) == "out" and a.handoff_open(EP)
    assert a.cancel_handoff(EP, actor="a") == ("back", [str(EP)])
    assert a.frozen_reason(EP) is None and a.handoff_side(EP) == "" and b.incoming_handoffs() == []
    with pytest.raises(FstkError):                             # the question was still open on the other screen
        b.adopt(EP, source=item["from"], actor="b")
    assert b.cancel_requests() == []


def test_taken_over_at_the_very_moment_it_was_canceled(setup):  # noqa: F811
    """The two writes cross: the sender saw nobody, the receiver saw a standing hand-off."""
    pc, mac, _folder = setup
    a, b = Services(pc), Services(mac)
    a.handoff(EP, to=SharedTree(mac).device, actor="a")
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    SharedTree(pc).reclaim(EP, actor="a", force=True)
    (r,) = b.cancel_requests()
    assert r["taken"] == [str(EP)] and r["begun"] == ""
    b.give_back(r["episodes"], actor="b", request=r)
    assert not b.profile.episode_state_dir(EP).exists() and a.frozen_reason(EP) is None
    assert b.cancel_requests() == []


def test_the_other_computer_deletes_what_it_got_and_the_episode_carries_on_here(moved):
    a, b, master, folder = moved
    before = sorted(p.name for p in folder.iterdir())
    b.bring_media(EP)                                          # all there, and not confirmed yet
    copy = b.profile.root("prores", EP) / "master.mkv"
    part = copy.with_name("other.mkv.partial")
    part.write_bytes(b"x")
    assert copy.is_file()
    what, eps = a.cancel_handoff(EP, actor="a")
    assert what == "asked" and eps == [str(EP)]
    assert a.frozen_reason(EP) and a.pending_cancels()[0]["state"] == hc.WAITING     # frozen until it answers
    (r,) = b.cancel_requests()
    (res,) = b.give_back(r["episodes"], actor="b", request=r)
    assert res["bytes"] >= master.stat().st_size and res["kept"] == []
    assert not b.profile.episode_state_dir(EP).exists() and not copy.exists() and not part.exists()
    assert not b.profile.episode_media_dir(EP).exists()
    (c,) = a.pending_cancels()
    assert c["state"] == hc.GIVEN and a.declined_handoffs() == []       # one answer, not also "declined"
    assert a.take_back_now(EP, actor="a") == [str(EP)]
    _untouched(a, master, folder, before)
    assert a.pending_cancels() == [] and b.cancel_requests() == [] and b.incoming_handoffs() == []
    states = {p.device: p.state for p in a.presence(EP)}
    assert sorted(states.values()) == ["active", "removed"]


def test_it_can_be_handed_off_again_afterwards(moved):
    a, b, _master, _folder = moved
    a.cancel_handoff(EP, actor="a")
    (r,) = b.cancel_requests()
    b.give_back(r["episodes"], actor="b", request=r)
    a.take_back_now(EP, actor="a")
    assert hc.stays_here(a.profile, EP)
    a.handoff(EP, to=SharedTree(b.profile).device, actor="a")
    assert not hc.stays_here(a.profile, EP)                    # by hand: the person decided otherwise
    (item,) = b.incoming_handoffs()
    assert not item["blocked"]
    b.adopt(EP, source=item["from"], actor="b")
    assert a.handoff_record(EP)["taken_by"] and b.cancel_requests() == [] and a.pending_cancels() == []


def test_nothing_more_is_sent_and_nothing_here_is_deleted_once_it_is_wanted_back(moved):
    """The last file and its confirmation were under way when it was canceled: the sender keeps its copy."""
    a, b, master, _folder = moved
    b.bring_media(EP)
    a.cancel_handoff(EP, actor="a")
    tree, rec = a.shared_tree(), a.handoff_record(EP)
    assert tree.serve_lookup(EP, "stack_master", rec["direct"]["token"]) is None
    doc, why = b.confirm_handoff_received(EP, step="media brought over", actor="b")
    assert doc and not why and tree.received(EP, rec)
    assert a.completed_handoffs() == []
    with pytest.raises(FstkError, match="being canceled"):
        a.finish_handoff(EP, actor="a")
    assert master.is_file()
    (r,) = b.cancel_requests()                                 # it had not begun: it still gives it back
    b.give_back(r["episodes"], actor="b", request=r)
    a.take_back_now(EP, actor="a")
    assert master.is_file() and a.completed_handoffs() == [] and a.frozen_reason(EP) is None


def test_too_late_once_everything_is_confirmed(moved):
    a, b, _master, _folder = moved
    b.bring_media(EP)
    b.confirm_handoff_received(EP, step="media brought over", actor="b")
    with pytest.raises(FstkError, match="no longer possible"):
        a.cancel_handoff(EP, actor="a")
    assert b.handoff_side(EP) == "" and not b.handoff_open(EP)
    with pytest.raises(FstkError, match="cannot be given back"):
        b.give_back([str(EP)], actor="b")
    assert b.profile.episode_state_dir(EP).exists() and a.completed_handoffs()


def test_work_that_has_begun_there_is_not_thrown_away_from_here(moved, monkeypatch):
    a, b, _master, _folder = moved
    monkeypatch.setattr(b, "ran_here", lambda ep: True)
    a.cancel_handoff(EP, actor="a")
    (r,) = b.cancel_requests()
    assert "already started working on" in r["begun"]
    b.refuse_cancel(r, actor="b")
    assert b.cancel_requests() == []
    (c,) = a.pending_cancels()
    assert c["state"] == hc.REFUSED and "already started" in c["why"]
    assert a.pending_cancels() == [] and a.frozen_reason(EP)              # the hand-off stands as before
    assert a.shared_tree().serve_lookup(EP, "stack_master", a.handoff_record(EP)["direct"]["token"])
    a.cancel_handoff(EP, actor="a")                                       # asked again: a new question, a new answer
    assert len(b.cancel_requests()) == 1
    b.give_back([str(EP)], actor="b")                                     # somebody there decides to
    assert a.pending_cancels()[0]["state"] == hc.GIVEN


def test_given_back_from_there_without_being_asked(moved):
    a, b, master, folder = moved
    before = sorted(p.name for p in folder.iterdir())
    assert b.handoff_side(EP) == "in" and b.handoff_open(EP)
    b.give_back([str(EP)], actor="b")
    (d,) = a.declined_handoffs()
    assert d["gave_back"]
    a.take_back_now(EP, actor="a")
    _untouched(a, master, folder, before)


def test_taken_back_without_waiting_the_other_computer_clears_up_later(moved):
    a, b, master, folder = moved
    before = sorted(p.name for p in folder.iterdir())
    b.bring_media(EP)
    a.cancel_handoff(EP, actor="a")
    assert a.take_back_now(EP, actor="a") == [str(EP)] and a.frozen_reason(EP) is None
    (r,) = b.cancel_requests()
    b.give_back(r["episodes"], actor="b", request=r)
    assert not b.profile.episode_state_dir(EP).exists()
    _untouched(a, master, folder, before)
    assert a.declined_handoffs() == [] and a.pending_cancels() == []


def test_taken_back_while_the_other_computer_worked_on_it_both_have_it_until_somebody_decides(moved, monkeypatch):
    a, b, master, folder = moved
    before = sorted(p.name for p in folder.iterdir())
    monkeypatch.setattr(b, "ran_here", lambda ep: True)
    a.cancel_handoff(EP, actor="a")
    a.take_back_now(EP, actor="a")
    (r,) = b.cancel_requests()
    assert r["begun"] and r["taken_back"]
    b.refuse_cancel(r, actor="b")
    assert b.cancel_requests() == [] and b.profile.episode_state_dir(EP).exists()
    assert b.handoff_side(EP) == "in"
    b.give_back([str(EP)], actor="b")
    assert not b.profile.episode_state_dir(EP).exists()
    _untouched(a, master, folder, before)


def test_nothing_is_deleted_when_the_sender_no_longer_has_it(moved):
    a, b, _master, _folder = moved
    b.bring_media(EP)
    a.cancel_handoff(EP, actor="a")
    a.take_back_now(EP, actor="a")
    (r,) = b.cancel_requests()
    a.remove_episode(EP, {"project", "files"}, actor="a")                 # the only copy is on the Mac now
    with pytest.raises(FstkError, match="nothing was deleted"):
        b.give_back(r["episodes"], actor="b", request=r)
    assert (b.profile.root("prores", EP) / "master.mkv").is_file() and b.profile.episode_state_dir(EP).exists()


def test_what_was_there_before_and_what_both_share_is_kept(moved, monkeypatch):
    a, b, _master, folder = moved
    before = sorted(p.name for p in folder.iterdir())
    media = b.profile.episode_media_dir(EP)
    old = media / "out" / "an earlier finished file.mkv"
    old.parent.mkdir(parents=True)
    old.write_bytes(b"old")
    os.utime(old, (time.time() - 86400,) * 2)
    b.bring_media(EP)
    made = media / "work" / "half-done.mkv"
    made.parent.mkdir(parents=True, exist_ok=True)
    made.write_bytes(b"new")
    shared = [r for r in hc._read(b.profile.episode_state_dir(EP) / "adopted.json")["media"] if r.get("capture")]
    assert shared and all(r["status"] != "missing" for r in shared)       # this machine reads the PC's own captures
    (res,) = b.give_back([str(EP)], actor="b")
    assert old.is_file() and not made.exists() and str(old) in res["kept"]
    assert sorted(p.name for p in folder.iterdir()) == before


def test_the_senders_own_file_is_never_deleted_even_if_it_looked_missing(moved):
    """A shared disk that was away at the takeover: its files were "missing", and are the sender's own."""
    from fstk.core.fsio import atomic_write_json

    a, b, master, _folder = moved
    marker = b.profile.episode_state_dir(EP) / "adopted.json"
    doc = hc._read(marker)
    row = next(r for r in doc["media"] if r["artifact"] == "stack_master")
    tree = b.shared_tree()
    row.update(local_path=str(master), reachable="{volume:x}/master.mkv")
    atomic_write_json(marker, doc)
    tree.pmap.decode_path = lambda p: str(master)
    delete, _keep = hc.received_files(tree, EP)
    assert master not in delete


def test_received_captures_go_from_the_download_folder(serving, monkeypatch):  # noqa: F811
    pc, mac, folder, _tree, _server = serving
    _apart(monkeypatch, mac)
    a, b = Services(pc), Services(mac)
    a.shared_tree().handoff(EP, to=SharedTree(mac).device, actor="a", send_media=True, via="direct")
    b.adopt(EP, source=SharedTree(pc).device, actor="b")
    b.bring_media(EP)
    home = mac.downloads_dir(EP)
    assert any(home.iterdir())
    n = len(list(folder.iterdir()))
    a.cancel_handoff(EP, actor="a")
    (r,) = b.cancel_requests()
    b.give_back(r["episodes"], actor="b", request=r)
    assert not home.exists() and len(list(folder.iterdir())) == n


# ------------------------------------------------------------------ sent by the app itself, and the windows
def _send(a):
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "stack-render")
    a.look()
    assert a.services.handoff_record(EP)


def test_kept_here_before_it_is_handed_over(two):  # noqa: F811
    a, _b = two
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "stack-render") and a.auto.going(str(EP))
    assert a.auto.keep(str(EP)) == [str(EP)] and a.auto.gate(str(EP)) == ""
    a.look()
    assert a.services.handoff_record(EP) is None and a.queue_runner.store.items
    offer, why = a.services.auto_share_offer(EP, just_combined=True)
    assert offer is None and "not sent by itself again" in why[0]


def test_both_windows_from_the_click_to_the_queue(two, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow
    from fstk.ui.handoff_cancel import HandoffCancel

    a, b = two
    _send(a)
    wa, wb = MainWindow(a.services, actor="a"), MainWindow(b.services, actor="b")
    qtbot.addWidget(wa)
    qtbot.addWidget(wb)
    asked = []
    monkeypatch.setattr(HandoffCancel, "_sure", lambda self, text, info, button: asked.append((text, info)) or True)
    requeued = []
    monkeypatch.setattr(wa, "_queue_next_run", requeued.append)
    monkeypatch.setattr(wb, "move_media", lambda *a, **k: None)              # the copy never gets anywhere
    wb._incoming_loaded(b.services.incoming_handoffs())
    assert b.services.was_adopted(EP)
    wa.select_episode(str(EP))
    wb.select_episode(str(EP))
    assert wa.cancel_handoff_action.isEnabled() and wb.cancel_handoff_action.isEnabled()
    wa.cancel_handoff_action.trigger()
    assert "Cancel the hand-off of" in asked[0][0] and "asked to stop and to delete" in asked[0][1]
    assert "waiting for MAC" in wa.banner.text()
    wb.handoff_cancel.requested(b.services.cancel_requests())
    qtbot.waitUntil(lambda: not b.services.profile.episode_state_dir(EP).exists(), timeout=10000)
    qtbot.waitUntil(lambda: "went back to PC" in wb.banner.text(), timeout=10000)
    assert not wb._queue_after_bring and str(EP) not in [wb._canonical(wb.episodes.item(i)) for i in range(wb.episodes.count())]
    wa.handoff_cancel.answered(a.services.pending_cancels())
    assert requeued == [str(EP)] and a.services.frozen_reason(EP) is None
    assert "canceled" in wa.banner.text() and "in the queue here again" in wa.banner.text()
    assert not wa.cancel_handoff_action.isEnabled()
    wa.handoff_cancel.answered([{"episodes": [str(EP)], "to": "MAC-1", "auto": True, "state": "given", "why": "",
                                 "age_s": 1, "reachable": True}])            # the same answer read twice: nothing more
    assert requeued == [str(EP)]


def test_a_copy_under_way_is_stopped_before_its_files_go(two, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    a, b = two
    _send(a)
    w = MainWindow(b.services, actor="b")
    qtbot.addWidget(w)
    monkeypatch.setattr(w, "transfers_here", lambda: [])                     # closing asks nothing if this test fails
    order = []

    def bring(_ep, *, progress=None, cancel=None):
        order.append("copying")
        assert cancel.wait(10)
        time.sleep(0.3)
        order.append("stopped")
        raise FstkError("stopped by the person")

    monkeypatch.setattr(b.services, "bring_media", bring)
    real = b.services.give_back
    monkeypatch.setattr(b.services, "give_back", lambda *a, **k: order.append("deleting") or real(*a, **k))
    w._incoming_loaded(b.services.incoming_handoffs())
    qtbot.waitUntil(lambda: order == ["copying"], timeout=5000)
    a.services.cancel_handoff(EP, actor="a")
    w.handoff_cancel.requested(b.services.cancel_requests())
    w.handoff_cancel.requested(b.services.cancel_requests())                 # looked at again meanwhile
    qtbot.waitUntil(lambda: "went back to" in w.banner.text(), timeout=10000)
    assert order == ["copying", "stopped", "deleting"]
    w._retry_brings()
    assert not w._media_jobs


def test_the_menu_knows_an_episode_that_is_about_to_go(two, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    a, _b = two
    w = MainWindow(a.services, actor="a")
    qtbot.addWidget(w)
    w.queue_runner.store.add(str(EP), "delivery")
    w.select_episode(str(EP))
    assert not w.cancel_handoff_action.isEnabled()
    assert w.auto_share.decide(str(EP), "stack-render")
    w.episode_menu.aboutToShow.emit()
    assert w.cancel_handoff_action.isEnabled()
    monkeypatch.setattr(w.handoff_cancel, "_sure", lambda *a: True)
    w.cancel_handoff_action.trigger()
    assert w.auto_share.going(str(EP)) is None and "stays on this computer" in w.banner.text()


def test_no_answer_offers_not_to_wait(two, qtbot, monkeypatch):  # noqa: F811
    from fstk.ui.app import MainWindow

    a, b = two
    _send(a)
    b.auto.incoming(*b.services.incoming_handoffs())
    w = MainWindow(a.services, actor="a")
    qtbot.addWidget(w)
    a.services.cancel_handoff(EP, actor="a")
    (c,) = a.services.pending_cancels()
    w.handoff_cancel.answered([{**c, "reachable": True}])
    assert "has not answered" not in w.banner.text() and not w.banner.slots
    w.handoff_cancel.answered([{**c, "age_s": 90}])
    assert "has not answered" in w.banner.text() and len(w.banner.slots) == 1
    monkeypatch.setattr(w.handoff_cancel, "_sure", lambda *a: True)
    monkeypatch.setattr(w, "_queue_next_run", lambda ep: None)
    w.banner.slots[0]()
    assert a.services.frozen_reason(EP) is None


def test_the_banners_button_survives_new_figures(qtbot):
    from fstk.ui.app import Banner

    b, hits = Banner(), []
    qtbot.addWidget(b)
    b.show_message("10%", "info", [("Stop", lambda: hits.append(1))])
    button = b.buttons.itemAt(0).widget()
    b.show_message("20%", "info", [("Stop", lambda: hits.append(2))])
    assert b.buttons.itemAt(0).widget() is button and b.text() == "20%"
    button.click()
    assert hits == [2]
    b.show_message("done", "good")
    assert b.buttons.count() == 0


# ------------------------------------------------------------------ both parts of a two-part story
def test_both_parts_come_back_together(pair):  # noqa: F811
    sent(pair)
    a, b = pair.a.services, pair.b.services
    pair.b.auto.incoming(b.incoming_handoffs()[0], b.incoming_handoffs())
    assert all(b.was_adopted(p) for p in BOTH)
    assert a.cancel_handoff(P2, actor="a") == ("asked", BOTH)
    (r,) = b.cancel_requests()
    assert sorted(r["episodes"]) == sorted(BOTH)
    b.give_back(r["episodes"], actor="b", request=r)
    (c,) = a.pending_cancels()
    assert c["state"] == hc.GIVEN and c["episodes"] == BOTH
    assert a.take_back_now(P1, actor="a") == BOTH
    assert not any(a.frozen_reason(p) for p in BOTH) and pair.dvd.is_file()
    assert "not sent by itself again" in a.auto_share_offer(P1)[1][0]


def test_a_part_still_on_its_way_is_not_taken_any_more(pair, monkeypatch):  # noqa: F811
    sent(pair)
    a, b = pair.a.services, pair.b.services
    item = next(i for i in b.incoming_handoffs() if i["episode"] == str(P1))
    b.adopt(P1, source=item["from"], actor="b")
    a.cancel_handoff(P1, actor="a")
    assert b.incoming_handoffs() == []
    (r,) = b.cancel_requests()
    assert r["taken"] == [str(P1)] and sorted(r["episodes"]) == sorted(BOTH)
    b.give_back(r["episodes"], actor="b", request=r)
    assert a.pending_cancels()[0]["state"] == hc.GIVEN


def test_one_part_begun_there_keeps_both(pair, monkeypatch):  # noqa: F811
    sent(pair)
    a, b = pair.a.services, pair.b.services
    pair.b.auto.incoming(b.incoming_handoffs()[0], b.incoming_handoffs())
    monkeypatch.setattr(b, "ran_here", lambda ep: str(ep) == str(P1))
    a.cancel_handoff(P2, actor="a")
    (r,) = b.cancel_requests()
    assert r["begun"]
    b.refuse_cancel(r, actor="b")
    assert a.pending_cancels()[0]["state"] == hc.REFUSED and all(a.frozen_reason(p) for p in BOTH)

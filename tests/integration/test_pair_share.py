"""ADR 0038 (owner 2026-12-24): the two parts of a two-part episode go to a faster computer together, or not at all."""
from __future__ import annotations

import contextlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from fstk.config.profile import SCHEMA, Profile
from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.stages.alignment import part_one_end
from fstk.ui.services import Services
from fstk.workflow.queue import QUEUED, QueueRunner
from fstk.workspace import auto_share, direct
from fstk.workspace.dvdcopy import same_dvd
from fstk.workspace.episodes import create_from_local, store_for
from fstk.workspace.machines import Job
from fstk.workspace.shared import SharedTree, still_missing
from tests.integration.test_auto_share import STAGES, H, Window, status
from tests.integration.test_intake_flow import _local_folder

P1, P2 = EpisodeId.parse("VOY:S01E01"), EpisodeId.parse("VOY:S01E02")
BOTH = [str(P1), str(P2)]
GROUP = "pair:" + "+".join(BOTH)
LEFT = ["cadence-evidence", "dvd-alignment", "video-trim", "video-quality", "encode-final", "remux"]


def machine(tmp_path, name, shared):
    base = tmp_path / name
    (base / "cfg").mkdir(parents=True)
    return Profile.from_dict({"schema": SCHEMA, "machine": name, "os": "linux", "data_root": str(base / "data"),
                              "media_root": str(base / "media"), "shared_root": str(shared),
                              "sources": {"downloads_root": str(base / "dl")},
                              "limits": {"min_free_gb": 0.001}}, path=base / "cfg" / "machine.json")


def combine(prof, ep):
    master = prof.root("prores", ep) / "master.mkv"
    master.parent.mkdir(parents=True, exist_ok=True)
    master.write_bytes(bytes(range(256)) * 800)
    with store_for(prof, ep).transaction(by="t", reason="combined") as m:
        m.set_artifact("stack_master", root="prores", name="master.mkv")
        m.set("stack.frames", 100, by="t")


class Both:
    """Two computers, and Caretaker on the slower one: captures of both parts prepared, both deliveries queued."""

    def __init__(self, tmp_path, monkeypatch):
        shared = tmp_path / "share"
        shared.mkdir()
        self.slow, self.fast = machine(tmp_path, "FLEX", shared), machine(tmp_path, "MAC", shared)
        self.dvd = tmp_path / "Caretaker.mkv"
        self.dvd.write_bytes(b"dvd " * 5000)
        for n, ep in enumerate((P1, P2), start=1):
            create_from_local(self.slow, _local_folder(tmp_path / "disk", code=f"S01E0{n}"), actor="a")
            with store_for(self.slow, ep).transaction(by="t", reason="linked") as m:
                m.doc["sources"]["pair"] = {"parts": BOTH, "part": n, "title": "Caretaker"}
                m.set("stack.reference", "L1", by="t")
                m.set("audio.capture", "L1", by="t")
                m.set_artifact("dvd", path=str(self.dvd))
        for prof, seconds in ((self.slow, 2 * H), (self.fast, H)):
            prof.data_root.mkdir(parents=True, exist_ok=True)
            (prof.data_root / "timings.json").write_text(json.dumps({
                "schema": "fstk-timings-v1", "stages": {s: [seconds] for s in LEFT}, "rates": {"direct": [100e6]}}))
        self.left = {ep: ["stack-render", *LEFT] for ep in BOTH}
        left = self.left
        monkeypatch.setattr(Services, "remaining_stages", lambda s, ep: ("delivery", list(left[str(ep)])))
        monkeypatch.setattr(Services, "_delivery_writes", lambda s, m, combined=True, left=None: [
            *([] if combined else [("stack-render", "prores", 0.02)]), ("encode", "work", 0.01), ("remux", "out", 0.01)])
        monkeypatch.setattr("fstk.workspace.media_transfer.capture_files", lambda prof, ep, src: [
            (f"capture:L1:{p.suffix[1:]}", p.name, p) for p in sorted((tmp_path / "disk").glob(f"* {ep.code} rip/*L1*"))]
            if prof is self.slow else [])
        self.a, self.b = Window(self.slow, "a"), Window(self.fast, "b")
        monkeypatch.setattr(self.a.services, "start_media_server", lambda: {"port": 1})
        for w in (self.a, self.b):
            w.services.save_app_prefs({"auto_share_captures": False})
            w.publish_machine_status()
        store = self.a.queue_runner.store
        store.pair_resolver = self.a.services.pair_parts
        store.add(str(P1), "delivery")
        assert [i.group for i in store.items] == [GROUP] * 2
        self.one, self.two = store.items

    def passed(self, ep):
        """The combine of this part has just passed: what its run asks then."""
        combine(self.slow, ep)
        out = self.a.auto.decide(str(ep), "stack-render")
        self.left[str(ep)] = list(LEFT)
        return out


@pytest.fixture
def pair(tmp_path, monkeypatch):
    return Both(tmp_path, monkeypatch)


def sent(pair):
    """Both combined and handed over, as in the first test."""
    pair.one.status = "running"
    assert pair.passed(P1)
    pair.one.status, pair.two.status = QUEUED, "running"
    assert pair.passed(P2)
    pair.two.status = QUEUED
    pair.a.look()
    assert pair.a.services.handoff_record(P1) and pair.a.services.handoff_record(P2)


# ------------------------------------------------------------------ the DVD both parts read
def test_the_same_dvd_is_known_wherever_each_parts_copy_is(tmp_path, pair):
    """A hand-off can bring the DVD into each part's own folder. Part II must still start where Part I ends."""
    from types import SimpleNamespace

    prof = pair.slow
    act = {"start_frame": 900, "end_frame": 80000, "knots": [900.0, 80000.0], "values": [-1500.0, -1400.0],
           "samples": 5000, "residual_rms": 0.4}
    with store_for(prof, P1).transaction(by="t", reason="aligned") as m:
        m.set("video.dvd_alignment", {"acts": [act], "decision": "AUTO-ACCEPTED"}, by="t")
    ctx = SimpleNamespace(profile=prof)

    def point(ep, name, data=None):
        path = tmp_path / ep.slug / name
        path.parent.mkdir(exist_ok=True)
        if data is not None:
            path.write_bytes(data)
        with store_for(prof, ep).transaction(by="t", reason="brought") as m:
            m.set_artifact("dvd", path=str(path))

    def start():
        return part_one_end(ctx, store_for(prof, P2).load())[0]

    same = pair.dvd.read_bytes()
    point(P1, "Caretaker.mkv", same)
    point(P2, "Caretaker.mkv", same)
    assert start() == 80000 - 1400                                  # two folders, one file
    point(P2, "Caretaker.mkv", b"x" + same[1:])
    assert start() == 0                                             # same name and size, another file
    point(P1, "gone/Caretaker.mkv")
    assert start() == 80000 - 1400                                  # Part I's is deleted: the name decides
    point(P1, "Caretaker part 1.mkv")
    assert start() == 0
    assert not same_dvd(store_for(prof, P2).load(), SimpleNamespace(doc={}, artifact=lambda k: None))


# ------------------------------------------------------------------ the decision
def test_a_computer_with_an_older_version_is_not_offered_two_parts():
    """It would take Part I and then refuse Part II, because it is busy with Part I."""
    me, mac = status("Flex", mine=True, hours=(2, 3, 5)), status("Mac", hours=(1, 1, 1))
    kw = dict(nbytes=70 * 2**30, need_gib=250.0, parts=("VOY:S01E01", "VOY:S01E02"))
    offer, why = auto_share.choose([me, mac], "VOY:S01E01", STAGES * 2, **kw)
    assert offer is None and "older version" in why[0]
    mac.auto_share_pairs = True
    offer, _ = auto_share.choose([me, mac], "VOY:S01E01", STAGES * 2, **kw)
    assert offer.episodes == ("VOY:S01E01", "VOY:S01E02") and offer.here_s == pytest.approx(2 * (8.2 * H + 60))
    assert "VOY:S01E01 and VOY:S01E02: both go to Mac" in offer.text()


def test_the_figures_count_both_parts_and_the_dvd_once(pair):
    combine(pair.slow, P1)
    offer, why = pair.a.services.auto_share_offer(P1, just_combined=True)
    assert offer.combine_first == str(P2), why
    assert offer.nbytes == 204800 + 20000 + int(0.02 * 2**30)       # Part II's combined picture is still to come
    combine(pair.slow, P2)
    pair.left[str(P1)] = list(LEFT)
    offer, _ = pair.a.services.auto_share_offer(P2, just_combined=True)
    assert offer.episodes == tuple(BOTH) and not offer.combine_first and offer.nbytes == 2 * 204800 + 20000
    assert offer.need_gib == pytest.approx(0.1, abs=0.05)
    assert offer.there_s == 2 * len(LEFT) * H and offer.here_s == 4 * len(LEFT) * H


@pytest.mark.parametrize("what, said", [
    ("review", "a review of Part II (VOY:S01E02) is still open"),
    ("kept", "keep the captures of Part II"),
    ("elsewhere", "Part II (VOY:S01E02) is not on this computer"),
    ("past", "Part I (VOY:S01E01) is already past combining"),
    ("uncombined", "the captures of Part I (VOY:S01E01) are not combined yet"),
    ("sound", "the disc sound of Part II (VOY:S01E02) is not chosen yet"),
    ("came", "Part II (VOY:S01E02) is combined already"),
])
def test_why_a_two_part_episode_stays(pair, monkeypatch, what, said):
    from types import SimpleNamespace

    from fstk.workspace.capture_release import defer

    svc = pair.a.services
    if what != "uncombined":
        combine(pair.slow, P1)
        pair.left[str(P1)] = list(LEFT)
    if what == "review":
        monkeypatch.setattr(svc, "pending_reviews", lambda ep: [SimpleNamespace(after=False)] if ep == P2 else [])
    elif what == "kept":
        defer(svc.workspace(P2).state_dir, actor="a")
    elif what == "elsewhere":
        SharedTree(pair.slow).handoff(P2, to=SharedTree(pair.fast).device, actor="a")
    elif what == "sound":
        with store_for(pair.slow, P2).transaction(by="t", reason="not chosen") as m:
            m.unset("audio.capture", by="t", reason="not chosen")
    elif what == "past":
        pair.left[str(P1)] = LEFT[1:]
    elif what == "came":
        combine(pair.slow, P2)                                      # its record says so, its run here does not
    for ep in (P1, P2):
        if what != "elsewhere" or ep == P1:
            assert said in svc.auto_share_offer(ep)[1][0]


def test_with_captures_a_two_part_episode_is_never_sent(pair):
    for w in (pair.a, pair.b):
        w.services.save_app_prefs({"auto_share_captures": True})
        w.publish_machine_status()
    assert "not combined yet" in pair.a.services.auto_share_offer(P1)[1][0]


# ------------------------------------------------------------------ the order here, and both going
def test_part_two_is_combined_next_and_both_go_as_one(pair):
    a, b, store = pair.a, pair.b, pair.a.queue_runner.store
    assert [i.episode for i in store.eligible(set())] == [str(P1)]
    pair.one.status = "running"
    assert pair.passed(P1) is True, a.said                          # it stops after combining
    assert [i.episode for i in store.eligible({str(P1), GROUP})] == []
    pair.one.status = QUEUED
    assert [i.episode for i in store.eligible(set())] == BOTH and store.holder(pair.two) is None
    assert a.auto.gate(str(P1)) == "waits while VOY:S01E02 is combined: then both parts go to MAC"
    assert a.auto.gate(str(P2)) == ""
    a.look()
    assert a.services.handoff_record(P1) is None                    # nothing goes yet
    pair.two.status = "running"
    assert pair.passed(P2) is True and store.ahead == set()
    a.look()
    assert a.services.handoff_record(P1) is None                    # Part II's run has not ended yet
    pair.two.status = QUEUED
    assert a.auto.gate(str(P1)) == a.auto.gate(str(P2)) == "goes to MAC, which finishes it sooner"
    a.look()
    one, two = a.services.handoff_record(P1), a.services.handoff_record(P2)
    assert one["together"] == two["together"] and one["together"]["parts"] == BOTH and one["auto"] == two["auto"]
    assert store.items == []
    offers = b.services.incoming_handoffs()
    assert b.auto.incoming(offers[0], offers[:1]) is False and not b.taken    # the other part is not there yet
    b.jobs = ([], [])
    assert all(b.auto.incoming(o, offers) for o in offers)
    assert [ep for ep, _ in b.taken] == BOTH                        # once each, Part I first
    assert a.services.auto_handoffs() == []


def test_nobody_after_all_part_one_goes_on_and_part_two_waits_again(pair):
    a, b, store = pair.a, pair.b, pair.a.queue_runner.store
    pair.one.status = "running"
    assert pair.passed(P1)
    pair.one.status, pair.two.status = QUEUED, "running"
    b.jobs = ([Job("DS9:S02E07", "delivery", "encode")], [])        # it got other work meanwhile
    b.publish_machine_status()
    assert pair.passed(P2) is True                                  # it stops all the same: Part I comes first
    pair.two.status = QUEUED
    assert a.auto.gate(str(P1)) == ""
    assert [i.episode for i in store.eligible(set())] == [str(P1)]
    a.look()
    assert a.services.handoff_record(P1) is None


@pytest.mark.parametrize("how", ["failed", "removed", "setting"])
def test_a_part_two_that_is_not_combined_after_all_lets_part_one_go_on(pair, how):
    a, store = pair.a, pair.a.queue_runner.store
    pair.one.status = "running"
    assert pair.passed(P1)
    pair.one.status = QUEUED
    assert a.auto.gate(str(P1)).startswith("waits while")
    if how == "failed":
        pair.two.status = "failed"
    elif how == "removed":
        store.remove(pair.two.id)
    else:
        a.services.save_app_prefs({"auto_share": False})
    a.auto._looked[str(P1)] = 1e12                                  # (no fresh look in this test)
    assert a.auto.gate(str(P1)) == "" and store.ahead == set()
    assert store.eligible(set())[0].episode == str(P1)


def test_part_one_does_not_wait_for_a_part_two_nobody_asked_for(pair):
    a, store = pair.a, pair.a.queue_runner.store
    pair.one.status = "running"
    store.add_plan(str(P2), "x.json", "intake-voy-s01e02-1")        # still being prepared
    assert pair.passed(P1) is False
    store.drop_episode(str(P2))
    assert a.auto.decide(str(P1), "stack-render") is False and store.ahead == set()


def test_combined_already_the_look_before_the_run_keeps_part_one_from_going_on(pair, qtbot):
    """After an update of the app the plan is forgotten: Part I is asked about again before it starts."""
    a = pair.a
    a.auto._bell._answer = lambda: None
    combine(pair.slow, P1)
    pair.left[str(P1)] = list(LEFT)
    a.services.dvd_unset = lambda ep: False
    assert a.auto.gate(str(P1)).startswith("looking whether")
    qtbot.waitUntil(lambda: a.auto.gate(str(P1)).startswith("waits while VOY:S01E02 is combined"), timeout=5000)


# ------------------------------------------------------------------ both or neither
def test_refused_both_come_back_and_go_on_in_order(pair):
    a, b = pair.a, pair.b
    sent(pair)
    b.jobs = ([Job("DS9:S02E07", "delivery", "encode")], [])
    offers = b.services.incoming_handoffs()
    assert all(b.auto.incoming(o, offers) for o in offers) and not b.taken
    assert len([s for s in b.said if "did not take VOY:S01E01 and VOY:S01E02" in s]) == 1
    declined = a.services.declined_handoffs()
    assert [d["episode"] for d in declined] == BOTH
    a.auto.take_back(declined[0]["episode"], declined[0]["why"])
    assert a.requeued == BOTH and a.services.handoff_record(P1) is a.services.handoff_record(P2) is None


def test_not_answered_both_are_taken_back_once(pair, monkeypatch):
    a = pair.a
    sent(pair)
    real = a.services.handoff_record

    def later(ep):
        rec = real(ep)
        return rec and {**rec, "utc": (datetime.now(UTC) - timedelta(minutes=9)).isoformat()}

    monkeypatch.setattr(a.services, "handoff_record", later)
    a.look()
    assert a.requeued == BOTH and real(P1) is None and real(P2) is None


def test_when_one_cannot_be_taken_over_neither_is(pair):
    a, b = pair.a, pair.b
    sent(pair)
    rec = a.services.handoff_record(P2)
    (broken,) = [p for p in pair.slow.shared_root.rglob("files.json") if p.parent.name == rec["snapshot"]]
    good = broken.read_text()
    broken.write_text(good.replace('"bytes"', '"bytes" ', 1).replace("1", "2", 1))
    offers = b.services.incoming_handoffs()
    assert not any(b.auto.incoming(o, offers) for o in offers) and not b.taken
    assert not store_for(pair.fast, P1).exists()
    broken.write_text(good)
    assert all(b.auto.incoming(o, offers) for o in offers) and [ep for ep, _ in b.taken] == BOTH


def test_a_part_two_that_fails_after_part_one_was_taken_follows_and_is_not_taken_back(pair, monkeypatch):
    a, b = pair.a, pair.b
    sent(pair)
    real, tries = b.services.adopt, []

    def adopt(episode, **kw):
        tries.append(str(episode))
        if tries == BOTH:
            raise FstkError("the shared folder did not answer")
        return real(episode, **kw)

    monkeypatch.setattr(b.services, "adopt", adopt)
    offers = b.services.incoming_handoffs()
    assert b.auto.incoming(offers[0], offers) is True and [ep for ep, _ in b.taken] == [str(P1)]
    assert a.services.auto_handoffs() == []                         # the sender waits, however long it takes
    with pytest.raises(FstkError, match="already adopted"):
        a.services.reclaim(P2, actor="a")
    (late,) = b.services.incoming_handoffs()
    late["handoff"]["utc"] = offers[1]["handoff"]["utc"]
    b.jobs = ([Job(str(P1), "receiving", "copying")], [])
    assert b.auto.incoming(late, [late]) is True and [ep for ep, _ in b.taken] == BOTH


def test_when_only_one_can_be_handed_over_neither_is(pair, monkeypatch):
    svc = pair.a.services
    real = svc.handoff

    def handoff(ep, **kw):
        if ep == P2:
            raise FstkError("no room for the note")
        return real(ep, **kw)

    monkeypatch.setattr(svc, "handoff", handoff)
    with pytest.raises(FstkError, match="no room"):
        svc.handoff_both(BOTH, to=SharedTree(pair.fast).device, actor="a")
    assert svc.handoff_record(P1) is None and len(pair.a.queue_runner.store.items) == 2


# ------------------------------------------------------------------ the files
def test_nothing_starts_or_is_deleted_until_every_file_of_both_is_there(pair, monkeypatch):
    a, b, tree = pair.a, pair.b, SharedTree(pair.slow)
    server = direct.MediaServer(tree.serve_lookup, device=tree.device, port=0, bind="127.0.0.1", receive=tree.accept_receipt)
    server.start()
    try:
        doc = direct.publish_address(tree.own_device_dir(), device=tree.device, port=server.port)
        (tree.own_device_dir() / direct.ADDRESS_FILE).write_text(json.dumps({**doc, "hosts": ["127.0.0.1"]}))
        for ep in (P1, P2):                                         # the DVD is on a drive of the sender's own
            with contextlib.suppress(FileExistsError):
                (pair.slow.root("work", ep) / "dvd").mkdir(parents=True)
            copy = pair.slow.root("work", ep) / "dvd" / pair.dvd.name
            copy.write_bytes(pair.dvd.read_bytes())
            with store_for(pair.slow, ep).transaction(by="t", reason="DVD copied") as m:
                m.set_artifact("dvd", path=str(copy))
                m.doc["sources"]["dvd_copy"] = {"original": str(pair.dvd), "state": "here", "path": str(copy),
                                                "bytes": 20000, "sha256": "x"}
        sent(pair)
        offers = b.services.incoming_handoffs()
        assert all(b.auto.incoming(o, offers) for o in offers)
        svc = b.services
        assert "come over from" in svc.media_coming(P1)
        assert still_missing(svc.bring_media(P1)["media"]) == []
        assert svc.media_coming(P1).startswith("waiting for VOY:S01E02 to come over too")
        assert svc.confirm_handoff_received(P1, step="media brought over", actor="b")[0]
        assert a.services.completed_handoffs() == []                # Part I is there, Part II is not: nothing is deleted
        fetched = []
        real = direct.Remote.fetch
        monkeypatch.setattr(direct.Remote, "fetch", lambda self, key, *r, **kw: fetched.append(key) or real(self, key, *r, **kw))
        rows = {r["artifact"]: r for r in svc.bring_media(P2)["media"]}
        assert rows["dvd"]["status"] == "present" and fetched == ["stack_master"]     # the DVD is copied once
        assert svc.media_coming(P1) == svc.media_coming(P2) == ""
        one, two = (store_for(pair.fast, ep).load() for ep in (P1, P2))
        assert one.artifact("dvd")["path"] != two.artifact("dvd")["path"] and same_dvd(one, two)
        assert svc.confirm_handoff_received(P2, step="media brought over", actor="b")[0]
        assert [d["episode"] for d in a.services.completed_handoffs()] == BOTH
        for ep in (P1, P2):
            assert a.services.finish_handoff(ep, actor="a")["to"] == "MAC"
        assert not store_for(pair.slow, P1).exists() and not store_for(pair.slow, P2).exists()
        assert pair.dvd.is_file() and pair.fast.root("prores", P2).joinpath("master.mkv").is_file()
    finally:
        server.stop()


def test_there_part_one_is_queued_before_part_two_whichever_arrived_first(pair):
    store = pair.b.queue_runner.store
    store.pair_resolver = lambda ep: BOTH if ep in BOTH else None
    two, _ = store.add_plan(str(P2), "b.json", "delivery-voy-s01e02-1")
    other, _ = store.add_plan("DS9:S02E07", "c.json", "delivery-ds9-s02e07-1")
    one, _ = store.add_plan(str(P1), "a.json", "delivery-voy-s01e01-1")
    assert store.items == [one, two, other] and store.eligible(set()) == [one, other]


# ------------------------------------------------------------------ by hand
@pytest.mark.gui
def test_the_hand_off_window_offers_both_parts(pair, qtbot):
    from fstk.ui.machines_view import HandoffDialog
    from fstk.workspace import machines as mc

    assert pair.a.services.together(P2) == BOTH
    now = datetime.now(UTC).isoformat()
    mac = mc.MachineStatus("MAC-1", "Mac", updated_utc=now)
    rows = [(mac, mc.estimate(["encode-final"], {"encode-final": 3600}))]
    twice = [(mac, mc.estimate(["encode-final"] * 2, {"encode-final": 3600}))]
    dlg = HandoffDialog(str(P2), "delivery", rows, media_gib=35.0, both=(BOTH, twice, 70.0))
    qtbot.addWidget(dlg)
    assert dlg.both_parts.isChecked() and "VOY:S01E01 and VOY:S01E02" in dlg.question.text()
    assert dlg.tree.topLevelItem(0).text(3) == "about 2 h" and "70.0 GiB" in dlg.send_media.text()
    dlg.tree.topLevelItem(0).setSelected(True)
    dlg.both_parts.setChecked(False)
    assert dlg.tree.topLevelItem(0).text(3) == "about 1 h" and "35.0 GiB" in dlg.send_media.text()
    assert dlg.chosen == "MAC-1" and not dlg.only_one.isHidden()
    alone = HandoffDialog("DS9:S02E05", "delivery", rows)
    qtbot.addWidget(alone)
    assert alone.both_parts.isHidden() and alone.only_one.isHidden()


@pytest.mark.gui
@pytest.mark.parametrize("answer", ["accept", "decline"])
def test_by_hand_the_other_computer_is_asked_once_for_both(pair, qtbot, monkeypatch, answer):
    from fstk.ui.app import MainWindow

    a, b = pair.a.services, pair.b.services
    w = MainWindow(pair.b.services, actor="b")
    qtbot.addWidget(w)
    asked = []
    monkeypatch.setattr(w, "_handoff_choice_incoming", lambda item, other=None: asked.append((item, other)) or answer)
    monkeypatch.setattr(w, "move_media", lambda *args, **kw: None)
    a.handoff_both(BOTH, to=SharedTree(pair.fast).device, actor="a", send_media=True, via="direct")
    offers = b.incoming_handoffs()
    w._incoming_loaded(offers[:1])
    assert not asked                                                # the other part has not shown up yet
    w._incoming_loaded(offers)
    w._incoming_loaded(offers)
    assert [(i["episode"], o["episode"]) for i, o in asked] == [tuple(BOTH)]
    if answer == "accept":
        assert all(a.handoff_record(p)["taken_by"] for p in BOTH) and w._queue_after_bring == set(BOTH)
    else:
        assert [d["episode"] for d in a.declined_handoffs()] == BOTH
        assert a.reclaim(P2, actor="a") == BOTH


def test_the_queue_lets_part_two_run_ahead_and_then_in_order_again(tmp_path):
    from fstk.workflow.queue import QueueStore

    store = QueueStore(tmp_path / "queue.json")
    store.pair_resolver = lambda ep: BOTH
    store.add(str(P1), "delivery")
    runner = QueueRunner(store, planner=lambda e, k: None, engine_factory=lambda *a: None)
    assert store.eligible(set()) == [store.items[0]] and store.holder(store.items[1]) is store.items[0]
    runner.store.ahead.add(str(P2))
    assert store.eligible(set()) == store.items
    store.ahead.clear()
    assert store.eligible(set()) == [store.items[0]] and store.items[1].status == "held"

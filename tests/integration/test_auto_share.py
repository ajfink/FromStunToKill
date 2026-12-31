"""ADR 0036 (owner 2026-12-24, S4): a combined episode goes to a faster, free computer by itself, and is taken there."""
from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

import pytest

from fstk.ui.auto_share import AutoShare
from fstk.ui.services import Services
from fstk.workflow.queue import QueueRunner
from fstk.workspace import auto_share, machines
from fstk.workspace.machines import Job, MachineStatus
from fstk.workspace.shared import SharedTree
from tests.integration.test_direct_transfer import _stack, setup  # noqa: F401
from tests.integration.test_shared_workspace import EP

STAGES = ["cadence-evidence", "video-quality", "encode-final", "remux"]
H = 3600.0


def status(name, *, mine=False, hours=(1, 2, 4), left=900.0, on=True, running=(), queued=(), stale=False, rates=None,
           combine=1.0, captures=True):
    cad, vq, enc = hours
    return MachineStatus(f"{name}-1", name, mine=mine, stale=stale, running=list(running), queued=list(queued),
                         medians={"cadence-evidence": cad * H / 10, "video-quality": vq * H, "encode-final": enc * H,
                                  "remux": 60.0, "stack-render": combine * H}, auto_share=on, auto_share_captures=captures,
                         rates=rates or {"direct": 130e6},
                         space=[{"holds": ["work"], "free_gib": left + 100, "total_gib": 2000.0, "left_gib": left}])


def pick(*others, me=None, need=120.0, nbytes=35 * 2**30):
    return auto_share.choose([me or status("Flex", mine=True, hours=(2, 3, 5)), *others], "DS9:S02E01", STAGES,
                             nbytes=nbytes, need_gib=need)


def test_the_computer_that_is_done_first_gets_it():
    offer, why = pick(status("Legion", hours=(1, 1, 2)), status("Mac", hours=(1, 1, 1)))
    assert offer.machine == "Mac" and offer.move_s == pytest.approx(35 * 2**30 / 130e6) and why == []
    assert "DS9:S02E01 goes to Mac" in offer.text() and "copying 35 GiB takes" in offer.text()


@pytest.mark.parametrize("other, said", [
    (status("Mac", hours=(1, 1, 1), on=False), "does not take part"),
    (status("Mac", hours=(1, 1, 1), stale=True), "not heard from"),
    (status("Mac", hours=(1, 1, 1), left=100.0), "no room: 120 GiB needed, 100 GiB to spare"),
    (status("Mac", hours=(1, 4, 5)), "is not faster"),
    (status("Mac", hours=(1, 1, 1), running=[Job("DS9:S02E07", "delivery", "encode")]), "is working on DS9:S02E07"),
    (status("Mac", hours=(1, 1, 1), queued=[Job("DS9:S02E08", "delivery")]), "has DS9:S02E08 waiting"),
    (status("Mac", hours=(1, 1, 1), running=[Job("DS9:S02E03", machines.RECEIVING, "copying")]), "is working on"),
    (status("Mac", hours=(1, 2.9, 4.9)), "save too little"),
])
def test_why_a_computer_is_passed_over(other, said):
    offer, why = pick(other)
    assert offer is None and said in why[0], why


def test_a_computer_that_only_downloads_is_free():
    """The Mac downloads for fourteen hours with an idle processor; the run that waits for that download is no work
    for it yet."""
    mac = status("Mac", hours=(1, 1, 1), running=[Job("DS9:S02E07", "intake", "download")],
                 queued=[Job("DS9:S02E07", "delivery"), Job("DS9:S02E10", "intake")])
    assert pick(mac)[0].machine == "Mac"
    mac.running[0].step = "stack-reference"
    assert pick(mac)[0] is None


def test_a_step_never_measured_means_nobody_knows():
    mac = status("Mac", hours=(1, 1, 1))
    del mac.medians["encode-final"]
    offer, why = pick(mac)
    assert offer is None and "nobody knows which is faster" in why[0]


def test_the_measured_copy_speed_between_the_two_counts():
    """Owner, question 2: the speed is what these two computers reached, not what their connection is called."""
    me = status("Flex", mine=True, hours=(2, 3, 5), rates={"direct": 90e6})
    mac = status("Mac", rates={"direct": 230e6})
    assert auto_share.rate_between(me, mac) == 90e6
    mac.rates["direct@Flex-1"] = 118e6
    assert auto_share.rate_between(me, mac) == 118e6
    assert auto_share.rate_between(status("a", rates={"archive": 5e6}), status("b", rates={"archive": 5e6})) == 60e6
    slow = status("Mac", hours=(1, 1, 1), rates={"direct@Flex-1": 1e6, "direct": 230e6})
    assert pick(slow, me=me)[0] is None


FULL = dict(nbytes=435 * 2**30, need_gib=120.0, captures_gib=400.0, combined_bytes=40 * 2**30)


def pick_whole(*others, me):
    return auto_share.choose([me, *others], "DS9:S02E04", ["stack-render", *STAGES], **FULL)


def drives(work, captures):
    return [{"holds": ["work"], "free_gib": work, "total_gib": 2000.0, "left_gib": work},
            {"holds": ["captures"], "free_gib": captures, "total_gib": 8000.0, "left_gib": captures}]


def test_captures_go_too_only_when_that_beats_combining_here_first():
    """The Flex combines in 2.7 h, the Mac in 20 min: copying 435 GiB (an hour) pays. From the Legion (34 min) it does
    not: it combines, and the rest goes then."""
    mac = status("Mac", hours=(1, 0.8, 1.1), combine=0.33)
    mac.space = drives(900, 900)
    flex = status("Flex", mine=True, hours=(2, 1.3, 4.7), combine=2.7)
    offer, _ = pick_whole(mac, me=flex)
    assert offer.machine == "Mac" and offer.captures_gib == 400.0 and "goes to Mac with its captures: the rest" in offer.text()
    assert offer.here_s < 5.5 * H                       # not the 9 h of doing it all here: combining, then sending
    legion = status("Legion", mine=True, hours=(1, 0.7, 1.9), combine=0.57)
    offer, why = pick_whole(mac, me=legion)
    assert offer is None and "compared with combining it here first" in why[0]
    mac.auto_share_captures = False
    assert "does not take captures" in pick_whole(mac, me=flex)[1][0]


def test_the_room_is_counted_per_drive():
    mac = status("Mac", hours=(1, 0.8, 1.1), combine=0.33)
    flex = status("Flex", mine=True, hours=(2, 1.3, 4.7), combine=2.7)
    mac.space = drives(130, 390)
    assert "400 GiB needed, 390 GiB to spare" in pick_whole(mac, me=flex)[1][0]
    mac.space = drives(110, 900)
    assert "120 GiB needed, 110 GiB to spare" in pick_whole(mac, me=flex)[1][0]
    mac.space = drives(130, 410)
    assert pick_whole(mac, me=flex)[0]
    mac.space = [{"holds": ["work", "captures"], "free_gib": 600, "total_gib": 900, "left_gib": 510.0}]
    assert "520 GiB needed, 510 GiB to spare" in pick_whole(mac, me=flex)[1][0]      # one drive for both
    mac.space = []
    assert "not reported" in pick_whole(mac, me=flex)[1][0]


# ------------------------------------------------------------------ two real computers sharing a folder
class Window:
    def __init__(self, prof, name):
        self.services, self.actor, self.episode, self.said, self.taken, self.requeued = Services(prof), name, "", [], [], []
        self.services.save_app_prefs({"auto_share": True, "delete_captures": True, "auto_share_captures": True})
        self.queue_runner = QueueRunner(self.services.queue_store(), planner=lambda e, k: None,
                                        engine_factory=lambda *a: None)
        self.queue_panel = self
        self.auto = AutoShare(self)
        self.jobs = ([], [])

    def profile_has_shared(self):
        return True

    def machine_jobs(self):
        return self.jobs

    def append_log(self, text, level=""):
        self.said.append(text)

    def refresh(self):
        pass

    def set_banner(self, *a):
        pass

    notify = set_banner

    def cancel_handoff_buttons(self, episode):
        return []

    def _after_takeover(self, episode, report):
        self.taken.append((episode, report))

    def _queue_next_run(self, episode):
        self.requeued.append(episode)

    def publish_machine_status(self):
        self.services.publish_machine_status(*self.jobs)

    def look(self):
        self.auto._worked(self.auto._work())


@pytest.fixture
def two(setup, monkeypatch):  # noqa: F811
    pc, mac, _folder = setup
    _stack(pc)
    stages = ["cadence-evidence", "dvd-alignment", "video-trim", "video-quality", "encode-final", "remux", "stack-render"]
    for prof, seconds in ((pc, 2 * H), (mac, H)):
        prof.data_root.mkdir(parents=True, exist_ok=True)
        (prof.data_root / "timings.json").write_text(json.dumps(
            {"schema": "fstk-timings-v1", "stages": {s: [seconds] for s in stages}, "rates": {"direct": [100e6]}}))
    a, b = Window(pc, "a"), Window(mac, "b")
    monkeypatch.setattr(Services, "remaining_stages", lambda self, ep: ("delivery", list(stages)))
    monkeypatch.setattr(Services, "_delivery_writes", lambda self, m, combined=True, left=None: [("encode", "work", 0.01)])
    monkeypatch.setattr(a.services, "start_media_server", lambda: {"port": 1})
    a.publish_machine_status()
    b.publish_machine_status()
    yield a, b


def test_the_status_says_how_much_room_the_working_drive_has(two):
    a, b = two
    mine, other = a.services.machines()
    assert other.auto_share and other.work_space["holds"] == ["work", "captures"]
    assert 0 < other.work_space["left_gib"] <= other.work_space["free_gib"] <= other.work_space["total_gib"]
    assert "GiB free" in other.space_text() and mine.work_space


def test_sent_when_combined_and_taken_at_once(two):
    a, b = two
    item = a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "cadence-evidence") is False
    assert a.auto.decide(str(EP), "stack-render") is True, a.said
    assert a.auto.gate(str(EP)) == "goes to MAC, which finishes it sooner"
    item.status = "running"
    a.look()
    assert a.services.handoff_record(EP) is None                      # its run has not ended yet
    item.status = "queued"
    a.look()
    record = a.services.handoff_record(EP)
    assert record["to"] == SharedTree(b.services.profile).device and record["direct"]["token"]
    assert record["auto"]["need_gib"] >= 0 and a.auto.gate(str(EP)) == ""
    assert a.queue_runner.store.items == []                           # it does not run here any more
    (offer,) = b.services.incoming_handoffs()
    assert b.auto.incoming(offer) is True and b.taken[0][0] == str(EP)
    assert a.services.handoff_record(EP)["taken_by"] and a.services.auto_handoffs() == []


def test_refused_by_a_computer_that_got_busy_it_carries_on_here(two):
    a, b = two
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "stack-render")
    a.look()
    b.jobs = ([Job("DS9:S02E07", "delivery", "encode")], [])
    (offer,) = b.services.incoming_handoffs()
    assert b.auto.incoming(offer) and not b.taken and "is working on DS9:S02E07" in b.said[-1]
    (no,) = a.services.declined_handoffs()
    assert a.auto.is_mine(no["episode"])
    a.auto.take_back(no["episode"], no["why"])
    assert a.services.handoff_record(EP) is None and a.requeued == [str(EP)] and a.services.frozen_reason(EP) is None
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "stack-render") is False            # not offered again for an hour


def test_an_offer_nobody_answers_is_taken_back_and_never_taken_late(two, monkeypatch):
    a, b = two
    a.queue_runner.store.add(str(EP), "delivery")
    a.auto.decide(str(EP), "stack-render")
    a.look()
    a.look()
    assert a.services.handoff_record(EP) is not None                  # still fresh
    real = a.services.handoff_record

    def later(ep):
        rec = real(ep)
        return rec and {**rec, "utc": (datetime.now(UTC) - timedelta(minutes=9)).isoformat()}

    (offer,) = b.services.incoming_handoffs()
    offer["handoff"]["utc"] = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    assert b.auto.incoming(offer) is True and not b.taken             # too old: its sender is about to take it back
    monkeypatch.setattr(a.services, "handoff_record", later)
    a.look()
    assert real(EP) is None and a.requeued == [str(EP)]


@pytest.mark.parametrize("late", [False, True])
def test_its_files_are_read_beside_the_window_and_it_can_still_stay(two, monkeypatch, late, qtbot):
    """The window stood still for the reading (Flex 2026-12-25). While it goes on, the episode can be kept."""
    import threading

    from fstk.ui import background

    monkeypatch.setattr(background, "WAIT_S", 0.01)
    a, b = two
    a.queue_runner.store.add(str(EP), "delivery")
    reading, go, tree = threading.Event(), threading.Event(), type(a.services.shared_tree())
    real, ring = tree.media_inventory, tree.ring

    def slow(self, episode, *, hashed=True):
        if hashed and not late:
            assert threading.current_thread() is not threading.main_thread()
            reading.set()
            go.wait(10)
        return real(self, episode, hashed=hashed)

    def rung(self, *args, **kw):                                      # the last thing a hand-off does
        reading.set()
        go.wait(10)
        return ring(self, *args, **kw)

    monkeypatch.setattr(tree, "media_inventory", slow)
    if late:
        monkeypatch.setattr(tree, "ring", rung)
    a.auto.decide(str(EP), "stack-render")
    a.look()
    assert reading.wait(5) and a.auto.going(str(EP))
    a.look()                                                          # not a second time meanwhile
    assert a.auto.keep(str(EP)) == [str(EP)]
    go.set()
    qtbot.waitUntil(lambda: a.auto._handing is None, timeout=5000)
    assert a.services.handoff_record(EP) is None and not b.services.incoming_handoffs()
    assert a.requeued == ([str(EP)] if late else [])                  # handed over already: it came back, queue and all
    assert late or [i.status for i in a.queue_runner.store.items] == ["queued"]


def test_nothing_is_sent_with_the_setting_off_a_review_open_or_captures_kept(two, monkeypatch):
    from types import SimpleNamespace

    from fstk.workspace.capture_release import defer

    a, b = two
    a.queue_runner.store.add(str(EP), "delivery")
    offer, _ = a.services.auto_share_offer(EP, just_combined=True)
    assert offer is not None
    with monkeypatch.context() as mp:
        mp.setattr(a.services, "pending_reviews", lambda ep: [SimpleNamespace(after=False)])
        assert "review" in a.services.auto_share_offer(EP, just_combined=True)[1][0]
    assert "combined already" in a.services.auto_share_offer(EP)[1][0]   # its run has not combined it: it came that way
    defer(a.services.workspace(EP).state_dir, actor="a")
    assert "keep its captures" in a.services.auto_share_offer(EP, just_combined=True)[1][0]
    a.services.save_app_prefs({"auto_share": False})
    assert a.auto.decide(str(EP), "stack-render") is False
    b.services.save_app_prefs({"auto_share": False})
    assert b.services.auto_share_refusal({"auto": {"need_gib": 1}}, [], []) == "automatic sending is off here"


def test_a_persons_hand_off_is_still_asked_about(two):
    _a, b = two
    assert b.auto.incoming({"episode": str(EP), "from": "PC-1", "handoff": {"to": "x"}}) is False


def test_the_setting_is_off_until_ticked_and_the_table_shows_the_space(two, qtbot):
    from fstk.ui.machines_view import COLUMNS, MachinesView
    from fstk.ui.settings import SettingsDialog

    a, _b = two
    assert Services.APP_PREFS["auto_share"] is False
    a.services.save_app_prefs({"auto_share": False})
    dlg = SettingsDialog(a.services)
    qtbot.addWidget(dlg)
    assert dlg.pages["Folders"].isAncestorOf(dlg.auto_share) and not dlg.auto_share.isChecked()
    assert dlg.pages["Processing"].isAncestorOf(dlg.download_turns) and dlg.download_turns.currentData() == "drive"
    dlg.auto_share.setChecked(True)
    dlg.download_turns.setCurrentIndex(dlg.download_turns.findData("one"))
    dlg.save()
    prefs = a.services.app_prefs()
    assert prefs["auto_share"] is True and prefs["download_turns"] == "one"

    view = MachinesView(lambda: [])
    qtbot.addWidget(view)
    view.show_statuses(a.services.machines())
    col = COLUMNS.index("Free space")
    row = view.tree.topLevelItem(1)
    assert row.text(col).endswith("GiB free") and "Sends and takes episodes automatically" in row.toolTip(col)


@pytest.fixture
def uncombined(two):
    a, b = two
    (a.services.profile.root("prores", EP) / "master.mkv").unlink()
    with a.services.workspace(EP).store.transaction(by="t", reason="only lined up") as m:
        m.doc["artifacts"].pop("stack_master")
    for w, combine in ((a, 4 * H), (b, H)):                 # combining is what this computer is slowest at
        path = w.services.profile.data_root / "timings.json"
        doc = json.loads(path.read_text())
        doc["stages"]["stack-render"] = [combine]
        path.write_text(json.dumps(doc))
        w.publish_machine_status()
    return a, b


def test_a_run_about_to_start_is_held_for_one_look_and_sent_with_its_captures(uncombined, qtbot):
    a, b = uncombined
    a.services.dvd_unset = lambda ep: False
    rang = []
    a.auto._bell._answer = lambda: rang.append(1)                    # the window's look follows at once
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.gate(str(EP), "intake") == ""                       # downloading it is not held up
    assert a.auto.gate(str(EP), "delivery").startswith("looking whether")
    qtbot.waitUntil(lambda: a.auto.gate(str(EP), "delivery") == "goes to MAC, which finishes it sooner", timeout=5000)
    qtbot.waitUntil(lambda: bool(rang), timeout=5000)
    a.look()
    record = a.services.handoff_record(EP)
    assert record["auto"]["captures_gib"] > 0 and record["direct"]["token"]
    sent = {r["artifact"] for r in record["media"] if r.get("needed", True) and r["present"]}
    assert any(k.startswith("capture:") and k.endswith(":tbc") for k in sent)
    (offer,) = b.services.incoming_handoffs()
    assert b.auto.incoming(offer) and b.taken


def test_with_only_the_first_setting_an_uncombined_episode_is_combined_here(uncombined, qtbot):
    a, b = uncombined
    a.services.save_app_prefs({"auto_share_captures": False})
    a.queue_runner.store.add(str(EP), "delivery")
    qtbot.waitUntil(lambda: a.auto.gate(str(EP), "delivery") == "", timeout=5000)
    a.look()
    assert a.services.handoff_record(EP) is None
    assert a.services.auto_share_offer(EP)[1] == ["its captures are not combined yet"]
    b.services.save_app_prefs({"auto_share_captures": False})
    assert b.services.auto_share_refusal({"auto": {"need_gib": 0.0, "captures_gib": 1}}, [], []) == \
        "taking captures is off here"


def test_a_look_that_finds_nobody_lets_the_run_start(uncombined, qtbot):
    a, b = uncombined
    a.services.dvd_unset = lambda ep: False
    b.jobs = ([Job("DS9:S02E07", "delivery", "encode")], [])
    b.publish_machine_status()
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.gate(str(EP), "delivery")
    qtbot.waitUntil(lambda: a.auto.gate(str(EP), "delivery") == "", timeout=5000)
    assert a.auto.gate(str(EP), "delivery") == ""                     # and it is not asked about again right away


def test_a_run_that_waits_behind_another_heavy_step_can_go_too(uncombined, monkeypatch):
    a, _b = uncombined
    item = a.queue_runner.store.add(str(EP), "delivery")
    item.status, item.waiting_turn = "running", True
    ended = []
    monkeypatch.setattr(a.queue_runner, "end_waiting", lambda i: ended.append(i) or True)
    a.look()
    assert ended == [item.id] and "goes to MAC" in a.auto.gate(str(EP), "delivery")
    item.status, item.waiting_turn = "queued", False                 # it has ended
    a.look()
    assert a.services.handoff_record(EP)["auto"]


@pytest.mark.gui
def test_the_receiving_window_takes_it_without_asking_anybody(two, qtbot, monkeypatch):
    """Owner 2026-12-24: "Confirm that machines opted into the auto-transfer will automatically accept transfers"."""
    from fstk.core.errors import FstkError
    from fstk.ui.app import MainWindow

    a, b = two
    a.queue_runner.store.add(str(EP), "delivery")
    assert a.auto.decide(str(EP), "stack-render")
    a.look()
    w = MainWindow(b.services, actor="b")
    qtbot.addWidget(w)
    taken, asked = [], []
    monkeypatch.setattr(w, "ask_incoming_handoff", asked.append)
    monkeypatch.setattr(w, "_after_takeover", lambda ep, report: taken.append(ep))
    w._handoff_asking = True                              # a question about another hand-off has been open for hours
    real, tries = b.services.adopt, []

    def adopt(*args, **kw):
        tries.append(1)
        if len(tries) == 1:
            raise FstkError("the shared folder did not answer")
        return real(*args, **kw)

    monkeypatch.setattr(b.services, "adopt", adopt)
    items = b.services.incoming_handoffs()
    w._incoming_loaded(items)
    assert not taken                                      # not given up: the next look tries again
    w._incoming_loaded(items)
    w._incoming_loaded(items)
    assert taken == [str(EP)] and len(tries) == 2 and not asked
    assert a.services.handoff_record(EP)["taken_by"]


def test_the_parts_of_one_story_stay_together(two, monkeypatch):
    """Owner 2026-12-24: "How are two-part/dual episodes handled". Also when the other part is not here (any more)."""
    a, _b = two
    with monkeypatch.context() as mp:
        mp.setattr("fstk.workspace.sides.side_info", lambda m: {"side": 1, "sides": 2})
        assert "side of a film" in a.services.auto_share_offer(EP, just_combined=True)[1][0]
    with a.services.workspace(EP).store.transaction(by="t", reason="linked") as m:
        m.doc["sources"]["pair"] = {"parts": ["VOY:S01E01", "VOY:S01E02"], "part": 1, "title": "Caretaker"}
    offer, why = a.services.auto_share_offer(EP, just_combined=True)
    assert offer is None and "is not on this computer, and both parts are finished on one" in why[0]     # (ADR 0038)


@pytest.mark.gui
@pytest.mark.parametrize("left_by", ["before", "an older version"])
def test_an_episode_removed_here_once_is_listed_as_soon_as_it_is_taken_over(two, qtbot, monkeypatch, left_by):
    """Legion 2026-12-24, S02E04: its files were arriving and it was not in the list, because this computer had had it
    before and removed it from the list. Owner: "this should be created right away so the user can add its steps"."""
    import os

    from fstk.ui.app import MainWindow
    from fstk.workspace.episodes import HIDDEN_MARKER, is_hidden

    a, b = two
    folder = b.services.profile.episode_state_dir(EP)
    folder.mkdir(parents=True, exist_ok=True)
    marker = folder / HIDDEN_MARKER
    marker.write_text("{}")
    os.utime(marker, (1_760_000_000, 1_760_000_000))
    a.services.handoff(EP, to=SharedTree(b.services.profile).device, actor="a", send_media=True, via="direct")
    w = MainWindow(b.services, actor="b")
    qtbot.addWidget(w)
    monkeypatch.setattr(w, "_handoff_choice_incoming", lambda item: "accept")
    monkeypatch.setattr(w, "move_media", lambda *args, **kw: None)
    w._incoming_loaded(b.services.incoming_handoffs())
    if left_by != "before":                             # taken over by CP306: the note is still there, older
        marker.write_text("{}")
        os.utime(marker, (1_760_000_000, 1_760_000_000))
        w.refresh()
    assert [w._canonical(w.episodes.item(i)) for i in range(w.episodes.count())] == [str(EP)] and w.episode == str(EP)
    assert not marker.exists()
    w._media_progress = {str(EP): {"how": "bring", "done": 13, "total": 100}}
    w._label_episode_of(str(EP))
    assert "files arriving 13%" in w.episodes.item(0).text()
    w._media_progress = {}                              # (closing would ask about a transfer)
    w.services.enqueue_plan(w.services.write_intake_plan(str(EP)))       # its steps can be queued meanwhile
    assert "come over" in w.services.media_coming(EP) or w.services.media_coming(EP) == ""
    marker.write_text("{}")                             # removed from the list again, after it came
    assert is_hidden(b.services.profile, EP) and b.services.episodes() == []

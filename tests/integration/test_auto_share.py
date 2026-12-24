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


def status(name, *, mine=False, hours=(1, 2, 4), left=900.0, on=True, running=(), queued=(), stale=False, rates=None):
    cad, vq, enc = hours
    return MachineStatus(f"{name}-1", name, mine=mine, stale=stale, running=list(running), queued=list(queued),
                         medians={"cadence-evidence": cad * H / 10, "video-quality": vq * H, "encode-final": enc * H,
                                  "remux": 60.0}, auto_share=on, rates=rates or {"direct": 130e6},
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


# ------------------------------------------------------------------ two real computers sharing a folder
class Window:
    def __init__(self, prof, name):
        self.services, self.actor, self.episode, self.said, self.taken, self.requeued = Services(prof), name, "", [], [], []
        self.services.save_app_prefs({"auto_share": True, "delete_captures": True})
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
    stages = ["cadence-evidence", "dvd-alignment", "video-trim", "video-quality", "encode-final", "remux"]
    for prof, seconds in ((pc, 2 * H), (mac, H)):
        prof.data_root.mkdir(parents=True, exist_ok=True)
        (prof.data_root / "timings.json").write_text(json.dumps(
            {"schema": "fstk-timings-v1", "stages": {s: [seconds] for s in stages}, "rates": {"direct": [100e6]}}))
    a, b = Window(pc, "a"), Window(mac, "b")
    monkeypatch.setattr(Services, "remaining_stages", lambda self, ep: ("delivery", ["stack-render", *stages]))
    monkeypatch.setattr(Services, "_delivery_writes", lambda self, m, combined=True: [("encode", "work", 0.01)])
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
    assert "not combined" in a.services.auto_share_offer(EP)[1][0]     # as asked later: that step has not passed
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
    assert dlg.pages["Processing"].isAncestorOf(dlg.one_download) and dlg.one_download.isChecked()
    dlg.auto_share.setChecked(True)
    dlg.one_download.setChecked(False)
    dlg.save()
    prefs = a.services.app_prefs()
    assert prefs["auto_share"] is True and prefs["one_download"] is False

    view = MachinesView(lambda: [])
    qtbot.addWidget(view)
    view.show_statuses(a.services.machines())
    col = COLUMNS.index("Free space")
    row = view.tree.topLevelItem(1)
    assert row.text(col).endswith("GiB free") and "Sends and takes episodes automatically" in row.toolTip(col)

"""The apps tell each other directly what changed (ADR 0045)."""
from __future__ import annotations

import base64
import contextlib
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from fstk.core.errors import FstkError
from fstk.core.identity import EpisodeId
from fstk.ui.services import Services
from fstk.workspace import direct, link
from fstk.workspace.episodes import create_from_local
from fstk.workspace.shared import SharedTree
from tests.integration.test_shared_workspace import EP, _stacked, pair  # noqa: F401


def until(true, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if true():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def two(pair, monkeypatch):  # noqa: F811
    """Two apps, each with its line to the other. ``news``: what each was told."""
    pc_a, mac, folder = pair
    monkeypatch.setattr(direct, "local_addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(Services, "SERVER", {"port": 0, "bind": "127.0.0.1"})
    monkeypatch.setattr(link, "PEERS_S", 0.2)
    create_from_local(pc_a, folder, actor="op")
    SharedTree(mac)
    a, b = Services(pc_a), Services(mac)
    a.news, b.news = [], []
    for s in (a, b):
        assert s.start_link(lambda who, rels, s=s: s.news.append((who, rels)))
    a.name, b.name = a.link().device, b.link().device
    assert until(lambda: a.link().live(b.name) and b.link().live(a.name)), (a.reached(b.name), b.reached(a.name))
    yield a, b
    for s in (a, b):
        s.stop_media_server()
        assert s.link() is None


def break_share(monkeypatch, tree_root):
    """The shared folder does not answer any more: whatever touches it fails."""
    import os
    from pathlib import Path

    real_open, real_stat = Path.open, os.stat

    def bad(p):
        return str(p).startswith(str(tree_root))

    def opened(self, *a, **kw):
        if bad(self):
            raise OSError("the network name is no longer available")
        return real_open(self, *a, **kw)

    def stat(p, *a, **kw):
        if bad(p):
            raise OSError("the network name is no longer available")
        return real_stat(p, *a, **kw)

    monkeypatch.setattr(Path, "open", opened)
    monkeypatch.setattr(os, "stat", stat)


def test_a_hand_off_arrives_at_once_and_the_sender_knows_it(two):
    a, b = two
    assert a.handoff_heard(EP, b.name) in (True, False)
    begun = time.monotonic()
    a.handoff(EP, to=b.name, actor="op")
    assert until(lambda: b.incoming_from(a.name))
    took = time.monotonic() - begun
    assert [i["episode"] for i in b.incoming_from(a.name)] == [str(EP)] and took < 2
    assert until(lambda: a.handoff_heard(EP, b.name))                         # it said so itself
    assert any("episodes/VOY/S01E01/status.json" in rels for _who, rels in b.news)
    # taken over from what came directly; the sender hears that too
    b.adopt(EP, source=a.name, actor="op")
    assert until(lambda: a.handoff_record(EP)["taken_by"] == [b.name])
    # the shared folder has it all as well, for computers that are not reached directly
    share = SharedTree(a.profile).devices
    assert until(lambda: (share / b.name / "episodes/VOY/S01E01/status.json").is_file())
    assert until(lambda: json.loads((share / a.name / "episodes/VOY/S01E01/status.json").read_text())["state"] == "handed-off")


def test_all_of_it_works_while_the_shared_folder_does_not_answer(two, monkeypatch):
    a, b = two
    assert until(lambda: a.link().own.waiting() == ([], []) and b.link().own.waiting() == ([], []))
    with monkeypatch.context() as m:
        break_share(m, a.profile.shared_root)
        a.handoff(EP, to=b.name, actor="op")
        assert until(lambda: b.incoming_from(a.name))
        assert b.incoming_handoffs() and [ms.device for ms in b.machines()] == []        # nobody published a status yet
        assert a.publish_machine_status([], []) and until(lambda: [ms.device for ms in b.machines()] == [a.name])
        assert b.machines()[0].direct
        b.decline_handoff(EP, source=a.name, handoff=b.incoming_handoffs()[0]["handoff"], actor="op", why="no room")
        assert until(lambda: [d["why"] for d in a.declined_handoffs()] == ["no room"])
        assert a.link().own.waiting() != ([], [])                                 # the shared folder has none of it yet
        a.reclaim(EP, actor="op")
        assert until(lambda: not b.incoming_handoffs())
    share = SharedTree(a.profile).devices                                       # it answers again
    a.link().changed()
    assert until(lambda: a.link().own.waiting() == ([], []), 12)
    assert json.loads((share / a.name / "episodes/VOY/S01E01/status.json").read_text())["state"] == "active"
    assert until(lambda: (share / b.name / "episodes/VOY/S01E01/handoff-declined.json").is_file(), 12)


def test_an_app_that_closes_is_read_in_the_shared_folder_again(two):
    a, b = two
    a.handoff(EP, to=b.name, actor="op")
    a.stop_media_server()
    assert until(lambda: not b.link().live(a.name), 5)                          # it said goodbye: no waiting for a timeout
    tree = SharedTree(b.profile)
    assert tree.folder_of(a.name) == tree.devices / a.name
    assert [i["episode"] for i in b.incoming_handoffs()] == [str(EP)]            # all of it had reached the shared folder
    why = b.reached(a.name)[1]                              # its last answer came whole, or the line was cut under it
    assert "closing" in why or "no answer" in why or "reach" in why, why
    a.start_link()                                                              # open again: found at once, not in a minute
    assert until(lambda: b.link().live(a.name), 5)


def test_an_older_app_goes_on_with_the_shared_folder(pair, monkeypatch):  # noqa: F811
    pc_a, mac, folder = pair
    monkeypatch.setattr(direct, "local_addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(Services, "SERVER", {"port": 0, "bind": "127.0.0.1"})
    monkeypatch.setattr(link, "PEERS_S", 0.2)
    create_from_local(pc_a, folder, actor="op")
    old, new = Services(mac), Services(pc_a)
    old.start_media_server()                                                    # serves files, knows nothing of the link
    SharedTree(mac)
    try:
        assert new.start_link()
        name = SharedTree(mac).device
        assert until(lambda: "older" in new.reached(name)[1])
        new.handoff(EP, to=name, actor="op")
        assert until(lambda: old.incoming_handoffs())                           # copied to the shared folder behind it
        old.adopt(EP, source=new.link().device, actor="op")
        assert until(lambda: new.handoff_record(EP)["taken_by"] == [name])
    finally:
        new.stop_media_server()
        old.stop_media_server()


def test_what_was_published_before_is_known_here_and_nothing_of_it_is_lost(pair, monkeypatch):  # noqa: F811
    """The first start with a link: this computer's folder is only in the shared folder."""
    pc_a, mac, folder = pair
    _stacked(pc_a, folder, master_bytes=b"m" * 1000)
    a, b = SharedTree(pc_a), SharedTree(mac)
    a.handoff(EP, to=b.device, actor="op")
    before = {p.relative_to(a.devices).as_posix(): p.read_bytes() for p in (a.devices / a.device).rglob("*") if p.is_file()}
    monkeypatch.setattr(direct, "local_addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(Services, "SERVER", {"port": 0, "bind": "127.0.0.1"})
    svc = Services(pc_a)
    assert svc.start_link()
    try:
        assert SharedTree(pc_a).link is not None
        assert until(lambda: svc.link().own.complete)
        assert [d for d in svc.all_presence()] == [str(EP)] and svc.handoff_record(EP)["to"] == b.device
        assert until(lambda: svc.link().own.waiting() == ([], []))
    finally:
        svc.stop_media_server()
    after = {p.relative_to(a.devices).as_posix(): p.read_bytes() for p in (a.devices / a.device).rglob("*") if p.is_file()}
    assert {k: v for k, v in after.items() if k in before and "heartbeat" not in k} == \
        {k: v for k, v in before.items() if "heartbeat" not in k}
    # a command without a link, and then the app again: neither works on an old copy
    SharedTree(pc_a).reclaim(EP, actor="op")
    assert SharedTree(pc_a)._presence_row(a.device, a.episode_dir(a.device, EP) / "status.json").state == "active"
    assert svc.start_link()
    try:
        assert [p.state for p in svc.presence(EP) if p.mine] == ["active"]
    finally:
        svc.stop_media_server()


def test_only_a_computer_with_the_key_is_answered_and_only_files_of_that_folder_are_taken(two, tmp_path):
    a, b = two
    line = a.link()
    url = f"http://127.0.0.1:{line.port}{link.PATH}"
    body = json.dumps({"from": "EVIL-1", "have": {}, "wait": 0}).encode()

    def ask(head, data=body):
        req = urllib.request.Request(url, data=data, method="POST", headers={link.AUTH_HEADER: head})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    stamp = str(int(time.time()))
    assert ask("")[0] == ask(f"{stamp}.n1.{'0' * 64}")[0] == 403
    assert ask(f"{stamp}.n2.{link.sign(b'x' * 32, 'ask', a.name, stamp, 'n2', body)}")[0] == 403      # another key
    good = f"{stamp}.n3.{link.sign(line.key, 'ask', a.name, stamp, 'n3', body)}"
    assert ask(good)[0] == 200
    assert ask(good)[0] == 403                                                  # the same request a second time
    old = str(int(time.time() - 10 * 3600))
    assert ask(f"{old}.n4.{link.sign(line.key, 'ask', a.name, old, 'n4', body)}")[0] == 403
    code, _raw, proof = line.answer(f"{stamp}.n5.{link.sign(line.key, 'ask', a.name, stamp, 'n5', b'[]')}", b"[]")
    assert code == 400 and proof == ""
    mirror = link.Mirror(tmp_path, "X-1")
    evil = base64.b64encode(b"x").decode()
    for rel in ("../x.json", "episodes/../../x.json", "/etc/x.json", "C:/x.json", "episodes/DS9/S01E01/run.exe", "a\\b.json",
                "episodes/DS9/S01E01/snapshots/0123456789abcdef/../../x", "episodes/DS9/S01E01/snapshots/0123456789abcdef/a/.."):
        with pytest.raises(FstkError, match="not a file"):
            mirror.take({rel: evil}, [])
    assert not list(tmp_path.rglob("*x*"))
    mirror.take({"episodes/DS9/S01E01/snapshots/0123456789abcdef/reports/a b.json": evil, "machine.json": evil}, [])


def test_an_answer_not_signed_with_the_key_is_not_believed(two, monkeypatch):
    a, b = two
    monkeypatch.setattr(link, "WAIT_S", 0.5)
    a.link().changed()
    a.publish_machine_status([], [])                                            # ends the answer that is waited for now
    monkeypatch.setattr(a.link(), "answer", lambda head, body, client="": (200, b'{"ready": true, "files": {}}', "0" * 64))
    a._media_server.answer = a.link().answer
    assert until(lambda: not b.link().live(a.name), 35) and "not signed" in b.reached(a.name)[1]


def test_a_large_folder_comes_in_parts_and_a_snapshot_before_its_status(two, monkeypatch):
    a, b = two
    monkeypatch.setattr(link, "MAX_BATCH", 2000)
    got = []
    real = link.Mirror.take
    monkeypatch.setattr(link.Mirror, "take", lambda self, files, gone: got.append(list(files)) or real(self, files, gone))
    a.handoff(EP, to=b.name, actor="op")
    assert until(lambda: b.incoming_from(a.name))
    order = [r for files in got for r in files if r.startswith("episodes/")]
    assert len([f for f in got if f]) > 1
    last = max(i for i, r in enumerate(order) if r.endswith("/status.json"))
    snaps = [i for i, r in enumerate(order) if "/snapshots/" in r]
    assert snaps and max(snaps) < last
    b.adopt(EP, source=a.name, actor="op")


def test_a_status_written_since_the_last_look_waits_for_its_snapshot(two, monkeypatch):
    """CI 2026-12-27: the app had looked, then the episode was handed off; the new status went out under the old one's
    name, before the snapshot it names. The same on the way into the shared folder."""
    a, b = two
    own, rel = a.link().own, "episodes/VOY/S01E01/status.json"
    SharedTree(a.profile).publish(EP)
    assert until(lambda: rel in own.tags and own.tags[rel] == link.tag((own.dir / rel).read_bytes()))
    real = own.look
    monkeypatch.setattr(own, "look", lambda: False)
    time.sleep(0.1)                                       # a look that had begun ends
    a.handoff(EP, to=b.name, actor="op")
    snap = json.loads((own.dir / rel).read_text())["handoff"]["snapshot"]

    def named(status: bytes) -> bool:
        return json.loads(status)["state"] == "handed-off"

    said = a.link()._wait_for_news({}, time.monotonic())
    assert rel not in said["files"] and said["more"]
    own.published.pop(rel, None)
    own.publish()
    there = own.share / rel
    assert not there.is_file() or not named(there.read_bytes())

    monkeypatch.setattr(own, "look", real)
    a.link().changed()
    assert until(lambda: b.incoming_from(a.name))
    assert until(lambda: there.is_file() and named(there.read_bytes()))
    assert (there.parent / "snapshots" / snap / "files.json").is_file()
    said = a.link()._wait_for_news({}, time.monotonic())
    order = list(said["files"])
    assert named(base64.b64decode(said["files"][rel]))
    assert max(i for i, r in enumerate(order) if f"/snapshots/{snap}/" in r) < order.index(rel)


def test_only_one_app_on_a_computer_keeps_the_folder(pair):  # noqa: F811
    pc_a, _mac, _folder = pair
    tree = SharedTree(pc_a)
    one = link.begin(pc_a, tree.ident)
    assert one is not None
    try:
        assert link.Link(pc_a, tree.ident).claim() is False
    finally:
        link.end(pc_a, wait_s=0.0)
    again = link.Link(pc_a, tree.ident)
    assert again.claim() is True
    again.stop(wait_s=0.0)


def test_many_changes_at_once_all_arrive(two):
    """Written from several threads while the other app keeps asking."""
    a, b = two
    tree = SharedTree(a.profile)

    def write(n):
        for k in range(10):
            ep = EpisodeId.parse(f"DS9:S0{n}E{k + 1:02d}")
            folder = tree.own_episode_dir(ep)
            with contextlib.suppress(OSError):
                (folder / "status.json").write_text(json.dumps({"state": "active", "n": n, "k": k}))
            tree.tell()

    threads = [threading.Thread(target=write, args=(n,)) for n in range(1, 5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert until(lambda: len(b.all_presence()) == 41)                            # and VOY:S01E01
    assert until(lambda: a.link().own.waiting() == ([], []))


@pytest.mark.gui
def test_the_window_asks_about_a_hand_off_at_once_and_the_sender_says_it_arrived(two, qtbot, monkeypatch):
    """Flex and Legion 2026-12-26: it took minutes, nobody could tell, and it was handed off a second time."""
    from fstk.ui import app
    from fstk.ui.app import MainWindow
    from fstk.ui.machines_view import COLUMNS

    a, b = two
    for s in (a, b):
        s.stop_media_server()
    wa, wb = MainWindow(a, actor="op"), MainWindow(b, actor="op")
    for w in (wa, wb):
        qtbot.addWidget(w)
        w.machine_beat.stop()                                                   # nothing but the direct line
        w.doorbell.stop()
        w.start_link()
    asked = []
    monkeypatch.setattr(wb, "ask_incoming_handoff", lambda item, *more: asked.append(item["episode"]))
    qtbot.waitUntil(lambda: a.link().live(b.name) and b.link().live(a.name), timeout=8000)
    wa.select_episode(str(EP))
    begun = time.monotonic()
    assert wa.handoff_to(b.name, "")
    qtbot.waitUntil(lambda: asked == [str(EP)], timeout=5000)
    assert time.monotonic() - begun < 3
    qtbot.waitUntil(lambda: "MAC has the hand-off of VOY:S01E01" in wa.log.toPlainText(), timeout=5000)
    # what the other computers table says
    b.publish_machine_status([], [])
    qtbot.waitUntil(lambda: any(m.device == b.name for m in a.machines()), timeout=5000)
    wa.machines_view.show_statuses(a.machines())
    col = COLUMNS.index("Connection")

    def connection():
        rows = [wa.machines_view.tree.topLevelItem(i) for i in range(wa.machines_view.tree.topLevelItemCount())]
        return next(r.text(col) for r in rows if r.text(0) == "MAC")

    assert connection() == "direct"
    # the other app closed: said, once
    a.reclaim(EP, actor="op")
    b.stop_media_server()
    qtbot.waitUntil(lambda: not a.link().live(b.name), timeout=8000)
    monkeypatch.setattr(app, "ANSWER_S", 0.5)
    assert wa.handoff_to(b.name, "")
    qtbot.waitUntil(lambda: "no answer from MAC yet about VOY:S01E01" in wa.log.toPlainText(), timeout=8000)
    assert "no need to hand it off again" in wa.log.toPlainText()
    wa.machines_view.show_statuses(a.machines())
    assert connection() == "shared folder"

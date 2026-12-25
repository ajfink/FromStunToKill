"""The window never waits for the shared folder on its timers, and says where it is stuck when it stops (Minty
2026-12-23, "app.py is not responding")."""
from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from fstk.config.profile import SCHEMA, Profile
from fstk.ui.services import Services


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def svc(tmp_path):
    return Services(Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux",
                                       "data_root": str(tmp_path / "d"), "media_root": str(tmp_path / "m")}))


def _pump(app, seconds, until=lambda: False):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        app.processEvents()
        time.sleep(0.01)


def test_a_share_that_does_not_answer_cannot_stop_the_window(app, svc, monkeypatch):
    from fstk.ui import app as app_mod

    w = app_mod.MainWindow(svc, actor="op")
    gate, calls, seen = threading.Event(), [], []

    def stuck(*a):
        calls.append(threading.current_thread() is threading.main_thread())
        gate.wait(20)
        return (999, 1)

    monkeypatch.setattr(app_mod, "code_stamp", stuck)
    monkeypatch.setattr(w, "check_code_updated", lambda facts=None: seen.append(facts))
    t = time.monotonic()
    w.code_watch.timeout.emit()
    w.code_watch.timeout.emit()                                   # the first look is still waiting: no second one
    assert time.monotonic() - t < 2
    _pump(app, 3, lambda: bool(calls))
    assert calls == [False]
    gate.set()
    _pump(app, 5, lambda: bool(seen))
    assert seen and seen[0][1] == (999, 1) and w._code_looking is False
    w._closing()
    w.deleteLater()


def test_presence_is_waited_for_briefly_then_the_last_known_is_shown(svc, monkeypatch):
    from types import SimpleNamespace as NS

    gate, told = threading.Event(), threading.Event()
    svc.seen.on_change = told.set                                 # there is a window
    peer, newer = NS(device="peer", state="active"), NS(device="peer", state="handed-off")
    monkeypatch.setattr(svc, "presence", lambda ep: [peer])
    assert svc.presence_soon("DS9:S02E05") == [peer]
    monkeypatch.setattr(svc, "presence", lambda ep: gate.wait(20) and [newer])
    t = time.monotonic()
    assert svc.presence_soon("DS9:S02E05") == [peer] == svc.presence_soon("DS9:S02E05")
    assert time.monotonic() - t < 1 and not told.is_set()
    gate.set()
    assert told.wait(5) and svc.presence_soon("DS9:S02E05") == [newer]


def test_a_slow_drive_never_holds_the_window_and_what_is_there_is_shown_when_it_answers():
    """Minty 2026-12-25: 18 to 30 questions to another computer's drive at every look at an episode."""
    from fstk.ui.seen import Seen

    seen, told, asked = Seen(), threading.Event(), []

    def slow(value):
        asked.append(threading.current_thread() is threading.main_thread())
        time.sleep(0.4)
        return value

    assert seen.get("a", lambda: 1, 0) == 1                       # no window: simply asked
    seen.on_change = told.set
    t = time.monotonic()
    assert [seen.get(k, lambda k=k: slow(k), "?") for k in range(20)] == ["?"] * 20
    assert time.monotonic() - t < 0.35                            # it waits for the first one only, and only a moment
    assert told.wait(5) and not any(asked)
    _wait(lambda: len(asked) == 20 and not seen._asked)
    told.clear()
    t = time.monotonic()
    assert [seen.get(k, lambda: slow("new"), "?") for k in range(20)] == list(range(20))
    assert time.monotonic() - t < 0.1 and len(asked) == 20 and not told.is_set()      # known, and not asked again at once
    seen.forget()
    assert seen.get("fast", lambda: 5, "?") in (5, "?")
    _wait(lambda: not seen._asked)
    seen._slow_until = 0
    assert [seen.get("fast", lambda n=n: n, "?") for n in (6, 7)] == [6, 7]           # a quick drive: always as it is now


def test_a_file_that_only_grows_does_not_have_the_episode_shown_again():
    from fstk.ui.seen import Seen

    seen, told = Seen(), []
    seen.on_change = lambda: told.append(1)
    seen.get("d", lambda: {"x.tbc": 1}, None, same=sorted)

    def later(files):
        time.sleep(0.3)
        return files

    assert seen.get("d", lambda: later({"x.tbc": 9}), None, same=sorted) == {"x.tbc": 1}
    _wait(lambda: not seen._asked)
    assert not told and seen._known["d"][0] == {"x.tbc": 9}


def _wait(until, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end and not until():
        time.sleep(0.01)
    assert until()


def test_showing_an_episode_asks_a_slow_drive_nothing_on_the_windows_thread(app, tmp_path, monkeypatch):
    import os

    from fstk.catalog.index import CatalogIndex
    from fstk.core.identity import EpisodeId
    from fstk.ui.app import MainWindow
    from fstk.workspace.episodes import create_from_catalog

    drive = tmp_path / "net"
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m"), "sources": {"downloads_root": str(drive)}})
    index = CatalogIndex.load()
    create_from_catalog(prof, index.find("DS9", 2, 18), actor="op", catalog_summary=index.summary())
    services = Services(prof)
    folder = prof.downloads_dir(EpisodeId.parse("DS9:S02E18"))
    folder.mkdir(parents=True)
    for label in ("L1", "L2", "M1", "P1", "P2"):
        (folder / f"DS9-S02E18-Profit and Loss-{label}.tbc").write_bytes(b"x")
    w = MainWindow(services, actor="op")
    real, on_window = os.stat, []

    def stat(path, *a, **kw):
        if threading.current_thread() is threading.main_thread() and str(path).startswith(str(drive)):
            on_window.append(str(path))
        return real(path, *a, **kw)

    monkeypatch.setattr(os, "stat", stat)
    shown = []
    real_show = w.show_episode
    monkeypatch.setattr(w, "show_episode", lambda ep: shown.append(ep) or real_show(ep))
    w.select_episode("DS9:S02E18")
    shown.clear()
    w.refresh()
    assert shown == ["DS9:S02E18"] and on_window == []            # once, not twice
    assert services.copies_status("DS9:S02E18")["on_disk"] == ["L1", "L2", "M1", "P1", "P2"] and on_window
    w._closing()
    w.deleteLater()


def test_starting_the_keep_awake_helper_does_not_hold_the_window():
    """Minty 2026-12-24: 67 s, 21 s and 36 s, in starting it while files were copied to a network drive."""
    from fstk.tools.keepawake import Keeper

    did, gate = [], threading.Event()

    class Slow:
        held = False

        def update(self, wanted):
            did.append((wanted, threading.current_thread() is threading.main_thread()))
            gate.wait(5)
            self.held = wanted

    k = Keeper(Slow())
    t = time.monotonic()
    assert k.update(False) is False and k._thread is None         # nothing to hold yet: no thread
    assert k.update(True) is True and k.update(True) is True
    assert time.monotonic() - t < 0.5
    gate.set()
    _wait(lambda: k.held)
    k.release()
    assert not k.held and did[-1] == (False, False) and k._thread is None


def test_a_short_stop_is_noted_with_its_place_and_not_every_time(app, caplog):
    from fstk.ui.hangwatch import HangWatch

    watch = HangWatch(limit=10, look=0.1)
    watch.start()
    _pump(app, 0.3)
    with caplog.at_level(logging.INFO, "fstk.hang"):
        for _ in range(2):
            time.sleep(1.5)
            _pump(app, 0.5)
    watch.stop()
    assert caplog.text.count("the window stood still for") == 1 and "has not answered" not in caplog.text


def test_a_debug_bundle_has_its_name_only_when_it_is_complete(tmp_path, monkeypatch):
    """Minty 2026-12-25: a bundle was sent while it was being written, 151 bytes of it."""
    import zipfile

    from fstk import diagnostics

    out, during = tmp_path / "fstk-debug-x.zip", []
    real = diagnostics._environment
    monkeypatch.setattr(diagnostics, "_environment", lambda p: during.append(out.exists()) or real(p))
    res = diagnostics.build_bundle(None, out, logs_dir=tmp_path / "none")
    assert during == [False] and res["bytes"] == out.stat().st_size and "README.txt" in zipfile.ZipFile(out).namelist()
    assert [p.name for p in tmp_path.iterdir()] == [out.name]


def test_a_stuck_window_is_logged_with_where_it_is(app, caplog):
    from fstk.ui.hangwatch import HangWatch

    watch = HangWatch(limit=0.6, look=0.1)
    watch.start()
    _pump(app, 0.3)
    with caplog.at_level(logging.WARNING, "fstk.hang"):
        def waiting_for_the_share():
            time.sleep(1.5)
        waiting_for_the_share()
        _pump(app, 2, lambda: "answers again" in caplog.text)
    watch.stop()
    assert caplog.text.count("has not answered") == 1 and "waiting_for_the_share" in caplog.text
    assert "answers again" in caplog.text


def test_parts_loaded_later_are_of_the_version_that_started(tmp_path):
    """Remove episode's ImportError (Legion 2026-12-22): the folder was updated under a running window."""
    pkg = tmp_path / "toy"
    (pkg / "sub").mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    (pkg / "sub" / "__init__.py").write_text("")
    (pkg / "sub" / "late.py").write_text("VERSION = 'old'\n")
    code = f"""
import sys; sys.path[:0] = [{str(tmp_path)!r}, {str(Path(__file__).parents[2] / 'src')!r}]
from pathlib import Path
import toy
from fstk.core.frozen import freeze
pkg = Path({str(pkg)!r})
assert freeze(pkg, 1, lambda: 2) is None
assert freeze(pkg, 1, lambda: 1) is not None
(pkg / 'sub' / 'late.py').write_text("VERSION = 'new'\\n")
from toy.sub import late
print(late.VERSION, late.__file__ == str(pkg / 'sub' / 'late.py'))
"""
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    assert r.stdout.split() == ["old", "True"], r.stderr

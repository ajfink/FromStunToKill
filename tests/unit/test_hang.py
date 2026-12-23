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
    gate = threading.Event()
    monkeypatch.setattr(svc, "presence", lambda ep: ["peer"])
    assert svc.presence_soon("DS9:S02E05") == ["peer"]
    monkeypatch.setattr(svc, "presence", lambda ep: gate.wait(20) and ["newer"])
    t = time.monotonic()
    assert svc.presence_soon("DS9:S02E05", wait=0.1) == ["peer"] == svc.presence_soon("DS9:S02E05", wait=5)
    assert time.monotonic() - t < 2
    gate.set()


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

"""The computer stays awake while work runs, on mains power (owner 2026-12-21)."""
from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace as NS

import pytest

from fstk.tools import keepawake

from .test_ui import services  # noqa: F401


def _holder(monkeypatch, code="import sys; sys.stdin.read()"):
    """A stand-in for the system's helper, which like ``cat`` ends when its input closes."""
    monkeypatch.setattr(keepawake, "holder_command", lambda system: [sys.executable, "-c", code])


def test_the_hold_lasts_as_long_as_it_is_wanted(monkeypatch):
    _holder(monkeypatch)
    k = keepawake.KeepAwake("linux")
    assert k.update(True) and k.update(True)
    child = k._child
    assert child.poll() is None
    assert not k.update(False) and child.poll() == 0 and k._child is None


def test_a_helper_that_ends_or_is_missing_is_not_started_again_every_tick(monkeypatch):
    _holder(monkeypatch, "raise SystemExit(1)")
    k = keepawake.KeepAwake("linux")
    k.update(True)
    k._child.wait(20)
    assert not k.update(True) and not k.update(True) and k._child is None
    _holder(monkeypatch)
    k.update(False)                                     # the next stretch of work tries again
    assert k.update(True)
    k.release()
    monkeypatch.setattr(keepawake, "holder_command", lambda system: ["no-such-program-fstk"])
    assert not keepawake.KeepAwake("linux").update(True)


def test_a_refusal_says_why_and_is_tried_again_while_the_work_goes_on(monkeypatch, caplog):
    """minty 2026-12-22: refused at 00:31 (exit code 1, no reason logged) and not tried again until 06:59."""
    now = [1000.0]
    monkeypatch.setattr(keepawake.time, "monotonic", lambda: now[0])
    caplog.set_level("INFO", logger="fstk.keepawake")
    _holder(monkeypatch, "import sys; sys.exit('Failed to inhibit: Access denied')")
    k = keepawake.KeepAwake("linux")
    k.update(True)
    k._child.wait(20)
    assert not k.update(True) and "Failed to inhibit: Access denied" in caplog.text
    now[0] += keepawake.RETRY_S + 1
    assert k.update(True)
    k._child.wait(20)
    assert not k.update(True) and sum(r.levelname == "WARNING" for r in caplog.records) == 1      # said once
    _holder(monkeypatch)
    assert not k.update(True)
    now[0] += keepawake.RETRY_S + 1
    assert k.update(True) and k.update(True) and "kept awake again" in caplog.text
    k.release()


def test_only_the_first_try_may_ask_for_a_password(monkeypatch):
    now, ran = [1000.0], []
    monkeypatch.setattr(keepawake.time, "monotonic", lambda: now[0])

    def refused(cmd, **kw):
        ran.append(cmd)
        return subprocess.Popen_(cmd and [sys.executable, "-c", "raise SystemExit(1)"], **kw)

    monkeypatch.setattr(subprocess, "Popen_", subprocess.Popen, raising=False)
    monkeypatch.setattr(keepawake.subprocess, "Popen", refused)
    k = keepawake.KeepAwake("linux")
    for _ in range(3):
        k.update(True)
        k._child.wait(20)
        k.update(True)
        now[0] += keepawake.RETRY_S + 1
    assert ["--no-ask-password" in c for c in ran] == [False, True, True] and ran[1][-1] == "cat"


def test_windows_asks_for_the_system_only_and_lets_go():
    flags = []
    k = keepawake.KeepAwake("windows", windows_state=lambda f: flags.append(f) or True)
    k.update(True)
    k.update(True)
    k.update(False)
    assert flags == [0x80000001, 0x80000000]            # never the display flag (2)


def test_the_system_helpers():
    mac, linux = keepawake.holder_command("macos"), keepawake.holder_command("linux")
    assert mac[:3] == ["caffeinate", "-i", "-w"] and linux[0] == "systemd-inhibit" and linux[-1] == "cat"
    assert "--what=sleep:idle" in linux


@pytest.mark.parametrize(("battery", "answer"), [(None, True), (NS(power_plugged=True), True),
                                                 (NS(power_plugged=False), False), (NS(power_plugged=None), False)])
def test_plugged_in(monkeypatch, battery, answer):
    import psutil

    monkeypatch.setattr(psutil, "sensors_battery", lambda: battery, raising=False)
    assert keepawake.plugged_in() is answer


@pytest.mark.gui
def test_the_window_holds_off_sleep_only_for_running_work_on_mains(services, qtbot, monkeypatch):  # noqa: F811
    from fstk.tools import process
    from fstk.ui import app

    monkeypatch.setattr(app.MainWindow, "check_catalog_age", lambda _self: None)     # no Archive refresh
    w = app.MainWindow(services, actor="op")
    qtbot.addWidget(w)
    asked = []
    w.keep_awake = NS(update=lambda wanted: asked.append(wanted) or wanted, release=lambda: asked.append("released"))
    state = {"busy": True, "moving": [], "mains": True}
    monkeypatch.setattr(w, "busy_here", lambda **k: state["busy"])
    monkeypatch.setattr(w, "transfers_here", lambda: state["moving"])
    monkeypatch.setattr(keepawake, "plugged_in", lambda: state["mains"])
    assert w.check_awake()
    state["mains"] = False
    assert not w.check_awake()
    state.update(mains=True, busy=False)
    assert not w.check_awake()
    state["moving"] = ["sending X"]
    assert w.check_awake()
    state.update(moving=[], busy=True)
    monkeypatch.setattr(process, "PAUSE", NS(is_paused=True))
    assert not w.check_awake()
    monkeypatch.setattr(process, "PAUSE", NS(is_paused=False))
    services.save_app_prefs({"keep_awake": False})
    assert not w.check_awake()
    monkeypatch.undo()
    w.close()
    assert asked[-1] == "released"


def test_the_linux_hold_ends_with_the_app_even_when_it_is_killed(tmp_path):
    """The helper reads a pipe from the app: a killed app closes it."""
    if sys.platform == "win32":
        pytest.skip("POSIX pipes")
    script = ("import sys, time\nfrom fstk.tools import keepawake as k\n"
              "k.holder_command = lambda s: [sys.executable, '-c', 'import sys; sys.stdin.read()']\n"
              "a = k.KeepAwake('linux'); a.update(True); print(a._child.pid, flush=True); time.sleep(60)\n")
    p = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    import psutil

    helper = psutil.Process(int(p.stdout.readline()))
    p.kill()
    p.wait()
    gone, alive = psutil.wait_procs([helper], timeout=10)
    assert not alive or alive[0].status() == psutil.STATUS_ZOMBIE


@pytest.mark.gui
def test_closing_the_window_stops_the_archive_catalog_refresh(services, qtbot, monkeypatch):  # noqa: F811
    """O29: a refresh still running when the app ended made Qt abort, or kept the closed app running."""
    import threading

    from fstk.ui import app

    started, stopped = threading.Event(), threading.Event()

    def refresh(cancel=None):
        started.set()
        if cancel.wait(20):
            stopped.set()
        raise RuntimeError("stopped")

    monkeypatch.setattr(services, "catalog_status", lambda: {"stale": True})
    monkeypatch.setattr(services, "refresh_catalog", refresh)
    w = app.MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.check_catalog_age()
    assert started.wait(10)
    w.close()
    assert stopped.wait(10)
    w.catalog_worker = None
    w.check_catalog_age()                                   # the start-up timer firing after the close
    assert w.catalog_worker is None

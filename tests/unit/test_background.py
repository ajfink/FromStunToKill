"""Slow questions beside the window (ADR 0044, Flex and Legion 2026-12-25)."""
from __future__ import annotations

import threading
import time

import pytest

from tests.unit.test_ui import services  # noqa: F401

pytestmark = pytest.mark.gui


def test_a_quick_answer_is_there_at_once_and_only_told_once(qtbot):
    from PySide6.QtWidgets import QWidget

    from fstk.ui import background

    w = QWidget()
    qtbot.addWidget(w)
    said, wrong = [], []
    background.ask(w, lambda: 7, said.append)
    assert said == [7]
    background.ask(w, lambda: 1 / 0, said.append, wrong.append)
    assert isinstance(wrong[0], ZeroDivisionError)
    qtbot.wait(50)
    assert said == [7] and len(wrong) == 1


def test_a_slow_answer_comes_on_the_windows_thread_and_a_closed_window_is_not_told(qtbot, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from shiboken6 import delete

    from fstk.ui import background

    monkeypatch.setattr(background, "WAIT_S", 0.01)
    gate, said = threading.Event(), []
    w, closed = QWidget(), QWidget()
    qtbot.addWidget(w)
    begun = time.monotonic()
    background.ask(w, gate.wait, lambda _v: said.append(threading.current_thread() is threading.main_thread()))
    background.ask(closed, gate.wait, lambda _v: said.append("closed"))
    assert time.monotonic() - begun < 1 and said == []
    delete(closed)
    gate.set()
    qtbot.waitUntil(lambda: bool(said), timeout=5000)
    qtbot.wait(50)
    assert said == [True]


def test_of_questions_asked_meanwhile_only_the_last_is_answered(qtbot, monkeypatch):
    from PySide6.QtWidgets import QWidget

    from fstk.ui import background

    monkeypatch.setattr(background, "WAIT_S", 0.01)
    w, gate, asked, said = QWidget(), threading.Event(), [], []
    qtbot.addWidget(w)
    line = background.Latest(w)

    def slow(n):
        asked.append(n)
        gate.wait(5)
        return n

    for n in range(5):
        line.ask(lambda n=n: slow(n), said.append)
    assert line.busy and asked == [0]
    gate.set()
    qtbot.waitUntil(lambda: said == [4], timeout=5000)
    assert asked == [0, 4] and not line.busy


def test_waiting_keeps_the_window_alive_and_gives_the_answer_or_the_error(qtbot, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QWidget

    from fstk.ui import background

    monkeypatch.setattr(background, "WAIT_S", 0.01)
    w, gate, seen = QWidget(), threading.Event(), []
    qtbot.addWidget(w)

    def alive():
        seen.append([t.windowTitle() for t in QApplication.topLevelWidgets() if t.isVisible()])
        gate.set()

    QTimer.singleShot(30, alive)
    assert background.waiting(w, "Reading…", lambda: gate.wait(5) and "answer") == "answer"
    assert ["One moment"] in seen
    with pytest.raises(OSError, match="gone"):
        background.waiting(w, "Reading…", lambda: (_ for _ in ()).throw(OSError("gone")))


def test_the_hand_off_window_opens_before_the_size_is_known_and_the_reading_keeps_the_window_alive(
        services, qtbot, monkeypatch):  # noqa: F811
    """Flex 2026-12-25: 69 s without an answer, on a disk that several downloads wrote to."""
    from PySide6.QtCore import QTimer

    from fstk.ui import background
    from fstk.ui.app import MainWindow
    from fstk.ui.machines_view import HandoffDialog
    from fstk.workspace.machines import MachineStatus, estimate

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    w.select_episode("DS9:S01E20")
    monkeypatch.setattr(background, "WAIT_S", 0.01)
    size, read, beats, handed = threading.Event(), threading.Event(), [], []
    monkeypatch.setattr(services, "peers", lambda: ["MAC-1"])
    monkeypatch.setattr(services, "together", lambda ep: [])
    monkeypatch.setattr(services, "remaining_stages", lambda ep: ("delivery", ["encode-final"]))
    monkeypatch.setattr(services, "handoff_estimates", lambda ep: (
        "delivery", [(MachineStatus("MAC-1", "MAC"), estimate(["encode-final"], {}))]))
    monkeypatch.setattr(services, "media_gib", lambda ep: size.wait(10) and 412.3)

    def exec_(dlg):
        assert "asking the drive" in dlg.send_media.text() and dlg.send_media.isChecked()
        dlg.tree.topLevelItem(0).setSelected(True)
        assert dlg.go.isEnabled()                                # nothing has to be waited for
        size.set()
        qtbot.waitUntil(lambda: "412.3 GiB" in dlg.send_media.text(), timeout=5000)
        assert dlg.chosen == "MAC-1" and dlg.send_media.isChecked()
        return 1

    def handoff(ep, **how):
        assert threading.current_thread() is not threading.main_thread()
        read.wait(10)
        handed.append((ep, how["to"], how["send_media"]))
        return {"to": how["to"], "snapshot": "s"}

    monkeypatch.setattr(HandoffDialog, "exec", exec_)
    monkeypatch.setattr(services, "handoff", handoff)
    monkeypatch.setattr(w, "move_media", lambda *a: None)
    QTimer.singleShot(60, lambda: (beats.append(1), read.set()))
    w.ask_handoff()
    assert beats and handed == [("DS9:S01E20", "MAC-1", True)]


def test_the_queues_space_line_waits_for_a_busy_drive_beside_the_window(services, qtbot, monkeypatch):  # noqa: F811
    from types import SimpleNamespace

    from fstk.ui import background
    from fstk.ui.app import MainWindow

    w = MainWindow(services, actor="op")
    qtbot.addWidget(w)
    panel, gate = w.queue_panel, threading.Event()
    monkeypatch.setattr(background, "WAIT_S", 0.01)

    def slow():
        gate.wait(10)
        return SimpleNamespace(line=lambda: "E:\\ short", short=True)

    panel.space_line.setText("as before")
    monkeypatch.setattr(panel, "forecast", slow)
    monkeypatch.setattr(panel, "recheck_space", lambda: [])
    panel._recheck_space()
    assert panel.space_line.text() == "as before — re-checked: no item is blocked by disk space"
    gate.set()
    qtbot.waitUntil(lambda: panel.space_line.text() == "E:\\ short — re-checked: no item is blocked by disk space",
                    timeout=5000)
    assert not panel.space_refresh.isHidden()


def test_the_parts_of_the_app_are_loaded_ahead(tmp_path, monkeypatch):
    """Legion 2026-12-25: the first click on Settings took 46 s, reading its parts from the shared folder."""
    import sys

    from fstk.core.frozen import freeze, load_ahead

    pkg = tmp_path / "aheadpkg"
    pkg.mkdir()
    for name, text in {"__init__": "", "a": "import os", "b": "x = 1", "broken": "import nothing_like_this", "cli": "",
                       "__main__": "raise SystemExit"}.items():
        (pkg / f"{name}.py").write_text(text)
    monkeypatch.syspath_prepend(str(tmp_path))
    finder = freeze(pkg, 1, lambda: 1)
    try:
        assert load_ahead(finder, ("aheadpkg.b", "aheadpkg.gone"), ("aheadpkg.cli",)) == 2
        assert {"aheadpkg.a", "aheadpkg.b"} < set(sys.modules)
        assert not {"aheadpkg.cli", "aheadpkg.__main__", "aheadpkg.broken"} & set(sys.modules)
    finally:
        sys.meta_path.remove(finder)
    assert load_ahead(None) == 0


def test_a_first_click_reads_no_file_of_the_app_after_loading_ahead():
    """PySide looks into a part's file when an import statement first names it, which ``importlib`` does not count as
    (Legion 2026-12-26: the add-episode window waited for the shared folder although it was loaded)."""
    import subprocess
    import sys
    import textwrap

    code = textwrap.dedent("""
        import inspect, sys
        from pathlib import Path
        from PySide6.QtWidgets import QApplication
        import fstk
        from fstk.core.frozen import freeze, load_ahead
        app = QApplication([])
        load_ahead(freeze(Path(fstk.__file__).parent, 1, lambda: 1), (), ("fstk.cli",))
        read, real = [], inspect.getsource
        inspect.getsource = lambda o: read.append(o) or real(o)
        from fstk.ui.settings import SettingsDialog
        from fstk.ui.picker import EpisodePicker
        from fstk.ui.dvd import DvdDialog
        sys.exit(str(read) if read else 0)
        """)
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=False)
    assert out.returncode == 0, out.stderr[-2000:]


def test_looks_at_the_shared_folder_run_one_after_the_other(qtbot):
    from PySide6.QtWidgets import QWidget

    from fstk.ui import background

    w, gate, now, most, said = QWidget(), threading.Event(), [], [], []
    qtbot.addWidget(w)
    lane = background.Lane(w)

    def look(name):
        now.append(name)
        most.append(len(now))
        gate.wait(5)
        now.remove(name)
        if name == "bad":
            raise OSError("gone")
        return name

    for _beat in range(3):                                       # a minute passes, and another, and it still reads
        for name in ("a", "bad", "c"):
            lane.ask(name, lambda n=name: look(n), said.append)
    gate.set()
    qtbot.waitUntil(lambda: len(said) == 3, timeout=5000)
    assert said == ["a", [], "c"] and max(most) == 1
    gate.clear()
    lane.ask("a", lambda: look("a"), said.append)
    qtbot.waitUntil(lambda: now == ["a"], timeout=5000)
    lane.ask("a", lambda: look("a"), said.append)                 # it runs: not again
    lane.ask("a", lambda: look("a"), said.append, again=True)     # somebody rang meanwhile: once more after it
    gate.set()
    qtbot.waitUntil(lambda: len(said) == 5, timeout=5000)

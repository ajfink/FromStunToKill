"""Slow questions beside the window (ADR 0044). A drive that is written to by several downloads takes seconds to say
which files it holds, and a shared folder on a busy network does too. Flex and Legion 2026-12-25: such questions, asked
on the window's own thread, made it "Not responding" for 20 to 69 seconds.

``ask`` hands the answer over when it comes; ``waiting`` is for something the person just asked for and that cannot go on
without the answer: a small notice, and the window stays alive. Both wait a moment first, so that a drive that answers
at once shows nothing of it.
"""
from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QEventLoop, QObject, Qt, Signal, Slot
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QVBoxLayout
from shiboken6 import isValid

LOG = logging.getLogger("fstk.background")
#: the window waits this long for an answer before it goes on without
WAIT_S = 0.15


class _Question:
    """What is asked, by whom, and the answer. The thread holds this and nothing of Qt: a window's object let go of
    last by another thread crashes the app."""

    def __init__(self, parent: QObject | None, fn, done, failed):
        self.parent, self.fn, self.done, self.failed = parent, fn, done, failed
        self.value: Any = None
        self.error: BaseException | None = None
        self.over = threading.Event()

    def work(self, bridge: _Bridge) -> None:
        try:
            self.value = self.fn()
        except Exception as exc:
            self.error = exc
        self.over.set()
        with contextlib.suppress(RuntimeError):              # the app is closing
            bridge.came.emit(self)

    def tell(self) -> None:
        """On the window's thread, once: a window that has closed meanwhile is not told."""
        parent, done, failed = self.parent, self.done, self.failed
        self.parent = self.fn = self.done = self.failed = None
        if done is None or (parent is not None and not isValid(parent)):
            return
        if self.error is None:
            done(self.value)
        elif failed is not None:
            failed(self.error)
        else:
            LOG.warning("a question in the background failed: %r", self.error)


class _Bridge(QObject):
    """Brings answers to the window's thread, where it lives. One for the whole app."""

    came = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.came.connect(self._came, Qt.ConnectionType.QueuedConnection)

    @Slot(object)
    def _came(self, question: _Question) -> None:
        question.tell()


_BRIDGE: list[_Bridge] = []


def _begin(parent: QObject | None, fn, done, failed) -> _Question:
    if not _BRIDGE or not isValid(_BRIDGE[0]):
        _BRIDGE[:] = [_Bridge()]
    q = _Question(parent, fn, done, failed)
    threading.Thread(target=q.work, args=(_BRIDGE[0],), name="ask", daemon=True).start()
    return q


def later(parent: QObject | None, fn: Callable[[], Any], done: Callable[[Any], None],
          failed: Callable[[BaseException], None] | None = None) -> None:
    """``done(answer)`` on the window's thread when it has come, never before this returns. Without ``failed`` an error
    is written to the log."""
    _begin(parent, fn, done, failed)


def ask(parent: QObject | None, fn: Callable[[], Any], done: Callable[[Any], None],
        failed: Callable[[BaseException], None] | None = None) -> None:
    """As ``later``, but an answer that takes no time is handed over before this returns."""
    q = _begin(parent, fn, done, failed)
    if q.over.wait(WAIT_S):
        q.tell()


class _Notice(QDialog):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("One moment")
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)
        lay = QVBoxLayout(self)
        label = QLabel(text)
        label.setWordWrap(True)
        label.setMinimumWidth(380)
        lay.addWidget(label)
        bar = QProgressBar()
        bar.setRange(0, 0)
        lay.addWidget(bar)

    def reject(self) -> None:
        """Escape: what is under way is not stopped half-way."""


def waiting(parent, text: str, fn: Callable[[], Any]) -> Any:
    """The answer of ``fn`` (or its exception), with ``text`` on screen meanwhile when it takes longer than a moment.
    Only from the window's thread, for something the person asked for."""
    loop = QEventLoop()
    said: list[Any] = []
    wrong: list[BaseException] = []

    def over(where: list, what: Any) -> None:
        where.append(what)
        loop.quit()

    q = _begin(None, fn, lambda v: over(said, v), lambda e: over(wrong, e))
    if q.over.wait(WAIT_S):
        q.tell()
    else:
        notice = _Notice(text, parent)
        notice.setWindowModality(Qt.WindowModality.ApplicationModal)
        notice.show()
        loop.exec()                                          # the answer is only told in here, so it cannot be missed
        notice.done(0)
        notice.deleteLater()
    if wrong:
        raise wrong[0]
    return said[0]


class Latest:
    """Questions of which only the last one matters (the line under a list while its rows are clicked through): one is
    under way at a time, and of those asked meanwhile only the newest follows it."""

    def __init__(self, parent: QObject):
        self.parent = parent
        self._busy = False
        self._next: tuple | None = None

    def ask(self, fn: Callable[[], Any], done: Callable[[Any], None],
            failed: Callable[[BaseException], None] | None = None) -> None:
        if self._busy:
            self._next = (fn, done, failed)
            return
        self._busy = True

        def over(tell: Callable[[Any], None] | None, value: Any) -> None:
            self._busy = False
            following, self._next = self._next, None
            if following is not None:
                self.ask(*following)
            elif tell is not None:
                tell(value)

        ask(self.parent, fn, lambda v: over(done, v), lambda e: over(failed, e))

    @property
    def busy(self) -> bool:
        return self._busy


class Lane:
    """Looks at the shared folder, one after the other on one thread at a time. Asked for every minute, on a folder that
    took minutes to answer they ran beside each other and made it slower still (Legion 2026-12-26). One that waits or runs
    already is not asked for again; with ``again`` it runs once more after the present one, which may have begun too
    early to see what is new."""

    def __init__(self, parent: QObject):
        self.parent = parent
        self._waiting: dict[str, tuple] = {}
        self._running = ""

    def ask(self, name: str, fn: Callable[[], Any], done: Callable[[Any], None], *, again: bool = False) -> None:
        """``done(answer)``, or ``done([])`` when it failed."""
        if name in self._waiting or (name == self._running and not again):
            return
        self._waiting[name] = (fn, done)
        self._next()

    def _next(self) -> None:
        if self._running or not self._waiting:
            return
        name = next(iter(self._waiting))
        fn, done = self._waiting.pop(name)
        self._running = name

        def over(value: Any) -> None:
            self._running = ""
            self._next()                                 # first: ``done`` may ask the person something
            done(value)

        def failed(exc: BaseException) -> None:
            LOG.debug("%s: %r", name, exc)
            over([])

        later(self.parent, fn, over, failed)

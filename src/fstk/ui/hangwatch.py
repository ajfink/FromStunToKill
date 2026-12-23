"""Notice when the window stops answering, and record where it is stuck (Minty 2026-12-23: "app.py is not responding"
for four minutes, force-quit, and nothing in the log said what it was waiting for).

A timer on the window's thread marks the time; a thread of its own looks at the mark. When it is older than
``LIMIT_S`` the window's stack goes into the log, once per stop, and how long it lasted when it answers again. Open
dialogs and menus keep the timer going, so they are never taken for a stop. A computer that slept is not one either:
the watching thread was late itself then.
"""
from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import QObject, QTimer

LOG = logging.getLogger("fstk.hang")
LIMIT_S = 10.0
LOOK_S = 2.0


class HangWatch(QObject):
    def __init__(self, parent: QObject | None = None, *, limit: float = LIMIT_S, look: float = LOOK_S):
        super().__init__(parent)
        self.limit, self.look = limit, look
        self._thread_id = threading.get_ident()
        self._mark = time.monotonic()
        self._stop = threading.Event()
        self.stuck_since: float | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(int(min(1.0, look) * 1000))
        self.timer.timeout.connect(self._beat)
        self._watcher = threading.Thread(target=self._watch, name="hang-watch", daemon=True)

    def start(self) -> None:
        self._mark = time.monotonic()
        self.timer.start()
        self._watcher.start()

    def stop(self) -> None:
        self._stop.set()
        self.timer.stop()

    def _beat(self) -> None:
        self._mark = time.monotonic()

    def _watch(self) -> None:
        from fstk.diagnostics import thread_stack

        last = time.monotonic()
        while not self._stop.wait(self.look):
            now = time.monotonic()
            slept, last = now - last > self.look + self.limit / 2, now
            if slept:                                    # this thread did not run either: the computer slept
                self._mark = now
                continue
            late = now - self._mark
            if self.stuck_since is None and late > self.limit:
                self.stuck_since = self._mark
                LOG.warning("the window has not answered for %.0f s; it is here:\n%s", late,
                            thread_stack(self._thread_id))
            elif self.stuck_since is not None and late <= self.limit:
                LOG.warning("the window answers again after %.0f s", self._mark - self.stuck_since)
                self.stuck_since = None

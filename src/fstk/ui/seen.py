"""What the window shows about files on a drive that may be slow (Minty 2026-12-25: its captures are on another computer's
drive, and every look at an episode asked that drive 20 to 30 questions, one after the other, on the window's own thread).

``get`` runs the question on another thread and waits for it only a moment. A drive that answers at once (a local one)
is read afresh every time, as before. From a slow one the window gets what was last known, or ``default``, and is told
(``on_change``) when the answer has come and it is another one. Off the window's thread, or in a program without a window,
the question is simply asked. Only for showing: whatever deletes or decides asks the drive itself.
"""
from __future__ import annotations

import contextlib
import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

LOG = logging.getLogger("fstk.seen")
WAIT_S = 0.15                       # the window waits this long for a first answer …
SLOW_S = 0.1                        # … and not at all for a question that last took longer than this
AGAIN_S = 5.0                       # a slow one is not asked again before this


class Seen:
    def __init__(self):
        self.on_change: Callable[[], None] | None = None        # set by the window; None: no window, ask directly
        self._lock = threading.Lock()
        self._known: dict[Any, tuple[Any, float, float]] = {}   # question → (answer, when, how long it took)
        self._asked: set[Any] = set()
        self._slow_until = 0.0

    def get(self, key: Any, ask: Callable[[], Any], default: Any, *, same: Callable[[Any], Any] = lambda v: v) -> Any:
        """``same``: the part of an answer that must differ for the window to be told (a file growing need not)."""
        if self.on_change is None or threading.current_thread() is not threading.main_thread():
            return ask()
        now = time.monotonic()
        with self._lock:
            known = self._known.get(key)
            if key in self._asked or (known and known[2] > SLOW_S and now - known[1] < AGAIN_S):
                return known[0] if known else default
            self._asked.add(key)
        shown = known[0] if known else default
        done, told = threading.Event(), [False]

        def work() -> None:
            start, ok, value = time.monotonic(), False, None
            try:
                value, ok = ask(), True
            except Exception:
                LOG.debug("not answered: %s", key, exc_info=True)
            took = time.monotonic() - start
            with self._lock:
                self._asked.discard(key)
                if ok:
                    self._known[key] = (value, time.monotonic(), took)
                late = told[0]
            done.set()
            if late and ok and same(value) != same(shown) and (tell := self.on_change) is not None:
                with contextlib.suppress(RuntimeError):         # the window has closed
                    tell()

        threading.Thread(target=work, name="look-at-files", daemon=True).start()
        slow = now < self._slow_until or (known is not None and known[2] > SLOW_S)
        if not (done.wait(0 if slow else WAIT_S)):
            with self._lock:
                if key in self._asked:                          # (it may have answered this very moment)
                    told[0] = True
                    self._slow_until = time.monotonic() + 2.0   # the next questions probably go to the same drive
                    return shown
        with self._lock:
            return self._known[key][0] if key in self._known else shown

    def forget(self) -> None:
        """Files were changed from here: the next look asks again."""
        with self._lock:
            self._known.clear()


def files_in(folder: Path) -> dict[str, int] | None:
    """{file name: size} of a folder's own files; None: there is no such folder."""
    try:
        return {p.name: p.stat().st_size for p in Path(folder).iterdir() if p.is_file()}
    except (FileNotFoundError, NotADirectoryError):
        return None

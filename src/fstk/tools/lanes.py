"""How many files of one Archive item download at once: tried out during the download, not fixed (ADR 0035).

The Archive's speed is per connection on some days and shared between a caller's connections on others. A download
starts with two files. When that has been measured, a third is added, and then a fourth; each stays only while the
total speed rises by a tenth or more. If the Archive refuses connections (HTTP 429 or 503), the download goes back to
two and stays there. The files keep their order, so captures still complete one after the other.

A file that has to give way keeps what it has and its running checksum: it carries on later without reading its
partial data again.
"""
from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

LOG = logging.getLogger("fstk.archive")
START, MOST = 2, 4
SETTLE_S = 60.0            # after a change: new connections get up to speed
MEASURE_S = 180.0          # how long a number of files is measured
WORTH = 1.10               # one more file stays only when the total speed rises by this much
AGAIN_S = 60 * 60.0        # try again after this long: the Archive's speed changes through the day


class Lanes:
    def __init__(self, most: int = MOST, *, start: int = START, clock: Callable[[], float] = time.monotonic,
                 changed: Callable[[str], None] | None = None):
        self.most = max(1, most)
        self.limit = self.least = min(start, self.most)
        self.clock, self.changed = clock, changed or (lambda text: None)
        self.refusals = 0
        self.best = self.limit
        self._cond = threading.Condition()
        self._holders: list[str] = []              # in the order they started; the newest gives way first
        self._paused: list[str] = []               # gave way: they come before any file not begun yet
        self._moving: set[str] = set()             # receiving (not re-reading, not without a connection)
        self._base: float | None = None            # the speed with one file fewer, while one more is tried
        self._rest_until: float | None = None      # settled: nothing is tried before this time
        self._total = 0
        self._mark: tuple[float, int] | None = None     # (when, bytes) the measurement starts from
        self._ready_at: float | None = None

    # ------------------------------------------------------------------ a file's place
    def acquire(self, name: str, stop=None) -> bool:
        """Wait for a place; False when ``stop`` was set first. A file that has one keeps it."""
        with self._cond:
            while name not in self._holders:
                if stop is not None and stop.is_set():
                    return False
                if len(self._holders) < self.limit and (name in self._paused or not self._paused):
                    if name in self._paused:
                        self._paused.remove(name)
                    self._holders.append(name)
                    self._restart()
                    break
                self._cond.wait(0.2)
            return True

    def release(self, name: str, *, paused: bool = False) -> None:
        with self._cond:
            if name in self._holders:
                self._holders.remove(name)
            self._moving.discard(name)
            if paused and name not in self._paused:
                self._paused.append(name)
            elif not paused and name in self._paused:
                self._paused.remove(name)
            self._restart()
            self._cond.notify_all()

    def must_yield(self, name: str) -> bool:
        with self._cond:
            return len(self._holders) > self.limit and self._holders[-1] == name

    @property
    def active(self) -> int:
        with self._cond:
            return max(1, len(self._holders))

    # ------------------------------------------------------------------ what the download reports
    def lost(self, name: str) -> None:
        """No connection for this file right now: nothing is measured until it moves again."""
        with self._cond:
            self._moving.discard(name)
            self._restart()

    def refused(self, name: str) -> None:
        """The Archive refused a connection as one too many: back to the number it always took, for good."""
        with self._cond:
            self.refusals += 1
            self._moving.discard(name)
            if self.limit > self.least:
                self.limit = self.best = self.least
                text = f"the Archive refused another connection: back to {self.limit} files at once"
            else:
                text = ""
            self.most = min(self.most, self.least)
            self._base = None
            self._restart()
        if text:
            LOG.warning("Archive download: %s", text)
            self.changed(text)

    def moved(self, name: str, nbytes: int) -> None:
        text = ""
        with self._cond:
            self._moving.add(name)
            self._total += nbytes
            now = self.clock()
            if self.most <= self.least:
                return
            if len(self._holders) != self.limit or len(self._moving) != self.limit:
                self._restart()                    # not the number this is about (files ran out, one re-reads its data)
                return
            if self._ready_at is None:
                self._ready_at = now + SETTLE_S
            if now < self._ready_at or (self._rest_until is not None and now < self._rest_until):
                return
            if self._mark is None:
                self._mark = (now, self._total)
                return
            took = now - self._mark[0]
            if took < MEASURE_S:
                return
            text = self._judge((self._total - self._mark[1]) / took, now)
        if text:
            LOG.info("Archive download: %s", text)
            self.changed(text)

    # ------------------------------------------------------------------ under the lock
    def _restart(self) -> None:
        self._mark = self._ready_at = None

    def _judge(self, rate: float, now: float) -> str:
        base, self._base, self._rest_until = self._base, None, None
        self._restart()
        if base is not None and rate < base * WORTH:
            self.limit -= 1
            self._rest_until = now + AGAIN_S
            return (f"{self.limit + 1} files at once are not faster ({rate / 1e6:.1f} against {base / 1e6:.1f} MB/s): "
                    f"back to {self.limit}")
        self.best = self.limit
        gain = "" if base is None else f"{self.limit} files at once are {rate / base - 1:.0%} faster"
        if self.limit < self.most:
            self._base = rate
            self.limit += 1
            self._cond.notify_all()
            return f"{gain + '; ' if gain else ''}trying {self.limit} files at once ({rate / 1e6:.1f} MB/s so far)"
        self._rest_until = now + AGAIN_S
        return gain

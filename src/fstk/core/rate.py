"""Transfer rate and time left, for downloads and media transfers (owner 2026-12-14, plan of 2026-12-12).

``RateEstimator`` is fed byte counts with the kind of work going on: moving bytes (``move``), reading files
already here (``check``), or waiting (``wait``: a retry, a pause). Only time spent moving counts toward the
rate, and only bytes moved in this run (a resumed download does not count what was already on disk).

The rate shown blends the last ``WINDOW_S`` seconds (a change shows quickly) with the whole run (it stays steady). The
time left goes by the last hour (``STEADY_S``): on 17 downloads of four hours and more that was as close as the shown
rate, and it moved about five times less from one look to the next (ADR 0037). A time left is given only with a basis: ``MIN_MOVING_S`` of moving and ``MIN_BYTES`` moved. After ``STALL_S`` with no
bytes while moving it says "stalled" instead of a time. The figure a person sees is updated at most every
``SHOW_EVERY_S`` and only when it changed noticeably, so it does not jitter.

No Qt, no I/O: tested with a fake clock.
"""
from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

WINDOW_S = 60.0
STEADY_S = 3600.0
STEADY_FROM_S = 300.0          # moving for less than this: the shown rate is all there is
SAMPLE_S = 10.0
MIN_MOVING_S = 10.0
MIN_BYTES = 64 * 1024 * 1024
STALL_S = 30.0
SHOW_EVERY_S = 5.0
MB = 1_000_000                 # rates are shown in MB/s (owner 2026-12-14)
GIB = 1024 ** 3

MOVE, CHECK, WAIT = "move", "check", "wait"


@dataclass
class RateEstimator:
    clock: Callable[[], float] = time.monotonic
    done: int | None = None               # bytes done (moving phase), as last reported
    total: int | None = None
    phase: str = MOVE
    moved: int = 0                        # bytes moved in this run
    moving_s: float = 0.0                 # seconds spent in the moving phase
    _last_t: float | None = None
    _last_progress_t: float | None = None
    _window: deque = field(default_factory=deque)       # (moving seconds, moved bytes)
    _hour: deque = field(default_factory=deque)         # the same, one sample every ``SAMPLE_S``, over ``STEADY_S``
    _shown: float | None = None
    _shown_t: float | None = None

    def update(self, done: int, total: int | None = None, phase: str = MOVE) -> None:
        now = self.clock()
        if self._last_t is not None and self.phase == MOVE:
            self.moving_s += now - self._last_t                # the time since the last report was spent moving
        self._last_t = now
        if total is not None:
            self.total = int(total)                            # a total that grows (copies raised) just changes
        if phase == MOVE:
            if self.done is not None and done > self.done:
                self.moved += done - self.done
                self._last_progress_t = now
            elif self.done is None or self._last_progress_t is None:
                self._last_progress_t = now                    # the first word: a baseline, nothing moved yet
            self.done = int(done)
            self._window.append((self.moving_s, self.moved))
            while self._window and self.moving_s - self._window[0][0] > WINDOW_S:
                self._window.popleft()
            if not self._hour or self.moving_s - self._hour[-1][0] >= SAMPLE_S:
                self._hour.append((self.moving_s, self.moved))
                while len(self._hour) > 2 and self.moving_s - self._hour[1][0] >= STEADY_S:
                    self._hour.popleft()
        elif self.phase == MOVE:
            self._last_progress_t = None                       # leaving the moving phase: no stall is building up
        self.phase = phase

    def rebase(self, done: int, total: int | None = None) -> None:
        """A new byte counter (another total): take ``done`` as the baseline without counting the jump as moved.

        Owner 2026-12-21: the sidecars' counter (MB) was followed by the item's (hundreds of GiB, from what was
        already on disk), and the jump read as 981 MB/s while the files moved at 3–4 MB/s each."""
        self.done = int(done)
        if total is not None:
            self.total = int(total)

    def rate(self) -> float | None:
        """Bytes per second, or None without a basis."""
        if self.moving_s < MIN_MOVING_S or self.moved < MIN_BYTES:
            return None
        whole = self.moved / self.moving_s
        if len(self._window) >= 2:
            (t0, b0), (t1, b1) = self._window[0], self._window[-1]
            if t1 - t0 >= MIN_MOVING_S:
                return 0.5 * (b1 - b0) / (t1 - t0) + 0.5 * whole
        return whole

    def steady(self) -> float | None:
        """Bytes per second over the last hour of moving, for a time left; the shown rate until there is enough."""
        if self._hour:
            t0, b0 = self._hour[0]
            if self.moving_s - t0 >= STEADY_FROM_S:
                return (self.moved - b0) / (self.moving_s - t0)
        return self.rate()

    def stalled_for(self) -> float | None:
        """Seconds without a byte while moving, once that is past ``STALL_S``."""
        if self.phase != MOVE or self._last_progress_t is None:
            return None
        quiet = self.clock() - self._last_progress_t
        return quiet if quiet >= STALL_S else None

    def remaining(self) -> float | None:
        """Seconds left at the current rate, or None (no basis, stalled, or no total)."""
        rate = self.steady()
        if rate is None or not rate > 0 or self.total is None or self.done is None or self.stalled_for():
            return None
        return max(0, self.total - self.done) / rate

    def shown_remaining(self) -> float | None:
        """``remaining`` steadied for display: changed at most every ``SHOW_EVERY_S``, and only when it moved by
        more than a tenth (or a minute)."""
        now = self.clock()
        value = self.remaining()
        if value is None:
            self._shown = self._shown_t = None
            return None
        if self._shown is None or self._shown_t is None:
            self._shown, self._shown_t = value, now
            return value
        aged = self._shown - (now - self._shown_t)                # what the shown figure means now
        if now - self._shown_t >= SHOW_EVERY_S and abs(value - aged) > max(60.0, 0.1 * value):
            self._shown, self._shown_t = value, now
            return value
        return max(0.0, aged)


def about(seconds: float | None) -> str:
    """'about 2 h 10 min', 'about 6 min', 'under a minute'; '' without a figure."""
    if seconds is None:
        return ""
    s = max(0.0, float(seconds))
    if s < 60:
        return "under a minute"
    minutes = round(s / 60)
    if minutes < 60:
        return f"about {minutes} min"
    h, m = divmod(round(s / 300) * 5, 60)                     # to 5 minutes past an hour
    return f"about {h} h" + (f" {m:02d} min" if m else "")


#: where a download's true time left lay for the middle half of the estimates (17 downloads, 24 December): the Archive's
#: speed changes through the day, and one figure would promise more than anybody knows
DOWNLOAD_RANGE = (0.8, 1.4)


def download_span(seconds: float, after: float = 0.0) -> str:
    """"3–5 h", "25–45 min" for a download's time left; ``after``: what follows it, which is known better."""
    low, high = (max(0.0, seconds) * k + after for k in DOWNLOAD_RANGE)
    if high < 90 * 60:
        lo, hi = max(5, round(low / 300) * 5), max(10, round(high / 300) * 5)
        return f"{lo}–{hi} min"

    def hours(s: float) -> str:
        whole, half = divmod(max(1, round(s / 1800)), 2)
        return (str(whole) if whole else "") + ("½" if half else "")
    a, b = (hours(low), hours(high)) if high < 8 * 3600 else (str(max(1, round(low / 3600))), str(round(high / 3600)))
    return f"{a}–{b} h"


def speed(rate: float | None) -> str:
    """'46 MB/s', '2.4 MB/s', '' without a rate."""
    if rate is None:
        return ""
    mbs = rate / MB
    return f"{mbs:.0f} MB/s" if mbs >= 10 else f"{mbs:.1f} MB/s"


def sizes(done: int | None, total: int | None) -> str:
    """'152.3 of 410.0 GiB'."""
    if done is None or total is None:
        return ""
    return f"{done / GIB:.1f} of {total / GIB:.1f} GiB"


def line(est: RateEstimator, *, left: bool = True) -> str:
    """'152.3 of 410.0 GiB · 46 MB/s · about 1 h 35 min left', 'stalled 45 s', or what can be said."""
    parts = [sizes(est.done, est.total)]
    stall = est.stalled_for()
    if stall is not None:
        parts.append(f"stalled {int(stall)} s")
    else:
        parts.append(speed(est.rate()))
        if left and (r := est.shown_remaining()) is not None:
            parts.append(f"{about(r)} left")
    return " · ".join(p for p in parts if p)


# ------------------------------------------------------------------ usual speeds (history)
#: the ways bytes move, each with its own usual speed per machine (owner 2026-12-14, ETA plan part 3)
ARCHIVE, TO_SHARE, FROM_SHARE, DIRECT = "archive", "to-share", "from-share", "direct"
ROUTES = {ARCHIVE: "download from the Internet Archive", TO_SHARE: "send into the shared folder",
          FROM_SHARE: "bring over from the shared folder", DIRECT: "fetch directly over the network"}


def worth_keeping(moved: int, seconds: float) -> bool:
    """A run says something about a machine's usual speed only with a basis (as for a time left)."""
    return moved >= MIN_BYTES and seconds >= MIN_MOVING_S


def time_for(nbytes: int | float | None, rate: float | None) -> float | None:
    """Seconds to move ``nbytes`` at ``rate`` bytes/s; None without both."""
    if not nbytes or not rate or rate <= 0:
        return None
    return float(nbytes) / rate


def at_usual(nbytes: int | float | None, rate: float | None, *, who: str = "this machine's") -> str:
    """'about 2 h 20 min at this machine's usual 50 MB/s', or 'no estimate yet' without a measured speed."""
    t = time_for(nbytes, rate)
    if t is None:
        return "no estimate yet" if nbytes else ""
    return f"{about(t)} at {who} usual {speed(rate)}"

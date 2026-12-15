"""Frames per second for any progress message that counts frames (owner 2026-12-15: "for all steps that measure
frames, can we get a FPS measure? Currently some have it, some don't").

The tools that print their own speed (vspipe, FFmpeg's status line) keep theirs. Everything else that says how far
it is in frames — Orc's frame maps ("frame 7,808 of 82,093") and stacker, FFmpeg's ``-progress`` lines, fstk's own
scans ("scanning frame 1200/65282") — gets a rate measured from the counts the step reports over the last
``WINDOW_S`` seconds. The count going backwards, a different total or a different kind of message starts the
measurement afresh (a step with several passes, or one file after another).
"""
from __future__ import annotations

import re
import time
from collections import deque
from collections.abc import Callable

#: "frame 1234/83335", "frame 7,808 of 82,093", "frames 1200/65282", "frame 1,200 of about 54,000"
FRAMES = re.compile(r"\bframes?\s+(\d[\d,]*)\s*(?:/|of)\s*(?:about\s+)?(\d[\d,]*)", re.IGNORECASE)
HAS_RATE = re.compile(r"\bfps\b", re.IGNORECASE)
WINDOW_S = 15.0       # long enough to smooth Orc's block-wise counts, short enough to follow a change of pace
MIN_SPAN_S = 2.0      # no figure until the count has run this long


def fps_text(fps: float) -> str:
    return f"{fps:.0f} fps" if fps >= 100 else f"{fps:.1f} fps"


class FrameRateMeter:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self._samples: deque[tuple[float, int]] = deque()
        self._key: tuple[str, int] | None = None

    def annotate(self, message: str) -> str:
        """``message`` with `` · N fps`` added when it counts frames, says no speed of its own, and the rate is
        known yet."""
        m = FRAMES.search(message or "")
        if not m:
            return message
        done, total = int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))
        # the words before the count name the pass; numbers in them (Orc's "9%", "(2 of 6)") change as it goes
        key = (re.sub(r"[\d.,]+%?", "#", message[:m.start()]).strip(), total)
        now = self.clock()
        if key != self._key or (self._samples and done < self._samples[-1][1]):
            self._samples.clear()
            self._key = key
        self._samples.append((now, done))
        while len(self._samples) > 2 and now - self._samples[0][0] > WINDOW_S:
            self._samples.popleft()
        if HAS_RATE.search(message):
            return message
        t0, f0 = self._samples[0]
        if now - t0 < MIN_SPAN_S or done <= f0:
            return message
        return f"{message} · {fps_text((done - f0) / (now - t0))}"

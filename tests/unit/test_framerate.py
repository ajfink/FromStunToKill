"""Frames per second on every progress message that counts frames (owner 2026-12-15)."""
from __future__ import annotations

from fstk.core.framerate import FrameRateMeter
from fstk.stages.base import StageContext


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_a_frame_count_gets_its_rate_once_it_has_run_a_while():
    c = Clock()
    m = FrameRateMeter(clock=c)
    assert m.annotate("scanning frame 0/65282") == "scanning frame 0/65282"
    c.t = 1.0
    assert m.annotate("scanning frame 30/65282") == "scanning frame 30/65282"          # under 2 s: no figure yet
    c.t = 4.0
    assert m.annotate("scanning frame 120/65282") == "scanning frame 120/65282 · 30.0 fps"
    c.t = 104.0
    assert m.annotate("scanning frame 60120/65282").endswith(" · 600 fps")              # ≥ 100: no decimals


def test_orc_counts_and_percentages_in_the_words_do_not_restart_the_measurement():
    c = Clock()
    m = FrameRateMeter(clock=c)
    m.annotate("refresh pass 1: Frame Map L1 (1 of 6) 9% — Extracting VBI, frame 7,808 of 82,093")
    c.t = 10.0
    out = m.annotate("refresh pass 1: Frame Map L1 (1 of 6) 11% — Extracting VBI, frame 9,808 of 82,093")
    assert out.endswith(" · 200 fps")
    c.t = 20.0                              # the next capture: a new total and name, so the rate starts again
    assert m.annotate("refresh pass 1: Frame Map M1 (2 of 6) 0% — Extracting VBI, frame 100 of 83,027").endswith(
        "83,027")


def test_a_message_with_its_own_speed_or_no_count_is_left_alone_and_a_restart_resets():
    c = Clock()
    m = FrameRateMeter(clock=c)
    m.annotate("encoding frame 100/65282 · 11.54 fps")
    c.t = 5.0
    assert m.annotate("encoding frame 160/65282 · 11.60 fps") == "encoding frame 160/65282 · 11.60 fps"
    assert m.annotate("muxing") == "muxing"
    m.annotate("decoding x.ldf: frame 5,000 of about 50,000")
    c.t = 9.0
    assert m.annotate("decoding x.ldf: frame 1,000 of about 50,000") == "decoding x.ldf: frame 1,000 of about 50,000"
    c.t = 13.0
    assert m.annotate("decoding x.ldf: frame 1,400 of about 50,000").endswith(" · 100 fps")


def test_the_stage_context_adds_the_rate_to_what_it_reports():
    c = Clock()
    seen = []
    ctx = StageContext(profile=None, episode=None, store=None, actor="t",
                       progress=lambda msg, frac, **_: seen.append(msg), frame_rate=FrameRateMeter(clock=c))
    ctx.report(0.1, "verifying frame 1000/65282")
    c.t = 10.0
    ctx.report(0.2, "verifying frame 6000/65282")
    assert seen == ["verifying frame 1000/65282", "verifying frame 6000/65282 · 500 fps"]

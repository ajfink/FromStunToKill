"""The transfer rate and time-left estimator (owner 2026-12-14)."""
from __future__ import annotations

import pytest

from fstk.core.rate import CHECK, GIB, MB, MOVE, WAIT, RateEstimator, about, line, speed


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def step(self, s):
        self.t += s


def feed(est, clock, start, rate, seconds, total, phase=MOVE, every=1.0):
    done = start
    for _ in range(int(seconds / every)):
        clock.step(every)
        done += int(rate * every)
        est.update(done, total, phase)
    return done


def test_a_steady_rate_gives_a_time_left_after_the_basis():
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 100 * GIB)
    assert est.remaining() is None
    done = feed(est, c, 0, 50 * MB, 5, 100 * GIB)
    assert est.rate() is None                                 # under 10 s of moving
    done = feed(est, c, done, 50 * MB, 30, 100 * GIB)
    assert est.rate() == pytest.approx(50 * MB, rel=0.01)
    assert est.remaining() == pytest.approx((100 * GIB - done) / (50 * MB), rel=0.01)


def test_a_slowdown_shows_within_a_minute():
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 400 * GIB)
    done = feed(est, c, 0, 80 * MB, 600, 400 * GIB)
    feed(est, c, done, 20 * MB, 60, 400 * GIB)
    assert est.rate() < 55 * MB                               # whole-run average alone would still be ~74 MB/s


def test_a_resumed_download_does_not_count_what_was_already_on_disk():
    c = Clock()
    est = RateEstimator(c)
    est.update(200 * GIB, 400 * GIB)                          # first word after a resume
    feed(est, c, 200 * GIB, 40 * MB, 30, 400 * GIB)
    assert est.rate() == pytest.approx(40 * MB, rel=0.01) and est.moved == pytest.approx(30 * 40 * MB, rel=0.01)


def test_a_stall_says_stalled_instead_of_a_time():
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 10 * GIB)
    done = feed(est, c, 0, 50 * MB, 30, 10 * GIB)
    for _ in range(35):
        c.step(1)
        est.update(done, 10 * GIB)
    assert est.stalled_for() is not None and est.remaining() is None
    assert "stalled 35 s" in line(est)


def test_checking_and_waiting_do_not_count_towards_the_rate():
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 10 * GIB)
    done = feed(est, c, 0, 50 * MB, 20, 10 * GIB)
    for _ in range(120):                                       # 2 min reading files already here, then a retry wait
        c.step(1)
        est.update(done, 10 * GIB, CHECK if _ < 60 else WAIT)
    assert est.stalled_for() is None
    est.update(done, 10 * GIB, MOVE)
    feed(est, c, done, 50 * MB, 20, 10 * GIB)
    assert est.rate() == pytest.approx(50 * MB, rel=0.05)


def test_a_total_that_grows_keeps_the_rate():
    """CP199: raising the copy count during a run makes the download bigger."""
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 100 * GIB)
    done = feed(est, c, 0, 50 * MB, 30, 100 * GIB)
    before = est.rate()
    est.update(done, 300 * GIB)
    assert est.rate() == pytest.approx(before) and est.remaining() > (250 * GIB) / (60 * MB)


def test_the_shown_figure_does_not_jitter():
    c = Clock()
    est = RateEstimator(c)
    est.update(0, 100 * GIB)
    done = feed(est, c, 0, 50 * MB, 30, 100 * GIB)
    first = est.shown_remaining()
    c.step(1)
    est.update(done + int(55 * MB), 100 * GIB)                 # a little faster for a second
    assert est.shown_remaining() == pytest.approx(first - 1, abs=0.01)     # counts down, does not jump


def test_display_rounding():
    assert about(None) == "" and about(30) == "under a minute" and about(6 * 60 + 10) == "about 6 min"
    assert about(2 * 3600 + 9 * 60) == "about 2 h 10 min" and about(3600 + 30) == "about 1 h"
    assert speed(46.4 * MB) == "46 MB/s" and speed(2.44 * MB) == "2.4 MB/s"


def test_a_usual_speed_gives_a_time_or_says_there_is_none():
    from fstk.core.rate import GIB, MB, at_usual

    assert at_usual(410 * GIB, 50 * MB) == "about 2 h 25 min at this machine's usual 50 MB/s"
    assert at_usual(410 * GIB, None) == "no estimate yet"
    assert at_usual(0, 50 * MB) == ""


def test_a_finished_hand_off_copy_names_its_route():
    from fstk.ui.app import transfer_route

    assert transfer_route("send", {}) == "to-share"
    assert transfer_route("bring", {"media": [{"how": "directly from PC over the network"}]}) == "direct"
    assert transfer_route("bring", {"media": [{"how": "through the shared folder, checked"}]}) == "from-share"
    assert transfer_route("bring", {"media": [{"how": "directly from W:\\x"}]}) == ""

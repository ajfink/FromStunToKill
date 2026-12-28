"""ADR 0035 (owner 2026-12-24, S3): more files at once only while that is faster; back off when the Archive refuses."""
from __future__ import annotations

import hashlib
import threading
import time
import urllib.error

import pytest

from fstk.tools import archive_http, lanes
from fstk.tools.archive_http import ArchiveClient, RemoteFile, Selection
from fstk.tools.lanes import AGAIN_S, MEASURE_S, SETTLE_S, Lanes


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


def run_for(la, clock, seconds, speed):
    """Every file with a place receives ``speed(n)`` bytes a second (n files at once)."""
    for _ in range(int(seconds / 5)):
        clock.now += 5
        for name in list(la._holders):
            if la.must_yield(name):
                la.release(name, paused=True)
                continue
            la.moved(name, int(speed(len(la._holders)) * 5))
        for name in ("a", "b", "c", "d"):          # the workers: whoever may start does
            if name not in la._holders and len(la._holders) < la.limit and (name in la._paused or not la._paused):
                la.acquire(name)


def start(**kw):
    clock, said = Clock(), []
    la = Lanes(clock=clock, changed=said.append, **kw)
    la.acquire("a")
    la.acquire("b")
    return la, clock, said


ONCE = SETTLE_S + MEASURE_S + 30


def test_more_files_stay_while_each_connection_has_its_own_speed():
    la, clock, said = start()
    run_for(la, clock, 4 * ONCE, lambda n: 3e6)
    assert la.limit == 4 and la.active == 4
    assert "trying 3 files at once (6.0 MB/s so far)" in said[0] and "50% faster" in said[1]


def test_a_shared_speed_goes_back_to_two_and_is_tried_again_an_hour_later():
    la, clock, said = start()
    run_for(la, clock, 3 * ONCE, lambda n: 6e6 / n)
    assert la.limit == 2 and la.active == 2 and "not faster" in said[1] and len(said) == 2
    assert la._holders == ["a", "b"] and la._paused == ["c"]           # the newest gave way, and is next
    run_for(la, clock, AGAIN_S - 4 * ONCE, lambda n: 6e6 / n)
    assert len(said) == 2                                              # not tried all the time
    run_for(la, clock, 6 * ONCE, lambda n: 3e6)                        # the Archive has more to give now
    assert la.limit == 4


def test_a_refused_connection_goes_back_to_two_for_good():
    la, clock, said = start()
    run_for(la, clock, 2 * ONCE, lambda n: 3e6)
    assert la.limit > 2
    la.refused("c")
    assert la.limit == 2 and "refused" in said[-1]
    run_for(la, clock, 2 * AGAIN_S, lambda n: 3e6)
    assert la.limit == 2 and la.active == 2


def test_nothing_is_measured_while_a_file_has_no_connection_or_rereads_its_data():
    la, clock, said = start()
    for _ in range(200):                                # b never receives anything
        clock.now += 5
        la.moved("a", 10 ** 7)
    assert not said and la.limit == 2


class Shared:
    """An Archive whose speed is shared by its connections, or not; the third at once may be refused."""

    def __init__(self, payloads, *, shared=False, refuse=False):
        self.payloads, self.shared, self.refuse = payloads, shared, refuse
        self.open_now, self.peak, self.ranges, self.lock = 0, 0, [], threading.Lock()
        self.now = 0.0

    def __call__(self, req, timeout):
        name = req.full_url.rsplit("/", 1)[-1]
        have = int((req.get_header("Range") or "bytes=0-").split("=")[1].rstrip("-"))
        with self.lock:
            if self.refuse and self.open_now >= 2:
                raise urllib.error.HTTPError(req.full_url, 503, "Slow Down", {}, None)
            self.open_now += 1
            self.peak = max(self.peak, self.open_now)
            self.ranges.append((name, have))
        outer = self

        class Body:
            status = 206 if have else 200
            at = have

            def __enter__(self):
                return self

            def __exit__(self, *_):
                with outer.lock:
                    outer.open_now -= 1

            def read(self, _n):
                time.sleep(0.004 * (outer.open_now if outer.shared else 1))
                block = outer.payloads[name][self.at:self.at + 1000]
                self.at += len(block)
                with outer.lock:
                    outer.now += len(block) / 1000 * 0.004 / (1 if outer.shared else outer.open_now)
                return block

        return Body()

    def clock(self) -> float:
        """Time as the data tells it: 1000 bytes take 4 ms, on one shared line or on each connection of its own. The real
        clock will not do: the computers on GitHub stand still now and then, and one file more then looked faster on a
        shared line (Windows) or slower on lines of its own (Mac)."""
        with self.lock:
            return self.now


@pytest.mark.parametrize("how", ["own", "shared", "refuse"])
def test_a_whole_item(tmp_path, monkeypatch, how):
    monkeypatch.setattr(lanes, "SETTLE_S", 0.03)
    monkeypatch.setattr(lanes, "MEASURE_S", 0.4 if how == "shared" else 0.2)    # a few blocks on their way count for little
    payloads = {f"L{i}.efm": bytes([i]) * 200_000 for i in range(1, 6)}
    files = tuple(RemoteFile(n, len(b), hashlib.md5(b).hexdigest()) for n, b in payloads.items())
    net = Shared(payloads, shared=how == "shared", refuse=how == "refuse")
    real = lanes.Lanes.__init__
    monkeypatch.setattr(lanes.Lanes, "__init__", lambda self, *a, **kw: real(self, *a, **{**kw, "clock": net.clock}))
    said, states = [], []
    ArchiveClient(opener=net, retry_delay=0.01).download_item(
        Selection("item", "title", files), tmp_path, source_url="x", at_once=said.append,
        file_state=lambda name, have, size, state: states.append((name, state)))
    for n, b in payloads.items():
        assert (tmp_path / n).read_bytes() == b                       # whole, and its MD5 was checked
    assert any("trying 3 files at once" in s for s in said), said
    if how == "own":
        assert net.peak > 2
        assert all(have == 0 for _n, have in net.ranges)
    if how == "shared":                                               # the third gave way and carried on later
        assert any("back to 2" in s for s in said) and any(s == "queued" for _n, s in states)
        assert any(have > 0 for _n, have in net.ranges)
    if how == "refuse":
        assert net.peak == 2 and any("refused" in s for s in said)
    assert archive_http.MAX_PARALLEL_DOWNLOADS == 4 and lanes.START == 2

"""Two windows, or two steps, that save at the same moment (deep analysis 4, 2026-12-24; ADR 0039)."""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from fstk.core import fsio
from fstk.core.fsio import LockBusyError, system_lock
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.manifest.store import ManifestStore
from fstk.workflow import engine as engine_mod
from fstk.workflow.queue import QueueStore

ROOT = Path(__file__).resolve().parents[2]


def _other(code: str) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, "-c", f"import sys; sys.path[:0] = [{str(ROOT / 'src')!r}, {str(ROOT)!r}]\n{code}"],
                         stdout=subprocess.PIPE, stdin=subprocess.PIPE, text=True)
    return p


def test_the_system_lock_holds_between_programs_and_goes_with_its_owner(tmp_path):
    f = tmp_path / "x.guard"
    p = _other(f"from fstk.core.fsio import system_lock\nwith system_lock({str(f)!r}) as h:\n print(h, flush=True); sys.stdin.read()")
    try:
        assert p.stdout.readline().strip() == "True"
        with pytest.raises(LockBusyError), system_lock(f, timeout=0.3):
            pass
    finally:
        p.kill()                                    # not a clean end: nothing is written, nothing let go by hand
        p.wait()
    with system_lock(f, timeout=5) as held:
        assert held
    p.stdout.close()
    p.stdin.close()


def test_a_drive_without_such_locks_goes_on_without(tmp_path, monkeypatch):
    import errno
    import os

    def refuse(*_a):
        raise OSError(errno.ENOLCK, "no locks available")

    if os.name == "nt":
        import msvcrt

        monkeypatch.setattr(msvcrt, "locking", refuse)
    else:
        import fcntl

        monkeypatch.setattr(fcntl, "flock", refuse)
    with system_lock(tmp_path / "x") as held:
        assert held is False


def _store(tmp_path) -> ManifestStore:
    ep = EpisodeId.parse("DS9:S01E20")
    s = ManifestStore(tmp_path / "manifest")
    s.create(Manifest.new(ep, title="t"), by="t", reason="setup")
    return s


def _edits(store: ManifestStore) -> int:
    return sum(1 for entry in store.journal() if entry.get("reason") == "together")


def test_steps_that_end_together_all_save(tmp_path):
    store, errors = _store(tmp_path), []

    def work(n):
        try:
            for i in range(5):
                with store.transaction(by="t", reason="together") as m:
                    m.title = f"{n}-{i}"
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and _edits(store) == 20


def test_a_lock_left_by_a_crash_is_taken_over(tmp_path):
    store = _store(tmp_path)
    p = _other("pass")
    p.communicate()
    with fsio.exclusive_lock(store.lock_path, purpose="crashed"):
        left = store.lock_path.read_text(encoding="utf-8")
    store.lock_path.write_text(re.sub(r"pid=\d+", f"pid={p.pid}", left), encoding="utf-8")
    with store.transaction(by="t", reason="together") as m:
        m.title = "after"
    assert store.load().title == "after" and not store.lock_path.exists()


def test_two_windows_adding_at_once_lose_nothing(tmp_path):
    """Each kept only what it had added itself, or less."""
    path = tmp_path / "queue.json"
    QueueStore(path).save()
    code = (f"from pathlib import Path\nfrom fstk.workflow.queue import QueueStore\ns = QueueStore(Path({str(path)!r}))\n"
            "print('ready', flush=True); sys.stdin.readline()\n"
            "for e in range(1, 21): s.add(f'DS9:S0{SEASON}E{e:02d}', 'intake')\n")
    ps = [_other(code.replace("{SEASON}", str(n))) for n in (1, 2)]
    for p in ps:
        assert p.stdout.readline().strip() == "ready"
    for p in ps:
        p.stdin.write("\n")
        p.stdin.flush()
    for p in ps:
        p.communicate()
        assert p.returncode == 0
    assert len({i.episode for i in QueueStore(path).items}) == 40


def test_a_refused_save_of_the_run_is_tried_again(tmp_path, monkeypatch):
    real, tries = engine_mod.atomic_write_json, []

    def sometimes(path, data, **kw):
        tries.append(1)
        if len(tries) < 4:
            raise PermissionError(13, "in use by another program")
        return real(path, data, **kw)

    monkeypatch.setattr(engine_mod, "atomic_write_json", sometimes)
    monkeypatch.setattr(engine_mod, "SAVE_AGAIN_S", (0.01,) * 5)
    e = object.__new__(engine_mod.Engine)
    e.state, e.state_path, e.job, e._state_lock = {"a": 1}, tmp_path / "state.json", "j", threading.RLock()
    e._save()
    assert json.loads(e.state_path.read_text()) == {"a": 1} and len(tries) == 4
    monkeypatch.setattr(engine_mod, "atomic_write_json", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "full")))
    with pytest.raises(OSError, match="full"):
        e._save()


def test_a_slow_check_does_not_hold_the_window(tmp_path):
    """The dispatcher asked shares and folders while it held the lock every click needs."""
    from fstk.workflow.queue import QueueRunner

    store = QueueStore(tmp_path / "queue.json")
    item = store.add("DS9:S01E20", "intake")
    inside, go = threading.Event(), threading.Event()

    def slow(_episode):
        inside.set()
        go.wait(20)
        return ""

    started = []
    runner = QueueRunner(store, planner=lambda *a: started.append(a), engine_factory=lambda *a: None, poll=0.05)
    runner.media_gate = slow
    runner.start()
    try:
        assert inside.wait(10)
        t = time.monotonic()
        assert runner.busy() is False
        store.remove(item.id)
        assert time.monotonic() - t < 2
    finally:
        go.set()
        time.sleep(0.3)
        runner.stop()
    assert not started and not runner.active, "an item removed during its check does not start"

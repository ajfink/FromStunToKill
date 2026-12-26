"""One way to start tools (ADR 0039): a tool read or written block by block, and nobody goes around it."""
from __future__ import annotations

import ast
import os
import sys
import threading
import time
from pathlib import Path

import pytest

from fstk.core.errors import ToolError, WorkflowError
from fstk.tools import process
from fstk.tools.sevenzip import SevenZip
from tests.fake_tools import fake_tool

SRC = Path(__file__).resolve().parents[2] / "src" / "fstk"


def py(code: str) -> list[str]:
    return [sys.executable, "-c", code]


def test_what_a_tool_writes_is_read_to_its_end(tmp_path):
    log = tmp_path / "t.log"
    with process.Stream(py("import sys; sys.stdout.buffer.write(b'head\\n' + b'x' * 300000); print('done', file=sys.stderr)"),
                        log_path=log) as s:
        assert s.readline() == b"head\n"
        assert len(s.read(200000)) == 200000 and len(s.read(200000)) == 100000 and s.read(10) == b""
        assert s.finish() == 0 and s.said() == "done"
    assert "RUN:" in log.read_text() and "EXIT: 0" in log.read_text()


def test_a_tool_is_given_data_and_finishes_its_file(tmp_path):
    out = tmp_path / "o"
    with process.Stream(py(f"import sys; open({str(out)!r}, 'wb').write(sys.stdin.buffer.read())"), write=True) as s:
        for _ in range(10):
            s.write(b"y" * 100000)
        assert s.finish() == 0
    assert out.stat().st_size == 1_000_000


def test_a_tool_that_stops_taking_data_says_why():
    s = process.Stream(py("import sys; print('no room', file=sys.stderr); sys.exit(4)"), write=True)
    with pytest.raises(ToolError, match=r"exit 4\): no room"):
        for _ in range(200):
            s.write(b"z" * 100000)


def test_cancel_ends_a_tool_that_writes_nothing():
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()
    t = time.monotonic()
    with process.Stream(py("import time; time.sleep(60)"), cancel=cancel) as s:
        assert s.read(1) == b""
        s.finish()
    assert s.cancelled and time.monotonic() - t < 15


def test_leaving_early_ends_the_tool_and_what_it_started():
    psutil = pytest.importorskip("psutil")
    code = ("import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); "
            "print(p.pid, flush=True); time.sleep(60)")
    with process.Stream(py(code)) as s:
        child = int(s.readline())
    assert s.proc.poll() is not None

    def alive() -> bool:
        try:
            return psutil.Process(child).status() != "zombie"
        except psutil.NoSuchProcess:                       # gone between two looks (GitHub, CP311)
            return False

    end = time.monotonic() + 10
    while alive() and time.monotonic() < end:
        time.sleep(0.05)
    assert not alive()


def test_pause_holds_a_tool_that_is_read():
    code = "import time\nwhile True:\n print('.', flush=True); time.sleep(0.02)"
    run = process.Cancel()
    with process.Stream(py(code), cancel=run) as s:
        s.readline()
        run.pause.pause()
        try:
            psutil = pytest.importorskip("psutil")
            end = time.monotonic() + 10
            while psutil.Process(s.proc.pid).status() != "stopped" and time.monotonic() < end:
                time.sleep(0.05)
            assert psutil.Process(s.proc.pid).status() == "stopped"
        finally:
            run.pause.resume()
        end = time.monotonic() + 10
        while psutil.Process(s.proc.pid).status() == "stopped" and time.monotonic() < end:
            time.sleep(0.05)
        assert psutil.Process(s.proc.pid).status() != "stopped"


@pytest.mark.skipif(os.name == "nt", reason="Windows sets the priority with the start")
def test_tools_still_run_behind_the_window():
    res = process.run(py("import os; print(os.nice(0))"), capture_stdout=True)
    assert int(res.stdout) >= min(19, os.nice(0) + 1)


def test_a_short_tool_is_not_waited_for():
    t = time.monotonic()
    process.run(py("pass"))
    once = time.monotonic() - t
    assert once < 5


def test_unpacking_stops_when_canceled_and_leaves_nothing(tmp_path):
    exe = fake_tool(tmp_path / "7zz", "import sys, time\nsys.stdout.write('part'); sys.stdout.flush(); time.sleep(60)\n")
    cancel, out = threading.Event(), tmp_path / "out.efm"
    threading.Timer(0.5, cancel.set).start()
    with pytest.raises(WorkflowError, match="canceled"):
        SevenZip(exe).extract_member(tmp_path / "a.7z", "a.efm", 100, out, cancel=cancel)
    assert not list(tmp_path.glob("out.efm*"))


#: These start something that is not a tool's work: the app itself, the system's own helpers, or the installer (which
#: runs before the app's own code can).
OWN_STARTS = {"tools/process.py", "ui/app.py", "ui/services.py", "smoke.py", "workspace/sysinfo.py", "tools/keepawake.py"}


def test_no_tool_is_started_past_the_one_way():
    found = set()
    for f in SRC.rglob("*.py"):
        name = f.relative_to(SRC).as_posix()
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                    and n.func.value.id == "subprocess" and n.func.attr in ("Popen", "run", "check_output", "check_call", "call"):
                found.add(name)
    assert {n for n in found if not n.startswith("install/")} <= OWN_STARTS, "use fstk.tools.process (run, Stream)"

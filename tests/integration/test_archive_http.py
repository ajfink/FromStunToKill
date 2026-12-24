"""Archive downloader against a local server that mimics archive.org (metadata + Range)."""
from __future__ import annotations

import csv
import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import fstk.tools.archive_http as archive_http
from fstk.core.errors import ArtifactError, ToolError
from fstk.tools.archive_http import (
    ArchiveClient,
    Selection,
    archive_identifier,
    read_download_manifest,
    select_files,
)

IDENT = "DS9-S02E18-LaserDisc-Copies"
FILES = {f"DS9-S02E18-Profit and Loss-{x}{ext}": (x * 3 + ext).encode() * 40000
         for x in ("L1", "P1") for ext in (".tbc", ".tbc.json", ".efm")}


def metadata(files=FILES, **override):
    rows = [{"name": n, "size": str(len(b)), "md5": hashlib.md5(b).hexdigest()} for n, b in files.items()]
    rows.append({"name": "DS9-S02E18-Profit and Loss-L1.log", "size": "5", "md5": "0" * 32})
    rows.append({"name": f"{IDENT}_meta.xml", "size": "9", "md5": "1" * 32})
    doc = {"metadata": {"title": IDENT}, "files": rows}
    doc.update(override)
    return doc


class Server:
    def __init__(self, files=FILES, meta=None, drop_after=None):
        self.files, self.meta, self.drop_after, self.requests = files, meta or metadata(files), drop_after, []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.requests.append((self.path, self.headers.get("Range")))
                if self.path.startswith("/metadata/"):
                    body = json.dumps(outer.meta).encode()
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                import urllib.parse

                name = urllib.parse.unquote(self.path.split("/", 3)[3])
                data = outer.files[name]
                start = 0
                rng = self.headers.get("Range")
                if rng:
                    start = int(rng.split("=")[1].rstrip("-"))
                    self.send_response(206)
                else:
                    self.send_response(200)
                chunk = data[start:]
                self.send_header("Content-Length", str(len(chunk)))
                self.end_headers()
                if outer.drop_after and not rng and name.endswith(".tbc"):
                    self.wfile.write(chunk[: outer.drop_after])  # then drop the connection
                    self.wfile.flush()
                    self.connection.close()
                    return
                self.wfile.write(chunk)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def client(self):
        return ArchiveClient(base_url=self.url, retry_delay=0.01)

    def close(self):
        self.httpd.shutdown()


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


class _TimedResponse:
    def __init__(self, data, clock, delay, *, start=0, chunk=100):
        self.data, self.clock, self.delay = data, clock, delay
        self.start, self.chunk, self.offset = start, chunk, 0
        self.status = 206 if start else 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self, _size):
        if self.offset >= len(self.data):
            return b""
        count = min(self.chunk, len(self.data) - self.offset)
        delay = self.delay(self.offset // self.chunk) if callable(self.delay) else self.delay
        self.clock.advance(delay)
        block = self.data[self.offset:self.offset + count]
        self.offset += count
        return block


@pytest.fixture
def server():
    s = Server()
    yield s
    s.close()


def test_identifier_rules():
    assert archive_identifier(f"https://archive.org/details/{IDENT}") == IDENT
    assert archive_identifier(f"https://www.archive.org/download/{IDENT}/x.tbc") == IDENT
    for bad in (f"http://archive.org/details/{IDENT}", "https://evil.org/details/x", "https://archive.org/search/x",
                "https://archive.org/details/../x"):
        with pytest.raises(ToolError):
            archive_identifier(bad)


def test_selection_rules():
    sel = select_files(IDENT, metadata())
    assert len(sel.files) == 6 and sel.capture_labels == ["L1", "P1"]
    assert not any(f.name.endswith((".log", ".xml")) for f in sel.files)
    unpaired = {k: v for k, v in FILES.items() if k != "DS9-S02E18-Profit and Loss-P1.tbc.json"}
    with pytest.raises(ArtifactError, match="paired JSON"):
        select_files(IDENT, metadata(unpaired))
    bad = metadata()
    bad["files"][0]["md5"] = ""
    with pytest.raises(ArtifactError, match="valid size/MD5"):
        select_files(IDENT, bad)
    unsafe = metadata()
    unsafe["files"][0]["name"] = "../x.tbc"
    with pytest.raises(ArtifactError, match="Unsafe"):
        select_files(IDENT, unsafe)


def test_full_download_and_manifest(server, tmp_path):
    c = server.client()
    sel = c.selection(IDENT)
    manifest = c.download_item(sel, tmp_path, source_url=f"https://archive.org/details/{IDENT}")
    rows = read_download_manifest(manifest)
    assert sorted(r["Name"] for r in rows) == sorted(FILES) and {r["ArchiveId"] for r in rows} == {IDENT}
    for name, data in FILES.items():
        assert (tmp_path / name).read_bytes() == data
    assert json.loads((tmp_path / "download-status.json").read_text())["status"] == "verified"
    assert len(list(csv.DictReader((tmp_path / "download-verified.csv").open()))) == 6
    # rerun: everything already verified, manifest preserved, no media re-requested
    n = len(server.requests)
    c.download_item(sel, tmp_path, source_url="x")
    assert all(p.startswith("/metadata") for p, _ in server.requests[n:])


def test_item_download_uses_bounded_parallel_workers_and_records_each_file(tmp_path):
    payloads = {f"capture-{i}.efm": f"efm-{i}".encode() for i in range(4)}
    files = tuple(archive_http.RemoteFile(name, len(data), hashlib.md5(data).hexdigest())
                  for name, data in payloads.items())
    client = ArchiveClient(max_parallel_downloads=2)
    barrier = threading.Barrier(2)
    lock = threading.Lock()
    active = peak = 0

    def fetch(_identifier, f, dest_dir, *, progress=None, cancel=None, **_kwargs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            barrier.wait(timeout=5)  # proves two file requests are active together
            data = payloads[f.name]
            (dest_dir / f.name).write_bytes(data)
            if progress:
                progress(f.name, len(data), len(data))
            return "verified"
        finally:
            with lock:
                active -= 1

    client.fetch = fetch
    manifest = client.download_item(Selection(IDENT, "title", files), tmp_path, source_url="x")

    assert peak == 2
    assert {row["Name"] for row in read_download_manifest(manifest)} == set(payloads)
    assert len(list(csv.DictReader((tmp_path / "download-verified.csv").open(encoding="utf-8")))) == 4
    assert len(json.loads((tmp_path / "fstk-verified.json").read_text())["files"]) == 4
    assert json.loads((tmp_path / "download-status.json").read_text())["status"] == "verified"


def test_item_download_stops_sibling_workers_after_a_file_fails(tmp_path):
    files = tuple(archive_http.RemoteFile(f"capture-{i}.efm", 1, hashlib.md5(b"x").hexdigest())
                  for i in range(2))
    client = ArchiveClient(max_parallel_downloads=2)
    barrier = threading.Barrier(2)

    def fetch(_identifier, f, _dest_dir, *, cancel=None, **_kwargs):
        barrier.wait(timeout=5)
        if f.name == files[0].name:
            raise ArtifactError("remote file is invalid")
        assert cancel.wait(5), "the sibling download was not canceled"
        raise ToolError("download canceled")

    client.fetch = fetch
    with pytest.raises(ArtifactError, match="remote file is invalid"):
        client.download_item(Selection(IDENT, "title", files), tmp_path, source_url="x")

    assert json.loads((tmp_path / "download-status.json").read_text())["status"] == "failed"
    assert not (tmp_path / "download-manifest.csv").exists()


def test_resume_partial_and_reject_oversize_or_corrupt(server, tmp_path):
    c = server.client()
    sel = c.selection(IDENT)
    name = "DS9-S02E18-Profit and Loss-L1.tbc"
    (tmp_path / name).write_bytes(FILES[name][:1000])
    c.fetch(IDENT, next(f for f in sel.files if f.name == name), tmp_path)
    assert (tmp_path / name).read_bytes() == FILES[name]
    assert (server.requests[-1][1] or "").startswith("bytes=1000-")
    big = tmp_path / "big"
    big.mkdir()
    (big / name).write_bytes(FILES[name] + b"x")
    with pytest.raises(ArtifactError, match="larger than Archive"):
        c.fetch(IDENT, next(f for f in sel.files if f.name == name), big)
    assert (big / name).stat().st_size == len(FILES[name]) + 1      # untouched
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / name).write_bytes(b"\0" * len(FILES[name]))
    with pytest.raises(ArtifactError, match="MD5 mismatch"):
        c.fetch(IDENT, next(f for f in sel.files if f.name == name), bad)
    assert (bad / name).exists()


def test_dropped_connection_resumes_with_range(tmp_path):
    s = Server(drop_after=5000)
    try:
        c = s.client()
        sel = c.selection(IDENT)
        c.download_item(sel, tmp_path, source_url="x")
        assert any(r and r.startswith("bytes=5000-") for _, r in s.requests)
        for name, data in FILES.items():
            assert (tmp_path / name).read_bytes() == data
    finally:
        s.close()


def _small_speed_policy(monkeypatch):
    """Make the real rate-window logic deterministic and quick for the fake response tests."""
    monkeypatch.setattr(archive_http, "SLOW_DOWNLOAD_BPS", 1_000)
    monkeypatch.setattr(archive_http, "SLOW_SPEED_GRACE_S", 0.0)
    monkeypatch.setattr(archive_http, "SLOW_SPEED_WINDOW_S", 1.0)
    monkeypatch.setattr(archive_http, "SLOW_SPEED_WINDOWS", 3)
    monkeypatch.setattr(archive_http, "SLOW_RECONNECT_COOLDOWN_S", 0.0)
    monkeypatch.setattr(archive_http, "MAX_INEFFECTIVE_SLOW_RECONNECTS", 3)


def test_sustained_slow_download_reconnects_three_times_then_continues(tmp_path, monkeypatch, caplog):
    """Three ineffective speed reconnects stop further reconnects, preserving and verifying the whole file."""
    _small_speed_policy(monkeypatch)
    clock = _Clock()
    data = bytes(range(160)) * 10
    requests = []

    def opener(req, _timeout):
        raw_range = req.get_header("Range")
        start = int(raw_range.removeprefix("bytes=").removesuffix("-")) if raw_range else 0
        requests.append(raw_range)
        return _TimedResponse(data[start:], clock, 1.0, start=start)

    client = ArchiveClient(opener=opener, monotonic=clock)
    remote = archive_http.RemoteFile("slow.tbc", len(data), hashlib.md5(data).hexdigest())
    with caplog.at_level("WARNING", logger="fstk.archive_http"):
        assert client.fetch("test", remote, tmp_path) == "verified"

    assert requests == [None, "bytes=300-", "bytes=600-", "bytes=900-"]
    assert (tmp_path / remote.name).read_bytes() == data
    assert "continuing without further speed-triggered reconnects" in caplog.text


def test_speed_recovery_clears_the_ineffective_reconnect_count(tmp_path, monkeypatch):
    """A reconnect that restores at least 10 Mbps re-arms the three-ineffective-reconnect limit."""
    _small_speed_policy(monkeypatch)
    clock = _Clock()
    data = bytes(range(220)) * 10
    requests = []

    def opener(req, _timeout):
        raw_range = req.get_header("Range")
        start = int(raw_range.removeprefix("bytes=").removesuffix("-")) if raw_range else 0
        request_number = len(requests)
        requests.append(raw_range)
        # The first response is slow. The first resumed connection gets one fast window, then slows again.
        delay = (lambda n: 0.25 if n < 4 else 1.0) if request_number == 1 else 1.0
        return _TimedResponse(data[start:], clock, delay, start=start)

    client = ArchiveClient(opener=opener, monotonic=clock)
    remote = archive_http.RemoteFile("recovers.tbc", len(data), hashlib.md5(data).hexdigest())
    assert client.fetch("test", remote, tmp_path) == "verified"

    assert requests == [None, "bytes=300-", "bytes=1000-", "bytes=1300-", "bytes=1600-"]
    assert (tmp_path / remote.name).read_bytes() == data


def test_slow_speed_reconnects_obey_the_cooldown(tmp_path, monkeypatch):
    _small_speed_policy(monkeypatch)
    monkeypatch.setattr(archive_http, "SLOW_RECONNECT_COOLDOWN_S", 5.0)
    clock = _Clock()
    data = bytes(range(100)) * 10
    requests = []

    def opener(req, _timeout):
        raw_range = req.get_header("Range")
        start = int(raw_range.removeprefix("bytes=").removesuffix("-")) if raw_range else 0
        requests.append(raw_range)
        return _TimedResponse(data[start:], clock, 1.0, start=start)

    client = ArchiveClient(opener=opener, monotonic=clock)
    remote = archive_http.RemoteFile("cooldown.tbc", len(data), hashlib.md5(data).hexdigest())
    assert client.fetch("test", remote, tmp_path) == "verified"

    # First reconnect is at byte 300; the next one waits until five seconds after it, at byte 800.
    assert requests == [None, "bytes=300-", "bytes=800-"]
    assert (tmp_path / remote.name).read_bytes() == data


def test_fast_download_does_not_trigger_slow_speed_reconnect(tmp_path, monkeypatch):
    _small_speed_policy(monkeypatch)
    clock = _Clock()
    data = bytes(range(100)) * 10
    requests = []

    def opener(req, _timeout):
        raw_range = req.get_header("Range")
        requests.append(raw_range)
        return _TimedResponse(data, clock, 0.25)

    client = ArchiveClient(opener=opener, monotonic=clock)
    remote = archive_http.RemoteFile("fast.tbc", len(data), hashlib.md5(data).hexdigest())
    assert client.fetch("test", remote, tmp_path) == "verified"
    assert requests == [None]


def test_differing_existing_manifest_is_preserved(server, tmp_path):
    (tmp_path / "download-manifest.csv").write_text('"Name","Bytes","MD5","ArchiveId","Status"\n"x","1","a","OTHER","verified"\n')
    c = server.client()
    with pytest.raises(ArtifactError, match="differs"):
        c.download_item(c.selection(IDENT), tmp_path, source_url="x")
    assert "OTHER" in (tmp_path / "download-manifest.csv").read_text()
    assert json.loads((tmp_path / "download-status.json").read_text())["status"] == "failed"


def test_previously_verified_unchanged_files_are_not_rehashed(server, tmp_path):
    import os

    c = server.client()
    sel = c.selection(IDENT)
    c.download_item(sel, tmp_path, source_url="x")
    name = "DS9-S02E18-Profit and Loss-L1.tbc"
    f = next(x for x in sel.files if x.name == name)
    manifest = tmp_path / "download-manifest.csv"
    when = manifest.stat().st_mtime
    assert c.fetch(IDENT, f, tmp_path, verified_before=when) == "previously-verified"
    # a file changed after verification (newer mtime) is hashed again, and corruption is caught
    p = tmp_path / name
    p.write_bytes(b"\0" * f.size)
    os.utime(p, (when + 10, when + 10))
    with pytest.raises(ArtifactError, match="MD5 mismatch"):
        c.fetch(IDENT, f, tmp_path, verified_before=when)
    before = len(server.requests)
    p.write_bytes(FILES[name])
    os.utime(p, (when - 10, when - 10))
    c.download_item(sel, tmp_path, source_url="x")                # whole item: nothing fetched again
    assert all("/metadata/" in r[0] for r in server.requests[before:]) or len(server.requests) == before


def test_resumed_download_reports_the_check_of_what_is_on_disk(server, tmp_path):
    c = server.client()
    sel = c.selection(IDENT)
    f = sel.files[0]
    c.fetch(IDENT, f, tmp_path)
    seen = []
    c.fetch(IDENT, f, tmp_path, checking=lambda n, have, size: seen.append((n, have, size)))
    assert seen and seen[-1] == (f.name, f.size, f.size)


def test_a_restart_mid_download_rechecks_only_the_file_it_stopped_in(server, tmp_path, monkeypatch):
    """Owner 2026-12-17: when the app restarts during a download, the files finished before it are not read again;
    only a partly downloaded one has its bytes on disk read (to continue its MD5), then it resumes. Two files
    download at once, so the stop can leave a second partial file beside it."""
    import threading as _t

    monkeypatch.setattr(archive_http, "CHUNK", 16 * 1024)              # several reads per (small) test file
    c = server.client()
    sel = c.selection(IDENT)
    stop_in = sel.files[3]
    cancel = _t.Event()

    def progress(name, have, size):
        if name == stop_in.name and 0 < have < size:
            cancel.set()                                              # the app closes mid-file

    with pytest.raises(ToolError, match="canceled"):
        c.download_item(sel, tmp_path, source_url="x", progress=progress, cancel=cancel)
    assert 0 < (tmp_path / stop_in.name).stat().st_size < stop_in.size
    assert not (tmp_path / "download-manifest.csv").exists()          # the item is not finished
    on_disk = {f.name: (tmp_path / f.name).stat().st_size if (tmp_path / f.name).exists() else 0 for f in sel.files}
    with (tmp_path / "download-verified.csv").open(newline="", encoding="utf-8") as stream:
        finished = {row["Name"] for row in csv.DictReader(stream)}     # a whole file not yet verified is not finished
    partial = {name for name, size in on_disk.items() if size and name not in finished}
    incomplete = {f.name for f in sel.files if on_disk[f.name] < f.size}
    assert finished and stop_in.name in partial and len(partial) <= c.max_parallel_downloads
    read: dict[str, int] = {}
    n = len(server.requests)
    c.download_item(sel, tmp_path, source_url="x",
                    checking=lambda name, have, size: read.__setitem__(name, have))
    assert read == {name: on_disk[name] for name in partial}           # only the unfinished files, only their bytes
    fetched = [p for p, _ in server.requests[n:] if not p.startswith("/metadata")]
    assert len(fetched) == len(incomplete)                             # nothing complete is downloaded again
    assert all(r is not None for p, r in server.requests[n:]
               if any(p.endswith("/" + name.replace(" ", "%20")) for name in partial & incomplete))   # not "….tbc.json"


class _FlakyNet:
    """An opener that answers like a lost internet connection for the first ``down`` file requests."""

    def __init__(self, down, exc=None):
        import urllib.error

        self.down, self.calls = down, 0
        self.exc = exc or urllib.error.URLError(OSError(11001, "getaddrinfo failed"))

    def __call__(self, request, timeout):
        if "/download/" in request.full_url:
            self.calls += 1
            if self.calls <= self.down:
                raise self.exc
        return archive_http._default_open(request, timeout)


def test_a_lost_connection_is_said_plainly_retried_and_resumed_without_rereading(server, tmp_path):
    """Flex 2026-12-17 (an ISP outage): each try is said through ``notice`` in plain words, the pauses grow, the
    bytes already here are not read again, and "connection back" is said when bytes arrive."""
    net = _FlakyNet(down=3)
    c = ArchiveClient(base_url=server.url, opener=net, retry_delay=0.01)
    f = c.selection(IDENT).files[0]
    said, read = [], []
    assert c.fetch(IDENT, f, tmp_path, notice=said.append,
                   checking=lambda *a: read.append(a)) == "verified"
    assert len(said) == 4 and said[-1] == ""
    assert all(s.startswith(archive_http.OFFLINE) and "internet seems to be down" in s for s in said[:3])
    assert "try 1" in said[0] and "try 3" in said[2] and not read


def test_an_outage_longer_than_the_patience_fails_the_step_in_plain_words(server, tmp_path, monkeypatch):
    monkeypatch.setattr(archive_http, "OUTAGE_PATIENCE_S", 0.0)
    c = ArchiveClient(base_url=server.url, opener=_FlakyNet(down=10**6), retry_delay=0.001)
    f = c.selection(IDENT).files[0]
    with pytest.raises(ToolError, match=f"^{archive_http.OFFLINE} for 0 min .*internet seems to be down.*Retry"):
        c.fetch(IDENT, f, tmp_path)


def test_a_wait_for_the_connection_ends_at_once_when_the_app_stops(server, tmp_path):
    import threading
    import time as _time

    c = ArchiveClient(base_url=server.url, opener=_FlakyNet(down=10**6), retry_delay=30.0)
    f = c.selection(IDENT).files[0]
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    t0 = _time.monotonic()
    with pytest.raises(ToolError, match="canceled"):
        c.fetch(IDENT, f, tmp_path, cancel=cancel)
    assert _time.monotonic() - t0 < 5                    # not the 30 s pause


def test_connection_problems_in_plain_words():
    import http.client
    import socket
    import urllib.error

    from fstk.tools.archive_http import connection_problem as cp

    assert "down" in cp(urllib.error.URLError(socket.gaierror(11001, "getaddrinfo failed")))
    assert "stopped answering" in cp(TimeoutError("timed out"))
    assert "dropped" in cp(ConnectionResetError(10054, "An existing connection was forcibly closed"))
    assert "broke off" in cp(http.client.IncompleteRead(b""))
    assert "HTTP 503" in cp(urllib.error.HTTPError("u", 503, "x", {}, None))

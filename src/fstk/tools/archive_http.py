"""Internet Archive item client: metadata, file selection, resumable MD5-verified downloads.

Python port of v38 ``download_archive.ps1`` (which wrapped curl). Rules kept:

* only ``https://archive.org/(details|download)/<identifier>`` URLs; identifiers ``[A-Za-z0-9._-]+``;
* only ``.tbc``, ``.tbc.json``, ``.efm`` and ``.efm.7z`` files; every selected file must carry a size
  and an MD5 in the live metadata, names must be plain file names, and every TBC needs its JSON;
* existing files are never deleted or replaced: a complete-sized file is MD5-checked (mismatch =
  stop, file kept); a shorter file is resumed with an HTTP Range request; a longer file = stop;
* a file counts only after its size and MD5 match; ``download-verified.csv`` grows per verified
  file, ``download-status.json`` says running/verified/failed, and ``download-manifest.csv`` (same
  columns as v38: Name, Bytes, MD5, ArchiveId, Status) is the completion record, never overwritten
  with different content.
* up to two selected files download concurrently; copy selection still happens before capture data is fetched.

Improvement over v38: on resume the partial prefix is hashed once and the MD5 continues over the
streamed bytes, so an 80 GB capture is not re-read after it finishes.
"""
from __future__ import annotations

import concurrent.futures
import contextlib
import csv
import hashlib
import http.client
import io
import json
import logging
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from fstk.core.errors import ArtifactError, ToolError
from fstk.core.fsio import atomic_write_json
from fstk.core.timeutil import utc_now_iso
from fstk.core.tls import ssl_context

from .lanes import MOST, Lanes

ARCHIVE_HOSTS = ("archive.org", "www.archive.org")
IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")  # leading alnum: rejects ".." (v38 relied on .NET Uri normalization)
SELECT_RE = re.compile(r"\.tbc(?:\.json)?$|\.efm(?:\.7z)?$", re.IGNORECASE)
CHUNK = 4 * 1024 * 1024
MANIFEST_FIELDS = ("Name", "Bytes", "MD5", "ArchiveId", "Status")
VERIFIED_FIELDS = ("Name", "Bytes", "MD5", "ArchiveId")
RETRIES = 8
MAX_PARALLEL_DOWNLOADS = MOST  # per item, reached only while it pays (``lanes``); each file resumes and verifies alone
SLOW_DOWNLOAD_BPS = 10_000_000       # decimal bits/s: 10 Mbps = 1.25 MB/s
SLOW_SPEED_GRACE_S = 30.0
SLOW_SPEED_WINDOW_S = 30.0
SLOW_SPEED_WINDOWS = 3               # consecutive low windows (90 s) before reconnecting
SLOW_RECONNECT_COOLDOWN_S = 300.0
MAX_INEFFECTIVE_SLOW_RECONNECTS = 3  # stop reconnecting after three fail to restore >= 10 Mbps
CERT_HINT = ("FromStunToKill could not verify archive.org's certificate: this Python has no usable certificate "
             "bundle. Restart FromStunToKill (its launcher installs certifi) and press Download and prepare again. If it still "
             "fails, something on the network may be intercepting HTTPS.")
LOG = logging.getLogger("fstk.archive_http")
#: how long a download keeps trying through a lost connection (a modem or ISP outage) before the step fails
OUTAGE_PATIENCE_S = 30 * 60.0
MAX_RETRY_DELAY_S = 60.0
#: the start of the step message while the connection is lost: the episode list and queue look for it
OFFLINE = "No connection to archive.org"


def connection_problem(exc: BaseException) -> str:
    """A lost or failing connection in plain words (owner 2026-12-17: an ISP outage left the downloads looking as
    if they were still running)."""
    reason = getattr(exc, "reason", exc)
    text = str(reason)
    low = text.casefold()
    code = getattr(reason, "errno", None) or getattr(reason, "winerror", None)
    if isinstance(exc, urllib.error.HTTPError):
        return f"archive.org answered with an error (HTTP {exc.code})"
    if code in (11001, 11002, 11004, -2, -3, -5, 8) or "getaddrinfo" in low or "name resolution" in low \
            or "nodename nor servname" in low:
        return "the internet seems to be down (archive.org's name could not be looked up)"
    if isinstance(reason, TimeoutError) or "timed out" in low or code in (10060, 110, 60):
        return "archive.org stopped answering (nothing arrived for a while)"
    if code in (10051, 10065, 101, 113, 51, 65) or "unreachable" in low:
        return "the internet seems to be down (no route to archive.org)"
    if isinstance(reason, ConnectionError) or code in (10053, 10054, 10061, 104, 111, 54, 61) \
            or "reset" in low or "refused" in low or "aborted" in low:
        return "the connection to archive.org was dropped"
    if isinstance(exc, http.client.HTTPException):
        return "the connection to archive.org broke off mid-file"
    return f"the connection to archive.org failed ({text})"


def _certificate_error(exc: BaseException) -> bool:
    """True when ``exc`` (a urllib error or its reason) is a failed TLS certificate check."""
    return isinstance(getattr(exc, "reason", exc), ssl.SSLCertVerificationError)


def archive_identifier(url: str) -> str:
    parsed = urllib.parse.urlsplit(url.strip())
    if parsed.scheme != "https" or (parsed.hostname or "").lower() not in ARCHIVE_HOSTS:
        raise ToolError(f"Only an https://archive.org URL is accepted: {url}")
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2 or parts[0] not in ("details", "download"):
        raise ToolError("Expected an Archive item URL of the form /details/<identifier> or /download/<identifier>.")
    ident = urllib.parse.unquote(parts[1])
    if not IDENTIFIER_RE.fullmatch(ident):
        raise ToolError(f"Unexpected Archive identifier: {ident}")
    return ident


@dataclass(frozen=True)
class RemoteFile:
    name: str
    size: int
    md5: str
    remote: str = ""            # the file's name on the Archive when it gets another one here (catalog/readystack.py)

    @property
    def is_tbc(self) -> bool:
        return self.name.casefold().endswith(".tbc")


@dataclass(frozen=True)
class Selection:
    identifier: str
    title: str
    files: tuple[RemoteFile, ...]

    @property
    def total_bytes(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def capture_labels(self) -> list[str]:
        return sorted({PurePosixPath(f.name).stem.rsplit("-", 1)[-1] for f in self.files if f.is_tbc})


def select_files(identifier: str, metadata: dict[str, Any], keep: Callable[[str], bool] | None = None) -> Selection:
    """The item's TBC, sidecar and EFM files. ``keep``: only these names count (one episode of a season's item)."""
    if not isinstance(metadata, dict) or not metadata.get("metadata") or not metadata.get("files"):
        raise ArtifactError(f"Archive metadata response has no item/file list for {identifier!r}.")
    chosen = []
    for f in metadata["files"]:
        name = str(f.get("name") or "")
        if not SELECT_RE.search(name) or (keep is not None and not keep(name)):
            continue
        if not name or PurePosixPath(name).name != name or "\\" in name:
            raise ArtifactError(f"Unsafe Archive filename in metadata: {name!r}")
        size, md5 = str(f.get("size") or ""), str(f.get("md5") or "")
        if not size.isdigit() or not re.fullmatch(r"[0-9a-fA-F]{32}", md5):
            raise ArtifactError(f"Archive metadata lacks a valid size/MD5 for {name!r}; refusing an unverified download.")
        chosen.append(RemoteFile(name, int(size), md5.lower()))
    if not chosen:
        raise ArtifactError(f"No .tbc/.tbc.json/raw EFM inputs found in Archive item {identifier!r}.")
    names = {f.name for f in chosen}
    missing = [f"{f.name}.json" for f in chosen if f.is_tbc and f"{f.name}.json" not in names]
    if missing:
        raise ArtifactError(f"TBCs without paired JSON sidecars: {', '.join(missing)}. "
                            "Do not build a stack from an incomplete inventory.")
    title = str((metadata.get("metadata") or {}).get("title") or "")
    return Selection(identifier, title, tuple(sorted(chosen, key=lambda f: f.name)))


Opener = Callable[[urllib.request.Request, float], Any]


def _default_open(request: urllib.request.Request, timeout: float):
    return urllib.request.urlopen(request, timeout=timeout, context=ssl_context())


class _SlowSpeedMonitor:
    """Reconnect a response that stays below the minimum speed, but stop if reconnects do not help."""

    def __init__(self, clock: Callable[[], float]):
        self.clock = clock
        self.slow_reconnects = 0
        self.ineffective_reconnects = 0
        self.awaiting_improvement = False
        self.last_reconnect: float | None = None
        self.disabled = False
        self.sharing: Callable[[], int] = lambda: 1      # files downloading beside it, which share the line
        self.begin_response()

    def begin_response(self) -> None:
        """Start the grace period and fresh windows for a new HTTP response."""
        self.response_elapsed = 0.0
        self.window_elapsed = 0.0
        self.window_bytes = 0
        self.low_windows = 0

    def observe(self, size: int, read_elapsed: float) -> tuple[str, float] | None:
        """Return (action, Mbps) at a completed speed window, or None between windows."""
        if self.disabled or size <= 0:
            return None
        elapsed = max(0.0, read_elapsed)
        if self.response_elapsed < SLOW_SPEED_GRACE_S:
            self.response_elapsed += elapsed
            # Do not let the read that crossed the grace boundary count as a speed sample.
            if self.response_elapsed >= SLOW_SPEED_GRACE_S:
                self.window_elapsed = 0.0
                self.window_bytes = 0
            return None

        self.window_elapsed += elapsed
        self.window_bytes += size
        if self.window_elapsed < SLOW_SPEED_WINDOW_S:
            return None

        rate_mbps = (self.window_bytes * 8 / self.window_elapsed) / 1_000_000
        self.window_elapsed = 0.0
        self.window_bytes = 0
        # with more than two files at once each may be slower without anything being wrong
        if rate_mbps >= SLOW_DOWNLOAD_BPS / 1_000_000 * min(1.0, 2 / max(1, self.sharing())):
            recovered = self.awaiting_improvement
            self.low_windows = 0
            if recovered:
                self.ineffective_reconnects = 0
                self.awaiting_improvement = False
            return ("recovered", rate_mbps) if recovered else None

        self.low_windows = min(self.low_windows + 1, SLOW_SPEED_WINDOWS)
        if self.low_windows < SLOW_SPEED_WINDOWS:
            return None

        now = self.clock()
        if (self.last_reconnect is not None
                and now - self.last_reconnect < SLOW_RECONNECT_COOLDOWN_S):
            return None
        if self.awaiting_improvement:
            self.ineffective_reconnects += 1
            if self.ineffective_reconnects >= MAX_INEFFECTIVE_SLOW_RECONNECTS:
                self.disabled = True
                return "exhausted", rate_mbps
        self.slow_reconnects += 1
        self.awaiting_improvement = True
        self.last_reconnect = now
        self.begin_response()
        return "reconnect", rate_mbps


class _DownloadStop:
    """Combine the workflow cancel event with fail-fast cancellation for sibling file downloads."""

    def __init__(self, external=None):
        self.external = external
        self.pause = getattr(external, "pause", None)         # paused with the run it belongs to
        self._stop = threading.Event()

    def abort(self) -> None:
        self._stop.set()

    def is_set(self) -> bool:
        return self._stop.is_set() or (self.external is not None and self.external.is_set())

    def wait(self, timeout: float | None = None) -> bool:
        deadline = None if timeout is None else time.monotonic() + max(0.0, timeout)
        while not self.is_set():
            remaining = None if deadline is None else deadline - time.monotonic()
            if remaining is not None and remaining <= 0:
                return False
            self._stop.wait(0.1 if remaining is None else min(0.1, remaining))
        return True


class ArchiveClient:
    def __init__(self, *, base_url: str = "https://archive.org", opener: Opener | None = None,
                 timeout: float = 90.0, retry_delay: float = 2.0,
                 max_parallel_downloads: int = MAX_PARALLEL_DOWNLOADS,
                 monotonic: Callable[[], float] | None = None):
        if max_parallel_downloads < 1:
            raise ValueError("max_parallel_downloads must be at least one")
        self.base_url = base_url.rstrip("/")
        self.open = opener or _default_open
        self.timeout = timeout
        self.retry_delay = retry_delay
        self.max_parallel_downloads = max_parallel_downloads
        self.monotonic = monotonic or time.monotonic

    def metadata(self, identifier: str) -> dict[str, Any]:
        url = f"{self.base_url}/metadata/{urllib.parse.quote(identifier)}"
        try:
            with self.open(urllib.request.Request(url, headers={"User-Agent": "fstk"}), self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
            if _certificate_error(exc):
                raise ToolError(f"Could not read Archive metadata for {identifier!r}: {CERT_HINT}") from None
            if isinstance(exc, json.JSONDecodeError):
                raise ToolError(f"Could not read Archive metadata for {identifier!r}: {exc}") from None
            raise ToolError(f"{OFFLINE}: could not read the Archive's list of files for {identifier!r}: "
                            f"{connection_problem(exc)}. Retry when the connection is back.") from None

    def selection(self, identifier: str, keep: Callable[[str], bool] | None = None) -> Selection:
        return select_files(identifier, self.metadata(identifier), keep)

    def file_url(self, identifier: str, name: str) -> str:
        return f"{self.base_url}/download/{urllib.parse.quote(identifier)}/{urllib.parse.quote(name)}"

    # ------------------------------------------------------------------ one file
    def fetch(self, identifier: str, f: RemoteFile, dest_dir: Path, *,
              progress: Callable[[str, int, int], None] | None = None, cancel=None,
              checking: Callable[[str, int, int], None] | None = None,
              verified_before: float | None = None,
              notice: Callable[[str], None] | None = None,
              lanes: Lanes | None = None, gave_way: Callable[[int], None] | None = None) -> str:
        """Download/resume/verify one file. Returns "verified", "already-verified" or "previously-verified".

        A lost connection is retried with growing pauses (at most a minute) for as long as bytes arrived within
        ``OUTAGE_PATIENCE_S``; each try is logged and said through ``notice`` (a message starting with
        ``OFFLINE``), and ``notice("")`` says the connection is back. The pauses end at once on ``cancel``.

        ``verified_before``: mtime of a download manifest that already lists this file as verified with the
        same name, size and MD5 as the live Archive metadata. A complete file not modified since then is
        accepted without re-hashing (a full re-hash of a 12-capture item reads about a terabyte).
        """
        path = dest_dir / f.name
        if path.exists() and not path.is_file():
            raise ArtifactError(f"Destination entry exists but is not a file; inspect without modifying it: {path}")
        have = path.stat().st_size if path.exists() else 0
        if have > f.size:
            raise ArtifactError(f"Existing file is larger than Archive metadata; leaving it untouched: {path}")
        if have == f.size and verified_before is not None and path.stat().st_mtime <= verified_before:
            if progress:
                progress(f.name, f.size, f.size)
            return "previously-verified"
        if have == f.size:
            # checked in full another way and unchanged since: a hand-off hashes every byte against the Archive's MD5
            # as it arrives (fstk-verified.json). Mac 2026-12-12: without this the receiver's download step read the
            # 410 GB it had just been sent again, and the hand-off stayed unconfirmed all night.
            from fstk.workspace.verified import verified_before as checked_before

            if checked_before(path, f.md5):
                if progress:
                    progress(f.name, f.size, f.size)
                return "previously-verified"
        digest = hashlib.md5()
        if have:
            read = 0
            with path.open("rb") as stream:
                while block := stream.read(CHUNK):
                    digest.update(block)
                    read += len(block)
                    if checking:
                        checking(f.name, read, f.size)
                    if cancel is not None and cancel.is_set():
                        raise ToolError(f"download canceled; partial data retained for resume: {path}")
        if have == f.size:
            got = digest.hexdigest()
            if got != f.md5:
                raise ArtifactError(f"Existing complete-sized file has an MD5 mismatch; leaving it untouched: "
                                    f"{path} (got {got} expected {f.md5})")
            if progress:
                progress(f.name, f.size, f.size)
            return "already-verified"
        attempts = 0
        lost_since: float | None = None              # when the connection was lost (no byte since), or None
        speed = _SlowSpeedMonitor(self.monotonic)
        if lanes is not None:
            speed.sharing = lambda: lanes.active
        while have < f.size:
            if lanes is not None:
                lanes.acquire(f.name, cancel)
            if cancel is not None and cancel.is_set():
                raise ToolError(f"download canceled; partial data retained for resume: {path}")
            headers = {"User-Agent": "fstk"}
            if have:
                headers["Range"] = f"bytes={have}-"
            req = urllib.request.Request(self.file_url(identifier, f.remote or f.name), headers=headers)
            try:
                with self.open(req, self.timeout) as resp:
                    status = getattr(resp, "status", 200)
                    if have and status != 206:
                        raise ToolError(f"server ignored the resume request for {f.name} (HTTP {status}); "
                                        "partial data retained")
                    speed.begin_response()
                    give_way = False
                    reconnect_slow = False
                    with path.open("ab") as out:
                        while True:
                            if cancel is not None and cancel.is_set():
                                raise ToolError(f"download canceled; partial data retained for resume: {path}")
                            read_started = self.monotonic()
                            block = resp.read(CHUNK)
                            read_elapsed = self.monotonic() - read_started
                            if not block:
                                break
                            if have + len(block) > f.size:
                                raise ArtifactError(f"server sent more bytes than Archive metadata for {f.name}; "
                                                    "file retained, do not use it")
                            out.write(block)
                            digest.update(block)
                            have += len(block)
                            if lost_since is not None:
                                LOG.info("Archive connection back file=%s after %.0f s", f.name,
                                         self.monotonic() - lost_since)
                                lost_since = None
                                if notice:
                                    notice("")
                            if progress:
                                progress(f.name, have, f.size)
                            if lanes is not None and have < f.size:
                                lanes.moved(f.name, len(block))
                                if lanes.must_yield(f.name):
                                    give_way = True
                                    break
                            if have < f.size:
                                decision = speed.observe(len(block), read_elapsed)
                                if decision:
                                    action, rate_mbps = decision
                                    if action == "reconnect":
                                        LOG.warning(
                                            "Archive download slow; reconnecting file=%s rate=%.2f Mbps "
                                            "reconnect=%d range_from=%d",
                                            f.name, rate_mbps, speed.slow_reconnects, have)
                                        reconnect_slow = True
                                        break
                                    if action == "recovered":
                                        LOG.info("Archive download speed recovered file=%s rate=%.2f Mbps",
                                                 f.name, rate_mbps)
                                    elif action == "exhausted":
                                        LOG.warning(
                                            "Archive download remains slow after %d ineffective reconnects; "
                                            "continuing without further speed-triggered reconnects file=%s "
                                            "rate=%.2f Mbps",
                                            MAX_INEFFECTIVE_SLOW_RECONNECTS, f.name, rate_mbps)
                if give_way and lanes is not None:
                    # one file at once fewer: this one waits with its bytes and its checksum, and carries on later
                    lanes.release(f.name, paused=True)
                    if gave_way:
                        gave_way(have)
                    attempts = 0
                    continue
                if reconnect_slow:
                    # The response and output stream are closed/flushed. Keep the partial bytes and digest,
                    # then let the next iteration resume at exactly the current file size.
                    continue
                attempts = 0
            except (urllib.error.URLError, http.client.HTTPException, ConnectionError, TimeoutError) as exc:
                if _certificate_error(exc):                 # retrying cannot fix a trust-store problem
                    raise ToolError(f"Archive {f.name} cannot be verified: {CERT_HINT}") from None
                if isinstance(exc, urllib.error.HTTPError) and exc.code < 500 and exc.code != 429:
                    raise ToolError(f"Archive refused {f.name} (HTTP {exc.code}); partial data retained") from None
                if lanes is not None:
                    if isinstance(exc, urllib.error.HTTPError) and exc.code in (429, 503):
                        lanes.refused(f.name)
                        if lanes.must_yield(f.name):
                            lanes.release(f.name, paused=True)
                            if gave_way:
                                gave_way(have)
                            continue
                    else:
                        lanes.lost(f.name)
                attempts += 1
                now = self.monotonic()
                if lost_since is None:
                    lost_since = now
                problem = connection_problem(exc)
                gone = now - lost_since
                if attempts > RETRIES and gone >= OUTAGE_PATIENCE_S:
                    LOG.warning("Archive download given up file=%s after %d tries over %.0f s: %s",
                                f.name, attempts - 1, gone, exc)
                    raise ToolError(f"{OFFLINE} for {gone / 60:.0f} min ({problem}). {f.name}: the "
                                    f"{have / 2**30:.2f} GiB already here are kept; Retry continues from there when "
                                    "the connection is back.") from None
                delay = min(self.retry_delay * 2 ** (attempts - 1), MAX_RETRY_DELAY_S)
                LOG.warning("Archive download interrupted file=%s try=%d have=%d: %s (%s); trying again in %.0f s",
                            f.name, attempts, have, problem, exc, delay)
                if notice:
                    notice(f"{OFFLINE}: {problem}. Trying again in {delay:.0f} s (try {attempts}); "
                           f"{f.name}: {have / 2**30:.2f} GiB here are kept")
                if cancel is not None:
                    if cancel.wait(delay):
                        raise ToolError(f"download canceled; partial data retained for resume: {path}") from None
                else:
                    time.sleep(delay)
                speed.begin_response()
                on_disk = path.stat().st_size if path.exists() else 0
                if on_disk != have:                   # every byte written was hashed: re-read only if they differ
                    have = on_disk
                    digest = hashlib.md5()
                    with path.open("ab+") as stream:       # (created if it went away: starts again from 0)
                        stream.seek(0)
                        while block := stream.read(CHUNK):
                            digest.update(block)
                            if cancel is not None and cancel.is_set():
                                raise ToolError(f"download canceled; partial data retained for resume: {path}") \
                                    from None
        got = digest.hexdigest()
        if got != f.md5:
            raise ArtifactError(f"MD5 mismatch for {f.name!r}: got {got}, expected {f.md5}. File retained; do not use it.")
        return "verified"

    # ------------------------------------------------------------------ whole item
    def download_item(self, sel: Selection, dest_dir: Path, *, source_url: str,
                      progress: Callable[[str, int, int], None] | None = None, cancel=None,
                      checking: Callable[[str, int, int], None] | None = None,
                      notice: Callable[[str], None] | None = None,
                      file_state: Callable[[str, int, int, str], None] | None = None,
                      at_once: Callable[[str], None] | None = None) -> Path:
        dest_dir.mkdir(parents=True, exist_ok=True)
        status_path = dest_dir / "download-status.json"
        verified_path = dest_dir / "download-verified.csv"

        def status(state: str, detail: str = "") -> None:
            atomic_write_json(status_path, {"schema": "ld-pipeline-download-status-v1", "status": state,
                                            "archive_id": sel.identifier,
                                            "selected": [f.name for f in sel.files], "detail": detail,
                                            "updated_utc": utc_now_iso(), "writer": "fstk"})

        status("running")
        completed = False
        stop = _DownloadStop(cancel)
        callback_lock = threading.Lock()
        verified_lock = threading.Lock()
        failure_lock = threading.Lock()
        failures: list[BaseException] = []
        prior_ok: dict[tuple[str, int, str], float] = {}
        prior = dest_dir / "download-manifest.csv"
        if prior.is_file():
            when = prior.stat().st_mtime
            for r in read_download_manifest(prior):
                if (r.get("Status") or "").lower() == "verified" and r["ArchiveId"] == sel.identifier:
                    prior_ok[(r["Name"], int(r["Bytes"]), r["MD5"].lower())] = when
        try:
            from fstk.workspace.verified import record_verified, verified_before

            def callback(fn, *args) -> None:
                if fn is not None:
                    # The stage's byte counters and engine progress stream are shared by all file workers.
                    with callback_lock:
                        fn(*args)

            def fetch_one(f: RemoteFile) -> None:
                path = dest_dir / f.name
                current_have = [0]

                def report_file_state(state: str, done: int | None = None) -> None:
                    if done is not None:
                        current_have[0] = done
                    callback(file_state, f.name, current_have[0], f.size, state)

                def on_progress(name: str, done: int, size: int) -> None:
                    current_have[0] = done
                    callback(progress, name, done, size)

                def on_notice(text: str) -> None:
                    report_file_state("waiting" if text else "downloading")
                    callback(notice, text)

                try:
                    if not lanes.acquire(f.name, stop) or stop.is_set():
                        raise ToolError(f"download canceled; partial data retained for resume: {path}")
                    current_have[0] = min(path.stat().st_size, f.size) if path.is_file() else 0
                    report_file_state("starting")
                    how = self.fetch(
                        sel.identifier, f, dest_dir,
                        progress=on_progress,
                        cancel=stop,
                        checking=lambda *args: callback(checking, *args),
                        verified_before=prior_ok.get((f.name, f.size, f.md5.lower())),
                        notice=on_notice, lanes=lanes, gave_way=lambda have: report_file_state("queued", have),
                    )
                    lanes.release(f.name)
                    # Record each verified file immediately, so resume only re-reads unfinished files.
                    if how in ("verified", "already-verified") or not verified_before(path, f.md5):
                        with contextlib.suppress(OSError, ValueError):
                            record_verified(path, f.md5, "downloaded and MD5-checked" if how == "verified"
                                            else "MD5-checked on disk by the download")
                    with verified_lock:
                        new = not verified_path.exists()
                        with verified_path.open("a", newline="", encoding="utf-8") as stream:
                            w = csv.DictWriter(stream, fieldnames=VERIFIED_FIELDS)
                            if new:
                                w.writeheader()
                            w.writerow({"Name": f.name, "Bytes": f.size, "MD5": f.md5,
                                        "ArchiveId": sel.identifier})
                    # said last: whoever works on the file from here on finds it recorded as checked (ADR 0032)
                    report_file_state("verified", f.size)
                except BaseException as exc:
                    with contextlib.suppress(Exception):
                        report_file_state("failed")
                    with failure_lock:
                        failures.append(exc)
                    stop.abort()
                    lanes.release(f.name)
                    raise

            lanes = Lanes(self.max_parallel_downloads, clock=self.monotonic, changed=at_once)
            if sel.files:
                workers = min(self.max_parallel_downloads, len(sel.files))
                LOG.info("Archive item download files=%d at once: %d, at most %d", len(sel.files), lanes.limit, workers)
                if workers == 1:
                    fetch_one(sel.files[0])
                else:
                    with concurrent.futures.ThreadPoolExecutor(
                            max_workers=workers, thread_name_prefix="archive-download") as pool:
                        try:
                            futures = [pool.submit(fetch_one, f) for f in sel.files]
                            for future in concurrent.futures.as_completed(futures):
                                # fetch_one records failures and tells active siblings to stop.
                                with contextlib.suppress(BaseException):
                                    future.result()
                        except BaseException:
                            stop.abort()
                            raise
                    if failures:
                        raise failures[0]
            manifest = dest_dir / "download-manifest.csv"
            rows = [{"Name": f.name, "Bytes": str(f.size), "MD5": f.md5, "ArchiveId": sel.identifier,
                     "Status": "verified"} for f in sel.files]
            write = not manifest.exists()
            if not write:
                prior = read_download_manifest(manifest)
                key = lambda r: (r["Name"], int(r["Bytes"]), r["MD5"].lower(), r["ArchiveId"])  # noqa: E731
                old_rows, new_rows = set(map(key, prior)), set(map(key, rows))
                if old_rows != new_rows:
                    # ADR 0021: more copies of the same item may be added to a manifest (every earlier row kept,
                    # unchanged); a row that would change or go is still refused
                    if not old_rows < new_rows:
                        raise ArtifactError(f"Existing download manifest differs; preserving it and refusing to "
                                            f"overwrite: {manifest}")
                    write = True
            if write:
                buf = io.StringIO()
                w = csv.DictWriter(buf, fieldnames=MANIFEST_FIELDS, quoting=csv.QUOTE_ALL)
                w.writeheader()
                w.writerows(rows)
                tmp = manifest.with_suffix(".csv.partial")
                tmp.write_text(buf.getvalue(), encoding="utf-8-sig")
                tmp.replace(manifest)
            note = dest_dir / "SOURCE-ITEM.txt"
            if note.exists():
                if f"Archive item: {sel.identifier}" not in note.read_text(encoding="utf-8-sig").splitlines():
                    raise ArtifactError(f"Existing source note belongs to another item; preserving it: {note}")
            else:
                note.write_text("\n".join([f"Archive item: {sel.identifier}", f"Title: {sel.title}",
                                           f"Source URL: {source_url}",
                                           "Downloaded file types: .tbc, .tbc.json, .efm/.efm.7z only.",
                                           "Manifest: download-manifest.csv", f"Verified files: {len(sel.files)}"])
                                + "\n", encoding="utf-8")
            completed = True
            return manifest
        finally:
            status("verified" if completed else "failed",
                   "" if completed else "downloader stopped before every selected file verified")


def read_download_manifest(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    for r in rows:
        if not {"Name", "Bytes", "MD5", "ArchiveId"} <= set(r):
            raise ArtifactError(f"{path} is not a download manifest (needs Name, Bytes, MD5, ArchiveId)")
    return rows

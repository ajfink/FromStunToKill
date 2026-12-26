"""Media sent directly from one app to the other over the network (owner, 2026-12-01; ADR 0014).

The shared folder has little room, and a hand-off before the stack carries 300–600 GiB of captures. Instead the
sending app serves the hand-off's own files over HTTP on the local network and the receiving app downloads them
straight to their places: captures into its default LaserDisc download folder, everything else into its working
folder (``SharedTree._check_media``). Nothing goes through the shared folder but a few bytes of address.

Safety:
* only files a *standing* hand-off of this machine lists are served, looked up by artifact key in its inventory —
  never a path from the request;
* every request carries that hand-off's random token (``X-FSTK-Token``), written only into the hand-off record in
  the shared folder; without it, or for any other episode, the answer is 404;
* a captures row the receiver no longer needs (the episode is stacked) is not served.

The receiver resumes an interrupted file from its ``.partial`` (HTTP Range), checks size and head/tail hash as for
any copy, and for the files the final encode is made from asks the sender for the whole-file SHA-256 (computed while
streaming, or on request) and compares it with what it received and with its own copy.

Each machine's firewall asks once to let the app accept connections (Windows: allow on Private networks).
"""
from __future__ import annotations

import contextlib
import hashlib
import itertools
import json
import os
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from fstk.core.errors import FstkError
from fstk.core.fsio import atomic_write_json, read_json
from fstk.core.identity import EpisodeId
from fstk.core.timeutil import utc_now_iso

API = "/fstk/v1"
DEFAULT_PORT = 47820
PORT_TRIES = 10
CHUNK = 8 * 1024 * 1024
ADDRESS_FILE = "direct.json"          # in this machine's own device folder of the shared tree
TOKEN_HEADER = "X-FSTK-Token"
PROGRESS_HEADER = "X-FSTK-Progress"      # "<bytes of the whole transfer here before this file>/<bytes in all>"
QUIET_S = 600                            # nothing asked for this long: the episode is not being sent any more
MAX_NOTE = 1024 * 1024                # the largest "received" note accepted (a few KB in practice)
PEER_FILE = "direct-peer.json"        # receiver: how to reach the sender without the shared folder


class DirectError(FstkError):
    pass


def local_addresses() -> list[str]:
    """This machine's IPv4 addresses on the network (the one with the default route first) and its host name."""
    out: list[str] = []
    with contextlib.suppress(OSError):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1))              # no packet is sent: picks the outgoing interface
            out.append(s.getsockname()[0])
        finally:
            s.close()
    with contextlib.suppress(OSError):
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            out.append(info[4][0])
    seen, ips = set(), []
    for ip in out:
        if ip not in seen and not ip.startswith("127."):
            seen.add(ip)
            ips.append(ip)
    return [*ips, socket.gethostname()]


# ------------------------------------------------------------------------------ sender
class MediaServer:
    """Serves the files of this machine's standing hand-offs. ``lookup(episode, key, token)`` → path or None."""

    def __init__(self, lookup: Callable[[EpisodeId, str, str], Path | None], *, device: str, port: int = DEFAULT_PORT,
                 bind: str = "0.0.0.0", receive: Callable[[EpisodeId, str, dict], tuple[int, str]] | None = None,
                 answer: Callable[[str, bytes, str], tuple[int, bytes, str]] | None = None):
        self.lookup, self.device, self.want_port, self.bind = lookup, device, port, bind
        self.receive = receive          # the receiver's "here, checked and running" note (2026-12-12)
        self.answer = answer            # another app asks what changed here (``link.Link.answer``, ADR 0045)
        self.httpd: ThreadingHTTPServer | None = None
        self.port = 0
        self._hashes: dict[tuple, str] = {}
        self._lock = threading.Lock()
        self._sending: dict[int, dict] = {}          # one entry per file being sent or hashed right now
        self._tokens = itertools.count(1)
        self._episodes: dict[str, dict] = {}         # episode → its whole transfer, as the receiver counts it

    def sending(self) -> list[dict]:
        """Files a peer is fetching from this machine right now: {"name", "peer", "done", "total", "what", "line"}.
        ``line``: how far, how fast and how long left ("152.3 of 410.0 GiB · 46 MB/s · about 1 h 30 min left"), the
        rate the peer pulls at, measured here (owner 2026-12-14)."""
        from fstk.core.rate import line

        with self._lock:
            entries = list(self._sending.values())
        out = []
        for v in entries:
            row = {k: val for k, val in v.items() if k != "rate"}
            rate = v.get("rate")
            row["line"] = line(rate) if rate is not None else ""
            out.append(row)
        return out

    def episodes(self) -> list[dict]:
        """The episodes being fetched from here, each as one transfer: {"episode", "done", "total", "line", "left_s",
        "what", "name" (the file)}. The receiver says with each file how much of the whole it has, so both computers show the same
        (owner 2026-12-24). It says nothing between files, while it checks what came: the episode stays listed."""
        from fstk.core.rate import line

        now = time.monotonic()
        with self._lock:
            live = {(v["episode"], v["what"]) for v in self._sending.values()}
            entries = [(ep, dict(v)) for ep, v in self._episodes.items()]
        out = []
        for ep, v in entries:
            busy = (ep, "sending") in live or (ep, "checking") in live
            if not busy and now - v["seen"] > QUIET_S:
                continue
            what = "sending" if v["total"] and v["done"] < v["total"] else "checking" if busy else "sent"
            size = f"{v['done'] / 2**30:,.1f} of {v['total'] / 2**30:,.1f} GiB"
            out.append({"episode": ep, "name": v["name"], "done": v["done"], "total": v["total"], "what": what,
                        "line": line(v["rate"]) if what == "sending" and (ep, "sending") in live else size,
                        "left_s": v["rate"].shown_remaining() if (ep, "sending") in live else None})
        return out

    def forget(self, episode: str) -> None:
        with self._lock:
            self._episodes.pop(episode, None)

    def _whole(self, episode: str, name: str, header: str, start: int, size: int) -> dict:
        """The transfer a file belongs to, at the point where this file starts. ``header``: what the receiver has
        and how much there is in all; an older app does not say, and then the files are added up as they are asked for."""
        from fstk.core.rate import MOVE, RateEstimator

        have, _, total = header.partition("/")
        with self._lock:
            v = self._episodes.get(episode)
            if have.isdigit() and total.isdigit():
                before, whole = int(have), int(total)
            else:
                before = v["done"] if v is not None else 0
                whole = before + size
            if v is None:
                v = self._episodes[episode] = {"rate": RateEstimator(), "done": 0, "total": whole, "before": before,
                                               "seen": 0.0}
            v.update(before=before, name=name, done=min(before + start, whole), total=whole, seen=time.monotonic())
            v["rate"].rebase(v["done"], whole)            # what was there already did not move just now
            v["rate"].update(v["done"], whole, MOVE)
            return v

    def _begin(self, path: Path, peer: str, what: str, total: int, start: int = 0, episode: str = "") -> int:
        with self._lock:
            token = next(self._tokens)
            from fstk.core.rate import CHECK, MOVE, RateEstimator

            rate = RateEstimator()
            rate.update(start, total, CHECK if what == "checking" else MOVE)
            self._sending[token] = {"name": path.name, "peer": peer, "done": start, "total": total, "what": what,
                                    "rate": rate, "episode": episode}
            return token

    def _end(self, token: int) -> None:
        from fstk.core.rate import WAIT

        with self._lock:
            entry = self._sending.pop(token, None)
            v = self._episodes.get((entry or {}).get("episode", ""))
            if v is not None:                            # until the next file: the receiver checks what came
                v["seen"] = time.monotonic()
                v["rate"].update(v["done"], v["total"], WAIT)

    def start(self) -> int:
        if self.httpd is not None:
            return self.port
        handler = self._handler()
        last: OSError | None = None
        for port in range(self.want_port, self.want_port + PORT_TRIES):
            try:
                self.httpd = ThreadingHTTPServer((self.bind, port), handler)
                break
            except OSError as exc:
                last = exc
        if self.httpd is None:
            raise DirectError(f"no free port from {self.want_port} to {self.want_port + PORT_TRIES - 1}: {last}")
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, name="fstk-media-server", daemon=True).start()
        return self.port

    def stop(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None

    def _key(self, path: Path) -> tuple:
        st = path.stat()
        return (str(path), st.st_size, st.st_mtime_ns)

    def full_hash(self, path: Path) -> str:
        key = self._key(path)
        with self._lock:
            known = self._hashes.get(key)
        if known:
            return known
        digest = hashlib.sha256()
        with path.open("rb") as fh:
            while block := fh.read(CHUNK):
                digest.update(block)
        with self._lock:
            self._hashes[key] = digest.hexdigest()
        return self._hashes[key]

    def _handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, fmt, *args):         # the app log, not stderr
                import logging

                talk = self.path.startswith(f"{API}/link")        # twice a minute from every other app
                logging.getLogger("fstk.direct").log(logging.DEBUG if talk else logging.INFO, "%s %s",
                                                     self.address_string(), fmt % args)

            def _json(self, code: int, doc: dict) -> None:
                body = json.dumps(doc).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):                          # http.server's name
                parts = [urllib.parse.unquote(p) for p in self.path.split("?")[0].split("/") if p]
                if parts == ["fstk", "v1", "ping"]:
                    return self._json(200, {"app": "fstk", "device": server.device})
                if len(parts) not in (5, 6) or parts[:3] != ["fstk", "v1", "media"]:
                    return self._json(404, {"error": "not found"})
                try:
                    ep = EpisodeId.parse(parts[3])
                except Exception:
                    return self._json(404, {"error": "not found"})
                path = server.lookup(ep, parts[4], self.headers.get(TOKEN_HEADER, ""))
                if path is None or not path.is_file():
                    return self._json(404, {"error": "not found"})
                if len(parts) == 6:
                    if parts[5] != "sha256":
                        return self._json(404, {"error": "not found"})
                    token = server._begin(path, self.client_address[0], "checking", path.stat().st_size,
                                          episode=ep.canonical)
                    try:
                        return self._json(200, {"sha256": server.full_hash(path), "bytes": path.stat().st_size})
                    finally:
                        server._end(token)
                return self._send(path, ep.canonical)

            def do_POST(self):                         # http.server's name
                """``POST /fstk/v1/received/<episode>`` with the hand-off's token: the receiver's note that the
                hand-off is complete, sent straight here (Mac 2026-12-12: it loses the shared folder now and then)."""
                parts = [urllib.parse.unquote(p) for p in self.path.split("?")[0].split("/") if p]
                length = int(self.headers.get("Content-Length") or 0)
                if parts == ["fstk", "v1", "link"] and server.answer is not None and 0 < length <= MAX_NOTE:
                    from .link import AUTH_HEADER

                    code, raw, proof = server.answer(self.headers.get(AUTH_HEADER, ""), self.rfile.read(length),
                                                     self.client_address[0])
                    with contextlib.suppress(OSError):            # it did not wait for the answer
                        self.send_response(code)
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header(AUTH_HEADER, proof)
                        self.end_headers()
                        self.wfile.write(raw)
                    return None
                if len(parts) != 4 or parts[:3] != ["fstk", "v1", "received"] or server.receive is None \
                        or not 0 < length <= MAX_NOTE:
                    if 0 < length <= MAX_NOTE:
                        self.rfile.read(length)
                    return self._json(404, {"error": "not found"})
                body = self.rfile.read(length)
                try:
                    ep = EpisodeId.parse(parts[3])
                    doc = json.loads(body.decode())
                    if not isinstance(doc, dict):
                        raise ValueError("not an object")
                except Exception:
                    return self._json(400, {"error": "not a receipt"})
                code, why = server.receive(ep, self.headers.get(TOKEN_HEADER, ""), doc)
                return self._json(code, {"ok": code == 200, "why": why})

            def _send(self, path: Path, episode: str) -> None:
                size = path.stat().st_size
                start = 0
                rng = self.headers.get("Range", "")
                if rng.startswith("bytes=") and rng.endswith("-"):
                    with contextlib.suppress(ValueError):
                        start = int(rng[6:-1])
                if start > size:
                    return self._json(416, {"error": "range"})
                self.send_response(206 if start else 200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size - start))
                if start:
                    self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
                self.end_headers()
                key = server._key(path)
                digest = hashlib.sha256() if start == 0 else None
                sent = 0
                token = server._begin(path, self.client_address[0], "sending", size, start, episode)
                entry = server._sending[token]
                whole = server._whole(episode, path.name, self.headers.get(PROGRESS_HEADER, ""), start, size)
                try:
                    with path.open("rb") as fh:
                        fh.seek(start)
                        while block := fh.read(CHUNK):
                            self.wfile.write(block)
                            sent += len(block)
                            entry["done"] = start + sent
                            entry["rate"].update(start + sent, size)
                            whole["done"] = min(whole["before"] + start + sent, whole["total"])
                            whole["rate"].update(whole["done"], whole["total"])
                            if digest is not None:
                                digest.update(block)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return                              # the receiver stopped; it resumes from its .partial
                finally:
                    server._end(token)
                if digest is not None and sent == size:
                    with server._lock:
                        server._hashes[key] = digest.hexdigest()

        return Handler


def publish_address(device_dir: Path, *, device: str, port: int) -> dict:
    doc = {"schema": "fstk-direct-v1", "device": device, "port": port, "hosts": local_addresses(),
           "pid": os.getpid(), "utc": utc_now_iso()}
    device_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(device_dir / ADDRESS_FILE, doc)
    return doc


def withdraw_address(device_dir: Path) -> None:
    with contextlib.suppress(OSError):
        (device_dir / ADDRESS_FILE).unlink()


# ------------------------------------------------------------------------------ receiver
class Remote:
    """The sending app, as reached from here. ``device_dir``: the sender's own device folder (its address)."""

    def __init__(self, device_dir: Path, *, device: str, episode: EpisodeId | None, token: str, timeout: float = 15.0):
        self.device_dir, self.device, self.episode, self.token, self.timeout = device_dir, device, episode, token, timeout
        self.base = ""
        self.whole: tuple[int, int] | None = None        # (bytes here, bytes in all) of the transfer, for the sender
        self.reached: dict | None = None
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # never through a proxy

    def address(self) -> dict | None:
        """The sender's published address (hosts, port), or None when the shared folder cannot be read."""
        with contextlib.suppress(OSError, ValueError, FstkError):
            path = self.device_dir / ADDRESS_FILE
            if path.is_file():
                return read_json(path)
        return None

    def connect(self, known: dict | None = None) -> str:
        """Find the sender: the first of its published addresses that answers as that device. ``known``: an address
        kept from an earlier connection, tried when the shared folder cannot be read."""
        doc = self.address() or known
        if not doc:
            raise DirectError(f"{self.device} is not offering its media right now: open FromStunToKill there "
                              "(it offers a hand-off's media while it is open)")
        tried = []
        for host in doc.get("hosts") or []:
            base = f"http://{host}:{int(doc['port'])}{API}"
            try:
                with self._open.open(f"{base}/ping", timeout=4) as resp:
                    if json.loads(resp.read().decode()).get("device") == self.device:
                        self.base = base
                        # the answering host first: kept by the receiver to find the sender without the share
                        self.reached = {"hosts": [host, *[h for h in doc.get("hosts") or [] if h != host]],
                                        "port": int(doc["port"])}
                        return base
            except (OSError, ValueError) as exc:
                tried.append(f"{host}: {getattr(exc, 'reason', exc)}")
        raise DirectError(f"could not reach {self.device} on port {doc.get('port')} ({'; '.join(tried) or 'no address'}). "
                          "Is FromStunToKill open there, and allowed through that machine's firewall on Private "
                          "networks?")

    def send_receipt(self, doc: dict, *, known: dict | None = None) -> None:
        """Give the sender the receiver's "here, checked and running" note directly. Raises DirectError."""
        if not self.base:
            self.connect(known)
        url = "/".join([self.base, "received", urllib.parse.quote(self.episode.canonical, safe="")])
        body = json.dumps(doc).encode()
        req = urllib.request.Request(url, data=body, method="POST",
                                     headers={TOKEN_HEADER: self.token, "Content-Type": "application/json"})
        try:
            with self._open.open(req, timeout=self.timeout) as resp:
                answer = json.loads(resp.read().decode() or "{}")
        except urllib.error.HTTPError as exc:
            why = ""
            with contextlib.suppress(Exception):
                why = json.loads(exc.read().decode()).get("why") or ""
            raise DirectError(f"{self.device} did not take the note ({exc.code}){': ' + why if why else ''}") from None
        except (OSError, ValueError) as exc:
            raise DirectError(f"could not reach {self.device}: {getattr(exc, 'reason', exc)}") from None
        if not answer.get("ok"):
            raise DirectError(f"{self.device} did not take the note: {answer.get('why') or answer}")

    def _url(self, key: str, *extra: str) -> str:
        if not self.base:
            self.connect()
        parts = [self.base, "media", urllib.parse.quote(self.episode.canonical, safe=""),
                 urllib.parse.quote(key, safe=""), *extra]
        return "/".join(parts)

    def sha256(self, key: str) -> str:
        req = urllib.request.Request(self._url(key, "sha256"), headers={TOKEN_HEADER: self.token})
        try:
            with self._open.open(req, timeout=None) as resp:    # may hash a large file first
                return str(json.loads(resp.read().decode())["sha256"])
        except (OSError, ValueError, KeyError) as exc:
            raise DirectError(f"{self.device} did not give the whole-file hash of {key}: {exc}") from None

    def fetch(self, key: str, part: Path, *, on_block: Callable[[bytes], None], cancel=None) -> None:
        """Download ``key`` into ``part``, continuing from what ``part`` already holds. ``on_block`` sees every
        byte of the file in order (the bytes already in ``part`` first)."""
        have = part.stat().st_size if part.is_file() else 0
        headers = {TOKEN_HEADER: self.token}
        if have:
            headers["Range"] = f"bytes={have}-"
        if self.whole is not None:
            headers[PROGRESS_HEADER] = f"{self.whole[0]}/{self.whole[1]}"
        req = urllib.request.Request(self._url(key), headers=headers)
        try:
            resp = self._open.open(req, timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            if exc.code == 416 and have:                         # our partial is longer than the file: start again
                part.unlink()
                return self.fetch(key, part, on_block=on_block, cancel=cancel)
            raise DirectError(f"{self.device} refused {key} ({exc.code}): the hand-off may have been taken back "
                              "or changed") from None
        except OSError as exc:
            raise DirectError(f"lost {self.device} while asking for {key}: {getattr(exc, 'reason', exc)}") from None
        with resp:
            mode = "ab"
            if have and resp.status != 206:                      # the server sent the whole file: start again
                have, mode = 0, "wb"
            length = resp.headers.get("Content-Length")
            expect = have + int(length) if length and length.isdigit() else None
            if have:
                with part.open("rb") as fh:
                    while block := fh.read(CHUNK):
                        on_block(block)
            part.parent.mkdir(parents=True, exist_ok=True)
            with part.open(mode) as out:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise DirectError("stopped by the person; the part already here is kept and resumed next time")
                    try:
                        block = resp.read(CHUNK)
                    except OSError as exc:
                        raise DirectError(f"lost {self.device} during {key}: {exc}; it resumes from here next "
                                          "time") from None
                    if not block:
                        break
                    out.write(block)
                    on_block(block)
            got = part.stat().st_size
        if expect is not None and got != expect:
            # http.client's read(n) returns b"" when the connection closes early rather than raising: a cut-off
            # stream once looked complete and a 60 GiB part was renamed into place (Legion 2026-12-02, S02E15)
            raise DirectError(f"{self.device} stopped sending {key} after {got} of {expect} bytes; it resumes from "
                              "here next time")

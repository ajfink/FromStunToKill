"""The apps tell each other directly what changed (ADR 0045, owner 2026-12-26: "Is there a stronger direct peer-to-peer
connection setup we could enable between sessions on different machines…").

Every computer writes only in its own folder of the shared tree (``devices/<DEVICE>-<ID>``) and reads the others'. That
folder now travels straight from app to app:

* **Own folder, here first** (``OwnFolder``). It is kept in this computer's data folder and written there. A thread copies
  what changed into the shared folder behind it. Nothing waits for the shared folder any more.
* **The others' folders** (``Mirror``). Each app keeps a copy of every other app's folder. It asks the other app "what is
  different from this?", and the answer waits there until something is, half a minute at most. So a change arrives when it is
  made.
* **The shared folder stays.** It is read, as before, for every computer that cannot be reached directly: its app is closed or
  older, or its firewall says no. ``SharedTree.folder_of`` decides, for each reading.

Requests and answers are signed with a key that the computers find in the shared folder, so only those that can read that
folder can ask, and nobody else can answer in their name. They are not encrypted: this is for a network at home, and what
travels is what lies in the shared folder.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fstk.core.errors import FstkError
from fstk.core.fsio import LockBusyError, atomic_write_bytes, atomic_write_json, read_json, system_lock

LOG = logging.getLogger("fstk.link")
FOLDER = "shared-copy"                 # in the data folder: <device>/… for this computer and each other one
KEY_FILE = "direct-key.json"           # in the shared folder, beside devices/
LOCAL_MARK = ".local"                  # an episode's own folder here holds what the shared one held
AUTH_HEADER = "X-FSTK-Link"
PATH = "/fstk/v1/link"
WAIT_S = 25.0                          # an answer is held this long when nothing is new
LIVE_S = 60.0                          # not heard from for longer: the shared folder is read again
LOOK_S = 3.0                           # own files are looked at this often, and at once when told
PEERS_S = 60.0
CLOCK_S = 6 * 3600.0                   # the clocks of two computers may differ by this much
MAX_BATCH = 12 * 1024 * 1024           # of file content in one answer
MAX_ANSWER = 96 * 1024 * 1024
NAME = re.compile(r"[A-Za-z0-9][\w.-]{0,120}")
_PART = r'[^\\/:*?"<>|\x00-\x1f]*[^\\/:*?"<>|\x00-\x1f. ]'
REL = re.compile(rf"(?:[\w-][\w.-]*\.json|episodes/[\w-]+/[\w-]+/(?:[\w-][\w.-]*\.json|snapshots/[0-9a-f]{{16}}/(?:{_PART}/)*{_PART}))")
#: what is removed from the shared folder when it is gone here: the notes of a hand-off, and this app's address
GOES = re.compile(r"direct\.json|episodes/[^/]+/[^/]+/handoff-[\w-]+\.json")
#: files of the own folder that mean nothing to an app that is told directly
QUIET = re.compile(r"(?:heartbeat|device|doorbell-.*)\.json")


def tag(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()[:16]


def ok_rel(rel: str) -> bool:
    return bool(REL.fullmatch(rel)) and ".." not in rel.split("/") and len(rel) < 400


def _episode_of(rel: str) -> str:
    return "/".join(rel.split("/")[:3]) if rel.startswith("episodes/") else ""


def _snapshot_of(rel: str) -> str:
    parts = rel.split("/")
    return "/".join(parts[:5]) if len(parts) > 5 and parts[3] == "snapshots" else ""


def _order(rel: str) -> tuple[int, str]:
    """A snapshot before the status that names it, its list of files last."""
    if _snapshot_of(rel):
        return (1 if rel.endswith("/files.json") else 0), rel
    return (3 if rel.endswith("/status.json") else 4 if rel.startswith("doorbell-") else 2), rel


# ------------------------------------------------------------------------------ this computer's own folder
class OwnFolder:
    """This computer's folder of the shared tree, in the data folder. ``share``: where it lies in the shared folder."""

    def __init__(self, base: Path, device: str, share: Path):
        self.dir, self.share = Path(base) / device, Path(share)
        self._index_path = Path(base) / "published.json"
        self._whole = Path(base) / "complete"
        self._lock = threading.RLock()
        self._publishing = threading.Lock()
        self._seen: dict[str, tuple[tuple, str]] = {}            # rel → (size, time, file number), tag
        self._status: dict[str, tuple[str, str]] = {}            # status rel → its tag, the snapshot it hands off
        self.published: dict[str, str] = {}
        with contextlib.suppress(OSError, ValueError, FstkError):
            doc = read_json(self._index_path)
            if doc.get("share") == str(self.share):
                self.published = {str(k): str(v) for k, v in doc["files"].items()}
        #: every episode's files are here, so this folder can be listed and given to others. Found out at each start: a
        #: command may have worked in the shared folder meanwhile
        self.complete = False
        self.tags: dict[str, str] = {}

    # -- what is here
    def ensure(self, series: str, code: str) -> Path:
        """The episode's own folder here. The first time, what the shared folder holds of it is copied."""
        folder = self.dir / "episodes" / series / code
        if (folder / LOCAL_MARK).is_file():
            return folder
        with self._lock:
            if (folder / LOCAL_MARK).is_file():
                return folder
            there = self.share / "episodes" / series / code
            if self.complete and not folder.is_dir():
                pass                                      # new: only this computer writes there, and all it wrote is here
            elif there.is_dir():
                rel, held = f"episodes/{series}/{code}", set()
                for p in there.iterdir():
                    if p.suffix == ".json" and not p.name.startswith(".") and p.is_file():
                        raw = p.read_bytes()
                        atomic_write_bytes(folder / p.name, raw)
                        self.published[f"{rel}/{p.name}"] = tag(raw)
                        held.add(p.name)
                for p in folder.glob("*.json"):          # left from before a program without a link worked on it
                    if p.name not in held:
                        p.unlink()
                        self.published.pop(f"{rel}/{p.name}", None)
            elif not self.share.parent.is_dir():
                raise FstkError(f"the shared folder is not reachable now, and what it holds of {series}:{code} is not known "
                                "here yet")
            folder.mkdir(parents=True, exist_ok=True)
            (folder / LOCAL_MARK).write_bytes(b"")
        return folder

    def names(self) -> list[tuple[str, str]]:
        """(series, code) of every episode this computer has published."""
        found: set[tuple[str, str]] = set()
        for base in (self.dir / "episodes", *(() if self.complete else (self.share / "episodes",))):
            if base.is_dir():
                found |= {(c.parent.name, c.name) for c in base.glob("*/*") if not c.name.startswith(".")}
        return sorted(found)

    def fetch_all(self, stop: threading.Event) -> bool:
        """What is not here yet of every episode's files. True when all are here."""
        try:
            if not self.complete:
                next(iter(self.share.parent.iterdir()), None)     # is_dir says no, not why, when the share is away
            for series, code in self.names():
                if stop.is_set():
                    return False
                self.ensure(series, code)
        except (OSError, FstkError):
            if not self._whole.is_file():
                raise
            LOG.info("the shared folder does not answer; this computer's shared files are here from before")
            self.complete = True                          # (what a command changed there meanwhile is not known)
        if self.complete:
            return True
        self._whole.parent.mkdir(parents=True, exist_ok=True)
        self._whole.write_bytes(b"")
        self.complete = True
        return True

    def look(self) -> bool:
        """Read what changed here since the last look. True when anything did."""
        found: dict[str, str] = {}
        seen: dict[str, tuple[tuple, str]] = {}
        for root, dirs, files in os.walk(self.dir):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            base = os.path.relpath(root, self.dir).replace(os.sep, "/")
            for name in files:
                if name.startswith(".") or name.endswith(".tmp"):
                    continue
                rel = name if base == "." else f"{base}/{name}"
                with contextlib.suppress(OSError):               # replaced this moment: the next look
                    st = os.stat(os.path.join(root, name))
                    sig = (st.st_size, st.st_mtime_ns, st.st_ino)
                    old = self._seen.get(rel)
                    seen[rel] = old if old is not None and old[0] == sig else (
                        sig, tag(Path(root, name).read_bytes()))
                    found[rel] = seen[rel][1]
        with self._lock:
            changed = found != self.tags
            self._seen, self.tags = seen, found
        return changed

    def served(self) -> dict[str, str]:
        """What other apps are given: every small file, and the snapshot of what is handed off."""
        with self._lock:
            tags = dict(self.tags)
        wanted = set()
        for rel, t in tags.items():
            if not rel.endswith("/status.json") or _snapshot_of(rel):
                continue
            if self._status.get(rel, ("", ""))[0] != t:
                snap = ""
                with contextlib.suppress(OSError, ValueError, FstkError, AttributeError):
                    doc = read_json(self.dir / rel)
                    if doc.get("state") == "handed-off":
                        snap = str((doc.get("handoff") or {}).get("snapshot") or "")
                self._status[rel] = (t, snap)
            if self._status[rel][1]:
                wanted.add(f"{_episode_of(rel)}/snapshots/{self._status[rel][1]}")
        return {rel: t for rel, t in tags.items()
                if ok_rel(rel) and not QUIET.fullmatch(rel) and (not _snapshot_of(rel) or _snapshot_of(rel) in wanted)}

    # -- into the shared folder
    def waiting(self) -> tuple[list[str], list[str]]:
        """(changed, gone) since the shared folder was last written."""
        with self._lock:
            changed = [rel for rel, t in self.tags.items() if self.published.get(rel) != t]
            gone = [rel for rel in self.published if rel not in self.tags and GOES.fullmatch(rel)]
        return sorted(changed, key=_order), sorted(gone)

    def publish(self, *, stop: threading.Event | None = None, until: float | None = None, only: str = "") -> bool:
        """Copy what changed into the shared folder. True when it holds everything. ``only``: one episode's."""
        changed, gone = self.waiting()
        if only:
            changed, gone = ([r for r in rels if _episode_of(r) == only] for rels in (changed, gone))
        if not changed and not gone:
            return True
        with self._publishing:
            return self._publish(changed, gone, stop, until)

    def _publish(self, changed: list[str], gone: list[str], stop: threading.Event | None, until: float | None) -> bool:
        done: set[str] = set()
        whole = True
        try:
            for rel in changed:
                if (stop is not None and stop.is_set()) or (until is not None and time.monotonic() > until):
                    whole = False
                    break
                snap = _snapshot_of(rel)
                if snap in done:
                    continue
                if snap:
                    self._publish_snapshot(snap, [r for r in changed if _snapshot_of(r) == snap])
                    done.add(snap)
                    continue
                with contextlib.suppress(FileNotFoundError):       # gone again: the next look says so
                    raw = (self.dir / rel).read_bytes()
                    if tag(raw) != self.tags.get(rel):
                        # written since the last look: it may name a snapshot that is not in ``changed``. The next look
                        # sees both, and calls for this again
                        whole = False
                        continue
                    atomic_write_bytes(self.share / rel, raw)
                    self.published[rel] = tag(raw)
            for rel in gone if whole else ():
                (self.share / rel).unlink(missing_ok=True)
                self.published.pop(rel, None)
        finally:
            with contextlib.suppress(OSError):
                atomic_write_json(self._index_path, {"share": str(self.share), "files": dict(self.published)})
        return whole

    def _publish_snapshot(self, snap: str, rels: list[str]) -> None:
        final = self.share / snap
        if not (final / "files.json").is_file():
            temp = final.with_name(f".tmp-{final.name}-{secrets.token_hex(4)}")
            for rel in rels:
                atomic_write_bytes(temp / rel[len(snap) + 1:], (self.dir / rel).read_bytes())
            try:
                os.replace(temp, final)
            except OSError:
                if not (final / "files.json").is_file():
                    raise
                shutil.rmtree(temp, ignore_errors=True)
        for rel in rels:
            self.published[rel] = self.tags.get(rel, "")

    def tidy(self, *, older_than_s: float = 3600.0) -> None:
        """Snapshots that are in the shared folder and that no status names any more go from here."""
        for status in self.dir.glob("episodes/*/*/status.json"):
            with contextlib.suppress(OSError, ValueError, FstkError, AttributeError):
                doc = read_json(status)
                keep = {str(doc.get("snapshot")), str((doc.get("handoff") or {}).get("snapshot"))}
                for snap in (status.parent / "snapshots").glob("*"):
                    rel = snap.relative_to(self.dir).as_posix()
                    files = [r for r in list(self.tags) if _snapshot_of(r) == rel]
                    if snap.name in keep or snap.name.startswith(".") or not files \
                            or any(self.published.get(r) != self.tags.get(r) for r in files) \
                            or time.time() - (snap / "files.json").stat().st_mtime < older_than_s:
                        continue
                    shutil.rmtree(snap, ignore_errors=True)
                    for r in files:
                        self.published.pop(r, None)


# ------------------------------------------------------------------------------ another computer's folder
class Mirror:
    """What another computer's folder holds, as its app last said."""

    def __init__(self, base: Path, device: str):
        self.dir = Path(base) / device
        self.tags: dict[str, str] | None = None

    def have(self) -> dict[str, str]:
        if self.tags is None:
            self.tags = {}
            for p in self.dir.rglob("*") if self.dir.is_dir() else ():
                rel = p.relative_to(self.dir).as_posix()
                if p.is_file() and ok_rel(rel):
                    self.tags[rel] = tag(p.read_bytes())
        return self.tags

    def take(self, files: dict[str, str], gone: list[str]) -> list[str]:
        """Write what came, in the order it came. The rels that changed."""
        have, changed = self.have(), []
        for rel, text in files.items():
            if not ok_rel(rel):
                raise FstkError(f"not a file of a shared folder: {rel!r}")
            raw = base64.b64decode(text)
            atomic_write_bytes(self.dir / rel, raw)
            have[rel] = tag(raw)
            changed.append(rel)
        for rel in gone:
            if ok_rel(rel) and have.pop(rel, None) is not None:
                (self.dir / rel).unlink(missing_ok=True)
                changed.append(rel)
        return changed


# ------------------------------------------------------------------------------ the link
@dataclass
class Peer:
    device: str
    mirror: Mirror
    synced: float = 0.0                # when its app last answered with everything (monotonic; 0: never, or lost)
    heard: float = 0.0                 # when its app last asked this one
    has: dict[str, str] = field(default_factory=dict)        # what it said it has of this computer's folder
    address: dict | None = None
    why: str = ""                      # why it is not reached directly
    wake: threading.Event = field(default_factory=threading.Event)


class Older(FstkError):
    """The other app does not know this conversation."""


def sign(key: bytes, *parts: bytes | str) -> str:
    msg = b"\n".join(p if isinstance(p, bytes) else p.encode() for p in parts)
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


class Link:
    """This app's end of it. ``on_change(device, rels)`` is called on one of its threads."""

    def __init__(self, profile, ident, *, on_change: Callable[[str, list[str]], None] | None = None):
        self.profile, self.device = profile, ident.name
        self.ident = ident
        self.root = Path(profile.shared_root)
        self.base = Path(profile.data_root) / FOLDER
        self.own = OwnFolder(self.base, ident.name, self.root / "devices" / ident.name)
        self.on_change = on_change
        self.key = b""
        self.port = 0
        self.stopping = threading.Event()
        self._peers: dict[str, Peer] = {}
        self._listed: tuple[float, list[str]] | None = None       # the other computers in the shared folder
        self._lock = threading.Lock()
        self._news = threading.Condition()                        # own files changed
        self._look = threading.Event()
        self._write = threading.Event()
        self._nonces: dict[str, float] = {}
        self._held: Any = None
        self._open = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # -- start and stop
    def claim(self) -> bool:
        """Only one app on this computer keeps the folder. False: another one does."""
        self.base.mkdir(parents=True, exist_ok=True)
        held = system_lock(self.base / "link.lock", timeout=0.2)
        try:
            held.__enter__()
        except LockBusyError:
            return False
        self._held = held
        return True

    def start(self, port: int) -> None:
        """After the media server listens on ``port``."""
        self.port = port
        with contextlib.suppress(OSError, ValueError, FstkError):
            doc = read_json(self.base / "peers.json")
            for name, address in doc["peers"].items():
                self._peer(str(name)).address = address
        for name, fn in (("link-own", self._watch_own), ("link-share", self._write_share), ("link-peers", self._watch_peers)):
            threading.Thread(target=self._keep, args=(fn,), name=name, daemon=True).start()

    def stop(self, *, wait_s: float = 5.0) -> None:
        """Say goodbye, and give the shared folder what is still on its way there; the rest is copied at the next start."""
        self.stopping.set()
        with self._news:
            self._news.notify_all()
        for ev in (self._look, self._write, *(p.wake for p in self._peers.values())):
            ev.set()
        with contextlib.suppress(OSError, FstkError):
            self.own.look()
            self.own.publish(until=time.monotonic() + wait_s)
        if self._held is not None:
            with contextlib.suppress(Exception):
                self._held.__exit__(None, None, None)
            self._held = None

    def _keep(self, fn: Callable[[], None]) -> None:
        """Run a thread's work; what goes wrong is written down and it goes on."""
        while not self.stopping.is_set():
            try:
                fn()
            except Exception:
                LOG.exception("%s", threading.current_thread().name)
                self.stopping.wait(10.0)

    def changed(self) -> None:
        """This computer's own folder was written: tell the others now."""
        self._look.set()

    # -- what SharedTree asks
    def live(self, device: str) -> bool:
        p = self._peers.get(device)
        return p is not None and p.synced > 0 and time.monotonic() - p.synced < LIVE_S

    def folder_of(self, device: str) -> Path | None:
        """The copy of another computer's folder, while its app keeps it up to date."""
        return self._peers[device].mirror.dir if self.live(device) else None

    def peers(self) -> list[str] | None:
        """The other computers in the shared folder, as last listed. None: not listed yet."""
        return list(self._listed[1]) if self._listed is not None else None

    def has(self, device: str, rel: str) -> bool:
        """That computer's app has this version of a file of this computer's folder."""
        p, now = self._peers.get(device), self.own.tags.get(rel)
        return p is not None and now is not None and p.has.get(rel) == now

    def state(self, device: str) -> tuple[bool, str]:
        """(reached directly, why not)."""
        p = self._peers.get(device)
        return self.live(device), "" if p is None else p.why

    def _peer(self, device: str) -> Peer:
        with self._lock:
            if device not in self._peers:
                self._peers[device] = Peer(device, Mirror(self.base, device))
            return self._peers[device]

    # -- threads
    def _watch_own(self) -> None:
        if self.own.look():
            self._write.set()
            with self._news:
                self._news.notify_all()
        self._look.wait(LOOK_S)
        self._look.clear()

    def _write_share(self) -> None:
        delay = 2.0
        fetched = tidied = -1e9
        while not self.stopping.is_set():
            self._write.wait(LOOK_S * 5)
            self._write.clear()
            try:
                self.own.publish(stop=self.stopping)
                if time.monotonic() - fetched > (300 if self.own.complete else 30):
                    fetched, was = time.monotonic(), self.own.complete
                    if self.own.fetch_all(self.stopping) and not was:
                        LOG.info("this computer's shared files are all here; other apps are given them directly")
                        self.changed()
                if time.monotonic() - tidied > 3600:
                    tidied = time.monotonic()
                    self.own.tidy()
                delay = 2.0
            except (OSError, FstkError) as exc:
                LOG.info("the shared folder does not take this computer's files now (%s); trying again", exc)
                self.stopping.wait(delay)
                delay = min(delay * 2, 60.0)
                self._write.set()

    def _watch_peers(self) -> None:
        devices = self.root / "devices"
        try:
            if not self.key:
                self.key = self._shared_key()
            found = sorted(p.name for p in devices.iterdir() if p.name != self.device and NAME.fullmatch(p.name)
                           and p.is_dir() and (p / "device.json").is_file())
            self._listed = (time.monotonic(), found)
        except OSError as exc:
            LOG.debug("the shared folder cannot be listed: %s", exc)
            found = list(self._peers)
        if self.key:
            for name in found:
                self._follow_from_now_on(name)
        self.stopping.wait(PEERS_S if self.key else 5.0)

    def _follow_from_now_on(self, name: str) -> None:
        p = self._peer(name)
        with self._lock:
            if getattr(p, "thread", None) is not None:
                return
            p.thread = threading.Thread(target=self._keep, args=(lambda: self._follow(p),), name=f"link-{name}", daemon=True)
        p.thread.start()

    def _shared_key(self) -> bytes:
        """The key all computers of this shared folder use; the first one makes it. Kept here too, for when the shared
        folder is away."""
        here, there = self.base / "key.json", self.root / KEY_FILE
        doc: dict = {}
        try:
            if not there.is_file():
                with contextlib.suppress(FileExistsError):
                    atomic_write_json(there, {"schema": "fstk-direct-key-v1", "key": secrets.token_hex(32)}, exclusive=True)
            doc = read_json(there)
            atomic_write_json(here, doc)
            with contextlib.suppress(OSError):
                here.chmod(0o600)
        except (OSError, ValueError, FstkError):
            with contextlib.suppress(OSError, ValueError, FstkError):
                doc = read_json(here)
        try:
            key = bytes.fromhex(str(doc.get("key") or ""))
        except ValueError:
            key = b""
        return key if len(key) >= 32 else b""

    # -- asking another app
    def _follow(self, p: Peer) -> None:
        """Keep the copy of one computer's folder up to date, until the app closes."""
        from .direct import Remote

        remote, delay = None, 2.0
        while not self.stopping.is_set():
            try:
                if remote is None:
                    remote = Remote(self.root / "devices" / p.device, device=p.device, episode=None, token="")
                    remote.connect(p.address)
                    p.address = remote.reached
                    self._remember()
                reply = self._ask(p, remote.base, wait=WAIT_S if p.synced else 0.0)
                changed = p.mirror.take(reply.get("files") or {}, reply.get("gone") or [])
                whole = bool(reply.get("ready")) and not reply.get("more")
                if reply.get("closing"):
                    raise FstkError("its app is closing")
                if whole and not p.synced:
                    LOG.info("%s is reached directly (%s)", p.device, remote.base)
                p.synced, p.why, delay = (time.monotonic(), "", 2.0) if whole else (p.synced, p.why, delay)
                if changed and self.on_change is not None:
                    self.on_change(p.device, changed)
                if not reply.get("ready"):
                    p.why = "its app is still reading its files from the shared folder"
                    self.stopping.wait(5.0)
            except Exception as exc:
                was, p.synced, remote = p.synced, 0.0, None
                p.why = str(exc)
                if was:
                    LOG.info("%s is not reached directly any more: %s", p.device, exc)
                    if self.on_change is not None:
                        self.on_change(p.device, [])
                else:
                    LOG.debug("%s is not reached directly: %s", p.device, exc)
                p.wake.wait(120.0 if isinstance(exc, Older) else delay)
                p.wake.clear()
                delay = min(delay * 2, 60.0)

    def _remember(self) -> None:
        with contextlib.suppress(OSError):
            atomic_write_json(self.base / "peers.json",
                              {"peers": {p.device: p.address for p in list(self._peers.values()) if p.address}})

    def _ask(self, p: Peer, base: str, *, wait: float) -> dict:
        from .direct import local_addresses

        body = json.dumps({"from": self.device, "have": p.mirror.have(), "wait": wait, "port": self.port,
                           "hosts": local_addresses()}).encode()
        stamp, nonce = str(int(time.time())), secrets.token_hex(12)
        head = f"{stamp}.{nonce}.{sign(self.key, 'ask', p.device, stamp, nonce, body)}"
        req = urllib.request.Request(base.removesuffix("/fstk/v1") + PATH, data=body, method="POST",
                                     headers={AUTH_HEADER: head, "Content-Type": "application/json"})
        try:
            with self._open.open(req, timeout=wait + 20.0) as resp:
                raw = resp.read(MAX_ANSWER + 1)
                proof = resp.headers.get(AUTH_HEADER, "")
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise Older("its app is older and cannot do this yet") from None
            why = ""
            with contextlib.suppress(Exception):
                why = str(json.loads(exc.read(4096).decode()).get("why") or "")
            raise FstkError(why or f"it answered {exc.code}") from None
        except OSError as exc:
            raise FstkError(f"no answer: {getattr(exc, 'reason', exc)}") from None
        if len(raw) > MAX_ANSWER or not hmac.compare_digest(proof, sign(self.key, "answer", self.device, nonce, raw)):
            raise FstkError("an answer that is not signed with the shared key")
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            raise FstkError("an answer that is not understood")
        return doc

    # -- answering another app
    def answer(self, head: str, body: bytes, client: str = "") -> tuple[int, bytes, str]:
        """(HTTP code, body, signature) for a request of another app; waits until there is something to say."""
        def no(code: int, why: str) -> tuple[int, bytes, str]:
            return code, json.dumps({"ok": False, "why": why}).encode(), ""

        stamp, nonce, proof = (*head.split("."), "", "", "")[:3]
        if not self.key:
            return no(503, "its app has not read the shared key yet")
        if not proof or not hmac.compare_digest(proof, sign(self.key, "ask", self.device, stamp, nonce, body)):
            return no(403, "not signed with the shared key")
        now = time.time()
        if not stamp.isdigit() or abs(now - int(stamp)) > CLOCK_S:
            return no(403, "the clocks of the two computers differ by hours")
        with self._lock:
            self._nonces = {n: t for n, t in self._nonces.items() if now - t < 2 * CLOCK_S}
            if nonce in self._nonces:
                return no(403, "asked before")
            self._nonces[nonce] = now
        try:
            doc = json.loads(body)
            who, have = str(doc["from"]), {str(k): str(v) for k, v in doc["have"].items()}
            until = time.monotonic() + min(max(float(doc.get("wait") or 0), 0.0), WAIT_S)
        except (ValueError, KeyError, TypeError, AttributeError):
            return no(400, "not understood")
        if not NAME.fullmatch(who) or who == self.device:
            return no(400, "not another computer")
        p = self._peer(who)
        p.heard, p.has = time.monotonic(), have
        hosts = [h for h in [client, *(doc.get("hosts") or [])] if isinstance(h, str) and h]
        if not p.synced and isinstance(doc.get("port"), int) and hosts:      # it runs: ask it now, not in a minute
            p.address = {"hosts": list(dict.fromkeys(hosts)), "port": doc["port"]}
            self._follow_from_now_on(who)
            p.wake.set()
        out: dict[str, Any] = {"device": self.device, "ready": self.own.complete}
        if self.own.complete:
            out |= self._wait_for_news(have, until)
        if self.stopping.is_set():
            out["closing"] = True
        raw = json.dumps(out).encode()
        return 200, raw, sign(self.key, "answer", who, nonce, raw)

    def _wait_for_news(self, have: dict[str, str], until: float) -> dict[str, Any]:
        while True:
            with self._news:
                mine = self.own.served()
                changed = sorted((r for r, t in mine.items() if have.get(r) != t), key=_order)
                gone = [r for r in have if r not in mine]
                left = until - time.monotonic()
                if not (changed or gone or left <= 0 or self.stopping.is_set()):
                    self._news.wait(min(left, 5.0))
                    continue
            files, size, more = {}, 0, False
            for rel in changed:
                with contextlib.suppress(OSError):
                    raw = (self.own.dir / rel).read_bytes()
                    if tag(raw) != mine[rel]:
                        # written since the last look. A status could so arrive before the snapshot it names (CI
                        # 2026-12-27): look again first
                        more = True
                        self._look.set()
                        break
                    if files and size + len(raw) > MAX_BATCH:
                        more = True
                        break
                    size += len(raw)
                    files[rel] = base64.b64encode(raw).decode()
            if more and not files and not gone:
                with self._news:
                    self._news.wait(0.1)
                if time.monotonic() < until and not self.stopping.is_set():
                    continue
            return {"files": files, "gone": gone, "more": more}


# ------------------------------------------------------------------------------ one for this process
_ACTIVE: dict[str, Link] = {}


def active(profile) -> Link | None:
    """The link of this process for this profile, if its app runs one."""
    return _ACTIVE.get(str(profile.path))


def begin(profile, ident, *, on_change=None) -> Link | None:
    """Make this process the one that keeps this computer's folder. None: another app here does."""
    link = Link(profile, ident, on_change=on_change)
    if not link.claim():
        return None
    _ACTIVE[str(profile.path)] = link
    return link


def end(profile, *, wait_s: float = 5.0) -> None:
    link = _ACTIVE.get(str(profile.path))
    if link is None:
        return
    link.stop(wait_s=wait_s)
    _ACTIVE.pop(str(profile.path), None)


def give_back(profile, device: str, series: str, code: str) -> None:
    """A program without a link (a command, an app with the setting off) works on the episode's own folder in the shared
    folder. What an app left here for it goes there first, and an app reads it from there again."""
    base = Path(profile.data_root) / FOLDER
    mark = base / device / "episodes" / series / code / LOCAL_MARK
    if not mark.is_file():
        return
    own = OwnFolder(base, device, Path(profile.shared_root) / "devices" / device)
    own.look()
    own.publish(only=f"episodes/{series}/{code}")
    mark.unlink(missing_ok=True)

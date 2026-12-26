"""Shared multi-machine workspace: publication, presence, handoff and adoption (ADR 0002).

Layout under ``profile.shared_root``::

    devices/<DEVICE>-<ID>/device.json, heartbeat.json
    devices/<DEVICE>-<ID>/episodes/<SERIES>/<CODE>/status.json
    devices/<DEVICE>-<ID>/episodes/<SERIES>/<CODE>/snapshots/<snapshot-id>/
        files.json                  sha256 + size of every file below (the snapshot id is its hash)
        manifest/manifest.json, manifest/journal.jsonl
        approvals/*.json, reports/**, references/**

A device writes only inside its own ``devices/<DEVICE>-<ID>`` folder; everything of a peer is
read-only here. Snapshots are content-addressed, written to a temporary name and renamed into
place, and never changed afterwards. The manifest, journal and approvals travel with portable
paths (``portable.py``); reports and references travel byte for byte, so approvals bound to them
stay verifiable on the receiving device (the shared root is private to the owner's machines).
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import secrets
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fstk import __version__
from fstk.build import RUNNING
from fstk.core.errors import FstkError, ManifestError
from fstk.core.fsio import MissingFileError, atomic_write_bytes, atomic_write_json, canonical_json, read_json
from fstk.core.hashing import SCOPE_HEAD_TAIL, Fingerprint, sha256_bytes
from fstk.core.identity import EpisodeId
from fstk.core.timeutil import utc_now_iso, utc_stamp
from fstk.manifest.model import Manifest
from fstk.manifest.store import MANIFEST_NAME, ManifestStore
from fstk.workflow.stepstate import job_alive, seen_steps

from . import portable
from .device import DeviceIdentity, claim_folder, load_or_create

#: shared folders whose machine list failed and has not listed since (the warning is said once)
_UNLISTED: set[str] = set()
STATUS_SCHEMA = "fstk-shared-episode-status-v1"
SNAPSHOT_SCHEMA = "fstk-shared-snapshot-v1"
HANDOFF_MARKER = "handoff.json"
ADOPTED_MARKER = "adopted.json"
CANCEL_FILE = "handoff-cancel.json"         # sender's shared folder: this hand-off is wanted back
DOWNLOAD_CHOICES = ("downloads_base", "downloads_override")   # per-episode capture-folder choices of one machine
TRAVELLING_DIRS = ("approvals", "reports", "references")
MAX_TRAVEL_FILE = 32 * 1024 * 1024        # reports/references larger than this stay local
#: "removed": the episode was removed from this machine (or only its entry, its project kept) and nothing works on
#: it here; peers no longer see it as active (Mac 2026-12-02 saw a Flex episode removed a day earlier as active)
STATES = ("active", "handed-off", "released", "removed")


class SharedError(FstkError):
    pass


def frozen_marker(profile, episode: EpisodeId) -> Path:
    return profile.episode_state_dir(episode) / HANDOFF_MARKER


def frozen_reason(profile, episode: EpisodeId) -> str | None:
    """Why this device must not run the episode (it was handed off), or None."""
    marker = frozen_marker(profile, episode)
    if not marker.is_file():
        return None
    doc = read_json(marker)
    return (f"{episode} was handed off to {doc.get('to')} at {doc.get('utc')} (snapshot {doc.get('snapshot')}); "
            "this device no longer runs it. Episode › Other computers › Cancel the hand-off… takes it back "
            "(`fstk share reclaim` when the other device has not adopted it).")


@dataclass
class Presence:
    device: str
    state: str
    updated_utc: str
    title: str
    snapshot: str | None
    detail: dict[str, Any]
    mine: bool

    def describe(self) -> str:
        bits = [f"{self.device}: {self.state}"]
        if self.detail.get("handoff"):
            bits.append(f"→ {self.detail['handoff'].get('to')}")
        if self.detail.get("adopted_from"):
            bits.append(f"(adopted from {self.detail['adopted_from'].get('device')})")
        if self.detail.get("awaiting_reviews"):
            bits.append(f"awaiting review: {', '.join(self.detail['awaiting_reviews'])}")
        bits.append(f"updated {self.updated_utc}")
        return " ".join(bits)


#: when this process last checked the shared folder and this machine's own folder in it (monotonic seconds)
_CHECKED: dict[tuple, float] = {}
CHECK_AGAIN_S = 300.0


class SharedTree:
    """This device's view of the shared root."""

    def __init__(self, profile):
        if not profile.shared_root:
            raise SharedError("this machine profile has no shared_root; the shared workspace is off")
        from . import link

        self.profile = profile
        self.root = Path(profile.shared_root)
        self.link = link.active(profile)
        if self.link is not None:                     # this computer's folder is kept here (ADR 0045): nothing to ask
            self.devices, self.ident = self.root / "devices", self.link.ident
            self.folder = self.link.own.dir
            self.pmap = portable.PathMap.for_profile(profile)
            return
        if not self.root.is_dir():
            raise SharedError(f"shared_root {self.root} is not reachable (offline share?); local work is unaffected")
        self.devices = self.root / "devices"
        self.ident: DeviceIdentity = load_or_create(profile)
        # the folder itself is checked, and the heartbeat written, now and then only: this object is made for every
        # question to the shared folder, some ten a minute, and on a busy share each of these steps takes half a second
        key, now = (str(self.root), str(profile.path), self.ident.name), time.monotonic()
        if now - _CHECKED.get(key, -1e9) < CHECK_AGAIN_S:
            self.folder = self.devices / self.ident.name
        else:
            if any((self.root / name).exists() for name in ("WORKFLOW_VERSION", "ldcommon.py", "scripts")):
                raise SharedError(f"{self.root} looks like a v38 release tree; give fstk its own shared folder "
                                  "(e.g. W:\\fstk-shared) so v38's devices/ folders are never touched")
            self.folder = claim_folder(self.devices, self.ident, os_name=profile.os)
            _CHECKED[key] = now
        self.pmap = portable.PathMap.for_profile(profile)

    offline = False
    link = None

    @classmethod
    def unreachable(cls, profile) -> SharedTree:
        """This machine's tree while the shared folder cannot be reached (Mac 2026-12-12: it loses the SMB share
        now and then): paths are worked out, nothing is read or written there. Only what talks to the other app
        directly uses it (the "received" note); everything else keeps waiting for the share."""
        tree = cls.__new__(cls)
        tree.profile = profile
        tree.root = Path(profile.shared_root)
        tree.devices = tree.root / "devices"
        tree.ident = load_or_create(profile)
        tree.folder = None
        tree.pmap = portable.PathMap.for_profile(profile)
        tree.offline = True
        return tree

    @property
    def device(self) -> str:
        return self.ident.name

    # ------------------------------------------------------------------ paths
    def folder_of(self, device: str) -> Path:
        """A machine's folder: in the shared folder, or its copy here while the two apps talk directly (ADR 0045)."""
        if self.link is not None:
            here = self.link.own.dir if device == self.device else self.link.folder_of(device)
            if here is not None:
                return here
        return self.devices / device

    def episode_dir(self, device: str, episode: EpisodeId) -> Path:
        if device == self.device and not self.offline:
            if self.link is not None:
                return self.link.own.ensure(episode.series, episode.code)
            from . import link

            link.give_back(self.profile, device, episode.series, episode.code)
        return self.folder_of(device) / "episodes" / episode.series / episode.code

    def snapshot_dir(self, device: str, episode: EpisodeId, snapshot: str) -> Path:
        """Where a published snapshot lies. An app gives directly only those of standing hand-offs."""
        here = self.episode_dir(device, episode) / "snapshots" / snapshot
        if (here / "files.json").is_file():
            return here
        return self.devices / device / "episodes" / episode.series / episode.code / "snapshots" / snapshot

    def _own(self, episode: EpisodeId) -> Path:
        return self.episode_dir(self.device, episode)

    def tell(self) -> None:
        """Own files were written: the other apps are told now, the shared folder follows."""
        if self.link is not None:
            self.link.changed()

    def peers(self) -> list[str]:
        """The other machines in the shared folder. A folder on a network share can fail to list for a moment
        (the Mac, 2026-12-07: ``OSError: [Errno 22] Invalid argument`` listing ``FSTK Shared/devices`` on SMB while
        the app updated, and opening the episode list crashed the window): then none are listed this time."""
        log = logging.getLogger("fstk.shared")
        if self.link is not None and (listed := self.link.peers()) is not None:
            return listed
        try:
            if not self.devices.is_dir():
                return []
            found = sorted(p.name for p in self.devices.iterdir()
                           if p.is_dir() and p.name != self.device and (p / "device.json").is_file())
        except OSError as exc:
            # said once until it lists again (the Mac 2026-12-10: 4,250 lines in two hours while the share was gone)
            key = str(self.devices)
            if key not in _UNLISTED:
                _UNLISTED.add(key)
                log.warning("could not list the other machines in %s: %s (said once until it lists again)",
                            self.devices, exc)
            return []
        if str(self.devices) in _UNLISTED:
            _UNLISTED.discard(str(self.devices))
            log.info("the other machines in %s are listed again", self.devices)
        return found

    # ------------------------------------------------------------------ presence
    def presence(self, episode: EpisodeId) -> list[Presence]:
        out = []
        for device in [self.device, *self.peers()]:
            row = self._presence_row(device, self.episode_dir(device, episode) / "status.json")
            if row is not None:
                out.append(row)
        return out

    def _presence_row(self, device: str, path: Path) -> Presence | None:
        try:
            doc = read_json(path)                 # one question to the share, not "is it there" and then the file
        except MissingFileError:
            return None
        except (FstkError, OSError) as exc:
            return Presence(device, "unreadable", "", "", None, {"error": str(exc)}, device == self.device)
        return Presence(device, doc.get("state", "?"), doc.get("updated_utc", ""), doc.get("title", ""),
                        doc.get("snapshot"), doc, device == self.device)

    def all_presence(self, *, own: bool = True, devices: list[str] | None = None) -> dict[str, list[Presence]]:
        """Every episode any device has published: canonical id → presence rows. ``own=False``: only the others'.
        ``devices``: only theirs."""
        found: dict[str, list[Presence]] = {}
        for device in devices if devices is not None else [*([self.device] if own else []), *self.peers()]:            # listed once, not once more for every episode
            base = self.folder_of(device) / "episodes"
            try:
                if device == self.device and self.link is not None:
                    statuses = [base / s / c / "status.json" for s, c in self.link.own.names()]
                else:
                    statuses = list(base.glob("*/*/status.json")) if base.is_dir() else []
            except OSError as exc:                  # a network share that cannot be listed this moment (see peers)
                logging.getLogger("fstk.shared").warning("could not list %s: %s", base, exc)
                continue
            for status in statuses:
                try:
                    ep = EpisodeId.parse(f"{status.parent.parent.name}:{status.parent.name}")
                except FstkError:
                    continue
                if device == self.device:
                    status = self._own(ep) / "status.json"
                rows = found.setdefault(ep.canonical, [])
                if (row := self._presence_row(device, status)) is not None:
                    rows.append(row)
        return found

    # ------------------------------------------------------------------ incoming hand-offs (owner 2026-12-01)
    def rung_for(self, peers: list[str]) -> list[dict]:
        """``incoming_handoffs`` of just the episodes these machines rang about. Reading every episode of every machine
        took minutes on a busy share while the hand-off lay there (Legion 2026-12-26)."""
        found: dict[str, list[Presence]] = {}
        for peer in peers:
            with contextlib.suppress(OSError, ValueError, FstkError):
                todo = [str(read_json(self._doorbell(peer, self.device)).get("episode") or "")]
                for name in todo:
                    if not name:
                        continue
                    ep = EpisodeId.parse(name)
                    row = self._presence_row(peer, self.episode_dir(peer, ep) / "status.json")
                    if row is None:
                        continue
                    found.setdefault(ep.canonical, []).append(row)
                    parts = ((row.detail.get("handoff") or {}).get("together") or {}).get("parts") or []
                    todo += [p for p in map(str, parts) if p not in todo]        # both parts of a story come together
        return self.incoming_handoffs(found)

    def incoming_handoffs(self, among: dict[str, list[Presence]] | None = None) -> list[dict]:
        """Hand-offs other machines addressed to this one that it has not taken over or declined. Each:
        ``episode``, ``from``, ``handoff`` (the record: utc, note, snapshot, media, transfer/direct), ``title``,
        ``blocked`` (why it cannot be taken over here as things stand, else ""). ``among``: rows read already."""
        out = []
        for canonical, rows in (self.all_presence(own=False) if among is None else among).items():
            ep = EpisodeId.parse(canonical)
            for p in rows:
                h = p.detail.get("handoff") or {}
                if p.mine or p.state != "handed-off" or h.get("to") != self.device:
                    continue
                if self.declined(ep, p.device, h) or self.cancel_of(p.device, ep).get("handoff_utc") == h.get("utc"):
                    continue
                state = self.profile.episode_state_dir(ep)
                blocked = ""
                if (state / "manifest").is_dir() or ManifestStore(state / "manifest").exists():
                    adopted = state / ADOPTED_MARKER
                    with contextlib.suppress(OSError, ValueError, FstkError):
                        frm = read_json(adopted).get("from") or {} if adopted.is_file() else {}
                        if frm.get("device") == p.device and frm.get("snapshot") == h.get("snapshot"):
                            continue                         # already taken over
                    blocked = (f"this machine already has a project for {canonical}; remove it first (Episode › "
                               "Remove episode…, just the entry and project) to take this one over")
                out.append({"episode": canonical, "from": p.device, "handoff": h, "title": p.title,
                            "blocked": blocked})
        return out

    # ------------------------------------------------------------------ doorbell (owner 2026-12-09)
    # A hand-off used to reach its target only at the target's next 60 s status beat (0-60 s, often 20 s or more).
    # The sender now also rings: it rewrites a tiny ``doorbell-<target>.json`` in its OWN folder (machines write only
    # their own folders), and every app looks at the doorbells addressed to it every couple of seconds - one small
    # stat per other machine - and reads the shared folder at once when one changes.
    def _doorbell(self, sender: str, target: str) -> Path:
        return self.folder_of(sender) / f"doorbell-{target}.json"

    def ring(self, target: str, *, why: str, episode: EpisodeId | None = None) -> None:
        """Tell ``target`` to look at the shared folder now. Best effort: the 60 s beat still finds everything."""
        if not target or target == self.device:
            return
        with contextlib.suppress(OSError, ValueError):
            atomic_write_json(self._doorbell(self.device, target), {
                "schema": "fstk-doorbell-v1", "from": self.device, "to": target, "why": why,
                "episode": episode.canonical if episode else None, "utc": utc_now_iso()})
        self.tell()

    def doorbells(self) -> dict[str, int]:
        """{other machine: when it last rang this one (ns), 0 if never}. Cheap: one stat per machine. One whose app tells
        this one directly need not ring."""
        out: dict[str, int] = {}
        for peer in self.peers():
            if self.link is not None and self.link.live(peer):
                continue
            try:
                out[peer] = self._doorbell(peer, self.device).stat().st_mtime_ns
            except OSError:
                out[peer] = 0
        return out

    def _declined_path(self, episode: EpisodeId) -> Path:
        return self._own(episode) / "handoff-declined.json"

    def own_episode_dir(self, episode: EpisodeId) -> Path:
        """This machine's shared folder of the episode: the only one it writes in."""
        return self._own(episode)

    def write_cancel(self, episode: EpisodeId, record: dict, *, actor: str) -> None:
        """This hand-off is wanted back (``workspace.handoff_cancel``). It is also left when nobody had taken it over: a
        computer that took it over at that very moment finds it, and gives the episode back."""
        self._own(episode).mkdir(parents=True, exist_ok=True)
        atomic_write_json(self._own(episode) / CANCEL_FILE, {
            "schema": "fstk-handoff-cancel-v1", "episode": episode.canonical, "to": record.get("to"),
            "handoff_utc": record.get("utc"), "snapshot": record.get("snapshot"), "by": actor, "utc": utc_now_iso(),
            "parts": (record.get("together") or {}).get("parts") or [episode.canonical]})

    def cancel_of(self, device: str, episode: EpisodeId) -> dict:
        """That machine's request to have its hand-off of the episode back ({} = none)."""
        with contextlib.suppress(OSError, ValueError, FstkError):
            path = self.episode_dir(device, episode) / CANCEL_FILE
            return dict(read_json(path)) if path.is_file() else {}
        return {}

    def drop_cancel(self, episode: EpisodeId) -> None:
        with contextlib.suppress(OSError):
            (self._own(episode) / CANCEL_FILE).unlink(missing_ok=True)
            self.tell()

    def decline(self, episode: EpisodeId, *, source: str, handoff: dict, actor: str, why: str = "",
                gave_back: bool = False) -> None:
        """Say no to a hand-off addressed to this machine; written in this machine's own folder, where the sender
        sees it (``declined_handoffs``). ``gave_back``: it had been taken over and is given back; the files are gone here."""
        self._own(episode).mkdir(parents=True, exist_ok=True)
        atomic_write_json(self._declined_path(episode), {
            "schema": "fstk-handoff-declined-v1", "episode": episode.canonical, "from": source,
            "handoff_utc": handoff.get("utc"), "snapshot": handoff.get("snapshot"), "by": actor, "why": why,
            "gave_back": gave_back, "utc": utc_now_iso()})
        self.ring(source, why="handoff-declined", episode=episode)

    def declined(self, episode: EpisodeId, source: str, handoff: dict, *, by: str | None = None) -> dict | None:
        """The decline of this very hand-off by ``by`` (default: this machine), if any."""
        path = (self.episode_dir(by, episode) if by else self._own(episode)) / "handoff-declined.json"
        with contextlib.suppress(OSError, ValueError, FstkError):
            doc = read_json(path) if path.is_file() else None
            if doc and doc.get("from") == source and doc.get("handoff_utc") == handoff.get("utc"):
                return doc
        return None

    def declined_handoffs(self) -> list[dict]:
        """This machine's standing hand-offs that their target declined: ``episode``, ``to``, ``by``, ``why``."""
        out = []
        for marker in sorted((self.profile.data_root / "episodes").glob(f"*/*/{HANDOFF_MARKER}")):
            with contextlib.suppress(OSError, ValueError, FstkError):
                ep = EpisodeId.parse(f"{marker.parent.parent.name}:{marker.parent.name}")
                doc = read_json(marker)
                if frozen_marker(self.profile, ep) != marker or not doc.get("to"):
                    continue
                d = self.declined(ep, self.device, doc, by=str(doc["to"]))
                if d and not doc.get("cancel"):            # asked for: ``handoff_cancel.pending`` has the answer
                    out.append({"episode": ep.canonical, "to": doc["to"], "by": d.get("by"), "why": d.get("why", ""),
                                "gave_back": bool(d.get("gave_back")), "utc": d.get("utc")})
        return out

    # ------------------------------------------------------------------ a finished hand-off (owner 2026-12-01)
    def _received_path(self, episode: EpisodeId, device: str | None = None) -> Path:
        return (self.episode_dir(device, episode) if device else self._own(episode)) / RECEIVED_FILE

    def _volume_path(self, path: str) -> str | None:
        """``path`` as a shared-volume token path ({volume:…}/…), or None when it is on this machine only."""
        vols = {k: v for k, v in self.pmap.table.items() if k.startswith("volume:")}
        return portable.PathMap(self.pmap.windows, vols).encode_path(path) if vols and path else None

    def confirm_received(self, episode: EpisodeId, *, step: str, actor: str) -> tuple[dict | None, str]:
        """Receiver, once every file the sender had of a taken-over episode is here and checked: tell the sender the
        hand-off is complete, so it frees its copy (``completed_handoffs``). ``step`` says what happened here (the
        media were brought over, or a step passed). Owner 2026-12-12: no longer waits for a step of the work to pass
        here (S03E09 waited 9 hours in the Mac's queue while the Legion kept 410 GB). Returns (the receipt when
        sent now, why not when it could not be; else "").

        The note goes **straight to the sending app** over the network, with the hand-off's token (Mac 2026-12-12:
        it loses the shared folder now and then, and the Legion kept 410 GB it no longer needed all night). The
        shared folder is the fallback. Where the sender's status cannot be read there, the hand-off details kept
        when the media were brought (``direct-peer.json``) stand in for it."""
        from .direct import PEER_FILE, DirectError, Remote

        state = self.profile.episode_state_dir(episode)
        adopted_path = state / ADOPTED_MARKER
        if not adopted_path.is_file():
            return None, ""
        adopted = read_json(adopted_path)
        frm = adopted.get("from") or {}
        source = frm.get("device")
        log = logging.getLogger("fstk.shared")
        if not source or frm.get("fork"):
            log.info("hand-off %s: no sender to tell (%s)", episode.canonical,
                     "a parallel copy, not a hand-off" if frm.get("fork") else "no sender recorded")
            return None, ""
        sent_path = state / SENT_FILE
        with contextlib.suppress(OSError, ValueError, FstkError):
            if sent_path.is_file() and read_json(sent_path).get("snapshot") == frm.get("snapshot"):
                log.info("hand-off %s: %s was already told it is complete", episode.canonical, source)
                return None, ""                          # already told
        peer: dict = {}
        with contextlib.suppress(OSError, ValueError, FstkError):
            if (state / PEER_FILE).is_file():
                peer = read_json(state / PEER_FILE)
        status_path = self.episode_dir(str(source), episode) / "status.json"
        h: dict | None = None
        status = None
        if not self.offline:
            with contextlib.suppress(OSError, ValueError, FstkError):
                status = read_json(status_path) if status_path.is_file() else None
        if status is not None:
            h = status.get("handoff") or {}
            if status.get("state") != "handed-off" or h.get("to") != self.device \
                    or h.get("snapshot") != frm.get("snapshot"):
                # Mac 2026-12-12: silent here, it looked like a failure (the Legion had removed it by hand)
                log.info("hand-off %s: not telling %s it is complete: that hand-off no longer stands there "
                         "(its state is %r, to %s, snapshot %s; taken over here from snapshot %s)", episode.canonical,
                         source, status.get("state"), h.get("to"), h.get("snapshot"), frm.get("snapshot"))
                return None, ""                          # that hand-off no longer stands there
        elif peer.get("snapshot") == frm.get("snapshot") and peer.get("token"):
            h = {"utc": peer.get("handoff_utc"), "snapshot": peer.get("snapshot"), "direct": {"token": peer["token"]},
                 "keeps_shared": peer.get("keeps_shared")}
        else:
            return None, (f"{source}'s status cannot be read in the shared folder, and how to reach it directly "
                          "is not known here yet")
        latest = state / "media.json"
        rows = (read_json(latest).get("media") if latest.is_file() else None) or adopted.get("media") or []
        unchecked = [r for r in rows if r.get("sender_had_it") and r.get("needed") is not False
                     and r.get("status") not in ("present", NOT_NEEDED)]   # what the work left needs, checked
        if unchecked:
            return None, ("not every file the sender had is here and checked ("
                          + "; ".join(f"{r['artifact']}: {r.get('status')}" for r in unchecked[:4]) + ")")
        from .media_transfer import is_own

        theirs = [r for r in rows if r.get("sender_had_it") and r.get("needed") is not False and not is_own(r)]
        if theirs and not h.get("keeps_shared"):
            # found here, not copied: maybe the sender's own files on a drive both reach. An app before CP313 deletes
            # its files on this note without looking at that (S02E08, 2026-12-25)
            return None, (f"{source} runs an older version of the app, which would delete {len(theirs)} file(s) that were "
                          "found here and not copied; they may be its own")
        media = []
        for r in rows:
            if r.get("status") != "present":
                continue
            row = {"artifact": r["artifact"], "bytes": r.get("bytes"), "sha256": r.get("sha256"), "how": r.get("how", ""),
                   "own": is_own(r)}
            shared = self._volume_path(str(r.get("local_path") or ""))
            if shared:
                row["shared_path"] = shared              # the sender must not delete what this machine reads there
            media.append(row)
        doc = {"schema": "fstk-handoff-received-v1", "episode": episode.canonical, "from": source,
               "handoff_utc": h.get("utc"), "snapshot": h.get("snapshot"), "device": self.device,
               "machine": self.profile.machine, "running": step, "media": media, "by": actor, "utc": utc_now_iso()}
        via, why = [], []
        token = str((h.get("direct") or {}).get("token") or peer.get("token") or "")
        if token:
            remote = Remote(self.folder_of(str(source)), device=str(source), episode=episode, token=token)
            try:
                remote.send_receipt(doc, known=peer.get("address"))
                via.append("direct")
            except DirectError as exc:
                why.append(f"directly: {exc}")
        if self.offline:
            why.append("shared folder: not reachable now")
        else:
            try:
                self._own(episode).mkdir(parents=True, exist_ok=True)
                atomic_write_json(self._received_path(episode), doc)
                via.append("shared folder")
                with contextlib.suppress(OSError, FstkError):
                    self.ring(str(source), why="handoff-complete", episode=episode)
            except (OSError, FstkError) as exc:
                why.append(f"shared folder: {exc}")
        if not via:
            return None, f"could not tell {source}: " + "; ".join(why)
        atomic_write_json(sent_path, {"schema": "fstk-handoff-receipt-sent-v1", "snapshot": frm.get("snapshot"),
                                      "to": source, "via": via, "utc": utc_now_iso()})
        return {**doc, "via": via}, ""

    def remember_peer(self, episode: EpisodeId, source: str, handoff: dict, remote=None) -> None:
        """Receiver: keep how to reach the sender of this hand-off without the shared folder (its token, which
        hand-off, and the address that answered), for the "received" note (2026-12-12)."""
        from .direct import PEER_FILE

        token = str((handoff.get("direct") or {}).get("token") or "")
        if not source or not token:
            return
        state = self.profile.episode_state_dir(episode)
        old: dict = {}
        with contextlib.suppress(OSError, ValueError, FstkError):
            if (state / PEER_FILE).is_file():
                old = read_json(state / PEER_FILE)
        address = (getattr(remote, "reached", None) or (remote.address() if remote is not None else None)
                   or old.get("address"))
        if address:
            address = {"hosts": list(address.get("hosts") or []), "port": int(address.get("port") or 0)}
        doc = {"schema": "fstk-direct-peer-v1", "device": source, "token": token, "handoff_utc": handoff.get("utc"),
               "snapshot": handoff.get("snapshot"), "address": address, "utc": utc_now_iso(),
               "keeps_shared": bool(handoff.get("keeps_shared"))}
        if {k: v for k, v in doc.items() if k != "utc"} != {k: v for k, v in old.items() if k != "utc"}:
            state.mkdir(parents=True, exist_ok=True)
            atomic_write_json(state / PEER_FILE, doc)

    def accept_receipt(self, episode: EpisodeId, token: str, doc: dict) -> tuple[int, str]:
        """Sender's media server: the receiver's "here, checked and running" note, sent straight here. Kept beside
        the hand-off record when it is for this very hand-off, with its token; ``completed_handoffs`` then sees it."""
        import hmac

        record = self.handoff_record(episode)
        if not record:
            return 404, "no standing hand-off of this episode here"
        want = str((record.get("direct") or {}).get("token") or "")
        if not want or not token or not hmac.compare_digest(str(token), want):
            return 403, "wrong token"
        if (doc.get("from") != self.device or doc.get("device") != record.get("to")
                or doc.get("handoff_utc") != record.get("utc") or doc.get("snapshot") != record.get("snapshot")
                or doc.get("episode") != episode.canonical):
            return 409, "the note is not for this hand-off"
        path = self.profile.episode_state_dir(episode) / RECEIVED_FILE
        atomic_write_json(path, {**doc, "came": "direct", "received_utc": utc_now_iso()})
        logging.getLogger("fstk.shared").info("hand-off %s: %s says it has everything, checked, and works on it "
                                              "(sent directly)", episode.canonical, doc.get("device"))
        return 200, ""

    def received(self, episode: EpisodeId, handoff: dict) -> dict | None:
        """The target's receipt for this very hand-off of this machine: sent straight here (kept beside the hand-off
        record), or written in the shared folder."""
        to = str(handoff.get("to") or "")
        if not to:
            return None
        for path in (self.profile.episode_state_dir(episode) / RECEIVED_FILE,
                     self._received_path(episode, to)):
            with contextlib.suppress(OSError, ValueError, FstkError):
                doc = read_json(path) if path.is_file() else None
                if doc and doc.get("from") == self.device and doc.get("device") == to \
                        and doc.get("handoff_utc") == handoff.get("utc") and doc.get("snapshot") == handoff.get("snapshot"):
                    return doc
        return None

    def completed_handoffs(self) -> list[dict]:
        """This machine's standing hand-offs that the target confirmed: ``episode``, ``to``, ``receipt``."""
        out = []
        for marker in sorted((self.profile.data_root / "episodes").glob(f"*/*/{HANDOFF_MARKER}")):
            with contextlib.suppress(OSError, ValueError, FstkError):
                ep = EpisodeId.parse(f"{marker.parent.parent.name}:{marker.parent.name}")
                doc = read_json(marker)
                if frozen_marker(self.profile, ep) != marker or doc.get("cancel"):
                    continue                             # wanted back: nothing is removed here before that is settled
                receipt = self.received(ep, doc)
                if receipt and all(self.received(other, rec) for other, rec in self._sent_with(ep, doc)):
                    out.append({"episode": ep.canonical, "to": doc["to"], "receipt": receipt})
        return out

    def handed_with(self, episode: EpisodeId) -> list[EpisodeId]:
        """The episode and the parts of its story handed off together with it from here, in order."""
        record = self.handoff_record(episode)
        others = [ep for ep, _rec in self._sent_with(episode, record)] if record else []
        return sorted([episode, *others], key=lambda ep: ep.canonical)

    def _sent_with(self, episode: EpisodeId, handoff: dict) -> list[tuple[EpisodeId, dict]]:
        """The other parts of a two-part story handed off together with this one, while those hand-offs stand here."""
        together = handoff.get("together") or {}
        out = []
        for part in together.get("parts") or []:
            other = EpisodeId.parse(str(part))
            rec = self.handoff_record(other) if other != episode else None
            if rec and (rec.get("together") or {}).get("id") == together.get("id"):
                out.append((other, rec))
        return out

    def mark_released(self, episode: EpisodeId, receipt: dict) -> None:
        """After the sender removed its copy: its shared status says the episode lives on the receiver now (never
        offered again as a hand-off)."""
        own = self._own(episode) / "status.json"
        previous = {}
        with contextlib.suppress(OSError, ValueError, FstkError):
            previous = read_json(own) if own.is_file() else {}
        own.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_json(own, {**previous, "schema": previous.get("schema") or STATUS_SCHEMA, "device": self.device,
                                "machine": self.profile.machine, "episode": episode.canonical, "state": "released",
                                "updated_utc": utc_now_iso(), "released_to": receipt.get("device"),
                                "released_utc": utc_now_iso()})
        self.tell()

    def mark_removed(self, episode: EpisodeId, *, gave_back: bool = False) -> bool:
        """The episode was removed here, not handed off: its shared status says so, and it is no longer active here.
        Nothing to do when it was never shared or is already released or removed. True if the status changed.
        ``gave_back``: given back to the computer it came from, so it was not taken over any more either."""
        own = self._own(episode) / "status.json"
        try:
            previous = read_json(own) if own.is_file() else {}
        except FstkError:
            previous = {}
        if not previous or previous.get("state") in ("released", "removed"):
            return False
        atomic_write_json(own, {**previous, "state": "removed", "updated_utc": utc_now_iso(),
                                "removed_utc": utc_now_iso(), "handoff": None,
                                "adopted_from": None if gave_back else previous.get("adopted_from")})
        self.tell()
        return True

    def tidy_removed(self) -> list[str]:
        """This device's shared statuses still "active" for episodes removed here (their project gone, or only their
        entry hidden) by an older app that did not say so: marked removed now. Returns the episodes changed."""
        from .episodes import is_hidden

        base = self.folder_of(self.device) / "episodes"
        names = (self.link.own.names() if self.link is not None else
                 [(p.parent.parent.name, p.parent.name) for p in sorted(base.glob("*/*/status.json"))] if base.is_dir() else [])
        changed = []
        for series, code in names:
            with contextlib.suppress(OSError, ValueError, FstkError):
                ep = EpisodeId.parse(f"{series}:{code}")
                if read_json(self._own(ep) / "status.json").get("state") != "active":
                    continue
                gone = not (self.profile.episode_state_dir(ep) / "manifest").is_dir()
                if (gone or is_hidden(self.profile, ep)) and self.mark_removed(ep):
                    changed.append(ep.canonical)
        return changed

    def active_elsewhere(self, episode: EpisodeId) -> list[Presence]:
        return [p for p in self.presence(episode) if not p.mine and p.state == "active"]

    def check_new_episode(self, episode: EpisodeId, *, allow_parallel: bool = False) -> None:
        """Refuse to start an episode a peer is actively working on (unless the operator says so)."""
        busy = self.active_elsewhere(episode)
        if busy and not allow_parallel:
            raise SharedError(f"{episode} is active on {', '.join(p.device for p in busy)}; adopt it after a "
                              "handoff, fork it, or start a separate parallel workspace deliberately")

    # ------------------------------------------------------------------ snapshot
    def _local_state(self, episode: EpisodeId) -> Path:
        state = self.profile.episode_state_dir(episode)
        if not (state / "manifest" / MANIFEST_NAME).is_file():
            raise SharedError(f"{episode} has no local workspace on this device")
        return state

    def _snapshot_files(self, state: Path) -> dict[str, bytes]:
        """Relative path → portable bytes of everything that travels."""
        files: dict[str, bytes] = {}
        store = ManifestStore(state / "manifest")
        files["manifest/manifest.json"] = canonical_json(portable.encode(read_json(store.path), self.pmap))
        if store.journal_path.is_file():
            lines = [json.dumps(portable.encode(row, self.pmap), sort_keys=True, ensure_ascii=False)
                     for row in store.journal()]
            files["manifest/journal.jsonl"] = ("\n".join(lines) + "\n").encode("utf-8")
        for name in TRAVELLING_DIRS:
            base = state / name
            if not base.is_dir():
                continue
            for path in sorted(p for p in base.rglob("*") if p.is_file() and not p.name.startswith(".")):
                if path.stat().st_size > MAX_TRAVEL_FILE:
                    continue
                rel = f"{name}/{path.relative_to(base).as_posix()}"
                raw = path.read_bytes()
                if name == "approvals" and path.suffix == ".json":
                    # approvals are re-pointed at the receiving device's copies of their evidence
                    with contextlib.suppress(UnicodeDecodeError, ValueError):
                        raw = canonical_json(portable.encode(json.loads(raw.decode("utf-8")), self.pmap))
                # reports/references travel byte for byte: approvals bound to them stay verifiable
                files[rel] = raw
        return files

    def _write_snapshot(self, episode: EpisodeId, files: dict[str, bytes]) -> str:
        index = {rel: {"sha256": sha256_bytes(b), "bytes": len(b)} for rel, b in sorted(files.items())}
        index_doc = {"schema": SNAPSHOT_SCHEMA, "episode": episode.canonical, "files": index}
        snap_id = sha256_bytes(canonical_json(index_doc))[:16]
        snaps = self._own(episode) / "snapshots"
        final = snaps / snap_id
        if final.is_dir() and (final / "files.json").is_file():
            return snap_id                                     # identical content already published
        temp = snaps / f".tmp-{snap_id}-{secrets.token_hex(4)}"
        for rel, payload in files.items():
            atomic_write_bytes(temp / rel, payload)
        atomic_write_json(temp / "files.json", index_doc)
        try:
            os.replace(temp, final)
        except OSError:
            if not (final / "files.json").is_file():
                raise
            shutil.rmtree(temp, ignore_errors=True)           # a concurrent publish of the same content won
        return snap_id

    def _jobs_summary(self, state: Path) -> tuple[list[dict], list[str]]:
        jobs, awaiting = [], []
        plans = state / "plans"
        if plans.is_dir():
            for st in sorted(plans.glob("*/state.json")):
                try:
                    doc = read_json(st)
                except FstkError:
                    continue
                steps = seen_steps(doc, live=job_alive(st.parent))
                jobs.append({"job": st.parent.name, "steps": steps})
                awaiting += [f"{st.parent.name}/{sid}" for sid, s in steps.items() if s == "awaiting-review"]
        return jobs, awaiting

    def publish(self, episode: EpisodeId, *, state: str | None = None, extra: dict | None = None) -> dict:
        """Publish this device's snapshot + status for one episode. Returns the status document."""
        local = self._local_state(episode)
        snap_id = self._write_snapshot(episode, self._snapshot_files(local))
        store = ManifestStore(local / "manifest")
        snapshot = store.read()
        own_status = self._own(episode) / "status.json"
        previous = read_json(own_status) if own_status.is_file() else {}
        if state is None:
            state = "handed-off" if frozen_marker(self.profile, episode).is_file() else "active"
        if state not in STATES:
            raise SharedError(f"unknown shared state {state!r}")
        jobs, awaiting = self._jobs_summary(local)
        m = snapshot.manifest
        adopted = local / ADOPTED_MARKER
        doc = {"schema": STATUS_SCHEMA, "device": self.device, "machine": self.profile.machine,
               "episode": episode.canonical, "title": m.title, "state": state, "updated_utc": utc_now_iso(),
               "snapshot": snap_id, "manifest_sha256": snapshot.sha256, "journal_entries": len(store.journal()),
               "values_set": len(m.doc["values"]), "artifacts": sorted(m.doc["artifacts"]), "jobs": jobs,
               "awaiting_reviews": awaiting, "fstk_version": __version__,
               "fstk_build": RUNNING.to_dict(),
               "adopted_from": read_json(adopted).get("from") if adopted.is_file() else None,
               "handoff": previous.get("handoff") if state == "handed-off" else None,
               **(extra or {})}
        atomic_write_json(own_status, doc)
        self.tell()
        return doc

    # ------------------------------------------------------------------ handoff
    def media_inventory(self, episode: EpisodeId, *, hashed: bool = True) -> list[dict]:
        """Each manifest artifact and each capture file: logical location, size + head/tail hash if present here,
        and (on a shared volume) the path another machine can reach it by. ``hashed=False``: sizes only."""
        from . import media_transfer as mt
        from .capture_release import captures_needed, master_present

        m = ManifestStore(self._local_state(episode) / "manifest").load()
        rows = []
        for key, spec in sorted(m.doc["artifacts"].items()):
            path, logical = self._artifact_path(episode, spec)
            if key in mt.FULL_CHECK:
                logical["verify"] = mt.VERIFY_FULL
            rows.append(mt.file_row(key, path, self.pmap, **logical) if hashed else mt.size_row(key, path, **logical))
        sources = m.doc.get("sources") or {}
        why = captures_needed(m, master_present=master_present(self.profile, episode, m))
        if why is None:                     # stacked, EFM chosen: the work left does not read the captures
            rows += mt.capture_rows(self.profile, episode, sources, self.pmap, needed=False)
        else:
            rows += mt.capture_rows(self.profile, episode, sources, self.pmap, hashed=hashed)
        return rows

    def _artifact_path(self, episode: EpisodeId, spec: dict) -> tuple[Path, dict]:
        if "path" in spec:
            path = Path(spec["path"])
            return path, {"path": self.pmap.encode_path(str(path)) or str(path)}
        return self.profile.root(spec["root"], episode) / spec["name"], {"root": spec["root"], "name": spec["name"]}

    def local_media_paths(self, episode: EpisodeId) -> dict[str, Path]:
        """artifact key (or capture:<label>:<kind>) → this machine's file, for staging a transfer."""
        from . import media_transfer as mt

        m = ManifestStore(self._local_state(episode) / "manifest").load()
        out = {key: self._artifact_path(episode, spec)[0] for key, spec in m.doc["artifacts"].items()}
        for key, _name, path in mt.capture_files(self.profile, episode, m.doc.get("sources") or {}):
            out[key] = path
        return out

    def stage_media(self, episode: EpisodeId, *, progress=None, cancel=None) -> dict:
        """Sender: copy the handed-off episode's media into the transfer folder named in its hand-off record."""
        from . import media_transfer as mt

        marker = frozen_marker(self.profile, episode)
        if not marker.is_file():
            raise SharedError(f"{episode} is not handed off on this device")
        doc = read_json(marker)
        if not doc.get("transfer"):
            raise SharedError(f"the hand-off of {episode} did not ask to send the media")
        return mt.stage(doc.get("media") or [], self.local_media_paths(episode), self.root / doc["transfer"],
                        progress=progress, cancel=cancel, receiver_volumes=self.volumes_of(str(doc.get("to"))))

    def volumes_of(self, device: str) -> set[str] | None:
        """The shared volumes another machine declares (its ``machine.json``); None when it has not said."""
        from . import machines

        path = self.folder_of(device) / machines.FILE
        try:
            vols = read_json(path).get("volumes")
        except (OSError, FstkError, ValueError):
            return None
        return set(vols) if isinstance(vols, list) else None

    def handoff(self, episode: EpisodeId, *, to: str, actor: str, note: str = "", send_media: bool = False,
                via: str = "share", auto: dict | None = None, together: dict | None = None, check=None) -> dict:
        """``together``: {"id", "parts"} of a two-part story whose parts go as one (ADR 0038). ``send_media`` with ``via``: "share" (copied into the shared folder, ADR 0010) or "direct" (the receiver
        downloads them from this app over the network, ADR 0014; the record carries the random token it needs)."""
        if via not in ("share", "direct"):
            raise SharedError(f"unknown way to send the media: {via!r}")
        if to == self.device:
            raise SharedError("an episode cannot be handed off to the same device")
        if to not in self.peers():
            raise SharedError(f"no device {to!r} in the shared tree (known: {', '.join(self.peers()) or 'none'})")
        marker = frozen_marker(self.profile, episode)
        if marker.is_file():
            raise SharedError(frozen_reason(self.profile, episode))
        self._local_state(episode)
        inventory = self.media_inventory(episode)
        if check is not None:                      # raises when something changed while the files were read
            check()
        status = self.publish(episode, state="active")
        handoff = {"to": to, "by": actor, "utc": utc_now_iso(), "note": note, "snapshot": status["snapshot"],
                   "manifest_sha256": status["manifest_sha256"], "media": inventory,
                   "keeps_shared": True}          # this app deletes only what the receiver made its own copy of
        if send_media and via == "direct":
            handoff["direct"] = {"token": secrets.token_hex(32)}
        elif send_media:
            from . import media_transfer as mt

            handoff["transfer"] = mt.transfer_folder(Path(""), episode, handoff["utc"]).as_posix()
        if auto is not None:                      # made by the app: the receiver answers by itself too (ADR 0036)
            handoff["auto"] = auto
        if together is not None:
            handoff["together"] = together
        atomic_write_json(marker, {"schema": "fstk-handoff-v1", "from": self.device, **handoff}, exclusive=True)
        atomic_write_json(self._own(episode) / "status.json", {**status, "state": "handed-off",
                                                               "updated_utc": utc_now_iso(), "handoff": handoff})
        self.ring(to, why="handoff", episode=episode)
        return handoff

    def adopted_by(self, episode: EpisodeId) -> list[str]:
        """Peers whose workspace for this episode was adopted from this device, by the hand-off that stands. One that
        removed the episode again does not have it (it used to count, and the hand-off could not be taken back)."""
        utc = (self.handoff_record(episode) or {}).get("utc")
        out = []
        for p in self.presence(episode):
            frm = p.detail.get("adopted_from") or {}
            if not p.mine and frm.get("device") == self.device and p.state not in ("removed", "released") \
                    and (utc is None or frm.get("handoff_utc") in (None, utc)):
                out.append(p.device)
        return out

    def reclaim(self, episode: EpisodeId, *, actor: str, force: bool = False) -> list[EpisodeId]:
        """Take back a hand-off nobody has adopted. The parts of a two-part story sent together come back together, or
        not at all. Returns the episodes taken back. ``force``: also one that was adopted, by a computer that does not
        answer; the request it finds later makes it clear its side (``workspace.handoff_cancel``)."""
        marker = frozen_marker(self.profile, episode)
        if not marker.is_file():
            raise SharedError(f"{episode} is not handed off on this device")
        parts = [episode, *(ep for ep, _rec in self._sent_with(episode, read_json(marker)))]
        for ep in parts:
            taken = [] if force else self.adopted_by(ep)
            if taken:
                raise SharedError(f"{ep} was already adopted by {', '.join(taken)}; it continues there "
                                  "(hand it back from that device instead)")
        for ep in parts:
            self._reclaim(ep, actor=actor)
        return sorted(parts, key=lambda ep: ep.canonical)

    def _reclaim(self, episode: EpisodeId, *, actor: str) -> None:
        marker = frozen_marker(self.profile, episode)
        doc = read_json(marker)
        self.write_cancel(episode, doc, actor=actor)
        atomic_write_json(marker.with_name(f"handoff-reclaimed-{utc_stamp()}.json"),
                          {**doc, "reclaimed_by": actor, "reclaimed_utc": utc_now_iso()}, exclusive=True)
        os.replace(marker, marker.with_name(f".handoff-superseded-{utc_stamp()}.json"))
        marker.with_name(RECEIVED_FILE).unlink(missing_ok=True)
        self._drop_transfer(doc)
        self.publish(episode, state="active")

    def _drop_transfer(self, handoff: dict) -> None:
        """A taken-back hand-off's copies in the shared folder go (nobody adopted it, so nobody brings them): a
        retry starts with that room free (Flex 2026-12-01: the send stopped on space, the share kept the part)."""
        rel = str(handoff.get("transfer") or "")
        if not rel:
            return
        folder = (self.root / rel).resolve(strict=False)
        transfers = (self.root / "transfer").resolve(strict=False)
        if transfers not in folder.parents or not folder.is_dir():
            return
        shutil.rmtree(folder, ignore_errors=True)

    def own_device_dir(self) -> Path:
        return self.folder_of(self.device)

    def serve_lookup(self, episode: EpisodeId, key: str, token: str) -> Path | None:
        """The file the sending app may give for (episode, key, token): only a file the standing direct hand-off of
        this machine lists (and the work left needs), and only with that hand-off's token. Else None."""
        import hmac

        doc = self.handoff_record(episode)
        if (doc or {}).get("cancel"):                 # wanted back: nothing more goes there
            return None
        direct = (doc or {}).get("direct") or {}
        if not direct.get("token") or not token or not hmac.compare_digest(str(token), str(direct["token"])):
            return None
        row = next((r for r in doc.get("media") or [] if r.get("artifact") == key), None)
        if row is None or row.get("needed") is False or not row.get("present"):
            return None
        return self.local_media_paths(episode).get(key)

    def standing_direct(self) -> list[EpisodeId]:
        """Episodes this machine handed off to be fetched directly, while the hand-off stands."""
        out = []
        for marker in sorted((self.profile.data_root / "episodes").glob(f"*/*/{HANDOFF_MARKER}")):
            with contextlib.suppress(OSError, ValueError, FstkError):
                if ((read_json(marker).get("direct") or {}).get("token")
                        and frozen_marker(self.profile, EpisodeId.parse(f"{marker.parent.parent.name}:"
                                                                        f"{marker.parent.name}")) == marker):
                    out.append(EpisodeId.parse(f"{marker.parent.parent.name}:{marker.parent.name}"))
        return out

    def handoff_record(self, episode: EpisodeId) -> dict | None:
        """This device's hand-off of the episode, while it stands (None when not handed off from here)."""
        marker = frozen_marker(self.profile, episode)
        return read_json(marker) if marker.is_file() else None

    # ------------------------------------------------------------------ adopt
    def check_adoptable(self, episode: EpisodeId, *, source: str, handoff: dict) -> None:
        """Raise when this hand-off could not be adopted now, without changing anything: both parts of a two-part story
        are looked at before the first is taken over."""
        status = read_json(self.episode_dir(source, episode) / "status.json")
        now = status.get("handoff") or {}
        if status.get("state") != "handed-off" or now.get("to") != self.device or now.get("utc") != handoff.get("utc") \
                or self.cancel_of(source, episode).get("handoff_utc") == now.get("utc"):
            raise SharedError(f"{source} does not hand {episode} off to {self.device} any more")
        self._verified_snapshot(self.snapshot_dir(source, episode, str(now.get("snapshot"))))
        if ManifestStore(self.profile.episode_state_dir(episode) / "manifest").exists():
            raise SharedError(f"{episode} already has a workspace on this device")

    def adopted_together(self, episode: EpisodeId) -> dict:
        """{"id", "parts"} of the two-part story this episode was taken over with, else {}."""
        with contextlib.suppress(OSError, ValueError, FstkError):
            marker = self.profile.episode_state_dir(episode) / ADOPTED_MARKER
            return dict((read_json(marker).get("together") or {}) if marker.is_file() else {})
        return {}

    def adopt(self, episode: EpisodeId, *, source: str, actor: str, fork: bool = False) -> dict:
        """Create this device's workspace from a peer's snapshot. Returns an adoption report."""
        if source == self.device:
            raise SharedError("cannot adopt from this device itself")
        status_path = self.episode_dir(source, episode) / "status.json"
        if not status_path.is_file():
            raise SharedError(f"{source} has not published {episode}")
        status = read_json(status_path)
        handoff = status.get("handoff") or {}
        if not fork and (status.get("state") != "handed-off" or handoff.get("to") != self.device):
            raise SharedError(f"{source} has not handed {episode} off to {self.device} (state "
                              f"{status.get('state')!r}); ask for a handoff, or adopt with fork=True to make "
                              "a deliberate parallel copy")
        if not fork and self.cancel_of(source, episode).get("handoff_utc") == handoff.get("utc"):
            raise SharedError(f"{source} canceled its hand-off of {episode}")
        snap_id = handoff.get("snapshot") if not fork else status.get("snapshot")
        snap = self.snapshot_dir(source, episode, str(snap_id))
        files = self._verified_snapshot(snap)
        state = self.profile.episode_state_dir(episode)
        store = ManifestStore(state / "manifest")
        if store.exists():
            raise SharedError(f"{episode} already has a workspace on this device ({store.path}); it is never "
                              "overwritten by an adoption")
        self.pmap.unmapped.clear()
        doc = portable.decode(json.loads(files["manifest/manifest.json"]), self.pmap)
        dropped = self._drop_foreign_download_choices(doc, files["manifest/manifest.json"])
        try:
            manifest = Manifest(doc)
        except ManifestError as exc:
            raise SharedError(f"snapshot manifest is not valid here: {exc}") from None
        if manifest.episode != episode:
            raise SharedError(f"snapshot is for {manifest.episode}, not {episode}")
        source_sha = status.get("manifest_sha256") if fork else handoff.get("manifest_sha256")
        reason = (f"{'forked' if fork else 'adopted'} from {source} snapshot {snap_id} "
                  f"(source manifest sha256 {source_sha})")
        store.create(manifest, by=actor, reason=reason, origin="shared-adopt")
        if "manifest/journal.jsonl" in files:
            atomic_write_bytes(state / "manifest" / f"journal.source-{source}.jsonl",
                               files["manifest/journal.jsonl"], exclusive=True)
        for rel, payload in files.items():
            top = rel.split("/", 1)[0]
            if top not in TRAVELLING_DIRS:
                continue
            if top == "approvals" and rel.endswith(".json"):
                with contextlib.suppress(ValueError):
                    payload = canonical_json(portable.decode(json.loads(payload), self.pmap))
            target = state / rel
            if target.exists():
                continue
            atomic_write_bytes(target, payload, exclusive=True)
        media = self._check_media(episode, handoff.get("media") or [], manifest)
        self._repoint(episode, media)                    # a file of the sender's own path already brought here
        report = {"schema": "fstk-adoption-v1", "episode": episode.canonical, "from": {
                      "device": source, "snapshot": snap_id, "manifest_sha256": source_sha, "fork": fork,
                      "handoff_utc": None if fork else handoff.get("utc")},
                  "by": actor, "utc": utc_now_iso(), "media": media,
                  "unmapped_tokens": sorted(self.pmap.unmapped),
                  "downloads_localized": utc_now_iso(), "downloads_choices_dropped": dropped,
                  "note": "job state does not travel; plan the remaining stages on this device"}
        if not fork and handoff.get("together"):
            report["together"] = handoff["together"]
        atomic_write_json(state / ADOPTED_MARKER, report, exclusive=True)
        if not fork and (handoff.get("direct") or {}).get("token"):
            from .direct import Remote

            with contextlib.suppress(OSError, FstkError):         # how to reach the sender without the share
                self.remember_peer(episode, source, handoff,
                                   Remote(self.folder_of(source), device=source, episode=episode,
                                          token=str(handoff["direct"]["token"])))
        from .episodes import HIDDEN_MARKER

        with contextlib.suppress(OSError):                # removed from the list here once: it is back
            (state / HIDDEN_MARKER).unlink(missing_ok=True)
        self.publish(episode, state="active")
        if not fork:
            self.ring(source, why="handoff-taken", episode=episode)
        return report

    def _verified_snapshot(self, snap: Path) -> dict[str, bytes]:
        index_path = snap / "files.json"
        if not index_path.is_file():
            raise SharedError(f"snapshot {snap} is incomplete (no files.json)")
        index = read_json(index_path)
        if sha256_bytes(canonical_json(index))[:16] != snap.name:
            raise SharedError(f"snapshot {snap.name} does not match its own index (altered after publication)")
        files = {}
        for rel, meta in index["files"].items():
            path = snap / rel
            raw = path.read_bytes() if path.is_file() else None
            if raw is None or len(raw) != meta["bytes"] or sha256_bytes(raw) != meta["sha256"]:
                raise SharedError(f"snapshot file {rel} is missing or changed since publication")
            files[rel] = raw
        if "manifest/manifest.json" not in files:
            raise SharedError("snapshot has no manifest")
        return files

    def capture_folder(self, episode: EpisodeId, manifest: Manifest) -> Path:
        """Where this machine keeps the episode's captures: the recorded folder when it is a folder of this machine
        that already holds them (a shared disk both reach), else this machine's default LaserDisc download folder
        (owner 2026-12-01: received captures go to the receiving app's default download location)."""
        from .capture_release import capture_names

        with contextlib.suppress(Exception):
            folder = Path(self.profile.episode_downloads(episode, manifest.doc.get("sources") or {}))
            names = [n for n in capture_names(manifest) if n.lower().endswith(".tbc")]
            if folder.is_absolute() and names and all((folder / n).is_file() for n in names):
                return folder
        try:
            return Path(self.profile.downloads_dir(episode))
        except FstkError as exc:
            raise SharedError(f"this machine has no downloads folder for the captures: {exc}") from None

    def _check_media(self, episode: EpisodeId, inventory: list[dict], manifest: Manifest) -> list[dict]:
        """Compare the sender's media inventory (artifacts and captures) with what exists at this device's paths."""
        from . import media_transfer as mt
        from .dvdcopy import in_episode_folder, is_copy

        rows = []
        listed = {row["artifact"]: row for row in inventory}
        places = {key: (Path(spec["path"]) if "path" in spec else self.profile.root(spec["root"], episode) / spec["name"])
                  for key, spec in manifest.doc["artifacts"].items()}
        sent_captures = [(k, r) for k, r in listed.items() if r.get("capture") and r.get("name")]
        no_folder = ""
        if sent_captures:                       # only an episode with captures needs this machine's capture folder
            try:
                captures = self.capture_folder(episode, manifest)
                for key, sent in sent_captures:
                    places.setdefault(key, captures / sent["name"])
            except SharedError as exc:          # adoption still works; the captures wait for a downloads folder
                no_folder = str(exc)
                for key, _sent in sent_captures:
                    places.setdefault(key, None)
        for key in sorted(places):
            sent = listed.get(key, {})
            path = places[key]
            row = {"artifact": key, "local_path": str(path) if path else "", "sender_had_it": bool(sent.get("present"))}
            for k in ("bytes", "sha256", "scope", "reachable", "capture", "name", "needed", "verify"):
                if sent.get(k) is not None:
                    row[k] = sent[k]
            spec = manifest.doc["artifacts"].get(key) or {}
            # a DVD copied into the sender's working folder comes along even when this machine could read it there:
            # the sender's working files go once the hand-off is complete (owner 2026-12-23)
            theirs = key == "dvd" and is_copy(manifest) and not in_episode_folder(self.profile, episode, path)
            if "path" in spec and path is not None and (theirs or not (path.is_absolute() and path.is_file())):
                # recorded by the sender's own path (the DVD the person chose there, Flex 2026-11-30): it comes into
                # this machine's working folder for the episode, and the episode is pointed at it once it is here
                path = self.profile.episode_media_dir(episode) / mt.BROUGHT_DIR / mt.own_name(spec["path"])
                row["local_path"], row["repoint"] = str(path), True
            if sent.get("needed") is False and (path is None or not path.is_file()):
                row["status"], row["how"] = NOT_NEEDED, "the episode is stacked: the work left does not read it"
            elif path is None:
                row["status"], row["how"] = "missing", no_folder
            elif not path.is_file():
                row["status"] = "missing"
            elif sent.get("sha256"):
                fp = Fingerprint.of(path, scope=sent.get("scope", SCOPE_HEAD_TAIL))
                same = fp.size_bytes == sent.get("bytes") and fp.sha256 == sent["sha256"]
                row["status"] = "present" if same else "different"
            else:
                row["status"] = "present (not compared)"
            rows.append(row)
        return rows

    def bring_media(self, episode: EpisodeId, *, progress=None, cancel=None) -> dict:
        """Receiver: bring the adopted episode's missing media (through the shared folder, or directly from a
        shared volume), verify each file, and record the outcome in ``media.json`` beside the adoption record."""
        from . import media_transfer as mt

        state = self.profile.episode_state_dir(episode)
        adopted_path = state / ADOPTED_MARKER
        if not adopted_path.is_file():
            raise SharedError(f"{episode} was not adopted on this device: there is no media to bring")
        adopted = read_json(adopted_path)
        source = (adopted.get("from") or {}).get("device")
        latest = state / "media.json"
        rows = (read_json(latest).get("media") if latest.is_file() else None) or adopted.get("media") or []
        transfer, handoff = None, {}
        status_path = self.episode_dir(str(source), episode) / "status.json"
        with contextlib.suppress(OSError, FstkError):
            handoff = (read_json(status_path).get("handoff") or {}) if status_path.is_file() else {}
            if handoff.get("transfer"):
                transfer = self.root / handoff["transfer"]
        remote = None
        direct = handoff.get("direct") or {}
        if direct.get("token") and source:
            from .direct import Remote

            remote = Remote(self.folder_of(str(source)), device=str(source),
                            episode=episode, token=str(direct["token"]))
        archive_md5 = {}
        with contextlib.suppress(OSError, ValueError, FstkError):
            m = ManifestStore(self._local_state(episode) / "manifest").load()
            for cap in (m.doc.get("sources") or {}).get("captures") or []:
                for kind, rec in (cap.get("files") or {}).items():
                    if rec.get("md5"):
                        archive_md5[f"capture:{cap.get('label')}:{kind}"] = str(rec["md5"])
        if source and direct.get("token"):
            with contextlib.suppress(OSError, FstkError):
                self.remember_peer(episode, str(source), handoff, remote)
        self._link_partners_dvd(episode, rows)
        try:
            rows = mt.bring(rows, transfer=transfer, decode=self.pmap.decode_path, progress=progress, cancel=cancel,
                            remote=remote, archive_md5=archive_md5, own=mt.OwnCopies(state))
        finally:
            if remote is not None and getattr(remote, "reached", None):   # the address that answered
                with contextlib.suppress(OSError, FstkError):
                    self.remember_peer(episode, str(source), handoff, remote)
        self._repoint(episode, rows)
        removed = mt.finish_transfer(transfer, rows)
        self._point_at_captures(episode, rows)
        doc = {"schema": "fstk-media-brought-v1", "utc": utc_now_iso(), "from": source, "media": rows,
               "transfer_removed": removed}
        atomic_write_json(latest, doc)
        return doc

    def _link_partners_dvd(self, episode: EpisodeId, rows: list[dict]) -> None:
        """Both parts of a two-part story read one DVD file: when the other part's is here already, this one gets it as
        a second name of the same file, and ``bring`` checks it in place of copying it again. Where the drive cannot do
        that, it is copied."""
        from .episodes import partner_of
        from .media_transfer import OwnCopies

        row = next((r for r in rows if r.get("artifact") == "dvd" and r.get("repoint") and r.get("status") == "missing"
                    and r.get("local_path") and r.get("sha256")), None)
        if row is None:
            return
        with contextlib.suppress(OSError, ValueError, FstkError):
            partner = partner_of(ManifestStore(self._local_state(episode) / "manifest").load())
            if partner is None:
                return
            theirs = ManifestStore(self.profile.episode_state_dir(partner) / "manifest").load().artifact("dvd") or {}
            source, target = Path(str(theirs.get("path") or "")), Path(row["local_path"])
            if target.exists() or not source.is_file() or source.stat().st_size != row.get("bytes") or \
                    Fingerprint.of(source, scope=row.get("scope", SCOPE_HEAD_TAIL)).sha256 != row["sha256"]:
                return
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, target)
            if OwnCopies(self.profile.episode_state_dir(partner)).has(source):
                OwnCopies(self.profile.episode_state_dir(episode)).done(target)

    def _repoint(self, episode: EpisodeId, rows: list[dict]) -> None:
        """Files recorded by the sender's own path (the DVD) and now brought here: the episode reads them here."""
        moved = {r["artifact"]: r["local_path"] for r in rows if r.get("repoint") and r.get("status") == "present"}
        if not moved:
            return
        from .dvdcopy import KEY, is_copy, record_of

        store = ManifestStore(self.profile.episode_state_dir(episode) / "manifest")
        m = store.load()
        moved = {k: v for k, v in moved.items() if (m.artifact(k) or {}).get("path") != v}
        if not moved:
            return
        with store.transaction(by="fstk", reason="brought over with the hand-off: " + ", ".join(sorted(moved))) as w:
            copied = is_copy(w)
            for key, path in moved.items():
                w.set_artifact(key, path=path)
            if copied and "dvd" in moved:                 # still the copy of the DVD chosen there, now this one
                w.set_sources({**w.doc["sources"], KEY: {**record_of(w), "path": moved["dvd"]}})

    def _drop_foreign_download_choices(self, doc: dict, raw_manifest: bytes) -> dict[str, str]:
        """The sender's own capture-folder choices (``sources.downloads_base`` / ``downloads_override``) are paths of
        that machine (D:\\ there, say), so the received episode must not keep them: it downloads to this machine's
        default LaserDisc folder (owner 2026-12-01). A choice stored as a token of a folder both machines have (a
        named volume) was decoded for this machine and stays. Returns {key: the sender's value} that were dropped."""
        sources = doc.get("sources")
        if not isinstance(sources, dict):
            return {}
        try:
            raw = (json.loads(raw_manifest).get("sources") or {})
        except (ValueError, AttributeError):
            raw = {}
        dropped = {}
        for key in DOWNLOAD_CHOICES:
            value = sources.get(key)
            if not value:
                continue
            was_token = bool(portable.TOKEN_RE.match(str(raw.get(key) or "")))
            if not was_token or portable.TOKEN_RE.match(str(value)):     # a raw path of the sender, or an unknown token
                dropped[key] = str(raw.get(key) or value)
                del sources[key]
        return dropped

    def localize_downloads(self, episode: EpisodeId) -> dict[str, str]:
        """An episode adopted before this rule kept the sender's capture-folder choice (Legion 2026-12-01: the
        download step planned for ``D:\\`` of the machine that handed it off, and failed its space check). Once per
        adopted episode: drop ``downloads_base``, and ``downloads_override`` unless this machine's folder holds the
        captures. Returns what was dropped ({} when nothing changed or this episode was not adopted)."""
        from .capture_release import capture_names

        state = self.profile.episode_state_dir(episode)
        marker = state / ADOPTED_MARKER
        if not marker.is_file():
            return {}
        report = read_json(marker)
        if report.get("downloads_localized"):
            return {}
        store = ManifestStore(state / "manifest")
        if not store.exists():
            return {}
        m = store.load()
        sources = dict(m.doc.get("sources") or {})
        dropped = {}
        if sources.get("downloads_base"):
            dropped["downloads_base"] = str(sources.pop("downloads_base"))
        override = sources.get("downloads_override")
        if override:
            names = [n for n in capture_names(m) if n.lower().endswith(".tbc")]
            folder = Path(str(override))
            try:        # holds the inventoried captures, or (before the inventory) any capture files at all
                holds = folder.is_absolute() and (all((folder / n).is_file() for n in names) if names
                                                  else folder.is_dir() and any(folder.glob("*.tbc")))
            except OSError:
                holds = False
            if not holds:
                dropped["downloads_override"] = str(sources.pop("downloads_override"))
        if dropped:
            with store.transaction(by="fstk", reason="adopted episode: captures download to this machine's default "
                                   "folder, not the sender's " + ", ".join(sorted(dropped))) as w:
                w.set_sources(sources)
        atomic_write_json(marker, {**report, "downloads_localized": utc_now_iso(),
                                   "downloads_choices_dropped": dropped})
        return dropped

    def _point_at_captures(self, episode: EpisodeId, rows: list[dict]) -> None:
        """Captures brought into this machine's folder: the episode reads them there."""
        brought = [Path(r["local_path"]).parent for r in rows if r.get("capture") and r.get("status") == "present"]
        if not brought:
            return
        folder = brought[0]
        store = ManifestStore(self.profile.episode_state_dir(episode) / "manifest")
        m = store.load()
        if self.profile.episode_downloads(episode, m.doc.get("sources") or {}) == folder:
            return
        with store.transaction(by="fstk", reason=f"captures brought over from the hand-off are in {folder}") as w:
            src = dict(w.doc.get("sources") or {})
            src["downloads_override"] = str(folder)
            w.set_sources(src)


def try_publish(profile, episode: EpisodeId) -> str:
    """Best-effort publication after local work; never raises. Returns a one-line outcome."""
    if not profile.shared_root:
        return "shared workspace off"
    try:
        doc = SharedTree(profile).publish(episode)
        return f"published {episode} snapshot {doc['snapshot']} ({doc['state']})"
    except (FstkError, OSError) as exc:
        return f"not published: {exc}"


NOT_NEEDED = "not needed"
RECEIVED_FILE = "handoff-received.json"   # the target's "here, checked and running" (a finished hand-off)
SENT_FILE = "handoff-receipt-sent.json"    # receiver: the note was given to the sender (directly or via the share)


def still_missing(rows: list[dict]) -> list[dict]:
    """Rows the sender had that are not here yet (a capture the work left does not need is not missing)."""
    return [r for r in rows if not str(r.get("status") or "").startswith("present") and r.get("status") != NOT_NEEDED
            and r.get("sender_had_it")]


def media_line(row: dict) -> str:
    size = f" {row['bytes'] / 1024 ** 3:.2f} GiB" if row.get("bytes") else ""
    return f"{row['artifact']}: {row['status']}{size} — {row['local_path']}"


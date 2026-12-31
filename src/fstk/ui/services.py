"""UI-agnostic service API used by the desktop app (and usable by any other front end).

The UI never touches manifests, approvals, or tools directly; it calls these functions,
which go through the same store/engine/approval code paths as the CLI. Everything here is
safe to call from a worker thread except where noted.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, ClassVar

from fstk.config.profile import Profile
from fstk.core.errors import FstkError
from fstk.core.fsio import LockHeldError, MissingFileError, read_json
from fstk.core.identity import EpisodeId
from fstk.manifest.registry import FIELDS, field_def
from fstk.media import convert470m
from fstk.stages.base import get_stage
from fstk.tools import process
from fstk.workflow.engine import Engine, EpisodeWorkspace, load_plan
from fstk.workflow.stepstate import seen_status, seen_steps
from fstk.workspace.episodes import is_hidden

LOG_SETTINGS = logging.getLogger("fstk.ui")
DVD_CHOICE = "waits for you: choose its DVD, or say that there is none (Episode › Choose DVD…)"
SPACE_AGAIN_S = 600.0             # an item put back when space came back is not put back again before this


def apply_app_prefs(profile) -> None:
    """Apply the machine-wide app preferences that take effect immediately (log level, tool priority)."""
    from fstk.tools.process import set_priority

    prefs = profile.ui or {}
    with contextlib.suppress(ValueError):
        set_priority(str(prefs.get("priority") or "below_normal"))
    if os.environ.get("FSTK_LOG_LEVEL"):
        return
    # Developer mode always logs in detail (owner 2026-12-21): bug reports from it need the DEBUG lines
    level = "DEBUG" if prefs.get("developer_mode") else prefs.get("log_level")
    if level:
        logging.getLogger("fstk").setLevel(getattr(logging, str(level), logging.INFO))


def _rates(manifest):
    from fstk.media.rates import project_rates

    return project_rates(manifest)


def _pixel_aspect(m, sar: str | None = None) -> float:
    """A stored pixel's width over its height in the finished file (1 when it is not measured yet)."""
    try:
        a, b = (int(x) for x in str(sar or m.get("quality.sar") or "1:1").split(":"))
    except ValueError:
        return 1.0
    return a / b if a > 0 and b > 0 else 1.0


def _output_fps(manifest) -> float:
    return _rates(manifest).output_fps


@dataclass(frozen=True)
class ValueRow:
    key: str
    kind: str
    value: str
    unit: str
    origin: str
    by: str
    set: bool
    utc: str = ""
    note: str = ""

#: the check of a finished file, named by when it was made
QC_REPORT = re.compile(r"qc-\d{8}t\d+z?\.json", re.IGNORECASE)


@dataclass(frozen=True)
class PendingReview:
    job: str
    step: str
    stage: str
    review: str
    evidence: tuple[str, ...]
    detail: str
    after: bool = False          # the run finished without it ("Skip human reviews"): open to look at, holding nothing
    going_on: bool = False       # the run works on meanwhile ("Carry on while a review waits", ADR 0034)
    made: str = ""               # when the result it is about was made (UTC)


def _pair_join_step(manifest) -> list[tuple[str, str]]:
    """Part II of a two-part story: a redelivery ends by joining the parts again (ADR 0008 option C); the last side
    of a film on several sides likewise joins the sides (ADR 0017)."""
    link = (manifest.doc.get("sources") or {}).get("pair")
    if isinstance(link, dict) and int(link.get("part") or 0) == 2:
        return [("pair-join", "pair-join")]
    from fstk.workspace.sides import joins_the_sides

    return [("side-join", "side-join")] if joins_the_sides(manifest) else []


@dataclass
class DvdCopy:
    """A DVD file on its way into an episode's working folder (``Services.start_dvd_copy``)."""

    episode: str
    original: str
    state: str = "waiting"                       # waiting (for another copy) | copying | done | stopped | failed
    done: int = 0
    total: int = 0
    path: str = ""
    error: str = ""
    told: bool = False                           # the window has said how it ended
    stop: threading.Event = field(default_factory=threading.Event)

    @property
    def active(self) -> bool:
        return self.state in ("waiting", "copying")

    def moved(self, done: int, total: int) -> None:
        self.done, self.total = done, total

    def line(self) -> str:
        """"copying the DVD of DS9:S02E05 into its working folder (43%, 2.1 of 4.9 GiB)"."""
        if self.state == "waiting":
            return f"the DVD of {self.episode} is next to be copied into its working folder"
        size = (" (checking the copy)" if self.total and self.done >= self.total else
                f" ({self.done / self.total:.0%}, {self.done / 2**30:,.1f} of {self.total / 2**30:,.1f} GiB)"
                if self.total else "")
        return f"copying the DVD of {self.episode} into its working folder{size}"


class Services:
    def __init__(self, profile: Profile):
        self.profile = profile
        self._catalog = None
        #: DVD files being copied into working folders in this app, by episode (``start_dvd_copy``)
        self.dvd_copies: dict[str, DvdCopy] = {}
        self._bring_locks: dict[str, threading.Lock] = {}      # two-part story taken over together → its parts' turn
        self._bring_locks_guard = threading.Lock()
        self._dvd_turn = threading.Lock()               # one at a time: they usually come from the same drive
        self._dvd_checked: dict[str, float] = {}
        #: queue items put back when space came back: item → (when, drive, GiB) (``space_is_back``)
        self._space_back: dict[str, tuple[float, str, float]] = {}
        self._shared_name = ""                                 # this computer's name in the shared folder, once known
        self._drives: dict[str, tuple[object, str]] = {}       # download folder → its drive and kind (``download_queues``)
        from fstk.ui.seen import Seen

        self.seen = Seen()                              # what the window shows of files on drives that may be slow

    # ---------------------------------------------------------------- catalog / intake
    def catalog(self):
        from fstk.catalog.index import CatalogIndex

        if self._catalog is None:
            from fstk.catalog.build import resolve_path

            self._catalog = CatalogIndex.load(resolve_path(self.profile))
        return self._catalog

    def catalog_status(self) -> dict:
        from fstk.catalog.build import status

        return status(self.profile)

    def refresh_catalog(self, cancel=None) -> str:
        """Fetch a new dated snapshot (network; call from a worker thread) and reload the index. ``cancel``: an
        event that stops it."""
        from fstk.catalog.build import refresh

        path, _ = refresh(self.profile.data_root, cancel=cancel)
        self._catalog = None
        return str(path)

    # ---------------------------------------------------------------- shared workspace (ADR 0002)
    def shared_tree(self):
        """This device's SharedTree, or None when the profile has no shared_root or it is unreachable
        (``shared_problem`` then says why)."""
        from fstk.workspace.shared import SharedError, SharedTree

        self.shared_problem = ""
        if not self.profile.shared_root:
            self.shared_problem = "shared workspace off (no shared_root in this machine profile)"
            return None
        try:
            return SharedTree(self.profile)
        except (SharedError, FstkError, OSError) as exc:
            self.shared_problem = str(exc)
            return None

    def all_presence(self) -> dict[str, list]:
        tree = self.shared_tree()
        self._shared_name = tree.device if tree else ""
        return tree.all_presence() if tree else {}

    def presence_soon(self, episode: str | EpisodeId) -> list:
        """``presence`` for the window's own thread (``ui.seen``): when the shared folder does not answer at once, what
        was last known ([] before that), and the window is told when the answer comes and is another one."""
        return self.seen.get(("presence", str(episode)), lambda: self.presence(episode), [],
                             same=lambda found: [(p.device, p.state) for p in found])

    def presence(self, episode: str | EpisodeId) -> list:
        tree = self.shared_tree()
        return tree.presence(EpisodeId.parse(str(episode))) if tree else []

    def handed_to_me(self, episode: str | EpisodeId, known: list | None = None):
        """The peer Presence that handed this episode to this device, if any. ``known``: its rows of ``all_presence``,
        so that nothing is asked of the shared folder."""
        if known is not None and self._shared_name:
            return next((p for p in known if not p.mine and p.state == "handed-off"
                         and (p.detail.get("handoff") or {}).get("to") == self._shared_name), None)
        tree = self.shared_tree()
        if not tree:
            return None
        for p in tree.presence(EpisodeId.parse(str(episode))):
            if not p.mine and p.state == "handed-off" and (p.detail.get("handoff") or {}).get("to") == tree.device:
                return p
        return None

    def incoming_handoffs(self) -> list[dict]:
        """Hand-offs addressed to this machine, not yet taken over or declined (``SharedTree.incoming_handoffs``)."""
        tree = self.shared_tree()
        return tree.incoming_handoffs() if tree else []

    def incoming_from(self, device: str) -> list[dict]:
        """Hand-offs to this machine from that one, whose app just said that something changed."""
        tree = self.shared_tree()
        return tree.incoming_handoffs(tree.all_presence(devices=[device])) if tree else []

    def rung_for(self, peers: list[str]) -> list[dict]:
        """Hand-offs to this machine that these machines just rang about (``SharedTree.rung_for``)."""
        tree = self.shared_tree()
        return tree.rung_for(peers) if tree else []

    def confirm_handoff_received(self, episode: str | EpisodeId, *, step: str, actor: str) -> tuple[dict | None, str]:
        """Receiver: a step of a taken-over episode passed here; tell the sender once its media are all here and
        checked (``SharedTree.confirm_received``)."""
        tree = self.shared_tree()
        if tree is None:
            if not self.profile.shared_root:
                return None, ""
            from fstk.workspace.shared import SharedTree

            try:                                 # the share is unreachable: the note still goes straight across
                tree = SharedTree.unreachable(self.profile)
            except (FstkError, OSError) as exc:
                return None, str(exc)
        return tree.confirm_received(EpisodeId.parse(str(episode)), step=step, actor=actor)

    def tidy_shared_statuses(self) -> list[str]:
        """Episodes removed here that the shared folder still showed as active here (``SharedTree.tidy_removed``)."""
        tree = self.shared_tree()
        if tree is None:
            return []
        try:
            return tree.tidy_removed()
        except (OSError, FstkError):
            LOG_SETTINGS.exception("could not tidy this machine's shared statuses")
            return []

    def awaiting_media(self) -> list[str]:
        """Episodes taken over here whose media are not all here yet and that have not run here: their work joins
        the queue once the media are brought (kept across a restart: read from the adoption and media records)."""
        out = []
        for ep in self.episodes():
            out += self._awaiting(ep)
        return out

    def ran_here(self, episode: str | EpisodeId) -> bool:
        """A step of one of the episode's jobs passed on this machine. A job that is only queued, or that stopped
        before any step passed (blocked by disk space, say), has not run here: a taken-over episode's media are
        still brought over for it (Legion 2026-12-02: a queued intake kept the interrupted bring from resuming)."""
        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        plans = self.workspace(ep).state_dir / "plans"
        for job in self.jobs(ep):
            with contextlib.suppress(OSError, ValueError):
                steps = (read_json(plans / job / "state.json").get("steps") or {}).values()
                if any(st.get("status") == "passed" for st in steps):
                    return True
        return False

    def media_coming(self, episode: str | EpisodeId) -> str:
        """Why the episode's queued work waits ('' when it need not): it was taken over from another machine whose
        media are not all here yet and nothing has run here. Without this, its intake planned an Archive download of
        captures that were on their way over (Legion 2026-12-02: a 303 GiB download blocked by disk space)."""
        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        if ep.canonical in self._awaiting(ep):
            return f"waiting for its media to come over from {self._adopted_from(ep)}"
        if (other := self._part_still_coming(ep)):
            return f"waiting for {other} to come over too: both parts start when all their files are here"
        return ""

    def _part_still_coming(self, ep: EpisodeId) -> str:
        """The other part of a two-part story taken over together with this one, while its files are not all here."""
        from fstk.workspace.shared import ADOPTED_MARKER

        with contextlib.suppress(OSError, ValueError, FstkError):
            marker = self.profile.episode_state_dir(ep) / ADOPTED_MARKER
            together = (read_json(marker).get("together") or {}) if marker.is_file() else {}
            if not together or self.ran_here(ep):
                return ""
            for part in together.get("parts") or []:
                if part != ep.canonical and self._awaiting(EpisodeId.parse(part)):
                    return part
        return ""

    def _awaiting(self, ep: EpisodeId) -> list[str]:
        from fstk.workspace.shared import ADOPTED_MARKER, still_missing

        with contextlib.suppress(OSError, ValueError, FstkError):
            state = self.profile.episode_state_dir(ep)
            adopted = state / ADOPTED_MARKER
            if not adopted.is_file() or self.ran_here(ep):
                return []
            doc = read_json(adopted)
            if (doc.get("from") or {}).get("fork"):
                return []
            latest = state / "media.json"
            rows = (read_json(latest).get("media") if latest.is_file() else None) or doc.get("media") or []
            return [ep.canonical] if still_missing(rows) else []
        return []

    def _adopted_from(self, ep: EpisodeId) -> str:
        from fstk.workspace.shared import ADOPTED_MARKER

        with contextlib.suppress(OSError, ValueError, FstkError):
            doc = read_json(self.profile.episode_state_dir(ep) / ADOPTED_MARKER)
            src = doc.get("from") or {}
            name = src.get("device") if isinstance(src, dict) else src
            if name:
                return str(name).rsplit("-", 1)[0]
        return "the other machine"

    def completed_handoffs(self) -> list[dict]:
        """This machine's hand-offs whose target confirmed it has everything, checked, and works on it."""
        tree = self.shared_tree()
        return tree.completed_handoffs() if tree else []

    @staticmethod
    def _not_copied(tree, ep: EpisodeId, record: dict, receipt: dict) -> list[Path]:
        """This machine's files that the receiver needs and did not copy: it found them where it looked, so they may be
        these very files, on a drive both reach (ADR 0041)."""
        from fstk.workspace.media_transfer import is_own

        copied = {r.get("artifact") for r in receipt.get("media") or [] if is_own(r)}
        paths = tree.local_media_paths(ep)
        return [paths[r["artifact"]] for r in record.get("media") or []
                if r.get("present") and r.get("needed") is not False and r["artifact"] not in copied
                and r["artifact"] in paths]

    def finish_handoff(self, episode: str | EpisodeId, *, actor: str) -> dict:
        """Sender, once the target confirmed the hand-off (owner 2026-12-01): remove the episode here and delete
        its files to free the room. Kept: a capture folder the person chose (fstk never deletes one unasked), any
        folder the target itself reads on a shared volume, and any folder with a file the target needs and did not
        copy (ADR 0041). Then the shared status says it lives there now.
        Returns {"episode", "to", "removed", "kept", "bytes"}."""
        from fstk.workspace.removal import _inside

        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        ep = EpisodeId.parse(str(episode))
        record = tree.handoff_record(ep)
        receipt = tree.received(ep, record or {}) if record else None
        if record and record.get("cancel"):
            raise FstkError(f"the hand-off of {ep} is being canceled: its copy here stays")
        if receipt is None:
            raise FstkError(f"{ep} has no confirmed hand-off from this machine")
        theirs = []
        for row in receipt.get("media") or []:
            local = tree.pmap.decode_path(str(row.get("shared_path") or "")) if row.get("shared_path") else None
            if local:
                theirs.append(Path(local))

        def overlaps(folder: Path) -> bool:
            f = folder.resolve(strict=False)
            return any(p.resolve(strict=False) == f or _inside(p, folder) for p in theirs)

        to = receipt.get("machine") or receipt.get("device") or record.get("to")
        plan = self.removal_plan(ep)
        not_copied = self._not_copied(tree, ep, record, receipt)
        parts, kept = {"project", "files", "captures"}, []
        if any(overlaps(i.path) for i in plan.project):
            raise FstkError(f"{ep}: {to} reads files inside this machine's project folder; nothing was deleted")
        for part, items in (("files", plan.files), ("captures", plan.captures)):
            for item in items:
                if item.chosen:
                    kept.append(f"{item.label} ({item.path}): a folder you chose; delete it yourself if you no "
                                "longer need it")
                    parts.discard(part)
                elif item.exists and overlaps(item.path):
                    kept.append(f"{item.label} ({item.path}): {to} reads files there")
                    parts.discard(part)
                elif item.exists and (n := sum(_inside(p, item.path) for p in not_copied)):
                    kept.append(f"{item.label} ({item.path}): {to} needs {n} file(s) of it and did not make its own copy, "
                                "so it may be reading these")
                    parts.discard(part)
        freed = plan.total_bytes(parts)
        removed = self.remove_episode(ep, parts, actor=actor, handed_over=True)
        with contextlib.suppress(OSError, FstkError):
            tree._drop_transfer(record)
        tree.mark_released(ep, receipt)
        LOG_SETTINGS.info("hand-off finished episode=%s to=%s freed=%d kept=%d", ep, to, freed, len(kept))
        for line in kept:
            LOG_SETTINGS.info("hand-off finished episode=%s kept %s", ep, line)
        return {"episode": ep.canonical, "to": to, "removed": removed, "kept": kept, "bytes": freed}

    def doorbells(self) -> dict[str, int]:
        """When each other machine last rang this one (``SharedTree.doorbells``); {} without a shared folder."""
        # kept between calls: making a SharedTree writes this machine's heartbeat, not for every 2 s look
        tree = getattr(self, "_bell_tree", None)
        if tree is None:
            tree = self._bell_tree = self.shared_tree()
            if tree is None:
                return {}
        try:
            return tree.doorbells()
        except OSError:
            self._bell_tree = None                   # the share went away: make it again next time
            return {}

    def decline_handoff(self, episode: str | EpisodeId, *, source: str, handoff: dict, actor: str,
                        why: str = "") -> None:
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        tree.decline(EpisodeId.parse(str(episode)), source=source, handoff=handoff, actor=actor, why=why)

    def declined_handoffs(self) -> list[dict]:
        """This machine's hand-offs that their target declined."""
        tree = self.shared_tree()
        return tree.declined_handoffs() if tree else []

    def adopt(self, episode: str | EpisodeId, *, source: str, actor: str, fork: bool = False) -> dict:
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        return tree.adopt(EpisodeId.parse(str(episode)), source=source, actor=actor, fork=fork)

    def handoff(self, episode: str | EpisodeId, *, to: str, actor: str, note: str = "",
                send_media: bool = False, via: str = "share", auto: dict | None = None,
                together: dict | None = None, still=None) -> dict:
        """``still()`` raises when it is no longer wanted; asked, with whether the episode started meanwhile, after its
        files were read, which can take minutes on a busy drive."""
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        ep = EpisodeId.parse(str(episode))
        self._not_running(ep)
        if (copy := self.dvd_copies.get(ep.canonical)) is not None:
            copy.stop.set()                                 # not here yet: the DVD goes from where it is

        def check() -> None:
            self._not_running(ep)
            if still is not None:
                still()

        out = tree.handoff(ep, to=to, actor=actor, note=note, send_media=send_media, via=via, auto=auto,
                           together=together, check=check)
        if auto is None:
            from fstk.workspace import handoff_cancel

            handoff_cancel.keep_here(self.profile, ep, False)
        if send_media and via == "direct":
            out["serving"] = self.start_media_server()
        dropped = 0
        if together is None:                                # (both parts leave the queue once both are handed off)
            dropped = self.queue_store().drop_episode(ep.canonical)     # they would only stop at "handed off"
        if dropped:
            LOG_SETTINGS.info("handoff %s: %d waiting queue item(s) removed", ep, dropped)
        return {**out, "queue_items_removed": dropped}

    def handoff_both(self, parts, *, to: str, actor: str, note: str = "", send_media: bool = False,
                     via: str = "share", auto: dict | None = None, still=None) -> list[dict]:
        """Hand off both parts of a two-part story as one: both, or neither (ADR 0038). The other computer takes them
        over together, and this one deletes its copies only when it has every file of both."""
        eps = [EpisodeId.parse(str(p)) for p in parts]
        for ep in eps:
            self._not_running(ep)
            if (why := self.frozen_reason(ep)):
                raise FstkError(why)
        together = {"id": secrets.token_hex(8), "parts": [ep.canonical for ep in eps]}
        out: list[dict] = []
        try:
            for ep in eps:
                out.append(self.handoff(ep, to=to, actor=actor, note=note, send_media=send_media, via=via, auto=auto,
                                        together=together, still=still))
        except (FstkError, OSError):
            if any(self.frozen_reason(ep) for ep in eps):     # one went and the other did not: it comes back
                self.reclaim(next(ep for ep in eps if self.frozen_reason(ep)), actor=actor)
            raise
        for ep in eps:
            self.queue_store().drop_episode(ep.canonical)
        return out

    def together(self, episode: str | EpisodeId) -> list[str]:
        """Both parts, in story order, when this is one part of a two-part story and both are on this computer and not
        handed off; else []. A hand-off offers to send them together: the join needs both on one computer."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            parts = self.pair_parts(episode)
            if parts and not any(self.frozen_reason(p) for p in parts):
                return parts
        return []

    def _not_running(self, ep: EpisodeId) -> None:
        from fstk.workflow.queue import RUNNING
        from fstk.workspace.removal import running_jobs

        store = self.queue_store()
        with contextlib.suppress(Exception):
            store.sync()
        running = [i for i in store.items if i.episode == ep.canonical and i.status == RUNNING]
        busy = running_jobs(self.profile, ep)
        if running or busy:
            # Flex 2026-12-01: S02E11 was handed off while its delivery ran here, and kept running here
            what = f"its {running[0].kind}" if running else busy[0]
            raise FstkError(f"{ep} is running on this machine ({what}). Stop it on the Queue tab first; it carries "
                            "on from where it stopped on the machine that takes it over.")

    # ---------------------------------------------------------------- media sent directly (ADR 0014)
    def start_media_server(self) -> dict:
        """Offer this machine's direct hand-offs over the network (idempotent). Returns the published address."""
        from fstk.workspace.direct import MediaServer, publish_address

        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        server = getattr(self, "_media_server", None)
        if server is None:
            link = self.link()
            server = MediaServer(tree.serve_lookup, device=tree.device, receive=tree.accept_receipt,
                                 answer=link.answer if link is not None else None, **self.SERVER)
            server.start()
            self._media_server = server
            LOG_SETTINGS.info("media server listening on port %d", server.port)
        address = publish_address(tree.own_device_dir(), device=tree.device, port=server.port)
        tree.tell()
        return address

    #: where the server listens (the tests: this computer only, any port)
    SERVER: ClassVar[dict[str, Any]] = {}

    # ---------------------------------------------------------------- the apps talk to each other directly (ADR 0045)
    def link(self):
        """This app's direct line to the other computers' apps, or None."""
        from fstk.workspace import link

        return link.active(self.profile)

    def start_link(self, on_change=None) -> bool:
        """Keep this computer's shared folder here, give it to the other apps directly and follow theirs. False: off, no
        shared folder, or another app on this computer does it."""
        from fstk.workspace import link
        from fstk.workspace.device import load_or_create

        if not self.profile.shared_root or not self.app_prefs()["direct_link"] or self.link() is not None:
            return False
        line = link.begin(self.profile, load_or_create(self.profile), on_change=on_change)
        if line is None:
            LOG_SETTINGS.info("another FromStunToKill on this computer talks to the other computers")
            return False
        try:
            if (server := getattr(self, "_media_server", None)) is not None:      # it offers a hand-off's files already
                server.answer = line.answer
            line.start(self.start_media_server()["port"])
        except (FstkError, OSError):
            link.end(self.profile, wait_s=0.0)
            raise
        return True

    def handoff_heard(self, episode: str | EpisodeId, to: str) -> bool:
        """The other computer's app has this hand-off (it says so itself)."""
        ep = EpisodeId.parse(str(episode))
        line = self.link()
        return line is not None and line.has(to, f"episodes/{ep.series}/{ep.code}/status.json")

    def handoff_record_stands(self, episode: str | EpisodeId, to: str) -> bool:
        tree = self.shared_tree()
        with contextlib.suppress(FstkError, OSError, ValueError):
            return bool(tree) and (tree.handoff_record(EpisodeId.parse(str(episode))) or {}).get("to") == to
        return False

    def reached(self, device: str) -> tuple[bool, str]:
        """(that computer's app is reached directly, why not)."""
        line = self.link()
        return line.state(device) if line is not None else (False, "")

    def media_server_sending(self) -> list[dict]:
        """Files another machine is fetching from this one right now (a direct hand-off)."""
        server = getattr(self, "_media_server", None)
        return server.sending() if server is not None else []

    def sending_episodes(self) -> list[dict]:
        """The episodes whose files another computer is fetching from this one (a direct hand-off): {"episode", "to",
        "done", "total", "line", "left_s", "what", "name"}, the same figures the receiving computer shows. ``what``: "sending",
        "checking" (a file is read once more to compare it) or "sent" (all are there, the other computer checks them)."""
        from fstk.workspace.machines import short_name
        from fstk.workspace.shared import frozen_marker

        server = getattr(self, "_media_server", None)
        out = []
        for row in server.episodes() if server is not None else []:
            with contextlib.suppress(OSError, ValueError, FstkError):
                marker = frozen_marker(self.profile, EpisodeId.parse(row["episode"]))
                if not marker.is_file():                 # finished, or taken back
                    server.forget(row["episode"])
                    continue
                out.append({**row, "to": short_name(str(read_json(marker).get("to") or "").rsplit("-", 1)[0])})
        return out

    def stop_media_server(self) -> None:
        from fstk.workspace.direct import withdraw_address

        server = getattr(self, "_media_server", None)
        if server is None:
            return
        self._media_server = None
        tree = self.shared_tree()
        if tree is not None:
            withdraw_address(tree.own_device_dir())
        from fstk.workspace import link

        link.end(self.profile)                       # its goodbye goes through the server
        server.stop()

    def standing_direct_handoffs(self) -> list[EpisodeId]:
        tree = self.shared_tree()
        return tree.standing_direct() if tree is not None else []

    def handoff_record(self, episode: str | EpisodeId) -> dict | None:
        """This machine's standing hand-off of the episode, with ``taken_by`` (machines that adopted it)."""
        tree = self.shared_tree()
        if tree is None:
            return None
        ep = EpisodeId.parse(str(episode))
        doc = tree.handoff_record(ep)
        return None if doc is None else {**doc, "taken_by": tree.adopted_by(ep)}

    def reclaim(self, episode: str | EpisodeId, *, actor: str) -> list[str]:
        """Take back a hand-off nobody has adopted yet: the episode runs here again, its transfer copies go. Both parts
        of a two-part story sent together come back together. Returns the episodes taken back."""
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        return [ep.canonical for ep in tree.reclaim(EpisodeId.parse(str(episode)), actor=actor)]

    # ---- canceling a hand-off (ADR 0040, ``workspace.handoff_cancel``)
    def _tree(self):
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        return tree

    def handoff_side(self, episode: str | EpisodeId) -> str:
        """"out": handed off from here and not finished. "in": taken over here, and it can still be given back. "" =
        there is no hand-off to cancel."""
        from fstk.workspace import handoff_cancel

        ep = EpisodeId.parse(str(episode))
        with contextlib.suppress(FstkError, OSError, ValueError):
            if self.frozen_reason(ep):
                return "out"
            if self.was_adopted(ep) and (tree := self.shared_tree()) is not None and handoff_cancel.came_from(tree, ep):
                return "in"
        return ""

    def handoff_open(self, episode: str | EpisodeId) -> bool:
        """``handoff_side`` as far as this machine's own records say (no look at the shared folder): for the menu."""
        from fstk.workspace import handoff_cancel

        ep = EpisodeId.parse(str(episode))
        return bool(self.frozen_reason(ep) or handoff_cancel.unfinished_from(self.profile, ep))

    def adopted_from_name(self, episode: str | EpisodeId) -> str:
        return self._adopted_from(EpisodeId.parse(str(episode)))

    def cancel_handoff(self, episode: str | EpisodeId, *, actor: str) -> tuple[str, list[str]]:
        """Sender: ("back" or "asked", the episodes). Neither is sent automatically again."""
        from fstk.workspace import handoff_cancel

        what, eps = handoff_cancel.cancel(self._tree(), EpisodeId.parse(str(episode)), actor=actor)
        for ep in eps:
            handoff_cancel.keep_here(self.profile, ep, True, by=actor)
        return what, [str(ep) for ep in eps]

    def take_back_now(self, episode: str | EpisodeId, *, actor: str) -> list[str]:
        """Sender: without waiting for the other computer's answer, or after it."""
        return [str(ep) for ep in self._tree().reclaim(EpisodeId.parse(str(episode)), actor=actor, force=True)]

    def pending_cancels(self) -> list[dict]:
        """Sender: the cancels still open. One the other computer refused is dropped here: the hand-off stands."""
        from fstk.workspace import handoff_cancel

        tree = self.shared_tree()
        if tree is None:
            return []
        stale = {ms.device: ms.stale for ms in self.machines()}
        out = handoff_cancel.pending(tree)
        for c in out:
            c["reachable"] = not stale.get(c["to"], True)
            if c["state"] == handoff_cancel.REFUSED:
                handoff_cancel.withdraw(tree, EpisodeId.parse(c["episodes"][0]))
        return out

    def cancel_requests(self) -> list[dict]:
        """Receiver: hand-offs other computers want back (``handoff_cancel.requests``), with ``begun``: why this one does
        not give them back by itself ("" = it does)."""
        from fstk.workspace import handoff_cancel

        tree = self.shared_tree()
        if tree is None:
            return []
        return [{**r, "begun": self.begun_here(r["taken"])} for r in handoff_cancel.requests(tree)]

    def begun_here(self, episodes) -> str:
        """Work on these taken-over episodes has started here ("" = not yet)."""
        for ep in map(EpisodeId.parse, map(str, episodes)):
            running = [i for i in self.queue_store().items if i.episode == str(ep) and i.status == "running"]
            if running or self.ran_here(ep):
                return f"{self.profile.machine} has already started working on {ep}"
        return ""

    def refuse_cancel(self, request: dict, *, actor: str) -> None:
        from fstk.workspace import handoff_cancel

        for ep, c in request["cancels"].items():
            handoff_cancel.refuse(self._tree(), EpisodeId.parse(ep), source=request["from"], request=c,
                                  why=request["begun"], actor=actor)

    def handed_in_with(self, episode: str | EpisodeId) -> list[str]:
        """The parts handed over together with this taken-over episode, itself included, in order."""
        return list(self.adopted_together(episode).get("parts") or [str(EpisodeId.parse(str(episode)))])

    def give_back(self, episodes, *, actor: str, request: dict | None = None) -> list[dict]:
        """Receiver: delete what came over and what was made of it here, and tell the sender to carry on. All of
        ``episodes`` can be given back, or nothing is touched. ``request``: the sender asked (else somebody here did)."""
        from fstk.workspace import handoff_cancel

        tree = self._tree()
        todo = []
        eps = sorted(map(EpisodeId.parse, map(str, episodes)), key=lambda e: (not self.was_adopted(e), str(e)))
        for ep in eps:
            if request:
                c = request["cancels"][str(ep)]
                source, handoff = request["from"], {"utc": c["handoff_utc"], "snapshot": c.get("snapshot")}
                taken = handoff_cancel.taken_from(tree, ep, source, c)
            elif not self.was_adopted(ep):                          # the other part, still on its way here
                source, taken = todo[0][1], False
                handoff = handoff_cancel.offered(tree, ep, source)
                if not handoff:
                    continue
            else:
                came = handoff_cancel.came_from(tree, ep)
                if not came:
                    raise FstkError(f"{ep} cannot be given back: the computer it came from no longer has its copy, or "
                                    "cannot be read in the shared folder")
                source, handoff, taken = came["from"], came["handoff"], True
            if not handoff_cancel.sender_has_it(tree, ep, source, handoff["utc"]):
                raise FstkError(f"{source} does not say that it still has {ep}: nothing was deleted here")
            if taken:
                self._not_running(ep)
            todo.append((ep, source, handoff, taken))
        out = []
        why = "canceled there" if request else f"given back by {actor}"
        for ep, source, handoff, taken in todo:
            if not taken:                                          # it had only been offered
                tree.decline(ep, source=source, handoff=handoff, actor=actor, why=why)
                continue
            self.queue_store().drop_episode(str(ep))
            out.append(handoff_cancel.give_back(tree, ep, source=source, handoff=handoff, actor=actor, why=why))
        return out

    def keep_here(self, episode: str | EpisodeId, *, actor: str) -> None:
        """Automatic sending passes this episode over from now on, until somebody hands it off."""
        from fstk.workspace import handoff_cancel

        handoff_cancel.keep_here(self.profile, EpisodeId.parse(str(episode)), True, by=actor)

    def media_gib(self, episode: str | EpisodeId) -> float:
        """GiB of the episode's media present on this machine that the work left needs (artifacts, and the captures
        until the episode is stacked): what a hand-off would send."""
        tree = self.shared_tree()
        if tree is None:
            return 0.0
        rows = tree.media_inventory(EpisodeId.parse(str(episode)), hashed=False)
        return sum(int(r.get("bytes") or 0) for r in rows if r.get("present") and r.get("needed", True)) / 2**30

    def stage_media(self, episode: str | EpisodeId, *, progress=None, cancel=None) -> dict:
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        return tree.stage_media(EpisodeId.parse(str(episode)), progress=progress, cancel=cancel)

    def bring_media(self, episode: str | EpisodeId, *, progress=None, cancel=None) -> dict:
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        ep = EpisodeId.parse(str(episode))
        together = tree.adopted_together(ep).get("id")
        if not together:
            return tree.bring_media(ep, progress=progress, cancel=cancel)
        with self._bring_locks_guard:                       # one part after the other: Part I first, and Part II
            turn = self._bring_locks.setdefault(together, threading.Lock())      # finds the DVD they share here
        while not turn.acquire(timeout=0.5):
            if cancel is not None and cancel.is_set():
                raise FstkError(f"stopped before {ep}'s files were asked for")
        try:
            return tree.bring_media(ep, progress=progress, cancel=cancel)
        finally:
            turn.release()

    def was_adopted(self, episode: str | EpisodeId) -> bool:
        from fstk.workspace.shared import ADOPTED_MARKER

        return (self.profile.episode_state_dir(EpisodeId.parse(str(episode))) / ADOPTED_MARKER).is_file()

    def frozen_reason(self, episode: str | EpisodeId) -> str | None:
        from fstk.workspace.shared import frozen_reason

        return frozen_reason(self.profile, EpisodeId.parse(str(episode)))

    def peers(self) -> list[str]:
        tree = self.shared_tree()
        return tree.peers() if tree else []

    def local_status(self, entry, *, folders: bool = True):
        from fstk.catalog.index import local_status

        return local_status(entry, self.profile, folders=folders)

    def existing_for_catalog(self, entry) -> EpisodeId | None:
        from fstk.workspace.episodes import existing_for_catalog

        return existing_for_catalog(self.profile, entry)

    def create_from_catalog(self, entry, *, actor: str, existing: str = "error", downloads_base: str = "") -> EpisodeId:
        from fstk.workspace.episodes import create_from_catalog

        ep = create_from_catalog(self.profile, entry, actor=actor, catalog_summary=self.catalog().summary(),
                                 existing=existing, downloads_base=downloads_base or None).load().episode
        self._replaced(ep, existing)
        return ep

    def _replaced(self, ep: EpisodeId, existing: str) -> None:
        """A replaced project's jobs are gone, so its queue items are too (Minty 2026-12-21: S01E19's blocked item
        stayed in the queue beside the new project's intake)."""
        if existing == "replace":
            self.queue_store().drop_episode(ep.canonical)

    def create_pair(self, first, second, *, actor: str, existing: dict | None = None,
                    downloads_base: str = "") -> tuple[EpisodeId, EpisodeId]:
        from fstk.workspace.episodes import create_pair

        return create_pair(self.profile, first, second, actor=actor, catalog_summary=self.catalog().summary(),
                           existing=existing, downloads_base=downloads_base or None)

    def folder_identity(self, folder: str | Path):
        """What a capture folder's names say is on it (a ``ProjectName``), or None: the person names it (ADR 0015)."""
        from fstk.workspace.episodes import folder_identity

        return folder_identity(folder)

    def named_series(self) -> dict[str, str]:
        """Series the person named on this computer (code → name), for the naming window's list."""
        out: dict[str, str] = {}
        for ep in self.episodes():
            if ep.is_film or ep.series in ("DS9", "VOY", "TNG"):
                continue
            try:
                ident = self.workspace(ep).store.load().doc["sources"].get("identity") or {}
            except (FstkError, OSError, ValueError):
                continue
            if ident.get("series_name"):
                out.setdefault(ep.series, ident["series_name"])
        return out

    def existing_for_local(self, folder: str | Path, name=None) -> EpisodeId | None:
        from fstk.workspace.episodes import existing_for_local

        return existing_for_local(self.profile, folder, name)

    def create_from_local(self, folder: str | Path, *, actor: str, existing: str = "error", name=None) -> EpisodeId:
        from fstk.workspace.episodes import create_from_local

        ep = create_from_local(self.profile, folder, actor=actor, existing=existing, name=name).load().episode
        self._replaced(ep, existing)
        return ep

    def write_intake_plan(self, episode: str | EpisodeId, *, include_stack_reference: bool = True) -> Path:
        from fstk.core.fsio import atomic_write_json
        from fstk.workflow.plans import expects_efm, intake_plan

        self.localize_adopted(episode)
        ws = self.workspace(episode)
        m = ws.store.load()
        from fstk.stages.rfdecode import decoded, is_rf_project

        plan = intake_plan(m.episode, download=bool(m.doc["sources"].get("archive_item")),
                           include_stack_reference=include_stack_reference, include_efm=expects_efm(m),
                           rf_decode=is_rf_project(m) and not decoded(m),
                           dropouts_every_episode=self.dropouts_every_episode())
        # before a job is resumed too: S01E19's blocked download was resumed, so the count was never recorded and it
        # asked for the same 459 GiB again (Minty 2026-12-21, CP282)
        self.record_copies_choice(episode)
        resume = self.resumable_job(episode, plan)
        if resume is not None:
            return resume
        self.record_lossless_choice(episode)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def record_lossless_choice(self, episode: str | EpisodeId, *, actor: str = "app") -> bool:
        """A new intake starts: the episode takes the app's lossless-intermediate setting as it is now, and keeps it
        whatever the setting becomes later, until its next intake starts."""
        want = bool(self.app_prefs().get("lossless_intermediate"))
        ws = self.workspace(episode)
        if ws.store.load().get("mode.lossless_intermediate") is want:
            return want
        with ws.store.transaction(by=actor, reason="intake started: lossless intermediate "
                                                   + ("on" if want else "off") + " (the app's setting now)") as m:
            m.set("mode.lossless_intermediate", want, by=actor, note="taken from the app setting when intake started")
        return want

    # ---------------------------------------------------------------- the app's own code (2026-12-12)
    def local_copy_enabled(self) -> bool:
        from fstk.install import localcopy

        return localcopy.enabled()

    def set_local_copy(self, on: bool) -> None:
        """Run the app from a copy on this computer from the next start (``fstk.install.localcopy``)."""
        from fstk.install import localcopy

        localcopy.set_enabled(on)
        LOG_SETTINGS.info("local copy of the app: %s (source %s)", "on" if on else "off", localcopy.watched_root())

    # ---------------------------------------------------------------- copies (ADR 0021)
    def download_need(self, entry, base: str, count: int) -> dict[str, Any] | None:
        """What downloading ``count`` captures of a catalog entry into ``base`` ("": the folder it uses now) still has
        to fetch: ``{"here": [labels], "finished": bool, "bytes": int}``; None when the catalog lists no files."""
        from fstk.stages.intake import copy_groups

        files = [SimpleNamespace(name=f["name"], size=int(f.get("size") or 0))
                 for f in (getattr(entry, "selected_files", None) or [])]
        if not files:
            return None
        ep, sources = entry.episode_id, {}
        ws = self.workspace(ep)
        files = self._of_one_pressing(files, ws.store.load() if ws.store.exists() else None)
        if not base and ws.store.exists():
            sources = ws.store.load().doc.get("sources") or {}
        folder = self.profile.episode_downloads(ep, {**sources, "downloads_base": base} if base else sources)
        try:
            have = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file()} if folder.is_dir() else {}
        except OSError:
            have = {}
        groups = copy_groups(files)
        here = sorted(lab for lab, fs in groups.items()
                      if any(f.name.casefold().endswith(".tbc") and have.get(f.name) for f in fs))
        others = sorted((lab for lab in groups if lab not in here), key=lambda lab: -sum(f.size for f in groups[lab]))
        want = {*here, *others[: max(0, count - len(here))]}
        kept = {f.name for lab in want for f in groups[lab]}
        grouped = {f.name for fs in groups.values() for f in fs}
        need = [f for f in files if f.name in kept or f.name not in grouped or f.name.casefold().endswith(".tbc.json")]
        return {"here": here, "finished": "download-manifest.csv" in have,
                "bytes": sum(max(0, f.size - have.get(f.name, 0)) for f in need)}

    def download_parent(self, episode: str | EpisodeId) -> str:
        """The folder an episode in the list keeps its capture folder in ("" when it has none)."""
        try:
            m = self.workspace(episode).store.load()
            return str(self.profile.episode_downloads(m.episode, m.doc.get("sources") or {}).parent)
        except (FstkError, OSError, ValueError):
            return ""

    @staticmethod
    def _of_one_pressing(files: list, m) -> list:
        """``files`` (with a ``name``) without the captures of the pressings this episode does not use (ADR 0027)."""
        from fstk.stages.intake import one_pressing

        return one_pressing(files, m if m is not None else SimpleNamespace(get=lambda key: None))[0]

    def _files_shown(self, folder: Path) -> dict[str, int] | None:
        """``seen.files_in`` for showing: the window does not wait for a slow drive (name → size, None: no folder)."""
        from fstk.ui.seen import files_in

        return self.seen.get(("files", str(folder)), lambda: files_in(folder), None, same=lambda v: sorted(v or ()))

    def _copies_on_disk(self, m, *, showing: bool = False) -> list[str]:
        """Capture labels whose TBC is in the episode's download folder, whole or in part (the pressing it uses)."""
        from fstk.stages.intake import copy_label

        try:
            folder = self.profile.episode_downloads(m.episode, m.doc.get("sources") or {})
        except Exception:                               # no download folder for this kind of project
            return []
        from fstk.ui.seen import files_in

        files = (self._files_shown(folder) if showing else files_in(folder)) or {}
        here = [folder / name for name, size in files.items() if name.casefold().endswith(".tbc") and size > 0]
        return sorted({copy_label(p.name) for p in self._of_one_pressing(here, m) if copy_label(p.name)})

    def _copies_bound(self, m, catalog_bytes: int) -> int:
        """The catalog download size cut to the episode's copy count (every sidecar + its count of the largest
        copies); the full size when it uses every copy or the catalog lists no files."""
        from fstk.stages.intake import bound_bytes
        from fstk.workspace import copies

        count = copies.episode_count(m)
        if count is None:
            return catalog_bytes
        try:
            ep = m.episode
            entry = self.catalog().find(ep.series, ep.season, ep.number)
        except Exception:                                   # the catalog is navigation; the full size is safe
            return catalog_bytes
        listed = [SimpleNamespace(name=f["name"], size=int(f.get("size") or 0))
                  for f in (getattr(entry, "selected_files", None) or [])]
        files = [(f.name, f.size) for f in self._of_one_pressing(listed, m)]
        return min(catalog_bytes, bound_bytes(files, count)) if files else catalog_bytes

    def _count_for_captures_here(self, m, here: list[str], *, showing: bool = False) -> int:
        """The count for a project that finds captures already in its folder and has none recorded: those captures.
        More only when they are an unfinished Archive download: then the app's default. (Minty 2026-12-21: S01E19's
        6 of 12 captures were finished by another machine; with no count the app asked for the other 6 too.)"""
        from fstk.ui.seen import files_in
        from fstk.workspace import copies

        sources = m.doc.get("sources") or {}
        folder = self.profile.episode_downloads(m.episode, sources)
        files = (self._files_shown(folder) if showing else files_in(folder)) or {}
        if sources.get("downloads_override") or "download-manifest.csv" in files:
            return len(here)
        in_item = len((sources.get("catalog") or {}).get("capture_labels") or []) or copies.MAX_COPIES
        return max(len(here), min(copies.profile_default(self.app_prefs()), in_item))

    def set_downloads_base(self, episode: str | EpisodeId, base: str | Path, *, actor: str = "operator") -> bool:
        """Point an episode already in the list at another download folder (the picker's "Change folder…"). Refused
        while it runs, and when its captures are in the present folder but not in the new one: they would be
        downloaded again. True when the folder changed."""
        from fstk.workspace import copies
        from fstk.workspace.removal import running_jobs

        ws = self.workspace(episode)
        m = ws.store.load()
        sources = dict(m.doc.get("sources") or {})
        if not sources.get("archive_item"):
            raise FstkError(f"{episode} uses your own captures, not a download from the Internet Archive")
        now = self.profile.episode_downloads(m.episode, sources)
        sources.pop("downloads_override", None)
        sources["downloads_base"] = str(base)
        new = self.profile.episode_downloads(m.episode, sources)
        if new == now:
            return False
        if running_jobs(self.profile, m.episode):
            raise FstkError(f"{episode} is running; stop it before changing its download folder")
        here = self._copies_on_disk(m)
        after = m.copy()
        after.doc["sources"] = sources
        gone = sorted(set(here) - set(self._copies_on_disk(after)))
        if gone or (copies.in_use(m) and not here and not new.is_dir()):
            raise FstkError(f"{episode}'s captures ({', '.join(gone) or 'in use'}) are in {now}, not in {new}. "
                            "Move that folder there first, or they would be downloaded again.")
        with ws.store.transaction(by=actor, reason=f"download folder changed to {new}", stage="intake") as mm:
            mm.set_sources(sources)
        return True

    def record_copies_choice(self, episode: str | EpisodeId, *, actor: str = "app") -> int | None:
        """A new intake starts: an episode without a copy count takes the app's default (ADR 0021), or the captures
        already in its folder. One whose captures are inventoried (from before the count existed) is left unset: it
        keeps every copy."""
        from fstk.workspace import copies

        ws = self.workspace(episode)
        m = ws.store.load()
        if copies.episode_count(m) is not None:
            return copies.episode_count(m)
        if copies.in_use(m):
            return None
        here = self._copies_on_disk(m)
        if here:
            n, why = self._count_for_captures_here(m, here), f"{len(here)} already in the capture folder"
            if n > copies.MAX_COPIES:
                return None
        else:
            n, why = copies.profile_default(self.app_prefs()), "the app's default now"
        with ws.store.transaction(by=actor, reason=f"intake started: {n} captures ({why})") as mm:
            mm.set("mode.copies", n, by=actor,
                   note=f"{len(here)} captures were already in the folder when intake started" if here else
                   "taken from the app's captures setting when intake started")
        return n

    def copies_status(self, episode: str | EpisodeId, *, showing: bool = False) -> dict[str, Any]:
        """What the copies controls show for an episode: its count (None = every copy), the lowest count it may be
        given (copies already downloaded or used: a count is only raised once copies are here), how many copies the
        item has, and the ranking's prediction for each count when the sidecars have been read."""
        from fstk.workspace import copies

        ws = self.workspace(episode)
        m = ws.store.load()
        used, here = copies.in_use(m), self._copies_on_disk(m, showing=showing)
        count = copies.episode_count(m)
        report = copies.read_report(self.profile.root("reports", ws.episode) / "copy-ranking.json")
        in_item = len((m.doc["sources"].get("catalog") or {}).get("capture_labels") or []) or None
        listed = [SimpleNamespace(name=n) for n in self._item_captures(ws.episode)]
        if listed:                                      # the live list: only the pressing it uses counts (ADR 0027)
            in_item = len(self._of_one_pressing(listed, m))
        if report:
            in_item = len(report.get("copies") or []) or in_item
        started = bool(used or here)
        current = (count if count is not None else max(used, len(here)) if used else
                   self._count_for_captures_here(m, here, showing=showing) if here else None)
        floor = max(used, len(here), count or 0) if started else 1
        return {"count": count, "current": current, "default": copies.profile_default(self.app_prefs()),
                "in_use": used, "on_disk": here, "in_item": in_item, "minimum": max(1, floor),
                "started": started, "curve": (report or {}).get("curve") or [],
                "chosen": (report or {}).get("chosen") or [], "ranking": report}

    # ---------------------------------------------------------------- pressings (ADR 0027)
    def _item_captures(self, ep: EpisodeId) -> list[str]:
        """The TBC names of every capture its Archive item holds, as last read from the Archive ([]: not read)."""
        from fstk.core.fsio import read_json
        from fstk.workspace.pressing import ITEM_FILE

        path = self.profile.root("reports", ep) / ITEM_FILE
        with contextlib.suppress(OSError, ValueError, FstkError):
            if path.is_file():
                return [str(n) for n in read_json(path).get("files") or []]
        return []

    def read_item_captures(self, episode: str | EpisodeId) -> list[str]:
        """Read the Archive's own list of the episode's captures (a network request; not on the window's thread)."""
        from fstk.catalog import readystack
        from fstk.core.fsio import atomic_write_json
        from fstk.tools.archive_http import ArchiveClient
        from fstk.workspace.pressing import ITEM_FILE

        ws = self.workspace(episode)
        item = (ws.store.load().doc.get("sources") or {}).get("archive_item")
        if not item:
            return []
        names = sorted(f.name for f in readystack.selection(ArchiveClient(), item, ws.episode).files if f.is_tbc)
        folder = self.profile.root("reports", ws.episode)
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_json(folder / ITEM_FILE, {"schema": "fstk-archive-captures-v1", "identifier": item,
                                               "files": names})
        return names

    def pressing_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """What the Pressing window shows: every capture known (in the episode's folder or in its Archive item) with
        its language and whether its file name says so, the captures by language, the language in use, and whether
        the captures already listed for the episode are of another one (``redo``)."""
        from fstk.workspace import pressing

        ws = self.workspace(episode)
        m = ws.store.load()
        chosen, marks = pressing.choice(m)
        here: list[str] = []
        with contextlib.suppress(OSError, FstkError, ValueError):
            folder = self.profile.episode_downloads(m.episode, m.doc.get("sources") or {})
            here = [p.name for p in folder.iterdir() if p.name.casefold().endswith(".tbc")] if folder.is_dir() else []
        archive = bool((m.doc.get("sources") or {}).get("archive_item"))
        listed = self._item_captures(ws.episode)
        if not listed and archive:                       # not read from the Archive yet: the catalog's older list
            with contextlib.suppress(Exception):
                entry = self.catalog().find(ws.episode.series, ws.episode.season, ws.episode.number)
                listed = [f["name"] for f in entry.selected_files if f["name"].casefold().endswith(".tbc")]
        names = {pressing.stem(n).casefold(): pressing.stem(n) + ".tbc" for n in [*listed, *here]}
        on_disk = {pressing.stem(n).casefold() for n in here}
        rows = [{"stem": pressing.stem(n), "label": pressing.label_of(n) or pressing.stem(n),
                 "language": pressing.language_of(n, marks), "named": pressing.named_language(n) is not None,
                 "here": key in on_disk} for key, n in sorted(names.items())]
        used = [c["files"]["tbc"]["name"] for c in (m.doc.get("sources") or {}).get("captures") or []
                if (c.get("files") or {}).get("tbc")]
        language = pressing.in_use(names.values(), chosen, marks)
        return {"captures": rows, "language": language, "chosen": chosen, "marks": marks,
                "counts": {code: len(v) for code, v in pressing.groups(names.values(), marks).items()},
                "archive": archive, "read": bool(self._item_captures(ws.episode)),
                "redo": any(pressing.language_of(n, marks) != language for n in used), "used": bool(used)}

    def set_pressing(self, episode: str | EpisodeId, language: str, marks: dict[str, str] | None = None, *,
                     actor: str) -> bool:
        """Use the captures of the pressing in ``language``; ``marks``: the person's corrections of single captures
        ({file name: language}). Refused while the episode runs. True when something changed."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.workspace import pressing

        if language not in pressing.LANGUAGES or any(v not in pressing.LANGUAGES for v in (marks or {}).values()):
            raise FstkError(f"unknown language {language!r}")
        ws = self.workspace(episode)
        m = ws.store.load()
        now, now_marks = pressing.choice(m)
        view = self.pressing_view(episode)
        # a correction that says what the file name already says is none
        marks = {s: v for s, v in (marks if marks is not None else now_marks).items()
                 if v != pressing.language_of(s + ".tbc")}
        found = pressing.groups([c["stem"] + ".tbc" for c in view["captures"]], marks)
        if found and language not in found:
            raise FstkError(f"{ws.episode} has no {pressing.name_of(language)} capture")
        if (now, now_marks) == (language, marks):
            return False
        item = self.queue_item(ws.episode)              # waiting in the queue is no obstacle: it starts with this
        blocked = self.run_blocker(episode) if item is None or item.status == "running" else ""
        if blocked:
            raise FstkError(f"The pressing cannot be changed while the episode runs. {blocked}")
        with ws.store.transaction(by=actor, reason=f"pressing: {pressing.name_of(language)}") as mm:
            mm.set(pressing.FIELD, language, by=actor, note="picked in the Pressing window")
            if marks or now_marks:
                mm.set(pressing.MARKS, marks, by=actor, note="languages set by hand")
        folder = self.profile.root("reports", ws.episode)
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_json(folder / pressing.CHOICE_FILE, {"schema": "fstk-pressing-choice-v1", "language": language,
                                                          "marks": marks, "by": actor, "utc": utc_now_iso()})
        return True

    def restart_for_pressing(self, episode: str | EpisodeId, *, actor: str) -> Path:
        """Prepare the episode again from its captures: the last intake restarts at its first step (the download,
        which fetches only what is missing; else the capture list), or a new one is planned when there is none."""
        for job in reversed(self.jobs(episode)):                # named by their time: the newest first
            plan = self.job_plan(episode, job) or {}
            steps = {s.get("stage"): s["id"] for s in plan.get("steps") or []}
            first = steps.get("archive-download") or steps.get("capture-inventory")
            if job.startswith("intake-") and first:
                with contextlib.suppress(FstkError):
                    return self.restart_from(episode, job, first, actor)[0]
        return self.write_intake_plan(episode)

    def set_copies(self, episode: str | EpisodeId, n: int, *, actor: str = "operator") -> bool:
        """Give an episode its copy count. Before anything is downloaded any count from 1 to 12; after that it can
        only be raised (copies already here are never dropped). True when the count changed."""
        from fstk.workspace import copies

        try:
            n = copies.check_count(n)
        except ValueError as exc:
            raise FstkError(str(exc)) from None
        st = self.copies_status(episode)
        if n < st["minimum"]:
            raise FstkError(f"{episode} already has {st['minimum']} captures downloaded or in use; the count can only "
                            f"be raised (to {st['minimum']}-{copies.MAX_COPIES})")
        if st["count"] == n:
            return False
        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason=f"captures: {n}") as mm:
            mm.set("mode.copies", n, by=actor,
                   note="raised: more captures are downloaded and stacked" if st["started"] else "chosen before download")
        return True

    def write_delivery_plan(self, episode: str | EpisodeId) -> Path:
        """Everything after intake (``workflow.plans.delivery_plan``)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.workflow.plans import delivery_plan
        from fstk.workspace.dvd import approve_no_dvd

        self.localize_adopted(episode)
        ws = self.workspace(episode)
        approve_no_dvd(ws.store, "app")      # an episode marked "no DVD" before CP185 lacked the route's approval
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        resume = self.resumable_job(episode, plan)
        if resume is not None:
            return resume
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def programme_start_needed(self, episode: str | EpisodeId) -> bool:
        """The person can choose where this project's program starts (no DVD; for Star Trek it is asked only when
        the opening pack and the fade-up rule find no start)."""
        from fstk.stages.programme_start import offers_choice

        ws = self.workspace(episode)
        return offers_choice(ws.episode, ws.store.load())

    def letterbox_offered(self, episode: str | EpisodeId) -> bool:
        """The letterbox crop is offered: not Star Trek, no DVD."""
        from fstk.stages.programme_start import needs_choice

        ws = self.workspace(episode)
        return needs_choice(ws.episode, ws.store.load())

    def programme_start_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """What the "Where does the program start?" window shows: the thumbnails (``[{second, master_frame,
        path}]``, empty until the step has made them) and the choice on record (or None)."""
        from fstk.stages.programme_start import INDEX, THUMB_DIR

        ws = self.workspace(episode)
        folder = self.profile.root("evidence", ws.episode) / THUMB_DIR
        thumbs: list[dict[str, Any]] = []
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads((folder / INDEX).read_text(encoding="utf-8"))
            thumbs = [{**row, "path": str(folder / row["file"])} for row in doc.get("thumbs", [])
                      if (folder / row["file"]).is_file()]
        from fstk.workspace.sides import starts_at_a_side_change

        m = ws.store.load()
        return {"thumbs": thumbs, "chosen": m.get("video.programme_start", None),
                "later_side": starts_at_a_side_change(m)}

    def write_programme_start_plan(self, episode: str | EpisodeId, start: str | int | None) -> Path:
        """The delivery plan with the person's program start on its ``programme-start`` step: it records the choice
        and carries on with the delivery (finished steps of earlier delivery jobs are kept). ``start`` None: no
        choice, the step runs as planned (makes the thumbnails, or for Star Trek finds the start by its own rule),
        so the person is never shown an empty window."""
        from fstk.core.fsio import atomic_write_json
        from fstk.stages.programme_start import parse_start
        from fstk.workflow.engine import validate_plan
        from fstk.workflow.plans import delivery_plan

        start = None if start is None else parse_start(start)
        self.localize_adopted(episode)
        ws = self.workspace(episode)
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        steps = [s for s in plan["steps"] if s["stage"] == "programme-start"]
        if not steps:
            raise FstkError(f"{ws.episode}: its program start is not chosen by hand (Star Trek, or a DVD finds it)")
        from fstk.core.timeutil import utc_now_iso

        steps[0]["params"] = {} if start is None else {"start": start, "chosen_utc": utc_now_iso()}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def sound_choice_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """What the sound choice offers: ``available`` (digital/analogue), the analogue capture, the choice on record."""
        from fstk.stages.soundtracks import captures_with_analogue, has_digital, needs_sound_step

        m = self.workspace(episode).store.load()
        available = (["digital"] if has_digital(m) else []) + (["analogue"] if captures_with_analogue(m) else [])
        return {"offered": needs_sound_step(m.episode, m), "available": available,
                "chosen": m.get("audio.sound_tracks", None)}

    def write_sound_plan(self, episode: str | EpisodeId, choice: str) -> Path:
        """The delivery plan with the person's sound choice (digital, analogue or all) on its ``sound`` step."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.stages.soundtracks import parse_choice
        from fstk.workflow.engine import validate_plan
        from fstk.workflow.plans import delivery_plan

        choice = parse_choice(choice)
        self.localize_adopted(episode)
        ws = self.workspace(episode)
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        steps = [s for s in plan["steps"] if s["stage"] == "sound-tracks"]
        if not steps:
            raise FstkError(f"{ws.episode}: there is no sound to choose (one kind of sound, or a DVD episode)")
        steps[0]["params"] = {"choice": choice, "chosen_utc": utc_now_iso()}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def programme_end_needed(self, episode: str | EpisodeId) -> bool:
        """A side that another side follows: the person chooses where it ends (ADR 0017)."""
        from fstk.stages.programme_end import needs_end_choice

        ws = self.workspace(episode)
        return needs_end_choice(ws.episode, ws.store.load())

    def programme_end_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """The side's last-two-minutes thumbnails (``[{second, master_frame, before_end_s, path}]``) and the choice."""
        from fstk.stages.programme_end import INDEX, THUMB_DIR

        ws = self.workspace(episode)
        folder = self.profile.root("evidence", ws.episode) / THUMB_DIR
        thumbs: list[dict[str, Any]] = []
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads((folder / INDEX).read_text(encoding="utf-8"))
            thumbs = [{**row, "path": str(folder / row["file"])} for row in doc.get("thumbs", [])
                      if (folder / row["file"]).is_file()]
        return {"thumbs": thumbs, "chosen": ws.store.load().get("video.programme_end", None)}

    def write_programme_end_plan(self, episode: str | EpisodeId, end: str | int | None) -> Path:
        """The delivery plan with the person's side end on its ``programme-end`` step (None: no choice, the step makes
        its thumbnails first)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.stages.programme_end import parse_end
        from fstk.workflow.engine import validate_plan
        from fstk.workflow.plans import delivery_plan

        end = None if end is None else parse_end(end)
        self.localize_adopted(episode)
        ws = self.workspace(episode)
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        steps = [s for s in plan["steps"] if s["stage"] == "programme-end"]
        if not steps:
            raise FstkError(f"{ws.episode}: no other side follows this one")
        steps[0]["params"] = {} if end is None else {"end": end, "chosen_utc": utc_now_iso()}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def rf_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """A project of raw RF captures (ADR 0019): its folder, files and sizes, the video system (recorded, or what
        the names say), and whether every capture is decoded."""
        from fstk.stages.rfdecode import decoded, is_rf_project, rf_files, system_from_names

        m = self.workspace(episode).store.load()
        if not is_rf_project(m):
            return {"rf": False}
        folder = Path(m.doc["sources"]["rf_folder"])
        files = [(p.name, p.stat().st_size) for p in rf_files(folder)] if folder.is_dir() else []
        return {"rf": True, "folder": str(folder), "files": files, "bytes": sum(b for _, b in files),
                "system": m.get("mode.rf_system"), "named": system_from_names([n for n, _ in files]),
                "decoded": decoded(m), "kept": bool((m.doc["sources"].get("rf") or {}).get("kept_by")),
                "ac3": m.get("mode.rf_ac3") is True}

    def set_rf_ac3(self, episode: str | EpisodeId, on: bool, *, actor: str) -> None:
        """NTSC raw RF: decode the disc's Dolby Digital (AC-3) too, as the 5.1 track. On after a decode, the next
        intake decodes the RF again with it."""
        ws = self.workspace(episode)
        m = ws.store.load()
        if on and m.get("mode.rf_system") == "PAL":
            raise FstkError("Dolby Digital (AC-3) RF is on NTSC discs only")
        with ws.store.transaction(by=actor, reason=f"Dolby Digital (AC-3) {'on' if on else 'off'}") as m:
            m.set("mode.rf_ac3", bool(on), by=actor, note="Episode › Dolby Digital (AC-3) on this disc")

    def ac3_readiness(self) -> tuple[str, str]:
        """(what turning AC-3 on means for this machine's tools, banner tone): ready; the two AC-3 programs will be
        fetched by the intake; or what to install first (owner 2026-12-21)."""
        from fstk.config.profile import current_os
        from fstk.install import ac3tools
        from fstk.install.providers import guidance

        system = current_os()
        have = {n: ac3tools.resolve(self.profile, n, system) for n in ("sox", "ldac3demodulate", "ldac3decode")}
        notes, tone = [], "info"
        if not have["sox"]:
            notes.append(guidance("sox", system))
            tone = "warn"
        if not (have["ldac3demodulate"] and have["ldac3decode"]):
            bundle = ac3tools.bundle_for(system)
            if bundle is not None:
                notes.append(f"ld-decode's AC-3 tools ({bundle.size / 1e6:.0f} MB) are downloaded by the intake the "
                             "first time.")
            else:
                notes.append(ac3tools.unavailable_reason(system))
                tone = "warn"
        return " ".join(notes), tone

    def keep_rf_captures(self, episode: str | EpisodeId, *, actor: str) -> None:
        """The person keeps the decoded RF captures: the app stops offering to delete them (the menu item stays)."""
        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason="decoded RF captures kept") as m:
            sources = dict(m.doc.get("sources") or {})
            sources["rf"] = {**(sources.get("rf") or {}), "kept_by": actor}
            m.set_sources(sources)

    def set_rf_system(self, episode: str | EpisodeId, system: str, *, actor: str) -> None:
        if system not in ("NTSC", "PAL"):
            raise FstkError(f"the video system is NTSC or PAL, not {system!r}")
        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason=f"RF captures are {system}") as m:
            m.set("mode.rf_system", system, by=actor, note="the person's answer (Episode › Video system…)")

    def delete_rf_captures(self, episode: str | EpisodeId, *, actor: str) -> tuple[list[str], int]:
        """Delete the project's raw RF captures once every one is decoded (the person asked, in the app); returns the
        names and the bytes freed. Refused while any is not decoded."""
        from fstk.stages.rfdecode import decoded, rf_files

        ws = self.workspace(episode)
        m = ws.store.load()
        if not decoded(m):
            raise FstkError("the RF captures are not all decoded yet: they are kept")
        folder = Path(m.doc["sources"]["rf_folder"])
        names, freed = [], 0
        for p in rf_files(folder):
            size = p.stat().st_size
            p.unlink()
            names.append(p.name)
            freed += size
        with ws.store.transaction(by=actor, reason=f"deleted {len(names)} decoded RF capture(s)") as m:
            sources = dict(m.doc.get("sources") or {})
            sources["rf"] = {**(sources.get("rf") or {}), "deleted": names, "deleted_by": actor,
                             "deleted_bytes": freed}
            m.set_sources(sources)
        LOG_SETTINGS.info("rf-deleted episode=%s files=%d bytes=%d by=%s", ws.episode, len(names), freed, actor)
        return names, freed

    def letterbox_crop(self, episode: str | EpisodeId) -> bool:
        return self.workspace(episode).store.load().get("mode.letterbox_crop") is True

    def set_letterbox_crop(self, episode: str | EpisodeId, on: bool, *, actor: str) -> None:
        """Cut (or keep) the letterbox bars: recorded, and written to the file video-quality reads, so the next
        delivery measures the picture again (and everything after it is redone)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.stages.quality import LETTERBOX_FILE

        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason="letterbox bars " + ("cut" if on else "kept")) as m:
            m.set("mode.letterbox_crop", bool(on), by=actor, note="Episode › Crop the letterbox bars")
        folder = self.profile.root("reports", ws.episode)
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_json(folder / LETTERBOX_FILE, {"schema": "fstk-letterbox-choice-v1", "crop": bool(on),
                                                    "by": actor, "utc": utc_now_iso()})

    def convert_470m_offered(self, episode: str | EpisodeId) -> bool:
        """The BT.470M → BT.709 conversion is offered: Deep Space Nine and Voyager (ADR 0026)."""
        return convert470m.offered(EpisodeId.parse(str(episode)))

    def convert_470m(self, episode: str | EpisodeId) -> bool:
        ws = self.workspace(episode)
        return convert470m.wanted(self.profile, ws.episode, ws.store.load())

    def set_convert_470m(self, episode: str | EpisodeId, on: bool, *, actor: str) -> bool:
        """Turn the conversion on or off: recorded, and written beside the reports, where the final encode finds
        that it is out of date (only the encode and the steps after it run again). The other part of a linked pair
        gets the same choice: the two are joined into one file. True when it changed."""
        from fstk.workspace.episodes import partner_of

        changed = self._set_convert_470m_one(episode, on, actor=actor)
        partner = partner_of(self.workspace(episode).store.load())
        if partner is not None and self.workspace(partner).store.exists():
            changed = self._set_convert_470m_one(partner, on, actor=actor) or changed
        return changed

    def convert_470m_needs(self, episode: str | EpisodeId) -> str:
        """What the color choice still needs from the person: "prepare" (the captures are not prepared yet),
        "running" (work on this episode runs or waits now), "make" (nothing encoded yet), "remake" (the encoded
        picture was made with the other choice) or "" (the encoded picture already matches)."""
        from fstk.core.fsio import read_json

        ws = self.workspace(episode)
        chosen = self.convert_470m(episode)
        made = None
        with contextlib.suppress(OSError, ValueError):
            made = bool(read_json(self.profile.root("reports", ws.episode) / "encode-final.json").get("convert_470m"))
        if made is not None and ws.store.load().artifact("padfixed_video") is None:
            made = None                                      # a report of an encode that did not finish
        if not self.intake_done(episode):
            return "prepare"
        if self.run_blocker(episode):
            return "running"
        if made is None:
            return "make"
        return "" if made == chosen else "remake"

    def _set_convert_470m_one(self, episode: str | EpisodeId, on: bool, *, actor: str) -> bool:
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso

        ws = self.workspace(episode)
        if not convert470m.offered(ws.episode):
            raise FstkError(f"{ws.episode}: the BT.470M → BT.709 conversion is for Deep Space Nine and Voyager")
        if convert470m.wanted(self.profile, ws.episode, ws.store.load()) == bool(on):
            return False
        with ws.store.transaction(by=actor, reason="BT.470M → BT.709 conversion " + ("on" if on else "off")) as m:
            m.set("mode.convert_470m", bool(on), by=actor, note="BT.470M → BT.709 colorspace")
        folder = self.profile.root("reports", ws.episode)
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_json(folder / convert470m.CHOICE_FILE,
                          {"schema": "fstk-color-470m-choice-v1", "convert": bool(on), "by": actor,
                           "utc": utc_now_iso()})
        return True

    def splits_needed(self, episode: str | EpisodeId) -> bool:
        """Several episodes on this side: the person keeps or picks where each starts (ADR 0018)."""
        from fstk.stages.splits import needs_splits

        ws = self.workspace(episode)
        return needs_splits(ws.episode, ws.store.load())

    def splits_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """The suggested episode starts with the thumbnails around each (``changes``: [{change, suggested,
        suggested_s, thumbs: [{master_frame, seconds, path}]}]), the episode count and the choice on record."""
        from fstk.stages.splits import INDEX, THUMB_DIR, episodes_on_side

        ws = self.workspace(episode)
        folder = self.profile.root("evidence", ws.episode) / THUMB_DIR
        changes: list[dict[str, Any]] = []
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads((folder / INDEX).read_text(encoding="utf-8"))
            changes = [{**c, "thumbs": [{**t, "path": str(folder / t["file"])} for t in c["thumbs"]
                                        if (folder / t["file"]).is_file()]} for c in doc.get("changes", [])]
        m = ws.store.load()
        return {"episodes": episodes_on_side(m), "changes": changes, "chosen": m.get("video.splits", None)}

    def write_splits_plan(self, episode: str | EpisodeId, *, points: list[int] | None = None, accept: bool = False,
                          near: list[float] | None = None) -> Path:
        """The delivery plan with the person's episode starts (master frames), "keep the suggested points", or times
        to look near, on its ``episode-splits`` step."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.workflow.engine import validate_plan
        from fstk.workflow.plans import delivery_plan

        self.localize_adopted(episode)
        ws = self.workspace(episode)
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        steps = [s for s in plan["steps"] if s["stage"] == "episode-splits"]
        if not steps:
            raise FstkError(f"{ws.episode}: one episode on this side, nothing to split")
        params: dict[str, Any] = {"chosen_utc": utc_now_iso()}
        if points is not None:
            params["points"] = [int(p) for p in points]
        elif accept:
            params["accept"] = True
        if near:
            params["near"] = [float(t) for t in near]
        steps[0]["params"] = params
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def picture_choice_view(self, episode: str | EpisodeId) -> dict[str, Any]:
        """What the picture choice offers (ADR 0016): whether the project has the step, the choice on record, the
        recommendation and why (from the cadence report, when it exists), and each choice's rate label."""
        from fstk.media.rates import PICTURES, rates_for
        from fstk.stages.picture import needs_picture_step, recommendation

        ws = self.workspace(episode)
        m = ws.store.load()
        cadence = None
        if m.artifact("cadence_summary"):
            p = self.profile.root("reports", ws.episode) / m.artifact("cadence_summary")["name"]
            with contextlib.suppress(OSError, ValueError):
                cadence = json.loads(p.read_text(encoding="utf-8"))
        system = m.get("video.system")
        recommended, ask, why = recommendation(system, cadence) if cadence else ("film", False, "")
        return {"offered": needs_picture_step(m.episode, m), "chosen": m.get("mode.picture"),
                "recommended": recommended, "ask": ask, "why": why, "system": system or "NTSC",
                "labels": {p: rates_for(system, p).label for p in PICTURES}}

    def write_picture_plan(self, episode: str | EpisodeId, choice: str) -> Path:
        """The delivery plan with the person's picture choice (film, video or interlaced) on its ``picture`` step."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso
        from fstk.stages.picture import parse_choice
        from fstk.workflow.engine import validate_plan
        from fstk.workflow.plans import delivery_plan

        choice = parse_choice(choice)
        self.localize_adopted(episode)
        ws = self.workspace(episode)
        plan = delivery_plan(ws.store.load(), dropouts_every_episode=self.dropouts_every_episode())
        steps = [s for s in plan["steps"] if s["stage"] == "picture"]
        if not steps:
            raise FstkError(f"{ws.episode}: its picture is NTSC film (Star Trek, or the DVD route)")
        steps[0]["params"] = {"choice": choice, "chosen_utc": utc_now_iso()}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def resumable_job(self, episode: str | EpisodeId, plan: dict[str, Any]) -> Path | None:
        """The saved plan of an unfinished job with exactly these steps, to resume instead of starting over.

        PC-A 2026-11-23: after a failed delivery, Run to delivery made a new job, which re-checked the finished
        stack master (a 48-minute decode-count over the network) and redid every finished step. Resuming keeps them:
        the engine re-verifies their files by fingerprint. Of several candidates the one furthest along wins (then
        the newest); jobs that are finished, or running in another window, are never picked."""
        from fstk.workflow.engine import without_sound_choice

        delivery = plan["job"].startswith("delivery")

        def shape(steps) -> str:                               # disk estimates move as measurements arrive
            steps = without_sound_choice(steps or []) if delivery else steps
            return json.dumps([{**st, "params": {k: v for k, v in (st.get("params") or {}).items()
                                                 if k not in ("planned_gib", "estimate_basis")}}
                               for st in steps or []], sort_keys=True)

        want = shape(plan["steps"])
        prefix = plan["job"].rsplit("-", 1)[0]               # e.g. "delivery-ds9-s01e20"
        best: tuple[int, str, Path, set] | None = None
        finished: dict[str, int] = {}  # finished jobs of this kind and their passed steps (carry-over donors)
        for job in self.jobs(episode):
            if not job.startswith(prefix + "-"):
                continue
            try:
                steps = self.job_state(episode, job).get("steps", {})
            except (OSError, ValueError, FstkError):
                continue
            done = sum(1 for st in steps.values() if st.get("status") == "passed")
            if steps and done == len(steps):
                finished[job] = done
            saved = self.job_plan(episode, job)
            if saved is None or shape(saved.get("steps")) != want:
                continue
            if done == len(steps) or self.job_runner(episode, job):
                continue
            donors = {st.get("carried_from") for st in steps.values()} - {None}
            key = (done, job, self.job_plan_path(episode, job), donors)
            if best is None or key[:2] > best[:2]:
                best = key
        if best is not None and any(finished.get(d, 0) > best[0] for d in best[3]):
            # a finished job has more done than the unfinished one: a new job takes its steps over instead (CP161,
            # Flex 2026-12-08: a half-run job that had re-run retime was resumed, so remux, QC and the encode ran
            # again, when a new job could carry all fifteen finished steps over and only join the parts)
            return None
        return best[2] if best else None

    @classmethod
    def load(cls, path: str | Path | None = None) -> Services:
        return cls(Profile.load(path))

    def workspace(self, episode: str | EpisodeId) -> EpisodeWorkspace:
        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(episode)
        return EpisodeWorkspace(self.profile, ep)

    # ---------------------------------------------------------------- DVD reference
    def dvd_status(self, episode: str | EpisodeId) -> dict:
        """``{"state": "set"|"none"|"unset", "path": ...}`` for the episode's DVD reference."""
        from fstk.workspace.dvd import dvd_status

        return dvd_status(self.workspace(episode).store.load())

    def dvd_size(self, path: str) -> int | None:
        """The DVD file's size for showing: -1 = it cannot be reached, None = its drive has not answered yet."""
        def look() -> int:
            try:
                return Path(path).stat().st_size
            except OSError:
                return -1
        return self.seen.get(("dvd-size", str(path)), look, None)

    def dvd_search(self, episode: str | EpisodeId, folder: str | Path | None = None, *,
                   any_video: bool = False, **walk) -> list[Path]:
        """Candidate DVD files: named with the episode code under ``folder`` (default: the profile's dvd_root).
        ``walk``: ``find_dvd``'s time limit, cancel and progress (the DVD window searches in the background)."""
        from fstk.workspace.dvd import SearchResult, find_dvd

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(episode)
        root = folder or (self.profile.sources or {}).get("dvd_root") or ""
        return find_dvd(Path(root), ep.code, any_video=any_video, **walk) if root else SearchResult()

    def set_dvd_root(self, folder: str | Path | None) -> bool:
        """Remember ``folder`` as the profile's DVD rips folder (what Settings → Folders edits). True if it changed."""
        from fstk.config.profile import change_sources

        return bool(change_sources(self.profile, {"dvd_root": str(folder) if folder else None}))

    def set_dvd(self, episode: str | EpisodeId, file: str | Path | None, actor: str) -> str | None:
        """Record the DVD file for this episode, or ``None`` for "no DVD (LD-only route)". For a linked pair (a special
        extended episode) the other part gets the same choice when it has none yet: the DVD carries both parts."""
        from fstk.workspace.dvd import dvd_status
        from fstk.workspace.episodes import partner_of

        store = self.workspace(episode).store
        self._record_dvd(episode, actor, file)
        partner = partner_of(store.load())
        if partner is not None:
            other = self.workspace(partner).store
            if other.exists() and dvd_status(other.load())["state"] == "unset":
                self._record_dvd(partner, actor, file)
        return dvd_status(store.load())["path"] or None

    def _record_dvd(self, episode: str | EpisodeId, actor: str, file: str | Path | None) -> None:
        """Record the choice; with "Copy the DVD into the working folder" on, start copying at once. The copy of a
        DVD no longer used goes, unless something of the episode is running (it may be reading it)."""
        from fstk.workspace.dvd import record_dvd
        from fstk.workspace.dvdcopy import drop_copy, dvd_path, record_of, use_original
        from fstk.workspace.removal import running_jobs

        ws = self.workspace(episode)
        before = record_of(ws.store.load())
        if file is None:                          # "no DVD" keeps the last file on record: the chosen one, not the copy
            use_original(ws.store, actor=actor, reason="no DVD for this episode: its copy is not used")
        record_dvd(ws.store, actor, file)
        m = ws.store.load()
        job = self.dvd_copies.get(ws.episode.canonical)
        if job is not None and (file is None or job.original != dvd_path(m)):
            job.stop.set()
        if before.get("path") and before["path"] != dvd_path(m) and not running_jobs(self.profile, ws.episode):
            drop_copy(self.profile, ws.episode, before)
        if file is not None and self.app_prefs()["dvd_copy"]:
            self.start_dvd_copy(ws.episode, actor=actor)

    # ---------------------------------------------------------------- the DVD copied into the working folder
    def start_dvd_copy(self, episode: str | EpisodeId, *, actor: str) -> DvdCopy | None:
        """Start bringing the episode's DVD into its working folder, in the background. None when there is nothing to
        copy; the copy already under way when there is one."""
        from fstk.workspace.dvdcopy import dvd_path, in_episode_folder, want

        ws = self.workspace(episode)
        now = dvd_path(ws.store.load())
        if not now or in_episode_folder(self.profile, ws.episode, now) or self.frozen_reason(ws.episode):
            return None
        key = ws.episode.canonical
        job = self.dvd_copies.get(key)
        if job is not None and job.active and job.original == now and not job.stop.is_set():
            return job
        want(ws.store, actor=actor)
        job = self.dvd_copies[key] = DvdCopy(key, now)
        threading.Thread(target=self._copy_dvd, args=(job, actor), name=f"dvd-copy-{key}", daemon=True).start()
        return job

    def _copy_dvd(self, job: DvdCopy, actor: str) -> None:
        from fstk.core.fsio import LockHeldError, exclusive_lock
        from fstk.workspace.dvdcopy import CopyStopped, bring_here, dvd_path, original_of
        from fstk.workspace.episodes import partner_of

        ws = self.workspace(job.episode)
        try:
            with self._dvd_turn:
                if job.stop.is_set():
                    raise CopyStopped("another DVD was chosen")
                job.state = "copying"
                twin = None
                with contextlib.suppress(FstkError, OSError):
                    if (partner := partner_of(ws.store.load())) is not None:
                        other = self.workspace(partner).store.load()
                        if original_of(other) == job.original != dvd_path(other):
                            twin = Path(dvd_path(other))
                with exclusive_lock(ws.state_dir / ".dvd-copy.lock", purpose="dvd-copy", break_stale=True):
                    path = bring_here(self.profile, ws.episode, ws.store, actor=actor, stopped=job.stop.is_set,
                                      progress=job.moved, twin=twin)
            job.path, job.state = str(path), "done"
        except (CopyStopped, LockHeldError) as exc:             # another window copies it, or it is not wanted now
            job.error, job.state = str(exc), "stopped"
        except Exception as exc:
            LOG_SETTINGS.warning("DVD copy of %s failed: %s", job.episode, exc, exc_info=not isinstance(exc, FstkError))
            job.error, job.state = str(exc), "failed"
        LOG_SETTINGS.info("DVD copy episode=%s state=%s from=%s %s", job.episode, job.state, job.original, job.error)

    def dvd_original(self, episode: str | EpisodeId) -> str:
        """The file the episode's DVD copy was made from; "" when it reads the DVD where it is."""
        from fstk.workspace.dvdcopy import is_copy, original_of

        m = self.workspace(episode).store.load()
        return original_of(m) if is_copy(m) else ""

    def start_due_dvd_copy(self, episode: str | EpisodeId, *, actor: str) -> None:
        """The Choose DVD window was opened with the setting on: a copy still to come starts now."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            if self.dvd_copy_due(episode):
                self.start_dvd_copy(episode, actor=actor)

    def dvd_local_copy(self, episode: str | EpisodeId) -> dict[str, str]:
        """The episode's DVD copy for the Choose DVD window: ``state`` ("" = nothing to say: the setting is off and
        there is no copy), ``path`` (where it is or goes), ``original``, ``line`` (how far, or why not)."""
        from fstk.workspace.dvdcopy import FOLDER, dvd_path, in_episode_folder, is_copy, original_of

        out = {"state": "", "path": "", "original": "", "line": ""}
        ws = self.workspace(episode)
        m = ws.store.load()
        now = dvd_path(m)
        if not now:
            return out
        if is_copy(m):
            return {**out, "state": "here", "path": now, "original": original_of(m)}
        out["path"] = str(self.profile.root("work", ws.episode) / FOLDER / Path(now).name)
        job = self.dvd_copies.get(ws.episode.canonical)
        if job is not None and job.active:
            return {**out, "state": "copying", "line": job.line()}
        if job is not None and job.state == "failed":
            return {**out, "state": "failed", "line": job.error}
        if not self.app_prefs()["dvd_copy"] or self.frozen_reason(ws.episode):
            return out
        def look() -> str:
            if in_episode_folder(self.profile, ws.episode, now):
                return "own"
            return "due" if self.dvd_copy_due(episode) else "late"
        # (shown once a second while the window is open, and it asks the DVD's drive where its folders really are)
        return {**out, "state": self.seen.get(("dvd-copy", ws.episode.canonical, now), look, "")}

    def dvd_copy_due(self, episode: str | EpisodeId) -> bool:
        """The setting is on and the episode's DVD should come into the working folder but is not here yet: chosen
        with the setting on and cut off by closing the app, or chosen before the setting was on and not read by any
        run so far (a run that began on the original keeps reading it)."""
        from fstk.workspace.dvd import dvd_status
        from fstk.workspace.dvdcopy import in_episode_folder, record_of

        if not self.app_prefs()["dvd_copy"]:
            return False
        ws = self.workspace(episode)
        if not ws.store.exists() or self.frozen_reason(ws.episode):
            return False
        m = ws.store.load()
        st = dvd_status(m)
        if st["state"] != "set" or in_episode_folder(self.profile, ws.episode, st["path"]):
            return False
        rec = record_of(m)
        if rec.get("state") == "wanted" and rec.get("original") == st["path"]:
            return True
        for job in self.jobs(ws.episode):
            with contextlib.suppress(OSError, ValueError, FstkError):
                if (self.job_state(ws.episode, job).get("steps") or {}).get("dvd-probe", {}).get("status") == "passed":
                    return False
        return True

    def dvd_wait(self, episode: str | EpisodeId) -> str:
        """Why the episode's finished-file run waits ('' when it need not): nobody has said yet which DVD it has, or its DVD
        is on its way into the working folder. A copy that failed does not hold the run: it reads the original. (The queue asks every second.)"""
        key = str(EpisodeId.parse(str(episode)))
        if self.dvd_unset(key):
            return DVD_CHOICE
        words = "waiting for its DVD to be copied into the working folder"
        job = self.dvd_copies.get(key)
        if job is not None and job.active:
            return words
        if job is not None and job.state == "failed":
            return ""
        now = time.monotonic()
        if now - self._dvd_checked.get(key, -1e9) < 10:
            return ""
        if self.dvd_copy_due(key) and self.start_dvd_copy(key, actor="app") is not None:
            return words
        self._dvd_checked[key] = now
        return ""

    def dvd_unset(self, episode: str | EpisodeId) -> bool:
        """Nobody has said which DVD the episode has, or that it has none."""
        with contextlib.suppress(FstkError, OSError, ValueError):
            return self.dvd_status(episode)["state"] == "unset"
        return False

    # ---------------------------------------------------------------- DVD opening packs
    def opening_pack_target(self, episode: str | EpisodeId) -> Path:
        """Where the Save icon on dvd-probe writes this episode's opening pack (the app's packaged packs)."""
        from fstk.media import opening_pack as packs

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(episode)
        return packs.pack_path(ep.series, ep.code)

    def save_opening_pack(self, episode: str | EpisodeId, *, force: bool = False, cancel=None) -> dict[str, Any]:
        """Make this episode's DVD opening pack from its DVD (ADR 0006): reuses dvd-alignment's DVD descriptors when
        they were made from this same file, otherwise decodes the DVD's first two minutes."""
        import numpy as np

        from fstk.media import opening_pack as packs
        from fstk.stages.alignment import _reusable

        ctx = self._ctx(episode)
        m = ctx.manifest
        if not m.artifact("dvd"):
            raise FstkError("this episode has no DVD file set")
        dvd = ctx.artifact_path("dvd", m)
        if not dvd.is_file():
            raise FstkError(f"the DVD file is not reachable: {dvd}")
        reuse = _reusable(ctx, "dvd_descriptors", dvd)
        desc = np.load(reuse, mmap_mode="r") if reuse else None
        ep = ctx.episode
        res = packs.export(ctx.tool("ffmpeg"), dvd, series=ep.series, code=ep.code, title=self.title(ep) or None,
                           descriptors=desc, out=self.opening_pack_target(ep), force=force, cancel=cancel)
        res["dvd"] = dvd
        return res

    # ---------------------------------------------------------------- browse
    def episodes(self) -> list[EpisodeId]:
        root = self.profile.data_root / "episodes"
        out = []
        if root.is_dir():
            for series_dir in sorted(p for p in root.iterdir() if p.is_dir()):
                for code_dir in sorted(p for p in series_dir.iterdir() if p.is_dir()):
                    if (code_dir / "manifest" / "manifest.json").is_file():
                        with contextlib.suppress(FstkError):
                            ep = EpisodeId.parse(f"{series_dir.name}:{code_dir.name}")
                            if not is_hidden(self.profile, ep):
                                out.append(ep)
        return out

    def manifest_rows(self, episode: str | EpisodeId, *, include_unset: bool = True) -> list[ValueRow]:
        m = self.workspace(episode).store.load()
        rows = []
        for fd in FIELDS:
            entry = m.entry(fd.key)
            if entry is None and not include_unset:
                continue
            value = entry["value"] if entry else None
            text = ("—" if entry is None else
                    value if isinstance(value, str) else json.dumps(value)[:120])
            rows.append(ValueRow(fd.key, fd.kind, text, fd.unit, (entry or {}).get("origin", ""),
                                 (entry or {}).get("by", ""), entry is not None, str((entry or {}).get("utc", "")),
                                 str((entry or {}).get("note", "") or "")))
        return rows

    def location_rows(self, episode: str | EpisodeId) -> list[ValueRow]:
        """Where this episode's files are on this machine, for the Details tab's "Locations" section: the DVD, the
        LaserDisc download folder, the working, output and data folders, and every file the pipeline has recorded
        (``paths.<name>``). The value is the path; "Set by" says where the path comes from, and a path that is not
        there on this machine says so. Derived from the same settings the stages use, so it is what a run uses."""
        from fstk.workspace.dvd import dvd_status

        ws = self.workspace(episode)
        ep = ws.episode
        m = ws.store.load()
        sources = m.doc.get("sources") or {}
        rows: list[ValueRow] = []

        def add(key: str, path, origin: str, by: str = "", *, note: str = "", kind: str = "folder") -> None:
            if path is None:
                rows.append(ValueRow(f"paths.{key}", "path", note or "—", "", origin, by, bool(note), "", ""))
                return
            p = Path(str(path))

            def look(p=p) -> bool:
                try:
                    return p.is_dir() if kind == "folder" else p.is_file()
                except OSError:
                    return False

            there = self.seen.get((kind, str(p)), look, True)       # not known yet: nothing is said to be missing
            text = str(p) + ("" if there else f"   (no such {kind} on this machine yet)" if kind == "folder"
                             else "   (not on this machine)")
            rows.append(ValueRow(f"paths.{key}", "path", text, "", origin, by, True, "", note))

        dvd = dvd_status(m)
        if dvd["state"] == "set":
            from fstk.workspace.dvdcopy import is_copy, original_of

            add("dvd", dvd["path"], "episode", "DVD reference", kind="file",
                note=f"copied from {original_of(m)}" if is_copy(m) else "")
        else:
            add("dvd", None, "episode", "DVD reference",
                note={"none": "none: LaserDisc only", "unfiled": "available, but no file recorded"}.get(
                    dvd["state"], ""))
        try:
            where = ("this episode's capture folder" if sources.get("downloads_override") else
                     "this episode's download folder" if sources.get("downloads_base") else
                     "Settings → Folders (downloads)")
            add("ld_downloads", self.profile.episode_downloads(ep, sources), "settings" if
                "Settings" in where else "episode", where)
        except (FstkError, OSError, ValueError):
            add("ld_downloads", None, "settings", "Settings → Folders (downloads)",
                note="not set: no downloads folder in Settings → Folders")
        add("working_folder", self.profile.root("work", ep).parent if not self.profile.roots.get("work")
            else self.profile.root("work", ep), "settings", "Settings → Folders (working media)")
        add("output_folder", self.profile.root("out", ep), "settings",
            "Settings → Folders (output)" if self.profile.roots.get("out") else "Settings → Folders (working media)")
        add("episode_data", ws.state_dir, "settings", "Settings → Folders (data)")
        for key, spec in sorted((m.doc.get("artifacts") or {}).items()):
            if key == "dvd" or not isinstance(spec, dict):
                continue
            try:
                path = Path(spec["path"]) if spec.get("path") else self.profile.root(spec["root"], ep) / spec["name"]
            except (FstkError, KeyError, OSError, ValueError):
                continue
            add(key, path, "fstk", "recorded by the pipeline", kind="file")
        return rows

    def title(self, episode: str | EpisodeId) -> str:
        return self.workspace(episode).store.load().title

    def jobs(self, episode: str | EpisodeId) -> list[str]:
        d = self.workspace(episode).state_dir / "plans"
        return sorted(p.name for p in d.iterdir() if (p / "state.json").is_file()) if d.is_dir() else []

    def intake_done(self, episode: str | EpisodeId) -> bool:
        """Intake has produced what delivery needs (the lined-up captures, and since ADR 0042 the combined picture): the
        main Run button offers delivery. An episode whose intake was planned without combining is done as before."""
        from fstk.workspace.capture_release import master_present

        ws = self.workspace(episode)
        m = ws.store.load()
        if not (m.is_set("stack.reference") or m.artifact("stack_master")):
            return False
        return self._intake_combined(episode) is not False or master_present(self.profile, ws.episode, m)

    def _intake_combined(self, episode: str | EpisodeId) -> bool | None:
        """The newest intake here that combines the captures has done so. None: no intake here combines them."""
        for job in reversed([j for j in self.jobs(episode) if j.startswith("intake-")]):
            with contextlib.suppress(OSError, ValueError, FstkError):
                steps = self.job_state(episode, job).get("steps") or {}
                if (st := next((st for st in steps.values() if st.get("stage") == "stack-render"), None)) is not None:
                    return st.get("status") == "passed"
        return None

    def nothing_to_prepare(self, episode: str | EpisodeId) -> str:
        """Why "Download and prepare" has nothing to do ('' = it has): the episode came here from another computer with its
        captures combined. Its captures are not here, so it would download them all again (Legion 2026-12-26, S01E03:
        454 GiB, behind another download). Somebody who wants that asks for it in the episode's own menu."""
        from fstk.workspace.capture_release import master_present
        from fstk.workspace.shared import ADOPTED_MARKER

        with contextlib.suppress(FstkError, OSError, ValueError):
            ws = self.workspace(episode)
            if (ws.state_dir / ADOPTED_MARKER).is_file() and not self._intake_combined(episode) \
                    and master_present(self.profile, ws.episode, ws.store.load()):
                return "nothing left to do: its captures came here combined"
        return ""

    def combined_here(self, episode: str | EpisodeId) -> bool:
        """Intake on this computer combined the captures, and the master is here."""
        from fstk.workspace.capture_release import master_present

        ws = self.workspace(episode)
        return bool(self._intake_combined(episode)) and master_present(self.profile, ws.episode, ws.store.load())

    def lined_up(self, episode: str | EpisodeId, just_passed: str = "") -> bool:
        """Only combining the captures is left of the newest intake here, and it has not begun. ``just_passed``: the stage
        whose end the run is announcing (it is saved a moment later)."""
        jobs = [j for j in self.jobs(episode) if j.startswith("intake-")]
        with contextlib.suppress(OSError, ValueError, FstkError):
            steps = (self.job_state(episode, jobs[-1]).get("steps") or {}).values() if jobs else ()
            combine = [st for st in steps if st.get("stage") == "stack-render"]
            return bool(combine) and combine[0].get("status") not in ("passed", "running") and all(
                st.get("status") == "passed" or st.get("stage") == just_passed for st in steps if st is not combine[0])
        return False

    def prepared(self, episode: str | EpisodeId) -> bool:
        """Every step of the newest intake here has passed."""
        jobs = [j for j in self.jobs(episode) if j.startswith("intake-")]
        with contextlib.suppress(OSError, ValueError, FstkError):
            steps = self.job_state(episode, jobs[-1]).get("steps") if jobs else None
            return bool(steps) and all(st.get("status") == "passed" for st in steps.values())
        return False

    def finish_after_prepare(self, episode: str | EpisodeId) -> tuple[list[Path], str]:
        """(the finished-file plans to queue now that ``episode`` is prepared, else why none: "" = nothing to say,
        "dvd" = the DVD choice is missing). Both parts of a two-part story are queued together, in story order, once
        both are prepared: so they can still go to a faster computer together (ADR 0038, 0042)."""
        from fstk.workspace.episodes import pair_of

        ep = EpisodeId.parse(str(episode))
        link = pair_of(self.workspace(ep).store.load())
        parts = [EpisodeId.parse(p) for p in link["parts"]] if link else [ep]
        for part in parts:
            if not self.workspace(part).store.exists() or self.frozen_reason(part):
                return [], f"{part}, the other part, is not on this computer" if part != ep else ""
            if not self.prepared(part):
                return [], f"the finished files are made once {part}, the other part, is prepared too" if part != ep else ""
        if any(self.dvd_status(p)["state"] == "unset" for p in parts):
            return [], "dvd"
        paths = []
        for part in parts:
            if self.run_blocker(part):
                continue                                          # it is in the queue already
            path = self.write_delivery_plan(part)
            if self.may_overwrite(part) and self.would_overwrite(path):
                return [], (f"{part} has finished work already, so it is not made again by itself: press "
                            "Make the finished file")
            paths.append(path)
        return paths, ""

    def decision_history(self, episode: str | EpisodeId) -> list[dict]:
        """Every review decision recorded for the episode, newest first: {"review", "decision", "actor", "utc",
        "note", "path"} (UI plan #16)."""
        out = []
        folder = Path(self.workspace(episode).approvals.directory)
        for p in folder.glob("*.json") if folder.is_dir() else ():
            with contextlib.suppress(OSError, ValueError):
                doc = json.loads(p.read_text(encoding="utf-8"))
                if isinstance(doc, dict) and doc.get("review") and doc.get("decision"):
                    out.append({"review": str(doc["review"]), "decision": str(doc["decision"]),
                                "actor": str(doc.get("actor") or ""), "utc": str(doc.get("utc") or ""),
                                "note": str(doc.get("note") or ""), "path": str(p),
                                "origin": str(doc.get("origin") or "")})
        return sorted(out, key=lambda d: d["utc"], reverse=True)

    def earlier_steps(self, plan: dict | None) -> list[dict]:
        """For a finished-file run: the steps the episode's latest Download-and-prepare run did that this run does
        not (download, the first combine and sound steps …), so the Progress tab shows the whole job in one table
        under each stage (UI plan #13). Each is {"id", "stage", "status", "took" (seconds or None), "run"
        ("Download and prepare, 16 Dec")}, in that run's plan order. [] for other runs or when nothing earlier
        is found."""
        from datetime import UTC, datetime

        from fstk.workflow.progress import _duration

        if not plan or not str(plan.get("job", "")).startswith(("delivery", "reencode")) or not plan.get("episode"):
            return []
        episode = plan["episode"]
        mine = {st["id"] for st in plan.get("steps") or []}
        intakes = []
        with contextlib.suppress(OSError, ValueError, FstkError):
            for job in self.jobs(episode):
                if job.startswith("intake"):
                    with contextlib.suppress(OSError, ValueError):
                        intakes.append((job, self.job_state(episode, job)))
        if not intakes:
            return []
        job, state = max(intakes, key=lambda js: js[0].rsplit("-", 1)[-1])
        steps = state.get("steps") or {}
        order: list[tuple[str, str]] = []
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            their_plan = json.loads((self.workspace(episode).job_dir(job) / "plan.json").read_text(encoding="utf-8"))
            order = [(st["id"], st["stage"]) for st in their_plan["steps"]]
        if not order:
            order = [(sid, sid) for sid in steps]
        when = ""
        with contextlib.suppress(ValueError):
            when = (datetime.strptime(job.rsplit("-", 1)[-1], "%Y%m%dt%H%M%S").replace(tzinfo=UTC).astimezone()
                    .strftime("%d %b"))
        run = "Download and prepare" + (f", {when}" if when else "")
        return [{"id": sid, "stage": stage, "status": str(steps[sid].get("status", "pending")),
                 "took": _duration(steps[sid]), "run": run}
                for sid, stage in order if sid in steps and sid not in mine]

    def runs(self, episode: str | EpisodeId) -> list[tuple[str, str]]:
        """The episode's jobs, newest first, as (job id, label) for the run picker:
        "Delivery · 24 Nov 21:37 · 10 of 15 done"."""
        from datetime import UTC, datetime

        from fstk.workflow.progress import describe_job_state

        out = []
        for job in self.jobs(episode):
            try:
                state = self.job_state(episode, job)
            except (OSError, ValueError):
                continue
            kind = job.split("-", 1)[0]
            stamp = job.rsplit("-", 1)[-1]
            when = ""
            try:
                when = (datetime.strptime(stamp, "%Y%m%dt%H%M%S").replace(tzinfo=UTC).astimezone()
                        .strftime("%d %b %H:%M"))
            except ValueError:
                when = str(state.get("created_utc", ""))[:16]
            done = describe_job_state(state).split(" · ")[0].replace(" steps done", " done")
            out.append((state.get("created_utc", ""), job, f"{kind.title()} · {when} · {done}"))
        out.sort(reverse=True)
        return [(job, label) for _c, job, label in out]

    def run_blocker(self, episode: str | EpisodeId) -> str:
        """Why a new run of this episode is not started now ('' if it may be): it is already in this machine's queue
        (named by its place and step, ADR 0009), or another process here runs a job of it (an older window)."""
        from fstk.workflow.queue import HELD, QUEUED, RUNNING
        from fstk.workspace.removal import running_jobs

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        item = self.queue_item(ep)
        if item is not None and item.status in (RUNNING, QUEUED, HELD):
            return self.describe_queue_item(item)
        mine = os.getpid()
        others = [r for r in running_jobs(self.profile, ep) if not re.search(rf"\(pid {mine}\b", r)]  # pid 1 ≠ pid 12
        if others:
            return (f"{ep} is being run by another FromStunToKill window or program: {'; '.join(others)}. Wait for it "
                    "to finish, or stop it there first.")
        return ""

    def describe_queue_item(self, item) -> str:
        """"DS9:S02E05 is in the queue: delivery, running (step: qc), place 1 of 3. …"."""
        from fstk.workflow.queue import RUNNING

        store = self.queue_store()
        open_items = [i for i in store.items if i.status in ("queued", "running", "held")]
        place = next((n for n, i in enumerate(open_items, start=1) if i.id == item.id), None)
        what = {"intake": "intake", "delivery": "delivery", "reencode": "re-encode"}.get(item.kind, "work")
        state = ("waiting its turn" + (f" ({item.step})" if item.step else "")
                 if item.status == RUNNING and getattr(item, "waiting_turn", False)
                 else "running" + (f" ({item.step})" if item.step else "") if item.status == RUNNING else
                 "waiting for an earlier item" if item.status == "held" else "waiting its turn")
        where = f", place {place} of {len(open_items)}" if place else ""
        return (f"{item.episode} is already in the queue: {what}, {state}{where}. Its progress is on the Progress "
                "tab; pause, stop or move it on the Queue tab.")

    def queue_item(self, episode: str | EpisodeId):
        """The queue item that speaks for this episode now, or None.

        The running item first, then one that stopped and needs attention, then one still waiting; within each, the
        newest (a queue saved before CP224 can still hold an older stopped job beside a newer one). A finished
        item is left to the saved job state (that is where its result is read from)."""
        from fstk.workflow.queue import ATTENTION, DONE, QUEUED, RUNNING

        store = self.queue_store()
        store.sync()
        ep = str(EpisodeId.parse(str(episode)))
        mine = [i for i in store.items if i.episode == ep and i.status != DONE]
        for wanted in ((RUNNING,), ATTENTION, (QUEUED, "held")):
            found = [i for i in mine if i.status in wanted]
            if found:
                return max(found, key=lambda i: i.added_utc or "")
        return None

    #: what the episode list calls each kind of run (UI plan #4, #14)
    RUN_WORDS: ClassVar[dict[str, str]] = {"intake": "download and prepare", "delivery": "finished file",
                                           "reencode": "re-encode"}

    def stage_cells(self, episode: str | EpisodeId) -> dict[str, str]:
        """{overview group: done | running | needs you | failed | partly | ""} from every job of the episode, the
        newest result of each step (the Overview's own rule)."""
        from fstk.workspace.overview import cells, newest_steps

        jobs = []
        with contextlib.suppress(OSError, ValueError, FstkError):
            for job in self.jobs(episode):
                with contextlib.suppress(OSError, ValueError):
                    st = self.job_state(episode, job)
                    jobs.append({"job": job, "steps": seen_steps(st, live=self.job_runner(episode, job) is not None)})
        return cells(newest_steps(jobs))

    def current_stage(self, episode: str | EpisodeId) -> str:
        """The person-facing name of the stage the episode is in ("" when none has started or all are done)."""
        from fstk.ui.step_help import STAGE_OF_GROUP
        from fstk.workspace.overview import current_group

        return STAGE_OF_GROUP.get(current_group(self.stage_cells(episode)), "")

    def episode_status(self, episode: str | EpisodeId) -> tuple[str, str]:
        """(short status, tone) for the episode list, by stage (UI plan #14): needs you: <review> · <step> failed ·
        <stage> · running 42% · delivered · <stage>: step i of n."""
        from fstk.ui.step_help import step_name
        from fstk.workflow.progress import STATUS_WORDS, worst_first

        if self.frozen_reason(episode):
            return "handed off", "quiet"
        pending = [p for p in self.pending_reviews(episode) if not p.after]
        if all(p.going_on for p in pending) and (q := self.queue_item(episode)) is not None and q.status == "running":
            pending = []                     # the run works on meanwhile: say what it is doing (the tab has the count)
        if pending:
            from fstk.ui.step_help import REVIEW_NAMES

            return f"needs you: {REVIEW_NAMES.get(pending[0].review) or step_name(pending[0].stage)}", "info"
        queued = self.queue_item(episode)
        if queued is not None:
            from fstk.tools.archive_http import OFFLINE
            from fstk.workflow.queue import FAILED, QUEUED, REVIEW, RUNNING, STATUS_TEXT

            kind = self.RUN_WORDS.get(queued.kind, queued.kind)
            stage = ""
            with contextlib.suppress(OSError, ValueError, FstkError, KeyError):
                stage = self.current_stage(episode)
            where = f"{stage or kind[:1].upper() + kind[1:]} · "
            if queued.status == RUNNING and queued.waiting_turn:      # started, but its next step waits its turn
                return f"{where}waiting its turn", "quiet"
            if queued.status == RUNNING and OFFLINE in (queued.step or ""):
                return f"{where}no internet connection, trying again", "warn"
            if queued.status == RUNNING:
                # progress/step are live only in the window that runs the queue; another window knows just "running"
                pct = f" {queued.progress:.0%}" if (queued.progress > 0 or queued.step) else ""
                return f"{where}running{pct}", "busy"
            if queued.status == REVIEW:
                return "needs you", "info"
            if queued.status in (FAILED, "blocked", "stopped"):
                return f"{kind[:1].upper() + kind[1:]} {STATUS_TEXT[queued.status].lower()}", \
                    ("bad" if queued.status == FAILED else "warn")
            if queued.status in (QUEUED, "held"):
                return "waiting in queue", "quiet"
        jobs = self.jobs(episode)
        if not jobs:
            return "not started", "quiet"
        states = []
        for job in jobs:
            with contextlib.suppress(OSError, ValueError):
                states.append((self.job_state(episode, job), job))
        if not states:
            return "not started", "quiet"
        current = self.current_job(episode)
        state, job = next(((s, j) for s, j in states if j == current), None) or \
            max(states, key=lambda x: x[0].get("created_utc", ""))
        steps = state.get("steps") or {}
        if self.job_runner(episode, job):
            return "running", "busy"
        plan = self.job_plan(episode, job) or {"steps": []}
        stage_of = {s["id"]: s["stage"] for s in plan["steps"]}
        steps = {sid: {**st, "status": seen_status(st, live=False)} for sid, st in steps.items()}
        bad = worst_first(list(steps), lambda k: steps[k].get("status"))
        if bad:
            st = steps[bad[0]]["status"]
            return f"{step_name(stage_of.get(bad[0], bad[0]), bad[0])} {STATUS_WORDS[st]}", \
                ("bad" if st == "failed" else "warn")
        done = sum(1 for st in steps.values() if st.get("status") == "passed")
        if steps and done == len(steps):
            if job.startswith(("delivery", "reencode")):
                if self.unchecked_delivery(episode) is not None:
                    return "finished, not checked by you", "warn"
                return "delivered", "good"
            return "downloaded and prepared", "good"
        return self._stage_progress(episode, steps, stage_of) or f"{done} of {len(steps)} steps", "quiet"

    def _stage_progress(self, episode, steps: dict, stage_of: dict) -> str:
        """"Picture: step 2 of 3" for the stage the current job is in ("" when it cannot tell)."""
        from fstk.ui.step_help import STAGE_OF_GROUP
        from fstk.workspace.overview import GROUPS

        for group, ids in GROUPS:
            mine = [sid for sid in steps if sid in ids]
            if not mine:
                continue
            passed = sum(1 for sid in mine if steps[sid].get("status") == "passed")
            if passed < len(mine):
                return f"{STAGE_OF_GROUP[group]}: step {passed + 1} of {len(mine)}"
        return ""

    def job_state(self, episode: str | EpisodeId, job: str) -> dict[str, Any]:
        path = self.workspace(episode).job_dir(job) / "state.json"
        # A run replaces this file atomically while the GUI polls it; a brief sharing violation is not an error
        # (CP150: a queue event read it mid-replace and took the window down).
        return read_json(path, attempts=20, delay=0.05)

    # ---------------------------------------------------------------- reviews
    def pending_reviews(self, episode: str | EpisodeId) -> list[PendingReview]:
        """Reviews waiting for a decision: one per kind of review, the one with the newest evidence.

        Several jobs of one episode share its files, so a review only counts while the newest evidence for it is
        still waiting. When a later job has already settled that stage (passed it, or is itself waiting on it), an
        older job's waiting review is out of date and is not offered: approving it would resume a job whose work
        the newer run has replaced (seen on the Mac, 2026-11-23 and 2026-11-28)."""
        newest: dict[str, tuple[tuple[str, str], PendingReview | None]] = {}
        for when, review, p in self._review_steps(episode):
            if review not in newest or when > newest[review][0]:
                newest[review] = (when, p)
        out = [replace(p, made=when[0]) for when, p in sorted(newest.values(), key=lambda v: v[0]) if p is not None]
        return [p for p in out if p.review != "delivery" or not self.outdated(episode, p.evidence)]

    def outdated(self, episode: str | EpisodeId, evidence) -> str:
        """Why the final check of this finished file is not worth anybody's time, or "": a newer file has been checked, or
        one is being made. The Reviews tab offered the check of S01E17's file from the evening before while its remake ran,
        and in its window nothing could be pressed (owner, 2026-12-30: "It's unclear which reviews are current and old")."""
        mine = next((n for e in evidence if QC_REPORT.fullmatch(n := Path(str(e).replace("\\", "/")).name)), "")
        for path in self.qc_reports(episode) if mine else ():
            if path.name <= mine:
                break
            try:
                summary = json.loads(path.read_text(encoding="utf-8")).get("summary") or {}
            except (OSError, ValueError, AttributeError):
                continue
            if QC_REPORT.fullmatch(path.name) and not summary.get("failed_gates") and not summary.get("unverified_gates"):
                return "newer"
        return "making" if self.new_file_coming(episode) else ""

    def overtaken(self, episode: str | EpisodeId, job: str) -> bool:
        """Every review this job waits for has been settled, or is asked again, by a newer run of the episode; or it waits only
        for the check of its finished file, and another run is making a new one."""
        waits = set()
        for sid, st in (self.job_state(episode, job).get("steps") or {}).items():
            if st.get("status") == "awaiting-review" and (r := get_stage(st.get("stage") or self._stage_of(episode, job, sid)).review):
                waits.add(r)
        if not waits:
            return False
        newest: dict[str, tuple[str, str]] = {}
        for when, review, _p in self._review_steps(episode):
            newest[review] = max(when, newest.get(review, when))
        left = {r for r in waits if newest.get(r, ("", job))[1] == job}
        if left == {"delivery"} and (item := self.queue_item(episode)) is not None and item.job != job:
            return self.new_file_coming(episode)
        return not left

    def new_file_coming(self, episode: str | EpisodeId) -> bool:
        """A run that ends in a finished file is under way or in the queue, and has not come to its check yet."""
        from fstk.workflow.queue import QUEUED, RUNNING

        try:
            item = self.queue_item(episode)
            if item is None or item.status not in (RUNNING, QUEUED) or not item.job:
                return False
            try:
                steps = (self.job_state(episode, str(item.job)).get("steps") or {}).values()
            except MissingFileError:                           # it has just begun: what its plan holds
                steps = (self.job_plan(episode, str(item.job)) or {}).get("steps") or []
        except (OSError, ValueError, FstkError):
            return False
        return any(s.get("stage") == "qc-report" and s.get("status") not in ("passed", "awaiting-review") for s in steps)

    def being_made(self, episode: str | EpisodeId) -> str:
        """What is on its way for a person to look at, in one or two sentences; "" when nothing is."""
        from fstk.quality import framereview

        if not self.new_file_coming(episode):
            return ""
        ws = self.workspace(episode)
        rows = ws.approvals.history(self.FRAMES)
        m = ws.store.load()
        if rows and rows[-1].get("decision") == "REJECTED" and self.frames_review(episode) is None:
            reports = self.profile.root("reports", ws.episode)
            done = {json.dumps(framereview.fix_key(f)) for f in self._fixes_report(m, reports, "")[0].get("fixes", [])}
            new = [f for f in framereview.new_fixes(m)]
            left = [f for f in new if json.dumps(framereview.fix_key(f)) not in done] or new
            numbers = [str(f["first"]) if f["first"] == f["last"] else f"{f['first']} to {f['last']}" for f in left]
            what = "The frames you chose are being made again" if not numbers else \
                f"Being made again as you asked: frame{'s' if len(numbers) > 1 or left[0]['last'] > left[0]['first'] else ''} " + \
                (", ".join(numbers[:-1]) + " and " + numbers[-1] if len(numbers) > 1 else numbers[0])
            return f"{what}. You can look at them here when they are done."
        return "A new version of the finished file is being made. Its check opens here when it is done."

    def _review_steps(
            self, episode: str | EpisodeId) -> list[tuple[tuple[str, str], str, PendingReview | None]]:
        """Every step that settled a review, as (when, review, the review to offer or None when it is settled).

        Only ``awaiting-review`` and ``passed`` steps count: a step that never ran, failed, is blocked or is stale
        has no evidence of its own and must not hide an older job's review."""
        out = []
        for job in self.jobs(episode):
            try:
                state = self.job_state(episode, job)
                steps = state.get("steps") or {}
            except (OSError, ValueError, FstkError) as exc:
                # A state file being replaced as this tick scans it must not take the window down; the next queue
                # event rebuilds the list (CP150).
                LOG_SETTINGS.warning("review scan skipped %s job %s: %s", episode, job, exc)
                continue
            for sid, st in steps.items():
                if st.get("status") not in ("awaiting-review", "passed"):
                    continue
                stage_id = st.get("stage")
                if not stage_id:
                    try:
                        stage_id = self._stage_of(episode, job, sid)
                    except (OSError, ValueError, FstkError, KeyError):
                        continue             # its plan could not be read this tick; the next one may
                try:
                    stage = get_stage(stage_id)
                except FstkError:
                    continue                 # a stage this version no longer has cannot be reviewed
                if not stage.review:
                    continue
                when = (str(st.get("finished_utc") or state.get("created_utc") or ""), job)
                review = None
                if st.get("status") == "passed" and stage.review == "delivery" and st.get("review_skipped") and \
                        not self._decided_since(episode, stage.review, job, sid, st.get("finished_utc")):
                    # the run went on without it (Settings); the finished file can still be checked (ADR 0031)
                    review = PendingReview(job, sid, stage_id, stage.review,
                                           tuple(map(str, stage.review_evidence([Path(fp["path"]) for fp in st.get("outputs", [])]))),
                                           "the run finished without this check", after=True)
                if st.get("status") == "passed" and st.get("review_open") and \
                        not self._decided_since(episode, stage.review, job, sid, st.get("finished_utc")):
                    review = PendingReview(job, sid, stage_id, stage.review,
                                           tuple(map(str, stage.review_evidence([Path(fp["path"]) for fp in st.get("outputs", [])]))),
                                           st.get("review_detail", ""), going_on=True)
                if st.get("status") == "awaiting-review" and (
                        self._decided_since(episode, stage.review, job, sid, st.get("finished_utc"))
                        or self._waived(stage, st)):
                    # a decision for this very step is on record; the run applies it when it next looks (the Mac,
                    # 2026-12-02: still listed after approval, then approved twice while retime waited unseen)
                    pass
                elif st.get("status") == "awaiting-review":
                    review = PendingReview(job, sid, stage_id, stage.review,
                                           tuple(map(str, stage.review_evidence([Path(fp["path"]) for fp in st.get("outputs", [])]))),
                                           st.get("review_detail", ""))
                out.append((when, stage.review, review))
        return out

    def unchecked_delivery(self, episode: str | EpisodeId) -> PendingReview | None:
        """The final check of an episode that finished without it ("Skip human reviews")."""
        return next((p for p in self.pending_reviews(episode) if p.review == "delivery" and p.after), None)

    def skipped_reviews(self, episode: str | EpisodeId, job: str) -> list[str]:
        """The stages of ``job`` whose review was skipped, the final check aside."""
        with contextlib.suppress(OSError, ValueError, FstkError):
            steps = self.job_state(episode, job).get("steps") or {}
            return [st.get("stage") or sid for sid, st in steps.items()
                    if st.get("review_skipped") and st.get("stage") != "qc-report"]
        return []

    def save_finished_log(self, episode: str | EpisodeId, job: str) -> list[Path]:
        """Developer mode: a debug bundle of an episode that has just been completed, in its working folder and, when
        there is one, in the shared folder (owner 2026-12-24). [] when it does not apply. Never raises: a log that
        cannot be written is itself logged."""
        from fstk.diagnostics import build_bundle, bundle_name

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        if not self.app_prefs()["developer_mode"]:
            return []
        try:
            steps = self.job_state(ep, job).get("steps") or {}
            if not any(st.get("stage") == "qc-report" for st in steps.values()) or \
                    any(st.get("status") != "passed" for st in steps.values()):
                return []
            name = bundle_name(self.profile, episode=ep.code)
            first = self.profile.root("work", ep) / name
            build_bundle(self.profile, first, episodes=[ep.canonical])
        except Exception:
            LOG_SETTINGS.exception("the debug log of %s could not be saved", ep)
            return []
        out = [first]
        shared = getattr(self.profile, "shared_root", None)
        if shared:
            import shutil

            target = Path(shared) / name
            try:
                if Path(shared).is_dir():
                    shutil.copyfile(first, target.with_name(name + ".partial"))
                    os.replace(target.with_name(name + ".partial"), target)
                    out.append(target)
            except OSError as exc:
                LOG_SETTINGS.warning("the debug log of %s was not copied to the shared folder: %s", ep, exc)
        LOG_SETTINGS.info("debug log saved episode=%s %s", ep, [str(p) for p in out])
        return out

    @staticmethod
    def records_root() -> Path | None:
        """The app folder where the episode records are kept with the code (ADR 0053); for a local copy the one it is made from,
        so that they do not vanish with the next refresh."""
        from fstk.install.localcopy import watched_root

        root = watched_root()
        return root if (root / "pyproject.toml").is_file() else None

    def save_episode_record(self, episode: str | EpisodeId, job: str) -> Path | None:
        """Developer mode: what was decided and measured for an episode whose delivery has just been completed, in the app's
        ``episodes`` folder (owner 2026-12-29). None when it does not apply. Never raises."""
        import getpass
        import platform

        from fstk.build import RUNNING
        from fstk.core.timeutil import utc_now_iso
        from fstk.workspace.records import record_folder, write_record

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        root = self.records_root()
        if root is None or not self.app_prefs()["developer_mode"]:
            return None
        try:
            steps = self.job_state(ep, job).get("steps") or {}
            if not any(st.get("stage") == "qc-report" for st in steps.values()) or \
                    any(st.get("status") != "passed" for st in steps.values()):
                return None
            names = {platform.node(), platform.node().split(".")[0], str(self.profile.machine or "")}
            with contextlib.suppress(Exception):
                names.add(getpass.getuser())
            target = record_folder(root, ep)
            write_record(self.workspace(ep).state_dir, target, names=names, app=RUNNING.checkpoint, when=utc_now_iso())
        except Exception:
            LOG_SETTINGS.exception("the record of %s could not be saved", ep)
            return None
        LOG_SETTINGS.info("episode record saved episode=%s", ep)
        return target

    def approved_not_continued(self, episode: str | EpisodeId) -> list[tuple[str, str, str]]:
        """(job, step, stage) of review steps approved but still waiting: the approval is recorded, and the run that would
        apply it has not run since (the app was closed right after, or, before CP136, the QC window's approval did
        not continue the job: S02E11 2026-12-02). The newest job only."""
        out = []
        for job in self.jobs(episode):
            try:
                state = self.job_state(episode, job)
            except (FstkError, OSError, ValueError):
                continue
            for sid, st in state["steps"].items():
                if st.get("status") != "awaiting-review":
                    continue
                try:
                    stage = get_stage(st.get("stage") or self._stage_of(episode, job, sid))
                except FstkError:
                    continue
                if stage.review and (self._decided_since(episode, stage.review, job, sid, st.get("finished_utc"))
                                     or self._waived(stage, st)):
                    out.append((job, sid, stage.id))
        return out[-1:]

    @staticmethod
    def _waived(stage, st: dict) -> bool:
        """A waiting review a newer rule no longer asks for (``Stage.review_waived``): settled like an approval."""
        try:
            return bool(stage.review_waived([Path(fp["path"]) for fp in st.get("outputs", [])]))
        except Exception:                                  # a check, never a reason for the window to fail
            return False

    def _decided_since(self, episode, review: str, job: str, sid: str, since) -> bool:
        """This job's step was approved since it was put up for review (the newest decision is an approval). For a look
        whose "no" carries out what the person chose (``Stage.redo_from``), that settles it too: it was still listed as it
        was, and looked as if nothing had happened (S01E01, 2026-12-30)."""
        from datetime import datetime

        def when(text) -> datetime | None:
            try:
                return datetime.fromisoformat(str(text))
            except ValueError:
                return None

        start = when(since) if since else None
        try:
            rows = self.workspace(episode).approvals.history(review)
        except FstkError:
            return False
        latest = None
        for doc in rows:
            extra = doc.get("extra") or {}
            if extra.get("job") != job or extra.get("step") != sid:
                continue
            at = when(doc.get("utc"))
            since_review = start is None or (at is not None and at.tzinfo and start.tzinfo and at >= start)
            newer = latest is None or (at is not None and latest[0] is not None and at >= latest[0])
            if since_review and newer:
                latest = (at, doc.get("decision"))
        # an approval settles it; a rejection left for later can still be changed to an approval
        return latest is not None and (latest[1] == "APPROVED" or review == self.FRAMES)

    def _stage_of(self, episode, job: str, sid: str) -> str:
        plan_path = self.workspace(episode).job_dir(job) / "plan.json"
        if plan_path.is_file():
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            for s in plan["steps"]:
                if s["id"] == sid:
                    return s["stage"]
        raise FstkError(f"cannot find stage for step {sid!r} of job {job!r}")

    def decide(self, episode: str | EpisodeId, review: PendingReview, *, decision: str, note: str,
               actor: str) -> Path:
        """Record APPROVED/REJECTED for exactly the evidence the reviewer was shown."""
        ws = self.workspace(episode)
        evidence = [Path(p) for p in review.evidence]
        if review.review == "delivery" and decision == "APPROVED":
            self._settle_frames(episode, actor=actor, note="accepted with the finished file")
        if review.review == "delivery" and decision == "APPROVED" and \
                (first := [p for p in self.pending_reviews(episode) if p.going_on]):
            from fstk.ui.step_help import REVIEW_NAMES, step_name

            names = ", ".join(REVIEW_NAMES.get(p.review) or step_name(p.stage) for p in first)
            raise FstkError(f"Decide this first (Reviews tab): {names}. The run went on without your answer, and if you "
                            "reject it, this file is made again.")
        if not evidence:
            raise FstkError("this step produced no evidence files to review")
        path = ws.approvals.record(review=review.review, decision=decision, note=note, actor=actor,
                                   evidence=evidence, manifest=ws.store.load(),
                                   extra={"job": review.job, "step": review.step})
        self.last_cleanup = None
        if review.review == "delivery" and decision == "APPROVED":
            self.remember_looks(episode, actor=actor, everything=True)
            self.last_cleanup = self.clean_leftovers(episode, actor=actor)
        return path

    def final_file(self, episode: str | EpisodeId) -> Path | None:
        """The episode's final output (the remux's deliverable), or None before it is made."""
        ctx = self._ctx(episode)
        m = ctx.manifest
        key = m.get("deliverable.key") or "padfixed"
        if not m.artifact(key):
            return None
        try:
            return ctx.artifact_path(key, m)
        except FstkError:
            return None

    def finished_files(self) -> list[Path]:
        """Every finished file this computer knows of: each episode's own, and those in the output folder."""
        from fstk.quality.soundcheck import finished_files

        folders = [Path(self.profile.roots["out"])] if self.profile.roots.get("out") else []
        for ep in self.episodes():
            with contextlib.suppress(FstkError, OSError):
                folders.append(self.profile.root("out", ep))
        return finished_files(folders)

    def check_sound(self, path: Path, cancel=None):
        from fstk.quality.soundcheck import check_file
        from fstk.tools.ffmpeg import FFmpeg

        return check_file(FFmpeg.from_profile(self.profile), path, cancel=cancel)

    def may_overwrite(self, episode: str | EpisodeId) -> bool:
        """A quick look: has this episode made anything yet that "Make the finished file" could replace?"""
        with contextlib.suppress(FstkError, OSError, ValueError):
            if any(j.startswith(("delivery-", "reencode-")) for j in self.jobs(episode)):
                return True
            made = self.final_file(episode)
            return made is not None and made.is_file()
        return False

    def would_overwrite(self, plan_path: str | Path) -> dict[str, Any] | None:
        """What running this plan would replace (owner 2026-12-24), or None when nothing finished is redone:
        ``steps`` (done again), ``maybe`` (after those; kept when they give the same result), ``finished`` (the
        finished file a new one is made for, or None). Looks at every file, so not on the window's thread."""
        from fstk.core.fsio import read_json
        from fstk.stages.base import get_stage
        from fstk.workflow.engine import Engine

        plan = read_json(Path(plan_path))
        ahead = Engine(self.profile, plan, actor="look-ahead").look_ahead()
        stage_of = {s["id"]: s["stage"] for s in plan["steps"]}
        makes_files = [s for s in ahead["redo"]
                       if (st := get_stage(stage_of[s])).writes_artifacts or st.deliverable]
        finished = self.final_file(plan["episode"])
        again = any(get_stage(stage_of[s]).deliverable for s in ahead["run"])
        if finished is not None and not (again and finished.is_file()):
            finished = None
        if not makes_files and finished is None:
            return None
        return {"steps": [stage_of[s] for s in ahead["redo"]], "maybe": [stage_of[s] for s in ahead["maybe"]],
                "finished": finished}

    def final_output_approved(self, episode: str | EpisodeId) -> bool:
        """The newest job is a delivery (or re-encode) whose every step passed, the approval included."""
        return self.episode_status(episode)[0] == "delivered"

    def leftovers(self, episode: str | EpisodeId) -> list:
        """What ``clean_leftovers`` would delete now (``fstk.workspace.leftovers.Leftover``)."""
        from fstk.workspace.leftovers import find_leftovers

        ws = self.workspace(episode)
        return find_leftovers(self.profile, ws.episode, ws.store.load())

    def clean_leftovers(self, episode: str | EpisodeId, *, actor: str) -> dict[str, Any]:
        """Once the final output is approved: delete files of attempts that cannot be used again
        (``fstk.workspace.leftovers``), and keep a report of what went. Never raises: a refusal is reported."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso, utc_stamp
        from fstk.workspace.leftovers import remove_leftovers

        ws = self.workspace(episode)
        try:
            removed = remove_leftovers(self.profile, ws.episode, ws.store.load())
        except (FstkError, OSError) as exc:
            return {"removed": [], "bytes": 0, "error": str(exc)}
        doc = {"schema": "fstk-leftovers-removed-v1", "created_utc": utc_now_iso(), "episode": ws.episode.canonical,
               "by": actor, "why": "final output approved",
               "removed": [{"path": str(x.path), "why": x.why, "bytes": x.bytes} for x in removed],
               "bytes": sum(x.bytes for x in removed)}
        if removed:
            report = self.profile.root("reports", ws.episode) / f"leftovers-removed-{utc_stamp().lower()}.json"
            atomic_write_json(report, doc)
            doc["report"] = str(report)
        return doc

    def working_files(self, episode: str | EpisodeId):
        """What ``clear_working_files`` would delete now (``fstk.workspace.clear.ClearPlan``)."""
        from fstk.workspace.clear import ClearPlan, plan_clear

        ws = self.workspace(episode)
        if not self.final_output_approved(ws.episode):
            return ClearPlan(ws.episode, why_not="the finished file is not made and approved yet (Delivery A/V check), "
                                                 "and making it needs these files")
        return plan_clear(self.profile, ws.episode, ws.store.load())

    def clear_working_files(self, episode: str | EpisodeId, *, actor: str) -> dict[str, Any]:
        """A finished, approved episode: delete the files it was made with, keep the finished file, and keep a report
        of what went. Raises FstkError with the reason when it may not."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_now_iso, utc_stamp
        from fstk.workspace.clear import clear_working_files

        ws = self.workspace(episode)
        if not self.final_output_approved(ws.episode):
            raise FstkError(self.working_files(ws.episode).why_not)
        from fstk.workspace.dvdcopy import use_original

        plan = clear_working_files(self.profile, ws.episode, ws.store.load())
        use_original(ws.store, actor=actor, reason="working files cleared: the DVD is read where it came from")
        doc = {"schema": "fstk-working-files-cleared-v1", "created_utc": utc_now_iso(),
               "episode": ws.episode.canonical, "by": actor, "kept": str(plan.final), "bytes": plan.bytes,
               "removed": [str(p) for p in plan.files]}
        report = self.profile.root("reports", ws.episode) / f"working-files-cleared-{utc_stamp().lower()}.json"
        atomic_write_json(report, doc)
        return {**doc, "report": str(report)}

    # ---------------------------------------------------------------- captures after the stack
    def _busy_stages(self, episode: EpisodeId, passed: tuple[str, str] | None = None) -> set[str]:
        """Stages of this episode running right now (jobs whose lock a live process holds).

        ``passed``: (job, step id) of a step whose "passed" event has just been announced. The engine announces it
        before it saves the state file, so the file still says "running" for a few milliseconds; that step is not
        busy (CP153: the delete prompt asked in that gap and was told "stack-render is reading them right now")."""
        from fstk.workspace.removal import running_jobs

        busy: set[str] = set()
        for desc in running_jobs(self.profile, episode):
            job = desc.split(" (", 1)[0]
            with contextlib.suppress(OSError, ValueError):
                state = self.job_state(episode, job)
                plan = json.loads((self.workspace(episode).job_dir(job) / "plan.json").read_text(encoding="utf-8"))
                stage_of = {s["id"]: s["stage"] for s in plan.get("steps", [])}
                busy |= {stage_of.get(sid, sid) for sid, st in state.get("steps", {}).items()
                         if st.get("status") == "running" and (job, sid) != passed}
        return busy

    def capture_release(self, episode: str | EpisodeId, passed: tuple[str, str] | None = None, *, showing: bool = False):
        """Whether the episode's captures can be deleted now (``workspace.capture_release.ReleasePlan``). ``showing``: for
        a button or a question only, from what is known of the folder; deleting plans it again from the drive itself.

        ``passed``: the (job, step id) a queue event has just announced as passed (see ``_busy_stages``)."""
        from fstk.workflow.queue import QUEUED, RUNNING
        from fstk.workspace.capture_release import plan_release

        ws = self.workspace(episode)
        ep = ws.episode
        with contextlib.suppress(Exception):
            self.queue_store().sync()
        intake_waiting = any(i.episode == ep.canonical and i.kind == "intake" and i.status in (QUEUED, RUNNING)
                             for i in self.queue_store().items)
        return plan_release(self.profile, ep, ws.store.load(), busy_stages=self._busy_stages(ep, passed),
                            intake_queued=intake_waiting, files_in=self._files_shown if showing else None)

    def capture_release_offer(self, episode: str | EpisodeId, passed: tuple[str, str] | None = None, *,
                              showing: bool = False):
        """The release plan when the "Delete / Don't delete yet" prompt should appear: ready, and the person has not
        said "Don't delete yet" for this episode. Else None (the reason is logged: a prompt that never came used
        to leave nothing to find)."""
        from fstk.workspace.capture_release import decision

        plan = self.capture_release(episode, passed, showing=showing)
        if not plan.ready:
            LOG_SETTINGS.info("capture release not offered episode=%s: %s", episode, plan.why_not or "nothing to delete")
            return None
        if decision(self.workspace(episode).state_dir):
            LOG_SETTINGS.info("capture release not offered episode=%s: the person chose \"Don't delete yet\"", episode)
            return None
        return plan

    def redownload_gib(self, episode: str | EpisodeId) -> float:
        """GiB an intake would download again because the captures were deleted after the stack (0: none)."""
        from fstk.workspace.capture_release import capture_names, released_info

        try:
            ws = self.workspace(episode)
            m = ws.store.load()
            rec = released_info(m)
            if not rec:
                return 0.0
            folder = self.profile.episode_downloads(ws.episode, m.doc.get("sources") or {})
        except (FstkError, OSError, ValueError):
            return 0.0
        gone = [n for n in capture_names(m) if not (folder / n).is_file()]
        return float(rec.get("bytes") or 0) / 2**30 if gone else 0.0

    def defer_capture_release(self, episode: str | EpisodeId, *, actor: str) -> None:
        from fstk.workspace.capture_release import defer

        defer(self.workspace(episode).state_dir, actor=actor)

    def captures_auto_release(self, episode: str | EpisodeId, passed: tuple[str, str] | None = None) -> bool:
        """Settings › Folders › "Delete the captures…" applies to this episode now: offered, nothing to point out
        first (a capture whose sound failed to decode, say), not handed off, and the combined master was made from
        the captures that are here. A file with the master's name is not enough: after a new line-up or another
        pressing it is the old one until it is made again. Anything doubtful is asked about, as without the setting."""
        from fstk.core.timeutil import utc_now_iso
        from fstk.workspace.capture_release import CAPTURE_STAGES

        if not self.app_prefs()["delete_captures"] or self.frozen_reason(episode):
            return False
        plan = self.capture_release_offer(episode, passed)
        if plan is None or plan.notes:
            return False
        ep = plan.episode
        newest: dict[str, tuple[str, str, str]] = {}     # stage → its newest run: (job's start, status, finished)
        for job in self.jobs(ep):
            try:
                state, job_plan = self.job_state(ep, job), self.job_plan(ep, job) or {}
            except (OSError, ValueError, FstkError):
                return False
            stage_of = {s["id"]: s["stage"] for s in job_plan.get("steps") or []}
            for sid, st in (state.get("steps") or {}).items():
                stage = stage_of.get(sid, st.get("stage", sid))
                if stage not in CAPTURE_STAGES:
                    continue
                status, done = str(st.get("status")), str(st.get("finished_utc") or "")
                if (job, sid) == passed:                  # announced, not saved yet (see ``_busy_stages``)
                    status, done = "passed", utc_now_iso()
                newest[stage] = max(newest.get(stage, ("", "", "")), (str(state.get("created_utc") or ""), status, done))
        if any(status != "passed" for _start, status, _done in newest.values()) or "stack-render" not in newest:
            return False
        made = newest.pop("stack-render")[2]
        # what it was made from; the sound is decoded beside it and may end later
        return bool(made) and all(done <= made for stage, (_start, _status, done) in newest.items() if stage != "efm-decode")

    def release_captures(self, episode: str | EpisodeId, *, actor: str, passed: tuple[str, str] | None = None):
        """Delete the captures the plan lists (checked again now) and record it. Returns ``Released``."""
        from fstk.workspace.capture_release import record, release

        plan = self.capture_release(episode, passed)
        if not plan.ready:
            raise FstkError(f"the captures of {episode} are not deleted: {plan.why_not or 'nothing to delete'}")
        done = release(plan)
        self.seen.forget()
        ws = self.workspace(episode)
        if done.files:
            record(ws.store, ws.episode, done, actor=actor)
        LOG_SETTINGS.info("captures released episode=%s files=%d bytes=%d left=%d", ws.episode, len(done.files), done.bytes,
                 len(done.left))
        return done

    # ---------------------------------------------------------------- EFM capture review
    def _ctx(self, episode: str | EpisodeId, actor: str = "ui"):
        from fstk.stages.base import StageContext

        ws = self.workspace(episode)
        return StageContext(self.profile, ws.episode, ws.store, actor)

    def efm_comparison(self, episode: str | EpisodeId) -> dict[str, Any]:
        """Everything the EFM capture review shows: metrics, problems, the automatic pick, pads."""
        from fstk.stages.efm import _comparison, efm_captures
        from fstk.tools.orc import project_source_labels
        from fstk.tools.orc_efm import PARETO_METRICS, least_bad, parse_alignment_map, unique_pareto

        ctx = self._ctx(episode)
        m = ctx.manifest
        quality, problems, provs = _comparison(ctx, m)
        pads: dict[str, int] = {}
        pad_problem = ""
        try:
            order = project_source_labels(ctx.artifact_path("stack_project", m))
            pads = parse_alignment_map(m.require("stack.alignment_map"), order)
        except FstkError as exc:
            pad_problem = str(exc)
        auto = (unique_pareto(quality) or least_bad(quality)) if not problems else None
        best = {}
        for k in PARETO_METRICS:
            vals = [q.get(k) for q in quality.values() if isinstance(q.get(k), (int, float))]
            best[k] = min(vals) if vals else None
        return {"labels": [c["label"] for c in efm_captures(m)],
                "rows": [{"capture": label, **q} for label, q in quality.items()],
                "problems": problems, "auto": auto.capture if auto else None,
                "auto_note": auto.note if auto else "", "best": best, "pads": pads, "pad_problem": pad_problem,
                "current": m.get("audio.capture"), "current_selection": m.get("audio.capture_selection"),
                "wavs": {label: str(self.profile.root("audio", ctx.episode) / p["wav"]["relative_path"])
                         for label, p in provs.items()}}

    def efm_overview(self, episode: str | EpisodeId, label: str, wav: str | Path) -> dict[str, Any]:
        """Waveform and sudden drop-outs of one decoded capture (``media.audio_overview``), cached per episode."""
        from fstk.media.audio_overview import cached_overview

        cache = self.workspace(episode).state_dir / "cache" / f"efm-overview-{label}.json"
        return cached_overview(wav, cache)

    def write_efm_select_plan(self, episode: str | EpisodeId, *, capture: str | None, note: str) -> Path:
        """Plan with one ``efm-select`` step carrying the operator's choice (or none → automatic)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan

        ws = self.workspace(episode)
        params: dict[str, Any] = {}
        if capture:
            if len(note.strip()) < 8:
                raise FstkError("explain the choice (at least 8 characters): what you heard or measured")
            params = {"capture": capture, "note": note.strip()}
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical,
                "job": f"efm-select-{utc_stamp()[:15].lower()}",
                "steps": [{"id": "efm-select", "stage": "efm-select", "params": params, "after": []}]}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{plan['job']}.plan.json"
        atomic_write_json(path, plan)
        return path

    def write_av_rerun_plan(self, episode: str | EpisodeId, *, verdicts: list[dict[str, Any]],
                            qc_report: str | Path, track: str = "ld") -> Path:
        """Plan for an A/V-check rerun: av-correction → rebuild the LD audio (``dvd-ld-audio`` for DVD
        episodes, ``dvd-free-audio`` otherwise) → remux → QC.

        ``verdicts``: ``[{"t_s": chunk center, "verdict": "ok"|"early"|"late"}]`` from the delivery
        review. The rebuilt deliverable is a new version; nothing is overwritten.
        """
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan

        ws = self.workspace(episode)
        if not any(v.get("verdict") in ("early", "late") for v in verdicts):
            raise FstkError("mark at least one chunk 'audio too early' or 'audio too late' to rerun")
        m = ws.store.load()
        dvd = m.get("mode.dvd_reference_available")
        if dvd is None:
            raise FstkError("choose the DVD first (Choose DVD… in the app, or `fstk episode dvd <episode> --find`, --file PATH, or --none "
            "for LD-only)")
        audio_stage = "dvd-ld-audio" if dvd else "dvd-free-audio"
        job = f"av-rerun-{utc_stamp()[:15].lower()}"
        steps = [{"id": "av-correction", "stage": "av-correction", "after": [],
                  "params": {"track": track, "verdicts": verdicts, "qc_report": Path(qc_report).name}},
                 {"id": audio_stage, "stage": audio_stage, "params": {}, "after": ["av-correction"]},
                 {"id": "remux", "stage": "remux", "params": {}, "after": [audio_stage]},
                 {"id": "qc-report", "stage": "qc-report", "params": {}, "after": ["remux"]}]
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical, "job": job, "steps": steps}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{job}.plan.json"
        atomic_write_json(path, plan)
        return path

    # ---------------------------------------------------------------- delivery QC review
    def qc_reports(self, episode: str | EpisodeId) -> list[Path]:
        d = self.profile.root("reports", self.workspace(episode).episode)
        return sorted(d.glob("qc-*.json"), reverse=True) if d.is_dir() else []

    def episode_quality(self, episode: str | EpisodeId) -> tuple[str, Path | None]:
        """Latest per-episode quality report as markdown, plus its contact-sheet image when one exists."""
        d = self.profile.root("reports", self.workspace(episode).episode)
        found = sorted(d.glob("episode-quality-*.json")) if d.is_dir() else []
        if not found:
            return "", None
        rep = json.loads(found[-1].read_text(encoding="utf-8"))
        from fstk.quality.report import render_markdown

        png = Path(rep["contact_sheet"]) if rep.get("contact_sheet") else None
        return render_markdown(rep), (png if png and png.is_file() else None)

    # ---------------------------------------------------------------- video-shot scenes
    def video_scenes(self, episode: str | EpisodeId) -> dict[str, Any]:
        """The video-shot scenes of the finished episode: where each is, whether it can be redrawn, was chosen to be, and is in
        the finished file, and its preview. What the trims cut off is not listed: S01E10's only stretch lay in the disc's
        lead-in and was shown at 0:00 with the episode's first pictures (Minty, 2026-12-28)."""
        from fstk.media import hybrid, scenes

        ws = self.workspace(episode)
        m = ws.store.load()
        none = {"scenes": [], "previews_made": None, "problem": "", "measured": False, "trim": False}
        if not m.artifact("hybrid_plan") or not _rates(m).ivtc:
            return none
        reports = self.profile.root("reports", ws.episode)

        def read(path: Path) -> dict:
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
                return doc if isinstance(doc, dict) else {}
            except (OSError, ValueError):
                return {}

        def newest(pattern: str) -> dict:
            found = sorted(reports.glob(pattern)) if reports.is_dir() else []
            return read(found[-1]) if found else {}

        plan = read(self.profile.root("probe", ws.episode) / m.artifact("hybrid_plan")["name"])
        measured = read(reports / "film-video.json")
        rows = scenes.offered(measured, [hybrid.Segment.from_dict(x) for x in plan.get("segments", [])])
        old_choice = {k for k, v in (m.get("video.hybrid_choices") or {}).items() if v == hybrid.INTERPOLATE}
        chosen = {(int(x["first"]), int(x["last"])) for x in m.get("video.scene_redraws") or []}
        # before CP336 "interpolated" was made in the encode script itself, by MVTools
        in_script = [x["source_frames"] for x in (newest("video-trim-*.json").get("video_stretches") or {}).get("segments", [])
                     if x.get("active") and x.get("treatment") == hybrid.INTERPOLATE]
        fixes = read(reports / (m.artifact("manualfix_report") or {}).get("name", "")) if m.artifact("manualfix_report") else {}
        done = {(int(x["first"]), int(x["last"])) for x in fixes.get("scenes") or [] if x.get("status") == "redrawn"}
        why = {(int(x["first"]), int(x["last"])): str(x["why"]) for x in fixes.get("scenes") or [] if x.get("why")}
        clips = {(int(p["first"]), int(p["last"])): p for p in newest("stretch-preview-*.json").get("previews", []) if "first" in p}
        head, frames = int(m.get("video.head_trim") or 0), int(m.get("video.frames") or 0)
        out = []
        for r in rows:
            at = hybrid.in_episode((r["first"] * 4 // 5, r["last"] * 4 // 5 + 1), head, frames)
            if at is None:
                continue
            key = (r["first"], r["last"])
            script = any(a <= r["last"] and r["first"] < b for a, b in in_script)
            picked = key in chosen or (r["treated"] and str(r["first"] // hybrid.CYCLE) in old_choice)
            clip = clips.get(key) or {}
            out.append({"first": r["first"], "last": r["last"], "kind": r["kind"], "can": r["scene"] is not None,
                        "treated": r["treated"], "doubted": r["doubted"], "start_s": round(at[0] * 1001 / 24000, 2),
                        "seconds": round((at[1] - at[0] + 1) * 1001 / 24000, 2), "redraw": picked,
                        "now": "redrawn" if key in done else "interpolated" if script else "real", "why": why.get(key, ""),
                        "preview": clip.get("clip"), "preview_whole": clip.get("whole", True)})
        return {"scenes": out, "previews_made": newest("stretch-preview-*.json").get("created_utc"), "problem": str(measured.get("problem") or ""), "measured": bool(measured), "trim": bool(in_script)}

    def write_scene_plan(self, episode: str | EpisodeId, *, redraw: list[tuple[int, int]], actor: str) -> Path:
        """Record which video-shot scenes to redraw and plan the episode's file made again with them, like frame fixes:
        frame-fixes → video-quality → encode-final → remux → qc-report → episode-report. Only an encode script that still has
        scenes interpolated the way it was before CP336 is written anew first (video-trim)."""
        trim = self._record_scenes(episode, redraw, actor=actor)
        self._settle_frames(episode, actor=actor, note="decided in the final review")
        return self._write_remake_plan(self.workspace(episode), "scenes", trim=trim)

    def _record_scenes(self, episode: str | EpisodeId, redraw: list[tuple[int, int]], *, actor: str) -> bool:
        """Whether the encode script has to be written anew for them."""
        got = self.video_scenes(episode)
        known = {(r["first"], r["last"]): r for r in got["scenes"] if r["can"]}
        if unknown := [x for x in redraw if tuple(x) not in known]:
            raise FstkError(f"no such video-shot scene: {unknown}")
        ws = self.workspace(episode)
        wanted = [{"first": a, "last": b, "kind": known[(a, b)]["kind"]} for a, b in sorted(map(tuple, redraw))]
        with ws.store.transaction(by=actor, reason="video-shot scenes chosen in the final review") as m:
            m.set("video.scene_redraws", wanted, by=actor, note=f"{len(wanted)} of {len(known)} scene(s) redrawn")
            if m.get("video.hybrid_choices"):
                m.set("video.hybrid_choices", {}, by=actor, note="the choices are scenes to redraw now")
        return bool(got["trim"])

    # ---------------------------------------------------------------- operator frame fixes
    def fix_context(self, episode: str | EpisodeId, review: PendingReview | None = None) -> dict[str, Any]:
        """What the frame-fix tab needs: the places to look at (as frames), current fixes, whether the DVD route exists.
        ``review``: the look before the encode (ADR 0054), whose picture may not be recorded in the manifest yet."""
        from fstk.quality import framereview
        from fstk.quality.report import LIKELY, MOVEMENT, UNREPAIRED

        ws = self.workspace(episode)
        m = ws.store.load()
        d, fps = self.profile.root("reports", ws.episode), _output_fps(m)
        measured, name = self._picture_report(m, d, review)
        found = [] if review is not None else sorted(d.glob("episode-quality-*.json")) if d.is_dir() else []
        geometry, sar = (measured.get("geometry") or {}) if review is not None else {}, None
        if geometry:
            sar = geometry.get("sar")
        crop = geometry.get("crop") or m.get("quality.crop") or {}
        moments, left_out = [], 0
        for mo in json.loads(found[-1].read_text(encoding="utf-8")).get("moments", []) if found else []:
            if MOVEMENT.search(str(mo.get("reason", ""))):
                left_out += 1                            # a report from before CP331: these are no reason to look
                continue
            moments.append({**mo, "frame": round(float(mo["time_s"]) * fps)})
        checked = "" if review is not None else self._newest_check(d)
        made = self._made_again(m, d, fps, checked)
        chosen = list(m.get("video.manual_fixes") or [])
        fixes = [f for f in chosen if f not in [mo.get("refused") for mo in made]]
        if framereview.counts_the_picture_only(measured):
            # straight from the picture check, so they are there as soon as it is done, and all of them, the plainest first
            other = [mo for mo in moments if not str(mo.get("reason", "")).startswith((LIKELY, UNREPAIRED))]
            shown = [{"frame": r["frame"], "time_s": r["frame"] / fps, "reason": f"{LIKELY} ({r['reason']})", "rects": r["rects"]}
                     for r in framereview.flagged(measured)
                     if not any(int(f["first"]) <= r["frame"] <= int(f["last"]) for f in chosen)] + other
            left_out = 0
        else:
            spots, shown = self._marked_spots(m, d), []
            for mo in moments:
                if str(mo.get("reason", "")).startswith((LIKELY, "one-frame defect")):
                    if mo["frame"] in spots and not spots[mo["frame"]]:
                        left_out += 1                    # only outside the delivered picture (reports before CP334)
                        continue
                    mo["rects"] = spots.get(mo["frame"], [])
                shown.append(mo)
            name = found[-1].name if found else name
        return {"moments": made + shown, "made": sum("made" in mo for mo in made), "seen": framereview.said(m)["frames"], "fixes": fixes,
                "frames": m.get("video.frames"), "fps": fps, "aspect": _pixel_aspect(m, sar), "left_out": left_out,
                "crop": (int(crop.get("left") or 0), int(crop.get("top") or 0)),
                "edges": tuple(int(crop.get(k) or 0) for k in ("left", "top", "right", "bottom")), "report": name,
                "dvd": bool(m.get("mode.dvd_reference_available") is True and m.get("video.dvd_alignment")
                            and m.artifact("dvd"))}

    @staticmethod
    def _picture_report(m, reports: Path, review: PendingReview | None = None) -> tuple[dict, str]:
        """The report of the picture check: the reviewed step's own, else the current one. ({}, "") when there is none."""
        path = next((Path(p) for p in (review.evidence if review is not None else ()) if p.endswith(".json")), None)
        if path is None:
            named = (m.artifact("quality_video_report") or {}).get("name")
            path = reports / named if named else None
        try:
            doc = json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
        except (OSError, ValueError):
            return {}, ""
        return (doc, path.name) if path is not None and isinstance(doc, dict) else ({}, "")

    @staticmethod
    def _newest_check(reports: Path) -> str:
        """When the newest finished file was checked ("" when there is none)."""
        found = sorted(reports.glob("qc-*.json")) if reports.is_dir() else []
        try:
            return str(json.loads(found[-1].read_text(encoding="utf-8")).get("created_utc") or "") if found else ""
        except (OSError, ValueError):
            return ""

    def _made_again(self, m, reports: Path, fps: float, before: str = "") -> list[dict[str, Any]]:
        """The frames made again as a person asked that nobody has looked at since, as places to look at: each with the
        pictures of its frames as captured."""
        from fstk.quality import framereview

        doc, _newer = self._fixes_report(m, reports, before)
        applied = {json.dumps(framereview.fix_key(f)): f for f in doc.get("fixes", []) if f.get("status") in ("applied", "not made")}
        marked = framereview.said(m)["spots"]
        out = []
        for fix in framereview.new_fixes(m):
            det = applied.get(json.dumps(framereview.fix_key(fix)))
            if det is None:
                continue                                 # chosen, not made yet
            first, last = int(fix["first"]), int(fix["last"])
            if det["status"] != "applied":               # it cannot be made that way: to be decided anew
                out.append({"frame": first, "last": last, "time_s": first / fps, "refused": fix,
                            "reason": f"{'These frames' if last > first else 'This frame'} could not be made as you asked: {det.get('why')}. "
                                      "Choose another way, or leave it as it is.",
                            "rects": [tuple(r) for n, rects in marked if first <= n <= last for r in rects]})
                continue
            pictures = {int(p["frame"]): str(reports / p["captured"]) for p in det.get("pictures", [])
                        if p.get("captured") and first <= int(p["frame"]) <= last and (reports / p["captured"]).is_file()}
            out.append({"frame": first, "last": last, "time_s": first / fps, "reason": str(fix.get("note") or ""),
                        "rects": [tuple(r) for n, rects in marked if first <= n <= last for r in rects] or
                        ([tuple(fix["rect"])] if fix.get("rect") else []), "made": fix, "captured": pictures,
                        "method": str(det.get("method") or "").split(",")[0], "smoother": bool(det.get("grain_flag"))})
        return out

    def remember_looks(self, episode: str | EpisodeId, *, actor: str, frames=(), everything: bool = False,
                       review: PendingReview | None = None) -> None:
        """Keep what a person has looked at, so it is not asked again. ``everything``: the picture was accepted as it is."""
        from fstk.quality import framereview

        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason="frames looked at") as m:
            fixes = []
            if everything:
                report, _name = self._picture_report(m, self.profile.root("reports", ws.episode), review)
                frames, fixes = [r["frame"] for r in framereview.flagged(report)], m.get("video.manual_fixes") or []
            value = framereview.remember(m, frames=frames, fixes=fixes)
            if value != (m.get(framereview.KEY) or {}):
                m.set(framereview.KEY, value, by=actor)

    FRAMES: ClassVar[str] = "flagged-frames"

    def frames_review(self, episode: str | EpisodeId) -> PendingReview | None:
        """The look at the frames that is open now (ADR 0054)."""
        return next((p for p in self.pending_reviews(episode) if p.review == self.FRAMES), None)

    def approve_frames(self, episode: str | EpisodeId, review: PendingReview, *, actor: str, note: str) -> Path:
        """The picture is accepted as it is: flagged frames stay, frames made again are kept."""
        path = self.decide(episode, review, decision="APPROVED", actor=actor, note=note)
        self.remember_looks(episode, actor=actor, everything=True, review=review)
        return path

    def change_frames(self, episode: str | EpisodeId, review: PendingReview, *, fixes: list[dict[str, Any]],
                      scenes: list[tuple[int, int]] | None, seen=(), kept=(), actor: str) -> Path:
        """Frame fixes (and scenes, when given) chosen before the encode: recorded, and the result they are about is turned
        down, so the run makes the picture again from the frame fixes on, in the same job. The look then opens again on what
        was made."""
        n = self._record_fixes(episode, fixes, actor=actor)
        if scenes is not None:
            self._record_scenes(episode, scenes, actor=actor)
        self._remember_choices(episode, seen, kept, fixes, actor=actor, review=review)
        return self.decide(episode, review, decision="REJECTED", actor=actor, note=f"made again with {n} frame fix(es)")

    def _remember_choices(self, episode, seen, kept, fixes, *, actor: str, review: PendingReview | None = None) -> None:
        """Frames left as they are, and frames made again that were good, are not shown as new next time; those that are to be
        made again are shown at the spot that was marked."""
        from fstk.quality import framereview

        ws = self.workspace(episode)
        with ws.store.transaction(by=actor, reason="frames looked at") as m:
            report, _name = self._picture_report(m, self.profile.root("reports", ws.episode), review)
            m.set(framereview.KEY, framereview.remember(m, frames=seen, fixes=kept, spots=framereview.spots_in(report, fixes)),
                  by=actor)

    def _settle_frames(self, episode, *, actor: str, note: str) -> None:
        """What is decided in the final review includes these frames: their own look closes with it."""
        if (p := self.frames_review(episode)) is not None:
            self.decide(episode, p, decision="APPROVED", actor=actor, note=note)

    def frame_reader(self, video: str, episode: str | EpisodeId) -> Any:
        """What reads frames for a person to look at: FFmpeg for a finished file; before the encode there is none, so the
        frames come from the script the encode reads."""
        if not str(video).endswith(".vpy"):
            return self.ffmpeg_exe()
        from fstk.quality.look import ScriptFrames
        from fstk.tools.vapoursynth import VapourSynth

        return ScriptFrames(VapourSynth.from_profile(self.profile), self.profile.root("work", EpisodeId.parse(str(episode))))

    def dvd_finder(self, episode: str | EpisodeId) -> Any:
        """(first, last, pictures, crop, picked DVD frame or None) → the DVD's frames for that place, for a look at them before
        they are chosen."""
        def find(first: int, last: int, pictures: dict, crop: tuple[int, int], pick: int | None = None) -> tuple[Any, str]:
            import tempfile

            from fstk.stages.dvdborrow import dvd_borrow

            ctx = self._ctx(episode)
            m = ctx.manifest
            if not ctx.artifact_path("dvd", m).is_file():
                raise FstkError("the DVD's file cannot be reached from this computer")
            with tempfile.TemporaryDirectory(prefix="fstk-look-") as work:
                return dvd_borrow(ctx, Path(work), first, last, pictures, head=int(m.require("video.head_trim")),
                                  pad=int(m.require("audio.pad_frames")), origin=crop, pick=pick)

        return find

    def dvd_pictures(self, episode: str | EpisodeId, frame: int, centre: int | None, reach: int = 24, cancel=None) -> dict[str, Any]:
        """The DVD's pictures around grid frame ``centre`` (None: at the same moment as ``frame``), to pick one from:
        ``pictures`` {grid frame: array} and ``place``, the grid frame of that moment."""
        import tempfile

        from fstk.stages.dvdborrow import dvd_place, dvd_strip

        ctx = self._ctx(episode)
        m = ctx.manifest
        if not ctx.artifact_path("dvd", m).is_file():
            raise FstkError("the DVD's file cannot be reached from this computer")
        place, _beyond = dvd_place(m, frame, head=int(m.require("video.head_trim")), pad=int(m.require("audio.pad_frames")))
        with tempfile.TemporaryDirectory(prefix="fstk-look-") as work:
            return {"pictures": dvd_strip(ctx, Path(work), place if centre is None else centre, reach, cancel=cancel), "place": place}

    @staticmethod
    def _marked_spots(m, reports: Path) -> dict[int, list[tuple[int, int, int, int]]]:
        """Where the quality check saw something, per delivered frame (x, y, w, h in the full picture): only the likely
        dropouts where the report says which those are. A frame whose spots all lie outside the delivered picture has none."""
        from fstk.quality.measure import in_picture

        art = m.artifact("quality_video_report") or {}
        try:
            doc = json.loads((reports / art["name"]).read_text(encoding="utf-8")) if art.get("name") else {}
            drop, crop, raster = doc.get("dropouts") or {}, (doc.get("geometry") or {}).get("crop"), doc.get("raster")
            out: dict[int, list[tuple[int, int, int, int]]] = {}
            for r in drop.get("residual") or []:
                if "likely_count" in drop and not r.get("strength"):
                    continue
                box = (int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"]))
                here = out.setdefault(int(r["frame"]), [])
                if not crop or not raster or in_picture(*box, crop, *raster):
                    here.append(box)
            return out
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def ffmpeg_exe(self) -> str:
        return str(self.profile.tool("ffmpeg"))

    def fix_draft(self, episode: str | EpisodeId, report: str) -> dict[str, Any] | None:
        """Frame fixes chosen in the final review and not yet applied, if they were chosen from this quality report."""
        try:
            doc = json.loads((self.workspace(episode).state_dir / "fix-draft.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return doc if isinstance(doc, dict) and doc.get("report") == report else None

    def keep_fix_draft(self, episode: str | EpisodeId, report: str, fixes: list[dict[str, Any]], seen: list[int]) -> None:
        from fstk.core.fsio import atomic_write_json

        with contextlib.suppress(OSError):               # a convenience: never in the way of the review
            atomic_write_json(self.workspace(episode).state_dir / "fix-draft.json",
                              {"report": report, "fixes": fixes, "seen": seen})

    def forget_fix_draft(self, episode: str | EpisodeId) -> None:
        with contextlib.suppress(OSError):
            (self.workspace(episode).state_dir / "fix-draft.json").unlink(missing_ok=True)

    @staticmethod
    def _fixes_report(m, root: Path, before: str = "") -> tuple[dict, bool]:
        """The report of the frame fixes: the current one, or the one a file checked at ``before`` was made with; and whether
        there is a newer one than that. The fixes are recorded when they are made, up to half an hour before the file that has
        them, and the window listed them beside the older file (the Mac 2026-12-29, S01E18)."""
        def read(path: Path) -> dict:
            try:
                doc = json.loads(path.read_text(encoding="utf-8"))
                return doc if isinstance(doc, dict) else {}
            except (OSError, ValueError):
                return {}

        art = m.artifact("manualfix_report") or {}
        now = read(root / art["name"]) if art.get("name") else {}
        if not before or str(now.get("created_utc") or "") <= before:
            return now, False
        for path in sorted(root.glob("frame-fixes-*.json"), reverse=True):
            doc = read(path)
            if doc and str(doc.get("created_utc") or "") <= before:
                return doc, True
        return {}, True

    def redrawn_frames(self, episode: str | EpisodeId, before: str = "") -> dict[str, Any]:
        """Every range of frames that a fix replaced in the current picture, whoever asked for it, for the Redrawn
        frames tab. ``pictures``: the kept frames in order, with the files that exist (none for work done before
        CP330). ``aspect``: a stored pixel's width over its height. ``before``: when the file that is looked at was checked;
        ``newer``: fixes were made since, which that file does not have."""
        from fstk.quality import framereview

        ws = self.workspace(episode)
        m = ws.store.load()
        root = self.profile.root("reports", ws.episode)
        doc, newer = self._fixes_report(m, root, before)
        aspect, fps = _pixel_aspect(m), _output_fps(m)

        def there(name: str | None) -> str | None:
            return str(root / name) if name and (root / name).is_file() else None

        rows = []
        for f in doc.get("fixes", []):
            if f.get("status") != "applied":
                continue
            first, last = int(f["first"]), int(f["last"])
            pics = [{"frame": int(p["frame"]), "captured": there(p.get("captured")), "redrawn": there(p.get("redrawn"))}
                    for p in f.get("pictures", [])]
            rows.append({"first": first, "last": last, "start_s": first / fps, "action": f.get("action", ""),
                         "method": f.get("method", ""), "automatic": bool(f.get("automatic")),
                         "note": f.get("note", ""), "grain": f.get("grain_ratio_vs_neighbour"),
                         "smoother": bool(f.get("grain_flag")), "key": framereview.fix_key(f),
                         "pictures": [p for p in pics if p["captured"] or p["redrawn"]]})
        return {"rows": sorted(rows, key=lambda r: r["first"]), "aspect": aspect, "newer": newer}

    def write_fix_preview_plan(self, episode: str | EpisodeId, fix: dict[str, Any]) -> Path:
        from fstk.media import manual_fix as mf

        ws = self.workspace(episode)
        frames = int(ws.store.load().get("video.frames") or 0)
        problems = mf.validate([mf.Fix.from_dict(fix)], frames=frames)
        if problems:
            raise FstkError("; ".join(problems))
        return self._one_step(ws, "fix-preview", {"fix": fix})

    def write_scene_preview_plan(self, episode: str | EpisodeId) -> Path:
        """The side-by-side clips of the video-shot scenes, for an episode finished before they were made this way."""
        return self._one_step(self.workspace(episode), "stretch-preview", {})

    def _one_step(self, ws, stage: str, params: dict[str, Any]) -> Path:
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan

        job = f"{stage}-{utc_stamp()[:15].lower()}"
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical, "job": job,
                "steps": [{"id": stage, "stage": stage, "after": [], "params": params}]}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{job}.plan.json"
        atomic_write_json(path, plan)
        return path

    def latest_fix_preview(self, episode: str | EpisodeId) -> dict[str, Any] | None:
        d = self.profile.root("reports", self.workspace(episode).episode)
        found = sorted(d.glob("fix-preview-*.json")) if d.is_dir() else []
        return json.loads(found[-1].read_text(encoding="utf-8")) if found else None

    # ---------------------------------------------------------------- queue
    def space_forecast(self):
        """Does the queue fit on its drives? (``workspace.forecast.Forecast``; measured figures only). Of a running item, what
        its later steps will write: only the step at work has its room reserved."""
        from fstk.workflow.queue import QUEUED, RUNNING
        from fstk.workspace import copies
        from fstk.workspace.forecast import Need, download_need, forecast
        from fstk.workspace.space import SpaceLedger

        needs, unknown = [], []
        intake_waiting: set[str] = set()
        for it in list(self.queue_store().items):
            if it.status not in (QUEUED, "held", RUNNING):
                continue
            label, begun = f"{it.episode.split(':')[-1]} {it.kind}", it.status == RUNNING
            left = self._steps_to_start(it)
            try:
                ep = EpisodeId.parse(it.episode)
                m = self.workspace(ep).store.load()
            except (FstkError, OSError, ValueError):
                if not begun:
                    unknown.append(label)
                continue
            sources = m.doc.get("sources") or {}
            if it.kind == "intake":
                intake_waiting.add(it.episode)
                size = (sources.get("catalog") or {}).get("selected_bytes")
                if not sources.get("archive_item"):
                    continue                                   # local captures: nothing to download
                if not size:
                    if not begun:
                        unknown.append(label)
                    continue
                folder = self.profile.episode_downloads(ep, sources)
                size = self._copies_bound(m, int(size))
                if not begun:
                    needs.append(Need(label, folder, download_need(int(size), folder)))
                if not m.artifact("stack_master") and (left is None or "stack-render" in left):         # about half of one capture (S02E08: 77 GiB each, master 33)
                    count = copies.episode_count(m) or len((sources.get("catalog") or {}).get("capture_labels") or []) or 5
                    needs.append(Need(f"{label} (combine)", self.profile.root("prores", ep),
                                      round(size / 2**30 / count / 2, 1)))
            elif it.kind in ("delivery", "reencode", "run"):
                if it.episode in intake_waiting:
                    unknown.append(label)                      # its master size is measured by that intake
                    continue
                if it.kind != "delivery":                      # the finished picture's working copy is there: a remake adds to it
                    left = {"encode", "remux"} & (left if left is not None else {"encode", "remux"} if it.kind == "reencode" else set())
                try:
                    writes = self._delivery_writes(m, combined=it.kind != "delivery" or bool(m.artifact("stack_master")), left=left)
                except FstkError:
                    if it.kind != "run":
                        unknown.append(label)
                    continue
                needs += [Need(f"{label} ({step})", self.profile.root(root, ep), gib) for step, root, gib in writes]
        ledger = SpaceLedger.for_profile(self.profile)
        try:
            reservations = ledger.reservations()
        except (FstkError, OSError):
            reservations = []
        return forecast(needs, unknown, reserve_gib=self.profile.limits.min_free_gb, reservations=reservations)

    def queue_store(self):
        from fstk.workflow.queue import QueueStore

        if getattr(self, "_queue_store", None) is None:
            self._queue_store = QueueStore(self.profile.data_root / "queue.json")
            self._queue_store.pair_resolver = self.pair_parts
        return self._queue_store

    def pair_parts(self, episode: str | EpisodeId) -> list[str] | None:
        """The linked pair this episode belongs to, in story order (a special extended episode), else None."""
        from fstk.workspace.episodes import pair_of

        store = self.workspace(episode).store
        link = pair_of(store.load()) if store.exists() else None
        if not link or not all(self.workspace(p).store.exists() for p in link["parts"]):
            return None                                     # the other part was removed: run this one on its own
        return list(link["parts"])

    def localize_adopted(self, episode: str | EpisodeId) -> dict[str, str]:
        """An adopted episode downloads to this machine's default folder, not to the sender's (see
        ``SharedTree.localize_downloads``). Quiet when there is nothing to do or no shared folder."""
        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        try:
            tree = self.shared_tree()
            return tree.localize_downloads(ep) if tree is not None else {}
        except (FstkError, OSError, ValueError):
            LOG_SETTINGS.exception("could not move %s's download folder to this machine's default", ep)
            return {}

    def queue_plan(self, episode: str, kind: str) -> Path:
        """The plan a queue item runs, written when it starts (so it sees what earlier work measured)."""
        if kind == "intake":
            return self.write_intake_plan(episode)
        if kind == "delivery":
            return self.write_delivery_plan(episode)
        if kind == "reencode":
            return self.write_reencode_plan(episode)
        if kind == "run":
            raise FstkError("the plan this work was started with is gone; start it again from the episode view")
        raise FstkError(f"unknown queue task {kind!r}")

    def enqueue_plan(self, plan_path: str | Path):
        """Put a written plan in the queue (every run goes through it, ADR 0009). Returns (item, new)."""
        from fstk.workflow.engine import load_plan

        plan = load_plan(plan_path)
        return self.queue_store().add_plan(str(EpisodeId.parse(plan["episode"])), plan_path, plan["job"])

    def queue_runner(self, *, actor: str):
        from fstk.workflow.queue import QueueRunner

        def factory(plan_path, events, priority):
            return Engine(self.profile, load_plan(plan_path), actor=actor, events=events, priority=priority)

        runner = QueueRunner(self.queue_store(), planner=self.queue_plan, engine_factory=factory,
                             timings=self.timings())
        runner.dvd_gate = self.dvd_wait
        runner.nothing_to_do = self.nothing_to_prepare
        runner.overtaken = self.overtaken
        runner.media_gate = self.media_coming       # a taken-over episode waits for its media to come over
        runner.bytes_hints, runner.size_hints = self.bytes_hints, self.size_hints
        runner.download_queues = self.download_queues
        return runner

    def download_queues(self, episode: str) -> object:
        """What this episode's download takes turns on (Settings › Processing): its drive, or everything. None: it waits
        for nobody (its drive is an SSD), or has nothing left to fetch (a local capture folder, or a run whose download
        is done)."""
        from fstk.workflow.engine import capture_drive
        from fstk.workflow.queue import ONE_AT_A_TIME
        from fstk.workspace import drivekind

        turns = self.app_prefs()["download_turns"]
        if turns == "all":
            return None
        ep = EpisodeId.parse(str(episode))
        sources = self.workspace(ep).store.load().doc["sources"]
        if not sources.get("archive_item"):
            return None
        jobs = [j for j in self.jobs(ep) if j.startswith("intake-")]
        if jobs:
            with contextlib.suppress(OSError, ValueError):
                step = (self.job_state(ep, jobs[-1]).get("steps") or {}).get("download") or {}
                if step.get("status") in ("passed", "skipped"):
                    return None
        if turns == "one":
            return ONE_AT_A_TIME
        folder = str(self.profile.episode_downloads(ep, sources))
        drive, sort = self._drives.get(folder) or (None, "")
        if drive is None:                               # asked once: a busy drive can take seconds to answer
            drive, sort = capture_drive(self.profile, ep, sources), drivekind.kind(folder)
            self._drives[folder] = (drive, sort)
            LOG_SETTINGS.info("the drive of %s is %s", folder, {drivekind.SSD: "an SSD: its downloads run side by side",
                              drivekind.HDD: "a hard disk"}.get(sort, "of a kind it does not say"))
        return None if sort == drivekind.SSD else ("drive", drive)

    @staticmethod
    def sleep_command(os_name: str | None = None) -> list[str]:
        import platform

        system = os_name or platform.system()
        if system == "Windows":
            return ["powershell", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "[System.Windows.Forms.Application]::SetSuspendState('Suspend', $false, $false)"]
        if system == "Darwin":
            return ["pmset", "sleepnow"]
        return ["systemctl", "suspend"]

    def sleep_computer(self) -> None:
        import subprocess

        LOG_SETTINGS.info("queue done: putting the computer to sleep")
        subprocess.Popen(self.sleep_command(), **process.hidden())

    # ---------------------------------------------------------------- settings
    APP_PREFS: ClassVar[dict[str, Any]] = {"operator": "", "notifications": True, "catalog_refresh_days": 30, "log_level": "INFO",
                 "priority": "below_normal", "progress_columns": {}, "pane_sizes": {},
                 "keep_awake": True,          # no sleep while work runs, on mains power only (CP276)
                 "restart_when_idle": False, "lossless_intermediate": False, "copies_default": 5,
                 "developer_mode": False,
                 "skip_reviews": False,       # no step waits for a person's judgment (ADR 0031)
                 "direct_link": True,         # tell the other computers' apps directly what changed (ADR 0045)
                 "auto_share": False,         # send episodes to faster computers, take them from slower ones (ADR 0036)
                 "auto_share_captures": False,        # … also before they are combined, with their captures
                 "download_turns": "drive",   # one episode at a time to each hard disk; "one" in all, or "all" at once (ADR 0044)
                 "carry_on": True,            # the run works on while a review waits, and redoes it if rejected (ADR 0034)
                 "delete_captures": False,    # delete an episode's captures by itself once nothing needs them (CP301)
                 "dvd_copy": False,           # copy a chosen DVD into the episode's working folder (CP301)
                 # Orc's Dropout Correction: "all" = every episode, stacked ones too (the default since 2026-12-22);
                 # "single" = only one capture and discs that are not Star Trek; "auto" = saved before that, reads as on
                 "dropout_correction": "all",
                 # the drive check's blocking warnings already shown on this computer (written at start-up; Mac
                 # 2026-12-12: undeclared, it made every later Settings save fail with "unknown app setting(s)")
                 "volume_advice_seen": [],
                 "how_to_seen": []}            # kinds of review whose "What to look for" was shown once (CP273)

    #: settings of older versions. "one_download" was on by default and every saved Settings wrote it down, so what is
    #: saved does not say that anybody chose it
    RETIRED_PREFS = frozenset({"one_download", "downloads_in_turn"})

    def dropouts_every_episode(self) -> bool:
        """The app setting runs Orc's Dropout Correction on stacked episodes too (CP216)."""
        from fstk.workflow.plans import dropouts_setting

        return dropouts_setting(self.profile.ui)

    def app_prefs(self) -> dict[str, Any]:
        return {**self.APP_PREFS, **{k: v for k, v in (self.profile.ui or {}).items() if k not in self.RETIRED_PREFS}}

    def save_app_prefs(self, prefs: dict[str, Any]) -> None:
        from fstk.tools.process import PRIORITIES

        merged = {**self.app_prefs(), **prefs}
        unknown = sorted(set(merged) - set(self.APP_PREFS))
        if unknown:
            raise FstkError(f"unknown app setting(s) {unknown}")
        if merged["log_level"] not in ("INFO", "DEBUG", "WARNING"):
            raise FstkError("log level must be INFO, DEBUG or WARNING")
        if merged["priority"] not in PRIORITIES:
            raise FstkError(f"process priority must be one of {PRIORITIES}")
        if not isinstance(merged["progress_columns"], dict):
            raise FstkError("progress column widths must be a mapping of column name to width")
        if not isinstance(merged["pane_sizes"], dict):
            raise FstkError("pane sizes must be a mapping of pane name to sizes")
        if not (1 <= int(merged["catalog_refresh_days"]) <= 365):
            raise FstkError("catalog check interval must be 1–365 days")
        if not (isinstance(merged["how_to_seen"], list) and all(isinstance(x, str) for x in merged["how_to_seen"])):
            raise FstkError("the reviews already explained must be a list of names")
        if not (isinstance(merged["volume_advice_seen"], list)
                and all(isinstance(x, str) for x in merged["volume_advice_seen"])):
            raise FstkError("the drive warnings already shown must be a list of names")
        if merged["dropout_correction"] not in ("single", "auto", "all"):
            raise FstkError("dropout correction is single (one capture and other discs) or all (every episode)")
        if not isinstance(merged["keep_awake"], bool):
            raise FstkError("keeping the computer awake is on or off")
        if not isinstance(merged["direct_link"], bool):
            raise FstkError("talking to the other computers directly is on or off")
        if not isinstance(merged["auto_share"], bool):
            raise FstkError("auto_share must be true or false")
        if not isinstance(merged["auto_share_captures"], bool):
            raise FstkError("auto_share_captures must be true or false")
        if merged["download_turns"] not in ("drive", "one", "all"):
            raise FstkError("downloads take turns per drive (drive), one episode at a time (one) or not at all (all)")
        if not isinstance(merged["carry_on"], bool):
            raise FstkError("carrying on while a review waits is on or off")
        if not isinstance(merged["skip_reviews"], bool):
            raise FstkError("skipping human reviews is on or off")
        if not isinstance(merged["delete_captures"], bool) or not isinstance(merged["dvd_copy"], bool):
            raise FstkError("deleting captures and copying the DVD are on or off")
        if not isinstance(merged["developer_mode"], bool):
            raise FstkError("developer mode is on or off")
        if type(merged["copies_default"]) is not int or not (1 <= merged["copies_default"] <= 12):
            raise FstkError("the captures setting must be a whole number from 1 to 12")
        self.profile.ui = {k: merged[k] for k in self.APP_PREFS}
        self.profile.save()
        apply_app_prefs(self.profile)

    def save_limits(self, *, min_free_gb: float) -> None:
        if not (min_free_gb > 0):
            raise FstkError("the free-space reserve must be more than 0 GiB")
        self.profile.limits.min_free_gb = float(min_free_gb)
        self.profile.save()

    def save_tools(self, tools: dict[str, str]) -> None:
        self.profile.tools = {k: v for k, v in tools.items() if v.strip()}
        self.profile.save()

    def tool_status(self) -> list[dict[str, str]]:
        from fstk.tools.requirements import check_requirements

        return check_requirements(self.profile)

    def output_defaults(self) -> dict[str, dict[str, Any]]:
        from fstk.config.output import machine_defaults

        return machine_defaults(self.profile)

    def save_output_defaults(self, group: str, values: dict[str, Any]) -> None:
        from fstk.config.output import DEFAULTS, validate_group

        problems = validate_group(group, values)
        if problems:
            raise FstkError("; ".join(problems))
        self.profile.output = {**(self.profile.output or {}), group: {**DEFAULTS[group], **values}}
        self.profile.save()

    def project_output(self, episode: str | EpisodeId) -> dict[str, dict[str, Any]]:
        """This episode's own groups only (a group missing here uses the machine defaults)."""
        return dict(self.workspace(episode).store.load().get("settings.output") or {})

    def output_override_info(self, episode: str | EpisodeId) -> dict[str, Any] | None:
        """How this episode's own output settings differ from the machine defaults, or None if it has none.

        ``{"set_utc", "by", "groups": {group: [(setting, own, default), …]}, "same": [group, …]}``. ``set_utc`` is
        when the override was last saved, so a later change to the defaults can be told apart from it.
        """
        from fstk.config.output import DEFAULTS

        m = self.workspace(episode).store.load()
        entry = m.entry("settings.output")
        own = (entry or {}).get("value") or {}
        if not own:
            return None
        defaults = self.output_defaults()
        groups: dict[str, list[tuple[str, Any, Any]]] = {}
        same: list[str] = []
        for group, values in own.items():
            full = {**DEFAULTS.get(group, {}), **values}
            diffs = [(k, v, defaults.get(group, {}).get(k)) for k, v in sorted(full.items())
                     if defaults.get(group, {}).get(k) != v]
            if diffs:
                groups[group] = diffs
            else:
                same.append(group)
        return {"set_utc": entry.get("utc", ""), "by": entry.get("by", ""), "groups": groups, "same": same,
                "defaults_changed_since": self._defaults_changed_since(entry.get("utc", ""))}

    def _defaults_changed_since(self, utc: str) -> bool:
        """Were the machine defaults saved after this moment? (The profile file's own time is the evidence.)"""
        from fstk.core.timeutil import parse_utc

        try:
            when = parse_utc(utc).timestamp()
            return bool(self.profile.path and self.profile.path.stat().st_mtime > when + 1)
        except (ValueError, OSError):
            return False

    def save_project_output(self, episode: str | EpisodeId, group: str, values: dict[str, Any] | None, *,
                            actor: str) -> None:
        """Set this episode's own settings for one group, or ``None`` to go back to the machine defaults."""
        from fstk.config.output import DEFAULTS, describe_audio, describe_video, effective, validate_group

        if values is not None:
            problems = validate_group(group, values)
            if problems:
                raise FstkError("; ".join(problems))
        ws = self.workspace(episode)
        current = dict(ws.store.load().get("settings.output") or {})
        if values is None:
            if group not in current:
                return
            current.pop(group)
        else:
            current[group] = {**DEFAULTS[group], **values}
        with ws.store.transaction(by=actor, reason=f"{group} output settings changed for this episode") as m:
            if current:
                m.set("settings.output", current, by=actor, note=f"{group}: "
                      + ("this episode's own settings" if values is not None else "back to the defaults"))
            else:
                m.unset("settings.output", by=actor, reason=f"{group}: back to the defaults")
            s = effective(self.profile, m)
        LOG_SETTINGS.info("episode=%s %s settings: %s", ws.episode, group,
                          describe_video(s) if group == "video" else describe_audio(s))

    def output_summary(self, episode: str | EpisodeId | None = None) -> dict[str, str]:
        from fstk.config.output import describe_audio, describe_video, effective

        m = self.workspace(episode).store.load() if episode else None
        s = effective(self.profile, m)
        has_51 = None
        if m is not None:
            tracks = m.get("deliverable.mux_tracks")
            has_51 = ("51" in tracks) if tracks else None
        return {"video": describe_video(s), "audio": describe_audio(s, has_51=has_51),
                "overridden": ", ".join(s.overridden)}

    def available_encoders(self) -> set[str]:
        """FFmpeg encoder names this machine's FFmpeg offers (empty if FFmpeg cannot be run)."""
        import subprocess

        if getattr(self, "_encoders", None) is None:
            try:
                exe = str(self.profile.tool("ffmpeg"))
                text = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True,
                                      timeout=20, **process.hidden()).stdout
                self._encoders = {line.split()[1] for line in text.splitlines()
                                  if len(line.split()) > 1 and line.startswith(" ") and line.split()[0][:1] in "VA"}
            except Exception:  # missing tool, timeout: treat as unknown
                self._encoders = set()
        return self._encoders

    def has_encode(self, episode: str | EpisodeId) -> bool:
        return bool(self.workspace(episode).store.load().artifact("padfixed_video"))

    def write_reencode_plan(self, episode: str | EpisodeId) -> Path:
        """A fresh encode from the master with the current output settings: encode → remux → QC → report.
        Nothing earlier is redone; the previous files are kept (new revisions are numbered)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan
        from fstk.workflow.plans import ENCODE_BYTES_PER_OUTPUT_FRAME

        ws = self.workspace(episode)
        m = ws.store.load()
        if not m.artifact("padfixed_video"):
            raise FstkError("this episode has not been encoded yet; its first encode will use these settings")
        frames = int(m.get("video.frames") or 0)
        job = f"reencode-{utc_stamp()[:15].lower()}"
        chain = [("encode", "encode-final"), ("remux", "remux"), ("qc", "qc-report"),
                 ("episode-report", "episode-report"), *_pair_join_step(ws.store.load())]
        steps, prev = [], None
        for sid, stage in chain:
            params: dict[str, Any] = {}
            if stage == "encode-final":
                params = {"planned_gib": round(frames * ENCODE_BYTES_PER_OUTPUT_FRAME / 2**30, 2),
                          "estimate_basis": f"{frames} output frames × {ENCODE_BYTES_PER_OUTPUT_FRAME} B "
                                            "(raised by the encoder's own estimate when larger)"}
            steps.append({"id": sid, "stage": stage, "after": [prev] if prev else [], "params": params})
            prev = sid
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical, "job": job, "steps": steps}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{job}.plan.json"
        atomic_write_json(path, plan)
        return path

    def write_join_plan(self, episode: str | EpisodeId) -> Path:
        """Only the join of a two-part story's approved parts (Part II's ``pair-join``), nothing redone. For a pair
        whose deliveries were finished before the join existed, or to make the joined file again (CP161)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan

        ws = self.workspace(episode)
        joins = _pair_join_step(ws.store.load())
        if not joins:
            raise FstkError("only Part II of a linked two-part story, or the last side of a film on several sides, is "
                            "joined; choose that one")
        from fstk.workflow.queue import ATTENTION, HELD, QUEUED, RUNNING

        for it in reversed(self.queue_store().items):     # a join already waiting, running or stopped: that one again
            if (it.episode == ws.episode.canonical and it.job.startswith("join-") and it.plan
                    and it.status in (QUEUED, RUNNING, HELD, *ATTENTION) and Path(it.plan).is_file()):
                return Path(it.plan)
        job = f"join-{ws.episode.slug}-{utc_stamp()[:15].lower()}"
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical, "job": job,
                "steps": [{"id": joins[0][0], "stage": joins[0][1], "after": [], "params": {}}]}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{job}.plan.json"
        atomic_write_json(path, plan)
        return path

    def join_label(self, episode: str | EpisodeId) -> str:
        """"Join the two parts" or "Join the sides" for the project that joins, else ""."""
        try:
            joins = _pair_join_step(self.workspace(episode).store.load())
        except (FstkError, OSError, ValueError):
            return ""
        return {"pair-join": "Join the two parts", "side-join": "Join the sides"}.get(joins[0][0], "") if joins else ""

    def is_second_part(self, episode: str | EpisodeId) -> bool:
        try:
            return bool(_pair_join_step(self.workspace(episode).store.load()))
        except (FstkError, OSError, ValueError):
            return False

    def write_fixes_plan(self, episode: str | EpisodeId, *, fixes: list[dict[str, Any]], actor: str, seen=(), kept=()) -> Path:
        """Record the operator's frame fixes and plan a fresh encode from the master with them:
        frame-fixes → video-quality → encode-final → remux → qc-report → episode-report. ``seen``: frames left as they are;
        ``kept``: frames made again that are good."""
        self._record_fixes(episode, fixes, actor=actor)
        self._remember_choices(episode, seen, kept, fixes, actor=actor)
        self._settle_frames(episode, actor=actor, note="decided in the final review")
        return self._write_remake_plan(self.workspace(episode), "frame-fixes")

    def _record_fixes(self, episode: str | EpisodeId, fixes: list[dict[str, Any]], *, actor: str) -> int:
        from fstk.media import manual_fix as mf

        ws = self.workspace(episode)
        m = ws.store.load()
        parsed = [mf.Fix.from_dict(f) for f in fixes]
        problems = mf.validate(parsed, frames=int(m.get("video.frames") or 0))
        if problems:
            raise FstkError("; ".join(problems))
        with ws.store.transaction(by=actor, reason="frame fixes chosen in a review") as w:
            w.set("video.manual_fixes", [f.as_dict() for f in sorted(parsed, key=lambda f: f.first)], by=actor,
                  note=f"{len(parsed)} fix(es) chosen by eye")
        return len(parsed)

    def _write_remake_plan(self, ws, name: str, *, trim: bool = False) -> Path:
        """The finished file made again from the frame fixes on (``trim``: from the encode script on)."""
        from fstk.core.fsio import atomic_write_json
        from fstk.core.timeutil import utc_stamp
        from fstk.workflow.engine import PLAN_SCHEMA, validate_plan

        m = ws.store.load()
        frames = int(m.get("video.frames") or 0)
        job = f"{name}-{utc_stamp()[:15].lower()}"
        chain = [*([("video-trim", "video-trim")] if trim else []), ("frame-fixes", "frame-fixes"),
                 ("video-quality", "video-quality"), ("encode", "encode-final"),
                 ("remux", "remux"), ("qc", "qc-report"), ("episode-report", "episode-report"), *_pair_join_step(m)]
        steps, prev = [], None
        for sid, stage in chain:
            params: dict[str, Any] = {}
            if stage == "encode-final":
                params = {"planned_gib": round(frames * 110_000 / 2**30, 2),
                          "estimate_basis": f"{frames} output frames × 110000 B (typical output ≈ 72 KB/frame)"}
            steps.append({"id": sid, "stage": stage, "after": [prev] if prev else [], "params": params})
            prev = sid
        plan = {"schema": PLAN_SCHEMA, "episode": ws.episode.canonical, "job": job, "steps": steps}
        validate_plan(plan)
        path = ws.state_dir / "plans" / f"{job}.plan.json"
        atomic_write_json(path, plan)
        return path

    def qc_result(self, path: str | Path) -> dict[str, Any]:
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def delivery_review_for(self, episode: str | EpisodeId, report: str | Path) -> PendingReview | None:
        """The pending ``delivery`` review whose evidence includes this QC report, if any."""
        want = str(Path(report))
        for p in self.pending_reviews(episode):
            if p.review == "delivery" and want in p.evidence:
                return p
        return None

    # ---------------------------------------------------------------- run
    def run_plan(self, plan_path: str | Path, *, actor: str,
                 events: Callable[[dict], None] | None = None,
                 on_engine: Callable[[Engine], None] | None = None) -> tuple[Engine, dict[str, Any]]:
        """Run a plan synchronously (call from a worker thread). Returns the engine and state.

        ``on_engine`` is called with the engine before it starts, so the caller can pause or cancel it."""
        engine = Engine(self.profile, load_plan(plan_path), actor=actor, events=events)
        if on_engine:
            on_engine(engine)
        return engine, engine.run()

    def recheck_space(self, episode: str | EpisodeId, job: str, *, events=None, engine=None) -> dict[str, Any]:
        """Re-measure free space for the steps of ``job`` blocked by it and unblock those that now fit.

        Uses the running engine when one is passed (it launches an unblocked step at once); otherwise edits the
        saved job state under the job lock."""
        self.localize_adopted(episode)
        if self._copies_on_disk(self.workspace(episode).store.load()):
            with contextlib.suppress(FstkError):
                self.record_copies_choice(episode)          # captures that came into the folder since
        if engine is not None:
            return engine.recheck_space()
        plan = self.job_plan(episode, job)
        if plan is None:
            raise FstkError(f"no saved plan for job {job}")
        eng = Engine(self.profile, plan, actor="space-recheck", events=events)
        try:
            return eng.recheck_space_offline()
        except LockHeldError as exc:
            pid = self.job_runner(episode, job)
            raise FstkError(
                "This job is running in another FromStunToKill window or process"
                + (f" (pid {pid})" if pid else "") + ", so its steps cannot be changed from here. Use the Refresh icon "
                "in that window, or close it (or wait for it to finish) and try again.") from exc

    def requeue_after_space(self, episode: str | EpisodeId, job: str | None = None) -> bool:
        """The job's steps that disk space blocked now fit (re-checked on the Progress tab): its queue item, stopped
        as blocked by space, waits in the queue again, as the Queue tab's re-check does. Without this the step read
        "pending" while the item stayed blocked and nothing started (Legion 2026-12-02). ``job`` None: every such
        item of the episode (its media came over, so what it downloads shrank). True if an item was put back."""
        from fstk.workflow.queue import BLOCKED

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        store = self.queue_store()
        back = False
        for it in list(store.items):
            if (it.episode == ep.canonical and (job is None or it.job == job) and it.status == BLOCKED
                    and "SPACE FAIL" in (it.detail or "")):
                store.retry(it.id)
                back = True
        return back

    def recheck_queue_space(self, runner, *, only: set[str] | None = None) -> list[dict]:
        """The Refresh icon of the queue: re-measure free space for every item that stopped as blocked by it.

        An item whose saved job has steps blocked by space gets them re-checked (as the Progress tab does); the item
        goes back to waiting when they now fit, and shows the fresh numbers when they do not. An item with no saved
        job to check (it stopped before its first step) simply waits again: the run checks space before it writes
        anything. Returns [{"item", "episode", "kind", "ok", "text"}] for the items looked at. ``only``: these item ids."""
        from fstk.workflow.queue import BLOCKED

        out: list[dict] = []
        store = runner.store
        for it in list(store.items):
            if it.status != BLOCKED or "SPACE FAIL" not in (it.detail or "") or (only is not None and it.id not in only):
                continue
            checks: dict[str, Any] | None = None
            if it.job:
                try:
                    checks = self.recheck_space(it.episode, it.job)
                except FstkError as exc:
                    out.append({"item": it.id, "episode": it.episode, "kind": it.kind, "ok": False,
                                "text": str(exc)})
                    continue
            bad = [c for c in (checks or {}).values() if not c.ok]
            if bad:
                with store.lock:
                    it.detail = bad[0].describe()
                    store.save()
                out.append({"item": it.id, "episode": it.episode, "kind": it.kind, "ok": False,
                            "text": bad[0].describe()})
                continue
            store.retry(it.id)
            out.append({"item": it.id, "episode": it.episode, "kind": it.kind, "ok": True,
                        "text": "enough space now: waiting in the queue again"})
        return out

    def space_is_back(self, runner) -> list[dict]:
        """Once a minute, off the window's thread: items stopped for disk space that now fit wait in the queue again
        by themselves (Legion 2026-12-25: S02E12 stood blocked beside 365 GiB free, and the computer did nothing).
        The same answers as ``recheck_queue_space``.

        Cheap while nothing changed: the figures of the message are compared with the drive, and only an item that
        fits by them is planned again. In queue order, each counting what those before it will write. An item put back
        is left alone for ``SPACE_AGAIN_S``: one that stops again must not go round every minute. Only for the queue
        this app runs, and not while the person has stopped it."""
        from fstk.workflow.queue import BLOCKED, QUEUED
        from fstk.workspace.space import SpaceLedger, asked_for, nearest_existing_dir, volume_key

        if not runner.running or runner.other_runner() is not None:
            return []
        items = list(runner.store.items)
        blocked = [it for it in items if it.status == BLOCKED and "SPACE FAIL" in (it.detail or "")]
        self._space_back = {k: v for k, v in self._space_back.items() if any(i.id == k for i in items)}
        if not blocked:
            return []
        now = time.monotonic()
        taken: dict[str, float] = {}                 # drive → GiB of items put back that have not started yet
        for it in items:
            if it.status == QUEUED and it.id in self._space_back:
                _when, volume, gib = self._space_back[it.id]
                taken[volume] = taken.get(volume, 0.0) + gib
        ledger = SpaceLedger.for_profile(self.profile)
        out: list[dict] = []
        for it in blocked:
            if it.id in self._space_back and now - self._space_back[it.id][0] < SPACE_AGAIN_S:
                continue
            volume, gib = "", 0.0
            try:
                if self.frozen_reason(it.episode):
                    continue                          # handed to another computer
                if it.kind == "intake" and self.nothing_to_prepare(it.episode):
                    continue                          # it came here combined: hundreds of GiB nobody needs (S01E03)
                if want := asked_for(it.detail):
                    volume, gib = volume_key(nearest_existing_dir(want[0])), want[1]
                    if not ledger.check(want[0], gib + taken.get(volume, 0.0)).ok:
                        continue
                found = self.recheck_queue_space(runner, only={it.id})
            except (FstkError, OSError, ValueError) as exc:
                LOG_SETTINGS.info("space for %s %s not measured: %s", it.episode, it.kind, exc)
                continue
            self._space_back[it.id] = (now, volume, gib)
            if any(r["ok"] for r in found):
                taken[volume] = taken.get(volume, 0.0) + gib
            out += found
        return out

    def current_job(self, episode: str | EpisodeId) -> str | None:
        """The job that speaks for the episode now, which the Progress tab, the run picker and the episode list all
        show: the job the queue is running; else one a live process here is running (another window); else the job a
        waiting or stopped queue item will carry on; else the newest. (Flex 2026-11-30: the tab showed a dead job
        started in the window while the queue ran another job of the same episode.)"""
        from fstk.workflow.queue import RUNNING

        jobs = self.jobs(episode)
        if not jobs:
            return None
        item = self.queue_item(episode)
        if item is not None and item.status == RUNNING and item.job in jobs:
            return item.job
        for job in jobs:
            if self.job_runner(episode, job):
                return job
        if item is not None and item.job in jobs:
            return item.job
        runs = self.runs(episode)
        return runs[0][0] if runs else jobs[-1]

    def job_runner(self, episode: str | EpisodeId, job: str) -> int | None:
        """pid of a live process on this machine that is running ``job`` (its lock is held), else None."""
        from fstk.core.fsio import read_lock

        info = read_lock(self.workspace(episode).job_dir(job) / ".job.lock")
        if info and info.pid and info.local_process_alive:
            return info.pid
        return None

    def removal_plan(self, episode: str | EpisodeId):
        from fstk.workspace.removal import plan_removal

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(episode)
        try:
            manifest = self.workspace(ep).store.load()
        except FstkError:
            manifest = None
        return plan_removal(self.profile, ep, manifest)

    def taken_over_by(self, episode: str | EpisodeId) -> str:
        """The device this machine's hand-off of the episode went to, once that device has taken it over ("" while
        not handed off, or not taken over yet). Removing the episode here is then allowed (Flex 2026-12-01)."""
        ep = EpisodeId.parse(str(episode))
        tree = self.shared_tree()
        if tree is None:
            return ""
        with contextlib.suppress(OSError, ValueError, FstkError):
            record = tree.handoff_record(ep)
            to = str((record or {}).get("to") or "")
            if to and to in tree.adopted_by(ep):
                return to
        return ""

    def remove_episode(self, episode: str | EpisodeId, scope: str | set[str] | frozenset[str],
                       actor: str = "ui", *, handed_over: bool = False) -> list[str]:
        from fstk.workspace.removal import remove_episode

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(episode)
        try:
            manifest = self.workspace(ep).store.load()
        except FstkError:
            manifest = None
        store = self.queue_store()
        if any(i.episode == str(ep) and i.status == "running" for i in store.items):
            raise FstkError(f"{ep} is running in the queue. Stop that item (Queue tab) before removing the episode. "
                            "Nothing was deleted.")
        taken = "" if handed_over else self.taken_over_by(ep)
        removed = remove_episode(self.profile, ep, scope, manifest, actor=actor,
                                 handed_over=handed_over or bool(taken))
        tree = self.shared_tree()
        with contextlib.suppress(OSError, FstkError):
            if tree is not None and taken and not self.profile.episode_state_dir(ep).is_dir():
                tree.mark_released(ep, {"device": taken})          # the project went: it lives there now
            elif tree is not None and not taken and not handed_over:
                tree.mark_removed(ep)                              # nothing works on it here: peers stop seeing it active
        store.drop_episode(str(ep))                    # its waiting queue items would only fail now
        return removed

    def job_plan_path(self, episode: str | EpisodeId, job: str) -> Path | None:
        """Where the plan a job ran is saved (what ``run_plan`` resumes from), or None."""
        for path in (self.workspace(episode).job_dir(job) / "plan.json",
                     self.workspace(episode).state_dir / "plans" / f"{job}.plan.json"):
            if path.is_file():
                return path
        return None

    def restart_from(self, episode: str | EpisodeId, job: str, step_id: str, actor: str) -> tuple[Path, list[str]]:
        """"Restart from here": ``step_id`` of ``job`` runs again and the steps after it are made stale (they are
        kept only if it gives exactly the same result). Returns the plan to run and the steps affected."""
        from fstk.core.fsio import atomic_write_json
        from fstk.workflow.engine import SOUND_CHOICE, restart_from, with_sound_choice

        if self.job_runner(episode, job):
            raise FstkError(f"{job} is running in another window; stop it there first")
        ws = self.workspace(episode)
        plan, path = self.job_plan(episode, job), self.job_plan_path(episode, job)
        state_path = ws.job_dir(job) / "state.json"
        if plan is None or path is None or not state_path.is_file():
            raise FstkError(f"no saved job {job} for {episode}")
        from fstk.workflow.engine import retired_steps, retired_steps_message

        retired = retired_steps(plan)
        if retired:                    # an older app's plan: refuse before any state is marked to run again
            raise FstkError(retired_steps_message(job, retired))
        state = json.loads(state_path.read_text(encoding="utf-8"))
        added = step_id == SOUND_CHOICE and job.startswith("delivery") and with_sound_choice(plan, state)
        affected = restart_from(plan, state, step_id, ws.store.load(), actor=actor)
        if added:                       # the state names its plan by content: every saved copy of it changes with it
            for saved in {path, ws.job_dir(job) / "plan.json", ws.state_dir / "plans" / f"{job}.plan.json"}:
                if saved.is_file():
                    atomic_write_json(saved, plan)
        atomic_write_json(state_path, state)
        return path, affected

    def job_plan(self, episode: str | EpisodeId, job: str) -> dict[str, Any] | None:
        """The plan a job ran (copy saved beside its state), or None."""
        for path in (self.workspace(episode).job_dir(job) / "plan.json",
                     self.workspace(episode).state_dir / "plans" / f"{job}.plan.json"):
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8"))
        return None

    def timings(self):
        from fstk.workflow.progress import Timings

        return Timings(self.profile.data_root / "timings.json")

    def progress_tracker(self, plan: dict):
        """A progress view of ``plan`` with this machine's timings and the bytes its downloads will move."""
        from fstk.workflow.progress import ProgressTracker

        tracker = ProgressTracker(plan, timings=self.timings())
        with contextlib.suppress(Exception):               # an estimate, never a reason not to show progress
            tracker.bytes_hint = self.bytes_hints(plan)
        with contextlib.suppress(Exception):
            tracker.size_hint = self.size_hints(plan)
        return tracker

    def bytes_hints(self, plan: dict) -> dict[str, int]:
        """{step id: bytes} for the plan's downloads: what the Archive item's chosen files still need here."""
        steps = [s["id"] for s in plan.get("steps") or [] if s.get("stage") == "archive-download"]
        if not steps:
            return {}
        left = self.download_left(plan["episode"])
        return {} if left is None else {sid: left for sid in steps}

    def size_hints(self, plan: dict) -> dict[str, int]:
        """{step id: captures it will work on}, for steps whose time depends on that and that have not started. With the
        download still to do, all captures but the last are prepared during it (ADR 0032)."""
        ep = EpisodeId.parse(str(plan["episode"]))
        m = self.workspace(ep).store.load()
        from fstk.workspace.copies import episode_count, in_use

        steps = plan.get("steps") or []
        loads = any(s.get("stage") == "archive-download" for s in steps)
        captures = in_use(m) or episode_count(m)
        if not captures:
            return {}
        prepared = 1 if loads else captures
        n = {"stack-reference": prepared, "efm-decode": prepared, "stack-render": captures}
        return {s["id"]: n[s["stage"]] for s in steps if s.get("stage") in n}

    def download_left(self, episode: str | EpisodeId) -> int | None:
        """Bytes the episode's download still has to fetch: the catalog's download size less what its capture folder
        already holds. None when it cannot tell (no catalog entry, a local-source episode)."""
        ep = EpisodeId.parse(str(episode))
        sources = self.workspace(ep).store.load().doc["sources"]
        if not sources.get("archive_item"):
            return None
        entry = next((e for e in self.catalog().entries if e.identifier == sources["archive_item"]), None)
        if entry is None or not entry.selected_bytes:
            return None
        have = sum((self._files_shown(self.profile.episode_downloads(ep, sources)) or {}).values())
        return max(0, int(entry.selected_bytes) - have)

    def download_estimate(self, episode: str | EpisodeId) -> str:
        """How long the episode's download would take here: "about 2 h 20 min at this machine's usual 50 MB/s",
        "no estimate yet" (never downloaded here), "" (nothing to download, or it cannot tell)."""
        from fstk.core.rate import ARCHIVE, at_usual

        left = self.download_left(episode)
        return at_usual(left, self.timings().usual_rate(ARCHIVE)) if left else ""

    def usual_rates(self) -> dict[str, float]:
        """This machine's usual speed per route (bytes/s), measured ones only."""
        from fstk.core.rate import DIRECT, ROUTES

        t = self.timings()
        pairs = [r for r in t.rates if r.startswith(f"{DIRECT}@")]          # what came directly from each computer
        return {r: v for r in [*ROUTES, *pairs] if (v := t.usual_rate(r))}

    # ---------------------------------------------------------------- start-up
    #: folders of an episode in which no lock is ever taken
    NO_LOCKS_IN = frozenset({"logs", "reports", "evidence", "references", "approvals"})
    #: lock files the app takes while it works; each names the process that holds it
    LOCK_NAMES = (".job.lock", ".episode-run.lock", ".manifest.lock", "queue-runner.lock")

    def sweep_stale_locks(self) -> list[str]:
        """Remove the locks of this machine whose process is gone (the app was closed hard, crashed, or the PC
        restarted), so a restarted app carries on instead of refusing work nothing holds. A lock whose owner is
        alive, or cannot be judged (another computer's, unreadable), is left alone. Returns what was removed."""
        from fstk.core.fsio import read_lock

        removed: list[str] = []
        root = Path(self.profile.data_root)
        if not root.is_dir():
            return removed
        for folder, below, files in os.walk(root):
            # one look, and not into the logs, reports and pictures, where no lock lives: four looks through everything were
            # what the Mac's window stood still in for 10 s at every start (2026-12-28)
            below[:] = [b for b in below if b not in self.NO_LOCKS_IN]
            for name in set(files) & set(self.LOCK_NAMES):
                path = Path(folder) / name
                info = read_lock(path)
                if info is None or info.local_process_alive is not False:
                    continue
                try:
                    path.unlink()
                except OSError:
                    continue
                removed.append(f"{path} (pid {info.pid}, since {info.started_utc}, {info.purpose})")
        return removed

    # ---------------------------------------------------------------- machines (shared workspace)
    def publish_machine_status(self, running: list, queued: list) -> bool:
        """Write this machine's status (idle / running what until when, its queue, its stage medians) into the
        shared folder for the other machines. False when the shared workspace is off or unreachable."""
        from fstk.workspace import machines

        tree = self.shared_tree()
        if tree is None:
            return False
        t = self.timings()
        medians = {stage: t.median(stage) for stage in t.data if t.median(stage) is not None}
        try:
            machines.publish(tree.own_device_dir().parent, device=tree.device, machine=self.profile.machine, os_name=self.profile.os,
                             running=running, queued=queued, medians=medians, awaiting=self.awaiting_here(),
                             volumes=list(self.profile.volumes), rates=self.usual_rates(),
                             space=self.drive_space(), auto_share=bool(self.app_prefs()["auto_share"]),
                             auto_share_captures=self.shares_captures())
        except OSError:
            return False
        tree.tell()
        return True

    def drive_space(self) -> list[dict]:
        """The drives the working folder and the capture folder are on, for the shared status: free, total, and what
        is left once the running and waiting work here is done and the reserve is kept (owner 2026-12-24, S4)."""
        import shutil

        from fstk.config.profile import default_downloads_root
        from fstk.workspace.space import GIB, SpaceLedger, nearest_existing_dir, volume_key

        captures = self.profile.sources.get("downloads_root")
        drives: dict[str, dict] = {}
        planned: dict[str, float] = {}
        with contextlib.suppress(Exception):               # what waits here needs its room first
            for d in self.space_forecast().drives:
                planned[volume_key(nearest_existing_dir(d.folder))] = d.need_gib
        for what, folder in (("work", self.profile.media_root),
                             ("captures", Path(captures) if captures else default_downloads_root())):
            with contextlib.suppress(OSError, FstkError):
                at = nearest_existing_dir(folder)
                key = volume_key(at)
                if key in drives:
                    drives[key]["holds"].append(what)
                    continue
                now = SpaceLedger.for_profile(self.profile).check(at, 1e-6)       # free, less running steps' writes
                usage = shutil.disk_usage(at)
                drives[key] = {"holds": [what], "free_gib": round(usage.free / GIB, 1),
                               "total_gib": round(usage.total / GIB, 1),
                               "left_gib": round((now.projected_bytes - now.reserve_bytes) / GIB
                                                 - planned.get(key, 0.0), 1)}
        return list(drives.values())

    # ---------------------------------------------------------------- episodes sent by themselves (ADR 0036)
    def shares_captures(self) -> bool:
        prefs = self.app_prefs()
        return bool(prefs["auto_share"] and prefs["auto_share_captures"])

    def auto_share_offer(self, episode: str | EpisodeId, *, just_combined: bool = False, just_passed: str = ""):
        """(``auto_share.Offer`` or None, why not): the computer this episode's remaining work should go to now that
        its captures are combined, or just before that, with them (second setting, ADR 0043). ``just_combined``: asked by
        the run at the very moment they are combined; ``just_passed``: as for ``lined_up``."""
        from fstk.workspace.auto_share import COMBINE, choose
        from fstk.workspace.capture_release import captures_needed, decision, master_present
        from fstk.workspace.episodes import pair_of
        from fstk.workspace.sides import side_info
        from fstk.workspace.space import GIB

        if not self.app_prefs()["auto_share"]:
            return None, ["the setting is off"]
        ep = EpisodeId.parse(str(episode))
        ws = self.workspace(ep)
        m = ws.store.load()
        tree = self.shared_tree()
        if tree is None:
            return None, [self.shared_problem or "no shared folder"]
        if self.frozen_reason(ep):
            return None, ["it is handed off already"]
        from fstk.workspace.handoff_cancel import stays_here

        if any(stays_here(self.profile, p) for p in {ep, *map(EpisodeId.parse, (pair_of(m) or {}).get("parts") or [])}):
            return None, ["its hand-off was canceled, so it is not sent by itself again"]
        # joined with its other parts at the end, by the computer that has them all; Part II also starts on the DVD
        # where Part I ends. By its own record, not by whether the other part is here just now
        if (link := pair_of(m)):
            return self._pair_offer(tree, [EpisodeId.parse(p) for p in link["parts"]], ep if just_combined else None)
        if side_info(m):
            return None, ["it is one side of a film, and all sides are finished on one computer"]
        if [p for p in self.pending_reviews(ep) if not p.after]:
            return None, ["a review of it is still open here"]        # rejected, it would need the captures again
        if decision(ws.state_dir):
            return None, ["you chose to keep its captures here"]
        if self.lined_up(ep, just_passed):
            from fstk.workflow.plans import delivery_plan

            if self.may_overwrite(ep):
                return None, ["it has finished work already"]
            try:
                kind, stages = "delivery", [s["stage"] for s in delivery_plan(m)["steps"]]
            except FstkError as exc:                    # the DVD is not chosen, say
                return None, [str(exc)]
        else:
            kind, stages = self.remaining_stages(ep)
        if just_combined or self.combined_here(ep):
            stages = [s for s in stages if s != COMBINE]
        if kind != "delivery" or not stages:
            return None, ["its captures are not prepared yet" if stages else "nothing is left to do"]
        with_captures = COMBINE in stages
        if with_captures and not self.shares_captures():
            return None, ["its captures are not combined yet"]
        if with_captures and not captures_needed(m, master_present=master_present(self.profile, ep, m)):
            return None, ["it is combined already"]             # it came from another computer that way
        if not with_captures and (needs := captures_needed(m, master_present=True)):
            return None, [f"its captures are still needed here: {needs}"]
        rows = [r for r in tree.media_inventory(ep, hashed=False) if r.get("needed", True)]
        captures = [r for r in rows if r.get("capture")]
        if with_captures:
            if not captures or not all(r.get("present") for r in captures):
                return None, ["not all of its captures are here"]
        elif not any(r["artifact"] == "stack_master" and r.get("present") for r in rows):
            return None, ["its captures are not combined yet"]
        size = lambda some: sum(int(r.get("bytes") or 0) for r in some if r.get("present"))  # noqa: E731
        other = size(r for r in rows if not r.get("capture"))
        writes = self._delivery_writes(m, combined=not with_captures, left=set(stages))
        master = sum(gib for step, _root, gib in writes if step == "stack-render") * GIB
        offer, why = choose(self.machines(), ep.canonical, stages, nbytes=size(rows),
                            need_gib=round(other / GIB + sum(gib for _step, _root, gib in writes), 1),
                            captures_gib=max(0.1, round(size(captures) / GIB, 1)) if with_captures else 0.0,
                            combined_bytes=int(other + master))
        return offer, why

    def _pair_offer(self, tree, parts: list[EpisodeId], just_combined: EpisodeId | None):
        """``auto_share_offer`` for the two parts of a two-part story: both go as one, or neither (ADR 0038). When only
        Part II is still to be combined, the offer says so (``combine_first``) and is asked for again after that."""
        from fstk.workflow.plans import expects_efm
        from fstk.workspace.auto_share import COMBINE, choose
        from fstk.workspace.capture_release import captures_needed, decision, master_present
        from fstk.workspace.dvdcopy import same_dvd
        from fstk.workspace.space import GIB

        stages: list[str] = []
        nbytes, need, encodes, combine_first, manifests = 0.0, 0.0, 0.0, "", []
        for n, ep in enumerate(parts, start=1):
            ws, which = self.workspace(ep), f"Part {'I' * n} ({ep})"
            if not ws.store.exists() or self.frozen_reason(ep):
                return None, [f"{which} is not on this computer, and both parts are finished on one"]
            m = ws.store.load()
            manifests.append(m)
            if [p for p in self.pending_reviews(ep) if not p.after]:
                return None, [f"a review of {which} is still open here"]
            if decision(ws.state_dir):
                return None, [f"you chose to keep the captures of {which} here"]
            kind, left = self.remaining_stages(ep)
            if kind != "delivery" or not left:
                return None, [f"the captures of {which} are not prepared yet" if left else f"{which} is finished"]
            if "cadence-evidence" not in left:
                return None, [f"{which} is already past combining"]
            if expects_efm(m) and not m.is_set("audio.capture"):
                return None, [f"the disc sound of {which} is not chosen yet, so its captures are still needed here"]
            uncombined = COMBINE in left and ep != just_combined and not self.combined_here(ep)
            if uncombined and not captures_needed(m, master_present=master_present(self.profile, ep, m)):
                return None, [f"{which} is combined already"]        # they came from another computer that way
            if uncombined and n == 1:
                return None, [f"the captures of {which} are not combined yet"]
            rows = [r for r in tree.media_inventory(ep, hashed=False) if r.get("needed", True)]
            if uncombined:
                captures = [r for r in rows if r.get("capture")]
                if not captures or not all(r.get("present") for r in captures):
                    return None, [f"not all captures of {which} are here"]
                combine_first = ep.canonical
            elif not any(r["artifact"] == "stack_master" and r.get("present") for r in rows):
                return None, [f"the combined picture of {which} is not here"]
            skip_dvd = n == 2 and same_dvd(m, manifests[0])          # the one DVD file is copied once
            files = sum(int(r.get("bytes") or 0) for r in rows if r.get("present") and not r.get("capture")
                        and not (skip_dvd and r["artifact"] == "dvd"))
            if uncombined:                                          # what combining it is about to write here
                files += sum(gib for step, _root, gib in self._delivery_writes(m, combined=False)
                             if step == COMBINE) * GIB
            writes = self._delivery_writes(m, left=set(left))
            encodes += sum(gib for step, _root, gib in writes if step == "remux")
            nbytes += files
            need += files / GIB + sum(gib for _step, _root, gib in writes)
            stages += [s for s in left if s != COMBINE]
        both = tuple(ep.canonical for ep in parts)
        return choose(self.machines(), both[0], stages, nbytes=int(nbytes), need_gib=round(need + encodes, 1),
                      parts=both, combine_first=combine_first)       # ``encodes`` again: the joined file

    def adopted_together(self, episode: str | EpisodeId) -> dict:
        """{"id", "parts"} of the two-part story this episode was taken over with, else {}."""
        tree = self.shared_tree()
        return tree.adopted_together(EpisodeId.parse(str(episode))) if tree is not None else {}

    def check_adoptable(self, episode: str | EpisodeId, *, source: str, handoff: dict) -> None:
        tree = self.shared_tree()
        if tree is None:
            raise FstkError(self.shared_problem)
        tree.check_adoptable(EpisodeId.parse(str(episode)), source=source, handoff=handoff)

    def auto_share_refusal(self, handoff: dict, running: list, queued: list) -> str:
        """The receiver's own look at an offer made by another computer ("" = take it)."""
        from fstk.workspace.auto_share import refusal
        from fstk.workspace.machines import MachineStatus

        me = MachineStatus(device="", machine=self.profile.machine, running=running, queued=queued, mine=True,
                           space=self.drive_space(), auto_share=bool(self.app_prefs()["auto_share"]),
                           auto_share_captures=self.shares_captures())
        need = handoff.get("auto") or {}
        return refusal(me, float(need.get("need_gib") or 0.0), float(need.get("captures_gib") or 0.0))

    def auto_handoffs(self) -> list[dict]:
        """This computer's own automatic hand-offs that nobody has taken yet: {"episode", "to", "age_s"}. When one part
        of a two-part story is taken over, the other is on its way to being: neither is listed."""
        from datetime import UTC, datetime

        out = []
        for ep in self.standing_direct_handoffs():
            with contextlib.suppress(OSError, ValueError, FstkError):
                rec = self.handoff_record(ep)
                parts = ((rec or {}).get("together") or {}).get("parts") or []
                if any((self.handoff_record(p) or {}).get("taken_by") for p in parts):
                    continue
                if rec and rec.get("auto") is not None and not rec["taken_by"]:
                    age = (datetime.now(UTC) - datetime.fromisoformat(rec["utc"])).total_seconds()
                    out.append({"episode": ep.canonical, "to": rec["to"], "age_s": age})
        return out

    def _delivery_writes(self, m, *, combined: bool = True, left=None) -> list[tuple[str, str, float]]:
        """(step, root, GiB) a finished-file run still writes; ``combined``: the master is there already; ``left``: the
        steps or stages still to run (None: all). The same figures the steps ask room for when they start: the encode in the
        chosen format (lossless is five times the plan's figure), the lossless working copy of the finished picture, and the
        picture once more in the finished file (S02E04, 2026-12-30: sent as 51 GiB to a drive that had to hold 120)."""
        from fstk.config.output import effective
        from fstk.workflow.plans import (
            ENCODE_BYTES_PER_OUTPUT_FRAME,
            MASTER_BYTES_PER_STACK_FRAME,
            delivery_plan,
        )

        steps = delivery_plan(m, dropouts_every_episode=self.dropouts_every_episode())["steps"]
        planned = {s["stage"]: float((s.get("params") or {}).get("planned_gib") or 0.0) for s in steps}
        frames = planned.get("encode-final", 0.0) / ENCODE_BYTES_PER_OUTPUT_FRAME      # (GiB per byte of a frame)
        with contextlib.suppress(FstkError):
            planned["encode-final"] = max(planned.get("encode-final", 0.0),
                                          frames * effective(self.profile, m).encoder.bytes_per_frame)
        planned["remux"] = planned.get("encode-final", 0.0) * 1.05
        if m.get("mode.lossless_intermediate") is True:
            planned["video-quality"] = frames * MASTER_BYTES_PER_STACK_FRAME
        roots = {"stack-render": "prores", "remux": "out"}
        return [(s["id"], roots.get(s["stage"], "work"), round(planned[s["stage"]], 2)) for s in steps
                if planned.get(s["stage"]) and not (s["stage"] == "stack-render" and combined)
                and (left is None or s["id"] in left or s["stage"] in left)]

    def _steps_to_start(self, it) -> set[str] | None:
        """The steps of a queue item that have not begun (a running one has its room reserved); None: not known, so all."""
        if not it.job:
            return None
        with contextlib.suppress(OSError, ValueError, FstkError):
            return {sid for sid, st in self.job_state(it.episode, it.job).get("steps", {}).items()
                    if st.get("status") not in ("passed", "awaiting-review", "running")}
        return None

    def overview_rows(self) -> list:
        """The overview board: this machine's episodes (from their own job states) and every peer's published
        episodes (``workspace.overview.Row``), sorted by episode, this machine first."""
        from fstk.ui.step_help import step_name
        from fstk.workspace.overview import row

        rows = []
        for ep in self.episodes():
            jobs = []
            with contextlib.suppress(OSError, ValueError, FstkError):
                for job in self.jobs(ep):
                    with contextlib.suppress(OSError, ValueError):
                        st = self.job_state(ep, job)
                        jobs.append({"job": job, "steps": seen_steps(st, live=self.job_runner(ep, job) is not None)})
            title = ""
            with contextlib.suppress(OSError, ValueError, FstkError):
                title = str(self.workspace(ep).store.load().title or "")
            waiting = []
            with contextlib.suppress(OSError, ValueError, FstkError):
                waiting = [step_name(p.stage) for p in self.pending_reviews(ep) if not p.after]
            state = "handed off" if self.frozen_reason(ep) else ""
            rows.append(row(ep.canonical, title, self.profile.machine, jobs, mine=True, waiting=waiting, state=state))
        with contextlib.suppress(OSError, ValueError, FstkError):
            for canonical, presences in self.all_presence().items():
                for p in presences:
                    if p.mine:
                        continue
                    waiting = [str(w).split("/")[-1] for w in p.detail.get("awaiting_reviews") or []]
                    rows.append(row(canonical, p.title or "", str(p.detail.get("machine") or p.device),
                                    list(p.detail.get("jobs") or []), mine=False, waiting=waiting, state=p.state))
        return sorted(rows, key=lambda r: (r.episode, not r.mine, r.machine))

    def awaiting_here(self) -> list[dict]:
        """Every review on this machine that waits for a person: [{"episode", "review", "title"}]."""
        from fstk.ui.step_help import step_name

        out = []
        for ep in self.episodes():
            with contextlib.suppress(FstkError, OSError, ValueError):
                for p in (r for r in self.pending_reviews(ep) if not r.after):      # that one holds nothing up
                    out.append({"episode": ep.canonical, "review": p.review, "title": step_name(p.stage)})
        return out

    def machines(self) -> list:
        """Every machine's last status, this one first (``workspace.machines.MachineStatus``)."""
        from fstk.workspace import machines

        tree = self.shared_tree()
        if tree is None:
            return []
        folders = [tree.folder_of(d) for d in (tree.device, *tree.peers())] if tree.link is not None else None
        found = machines.read_all(tree.devices, me=tree.device, folders=folders)
        for ms in found:
            if tree.link is not None and not ms.mine:
                ms.direct, ms.direct_why = tree.link.state(ms.device)
        return found

    def remaining_stages(self, episode: str | EpisodeId) -> tuple[str, list[str]]:
        """("intake" | "delivery", the stages still to run): the next run's plan minus the steps its newest job of
        that kind already passed. (A master that intake made is still listed; see ``combined_here``.)"""
        from fstk.workflow.plans import delivery_plan, intake_plan

        ep = episode if isinstance(episode, EpisodeId) else EpisodeId.parse(str(episode))
        m = self.workspace(ep).store.load()
        kind = "delivery" if self.intake_done(ep) else "intake"
        try:
            plan = (delivery_plan(m) if kind == "delivery" else intake_plan(ep, download=bool((m.doc.get("sources") or {}).get("archive_item"))))
        except FstkError:
            return kind, []
        passed: set[str] = set()
        newest = [j for j in self.jobs(ep) if j.startswith(kind + "-")]
        if newest:
            with contextlib.suppress(OSError, ValueError):
                state = self.job_state(ep, sorted(newest)[-1])
                passed = {sid for sid, st in state.get("steps", {}).items() if st.get("status") == "passed"}
        return kind, [st["stage"] for st in plan["steps"] if st["id"] not in passed]

    def handoff_estimates(self, episode: str | EpisodeId) -> tuple[str, list[tuple[Any, Any]]]:
        """(kind, [(MachineStatus, Estimate)]) for every machine: how long the episode's remaining work would take
        there, from that machine's own stage medians."""
        from fstk.workspace import machines

        kind, stages = self.remaining_stages(episode)
        return kind, [(ms, machines.estimate(stages, ms.medians)) for ms in self.machines()]


def describe_field(key: str) -> str:
    fd = field_def(key)
    return f"{fd.description} ({fd.kind}{', ' + fd.unit if fd.unit else ''})"

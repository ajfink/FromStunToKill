"""Episode queue: run several episodes' work one after another, unattended.

Owner decisions (2026-11-23):
* one heavy job (stack, decode, encode) at a time — enforced across every run by ``engine.HEAVY`` — while
  queued episodes may already be downloading; downloads run beside each other within free space (a setting makes them take turns, ADR 0035), not by
  ``max_active``;
* the queue never stalls: an item that needs a review, is blocked (e.g. disk space) or fails is flagged and
  the queue moves on; **Retry** resumes that item's own job where it stopped;
* the queue is saved to disk (``<data>/queue.json``) and survives a restart: an item that was running goes
  back to queued and resumes its job; a queue that was running starts again when the app opens.

Items are ``(episode, kind)``; the plan is written when the item starts (so a delivery plan sees what intake
measured). Items of one episode run in the order queued, never at the same time: a later item waits until the
earlier ones are done.
"""
from __future__ import annotations

import contextlib
import logging
import os
import secrets
import sys
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fstk.core.errors import FstkError
from fstk.core.fsio import (
    LockBusyError,
    LockHeldError,
    atomic_write_json,
    exclusive_lock,
    move_aside,
    read_json,
    read_lock,
    system_lock,
)
from fstk.core.timeutil import utc_now_iso

LOG = logging.getLogger("fstk.queue")


def _stack(ident: int | None) -> str:
    """Where thread ``ident`` is now (no imports: the watchdog must not wait on whatever the stuck thread waits on)."""
    frame = sys._current_frames().get(ident) if ident is not None else None
    return "".join(traceback.format_stack(frame)).rstrip() if frame is not None else "(the thread has ended)"
SCHEMA = "fstk-queue-v1"
KINDS = {"intake": "Download and prepare",
         "delivery": "Make the finished file",
         "reencode": "Re-encode with current settings",
         "run": "Work started from the episode view or a review window (its own plan)"}
QUEUED, RUNNING, DONE = "queued", "running", "done"
REVIEW, BLOCKED, FAILED, STOPPED, HELD = "needs-review", "blocked", "failed", "stopped", "held"
STATUS_TEXT = {QUEUED: "Queued", RUNNING: "Running", DONE: "Done", REVIEW: "Needs your review",
               BLOCKED: "Blocked", FAILED: "Failed", STOPPED: "Stopped", HELD: "Waiting for an earlier item"}
ATTENTION = (REVIEW, BLOCKED, FAILED, STOPPED)


#: the detail of a queued item that could start, were a place free
SLOT_WAIT = "ready; starts when a running one is done:"
#: the detail of a queued item whose episode's media are still coming over from another machine
MEDIA_WAIT = "waiting for its media to come over"
#: … or whose download waits for its turn
DOWNLOAD_WAIT = "waits until "
#: the answer of ``download_queues`` when Settings says that downloads take turns wherever they go
ONE_AT_A_TIME = "one at a time"
#: a run's start (tool checks, locks, saved state, tool versions) takes seconds; this long in one of those phases
#: and it is stuck (Legion 2026-12-03: S02E15 never got past its start after a restart and, being first in the
#: queue, held S01E16 back from the heavy steps until the app was closed)
STARTUP_STALL_S = 180.0
STARTUP_PHASES = ("created", "checking shared status", "checking tools", "taking the episode lock",
                  "taking the job lock", "reading its saved state", "recording tool versions")
STUCK_START = "stuck while starting ({phase}); close and reopen the app to start it again"


def status_text(item: Item) -> str:
    """The word a person sees for an item: a run that only waits for its turn is "Waiting", not "Running"."""
    if item.paused and item.status in (QUEUED, RUNNING, HELD):
        return "Paused"
    if item.status == RUNNING and item.waiting_turn:
        return "Waiting"
    if item.status == QUEUED and (item.detail or "").startswith(MEDIA_WAIT):
        return "Waiting for media"
    return STATUS_TEXT.get(item.status, item.status)


def kind_of_job(job: str) -> str:
    """The queue kind of a job id: "delivery-ds9-s02e05-…" → delivery; work a review window planned → run."""
    head = job.split("-", 1)[0]
    return head if head in ("intake", "delivery", "reencode") else "run"


@dataclass
class Item:
    id: str
    episode: str
    kind: str
    status: str = QUEUED
    plan: str = ""
    job: str = ""
    added_utc: str = ""
    started_utc: str = ""
    finished_utc: str = ""
    detail: str = ""
    group: str = ""          # a linked pair ("pair:DS9:S01E01+DS9:S01E02"): its deliveries run one after the other
    paused: bool = False     # by the person, this item only; kept over a restart (ADR 0044)
    # live only (not saved)
    progress: float = field(default=0.0, compare=False)
    step: str = field(default="", compare=False)
    #: running, but no step is executing: its next step waits for the heavy slot (another run holds it)
    waiting_turn: bool = field(default=False, compare=False)

    def to_dict(self) -> dict[str, Any]:
        return {k: getattr(self, k) for k in ("id", "episode", "kind", "status", "plan", "job", "added_utc",
                                              "started_utc", "finished_utc", "detail", "group", "paused")}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Item:
        return cls(**{k: d.get(k, "") for k in ("id", "episode", "kind", "status", "plan", "job", "added_utc",
                                                 "started_utc", "finished_utc", "detail", "group")},
                   paused=d.get("paused") is True)


class QueueStore:
    """The saved queue. Thread-safe; every change is written atomically.

    Two windows may share one data folder: each save first merges what the other wrote (new items, removals,
    status changes of items this window did not touch), so neither overwrites the other. A damaged file is moved
    aside (``queue.json.bad-<time>``), never overwritten, and the previous good version is kept as ``queue.json.bak``.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.items: list[Item] = []
        self.running = False
        self.sleep_when_done = False
        self._sig: tuple[int, int] | None = None          # file stamp when we last read or wrote it
        self._synced: dict[str, dict[str, Any]] = {}      # id → saved fields as of that moment
        self._flags: tuple[bool, bool] = (False, False)   # (running, sleep_when_done) as of that moment
        #: episode → its linked pair in story order (a special extended episode), else None; set by the app
        self.pair_resolver: Callable[[str], list[str] | None] | None = None
        #: episodes that do not wait for the other part of their pair just now: Part II is combined before the rest of
        #: Part I runs, so that both can go to another computer (ADR 0038). Not saved: a restart runs them in order
        self.ahead: set[str] = set()
        self._load()

    @property
    def runner_lock_path(self) -> Path:
        return self.path.with_name("queue-runner.lock")

    def other_runner(self) -> str | None:
        """Who runs the queue in another process (``pid 1234``), else None."""
        info = read_lock(self.runner_lock_path)
        if info is not None and info.pid != os.getpid() and info.local_process_alive is not False:
            return f"pid {info.pid}" if info.pid else "another process"
        return None

    def _signature(self) -> tuple[int, int] | None:
        try:
            st = self.path.stat()
        except OSError:
            return None
        return (st.st_mtime_ns, st.st_size)

    def _parse(self) -> dict[str, Any] | None:
        """The saved queue, or None. A file that cannot be read is moved aside so the next save keeps it."""
        if not self.path.is_file():
            return None
        try:
            data = read_json(self.path)
            if not isinstance(data, dict) or data.get("schema") != SCHEMA or not isinstance(data.get("items", []), list):
                raise ValueError("not a queue file")
            return data
        except (OSError, ValueError) as exc:
            kept = move_aside(self.path)
            LOG.warning("queue file unreadable (%s); starting empty, the damaged file is kept as %s", exc, kept)
            return None

    def _load(self) -> None:
        data = self._parse()
        self._sig = self._signature()
        if data is None:
            return
        self.items = [Item.from_dict(d) for d in data.get("items") or [] if isinstance(d, dict)]
        self.running = bool(data.get("running"))
        self.sleep_when_done = bool(data.get("sleep_when_done"))
        self._synced = {it.id: it.to_dict() for it in self.items}
        # a blocked item with newer work of its kind beside it (saved before CP283) is out of date
        self.items = [i for i in self.items if not (i.status == BLOCKED and i.kind != "run" and any(
            j.episode == i.episode and j.kind == i.kind and (j.added_utc or "") > (i.added_utc or "")
            for j in self.items))]
        self._flags = (self.running, self.sleep_when_done)
        if self.other_runner() is None:
            for it in self.items:
                if it.status == RUNNING:          # the app stopped while it ran: resume its job next time
                    it.status, it.detail = QUEUED, "resumes where it stopped"

    def sync(self) -> bool:
        """Merge changes another window saved. True if anything here changed."""
        with self.lock:
            sig = self._signature()
            if sig == self._sig:
                return False
            data = self._parse()
            self._sig = self._signature()
            if data is None:
                return False
            disk = {d["id"]: d for d in data.get("items") or [] if isinstance(d, dict) and d.get("id")}
            mem = {i.id: i for i in self.items}
            changed = False
            for iid, d in disk.items():
                it = mem.get(iid)
                if it is None:
                    if iid not in self._synced:                                  # added by the other window
                        self.items.append(Item.from_dict(d))
                        changed = True
                elif it.to_dict() == self._synced.get(iid) and Item.from_dict(d).to_dict() != it.to_dict():
                    theirs = Item.from_dict(d)                                   # they changed it, we did not
                    for k in ("status", "plan", "job", "added_utc", "started_utc", "finished_utc", "detail", "paused"):
                        setattr(it, k, getattr(theirs, k))
                    changed = True
            for iid, it in list(mem.items()):
                if iid not in disk and iid in self._synced and it.to_dict() == self._synced[iid] \
                        and it.status != RUNNING:
                    self.items.remove(it)                                        # removed by the other window
                    changed = True
            if self._flags == (self.running, self.sleep_when_done):
                theirs_flags = (bool(data.get("running")), bool(data.get("sleep_when_done")))
                if theirs_flags != self._flags:
                    self.running, self.sleep_when_done = theirs_flags
                    changed = True
            self._synced = {k: Item.from_dict(d).to_dict() for k, d in disk.items()}
            self._flags = (bool(data.get("running")), bool(data.get("sleep_when_done")))
            return changed

    def save(self) -> None:
        """Merge what another window saved, then write. Reading, merging and writing are one step for the other window
        too: two that saved at the same moment each lost what the other had added, and the next merge took the loss
        for a removal (deep analysis 4, 2026-12-24)."""
        with self.lock:                                    # this window's own threads first, always in this order
            try:
                with system_lock(self.path.with_name(self.path.name + ".guard"), timeout=5.0):
                    self._merge_and_write()
            except LockBusyError as exc:                   # never lose a change over it
                LOG.warning("saving the queue without its lock: %s", exc)
                self._merge_and_write()

    def _merge_and_write(self) -> None:
        with self.lock:
            self.sync()
            atomic_write_json(self.path, {"schema": SCHEMA, "running": self.running,
                                          "sleep_when_done": self.sleep_when_done,
                                          "items": [it.to_dict() for it in self.items]}, backup=True)
            self._sig = self._signature()
            self._synced = {it.id: it.to_dict() for it in self.items}
            self._flags = (self.running, self.sleep_when_done)

    def drop_episode(self, episode: str) -> int:
        """Remove every waiting item of an episode (it was removed from this machine). Running items stay."""
        with self.lock:
            keep = [i for i in self.items if i.episode != episode or i.status == RUNNING]
            n = len(self.items) - len(keep)
            if n:
                self.items = keep
                self.save()
            return n

    # -- edits
    def add(self, episode: str, kind: str) -> Item:
        """Queue ``kind`` for the episode. For one part of a linked pair both parts are queued, Part I first, as one
        group: Part II's delivery waits for Part I (its DVD alignment starts where Part I's ends). The two intakes do
        not wait for each other (``paired``). Returns the episode's item."""
        if kind not in KINDS:
            raise FstkError(f"unknown queue task {kind!r}")
        parts = None
        if self.pair_resolver is not None:
            with contextlib.suppress(Exception):
                parts = self.pair_resolver(episode)
        if parts and episode in parts:
            group = "pair:" + "+".join(parts)
            with self.lock:
                mine = None
                for ep in parts:
                    try:
                        it = self._add_one(ep, kind, group)
                    except FstkError:
                        if ep == episode:
                            raise
                        continue
                    if ep == episode:
                        mine = it
                return mine
        return self._add_one(episode, kind, "")

    def add_plan(self, episode: str, plan: str | Path, job: str) -> tuple[Item, bool]:
        """Queue a plan written for this episode (Run to delivery, Run intake, a review window's work). Every run goes
        through the queue, so one episode never has two jobs going (ADR 0009). Returns (the item, whether it is new):
        an open item already running or waiting with this plan, or with this kind of work for the episode, is
        returned instead of a second one."""
        kind = kind_of_job(job)
        plan = str(plan)
        with self.lock:
            for it in self.items:
                if it.episode != episode or it.status not in (QUEUED, RUNNING, HELD):
                    continue
                if it.plan == plan or (kind != "run" and it.kind == kind):
                    return it, False
            for it in self.items:                  # the same job stopped earlier: carry that item on, in its place
                if it.episode == episode and it.status in ATTENTION and it.job == job:
                    it.plan, it.status, it.detail, it.finished_utc = plan, QUEUED, "carries on where it stopped", ""
                    it.paused = False
                    it.added_utc = utc_now_iso()
                    self._drop_stopped(episode, kind, keep=it.id)
                    self.save()
                    return it, True
            parts = None
            if self.pair_resolver is not None:
                with contextlib.suppress(Exception):
                    parts = self.pair_resolver(episode)
            group = "pair:" + "+".join(parts) if parts and episode in parts else ""
            it = Item(secrets.token_hex(4), episode, kind, plan=plan, job=job, added_utc=utc_now_iso(), group=group)
            # A new job of this work takes the place of the ones waiting for the person's review (it carries their
            # finished steps on): Legion 2026-12-15, S04E03's program start chosen in Reviews started a new
            # delivery, and the old one stayed "needs review" at that step, so the Progress tab showed it while
            # Reviews showed the new one's A/V check. One that was blocked goes too: it could not start, and this is
            # the same work started another way (Minty 2026-12-21: S01E19 stayed "Blocked" for space beside its
            # running intake). Their jobs stay on disk. Failed or stopped ones stay, so
            # "Restart from here" on them still carries the same item on.
            if kind != "run":
                self.items = [i for i in self.items if not (i.episode == episode and i.kind == kind
                                                            and i.status in (REVIEW, BLOCKED))]
            self.items.insert(self._place(it, parts or []), it)
            self.save()
            return it, True

    def _place(self, new: Item, parts: list[str]) -> int:
        """Where a new item goes: at the end, but Part I of a linked pair before its Part II that waits already (each
        part joins the queue by itself when it was taken over from another computer)."""
        if parts and new.episode == parts[0]:
            for n, it in enumerate(self.items):
                if it.episode == parts[1] and it.kind == new.kind and it.status in (QUEUED, HELD):
                    return n
        return len(self.items)

    def _drop_stopped(self, episode: str, kind: str, keep: str = "") -> None:
        """When a stopped job is restarted, other stopped items of the same work for the episode leave the queue: one
        episode never has two deliveries waiting to run one after the other (Legion 2026-12-10: restarting the older
        delivery left the newer stopped one in the queue, and it ran afterwards). Their jobs stay on disk. Caller
        holds the lock."""
        if kind == "run":
            return
        self.items = [i for i in self.items if not (i.episode == episode and i.kind == kind and i.id != keep
                                                    and i.status in ATTENTION)]

    def supersede(self, episode: str, plan: str | Path, job: str) -> Item:
        """This plan replaces every waiting or stopped item of the same work for the episode (a choice made in a
        review window). A running item must be stopped first."""
        kind = kind_of_job(job)
        with self.lock:
            if any(i.episode == episode and i.kind == kind and i.status == RUNNING for i in self.items):
                raise FstkError(f"{episode}'s {kind} is running; stop it first")
            self.items = [i for i in self.items if not (i.episode == episode and i.kind == kind
                                                        and i.status in (QUEUED, HELD, *ATTENTION))]
            self.save()
        item, _new = self.add_plan(episode, plan, job)
        return item

    def replace_plan(self, item_id: str, plan: str | Path, job: str) -> Item:
        """A waiting item takes a newer plan for its episode (a choice made in a review window while it waited), so
        the choice is not dropped as a duplicate (Legion 2026-12-10)."""
        with self.lock:
            it = next((i for i in self.items if i.id == item_id), None)
            if it is None:
                raise FstkError(f"no queue item {item_id}")
            if it.status not in (QUEUED, HELD):
                raise FstkError(f"{it.episode}'s {it.kind} is {it.status}; only a waiting item takes a new plan")
            it.plan, it.job, it.detail = str(plan), job, "takes the newer plan"
            self.save()
            return it

    def _add_one(self, episode: str, kind: str, group: str) -> Item:
        with self.lock:
            dup = next((i for i in self.items if i.episode == episode and i.kind == kind
                        and i.status in (QUEUED, RUNNING, HELD)), None)
            if dup:
                raise FstkError(f"{episode} {kind} is already in the queue")
            it = Item(secrets.token_hex(4), episode, kind, added_utc=utc_now_iso(), group=group)
            self.items.append(it)
            self.save()
            return it

    def get(self, item_id: str) -> Item:
        with self.lock:
            for it in self.items:
                if it.id == item_id:
                    return it
        raise FstkError(f"no queue item {item_id}")

    def remove(self, item_id: str) -> None:
        with self.lock:
            it = self.get(item_id)
            if it.status == RUNNING:
                raise FstkError("stop this item before removing it")
            self.items.remove(it)
            self.save()

    def move(self, item_id: str, delta: int) -> None:
        with self.lock:
            it = self.get(item_id)
            i = self.items.index(it)
            j = max(0, min(len(self.items) - 1, i + delta))
            self.items.insert(j, self.items.pop(i))
            self.save()

    def retry(self, item_id: str) -> None:
        with self.lock:
            it = self.get(item_id)
            if it.status in (QUEUED, RUNNING):
                return
            if it.status == DONE and it.kind != "run":
                it.plan = it.job = ""        # run the task again as a new job (work from a window keeps its plan)
            it.status, it.detail, it.finished_utc, it.paused = QUEUED, "", "", False
            self.save()

    def clear_finished(self) -> None:
        with self.lock:
            self.items = [i for i in self.items if i.status != DONE]
            self.save()

    def position(self, item: Item) -> int:
        with self.lock:
            return self.items.index(item) if item in self.items else len(self.items)

    def eligible(self, active_episodes: set[str]) -> list[Item]:
        """Queued items that may start now, in queue order; marks items held behind an earlier one."""
        out: list[Item] = []
        with self.lock:
            seen: dict[str, list[Item]] = {}      # episode (or linked pair) → its earlier items that are not done
            for it in self.items:
                waits_for_part = paired(it) and it.episode not in self.ahead
                earlier = seen.get(it.episode, []) + (seen.get(it.group, []) if waits_for_part else [])
                earlier_open = any(holds(e, it) for e in earlier)
                if it.status in (QUEUED, HELD):
                    if earlier_open or it.episode in active_episodes or (paired(it) and it.group in active_episodes):
                        if earlier_open and it.status == QUEUED:
                            it.status = HELD
                    else:
                        if it.status == HELD:
                            it.status = QUEUED
                        out.append(it)
                if it.status != DONE:
                    seen.setdefault(it.episode, []).append(it)
                    if it.group:
                        seen.setdefault(it.group, []).append(it)
        return out

    def holder(self, item: Item) -> Item | None:
        """The earlier item this one waits for (same episode or linked pair), or None."""
        with self.lock:
            for e in self.items:
                if e is item:
                    return None
                if e.status != DONE and (e.episode == item.episode or (
                        paired(item) and item.episode not in self.ahead and e.group == item.group)) \
                        and holds(e, item):
                    return e
        return None


def paired(item: Item) -> bool:
    """Whether the item waits for the other part of its linked pair. Only work after intake does: Part II's DVD
    alignment starts where Part I's ends. The two intakes (download, checks, stack) are independent, so both parts
    download at the same time (owner 2026-12-16: "The downloads for dual episodes should be allowed to proceed at the
    same time"); a delivery still waits for the other part's intake queued before it."""
    return bool(item.group) and item.kind != "intake"


def holds(earlier: Item, later: Item) -> bool:
    """Whether ``earlier`` (of the same episode or pair) keeps ``later`` waiting. One that is waiting or running
    always does. One that stopped for attention (failed, blocked, stopped, needs review) holds only what was queued
    behind it before it stopped (intake then delivery); work added after it stopped is the person's next move and
    must not wait for it forever (Flex S02E07 2026-11-30: a failed delivery from 10:11 held the new intake and the
    restarted delivery, and nothing ran)."""
    if earlier.status in (QUEUED, RUNNING, HELD):
        return True
    if earlier.status in ATTENTION:
        return not earlier.finished_utc or (later.added_utc or "") < earlier.finished_utc
    return False


def outcome(state: dict[str, Any], cancelled: bool) -> tuple[str, str]:
    """A finished engine run → (queue status, short detail)."""
    steps = state.get("steps") or {}
    by = {s: st.get("status") for s, st in steps.items()}
    if by and all(v == "passed" for v in by.values()):
        return DONE, f"all {len(by)} steps done"
    if cancelled or any(v == "cancelled" for v in by.values()):
        return STOPPED, "stopped; Retry continues where it stopped"
    for status, label in (("awaiting-review", REVIEW), ("failed", FAILED), ("blocked", BLOCKED)):
        hit = [s for s, v in by.items() if v == status]
        if hit:
            # the steps a blocked step waits for are usually blocked too; name the one that actually stopped
            # (CP152: "blocked audio-quality" when the stack render was what could not start)
            roots = [s for s in hit if not (steps[s].get("blocked_by") or [])]
            step = (roots or hit)[0]
            issues = "; ".join(steps[step].get("issues") or [])[:300]
            return label, f"{step}" + (f": {issues}" if issues else "")
    nxt = [s for s, v in by.items() if v == "interrupted"]
    if nxt:                                                # wound down between steps for a restart
        return QUEUED, f"resumes at {nxt[0]} (stopped between steps for a restart)"
    return FAILED, "stopped without finishing"


HELD_RETRY_S = 60.0
Planner = Callable[[str, str], Path]                       # (episode, kind) → plan path
EngineFactory = Callable[..., Any]                          # (plan_path, events, priority) → Engine


class QueueRunner:
    """Starts queued items in order. Up to ``max_active`` items run at once (default 2), not counting intake items
    that are still downloading: those run beside each other, or in turn (``download_queues``). One item per episode."""

    def __init__(self, store: QueueStore, *, planner: Planner, engine_factory: EngineFactory,
                 timings=None, max_active: int = 2, on_change: Callable[[str], None] | None = None,
                 on_event: Callable[[str, dict], None] | None = None,
                 on_finished: Callable[[Item], None] | None = None, on_idle: Callable[[], None] | None = None,
                 poll: float = 0.5):
        self.store, self.planner, self.engine_factory = store, planner, engine_factory
        self.timings, self.max_active, self.poll = timings, max_active, poll
        self.on_change, self.on_event, self.on_finished, self.on_idle = on_change, on_event, on_finished, on_idle
        self.active: dict[str, tuple[threading.Thread, Any]] = {}     # item id → (thread, engine or None)
        self.trackers: dict[str, Any] = {}
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.hold_new = False        # this app only, not saved: start nothing new (a restart is waiting)
        #: jobs whose run ended with nothing left to download: while a restart waits these do not start again. An
        #: intake with a download still to do always may, however often it was stopped, blocked or added again
        #: (owner 2026-12-23; before, each item could start only once)
        self._downloaded: set[str] = set()
        self._held_retry: dict[str, float] = {}      # item id → not started again before this time (see _run_item)
        #: started anyway while a restart waits (owner 2026-12-02): they run to their end, and the restart waits
        self._despite_restart: set[str] = set()
        self._was_busy = False
        self._runner_lock: Any = None          # the queue-runner lock while this process runs the queue
        #: episode → why its items may not start yet ('' = they may): a taken-over episode whose media are still
        #: coming over from another machine waits for them rather than planning an Archive download of them
        self.media_gate: Callable[[str], str] | None = None
        #: a finished-file run waits while its DVD is copied into the working folder ('' = it need not)
        self.dvd_gate: Callable[[str], str] | None = None
        #: episode → why "Download and prepare" has nothing to do ('' = it has): such an item ends as done at once
        self.nothing_to_do: Callable[[str], str] | None = None
        #: (episode, stage) → stop this run here, asked in the run's own thread as a step passes: another computer takes
        #: the rest (ADR 0036). ``share_gate`` then keeps the item from starting again meanwhile ('' = it may start)
        self.leave_after: Callable[[str, str], bool] | None = None
        self.share_gate: Callable[[str, str], str] | None = None        # (episode, kind)
        #: episode → what its download takes turns on: the drive it goes to (ADR 0044), one name for all when Settings
        #: says one episode at a time, or None when it waits for nobody or has nothing left to fetch
        self.download_queues: Callable[[str], object] | None = None
        self._download_seen: dict[str, tuple[float, object]] = {}
        self._download_beside: set[str] = set()      # started anyway beside another episode's download
        #: plan → {step id: bytes it will move}, for the estimate of a download not yet started (owner 2026-12-14)
        self.bytes_hints: Callable[[dict], dict[str, int]] | None = None
        self.size_hints: Callable[[dict], dict[str, int]] | None = None     # … and {step id: captures}
        self._gate_seen: dict[str, tuple[float, str]] = {}
        self.gate_ttl = 10.0
        self.stall_after = STARTUP_STALL_S
        self.overtaken: Callable[[str, str], bool] | None = None       # (episode, job); see ``drop_overtaken``
        self.on_overtaken: Callable[[str], None] | None = None         # an episode whose old item has just left
        self.stuck: set[str] = set()           # item ids whose run never got past its start (see ``check_stalls``)

    def regate(self, episode: str | None = None) -> None:
        """Read the media check again at the next dispatch (its media came over, say)."""
        if episode is None:
            self._gate_seen.clear()
        else:
            self._gate_seen.pop(episode, None)

    def gate(self, episode: str) -> str:
        """``media_gate`` for the episode, read again at most every ``gate_ttl`` seconds (the dispatch polls)."""
        if self.media_gate is None:
            return ""
        now = time.monotonic()
        seen = self._gate_seen.get(episode)
        if seen is not None and now - seen[0] < self.gate_ttl:
            return seen[1]
        try:
            why = self.media_gate(episode) or ""
        except Exception:                      # unknown: do not hold work back on a failed check
            LOG.exception("media check of %s failed", episode)
            why = ""
        self._gate_seen[episode] = (now, why)
        return why

    def _already_done(self, item: Item) -> bool:
        """An intake asked for by name only (no plan, never started) of an episode that needs none: done, so that what
        waits behind it goes on."""
        if item.kind != "intake" or item.plan or item.job or self.nothing_to_do is None or self.gate(item.episode):
            return False
        try:
            why = self.nothing_to_do(item.episode)
        except Exception:
            LOG.exception("could not ask whether %s needs preparing", item.episode)
            return False
        if not why:
            return False
        with self.store.lock:
            if item.status != QUEUED or item not in self.store.items:
                return False
            item.status, item.detail, item.finished_utc = DONE, why, utc_now_iso()
            self.store.save()
        LOG.info("queue end %s intake → done %s", item.episode, why)
        self._changed(item.id)
        return True

    def _share_wait(self, item: Item) -> str:
        return (self.share_gate(item.episode, item.kind) or "") if self.share_gate is not None else ""

    def end_waiting(self, item_id: str) -> bool:
        """End a run that has started but only waits its turn for the heavy slot: another computer takes it. It waits
        in the queue again until ``share_gate`` lets it go on. False when it is working."""
        with self._lock:
            entry = self.active.get(item_id)
        if entry is None or entry[1] is None or not self.store.get(item_id).waiting_turn:
            return False
        entry[1].wind_down.set()
        return True

    def _leaves(self, it: Item, tracker: Any, ev: dict) -> bool:
        step = tracker.steps.get(ev.get("step"))
        if self.leave_after is None or step is None or it.kind not in ("intake", "delivery") \
                or (it.kind == "intake" and step.stage == "stack-render"):       # its last step: what is next is asked then
            return False
        try:
            return bool(self.leave_after(it.episode, step.stage))
        except Exception:                      # it simply goes on here
            LOG.exception("could not ask whether %s goes to another computer", it.episode)
            return False

    def _dvd_wait(self, episode: str) -> str:
        try:
            return (self.dvd_gate(episode) or "") if self.dvd_gate is not None else ""
        except Exception:                      # unknown: the run can read the DVD where it is
            LOG.exception("DVD check of %s failed", episode)
            return ""

    def downloading(self, item_id: str) -> bool:
        """The item is an intake whose download has not finished (or one just starting, whose plan begins with it):
        it does not take one of the ``max_active`` places."""
        try:
            item = self.store.get(item_id)
        except FstkError:
            return False
        if item.kind != "intake":
            return False
        engine = self.active.get(item_id, (None, None))[1]
        state = getattr(engine, "state", None)
        if not isinstance(state, dict) or not state:     # its run has only just begun: the engine has not read its steps
            return True
        dl = (state.get("steps") or {}).get("download")
        return dl is not None and dl.get("status") not in ("passed", "skipped")

    def _download_turn(self, episode: str) -> object:
        """``download_queues`` for the episode, asked again at most every ``gate_ttl`` seconds (the dispatch polls)."""
        now = time.monotonic()
        seen = self._download_seen.get(episode)
        if seen is None or now - seen[0] >= self.gate_ttl:
            try:
                seen = (now, self.download_queues(episode))
            except Exception:                  # unknown: do not hold work back on a failed check
                LOG.exception("download check of %s failed", episode)
                seen = (now, None)
            self._download_seen[episode] = seen
        return seen[1]

    def download_wait(self, item: Item) -> str:
        """Why this download does not start yet ("" = it may): another episode is being downloaded to the same drive
        (a hard disk that several downloads write to at once slows them all and everything else that reads it, ADR
        0044). A paused one holds nobody up."""
        if item.kind != "intake" or item.status != QUEUED or self.download_queues is None \
                or item.id in self._download_beside:
            return ""
        others = [i for i in list(self.active) if i != item.id and self.downloading(i) and not self.is_paused(i)]
        if not others or (mine := self._download_turn(item.episode)) is None:
            return ""
        for other in others:
            with contextlib.suppress(FstkError):
                episode = self.store.get(other).episode
                if self._download_turn(episode) == mine:
                    return (f"{DOWNLOAD_WAIT}{episode} is downloaded: one episode at a time"
                            + ("" if mine == ONE_AT_A_TIME else " on each hard disk"))
        return ""

    def start_beside(self, item_id: str) -> None:
        """Download this item now, beside the one that is downloading."""
        self._download_beside.add(item_id)
        LOG.info("queue item %s downloads beside another", item_id)

    def slots_used(self) -> int:
        """Running items that count against ``max_active``: all but the ones still downloading or paused."""
        return sum(1 for item_id in list(self.active) if not self.downloading(item_id) and not self.is_paused(item_id))

    # -- one runner per data folder
    def _acquire_runner_lock(self) -> None:
        """Only one window runs the queue; a second one would start the same items twice."""
        if self._runner_lock is not None:
            return
        path = self.store.runner_lock_path
        for attempt in (1, 2):
            cm = exclusive_lock(path, purpose="queue-runner")
            try:
                cm.__enter__()
            except LockHeldError as exc:
                if attempt == 1 and exc.info.local_process_alive is False:
                    LOG.warning("removing the queue-runner lock of a process that is gone: %s", exc.info.pid)
                    path.unlink(missing_ok=True)
                    continue
                who = f"pid {exc.info.pid}" if exc.info.pid else "another process"
                raise FstkError(f"The queue is already being run by another FromStunToKill window ({who}). "
                                "Use that window, or close it first.") from None
            self._runner_lock = cm
            return

    def _release_runner_lock(self) -> None:
        cm, self._runner_lock = self._runner_lock, None
        if cm is not None:
            with contextlib.suppress(Exception):
                cm.__exit__(None, None, None)

    def other_runner(self) -> str | None:
        """Who runs the queue in another process, else None."""
        return None if self._runner_lock is not None else self.store.other_runner()

    def orphaned(self) -> list[Item]:
        """Work waiting in a queue that no window runs: this app does not run it and no other live process holds
        it. An item still marked running by a process that is gone is put back to waiting (it resumes where it
        stopped). Mac 2026-11-30: after a restart the new window started while the old one was still stopping;
        the old one then put the intake back to waiting and let go, and nothing picked it up."""
        if self._runner_lock is not None:
            return []
        with self.store.lock:
            self.store.sync()
            if self.store.other_runner() is not None:
                return []
            back = [it for it in self.store.items if it.status == RUNNING and it.id not in self.active]
            for it in back:
                it.status, it.detail = QUEUED, "resumes where it stopped"
            if back:
                self.store.save()
            return [it for it in self.store.items if it.status in (QUEUED, HELD)]

    # -- control
    @property
    def running(self) -> bool:
        return self.store.running

    def start(self) -> None:
        self._acquire_runner_lock()
        with self.store.lock:
            self.store.running = True
            self.store.save()
        self._ensure_thread()
        self._changed("")

    def stop(self) -> None:
        """Start nothing new; items already running carry on."""
        with self.store.lock:
            self.store.running = False
            self.store.save()
        self._changed("")

    def is_paused(self, item_id: str) -> bool:
        try:
            return self.store.get(item_id).paused
        except FstkError:
            return False

    def set_paused(self, item_id: str, paused: bool) -> None:
        """Pause or resume this item alone (ADR 0044): one that runs stands still where it is, one that waits does not
        start. Kept over a restart of the app."""
        with self.store.lock:
            it = self.store.get(item_id)
            if it.status not in (QUEUED, RUNNING, HELD):
                return
            it.paused = paused
            self.store.save()
        with self._lock:
            entry = self.active.get(item_id)
        LOG.info("queue item %s %s %s", it.episode, it.kind, "paused" if paused else "goes on")
        if entry and entry[1] is not None:
            entry[1].pause() if paused else entry[1].resume()
        self._changed(item_id)

    def cancel(self, item_id: str) -> None:
        with self._lock:
            entry = self.active.get(item_id)
        if entry and entry[1] is not None:
            entry[1].cancel.set()
            with contextlib.suppress(Exception):
                entry[1].resume()

    def cancel_all(self) -> None:
        for item_id in list(self.active):
            self.cancel(item_id)

    def shutdown(self, timeout: float = 120.0) -> bool:
        """Stop the dispatcher and every running item (app closing). The queue's running flag is kept, so it
        starts again next time. Returns False if something did not stop within ``timeout``."""
        self._stop.set()
        self.cancel_all()
        deadline = time.monotonic() + timeout
        for thread, _engine in list(self.active.values()):
            thread.join(max(0.0, deadline - time.monotonic()))
        if self._thread:
            self._thread.join(max(0.0, deadline - time.monotonic()))
        with self.store.lock:
            for it in self.store.items:
                if it.status == STOPPED and it.detail.startswith("stopped"):
                    it.status, it.detail = QUEUED, "resumes where it stopped"
            self.store.save()
        stopped = not any(t.is_alive() for t, _ in self.active.values())
        if stopped:
            self._release_runner_lock()
        return stopped

    def pause_new(self) -> None:
        """Start nothing new in this app until ``resume_new`` (not saved: after a restart the queue carries on)."""
        self.hold_new = True

    def wind_down(self) -> None:
        """For a restart: start nothing new, and let each running item finish only the step(s) it is on; it then
        waits in the queue again and carries on from its next step (owner 2026-12-01: at the end of the current
        stage, not of the whole intake or delivery)."""
        self.hold_new = True
        with self._lock:
            engines = [e for i, (_t, e) in self.active.items() if e is not None and i not in self._despite_restart]
        for engine in engines:
            engine.wind_down.set()

    def resume_new(self) -> None:
        self.hold_new = False
        self._held_retry.clear()
        self._despite_restart.clear()
        with self._lock:
            engines = [e for _t, e in self.active.values() if e is not None]
        for engine in engines:
            engine.wind_down.clear()

    def restart_hold(self, item: Item) -> str:
        """How a waiting restart affects ``item``: "held" (queued, starts after the restart), "last-step" (running,
        finishing its step before the restart) or "" (not affected)."""
        if not self.hold_new or item.id in self._despite_restart or item.paused:
            return ""
        if item.status == QUEUED and not self._may_download(item):
            return "held"
        entry = self.active.get(item.id)
        engine = entry[1] if entry else None
        if item.status == RUNNING and engine is not None and engine.wind_down.is_set() and not self.downloading(item.id):
            return "last-step"
        return ""

    def _may_download(self, item: Item) -> bool:
        """An intake that still has (or may have) something to download: a waiting restart never holds it. The
        restart may stop it, and it carries on from what is on disk."""
        return item.kind == "intake" and (not item.job or item.job not in self._downloaded)

    def start_despite_restart(self, item_id: str) -> None:
        """Start (or carry on) this item although a restart waits: it runs to its end, and the restart waits for it
        (owner 2026-12-02). Other items stay held."""
        self._despite_restart.add(item_id)
        with self._lock:
            entry = self.active.get(item_id)
        if entry and entry[1] is not None:
            entry[1].wind_down.clear()                 # running and winding down: it carries on with its next steps
        LOG.info("queue item %s starts despite the waiting restart", item_id)

    def busy(self, *, ignore_downloads: bool = False) -> bool:
        """An item runs here. ``ignore_downloads``: not counting intakes still downloading, which a restart may stop
        (the download resumes from what is on disk after it)."""
        with self._lock:
            alive = [i for i, (t, _e) in self.active.items() if t.is_alive() and i not in self.stuck]
        return any(not (ignore_downloads and self.downloading(i)) for i in alive)

    # -- internals
    def drop_overtaken(self, episode: str | None = None) -> None:
        """Items that wait for a person although a newer run of the episode has taken their place leave the queue
        (``overtaken``: does this job wait for nothing any more?). Their jobs stay on disk. S01E02, 2026-12-31: its first
        run waited for the check of a file that two remakes had replaced; the episode read "needs you", with nothing to
        review."""
        if self.overtaken is None:
            return
        with self.store.lock:
            waits = [i for i in self.store.items if i.status == REVIEW and i.job and episode in (None, i.episode)]
        gone = set()
        for it in waits:
            try:
                if self.overtaken(it.episode, it.job):
                    gone.add(it.id)
            except Exception:                              # not known: it stays
                LOG.exception("could not see whether %s of %s still waits", it.job, it.episode)
        with self.store.lock:
            gone = {i.id for i in self.store.items if i.id in gone and i.status == REVIEW}
            if gone:
                self.store.items = [i for i in self.store.items if i.id not in gone]
                self.store.save()
        for it in waits:
            if it.id in gone:
                LOG.info("queue item %s %s leaves the queue: a newer run has taken the place of %s", it.episode, it.kind, it.job)
                self._changed(it.id)
                if self.on_overtaken:
                    with contextlib.suppress(Exception):
                        self.on_overtaken(it.episode)

    def _changed(self, item_id: str) -> None:
        if self.on_change:
            with contextlib.suppress(Exception):
                self.on_change(item_id)

    def _ensure_thread(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="queue-dispatch", daemon=True)
            self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._dispatch()
            except Exception:  # never let the dispatcher die silently
                LOG.exception("queue dispatcher error")
            self._stop.wait(self.poll)

    def check_stalls(self, now: float | None = None) -> list[str]:
        """Find runs stuck in their start. Each is reported once, with where its thread is, and gives up its place
        in the heavy queue (other runs may take the heavy steps) and its hold on a waiting restart. Returns the
        item ids newly found stuck."""
        now = time.monotonic() if now is None else now
        with self._lock:
            candidates = [(i, t, e) for i, (t, e) in self.active.items() if e is not None and t.is_alive()]
        found = []
        for item_id, _t, engine in [c for c in candidates if c[0] in self.stuck]:
            if getattr(engine, "phase", "") not in STARTUP_PHASES:      # it got going after all
                self.stuck.discard(item_id)
                LOG.info("queue item %s carried on after being stuck while starting", item_id)
                with contextlib.suppress(FstkError):
                    it = self.store.get(item_id)
                    if it.detail.startswith("stuck while starting"):
                        it.detail = ""
                        self.store.save()
                self._changed(item_id)
        candidates = [c for c in candidates if c[0] not in self.stuck]
        for item_id, thread, engine in candidates:
            phase = getattr(engine, "phase", "")
            since = getattr(engine, "phase_since", now)
            if phase not in STARTUP_PHASES or now - since < self.stall_after:
                continue
            from fstk.workflow.engine import HEAVY  # already loaded: the engine exists

            self.stuck.add(item_id)
            found.append(item_id)
            HEAVY.arrive(getattr(engine, "job", ""))
            LOG.warning("queue item %s is stuck while starting: %s for %.0f min (normally seconds); it no longer "
                        "holds other runs back. Where its thread is:\n%s", item_id, phase, (now - since) / 60,
                        _stack(getattr(engine, "thread_id", None) or getattr(thread, "ident", None)))
            with contextlib.suppress(FstkError):
                it = self.store.get(item_id)
                it.detail = STUCK_START.format(phase=phase)
                it.step = ""
                self.store.save()
            self._changed(item_id)
        return found

    def _dispatch(self) -> None:
        with contextlib.suppress(Exception):
            self.check_stalls()
        with self._lock:
            for item_id in [k for k, (t, _e) in self.active.items() if not t.is_alive()]:
                self.active.pop(item_id)
                self.stuck.discard(item_id)
            active_eps = set()
            for item_id in self.active:
                with contextlib.suppress(FstkError):
                    running = self.store.get(item_id)
                    active_eps.add(running.episode)
                    if paired(running):
                        active_eps.add(running.group)
        # what may start is worked out without the lock: the checks read files and the shared folder, and the window
        # needs the lock to answer a click (a check of 4 s froze it for 3.2 s; deep analysis 4, 2026-12-24)
        if self.store.running:
            for it in self.store.eligible(active_eps):
                if it.paused:
                    continue
                # a restart is waiting: start nothing new except a download, which the restart may stop and
                # which then resumes (owner 2026-12-02); its engine starts only the download step. When that is
                # done the item waits for the restart
                held = self.hold_new and it.id not in self._despite_restart
                if held and (not self._may_download(it)
                             or time.monotonic() < self._held_retry.get(it.id, 0.0)):
                    continue
                # downloads are limited by disk space only (each reserves its size; one that does not fit is
                # blocked by the space check), not by the number of items running (owner 2026-12-01)
                if it.kind != "intake" and self.slots_used() >= self.max_active:
                    self._say_full(it)
                    continue
                if it.episode in active_eps or (paired(it) and it.group in active_eps):
                    continue
                if self._already_done(it):
                    continue
                why = (self._share_wait(it) or self.gate(it.episode) or (self._dvd_wait(it.episode) if it.kind == "delivery" else "")
                       or self.download_wait(it))
                if why:                          # its media are on their way here: it starts once they are
                    if it.detail != why:
                        it.detail = why
                        self.store.save()
                        self._changed(it.id)
                    continue
                if self._start_item(it):
                    active_eps.add(it.episode)
                    if paired(it):
                        active_eps.add(it.group)
        with self._lock:
            busy = bool(self.active)
            if not busy and not self.store.running:
                self._release_runner_lock()
        if self._was_busy and not busy and self.store.running and not any(
                i.status in (QUEUED, RUNNING) and not i.paused for i in self.store.items):
            LOG.info("queue finished")
            if self.on_idle:
                with contextlib.suppress(Exception):
                    self.on_idle()
        self._was_busy = busy

    def _say_full(self, it: Item) -> None:
        """No place is free for this one: say so, or what else it would wait for. The reason was only looked at when a place
        was free, and "choose its DVD" stood there long after the DVD was chosen (S02E04, owner 2026-12-30)."""
        why = self.gate(it.episode) or (self._dvd_wait(it.episode) if it.kind == "delivery" else "") or \
            f"{SLOT_WAIT} {self.max_active} episode{'s are' if self.max_active != 1 else ' is'} worked on at a time"
        with self.store.lock:
            if it.detail == why or it.status != QUEUED or it not in self.store.items:
                return
            it.detail = why
            self.store.save()
        self._changed(it.id)

    def _start_item(self, it: Item) -> bool:
        """Start a run of ``it``, unless it was stopped, held or removed while the checks were made."""
        with self._lock, self.store.lock:
            if self._stop.is_set() or not self.store.running or it.status != QUEUED or it.paused or it not in self.store.items or it.id in self.active \
                    or (self.hold_new and it.id not in self._despite_restart and not self._may_download(it)):
                return False
            if it.job:                                   # a resumed item: its place counts from now (see HeavyGate)
                from fstk.workflow.engine import HEAVY

                HEAVY.expect(it.job, self.store.position(it))
            t = threading.Thread(target=self._run_item, args=(it,), name=f"queue-{it.episode}", daemon=True)
            self.active[it.id] = (t, None)
            it.status, it.started_utc, it.detail = RUNNING, utc_now_iso(), "starting"
            self.store.save()
            t.start()
        self._changed(it.id)
        return True

    def _note_download(self, it: Item, state: Any) -> None:
        """After a run: is there anything left to download? (``_may_download``)"""
        steps = (state.get("steps") or {}) if isinstance(state, dict) else {}
        if it.kind != "intake" or not it.job or not steps:
            return
        if (steps.get("download") or {"status": "passed"}).get("status") in ("passed", "skipped"):
            self._downloaded.add(it.job)
            return
        self._downloaded.discard(it.job)
        if it.status == QUEUED:                  # it ended by itself without downloading: not twice a second
            self._held_retry[it.id] = time.monotonic() + HELD_RETRY_S

    def _run_item(self, it: Item) -> None:
        from fstk.workflow.engine import load_plan
        from fstk.workflow.progress import ProgressTracker

        engine = None
        expected = it.job or ""
        try:
            if not it.plan or not Path(it.plan).is_file():
                it.plan = str(self.planner(it.episode, it.kind))
            plan = load_plan(it.plan)
            it.job = plan["job"]
            tracker = ProgressTracker(plan, self.timings) if self.timings is not None else ProgressTracker(plan)
            if self.bytes_hints is not None:
                with contextlib.suppress(Exception):             # an estimate, never a reason to stop
                    tracker.bytes_hint = dict(self.bytes_hints(plan))
            if self.size_hints is not None:
                with contextlib.suppress(Exception):
                    tracker.size_hint = dict(self.size_hints(plan))
            self.trackers[it.id] = tracker

            def events(ev: dict, _it=it, _tr=tracker) -> None:
                _tr.on_event(ev)
                if ev.get("kind") == "step-passed" and engine is not None and self._leaves(_it, _tr, ev):
                    engine.wind_down.set()             # before any other step starts: this one is still "running"
                snap = _tr.snapshot()
                _it.progress = snap.overall
                cur = snap.current[0] if snap.current else None
                _it.waiting_turn = cur is None and any(s.status == "queued" for s in snap.steps)
                if cur:
                    _it.step = f"{cur.id}: {cur.message}" if cur.message else cur.id
                elif ev.get("kind") == "step-waiting":
                    _it.step = f"{ev.get('step')}: {ev.get('detail')}"
                else:
                    _it.step = snap.headline()
                if self.on_event:
                    with contextlib.suppress(Exception):
                        self.on_event(_it.id, ev)

            from fstk.workflow.engine import HEAVY

            if expected and expected != it.job:
                HEAVY.arrive(expected)                 # it was planned afresh under a new job name
            HEAVY.expect(it.job, self.store.position(it))  # its place counts before it first asks for the slot
            expected = it.job
            engine = self.engine_factory(it.plan, events, self.store.position(it))
            with self._lock:
                self.active[it.id] = (self.active[it.id][0], engine)
                if self.hold_new and it.id not in self._despite_restart:   # a restart is waiting: no new step
                    engine.wind_down.set()                 # (but a download, which the restart may stop)
            if it.paused:                                  # paused while it was starting
                engine.pause()
            it.detail = ""
            self.store.save()
            self._changed(it.id)
            LOG.info("queue start %s %s job=%s", it.episode, it.kind, it.job)
            self.drop_overtaken(it.episode)
            with contextlib.suppress(Exception):
                state_path = engine.state_path
                if Path(state_path).is_file():
                    tracker.load_state(read_json(state_path))
            state = engine.run()
            it.status, it.detail = outcome(state, engine.cancel.is_set())
            self._note_download(it, state)
        except FstkError as exc:
            it.status, it.detail = (STOPPED if engine is not None and engine.cancel.is_set() else BLOCKED), str(exc)
        except Exception as exc:  # unexpected: keep the queue going
            LOG.exception("queue item %s crashed", it.id)
            it.status, it.detail = FAILED, f"internal error: {exc!r}"
        if it.status == STOPPED and self._stop.is_set():
            # stopped because the app is closing or restarting, after ``shutdown`` stopped waiting for it (Flex
            # 2026-12-17: three downloads stuck on a lost connection ended 13 s to 2 min after the window closed, as
            # "stopped", and the new window found nothing to resume): it waits in the queue again
            it.status, it.detail = QUEUED, "resumes where it stopped"
        if it.status != QUEUED:
            it.paused = False
        if expected:
            from fstk.workflow.engine import HEAVY

            HEAVY.arrive(expected)
        it.finished_utc = utc_now_iso()
        if it.status == DONE:
            it.progress = 1.0
        LOG.info("queue end %s %s → %s %s", it.episode, it.kind, it.status, it.detail)
        self.store.save()
        self.drop_overtaken(it.episode)
        self._changed(it.id)
        if self.on_finished:
            with contextlib.suppress(Exception):
                self.on_finished(it)

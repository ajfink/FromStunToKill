"""Workflow engine: run a plan of stage steps as a DAG with durable, verifiable state.

Plan (``fstk-workflow-plan-v1``)::

    {"schema": ..., "episode": "DS9:S01E20", "job": "s01e20-cadence",
     "steps": [{"id": "probe", "stage": "dvd-probe", "params": {...}, "after": []}, ...]}

Execution rules
* A step runs when every step in ``after`` has passed and (if that step's stage declares a
  ``review``) its approval is current. Ready steps run concurrently up to the profile's
  per-resource limits.
* Gates are evaluated against the manifest immediately before planning the step.
* Space: a step that declares ``SpaceNeed`` runs inside a ledger reservation.
* Commit: after ``verify`` returns no issues, proposed measurements/artifacts are committed
  in one manifest transaction whose evidence includes the step's input and output
  fingerprints. Otherwise nothing is written.
* Resume: a previously passed step is reused only if its recorded input and output
  fingerprints still match; otherwise it reruns and its dependents are invalidated.
* Exit codes are never success: success is ``verify() == []``.

State lives at ``<data_root>/episodes/<S>/<C>/plans/<job>/state.json`` (atomic replace); each
step logs to ``.../logs/<job>/<step>.log``.
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import threading
import time
import traceback
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import fstk.stages  # noqa: F401  (registers built-in stages)
from fstk.config.profile import Profile
from fstk.core.errors import FstkError, GateError, WorkflowError
from fstk.core.fsio import atomic_write_json, canonical_json, exclusive_lock, read_json
from fstk.core.hashing import Fingerprint, sha256_bytes
from fstk.core.identity import EpisodeId
from fstk.core.timeutil import utc_now_iso
from fstk.evidence.approvals import ApprovalBook
from fstk.manifest.store import ManifestStore
from fstk.stages.base import (
    REGISTRY,
    RESOURCES,
    StageContext,
    StepOutput,
    StepPlan,
    carries_on,
    get_stage,
    input_scope_for,
    output_scope_for,
    skips_reviews,
)
from fstk.tools.process import Cancel
from fstk.workspace.space import SpaceLedger
from fstk.workspace.volumes import hint_for_space

LOG = logging.getLogger("fstk.engine")
#: a state that could not be saved is tried again after each of these seconds
SAVE_AGAIN_S = (0.2, 0.5, 1.0, 2.0, 4.0, 8.0, 15.0)
PLAN_SCHEMA = "fstk-workflow-plan-v1"
STATE_SCHEMA = "fstk-workflow-state-v1"
TERMINAL = ("passed", "failed", "cancelled", "blocked")

EventSink = Callable[[dict[str, Any]], None]


@dataclass
class EpisodeWorkspace:
    profile: Profile
    episode: EpisodeId

    @property
    def state_dir(self) -> Path:
        return self.profile.episode_state_dir(self.episode)

    @property
    def store(self) -> ManifestStore:
        return ManifestStore(self.state_dir / "manifest")

    @property
    def approvals(self) -> ApprovalBook:
        return ApprovalBook(self.state_dir / "approvals")

    def job_dir(self, job: str) -> Path:
        return self.state_dir / "plans" / job

    def log_dir(self, job: str) -> Path:
        return self.state_dir / "logs" / job


# ------------------------------------------------------------------------------ plan
def retired_steps(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """(step id, stage) of the plan's steps whose stage this version no longer has.

    A saved job can name stages that were removed since it was made (``pad-audit`` and ``pad-repair`` went with
    ADR 0004). Such a job cannot run; a new job of the same kind carries its finished steps over instead."""
    steps = plan.get("steps")
    if not isinstance(steps, list):
        return []
    return [(str(s.get("id")), str(s.get("stage"))) for s in steps
            if isinstance(s, dict) and s.get("stage") not in REGISTRY]


def retired_steps_message(job: str, retired: list[tuple[str, str]]) -> str:
    """What to tell the operator about a plan whose steps this version cannot run."""
    steps = ", ".join(f"{stage} (step {sid})" for sid, stage in retired)
    return (f"unknown stage(s) in job {job!r}: {steps}. If this job was saved by an older version of "
            "FromStunToKill, start a new run of the episode instead: its finished steps are carried over.")


def validate_plan(plan: dict[str, Any]) -> None:
    if plan.get("schema") != PLAN_SCHEMA:
        raise WorkflowError(f"plan schema must be {PLAN_SCHEMA}")
    job = str(plan.get("job") or "")
    if not job or not all(c.isalnum() or c in "-_." for c in job):
        raise WorkflowError("plan.job must be a non-empty [A-Za-z0-9._-] identifier")
    EpisodeId.parse(plan.get("episode", ""))
    steps = plan.get("steps")
    if not isinstance(steps, list) or not steps:
        raise WorkflowError("plan.steps must be a non-empty list")
    ids = [s.get("id") for s in steps]
    if len(set(ids)) != len(ids) or not all(isinstance(i, str) and i for i in ids):
        raise WorkflowError("step ids must be unique non-empty strings")
    retired = retired_steps(plan)
    if retired:
        raise WorkflowError(retired_steps_message(job, retired))
    for s in steps:
        if not isinstance(s.get("params", {}), dict):
            raise WorkflowError(f"step {s['id']}: params must be an object")
        for dep in s.get("after", []):
            if dep not in ids:
                raise WorkflowError(f"step {s['id']} depends on unknown step {dep!r}")
    # cycle check (Kahn)
    indeg = {s["id"]: len(s.get("after", [])) for s in steps}
    children: dict[str, list[str]] = {i: [] for i in ids}
    for s in steps:
        for dep in s.get("after", []):
            children[dep].append(s["id"])
    queue = [i for i, d in indeg.items() if d == 0]
    seen = 0
    while queue:
        n = queue.pop()
        seen += 1
        for c in children[n]:
            indeg[c] -= 1
            if indeg[c] == 0:
                queue.append(c)
    if seen != len(ids):
        raise WorkflowError("plan has a dependency cycle")


def plan_digest(plan: dict[str, Any]) -> str:
    return sha256_bytes(canonical_json(plan))


def _descendants(plan: dict[str, Any], step_id: str) -> set[str]:
    out: set[str] = set()
    frontier = [step_id]
    while frontier:
        cur = frontier.pop()
        for s in plan["steps"]:
            if cur in s.get("after", []) and s["id"] not in out:
                out.add(s["id"])
                frontier.append(s["id"])
    return out


# ------------------------------------------------------------------------------ engine
HEAVY_RESOURCES = ("compute", "gpu")
#: ``Engine.look_ahead`` reads a file whose date moved only up to this size
LOOK_AHEAD_READS_BYTES = 64 * 1024 * 1024


class HeavyGate:
    """One heavy job at a time across every plan this app runs (owner decision 2026-11-23).

    A run that holds the gate may run its own compute and GPU steps under its own limits; every other run
    waits until it has none left. Downloads and prep steps never wait here, so the next episode can download
    while this one stacks or encodes. When the gate frees, the waiting run with the lowest ``priority``
    (its queue position) gets it next.

    A run the queue has just started is *expected* (``expect``) until its first scheduling pass (``arrive``): a
    resumed run first checks its finished steps (hashing large files, minutes), and a lower-ranked run must not take
    the slot in that time (Flex 2026-12-01: after a restart S02E11's stack render, third in the queue, took the slot
    while S02E07, first, was still checking, and S02E07 then waited four hours)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._holder: object | None = None
        self._label = ""
        self._count = 0
        self._waiting: dict[object, int] = {}
        self._expected: dict[str, int] = {}

    def expect(self, key: str, priority: int) -> None:
        with self._lock:
            self._expected[key] = priority

    def arrive(self, key: str) -> None:
        with self._lock:
            self._expected.pop(key, None)

    def try_acquire(self, owner: object, priority: int = 1_000_000, label: str = "") -> bool:
        with self._lock:
            if self._holder not in (None, owner):
                self._waiting[owner] = priority
                return False
            ahead = [p for o, p in self._waiting.items() if o is not owner]
            ahead += [p for k, p in self._expected.items() if k != getattr(owner, "job", None)]
            if self._holder is None and any(p < priority for p in ahead):
                self._waiting[owner] = priority
                return False
            self._waiting.pop(owner, None)
            self._holder, self._label = owner, label
            self._count += 1
            return True

    def release(self, owner: object) -> None:
        with self._lock:
            if self._holder is owner:
                self._count -= 1
                if self._count <= 0:
                    self._holder, self._count, self._label = None, 0, ""

    def lend(self, owner: object) -> int:
        """``owner`` is paused: others may go, and it is no longer in line. How many of its steps had the gate."""
        with self._lock:
            self._waiting.pop(owner, None)
            self._expected.pop(getattr(owner, "job", ""), None)
            if self._holder is not owner:
                return 0
            count, self._holder, self._count, self._label = self._count, None, 0, ""
            return count

    def take_back(self, owner: object, count: int, priority: int, label: str) -> bool:
        """``owner`` goes on with the ``count`` steps it stood still in, once it is its turn."""
        if not self.try_acquire(owner, priority, label):
            return False
        with self._lock:
            self._count += count - 1
        return True

    def forget(self, owner: object) -> None:
        with self._lock:
            self._waiting.pop(owner, None)
            if self._holder is owner:
                self._holder, self._count, self._label = None, 0, ""

    @property
    def holder_label(self) -> str:
        with self._lock:
            return self._label


HEAVY = HeavyGate()
#: Line-up and sound decoding of newly downloaded captures (resource ``lineup``, ADR 0033): one run at a time, beside
#: whatever holds ``HEAVY``. The Legion's episodes waited 10 hours for the heavy slot to do work of 1–2 cores.
PREPARING = HeavyGate()


class Combining:
    """The drives captures are being combined from right now. Lining captures up reads their drive as fast as it goes
    (886 MB/s on the Legion), and so does combining: a line-up on the same drive waits until the combine is done.
    The combine itself never waits: it is the nearer to a finished file."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._on: dict[object, tuple[object, str]] = {}

    def begin(self, owner: object, drive: object, label: str) -> None:
        with self._lock:
            self._on[owner] = (drive, label)

    def end(self, owner: object) -> None:
        with self._lock:
            self._on.pop(owner, None)

    def on(self, drive: object) -> str:
        """The episode being combined from ``drive`` ("" = none)."""
        with self._lock:
            return next((label for d, label in self._on.values() if d == drive), "")


COMBINING = Combining()


def capture_drive(profile, episode, sources: dict | None) -> object:
    """What tells the drive of an episode's captures from another (the nearest folder that is there); None when it
    cannot be told, which counts as one drive."""
    try:
        folder = profile.episode_downloads(episode, sources)
        while not folder.exists() and folder != folder.parent:
            folder = folder.parent
        return os.stat(folder).st_dev
    except (OSError, FstkError, KeyError, ValueError):
        return None


def _gate(resource: str | None) -> HeavyGate | None:
    return HEAVY if resource in HEAVY_RESOURCES else PREPARING if resource == "lineup" else None


class _Either:
    """The run's cancel or this step's own (a review of what it works from was rejected): set when either is."""

    def __init__(self, run: threading.Event):
        self.run, self.own = run, threading.Event()
        self.pause = getattr(run, "pause", None)               # paused with the run

    def is_set(self) -> bool:
        return self.run.is_set() or self.own.is_set()

    def set(self) -> None:
        self.own.set()

    def wait(self, timeout: float | None = None) -> bool:
        end = None if timeout is None else time.monotonic() + timeout
        while not self.is_set():
            left = 0.25 if end is None else min(0.25, end - time.monotonic())
            if left <= 0:
                break
            self.run.wait(left)
        return self.is_set()


class Engine:
    def __init__(self, profile: Profile, plan: dict[str, Any], *, actor: str,
                 events: EventSink | None = None, tool_overrides: dict[str, Any] | None = None,
                 ledger: SpaceLedger | None = None, priority: int = 1_000_000):
        validate_plan(plan)
        self.profile = profile
        self.plan = plan
        self.actor = actor
        self.episode = EpisodeId.parse(plan["episode"])
        self.ws = EpisodeWorkspace(profile, self.episode)
        self.job = plan["job"]
        self.state_path = self.ws.job_dir(self.job) / "state.json"
        self.lock_path = self.ws.job_dir(self.job) / ".job.lock"
        self.events = events
        self.tool_overrides = tool_overrides or {}
        self.ledger = ledger or SpaceLedger.for_profile(profile)
        self.cancel = Cancel()                     # with the pause switch of this run only (ADR 0044)
        # "Restart when idle" (owner 2026-12-01): start no further step; the steps running now finish, then the run
        # ends with the rest "interrupted" and its queue item waits again, carrying on from the next step later
        self.wind_down = threading.Event()
        self.priority = priority
        self._waiting_heavy: set[str] = set()
        self._progress_logged: dict[str, float] = {}
        self._state_lock = threading.Lock()
        self.state: dict[str, Any] = {}
        self._stops: dict[str, _Either] = {}       # running step → its own cancel (ADR 0034)
        self._pause_lock = threading.Lock()
        self._lent: dict[HeavyGate, tuple[int, str]] = {}      # paused: the gates it gave up (steps in them, label)
        self._resuming = False                      # resumed, and waiting for its turn in those
        self._gate_label: dict[HeavyGate, str] = {}
        self._combining: tuple[object, str] | None = None
        self._looking = False                      # ``look_ahead``: nothing is saved, no event goes out
        #: where the run is before its steps start (the queue's watchdog reads it): these phases take seconds; one
        #: that lasts minutes is a stuck start (Legion 2026-12-03: after a restart S02E15's run stopped between
        #: its tool checks and "verifying", silently, and its place in the heavy queue held S01E16 back)
        self.phase, self.phase_since, self.thread_id = "created", time.monotonic(), None

    def _phase(self, name: str) -> None:
        self.phase, self.phase_since = name, time.monotonic()

    # ---------------------------------------------------------------- pause / resume
    @property
    def paused(self) -> bool:
        """The person paused this run (and has not said to go on)."""
        return self.cancel.pause.is_paused and not self._resuming

    def pause(self) -> None:
        """Freeze this run's tools where they are and start no new step until ``resume``. Other runs carry on, and may
        have the heavy slot meanwhile (ADR 0044)."""
        with self._pause_lock:
            self._resuming, new = False, not self.cancel.pause.is_paused
            self.cancel.pause.pause()
        if new:
            self._emit("paused")

    def resume(self) -> None:
        """Go on: at once, or when it is this run's turn again if it stood still in a heavy step."""
        with self._pause_lock:
            if not self.cancel.pause.is_paused or self._resuming:
                return
            self._resuming = bool(self._lent)
            if not self._resuming:
                self.cancel.pause.resume()
        self._emit("resume-waits" if self._resuming else "resumed")

    def _mind_the_pause(self) -> bool:
        """Every pass of the scheduler: give up the gates while paused, take them back before going on. True while it
        stands still."""
        with self._pause_lock:
            if not self.cancel.pause.is_paused:
                return False
            if not self._resuming:
                for gate in (HEAVY, PREPARING):
                    if count := gate.lend(self):
                        self._lent[gate] = (count + self._lent.get(gate, (0, ""))[0], self._gate_label.get(gate, ""))
                if self._combining is not None:
                    COMBINING.end(self)
                return True
            for gate, (count, label) in list(self._lent.items()):
                if not gate.take_back(self, count, self.priority, label):
                    return True
                del self._lent[gate]
            if self._combining is not None:
                COMBINING.begin(self, *self._combining)
            self._resuming = False
            self.cancel.pause.resume()
        self._emit("resumed")
        return False

    # ---------------------------------------------------------------- disk-space recheck
    @staticmethod
    def blocked_by_space(st: dict[str, Any]) -> bool:
        return st.get("status") == "blocked" and any("SPACE FAIL" in str(i) for i in st.get("issues") or [])

    def recheck_space(self) -> dict[str, Any]:
        """Re-measure free space for every step blocked by the disk-space check; a step that now fits goes back to
        pending (a running engine launches it at once; otherwise the next run does). Returns {step: SpaceCheck}.
        Steps blocked for any other reason are left alone."""
        results: dict[str, Any] = {}
        for s in self.plan["steps"]:
            sid = s["id"]
            st = self.state["steps"][sid]
            if not self.blocked_by_space(st):
                continue
            stage = get_stage(s["stage"])
            ctx = StageContext(self.profile, self.episode, self.ws.store, self.actor, cancel=self.cancel,
                               log_dir=self.ws.log_dir(self.job) / sid, tool_overrides=self.tool_overrides,
                               previous=_prior_attempt(st) or st.get("prior_attempt"))
            try:
                splan = stage.plan(ctx, dict(s.get("params") or {}))
            except FstkError as exc:
                self._emit("space-rechecked", step=sid, detail=f"cannot re-plan: {exc}", ok=False)
                continue
            if splan.space is None:
                continue
            target = splan.space.target or ctx.root(splan.space.root)
            check = self.ledger.check(target, splan.space.planned_gib)
            check = replace(check, was_free_bytes=self._last_free_bytes(st), was_target=self._last_target(st),
                                        measured_at=time.strftime("%H:%M:%S"))
            st["space_checked"] = {"free_bytes": check.free_bytes, "target": str(check.target), "at": utc_now_iso()}
            results[sid] = check
            if check.ok:
                with self._state_lock:
                    st.update(status="pending", issues=[])
                    st.pop("finished_utc", None)
                self._emit("step-unblocked", step=sid, detail=check.describe())
            else:
                with self._state_lock:
                    st["issues"] = [check.describe() + " — make space or move the work root; the reserve is never "
                                    "lowered and nothing is deleted without the operator's authorization. "
                                    + hint_for_space(check.reserve_bytes / 2**30, target)]
                self._emit("space-rechecked", step=sid, detail=st["issues"][0], ok=False)
        self._save()
        return results

    @staticmethod
    def _last_free_bytes(st: dict[str, Any]) -> int | None:
        """Free bytes at the previous measurement: the recheck's own record, else the figure in the blocking message."""
        last = st.get("space_checked")
        if isinstance(last, dict) and isinstance(last.get("free_bytes"), int):
            return last["free_bytes"]
        for issue in st.get("issues") or []:
            m = re.search(r"free=([\d.]+) GiB", str(issue))
            if m:
                return round(float(m.group(1)) * 2**30)
        return None

    @staticmethod
    def _last_target(st: dict[str, Any]) -> str | None:
        """The folder of the previous measurement, as ``_last_free_bytes`` finds its figure."""
        last = st.get("space_checked")
        if isinstance(last, dict) and isinstance(last.get("free_bytes"), int):
            return last.get("target") if isinstance(last.get("target"), str) else None
        for issue in st.get("issues") or []:
            m = re.search(r"target=(.+?) \| free=", str(issue))
            if m:
                return m.group(1)
        return None

    def recheck_space_offline(self) -> dict[str, Any]:
        """The same recheck when no run is active here: edits the saved job state under the job lock."""
        with exclusive_lock(self.lock_path, purpose=f"recheck-space:{self.job}", break_stale=True):
            self._load_or_init()
            return self.recheck_space()

    # ---------------------------------------------------------------- state
    def _emit(self, kind: str, **data) -> None:
        if self._looking:
            return
        self._log_event(kind, data)
        if self.events:
            with contextlib.suppress(Exception):  # observers never break a run
                self.events({"kind": kind, "utc": utc_now_iso(), "job": self.job, **data})

    def _log_event(self, kind: str, data: dict) -> None:
        """Every event goes to the application log; progress only every 30 s per step (it is frequent)."""
        with contextlib.suppress(Exception):
            sid = data.get("step", "")
            if kind == "progress":
                now = time.monotonic()
                last = self._progress_logged.get(sid, -1e9)
                if now - last < 30:
                    return
                self._progress_logged[sid] = now
            detail = {k: v for k, v in data.items() if k not in ("step",)}
            level = logging.WARNING if kind in ("step-failed", "step-blocked", "tool-version-drift") else logging.INFO
            LOG.log(level, "%s job=%s step=%s %s", kind, self.job, sid, detail if detail else "")

    def _preflight(self) -> None:
        """Every tool the plan's steps use must resolve and run before anything starts (``workflow.preflight``)."""
        from fstk.core.errors import PreflightError
        from fstk.workflow import preflight

        warnings: list[str] = []
        problems = preflight.tool_problems(self.profile, preflight.plan_tools(self.plan), skip=self.tool_overrides,
                                           warnings=warnings)
        if warnings:
            self._emit("preflight-warning", issues=warnings)
        if problems:
            self._emit("preflight-failed", issues=problems)
            raise PreflightError(preflight.describe(problems))

    def _record_tool_versions(self) -> None:
        """Trace which tool/library versions this run used; report drift (never blocks a run)."""
        from fstk.tools.requirements import record_versions

        with contextlib.suppress(Exception):
            drift = record_versions(self.profile, self.profile.root("reports", self.episode))
            if drift:
                self._emit("tool-version-drift", changes=drift)

    def _save(self) -> None:
        """Save the run's state. A disk that refuses for a moment (a virus scanner, a drive waking up, a share that is
        away) is asked again for about half a minute: one refused save used to end the whole run, and the step that
        had just passed was done again (deep analysis 4, 2026-12-24)."""
        for left in range(len(SAVE_AGAIN_S), -1, -1):
            try:
                with self._state_lock:
                    atomic_write_json(self.state_path, self.state)
                return
            except OSError as exc:
                if not left:
                    LOG.error("the state of %s could not be saved: %s", self.job, exc)
                    raise
                LOG.warning("the state of %s was not saved (%s); trying again", self.job, exc)
                time.sleep(SAVE_AGAIN_S[-left])

    def _load_or_init(self) -> None:
        digest = plan_digest(self.plan)
        fresh = {"schema": STATE_SCHEMA, "job": self.job, "episode": self.episode.canonical,
                 "plan_digest": digest, "created_utc": utc_now_iso(),
                 "steps": {s["id"]: {"status": "pending", "stage": s["stage"]} for s in self.plan["steps"]}}
        if not self.state_path.exists():
            self.state = fresh
            self._carry_over()
            return
        old = read_json(self.state_path)
        if old.get("schema") != STATE_SCHEMA or old.get("plan_digest") != digest:
            raise WorkflowError(f"existing state for job {self.job!r} belongs to a different plan; "
                                "use a new job id (state is never silently discarded)")
        self.state = old
        for st in self.state["steps"].values():
            if st.get("status") == "running":
                st["status"] = "interrupted"

    # ---------------------------------------------------------------- carry-over from earlier jobs
    #: plan params that are estimates, not instructions: they may differ between two runs of the same step
    VOLATILE_PARAMS = frozenset({"planned_gib", "estimate_basis"})

    def _carry_over(self) -> None:
        """A new job keeps the finished steps of the most useful earlier job of this episode.

        Before, a job was only resumed when its plan matched exactly; any change to the plan (an app update adding
        or removing a step, a moved estimate) made a new job that redid everything finished. Now each step is
        taken over on its own merits, and only when nothing it depends on has changed: same stage and params, its
        upstream steps taken over too, its input and output fingerprints still matching, its review (if any)
        still approved for those outputs, and every manifest value it committed still the one it committed. A
        step that fails any check simply runs."""
        kind = next((k for k in CARRY_OVER_KINDS if self.job.startswith(k + "-")), None)
        if kind is None:          # plans made to redo something (re-encode, A/V round, redo) always run
            return
        best: tuple[int, str, dict[str, dict]] | None = None
        plans_dir = self.ws.job_dir(self.job).parent
        if not plans_dir.is_dir():
            return
        for donor_dir in sorted(plans_dir.iterdir()):
            donor = donor_dir.name
            if (donor == self.job or not donor.startswith(kind + "-") or not (donor_dir / "state.json").is_file()
                    or not (donor_dir / "plan.json").is_file()):
                continue
            try:
                taken = self._adoptable(donor, read_json(donor_dir / "plan.json"), read_json(donor_dir / "state.json"))
            except Exception as exc:  # an unreadable old job is skipped, never trusted
                self._emit("carry-over-skipped", donor=donor, reason=f"{exc.__class__.__name__}: {exc}")
                continue
            if taken and (best is None or (len(taken), donor) > best[:2]):
                best = (len(taken), donor, taken)
        if best is not None:
            _, donor, taken = best
            for sid, st in taken.items():
                self.state["steps"][sid] = {**st, "status": "passed", "carried_from": st.get("carried_from") or donor}
            self._emit("steps-carried-over", donor=donor, steps=sorted(taken))
        if kind == "delivery":
            self._carry_remakes(plans_dir)
            self._carry_master(plans_dir)

    def _carry_remakes(self, plans_dir: Path) -> None:
        """A delivery takes over what was made again since its earlier run (chosen frames or scenes, another encode). That
        work has jobs of its own; without this, "Make the finished file" on such an episode made the approved file once
        more, and asked for its review again (the Mac 2026-12-29, S01E14)."""
        donors = [p for p in plans_dir.iterdir() if p.name.startswith(REMAKE_KINDS) and (p / "state.json").is_file()
                  and (p / "plan.json").is_file()]
        for donor_dir in sorted(donors, key=lambda p: p.name.rsplit("-", 1)[-1], reverse=True):       # the newest first
            have = {sid for sid, st in self.state["steps"].items() if st["status"] == "passed"}
            with contextlib.suppress(OSError, ValueError, KeyError, FstkError):
                taken = self._adoptable(donor_dir.name, read_json(donor_dir / "plan.json"), read_json(donor_dir / "state.json"),
                                        have=have)
                for sid, st in taken.items():
                    self.state["steps"][sid] = {**st, "status": "passed", "carried_from": st.get("carried_from") or donor_dir.name}
                if taken:
                    self._emit("steps-carried-over", donor=donor_dir.name, steps=sorted(taken))

    def _carry_master(self, plans_dir: Path) -> None:
        """A delivery takes over the master that intake made (ADR 0042) in place of reading all of it to check it."""
        todo = [s for s in self.plan["steps"]
                if s["stage"] == COMBINE_STAGE and self.state["steps"][s["id"]]["status"] == "pending"]
        if not todo or (todo[0].get("params") or {}).get("replace_existing_master"):
            return
        for donor_dir in sorted(plans_dir.glob("intake-*"), reverse=True):
            with contextlib.suppress(OSError, ValueError, KeyError, FstkError):
                plan, state = read_json(donor_dir / "plan.json"), read_json(donor_dir / "state.json")
                if not any(s["stage"] == COMBINE_STAGE for s in plan["steps"]):
                    continue
                taken = self._adoptable(donor_dir.name, plan, state, only=todo[0]["id"])
                for sid, st in taken.items():
                    self.state["steps"][sid] = {**st, "status": "passed", "carried_from": donor_dir.name}
                    self._emit("steps-carried-over", donor=donor_dir.name, steps=[sid])
                return                                       # the newest that combined: an older one is out of date

    def _adoptable(self, donor: str, donor_plan: dict, donor_state: dict, only: str = "",
                   have: set[str] | None = None) -> dict[str, dict]:
        """``only``: this one step of a run of another kind, whose params say the same in another way. ``have``: steps that
        were taken over already."""
        have = have or set()

        def same(a: dict, b: dict) -> bool:
            if only:
                return a["id"] == only and a["stage"] == b["stage"]
            pa = {k: v for k, v in (a.get("params") or {}).items() if k not in self.VOLATILE_PARAMS}
            pb = {k: v for k, v in (b.get("params") or {}).items() if k not in self.VOLATILE_PARAMS}
            return a["stage"] == b["stage"] and pa == pb

        theirs = {s["id"]: s for s in donor_plan.get("steps", [])}
        m = self.ws.store.load()
        taken: dict[str, dict] = {}
        changed = True
        while changed:                                   # upstream first, until nothing more can be taken
            changed = False
            for s in self.plan["steps"]:
                sid = s["id"]
                st = (donor_state.get("steps") or {}).get(sid) or {}
                if sid in taken or sid in have or sid not in theirs or st.get("status") != "passed" or not same(s, theirs[sid]):
                    continue
                if not all(dep in taken or dep in have for dep in s.get("after", [])):
                    continue
                if not st.get("outputs") and not st.get("inputs"):
                    continue                             # nothing to prove it by
                # as on resume (CP148): a missing input is not a changed one; a missing output is taken for now
                # and kept only if every step that reads it is taken too (pruned below, CP161)
                if not all(self._matches(fp)
                           for fp in st.get("inputs", []) if not _absent(fp)):
                    continue
                outs = st.get("outputs", [])
                if not all(self._matches(fp) for fp in outs if not _absent(fp)):
                    continue
                if not [fp for fp in outs if not _absent(fp)] and not st.get("inputs"):
                    continue                             # nothing left to prove it by
                stage = get_stage(s["stage"])
                if not stage.carry_over or stage.still_current(st) or stage.input_replaced(st, m):
                    continue
                if stage.review and _review_was_needed(st) and not st.get("review_open"):
                    outputs = _review_files(stage, st)
                    if not self.ws.approvals.status(stage.review, manifest=m, expected_evidence=outputs).satisfied:
                        continue
                keys = st["committed"] if "committed" in st else [k for k in stage.writes if m.is_set(k)]
                # by the job that ran it: the donor may have taken it over itself (the master from intake)
                if not all(_committed_by(m, k, st.get("carried_from") or donor, sid) for k in keys):
                    continue
                arts = st.get("committed_artifacts")
                if arts is None:
                    # a step finished before CP60 recorded its artifacts: each one the manifest names for this
                    # stage must be one of the files the step's own output fingerprints cover
                    own = {str(Path(fp["path"])) for fp in st.get("outputs", [])}
                    if any(self._artifact_path(_artifact_of(m, key)) not in own
                           for key in stage.writes_artifacts if _artifact_of(m, key)):
                        continue
                elif any(_artifact_of(m, key) != spec for key, spec in arts.items()):
                    continue                             # another job registered a newer file since
                taken[sid] = st
                changed = True
        return self._without_unused_gaps(taken)

    def _without_unused_gaps(self, taken: dict[str, dict]) -> dict[str, dict]:
        """Drop a taken step whose outputs are not all there unless every step reading them is taken too (and so
        will not read them again); the steps after a dropped one are dropped with it (CP161)."""
        def dependents(sid: str) -> list[str]:
            return [s["id"] for s in self.plan["steps"] if sid in s.get("after", [])]

        changed = True
        while changed:
            changed = False
            for sid in list(taken):
                if sid not in taken or not _absent_outputs(taken[sid]):
                    continue
                deps = dependents(sid)
                if deps and all(d in taken for d in deps) and not get_stage(self._step(sid)["stage"]).deliverable:
                    continue
                for gone in {sid, *_descendants(self.plan, sid)}:
                    taken.pop(gone, None)
                changed = True
        return taken

    def _artifact_path(self, spec: dict | None) -> str | None:
        if not spec:
            return None
        if spec.get("path"):
            return str(Path(spec["path"]))
        try:
            return str(self.profile.root(spec["root"], self.episode) / spec["name"])
        except Exception:
            return None

    def look_ahead(self) -> dict[str, list[str]]:
        """What running this plan now would do again, without running or saving anything (owner 2026-12-24: warn before
        finished work is replaced). ``run``: steps that would run; ``redo``: those of them whose results of an earlier
        run are still there; ``maybe``: finished ones after such a step, kept when it gives the same result again.
        Files are told by size and date here; the run itself also reads them."""
        self._looking = True
        self._load_or_init()
        self._reconcile()
        steps = self.state["steps"]
        run = [s["id"] for s in self.plan["steps"] if steps[s["id"]]["status"] == "pending"]
        maybe = [sid for sid in run if steps[sid].get("held")]
        kind, made = self.job.split("-", 1)[0], set()
        for folder in sorted(self.ws.job_dir(self.job).parent.iterdir()):
            if not folder.name.startswith(kind + "-") or not (folder / "state.json").is_file():
                continue
            with contextlib.suppress(OSError, ValueError):
                saved = read_json(folder / "state.json").get("steps") or {}
                made |= {sid for sid in run if saved.get(sid, {}).get("outputs")
                         and any(not _absent(fp) for fp in saved[sid]["outputs"])}
        return {"run": run, "redo": [s for s in run if s in made and s not in maybe],
                "maybe": [s for s in maybe if s in made]}

    def _matches(self, fp: dict) -> bool:
        if not self._looking:
            return Fingerprint.from_dict(fp).matches(trust_mtime=False)
        with contextlib.suppress(OSError, ValueError, KeyError):
            rec = Fingerprint.from_dict(fp)
            size = os.path.getsize(rec.path)
            if size == rec.size_bytes and size > LOOK_AHEAD_READS_BYTES:
                return True                       # not read whole just to ask a question
        return Fingerprint.from_dict(fp).matches(trust_mtime=True)

    def _step(self, sid: str) -> dict[str, Any]:
        return next(s for s in self.plan["steps"] if s["id"] == sid)

    # ---------------------------------------------------------------- resume checks
    def _still_valid(self, sid: str) -> tuple[bool, str]:
        """Is a passed step's record still true? Its outputs must be as it left them and its inputs the same files.
        An input that is not there at all does not count as changed: what the step made from it is still what it
        made (Legion 2026-12-04: the DVD file of S01E16 was deleted for a few minutes, the run marked every step
        that used it out of date, and everything after dvd-alignment, 3 hours of work, went with them). If the
        file comes back different, that is caught then; a step that needs the file again is stopped by its own
        prerequisite check."""
        st = self.state["steps"][sid]
        for group in ("inputs", "outputs"):
            for fp in st.get(group, []):
                if _absent(fp) and (group == "inputs" or sid in getattr(self, "_used_up", set())):
                    continue          # see below: a file that is not there is not a file that changed
                if not self._matches(fp):
                    return False, f"{group[:-1]} changed: {fp['path']}"
        stage = get_stage(self._step(sid)["stage"])
        why = stage.still_current(st) or stage.input_replaced(st, self.ws.store.load())
        if why:
            return False, why
        return True, "fingerprints match"

    def _review_ok(self, sid: str) -> tuple[bool, str]:
        stage = get_stage(self._step(sid)["stage"])
        if not stage.review:
            return True, ""
        outputs = _review_files(stage, self.state["steps"][sid])
        status = self.ws.approvals.status(stage.review, manifest=self.ws.store.load(),
                                          expected_evidence=outputs)
        if stage.review == "delivery" and status.satisfied and (still := self._open_reviews()):
            names = ", ".join(get_stage(self._step(x)["stage"]).title or x for x in still)
            return False, f"review {stage.review}: approved; it counts once this is decided too: {names}"
        if not status.satisfied and self.state["steps"][sid].get("status") == "awaiting-review":
            waived = stage.review_waived(outputs)
            if waived:
                return True, f"review {stage.review}: {waived}"
        if not status.satisfied and self.state["steps"][sid].get("review_skipped") and \
                self.state["steps"][sid].get("status") != "running":
            return True, self.state["steps"][sid].get("review_detail", "")      # skipped when it was made: stands
        if not status.satisfied and status.state != "rejected" and skips_reviews(self.profile):
            why = stage.must_be_reviewed(outputs)
            if why is None:
                self.state["steps"][sid].update(review_skipped=utc_now_iso(), review_needed=False)
                LOG.info("review skipped (Settings) job=%s step=%s review=%s: %s", self.job, sid, stage.review,
                         status.state)
                return True, f"review {stage.review}: skipped (Settings › Processing)"
            return False, f"review {stage.review}: {why}"
        return status.satisfied, f"review {stage.review}: {status.state} {'; '.join(status.reasons)}"

    def _open_reviews(self) -> list[str]:
        """Steps the run went on from while their review still waits (ADR 0034), in plan order."""
        return [s["id"] for s in self.plan["steps"] if self.state["steps"][s["id"]].get("review_open")
                and self.state["steps"][s["id"]].get("status") == "passed"]

    def _may_go_on(self, sid: str) -> bool:
        """The run may work on from this unreviewed result. Not the finished file's own check, not a result the
        person rejected (a redo of it waits), and not one that needs a choice nobody has made."""
        stage = get_stage(self._step(sid)["stage"])
        if not stage.review or stage.review == "delivery" or not stage.goes_on or not carries_on(self.profile):
            return False
        outputs = _review_files(stage, self.state["steps"][sid])
        status = self.ws.approvals.status(stage.review, manifest=self.ws.store.load(), expected_evidence=outputs)
        return status.state != "rejected" and stage.must_be_reviewed(outputs) is None

    def _go_on(self, sid: str) -> None:
        """Commit the result and carry on; its review stays open until the person decides."""
        st = self.state["steps"][sid]
        self._commit_pending(sid)
        st.update(status="passed", review_open=utc_now_iso())
        LOG.info("review left open, the run goes on job=%s step=%s", self.job, sid)
        self._emit("step-passed", step=sid, detail=st.get("result_note") or "")
        self._emit("step-review-open", step=sid, detail=st.get("review_detail") or "")

    def _look_at_open_reviews(self, running: dict[Future, tuple[str, str | None]]) -> None:
        """Take in what the person decided about results the run went on from: approved, the review is closed;
        rejected, everything made from that result stops and is done again."""
        for sid in self._open_reviews():
            st = self.state["steps"][sid]
            ok, why = self._review_ok(sid)
            if ok:
                st.pop("review_open", None)
                st["review_detail"] = why
                self._emit("review-closed", step=sid)
                self._save()
                continue
            if not self._rejected_here(sid):
                continue
            start = self._redo_start(sid)
            after = _descendants(self.plan, start)
            busy = [f for f, (s, _res) in running.items() if s in after]
            for f in busy:
                self._stops[running[f][0]].set()
            if busy:
                return                                   # they stop first; the next look goes on from here
            self._again_from(start, after)
            st.pop("finished_utc", None)
            st["previous_status"] = "rejected"
            self._emit("review-rejected-redo", step=sid)
            for x in after:
                self._emit("step-unblocked", step=x, detail="done again: a result it was made from was rejected")
            self._save()
            return

    def _redo_start(self, sid: str) -> str:
        """Where the work starts again when this step's result is rejected: the step itself, or the earlier one that
        carries out what the person asked for (``Stage.redo_from``)."""
        want = get_stage(self._step(sid)["stage"]).redo_from
        return next((s["id"] for s in self.plan["steps"] if want and s["stage"] == want
                     and sid in _descendants(self.plan, s["id"])), sid)

    def _again_from(self, start: str, after: set[str]) -> None:
        restart_from(self.plan, self.state, start, self.ws.store.load(), actor=self.actor)
        for x in (start, *after):
            xs = self.state["steps"][x]
            xs.update(previous_status=xs["status"], status="pending", issues=[])
            xs.pop("finished_utc" if x == start else "blocked_by", None)
            xs.pop("review_open", None)

    def _rejected_here(self, sid: str) -> bool:
        """The latest decision on this step's review rejected the result this step is holding (recorded after
        the step finished, on its evidence). The delivery review is left alone: its own windows start the
        reruns (corrections, re-encodes)."""
        stage = get_stage(self._step(sid)["stage"])
        if not stage.review or stage.review == "delivery":
            return False
        rows = self.ws.approvals.history(stage.review)
        latest = rows[-1] if rows else None
        if not latest or latest.get("decision") != "REJECTED":
            return False
        st = self.state["steps"][sid]
        outputs = {str(p) for p in _review_files(stage, st)}
        bound = {fp.get("path") for fp in (latest.get("bindings") or {}).get("evidence", [])}
        return bool(outputs) and outputs <= bound and str(latest.get("utc", "")) >= str(st.get("finished_utc", ""))

    # ---------------------------------------------------------------- run
    def run(self) -> dict[str, Any]:
        from fstk.workspace.shared import frozen_reason, try_publish

        self.thread_id = threading.get_ident()
        self._phase("checking shared status")
        frozen = frozen_reason(self.profile, self.episode)
        if frozen:
            HEAVY.arrive(self.job)                       # never left expected (the queue said it was coming)
            raise WorkflowError(frozen)
        try:
            self._phase("checking tools")
            self._preflight()
        except BaseException:
            HEAVY.arrive(self.job)
            raise
        try:
            return self._run_locked()
        finally:
            self._phase("ended")
            HEAVY.arrive(self.job)
            self.cancel.pause.resume()
            if self.profile.shared_root:
                self._emit("shared-publish", outcome=try_publish(self.profile, self.episode))

    @property
    def episode_lock_path(self) -> Path:
        """Held by whichever job of the episode is running: one job per episode at a time (Flex 2026-11-30: a second
        delivery job of S02E05 rewrote the cadence log of the queue's job, which then had to start again from
        cadence)."""
        return self.ws.state_dir / ".episode-run.lock"

    def _run_locked(self) -> dict[str, Any]:
        from fstk.core.fsio import LockHeldError, LockReleaseError

        try:
            with contextlib.ExitStack() as held:
                self._phase("taking the episode lock")
                try:
                    held.enter_context(exclusive_lock(self.episode_lock_path, purpose=f"job:{self.job}",
                                                      break_stale=True))
                except LockHeldError as exc:
                    other = (exc.info.purpose or "").removeprefix("job:").removeprefix("job_") or "another job"
                    raise WorkflowError(f"{self.episode} is already being run by {other}; one job of an episode runs "
                                        "at a time. Nothing was started.") from None
                return self._run_job_locked()
        except LockReleaseError as exc:
            steps = (self.state or {}).get("steps") or {}
            statuses = {st.get("status") for st in steps.values()}
            # Restart wind-down already saved the truthful result. A remaining sharing violation must not turn a
            # resumable (or finished) job into a queue crash; the next process can reclaim the file once this PID exits.
            if self.wind_down.is_set() and steps and not statuses.intersection({"failed", "blocked"}) and \
                    (statuses <= {"passed", "awaiting-review", "interrupted"}
                     and ("interrupted" in statuses or statuses == {"passed"})):
                LOG.warning("preserving job state after restart despite deferred lock cleanup job=%s path=%s: %s",
                            self.job, exc.path, exc)
                return self.state
            raise

    def _run_job_locked(self) -> dict[str, Any]:
        self._phase("taking the job lock")
        with exclusive_lock(self.lock_path, purpose=f"job:{self.job}", break_stale=True):
            self._phase("reading its saved state")
            self._load_or_init()
            # an episode marked "no DVD" before CP185 lacks the route's approval, whatever way its job is started
            # (Legion 2026-12-10: "restart from video-trim" bypassed the healing done when a plan is written)
            from fstk.workspace.dvd import approve_no_dvd

            with contextlib.suppress(FileNotFoundError):
                if approve_no_dvd(self.ws.store, self.actor):
                    LOG.info("no-dvd-approval job=%s recorded from the episode's no-DVD choice", self.job)
            self._phase("recording tool versions")
            self._record_tool_versions()
            self._phase("verifying")
            plan_copy = self.ws.job_dir(self.job) / "plan.json"
            if not plan_copy.exists():
                atomic_write_json(plan_copy, self.plan)
            self._emit("verifying", detail="checking the files of finished steps before carrying on")
            self._reconcile()
            self._emit("verified")
            self._save()
            self._phase("running")
            self._schedule()
            self._save()
        return self.state

    def _reconcile(self) -> None:
        """Re-verify passed steps; invalidate anything downstream of a changed step."""
        self._revive_wrongly_stale()
        self._used_up = self._used_up_outputs()
        invalid: set[str] = set()
        for s in self.plan["steps"]:
            st = self.state["steps"][s["id"]]
            if st["status"] == "passed":
                ok, why = self._still_valid(s["id"])
                gone = _absent_inputs(st) if ok else []
                if gone:
                    st["inputs_not_here"] = gone
                else:
                    st.pop("inputs_not_here", None)
                if not ok:
                    invalid.add(s["id"])
                    st.update(status="stale", stale_reason=why)
                    self._emit("step-stale", step=s["id"], reason=why)
        m = self.ws.store.load() if invalid else None
        for sid in list(invalid):
            # What the descendants were made from: if the re-run gives exactly this back, they are kept as they are
            # (PC-B 2026-11-24 14:20: a re-run produced the identical master and 32 min of cadence ran again).
            prior = _result_of(self.state["steps"][sid], m, self.job, sid)
            for d in _descendants(self.plan, sid):
                dst = self.state["steps"][d]
                if dst["status"] == "passed":
                    held = dst.get("held") or {k: dst[k] for k in _HELD_KEYS if k in dst}
                    held.setdefault("upstream", {})[sid] = held.get("upstream", {}).get(sid, prior)
                    dst["held"] = held
                if dst["status"] in ("passed", "awaiting-review"):
                    dst.update(status="stale", stale_reason=f"upstream {sid} changed")
        for st in self.state["steps"].values():
            if st["status"] in ("failed", "cancelled", "interrupted", "stale", "blocked", "awaiting-review"):
                st["previous_status"] = st["status"]
                st["status"] = "pending" if st["status"] != "awaiting-review" else "awaiting-review"

    def _used_up_outputs(self) -> set[str]:
        """Passed steps whose outputs are partly gone but no longer needed: every step that reads them has passed and
        is still valid itself (so will not read them again). Owner 2026-12-08: Part II's encoded video was deleted
        after its final file was made and approved, and the next run re-encoded it (6 h) only to remux the same file.
        A step with no steps after it, or one whose reader still has work to do, needs its outputs: that is a
        change, as before."""
        steps = {s["id"]: s for s in self.plan["steps"]}
        ok: dict[str, bool] = {}
        used_up: set[str] = set()
        for s in reversed(self.plan["steps"]):               # readers come after what they read
            sid = s["id"]
            st = self.state["steps"][sid]
            if st.get("status") != "passed":
                ok[sid] = False
                continue
            gone = _absent_outputs(st)
            if gone and get_stage(s["stage"]).deliverable and not self._approved_and_moved(sid):
                ok[sid] = False                          # the delivered file is made again whatever came after
                continue
            if gone and get_stage(s["stage"]).deliverable:
                used_up.add(sid)
                self._used_up = used_up
                ok[sid] = self._still_valid(sid)[0]
                if not ok[sid]:
                    used_up.discard(sid)
                continue
            readers = [d for d in steps if sid in steps[d].get("after", [])]
            if gone and not (readers and all(ok.get(d) for d in readers)):
                ok[sid] = False
                continue
            if gone:
                used_up.add(sid)
            self._used_up = used_up
            ok[sid] = self._still_valid(sid)[0]
            if not ok[sid]:
                used_up.discard(sid)
        return used_up

    def _approved_and_moved(self, sid: str) -> bool:
        """The finished file is not where it was, its check was just approved, and no step is left that needs it: the person
        approved it and took it away (S01E15, 2026-12-30: moved while the run went on after the approval; the file was made and
        checked again, and approval asked for again). A run started over on an episode that was done makes it again."""
        waits = [d for d in _descendants(self.plan, sid) if self.state["steps"][d].get("status") != "passed"]
        return bool(waits) and all(self._just_approved(d) for d in waits)

    def _just_approved(self, sid: str) -> bool:
        """The check of the finished file waits, and the person has approved exactly this result."""
        stage, st = get_stage(self._step(sid)["stage"]), self.state["steps"][sid]
        return stage.review == "delivery" and st.get("status") == "awaiting-review" and self.ws.approvals.status(
            "delivery", manifest=self.ws.store.load(), expected_evidence=_review_files(stage, st)).satisfied

    def _revive_wrongly_stale(self) -> None:
        """Take back steps an earlier version marked out of date because an input file was not there (it is there
        again, as it was): a step whose record says "input changed: X", whose inputs and outputs all match their
        record now, and whose review still holds, passed. The steps after it were set aside with what they were made
        from (``held``) and are kept next, by the same check as after any re-run that gives the same result."""
        for s in self.plan["steps"]:
            sid = s["id"]
            st = self.state["steps"][sid]
            if st.get("status") not in ("blocked", "pending", "stale", "failed", "cancelled", "interrupted"):
                continue
            if not str(st.get("stale_reason") or "").startswith(("input changed:", "output changed:")):
                continue
            if not st.get("outputs") and not st.get("inputs"):
                continue
            if not st.get("outputs") and not st.get("committed_artifacts"):
                continue
            try:
                ok, _why = self._still_valid(sid)
                if not ok or _absent_inputs(st):
                    continue
                if not all(self._matches(fp)
                           for fp in st.get("inputs", [])):
                    continue
                review_ok, _ = self._review_ok(sid)
            except Exception:
                continue
            for k in ("blocked_by", "detail", "stale_reason", "not_kept"):
                st.pop(k, None)
            st.update(status="passed" if review_ok else "awaiting-review", issues=[], revived_utc=utc_now_iso())
            self._emit("step-revived", step=sid, detail="its input is back as it was; the result stands")

    def _ready(self) -> list[str]:
        ready = []
        for s in self.plan["steps"]:
            st = self.state["steps"][s["id"]]
            if st["status"] == "awaiting-review":
                ok, _why = self._review_ok(s["id"])
                if ok:
                    st["review_detail"] = _why
                    self._commit_pending(s["id"])
                    st["status"] = "passed"
                    self._emit("review-satisfied", step=s["id"])
                    continue
                if not self._rejected_here(s["id"]):
                    if self._may_go_on(s["id"]):          # it waited when the setting was off
                        self._go_on(s["id"])
                    continue
                # a person rejected exactly this result: do the step again (its values were never committed)
                st.pop("pending_commit", None)
                if (start := self._redo_start(s["id"])) != s["id"]:
                    self._again_from(start, _descendants(self.plan, start))
                    st.pop("finished_utc", None)
                    st["previous_status"] = "rejected"
                    self._emit("review-rejected-redo", step=s["id"])
                    return self._ready()
                st.update(status="pending", previous_status="rejected")
                self._emit("review-rejected-redo", step=s["id"])
            if st["status"] != "pending":
                continue
            deps_ok = all(self._may_build_on(dep, s) for dep in s.get("after", []))
            if deps_ok and st.get("held"):
                why = self._keep_reason(s["id"])
                held = st.pop("held")
                if why is None:
                    st.update({k: v for k, v in held.items() if k != "upstream"}, status="passed",
                              kept_utc=utc_now_iso(), stale_reason=None)
                    self._emit("step-kept", step=s["id"],
                               detail="kept: the steps it depends on re-ran and gave exactly the same result")
                    continue
                st["not_kept"] = why
            if deps_ok:
                ready.append(s["id"])
        return ready

    def _may_build_on(self, dep: str, step: dict[str, Any]) -> bool:
        """``dep`` has passed, and nothing before it waits for a person; or it waits, and this step makes what that review
        shows (``Stage.helps_review_of``)."""
        steps = self.state["steps"]
        if steps[dep]["status"] == "passed":
            # a step that helped a review has passed while that review still waits: what follows waits with it
            helped = get_stage(self._step(dep)["stage"]).helps_review_of
            return not helped or not any(steps[d]["status"] == "awaiting-review" for d in self._step(dep).get("after", []))
        return steps[dep]["status"] == "awaiting-review" and not self._rejected_here(dep) and \
            get_stage(step["stage"]).helps_review_of == self._step(dep)["stage"]

    def _keep_reason(self, sid: str) -> str | None:
        """None when a step that was made stale only because an upstream step re-ran can keep its result: every
        such upstream step gave back exactly the files and manifest values it had, and the step's own files,
        review and checks still hold. Otherwise why not (the step then runs)."""
        st = self.state["steps"][sid]
        held = st["held"]
        m = self.ws.store.load()
        for up, before in (held.get("upstream") or {}).items():
            ust = self.state["steps"].get(up) or {}
            if ust.get("status") != "passed":
                return f"{up} has not passed"
            if _result_of(ust, m, self.job, up) != before:
                return f"{up} gave a different result"
        for fp in [*held.get("inputs", []), *held.get("outputs", [])]:
            if fp in held.get("inputs", []) and _absent(fp):
                continue                                  # not there is not changed (see _still_valid)
            if not self._matches(fp):
                return f"changed: {fp['path']}"
        stage = get_stage(self._step(sid)["stage"])
        why = stage.still_current(held) or stage.input_replaced(held, m)
        if why:
            return why
        if stage.review and _review_was_needed(held) and not held.get("review_open"):
            outputs = _review_files(stage, held)
            if not self.ws.approvals.status(stage.review, manifest=m, expected_evidence=outputs).satisfied:
                return "its review no longer matches"
        if not all(m.is_set(k) for k in held.get("committed", [])):
            return "a value it committed is gone"
        return None

    def _schedule(self) -> None:
        limits = {r: self.profile.limits.resources.get(r, 1) for r in RESOURCES}
        busy = {r: 0 for r in RESOURCES}
        running: dict[Future, tuple[str, str | None]] = {}
        with ThreadPoolExecutor(max_workers=max(1, sum(limits.values()) + 1)) as pool:
            try:
                while True:
                    if self.cancel.is_set():
                        break
                    self._look_at_open_reviews(running)
                    launched = False
                    winding = self.wind_down.is_set()
                    still = self._mind_the_pause()
                    held_back = still and not winding and bool(self._ready())
                    ready = [] if still else self._ready()
                    if winding:
                        # a restart is waiting: only a download may still start. It resumes from what is on disk,
                        # so the restart does not wait for it (owner 2026-12-02: a new intake sat "waiting" behind
                        # an hour-long stack render because a restart was pending)
                        ready = [r for r in ready if get_stage(self._step(r)["stage"]).resource == "network"]
                    for sid in ready:
                        if any(sid == v[0] for v in running.values()) or self._being_redone(sid):
                            continue
                        res = get_stage(self._step(sid)["stage"]).resource
                        if res and busy[res] >= limits[res]:
                            continue
                        stage_id = self._step(sid)["stage"]
                        gate = _gate(res)
                        drive = self._capture_drive() if stage_id in ("stack-reference", "stack-render") else None
                        wait_for = ""
                        if stage_id == "stack-reference" and (other := COMBINING.on(drive)):
                            wait_for = f"waiting until {other} is combined (it reads the same drive)"
                        elif gate is not None and not gate.try_acquire(self, self.priority, f"{self.episode} {sid}"):
                            wait_for = (f"waiting for {gate.holder_label or 'another run'} "
                                        + ("(one heavy job at a time)" if gate is HEAVY else
                                           "(one episode's captures are prepared at a time)"))
                        if wait_for:
                            held_back = True
                            if sid not in self._waiting_heavy:
                                self._waiting_heavy.add(sid)
                                self._emit("step-waiting", step=sid, detail=wait_for)
                            continue
                        if gate is not None:
                            self._gate_label[gate] = f"{self.episode} {sid}"
                        if stage_id == "stack-render":
                            self._combining = (drive, str(self.episode))
                            COMBINING.begin(self, *self._combining)
                        self._waiting_heavy.discard(sid)
                        if res:
                            busy[res] += 1
                        for gone in ("carried_from", "kept_utc", "not_kept", "review_skipped", "review_needed",
                                     "review_open"):     # this run makes its own result
                            self.state["steps"][sid].pop(gone, None)
                        prior = _prior_attempt(self.state["steps"][sid])
                        self.state["steps"][sid].pop("restart_outcome", None)
                        if prior:
                            self.state["steps"][sid]["prior_attempt"] = prior
                        else:
                            self.state["steps"][sid].pop("prior_attempt", None)
                        self.state["steps"][sid].update(status="running", started_utc=utc_now_iso())
                        self._save()
                        self._emit("step-start", step=sid)
                        running[pool.submit(self._execute, sid)] = (sid, res)
                        launched = True
                    HEAVY.arrive(self.job)               # every ready step has asked: lower-ranked runs may go now
                    if not running:
                        if launched:
                            continue
                        if held_back:
                            time.sleep(0.5)        # paused, or another run has the heavy slot: keep waiting
                            continue
                        break
                    done, _ = wait(list(running), return_when=FIRST_COMPLETED, timeout=0.5)
                    for fut in done:
                        sid, res = running.pop(fut)
                        if res:
                            busy[res] -= 1
                        self._let_go(sid, res)
                        fut.result()  # _execute never raises
                for fut in running:
                    fut.result()
                    self._let_go(*running[fut])
            finally:
                HEAVY.forget(self)
                PREPARING.forget(self)
                COMBINING.end(self)
        # mark unreachable steps
        winding = self.wind_down.is_set() and not self.cancel.is_set()
        for s in self.plan["steps"]:
            st = self.state["steps"][s["id"]]
            if st["status"] == "pending" and winding:     # not run yet: carried on after the restart
                st.update(status="interrupted", detail="the app restarts; this step runs after it")
                continue
            if st["status"] == "pending":
                blockers = [d for d in s.get("after", []) if not self._may_build_on(d, s)]
                st.update(status="blocked" if not self.cancel.is_set() else "cancelled",
                          blocked_by=blockers)

    def _being_redone(self, sid: str) -> bool:
        """A result this step works from was rejected, and steps made from it are still stopping."""
        return any(self._rejected_here(s) and (sid == (at := self._redo_start(s)) or sid in _descendants(self.plan, at))
                   for s in self._open_reviews())

    def _let_go(self, sid: str, res: str | None) -> None:
        if (gate := _gate(res)) is not None:
            with self._pause_lock:
                count, label = self._lent.pop(gate, (0, ""))
                if count > 1:
                    self._lent[gate] = (count - 1, label)
                elif not count:
                    gate.release(self)
        if self._step(sid)["stage"] == "stack-render":
            self._combining = None
            COMBINING.end(self)

    def _capture_drive(self) -> object:
        if not hasattr(self, "_drive"):                       # asked again every half second while a step waits
            self._drive = capture_drive(self.profile, self.episode, self.ws.store.load().doc.get("sources"))
        return self._drive

    def _execute(self, sid: str) -> None:
        step = self._step(sid)
        stage = get_stage(step["stage"])
        st = self.state["steps"][sid]
        log_dir = self.ws.log_dir(self.job) / sid
        stop = self._stops[sid] = _Either(self.cancel)
        ctx = StageContext(self.profile, self.episode, self.ws.store, self.actor, cancel=stop,
                           progress=lambda msg, frac, start=None, **extra: self._emit(
                               "progress", step=sid, message=msg, fraction=frac, start_fraction=start, **extra),
                           log_dir=log_dir, tool_overrides=self.tool_overrides, previous=st.get("prior_attempt"),
                           beside_heavy=lambda: bool(HEAVY.holder_label))
        try:
            stage.assert_gates(ctx)
            plan = stage.plan(ctx, dict(step.get("params") or {}))
            inputs = [Fingerprint.of(p, scope=input_scope_for(Path(p), plan.input_scope)).to_dict()
                      for p in plan.inputs]
            st["inputs"] = inputs
            st["plan_summary"] = plan.describe()
            self._save()
            output = self._run_with_space(ctx, stage, plan)
            stage.check_writes(output)
            issues = stage.verify(ctx, plan, output)
            if issues:
                st.update(status="failed", finished_utc=utc_now_iso(), issues=issues)
                self._emit("step-failed", step=sid, issues=issues)
                return
            outputs = [Fingerprint.of(p, scope=output_scope_for(Path(p), plan.output_scope)).to_dict()
                       for p in [*plan.outputs, *plan.optional_outputs] if Path(p).is_file()]
            missing = [str(p) for p in plan.outputs if not Path(p).is_file()]
            if missing:
                st.update(status="failed", finished_utc=utc_now_iso(),
                          issues=[f"declared output missing: {m}" for m in missing])
                self._emit("step-failed", step=sid, issues=st["issues"])
                return
            if output.rewrote_inputs:
                rewritten = {str(Path(p)) for p in output.rewrote_inputs}
                inputs = [Fingerprint.of(fp["path"], scope=input_scope_for(Path(fp["path"]), plan.input_scope)).to_dict()
                          if str(Path(fp["path"])) in rewritten else fp for fp in inputs]
                st["inputs"] = inputs
            st.update(outputs=outputs, finished_utc=utc_now_iso(), issues=[],
                      report=str(output.report) if output.report else None,
                      result_note="; ".join(output.notes)[:400])
            if stage.review and output.needs_review:
                # Values from a reviewed stage are committed only once a human approves the
                # evidence (v38 recorded cadence/trim metrics only after approval).
                st["pending_commit"] = {
                    "measurements": [{"key": m.key, "value": m.value, "evidence": m.evidence, "note": m.note}
                                     for m in output.measurements],
                    "artifacts": output.artifacts, "sources_update": output.sources_update}
                ok, why = self._review_ok(sid)
                st["review_detail"] = why
                if ok:
                    self._commit_pending(sid)
                    st["status"] = "passed"
                    self._emit("step-passed", step=sid, detail=st["result_note"])
                elif self._may_go_on(sid):
                    self._go_on(sid)
                else:
                    st["status"] = "awaiting-review"
                    self._emit("step-awaiting-review", step=sid, detail=why)
            else:
                self._commit(stage, sid, plan, output, inputs, outputs)
                st["committed"] = [m.key for m in output.measurements]
                st["committed_artifacts"] = dict(output.artifacts)
                if stage.review:
                    st["review_detail"] = f"review {stage.review}: not needed (all automatic checks passed)"
                    st["review_needed"] = False
                st["status"] = "passed"
                self._emit("step-passed", step=sid, detail=st["result_note"])
        except GateError as exc:
            st.update(status="blocked", finished_utc=utc_now_iso(), issues=[str(exc)])
            self._emit("step-blocked", step=sid, issues=[str(exc)])
        except FstkError as exc:
            status = "cancelled" if stop.is_set() else "failed"
            st.update(status=status, finished_utc=utc_now_iso(), issues=[str(exc)])
            self._emit(f"step-{status}", step=sid, issues=[str(exc)])
        except Exception as exc:  # unexpected: keep the traceback in state for diagnosis
            # also in the app's log (Flex 2026-12-11: S01E14's "internal error: OSError(22)" left no clue once the
            # episode, and with it the job's state, was removed)
            LOG.error("internal error in step %s of %s: %r", sid, self.plan.get("job", "?"), exc, exc_info=True)
            st.update(status="failed", finished_utc=utc_now_iso(),
                      issues=[f"internal error: {exc!r}"], traceback=traceback.format_exc()[-4000:])
            self._emit("step-failed", step=sid, issues=st["issues"])
        finally:
            self._save()

    def _run_with_space(self, ctx: StageContext, stage, plan: StepPlan) -> StepOutput:
        if plan.space is None:
            return stage.run(ctx, plan)
        target = plan.space.target or ctx.root(plan.space.root)
        with self.ledger.reserve(target, plan.space.planned_gib, label=f"{self.job}:{stage.id}",
                                 grows_in=plan.space.grows_in):
            return stage.run(ctx, plan)

    def _commit_pending(self, sid: str) -> None:
        st = self.state["steps"][sid]
        pending = st.pop("pending_commit", None)
        if not pending or not (pending["measurements"] or pending["artifacts"] or pending.get("sources_update")):
            return
        stage = get_stage(self._step(sid)["stage"])
        base = [{"kind": "step", "job": self.job, "step": sid}, *st.get("inputs", []),
                *st.get("outputs", []), *_approval_evidence(self, sid)]
        with self.ws.store.transaction(by=self.actor, reason=f"{stage.id} approved", stage=stage.id) as m:
            for meas in pending["measurements"]:
                m.set(meas["key"], meas["value"], by=f"stage:{stage.id}", stage=stage.id,
                      evidence=[*base, *meas["evidence"]], note=meas["note"])
            for key, spec in pending["artifacts"].items():
                m.set_artifact(key, **spec)
            if pending.get("sources_update"):
                m.set_sources({**m.doc["sources"], **pending["sources_update"]})
        st["committed"] = [x["key"] for x in pending["measurements"]]
        st["committed_artifacts"] = dict(pending.get("artifacts") or {})

    def _commit(self, stage, sid: str, plan: StepPlan, output: StepOutput,
                inputs: list[dict], outputs: list[dict]) -> None:
        if not output.measurements and not output.artifacts and not output.sources_update:
            return
        base_evidence = [{"kind": "step", "job": self.job, "step": sid}, *inputs, *outputs]
        with self.ws.store.transaction(by=self.actor, reason=f"{stage.id} verified", stage=stage.id) as m:
            for meas in output.measurements:
                m.set(meas.key, meas.value, by=f"stage:{stage.id}", stage=stage.id,
                      evidence=[*base_evidence, *meas.evidence], note=meas.note)
            for key, spec in output.artifacts.items():
                m.set_artifact(key, **spec)
            if output.sources_update:
                m.set_sources({**m.doc["sources"], **output.sources_update})


_HELD_KEYS = ("inputs", "outputs", "committed", "committed_artifacts", "report", "finished_utc", "review_detail",
              "review_needed", "review_skipped", "review_open")
#: the standard plans (workflow/plans.py); a new one keeps still-valid finished steps of an earlier one of its kind
CARRY_OVER_KINDS = ("intake", "delivery")
#: jobs that make a part of a finished episode again
REMAKE_KINDS = ("frame-fixes-", "scenes-", "reencode-")
COMBINE_STAGE = "stack-render"


def restart_from(plan: dict[str, Any], state: dict[str, Any], step_id: str, manifest, *, actor: str) -> list[str]:
    """Mark ``step_id`` to run again and every step after it as stale (the owner's "Restart from here").

    The step itself always runs. A later step that had passed keeps what it was made from, as when an upstream step
    re-runs on its own (``_reconcile``): if the restarted step gives exactly the same files and values back, the
    later step is kept, otherwise it runs. Returns the steps affected, the restarted one first."""
    steps = state["steps"]
    if step_id not in steps:
        raise WorkflowError(f"step {step_id!r} is not in job {state.get('job')!r}")
    st = steps[step_id]
    prior = _result_of(st, manifest, state["job"], step_id)
    note = f"restarted from here by {actor}"
    st.pop("held", None)
    st.pop("pending_commit", None)
    if st.get("status") in _UNFINISHED:
        # how its last run ended, which the stale/pending bookkeeping below would otherwise overwrite before the
        # next run: a stage may reuse what that run finished (2026-12-01: "Restart from here" on a failed
        # encode-final re-encoded for six hours because the failure was no longer on record)
        st["restart_outcome"] = st["status"]
    st.update(previous_status=st.get("status"), status="stale", stale_reason=note, restarted_utc=utc_now_iso())
    affected = [step_id]
    for d in sorted(_descendants(plan, step_id), key=[x["id"] for x in plan["steps"]].index):
        dst = steps[d]
        if dst.get("status") == "passed":
            held = dst.get("held") or {k: dst[k] for k in _HELD_KEYS if k in dst}
            held.setdefault("upstream", {})[step_id] = held.get("upstream", {}).get(step_id, prior)
            dst["held"] = held
        if dst.get("status") in ("passed", "awaiting-review"):
            dst.pop("pending_commit", None)
            dst.update(previous_status=dst["status"], status="stale", stale_reason=f"upstream {step_id} {note}")
        affected.append(d)
    state.setdefault("restarts", []).append({"step": step_id, "by": actor, "utc": utc_now_iso(),
                                             "affected": affected})
    return affected


#: the step that chooses the digital sound, and the steps of a delivery that read its choice
SOUND_CHOICE = "efm-select"
SOUND_READERS = ("sound-tracks", "dvd-ld-audio", "dvd-free-audio")


def with_sound_choice(plan: dict[str, Any], state: dict[str, Any]) -> bool:
    """Put the digital-sound choice, which "Download and prepare" made, into a delivery job, before the steps that
    read it, so it can be restarted there (owner 2026-12-23: "There's no option to start at the "Choose best digital
    sound" step"). False when the plan has it already or nothing in it reads the digital sound."""
    readers = [s for s in plan["steps"] if s["stage"] in SOUND_READERS]
    if not readers or any(s["stage"] == SOUND_CHOICE for s in plan["steps"]):
        return False
    plan["steps"].insert(plan["steps"].index(readers[0]),
                         {"id": SOUND_CHOICE, "stage": SOUND_CHOICE, "after": [], "params": {}})
    for s in readers:
        s["after"] = [*s.get("after", []), SOUND_CHOICE]
    state["steps"][SOUND_CHOICE] = {"status": "pending", "stage": SOUND_CHOICE}
    state["plan_digest"] = plan_digest(plan)
    return True


def without_sound_choice(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The steps as the standard plan has them (undoes ``with_sound_choice``), to compare two plans."""
    return [{**s, "after": [a for a in s.get("after") or [] if a != SOUND_CHOICE]}
            for s in steps if s["stage"] != SOUND_CHOICE]


def _artifact_of(m, key: str) -> dict | None:
    try:
        return dict(m.artifact(key))
    except Exception:
        return None


def _absent_outputs(st: dict) -> list[str]:
    return [fp["path"] for fp in st.get("outputs", []) if _absent(fp)]


def _review_was_needed(st: dict) -> bool:
    """A reviewed stage's step that passed on its automatic checks needed no approval, so carrying it over needs
    none either (CP161: retime passed with "not needed" and was never carried over, so every new delivery job of
    an episode ran retime, audio, remux and QC again, and asked for the delivery review again)."""
    if "review_needed" in st:
        return bool(st["review_needed"])
    if "review_detail" not in st:
        return False                                     # it ran before its stage had a review (video-quality, CP342)
    return "not needed (all automatic checks passed)" not in str(st.get("review_detail") or "")


def _review_files(stage, st: dict) -> list[Path]:
    """The step's files that a decision about it is bound to."""
    return stage.review_evidence([Path(fp["path"]) for fp in st.get("outputs", [])])


def _absent(fp: dict) -> bool:
    """A recorded file that is not there to look at (deleted, moved, or its drive not reachable now), as opposed to
    one that is there with different content."""
    try:
        return not os.path.exists(fp["path"])
    except (OSError, ValueError, KeyError):
        return True


def _absent_inputs(st: dict) -> list[str]:
    return [fp["path"] for fp in st.get("inputs", []) if _absent(fp)]


def _result_of(st: dict, m, job: str, sid: str) -> dict:
    """A step's result as later steps see it: its output files (content, not time stamps) and the manifest values
    it committed. A value that is no longer this step's own (another job wrote it since) never compares equal:
    what the later steps read is then unknown, so they run."""
    files = sorted((fp.get("path"), fp.get("sha256"), fp.get("size_bytes"), fp.get("scope"))
                   for fp in st.get("outputs", []))
    owner = st.get("carried_from") or job
    values = {k: (m.get(k) if m is not None and _committed_by(m, k, owner, sid) else f"<not {sid}'s own: {k}>")
              for k in st.get("committed", [])}
    return {"files": [list(f) for f in files], "values": json.loads(json.dumps(values, default=str))}


def _committed_by(m, key: str, job: str, sid: str) -> bool:
    """The manifest's current value of ``key`` is the one step ``sid`` of ``job`` committed."""
    entry = m.doc.get("values", {}).get(key)
    if not entry:
        return False
    return any(e.get("kind") == "step" and e.get("job") == job and e.get("step") == sid
               for e in entry.get("evidence") or [])


def _approval_evidence(engine: Engine, sid: str) -> list[dict]:
    stage = get_stage(engine._step(sid)["stage"])
    status = engine.ws.approvals.status(stage.review, manifest=engine.ws.store.load())
    rec = status.record or {}
    return [{"kind": "approval", "review": stage.review, "path": rec.get("_path"),
             "actor": rec.get("actor"), "utc": rec.get("utc")}]


def load_plan(path: str | Path) -> dict[str, Any]:
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_plan(plan)
    return plan


_UNFINISHED = ("failed", "cancelled", "interrupted")


def _prior_attempt(st: dict) -> dict | None:
    """The step's last run, if it ended without passing (failed / canceled / interrupted), as a stage may use it:
    taken before a new run overwrites ``started_utc`` and the rest."""
    last = next((v for v in (st.get("status"), st.get("previous_status"), st.get("restart_outcome"))
                 if v in _UNFINISHED), None)
    if last is None or not st.get("finished_utc") or not st.get("started_utc"):
        return None
    return {"status": last, **{k: st.get(k) for k in ("inputs", "plan_summary", "started_utc", "finished_utc", "issues")}}

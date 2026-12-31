"""Run progress: per-step percent, overall progress through the whole plan, and honest time estimates.

``ProgressTracker`` is fed the engine's events (and the job's saved state, so a resumed run starts where it
left off) and answers: which step is running, how far along it is, how far through the whole plan, how long it
has taken, and, once there is evidence, how long it should still take. No Qt, so it is tested on its own.

Overall progress weights each step by how long it normally takes (not 1/N per step: a 2-second step and the
multi-hour encode are not the same fraction of an episode). Weights start as rough defaults and are replaced by
the median of timings recorded on this machine (``Timings``, stored under the data root) as soon as any exist.
An estimate is shown only with a basis: this step's own rate, or recorded history. Never an invented clock time.
"""
from __future__ import annotations

import json
import statistics
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fstk.workflow import learned
from fstk.workflow.stepstate import seen_status

#: Rough seconds per stage for one ~45-minute episode on a modern machine; only used until real timings exist.
DEFAULT_SECONDS: dict[str, float] = {
    "archive-download": 3600, "capture-inventory": 600, "efm-decode": 1800, "efm-select": 60,
    "stack-reference": 900, "stack-render": 14400, "video-trim": 120, "cadence-evidence": 1800,
    "dvd-probe": 60, "dvd-alignment": 1800, "dvd-free-audio": 300, "dvd-ld-audio": 600, "dvd-retime": 600,
    "av-correction": 120, "video-quality": 900, "audio-quality": 300,
    "stretch-preview": 120, "frame-fixes": 120, "fix-preview": 60, "encode-final": 21600, "remux": 300,
    "qc-report": 900, "episode-report": 300, "pair-join": 900, "programme-start": 120, "sound-tracks": 120,
    "picture": 5, "programme-end": 1800, "side-join": 900,
    "episode-splits": 2400, "episode-split": 900, "disc-chapters": 120, "rf-decode": 4 * 3600, "ac3-sound": 120,
}
FALLBACK_SECONDS = 120.0
KEEP_SAMPLES = 9
MIN_FRACTION_FOR_ETA = 0.03
MIN_SECONDS_FOR_ETA = 15.0
LEARN_FROM_S = 60.0             # shorter runs say nothing about how a bar moves

#: The words a person sees for each status, everywhere (Progress, run history, banners, notifications).
STATUS_WORDS: dict[str, str] = {
    "pending": "pending", "running": "running", "passed": "done", "awaiting-review": "needs you",
    "stale": "out of date", "blocked": "blocked", "failed": "failed", "cancelled": "canceled",
    "interrupted": "interrupted", "not-started": "pending",
    "again": "will run again",    # done once, and what it was made from is being made again by the run under way
    "queued": "waiting",          # ready, waiting for its turn at the heavy slot (another run holds it)
}
#: Which problem to name first when several steps have one (S02E02 2026-11-25: the headline named a step that was only
#: out of date, ld-audio, instead of the one that failed, retime).
SEVERITY = {"failed": 0, "blocked": 1, "interrupted": 2, "stale": 3}
PROBLEMS = tuple(SEVERITY)

DONE = ("passed",)
SETTLED = ("passed", "failed", "blocked", "cancelled", "interrupted", "stale")
RUNNING = "running"
WAITING = "awaiting-review"
#: Ready to start, but another run holds the heavy slot: waiting its turn, neither running nor a problem.
TURN = "queued"


def _review_stages() -> set[str]:
    import fstk.stages  # noqa: F401  (registers the built-in stages)
    from fstk.stages.base import REGISTRY

    return {sid for sid, cls in REGISTRY.items() if getattr(cls, "review", None)}


def format_duration(seconds: float | None) -> str:
    if seconds is None or seconds != seconds:
        return "–"
    s = round(max(0.0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h}h {m:02d}m"
    if m:
        return f"{m}m {sec:02d}s"
    return f"{sec}s"


def rough_duration(seconds: float) -> str:
    """A time left, no finer than it is known: "2h 10m" to five minutes, "35m", under ten minutes "6m 20s" to ten
    seconds."""
    if seconds >= 3600:
        return format_duration(round(seconds / 300) * 300)
    if seconds >= 600:
        return f"{round(seconds / 60)}m"
    return format_duration(round(seconds / 10) * 10)


def percent(frac: float) -> str:
    """'37%', and below 1% one decimal ('0.4%'), so a long download moves from the start (S01E03 2026-12-11: 0.2%
    of 410 GB read "0%" for a long time)."""
    return f"{frac:.1%}" if 0 < frac < 0.01 else f"{frac:.0%}"


@dataclass
class FileTransfer:
    """Live per-file transfer state for an archive-download step."""

    name: str
    done: int
    total: int
    state: str
    checking_done: int = 0
    rate: Any = None


@dataclass(frozen=True)
class FileTransferSnapshot:
    name: str
    done: int
    total: int
    state: str
    checking_done: int
    rate: float | None
    stalled_for: float | None
    left_s: float | None = None             # at the speed of the last hour


def file_transfer_line(item: FileTransferSnapshot) -> str:
    """A compact per-file status line for the Queue and Progress views."""
    from fstk.core.rate import speed

    fraction = item.done / item.total if item.total else 0.0
    label = f"{item.name} — {percent(fraction)}"
    if item.state == "checking":
        checked = percent(item.checking_done / item.total if item.total else 0.0)
        return f"{label} · checking MD5 {checked}"
    if item.state == "waiting":
        return f"{label} · retrying"
    if item.state in ("starting", "preparing"):
        return f"{label} · starting" if item.state == "starting" else label
    if item.stalled_for is not None:
        return f"{label} · stalled {int(item.stalled_for)} s"
    return f"{label} · {speed(item.rate) or 'measuring speed'}"


#: the state word of a file's own row in the Progress table
FILE_STATE_WORDS = {"starting": "starting", "downloading": "downloading", "checking": "checking MD5",
                    "waiting": "retrying"}


@dataclass(frozen=True)
class FileRow:
    """One downloading file as a row of its own under the download step (owner 2026-12-21)."""
    label: str              # the short name: what is left after the episode's own name ("P6.tbc")
    status: str
    fraction: float
    left_s: float | None    # this file's time left at its own speed, or None
    detail: str             # "28.33 of 74.23 GiB · 2.9 MB/s"


def file_row(item: FileTransferSnapshot, *, last: bool = False) -> FileRow:
    """``last``: every capture is here, and only this piece of work is still going."""
    from fstk.core.rate import speed

    gib = 1024 ** 3
    total = max(1, item.total)
    if item.state == "preparing":           # work on a capture that is here already (ADR 0032): a share, not bytes
        return FileRow(item.name, "running", min(max(item.done / total, 0.0), 1.0), None,
                       "every capture is here; the download step ends when this is done" if last else
                       "done now, while the other captures are still downloading")
    status = FILE_STATE_WORDS.get(item.state, item.state)
    if item.state == "checking":
        fraction = item.checking_done / total
        detail = f"{item.checking_done / gib:.2f} of {item.total / gib:.2f} GiB read to check it"
        left = None
    else:
        fraction = item.done / total
        detail = f"{item.done / gib:.2f} of {item.total / gib:.2f} GiB"
        left = None
        if item.state == "downloading" and item.stalled_for is not None:
            status = "stalled"
            detail += f" · nothing for {int(item.stalled_for)} s"
        elif item.state == "downloading":
            detail += f" · {speed(item.rate) or 'measuring speed'}"
            left = item.left_s
            if left is None and item.rate and item.rate > 0:
                left = max(0, item.total - item.done) / item.rate
    label = item.name.rsplit("-", 1)[-1].strip() or item.name
    return FileRow(label, status, min(max(fraction, 0.0), 1.0), left, detail)


def worst_first(items, status_of) -> list:
    """Problems ordered most serious first (failed, blocked, interrupted, out of date), plan order within each."""
    probs = [x for x in items if status_of(x) in SEVERITY]
    return sorted(probs, key=lambda x: SEVERITY[status_of(x)])


def describe_job_state(state: Mapping[str, Any], name: Callable[[str], str] | None = None) -> str:
    """One line for a saved job: how far it got and what it is waiting on."""
    name = name or (lambda sid: sid)
    steps = state.get("steps") or {}
    done = sum(1 for st in steps.values() if st.get("status") == "passed")
    line = f"{done} of {len(steps)} steps done"
    waiting = [k for k, st in steps.items() if st.get("status") == WAITING]
    failed = worst_first(list(steps), lambda k: steps[k].get("status"))
    if failed:
        line += f" · {name(failed[0])} {STATUS_WORDS[steps[failed[0]]['status']]}"
    elif waiting:
        line += f" · waiting for your review: {name(waiting[0])}"
    elif done == len(steps) and steps:
        line += " · finished"
    return line


def _duration(st: Mapping[str, Any]) -> float | None:
    """Seconds between a saved step's start and finish, when both are recorded."""
    from datetime import datetime

    try:
        a = datetime.fromisoformat(str(st["started_utc"]))
        b = datetime.fromisoformat(str(st["finished_utc"]))
    except (KeyError, ValueError, TypeError):
        return None
    secs = (b - a).total_seconds()
    return secs if secs >= 0 else None


class Timings:
    """Recorded durations per stage (seconds), kept in one small JSON file; the median is the weight. Beside them,
    the speeds bytes moved at per route (``fstk.core.rate.ROUTES``; bytes/s): a machine's usual speed, for estimates
    of downloads and transfers not yet started (owner 2026-12-14)."""

    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self.data: dict[str, list[float]] = {}
        self.rates: dict[str, list[float]] = {}
        self.runs: dict[str, list[dict]] = {}            # how each finished run went (``learned``): "s", "n", "bar"
        self._ways: dict[str, tuple[int, list[str]]] = {}
        self._load()

    def _load(self) -> None:
        if self.path and self.path.is_file():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self.data = {k: [float(x) for x in v] for k, v in raw.get("stages", {}).items()}
                self.rates = {k: [float(x) for x in v] for k, v in (raw.get("rates") or {}).items()}
                self.runs = {k: [r for r in v if len(r["bar"]) == learned.GRID + 1 and r["s"] > 0]
                             for k, v in (raw.get("runs") or {}).items()}
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                self.data, self.rates, self.runs = {}, {}, {}

    def usual_rate(self, route: str) -> float | None:
        """This machine's usual speed for ``route`` (median bytes/s of its recent runs), or None: never measured."""
        vals = self.rates.get(route)
        return statistics.median(vals) if vals else None

    def record_rate(self, route: str, moved: int, seconds: float) -> None:
        """One run's speed: ``moved`` bytes in ``seconds`` of moving (waits and checks not counted)."""
        from fstk.core.rate import worth_keeping

        if not worth_keeping(moved, seconds):
            return
        self._load()                              # another window or the queue may have written since
        vals = self.rates.setdefault(route, [])
        vals.append(round(moved / seconds, 1))
        del vals[:-KEEP_SAMPLES]
        self._save()

    def record_run(self, stage: str, seconds: float, points: list[tuple[float, float]], size: int | None) -> None:
        """A run of ``stage`` from its beginning to its end, for the next one's time left (``learned``)."""
        if seconds < LEARN_FROM_S or len(points) < 4:
            return
        self._load()
        runs = self.runs.setdefault(stage, [])
        runs.append({"s": round(seconds, 1), "n": size, "bar": learned.bar_of(points, seconds)})
        del runs[:-KEEP_SAMPLES]
        self._ways.pop(stage, None)
        self._save()

    def left(self, stage: str, elapsed: float, fraction: float, size: int | None = None) -> float | None:
        """Seconds left of a run that has gone on for ``elapsed``, by the way that did best on earlier runs."""
        runs = self.runs.get(stage) or []
        known = self._ways.get(stage)
        if known is None or known[0] != len(runs):
            known = self._ways[stage] = (len(runs), learned.best_ways(stage, runs))
        for way in known[1]:
            if way == learned.PACE and (fraction < MIN_FRACTION_FOR_ETA or elapsed < MIN_SECONDS_FOR_ETA):
                continue
            said = learned.left(way, runs, elapsed, fraction, size=size, shape=learned.SHAPES.get(stage))
            if said is not None:
                return said
        return None

    def usual(self, stage: str, size: int | None = None) -> float | None:
        """How long the stage usually takes here, for this many captures where that counts."""
        runs = self.runs.get(stage) or []
        if size is not None and (sized := [r for r in runs if r.get("n") is not None]):
            return learned.usual_seconds(sized, size)
        return self.median(stage)

    def median(self, stage: str) -> float | None:
        vals = self.data.get(stage)
        return statistics.median(vals) if vals else None

    def expected(self, stage: str) -> float:
        known = self.median(stage)
        return known if known is not None else DEFAULT_SECONDS.get(stage, FALLBACK_SECONDS)

    def has_history(self, stage: str) -> bool:
        return bool(self.data.get(stage))

    def record(self, stage: str, seconds: float) -> None:
        self._load()                              # keep what another window or the queue wrote since
        vals = self.data.setdefault(stage, [])
        if seconds < 1.0 and any(v >= 1.0 for v in vals):
            return                              # reused/instant steps say nothing about how long work takes
        if seconds >= 1.0:
            vals[:] = [v for v in vals if v >= 1.0]
        # a step that has only ever been instant ("Apply your frame fixes" with none chosen) counts as that: left out,
        # it kept the whole run's time unknown on every computer (2026-12-24)
        vals.append(round(float(seconds), 1))
        del vals[:-KEEP_SAMPLES]
        self._save()

    def _save(self) -> None:
        if not self.path:
            return
        try:
            from fstk.core.fsio import atomic_write_json

            atomic_write_json(self.path, {"schema": "fstk-timings-v1", "stages": self.data, "rates": self.rates,
                                          "runs": self.runs})
        except OSError:
            pass                                 # timings are a convenience; never fail a run over them


def _why_again(reason: str) -> str:
    """Why a finished step is out of date, for the screen; the state keeps who restarted what."""
    if reason.startswith("upstream "):
        return "a step before it runs again; so does this one, unless that gives the same result"
    return "to run again: restarted from here" if reason.startswith("restarted from here") else reason


def is_space_block(status: str, detail: str) -> bool:
    return status == "blocked" and "SPACE FAIL" in detail


#: stages whose work is moving bytes, and the route of their speed history
ROUTE_OF_STAGE = {"archive-download": "archive"}


@dataclass
class StepProgress:
    id: str
    stage: str
    status: str = "pending"
    fraction: float | None = None
    start_fraction: float = 0.0                  # already done when this run began (resumed work), not counted in the rate
    message: str = ""
    started: float | None = None                 # monotonic
    finished: float | None = None
    weight: float = FALLBACK_SECONDS
    review: bool = False                         # this stage ends in a human review
    detail: str = ""
    took: float | None = None                    # duration recorded in the saved state (a run that has ended)
    ran: bool = False                            # it started at some point (a canceled step that never ran is "not started")
    rate: Any = None                             # fstk.core.rate.RateEstimator: a step that moves bytes
    check_rate: Any = None                       # reading files already here (its own speed, not the download's)
    files: dict[str, FileTransfer] = field(default_factory=dict)
    points: list[tuple[float, float]] = field(default_factory=list)     # (seconds since the start, bar), thinned
    size: int | None = None                      # captures it works on, where the time depends on them
    way: str = ""                                # "few": only the changed frames are made again; it has times of its own
    review_open: str | None = None               # done, its review still open: what to look at (ADR 0034)
    again: bool = False                          # its turn is still to come in this run, and an earlier run did it

    @property
    def timed_as(self) -> str:
        """What its times are kept under: a remake of a few frames takes minutes, not the hour of the whole episode, and
        is not to count as one either (the Mac 2026-12-29, S01E14: an end 70 minutes off was shown, it took 2)."""
        return f"{self.stage}/{self.way}" if self.way else self.stage

    @property
    def shown_status(self) -> str:
        """The status as a person reads it: a step stopped before it ever began is "not started"."""
        if self.status == "cancelled" and not self.ran and self.started is None:
            return "not-started"
        return "again" if self.again and self.status == "pending" else self.status

    @property
    def done(self) -> bool:
        return self.status in DONE

    def elapsed(self, now: float) -> float | None:
        if self.started is None:
            return self.took
        return (self.finished if self.finished is not None else now) - self.started

    def credit(self) -> float:
        """Share of this step's weight already accomplished (0..1)."""
        if self.done or self.status == WAITING:     # waiting for a person: the machine's work is finished
            return 1.0
        if self.status == RUNNING and self.fraction is not None:
            return min(max(self.fraction, 0.0), 0.99)
        return 0.0


@dataclass
class Snapshot:
    steps: list[StepProgress]
    done: int
    total: int
    overall: float                               # 0..1 weighted
    overall_eta: float | None
    current: list[StepProgress]
    waiting: list[StepProgress]
    failed: list[StepProgress]
    elapsed: float
    state: str                                   # idle | running | waiting | failed | finished
    paused: bool = False
    checking: bool = False                       # a run is starting: it is checking its finished steps
    resuming: bool = False                       # paused, told to go on, and waiting for its turn

    def headline(self, name: Callable[[StepProgress], str] | None = None) -> str:
        name = name or (lambda s: s.id)
        if self.paused:
            return "Goes on when the other episode's heavy step is done" if self.resuming else "Paused"
        if self.state == "finished":
            return f"All {self.total} steps done"
        if self.state == "failed" and self.failed:
            worst = self.failed[0]                       # already most serious first
            if self.checking and worst.status == "stale":      # the run is about to do it again, nothing stopped
                return f"Restarting at {name(worst)}" + (f": {worst.detail}" if worst.detail else "")
            if worst.status == "stale":
                return f"To run again from {name(worst)}"
            why = {"interrupted": "the run was interrupted; run again to continue",
                   "failed": "it failed", "blocked": "it cannot start"}[worst.status]
            return f"Stopped at {name(worst)}: {why}"
        if self.state == "waiting" and self.waiting:
            return f"Waiting for you: {name(self.waiting[0])}"
        if self.current:
            return f"Running {name(self.current[0])}"
        turn = [s for s in self.steps if s.status == TURN]
        if turn:
            return f"Waiting to start {name(turn[0])}" + (f": {turn[0].detail}" if turn[0].detail else "")
        return f"{self.done} of {self.total} steps done"


def _lanes() -> dict[str, str]:
    """Stage → the kind of work it does; two steps of one kind never run at once (``engine`` limits of 1)."""
    from fstk.stages.base import REGISTRY

    return {k: ("compute" if v.resource == "gpu" else v.resource) or k for k, v in REGISTRY.items()}


@dataclass
class ProgressTracker:
    plan: Mapping[str, Any]
    timings: Timings = field(default_factory=lambda: Timings(None))
    clock: Callable[[], float] = time.monotonic
    note: str = ""                               # what the run is doing between steps (e.g. resume checks)
    #: bytes a step not yet started will move (step id → bytes): its estimate is these at the machine's usual speed
    bytes_hint: dict[str, int] = field(default_factory=dict)
    #: step id → captures it will work on, for a step not started yet
    size_hint: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.steps: dict[str, StepProgress] = {}
        self._files_lock = threading.RLock()
        self.dependencies = {str(s["id"]): tuple(s.get("after") or ()) for s in self.plan["steps"]}
        review_stages = _review_stages()
        for s in self.plan["steps"]:
            stage = s["stage"]
            self.steps[s["id"]] = StepProgress(s["id"], stage, weight=self.timings.expected(stage),
                                               review=stage in review_stages)
        self.started = self.clock()
        self._run_seen = False      # set by the first event of a live run (see on_event)
        self.paused_at: float | None = None
        self.resuming = False                        # told to go on, and waiting for its turn

    # ------------------------------------------------------------- inputs
    def load_state(self, state: Mapping[str, Any], *, live: bool = False) -> None:
        """Start from a job's saved state (a resumed run shows what is already done). ``live``: the run that saved
        it is still going in another process, so its "running" steps really are running."""
        for sid, st in (state.get("steps") or {}).items():
            step = self.steps.get(sid)
            if step is None:
                continue
            step.status = status = seen_status(st, live=live)
            step.ran = bool(st.get("started_utc"))
            step.took = _duration(st) if step.status != RUNNING else None
            step.again = status == "pending" and step.ran and st.get("previous_status") in (*PROBLEMS, "cancelled")
            if step.again:
                step.took = None
            elif status == "stale":                      # why, and not how its last run went (S01E02, 2026-12-30)
                step.detail = _why_again(str(st.get("stale_reason") or ""))
            elif step.status in SETTLED or step.status == WAITING:
                step.detail = "; ".join(st.get("issues") or []) or str(st.get("result_note") or "")
            step.review_open = str(st.get("review_detail") or "") if status == "passed" and st.get("review_open") else None

    def on_event(self, event: Mapping[str, Any]) -> None:
        kind, sid = event.get("kind", ""), event.get("step")
        if kind == "paused":
            self.paused_at, self.resuming = self.paused_at or self.clock(), False
            return
        if kind == "resume-waits":                       # it stood still in a heavy step: another run has the slot
            self.resuming = True
            return
        if kind == "resumed":
            self.resuming = False
            if self.paused_at is not None:               # time spent paused is not time spent working
                gap = self.clock() - self.paused_at
                self.started += gap
                for s in self.steps.values():
                    if s.status == RUNNING and s.started is not None:
                        s.started += gap
                self.paused_at = None
            return
        if not self._run_seen and kind not in ("progress",):
            # the first word from a live run: it has reset what an earlier run left "interrupted" to pending (the
            # tracker read the state just before that). S02E11 2026-12-02: steps not yet reached showed
            # "interrupted", and the banner said "Video trim was interrupted", while the run was going.
            self._run_seen = True
            for s in self.steps.values():
                if s.status == "interrupted":
                    s.status, s.detail, s.took = "pending", "", None
        if kind in ("verifying", "verified"):          # resume check of finished steps (can take a minute)
            self.note = str(event.get("detail", "")) if kind == "verifying" else ""
            if kind == "verified":
                # the run has looked at every step and does these in their turn. What an earlier run said about them is
                # over: "Encode video is out of date: 5 frame(s) differ …" stood there while the run was on its way to
                # it, as if something were wrong (owner, S01E02, 2026-12-30)
                for s in self.steps.values():
                    if s.status in PROBLEMS or s.status == "cancelled":
                        s.again = s.ran
                        s.status, s.detail, s.took, s.fraction = "pending", "", None, None
                        s.started = s.finished = None
            return
        if kind == "steps-carried-over":                 # finished in an earlier job and still valid: not redone
            for carried in event.get("steps") or []:
                s = self.steps.get(carried)
                if s is not None:
                    s.status, s.fraction = "passed", 1.0
                    s.detail = f"kept from job {event.get('donor', '')}"
            return
        step = self.steps.get(sid) if sid else None
        if step is None:
            return
        now = self.clock()
        if kind == "step-start":
            step.status, step.started, step.finished, step.fraction = RUNNING, now, None, None
            step.start_fraction, step.again = 0.0, False
            step.rate = step.check_rate = None
            step.message, step.detail, step.took, step.ran = "", "", None, True
            step.review_open = None
            step.points, step.size, step.way = [], None, ""
            with self._files_lock:
                step.files.clear()
        elif kind == "progress":
            frac = event.get("fraction")
            if step.status != RUNNING:
                step.status, step.started = RUNNING, step.started or now
            step.fraction = None if frac is None else min(max(float(frac), 0.0), 1.0)
            if event.get("start_fraction") is not None:
                step.start_fraction = min(max(float(event["start_fraction"]), 0.0), 1.0)
            step.message = event.get("message", "") or step.message
            if event.get("way") is not None:
                step.way = str(event["way"])
            if event.get("size") is not None:
                step.size = int(event["size"])
            if step.fraction is not None and (not step.points or step.fraction >= step.points[-1][1] + 0.005):
                step.points.append((step.elapsed(now) or 0.0, step.fraction))
            if event.get("bytes_done") is not None:
                self._bytes(step, event)
            if event.get("file_progress") is not None:
                self._file_progress(step, event["file_progress"])
        elif kind in ("step-kept", "step-revived"):       # not redone: an upstream re-run gave the same result / its input is back
            step.status, step.fraction = "passed", 1.0
            step.detail = str(event.get("detail", ""))
        elif kind in ("step-passed", "review-satisfied"):
            if kind == "step-passed" and step.started is not None:
                self._learn(step, now)
            if kind == "step-passed" and step.rate is not None and ROUTE_OF_STAGE.get(step.stage):
                self.timings.record_rate(ROUTE_OF_STAGE[step.stage], step.rate.moved, step.rate.moving_s)
            step.status, step.fraction, step.finished = "passed", 1.0, now
            with self._files_lock:
                step.files.clear()
            if kind == "step-passed":
                step.detail = str(event.get("detail") or "")
        elif kind == "step-review-open":
            step.review_open = str(event.get("detail") or "")
        elif kind == "review-closed":
            step.review_open = None
        elif kind == "step-awaiting-review":
            if step.started is not None:
                self._learn(step, now)
            step.status, step.finished, step.detail = WAITING, now, str(event.get("detail", ""))
        elif kind == "step-unblocked":
            step.status, step.finished, step.detail, step.fraction = "pending", None, "", None
        elif kind == "space-rechecked":
            step.detail = str(event.get("detail", ""))
        elif kind == "step-waiting":                     # another run holds the heavy slot
            # waiting its turn, whatever an earlier run left saved (S02E11 2026-12-02: "interrupted" from the run
            # before last night's crash made the banner say the step "was interrupted" while it only waited)
            step.status, step.finished, step.fraction = TURN, None, None
            step.detail = step.message = str(event.get("detail", ""))
        elif kind in ("step-failed", "step-blocked", "step-stale", "step-cancelled", "step-interrupted"):
            step.status = kind.removeprefix("step-")
            step.finished = now
            step.detail = "; ".join(event.get("issues") or []) or str(event.get("reason", ""))
            with self._files_lock:
                step.files.clear()

    def _learn(self, step: StepProgress, now: float) -> None:
        seconds = now - step.started
        self.timings.record(step.timed_as, seconds)
        if not step.start_fraction and step.stage not in ROUTE_OF_STAGE:       # from the beginning, and no download
            self.timings.record_run(step.timed_as, seconds, step.points, step.size)

    def _file_progress(self, step: StepProgress, event: Mapping[str, Any]) -> None:
        from fstk.core.rate import MOVE, WAIT, RateEstimator

        if not isinstance(event, Mapping):
            return
        name, state = str(event.get("name") or ""), str(event.get("state") or "")
        try:
            total = int(event.get("total", 0))
            done = min(max(int(event.get("done", 0)), 0), total)
        except (TypeError, ValueError):
            return
        if not name or total <= 0:
            return
        if state in ("verified", "failed", "cancelled", "queued"):      # queued: it gave way and waits (ADR 0035)
            with self._files_lock:
                step.files.pop(name, None)
            return
        if state not in ("starting", "downloading", "checking", "waiting", "preparing"):
            return
        with self._files_lock:
            item = step.files.get(name)
            if item is None:
                item = FileTransfer(name, done, total, state, rate=RateEstimator(self.clock))
                item.rate.update(done, total, MOVE if state == "starting" else WAIT)
                if state == "starting":
                    item.rate.update(done, total, WAIT)
                step.files[name] = item
            item.total, item.state = total, state
            if state == "checking":
                item.checking_done = done
                item.rate.update(item.done, total, WAIT)  # exclude on-disk verification reads from download rate
            else:
                item.done = done
                item.rate.update(done, total, MOVE if state == "downloading" else WAIT)

    def file_transfers(self, sid: str) -> list[FileTransferSnapshot]:
        """A stable snapshot of the active file transfers for one step."""
        step = self.steps.get(sid)
        if step is None:
            return []
        with self._files_lock:
            return [FileTransferSnapshot(item.name, item.done, item.total, item.state, item.checking_done,
                                         item.rate.rate(), item.rate.stalled_for(), item.rate.remaining())
                    for item in step.files.values()]

    def active_file_transfers(self) -> list[FileTransferSnapshot]:
        """Active archive files across this run; safe to read from the UI thread."""
        with self._files_lock:
            return [FileTransferSnapshot(item.name, item.done, item.total, item.state, item.checking_done,
                                         item.rate.rate(), item.rate.stalled_for(), item.rate.remaining())
                    for step in self.steps.values() if step.stage == "archive-download" and step.status == RUNNING
                    for item in step.files.values()]

    def _bytes(self, step: StepProgress, event: Mapping[str, Any]) -> None:
        from fstk.core.rate import CHECK, MOVE, RateEstimator

        phase = str(event.get("phase") or MOVE)
        done, total = int(event["bytes_done"]), event.get("bytes_total")
        total = None if total is None else int(total)
        if phase == CHECK:
            if step.check_rate is None:
                step.check_rate = RateEstimator(self.clock)
            step.check_rate.update(done, total, MOVE)             # its own reading speed
            # while another file is still downloading, its time keeps counting as download time (owner
            # 2026-12-21: one file re-reading its partial data while another downloaded flipped the step to "check"
            # between every two reports, the download's seconds went uncounted and the speed read 6.2 MB/s for 2.6)
            if step.rate is not None and not self._files_moving(step):
                step.rate.update(step.rate.done or 0, None, CHECK)
            return
        if step.rate is None:
            step.rate = RateEstimator(self.clock)
        elif total is not None and step.rate.total is not None and total != step.rate.total:
            step.rate.rebase(done, total)                  # another counter: its starting point is not moved bytes
        step.rate.update(done, total, phase)
        step.check_rate = None

    def _files_moving(self, step: StepProgress) -> bool:
        with self._files_lock:
            return any(f.state in ("downloading", "starting", "waiting") for f in step.files.values())

    def finishing(self, sid: str) -> str:
        """What is still being done with a capture once every file is here ("Decoding the sound of capture P2 (40%)"),
        or "". Nothing moves then, and nothing is meant to: it is not a stall (owner 2026-12-24)."""
        step = self.steps.get(sid)
        if step is None:
            return ""
        files = self.file_transfers(sid)
        if step.status != RUNNING or not files or any(f.state != "preparing" for f in files):
            return ""
        if (step.fraction or 0.0) < 1.0 and step.rate is not None and step.rate.total \
                and (step.rate.done or 0) < step.rate.total:
            return ""                                     # between two files: more is to come
        return "; ".join(f"{f.name} ({percent(f.done / f.total if f.total else 0.0)})" for f in files)

    def files_speed(self, sid: str) -> tuple[float | None, bool]:
        """(the step's speed as the sum of its downloading files' own speeds, every downloading file stalled) when it
        has files downloading; (None, False) otherwise. One source for the summary row and the files' rows, so the
        summary can never disagree with them (owner 2026-12-21)."""
        files = [f for f in self.file_transfers(sid) if f.state == "downloading"]
        if not files:
            return None, False
        if all(f.stalled_for is not None for f in files):
            return None, True
        rates = [f.rate for f in files if f.stalled_for is None and f.rate]
        return (sum(rates) if rates else None), False

    def transfer_line(self, sid: str) -> str:
        """'152.3 of 410.0 GiB · 46 MB/s' (or 'stalled 45 s'; reading files already here: their time left) for a
        running step that moves bytes; '' otherwise. The time left itself goes in the time column."""
        from fstk.core.rate import about, line

        step = self.steps[sid]
        if step.status != RUNNING:
            return ""
        if doing := self.finishing(sid):
            return f"All {step.rate.total / 1024 ** 3:.1f} GiB are here · {doing}" if step.rate is not None and \
                step.rate.total else f"Every file is here · {doing}"
        if step.files:
            from fstk.core.rate import sizes, speed

            rate, stalled = self.files_speed(sid)
            if rate is not None or stalled:
                done = sizes(step.rate.done, step.rate.total) if step.rate is not None else ""
                return " · ".join(p for p in (done, "stalled" if stalled else speed(rate)) if p)
        if step.check_rate is not None:
            left = step.check_rate.shown_remaining()
            return "checking files already here" + (f": {about(left)}" if left is not None else "")
        return line(step.rate, left=False) if step.rate is not None else ""

    # ------------------------------------------------------------- outputs
    def _eta_step(self, step: StepProgress, now: float) -> float | None:
        if step.status != RUNNING or self.finishing(step.id):
            return None
        if step.files and step.rate is not None and step.rate.total is not None and step.rate.done is not None:
            rate, stalled = self.files_speed(step.id)
            if stalled:
                return None
            files = [f for f in self.file_transfers(step.id) if f.state == "downloading"]
            todo = max(0, step.rate.total - step.rate.done)
            if len(files) == 1 and files[0].left_s is not None and todo <= 1.01 * (files[0].total - files[0].done):
                return files[0].left_s                        # the last file: the same time as its own row
            if rate:
                steady = step.rate.steady()
                return todo / (steady or rate)
        if step.rate is not None and step.check_rate is None:
            return step.rate.shown_remaining()                # bytes and their rate: no fraction rule needed
        if step.fraction is None:
            return None
        elapsed = step.elapsed(now) or 0.0
        if not step.start_fraction:
            return self.timings.left(step.timed_as, elapsed, step.fraction, step.size)
        gained = step.fraction - step.start_fraction          # what this run has done itself
        if gained < MIN_FRACTION_FOR_ETA or elapsed < MIN_SECONDS_FOR_ETA:
            return None
        return elapsed * (1.0 - step.fraction) / gained

    def usual_time(self, sid: str) -> float | None:
        """A step that moves bytes and has not started: its bytes at this machine's usual speed for that route."""
        from fstk.core.rate import time_for

        route = ROUTE_OF_STAGE.get(self.steps[sid].stage)
        if not route or sid not in self.bytes_hint:
            return None
        if self.bytes_hint[sid] <= 0:
            return 0.0
        return time_for(self.bytes_hint[sid], self.timings.usual_rate(route))

    def time_left(self, sid: str = "") -> str:
        """A running step's time left as shown, or (no ``sid``) the whole run's: a range while a download is part of
        it, else one rough figure; "" when it is not known."""
        from fstk.core.rate import download_span

        now = self.clock()
        steps = [self.steps[sid]] if sid else list(self.steps.values())
        whole = self.step_eta(sid) if sid else self._overall_eta(steps, now)
        if whole is None:
            return ""
        loading = [e for s in steps if s.status == RUNNING and s.stage in ROUTE_OF_STAGE
                   and (e := self.step_eta(s.id)) is not None]
        if not loading or max(loading) < 600:
            return rough_duration(whole)
        return download_span(max(loading), after=max(0.0, whole - max(loading)))

    def step_eta(self, sid: str) -> float | None:
        return self._eta_step(self.steps[sid], self.clock())

    def _blocked_by_waiting_review(self, sid: str, waiting: set[str]) -> bool:
        """A blocked step is waiting on a review only if every unfinished dependency traces to that review."""
        if sid in waiting:
            return True
        step = self.steps.get(sid)
        if step is None or step.status != "blocked":
            return False
        blockers = [dep for dep in self.dependencies.get(sid, ())
                    if dep in self.steps and not self.steps[dep].done]
        return bool(blockers) and all(self._blocked_by_waiting_review(dep, waiting) for dep in blockers)

    def _after_one_to_redo(self, sid: str) -> bool:
        """A step before it is to run again: what blocked it the last time may be over by then."""
        deps = [d for d in self.dependencies.get(sid, ()) if d in self.steps]
        return any(self.steps[d].status == "stale" or self._after_one_to_redo(d) for d in deps)

    def snapshot(self) -> Snapshot:
        now = self.paused_at if self.paused_at is not None else self.clock()
        steps = list(self.steps.values())
        total_w = sum(s.weight for s in steps) or 1.0
        overall = sum(s.weight * s.credit() for s in steps) / total_w
        current = [s for s in steps if s.status == RUNNING]
        waiting = [s for s in steps if s.status == WAITING]
        waiting_ids = {s.id for s in waiting}
        failed = worst_first([s for s in steps
                              if not (s.status == "blocked" and
                                      (self._blocked_by_waiting_review(s.id, waiting_ids) or self._after_one_to_redo(s.id)))],
                             lambda s: s.status)
        done = sum(1 for s in steps if s.done)
        if done == len(steps):
            state = "finished"
        elif failed and not current:
            state = "failed"
        elif current:
            state = "running"
        elif waiting:
            state = "waiting"
        else:
            state = "idle"
        return Snapshot(steps, done, len(steps), overall, self._overall_eta(steps, now), current, waiting, failed,
                        now - self.started, state, self.paused_at is not None, bool(self.note), self.resuming)

    def without_timing(self) -> list[str]:
        """The unfinished steps with no basis for a time estimate: no rate of their own, no usual transfer speed and
        no earlier run of their stage on this machine. These are what keep the whole-run estimate unknown."""
        now = self.paused_at if self.paused_at is not None else self.clock()
        out = []
        for s in self.steps.values():
            if s.done or s.status == WAITING:
                continue
            if self._eta_step(s, now) is not None:
                continue
            if s.status != RUNNING and self.usual_time(s.id) is not None:
                continue
            if self.timings.median(s.timed_as) is None:
                out.append(s.id)
        return out

    def _overall_eta(self, steps: list[StepProgress], now: float) -> float | None:
        """Remaining machine time for the whole plan, or None when it cannot be estimated honestly.

        Each unfinished step needs a basis of its own: its running rate (fraction and elapsed time), or the median
        of earlier runs of that stage on this machine. A step with neither makes the whole estimate unknown, and so
        does a failed or blocked step (the run cannot finish as it stands). The time a person spends reviewing is
        not counted. Defaults and other stages' speeds are deliberately NOT used: a fast stage says nothing about a
        slow one (an inventory that takes seconds would make a multi-hour render look nearly done).

        Steps that run beside each other (the sound beside the picture, ADR 0033) are not added up: the figure is when
        the last one ends, each kind of work doing one step at a time, in plan order, as the engine runs them."""
        if any(s.status in ("failed", "blocked", "stale", "interrupted") for s in steps):
            return None
        todo = [s for s in steps if not s.done and s.status != WAITING]
        if not todo:
            return 0.0
        left: dict[str, float] = {}
        for s in todo:
            own = self._eta_step(s, now)
            if own is not None:
                left[s.id] = own
                continue
            if s.status != RUNNING and (by_rate := self.usual_time(s.id)) is not None:
                left[s.id] = by_rate                   # bytes to move at this machine's usual speed
                continue
            median = self.timings.usual(s.timed_as, s.size if s.size is not None else self.size_hint.get(s.id))
            if median is None:
                return None
            elapsed = s.elapsed(now) or 0.0 if s.status == RUNNING else 0.0
            if s.status == RUNNING and s.fraction is not None:
                left[s.id] = median * (1.0 - s.credit())
            elif elapsed >= median:
                return None                              # already slower than ever before: no honest figure
            else:
                left[s.id] = median - elapsed
        return self._end_of(left)

    def _end_of(self, left: dict[str, float]) -> float:
        """When the last of these steps ends (seconds from now), one step per kind of work at a time."""
        lanes, ends, order = _lanes(), {}, [sid for sid in self.steps if sid in left]
        free: dict[str, float] = {}
        order.sort(key=lambda sid: self.steps[sid].status != RUNNING)         # what runs now has its lane already
        todo = list(order)
        while todo:
            ready = [sid for sid in todo if not any(d in todo for d in self.dependencies.get(sid, ()))] or todo[:1]
            def start(sid: str) -> float:
                after = max((ends.get(d, 0.0) for d in self.dependencies.get(sid, ())), default=0.0)
                return max(after, free.get(lanes.get(self.steps[sid].stage, sid), 0.0))
            sid = min(ready, key=lambda x: (self.steps[x].status != RUNNING, start(x), order.index(x)))
            ends[sid] = start(sid) + left[sid]
            free[lanes.get(self.steps[sid].stage, sid)] = ends[sid]
            todo.remove(sid)
        return max(ends.values(), default=0.0)

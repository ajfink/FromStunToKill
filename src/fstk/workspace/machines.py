"""What each machine in the shared workspace is doing, and how long an episode's remaining work would take there.

Every running app writes ``devices/<DEVICE>-<ID>/machine.json`` in the shared folder about once a minute: idle or
running (which episode, which step, until about when), what is waiting in its queue, and the median time each stage
has taken on that machine (its own ``timings.json``). The picker, the Queue tab and the hand-off window read every
machine's file, so the person can see which machines are free and what a hand-off would cost. The person decides,
unless both machines have automatic sending on (``auto_share``, ADR 0036).

A machine that has not written for ``STALE_S`` is shown as not heard from (asleep, app closed, share unreachable).
Estimates count only stages that machine has measured; a stage it has never run is named, never guessed.
"""
from __future__ import annotations

import contextlib
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from fstk.core.fsio import atomic_write_json, read_json
from fstk.core.timeutil import utc_now_iso

SCHEMA = "fstk-machine-status-v1"
FILE = "machine.json"
EVERY_S = 60              # how often a running app writes its status
STALE_S = 5 * 60          # older than this: "not heard from since …"
RECEIVING = "receiving hand-off"   # Job.kind while a hand-off's media are brought over to this machine
SENDING = "sending hand-off"       # Job.kind while an episode's media go to another machine
DOWNLOADING = "download"           # Job.step of an intake whose captures are still coming: no work for the processor
TRANSFER_STATES = {RECEIVING: "receiving", SENDING: "sending"}


@dataclass
class Job:
    episode: str
    kind: str                     # intake | delivery | reencode | a run started in the window
    step: str = ""
    eta_utc: str = ""             # when the machine expects to finish it ("" = cannot tell yet)
    source: str = "queue"         # queue | window | handoff (queued once its media are here)


@dataclass
class MachineStatus:
    device: str
    machine: str
    os: str = ""
    updated_utc: str = ""
    running: list[Job] = field(default_factory=list)
    queued: list[Job] = field(default_factory=list)
    medians: dict[str, float] = field(default_factory=dict)   # stage → median seconds on this machine
    mine: bool = False
    stale: bool = False
    build: dict = field(default_factory=dict)                # {"checkpoint": "CP102", "commit": "..."} ({} = older app)
    awaiting: list[dict] = field(default_factory=list)        # [{"episode": .., "review": .., "title": ..}] waiting for a person
    rates: dict[str, float] = field(default_factory=dict)     # route → usual bytes/s there (fstk.core.rate.ROUTES)
    space: list[dict] = field(default_factory=list)           # its drives: see ``publish``
    auto_share: bool = False                                  # sends and takes episodes by itself (ADR 0036)
    auto_share_captures: bool = False                         # … also ones not combined yet, with their captures
    auto_share_pairs: bool = False                            # … both parts of a two-part story as one (ADR 0038)
    direct: bool = False                                      # its app and this one talk directly (ADR 0045), seen from here
    direct_why: str = ""                                      # why not

    @property
    def work_space(self) -> dict:
        """The drive its working folder is on ({} from an app that does not report it)."""
        return next((s for s in self.space if "work" in s["holds"]), {})

    def space_text(self) -> str:
        """"1,204 of 1,863 GiB free" on the drive of the working folder."""
        s = self.work_space
        return f"{s['free_gib']:,.0f} of {s['total_gib']:,.0f} GiB free" if s else ""

    @property
    def state(self) -> str:
        if self.stale:
            return "not heard from"
        if not self.running:
            return "idle"
        moving = {TRANSFER_STATES.get(j.kind) for j in self.running}
        # only copying a hand-off's media: say which way; any other work → running
        return moving.pop() if len(moving) == 1 and None not in moving else "running"

    @property
    def free_at(self) -> datetime | None:
        """When this machine expects to be free: now when idle, the latest running ETA, None when it cannot tell."""
        if self.stale:
            return None
        if not self.running:
            return datetime.now(UTC)
        etas = [_parse(j.eta_utc) for j in self.running]
        return None if any(e is None for e in etas) else max(etas)   # type: ignore[type-var]

    def describe(self, *, now: datetime | None = None, step_text=str) -> str:
        """One line: "Flex — running DS9:S02E05 delivery (video-quality) until about 14:30; 2 waiting"."""
        now = now or datetime.now(UTC)
        name = short_name(self.machine)
        if self.stale:
            when = _parse(self.updated_utc)
            return f"{name} — not heard from since {local_time(when, now)}" if when else f"{name} — not heard from"
        if not self.running:
            text = f"{name} — idle"
        else:
            parts = []
            for j in self.running:
                eta = _parse(j.eta_utc)
                until = f" until about {local_time(eta, now)}" if eta else ""
                parts.append(f"{j.episode} {j.kind}" + (f" ({step_text(j.step)})" if j.step else "") + until)
            text = f"{name} — {self.state} " + "; ".join(parts)
        if self.queued:
            text += f"; {len(self.queued)} waiting in its queue"
        return text


def short_name(machine: str) -> str:
    """"Andrews-MacBook-Pro-2.local" → "Andrews-MacBook-Pro-2"; "Lenovo-Legion-5" stays."""
    return machine.removesuffix(".local") if machine else "?"


def _parse(stamp: str | None) -> datetime | None:
    if not stamp:
        return None
    try:
        t = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=UTC)


def local_time(t: datetime | None, now: datetime | None = None) -> str:
    """"14:30" today, "Tue 09:10" on another day (local time)."""
    if t is None:
        return "?"
    now = now or datetime.now(UTC)
    lt, ln = t.astimezone(), now.astimezone()
    return lt.strftime("%H:%M") if lt.date() == ln.date() else lt.strftime("%a %H:%M")


def duration_text(seconds: float) -> str:
    """"about 5 h 20 min", "about 40 min"."""
    minutes = max(1, round(seconds / 60))
    if minutes < 60:
        return f"about {minutes} min"
    h, m = divmod(minutes, 60)
    return f"about {h} h" + (f" {m:02d} min" if m else "")


# ------------------------------------------------------------------------ write / read
def status_path(devices_dir: Path, device: str) -> Path:
    return Path(devices_dir) / device / FILE


def publish(devices_dir: Path, *, device: str, machine: str, os_name: str, running: list[Job], queued: list[Job],
            medians: dict[str, float], awaiting: list[dict] | None = None,
            volumes: list[str] | None = None, rates: dict[str, float] | None = None,
            space: list[dict] | None = None, auto_share: bool = False,
            auto_share_captures: bool = False) -> dict[str, Any]:
    """Write this machine's status into its own device folder (never a peer's). ``awaiting``: reviews on this machine
    that wait for a person (shown on the other machines, so a review waiting here is seen from there). ``space``: one
    entry per drive the working and the capture folder are on: ``holds`` ("work", "captures"), ``free_gib``,
    ``total_gib`` and ``left_gib``, what is left when the work running and waiting there is done and the reserve is
    kept."""
    from fstk.build import RUNNING

    doc = {"schema": SCHEMA, "device": device, "machine": machine, "os": os_name, "updated_utc": utc_now_iso(),
           "build": RUNNING.to_dict(),
           "volumes": sorted(volumes or []),        # shared volumes this machine reaches (media hand-off)
           "running": [vars(j) for j in running], "queued": [vars(j) for j in queued],
           "awaiting": [{k: str(a.get(k) or "") for k in ("episode", "review", "title")} for a in awaiting or []],
           "medians": {k: round(float(v), 1) for k, v in sorted(medians.items())},
           "rates": {k: round(float(v), 1) for k, v in sorted((rates or {}).items())},   # route → usual bytes/s
           "space": list(space or []), "auto_share": bool(auto_share),
           "auto_share_captures": bool(auto_share and auto_share_captures),
           "auto_share_pairs": bool(auto_share)}         # an older app would take the two parts one by one
    atomic_write_json(status_path(devices_dir, device), doc)
    return doc


def read_all(devices_dir: Path, *, me: str, now: datetime | None = None,
             folders: list[Path] | None = None) -> list[MachineStatus]:
    """Every machine that has written a status (this one first), marked stale when it is old. ``folders``: where each
    machine's folder is read, when that is known."""
    now = now or datetime.now(UTC)
    out: list[MachineStatus] = []
    devices = Path(devices_dir)
    if folders is None:
        if not devices.is_dir():
            return out
        folders = list(devices.iterdir())
    for folder in sorted(folders, key=lambda p: (p.name != me, p.name)):
        path = folder / FILE
        if not path.is_file():
            continue
        with contextlib.suppress(OSError, ValueError, TypeError, AttributeError):
            d = read_json(path)
            if d.get("schema") != SCHEMA:
                continue
            updated = _parse(d.get("updated_utc"))
            out.append(MachineStatus(
                device=str(d.get("device") or folder.name), machine=str(d.get("machine") or folder.name),
                os=str(d.get("os") or ""), updated_utc=str(d.get("updated_utc") or ""),
                running=[Job(**_job(j)) for j in d.get("running") or []],
                queued=[Job(**_job(j)) for j in d.get("queued") or []],
                medians={str(k): float(v) for k, v in (d.get("medians") or {}).items()},
                rates={str(k): float(v) for k, v in (d.get("rates") or {}).items()},
                space=[_space(s) for s in d.get("space") or []], auto_share=d.get("auto_share") is True,
                auto_share_captures=d.get("auto_share_captures") is True,
                auto_share_pairs=d.get("auto_share_pairs") is True,
                mine=folder.name == me,
                build=dict(d.get("build") or {}) if isinstance(d.get("build"), dict) else {},
                awaiting=[{k: str(a.get(k) or "") for k in ("episode", "review", "title")}
                          for a in d.get("awaiting") or [] if isinstance(a, dict)],
                stale=updated is None or now - updated > timedelta(seconds=STALE_S)))
    return out


def _space(d: dict) -> dict:
    return {"holds": [str(x) for x in d["holds"]], **{k: float(d[k]) for k in ("free_gib", "total_gib", "left_gib")}}


def _job(d: dict) -> dict:
    return {k: str(d.get(k) or "") for k in ("episode", "kind", "step", "eta_utc", "source")}


# ------------------------------------------------------------------------ estimates
@dataclass
class Estimate:
    seconds: float                         # the stages this machine has measured
    measured: list[str]
    unmeasured: list[str]                  # stages it has never run: not counted

    def text(self) -> str:
        if not self.measured and not self.unmeasured:
            return "nothing left to run"
        if not self.measured:
            return "no estimate: it has not run these steps before"
        text = duration_text(self.seconds)
        if self.unmeasured:
            text += f" plus {', '.join(self.unmeasured)} (never run there)"
        return text


def media_move_text(nbytes: int | float, here: dict[str, float], there: dict[str, float]) -> str:
    """How long a hand-off's media would take to move to a machine, by each route, from the speeds each machine
    has measured (owner 2026-12-14): "directly about 1 h 10 min · through the shared folder about 3 h 05 min".
    The shared folder takes this machine's send and the other's bring, one after the other; a route either machine
    has never measured says "not measured yet"."""
    from fstk.core.rate import DIRECT, FROM_SHARE, TO_SHARE, about, time_for

    if not nbytes:
        return ""
    direct = time_for(nbytes, there.get(DIRECT))
    send, bring = time_for(nbytes, here.get(TO_SHARE)), time_for(nbytes, there.get(FROM_SHARE))
    share = send + bring if send is not None and bring is not None else None
    return (f"directly {about(direct) if direct is not None else 'not measured yet'} · through the shared folder "
            f"{about(share) if share is not None else 'not measured yet'}")


def estimate(stages: list[str], medians: dict[str, float]) -> Estimate:
    """Time for ``stages`` (the episode's remaining work) on a machine with these stage medians. The sound steps run
    beside the picture (ADR 0033), so only the longer of the two counts."""
    from fstk.stages.base import REGISTRY

    measured = [s for s in stages if medians.get(s) is not None]
    side = [s for s in measured if s in REGISTRY and REGISTRY[s].resource == "side"]
    return Estimate(max(sum(medians[s] for s in measured if s not in side), sum(medians[s] for s in side)), measured, [s for s in stages if medians.get(s) is None])


# ------------------------------------------------------------------------ idle machines and waiting work
@dataclass
class IdleOffer:
    """A suggestion, never an action: ``episode`` waits in this machine's queue while ``device`` has nothing to do."""
    episode: str
    device: str
    machine: str
    behind: int            # items ahead of it in this machine's queue (the one running counts)

    @property
    def key(self) -> tuple[str, str]:
        return self.episode, self.device

    def text(self) -> str:
        ep = self.episode.split(":")[-1]
        ahead = f"behind {self.behind} other job{'s' if self.behind != 1 else ''} here"
        return f"{short_name(self.machine)} is idle and {ep} is waiting {ahead}."


def idle_offers(statuses: list[MachineStatus], *, handed: set[str] | None = None) -> list[IdleOffer]:
    """Which waiting episode of this machine could go to which idle machine.

    Offered only when this machine is busy, so something really waits: its last queued item (the one that would start
    latest) is suggested to each other machine that is heard from, idle, has an empty queue and nothing waiting for a
    person. Skipped: episodes already in a hand-off (``handed``), the running episode's own later items, and runs that
    wait for media (``source == "handoff"``).
    """
    handed = handed or set()
    me = next((m for m in statuses if m.mine), None)
    if me is None or me.stale or not me.running:
        return []
    # an episode that is running here has a second item (its delivery after its intake) held behind it: not separable
    busy = {j.episode for j in me.running}
    waiting: list[Job] = []
    for j in me.queued:
        if j.episode not in busy and j.episode not in handed and j.source != "handoff" \
                and all(w.episode != j.episode for w in waiting):
            waiting.append(j)
    if not waiting:
        return []
    last = waiting[-1]
    behind = len(me.running) + len(waiting) - 1
    return [IdleOffer(last.episode, m.device, m.machine, behind) for m in statuses
            if not m.mine and not m.stale and m.state == "idle" and not m.queued and not m.awaiting]

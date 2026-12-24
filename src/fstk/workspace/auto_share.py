"""Which waiting episode goes to which faster computer by itself (ADR 0036; Settings › Folders, off by default).

An episode is sent after its captures are combined: from there the work reads one file of about 35 GB in place of
some 400 GB of captures, and it is the longest part on a slow computer. Everything here is a decision from what the
computers report about themselves; the hand-off itself is the ordinary one (ADR 0010, 0014).

Both computers must have the setting on. The receiver must have nothing of its own to compute (nothing running or
waiting but downloads), be faster at the work that is left, have the room for it, and be done sooner with the copying
counted in. Nothing is assumed about work it has never done: a computer that has not measured the heavy steps is
passed over.
"""
from __future__ import annotations

from dataclasses import dataclass

from fstk.core.rate import DIRECT, about
from fstk.workspace.machines import DOWNLOADING, MachineStatus, duration_text, estimate, short_name

GIB = 1024 ** 3
#: the steps that decide which computer is faster: both must have measured the ones still to do
DECIDING = ("video-quality", "encode-final")
WORTH_S = 15 * 60                 # less than this saved: not worth moving
UNMEASURED_RATE = 60e6            # bytes/s between two computers that have never copied anything (slow on purpose)
TAKE_WITHIN_S = 4 * 60            # the receiver takes an offer only while it is this fresh …
WITHDRAW_AFTER_S = 8 * 60         # … and the sender takes back one nobody took (asleep, closed) well after that, so
                                  # the two can never both have the episode, also with clocks some minutes apart
AGAIN_S = 60 * 60                 # and not made again before this


@dataclass(frozen=True)
class Offer:
    episode: str
    device: str
    machine: str
    nbytes: int                   # to copy
    need_gib: float               # what the receiver needs in all: the copied files and what its steps write
    move_s: float
    there_s: float
    here_s: float

    @property
    def saves_s(self) -> float:
        return self.here_s - self.there_s - self.move_s

    def text(self) -> str:
        return (f"{self.episode} goes to {short_name(self.machine)}: the rest takes {duration_text(self.there_s)} there "
                f"and {duration_text(self.here_s)} here; copying {self.nbytes / GIB:,.0f} GiB takes {about(self.move_s)}")


def occupied(ms: MachineStatus) -> str:
    """Why this computer has work of its own ("" = its queue is finished or blocked). A download does not count: it
    needs no processor. Nor does what waits for that download."""
    downloads = {j.episode for j in ms.running if j.kind == "intake" and j.step == DOWNLOADING}
    for j in ms.running:
        if j.episode not in downloads:
            return f"is working on {j.episode}"
    for j in ms.queued:
        if j.kind != "intake" and j.episode not in downloads:
            return f"has {j.episode} waiting"
    return ""


def rate_between(sender: MachineStatus, receiver: MachineStatus) -> float:
    """Bytes a second from one to the other: measured between these two; else the slower of what each has reached with
    any computer; else a cautious guess. Never the connection's nominal speed: the disks and the slower end decide."""
    pair = receiver.rates.get(f"{DIRECT}@{sender.device}")
    if pair:
        return pair
    known = [r for r in (sender.rates.get(DIRECT), receiver.rates.get(DIRECT)) if r]
    return min(known) if known else UNMEASURED_RATE


def choose(statuses: list[MachineStatus], episode: str, stages: list[str], *, nbytes: int, need_gib: float
           ) -> tuple[Offer | None, list[str]]:
    """(the best receiver or None, why each other computer was passed over)."""
    me = next((m for m in statuses if m.mine), None)
    if me is None:
        return None, ["this computer has not reported yet"]
    best, why = None, []
    here_all = estimate(stages, me.medians)
    for ms in statuses:
        if ms.mine:
            continue
        name = short_name(ms.machine)
        if ms.stale:
            why.append(f"{name} is not heard from")
            continue
        if not ms.auto_share:
            why.append(f"{name} does not take part")
            continue
        if (busy := occupied(ms)):
            why.append(f"{name} {busy}")
            continue
        there = estimate(stages, ms.medians)
        both = [s for s in stages if s in here_all.measured and s in there.measured]
        if any(s in stages and s not in both for s in DECIDING) or not both:
            why.append(f"{name}: not both have done these steps before, so nobody knows which is faster")
            continue
        here_s, there_s = estimate(both, me.medians).seconds, estimate(both, ms.medians).seconds
        if there_s >= here_s:
            why.append(f"{name} is not faster ({duration_text(there_s)} against {duration_text(here_s)})")
            continue
        room = ms.work_space.get("left_gib")
        if room is None or room < need_gib:
            why.append(f"{name} has no room: {need_gib:,.0f} GiB needed, "
                       + ("not reported" if room is None else f"{max(0.0, room):,.0f} GiB to spare"))
            continue
        offer = Offer(episode, ms.device, ms.machine, nbytes, need_gib, nbytes / rate_between(me, ms), there_s, here_s)
        if offer.saves_s < WORTH_S:
            why.append(f"{name} would save too little once the files are copied")
            continue
        if best is None or offer.saves_s > best.saves_s:
            best = offer
    return best, why


def refusal(me: MachineStatus | None, need_gib: float) -> str:
    """The receiver looks again when an offer arrives, with what is true now ("" = take it)."""
    if me is None or not me.auto_share:
        return "automatic sending is off here"
    if (busy := occupied(me)):
        return f"this computer {busy}"
    room = me.work_space.get("left_gib")
    if room is None or room < need_gib:
        return "not enough room" + ("" if room is None else f": {need_gib:,.0f} GiB needed, {max(0.0, room):,.0f} to spare")
    return ""

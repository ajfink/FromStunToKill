"""A step's saved status as a person should read it.

A saved state is written for the engine, which carries on from it. Shown as it stands it misleads: a run that stops
marks every step it had not reached "interrupted" or "blocked", so one failure looked like six (S02E02, 2026-12-24), and
a step whose app was closed or crashed goes on saying "running" (S01E20).
"""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any


def seen_status(step: Mapping[str, Any], *, live: bool) -> str:
    """``live``: a process is running this job now."""
    status = str(step.get("status") or "pending")
    if status == "running" and not live:
        return "interrupted"
    if status == "interrupted" and not step.get("started_utc"):
        return "pending"                              # the run ended before it was reached
    if status == "blocked" and step.get("blocked_by") and not step.get("issues"):
        return "pending"                              # held only by a step before it; a real block says why
    return status


def seen_steps(state: Mapping[str, Any], *, live: bool) -> dict[str, str]:
    return {sid: seen_status(st, live=live) for sid, st in (state.get("steps") or {}).items()}


def job_alive(job_dir: Path) -> bool:
    """A process holds this job's lock (on another computer: taken to be alive)."""
    from fstk.core.fsio import read_lock

    info = read_lock(Path(job_dir) / ".job.lock")
    return info is not None and info.local_process_alive is not False

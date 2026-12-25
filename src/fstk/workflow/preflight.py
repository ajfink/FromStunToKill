"""Check, before a plan starts, that every tool its steps will use is there and runs.

PC-A 2026-11-23: a delivery plan started with a vspipe that already exited 1 (``vspipe --version``), rendered the
stack master for 7 hours, and then failed at the cadence step because of that vspipe. A step only resolves its tools
when it starts, so the engine now asks first: which tools do the plan's stages use, does each resolve, and does each
executable answer its version flag with exit 0. Any problem stops the plan before the first step, with what to do.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from fstk.stages.base import get_stage

#: adapter name used by stages (``ctx.tool(name)``) → the profile tools it needs, and how to ask each if it runs
ADAPTERS: dict[str, tuple[str, ...]] = {
    "ffmpeg": ("ffmpeg", "ffprobe"),
    "vapoursynth": ("vspipe",),
    "orc": ("orc",),
    "sevenzip": ("sevenzip",),
    "archive": (),                       # the download client is part of the app
    "lddecode": (),                      # fstk's own install; see ``lddecode_note``
}
VERSION_ARGS: dict[str, list[str]] = {"ffmpeg": ["-version"], "ffprobe": ["-version"], "vspipe": ["--version"]}


def stage_tools(stage_id: str) -> frozenset[str]:
    """The adapters a stage says it uses. (They were searched for in the text of its file, which missed calls in
    helpers of other files and found nothing where the source could not be read.)"""
    return frozenset(get_stage(stage_id).tools)


def plan_tools(plan: Mapping) -> set[str]:
    out: set[str] = set()
    for step in plan.get("steps", []):
        out |= stage_tools(step["stage"])
    return out


def tool_problems(profile, adapters: Iterable[str], *, skip: Iterable[str] = (), runner=None,
                  warnings: list[str] | None = None) -> list[str]:
    """Problems with the tools behind ``adapters`` (none = ready). ``skip``: adapters replaced in tests.

    A tool that is set up but missing or broken is a problem (the step using it would fail). A tool that is not
    set up at all and not on PATH goes to ``warnings`` only: some stages use a tool for some inputs only (7-Zip for
    zipped captures), and such a step still says exactly what is missing if it does need it."""
    from fstk.tools import process

    run = runner or (lambda argv: process.run(argv, capture_stdout=True, timeout=60))
    skipped = set(skip)
    problems: list[str] = []
    seen: set[str] = set()
    for adapter in sorted(set(adapters) - skipped):
        for name in ADAPTERS.get(adapter, ()):
            if name in seen:
                continue
            seen.add(name)
            try:
                path = profile.tool(name)
            except Exception as exc:
                configured = bool((getattr(profile, "tools", None) or {}).get(name))
                (problems if configured or warnings is None else warnings).append(str(exc))
                continue
            args = VERSION_ARGS.get(name)
            if args is None:
                continue
            try:
                res = run([str(path), *args])
            except Exception as exc:
                problems.append(f"{name} at {path} does not start ({exc.__class__.__name__}: {exc})")
                continue
            code = res if isinstance(res, int) else res.returncode
            if code != 0:
                # what the tool said (Mac 2026-12-12: "vspipe --version exits 1" and nothing else to go on)
                said = [ln.split("] ", 1)[-1].strip() for ln in getattr(res, "tail", []) or [] if ln.strip()]
                why = f": {said[-1][:200]}" if said and said[-1] else ""
                problems.append(f"{name} at {path} does not work (`{name} {' '.join(args)}` exits {code}{why})")
    if "vapoursynth" in set(adapters) - skipped:
        problems += vapoursynth_problems()
    if "lddecode" in set(adapters) - skipped and (note := lddecode_note(profile)) and warnings is not None:
        warnings.append(note)
    return problems


def lddecode_note(profile) -> str:
    """ld-decode is installed by the step that first needs it: say so before the run, in case there is no internet
    ("" = it is there)."""
    from pathlib import Path

    from fstk.config.profile import current_os
    from fstk.install import lddecode as inst

    configured = (getattr(profile, "tools", None) or {}).get("lddecode")
    if configured and Path(configured).is_file():
        return ""
    system = current_os()
    if inst.executable(inst.venv_dir(inst.default_tools_dir(system)), system).is_file():
        return ""
    return f"ld-decode {inst.VERSION} is not installed yet: the decode step installs it, which needs the internet"


def vapoursynth_problems(probe=None) -> list[str]:
    """VapourSynth plugins the generated scripts load, tested by loading them (PC-A 2026-11-23: a new
    environment lacked `mvu`, and the video-trim step failed after the cadence step had run)."""
    from fstk.tools import requirements

    rows = (probe or requirements.probe_vapoursynth)()
    return [f"VapourSynth {label}: {note}" for label, status, note in rows if status == "FAIL"]


def describe(problems: list[str]) -> str:
    return ("Not started: a tool this plan needs is missing or broken, and it would only fail hours in.\n"
            + "\n".join(f"• {p}" for p in problems)
            + "\nQuit and start the app again with the FromStunToKill launcher (it checks and repairs the tools), "
              "or run `FromStunToKill setup`.")

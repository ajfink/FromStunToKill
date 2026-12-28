"""Pictures of the disc that no capture has, and the finished frames that show the hole (ADR 0047).

Orc's project says which pictures each player lost (``orc_project.missing_everywhere``). That record decides, never how a
frame looks: S03E17's frame 53179 is black for one frame after a white flash, and it is the program (2026-12-28).
"""
from __future__ import annotations

import logging

import numpy as np

from fstk.core.errors import FstkError
from fstk.media import frame_replace as pr
from fstk.media import manual_fix as mf
from fstk.tools.orc_project import missing_everywhere

LOG = logging.getLogger("fstk.missing_pictures")
REACH = 2                    # finished frames either side of the estimate that can show a lost picture's fields
LOOK = 4                     # finished frames either side that are read
MAX_RUN = 2                  # more than this in a row is a person's decision
DARKER = 0.8                 # a hole is darker than this share of the frames around it
DARK_SCENE = 12.0            # 8-bit codes above black: nothing to see, and nothing to tell a hole by
NOTE = "missing from every capture; redrawn automatically"


def recorded(ctx, manifest) -> tuple[list[int], int] | None:
    """(the stack master's frames no capture has, the number of captures); None when there is no record to go by (no
    project, another stack than the master's, several sides joined)."""
    try:
        if not manifest.artifact("stack_project"):
            return None
        text = ctx.artifact_path("stack_project", manifest).read_text(encoding="utf-8", errors="replace")
        missing, end = missing_everywhere(text)
        frames = int(manifest.require("stack.frames"))
    except (FstkError, OSError, ValueError) as exc:
        LOG.info("no record of missing pictures for %s: %s", ctx.episode, exc)
        return None
    if frames not in (end, end - len(missing)):
        LOG.info("the project of %s has %d frames, the master %d: its record is not used", ctx.episode, end, frames)
        return None
    from fstk.tools.orc_project import project_labels

    return missing, len(project_labels(text))


def holes(levels: list[float], first: int, at: int) -> list[int]:
    """The finished frames darkened by the lost picture estimated at ``at``. ``levels``: mean brightness above black
    (8-bit codes) of the frames from ``first`` on. [] when none is, or the scene itself is dark."""
    usual = float(np.median(levels))
    if usual < DARK_SCENE:
        return []
    return [first + i for i, v in enumerate(levels) if abs(first + i - at) <= REACH and v < DARKER * usual]


def automatic_fixes(ctx, manifest, base, chosen: list[mf.Fix], *, frames: int, width: int, height: int
                    ) -> tuple[list[mf.Fix], list[str]]:
    """Fixes for the finished frames that show a picture no capture has, and what was left to a person and why. The
    person's own fixes win. Raises nothing: an episode is never held up by this."""
    record = recorded(ctx, manifest)
    if not record or not record[0]:
        return [], []
    from fstk.media.rates import project_rates
    from fstk.stages.frame_probe import output_frames, trim_report

    missing = record[0]
    fixes: list[mf.Fix] = []
    notes: list[str] = []
    try:
        rates = project_rates(manifest)
        shown = output_frames(ctx, trim_report(ctx, manifest), missing, master_rate=rates.master,
                              output_rate=rates.output, name="missing-pictures")
    except (FstkError, OSError, ValueError, KeyError) as exc:
        ctx.check_cancel()
        LOG.warning("missing pictures of %s could not be placed: %s", ctx.episode, exc)
        return [], [f"{len(missing)} picture(s) are missing from every capture, and where they fall in the finished "
                    f"episode could not be found: {exc}"]
    vs = ctx.tool("vapoursynth")
    taken = {n for f in chosen for n in range(f.first - 1, f.last + 2)}
    done: set[int] = set()
    for lost, at in zip(missing, shown, strict=True):
        ctx.check_cancel()
        if at is None or at < 0 or at in done:
            continue
        lo, hi = max(0, at - LOOK), min(frames - 1, at + LOOK)
        try:
            pics = vs.frames(base, lo, hi, width=width, height=height)
        except FstkError as exc:
            notes.append(f"frame {at}: a picture is missing from every capture; the frames there could not be read: {exc}")
            continue
        bad = holes([float(pr.f32(p).mean()) for p in pics], lo, at)
        if not bad:
            notes.append(f"frame {at}: a picture (disc frame {lost}) is missing from every capture, but no finished "
                         "frame shows it")
            continue
        a, b = bad[0], bad[-1]
        why = ""
        if any(n in taken for n in range(a, b + 1)):
            continue                                        # the person has decided about these frames
        if b - a + 1 > MAX_RUN:
            why = f"{b - a + 1} frames in a row"
        elif a - 1 < lo or b + 1 > hi:
            why = "there is no good frame on one side"
        elif float(pr.desc48(pics[a - 1 - lo]) @ pr.desc48(pics[b + 1 - lo])) < mf.MIN_NEIGHBOUR_NCC:
            why = "it is at a cut"
        if why:
            notes.append(f"frames {a}..{b}: missing from every capture and not filled ({why}); choose a fix in the "
                         "final review")
            continue
        fixes.append(mf.Fix(a, b, mf.INTERPOLATE, note=NOTE))
        taken.update(range(a - 1, b + 2))
        done.update(range(a, b + 1))
    return fixes, notes

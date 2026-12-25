"""``programme-start``: where a disc's program starts, chosen by the person (owner, 2026-12-10).

Only for a project that is not Star Trek and has no DVD (ADR 0015 phase 1): there is no DVD alignment and no opening
pack to find the start, and the Star Trek fade-up rule (``media.trim.no_dvd_programme_start``) is a prior from 12 DS9
episodes. Owner: "Offer a thumbnail for each second of material from the first two minutes of material (so, 120)
for the user to pick a starting point. Also offer here, 'Include everything' so they don't need to review if they
don't want to."

* Without a choice, the step writes ``THUMBS`` thumbnails, one per second of the master's first two minutes (the
  first master frame at or after each whole second), with an index, and stops: "choose where the program starts".
* The choice comes as the step's parameter ``start``: ``"all"`` (keep everything from the first frame) or a whole
  second 0–119. It is recorded in ``video.programme_start`` and in ``CHOICE_FILE``, which ``video-trim`` reads as an
  input, so changing the choice makes the trim out of date by itself.
* Star Trek without a DVD (owner 2026-12-10, DS9 S04E15): the step first tries the route's own rule (the DVD opening
  pack, then the fade-up from black, ``stages.trim.automatic_start``). When that finds the start the step passes and
  nothing is asked; when it does not (no pack for the episode and no fade-up between 30 and 90 s) the thumbnails are
  made and the person chooses, as for any other disc. A choice recorded for a Star Trek episode wins over the rule.
* Run again with no parameter once a choice is recorded, the step passes with that choice. A choice carries when it
  was made (``chosen_utc``): an older job resumed later never puts back a choice that a newer one replaced.
"""
from __future__ import annotations

import io
import math
from fractions import Fraction
from pathlib import Path

from fstk.core.errors import ArtifactError, GateError
from fstk.core.fsio import atomic_write_bytes, atomic_write_json, read_json
from fstk.core.timeutil import utc_now_iso

from .base import SKIPPED_BY, ArtifactExists, Stage, StepOutput, StepPlan, ValueSet, register, skips_reviews

FPS_NUM, FPS_DEN = 30000, 1001
THUMBS = 120                     # one per second of the first two minutes
THUMB_W, THUMB_H = 192, 144      # 4:3, as the disc is shown
CHOICE_FILE = "programme-start-choice.json"
THUMB_DIR = "programme-start"
INDEX = "index.json"
TREK = ("DS9", "VOY", "TNG")


def needs_choice(episode, manifest) -> bool:
    """The project's start is the person's choice: not Star Trek (ADR 0015) and no DVD reference."""
    return episode.series not in TREK and manifest.get("mode.dvd_reference_available") is False


def offers_choice(episode, manifest) -> bool:
    """The programme-start step is in the delivery: any project without a DVD reference. Not Star Trek it always
    asks (``needs_choice``); Star Trek asks only when its own rule finds no start."""
    return manifest.get("mode.dvd_reference_available") is False


def second_frame(second: int, master: Fraction = Fraction(FPS_NUM, FPS_DEN)) -> int:
    """The first master frame at or after ``second`` (29.97 frames a second; 25 for PAL, ADR 0016)."""
    return math.ceil(second * master)


def choice_frame(start, master: Fraction = Fraction(FPS_NUM, FPS_DEN)) -> int:
    return 0 if start in ("all", "auto") else second_frame(int(start), master)


def _master(d: dict) -> Fraction:
    return Fraction(d.get("master_rate") or f"{FPS_NUM}/{FPS_DEN}")


def parse_start(value) -> str | int:
    if value in ("all", "everything"):
        return "all"
    if value in ("auto", "black"):
        # a later side of a film on several sides (ADR 0017): join at its first picture, black or blank cut away
        return "auto"
    try:
        s = int(value)
    except (TypeError, ValueError):
        raise GateError(f"start must be 'all', 'auto' or a whole second 0–{THUMBS - 1}, got {value!r}") from None
    if not 0 <= s < THUMBS or str(value).strip() not in (str(s), f"{s}.0"):
        raise GateError(f"start must be 'all' or a whole second 0–{THUMBS - 1}, got {value!r}")
    return s


def describe(choice: dict) -> str:
    if not choice:
        return "not chosen"
    if choice.get("start") == "all":
        return "everything from the first frame"
    if choice.get("start") == "auto":
        return "the first picture (black or blank at the side change cut away)"
    return f"{int(choice['start'])} s (master frame {int(choice['master_frame'])})"


@register
class ProgrammeStart(Stage):
    id = "programme-start"
    tools = ("ffmpeg",)
    title = "Where the program starts"
    description = ("No DVD: 120 thumbnails, one per second of the first two minutes, for the person to pick where the "
                   "program starts, or 'Include everything'. Star Trek asks only when the opening pack and the "
                   "fade-up rule find no start.")
    requires = (ArtifactExists("stack_master"), ValueSet("stack.frames"))
    writes = ("video.programme_start",)
    review = "programme-start"
    review_when = "no-DVD start is not found automatically"

    def must_be_reviewed(self, outputs):
        """Held before reviews were skipped: there is no start on record to go on with."""
        return None if any(p.name == CHOICE_FILE for p in outputs) else "choose where the program starts"
    resource = "compute"

    def plan(self, ctx, params):
        m = ctx.manifest
        from fstk.media.rates import project_rates

        rates = project_rates(m)
        start = parse_start(params["start"]) if params.get("start") not in (None, "") else None
        reports, thumbs = ctx.root("reports"), ctx.root("evidence") / THUMB_DIR
        master = ctx.artifact_path("stack_master", m)
        recorded = m.get("video.programme_start")
        choice_file = reports / CHOICE_FILE
        thumb_index = thumbs / INDEX
        when = str(params.get("chosen_utc") or "")
        if start is not None and recorded and choice_file.is_file() and \
                str(recorded.get("chosen_utc") or "") > when:
            start = None                         # a newer choice is on record: this job's own is out of date
        if start is None and recorded and choice_file.is_file():
            summary = f"keep the chosen start: {describe(recorded)}"
        elif start is None:
            summary = f"make {THUMBS} thumbnails of the first two minutes for you to choose where the program starts"
        else:
            summary = (f"record the program start: "
                       f"{describe({'start': start, 'master_frame': choice_frame(start, rates.master)})}")
        return StepPlan(self.id, params, inputs=[master], outputs=[choice_file] if start is not None or recorded else [],
                        optional_outputs=[thumb_index, choice_file] if start is None and not recorded else
                        [thumb_index] if start is None else [],
                        input_scope={str(master): "head-tail"}, summary=summary,
                        data={"start": start, "chosen_utc": when, "master": str(master), "choice_file": str(choice_file),
                              "thumbs": str(thumbs), "thumb_index": str(thumb_index),
                              "frames": int(m.require("stack.frames")),
                              "master_rate": rates.master_text,
                              "automatic_first": not needs_choice(ctx.episode, m)})

    def run(self, ctx, plan):
        d, m = plan.data, ctx.manifest
        if d["start"] is None:
            recorded = m.get("video.programme_start")
            if recorded and Path(d["choice_file"]).is_file():
                out = StepOutput()
                out.notes.append(f"program start already chosen: {describe(recorded)}")
                if not (Path(d["thumbs"]) / INDEX).is_file():
                    # chosen without the pictures (Include everything from the banner): make them, so the choice
                    # can be changed from Episode › Program start…
                    self.thumbnails(ctx, d)
                out.needs_review = False
                return out
            why = ""
            if d.get("automatic_first"):
                # Star Trek without a DVD: the opening pack or the fade-up rule; ask only when neither finds it
                from .trim import automatic_start

                try:
                    start, _flat, notes = automatic_start(ctx, Path(d["master"]))
                except GateError as exc:
                    why = f"{exc}; "
                else:
                    out = StepOutput()
                    out.notes += [f"program start found by the Star Trek rule at master frame {start}", *notes,
                                  "to choose another start: Episode › Program start…"]
                    out.needs_review = False
                    return out
            summary = (f"{why}choose where the program starts: pick one of the 120 thumbnails of the first two "
                       "minutes, or Include everything (Episode › Program start…)")
            self.thumbnails(ctx, d, review_summary=summary)
            if not skips_reviews(ctx.profile):
                out = StepOutput(report=Path(d["thumb_index"]))
                out.notes.append(summary)
                # A missing start is an interactive choice, not a failed gate. Keep it as a pending review so it
                # appears in Reviews and the downstream delivery waits for the selected thumbnail.
                return out
            # nobody is asked: lose nothing (a later side of a film: cut only black at the side change). The pictures
            # are made, so another start can be chosen afterwards
            from fstk.workspace.sides import starts_at_a_side_change

            d = {**d, "start": "auto" if starts_at_a_side_change(m) else "all", "by": SKIPPED_BY}
        start = d["start"]
        frame = choice_frame(start, _master(d))
        if frame >= d["frames"]:
            raise GateError(f"the master has {d['frames']} frames; second {start} (frame {frame}) is past its end")
        now = utc_now_iso()
        choice = {"schema": "fstk-programme-start-v1", "start": start, "master_frame": frame,
                  "seconds": 0.0 if start in ("all", "auto") else float(start), "by": d.get("by") or ctx.actor,
                  "chosen_utc": d.get("chosen_utc") or now, "utc": now}
        atomic_write_json(d["choice_file"], choice)
        out = StepOutput(report=Path(d["choice_file"]))
        out.needs_review = False            # the selected start is the decision, not a binary approval
        out.measure("video.programme_start",
                    {k: choice[k] for k in ("start", "master_frame", "seconds", "by", "chosen_utc")},
                    note=f"chosen by {choice['by']}: {describe(choice)}")
        out.notes.append(f"program start: {describe(choice)}")
        return out

    def thumbnails(self, ctx, d, *, review_summary: str | None = None) -> dict:
        """One thumbnail per second of the master's first two minutes, and their index."""
        from PIL import Image

        folder = Path(d["thumbs"])
        folder.mkdir(parents=True, exist_ok=True)
        rate = _master(d)
        seconds = [s for s in range(THUMBS) if second_frame(s, rate) < d["frames"]]
        frames = {s: second_frame(s, rate) for s in seconds}
        ctx.report(0.05, f"making {len(seconds)} thumbnails of the first two minutes")
        got = ctx.tool("ffmpeg").frames_by_index(d["master"], list(frames.values()), THUMB_W, THUMB_H,
                                                  cancel=ctx.cancel, frame_count=d["frames"])
        rows = []
        for s in seconds:
            pic = got.get(frames[s])
            if pic is None:
                raise ArtifactError(f"thumbnail at {s} s (master frame {frames[s]}) was not decoded")
            name = f"s{s:03d}.jpg"
            buf = io.BytesIO()
            Image.fromarray(pic).save(buf, "JPEG", quality=85)
            atomic_write_bytes(folder / name, buf.getvalue())
            rows.append({"second": s, "master_frame": frames[s], "file": name})
        index = {"schema": "fstk-programme-start-thumbs-v1", "episode": str(ctx.episode), "created_utc": utc_now_iso(),
                 "master": Path(d["master"]).name, "frames": d["frames"], "width": THUMB_W, "height": THUMB_H,
                 "thumbs": rows}
        if review_summary:
            index["review_summary"] = review_summary
        atomic_write_json(folder / INDEX, index)
        ctx.report(1.0, f"{len(rows)} thumbnails ready: choose where the program starts")
        return index

    def verify(self, ctx, plan, output):
        if plan.data["start"] is None:
            return []
        doc = read_json(plan.data["choice_file"])
        return [] if doc.get("start") == plan.data["start"] else ["the recorded choice is not the one made"]

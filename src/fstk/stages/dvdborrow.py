"""Borrowing DVD frames for operator frame fixes (``frame-fixes``) and the quality pass's DVD comparisons.

The DVD window around a delivered frame's aligned position is decoded through the same field matching the DVD
needs (TFM) and handed to ``media.frame_replace.borrow_dvd_frame``. (Formerly part of the PAD
stages, removed by ADR 0004.)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from fstk.core.fsio import atomic_write_bytes
from fstk.media import frame_replace as fr

DVD_WINDOW = 20   # DVD grid frames either side of the aligned position
WIDE_WINDOW = 75  # the second try
PICK_ROOM = 5
SAME = 0.15       # mean difference of a picture that is shown twice
FAR = 150         # grid frames beyond an accepted act where its last offset is still a good guess


def dvd_window_script(dvd: Path, first: int, last: int, *, every: bool = False) -> str:
    """Progressive 23.976 window of the DVD between grid frames ``first``..``last``. ``every``: all its 29.97 whole pictures a
    second, the repeated ones too: in a short window the wrong one can be taken out, above all at a cut.

    Grid frames are the alignment's: the DVD decoded at 30000/1001 with its pulldown flags honored (FFmpeg,
    ``gray_thumbnails``). BestSource returns *coded* frames unless ``rff=True``; on a soft-telecined DVD that is
    ~4 frames per 5 (S01E20: the quality windows asked for frame 77954 of a clip that ended before it, and every
    earlier window showed the wrong moment). With ``rff=True`` frame n is the same 1/29.97 s as grid frame n."""
    return "\n".join([
        "import vapoursynth as vs", "core = vs.core",
        f"src = core.bs.VideoSource({str(dvd)!r}, rff=True)",
        f"src = core.std.Trim(src, {int(first)}, min({int(last)}, src.num_frames - 1))",
        "src = core.std.SetFrameProps(src, _FieldBased=2)",
        "fm = core.tivtc.TFM(src, order=-1, PP=0, chroma=1, slow=2)",
        "out = fm" if every else "out = core.tivtc.TDecimate(fm, mode=1, cycle=5, cycleR=1, chroma=1)",
        "out.set_output()", ""])


def ld_to_master_frame(out_frame: int, *, head_trim: int, pad: int) -> int:
    """Inverse of the v38 mapping ``(master − pad)*4//5 − head`` (nearest source frame of the cadence);
    ``pad`` is the selected capture's lead-in from the Orc alignment map (``audio.pad_frames``)."""
    return (out_frame + head_trim) * 5 // 4 + pad


def dvd_place(m, frame: int, *, head: int, pad: int) -> tuple[int, int]:
    """(the DVD's grid frame at the same moment as this delivered frame, how many frames that is beyond the nearest stretch
    that was lined up). Between two stretches (at a fade, or where one was not accepted) the nearest one's offset is used."""
    master = ld_to_master_frame(frame, head_trim=head, pad=pad)
    acts = m.require("video.dvd_alignment")["acts"]
    if not acts:
        return master, master
    act = min(acts, key=lambda a: max(a["start_frame"] - master, master - a["end_frame"], 0))
    return (max(0, round(master + float(np.interp(master, act["knots"], act["values"])))),
            max(act["start_frame"] - master, master - act["end_frame"], 0))


def dvd_frames(ctx, work: Path, start: int, end: int, *, pix_fmt: str = "rgb48le", cancel=None) -> np.ndarray:
    """The DVD's whole pictures from grid frame ``start`` to ``end`` (or its last one)."""
    work.mkdir(parents=True, exist_ok=True)
    win = work / f"dvd-window-{start}-{end}.vpy"
    atomic_write_bytes(win, dvd_window_script(ctx.artifact_path("dvd", ctx.manifest), start, end, every=True).encode())
    vs = ctx.tool("vapoursynth")
    info = vs.info(win)
    return vs.frames(win, 0, info["frames"] - 1, width=int(info["width"]), height=int(info["height"]), pix_fmt=pix_fmt, cancel=cancel)


def dvd_borrow(ctx, work: Path, first: int, last: int, ld: dict[int, np.ndarray], *, head: int, pad: int,
               origin: tuple[int, int] = (0, 0), pick: int | None = None, cancel=None):
    """DVD frames standing in for delivered frames ``first``..``last``, laid on the LD raster and matched in color →
    (Borrowed | None, reason). ``ld``: those frames and some on either side; ``origin``: columns and rows cut off them.
    ``pick``: the DVD's grid frame a person chose for ``first``: that one, whatever it looks like."""
    if pick is not None:
        start = max(0, pick - PICK_ROOM)                 # the fields around it are needed to put it together
        window = dvd_frames(ctx, work, start, pick + PICK_ROOM, cancel=cancel)
        if pick - start >= len(window):
            return None, "the DVD ends before the frame that was picked"
        return fr.lay_dvd_frame(ld, first, window[pick - start], origin=origin), ""
    centre, beyond = dvd_place(ctx.manifest, first, head=head, pad=pad)
    if beyond > FAR:
        return None, "the DVD is not lined up with the LaserDisc there"
    got, why = None, ""
    for reach in (DVD_WINDOW, WIDE_WINDOW):              # the lining up can be a second off
        window = dvd_frames(ctx, work, max(0, centre - reach), centre + reach + (last - first + 1) * 5 // 4, cancel=cancel)
        got, why = fr.borrow_dvd_frame(ld, first, last, window, origin=origin)
        if got is not None:
            break
    return got, why


def dvd_strip(ctx, work: Path, centre: int, reach: int, *, cancel=None) -> dict[int, np.ndarray]:
    """The DVD's pictures around grid frame ``centre`` for a person to pick from, by grid frame, 8 bits. The ones a player
    shows twice are there once."""
    start = max(0, centre - reach)
    out: dict[int, np.ndarray] = {}
    before = None
    for i, img in enumerate(dvd_frames(ctx, work, start, centre + reach, pix_fmt="rgb24", cancel=cancel)):
        small = img[::4, ::4].astype(np.int16)
        if before is None or np.abs(small - before).mean() > SAME:
            out[start + i] = img
        before = small
    return out

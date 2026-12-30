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


def dvd_borrow(ctx, work: Path, first: int, last: int, ld: dict[int, np.ndarray], *, head: int, pad: int,
               origin: tuple[int, int] = (0, 0), cancel=None):
    """DVD frames standing in for delivered frames ``first``..``last``, laid on the LD raster and matched in color →
    (Borrowed | None, reason). ``ld``: those frames and some on either side; ``origin``: columns and rows cut off them."""
    m = ctx.manifest
    rec = m.require("video.dvd_alignment")
    master = ld_to_master_frame(first, head_trim=head, pad=pad)
    # the nearest act: between two (at a fade, or where one was not accepted) the pictures themselves tell
    act = min(rec["acts"], key=lambda a: max(a["start_frame"] - master, master - a["end_frame"], 0), default=None)
    if act is None or max(act["start_frame"] - master, master - act["end_frame"], 0) > FAR:
        return None, "the DVD is not lined up with the LaserDisc there"
    centre = round(master + float(np.interp(master, act["knots"], act["values"])))
    work.mkdir(parents=True, exist_ok=True)
    win = work / f"dvd-window-{first}.vpy"
    start, end = max(0, centre - DVD_WINDOW), centre + DVD_WINDOW + (last - first + 1) * 5 // 4
    atomic_write_bytes(win, dvd_window_script(ctx.artifact_path("dvd", m), start, end, every=True).encode())
    vs = ctx.tool("vapoursynth")
    info = vs.info(win)
    frames = vs.frames(win, 0, info["frames"] - 1, width=int(info["width"]), height=int(info["height"]), cancel=cancel)
    return fr.borrow_dvd_frame(ld, first, last, frames, origin=origin)

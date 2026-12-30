"""Frames of the finished file for a person to judge: the flagged ones between the frames around them, and how a flagged
frame would look with a fix, tried on the finished file's own frames. For looking at only; nothing is made from these.
"""
from __future__ import annotations

import json
import re
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from fstk.core.errors import ToolError
from fstk.core.fsio import atomic_write_json
from fstk.media import manual_fix as mf
from fstk.tools import process

AROUND = 2                   # frames shown on either side of the flagged ones
MOST_BETWEEN = 3             # frames of a wide range that are shown: both ends and the middle
READ_TIMEOUT_S = 90.0        # a finished file may be on a slow network drive
NEAR = 4                     # a frame's picture takes in repairs this many frames away at most (the color cleanup looks at two)
READY = "look"               # folder of pictures made ready for a look
MOST_READY = 400             # frames of them, about 250 MB
AT_ONCE = 100                # frames read in one go: 110 MB
SPOT_SHARE = 0.25            # marked spots that together span more of the picture than this are not one spot


def ppm_frames(data: bytes) -> list[np.ndarray]:
    """The pictures of an FFmpeg ``ppm`` stream, (h, w, 3) 8-bit RGB each."""
    out, at = [], 0
    while at < len(data):
        head = re.compile(rb"P6\s+(\d+)\s+(\d+)\s+255\s").match(data, at)
        if head is None:
            raise ToolError("FFmpeg gave something that is not a picture")
        w, h = int(head[1]), int(head[2])
        a, b = head.end(), head.end() + w * h * 3
        if b > len(data):
            raise ToolError("FFmpeg's last picture is cut short")
        out.append(np.frombuffer(data, np.uint8, w * h * 3, a).reshape(h, w, 3))
        at = b
    return out


def script_for(text: str, wanted: list[int] | None) -> str:
    """A finishing script cut down for looking: it gives only the frames ``wanted``, one after the other, and sets up only
    the dropout repairs near them. ``None``: all its frames, without repairs, to ask how many and how large they are.

    An episode has up to 17,000 repairs (S01E01), each a few filters: setting all of them up took longer than anything else,
    for every place that was looked at (owner, 2026-12-30: "The frame image load times are problematic")."""
    from fstk.media.remake import _value

    near = {n + k for n in wanted or () for k in range(-NEAR, NEAR + 1)}
    repairs = _value(text, "DROPOUT_FIXES")
    if repairs is not None:
        few = [tuple(r) for r in repairs if r[0] in near]
        text = "\n".join(f"DROPOUT_FIXES = {few!r}" if line.startswith("DROPOUT_FIXES = ") else line for line in text.split("\n"))
    if wanted is None:
        return text
    parts = ", ".join(f"_look[{a}:{a + n}]" for a, n in runs(wanted))
    return text.rstrip("\n") + ("\n# only the frames somebody looks at\n_look = vs.get_output(0)\n_look = getattr(_look, 'clip', _look)\n"
                                f"vs.core.std.Splice([{parts}]).set_output()\n")


def read_wanted(vs, script: Path, wanted: list[int], size: tuple[int, int], cancel=None) -> dict[int, np.ndarray]:
    """These frames of a finishing script (sorted, all of them inside it), each as it is in the whole picture."""
    with tempfile.TemporaryDirectory(prefix="fstk-look-") as tmp:
        few = Path(tmp) / "look.vpy"
        few.write_text(script_for(Path(script).read_text(encoding="utf-8"), wanted), encoding="utf-8")
        got = vs.frames(few, 0, len(wanted) - 1, width=size[0], height=size[1], pix_fmt="rgb24", cancel=cancel)
        return dict(zip(wanted, got, strict=True))


def size_of(vs, script: Path) -> tuple[int, int, int]:
    """(width, height, frames) of a finishing script's picture."""
    with tempfile.TemporaryDirectory(prefix="fstk-look-") as tmp:
        few = Path(tmp) / "look.vpy"
        few.write_text(script_for(Path(script).read_text(encoding="utf-8"), None), encoding="utf-8")
        info = vs.info(few)
        return int(info["width"]), int(info["height"]), int(info["frames"])


def ready_folder(work: Path, script: Path) -> Path:
    """Where the pictures of the frames that wait for a look are kept, made when the script was."""
    return Path(work) / READY / Path(script).stem


def make_ready(vs, script: Path, work: Path, places: list[tuple[int, int]], cancel=None) -> int:
    """Writes the pictures a look at these places (first, last) shows, so that it opens at once also while the encode keeps
    the computer busy. Those of earlier scripts go. Returns how many frames there are."""
    from PIL import Image

    folder = ready_folder(work, script)
    shutil.rmtree(folder.parent, ignore_errors=True)
    w, h, total = size_of(vs, script)
    wanted: dict[int, None] = {}
    for first, last in places:
        wanted.update(dict.fromkeys(shown(first, last, total)))
        if len(wanted) >= MOST_READY:                    # the plainest come first; the rest is read when it is looked at
            break
    numbers = sorted(wanted)
    folder.mkdir(parents=True, exist_ok=True)

    def save(n: int, img: np.ndarray) -> None:
        part = folder / f"{n}.partial"
        Image.fromarray(np.ascontiguousarray(img)).save(part, format="PNG", compress_level=1)
        part.replace(folder / f"{n}.png")

    with ThreadPoolExecutor(4, thread_name_prefix="look") as pool:
        for i in range(0, len(numbers), AT_ONCE):
            got = read_wanted(vs, script, numbers[i:i + AT_ONCE], (w, h), cancel)
            list(pool.map(save, got, got.values()))
    atomic_write_json(folder / "size.json", {"width": w, "height": h, "frames": total})
    return len(numbers)


class ScriptFrames:
    """Reads frames of a finishing script, for a look at the picture before it is encoded: from the pictures made ready with
    it (``work``: the episode's working folder), and the others from the script itself."""

    def __init__(self, vs, work: Path | None = None):
        self.vs, self.work, self._size = vs, work, {}

    def _ready(self, script: Path, n: int) -> np.ndarray | None:
        from PIL import Image

        if self.work is None:
            return None
        try:
            with Image.open(ready_folder(self.work, script) / f"{n}.png") as im:
                return np.asarray(im.convert("RGB"))
        except (OSError, SyntaxError):                   # not there, or cut short
            return None

    def size(self, script: Path) -> tuple[int, int, int]:
        if script not in self._size:
            try:
                doc = json.loads((ready_folder(self.work, script) / "size.json").read_text(encoding="utf-8"))
                self._size[script] = int(doc["width"]), int(doc["height"]), int(doc["frames"])
            except (OSError, ValueError, KeyError, TypeError):
                self._size[script] = size_of(self.vs, script)
        return self._size[script]

    def frames(self, script: Path, first: int, count: int, cancel=None) -> list[np.ndarray]:
        script = Path(script)
        if not script.is_file():
            raise ToolError(f"the picture cannot be reached from this computer: {script}")
        w, h, total = self.size(script)
        numbers = range(max(0, first), min(first + count, total))
        got = {n: img for n in numbers if (img := self._ready(script, n)) is not None}
        if missing := [n for n in numbers if n not in got]:
            got |= read_wanted(self.vs, script, missing, (w, h), cancel)
        return [got[n] for n in numbers]


def grab(ffmpeg: str | ScriptFrames, video: Path, first: int, count: int, fps: float, *, cancel=None) -> list[np.ndarray]:
    """``count`` frames of the file from frame ``first`` on (fewer at its end).

    The sound of a finished file starts 23 ms before its picture, half a frame. Two things follow (S01E17, 2026-12-29):
    ``-ss`` counts from the start of the file, which the sound sets, so an older FFmpeg gave every frame one too early:
    ``-seek_timestamp`` goes by the picture's own times. And FFmpeg 9 filled the gap by giving one frame twice, so the owner
    saw a damaged frame under two numbers: ``passthrough`` gives each frame once."""
    if isinstance(ffmpeg, ScriptFrames):
        return ffmpeg.frames(video, first, count, cancel)
    if not Path(video).is_file():
        raise ToolError(f"the finished file cannot be reached from this computer: {video}")
    res = process.run([ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-seek_timestamp", "1", "-ss",
                       f"{max(0.0, (first - 0.5) / fps):.6f}", "-i", str(video), "-map", "0:v:0", "-fps_mode", "passthrough", "-frames:v", str(count), "-c:v", "ppm", "-pix_fmt", "rgb24",
                       "-f", "image2pipe", "-"], capture_stdout=True, timeout=READ_TIMEOUT_S, cancel=cancel)
    if res.returncode != 0 or not res.stdout:
        raise ToolError(f"the frames could not be read from the finished file: {res.describe()}")
    return ppm_frames(res.stdout)


def shown(first: int, last: int, frames: int) -> list[int]:
    """The frames to show for a range: ``AROUND`` on either side, and all of a short range or its ends and middle."""
    inside = list(range(first, last + 1)) if last - first < MOST_BETWEEN else sorted({first, (first + last) // 2, last})
    around = [*range(first - AROUND, first), *inside, *range(last + 1, last + 1 + AROUND)]
    return [n for n in around if 0 <= n < frames]


def runs(numbers: list[int]) -> list[tuple[int, int]]:
    """Frames that follow each other, as (first, count): each is read in one go."""
    out: list[tuple[int, int]] = []
    for n in numbers:
        if out and n == out[-1][0] + out[-1][1]:
            out[-1] = (out[-1][0], out[-1][1] + 1)
        else:
            out.append((n, 1))
    return out


def spot(rects: list[tuple[int, int, int, int]], width: int, height: int) -> tuple[int, int, int, int] | None:
    """One even rectangle with a little room around every marked spot, or None when they are all over the picture."""
    if not rects:
        return None
    x0, y0 = min(r[0] for r in rects) - 2, min(r[1] for r in rects) - 2
    x1, y1 = max(r[0] + r[2] for r in rects) + 2, max(r[1] + r[3] for r in rects) + 2
    x0, y0 = max(0, x0) // 2 * 2, max(0, y0) // 2 * 2
    x1, y1 = min(width // 2 * 2, -(-x1 // 2) * 2), min(height // 2 * 2, -(-y1 // 2) * 2)
    if x1 <= x0 or y1 <= y0 or (x1 - x0) * (y1 - y0) > SPOT_SHARE * width * height:
        return None
    return x0, y0, x1 - x0, y1 - y0


class NotPossible(ToolError):
    """This frame cannot be made this way, whatever is tried again."""


def with_fix(pictures: dict[int, np.ndarray], fix: dict, crop: tuple[int, int], dvd=None) -> tuple[dict[int, np.ndarray], str]:
    """The fixed frames as they would look, tried on the finished file's frames, and what made them. ``crop``: columns and
    rows cut from the left and top of the full picture, which a fix's rectangle is counted in. ``dvd``: (first, last,
    pictures, crop, picked DVD frame or None) → the DVD's frames for that place, or why not (``Services.dvd_finder``)."""
    f = mf.Fix.from_dict(fix)
    before, after = pictures.get(f.first - 1), pictures.get(f.last + 1)
    if f.action == mf.LD_PATCH and f.rect is not None:
        source = before if f.src == -1 else after
        if source is None:
            raise ToolError("there is no frame there to copy from")
        x, y = f.rect[0] - crop[0], f.rect[1] - crop[1]
        ys, xs = slice(max(0, y), max(0, y + f.rect[3])), slice(max(0, x), max(0, x + f.rect[2]))
        out = {}
        for n in range(f.first, f.last + 1):
            if n in pictures:
                out[n] = pictures[n].copy()
                out[n][ys, xs] = source[ys, xs]
        return out, "copied from the frame " + ("before" if f.src == -1 else "after")
    if f.action == mf.DVD and dvd is not None and f.length <= MOST_BETWEEN:
        got, why = dvd(f.first, f.last, pictures, crop, f.dvd_frame)
        if got is None:
            raise NotPossible(why)
        out = {f.first + i: (img >> 8).astype(np.uint8) for i, img in enumerate(got.images)}
        if f.rect is not None:
            x, y = max(0, f.rect[0] - crop[0]), max(0, f.rect[1] - crop[1])
            for n, img in out.items():
                whole = pictures[n].copy()
                part = slice(y, max(0, f.rect[1] - crop[1] + f.rect[3])), slice(x, max(0, f.rect[0] - crop[0] + f.rect[2]))
                whole[part] = img[part]
                out[n] = whole
        return out, ("the DVD frame you picked" if f.dvd_frame is not None else "taken from the DVD") + ", its colors matched to the LaserDisc's"
    if f.action != mf.INTERPOLATE:
        return {}, ""
    from fstk.media import frame_replace, rife

    if before is None or after is None:
        raise ToolError("there is no frame on one side to redraw it from")
    if f.length > mf.MAX_INTERPOLATE:
        raise ToolError(f"at most {mf.MAX_INTERPOLATE} frames in a row can be redrawn")
    if not frame_replace.same_shot(pictures, f.first, f.last):
        raise NotPossible("it is at a cut, and the frames on either side are from different shots")
    with tempfile.TemporaryDirectory(prefix="fstk-look-") as work:
        drawn = rife.between(before.astype(np.uint16) * 257, after.astype(np.uint16) * 257, f.length, work=Path(work))
    return {f.first + i: (img >> 8).astype(np.uint8) for i, img in enumerate(drawn)}, f"redrawn by {rife.NAME}"


def likeliest(dvd: dict[int, np.ndarray], own: np.ndarray, crop: tuple[int, int]) -> int | None:
    """The DVD's picture most like this frame, to start from when a person picks one; None when none is much like it."""
    from fstk.media import frame_replace as fr

    if not dvd:
        return None
    h, w = own.shape[:2]
    dh, dw = next(iter(dvd.values())).shape[:2]
    mine = fr.fine(own, (w, h))
    best, at = max((float(fr.fine(f, (w, h), place) @ mine), k) for place in fr.usual_places((w, h), (dw, dh), crop) for k, f in dvd.items())
    return at if best >= fr.MIN_POST_NCC else None


def plainly(reason: str) -> str:
    """Why a moment is in the list, in words for someone who has not read the check's code."""
    if reason.startswith("likely disc dropout"):
        return ("A short streak on single lines that is in no frame around it: that is what a disc dropout looks like. The app "
                "could not repair it by itself. Leave it if you cannot see it in the pictures.")
    if reason.startswith("one-frame defect left as captured"):
        start = "A small spot in this frame differs from the frames before and after it. "
        if "grain" in reason:
            return start + "The app did not repair it by itself: the grain of the frames next to it does not match."
        return start + "The app did not repair it by itself: too little clean picture around it to compare with."
    if "silence no capture could fill" in reason or reason.startswith("audio "):
        return f"This one is about the sound: {reason}. Play the moment to hear it; there may be nothing to see."
    return reason

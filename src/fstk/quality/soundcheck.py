"""Look through finished files for a 5.1 that is silent where the LaserDisc's own sound is not (read only).

Made for files finished before CP311, when a DVD that could not be read to the end left silence in the 5.1 without a
word. One pass per file: both tracks are decoded small (mono, 8 kHz) and compared (``fstk.media.silence``).
"""
from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from fstk.core.errors import FstkError, WorkflowError
from fstk.media.retime_chart import clock
from fstk.media.silence import silent_stretches
from fstk.tools import process

RATE = 8000
OK, SILENT, NO_51, FAILED = "ok", "silent", "no 5.1", "failed"
#: "Deep Space 9 - S03E17 - Visionary - LD-r3.mkv", "Title (1994) - LD.mkv"
FINISHED = re.compile(r" - LD(-r\d+)?\.mkv$", re.IGNORECASE)


@dataclass
class SoundCheck:
    path: Path
    status: str
    detail: str = ""
    stretches: list[tuple[float, float]] = field(default_factory=list)

    def text(self) -> str:
        if self.status == SILENT:
            return "The 5.1 is silent where the LaserDisc has sound: " + ", ".join(
                f"{clock(a)} to {clock(b)}" for a, b in self.stretches)
        return {OK: "The 5.1 has sound wherever the LaserDisc has.", NO_51: "No 5.1 from a DVD in this file.",
                FAILED: f"Could not be checked: {self.detail}"}[self.status]


def finished_files(folders: list[Path], *, depth: int = 4) -> list[Path]:
    """The finished files in ``folders`` and up to ``depth`` folders below, by the names the app gives them. Folders that
    cannot be read are passed over."""
    found: dict[str, Path] = {}
    todo = [(Path(f), 0) for f in folders]
    while todo:
        folder, level = todo.pop()
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for p in entries:
            try:
                if p.is_dir() and not p.is_symlink():
                    if level < depth and not p.name.startswith((".", "$")):
                        todo.append((p, level + 1))
                elif FINISHED.search(p.name):
                    found[str(p.resolve())] = p
            except OSError:
                continue
    return sorted(found.values(), key=lambda p: p.name.casefold())


def check_file(ff, path: Path, *, cancel=None) -> SoundCheck:
    """Compare the 5.1 of one finished file with its LaserDisc stereo."""
    try:
        audio = ff.probe(path).of_type("audio")
        channels = [int(s.raw.get("channels") or 0) for s in audio]
        if 2 not in channels or 6 not in channels:
            return SoundCheck(path, NO_51)
        with tempfile.TemporaryDirectory(prefix="fstk-sound-") as tmp:
            outs = {n: Path(tmp) / f"{n}.pcm" for n in ("ld", "surround")}
            args = [ff.ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(path)]
            for name, index in (("ld", channels.index(2)), ("surround", channels.index(6))):
                args += ["-map", f"0:a:{index}", "-ac", "1", "-ar", str(RATE), "-f", "s16le", str(outs[name])]
            res = process.run(args, cancel=cancel)
            if res.cancelled:
                raise WorkflowError("canceled by operator")
            if res.returncode != 0:
                return SoundCheck(path, FAILED, res.describe().splitlines()[-1][:200])
            ld, surround = (np.fromfile(outs[n], "<i2") for n in ("ld", "surround"))
    except WorkflowError:
        raise
    except (FstkError, OSError, ValueError) as exc:
        return SoundCheck(path, FAILED, str(exc)[:200])
    if not len(ld):
        return SoundCheck(path, FAILED, "its LaserDisc sound is empty")
    silent = silent_stretches(ld, surround, RATE)
    return SoundCheck(path, SILENT if silent else OK, stretches=silent)

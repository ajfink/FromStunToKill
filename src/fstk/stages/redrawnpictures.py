"""Pictures of every frame a fix replaced, as captured and as redrawn, for the review window's "Redrawn frames" tab.

Small JPEGs beside the reports, so they travel with a hand-off and stay when working files are deleted. They are for
looking at only: nothing is made from them, and an episode is never held up by them.
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from fstk.core.errors import FstkError
from fstk.media import manual_fix as mf

LOG = logging.getLogger("fstk.redrawn_pictures")
MOST = 48                    # frames of one range that are kept; of a longer range, this many spread over it
AT_ONCE = 24                 # frames read in one go (a 16-bit frame is about 2 MB, two chains)
QUALITY = 92


def picks(first: int, last: int, most: int = MOST) -> list[int]:
    """The replaced frames to keep: all of a short range, else evenly spread with both ends."""
    n = last - first + 1
    if n <= most:
        return list(range(first, last + 1))
    return sorted({first + round(i * (n - 1) / (most - 1)) for i in range(most)})


def _save(img: np.ndarray, out: Path) -> str:
    from PIL import Image

    a = np.asarray(img)
    Image.fromarray((a >> 8).astype(np.uint8) if a.dtype == np.uint16 else a).save(out, "JPEG", quality=QUALITY,
                                                                                    subsampling=0)
    return f"{out.parent.name}/{out.name}"


def keep(ctx, before: Path, after: Path, fixes: list[mf.Fix], details: list[dict], folder: Path, *, w: int, h: int
         ) -> str | None:
    """Save the pictures and name them in ``details`` (relative to the reports folder): each kept frame as captured and
    as redrawn, and the real frame on either side. Returns why some are missing, or None."""
    vs = ctx.tool("vapoursynth")
    problem = None
    for f, det in zip(fixes, details, strict=True):
        if f.action == mf.LEAVE:
            continue
        rows: list[dict] = []
        try:
            folder.mkdir(parents=True, exist_ok=True)
            want = set(picks(f.first, f.last))
            for a in range(f.first - 1, f.last + 2, AT_ONCE):
                ctx.check_cancel()
                b = min(a + AT_ONCE - 1, f.last + 1)
                shown = [n for n in range(a, b + 1) if n in want or n in (f.first - 1, f.last + 1)]
                if not shown:
                    continue
                old = vs.frames(before, a, b, width=w, height=h, cancel=ctx.cancel)
                new = vs.frames(after, a, b, width=w, height=h, cancel=ctx.cancel) if want & set(shown) else None
                for n in shown:
                    row = {"frame": n, "captured": _save(old[n - a], folder / f"{n:06d}-captured.jpg")}
                    if n in want:
                        row["redrawn"] = _save(new[n - a], folder / f"{n:06d}-redrawn.jpg")
                    rows.append(row)
        except (FstkError, OSError, ValueError) as exc:
            ctx.check_cancel()
            problem = str(exc)
            LOG.warning("pictures of the redrawn frames %d..%d were not kept: %s", f.first, f.last, exc)
        det["pictures"] = rows
    return problem

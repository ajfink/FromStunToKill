"""Which field of the stack master comes first in time (ADR 0024).

fstk's chains assumed top field first (``_FieldBased=2``), carried over from v38. Orc's masters are bottom field
first: Orc tags them ``field_order=bb``, ffmpeg's ``idet`` finds every frame bottom-first, and TFM, told top-first,
matched "c" and "n" (DS9 S01E03 2026-12-12: c 63,246 / n 17,966 / p 1,749; S03E06 on the Flex the same). Field
matching hardly cares, but QTGMC's repairs and the 59.94p bob use the fields in time order.

The order is measured, not assumed: the container's tag and ``idet`` on three stretches of the master. They must
agree; when one says nothing the other decides; when neither can tell, or they disagree, the step stops.
"""
from __future__ import annotations

import re
from pathlib import Path

from fstk.core.errors import ArtifactError

TFF, BFF = "tff", "bff"
ORDERS = (TFF, BFF)
#: ffmpeg's field_order tag -> the field shown first (tb: top coded first, bottom shown first; bt the other way)
TAG_ORDER = {"tt": TFF, "bt": TFF, "bb": BFF, "tb": BFF}
IDET_FRAMES = 400          # frames per stretch
IDET_SPOTS = (0.25, 0.5, 0.75)
IDET_MIN = 200             # decided frames needed (all stretches together)
IDET_SHARE = 0.9           # share of decided frames that must agree
_IDET = re.compile(r"Multi frame detection:\s*TFF:\s*(\d+)\s*BFF:\s*(\d+)\s*Progressive:\s*(\d+)\s*"
                   r"Undetermined:\s*(\d+)")


def field_based(order: str) -> int:
    """VapourSynth's ``_FieldBased`` for an order: 1 bottom first, 2 top first."""
    return {BFF: 1, TFF: 2}[order]


def from_tag(tag: str | None) -> str | None:
    return TAG_ORDER.get(str(tag or "").lower())


def parse_idet(text: str) -> dict[str, int]:
    """Sum of every ``Multi frame detection`` line in ffmpeg's output."""
    total = {"tff": 0, "bff": 0, "progressive": 0, "undetermined": 0}
    for m in _IDET.finditer(text):
        for k, v in zip(total, m.groups(), strict=True):
            total[k] += int(v)
    return total


def from_idet(counts: dict[str, int]) -> str | None:
    decided = counts.get("tff", 0) + counts.get("bff", 0)
    if decided < IDET_MIN:
        return None
    for order in ORDERS:
        if counts.get(order, 0) >= IDET_SHARE * decided:
            return order
    return None


def decide(tag: str | None, counts: dict[str, int]) -> str:
    by_tag, by_idet = from_tag(tag), from_idet(counts)
    if by_tag and by_idet and by_tag != by_idet:
        raise ArtifactError(f"the stack master's field order is unclear: its tag says {by_tag} (field_order={tag}) "
                            f"but the pictures say {by_idet} (idet {counts})")
    order = by_tag or by_idet
    if order is None:
        raise ArtifactError(f"cannot tell which field of the stack master comes first: tag {tag!r}, idet {counts}")
    return order


def measure(ff, master: Path, frames: int, *, cancel=None) -> dict:
    """{'order', 'tag', 'idet'} for ``master`` (``frames`` long), from its tag and ``idet`` on three stretches."""
    stream = ff.probe(master).only("video").raw
    tag = stream.get("field_order")
    fps = stream.get("r_frame_rate") or "30000/1001"
    num, _, den = str(fps).partition("/")
    rate = float(num) / float(den or 1)
    counts = {"tff": 0, "bff": 0, "progressive": 0, "undetermined": 0}
    for spot in IDET_SPOTS:
        start = max(0, int(frames * spot) - IDET_FRAMES // 2)
        lines: list[str] = []
        res = ff.run(["-ss", f"{start / rate:.3f}", "-i", str(master), "-map", "0:v:0", "-frames:v", str(IDET_FRAMES),
                      "-vf", "idet", "-an", "-f", "null", "-"], name="field-order",
                     on_line=lambda _s, line, keep=lines: keep.append(line), cancel=cancel)
        if res.cancelled:
            raise ArtifactError("field-order measurement was stopped")
        if not res.exited_cleanly:
            raise ArtifactError(f"idet failed on {master.name}: {res.describe()}")
        for k, v in parse_idet("\n".join(lines)).items():
            counts[k] += v
    return {"order": decide(tag, counts), "tag": tag, "idet": counts}

"""Scenes shot or finished on video, redrawn to an even 23.976 pictures a second (ADR 0050).

Such a scene has 30 (or 60) pictures a second. Taking the nearest real one leaves out every fifth and movement hitches.
Redrawn, the scene keeps every fourth output frame as it was captured and RIFE draws the three between at their exact
moments. A scene is redrawn only when a person chose it. The frames take the place of the chain's own, so numbering, trims,
sound and everything after them stay as they are.

Not everything on a computer screen moves: colors switch and text appears from one picture to the next, and what is drawn in
between is then a smear. ``guard`` finds the places where the drawn picture looks like nothing in either neighbor and
takes the nearer real picture there.

Frames: ``source`` counts the measured picture (post-pad master frames, as in ``hybrid-plan`` and ``film-video.json``),
``output`` the finished episode.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

import numpy as np

P30, I60 = "30p", "60i"
KINDS = (P30, I60)
BEGIN = "# --- scenes redrawn at even moments (fstk.media.scenes; chosen in the final review) ---"
TAIL = "out.set_output()"

BLOCK, STEP, NEAR = 16, 8, 16      # a piece of the drawn picture, and how far around it is looked for in the neighbors
LEAST, SHARE = 6.0, 0.25           # it is found when it differs less than this many codes, or than this much of the change
AREA_SHARE = 0.15                  # a changed area with this much of it not found is taken from the real picture as a whole
CHANGED = 2.5                      # codes by which the drawn picture differs from the real one inside such an area


@dataclass(frozen=True)
class Scene:
    first: int                     # source frames, inclusive
    last: int
    kind: str = P30

    @property
    def key(self) -> str:
        return f"{self.kind}-{self.first}-{self.last}"

    def as_dict(self) -> dict:
        return {"first": self.first, "last": self.last, "kind": self.kind}

    @classmethod
    def from_dict(cls, d: dict) -> Scene:
        s = cls(int(d["first"]), int(d["last"]), str(d.get("kind") or P30))
        if s.kind not in KINDS or not 0 <= s.first <= s.last:
            raise ValueError(f"not a scene: {d!r}")
        return s


def slots(scene: Scene, head: int, frames: int) -> list[tuple[int, int, float]]:
    """(output frame, picture, share) of every output frame inside the scene: its moment lies ``share`` of the way from that
    picture of the scene to the next. Pictures count master frames for 30p, fields for 60i. The chain's own frame at an
    output frame that is not listed (the moment lies in the cut) is of the same or a neighboring moment, so order is kept."""
    per = 2 if scene.kind == I60 else 1
    lo, hi = scene.first * per, scene.last * per + per - 1
    out = []
    for n in range(max(0, scene.first * 4 // 5 - 1 - head), min(frames, (scene.last + 1) * 4 // 5 + 2 - head)):
        i, part = divmod((n + head) * 5 * per, 4)
        if lo <= i and (i + 1 <= hi if part else i <= hi):
            out.append((n, i, part / 4))
    return out


def output_range(scene: Scene, head: int, frames: int) -> tuple[int, int] | None:
    s = slots(scene, head, frames)
    return (s[0][0], s[-1][0]) if s else None


# ------------------------------------------------------------------ the script
def layer(base_text: str, parts: list[dict]) -> str:
    """The chain's script with the redrawn scenes in place. ``parts``: {"drawn", "real" (files or None), "order":
    [(output frame, "d"|"r", index in that file)]}. The files hold only what the scene needs."""
    from fstk.core.errors import ArtifactError

    text = base_text.rstrip()
    if not text.endswith(TAIL) or text.count(TAIL) != 1:
        raise ArtifactError("base script does not end with exactly one out.set_output(); refusing to patch")
    if not parts:
        return base_text
    spans = [(p["order"][0][0], p["order"][-1][0]) for p in parts]
    taken: set[int] = set()
    for p in parts:
        here = {int(n) for n, _w, _i in p["order"]}
        if here & taken:
            raise ArtifactError("two scenes to redraw share a frame")
        taken |= here
    rows = [(p.get("drawn"), p.get("real"), [tuple(o) for o in p["order"]]) for p in parts]
    return "\n".join([
        text[:-len(TAIL)].rstrip() + "\n", BEGIN,
        f"SCENE_FRAMES = {spans!r}",
        f"SCENES = {rows!r}",
        "_uncut, _scene = out, {}",
        "def _scene_clip(path, drawn):",
        "    c = core.bs.VideoSource(path)",
        "    if drawn:",
        "        c = core.resize.Spline36(c, format=_uncut.format.id, matrix_s='170m', range_s='limited',",
        "                                 chromaloc_s='left', dither_type='error_diffusion')",
        "    elif c.format.id != _uncut.format.id:",
        "        c = core.resize.Spline36(c, format=_uncut.format.id, chromaloc_in_s='left', chromaloc_s='left',",
        "                                 dither_type='error_diffusion')",
        "    c = core.std.SetFrameProps(core.std.AssumeFPS(c, fpsnum=_uncut.fps_num, fpsden=_uncut.fps_den), _FieldBased=0)",
        "    assert (c.width, c.height) == (_uncut.width, _uncut.height), ('scene size', c.width, c.height)",
        "    return c",
        "for _drawn, _real, _order in SCENES:",
        "    _from = {'d': _scene_clip(_drawn, True) if _drawn else None, 'r': _scene_clip(_real, False) if _real else None}",
        "    for _n, _which, _i in _order:",
        "        _scene[_n] = _from[_which][_i]",
        "_pieces, _at = [], 0",
        "for _n in sorted(_scene):",
        "    if _n > _at:",
        "        _pieces.append(_uncut[_at:_n])",
        "    _pieces.append(_scene[_n])",
        "    _at = _n + 1",
        "if _at < _uncut.num_frames:",
        "    _pieces.append(_uncut[_at:])",
        "out = core.std.Splice(_pieces)",
        "assert out.num_frames == _uncut.num_frames, ('redrawn scenes changed the frame count', out.num_frames)",
        TAIL, ""])


def frames_of(text: str) -> frozenset[int] | None:
    """The output frames a script takes from redrawn scenes; None when that cannot be read."""
    if BEGIN not in text:
        return frozenset()
    line = next((x for x in text.splitlines() if x.startswith("SCENE_FRAMES = ")), "")
    try:
        return frozenset(n for a, b in ast.literal_eval(line.split(" = ", 1)[1]) for n in range(int(a), int(b) + 1))
    except (IndexError, SyntaxError, TypeError, ValueError):
        return None


# ------------------------------------------------------------------ the guard
def _gray(rgb: np.ndarray) -> np.ndarray:
    import cv2

    return cv2.GaussianBlur((rgb.astype(np.float32) @ np.float32([.299, .587, .114])) / 257, (0, 0), 1.0)


def _not_found(d: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Blocks of the drawn picture that look like nothing near them in either neighbor."""
    import cv2

    h, w = d.shape
    change = np.minimum(np.abs(d - a), np.abs(d - b))
    mean = cv2.blur(change, (BLOCK, BLOCK), anchor=(0, 0), borderType=cv2.BORDER_REPLICATE)
    out = np.zeros((h, w), np.uint8)
    def halfway(p):
        """The picture moved by half a pixel down, right and both: fine lettering drawn there matches neither whole pixel."""
        down, right = (p + np.roll(p, -1, 0)) / 2, (p + np.roll(p, -1, 1)) / 2
        return down, right, (down + np.roll(down, -1, 1)) / 2

    more: tuple = ()
    ys, xs = np.nonzero(mean[:h - BLOCK + 1:STEP, :w - BLOCK + 1:STEP] >= LEAST / 2)
    for y, x in zip((ys * STEP).tolist(), (xs * STEP).tolist(), strict=True):
        piece = d[y:y + BLOCK, x:x + BLOCK]
        y0, x0 = max(0, y - NEAR), max(0, x - NEAR)
        between = float(np.sqrt(((a[y:y + BLOCK, x:x + BLOCK] - b[y:y + BLOCK, x:x + BLOCK]) ** 2).mean()))
        most = (max(LEAST, SHARE * between) * BLOCK) ** 2

        def lost(pictures, piece=piece, y0=y0, x0=x0, y=y, x=x, most=most):
            return all(cv2.matchTemplate(p[y0:y + BLOCK + NEAR, x0:x + BLOCK + NEAR], piece, cv2.TM_SQDIFF).min() > most
                       for p in pictures)

        if lost((a, b)):
            more = more or (*halfway(a), *halfway(b))
            if lost(more):
                out[y:y + BLOCK, x:x + BLOCK] = 1
    return out


def guard(drawn: np.ndarray, before: np.ndarray, after: np.ndarray, share: float) -> tuple[np.ndarray, float]:
    """The drawn picture (RGB, 16 bits) with its smeared areas taken from the nearer real one, and their part of the
    picture. Movement is left alone: what moved is found again nearby."""
    import cv2

    d, a, b = _gray(drawn), _gray(before), _gray(after)
    lost = _not_found(d, a, b)
    if not lost.any():
        return drawn, 0.0
    real, r = (before, a) if share <= .5 else (after, b)
    differs = (cv2.GaussianBlur(np.abs(d - r), (0, 0), 2) > CHANGED).astype(np.uint8)
    areas = cv2.morphologyEx(differs | lost, cv2.MORPH_CLOSE, np.ones((17, 17), np.uint8))
    count, label = cv2.connectedComponents(areas)
    take = np.zeros_like(d)
    for i in range(1, count):
        here = label == i
        if lost[here].sum() >= AREA_SHARE * here.sum():
            take[here] = 1
    if not take.any():
        return drawn, 0.0
    soft = cv2.GaussianBlur(cv2.dilate(take, np.ones((7, 7), np.uint8)), (0, 0), 2)[..., None]
    return np.rint(drawn * (1 - soft) + real * soft).astype(np.uint16), float(take.mean())


# ------------------------------------------------------------------ what there is to choose from
def offered(measured: dict | None, segments: list) -> list[dict]:
    """The scenes to show in the final review: those the field measurement calls video (``media.rhythm``, exact to the frame),
    and stretches the older look at the film log treats as video that it does not cover. Each: {"scene" (None: it cannot be
    redrawn, a video effect over film would take the film with it), "first", "last", "kind", "treated" (as video by the older
    look), "doubted" (the measurement calls it film)}."""
    from fstk.media import hybrid, rhythm

    active = [s for s in segments if s.active]
    ranges = [(s.source_frames[0], s.source_frames[1] - 1) for s in active]
    known = bool(measured) and not measured.get("problem")
    video = (measured or {}).get("video") or [] if known else []
    treated, covered = rhythm.compare(video, ranges)
    out = [{"scene": Scene(v["first"], v["last"], v["kind"]) if v["kind"] in KINDS else None, "first": v["first"], "last": v["last"],
            "kind": v["kind"], "treated": t, "doubted": False} for v, t in zip(video, treated, strict=True)]
    for s, (a, b), c in zip(active, ranges, covered, strict=True):
        if c or any(a <= v["last"] and v["first"] <= b for v in video):
            continue                                     # the measured scene, with its exact ends, stands for it
        kind = I60 if s.kind == hybrid.VIDEO_I else P30
        out.append({"scene": Scene(a, b, kind), "first": a, "last": b, "kind": kind, "treated": True, "doubted": known})
    return sorted(out, key=lambda r: r["first"])

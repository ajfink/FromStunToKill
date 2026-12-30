"""Building replacement frames for operator frame fixes: a DVD frame borrowed for a delivered frame, registered
to the LaserDisc raster and color-matched to its LaserDisc neighbor, plus the small image and script helpers.

(Formerly ``media/pad_repair.py``. The PAD-specific parts went with ADR 0004: the stack master no longer has
Orc's CLV time-code PAD frames, so nothing is repaired automatically any more.)

The DVD's frames around that place are laid on the LD raster (affine, ECC), the LD frames on both sides are followed
through them in their order, and the one between is matched in color; when the frames on either side are not there the
borrow declines rather than guess.
Every function here is pure numpy/OpenCV so it is unit-testable without VapourSynth.
"""
from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from fstk.core.errors import ArtifactError

LOG = logging.getLogger("fstk.dvd")

#: LD frames on either side that are looked for on the DVD, and how alike the nearest must be once it is laid on them (the
#: same picture gives 0.998 and more, S01E15).
REACH = 3
MIN_FLANK_NCC = 0.97
NEAREST = 0.90
OWN_SAY = 0.5                # the frame itself counts half: it is mostly whole, but it is the damaged one
FINE = 4                     # frames are told apart at a quarter of the raster
LAY = 3                      # frames the DVD is laid on the LD with, the likeliest first; the best result counts
DVD_PER_LD = 13.5e6 / 14318181.8     # DVD pixels per LD pixel across (BT.601 and 4fsc sampling)
DVD_PER_LD_PAL = 13.5e6 / 17734475.0
NTSC_PLACE = (-15.0, -5.0)   # the first LD column and row of the full raster on a 720-wide DVD (S01E15: -14.7 to -17.3, -5.0)
MOST_NUDGE = 20.0            # pixels
MOST_STRETCH = 0.03          # a DVD that seems wider, higher or more slanted than this did not fit
MIN_POST_NCC = 0.90          # registered + color-matched DVD flank vs the LD flank it stands in for
GAIN_BOUNDS = (0.70, 1.40)     # what gray may be multiplied by
HOLD = 4.0                   # squared levels: how much a color must vary in the picture before its fit counts


def f32(img: np.ndarray) -> np.ndarray:
    """Any 8- or 16-bit frame as float32 on the 0–255 scale (all replacement maths is done in float)."""
    if img.dtype == np.uint16:
        return img.astype(np.float32) * np.float32(255.0 / 65535.0)
    return img.astype(np.float32)


def to_u16(img: np.ndarray) -> np.ndarray:
    """float 0–255 → uint16 full scale (×257, so 8-bit values keep their exact 16-bit equivalents)."""
    return np.clip(np.rint(img * np.float32(257.0)), 0, 65535).astype(np.uint16)


def desc48(img: np.ndarray) -> np.ndarray:
    """48×36 zero-mean unit-norm descriptor of an RGB/grey frame (area resize)."""
    import cv2

    img = f32(img)
    g = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    small = cv2.resize(g, (48, 36), interpolation=cv2.INTER_AREA).astype(np.float32).ravel()
    small -= small.mean()
    n = float(np.linalg.norm(small))
    return small / n if n else small


SAME_SHOT = 0.6              # frames on either side of a gap that are this alike are of one shot, whatever moves
LINK = 0.65                  # and less alike ones, when each frame follows the one before nearly as closely as beside the gap


def same_shot(frames: dict[int, np.ndarray], first: int, last: int) -> bool:
    """Whether the frames before and after ``first``..``last`` are of one shot. ``frames``: those, the ones between and one
    more on either side where there is one.

    A quick camera move makes two frames differ as much as a cut does (S01E15, frame 32219, 2026-12-29: 0.37 across leaves
    rushing by, and the redraw was refused as "a shot change"). But then every frame differs from the next by about the same,
    while at a cut one step stands out. Measured on 9,000 frames of S01E15 with 62 cuts: the weakest step at a cut is at most
    0.57 of those beside it; the likeness alone refused 115 frames that no cut is near."""
    d = {n: desc48(frames[n]) for n in range(first - 2, last + 3) if n in frames}
    if float(d[first - 1] @ d[last + 1]) >= SAME_SHOT:
        return True
    if any(n not in d for n in range(first, last + 1)):
        return False
    beside = [float(d[n] @ d[n + 1]) for n in (first - 2, last + 1) if n in d and n + 1 in d]
    steps = [float(d[n - 1] @ d[n]) for n in range(first, last + 2)]
    return bool(beside) and min(steps) >= LINK * max(beside)


def usual_places(ld: tuple[int, int], dvd: tuple[int, int], origin: tuple[int, int] = (0, 0)) -> list[np.ndarray]:
    """Where a DVD's picture usually lies on the LD raster, both (w, h), as mappings of LD coordinates to DVD ones: as the
    two are sampled, and centered. ``origin``: columns and rows of the full raster that were cut off left and top."""
    (w, h), (dw, dh) = ld, dvd
    sampled = dh in (480, 576) and dw in (704, 720)
    kx = (DVD_PER_LD if dh == 480 else DVD_PER_LD_PAL) if sampled else dw / w
    ky = 1.0 if sampled else dh / h
    out = [np.array([[kx, 0, (dw - w * kx) / 2], [0, ky, (dh - h * ky) / 2]], np.float32)]
    if sampled and dh == 480:
        x, y = NTSC_PLACE
        out.insert(0, np.array([[kx, 0, x + kx * origin[0] - (720 - dw) / 2], [0, ky, y + origin[1]]], np.float32))
    return out


def register_affine(src_rgb: np.ndarray, dst_rgb: np.ndarray, start: np.ndarray) -> np.ndarray | None:
    """2×3 affine mapping ``dst`` (LD raster) coordinates to ``src`` (DVD) ones, by ECC from ``start``. None when it does not
    converge, or gives a shape no DVD has on a LaserDisc."""
    import cv2

    sh, sw = src_rgb.shape[:2]
    g_src = cv2.cvtColor(f32(src_rgb), cv2.COLOR_RGB2GRAY) / 255.0
    g_dst = cv2.cvtColor(f32(dst_rgb), cv2.COLOR_RGB2GRAY) / 255.0
    mask = np.zeros((sh, sw), np.uint8)
    mask[int(sh * 0.05):int(sh * 0.95), int(sw * 0.05):int(sw * 0.95)] = 1       # no edges of the picture, no caption rows
    try:
        _, warp = cv2.findTransformECC(g_dst, g_src, start.astype(np.float32), cv2.MOTION_AFFINE,
                                       (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-7), mask, 5)
    except cv2.error:
        return None
    if np.abs(warp[:, :2] - start[:, :2]).max() > MOST_STRETCH:
        return None
    return warp


def nudge(src_rgb: np.ndarray, dst_rgb: np.ndarray, start: np.ndarray) -> np.ndarray | None:
    """``start`` moved to where the two pictures lie on each other, by whole-picture correlation: for a pair ``register_affine``
    does not settle on. None when nothing lies better a few pixels off."""
    import cv2

    h, w = dst_rgb.shape[:2]
    dst = cv2.cvtColor(f32(dst_rgb), cv2.COLOR_RGB2GRAY)
    dy, dx = h // 16, w // 16
    inside = np.s_[dy:h - dy, dx:w - dx]
    hann = cv2.createHanningWindow((w - 2 * dx, h - 2 * dy), cv2.CV_32F)
    warp = start.astype(np.float32).copy()
    for _ in range(3):
        there = cv2.cvtColor(warp_to(src_rgb, warp, (w, h)), cv2.COLOR_RGB2GRAY)
        (x, y), _sure = cv2.phaseCorrelate(dst[inside], there[inside], hann)
        if max(abs(x), abs(y)) > MOST_NUDGE:
            return None
        warp[:, 2] += warp[:, :2] @ np.array([x, y], np.float32)
    return warp


def fine(img: np.ndarray, size: tuple[int, int], warp: np.ndarray | None = None) -> np.ndarray:
    """The picture's brightness at a quarter of the LD raster ``size`` (w, h), its edges left out, zero mean and unit norm.
    ``warp``: where a DVD frame lies on that raster. Two frames of one shot differ here where 48×36 points do not."""
    import cv2

    w, h = size
    g = cv2.cvtColor(f32(img), cv2.COLOR_RGB2GRAY)
    if warp is None:
        small = cv2.resize(g, (w // FINE, h // FINE), interpolation=cv2.INTER_AREA)
    else:
        middle = (FINE - 1) / 2
        there = np.vstack([warp, [0, 0, 1]]) @ np.array([[FINE, 0, middle], [0, FINE, middle], [0, 0, 1]], float)
        small = cv2.warpAffine(cv2.GaussianBlur(g, (0, 0), 0.4 * FINE), there[:2].astype(np.float32), (w // FINE, h // FINE),
                               flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE)
    small = cv2.GaussianBlur(small, (0, 0), 0.8)
    dy, dx = max(1, small.shape[0] // 12), max(1, small.shape[1] // 12)
    v = small[dy:-dy, dx:-dx].ravel()
    v = v - v.mean()
    n = float(np.linalg.norm(v))
    return v / n if n > 1e-3 else np.zeros_like(v)


def follow(likeness: np.ndarray, weights: list[float]) -> tuple[list[int], float]:
    """Which DVD frame each of the LD frames in a row is: (LD frame, DVD frame) ``likeness`` → the DVD frames and their mean
    likeness. The DVD's frames are the 29.97 a second its player shows, four pictures in five frames, so the next picture is
    one or two frames on."""
    n, m = likeness.shape
    total = np.full((n, m), -np.inf)
    came = np.zeros((n, m), int)
    total[0] = weights[0] * likeness[0]
    for i in range(1, n):
        for step in (1, 2):
            before = np.full(m, -np.inf)
            before[step:] = total[i - 1, : m - step]
            better = before + weights[i] * likeness[i] > total[i]
            total[i, better] = (before + weights[i] * likeness[i])[better]
            came[i, better] = step
    at = int(np.argmax(total[-1]))
    if not np.isfinite(total[-1, at]):
        return [], 0.0
    path = [at]
    for i in range(n - 1, 0, -1):
        path.append(path[-1] - int(came[i, path[-1]]))
    path.reverse()
    return path, float(total[-1, at]) / sum(weights)


def warp_to(src_rgb: np.ndarray, warp: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    import cv2

    w, h = size
    return cv2.warpAffine(f32(src_rgb), warp, (w, h), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def fit_colour(src_rgb: np.ndarray, ref_rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(3×3 matrix, offsets) taking ``src`` to ``ref``, from stable, low-gradient, unclipped pixels.

    A matrix, not a gain for each channel: the LaserDisc's hue is turned a few degrees from the DVD's, so red cloth came out
    crimson for one frame (S01E15). Colors a picture does not have are left as they are (``HOLD``)."""
    import cv2

    s, r = f32(src_rgb), f32(ref_rgb)
    gs = cv2.cvtColor(s, cv2.COLOR_RGB2GRAY)
    gx = np.abs(cv2.Sobel(gs, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(gs, cv2.CV_32F, 0, 1))
    mask = (gx < np.percentile(gx, 60)) & (gs > 8) & (gs < 247)
    mask[:8, :] = mask[-8:, :] = False
    mask[:, :8] = mask[:, -8:] = False
    if mask.sum() < 500:
        raise ArtifactError("too few stable pixels to fit a color correction")
    x, y = s[mask].astype(np.float64), r[mask].astype(np.float64)
    for _ in range(4):                          # iteratively reweighted: drops moving/changed regions and damage
        mx, my = x.mean(axis=0), y.mean(axis=0)
        cx, cy = x - mx, y - my
        hold = HOLD * len(x) * np.eye(3)
        matrix = np.linalg.solve(cx.T @ cx + hold, cx.T @ cy + hold).T
        offsets = my - matrix @ mx
        res = np.abs(x @ matrix.T + offsets - y).max(axis=1)
        keep = res <= max(4.0, 2.5 * float(np.median(res)))
        if keep.sum() < 300:
            break
        x, y = x[keep], y[keep]
    if not (GAIN_BOUNDS[0] <= matrix.sum(axis=1).min() and matrix.sum(axis=1).max() <= GAIN_BOUNDS[1]):
        raise ArtifactError("the colors are too far apart")
    return matrix.astype(np.float32), offsets.astype(np.float32)


def apply_colour(rgb: np.ndarray, matrix: np.ndarray, offsets: np.ndarray) -> np.ndarray:
    """Float result on the 0–255 scale (no rounding: it is quantized once, to 16 bits, at the very end)."""
    return np.clip(f32(rgb) @ matrix.T + offsets, 0, 255)


@dataclass
class Borrowed:
    images: list[np.ndarray]  # uint16 RGB (full-scale 16-bit) at the LD raster, one per frame
    gains: list[list[float]]  # the color matrix
    offsets: list[float]
    reference: str           # what the color was matched to: "own" (the frame itself), "prev" or "next"
    post_ncc: float
    found: list[int]         # which frames of the window they are

    @property
    def image(self) -> np.ndarray:
        return self.images[0]


def borrow_dvd_frame(ld: dict[int, np.ndarray], first: int, last: int, window: np.ndarray, *,
                     origin: tuple[int, int] = (0, 0)) -> tuple[Borrowed | None, str]:
    """The DVD's frames for ``first``..``last``, laid on the LD raster and matched in color, or None and why not.

    ``ld``: LD frames by number, those and up to ``REACH`` on either side (one on each at least). ``window``: the DVD's frames
    around that place, (n, h, w, 3) RGB, 29.97 a second, whole pictures with nothing taken out. ``origin``: columns and rows
    cut off the LD frames left and top.

    First the DVD is laid on the LD, then the frames are told apart: until CP346 the two were compared as they are, with
    their different edges and widths, and wanted alike and unlike everything around. Of 214 places in S01E15 it found 4, and
    2 of 54 beside a cut. The frames on both sides decide together, in their order, so a still shot is no reason to give up;
    the frame itself has a say, since a damaged frame is mostly whole."""
    numbers = [n for n in range(first - REACH, last + REACH + 1) if n in ld]
    if first - 1 not in ld or last + 1 not in ld:
        return None, "there is no frame on one side of it"
    own = [first <= n <= last for n in numbers]
    h, w = ld[first - 1].shape[:2]
    lds = np.stack([fine(ld[n], (w, h)) for n in numbers])

    def tried(warp: np.ndarray) -> tuple[float, np.ndarray, list[int], np.ndarray]:
        like = lds @ np.stack([fine(f, (w, h), warp) for f in window]).T
        found, score = follow(like, [OWN_SAY if x else 1.0 for x in own])
        return score, warp, found, like

    start, path, rough = max((tried(x) for x in usual_places((w, h), (window.shape[2], window.shape[1]), origin)),
                             key=lambda x: x[0])[1:]
    if not path:
        return None, "the DVD ends there"
    best = tried(start)                                  # good to a pixel or two, should nothing settle better
    for _ in range(2):                                   # the place first, then once more from what was found
        likely = sorted((i for i in range(len(numbers)) if not own[i]), key=lambda i: -rough[i, path[i]])
        for i in likely[:LAY]:
            warp = register_affine(window[path[i]], ld[numbers[i]], start)
            if warp is None:
                warp = nudge(window[path[i]], ld[numbers[i]], start)
            if warp is not None and (new := tried(warp))[0] > best[0]:
                best = new
        if best[2] == path:
            break
        path = best[2]
    score, warp, found, like = best
    row = {n: float(like[i, found[i]]) for i, n in enumerate(numbers)}
    sides = [n for n in numbers if n < first], [n for n in numbers if n > last]
    if min(max(row[n] for n in side) for side in sides) < MIN_FLANK_NCC or min(row[first - 1], row[last + 1]) < NEAREST:
        # a flash can leave one frame unlike the DVD's; the ones after it still show the place
        LOG.info("not found on the DVD: frames %d to %d, %.3f alike as a whole, one by one %s, place %s", first, last, score,
                 {n: round(x, 3) for n, x in row.items()}, np.round(warp, 3).tolist())
        return None, "the frames on either side were not found on the DVD"
    images, says = [], []
    for n in range(first, last + 1):
        j = found[numbers.index(n)] if n in ld else None
        if j is None:
            return None, "a frame of the range is missing"
        dvd = window[j]
        # the color comes from the frame itself, or from the side it belongs to: at a cut the other one is another picture
        beside = first - 1 if float(like[0 if first - 1 == numbers[0] else numbers.index(first - 1), j]) >= \
            float(like[numbers.index(last + 1), j]) else last + 1
        for ref, name in (((n, "own"),) if row[n] >= MIN_FLANK_NCC else ()) + ((beside, "prev" if beside < first else "next"),):
            from_dvd = warp_to(window[found[numbers.index(ref)]], warp, (w, h))
            try:
                gains, offsets = fit_colour(from_dvd, ld[ref])
            except ArtifactError:
                continue
            post = float(fine(apply_colour(from_dvd, gains, offsets), (w, h)) @ fine(ld[ref], (w, h)))
            if post >= MIN_POST_NCC:
                images.append(to_u16(apply_colour(warp_to(dvd, warp, (w, h)), gains, offsets)))
                says.append((gains, offsets, name, post))
                break
        else:
            return None, "the DVD's colors could not be matched to the LaserDisc's"
    gains, offsets, name, post = says[0]
    return Borrowed(images, [[round(float(g), 4) for g in row] for row in gains], [round(float(o), 3) for o in offsets], name, post,
                    [found[numbers.index(n)] for n in range(first, last + 1)]), ""


def lay_dvd_frame(ld: dict[int, np.ndarray], n: int, dvd: np.ndarray, *, origin: tuple[int, int] = (0, 0)) -> Borrowed:
    """One DVD frame a person picked for frame ``n``, laid on the LD raster and matched in color as well as it goes: it is
    his choice, so nothing here refuses it. ``ld``: that frame and what there is around it."""
    import cv2

    own = ld[n]
    h, w = own.shape[:2]
    size, mine = (w, h), fine(own, (w, h))

    def alike(warp: np.ndarray) -> float:
        return float(fine(dvd, size, warp) @ mine)

    start = max(usual_places(size, (dvd.shape[1], dvd.shape[0]), origin), key=alike)
    settled = register_affine(dvd, own, start)
    if settled is None:
        settled = nudge(dvd, own, start)
    warp = max([start] if settled is None else [settled, start], key=alike)
    laid = warp_to(dvd, warp, size)
    with contextlib.suppress(ArtifactError):             # once more without the damage: it pulls the picture to one side
        there = apply_colour(laid, *fit_colour(laid, own))
        off = cv2.blur(np.abs(there - f32(own)).max(axis=2), (9, 9))
        whole = np.where((off > max(12.0, 4 * float(np.median(off))))[..., None], there, f32(own))
        again = register_affine(dvd, whole, warp)
        if again is not None:
            laid = warp_to(dvd, again, size)
    seen = fine(laid, size)
    refs = sorted(((float(seen @ fine(f, size)), k) for k, f in ld.items() if k != n), reverse=True)
    for k in [n, *(k for _x, k in refs)]:                # a damaged frame may tell less about its colors than the one beside it
        if float(seen @ fine(ld[k], size)) < MIN_POST_NCC:
            continue
        try:
            matrix, offsets = fit_colour(laid, ld[k])
        except ArtifactError:
            continue
        name = "own" if k == n else "prev" if k < n else "next"
        break
    else:
        matrix, offsets, name = np.eye(3, dtype=np.float32), np.zeros(3, np.float32), "none"
    return Borrowed([to_u16(apply_colour(laid, matrix, offsets))], [[round(float(g), 4) for g in row] for row in matrix],
                    [round(float(o), 3) for o in offsets], name, float(seen @ mine), [0])


def base_sha(base_text: str) -> str:
    import hashlib

    return hashlib.sha256(base_text.encode("utf-8")).hexdigest()


def write_png(path: Path, rgb: np.ndarray) -> None:
    """RGB uint8 or uint16 → PNG of the same depth (16-bit PNGs keep the 10-bit chain's precision)."""
    import cv2

    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)):
        raise ArtifactError(f"could not write {path}")

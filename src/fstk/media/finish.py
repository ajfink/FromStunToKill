"""Finishing script: the chain (encode script + operator fixes) plus crop, the chroma cleanup and dropout
concealment.

Stacked on that chain's text (``# fstk-finish-base-sha256`` guards staleness). Order is fixed and
deliberate: chain → dropout concealment (needs the real neighbours) →
chroma cleanup (luma, i.e. grain, is never touched) → crop.

The chroma cleanup (CP223, ADR 0025, owner 2026-12-15) is MVTools' motion-compensated Degrain2 on Cb/Cr of the
finished film frames, luma passed through. It replaces the static-area temporal filter of CP62, which did about a
third as much (chroma test on five episodes, project doc FINDING-CHROMA-CLEANUP-TEST).
"""
from __future__ import annotations

from fstk.core.errors import ArtifactError
from fstk.media.frame_replace import base_sha

TAIL = "out.set_output()"


def finish_matches_base(finish_text: str, base_text: str) -> bool:
    return f"# fstk-finish-base-sha256: {base_sha(base_text)}" in finish_text


#: MVTools settings of the chroma cleanup, as measured in the chroma test (tools/chroma_test, CP206-CP223)
CHROMA_CLEANUP = {"method": "mvtools-degrain2", "blksize": 16, "overlap": 8, "thsad": 400, "thsadc": 300}


def finish_script(base_text: str, *, expected_frames: int, crop: dict | None = None,
                  chroma_cleanup: dict | None = None, dropout_fixes: list[tuple] | None = None) -> str:
    """``dropout_fixes``: (frame, src, dx, dy, x, y, w, h). ``chroma_cleanup``: ``CHROMA_CLEANUP`` (or None: off).

    ``crop``: {"left","top","right","bottom"} (all even). Every option off → the script equals the base.
    """
    stripped = base_text.rstrip()
    if not stripped.endswith(TAIL) or stripped.count(TAIL) != 1:
        raise ArtifactError("base script does not end with exactly one out.set_output(); refusing to patch")
    out = [f"# fstk-finish-base-sha256: {base_sha(base_text)}", stripped[: -len(TAIL)].rstrip() + "\n"]
    fixes = sorted(dropout_fixes or [])
    if fixes:
        for f in fixes:
            if f[0] < 1 or f[0] >= expected_frames - 1:
                raise ArtifactError(f"dropout fix at frame {f[0]} touches the clip boundary")
            if f[1] not in (-1, 1) or any(v % 2 for v in (f[2], f[4], f[6])):
                raise ArtifactError(f"dropout fix {f} must use src ±1 and even dx/x/w (chroma alignment)")
        out += ["# --- dropout concealment from neighbouring LD frames (fstk.quality.conceal) ---",
                f"DROPOUT_FIXES = {fixes!r}",
                "_W, _H = out.width, out.height",
                "_base = out",
                "def _mask_for(x, y, w, h):",
                "    _one = core.std.BlankClip(_base, width=w, height=h, length=1, format=_base.format.replace("
                "color_family=vs.GRAY, subsampling_w=0, subsampling_h=0), color=[(1 << _base.format.bits_per_sample) - 1])",
                "    return core.std.AddBorders(_one, left=x, top=y, right=_W - x - w, bottom=_H - y - h, color=[0])",
                "def _patched(n, fixes):",
                "    cur = _base[n]",
                "    for _n, src, dx, dy, x, y, w, h in fixes:",
                "        s = _base[n + src]",
                "        piece = core.std.Crop(s, left=x + dx, top=y + dy, right=_W - (x + dx) - w, bottom=_H - (y + dy) - h)",
                "        over = core.std.AddBorders(piece, left=x, top=y, right=_W - x - w, bottom=_H - y - h)",
                "        cur = core.std.MaskedMerge(cur, over, _mask_for(x, y, w, h), first_plane=True)",
                "    return cur",
                "_by_frame = {}",
                "for _f in DROPOUT_FIXES:",
                "    _by_frame.setdefault(_f[0], []).append(_f)",
                "_pieces, _at = [], 0",
                "for _n in sorted(_by_frame):",
                "    if _n > _at:",
                "        _pieces.append(_base[_at:_n])",
                "    _pieces.append(_patched(_n, _by_frame[_n]))",
                "    _at = _n + 1",
                "if _at < _base.num_frames:",
                "    _pieces.append(_base[_at:])",
                "out = _pieces[0]",
                "for _p in _pieces[1:]:",
                "    out = out + _p",
                f"assert out.num_frames == {expected_frames}, ('dropout concealment changed the frame count', out.num_frames)"]
    if chroma_cleanup:
        c = dict(chroma_cleanup)
        if c.get("method") != "mvtools-degrain2":
            raise ArtifactError(f"unknown chroma cleanup {c.get('method')!r}")
        blk, ovl, thsad, thsadc = (int(c[k]) for k in ("blksize", "overlap", "thsad", "thsadc"))
        if blk not in (8, 16, 32) or not 0 <= ovl < blk or ovl % 2 or thsad <= 0 or thsadc <= 0:
            raise ArtifactError(f"chroma cleanup settings out of range: {c}")
        out += ["# --- chroma cleanup: MVTools motion-compensated Degrain2 on Cb/Cr (luma / grain untouched) ---",
                "# ADR 0025. Motion is analysed on luma between consecutive film frames, two each way; only the",
                "# chroma planes are averaged along it, and luma is taken back from the frames as they were.",
                "_sup = core.mv.Super(out, pel=2, sharp=2)",
                f"_vec = {{(_b, _d): core.mv.Analyse(_sup, isb=_b, delta=_d, blksize={blk}, overlap={ovl}, "
                "truemotion=True) for _b in (True, False) for _d in (1, 2)}",
                "_clean = core.mv.Degrain2(out, _sup, _vec[(True, 1)], _vec[(False, 1)], _vec[(True, 2)], "
                f"_vec[(False, 2)], thsad={thsad}, thsadc={thsadc}, plane=3)",
                "out = core.std.ShufflePlanes([out, _clean, _clean], [0, 1, 2], vs.YUV)",
                f"assert out.num_frames == {expected_frames}, ('chroma cleanup changed the frame count', "
                "out.num_frames)"]
    if crop and any(crop.values()):
        c = crop
        if any(int(v) % 2 for v in c.values()):
            raise ArtifactError("crop values must be even (chroma alignment)")
        out += ["# --- locked active-area crop (measured against the DVD; fstk.quality.geometry) ---",
                f"out = core.std.Crop(out, left={int(c['left'])}, right={int(c['right'])}, "
                f"top={int(c['top'])}, bottom={int(c['bottom'])})"]
    out.append(TAIL)
    return "\n".join(out) + "\n"

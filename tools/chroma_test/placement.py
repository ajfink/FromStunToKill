"""Where the MVTools chroma cleanup goes in the picture chain: on the master's fields before IVTC, or on the finished
film frames after it (CP223, owner 2026-12-15: "Proceed" with replacing fstk's static-area chroma filter).

Usage: python placement.py <clips folder from cut_clips.py> <out folder>
       (needs VapourSynth with bestsource, mvtools and tivtc; opencv; fstk's src on PYTHONPATH)

For every stretch, the real IVTC chain (TFM order=-1 PP=0 chroma=1 slow=2, TDecimate mode=1 cycle=5 chroma=1) on
the master as it is gives the film frames; the candidates change chroma only:

  base      the film frames as they are
  fstk      fstk's present static-area filter on the film frames (what finish.py applies today)
  before    MVTools Degrain2 on the master's same-parity fields (what the chroma test measured, CP206-CP222), the
            film frames rebuilt from it with the matches and drops TFM and TDecimate decided on the untouched master
            (``rematch``/``pick``; checked by rebuilding the master itself bit-for-bit)
  after     MVTools Degrain2 on the film frames (motion between consecutive film frames)

Measured on every film frame (not only on TFM's clean matches): fine colour in flat areas and where luma has
detail, still-area flicker, colour/luma edge agreement in motion, cross-colour excess; with a DVD, the colour error
against the best-matching registered DVD frame. Luma is checked bit-identical in every candidate, and TDecimate's
choices identical in ``before`` (``FstkN`` frame tags).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import cv2
import numpy as np

_spec = importlib.util.spec_from_file_location("chroma_measure", Path(__file__).with_name("measure.py"))
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)
core, vs = M.core, M.vs


def tag(clip):
    def _tag(n, f):
        f = f.copy()
        f.props["FstkN"] = n
        return f
    return core.std.ModifyFrame(clip, clip, _tag)


def mv_prog(clip, thsadc=300):
    sup = core.mv.Super(clip, pel=2, sharp=2)
    vec = {(b, d): core.mv.Analyse(sup, isb=b, delta=d, blksize=16, overlap=8, truemotion=True)
           for b in (True, False) for d in (1, 2)}
    return core.mv.Degrain2(clip, sup, vec[(True, 1)], vec[(False, 1)], vec[(True, 2)], vec[(False, 2)],
                            thsad=400, thsadc=thsadc, plane=3)


def rematch(fm, pic):
    """``pic`` with ``fm``'s field matches: TFM's ``clip2`` is ignored by the VapourSynth TIVTC build (2026-12-15:
    output identical with and without it), so the matched frames are rebuilt here from TFM's own frame properties.
    ``TFMField`` is the field kept from the frame itself (0 bottom, 1 top); ``TFMMatch`` p/c/n (0/1/2) take the other
    field from the previous/same/next frame, b/u (3/4) keep the opposite field and take the kept one from the
    previous/next frame. Checked by rebuilding the master itself (``check``)."""
    last = pic.num_frames - 1

    def build(n, f):
        m, keep = int(f[0].props["TFMMatch"]), int(f[0].props["TFMField"])
        here, prev, nxt = f[1], f[2], f[3]
        src_other = {0: prev, 1: here, 2: nxt, 3: prev, 4: nxt}[m]
        kept_par = keep if m <= 2 else 1 - keep            # parity (1 top, 0 bottom) taken from this frame
        out = here.copy()
        for p in range(out.format.num_planes):
            a = np.asarray(out[p])
            o = np.asarray(src_other[p])
            rows = slice(1, None, 2) if kept_par == 1 else slice(0, None, 2)     # the other parity's rows
            a[rows] = o[rows]
        props = dict(f[0].props)
        for k, v in props.items():
            out.props[k] = v
        return out

    prev = pic[0] + pic[:-1]
    nxt = pic[1:] + pic[last]
    return core.std.ModifyFrame(fm, [fm, pic, prev, nxt], build)


def pick(dec, full):
    """The frames of ``full`` that TDecimate kept in ``dec`` (by their ``FstkN`` tags)."""
    def sel(n, f):
        return full[int(f.props["FstkN"])]
    return core.std.FrameEval(dec, sel, prop_src=dec)


def chains(master):
    src = tag(core.std.SetFrameProps(master, _FieldBased=1))
    fm = core.tivtc.TFM(src, order=-1, PP=0, chroma=1, slow=2)
    base = core.tivtc.TDecimate(fm, mode=1, cycle=5, cycleR=1, chroma=1)
    pic = M.chroma_only(src, M.mv_chroma(src))
    return {"base": base, "fstk": M.chroma_only(base, M.fstk_static(base)),
            "before": pick(base, rematch(fm, pic)), "after": M.chroma_only(base, mv_prog(base)),
            "check": pick(base, rematch(fm, src))}


def measure_clip(name: str, clips: Path) -> dict:
    master = core.bs.VideoSource(str(clips / f"{name}.mkv"))
    has_dvd = (clips / f"{name}-dvd.mkv").is_file()
    dvd = core.bs.VideoSource(str(clips / f"{name}-dvd.mkv")) if has_dvd else None
    cands = chains(master)
    n = cands["base"].num_frames
    fr = {k: [M.planes(c.get_frame(i)) for i in range(n)] for k, c in cands.items()}
    tags = {k: [c.get_frame(i).props.get("FstkN") for i in range(n)] for k, c in cands.items()}
    assert tags["before"] == tags["base"], ("before: not the frames TDecimate kept", name)
    assert all(all(np.array_equal(a, b) for a, b in zip(fr["check"][i], fr["base"][i], strict=True))
               for i in range(n)), ("rebuilding the matches from the master itself does not give TFM's frames", name)
    del fr["check"], cands["check"]
    for k in fr:
        assert all(np.array_equal(fr[k][i][0], fr["base"][i][0]) for i in range(n)), ("luma changed", k, name)
    dv = ([[np.asarray(f[p]).astype(np.float32) for p in range(3)] for f in
           (dvd.get_frame(j) for j in range(dvd.num_frames))] if has_dvd else [])
    H, W = fr["base"][0][0].shape
    crop = (slice(24, H - 24), slice(32, W - 32))
    res = {k: {"flicker": [], "edge_moving": [], "pairs": [], "hf_detail": [], "hf_flat": [], "xc_excess": []}
           for k in cands}
    warp = None

    def hf(u, v):
        return np.abs(u - cv2.GaussianBlur(u, (0, 0), 1.5)) + np.abs(v - cv2.GaussianBlur(v, (0, 0), 1.5))

    for i in range(2, n - 2):
        y = fr["base"][i][0]
        du = dvv = None
        if has_dvd:
            if warp is None:
                best = max(range(len(dv)), key=lambda j: float(np.corrcoef(
                    cv2.resize(y, (96, 64)).ravel(), cv2.resize(dv[j][0], (96, 64)).ravel())[0, 1]))
                warp, ok = M.register(y, dv[best][0])
                if not ok:
                    has_dvd = False
            if has_dvd:
                reg = {j: cv2.warpAffine(dv[j][0], warp, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
                       for j in range(len(dv))}
                j = max(reg, key=lambda jj: float(np.corrcoef(y[crop][::4, ::4].ravel(),
                                                              reg[jj][crop][::4, ::4].ravel())[0, 1]))
                if float(np.corrcoef(y[crop][::2, ::2].ravel(), reg[j][crop][::2, ::2].ravel())[0, 1]) >= 0.9:
                    du = cv2.warpAffine(M.up(dv[j][1], 720, 480), warp, (W, H),
                                        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
                    dvv = cv2.warpAffine(M.up(dv[j][2], 720, 480), warp, (W, H),
                                         flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        ymov = np.maximum(np.abs(y - fr["base"][i - 1][0]), np.abs(y - fr["base"][i + 1][0]))
        moving = cv2.blur(ymov, (9, 9)) > 6
        flat = M.flat_mask(y)
        inner = np.zeros_like(flat)
        inner[crop] = True
        for k in cands:
            Y, Uc, Vc = fr[k][i]
            U, V = M.up(Uc, W, H), M.up(Vc, W, H)
            h = hf(U, V)
            res[k]["hf_detail"].append(float(h[~flat & inner].mean()))
            res[k]["hf_flat"].append(float(h[flat & inner].mean()) if (flat & inner).sum() > 2000 else np.nan)
            if du is not None:
                pair = [cv2.GaussianBlur(a, (0, 0), 1.5)[crop][::2, ::2] for a in (U, V, du, dvv)]
                res[k]["pairs"].append((pair, moving[crop][::2, ::2]))
            cc = M.cross_colour(M.Planes(Y, Uc, Vc))
            if cc is not None:
                res[k]["xc_excess"].append(cc["excess"])
            yp, up_, vp = fr[k][i - 1]
            st = cv2.blur(np.abs(Y - yp), (5, 5)) < 1.5
            dc = np.abs(Uc - up_) + np.abs(Vc - vp)
            stc = cv2.resize(st.astype(np.uint8), (dc.shape[1], dc.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
            res[k]["flicker"].append(float(dc[stc].mean()) if stc.sum() > 500 else np.nan)
            if moving.sum() > 2000:
                res[k]["edge_moving"].append(float(np.corrcoef((M.edge(U) + M.edge(V))[moving],
                                                               M.edge(Y)[moving])[0, 1]))
    out = {}
    for k, r in res.items():
        row = {m: (float(np.nanmean(r[m])) if r[m] and not np.all(np.isnan(r[m])) else None)
               for m in ("hf_detail", "hf_flat", "flicker", "edge_moving", "xc_excess")}
        if r["pairs"]:
            lu, lv, tu, tv = (np.concatenate([p[c].ravel() for p, _ in r["pairs"]]) for c in range(4))
            mv = np.concatenate([m.ravel() for _, m in r["pairs"]])
            e2 = ((tu - np.polyval(np.polyfit(lu, tu, 1), lu)) ** 2 + (tv - np.polyval(np.polyfit(lv, tv, 1), lv)) ** 2)
            row["dvd_err"] = float(np.sqrt(e2.mean()))
            row["dvd_err_moving"] = float(np.sqrt(e2[mv].mean())) if mv.sum() > 1000 else None
        out[k] = row
    return out


def main(clips: Path, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    path = outdir / "placement.json"
    results = json.loads(path.read_text()) if path.is_file() else {}
    meta = json.loads((clips / "clips.json").read_text())
    for name, info in sorted(meta.items()):
        if info.get("skipped") or name in results:
            continue
        results[name] = measure_clip(name, clips)
        path.write_text(json.dumps(results, indent=1))
        print(name, {k: round(v["hf_flat"] or 0, 3) for k, v in results[name].items()}, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))

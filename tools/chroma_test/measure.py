"""Chroma-only cleanup test on stack-master clips (outside the app; measurement only).

Usage: python measure.py <clips folder from cut_clips.py> <full TFM log of the episode> <pad frames> <out folder>
       [--sheet clip,clip,clip]   (needs VapourSynth with bestsource, bifrost, mvtools; opencv; fstk's src on PYTHONPATH)
       python measure.py --summary <out folder> [<out folder> ...]   (no VapourSynth needed)
First run: DS9 S01E03, 2026-12-12 (docs/findings in the project: FINDING-CHROMA-CLEANUP-TEST).

Clips cut without a DVD (cut_clips.py's no-DVD mode, CP219) are measured with the measures that need no DVD only;
the DVD columns are left out of their results and of the still sheet. The pad of an episode without a DVD is 0
unless its cadence script says otherwise (``Trim(src, N, None)`` in ``scripts/cadence-tfm-<slug>.vpy``).

Candidates change chroma only (luma is copied from the master and checked bit-identical):
  base     the master as it is
  fstk     fstk's present chroma-only temporal denoise in static areas (finish.py; strength 0.5, limit 2)
  bifrost  Bifrost temporal derainbow, interlaced (fields)
  mvdeg    MVTools motion-compensated chroma Degrain2 on same-parity fields (cross-colour flips phase each frame)
  bif+mv   Bifrost then mvdeg

Measured on frames where TFM matched the frame's own fields cleanly (code c, mic <= 40): those master frames are
whole film frames, so they can be compared with the DVD.

With the DVD (truth for colour; the DVD has no composite cross-colour):
  dvd_err, dvd_err_static, dvd_err_moving  chroma RMSE against the registered DVD frame, after a per-clip linear
                                           colour fit, at half resolution (moving = luma changed vs neighbours)
Without the DVD:
  xc            fstk's cross_colour_ratio (chroma activity where luma has detail / where flat); it rises when
                flat-area noise falls, so it cannot decide alone
  xc_excess     fstk's cross_colour excess (CP217): the same activity as codes above flat areas
  hf_detail, hf_flat   fine colour detail where luma has detail / is flat (rainbow shows in the first, noise in both)
  flicker       chroma change between consecutive frames where luma is static (cross-colour flips each frame)
  edge_moving   correlation of chroma and luma edge strength where luma moves (falls if colour smears)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np

try:
    import vapoursynth as vs
except ImportError:                    # --summary needs no VapourSynth
    vs = None

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from fstk.quality.frames import Planes
from fstk.quality.measure import cross_colour, flat_mask

core = vs.core if vs is not None else None
CLIPS = TFM = OUT = Path()
PAD = 0


def tfm_rows():
    rows = {}
    for line in TFM.read_text(errors="replace").splitlines():
        m = re.match(r"^\s*(\d+)\s+([a-z])\s*(?:[-+]\s*)?\[(\d+)\]", line)
        if m:
            rows[int(m.group(1))] = (m.group(2), int(m.group(3)))
    return rows


def fstk_static(clip, strength=0.5, limit=2.0):
    k = 1 << (clip.format.bits_per_sample - 8)
    prev, nxt = clip[0] + clip[:-1], clip[1:] + clip[-1]
    ly = [core.std.ShufflePlanes(c, 0, vs.GRAY) for c in (clip, prev, nxt)]
    act = core.std.Expr(ly, "x y - abs x z - abs max")
    cw, ch = clip.width >> clip.format.subsampling_w, clip.height >> clip.format.subsampling_h
    actc = core.resize.Bilinear(act, width=cw, height=ch)
    mask = core.std.ShufflePlanes([clip, actc, actc], [0, 0, 0], vs.YUV)
    lim, t = limit * k, 6 * k
    expr = f"a {t} < x y + z + 3 / x - {lim} min -{lim} max {strength} * x + x ?"
    return core.std.Expr([clip, prev, nxt, mask], ["x", expr, expr])


def mv_chroma(clip, thsadc=300):
    f = core.std.SeparateFields(clip, tff=False)
    outs = []
    for s in (f[::2], f[1::2]):
        sup = core.mv.Super(s, pel=2, sharp=2)
        vec = {(b, d): core.mv.Analyse(sup, isb=b, delta=d, blksize=16, overlap=8, truemotion=True)
               for b in (True, False) for d in (1, 2)}
        outs.append(core.mv.Degrain2(s, sup, vec[(True, 1)], vec[(False, 1)], vec[(True, 2)], vec[(False, 2)],
                                     thsad=400, thsadc=thsadc, plane=3))
    woven = core.std.DoubleWeave(core.std.Interleave(outs), tff=False)[::2]
    return core.std.SetFrameProps(woven, _FieldBased=1)


def chroma_only(base, cand):
    return core.std.ShufflePlanes([base, cand, cand], [0, 1, 2], vs.YUV)


def candidates(base):
    bif = core.bifrost.Bifrost(base, interlaced=True)
    return {"base": base, "fstk": chroma_only(base, fstk_static(base)), "bifrost": chroma_only(base, bif),
            "mvdeg": chroma_only(base, mv_chroma(base)), "bif+mv": chroma_only(base, mv_chroma(bif))}


def planes(frame):
    return [np.asarray(frame[i]).astype(np.float32) / 4 for i in range(3)]   # 10-bit -> 8-bit code scale


def up(c, w, h):
    return cv2.resize(c, (w, h), interpolation=cv2.INTER_LINEAR)


def edge(a):
    gx, gy = cv2.Sobel(a, cv2.CV_32F, 1, 0), cv2.Sobel(a, cv2.CV_32F, 0, 1)
    return np.hypot(gx, gy)


def register(ld_y, dvd_y):
    """Affine map from LD pixel to DVD pixel (for warpAffine with WARP_INVERSE_MAP), by ECC on half-size luma.
    Start: 1.0614 LD px per DVD px (4fsc vs 13.5 MHz), DVD row 0 at LD row 4.5, DVD col 4 at LD col 10."""
    s = 1 / 1.0614
    w = np.array([[s, 0, -5.75 * s], [0, 1, -4.5]], np.float32)
    half = np.array([[1, 1, 0.5], [1, 1, 0.5]], np.float32)
    a = cv2.resize(ld_y, (ld_y.shape[1] // 2, ld_y.shape[0] // 2), interpolation=cv2.INTER_AREA)
    b = cv2.resize(dvd_y, (dvd_y.shape[1] // 2, dvd_y.shape[0] // 2), interpolation=cv2.INTER_AREA)
    try:
        _, wh = cv2.findTransformECC(a, b, w * half, cv2.MOTION_AFFINE,
                                     (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-6), None, 5)
    except cv2.error:
        return w, False
    return (wh / half).astype(np.float32), True


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    meta = json.loads((CLIPS / "clips.json").read_text())
    rows = tfm_rows()
    results = {}
    for name, info in sorted(meta.items()):
        if info.get("skipped"):
            continue
        start = info["master_frame"]
        base = core.std.SetFrameProps(core.bs.VideoSource(str(CLIPS / f"{name}.mkv")), _FieldBased=1)
        has_dvd = info.get("dvd_first") is not None and (CLIPS / f"{name}-dvd.mkv").is_file()
        dvd = core.bs.VideoSource(str(CLIPS / f"{name}-dvd.mkv")) if has_dvd else None
        cands = candidates(base)
        clean = [i for i in range(4, base.num_frames - 4)
                 if rows.get(start + i - PAD, ("x", 999))[0] == "c" and rows[start + i - PAD][1] <= 40]
        fr = {k: [planes(c.get_frame(i)) for i in range(base.num_frames)] for k, c in cands.items()}
        # luma must be bit-identical
        for k in fr:
            assert all(np.array_equal(fr[k][i][0], fr["base"][i][0]) for i in range(base.num_frames)), k
        dv = ([[np.asarray(f[p]).astype(np.float32) for p in range(3)] for f in
               (dvd.get_frame(j) for j in range(dvd.num_frames))] if has_dvd else [])
        H, W = fr["base"][0][0].shape
        res = {k: {"xc": [], "xc_excess": [], "flicker": [], "edge_moving": [], "pairs": [], "hf_detail": [],
                   "hf_flat": []} for k in cands}
        res["dvd"] = {"hf_detail": [], "hf_flat": []}
        warp = None
        crop = (slice(24, H - 24), slice(32, W - 32))
        for i in clean:
            y = fr["base"][i][0]
            # DVD frame: best luma match among the window (after registration)
            if has_dvd and warp is None:
                best = max(range(len(dv)), key=lambda j: float(np.corrcoef(
                    cv2.resize(y, (96, 64)).ravel(), cv2.resize(dv[j][0], (96, 64)).ravel())[0, 1]))
                warp, ok = register(y, dv[best][0])
                if not ok:
                    break
            du = dvv = None
            if has_dvd:
                reg = {}
                for j in range(len(dv)):
                    reg[j] = cv2.warpAffine(dv[j][0], warp, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
                j = max(reg, key=lambda jj: float(np.corrcoef(y[crop][::4, ::4].ravel(),
                                                              reg[jj][crop][::4, ::4].ravel())[0, 1]))
                ncc = float(np.corrcoef(y[crop][::2, ::2].ravel(), reg[j][crop][::2, ::2].ravel())[0, 1])
                if ncc < 0.9:
                    continue
                du = cv2.warpAffine(up(dv[j][1], 720, 480), warp, (W, H),
                                    flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
                dvv = cv2.warpAffine(up(dv[j][2], 720, 480), warp, (W, H),
                                     flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            ymov = np.maximum(np.abs(y - fr["base"][i - 1][0]), np.abs(y - fr["base"][i + 1][0]))
            moving = cv2.blur(ymov, (9, 9)) > 6
            flat = flat_mask(y)
            detail = ~flat
            inner = np.zeros_like(flat)
            inner[crop] = True

            def hf(u, v):
                return np.abs(u - cv2.GaussianBlur(u, (0, 0), 1.5)) + np.abs(v - cv2.GaussianBlur(v, (0, 0), 1.5))
            if has_dvd:
                hd = hf(du, dvv)
                res["dvd"]["hf_detail"].append(float(hd[detail & inner].mean()))
                res["dvd"]["hf_flat"].append(float(hd[flat & inner].mean()) if (flat & inner).sum() > 2000
                                             else np.nan)
            for k in cands:
                Y, U, V = fr[k][i]
                U, V = up(U, W, H), up(V, W, H)
                h = hf(U, V)
                res[k]["hf_detail"].append(float(h[detail & inner].mean()))
                res[k]["hf_flat"].append(float(h[flat & inner].mean()) if (flat & inner).sum() > 2000 else np.nan)
                if has_dvd:
                    # half-resolution comparison: the DVD's own chroma is 4:2:0 MPEG-2
                    pair = [cv2.GaussianBlur(a, (0, 0), 1.5)[crop][::2, ::2] for a in (U, V, du, dvv)]
                    res[k]["pairs"].append((pair, moving[crop][::2, ::2]))
                cc = cross_colour(Planes(Y, fr[k][i][1], fr[k][i][2]))
                res[k]["xc"].append(None if cc is None else cc["ratio"])
                res[k]["xc_excess"].append(None if cc is None else cc["excess"])
                yp, up_, vp = fr[k][i - 1]
                st = cv2.blur(np.abs(Y - yp), (5, 5)) < 1.5
                dc = np.abs(fr[k][i][1] - up_) + np.abs(fr[k][i][2] - vp)
                stc = cv2.resize(st.astype(np.uint8), (dc.shape[1], dc.shape[0]), interpolation=cv2.INTER_NEAREST) > 0
                res[k]["flicker"].append(float(dc[stc].mean()) if stc.sum() > 500 else np.nan)
                ce = edge(U) + edge(V)
                ye = edge(Y)
                if moving.sum() > 2000:
                    res[k]["edge_moving"].append(float(np.corrcoef(ce[moving], ye[moving])[0, 1]))
        clip_res = ({"dvd": {m: float(np.nanmean(res["dvd"][m])) if res["dvd"][m] else None
                             for m in ("hf_detail", "hf_flat")}} if has_dvd else {})
        for k, r in res.items():
            if k == "dvd" or not r["hf_detail"] or (has_dvd and not r["pairs"]):
                continue
            row = {}
            if has_dvd:
                # one linear colour fit per clip and candidate (LD -> DVD), then the residual
                lu = np.concatenate([p[0].ravel() for p, _ in r["pairs"]])
                lv = np.concatenate([p[1].ravel() for p, _ in r["pairs"]])
                tu = np.concatenate([p[2].ravel() for p, _ in r["pairs"]])
                tv = np.concatenate([p[3].ravel() for p, _ in r["pairs"]])
                mv = np.concatenate([m.ravel() for _, m in r["pairs"]])
                eu = tu - np.polyval(np.polyfit(lu, tu, 1), lu)
                ev = tv - np.polyval(np.polyfit(lv, tv, 1), lv)
                e2 = eu ** 2 + ev ** 2
                row = {"dvd_err": float(np.sqrt(e2.mean())),
                       "dvd_err_static": float(np.sqrt(e2[~mv].mean())) if (~mv).sum() else None,
                       "dvd_err_moving": float(np.sqrt(e2[mv].mean())) if mv.sum() > 1000 else None}
            xs = [x for x in r["xc"] if x is not None]
            xe = [x for x in r["xc_excess"] if x is not None]
            clip_res[k] = {**row,
                           "xc": float(np.nanmedian(xs)) if xs else None,
                           "xc_excess": float(np.nanmedian(xe)) if xe else None,
                           "flicker": float(np.nanmean(r["flicker"])) if r["flicker"] else None,
                           "edge_moving": float(np.nanmean(r["edge_moving"])) if r["edge_moving"] else None,
                           "hf_detail": float(np.nanmean(r["hf_detail"])),
                           "hf_flat": float(np.nanmean(r["hf_flat"])),
                           "frames": len(r["hf_detail"])}
        results[name] = clip_res
        print(name, len(clean), {k: round(v.get("hf_detail") or 0, 3) for k, v in clip_res.items()}, flush=True)
        (OUT / "results.json").write_text(json.dumps(results, indent=1))


def sheet(names):
    """Still sheet: master, MVTools cleanup, aligned DVD (when the clips have one), and the fine colour variation
    (x4) before and after."""
    meta = json.loads((CLIPS / "clips.json").read_text())
    rows = tfm_rows()
    tiles = []

    def rgb(clip, i):
        f = core.resize.Bicubic(clip, format=vs.RGB24, matrix_in_s="170m").get_frame(i)
        return np.dstack([np.asarray(f[p]) for p in (2, 1, 0)])

    def variation(clip, i):
        f = clip.get_frame(i)
        w, h = clip.width, clip.height
        u, v = (cv2.resize(np.asarray(f[p]).astype(np.float32) / 4, (w, h)) for p in (1, 2))
        g = np.clip(128 + 4 * (u - cv2.GaussianBlur(u, (0, 0), 6)), 0, 255)
        r = np.clip(128 + 4 * (v - cv2.GaussianBlur(v, (0, 0), 6)), 0, 255)
        return np.dstack([g, g, r]).astype(np.uint8)

    for name in names:
        start = meta[name]["master_frame"]
        base = core.std.SetFrameProps(core.bs.VideoSource(str(CLIPS / f"{name}.mkv")), _FieldBased=1)
        mv = chroma_only(base, mv_chroma(base))
        i = next(i for i in range(10, base.num_frames - 8)
                 if rows.get(start + i - PAD, ("x", 99))[0] == "c" and rows[start + i - PAD][1] <= 40)
        ys, xs = slice(120, 360), slice(200, 560)
        row = [rgb(base, i)[ys, xs], rgb(mv, i)[ys, xs]]
        if meta[name].get("dvd_first") is not None:
            dvd = core.bs.VideoSource(str(CLIPS / f"{name}-dvd.mkv"))
            y = planes(base.get_frame(i))[0]
            dv = [np.asarray(dvd.get_frame(j)[0]).astype(np.float32) for j in range(dvd.num_frames)]
            best = max(range(len(dv)), key=lambda j: float(np.corrcoef(cv2.resize(y, (96, 64)).ravel(),
                                                                        cv2.resize(dv[j], (96, 64)).ravel())[0, 1]))
            w, _ = register(y, dv[best])
            d = core.resize.Bicubic(dvd, format=vs.RGB24, matrix_in_s="170m").get_frame(best)
            drgb = cv2.warpAffine(np.dstack([np.asarray(d[p]) for p in (2, 1, 0)]), w, (base.width, base.height),
                                  flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
            row.append(drgb[ys, xs])
        row += [variation(base, i)[ys, xs], variation(mv, i)[ys, xs]]
        tiles.append(np.hstack([np.pad(x, ((4, 4), (4, 4), (0, 0)), constant_values=40) for x in row]))
    out = np.vstack(tiles)
    head = np.full((40, out.shape[1], 3), 30, np.uint8)
    labels = ["LaserDisc master", "MVTools colour cleanup", "DVD (aligned)", "colour variation x4: master",
              "colour variation x4: cleaned"]
    if out.shape[1] < 5 * 368:                          # clips without a DVD: no DVD column
        labels.remove("DVD (aligned)")
    for k, label in enumerate(labels):
        cv2.putText(head, label, (8 + k * 368, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1, cv2.LINE_AA)
    cv2.imwrite(str(OUT / "stills.png"), np.vstack([head, out]))


#: the measures summarised, and which way is better (+1: higher is better, -1: lower is better)
MEASURES = (("hf_detail", -1), ("hf_flat", -1), ("flicker", -1), ("edge_moving", +1), ("xc_excess", -1),
            ("xc", 0), ("dvd_err", -1), ("dvd_err_moving", -1))


def summarize(outs: list[Path]) -> dict:
    """Mean of each measure per candidate over every clip of each results.json, and the change from the master
    (base), for setting the thresholds of a DVD-free rule. ``detail_over_flat`` of the master tells rainbow (fine
    colour where luma has detail, well above 1) from colour noise (about the same everywhere)."""
    out = {}
    for folder in outs:
        results = json.loads((Path(folder) / "results.json").read_text())
        cands = sorted({k for r in results.values() for k in r if k != "dvd"})
        table = {}
        for k in cands:
            row = {}
            for m, _ in MEASURES:
                vals = [r[k][m] for r in results.values() if k in r and r[k].get(m) is not None]
                if vals:
                    row[m] = round(float(np.nanmean(vals)), 4)
            table[k] = row
        for k, row in table.items():
            if k != "base":
                row["change_vs_base_pct"] = {m: round(100 * (v - table["base"][m]) / abs(table["base"][m]), 1)
                                             for m, v in row.items() if m in table["base"] and table["base"][m]}
        base = table.get("base", {})
        dvd = [r["dvd"] for r in results.values()
               if (r.get("dvd") or {}).get("hf_detail") is not None and r["dvd"].get("hf_flat") is not None]
        out[Path(folder).name] = {
            "clips": len(results), "with_dvd": bool(dvd), "candidates": table,
            "detail_over_flat": (round(base["hf_detail"] / base["hf_flat"], 3)
                                 if base.get("hf_detail") and base.get("hf_flat") else None),
            "dvd_detail_over_flat": (round(float(np.nanmean([d["hf_detail"] for d in dvd]))
                                           / float(np.nanmean([d["hf_flat"] for d in dvd])), 3) if dvd else None)}
    return out


def summary_markdown(summary: dict) -> str:
    lines = []
    for name, s in summary.items():
        lines += [f"## {name} ({s['clips']} clips, {'with' if s['with_dvd'] else 'without'} a DVD)", "",
                  f"Master detail/flat fine colour: {s['detail_over_flat']}"
                  + (f" (DVD {s['dvd_detail_over_flat']})" if s["dvd_detail_over_flat"] else ""), ""]
        ms = [m for m, _ in MEASURES if any(m in row for row in s["candidates"].values())]
        lines += ["| candidate | " + " | ".join(ms) + " |", "|---|" + "---|" * len(ms)]
        for k, row in s["candidates"].items():
            ch = row.get("change_vs_base_pct", {})
            cells = [f"{row[m]}" + (f" ({ch[m]:+.0f}%)" if m in ch else "") if m in row else "–" for m in ms]
            lines.append(f"| {k} | " + " | ".join(cells) + " |")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    import argparse

    if len(sys.argv) > 1 and sys.argv[1] == "--summary":
        folders = [Path(p) for p in sys.argv[2:]]
        s = summarize(folders)
        text = summary_markdown(s)
        print(text)
        if len(folders) == 1:
            (folders[0] / "summary.json").write_text(json.dumps(s, indent=1))
            (folders[0] / "summary.md").write_text(text)
        sys.exit(0)
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("clips", type=Path)
    ap.add_argument("tfm_log", type=Path)
    ap.add_argument("pad", type=int)
    ap.add_argument("out", type=Path)
    ap.add_argument("--sheet", default="", help="comma-separated clip names for a still sheet")
    a = ap.parse_args()
    CLIPS, TFM, PAD, OUT = a.clips, a.tfm_log, a.pad, a.out
    main()
    if a.sheet:
        sheet([n for n in a.sheet.split(",") if n])

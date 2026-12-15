"""Cut short stretches of a stack master (and the matching DVD moments, when there is a DVD), for measure.py.

Usage:
  with a DVD:  python cut_clips.py <stack master .mkv> <DVD .mkv> <dvd-alignment .tsv from the probe folder> <out>
  no DVD:      python cut_clips.py <stack master .mkv> <out>
  options:     [--count 24] [--frames 48]

The master is cut by stream copy (FFV1, every frame a key frame).

With a DVD, the DVD window (the aligned position, 12 frames before to 12 after the stretch) is decoded at 29.97 with
its pulldown honoured and kept as FFV1; the stretches are spread over the aligned part of the master.

Without a DVD (CP219: single-capture and non-Trek discs), the stretches are spread over the master leaving out its
first and last 1,500 frames (logos, titles, credits). A stretch is moved on (by its own length, up to 8 times) when
it holds a scene cut or is mostly black: a cut makes every frame-to-frame measure jump, and black has no colour to
measure. ffmpeg's ``scdet`` and ``signalstats`` decide, on the stretch itself.

Resumable: a stretch already in clips.json is skipped. Write to a local disk: a slow share makes this take minutes
per clip.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

FPS = 30000 / 1001
EDGE = 1500             # frames left out at each end (without a DVD: of the master; with one: of its aligned part)
CUT_SCORE = 10.0        # scdet's score (0-100) above which two frames belong to different shots
DARK_Y = 24             # mean 8-bit luma below which a frame counts as black
MOVES = 8


def master_frames(master: Path) -> int:
    """Frames of the master from its duration (FFV1 masters are constant frame rate)."""
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(master)], capture_output=True, text=True, check=True).stdout
    return int(float(out.strip()) * FPS)


def stretch_problem(master: Path, start: int, frames: int) -> str:
    """Why a stretch is no good for the measures ("" when it is): a scene cut inside it, or mostly black."""
    res = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start / FPS:.6f}", "-i", str(master), "-map", "0:v:0",
                          "-frames:v", str(frames), "-vf",
                          "scale=360:-2,signalstats,scdet=threshold=0,metadata=print:file=-",
                          "-f", "null", "-"], capture_output=True, text=True)
    text = res.stdout + res.stderr
    cuts = [float(x) for x in re.findall(r"lavfi\.scd\.score=([\d.]+)", text)][1:]   # the first has no neighbour
    dark = [float(x) for x in re.findall(r"lavfi\.signalstats\.YAVG=([\d.]+)", text)]
    if res.returncode != 0 or not dark:
        return f"not readable (ffmpeg exit {res.returncode})"
    if cuts and max(cuts) > CUT_SCORE:
        return f"scene cut (score {max(cuts):.0f})"
    if sum(1 for y in dark if y < DARK_Y) > len(dark) / 2:
        return "mostly black"
    return ""


def cut_master(master: Path, start: int, frames: int, out: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start / FPS:.6f}", "-i", str(master), "-map", "0:v:0",
                    "-c", "copy", "-frames:v", str(frames), str(out)], check=True)


def with_dvd(a, master: Path, dvd: Path, alignment: Path, meta: dict, meta_path: Path) -> None:
    # the probe writes it with Windows line endings on Windows (S01E01, 2026-12-14): fields are stripped. A two-part
    # episode sharing one DVD file (S01E01/E02 "Emissary") needs nothing more: each part's alignment is measured
    # against the whole DVD, so the second part's offsets already start where the first part ends.
    rows = [[f.strip() for f in line.split("\t")] for line in alignment.read_text().splitlines()[1:] if line.strip()]
    al = np.array([(int(r[0]), float(r[3])) for r in rows if len(r) > 8 and r[8] == "matched" and r[3]])
    lo, hi = int(al[0, 0]) + EDGE, int(al[-1, 0]) - EDGE
    for k in np.linspace(lo, hi, a.count).astype(int):
        name = f"m{k:05d}"
        if name in meta:
            continue
        cut_master(master, int(k), a.frames, a.out / f"{name}.mkv")
        d = int(np.rint(k + np.interp(k, al[:, 0], al[:, 1])))
        first = max(0, d - 12)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{first / FPS:.6f}", "-i", str(dvd), "-map", "0:v:0",
                        "-vf", "fps=30000/1001", "-frames:v", str(a.frames + 24), "-c:v", "ffv1", "-level", "3",
                        str(a.out / f"{name}-dvd.mkv")], check=True)
        meta[name] = {"master_frame": int(k), "dvd_first": first, "frames": a.frames}
        meta_path.write_text(json.dumps(meta, indent=1))
        print(name, flush=True)


def without_dvd(a, master: Path, meta: dict, meta_path: Path) -> None:
    total = master_frames(master)
    lo, hi = EDGE, total - EDGE - a.frames * (MOVES + 1)
    if hi <= lo:
        raise SystemExit(f"{master.name} has {total} frames: too short for stretches without its first and last "
                         f"{EDGE}")
    planned = [int(k) for k in np.linspace(lo, hi, a.count)]
    done = {int(v.get("planned", v["master_frame"])) for v in meta.values()}
    for k in planned:
        if k in done:
            continue
        start, why = k, ""
        for _ in range(MOVES + 1):
            why = stretch_problem(master, start, a.frames)
            if not why:
                break
            start += a.frames
        if why:
            print(f"m{k:05d}: skipped, every try had a problem (last: {why})", flush=True)
            meta[f"skipped-{k}"] = {"planned": k, "master_frame": start, "skipped": why}
            meta_path.write_text(json.dumps(meta, indent=1))
            continue
        name = f"m{start:05d}"
        cut_master(master, start, a.frames, a.out / f"{name}.mkv")
        meta[name] = {"master_frame": start, "planned": k, "dvd_first": None, "frames": a.frames}
        meta_path.write_text(json.dumps(meta, indent=1))
        print(name + ("" if start == k else f" (moved from {k})"), flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", type=Path, nargs="+",
                    help="master dvd alignment out (with a DVD) or master out (without one)")
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument("--frames", type=int, default=48)
    a = ap.parse_args()
    if len(a.paths) == 4:
        master, dvd, alignment, a.out = a.paths
    elif len(a.paths) == 2:
        (master, a.out), dvd, alignment = a.paths, None, None
    else:
        ap.error("give master dvd alignment out, or master out")
    a.out.mkdir(parents=True, exist_ok=True)
    meta_path = a.out / "clips.json"
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {}
    if any(v.get("dvd_first") is None for v in meta.values()) != (dvd is None) and meta:
        raise SystemExit(f"{meta_path} was made {'without' if dvd else 'with'} a DVD: use another out folder")
    if dvd is None:
        without_dvd(a, master, meta, meta_path)
    else:
        with_dvd(a, master, dvd, alignment, meta, meta_path)


if __name__ == "__main__":
    main()

"""Cut short stretches of a stack master and the matching DVD moments, for measure.py (outside the app).

Usage: python cut_clips.py <stack master .mkv> <DVD .mkv> <dvd-alignment .tsv from the probe folder> <out folder>
       [--count 24] [--frames 48]
The master is cut by stream copy (FFV1, every frame a key frame); the DVD window (the aligned position, 12 frames
before to 12 after the stretch) is decoded at 29.97 with its pulldown honoured and kept as FFV1. Resumable: a
stretch already in clips.json is skipped. Write to a local disk: a slow share makes this take minutes per clip.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np

FPS = 30000 / 1001


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("master", type=Path)
    ap.add_argument("dvd", type=Path)
    ap.add_argument("alignment", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--count", type=int, default=24)
    ap.add_argument("--frames", type=int, default=48)
    a = ap.parse_args()
    rows = [line.split("\t") for line in a.alignment.read_text().splitlines()[1:]]
    al = np.array([(int(r[0]), float(r[3])) for r in rows if r[8] == "matched"])
    a.out.mkdir(parents=True, exist_ok=True)
    meta_path = a.out / "clips.json"
    meta = json.loads(meta_path.read_text()) if meta_path.is_file() else {}
    lo, hi = int(al[0, 0]) + 1500, int(al[-1, 0]) - 1500
    for k in np.linspace(lo, hi, a.count).astype(int):
        name = f"m{k:05d}"
        if name in meta:
            continue
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{k / FPS:.6f}", "-i", str(a.master), "-map", "0:v:0",
                        "-c", "copy", "-frames:v", str(a.frames), str(a.out / f"{name}.mkv")], check=True)
        d = int(np.rint(k + np.interp(k, al[:, 0], al[:, 1])))
        first = max(0, d - 12)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{first / FPS:.6f}", "-i", str(a.dvd), "-map", "0:v:0",
                        "-vf", "fps=30000/1001", "-frames:v", str(a.frames + 24), "-c:v", "ffv1", "-level", "3",
                        str(a.out / f"{name}-dvd.mkv")], check=True)
        meta[name] = {"master_frame": int(k), "dvd_first": first, "frames": a.frames}
        meta_path.write_text(json.dumps(meta, indent=1))
        print(name, flush=True)


if __name__ == "__main__":
    main()

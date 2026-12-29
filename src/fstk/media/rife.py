"""Redrawing a frame from the frames on either side of it with RIFE 4.25 (ADR 0047).

RIFE is a small trained network that estimates the motion between two pictures and draws the one in between. It runs here
on the processor through ``ncnn`` (a pip package with builds for Windows, Linux and the Mac): about half a second a frame,
no graphics card, the same everywhere up to rounding. The model ships with the app (``data/rife``, MIT).

* The model file names a layer ``rife.Warp`` that only the RIFE programs have. ``without_warp`` writes it as layers ncnn
  has itself (``GridSample``), so no program of theirs is needed. Checked against ``rife-ncnn-vulkan`` on three frame pairs:
  0.33 to 0.37 of 255 apart on average, which is its rounding to 8 bits. This one works in 16 bits.
* It runs in a process of its own (``python -m fstk.media.rife``): ncnn brings its own threads and native code.
"""
from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

from fstk.core.errors import ToolError

NAME = "RIFE 4.25"
MODEL = Path(__file__).resolve().parents[1] / "data" / "rife"
SHA256 = {"flownet.param": "6ba231fb00e4ae82b120f938d9b2df91db32fbf322bd110f29450efaf61848d6",
          "flownet.bin": "10de487a095e61cb2971c39e3b5e17005a70fba6201c77fb96e063f4423b583f"}
PAD = 64                     # the network halves the picture six times
TIMEOUT_S = 600.0


def without_warp(param: str) -> str:
    """The model's layer list with every ``rife.Warp`` (sample ``image`` at each pixel plus ``flow``, bilinear, edges
    repeated) as ncnn's own layers. Two inputs are added: ``grid``, each pixel's place from -1 to 1, and ``unit``, one
    pixel's share of that."""
    lines = param.splitlines()
    rows = [line.split() for line in lines[2:] if line.strip()]
    n = sum(r[0] == "rife.Warp" for r in rows)
    out = []
    for name in ("grid", "unit"):
        out += [["Input", name, "0", "1", name],
                ["Split", f"split_{name}", "1", str(n), name, *(f"{name}_{i}" for i in range(n))]]
    i = 0
    for r in rows:
        if r[0] != "rife.Warp":
            out.append(r)
            continue
        image, flow, top = r[4:7]
        out += [["BinaryOp", f"warp_mul_{i}", "2", "1", flow, f"unit_{i}", f"warp_m_{i}", "0=2"],
                ["BinaryOp", f"warp_add_{i}", "2", "1", f"warp_m_{i}", f"grid_{i}", f"warp_a_{i}", "0=0"],
                # bilinear, edges repeated, corners at -1 and 1, the grid's two values as two planes
                ["GridSample", f"warp_sample_{i}", "2", "1", image, f"warp_a_{i}", top, "0=1", "1=2", "2=1", "3=1"]]
        i += 1
    blobs = {b for r in out for b in r[4 + int(r[2]):4 + int(r[2]) + int(r[3])]}
    return "\n".join([lines[0], f"{len(out)} {len(blobs)}", *(" ".join(r) for r in out)]) + "\n"


@lru_cache(maxsize=1)
def problem() -> str:
    """Why RIFE cannot be used here ("" when it can). Does not load it."""
    if importlib.util.find_spec("ncnn") is None:
        return "its package (ncnn) is not installed on this computer"
    for name in SHA256:
        if not (MODEL / name).is_file():
            return f"its model is missing ({name})"
    return ""


def _net(threads: int):
    import ncnn

    data = {name: (MODEL / name).read_bytes() for name in SHA256}
    for name, want in SHA256.items():
        if hashlib.sha256(data[name]).hexdigest() != want:
            raise ToolError(f"RIFE's model file {name} is damaged")
    net = ncnn.Net()
    opt = net.opt
    opt.use_vulkan_compute = False
    opt.num_threads = threads
    # full precision everywhere: half precision, where a processor has it (Apple's), gives slightly other pictures
    opt.use_fp16_packed = opt.use_fp16_storage = opt.use_fp16_arithmetic = opt.use_bf16_storage = False
    if net.load_param_mem(without_warp(data["flownet.param"].decode("ascii"))) != 0:
        raise ToolError("RIFE's model could not be read (layers)")
    here = os.getcwd()
    try:
        os.chdir(MODEL)          # by its bare name: ncnn opens no path with other letters than ASCII on Windows
        rc = net.load_model("flownet.bin")
    finally:
        os.chdir(here)
    if rc != 0:
        raise ToolError("RIFE's model could not be read (weights)")
    return net


def draw(before: np.ndarray, after: np.ndarray, times: list[float], *, threads: int | None = None, net=None) -> np.ndarray:
    """The pictures at ``times`` (0 = ``before``, 1 = ``after``) between two RGB ``uint16`` pictures: (n, h, w, 3).
    ``net``: the model already loaded, when many pairs are drawn."""
    import ncnn

    if before.shape != after.shape or before.ndim != 3 or before.shape[2] != 3 or before.dtype != np.uint16:
        raise ToolError(f"RIFE needs two RGB pictures of one size in 16 bits, got {before.shape} and {after.shape}")
    net = net or _net(threads or max(1, min(4, os.cpu_count() or 1)))
    h, w = before.shape[:2]
    full_h, full_w = -(-h // PAD) * PAD, -(-w // PAD) * PAD

    def planes(img: np.ndarray) -> np.ndarray:
        x = np.pad(img, ((0, full_h - h), (0, full_w - w), (0, 0)), "edge").transpose(2, 0, 1)
        return np.ascontiguousarray(x.astype(np.float32) / 65535.0)

    xs, ys = np.linspace(-1, 1, full_w, dtype=np.float32), np.linspace(-1, 1, full_h, dtype=np.float32)
    grid = np.ascontiguousarray(np.stack([np.tile(xs, (full_h, 1)), np.tile(ys[:, None], (1, full_w))]))
    unit = np.stack([np.full((full_h, full_w), 2.0 / (full_w - 1), np.float32),
                     np.full((full_h, full_w), 2.0 / (full_h - 1), np.float32)])
    fixed = {"in0": planes(before), "in1": planes(after), "grid": grid, "unit": unit}
    out = []
    for t in times:
        ex = net.create_extractor()
        for name, x in {**fixed, "in2": np.full((1, full_h, full_w), t, np.float32)}.items():
            if ex.input(name, ncnn.Mat(x).clone()) != 0:
                raise ToolError(f"RIFE did not take its input {name}")
        rc, got = ex.extract("out0")
        img = np.array(got) if rc == 0 else np.zeros(0)
        if img.shape != (3, full_h, full_w) or not np.isfinite(img).all():
            raise ToolError(f"RIFE gave no picture (code {rc}, shape {img.shape})")
        out.append(np.rint(np.clip(img.transpose(1, 2, 0)[:h, :w], 0, 1) * 65535).astype(np.uint16))
    return np.stack(out)


def between(before: np.ndarray, after: np.ndarray, count: int, *, work: Path, log_path: Path | None = None,
            cancel=None) -> list[np.ndarray]:
    """``count`` pictures evenly spaced between two (RGB ``uint16``), drawn in a process of their own."""
    from fstk.tools import process

    why = problem()
    if why:
        raise ToolError(f"{NAME} cannot be used: {why}")
    work.mkdir(parents=True, exist_ok=True)
    src, dst = work / "rife-in.npy", work / "rife-out.npy"
    np.save(src, np.stack([before, after]))
    dst.unlink(missing_ok=True)
    code = str(Path(__file__).resolve().parents[2])          # the folder this app's own code is in
    env = {"PYTHONPATH": os.pathsep.join(p for p in (code, os.environ.get("PYTHONPATH", "")) if p)}
    try:
        res = process.run([sys.executable, "-m", "fstk.media.rife", str(src), str(dst), str(count)], env=env,
                          log_path=log_path, timeout=TIMEOUT_S, cancel=cancel)
        if res.returncode != 0 or not dst.is_file():
            raise ToolError(f"{NAME} failed: {res.describe()}")
        got = np.load(dst)
    finally:
        src.unlink(missing_ok=True)
        dst.unlink(missing_ok=True)
    if got.shape != (count, *before.shape) or got.dtype != np.uint16:
        raise ToolError(f"{NAME} gave {got.shape} {got.dtype}, not {count} picture(s) of {before.shape}")
    return list(got)


def series(pictures: np.ndarray, wanted: list[tuple[int, float]], *, work: Path, log_path: Path | None = None,
           cancel=None) -> np.ndarray:
    """One picture for each (i, share) of ``wanted``: ``share`` of the way from picture i to the next one of ``pictures``
    (n, h, w, 3; RGB ``uint16``). One process draws them all."""
    from fstk.tools import process

    why = problem()
    if why:
        raise ToolError(f"{NAME} cannot be used: {why}")
    if not wanted:
        return np.empty((0, *pictures.shape[1:]), np.uint16)
    work.mkdir(parents=True, exist_ok=True)
    src, jobs, dst = work / "rife-pictures.npy", work / "rife-wanted.npy", work / "rife-drawn.npy"
    np.save(src, pictures)
    np.save(jobs, np.array(wanted, np.float64))
    dst.unlink(missing_ok=True)
    code = str(Path(__file__).resolve().parents[2])
    env = {"PYTHONPATH": os.pathsep.join(p for p in (code, os.environ.get("PYTHONPATH", "")) if p)}
    try:
        res = process.run([sys.executable, "-m", "fstk.media.rife", "--series", str(src), str(jobs), str(dst)], env=env,
                          log_path=log_path, timeout=TIMEOUT_S + 10.0 * len(wanted), cancel=cancel)
        if res.returncode != 0 or not dst.is_file():
            raise ToolError(f"{NAME} failed: {res.describe()}")
        got = np.load(dst)
    finally:
        for p in (src, jobs, dst):
            p.unlink(missing_ok=True)
    if got.shape != (len(wanted), *pictures.shape[1:]) or got.dtype != np.uint16:
        raise ToolError(f"{NAME} gave {got.shape} {got.dtype}, not {len(wanted)} picture(s) of {pictures.shape[1:]}")
    return got


def main(argv: list[str]) -> int:
    if argv[0] == "--series":
        pictures, wanted = np.load(argv[1], mmap_mode="r"), np.load(argv[2])
        net = _net(max(1, min(4, os.cpu_count() or 1)))
        np.save(argv[3], np.stack([draw(np.array(pictures[int(i)]), np.array(pictures[int(i) + 1]), [float(t)], net=net)[0]
                                   for i, t in wanted]))
        return 0
    src, dst, count = Path(argv[0]), Path(argv[1]), int(argv[2])
    before, after = np.load(src)
    np.save(dst, draw(before, after, [k / (count + 1) for k in range(1, count + 1)]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

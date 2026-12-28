"""RIFE as the app runs it: ncnn on the processor, the model that ships with the app (ADR 0047)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from fstk.core.errors import ToolError
from fstk.media import rife

ROOT = Path(__file__).parents[2]
needs_ncnn = pytest.mark.skipif(bool(rife.problem()), reason=rife.problem())


def test_the_model_ships_unmodified_with_its_licenses():
    for name, want in rife.SHA256.items():
        assert hashlib.sha256((rife.MODEL / name).read_bytes()).hexdigest() == want, name
    text = (rife.MODEL / "README.txt").read_text(encoding="utf-8")
    assert "Copyright (c) 2021 hzwer" in text and "Copyright (c) 2020 nihui" in text
    meta = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "ncnn==" in meta and '"data/rife/*"' in meta


def test_the_layer_only_rifes_programs_have_is_written_with_ncnns_own():
    old = (rife.MODEL / "flownet.param").read_text(encoding="ascii")
    new = rife.without_warp(old)
    rows = [r.split() for r in new.splitlines()[2:]]
    assert "rife.Warp" in old and "rife.Warp" not in new
    assert sum(r[0] == "GridSample" for r in rows) == old.count("rife.Warp ")
    layers, blobs = map(int, new.splitlines()[1].split())
    made = [b for r in rows for b in r[4 + int(r[2]):4 + int(r[2]) + int(r[3])]]
    used = [b for r in rows for b in r[4:4 + int(r[2])]]
    assert layers == len(rows) and blobs == len(made) == len(set(made))
    assert set(used) <= set(made) and len(used) == len(set(used))          # every result is read once, as ncnn wants


def _scene(at: int, h: int = 180, w: int = 300) -> np.ndarray:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.stack([110 + 40 * np.sin(x / 21), 100 + 40 * np.cos(y / 17), 120 + 30 * np.sin((x + y) / 31)], -1)
    img[60:120, at:at + 60] = (225, 190, 60)
    return (np.clip(img, 0, 255) * 257).astype(np.uint16)


@needs_ncnn
def test_it_draws_the_picture_in_between(tmp_path):
    before, after, real = _scene(100), _scene(116), _scene(108)
    (got,) = rife.between(before, after, 1, work=tmp_path / "w")
    assert got.dtype == np.uint16 and got.shape == before.shape

    def off(img):
        return float(np.abs(img.astype(float) - real).mean() / 257)

    blend = (before.astype(float) + after) / 2
    assert off(got) < 1.5 and off(got) < off(blend) / 2 < off(before)
    assert list((tmp_path / "w").iterdir()) == []                          # nothing left behind


@needs_ncnn
def test_several_in_a_row_move_evenly(tmp_path):
    got = rife.between(_scene(100), _scene(124), 3, work=tmp_path)
    edges = [int(np.argmax(img[90, :, 0] > 200 * 257)) for img in got]
    assert all(abs(e - want) <= 2 for e, want in zip(edges, (106, 112, 118), strict=True)), edges


def test_what_does_not_fit_is_refused(tmp_path, monkeypatch):
    with pytest.raises(ToolError, match="one size"):
        rife.draw(_scene(1), _scene(1, h=100), [0.5])
    rife.problem.cache_clear()
    monkeypatch.setattr(rife.importlib.util, "find_spec", lambda name: None)
    try:
        assert "not installed" in rife.problem()
        with pytest.raises(ToolError, match="cannot be used"):
            rife.between(_scene(1), _scene(2), 1, work=tmp_path)
    finally:
        rife.problem.cache_clear()


def test_without_rife_the_script_uses_mvtools_and_the_report_says_so(tmp_path, monkeypatch):
    from fstk.media import manual_fix as mf
    from tests.unit.test_frame_fix_stage import EP, NOTE, FakeVS, env, run

    for name, change in (("rife", lambda: None),
                         ("none", lambda: monkeypatch.setattr(rife, "problem", lambda: "it is not installed"))):
        if name == "rife" and rife.problem():
            continue
        change()
        prof, ws = env(tmp_path / name, [mf.Fix(10, 11, mf.INTERPOLATE, note=NOTE)])
        st = run(prof, FakeVS())
        assert st["status"] == "passed", st
        m = ws.store.load()
        script = (prof.root("scripts", EP) / m.artifact("manualfix_script")["name"]).read_text(encoding="utf-8")
        (fx,) = json.loads((prof.root("reports", EP) / m.artifact("manualfix_report")["name"]).read_text())["fixes"]
        if name == "rife":
            assert fx["method"] == rife.NAME and "DVD_SLOTS = {10: 0, 11: 1}" in script and "_payload = " in script
        else:
            assert fx["method"].startswith("MVTools, because RIFE did not run") and "DVD_SLOTS = {}" in script
            assert "MVTools" in json.dumps(st)                             # the step's notes

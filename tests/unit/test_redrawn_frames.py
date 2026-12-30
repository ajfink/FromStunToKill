"""Every frame a fix replaced can be seen before and after in the final review (CP330)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import numpy as np
import pytest

from fstk.core.errors import ToolError
from fstk.media import manual_fix as mf
from fstk.stages import redrawnpictures as rp
from tests.unit.test_frame_fix_stage import EP, NOTE, FakeVS, env, run


def test_every_frame_of_a_short_range_is_kept_and_a_long_one_is_spread():
    assert rp.picks(10, 12) == [10, 11, 12]
    long = rp.picks(100, 1099)
    assert len(long) == rp.MOST and long[0] == 100 and long[-1] == 1099


def test_the_stage_keeps_each_replaced_frame_and_its_neighbors(tmp_path):
    prof, ws = env(tmp_path, [mf.Fix(10, 11, mf.INTERPOLATE, note=NOTE), mf.Fix(40, 40, mf.LEAVE)])
    assert run(prof, FakeVS())["status"] == "passed"
    root = prof.root("reports", EP)
    rep = json.loads((root / ws.store.load().artifact("manualfix_report")["name"]).read_text())
    pics = rep["fixes"][0]["pictures"]
    assert [p["frame"] for p in pics] == [9, 10, 11, 12]
    assert ["redrawn" in p for p in pics] == [False, True, True, False]
    assert all((root / name).stat().st_size > 0 for p in pics for k, name in p.items() if k != "frame")
    assert "pictures" not in rep["fixes"][1]


def test_pictures_never_hold_up_an_episode(tmp_path):
    def broken(*a, **kw):
        raise ToolError("no frames today")

    ctx = SimpleNamespace(tool=lambda name: SimpleNamespace(frames=broken), check_cancel=lambda: None, cancel=None)
    det = [{}]
    why = rp.keep(ctx, tmp_path / "a", tmp_path / "b", [mf.Fix(5, 5, mf.INTERPOLATE, note=NOTE)], det, tmp_path / "p", w=64, h=48)
    assert "no frames today" in why and det == [{"pictures": []}]


def test_a_long_range_is_read_in_parts(tmp_path):
    asked = []

    def frames(script, a, b, *, width, height, cancel=None):
        asked.append(b - a + 1)
        return np.zeros((b - a + 1, height, width, 3), np.uint16)

    ctx = SimpleNamespace(tool=lambda name: SimpleNamespace(frames=frames), check_cancel=lambda: None, cancel=None)
    det = [{}]
    assert rp.keep(ctx, tmp_path / "a", tmp_path / "b", [mf.Fix(100, 299, mf.DVD, note=NOTE)], det, tmp_path / "p", w=16, h=16) is None
    assert max(asked) <= rp.AT_ONCE and len(det[0]["pictures"]) == rp.MOST + 2


@pytest.mark.gui
def test_the_review_window_shows_them_and_plays_the_moment(tmp_path, qtbot, monkeypatch):
    from PIL import Image

    from fstk.ui import reviews
    from fstk.ui.services import Services
    from tests.unit.test_review_windows import _delivery_env
    from tests.unit.test_tooltips import _none_missing

    prof, ws, _ = _delivery_env(tmp_path, {"pass": 2, "fail": 0, "failed_gates": [], "unverified_gates": []}, no_dvd=True)
    services = Services(prof)
    assert services.redrawn_frames("DS9:S01E20") == {"rows": [], "aspect": 1.0, "newer": False}
    root = prof.root("reports", EP)
    (root / "redrawn-x").mkdir()
    for n, kinds in ((2399, "c"), (2400, "cr"), (2401, "c")):
        for k in kinds:
            Image.new("RGB", (80, 60), (200, 0, 0) if k == "r" else (0, 0, 200)).save(
                root / "redrawn-x" / f"{n}-{'redrawn' if k == 'r' else 'captured'}.jpg")
    pics = [{"frame": n, "captured": f"redrawn-x/{n}-captured.jpg"} for n in (2399, 2400, 2401)]
    pics[1]["redrawn"] = "redrawn-x/2400-redrawn.jpg"
    (root / "frame-fixes-x.json").write_text(json.dumps({"fixes": [
        {"first": 4800, "last": 4801, "action": "dvd", "status": "applied", "note": "streak"},           # made before CP330
        {"first": 2400, "last": 2400, "action": "interpolate", "status": "applied", "automatic": True, "method": "RIFE 4.25",
         "note": "missing from every capture", "pictures": pics},
        {"first": 9000, "last": 9000, "action": "leave", "status": "left as captured"}]}))
    with ws.store.transaction(by="t", reason="setup") as m:
        m.set_artifact("manualfix_report", root="reports", name="frame-fixes-x.json")
    dlg = reviews.DeliveryReview(services, "DS9:S01E20", actor="op")
    qtbot.addWidget(dlg)
    tab = dlg.redrawn
    assert dlg.tabs.tabText(dlg.tabs.indexOf(tab)) == "Redrawn frames (3)"
    assert [tab.table.item(0, c).text() for c in range(4)] == ["0:01:40.1", "2400", "The app",
                                                               "Redrawn from the frames on either side (RIFE 4.25)"]
    assert tab.where.text() == "Frame 2400" and not tab.redrawn._pix.isNull()
    tab.forward.click()
    assert tab.where.text() == "Frame 2401" and "not changed" in tab.redrawn_title.text() and not tab.forward.isEnabled()
    played = []
    monkeypatch.setattr(dlg, "play_moment", played.append)
    tab.play.disconnect()
    tab.play.connect(dlg.play_moment)
    tab.play_button.click()
    assert played and abs(played[0] - 98.1) < 0.01
    tab.table.selectRow(1)
    assert "No pictures were kept" in tab.redrawn.text() and not tab.back.isEnabled()
    _none_missing(dlg, "delivery review")

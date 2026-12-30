"""A person who is asked to judge a frame sees it among the frames around it (CP331)."""
from __future__ import annotations

import json
import shutil
import subprocess

import numpy as np
import pytest

from fstk.core.errors import ToolError
from fstk.quality import look, measure
from fstk.stages.quality import _boxes

W, H, FPS = 160, 120, 24000 / 1001
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs FFmpeg")


def _film(path, count=60):
    """Frame n is a flat gray of 40 + 2n, with a bright box so that neighbors look alike."""
    data = bytearray()
    for n in range(count):
        f = np.full((H, W, 3), 40 + 2 * (n % 100), np.uint8)
        f[40:80, 40:100] = 230
        data += f.tobytes()
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "24000/1001",
                    "-i", "-", "-c:v", "ffv1", "-pix_fmt", "bgr0", str(path)], input=bytes(data), check=True)
    return path


@needs_ffmpeg
def test_the_frames_asked_for_are_the_frames_shown(tmp_path):
    film = _film(tmp_path / "x.mkv")
    for first in (0, 1, 30, 57):
        got = look.grab("ffmpeg", film, first, 3, FPS)
        assert [int(f[0, 0, 0]) for f in got] == [40 + 2 * n for n in range(first, min(first + 3, 60))]
    with pytest.raises(ToolError, match="cannot be reached"):
        look.grab("ffmpeg", tmp_path / "gone.mkv", 1, 1, FPS)


@needs_ffmpeg
def test_sound_that_starts_before_the_picture_moves_no_frame(tmp_path):
    """The owner saw one damaged frame under two numbers (S01E17, 28784 and 28785): the file's AAC sound starts at -23 ms."""
    film, both = _film(tmp_path / "x.mkv"), tmp_path / "both.mkv"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(film), "-f", "lavfi", "-i", "sine=r=48000:d=2.5", "-c:v", "copy", "-c:a",
                    "aac", str(both)], check=True)
    # the packets' own times: ffprobe 9.1 gives such a stream's start as 0 (it takes the AAC encoder's lead-in off)
    times = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "packet=pts_time", "-of", "csv=p=0", str(both)],
                           capture_output=True, text=True, check=True).stdout.replace(",", " ").split()
    assert min(float(s) for s in times) < -.02
    for first in range(0, 55):
        assert [int(f[0, 0, 0]) for f in look.grab("ffmpeg", both, first, 5, FPS)] == [40 + 2 * n for n in range(first, first + 5)]


def test_which_frames_are_shown():
    assert look.shown(10, 10, 100) == [8, 9, 10, 11, 12]
    assert look.shown(0, 1, 100) == [0, 1, 2, 3] and look.shown(99, 99, 100) == [97, 98, 99]
    assert look.shown(10, 50, 100) == [8, 9, 10, 30, 50, 51, 52]
    assert look.runs([8, 9, 10, 30, 50, 51]) == [(8, 3), (30, 1), (50, 2)]


def test_the_marked_spot_becomes_one_even_rectangle():
    assert look.spot([(11, 21, 9, 3)], 720, 480) == (8, 18, 14, 8)
    assert look.spot([(0, 0, 5, 3)], 720, 480) == (0, 0, 8, 6)
    assert look.spot([(0, 0, 10, 4), (700, 470, 10, 4)], 720, 480) is None and look.spot([], 720, 480) is None


def test_a_copied_spot_is_tried_on_the_picture_with_the_crop_taken_off():
    pics = {n: np.full((40, 60, 3), n, np.uint8) for n in (9, 10, 11)}
    got, made = look.with_fix(pics, {"first": 10, "last": 10, "action": "ld-patch", "rect": [20, 14, 8, 6], "src": 1}, (8, 4))
    a = got[10]
    assert "after" in made and (a[10:16, 12:20] == 11).all() and int((a != 10).any(2).sum()) == 48
    assert (pics[10] == 10).all()                                  # the frame as captured is not touched


def test_a_frame_beside_a_cut_is_not_redrawn():
    y, x = np.mgrid[0:H, 0:W]
    a, b = ((np.sin(v / 9) * 100 + 120).astype(np.uint8)[..., None].repeat(3, 2) for v in (x, y))
    with pytest.raises(look.NotPossible, match="different shots"):
        look.with_fix({9: a, 10: a, 11: b}, {"first": 10, "last": 10, "action": "interpolate"}, (0, 0))


def test_a_quick_camera_move_is_no_cut():
    """S01E15, frame 32219 (owner 2026-12-29: "the frames before and after are in the same shot")."""
    import cv2

    from fstk.media.frame_replace import desc48, same_shot

    rng = np.random.default_rng(3)
    wide, other = (cv2.resize(rng.integers(0, 255, (9, 40), dtype=np.uint8), (W * 4, H), interpolation=cv2.INTER_CUBIC) for _ in range(2))

    def shot(picture, n):
        return picture[:, 12 * n:12 * n + W, None].repeat(3, 2)

    pan = {n: shot(wide, n) for n in range(8, 13)}
    assert float(desc48(pan[9]) @ desc48(pan[11])) < 0.6 and same_shot(pan, 10, 10)
    assert same_shot({**{n: shot(wide, n) for n in range(7, 13)}, }, 9, 10)                          # two in a row
    for cut_at in (10, 11):                                                                          # before it, and after it
        assert not same_shot({n: shot(wide if n < cut_at else other, n) for n in range(8, 13)}, 10, 10)
    assert not same_shot({9: pan[9], 11: pan[11]}, 10, 10)                                           # nothing to compare with


# ---------------------------------------------------------------- what is a dropout, and what is the picture
def _scene(shift=0.0):
    """A dark still place on the left, a lit pole and a row of small lights that move by ``shift`` on the right."""
    y, x = np.mgrid[0:200, 0:300].astype(np.float32)
    img = 50 + 8 * np.sin(x / 31) + 6 * np.cos(y / 23)
    img += 120 * np.exp(-(((x - 180 - shift - y * 0.4) / 4) ** 2))
    for k in range(8):
        img += 110 * np.exp(-(((x - 60 - shift - k * 9) / 2) ** 2) - (((y - 170) / 0.7) ** 2))
    return img + np.random.default_rng(abs(int(shift * 7)) + (shift < 0)).normal(0, 1.2, img.shape).astype(np.float32)


def _strengths(p, c, n):
    m = measure.dropout_mask(p, c, n)
    return [(b, measure.dropout_strength(p, c, n, m, b)) for b in _boxes(m)]


def test_a_streak_on_a_line_is_a_dropout_and_movement_is_not():
    p, c, n = _scene(-9), _scene(0), _scene(9)
    moving = _strengths(p, c, n)
    assert moving and not any(s for _b, s in moving)               # the check marks the movement; none of it is a dropout
    c[60, 30:62] = 235
    c[62, 34:58] = 235                                             # two lines of one field, as a dropout leaves them
    real = [(b, s) for b, s in _strengths(p, c, n) if s]
    assert len(real) == 1 and real[0][0].y <= 60 <= real[0][0].y + real[0][0].h and real[0][1] > 1000


def test_spots_outside_the_delivered_picture_do_not_count():
    """S01E13 (Mac 2026-12-28): the caption signal in row 1 made 1,835 "likely dropouts"; the first four rows are cut off."""
    from fstk.quality.report import pick_moments

    crop, size = {"left": 16, "right": 6, "top": 4, "bottom": 0}, (768, 484)
    inside = lambda *box: measure.in_picture(*box, crop, *size)      # noqa: E731
    assert not inside(296, 0, 124, 4) and not inside(523, 1, 213, 5) and not inside(0, 100, 18, 7)
    assert inside(296, 0, 124, 9) and inside(296, 2, 40, 5) and inside(300, 200, 30, 5) and inside(300, 477, 30, 7)
    assert not inside(760, 50, 8, 5) and inside(740, 50, 28, 5)
    spots = [{"frame": 100, "x": 296, "y": 0, "w": 124, "h": 4, "strength": 14228.0, "reason": "a"},
             {"frame": 900, "x": 296, "y": 80, "w": 24, "h": 5, "strength": 700.0, "reason": "b"}]
    video = {"dropouts": {"likely_count": 2, "residual": spots}, "geometry": {"crop": crop}, "raster": list(size)}
    assert [m["reason"][-3:] for m in pick_moments(video, None, None, duration_s=100.0, frames=2400)] == ["(b)"]


@needs_ffmpeg
@pytest.mark.gui
def test_a_report_that_lists_the_cut_off_rows_is_not_shown_to_anyone(window, tmp_path):
    path = next(tmp_path.rglob("vq.json"))
    path.write_text(json.dumps({"geometry": {"crop": {"left": 8, "top": 4, "right": 0, "bottom": 0}}, "raster": [328, 244],
                                "dropouts": {"likely_count": 1, "residual_count": 1, "residual": [
                                    {"frame": 24, "x": 58, "y": 0, "w": 60, "h": 4, "strength": 9000.0, "reason": ""}]}}))
    dlg = window()
    assert dlg.moments.count() == 1 and "2 places that an older version listed" in dlg.fix_intro.text()
    assert "cut off" in dlg.fix_intro.text()
    dlg.close()


def test_a_thick_flash_is_part_of_the_picture():
    p, c, n = _scene(0), _scene(0), _scene(0)
    c[60:66, 30:62] = 235                                          # every line of both fields
    assert not any(s for _b, s in _strengths(p, c, n))


# ---------------------------------------------------------------- the window
@pytest.fixture
def window(tmp_path, qtbot, monkeypatch):
    from fstk.ui import reviews
    from fstk.ui.services import Services
    from tests.unit.test_review_windows import _delivery_env, efm

    prof, ws, _report = _delivery_env(tmp_path, {"pass": 2, "fail": 0, "failed_gates": [], "unverified_gates": []}, no_dvd=True)
    _film(tmp_path / "x.mkv")
    root = prof.root("reports", efm.EP)
    (root / "episode-quality-20261228t000000.json").write_text(json.dumps(
        {"episode": "DS9:S01E20", "verdict": "REVIEW", "counts": {"PASS": 0, "NOTE": 0, "FLAG": 1, "FAIL": 0}, "rows": [], "moments": [
            {"time_s": 0.5, "reason": "one-frame defect left as captured (best surround match 9 exceeds 2 (motion or scene change))"},
            {"time_s": 1.0, "reason": "likely disc dropout left as captured (no clean surround to compare)", "score": 100},
            {"time_s": 2.0, "reason": "QC: black frames", "score": 90}]}))
    (root / "vq.json").write_text(json.dumps({"dropouts": {"likely_count": 1, "residual_count": 2, "residual": [
        {"frame": 24, "x": 58, "y": 54, "w": 20, "h": 3, "strength": 900.0, "reason": ""}, {"frame": 24, "x": 0, "y": 0, "w": 9, "h": 1}]}}))
    with ws.store.transaction(by="t", reason="setup") as m:
        m.set_artifact("quality_video_report", root="reports", name="vq.json")
        m.set("video.frames", 60, by="t")
        m.set("quality.crop", {"left": 8, "top": 4, "right": 0, "bottom": 0}, by="t")
    monkeypatch.setattr(Services, "ffmpeg_exe", lambda self: "ffmpeg")

    def make():
        dlg = reviews.DeliveryReview(Services(prof), "DS9:S01E20", actor="op")
        qtbot.addWidget(dlg)
        return dlg
    return make


@needs_ffmpeg
@pytest.mark.gui
def test_a_flagged_frame_is_shown_among_its_neighbors_without_pressing_anything(window, qtbot):
    from tests.unit.test_tooltips import _none_missing

    dlg = window()
    assert dlg.moments.count() == 2 and "1 place that an older version listed" in dlg.fix_intro.text()
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)
    assert [c["frame"] for c in dlg.around._cells] == [22, 23, 24, 25, 26]
    assert [c["label"] for c in dlg.around._cells][2] == "24  flagged" and dlg.around._cells[2]["marks"] == [(50, 50, 20, 3)]
    assert [c["label"] for c in dlg.near._cells] == ["23  before", "24  flagged", "25  after"]
    assert "disc dropout" in dlg.why.text() and "not looked at yet" in dlg.moments.item(0).text()
    _none_missing(dlg, "flagged frames")
    big = dlg.open_flip(24)
    assert big.at == 2 and "24" in big.cells[big.at]["label"]
    big.step(1)
    assert big.cells[big.at]["frame"] == 25
    big.close()
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_one_press_chooses_shows_the_fix_and_survives_closing_the_window(window, qtbot):
    dlg = window()
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)
    dlg.choice_buttons["before"].click()
    qtbot.waitUntil(lambda: len(dlg.near._cells) == 4, timeout=20000)
    assert dlg.near._cells[3]["label"] == "24  with the fix" and "frame before" in dlg.fix_note.text()
    (fix,) = dlg.fix_rows()
    assert fix["action"] == "ld-patch" and fix["rect"] == [56, 52, 24, 8] and fix["src"] == -1 and len(fix["note"]) >= 8
    dlg.next_place.click()
    dlg.choice_buttons["leave"].click()
    assert [dlg.moments.item(i).text()[0] for i in range(2)] == ["✓", "✓"] and dlg.fix_count.text() == "1 fix chosen."
    dlg.close()
    again = window()
    assert again.fix_rows() == [fix] and "leave as it is" in again.moments.item(1).text()
    again.moments.setCurrentRow(0)
    again.choose_fix("leave")
    assert not again.fix_rows() and not again.apply_fixes_button.isEnabled()
    again.close()


@pytest.mark.gui
def test_a_finished_file_that_is_out_of_reach_is_said_not_raised(window, qtbot, tmp_path):
    dlg = window()
    dlg.result["deliverable_path"] = str(tmp_path / "gone.mkv")
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: "cannot be reached" in dlg.around._text, timeout=20000)
    dlg.close()


@pytest.mark.gui
def test_the_exact_preview_leaves_the_window_open_and_appears_by_itself(window, qtbot, tmp_path):
    from PIL import Image

    dlg = window()
    dlg.choose_fix("interpolate")
    asked = []
    dlg.preview_ready.connect(asked.append)
    dlg._preview_timer.setInterval(20)
    dlg.preview_fix()
    assert asked and dlg._preview_timer.isActive()
    Image.new("RGB", (40, 20)).save(tmp_path / "c.png")
    root = dlg.services.profile.root("reports", dlg.services.workspace(dlg.episode).episode)
    (root / "fix-preview-20261228t000001.json").write_text(json.dumps(
        {"created_utc": "now", "fix": {"first": 24, "last": 24, "action": "interpolate"}, "strips": {"captured": str(tmp_path / "c.png")}}))
    qtbot.waitUntil(lambda: not dlg._preview_timer.isActive(), timeout=5000)
    assert "Top: as captured" in dlg.fix_preview_text.text()
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_a_video_shot_scene_shows_pictures_from_its_start_to_its_end(tmp_path, qtbot, monkeypatch):
    from fstk.ui import reviews
    from fstk.ui.services import Services
    from tests.unit.test_review_windows import _delivery_env, _with_stretches

    prof, ws, _report = _delivery_env(tmp_path, {"pass": 2, "fail": 0, "failed_gates": [], "unverified_gates": []}, no_dvd=True)
    _with_stretches(prof, ws, tmp_path)
    monkeypatch.setattr(Services, "ffmpeg_exe", lambda self: "ffmpeg")
    _film(tmp_path / "x.mkv", 520)
    dlg = reviews.DeliveryReview(Services(prof), "DS9:S01E20", actor="op")
    qtbot.addWidget(dlg)
    assert dlg.stretch_strips and not dlg.stretch_strips[0]._cells             # read when the tab is opened, not before
    dlg.tabs.setCurrentWidget(dlg.stretch_page)
    qtbot.waitUntil(lambda: bool(dlg.stretch_strips[0]._cells), timeout=20000)
    assert len(dlg.stretch_strips[0]._cells) == 5
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_any_frame_seen_in_the_review_can_be_redrawn(window, qtbot, monkeypatch):
    """The owner (2026-12-29): "make it so any frame viewed in the review can be regenerated", not only the one the check marked."""
    from fstk.media import rife

    drawn = []

    def between(before, after, count, **_kw):
        drawn.append((int(before[0, 0, 0]) // 257, int(after[0, 0, 0]) // 257, count))
        return np.full((count, H, W, 3), 200 * 257, np.uint16)

    monkeypatch.setattr(rife, "between", between)
    dlg = window()
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)
    big = dlg.open_flip(24)
    big.step(1)
    assert big.frame == 25 and big.redraw_button.text() == "Redraw this frame"
    big.redraw_button.click()                                       # the frame after the flagged one
    qtbot.waitUntil(lambda: big.cells[big.at].get("fixed", False), timeout=20000)
    assert drawn == [(40 + 2 * 24, 40 + 2 * 26, 1)] and big.frame == 25 and "Chosen" in big.note.text()
    assert [(f["first"], f["last"], f["action"]) for f in dlg.fix_rows()] == [(25, 25, "interpolate")]
    assert big.redraw_button.text() == "Do not redraw it"

    # the one before it as well: two in a row are drawn together, from the frames around both
    big.step(-1)
    big.step(-1)
    assert big.frame == 24
    big.redraw_button.click()
    qtbot.waitUntil(lambda: len(drawn) == 2 and big.cells[big.at].get("fixed", False), timeout=20000)
    assert drawn[1] == (40 + 2 * 23, 40 + 2 * 26, 2)
    assert [(f["first"], f["last"]) for f in dlg.fix_rows()] == [(24, 25)] and "redraw" in dlg.moments.item(0).text()

    # on beyond the frames that were read, and at most three in a row
    while big.frame < 27:
        seen = big.frame, big.at
        big.step(1)
        qtbot.waitUntil(lambda seen=seen: (big.frame, big.at) != seen, timeout=20000)
    assert not dlg.decide_frame(26) and "At most 3" in dlg.decide_frame(27) and "At most 3" in big.note.text()
    assert [(f["first"], f["last"]) for f in dlg.fix_rows()] == [(24, 26)]
    assert "first and the last" in dlg.decide_frame(0) and "first and the last" in dlg.decide_frame(59)

    # taken back in the middle: the two others stay, each by itself
    assert not dlg.decide_frame(25)
    assert [(f["first"], f["last"]) for f in dlg.fix_rows()] == [(24, 24), (26, 26)]
    big.close()
    assert dlg._flip_window is None and dlg.apply_fixes_button.isEnabled()
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_the_frame_the_player_stands_at_can_be_looked_at_and_redrawn(window, qtbot, monkeypatch):
    dlg = window()
    said = []
    monkeypatch.setattr("fstk.ui.reviews.QMessageBox.information", lambda *a: said.append(a[2]))
    dlg.look_button.click()
    assert said and dlg.shown_frame() is None
    monkeypatch.setattr(dlg, "shown_frame", lambda: 40)
    dlg.look_button.click()
    big = dlg._flip_window
    qtbot.waitUntil(lambda: bool(big.cells), timeout=20000)
    assert big.frame == 40 and [c["frame"] for c in big.cells] == list(range(38, 46))
    # a frame that would be drawn from one that has its own fix: said, and nothing changes
    dlg.add_fix(41, 41, "ld-patch", (56, 52, 24, 8), -1, "a visible defect")
    big.redraw_button.click()
    assert "damaged too" in big.note.text() and [f["action"] for f in dlg.fix_rows()] == ["ld-patch"]
    big.close()
    dlg.close()


def test_the_player_position_is_a_frame_of_the_episode():
    from types import SimpleNamespace as NS

    from fstk.ui.reviews import DeliveryReview as R

    def at(source, ms):
        chunks = [{"proxy": "a.mp4", "start_s": 0.0}, {"proxy": "b.mp4", "start_s": 600.0}]
        return R.shown_frame(NS(media=NS(player=NS(position=lambda: ms), source=source), result={"deliverable_path": "x.mkv"},
                                fix_ctx={"fps": FPS}, _chunks=lambda: chunks))

    assert at("x.mkv", 1000 * 100 / FPS) == 100 and at("x.mkv", 1000 * 100.9 / FPS) == 100
    assert at("b.mp4", 0) == int(600 * FPS + .05) and at("a preview.mkv", 0) is None


@needs_ffmpeg
@pytest.mark.gui
def test_a_frame_at_a_cut_holds_up_no_other_and_the_dvd_has_it(window, qtbot, monkeypatch):
    """The owner (S01E18, 2026-12-29): "it prevented me from choosing to redraw any other frames, i.e., that got stuck", and
    "Use DVD frame" belongs wherever "Redraw frame" is."""
    from types import SimpleNamespace as NS

    from fstk.media import frame_replace, rife

    monkeypatch.setattr(rife, "between", lambda _a, _b, n, **_kw: np.full((n, H, W, 3), 200 * 257, np.uint16))
    monkeypatch.setattr(frame_replace, "same_shot", lambda _p, first, last: not first <= 26 <= last)       # 26 is at a cut
    asked = []

    def dvd(first, last, pictures, _crop, pick=None):
        asked.append((first, last, sorted(pictures)))
        return (NS(images=[np.full((H, W, 3), 90 * 257, np.uint16)] * (last - first + 1)), "") if last < 30 else (None, "it is not there")

    dlg = window()
    dlg.fix_ctx["dvd"] = True
    monkeypatch.setattr(dlg.services, "dvd_finder", lambda _e: dvd)
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)

    def fixes():
        return [(f["first"], f["last"], f["action"]) for f in dlg.fix_rows()]

    big = dlg.open_flip(26)
    qtbot.waitUntil(lambda: bool(big.cells) and big.frame == 26, timeout=20000)
    big.redraw_button.click()
    qtbot.waitUntil(lambda: "cut" in big.note.text(), timeout=20000)
    assert "Use the DVD frame" in big.note.text() and fixes() == [] and big.redraw_button.text() == "Redraw this frame"

    # the ones beside it can be chosen, and nothing is said about the other frame there
    big.step(-1)
    assert big.frame == 25 and big.note.text() == ""
    big.redraw_button.click()
    qtbot.waitUntil(lambda: big.cells[big.at].get("fixed", False), timeout=20000)
    assert fixes() == [(25, 25, "interpolate")] and "Chosen" in big.note.text()
    # joined with the good one it is refused again: only the one too many goes, the good one keeps its picture
    dlg.decide_frame(26)
    qtbot.waitUntil(lambda: fixes() == [(25, 25, "interpolate")] and "cut" in big.note.text(), timeout=20000)
    assert dlg.decide_frame(24) == "" and fixes() == [(24, 25, "interpolate")]
    dlg.decide_frame(24)

    # the DVD: beside a redrawn frame it is said what to do, by itself it is shown at once
    assert "damaged too" in dlg.decide_frame(26, "dvd")
    dlg.decide_frame(25)
    assert fixes() == []
    big.show_cells(big.cells, 26)
    big.dvd_button.click()
    qtbot.waitUntil(lambda: big.cells[big.at].get("fixed", False) and big.frame == 26, timeout=20000)
    assert fixes() == [(26, 26, "dvd")] and asked[-1][:2] == (26, 26) and {25, 26, 27} <= set(asked[-1][2])
    assert big.dvd_button.text() == "Do not use the DVD frame" and big.redraw_button.text() == "Redraw this frame"
    dlg.decide_frame(27, "dvd")
    qtbot.waitUntil(lambda: asked[-1][:2] == (26, 27), timeout=20000)
    # a frame the DVD does not have
    dlg.decide_frame(40, "dvd")
    qtbot.waitUntil(lambda: "cannot be taken from the DVD" in big.note.text(), timeout=20000)
    assert fixes() == [(26, 27, "dvd")]
    big.close()

    # the same buttons in the tab
    assert dlg.choice_buttons["dvd"].text() == "Use the DVD frame" and dlg.choice_buttons["dvd"].isEnabled()
    dlg.choose_fix("dvd")
    qtbot.waitUntil(lambda: any("with the fix" in c["label"] for c in dlg.near._cells), timeout=20000)
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_a_choice_kept_from_before_that_cannot_be_made_is_taken_back(window, qtbot, monkeypatch):
    from fstk.media import frame_replace

    monkeypatch.setattr(frame_replace, "same_shot", lambda *_a: False)
    dlg = window()
    dlg.add_fix(24, 24, "interpolate", None, None, "a visible defect")
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: dlg.fix_table.rowCount() == 0, timeout=20000)
    assert "cannot be redrawn" in dlg.fix_note.text() and "Copy the marked spot" in dlg.fix_note.text()     # no DVD here
    assert not dlg.choice_buttons["dvd"].isEnabled() and "no DVD" in dlg.choice_buttons["dvd"].toolTip()
    assert "no DVD" in dlg.decide_frame(24, "dvd")
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_every_frame_can_be_mended_in_every_way(window, qtbot):
    """The owner (S01E01, 2026-12-30): "Frames 10649 and 10650 both have similar issues in the same place", only one was flagged,
    and the other had "no option except redraw". "ALL frames should be editable"."""
    from PySide6.QtCore import QPoint, Qt

    dlg = window()
    dlg.show()
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)

    def fixes():
        return [(f["first"], f["last"], f["action"], f.get("src")) for f in dlg.fix_rows()]

    big = dlg.open_flip(24)
    qtbot.waitUntil(lambda: bool(big.cells) and big.frame == 24, timeout=20000)
    big.after_button.click()                                                  # the flagged one, from the frame after
    qtbot.waitUntil(lambda: big.cells[big.at].get("fixed", False), timeout=20000)
    assert fixes() == [(24, 24, "ld-patch", 1)] and big.after_button.text() == "Do not copy from the frame after"
    big.show_cells(big.cells, 23)
    assert big.picture._cells[0]["marks"], "the same place is marked on the frame beside it"
    big.before_button.click()                                                 # the one beside it, from the other side
    qtbot.waitUntil(lambda: big.frame == 23 and big.cells[big.at].get("fixed", False), timeout=20000)
    assert fixes() == [(23, 23, "ld-patch", -1), (24, 24, "ld-patch", 1)] and "Chosen" in big.note.text()
    # from the damaged side: both then take it from the first good frame
    assert dlg.decide_frame(23, "after") == "" and fixes() == [(23, 24, "ld-patch", 1)]
    # a frame that would copy from one damaged at the same place is refused in words, and nothing changes
    dlg.decide_frame(24, "before")
    assert "damaged at the same place" in big.note.text() and fixes() == [(23, 24, "ld-patch", 1)]
    # undone
    dlg.decide_frame(23, "after")
    dlg.decide_frame(24, "after")
    assert fixes() == []

    # a frame far from any mark: a box is drawn first
    qtbot.waitUntil(lambda: any(c["frame"] == 28 for c in big.cells) or (big.step(1), False)[1], timeout=20000)
    big.show_cells(big.cells, 28)
    assert "Drag a box" in dlg.decide_frame(28, "before") and fixes() == []
    at, img = big.picture._places()[0], big.picture._cells[0]["image"]
    a, b = (QPoint(int(at.x() + x * at.width() / img.width()), int(at.y() + y * at.height() / img.height())) for x, y in ((30, 20), (50, 32)))
    qtbot.mousePress(big.picture, Qt.MouseButton.LeftButton, pos=a)
    qtbot.mouseMove(big.picture, b)
    big.picture._drag = (*big.picture._drag[:2], b.toPointF())
    qtbot.mouseRelease(big.picture, Qt.MouseButton.LeftButton, pos=b)
    assert "The spot is marked" in big.note.text() and big.picture._cells[0]["marks"]
    big.before_button.click()
    qtbot.waitUntil(lambda: big.cells[big.at].get("fixed", False), timeout=20000)
    row = dlg.fix_rows()[0]
    left, top = dlg.fix_ctx["crop"]
    x, y, w, h = row["rect"]
    assert (row["first"], row["src"]) == (28, -1) and x <= 30 + left and y <= 20 + top and x + w >= 48 + left and y + h >= 30 + top
    big.close()
    dlg.close()


@needs_ffmpeg
@pytest.mark.gui
def test_the_dvd_frame_can_be_picked_by_eye(window, qtbot, monkeypatch):
    """The owner (S01E18, 2026-12-30): "The user should be able to pick a DVD frame manually if one can't automatically be found
    - it should pop open a new window with the problem frame for reference and a frame sequence from the DVD"."""
    from types import SimpleNamespace as NS

    asked, taken = [], []

    def dvd(first, last, _pictures, _crop, pick=None):
        taken.append((first, last, pick))
        return (None, "the frames on either side were not found on the DVD") if pick is None else \
            (NS(images=[np.full((H, W, 3), pick % 200 * 257, np.uint16)]), "")

    def pictures(_e, frame, centre, reach=24, cancel=None):
        asked.append((frame, centre))
        at = 1000 if centre is None else centre
        return {"place": 1000, "pictures": {k: np.full((48, 72, 3), k % 200, np.uint8) for k in range(max(0, at - reach), at + reach + 1) if k % 5}}

    dlg = window()
    dlg.fix_ctx["dvd"] = True
    dlg.show()
    monkeypatch.setattr(dlg.services, "dvd_finder", lambda _e: dvd)
    monkeypatch.setattr(dlg.services, "dvd_pictures", pictures)
    dlg.tabs.setCurrentWidget(dlg.fix_page)
    qtbot.waitUntil(lambda: bool(dlg.around._cells), timeout=20000)
    big = dlg.open_flip(24)
    qtbot.waitUntil(lambda: bool(big.cells) and big.frame == 24, timeout=20000)
    big.dvd_button.click()
    qtbot.waitUntil(lambda: getattr(dlg, "_pick_window", None) is not None and bool(dlg._pick_window.pictures), timeout=20000)
    win = dlg._pick_window                                                    # it opened by itself, at the same moment
    assert asked == [(24, None)] and win.at == 999 and win.place == 1000 and dlg.fix_rows() == []      # 1000 is a repeated one
    assert [c["label"] for c in win.pair._cells] == ["LaserDisc, frame 24", "DVD"] and "0:00:33.33" in win.said.text()
    win.move_by(1)
    assert win.at == 1001 and "later" in win.said.text()
    win.move_by(30)                                                           # beyond what was read: more is read
    qtbot.waitUntil(lambda: win.at == 1031, timeout=20000)
    assert asked[-1] == (24, 1031) and len(win.strip._cells) == 7
    win.home.click()
    win.move_by(1)
    win.use.click()
    assert dlg._pick_window is None
    qtbot.waitUntil(lambda: big.frame == 24 and big.cells[big.at].get("fixed", False), timeout=20000)
    (row,) = dlg.fix_rows()
    assert (row["action"], row["dvd_frame"], row.get("src")) == ("dvd", 1001, None) and taken[-1] == (24, 24, 1001)
    assert big.dvd_button.text() == "Do not use the DVD frame"
    # another one for the frame beside it: both stay their own; picking again replaces it
    dlg.decide_frame(25, "dvd", pick=1002)
    dlg.decide_frame(24, "dvd", pick=1003)
    assert [(f["first"], f["last"], f["dvd_frame"]) for f in dlg.fix_rows()] == [(24, 24, 1003), (25, 25, 1002)]
    big.close()
    dlg.close()


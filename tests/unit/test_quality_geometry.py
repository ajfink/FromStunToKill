from fractions import Fraction

import numpy as np


def test_a_muxer_rounded_sample_aspect_ratio_is_not_a_failure():
    """Mac S02E06 2026-11-30: SAR 1563:1847 was delivered as 8591:10152 (same ratio to 4e-5); DAR stayed exact."""
    from fstk.quality.geometry import check_colour_tags

    tags = {"color_primaries": "smpte170m", "color_transfer": "smpte170m", "color_space": "smpte170m",
            "color_range": "tv", "sample_aspect_ratio": "8591:10152", "display_aspect_ratio": "71:54"}
    rows = {r["check"]: r["status"] for r in check_colour_tags(tags, expect_dar="71:54", expect_sar="1563:1847")}
    assert rows["sample_aspect_ratio"] == "PASS" and rows["display_aspect_ratio"] == "PASS"
    wrong = dict(tags, sample_aspect_ratio="1:1")
    rows = {r["check"]: r["status"] for r in check_colour_tags(wrong, expect_dar="71:54", expect_sar="1563:1847")}
    assert rows["sample_aspect_ratio"] == "FAIL"
    assert {r["check"]: r["status"] for r in check_colour_tags(dict(tags, display_aspect_ratio="4:3"),
            expect_dar="71:54", expect_sar="1563:1847")}["display_aspect_ratio"] == "FAIL"


def _ld_frames(n=40, h=160, w=240, seed=3):
    """LD-like frames: black row 0, a caption row 1 (dashes that change every frame), the half-line row 2 (left half
    blanked), picture below; at each side one black column and two fading ones (S02E08's measured shape)."""
    import cv2

    rng = np.random.default_rng(seed)
    frames = []
    for _ in range(n):
        pic = cv2.GaussianBlur(rng.normal(0, 1, (h, w)).astype(np.float32), (0, 0), 3)
        pic = 110 + 60 * pic / (pic.std() or 1) + rng.uniform(-40, 40)
        y = np.clip(pic, 20, 235)
        y[0] = 2
        y[1] = np.where(rng.random(w) < 0.4, 120.0, 25.0)
        y[2, : w // 2] = 60.0
        for col, k in ((0, 0.0), (1, 0.3), (2, 0.8)):
            y[:, col] = 2 + (y[:, col] - 2) * k
            y[:, w - 1 - col] = 2 + (y[:, w - 1 - col] - 2) * k
        frames.append(y.astype(np.uint8))
    return frames


def test_the_caption_row_and_the_half_line_are_cut_and_the_picture_kept():
    from fstk.quality.geometry import edge_band, ld_crop

    ys = _ld_frames()
    top, rows = edge_band(ys, side="top")
    assert top == 3 and [r["kind"] for r in rows][1:] == ["data", "half-line"]
    assert edge_band(ys, side="bottom")[0] == 0                       # the bottom rows are picture
    crop, detail = ld_crop(ys)
    assert (crop.left, crop.top, crop.right, crop.bottom) == (4, 4, 4, 0)   # 3 → even, towards the band/bar
    assert detail["sides"]["left_profile"][:3][0] < 0.1 and detail["sides"]["left_profile"][3] > 0.85


def test_a_dark_episode_never_takes_picture_for_a_bar():
    from fstk.quality.geometry import side_edges

    ys = [(y * 0.1).astype(np.uint8) for y in _ld_frames(12)]       # nothing bright beside the edges
    out = side_edges(ys, rows=slice(4, 156))
    assert out["left"] is None and out["right"] is None and "too few frames" in out["left_basis"]


def test_registration_finds_where_the_dvd_sits_on_the_ld_and_sets_the_pixel_shape():
    import cv2

    from fstk.quality.geometry import Crop, combine_registrations, dvd_cross_check, lock_geometry, register

    regs = []
    for y in _ld_frames(4, h=200, w=320):
        # the DVD: the LD resampled at 1/1.0606 horizontally, starting 4.5 rows down and 6 columns in
        m = np.array([[1.0606, 0, 6.0], [0, 1.0, 4.5]], np.float32)
        dvd = cv2.warpAffine(y.astype(np.float32), m, (296, 190), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
        regs.append(register(y, dvd))
    reg = combine_registrations(regs)
    assert reg is not None and abs(reg["sx"] - 1.0606) < 0.003 and abs(reg["y0"] - 4.5) < 0.3
    assert abs(reg["x0"] - 6.0) < 0.5 and reg["cc"] > 0.99
    lock = lock_geometry(master_w=320, master_h=200, master_sar=Fraction(1, 1), ld_crop=Crop(4, 4, 4, 0),
                         dvd_dar=Fraction(4, 3), registration=reg, dvd_sar=Fraction(8, 9))
    sar = Fraction(*[int(x) for x in lock["sar"].split(":")])
    assert lock["source"].startswith("dvd registration") and abs(float(sar) - (8 / 9) / 1.0606) < 0.004
    checks = {c["side"]: c for c in dvd_cross_check(Crop(4, 4, 4, 0), 320, 200, reg, Crop(0, 0, 0, 0), 296, 190)}
    assert checks["top"]["status"] == "PASS" and checks["left"]["status"] == "PASS"
    cut = {c["side"]: c for c in dvd_cross_check(Crop(20, 4, 4, 0), 320, 200, reg, Crop(0, 0, 0, 0), 296, 190)}
    assert cut["left"]["status"] == "FLAG" and "trims picture the DVD shows" in cut["left"]["note"]


def test_a_measured_dar_signalled_with_small_terms_passes():
    """Mac 2026-12-10, S03E03: a DAR measured from the DVD (189857:145760) goes out through ffmpeg's -aspect, whose
    terms are at most 255, as 155:119 (8 ppm apart). That is the same picture, not a FAIL; 4:3 still fails."""
    from fstk.quality.geometry import check_colour_tags

    tags = {"color_primaries": "smpte170m", "color_transfer": "smpte170m", "color_space": "smpte170m",
            "color_range": "tv", "sample_aspect_ratio": "37200:44387", "display_aspect_ratio": "155:119"}
    rows = {r["check"]: r["status"] for r in check_colour_tags(tags, expect_dar="189857:145760", expect_sar="1527:1822")}
    assert rows["display_aspect_ratio"] == "PASS" and rows["sample_aspect_ratio"] == "PASS"
    rows = {r["check"]: r["status"] for r in check_colour_tags(dict(tags, display_aspect_ratio="4:3"),
                                                               expect_dar="189857:145760")}
    assert rows["display_aspect_ratio"] == "FAIL"


def test_one_bright_frame_and_a_flat_black_row_do_not_keep_the_caption_band():
    """S04E06 (Mac, 2026-12-16): row 0 black but bright in one of the sample frames, then too flat to compare with
    row 2, was taken for picture and nothing was trimmed: the delivered file showed the caption dashes (row 1) and
    a blanked row 2. Rows 0 black (one stray frame), 1 captions, 2 blanked; the picture starts at row 3."""
    from fstk.quality.geometry import edge_band

    ys = _ld_frames()
    for y in ys:
        y[2] = 2                                                     # a blanked row 2, as on S04E06
    ys[5][0] = 200                                                   # one frame with a bright row 0
    top, rows = edge_band(ys, side="top")
    assert top == 3 and [r["kind"] for r in rows] == ["black", "data", "black"]
    ys[5][0] = 2
    for y in ys[:-2]:
        y[0] = 30                                                    # row 0 lifted (not black) but flat everywhere
    top, rows = edge_band(ys, side="top")
    assert top == 3 and rows[0]["kind"] in ("black", "unknown", "data")


def test_columns_that_are_black_on_the_laserdisc_are_not_a_cut_of_the_picture():
    """Minty 2026-12-23, S02E05: a trim of 12 where the DVD's picture starts at 4.7 read "trims picture the DVD
    shows", but the LaserDisc is black there in all but one of those columns."""
    from fstk.quality.geometry import Crop, dvd_cross_check

    reg = {"x0": 4.7, "y0": 0.0, "sx": 1.0, "sy": 1.0}
    args = (Crop(12, 0, 0, 0), 316, 200, reg, Crop(), 300, 200)
    black = {"left_profile": [0.0] * 9 + [0.05, 0.35, 0.75]}
    left = {c["side"]: c for c in dvd_cross_check(*args, sides=black)}["left"]
    assert left["status"] == "PASS" and "black in all but 1" in left["note"]
    picture = {"left_profile": [0.0] * 5 + [0.9] * 7}
    assert {c["side"]: c for c in dvd_cross_check(*args, sides=picture)}["left"]["status"] == "FLAG"
    assert {c["side"]: c for c in dvd_cross_check(*args)}["left"]["status"] == "FLAG"          # nothing measured


def test_levels_are_measured_on_the_picture_without_its_borders():
    from fstk.quality import measure
    from fstk.quality.geometry import Crop, cropped

    y = np.full((100, 200), 60, np.uint8)
    y[:, :8] = 0
    assert measure.clipping_findings(measure.level_stats([y]))[0]["status"] == "FLAG"
    inside = cropped([y], Crop(8, 0, 0, 0))
    assert inside[0].shape == (100, 192)
    assert measure.clipping_findings(measure.level_stats(inside))[0]["status"] == "PASS"


def _s03e17(n=120, dark=0):
    """S03E17's band as measured: blank strips at 1 down both sides, picture black at 16-18, row 0 black, row 1 caption
    dashes, row 2 black, picture from row 3; in 3 frames the deinterlacer spread the dashes over rows 0 to 2."""
    rng = np.random.default_rng(17)
    ys = _ld_frames(n)
    out = []
    for i, y in enumerate(ys):
        y = np.clip(y.astype(float), 18, 235)
        if i < dark:
            y[:] = 18                                                  # a black frame
        noise = rng.normal(0, 0.7, y.shape)
        dashes = np.repeat(rng.random(y.shape[1] // 8 + 1) < 0.4, 8)[: y.shape[1]] * 110.0
        y[0], y[1], y[2] = 17, 17 + dashes, 17
        if i % 40 == 7:
            y[0], y[2] = 17 + dashes * 0.9, 17 + dashes * 0.7
        y = y + noise
        y[:, :8] = y[:, -8:] = 1
        out.append(np.clip(y, 0, 255).astype(np.uint8))
    return out


def test_three_rebuilt_frames_and_blank_side_strips_do_not_keep_the_caption_band():
    """S03E17 (Mac, 2026-12-23): "fragments of the subtitle bar at the top" of the finished file."""
    from fstk.quality.geometry import _row_votes, edge_band, ld_crop

    for dark in (0, 40):
        ys = _s03e17(dark=dark)
        top, rows = edge_band(ys, side="top")
        assert top == 3 and rows[1]["kind"] == "data"
        assert ld_crop(ys)[0].top == 4
        assert max(_row_votes(ys, 0, 2)[k] for k in ("left", "right")) < 0.1            # was 3 of 3
        assert min(_row_votes(ys, 3, 5)[k] for k in ("left", "right")) > 0.9


def test_a_picture_that_starts_at_the_first_row_loses_nothing():
    from fstk.quality.geometry import edge_band

    clean = [y[4:] for y in _s03e17()]                                 # an already cut picture
    assert edge_band(clean, side="top") == (0, []) and edge_band(clean, side="bottom") == (0, [])
    # a dark sky over a detailed picture in a third of the frames: still picture
    for y in clean[::3]:
        y[:9] = 18
    assert edge_band(clean, side="top")[0] == 0


def test_rows_beyond_the_dvd_s_picture_are_pointed_out_and_an_old_miss_is_found():
    from fstk.quality.geometry import BAND_RULE, Crop, band_was_missed, dvd_cross_check

    reg = {"x0": 0.0, "y0": 4.9, "sx": 1.0, "sy": 1.0}                 # S03E17: the DVD starts 4.9 rows down
    rows = {c["side"]: c for c in dvd_cross_check(Crop(), 300, 484, reg, Crop(), 300, 480)}
    assert rows["top"]["status"] == "FLAG" and "band at the top" in rows["top"]["note"]
    rows = {c["side"]: c for c in dvd_cross_check(Crop(0, 4, 0, 0), 300, 484, reg, Crop(), 300, 480)}
    assert rows["top"]["status"] == "PASS"

    old = {"episode": "DS9:S03E17", "geometry": {"crop": {"top": 0}}, "geometry_detail": {"top_rows": []},
           "geometry_dvd": {"checks": [{"side": "top", "difference": -4.9}]}}
    assert band_was_missed(old)
    assert band_was_missed({**old, "geometry_dvd": None})              # no DVD: Star Trek discs all have the band
    assert not band_was_missed({**old, "geometry_dvd": None, "episode": "FILM:X-1990"})
    assert not band_was_missed({**old, "geometry_dvd": {"checks": [{"side": "top", "difference": -1.0}]}})
    assert not band_was_missed({**old, "geometry": {"crop": {"top": 4}}})
    assert not band_was_missed({**old, "geometry_detail": {"top_rows": [], "band_rule": BAND_RULE}})


def test_a_shape_signaled_as_close_as_a_file_can_is_not_a_fault():
    """S01E05 on the Mac, 2026-12-28: 121 ppm apart, and the episode report said FAIL."""
    from fstk.quality.geometry import check_colour_tags

    tags = {"sample_aspect_ratio": "4063:4849", "display_aspect_ratio": "17:13"}
    rows = {r["check"]: r["status"] for r in check_colour_tags(tags, expect_dar="100337:76719", expect_sar="269:321")}
    assert rows["sample_aspect_ratio"] == rows["display_aspect_ratio"] == "PASS"
    wrong = {**tags, "display_aspect_ratio": "118:90"}                      # a quarter of a percent off: a different shape
    assert {r["check"]: r["status"] for r in check_colour_tags(wrong, expect_dar="100337:76719")}["display_aspect_ratio"] == "FAIL"

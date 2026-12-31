"""Both parts of a linked pair get one geometry, so ``pair-join`` can stream-copy them (Flex 2026-12-15)."""
from __future__ import annotations

from types import SimpleNamespace

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.quality import geometry
from fstk.stages.quality import fit_crop, pair_geometry
from fstk.workflow.engine import EpisodeWorkspace

P1, P2 = EpisodeId.parse("DS9:S01E01"), EpisodeId.parse("DS9:S01E02")


def setup(tmp_path, partner_crop=None, sar="761:908", dar="283853:217920"):
    prof = Profile.from_dict({"schema": SCHEMA, "machine": "T", "os": "linux", "data_root": str(tmp_path / "d"),
                              "media_root": str(tmp_path / "m")})
    mans = {}
    for ep, n in ((P1, 1), (P2, 2)):
        m = Manifest.new(ep, title=f"Emissary, Part {n}")
        m.set_sources({"pair": {"parts": [str(P1), str(P2)], "part": n, "title": "Emissary"}})
        if ep == P1 and partner_crop:
            m.set("quality.crop", partner_crop, by="t")
            m.set("quality.sar", sar, by="t")
            m.set("quality.dar", dar, by="t")
        EpisodeWorkspace(prof, ep).store.create(m, by="t", reason="setup")
        mans[ep] = m
    return SimpleNamespace(profile=prof), mans[P2]


ARGS = {"master_sar": None, "dvd_dar": None, "registration": None, "dvd_sar": None, "letterboxed": False}


def own(crop):
    from fractions import Fraction

    return geometry.lock_geometry(master_w=768, master_h=480, master_sar=Fraction(8, 9), ld_crop=geometry.Crop(**crop),
                                  dvd_dar=None)


def test_a_part_whose_crop_lies_inside_the_partners_takes_the_partners_geometry(tmp_path):
    from fractions import Fraction

    # Part I locked 746 x 476 with DAR/SAR such that DAR/SAR = 746/476
    sar = Fraction(761, 908)
    dar = Fraction(746, 476) * sar
    ctx, m = setup(tmp_path, {"left": 16, "top": 4, "right": 6, "bottom": 0}, f"{sar.numerator}:{sar.denominator}",
                   f"{dar.numerator}:{dar.denominator}")
    lock, note = pair_geometry(ctx, m, own({"left": 14, "top": 4, "right": 6, "bottom": 0}), master_w=768,
                               master_h=480, **dict(ARGS, master_sar=Fraction(8, 9)))
    assert lock["crop"] == {"left": 16, "top": 4, "right": 6, "bottom": 0} and lock["width"] == 746
    assert lock["sar"] == "761:908" and lock["dar"] == f"{dar.numerator}:{dar.denominator}"
    assert note["adopted"] and "picture size taken from DS9:S01E01 (746 x 476)" in note["note"]


def part_two(tmp_path, first: dict, mine: dict, sar="1501:1791"):
    from fractions import Fraction

    s = Fraction(sar.replace(":", "/"))
    dar = Fraction(768 - first["left"] - first["right"], 484 - first["top"] - first["bottom"]) * s
    ctx, m = setup(tmp_path, first, sar, f"{dar.numerator}:{dar.denominator}")
    lock = geometry.lock_geometry(master_w=768, master_h=484, master_sar=Fraction(8, 9), ld_crop=geometry.Crop(**mine), dvd_dar=None)
    return pair_geometry(ctx, m, lock, master_w=768, master_h=484, **dict(ARGS, master_sar=Fraction(8, 9)))


def test_the_second_part_takes_the_firsts_size_over_its_own_picture(tmp_path):
    """Emissary, 2026-12-30: Part I cut 12/4/8/0, Part II measured 16/4/6/0; the picture lies about 3 columns further right on
    Part II's disc side. It takes Part I's 748 x 480 and pixel shape, 2 columns further right, and Part I stays as it is."""
    lock, note = part_two(tmp_path, {"left": 12, "top": 4, "right": 8, "bottom": 0}, {"left": 16, "top": 4, "right": 6, "bottom": 0})
    assert lock["crop"] == {"left": 14, "top": 4, "right": 6, "bottom": 0} and (lock["width"], lock["height"]) == (748, 480)
    assert lock["sar"] == "1501:1791" and lock["dar"] == "280687:214920"            # Part I's own, as recorded
    assert note["adopted"] and note["edge_left"] == 2 and "DS9:S01E01 (748 x 480)" in note["note"]


def test_a_size_that_would_leave_black_edges_is_not_taken(tmp_path):
    lock, note = part_two(tmp_path, {"left": 6, "top": 4, "right": 6, "bottom": 0}, {"left": 16, "top": 2, "right": 6, "bottom": 0})
    assert lock["crop"] == {"left": 16, "top": 4, "right": 6, "bottom": 0} and lock["width"] == 746
    assert not note["adopted"] and "DS9:S01E01" in note["note"] and "run again" in note["note"]


def test_the_crop_moves_in_steps_of_two_and_no_further_than_it_must():
    first = {"left": 12, "top": 4, "right": 8, "bottom": 0}
    assert fit_crop(first, first) == (first, 0)
    assert fit_crop({"left": 8, "top": 2, "right": 6, "bottom": 0}, first) == (first, 0)         # all of its black is cut anyway
    assert fit_crop({"left": 18, "top": 4, "right": 2, "bottom": 0}, first)[0]["left"] == 18
    assert fit_crop({"left": 12, "top": 0, "right": 8, "bottom": 4}, first) == (
        {"left": 12, "top": 0, "right": 8, "bottom": 4}, 0)


def test_no_partner_crop_or_no_pair_leaves_the_lock_alone(tmp_path):
    from fractions import Fraction

    ctx, m = setup(tmp_path)
    mine = own({"left": 14, "top": 4, "right": 6, "bottom": 0})
    assert pair_geometry(ctx, m, mine, master_w=768, master_h=480, **dict(ARGS, master_sar=Fraction(8, 9))) == (
        mine, None)
    solo = Manifest.new(EpisodeId.parse("DS9:S01E03"), title="Past Prologue")
    assert pair_geometry(ctx, solo, mine, master_w=768, master_h=480, **dict(ARGS, master_sar=Fraction(8, 9))) == (
        mine, None)

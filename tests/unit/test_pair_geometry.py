"""Both parts of a linked pair get one geometry, so ``pair-join`` can stream-copy them (Flex 2026-12-15)."""
from __future__ import annotations

from types import SimpleNamespace

from fstk.config.profile import SCHEMA, Profile
from fstk.core.identity import EpisodeId
from fstk.manifest.model import Manifest
from fstk.quality import geometry
from fstk.stages.quality import pair_geometry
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
    assert note["adopted"] and "widened to DS9:S01E01's" in note["note"]


def test_a_wider_crop_than_the_partners_is_kept_and_the_partner_is_named(tmp_path):
    from fractions import Fraction

    sar = Fraction(761, 908)
    dar = Fraction(748, 476) * sar
    ctx, m = setup(tmp_path, {"left": 14, "top": 4, "right": 6, "bottom": 0}, f"{sar.numerator}:{sar.denominator}",
                   f"{dar.numerator}:{dar.denominator}")
    lock, note = pair_geometry(ctx, m, own({"left": 16, "top": 2, "right": 6, "bottom": 0}), master_w=768,
                               master_h=480, **dict(ARGS, master_sar=Fraction(8, 9)))
    assert lock["crop"] == {"left": 16, "top": 4, "right": 6, "bottom": 0} and lock["width"] == 746
    assert not note["adopted"] and "DS9:S01E01" in note["note"] and "run again" in note["note"]


def test_no_partner_crop_or_no_pair_leaves_the_lock_alone(tmp_path):
    from fractions import Fraction

    ctx, m = setup(tmp_path)
    mine = own({"left": 14, "top": 4, "right": 6, "bottom": 0})
    assert pair_geometry(ctx, m, mine, master_w=768, master_h=480, **dict(ARGS, master_sar=Fraction(8, 9))) == (
        mine, None)
    solo = Manifest.new(EpisodeId.parse("DS9:S01E03"), title="Past Prologue")
    assert pair_geometry(ctx, solo, mine, master_w=768, master_h=480, **dict(ARGS, master_sar=Fraction(8, 9))) == (
        mine, None)

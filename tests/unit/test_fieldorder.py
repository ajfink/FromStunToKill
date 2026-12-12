"""Which field of the stack master comes first (ADR 0024)."""
from __future__ import annotations

import pytest

from fstk.core.errors import ArtifactError
from fstk.media import fieldorder as fo
from fstk.media.cadence_map import ivtc_vpy_script
from fstk.tools.vapoursynth import field_diff_script, tfm_log_script

IDET = ("[Parsed_idet_0 @ 0x1] Repeated Fields: Neither: 1200 Top: 0 Bottom: 0\n"
        "[Parsed_idet_0 @ 0x1] Single frame detection: TFF: 0 BFF: 640 Progressive: 2 Undetermined: 558\n"
        "[Parsed_idet_0 @ 0x1] Multi frame detection: TFF: 0 BFF: 1192 Progressive: 9 Undetermined: 0\n")


def test_idet_counts_are_summed_and_decided():
    counts = fo.parse_idet(IDET + IDET)
    assert counts == {"tff": 0, "bff": 2384, "progressive": 18, "undetermined": 0}
    assert fo.from_idet(counts) == fo.BFF
    assert fo.from_idet({"tff": 60, "bff": 40, "progressive": 0, "undetermined": 0}) is None    # too few decided
    assert fo.from_idet({"tff": 300, "bff": 250, "progressive": 0, "undetermined": 0}) is None  # no clear majority


def test_the_tag_and_the_pictures_must_agree():
    """S01E03 2026-12-12: Orc tagged the master bb and idet found every frame bottom first."""
    bff = {"tff": 0, "bff": 1192, "progressive": 9, "undetermined": 0}
    assert fo.decide("bb", bff) == fo.BFF
    assert fo.decide("tb", bff) == fo.BFF                  # top coded first, bottom shown first
    assert fo.decide(None, bff) == fo.BFF                  # no tag: the pictures decide
    assert fo.decide("tt", {"tff": 0, "bff": 0, "progressive": 1200, "undetermined": 0}) == fo.TFF
    with pytest.raises(ArtifactError, match="unclear"):
        fo.decide("tt", bff)
    with pytest.raises(ArtifactError, match="cannot tell"):
        fo.decide("progressive", {"tff": 3, "bff": 4, "progressive": 1100, "undetermined": 93})


@pytest.mark.real_field_order
def test_measure_reads_the_tag_and_three_stretches():
    class FakeFF:
        def __init__(self):
            self.calls = []

        def probe(self, path):
            from types import SimpleNamespace

            stream = SimpleNamespace(raw={"field_order": "bb", "r_frame_rate": "30000/1001"})
            return SimpleNamespace(only=lambda kind: stream)

        def run(self, args, *, name, on_line, cancel=None):
            self.calls.append(args)
            for line in IDET.splitlines():
                on_line("stderr", line)

            class R:
                cancelled, exited_cleanly = False, True
            return R()

    ff = FakeFF()
    got = fo.measure(ff, __import__("pathlib").Path("m.mkv"), 83000)
    assert got["order"] == fo.BFF and got["tag"] == "bb" and got["idet"]["bff"] == 3 * 1192
    assert len(ff.calls) == 3 and all("idet" in c for c in ff.calls)


@pytest.mark.parametrize("order, based, tff, znedi", [("tff", 2, "True", 3), ("bff", 1, "False", 2)])
def test_every_master_script_uses_the_measured_order(order, based, tff, znedi):
    assert f"_FieldBased={based}" in tfm_log_script("m.mkv", 55, None, field_order=order)
    fd = field_diff_script("m.mkv", 55, [(0, 10)], "o.txt", field_order=order)
    assert f"_FieldBased={based}" in fd and f"tff={tff}" in fd
    ivtc = ivtc_vpy_script("m.mkv", 55, 0, 0, [], "none", video_cycles={3: "NI"}, field_order=order)
    assert f"_FieldBased={based}" in ivtc and f"field={znedi}" in ivtc
    for picture in ("match", "bob", "interlaced"):
        assert f"_FieldBased={based}" in ivtc_vpy_script("m.mkv", 55, 0, 0, [], "none", picture=picture,
                                                         field_order=order)


def test_a_script_is_never_made_with_an_assumed_order():
    with pytest.raises(Exception, match="not measured"):
        ivtc_vpy_script("m.mkv", 55, 0, 0, [], "none", field_order="")

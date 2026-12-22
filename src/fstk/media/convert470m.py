"""Optional BT.470M → BT.709 color conversion of the delivered picture (ADR 0026).

Some viewers hold that Deep Space Nine and Voyager were mastered in the 1953 NTSC colors (BT.470M) and only
tagged as SMPTE 170M. Nothing proves it, so it is off unless the person ticks it for an episode. The filter
is the published recipe (Jon Poeschek, August 2025): zscale moves the transfer curve, ``colorspace`` the
primaries and the white point. It runs in the final encode only; every earlier step keeps the disc's values.
"""
from __future__ import annotations

FIELD = "mode.convert_470m"
#: written beside the reports when the person makes a choice; the final encode compares it with what it did
CHOICE_FILE = "color-470m-choice.json"
SERIES = ("DS9", "VOY")
TAGS = ("bt709", "bt709", "bt709")           # primaries, transfer, matrix of a converted file
FILTERS = ("zscale", "colorspace")
LABEL = "BT.470M → BT.709 Colorspace"
TOOLTIP = ("Changes the picture's color. Some viewers believe Deep Space Nine and Voyager were made in the 1953 "
           "NTSC colors (BT.470M). Ticked, the finished file is converted from those to the HD standard (BT.709): "
           "warmer skin and richer uniforms, sometimes too warm. Nobody has proven which version matches the "
           "broadcast.\n\nNot sure? Leave it off: you can convert it later. Tick Episode › Disc setup › "
           "BT.470M → BT.709 Colorspace, then click “Make the finished file”: the file does not change until you "
           "do. The work restarts at the “Encode video” step, with no new download, as long as the episode's working files are still on this computer.")


def offered(episode) -> bool:
    return not episode.is_film and episode.series in SERIES


def wanted(manifest) -> bool:
    return manifest.get(FIELD) is True


def filter_chain() -> str:
    """10-bit 4:4:4 in and out; the encoder's own pixel format is made afterwards."""
    return ("format=yuv444p10le,"
            "zscale=min=fcc:m=fcc:tin=bt470m:t=bt709:pin=bt470m:p=bt470m:rin=tv:r=tv,"
            "colorspace=ispace=fcc:itrc=bt709:iprimaries=bt470m:irange=tv:fast=0:dither=fsb:wpadapt=bradford:"
            "all=bt709:range=tv:format=yuv444p10")


def encode_filter(pix_fmt: str, *, interlaced: bool) -> str:
    """The ``-vf`` of a converted encode: the conversion, then down to the delivered pixel format (field by
    field for an interlaced output, so the two fields' chroma is not mixed)."""
    return (f"{filter_chain()},scale=flags=bicubic+accurate_rnd+full_chroma_int:interl={int(interlaced)},"
            f"format={pix_fmt}")

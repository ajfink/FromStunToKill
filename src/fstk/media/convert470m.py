"""The BT.470M → BT.709 color conversion of the delivered picture (ADR 0026).

Some viewers hold that Deep Space Nine and Voyager were mastered in the 1953 NTSC colors (BT.470M) and only
tagged as SMPTE 170M. Nothing proves it; the owner compared S01E20 both ways and prefers it (2026-12-22), so it is
on for those two series unless the person unticks it for an episode. The filter is the published recipe (Jon
Poeschek, August 2025), with its zscale step done by filters every FFmpeg has (``filter_chain``). It runs in
the final encode only; every earlier step keeps the disc's values.
"""
from __future__ import annotations

FIELD = "mode.convert_470m"
#: written beside the reports when the person makes a choice; the final encode compares it with what it did
CHOICE_FILE = "color-470m-choice.json"
SERIES = ("DS9", "VOY")
TAGS = ("bt709", "bt709", "bt709")           # primaries, transfer, matrix of a converted file
FILTERS = ("colorspace", "lutrgb", "lutyuv", "scale")
LABEL = "BT.470M → BT.709 Colorspace"
TOOLTIP = ("Changes the picture's color; on unless you untick it. Some viewers believe Deep Space Nine and Voyager were "
           "made in the 1953 NTSC colors (BT.470M). Ticked, the finished file is converted from those to the HD standard "
           "(BT.709): warmer skin and richer uniforms, sometimes too warm. Unticked, the file keeps the disc's own "
           "colors. Nobody has proven which version matches the broadcast.\n\nNot sure? Leave it ticked: you can change "
           "it later. Tick or untick Episode › Disc setup › BT.470M → BT.709 Colorspace, then click “Make the finished "
           "file”: the file does not change until you do. The work restarts at the “Encode video” step, with no new "
           "download, as long as the episode's working files are still on this computer.")


def offered(episode) -> bool:
    return not episode.is_film and episode.series in SERIES


def _settled(manifest) -> bool | None:
    """The person's choice; else, for an episode already encoded, the color it was made with (a new default never puts
    a finished file out of date); else None."""
    choice = manifest.get(FIELD)
    if isinstance(choice, bool):
        return choice
    encoding = manifest.get("deliverable.video_encoding")
    if encoding or manifest.artifact("padfixed_video"):
        return (encoding or {}).get("colour") == TAGS[0]
    return None


def wanted(profile, episode, manifest) -> bool:
    """On for Deep Space Nine and Voyager unless unticked. A linked pair is joined into one file, so a part with
    nothing settled goes by the other. A PAL disc is never converted by default."""
    from fstk.media.rates import project_rates
    from fstk.workflow.engine import EpisodeWorkspace
    from fstk.workspace.episodes import partner_of

    if not offered(episode):
        return False
    settled = _settled(manifest)
    if settled is None and (partner := partner_of(manifest)) is not None:
        store = EpisodeWorkspace(profile, partner).store
        if store.exists():
            settled = _settled(store.load())
    if settled is None:
        return not project_rates(manifest).pal
    return settled


def filter_chain() -> str:
    """10-bit 4:4:4 in and out; the encoder's own pixel format is made afterwards.

    The published recipe's zscale step only changes the gamma, from 2.2 to 2.4, of each color. Done here with filters
    every FFmpeg has (CP294): the Mac's has no zscale. Within 2 steps of 1023 of the recipe in brightness on 99% of
    test colors, 9 at most in any plane. The colors are held at 80% meanwhile, so brighter-than-white is not cut off."""
    room = "0.8"
    scale = "flags=bicubic+accurate_rnd+full_chroma_int+full_chroma_inp"
    gamma = f"'{room}*maxval*pow(val/maxval/{room},11/12)'"
    return ("format=yuv444p16le,"
            f"lutyuv=y='4096+(val-4096)*{room}':u='32768+(val-32768)*{room}':v='32768+(val-32768)*{room}',"
            f"scale=in_color_matrix=fcc:in_range=tv:out_range=pc:{scale},format=gbrp16le,"
            f"lutrgb=r={gamma}:g={gamma}:b={gamma},"
            f"scale=out_color_matrix=fcc:in_range=pc:out_range=tv:{scale},format=yuv444p16le,"
            f"lutyuv=y='4096+(val-4096)/{room}':u='32768+(val-32768)/{room}':v='32768+(val-32768)/{room}',"
            "format=yuv444p10le,"
            "colorspace=ispace=fcc:itrc=bt709:iprimaries=bt470m:irange=tv:fast=0:dither=fsb:wpadapt=bradford:"
            "all=bt709:range=tv:format=yuv444p10")


def encode_filter(pix_fmt: str, *, interlaced: bool) -> str:
    """The ``-vf`` of a converted encode: the conversion, then down to the delivered pixel format (field by
    field for an interlaced output, so the two fields' chroma is not mixed)."""
    return (f"{filter_chain()},scale=flags=bicubic+accurate_rnd+full_chroma_int:interl={int(interlaced)},"
            f"format={pix_fmt}")

# ADR 0026: An optional BT.470M → BT.709 conversion for Deep Space Nine and Voyager, off by default

Status: accepted (2026-12-22, CP284; owner asked for the checkbox). Amends ADR 0020, whose default stands.

## Context
A published analysis (Jon Poeschek, x.com, 2025-06) proposes that Deep Space Nine and Voyager were finished in the
1953 NTSC colors (BT.470M), and that treating the video as SMPTE 170M shows duller reds and cooler skin than
intended. Its author gives an FFmpeg command that converts BT.470M to BT.709 (doom9 thread 186417, page 4). The claim
is not proven: project doc FINDING-BT470M-COLOR-CLAIM has the research and comparisons on S01E10. The conversion
helps some shots and pushes others too far (skin very warm, red clipped in teal).

## Decision
1. **Off by default, per episode, the person's choice.** A checkbox in the Add an episode window and Episode › Disc
   setup › BT.470M → BT.709 Colorspace. Offered for DS9 and VOY only. Both parts of a linked pair get one setting.
2. **The author's command, as published** (zscale from the FCC matrix and BT.470M transfer and primaries, then
   colorspace to BT.709 with error-diffusion dither and Bradford adaptation), run at 10-bit 4:4:4 and brought back to
   the episode's chroma layout. The finished file is tagged BT.709.
3. **Only the final encode applies it.** The captures, stack master and working files are untouched, so it can be
   turned on or off later: the encode reports itself out of date and only it and the steps after it run again.
4. The encode check compares the file with its source converted the same way. PAL sources are refused, as is an
   FFmpeg without the zscale and colorspace filters.

## Consequences
- ADR 0020 still holds otherwise: no grading, no levels or saturation changes, decoder settings unchanged.
- The conversion lifts dark grays slightly (20% gray 51 → 59 of 255) and warms skin.
- DVD 5.1 audio, subtitles and timing are unaffected.

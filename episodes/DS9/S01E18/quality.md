# Quality report: DS9:S01E18 Dramatis Personae

**Verdict: REVIEW**  (pass 16, note 16, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.9 dB (38.0-39.9), black 41.5 dB; M1: white 38.4 dB (37.4-39.3), black 40.9 dB; P1: white 40.8 dB (39.5-41.9), black 42.5 dB; P2: white 41.7 dB (40.6-42.7), black 43.4 dB; P3: white 41.6 dB (40.6-42.6), black 43.3 dB. Orc estimates the stack 4.4 dB cleaner than the best capture alone (about 46.1 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 8,848 in the picture across the captures (L1 1,687, M1 1,751, P1 1,977, P2 1,721, P3 1,712; 11,934 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 16.0; median luma: 6.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 145:173, DAR 10817:8304 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.985 → 0.565 (-42.6%), still-area color flicker 1.321 → 0.505 (-61.8%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.361 codes above flat areas (ratio 1.272, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 282,182 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 19,589 concealed from a neighboring frame, 241,753 left as they are; 110 of those look like real disc dropouts; 28,388 more lie in the rows and columns that are cut off (the disc's caption signal), and do not count |
| Dropouts | dark dots in bright letters and windows | NOTE | 213,882 pixels mended in 4,332 frames, from the frames and lines around |
| Dropouts | letters of credits and titles | NOTE | 37 cards in 1,938 frames: each letter from all frames of its card |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5988, samples 2717, std 1.7892 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 8 video-origin stretch(es), 45.38 s at constant 23.976p (nearest real pictures); 1 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 168,806 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,120 repaired by prediction; 164,686 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -25.4 LUFS, LRA 11.0 LU, true peak -6.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.50 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 350 uncorrectable C2 frames, 4,152 samples muted by the decoder, 2 sections missing (decoder rating POOR); chosen from 5 captures decoded. 1 damaged place filled with the same sound from P2: 23:48.5 (24 ms). Still silent, no capture has the sound: 40:59.3 (23 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 5940:7087 (expected 145:173) |
| Delivered stream | display_aspect_ratio | PASS | 99:76 (expected 10817:8304) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |
| Operator fixes | frames 53908..53908 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.946 of the neighbor's: chosen by eye in the final review |
| Operator fixes | frames 57706..57706 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.879 of the neighbor's: chosen by eye in the final review |
| Operator fixes | frames 60838..60838 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.913 of the neighbor's: likely disc dropout left as captured (the lines around it are not found again well enough (6.9 codes)) |
| Operator fixes | frames 61152..61152 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.932 of the neighbor's: chosen by eye in the final review |
| Operator fixes | frames 61248..61248 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.924 of the neighbor's: chosen by eye in the final review |
| Operator fixes | frames 62267..62267 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.948 of the neighbor's: chosen by eye in the final review |

## Moments worth a look

- 150.9 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.8 codes))
- 166.7 s: likely disc dropout left as captured (the lines around it are not found again well enough (4.3 codes))
- 207.9 s: likely disc dropout left as captured (the lines around it are not found again well enough (6.2 codes))
- 210.0 s: likely disc dropout left as captured (the lines around it are not found again well enough (8.4 codes))
- 212.3 s: likely disc dropout left as captured (the lines around it are not found again well enough (9.0 codes))
- 216.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.7 codes))
- 284.7 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.9 codes))
- 500.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.4 codes))
- 842.8 s: likely disc dropout left as captured (the lines around it are not found again well enough (10.5 codes))
- 1196.4 s: likely disc dropout left as captured (the lines around it are not found again well enough (3.9 codes))
- 1485.5 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.2 codes))
- 2003.5 s: likely disc dropout left as captured (the lines around it are not found again well enough (8.3 codes))
- 2032.4 s: likely disc dropout left as captured (the lines around it are not found again well enough (9.0 codes))
- 2323.7 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.8 codes))
- 2350.7 s: likely disc dropout left as captured (the lines around it are not found again well enough (8.2 codes))
- 2390.5 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.7 codes))
- 2407.0 s: likely disc dropout left as captured (the lines around it are not found again well enough (6.0 codes))
- 2410.6 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.1 codes))
- 2538.7 s: likely disc dropout left as captured (the lines around it are not found again well enough (4.4 codes))
- 2547.6 s: likely disc dropout left as captured (the lines around it are not found again well enough (6.1 codes))
- 2551.3 s: likely disc dropout left as captured (the lines around it are not found again well enough (3.9 codes))
- 2555.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.7 codes))
- 2593.6 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.2 codes))
- 2715.0 s: likely disc dropout left as captured (in two frames in a row; the lines around it are not found again well enough (5.5 codes))

Contact sheet: episode-contact-20261230t035502.png

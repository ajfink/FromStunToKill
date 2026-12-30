# Quality report: DS9:S01E14 The Storyteller

**Verdict: REVIEW**  (pass 17, note 12, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.5 dB (37.2-39.5), black 41.8 dB; M1: white 38.0 dB (36.8-39.1), black 41.5 dB; P1: white 40.3 dB (39.2-41.3), black 42.7 dB; P2: white 38.9 dB (37.6-40.1), black 41.8 dB; P3: white 41.1 dB (40.0-42.0), black 43.5 dB. Orc estimates the stack 4.1 dB cleaner than the best capture alone (about 45.2 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 10,624 in the picture across the captures (L1 1,757, M1 2,366, P1 2,676, P2 1,792, P3 2,033; 14,152 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 1091:1302, DAR 406943:312480 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.033 → 0.597 (-42.2%), still-area color flicker 1.335 → 0.513 (-61.6%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.316 codes above flat areas (ratio 1.241, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 315,041 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 13,137 concealed from a neighboring frame, 275,359 left as they are; 17 of those look like real disc dropouts; 27,694 more lie in the rows and columns that are cut off (the disc's caption signal), and do not count |
| Dropouts | dark dots in bright letters and windows | NOTE | 31,216 pixels mended in 1,858 frames, from the frames and lines around |
| Dropouts | letters of credits and titles | NOTE | 45 cards in 2,240 frames: each letter from all frames of its card |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5777, samples 2723, std 1.7758 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (nearest real pictures); 4 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 170,658 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,288 repaired by prediction; 166,370 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -22.6 LUFS, LRA 13.0 LU, true peak -5.7 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.55 s before the speech, on the DVD 0.50 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 875 uncorrectable C2 frames, 10,380 samples muted by the decoder, 5 sections missing (decoder rating POOR); chosen from 5 captures decoded. 4 damaged places filled with the same sound from M1, P1: 1:22.1 (24 ms), 8:02.4 (24 ms), 15:20.5 (24 ms), 31:14.8 (24 ms). Still silent, no capture has the sound: 10:54.1 (23 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 13440:16039 (expected 1091:1302) |
| Delivered stream | display_aspect_ratio | PASS | 56:43 (expected 406943:312480) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |
| Operator fixes | frames 24874..24874 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.862 of the neighbor's: chosen by eye in the final review |
| Operator fixes | frames 60769..60769 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.871 of the neighbor's: chosen by eye in the final review |

## Moments worth a look

- 1.0 s: audio click left as captured
- 5.6 s: audio click left as captured
- 159.8 s: likely disc dropout left as captured (the lines around it are not found again well enough (10.8 codes))
- 162.8 s: likely disc dropout left as captured (the lines around it are not found again well enough (8.5 codes))
- 165.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.9 codes))
- 235.0 s: likely disc dropout left as captured (the lines around it are not found again well enough (6.5 codes))
- 426.8 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.9 codes))
- 654.1 s: 23 ms of silence no capture could fill
- 731.1 s: likely disc dropout left as captured (in two frames in a row; the lines around it are not found again well enough (5.7 codes))
- 1026.8 s: likely disc dropout left as captured (the lines around it are not found again well enough (7.2 codes))
- 1856.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (5.0 codes))
- 1973.1 s: likely disc dropout left as captured (in two frames in a row; the lines around it are not found again well enough (4.3 codes))
- 2491.5 s: likely disc dropout left as captured (the lines around it are not found again well enough (8.3 codes))
- 2510.0 s: likely disc dropout left as captured (the lines around it are not found again well enough (9.6 codes))
- 2539.1 s: likely disc dropout left as captured (the lines around it are not found again well enough (18.2 codes))

Contact sheet: episode-contact-20261230t035338.png

# Quality report: DS9:S01E17 The Forsaken

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.4 dB (37.3-39.4), black 41.2 dB; M1: white 37.7 dB (36.6-38.8), black 40.8 dB; P1: white 40.1 dB (38.9-41.2), black 42.2 dB; P2: white 40.9 dB (39.8-42.0), black 42.9 dB; P3: white 40.8 dB (39.7-42.0), black 42.8 dB. Orc estimates the stack 4.9 dB cleaner than the best capture alone (about 45.8 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 27,037 in the picture across the captures (L1 3,702, M1 6,275, P1 5,837, P2 4,038, P3 7,185; 37,017 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: 3.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 10, 'top': 4}, SAR 1671:1994, DAR 207761:159520 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.054 → 0.593 (-43.7%), still-area color flicker 1.585 → 0.59 (-62.8%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.385 codes above flat areas (ratio 1.273, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 167,855 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 12,714 concealed from a neighboring frame, 153,316 left as they are; 1,035 of those look like real disc dropouts; 37,310 more lie in the rows and columns that are cut off (the disc's caption signal), and do not count |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6197, samples 2715, std 1.8032 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 2 video-origin stretch(es), 7.51 s at constant 23.976p (nearest real pictures); 5 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 187,158 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 6,325 repaired by prediction; 180,833 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -25.1 LUFS, LRA 10.1 LU, true peak -1.1 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.50 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 1,587 uncorrectable C2 frames, 17,904 samples muted by the decoder, 2 sections missing (decoder rating POOR); chosen from 5 captures decoded. 7 damaged places filled with the same sound from M1: 8:43.9 (24 ms), 17:37.1 (24 ms), 30:24.0 (17 ms), 30:24.7 (21 ms), 30:24.9 (17 ms), 30:25.1 (15 ms), 31:18.5 (18 ms). Still silent, no capture has the sound: 17:37.1 (4 ms), 17:37.2 (6 ms), 17:37.2 (8 ms), 17:40.9 (24 ms), 37:51.8 (22 ms), 42:41.5 (1 ms), 42:41.5 (5 ms), 42:41.5 (1 ms), 43:00.6 (16 ms), 43:00.7 (6 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 8440:10071 (expected 1671:1994) |
| Delivered stream | display_aspect_ratio | PASS | 211:162 (expected 207761:159520) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 129.5 s: likely disc dropout left as captured (copied patch grain ratio 0.32 outside (0.7, 1.4))
- 323.7 s: likely disc dropout left as captured (copied patch grain ratio 4.67 outside (0.7, 1.4))
- 325.7 s: likely disc dropout left as captured (copied patch grain ratio 3.32 outside (0.7, 1.4))
- 392.2 s: likely disc dropout left as captured (copied patch grain ratio 1.56 outside (0.7, 1.4))
- 743.2 s: likely disc dropout left as captured (copied patch grain ratio 1.84 outside (0.7, 1.4))
- 857.6 s: likely disc dropout left as captured (copied patch grain ratio 0.66 outside (0.7, 1.4))
- 1001.5 s: likely disc dropout left as captured (copied patch grain ratio 0.59 outside (0.7, 1.4))
- 1084.8 s: likely disc dropout left as captured (copied patch grain ratio 0.38 outside (0.7, 1.4))
- 1200.5 s: likely disc dropout left as captured (best surround match 4.61 exceeds 3.69 (motion or scene change))
- 1789.6 s: likely disc dropout left as captured (best surround match 5.14 exceeds 3.58 (motion or scene change))
- 1791.9 s: likely disc dropout left as captured (copied patch grain ratio 2.51 outside (0.7, 1.4))
- 2098.3 s: likely disc dropout left as captured (best surround match 4.27 exceeds 3.47 (motion or scene change))
- 2438.6 s: likely disc dropout left as captured (copied patch grain ratio 1.76 outside (0.7, 1.4))
- 2446.5 s: likely disc dropout left as captured (best surround match 4.68 exceeds 3.52 (motion or scene change))
- 2592.5 s: likely disc dropout left as captured (copied patch grain ratio 0.38 outside (0.7, 1.4))
- 2613.3 s: likely disc dropout left as captured (copied patch grain ratio 1.50 outside (0.7, 1.4))
- 2647.3 s: likely disc dropout left as captured (best surround match 5.56 exceeds 3.31 (motion or scene change))
- 2661.3 s: likely disc dropout left as captured (best surround match 6.38 exceeds 5.25 (motion or scene change))
- 2671.2 s: likely disc dropout left as captured (best surround match 5.20 exceeds 5.17 (motion or scene change))
- 2681.1 s: likely disc dropout left as captured (best surround match 5.67 exceeds 4.51 (motion or scene change))
- 2690.3 s: likely disc dropout left as captured (copied patch grain ratio 1.45 outside (0.7, 1.4))
- 2698.4 s: likely disc dropout left as captured (copied patch grain ratio 8.50 outside (0.7, 1.4))
- 2708.5 s: likely disc dropout left as captured (copied patch grain ratio 3.70 outside (0.7, 1.4))
- 2716.2 s: likely disc dropout left as captured (best surround match 4.94 exceeds 4.04 (motion or scene change))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S01E17\reports\episode-contact-20261229t132630.png

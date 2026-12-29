# Quality report: DS9:S01E15 Progress

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.6 dB (37.4-39.6), black 41.2 dB; M1: white 38.2 dB (37.2-39.2), black 41.0 dB; P1: white 41.0 dB (40.0-42.0), black 42.7 dB; P2: white 41.5 dB (40.4-42.5), black 43.4 dB; P3: white 41.5 dB (40.4-42.5), black 43.4 dB. Orc estimates the stack 5.0 dB cleaner than the best capture alone (about 46.5 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 19,244 in the picture across the captures (L1 3,522, M1 3,748, P1 4,467, P2 4,232, P3 3,275; 26,607 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0069 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: -3.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 6, 'top': 4}, SAR 1259:1502, DAR 31475:24032 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.105 → 0.65 (-41.2%), still-area color flicker 1.544 → 0.534 (-65.4%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.415 codes above flat areas (ratio 1.292, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 310,409 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 17,412 concealed from a neighboring frame, 287,508 left as they are; 294 of those look like real disc dropouts; 28,502 more lie in the rows and columns that are cut off (the disc's caption signal), and do not count |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5898, samples 2722, std 1.9567 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (nearest real pictures); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 161,919 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 3,740 repaired by prediction; 158,179 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -25.8 LUFS, LRA 12.9 LU, true peak -0.1 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.55 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 1,439 uncorrectable C2 frames, 16,440 samples muted by the decoder, 4 sections missing (decoder rating POOR); chosen from 5 captures decoded. 9 damaged places filled with the same sound from P1, P2: 0:31.3 (24 ms), 5:23.8 (24 ms), 9:26.2 (24 ms), 22:10.4 (23 ms), 24:34.7 (24 ms), 26:11.3 (24 ms), 26:19.9 (24 ms), 26:25.8 (24 ms), 45:12.5 (24 ms). Still silent, no capture has the sound: 5:23.8 (4 ms), 5:23.8 (3 ms), 15:22.2 (8 ms), 15:22.2 (1 ms), 15:22.2 (10 ms), 33:43.6 (7 ms), 33:43.6 (7 ms), 43:30.0 (24 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 2368:2825 (expected 1259:1502) |
| Delivered stream | display_aspect_ratio | PASS | 148:113 (expected 31475:24032) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.4 s: likely disc dropout left as captured (best surround match 6.96 exceeds 2.89 (motion or scene change))
- 81.5 s: likely disc dropout left as captured (best surround match 4.94 exceeds 4.00 (motion or scene change))
- 163.6 s: likely disc dropout left as captured (copied patch grain ratio 1.52 outside (0.7, 1.4))
- 281.8 s: likely disc dropout left as captured (copied patch grain ratio 1.58 outside (0.7, 1.4))
- 310.9 s: likely disc dropout left as captured (best surround match 5.89 exceeds 3.92 (motion or scene change))
- 335.7 s: likely disc dropout left as captured (copied patch grain ratio 0.59 outside (0.7, 1.4))
- 362.4 s: likely disc dropout left as captured (copied patch grain ratio 0.35 outside (0.7, 1.4))
- 466.4 s: likely disc dropout left as captured (best surround match 5.27 exceeds 4.13 (motion or scene change))
- 550.7 s: likely disc dropout left as captured (copied patch grain ratio 0.38 outside (0.7, 1.4))
- 1051.7 s: likely disc dropout left as captured (copied patch grain ratio 1.57 outside (0.7, 1.4))
- 1179.6 s: likely disc dropout left as captured (copied patch grain ratio 1.44 outside (0.7, 1.4))
- 1209.5 s: likely disc dropout left as captured (best surround match 4.12 exceeds 3.99 (motion or scene change))
- 1387.9 s: likely disc dropout left as captured (copied patch grain ratio 1.55 outside (0.7, 1.4))
- 2235.4 s: likely disc dropout left as captured (copied patch grain ratio 0.08 outside (0.7, 1.4))
- 2488.3 s: likely disc dropout left as captured (copied patch grain ratio 1.77 outside (0.7, 1.4))
- 2584.7 s: likely disc dropout left as captured (best surround match 13.10 exceeds 3.73 (motion or scene change))
- 2681.7 s: likely disc dropout left as captured (best surround match 9.66 exceeds 4.97 (motion or scene change))
- 2691.6 s: likely disc dropout left as captured (best surround match 6.25 exceeds 4.96 (motion or scene change))
- 2694.0 s: likely disc dropout left as captured (best surround match 6.32 exceeds 5.01 (motion or scene change))
- 2696.3 s: likely disc dropout left as captured (copied patch grain ratio 1.47 outside (0.7, 1.4))
- 2698.5 s: likely disc dropout left as captured (best surround match 5.14 exceeds 4.95 (motion or scene change))
- 2704.1 s: likely disc dropout left as captured (best surround match 8.35 exceeds 5.00 (motion or scene change))
- 2711.6 s: likely disc dropout left as captured (best surround match 9.29 exceeds 5.08 (motion or scene change))
- 2713.7 s: likely disc dropout left as captured (copied patch grain ratio 0.42 outside (0.7, 1.4))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S01E15\reports\episode-contact-20261229t193920.png

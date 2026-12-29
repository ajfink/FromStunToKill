# Quality report: DS9:S01E18 Dramatis Personae

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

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
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.362 codes above flat areas (ratio 1.272, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 286,463 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 13,382 concealed from a neighboring frame, 252,241 left as they are; 698 of those look like real disc dropouts; 29,480 more lie in the rows and columns that are cut off (the disc's caption signal), and do not count |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5988, samples 2717, std 1.7893 |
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

## Moments worth a look

- 268.9 s: likely disc dropout left as captured (best surround match 4.97 exceeds 3.87 (motion or scene change))
- 318.4 s: likely disc dropout left as captured (copied patch grain ratio 0.52 outside (0.7, 1.4))
- 321.4 s: likely disc dropout left as captured (copied patch grain ratio 1.73 outside (0.7, 1.4))
- 457.9 s: likely disc dropout left as captured (copied patch grain ratio 0.61 outside (0.7, 1.4))
- 495.6 s: likely disc dropout left as captured (copied patch grain ratio 1.85 outside (0.7, 1.4))
- 859.9 s: likely disc dropout left as captured (copied patch grain ratio 1.79 outside (0.7, 1.4))
- 1321.8 s: likely disc dropout left as captured (copied patch grain ratio 0.19 outside (0.7, 1.4))
- 1391.8 s: likely disc dropout left as captured (copied patch grain ratio 0.30 outside (0.7, 1.4))
- 1458.5 s: likely disc dropout left as captured (copied patch grain ratio 0.65 outside (0.7, 1.4))
- 2041.0 s: likely disc dropout left as captured (no defect-free source patch in range)
- 2390.3 s: likely disc dropout left as captured (best surround match 14.19 exceeds 4.13 (motion or scene change))
- 2396.1 s: likely disc dropout left as captured (copied patch grain ratio 1.59 outside (0.7, 1.4))
- 2494.0 s: likely disc dropout left as captured (best surround match 13.25 exceeds 3.52 (motion or scene change))
- 2537.5 s: likely disc dropout left as captured (best surround match 6.55 exceeds 3.49 (motion or scene change))
- 2554.6 s: likely disc dropout left as captured (best surround match 6.85 exceeds 3.66 (motion or scene change))
- 2637.6 s: likely disc dropout left as captured (copied patch grain ratio 0.29 outside (0.7, 1.4))
- 2677.9 s: likely disc dropout left as captured (copied patch grain ratio 0.23 outside (0.7, 1.4))
- 2681.6 s: likely disc dropout left as captured (copied patch grain ratio 1.45 outside (0.7, 1.4))
- 2687.1 s: likely disc dropout left as captured (copied patch grain ratio 1.67 outside (0.7, 1.4))
- 2689.2 s: likely disc dropout left as captured (best surround match 5.98 exceeds 4.97 (motion or scene change))
- 2695.5 s: likely disc dropout left as captured (copied patch grain ratio 9.76 outside (0.7, 1.4))
- 2698.8 s: likely disc dropout left as captured (best surround match 4.54 exceeds 4.40 (motion or scene change))
- 2703.5 s: likely disc dropout left as captured (best surround match 5.17 exceeds 4.66 (motion or scene change))
- 2716.8 s: likely disc dropout left as captured (best surround match 4.15 exceeds 3.94 (motion or scene change))

Contact sheet: episode-contact-20261229t135318.png

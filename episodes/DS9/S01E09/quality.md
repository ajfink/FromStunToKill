# Quality report: DS9:S01E09 The Passenger

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 6 captures (L1, L2, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.6 dB (37.4-39.6), black 41.8 dB; L2: white 38.7 dB (37.7-39.7), black 41.8 dB; M1: white 38.3 dB (37.2-39.3), black 41.5 dB; P1: white 40.9 dB (40.0-41.8), black 43.3 dB; P2: white 41.2 dB (40.3-42.1), black 43.6 dB; P3: white 41.3 dB (40.4-42.2), black 43.8 dB. Orc estimates the stack 5.7 dB cleaner than the best capture alone (about 47.0 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 11,702 in the picture across the captures (L1 1,586, L2 1,899, M1 2,057, P1 2,017, P2 2,099, P3 2,044; 15,774 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: -3.5; white point: -17.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 4}, SAR 1663:1984, DAR 620299:476160 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.758 → 0.479 (-36.8%), still-area color flicker 1.385 → 0.472 (-65.9%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.355 codes above flat areas (ratio 1.29, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 213,533 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 16,633 concealed from a neighboring frame, 193,934 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.607, samples 2713, std 1.6423 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 7 video-origin stretch(es), 14.01 s at constant 23.976p (0 interpolated, rest nearest real field); 4 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 219,302 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,716 repaired by prediction; 213,586 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.0 LUFS, LRA 9.9 LU, true peak -3.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.55 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | L2: 478 uncorrectable C2 frames, 5,460 samples muted by the decoder, 1 section missing (decoder rating POOR); chosen from 6 captures decoded. 3 damaged places filled with the same sound from P2: 13:24.8 (17 ms), 14:21.4 (26 ms), 21:18.5 (24 ms). Nothing is left silent |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 11568:13801 (expected 1663:1984) |
| Delivered stream | display_aspect_ratio | PASS | 241:185 (expected 620299:476160) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.1 s: one-frame defect left as captured (best surround match 3.96 exceeds 3.51 (motion or scene change))
- 181.9 s: one-frame defect left as captured (best surround match 3.79 exceeds 3.24 (motion or scene change))
- 277.5 s: one-frame defect left as captured (best surround match 12.30 exceeds 3.33 (motion or scene change))
- 431.9 s: one-frame defect left as captured (copied patch grain ratio 2.44 outside (0.7, 1.4))
- 627.5 s: one-frame defect left as captured (best surround match 11.09 exceeds 3.32 (motion or scene change))
- 813.1 s: one-frame defect left as captured (best surround match 13.94 exceeds 3.52 (motion or scene change))
- 987.4 s: one-frame defect left as captured (copied patch grain ratio 2.56 outside (0.7, 1.4))
- 1079.5 s: one-frame defect left as captured (best surround match 33.05 exceeds 3.32 (motion or scene change))
- 1262.1 s: one-frame defect left as captured (best surround match 6.41 exceeds 3.28 (motion or scene change))
- 1363.2 s: one-frame defect left as captured (best surround match 14.66 exceeds 3.13 (motion or scene change))
- 1562.8 s: one-frame defect left as captured (best surround match 4.24 exceeds 3.41 (motion or scene change))
- 1653.9 s: one-frame defect left as captured (copied patch grain ratio 0.59 outside (0.7, 1.4))
- 1765.3 s: one-frame defect left as captured (best surround match 27.61 exceeds 3.24 (motion or scene change))
- 1878.5 s: one-frame defect left as captured (copied patch grain ratio 2.17 outside (0.7, 1.4))
- 1946.6 s: one-frame defect left as captured (best surround match 7.68 exceeds 3.43 (motion or scene change))
- 2044.9 s: one-frame defect left as captured (best surround match 13.59 exceeds 3.27 (motion or scene change))
- 2126.6 s: one-frame defect left as captured (best surround match 10.11 exceeds 3.81 (motion or scene change))
- 2151.9 s: one-frame defect left as captured (best surround match 8.96 exceeds 4.07 (motion or scene change))
- 2218.6 s: one-frame defect left as captured (best surround match 49.62 exceeds 3.31 (motion or scene change))
- 2401.0 s: one-frame defect left as captured (copied patch grain ratio 2.64 outside (0.7, 1.4))
- 2516.3 s: one-frame defect left as captured (best surround match 35.49 exceeds 3.16 (motion or scene change))
- 2658.1 s: one-frame defect left as captured (best surround match 3.92 exceeds 3.54 (motion or scene change))
- 2698.7 s: one-frame defect left as captured (copied patch grain ratio 3.26 outside (0.7, 1.4))
- 2713.8 s: one-frame defect left as captured (best surround match 5.54 exceeds 3.89 (motion or scene change))

Contact sheet: episode-contact-20261228t155737.png

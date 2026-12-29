# Quality report: DS9:S02E01 The Homecoming-JP

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 6 captures (L1, L2, L3, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.4 dB (37.4-39.3), black 41.5 dB; L2: white 38.2 dB (37.1-39.2), black 41.3 dB; L3: white 38.5 dB (37.6-39.4), black 41.4 dB; M1: white 38.2 dB (37.2-39.1), black 41.3 dB; P1: white 40.8 dB (39.8-41.7), black 43.0 dB; P2: white 40.9 dB (40.0-41.8), black 43.1 dB. Orc estimates the stack 5.2 dB cleaner than the best capture alone (about 46.1 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 40,250 in the picture across the captures (L1 2,921, L2 2,274, L3 3,265, M1 25,659, P1 2,950, P2 3,181; 55,991 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: 4.5; median luma: 6.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 927:1106, DAR 115257:88480 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.872 → 0.554 (-36.5%), still-area color flicker 1.236 → 0.524 (-57.6%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.253 codes above flat areas (ratio 1.205, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 419,876 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 33,115 concealed from a neighboring frame, 375,776 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5861, samples 2719, std 1.7014 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 5 video-origin stretch(es), 28.86 s at constant 23.976p (0 interpolated, rest nearest real field); 8 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 176,311 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,291 repaired by prediction; 171,020 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -25.3 LUFS, LRA 13.0 LU, true peak 0.3 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.45 s before the speech, on the DVD 0.45 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | P1: 815 uncorrectable C2 frames, 9,624 samples muted by the decoder, 3 sections missing (decoder rating POOR); chosen from 6 captures decoded. 7 damaged places filled with the same sound from L3: -0:47.0 (3 ms), 6:17.1 (24 ms), 9:42.6 (24 ms), 23:33.5 (17 ms), 23:35.6 (23 ms), 30:37.0 (24 ms), 43:46.1 (24 ms). Nothing is left silent |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 5940:7087 (expected 927:1106) |
| Delivered stream | display_aspect_ratio | PASS | 99:76 (expected 115257:88480) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.4 s: one-frame defect left as captured (copied patch grain ratio 0.65 outside (0.7, 1.4))
- 147.7 s: one-frame defect left as captured (best surround match 6.33 exceeds 3.74 (motion or scene change))
- 424.6 s: one-frame defect left as captured (best surround match 4.85 exceeds 3.55 (motion or scene change))
- 545.8 s: one-frame defect left as captured (best surround match 7.21 exceeds 3.61 (motion or scene change))
- 831.9 s: one-frame defect left as captured (best surround match 15.27 exceeds 3.46 (motion or scene change))
- 990.9 s: one-frame defect left as captured (best surround match 8.59 exceeds 3.59 (motion or scene change))
- 1231.6 s: one-frame defect left as captured (best surround match 20.51 exceeds 4.59 (motion or scene change))
- 1235.7 s: one-frame defect left as captured (best surround match 12.43 exceeds 6.28 (motion or scene change))
- 1244.5 s: one-frame defect left as captured (best surround match 22.48 exceeds 5.87 (motion or scene change))
- 1249.7 s: one-frame defect left as captured (best surround match 14.19 exceeds 5.14 (motion or scene change))
- 1261.6 s: one-frame defect left as captured (best surround match 22.85 exceeds 4.68 (motion or scene change))
- 1302.6 s: one-frame defect left as captured (best surround match 9.44 exceeds 4.44 (motion or scene change))
- 1353.6 s: one-frame defect left as captured (best surround match 19.95 exceeds 5.44 (motion or scene change))
- 1370.0 s: one-frame defect left as captured (best surround match 12.38 exceeds 5.53 (motion or scene change))
- 1387.0 s: one-frame defect left as captured (best surround match 10.25 exceeds 5.87 (motion or scene change))
- 1407.8 s: one-frame defect left as captured (best surround match 20.06 exceeds 4.05 (motion or scene change))
- 1420.7 s: one-frame defect left as captured (best surround match 12.81 exceeds 4.77 (motion or scene change))
- 1432.3 s: one-frame defect left as captured (best surround match 8.29 exceeds 4.63 (motion or scene change))
- 1483.7 s: one-frame defect left as captured (best surround match 44.49 exceeds 3.41 (motion or scene change))
- 1711.7 s: one-frame defect left as captured (best surround match 8.12 exceeds 3.29 (motion or scene change))
- 1936.9 s: one-frame defect left as captured (best surround match 5.20 exceeds 3.48 (motion or scene change))
- 2229.8 s: one-frame defect left as captured (best surround match 4.29 exceeds 3.75 (motion or scene change))
- 2488.8 s: one-frame defect left as captured (best surround match 7.68 exceeds 3.42 (motion or scene change))
- 2719.6 s: one-frame defect left as captured (best surround match 18.41 exceeds 4.45 (motion or scene change))

Contact sheet: episode-contact-20261224t212350.png

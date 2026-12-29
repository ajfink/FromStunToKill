# Quality report: DS9:S02E12 The Alternate

**Verdict: REVIEW**  (pass 16, note 8, flag 3, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.4 dB (37.4-39.4), black 41.6 dB; L2: white 38.4 dB (37.0-39.6), black 41.6 dB; M1: white 38.0 dB (36.3-39.3), black 41.4 dB; P1: white 41.8 dB (40.3-43.0), black 43.8 dB; P2: white 41.5 dB (40.4-42.5), black 43.5 dB. Orc estimates the stack 4.1 dB cleaner than the best capture alone (about 45.9 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 8,528 in the picture across the captures (L1 1,687, L2 1,290, M1 1,531, P1 1,932, P2 2,088; 12,264 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 4}, SAR 1077:1285, DAR 133907:102800 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.791 → 0.422 (-46.6%), still-area color flicker 1.292 → 0.652 (-49.5%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.293 codes above flat areas (ratio 1.236, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 311,303 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 20,202 concealed from a neighboring frame, 280,864 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6223, samples 2721, std 1.6337 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 2 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 174,513 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,086 repaired by prediction; 169,427 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -22.8 LUFS, LRA 11.1 LU, true peak 0.0 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.45 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 1,745 uncorrectable C2 frames, 19,608 samples muted by the decoder, 4 sections missing (decoder rating POOR); chosen from 5 captures decoded. 7 damaged places filled with the same sound from L2, M1: -0:24.8 (24 ms), 0:29.6 (14 ms), 5:39.2 (24 ms), 19:05.7 (26 ms), 35:47.4 (24 ms), 38:57.0 (38 ms), 42:42.6 (24 ms). Still silent, no capture has the sound: 5:39.2 (10 ms), 5:39.2 (2 ms), 5:39.2 (5 ms), 5:41.8 (17 ms), 11:15.2 (3 ms), 14:20.4 (18 ms), 29:53.7 (10 ms), 29:53.7 (11 ms), 37:49.8 (15 ms) |
| Delivery | QC gates | FLAG | pass 13, warn 1, fail 0, skip 0 |
| Delivery | absolute A/V | FLAG | constant -0.5 ms, slope -5.0 ppm, rms 11.0 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 15 DVD alignment break(s); 1 window(s) not checked: the DVD alignment line is wrong at LD 40:49–41:31 (it drifts faster than two discs can differ), so it is no reference for sync there |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 4064:4849 (expected 1077:1285) |
| Delivered stream | display_aspect_ratio | PASS | 254:195 (expected 133907:102800) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.6 s: one-frame defect left as captured (copied patch grain ratio 3.18 outside (0.7, 1.4))
- 95.5 s: one-frame defect left as captured (best surround match 24.78 exceeds 3.70 (motion or scene change))
- 261.1 s: one-frame defect left as captured (best surround match 7.06 exceeds 3.52 (motion or scene change))
- 312.1 s: one-frame defect left as captured (best surround match 15.79 exceeds 3.52 (motion or scene change))
- 472.6 s: one-frame defect left as captured (best surround match 8.81 exceeds 3.59 (motion or scene change))
- 647.8 s: one-frame defect left as captured (best surround match 21.98 exceeds 3.52 (motion or scene change))
- 779.4 s: one-frame defect left as captured (best surround match 6.79 exceeds 5.38 (motion or scene change))
- 827.8 s: one-frame defect left as captured (best surround match 6.85 exceeds 3.60 (motion or scene change))
- 874.2 s: one-frame defect left as captured (best surround match 14.47 exceeds 3.66 (motion or scene change))
- 909.3 s: one-frame defect left as captured (copied patch grain ratio 2.17 outside (0.7, 1.4))
- 996.3 s: one-frame defect left as captured (best surround match 8.56 exceeds 3.33 (motion or scene change))
- 1124.5 s: one-frame defect left as captured (best surround match 24.81 exceeds 3.23 (motion or scene change))
- 1326.0 s: one-frame defect left as captured (best surround match 19.66 exceeds 3.89 (motion or scene change))
- 1482.4 s: one-frame defect left as captured (best surround match 8.00 exceeds 4.18 (motion or scene change))
- 1651.3 s: one-frame defect left as captured (copied patch grain ratio 0.14 outside (0.7, 1.4))
- 1889.9 s: one-frame defect left as captured (best surround match 5.38 exceeds 3.16 (motion or scene change))
- 2071.1 s: one-frame defect left as captured (best surround match 12.19 exceeds 3.52 (motion or scene change))
- 2246.8 s: one-frame defect left as captured (copied patch grain ratio 0.41 outside (0.7, 1.4))
- 2418.8 s: one-frame defect left as captured (best surround match 5.30 exceeds 3.38 (motion or scene change))
- 2490.1 s: one-frame defect left as captured (best surround match 9.83 exceeds 3.57 (motion or scene change))
- 2525.1 s: one-frame defect left as captured (best surround match 15.09 exceeds 3.95 (motion or scene change))
- 2545.0 s: one-frame defect left as captured (best surround match 4.49 exceeds 3.35 (motion or scene change))
- 2702.4 s: one-frame defect left as captured (best surround match 8.63 exceeds 4.31 (motion or scene change))
- 2722.8 s: one-frame defect left as captured (best surround match 5.50 exceeds 4.35 (motion or scene change))

Contact sheet: episode-contact-20261226t031945.png

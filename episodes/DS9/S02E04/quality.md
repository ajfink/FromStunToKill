# Quality report: DS9:S02E04 Invasive Procedures

**Verdict: CLEAN**  (pass 18, note 8, flag 0, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, L3, M1, P4): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 37.4 dB (35.6-38.7), black 40.4 dB; L2: white 37.0 dB (35.7-38.2), black 40.2 dB; L3: white 37.4 dB (36.0-38.5), black 40.3 dB; M1: white 36.7 dB (35.4-38.0), black 40.0 dB; P4: white 15.4 dB (0.0-39.8), black 41.3 dB. Orc estimates the stack 4.2 dB cleaner than the best capture alone (about 41.6 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 15,913 in the picture across the captures (L1 3,631, L2 3,372, L3 2,554, M1 3,795, P4 2,561; 21,617 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 8, 'top': 4}, SAR 1051:1254, DAR 17867:13680 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.134 → 0.646 (-43.0%), still-area color flicker 1.628 → 0.553 (-66.0%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.374 codes above flat areas (ratio 1.244, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 195,470 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 14,162 concealed from a neighboring frame, 174,608 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6143, samples 2722, std 2.0653 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 5 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 154,874 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 7,733 repaired by prediction; 147,141 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -25.2 LUFS, LRA 9.3 LU, true peak -5.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.45 s before the speech, on the DVD 0.45 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | L2: 339 uncorrectable C2 frames, 3,960 samples muted by the decoder, 1 section missing (decoder rating POOR); chosen from 5 captures decoded. 2 damaged places filled with the same sound from L1: 10:36.1 (24 ms), 16:19.9 (23 ms). Nothing is left silent |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 7680:9163 (expected 1051:1254) |
| Delivered stream | display_aspect_ratio | PASS | 64:49 (expected 17867:13680) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.1 s: one-frame defect left as captured (copied patch grain ratio 0.52 outside (0.7, 1.4))
- 87.1 s: one-frame defect left as captured (best surround match 5.32 exceeds 3.84 (motion or scene change))
- 170.6 s: one-frame defect left as captured (best surround match 7.43 exceeds 5.84 (motion or scene change))
- 284.4 s: one-frame defect left as captured (best surround match 10.08 exceeds 4.30 (motion or scene change))
- 328.3 s: one-frame defect left as captured (best surround match 3.76 exceeds 3.54 (motion or scene change))
- 478.7 s: one-frame defect left as captured (best surround match 13.79 exceeds 3.77 (motion or scene change))
- 574.0 s: one-frame defect left as captured (best surround match 17.90 exceeds 3.86 (motion or scene change))
- 708.0 s: one-frame defect left as captured (best surround match 5.51 exceeds 4.10 (motion or scene change))
- 915.4 s: one-frame defect left as captured (best surround match 9.02 exceeds 3.70 (motion or scene change))
- 994.4 s: one-frame defect left as captured (best surround match 9.18 exceeds 3.72 (motion or scene change))
- 1100.7 s: one-frame defect left as captured (copied patch grain ratio 0.54 outside (0.7, 1.4))
- 1184.9 s: one-frame defect left as captured (best surround match 23.37 exceeds 3.63 (motion or scene change))
- 1241.0 s: one-frame defect left as captured (copied patch grain ratio 1.42 outside (0.7, 1.4))
- 1340.8 s: one-frame defect left as captured (best surround match 10.31 exceeds 3.58 (motion or scene change))
- 1487.2 s: one-frame defect left as captured (best surround match 5.76 exceeds 3.85 (motion or scene change))
- 1564.3 s: one-frame defect left as captured (best surround match 4.39 exceeds 4.35 (motion or scene change))
- 1838.0 s: one-frame defect left as captured (best surround match 20.45 exceeds 4.13 (motion or scene change))
- 1977.7 s: one-frame defect left as captured (best surround match 6.53 exceeds 3.79 (motion or scene change))
- 2018.1 s: one-frame defect left as captured (copied patch grain ratio 2.70 outside (0.7, 1.4))
- 2161.5 s: one-frame defect left as captured (best surround match 4.93 exceeds 4.46 (motion or scene change))
- 2239.3 s: one-frame defect left as captured (best surround match 20.05 exceeds 4.51 (motion or scene change))
- 2292.0 s: one-frame defect left as captured (best surround match 12.54 exceeds 3.91 (motion or scene change))
- 2474.7 s: one-frame defect left as captured (best surround match 6.88 exceeds 3.82 (motion or scene change))
- 2723.3 s: one-frame defect left as captured (best surround match 5.90 exceeds 4.12 (motion or scene change))

Contact sheet: episode-contact-20261225t013941.png

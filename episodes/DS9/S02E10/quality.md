# Quality report: DS9:S02E10 Sanctuary

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.0 dB (37.0-39.0), black 41.1 dB; L2: white 37.9 dB (36.9-38.9), black 41.0 dB; M1: white 37.9 dB (36.8-38.8), black 41.0 dB; P1: white 41.2 dB (40.0-42.2), black 43.3 dB; P2: white 41.3 dB (40.1-42.4), black 43.5 dB. Orc estimates the stack 4.6 dB cleaner than the best capture alone (about 45.9 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 13,788 in the picture across the captures (L1 1,486, L2 1,605, M1 7,247, P1 1,869, P2 1,581; 20,347 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 8, 'top': 4}, SAR 1139:1359, DAR 212993:163080 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.932 → 0.504 (-45.9%), still-area color flicker 1.44 → 0.633 (-56.0%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.292 codes above flat areas (ratio 1.235, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 254,295 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 18,232 concealed from a neighboring frame, 232,668 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5579, samples 2723, std 1.7294 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 9 video-origin stretch(es), 31.87 s at constant 23.976p (0 interpolated, rest nearest real field); 6 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 183,750 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 7,113 repaired by prediction; 176,637 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.0 LUFS, LRA 10.0 LU, true peak -0.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.55 s before the speech, on the DVD 0.50 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P1: 909 uncorrectable C2 frames, 10,344 samples muted by the decoder, 1 section missing (decoder rating POOR); chosen from 5 captures decoded. Still silent, no capture has the sound: 0:27.0 (4 ms), 0:27.0 (5 ms), 0:27.1 (11 ms), 7:55.0 (2 ms), 7:55.0 (8 ms), 7:55.0 (12 ms), 10:22.4 (23 ms), 11:28.1 (8 ms), 11:28.1 (9 ms), 24:47.2 (7 ms), 24:47.2 (2 ms), 24:47.2 (5 ms) and 2 more |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 9560:11407 (expected 1139:1359) |
| Delivered stream | display_aspect_ratio | PASS | 239:183 (expected 212993:163080) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.4 s: one-frame defect left as captured (copied patch grain ratio 0.70 outside (0.7, 1.4))
- 102.6 s: one-frame defect left as captured (best surround match 24.05 exceeds 3.84 (motion or scene change))
- 129.3 s: one-frame defect left as captured (best surround match 4.73 exceeds 3.99 (motion or scene change))
- 251.1 s: one-frame defect left as captured (best surround match 5.23 exceeds 4.13 (motion or scene change))
- 382.9 s: one-frame defect left as captured (best surround match 7.92 exceeds 7.35 (motion or scene change))
- 501.9 s: one-frame defect left as captured (best surround match 9.10 exceeds 3.64 (motion or scene change))
- 592.3 s: one-frame defect left as captured (best surround match 35.47 exceeds 4.71 (motion or scene change))
- 653.3 s: one-frame defect left as captured (best surround match 14.58 exceeds 3.56 (motion or scene change))
- 716.3 s: one-frame defect left as captured (best surround match 14.48 exceeds 3.52 (motion or scene change))
- 1010.3 s: one-frame defect left as captured (copied patch grain ratio 0.49 outside (0.7, 1.4))
- 1237.9 s: one-frame defect left as captured (best surround match 9.82 exceeds 3.64 (motion or scene change))
- 1247.0 s: one-frame defect left as captured (best surround match 6.43 exceeds 3.56 (motion or scene change))
- 1350.1 s: one-frame defect left as captured (best surround match 14.54 exceeds 3.47 (motion or scene change))
- 1379.3 s: one-frame defect left as captured (best surround match 7.25 exceeds 3.37 (motion or scene change))
- 1416.7 s: one-frame defect left as captured (best surround match 4.47 exceeds 3.57 (motion or scene change))
- 1535.2 s: one-frame defect left as captured (best surround match 9.47 exceeds 3.52 (motion or scene change))
- 1661.9 s: one-frame defect left as captured (best surround match 31.18 exceeds 3.37 (motion or scene change))
- 1786.1 s: one-frame defect left as captured (best surround match 4.76 exceeds 3.36 (motion or scene change))
- 1827.7 s: one-frame defect left as captured (best surround match 4.59 exceeds 3.44 (motion or scene change))
- 1913.9 s: one-frame defect left as captured (best surround match 32.41 exceeds 3.28 (motion or scene change))
- 2015.4 s: one-frame defect left as captured (copied patch grain ratio 2.42 outside (0.7, 1.4))
- 2239.3 s: one-frame defect left as captured (best surround match 10.99 exceeds 3.54 (motion or scene change))
- 2422.8 s: one-frame defect left as captured (best surround match 4.32 exceeds 3.32 (motion or scene change))
- 2724.2 s: one-frame defect left as captured (best surround match 13.15 exceeds 4.16 (motion or scene change))

Contact sheet: episode-contact-20261225t125828.png

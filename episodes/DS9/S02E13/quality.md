# Quality report: DS9:S02E13 Armageddon Game

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.3 dB (37.2-39.3), black 41.5 dB; L2: white 38.4 dB (37.4-39.4), black 41.6 dB; M1: white 38.3 dB (36.9-39.4), black 41.4 dB; P1: white 41.4 dB (40.3-42.4), black 43.8 dB; P2: white 41.4 dB (40.2-42.4), black 43.7 dB. Orc estimates the stack 3.9 dB cleaner than the best capture alone (about 45.3 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 6,350 in the picture across the captures (L1 1,085, L2 1,124, M1 1,755, P1 988, P2 1,398; 8,730 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0001 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 13.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 1072:1279, DAR 24991:19185 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.887 → 0.523 (-41.0%), still-area color flicker 1.385 → 0.438 (-68.4%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.388 codes above flat areas (ratio 1.316, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 228,880 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 14,643 concealed from a neighboring frame, 206,072 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6301, samples 2719, std 1.6822 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 9 video-origin stretch(es), 35.03 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 185,999 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,521 repaired by prediction; 181,478 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.1 LUFS, LRA 13.2 LU, true peak -2.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.35 s before the speech, on the DVD 0.35 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | L1: 120 uncorrectable C2 frames, 984 samples muted by the decoder, 0 sections missing (decoder rating FAIR); chosen from 5 captures decoded. 1 damaged place filled with the same sound from M1: -0:23.2 (22 ms). Nothing is left silent |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 5940:7087 (expected 1072:1279) |
| Delivered stream | display_aspect_ratio | PASS | 99:76 (expected 24991:19185) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.0 s: one-frame defect left as captured (copied patch grain ratio 0.51 outside (0.7, 1.4))
- 39.7 s: one-frame defect left as captured (best surround match 9.46 exceeds 4.08 (motion or scene change))
- 66.0 s: one-frame defect left as captured (best surround match 17.52 exceeds 4.21 (motion or scene change))
- 153.7 s: one-frame defect left as captured (best surround match 15.76 exceeds 4.14 (motion or scene change))
- 216.6 s: one-frame defect left as captured (best surround match 25.93 exceeds 4.85 (motion or scene change))
- 235.9 s: one-frame defect left as captured (best surround match 6.75 exceeds 6.49 (motion or scene change))
- 271.5 s: one-frame defect left as captured (copied patch grain ratio 2.74 outside (0.7, 1.4))
- 422.0 s: one-frame defect left as captured (best surround match 6.46 exceeds 4.36 (motion or scene change))
- 431.7 s: one-frame defect left as captured (best surround match 43.48 exceeds 3.53 (motion or scene change))
- 472.9 s: one-frame defect left as captured (best surround match 15.78 exceeds 3.22 (motion or scene change))
- 497.5 s: one-frame defect left as captured (best surround match 21.13 exceeds 4.89 (motion or scene change))
- 657.1 s: one-frame defect left as captured (best surround match 11.94 exceeds 3.62 (motion or scene change))
- 764.3 s: one-frame defect left as captured (best surround match 16.99 exceeds 3.36 (motion or scene change))
- 841.1 s: one-frame defect left as captured (copied patch grain ratio 2.20 outside (0.7, 1.4))
- 1184.8 s: one-frame defect left as captured (best surround match 7.85 exceeds 3.25 (motion or scene change))
- 1450.7 s: one-frame defect left as captured (best surround match 7.90 exceeds 3.69 (motion or scene change))
- 1675.2 s: one-frame defect left as captured (best surround match 7.07 exceeds 3.36 (motion or scene change))
- 1902.0 s: one-frame defect left as captured (best surround match 11.44 exceeds 3.59 (motion or scene change))
- 2070.6 s: one-frame defect left as captured (best surround match 29.47 exceeds 3.87 (motion or scene change))
- 2133.0 s: one-frame defect left as captured (best surround match 6.46 exceeds 3.32 (motion or scene change))
- 2341.8 s: one-frame defect left as captured (best surround match 3.75 exceeds 3.22 (motion or scene change))
- 2451.0 s: one-frame defect left as captured (best surround match 6.56 exceeds 3.67 (motion or scene change))
- 2523.2 s: one-frame defect left as captured (best surround match 11.35 exceeds 3.73 (motion or scene change))
- 2721.1 s: one-frame defect left as captured (best surround match 10.35 exceeds 4.43 (motion or scene change))

Contact sheet: episode-contact-20261227t022537.png

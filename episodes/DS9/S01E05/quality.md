# Quality report: DS9:S01E05 Babel

**Verdict: FAIL**  (pass 14, note 8, flag 3, fail 2)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 4 captures (L1, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.8 dB (37.7-39.9), black 41.8 dB; M1: white 38.8 dB (37.0-40.1), black 41.9 dB; P1: white 42.0 dB (41.1-43.0), black 43.7 dB; P2: white 42.2 dB (41.2-43.2), black 44.0 dB. Orc estimates the stack 3.5 dB cleaner than the best capture alone (about 45.7 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 13,551 in the picture across the captures (L1 3,477, M1 3,071, P1 3,259, P2 3,744; 18,803 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 6}, SAR 269:321, DAR 100337:76719 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.057 → 0.683 (-35.4%), still-area color flicker 1.179 → 0.466 (-60.5%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.3 codes above flat areas (ratio 1.233, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 337,142 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 20,240 concealed from a neighboring frame, 310,237 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5954, samples 2723, std 1.7049 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 12 video-origin stretch(es), 41.04 s at constant 23.976p (0 interpolated, rest nearest real field); 5 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 168,965 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 7,901 repaired by prediction; 161,064 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.8 LUFS, LRA 11.8 LU, true peak -0.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.50 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P1: 2,400 uncorrectable C2 frames, 27,600 samples muted by the decoder, 4 sections missing (decoder rating POOR); chosen from 4 captures decoded. 11 damaged places filled with the same sound from P2: -0:48.2 (10 ms), 4:47.8 (25 ms), 5:46.5 (24 ms), 6:21.5 (25 ms), 8:56.1 (18 ms), 15:56.4 (26 ms), 20:19.6 (22 ms), 23:00.1 (16 ms), 28:22.4 (24 ms), 34:22.7 (21 ms), 42:26.2 (24 ms). Still silent, no capture has the sound: 11:33.6 (23 ms), 12:29.9 (20 ms), 27:03.2 (14 ms), 27:03.2 (2 ms), 27:03.2 (7 ms), 36:08.5 (3 ms), 36:08.5 (3 ms), 36:08.5 (5 ms), 44:03.6 (11 ms), 44:03.6 (6 ms), 44:03.6 (6 ms) |
| Delivery | QC gates | FLAG | pass 14, warn 1, fail 0, skip 0 |
| Delivery | absolute A/V | FLAG | constant -24.6 ms, slope +14.3 ppm, rms 13.8 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 19 DVD alignment break(s); 1 window(s) not judged: at 43:57 (+128 ms) the DVD's sound lag matches the next window's but its picture match moved, so the alignment, not this file, is off there; look at them in the A/V check |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | FAIL | 4063:4849 (expected 269:321) |
| Delivered stream | display_aspect_ratio | FAIL | 17:13 (expected 100337:76719) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.9 s: one-frame defect left as captured (copied patch grain ratio 1.45 outside (0.7, 1.4))
- 148.5 s: one-frame defect left as captured (best surround match 14.47 exceeds 3.32 (motion or scene change))
- 206.3 s: one-frame defect left as captured (best surround match 8.56 exceeds 3.71 (motion or scene change))
- 278.9 s: one-frame defect left as captured (best surround match 7.18 exceeds 7.18 (motion or scene change))
- 388.1 s: one-frame defect left as captured (best surround match 4.86 exceeds 3.49 (motion or scene change))
- 496.5 s: one-frame defect left as captured (best surround match 19.19 exceeds 3.59 (motion or scene change))
- 562.0 s: one-frame defect left as captured (copied patch grain ratio 2.45 outside (0.7, 1.4))
- 716.6 s: one-frame defect left as captured (best surround match 5.37 exceeds 3.29 (motion or scene change))
- 963.2 s: one-frame defect left as captured (best surround match 22.68 exceeds 3.55 (motion or scene change))
- 1088.2 s: one-frame defect left as captured (best surround match 15.20 exceeds 3.43 (motion or scene change))
- 1279.8 s: one-frame defect left as captured (best surround match 9.47 exceeds 3.52 (motion or scene change))
- 1373.5 s: one-frame defect left as captured (best surround match 17.88 exceeds 3.35 (motion or scene change))
- 1552.9 s: one-frame defect left as captured (copied patch grain ratio 3.92 outside (0.7, 1.4))
- 1685.0 s: one-frame defect left as captured (best surround match 24.66 exceeds 4.92 (motion or scene change))
- 1896.6 s: one-frame defect left as captured (best surround match 7.38 exceeds 4.07 (motion or scene change))
- 2094.8 s: one-frame defect left as captured (best surround match 13.45 exceeds 3.28 (motion or scene change))
- 2244.3 s: one-frame defect left as captured (best surround match 5.24 exceeds 3.26 (motion or scene change))
- 2441.8 s: one-frame defect left as captured (best surround match 5.34 exceeds 4.20 (motion or scene change))
- 2489.7 s: one-frame defect left as captured (best surround match 7.72 exceeds 4.30 (motion or scene change))
- 2572.8 s: one-frame defect left as captured (best surround match 15.64 exceeds 3.58 (motion or scene change))
- 2605.0 s: one-frame defect left as captured (best surround match 14.60 exceeds 3.44 (motion or scene change))
- 2692.6 s: one-frame defect left as captured (best surround match 22.35 exceeds 4.53 (motion or scene change))
- 2709.2 s: one-frame defect left as captured (best surround match 17.33 exceeds 4.96 (motion or scene change))
- 2723.7 s: one-frame defect left as captured (best surround match 7.99 exceeds 4.27 (motion or scene change))

Contact sheet: episode-contact-20261228t130146.png

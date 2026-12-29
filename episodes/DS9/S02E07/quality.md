# Quality report: DS9:S02E07 Rules of Acquisition

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.5 dB (37.5-39.5), black 41.4 dB; L2: white 38.4 dB (37.3-39.4), black 41.5 dB; M1: white 37.8 dB (36.7-38.9), black 41.3 dB; P1: white 41.6 dB (40.6-42.5), black 43.3 dB; P2: white 41.7 dB (40.7-42.7), black 43.4 dB. Orc estimates the stack 4.4 dB cleaner than the best capture alone (about 46.1 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 10,758 in the picture across the captures (L1 1,840, L2 3,106, M1 1,253, P1 1,607, P2 2,952; 15,434 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: -3.75; white point: 6.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 1241:1481, DAR 462893:355440 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.036 → 0.567 (-45.3%), still-area color flicker 1.618 → 0.551 (-65.9%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.359 codes above flat areas (ratio 1.266, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 307,336 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 21,397 concealed from a neighboring frame, 281,866 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5385, samples 2721, std 1.9671 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 5 video-origin stretch(es), 19.85 s at constant 23.976p (0 interpolated, rest nearest real field); 2 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 231,481 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 6,649 repaired by prediction; 224,832 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.7 LUFS, LRA 9.2 LU, true peak -1.7 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.55 s before the speech, on the DVD 0.55 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | M1: 440 uncorrectable C2 frames, 5,004 samples muted by the decoder, 1 section missing (decoder rating POOR); chosen from 5 captures decoded. 1 damaged place filled with the same sound from L1: -0:50.4 (6 ms). Still silent, no capture has the sound: 3:23.6 (6 ms), 3:23.6 (4 ms), 3:23.6 (1 ms), 3:23.6 (6 ms), 14:54.2 (23 ms), 34:16.2 (9 ms), 34:16.3 (6 ms) |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 13440:16039 (expected 1241:1481) |
| Delivered stream | display_aspect_ratio | PASS | 56:43 (expected 462893:355440) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.2 s: one-frame defect left as captured (copied patch grain ratio 0.68 outside (0.7, 1.4))
- 37.3 s: one-frame defect left as captured (best surround match 3.91 exceeds 3.77 (motion or scene change))
- 54.3 s: one-frame defect left as captured (best surround match 30.78 exceeds 3.66 (motion or scene change))
- 151.2 s: one-frame defect left as captured (best surround match 5.98 exceeds 3.52 (motion or scene change))
- 288.6 s: one-frame defect left as captured (best surround match 9.38 exceeds 7.68 (motion or scene change))
- 416.3 s: one-frame defect left as captured (best surround match 6.30 exceeds 3.72 (motion or scene change))
- 569.2 s: one-frame defect left as captured (best surround match 4.23 exceeds 3.80 (motion or scene change))
- 707.6 s: one-frame defect left as captured (copied patch grain ratio 2.67 outside (0.7, 1.4))
- 845.7 s: one-frame defect left as captured (best surround match 28.51 exceeds 3.88 (motion or scene change))
- 977.6 s: one-frame defect left as captured (best surround match 8.93 exceeds 3.98 (motion or scene change))
- 1074.5 s: one-frame defect left as captured (no defect-free source patch in range)
- 1217.0 s: one-frame defect left as captured (best surround match 7.57 exceeds 3.61 (motion or scene change))
- 1410.3 s: one-frame defect left as captured (best surround match 16.61 exceeds 3.61 (motion or scene change))
- 1627.1 s: one-frame defect left as captured (copied patch grain ratio 1.47 outside (0.7, 1.4))
- 1699.5 s: one-frame defect left as captured (best surround match 21.14 exceeds 3.34 (motion or scene change))
- 1753.2 s: one-frame defect left as captured (best surround match 13.30 exceeds 3.93 (motion or scene change))
- 1781.7 s: one-frame defect left as captured (best surround match 6.14 exceeds 3.78 (motion or scene change))
- 1845.8 s: one-frame defect left as captured (best surround match 7.42 exceeds 3.37 (motion or scene change))
- 1934.4 s: one-frame defect left as captured (copied patch grain ratio 1.62 outside (0.7, 1.4))
- 2109.2 s: one-frame defect left as captured (copied patch grain ratio 0.67 outside (0.7, 1.4))
- 2229.7 s: one-frame defect left as captured (best surround match 5.40 exceeds 4.19 (motion or scene change))
- 2410.5 s: one-frame defect left as captured (best surround match 4.25 exceeds 3.52 (motion or scene change))
- 2495.2 s: one-frame defect left as captured (best surround match 8.04 exceeds 3.61 (motion or scene change))
- 2721.7 s: one-frame defect left as captured (copied patch grain ratio 1.78 outside (0.7, 1.4))

Contact sheet: episode-contact-20261225t044410.png

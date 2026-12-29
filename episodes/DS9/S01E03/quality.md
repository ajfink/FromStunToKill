# Quality report: DS9:S01E03 Past Prologue

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 6 captures (L1, L2, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.7 dB (37.7-39.6), black 41.5 dB; L2: white 38.6 dB (37.2-39.6), black 41.4 dB; M1: white 37.7 dB (36.6-38.6), black 40.8 dB; P1: white 40.0 dB (39.0-41.0), black 41.7 dB; P2: white 41.2 dB (40.2-42.2), black 43.1 dB; P3: white 41.0 dB (39.9-41.9), black 42.7 dB. Orc estimates the stack 5.2 dB cleaner than the best capture alone (about 46.4 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 16,715 in the picture across the captures (L1 2,050, L2 2,837, M1 3,217, P1 2,975, P2 3,088, P3 2,548; 23,013 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 8, 'top': 6}, SAR 1452:1733, DAR 543048:414187 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.042 → 0.588 (-43.6%), still-area color flicker 1.51 → 0.525 (-65.2%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.237 codes above flat areas (ratio 1.173, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 244,713 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 20,475 concealed from a neighboring frame, 214,589 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6201, samples 2719, std 1.8135 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 4 video-origin stretch(es), 9.51 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 219,476 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 8,539 repaired by prediction; 210,937 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.5 LUFS, LRA 9.3 LU, true peak -2.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.50 s before the speech (difference 0.10 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P3: 2,189 uncorrectable C2 frames, 25,068 samples muted by the decoder, 5 sections missing (decoder rating POOR); chosen from 4 captures decoded. 7 damaged places filled with the same sound from P1: -0:47.8 (11 ms), 4:04.9 (23 ms), 4:05.1 (25 ms), 13:32.3 (14 ms), 24:52.1 (24 ms), 28:39.7 (24 ms), 38:53.8 (24 ms). Still silent, no capture has the sound: 15:56.2 (11 ms), 15:56.2 (13 ms), 19:04.3 (1 ms), 19:04.3 (3 ms), 19:04.3 (4 ms), 24:17.2 (16 ms), 25:26.3 (21 ms), 29:48.5 (8 ms), 29:48.5 (12 ms), 29:53.4 (23 ms), 33:11.3 (2 ms), 33:11.3 (21 ms) and 1 more |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 14101:16830 (expected 1452:1733) |
| Delivered stream | display_aspect_ratio | PASS | 59:45 (expected 543048:414187) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.6 s: one-frame defect left as captured (copied patch grain ratio 3.15 outside (0.7, 1.4))
- 142.9 s: one-frame defect left as captured (best surround match 15.64 exceeds 3.58 (motion or scene change))
- 178.1 s: one-frame defect left as captured (best surround match 4.28 exceeds 3.95 (motion or scene change))
- 255.7 s: one-frame defect left as captured (best surround match 22.61 exceeds 5.15 (motion or scene change))
- 284.2 s: one-frame defect left as captured (copied patch grain ratio 0.59 outside (0.7, 1.4))
- 444.0 s: one-frame defect left as captured (best surround match 8.68 exceeds 4.96 (motion or scene change))
- 535.1 s: one-frame defect left as captured (best surround match 20.13 exceeds 4.15 (motion or scene change))
- 689.2 s: one-frame defect left as captured (best surround match 31.09 exceeds 4.27 (motion or scene change))
- 897.9 s: one-frame defect left as captured (best surround match 53.17 exceeds 3.63 (motion or scene change))
- 1085.8 s: one-frame defect left as captured (best surround match 7.39 exceeds 3.74 (motion or scene change))
- 1192.8 s: one-frame defect left as captured (best surround match 4.52 exceeds 3.61 (motion or scene change))
- 1322.8 s: one-frame defect left as captured (best surround match 14.16 exceeds 3.45 (motion or scene change))
- 1507.0 s: one-frame defect left as captured (copied patch grain ratio 0.68 outside (0.7, 1.4))
- 1691.7 s: one-frame defect left as captured (best surround match 13.70 exceeds 3.41 (motion or scene change))
- 1837.1 s: one-frame defect left as captured (best surround match 27.22 exceeds 3.69 (motion or scene change))
- 1978.1 s: one-frame defect left as captured (best surround match 21.52 exceeds 3.36 (motion or scene change))
- 2112.9 s: one-frame defect left as captured (best surround match 3.81 exceeds 3.41 (motion or scene change))
- 2265.6 s: one-frame defect left as captured (best surround match 5.65 exceeds 3.43 (motion or scene change))
- 2367.2 s: one-frame defect left as captured (best surround match 7.38 exceeds 3.50 (motion or scene change))
- 2530.2 s: one-frame defect left as captured (copied patch grain ratio 2.19 outside (0.7, 1.4))
- 2546.0 s: one-frame defect left as captured (best surround match 13.71 exceeds 3.81 (motion or scene change))
- 2587.2 s: one-frame defect left as captured (copied patch grain ratio 0.33 outside (0.7, 1.4))
- 2694.9 s: one-frame defect left as captured (best surround match 4.99 exceeds 4.96 (motion or scene change))
- 2721.1 s: one-frame defect left as captured (best surround match 7.94 exceeds 5.37 (motion or scene change))

Contact sheet: episode-contact-20261226t231758.png

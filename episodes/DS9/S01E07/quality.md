# Quality report: DS9:S01E07 Q-Less

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.6 dB (37.6-39.6), black 41.4 dB; M1: white 38.1 dB (37.2-39.1), black 41.1 dB; P1: white 40.7 dB (39.6-41.7), black 42.8 dB; P2: white 40.9 dB (39.7-41.9), black 43.1 dB; P3: white 41.1 dB (40.0-42.1), black 43.3 dB. Orc estimates the stack 5.3 dB cleaner than the best capture alone (about 46.4 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 14,452 in the picture across the captures (L1 2,512, M1 2,719, P1 3,242, P2 3,536, P3 2,443; 20,075 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 10, 'top': 4}, SAR 1387:1655, DAR 517351:397200 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.881 → 0.501 (-43.1%), still-area color flicker 1.507 → 0.481 (-68.1%), on 1 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.278 codes above flat areas (ratio 1.219, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 245,196 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 16,956 concealed from a neighboring frame, 222,139 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5966, samples 2718, std 1.657 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 6 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 196,953 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,019 repaired by prediction; 191,934 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.8 LUFS, LRA 10.8 LU, true peak -4.0 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.40 s before the speech, on the DVD 0.40 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 453 uncorrectable C2 frames, 5,220 samples muted by the decoder, 1 section missing (decoder rating POOR); chosen from 5 captures decoded. 2 damaged places filled with the same sound from M1, P2, P3: 28:31.0 (24 ms), 28:32.5 (78 ms). Still silent, no capture has the sound: 28:31.4 (4 ms), 28:31.4 (18 ms), 28:32.5 (1 ms), 28:32.5 (11 ms) |
| Delivery | QC gates | PASS | pass 14, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 8440:10071 (expected 1387:1655) |
| Delivered stream | display_aspect_ratio | PASS | 211:162 (expected 517351:397200) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.3 s: one-frame defect left as captured (best surround match 7.47 exceeds 2.98 (motion or scene change))
- 159.8 s: one-frame defect left as captured (best surround match 3.42 exceeds 3.13 (motion or scene change))
- 215.9 s: one-frame defect left as captured (best surround match 7.00 exceeds 6.08 (motion or scene change))
- 377.9 s: one-frame defect left as captured (best surround match 16.80 exceeds 3.46 (motion or scene change))
- 540.2 s: one-frame defect left as captured (copied patch grain ratio 0.66 outside (0.7, 1.4))
- 634.0 s: one-frame defect left as captured (best surround match 11.32 exceeds 3.41 (motion or scene change))
- 709.4 s: one-frame defect left as captured (best surround match 14.38 exceeds 3.87 (motion or scene change))
- 808.1 s: one-frame defect left as captured (best surround match 17.75 exceeds 3.26 (motion or scene change))
- 877.4 s: one-frame defect left as captured (best surround match 10.39 exceeds 3.29 (motion or scene change))
- 1168.8 s: one-frame defect left as captured (best surround match 10.16 exceeds 3.25 (motion or scene change))
- 1332.5 s: one-frame defect left as captured (best surround match 22.66 exceeds 3.30 (motion or scene change))
- 1454.0 s: one-frame defect left as captured (best surround match 24.04 exceeds 3.36 (motion or scene change))
- 1504.7 s: one-frame defect left as captured (best surround match 9.66 exceeds 3.51 (motion or scene change))
- 1582.3 s: one-frame defect left as captured (best surround match 10.69 exceeds 3.34 (motion or scene change))
- 1698.0 s: one-frame defect left as captured (copied patch grain ratio 1.62 outside (0.7, 1.4))
- 1783.0 s: one-frame defect left as captured (best surround match 11.11 exceeds 3.42 (motion or scene change))
- 1885.5 s: one-frame defect left as captured (best surround match 5.49 exceeds 3.60 (motion or scene change))
- 1999.0 s: one-frame defect left as captured (best surround match 7.98 exceeds 3.60 (motion or scene change))
- 2044.6 s: one-frame defect left as captured (copied patch grain ratio 1.45 outside (0.7, 1.4))
- 2194.1 s: one-frame defect left as captured (copied patch grain ratio 0.55 outside (0.7, 1.4))
- 2358.6 s: one-frame defect left as captured (best surround match 17.49 exceeds 3.83 (motion or scene change))
- 2439.6 s: one-frame defect left as captured (best surround match 6.08 exceeds 3.81 (motion or scene change))
- 2490.7 s: one-frame defect left as captured (best surround match 6.37 exceeds 5.35 (motion or scene change))
- 2718.6 s: one-frame defect left as captured (best surround match 7.10 exceeds 3.88 (motion or scene change))

Contact sheet: episode-contact-20261228t000403.png

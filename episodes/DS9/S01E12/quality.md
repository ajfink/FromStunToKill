# Quality report: DS9:S01E12 Vortex

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.3 dB (36.6-39.6), black 41.3 dB; M1: white 38.1 dB (36.3-39.3), black 41.1 dB; P1: white 40.5 dB (38.7-41.7), black 42.4 dB; P2: white 41.0 dB (39.3-42.2), black 43.0 dB; P3: white 40.7 dB (38.7-42.0), black 42.6 dB. Orc estimates the stack 5.6 dB cleaner than the best capture alone (about 46.6 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 14,662 in the picture across the captures (L1 2,713, M1 2,693, P1 3,577, P2 2,825, P3 2,854; 20,117 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 6, 'top': 4}, SAR 1474:1759, DAR 137819:105540 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.998 → 0.532 (-46.7%), still-area color flicker 1.485 → 0.663 (-55.4%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.272 codes above flat areas (ratio 1.2, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 266,963 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 17,634 concealed from a neighboring frame, 238,812 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6137, samples 2721, std 1.7441 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 169,935 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,213 repaired by prediction; 164,722 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.2 LUFS, LRA 11.0 LU, true peak -2.3 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.40 s before the speech, on the DVD 0.35 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 1,496 uncorrectable C2 frames, 17,640 samples muted by the decoder, 7 sections missing (decoder rating POOR); chosen from 5 captures decoded. 8 damaged places filled with the same sound from P1, P2: -0:18.3 (24 ms), -0:02.7 (24 ms), 0:02.9 (24 ms), 1:09.9 (24 ms), 4:03.7 (24 ms), 4:37.8 (16 ms), 22:40.7 (24 ms), 25:40.3 (22 ms). Still silent, no capture has the sound: 18:55.6 (23 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 2664:3179 (expected 1474:1759) |
| Delivered stream | display_aspect_ratio | PASS | 111:85 (expected 137819:105540) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.4 s: one-frame defect left as captured (best surround match 3.94 exceeds 2.52 (motion or scene change))
- 16.1 s: one-frame defect left as captured (best surround match 8.50 exceeds 3.78 (motion or scene change))
- 132.1 s: one-frame defect left as captured (best surround match 5.07 exceeds 3.45 (motion or scene change))
- 164.5 s: one-frame defect left as captured (copied patch grain ratio 1.53 outside (0.7, 1.4))
- 173.8 s: one-frame defect left as captured (best surround match 28.05 exceeds 3.71 (motion or scene change))
- 221.7 s: one-frame defect left as captured (copied patch grain ratio 1.59 outside (0.7, 1.4))
- 326.8 s: one-frame defect left as captured (best surround match 22.28 exceeds 4.70 (motion or scene change))
- 382.3 s: one-frame defect left as captured (best surround match 28.31 exceeds 3.53 (motion or scene change))
- 412.0 s: one-frame defect left as captured (best surround match 16.93 exceeds 3.60 (motion or scene change))
- 470.6 s: one-frame defect left as captured (best surround match 14.12 exceeds 3.59 (motion or scene change))
- 562.6 s: one-frame defect left as captured (best surround match 17.91 exceeds 4.03 (motion or scene change))
- 704.6 s: one-frame defect left as captured (best surround match 25.31 exceeds 3.78 (motion or scene change))
- 783.9 s: one-frame defect left as captured (best surround match 14.92 exceeds 3.54 (motion or scene change))
- 922.9 s: one-frame defect left as captured (best surround match 37.07 exceeds 3.37 (motion or scene change))
- 1038.9 s: one-frame defect left as captured (best surround match 3.77 exceeds 3.56 (motion or scene change))
- 1285.2 s: one-frame defect left as captured (best surround match 6.18 exceeds 3.57 (motion or scene change))
- 1418.8 s: one-frame defect left as captured (best surround match 17.37 exceeds 3.48 (motion or scene change))
- 1473.6 s: one-frame defect left as captured (best surround match 24.24 exceeds 3.31 (motion or scene change))
- 1643.3 s: one-frame defect left as captured (best surround match 32.12 exceeds 3.78 (motion or scene change))
- 1720.8 s: one-frame defect left as captured (best surround match 10.75 exceeds 3.82 (motion or scene change))
- 1898.1 s: one-frame defect left as captured (best surround match 4.54 exceeds 3.34 (motion or scene change))
- 2068.3 s: one-frame defect left as captured (best surround match 18.87 exceeds 3.02 (motion or scene change))
- 2282.7 s: one-frame defect left as captured (best surround match 12.53 exceeds 3.36 (motion or scene change))
- 2723.1 s: one-frame defect left as captured (copied patch grain ratio 2.50 outside (0.7, 1.4))

Contact sheet: episode-contact-20261228t175004.png

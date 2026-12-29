# Quality report: DS9:S01E13 Battle Lines

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 37.5 dB (36.2-38.8), black 40.5 dB; M1: white 36.8 dB (35.3-38.1), black 40.0 dB; P1: white 38.9 dB (37.3-40.3), black 41.2 dB; P2: white 39.2 dB (37.7-40.5), black 41.6 dB; P3: white 39.2 dB (37.7-40.7), black 41.5 dB. Orc estimates the stack 5.2 dB cleaner than the best capture alone (about 44.4 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 12,200 in the picture across the captures (L1 2,152, M1 2,040, P1 3,185, P2 2,170, P3 2,653; 16,368 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 10.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 4}, SAR 1469:1753, DAR 547937:420720 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.073 → 0.589 (-45.1%), still-area color flicker 1.665 → 0.611 (-63.3%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.227 codes above flat areas (ratio 1.156, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 228,860 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 24,948 concealed from a neighboring frame, 192,982 left as they are; 1,835 of those look like real disc dropouts |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6506, samples 2721, std 1.8305 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 2 video-origin stretch(es), 7.34 s at constant 23.976p (0 interpolated, rest nearest real field); 1 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 213,090 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 8,153 repaired by prediction; 204,937 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.1 LUFS, LRA 11.4 LU, true peak -0.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.45 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P3: 1,663 uncorrectable C2 frames, 18,816 samples muted by the decoder, 2 sections missing (decoder rating POOR); chosen from 5 captures decoded. 8 damaged places filled with the same sound from M1, P1: 4:56.9 (24 ms), 9:16.4 (14 ms), 10:37.6 (24 ms), 12:28.6 (22 ms), 30:07.5 (24 ms), 31:10.3 (24 ms), 36:58.6 (16 ms), 42:30.1 (16 ms). Still silent, no capture has the sound: 11:16.9 (1 ms), 11:16.9 (2 ms), 11:16.9 (11 ms), 12:18.9 (25 ms), 31:50.1 (14 ms), 36:24.7 (2 ms), 36:24.7 (1 ms), 36:24.7 (2 ms), 36:24.7 (1 ms), 36:24.7 (7 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 13440:16039 (expected 1469:1753) |
| Delivered stream | display_aspect_ratio | PASS | 56:43 (expected 547937:420720) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 110.5 s: likely disc dropout left as captured (copied patch grain ratio 0.29 outside (0.7, 1.4))
- 843.8 s: likely disc dropout left as captured (copied patch grain ratio 0.23 outside (0.7, 1.4))
- 907.5 s: likely disc dropout left as captured (copied patch grain ratio 0.26 outside (0.7, 1.4))
- 910.0 s: likely disc dropout left as captured (copied patch grain ratio 0.23 outside (0.7, 1.4))
- 1440.7 s: likely disc dropout left as captured (copied patch grain ratio 0.21 outside (0.7, 1.4))
- 1464.4 s: likely disc dropout left as captured (best surround match 4.71 exceeds 3.59 (motion or scene change))
- 1473.3 s: likely disc dropout left as captured (copied patch grain ratio 0.22 outside (0.7, 1.4))
- 1505.1 s: likely disc dropout left as captured (best surround match 3.56 exceeds 3.54 (motion or scene change))
- 1528.4 s: likely disc dropout left as captured (copied patch grain ratio 0.21 outside (0.7, 1.4))
- 1532.0 s: likely disc dropout left as captured (copied patch grain ratio 0.22 outside (0.7, 1.4))
- 1535.5 s: likely disc dropout left as captured (copied patch grain ratio 0.24 outside (0.7, 1.4))
- 1559.6 s: likely disc dropout left as captured (best surround match 3.71 exceeds 3.47 (motion or scene change))
- 1578.2 s: likely disc dropout left as captured (copied patch grain ratio 0.22 outside (0.7, 1.4))
- 1645.4 s: likely disc dropout left as captured (best surround match 7.15 exceeds 3.43 (motion or scene change))
- 1827.3 s: likely disc dropout left as captured (copied patch grain ratio 0.22 outside (0.7, 1.4))
- 1972.7 s: likely disc dropout left as captured (copied patch grain ratio 2.23 outside (0.7, 1.4))
- 2051.5 s: likely disc dropout left as captured (copied patch grain ratio 0.57 outside (0.7, 1.4))
- 2234.6 s: likely disc dropout left as captured (copied patch grain ratio 0.22 outside (0.7, 1.4))
- 2271.7 s: likely disc dropout left as captured (copied patch grain ratio 0.19 outside (0.7, 1.4))
- 2385.2 s: likely disc dropout left as captured (copied patch grain ratio 0.28 outside (0.7, 1.4))
- 2429.9 s: likely disc dropout left as captured (copied patch grain ratio 0.18 outside (0.7, 1.4))
- 2540.6 s: likely disc dropout left as captured (copied patch grain ratio 0.21 outside (0.7, 1.4))
- 2546.0 s: likely disc dropout left as captured (copied patch grain ratio 0.26 outside (0.7, 1.4))
- 2587.8 s: likely disc dropout left as captured (copied patch grain ratio 0.21 outside (0.7, 1.4))

Contact sheet: episode-contact-20261228t224844.png

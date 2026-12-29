# Quality report: DS9:S01E11 The Nagus

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.9 dB (37.8-39.8), black 41.7 dB; M1: white 38.3 dB (37.1-39.3), black 41.3 dB; P1: white 41.2 dB (40.2-42.1), black 43.1 dB; P2: white 41.3 dB (40.1-42.3), black 43.3 dB; P3: white 41.6 dB (40.5-42.5), black 43.6 dB. Orc estimates the stack 4.8 dB cleaner than the best capture alone (about 46.4 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 14,592 in the picture across the captures (L1 2,906, M1 2,455, P1 3,499, P2 2,781, P3 2,951; 20,046 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 10.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 18, 'right': 6, 'top': 4}, SAR 1675:1998, DAR 10385:7992 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.916 → 0.538 (-41.3%), still-area color flicker 1.394 → 0.474 (-66.0%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.365 codes above flat areas (ratio 1.277, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 360,821 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 24,376 concealed from a neighboring frame, 333,004 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5385, samples 2714, std 1.8098 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 188,016 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 6,395 repaired by prediction; 181,621 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.5 LUFS, LRA 11.2 LU, true peak -0.0 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.50 s before the speech (difference 0.10 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | M1: 1,196 uncorrectable C2 frames, 13,272 samples muted by the decoder, 3 sections missing (decoder rating POOR); chosen from 5 captures decoded. 2 damaged places filled with the same sound from P3: 10:49.8 (24 ms), 44:12.3 (25 ms). Still silent, no capture has the sound: 0:12.2 (23 ms), 28:29.6 (23 ms), 32:55.4 (8 ms), 32:55.4 (1 ms), 32:55.4 (4 ms), 41:57.4 (20 ms), 44:09.8 (3 ms), 44:27.0 (19 ms), 44:27.0 (2 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 4600:5487 (expected 1675:1998) |
| Delivered stream | display_aspect_ratio | PASS | 230:177 (expected 10385:7992) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.3 s: one-frame defect left as captured (copied patch grain ratio 12.66 outside (0.7, 1.4))
- 79.8 s: one-frame defect left as captured (best surround match 4.59 exceeds 3.49 (motion or scene change))
- 194.1 s: one-frame defect left as captured (best surround match 15.98 exceeds 3.48 (motion or scene change))
- 244.4 s: one-frame defect left as captured (best surround match 41.05 exceeds 3.88 (motion or scene change))
- 315.3 s: one-frame defect left as captured (best surround match 9.31 exceeds 6.27 (motion or scene change))
- 460.8 s: one-frame defect left as captured (best surround match 5.89 exceeds 3.40 (motion or scene change))
- 611.5 s: one-frame defect left as captured (best surround match 5.04 exceeds 3.50 (motion or scene change))
- 709.8 s: one-frame defect left as captured (best surround match 3.51 exceeds 3.31 (motion or scene change))
- 850.8 s: one-frame defect left as captured (best surround match 4.24 exceeds 3.62 (motion or scene change))
- 1001.0 s: one-frame defect left as captured (best surround match 58.93 exceeds 3.22 (motion or scene change))
- 1130.7 s: one-frame defect left as captured (best surround match 4.66 exceeds 4.05 (motion or scene change))
- 1266.9 s: one-frame defect left as captured (best surround match 5.28 exceeds 3.85 (motion or scene change))
- 1484.4 s: one-frame defect left as captured (best surround match 22.16 exceeds 3.32 (motion or scene change))
- 1560.3 s: one-frame defect left as captured (best surround match 11.36 exceeds 3.60 (motion or scene change))
- 1635.9 s: one-frame defect left as captured (best surround match 18.03 exceeds 3.52 (motion or scene change))
- 1784.4 s: one-frame defect left as captured (best surround match 8.86 exceeds 3.48 (motion or scene change))
- 1869.7 s: one-frame defect left as captured (best surround match 5.87 exceeds 3.55 (motion or scene change))
- 2010.5 s: one-frame defect left as captured (best surround match 18.84 exceeds 3.30 (motion or scene change))
- 2104.6 s: one-frame defect left as captured (best surround match 6.63 exceeds 3.68 (motion or scene change))
- 2192.9 s: one-frame defect left as captured (best surround match 18.47 exceeds 3.48 (motion or scene change))
- 2295.9 s: one-frame defect left as captured (best surround match 11.66 exceeds 3.62 (motion or scene change))
- 2449.9 s: one-frame defect left as captured (best surround match 14.37 exceeds 3.28 (motion or scene change))
- 2567.4 s: one-frame defect left as captured (best surround match 5.50 exceeds 4.13 (motion or scene change))
- 2714.8 s: one-frame defect left as captured (best surround match 5.76 exceeds 3.95 (motion or scene change))

Contact sheet: episode-contact-20261228t202300.png

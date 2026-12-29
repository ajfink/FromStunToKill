# Quality report: DS9:S02E02 The Circle-JP

**Verdict: REVIEW**  (pass 16, note 8, flag 3, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (C5, C6, C7, C8, C9): best 5 of 9 by sidecar ranking; predicted stack noise 0.60 of the best capture alone |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | C5: white 39.1 dB (38.0-40.1), black 41.7 dB; C6: white 38.7 dB (37.6-39.6), black 41.4 dB; C7: white 38.3 dB (37.2-39.4), black 41.1 dB; C8: white 42.0 dB (40.7-43.0), black 43.6 dB; C9: white 42.0 dB (40.8-43.0), black 43.7 dB. Orc estimates the stack 4.0 dB cleaner than the best capture alone (about 46.0 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 15,461 in the picture across the captures (C5 2,398, C6 2,673, C7 2,943, C8 4,808, C9 2,639; 20,889 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0194 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: -15.0; white point: 6.25 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 12, 'top': 4}, SAR 937:1118, DAR 29047:22360 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.955 → 0.552 (-42.2%), still-area color flicker 1.523 → 0.456 (-70.1%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.285 codes above flat areas (ratio 1.23, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 224,294 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 18,240 concealed from a neighboring frame, 203,946 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5839, samples 2723, std 1.7586 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 6 video-origin stretch(es), 14.85 s at constant 23.976p (0 interpolated, rest nearest real field); 2 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 171,972 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 5,298 repaired by prediction; 166,674 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.5 LUFS, LRA 11.8 LU, true peak -0.4 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.55 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | C8: 1,180 uncorrectable C2 frames, 13,584 samples muted by the decoder, 4 sections missing (decoder rating POOR); chosen from 5 captures decoded. 9 damaged places filled with the same sound from C5, C6, C7, C9: -0:35.3 (11 ms), 19:51.2 (38 ms), 23:12.0 (24 ms), 26:38.5 (17 ms), 26:38.9 (24 ms), 26:39.1 (21 ms), 26:39.3 (19 ms), 28:50.8 (24 ms), 37:57.3 (38 ms). Nothing is left silent |
| Delivery | QC gates | FLAG | pass 14, warn 1, fail 0, skip 0 |
| Delivery | absolute A/V | FLAG | constant -3.0 ms, slope -0.4 ppm, rms 18.4 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s); 1 window(s) not judged: at 43:26 (-59 ms) the DVD's sound lag matches the next window's but its picture match moved, so the alignment, not this file, is off there; look at them in the A/V check |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 2780:3317 (expected 937:1118) |
| Delivered stream | display_aspect_ratio | PASS | 139:107 (expected 29047:22360) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.2 s: one-frame defect left as captured (best surround match 6.71 exceeds 2.86 (motion or scene change))
- 193.1 s: one-frame defect left as captured (best surround match 8.44 exceeds 3.68 (motion or scene change))
- 255.4 s: one-frame defect left as captured (best surround match 7.19 exceeds 5.91 (motion or scene change))
- 375.0 s: one-frame defect left as captured (best surround match 6.06 exceeds 3.56 (motion or scene change))
- 470.8 s: one-frame defect left as captured (best surround match 6.48 exceeds 3.44 (motion or scene change))
- 545.4 s: one-frame defect left as captured (best surround match 7.82 exceeds 3.88 (motion or scene change))
- 674.4 s: one-frame defect left as captured (best surround match 4.54 exceeds 3.55 (motion or scene change))
- 813.9 s: one-frame defect left as captured (best surround match 14.52 exceeds 3.93 (motion or scene change))
- 836.0 s: one-frame defect left as captured (best surround match 4.55 exceeds 3.91 (motion or scene change))
- 1149.0 s: one-frame defect left as captured (copied patch grain ratio 0.30 outside (0.7, 1.4))
- 1233.7 s: one-frame defect left as captured (best surround match 7.08 exceeds 3.50 (motion or scene change))
- 1292.5 s: one-frame defect left as captured (best surround match 9.81 exceeds 3.33 (motion or scene change))
- 1334.7 s: one-frame defect left as captured (best surround match 19.07 exceeds 5.81 (motion or scene change))
- 1419.3 s: one-frame defect left as captured (copied patch grain ratio 1.56 outside (0.7, 1.4))
- 1646.9 s: one-frame defect left as captured (best surround match 6.14 exceeds 3.21 (motion or scene change))
- 1853.2 s: one-frame defect left as captured (best surround match 12.64 exceeds 3.73 (motion or scene change))
- 1864.2 s: one-frame defect left as captured (best surround match 5.95 exceeds 4.76 (motion or scene change))
- 2017.7 s: one-frame defect left as captured (best surround match 3.53 exceeds 3.29 (motion or scene change))
- 2085.1 s: one-frame defect left as captured (best surround match 4.41 exceeds 3.35 (motion or scene change))
- 2167.7 s: one-frame defect left as captured (best surround match 5.63 exceeds 4.09 (motion or scene change))
- 2239.2 s: one-frame defect left as captured (best surround match 3.90 exceeds 3.50 (motion or scene change))
- 2285.2 s: one-frame defect left as captured (best surround match 10.23 exceeds 3.44 (motion or scene change))
- 2543.5 s: one-frame defect left as captured (best surround match 15.20 exceeds 3.31 (motion or scene change))
- 2723.4 s: one-frame defect left as captured (copied patch grain ratio 4.83 outside (0.7, 1.4))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S02E02\reports\episode-contact-20261224t093228.png

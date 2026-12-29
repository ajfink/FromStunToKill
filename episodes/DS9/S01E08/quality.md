# Quality report: DS9:S01E08 Dax

**Verdict: REVIEW**  (pass 16, note 8, flag 2, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.2 dB (37.1-39.2), black 41.1 dB; M1: white 37.9 dB (36.9-38.9), black 41.3 dB; P1: white 40.9 dB (39.8-41.9), black 42.8 dB; P2: white 40.1 dB (38.8-41.3), black 42.5 dB; P3: white 40.5 dB (39.2-41.7), black 42.7 dB. Orc estimates the stack 3.2 dB cleaner than the best capture alone (about 44.1 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 13,335 in the picture across the captures (L1 3,269, M1 2,105, P1 2,960, P2 2,661, P3 2,340; 18,338 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: -11.25 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 18, 'right': 6, 'top': 4}, SAR 1226:1463, DAR 19003:14630 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.894 → 0.513 (-42.6%), still-area color flicker 1.452 → 0.48 (-66.9%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.31 codes above flat areas (ratio 1.273, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 240,765 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 12,715 concealed from a neighboring frame, 220,370 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5874, samples 2716, std 1.532 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.67 s at constant 23.976p (0 interpolated, rest nearest real field); 1 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 225,902 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,924 repaired by prediction; 220,978 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.6 LUFS, LRA 11.0 LU, true peak -1.9 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.50 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P3: 1,306 uncorrectable C2 frames, 15,300 samples muted by the decoder, 6 sections missing (decoder rating POOR); chosen from 5 captures decoded. 6 damaged places filled with the same sound from L1, P2: -0:21.8 (24 ms), 5:33.6 (24 ms), 5:50.1 (24 ms), 20:30.4 (24 ms), 31:06.9 (24 ms), 31:56.7 (24 ms). Still silent, no capture has the sound: 3:19.9 (6 ms), 3:19.9 (1 ms), 3:20.0 (2 ms), 3:20.0 (2 ms), 34:59.1 (20 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 1195:1426 (expected 1226:1463) |
| Delivered stream | display_aspect_ratio | PASS | 239:184 (expected 19003:14630) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.6 s: one-frame defect left as captured (copied patch grain ratio 1.44 outside (0.7, 1.4))
- 98.0 s: one-frame defect left as captured (best surround match 12.43 exceeds 2.79 (motion or scene change))
- 172.2 s: one-frame defect left as captured (best surround match 8.61 exceeds 3.14 (motion or scene change))
- 288.8 s: one-frame defect left as captured (best surround match 5.93 exceeds 3.66 (motion or scene change))
- 360.7 s: one-frame defect left as captured (copied patch grain ratio 0.49 outside (0.7, 1.4))
- 409.5 s: one-frame defect left as captured (best surround match 5.86 exceeds 3.21 (motion or scene change))
- 450.2 s: one-frame defect left as captured (best surround match 5.98 exceeds 3.31 (motion or scene change))
- 473.2 s: one-frame defect left as captured (best surround match 11.47 exceeds 3.44 (motion or scene change))
- 557.9 s: one-frame defect left as captured (best surround match 44.64 exceeds 3.58 (motion or scene change))
- 721.0 s: one-frame defect left as captured (best surround match 13.55 exceeds 3.00 (motion or scene change))
- 861.6 s: one-frame defect left as captured (best surround match 12.35 exceeds 3.40 (motion or scene change))
- 938.0 s: one-frame defect left as captured (best surround match 10.12 exceeds 3.37 (motion or scene change))
- 978.9 s: one-frame defect left as captured (best surround match 8.01 exceeds 3.39 (motion or scene change))
- 1030.2 s: one-frame defect left as captured (best surround match 14.50 exceeds 3.43 (motion or scene change))
- 1240.0 s: one-frame defect left as captured (best surround match 16.30 exceeds 3.19 (motion or scene change))
- 1491.2 s: one-frame defect left as captured (best surround match 10.51 exceeds 2.98 (motion or scene change))
- 1594.0 s: one-frame defect left as captured (best surround match 14.01 exceeds 3.98 (motion or scene change))
- 1708.8 s: one-frame defect left as captured (best surround match 13.34 exceeds 3.15 (motion or scene change))
- 1789.5 s: one-frame defect left as captured (best surround match 25.46 exceeds 3.39 (motion or scene change))
- 1953.0 s: one-frame defect left as captured (best surround match 5.37 exceeds 3.46 (motion or scene change))
- 2176.2 s: one-frame defect left as captured (best surround match 9.81 exceeds 3.05 (motion or scene change))
- 2288.4 s: one-frame defect left as captured (best surround match 5.81 exceeds 3.01 (motion or scene change))
- 2468.0 s: one-frame defect left as captured (best surround match 9.07 exceeds 3.10 (motion or scene change))
- 2717.0 s: one-frame defect left as captured (best surround match 6.60 exceeds 3.76 (motion or scene change))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S01E08\reports\episode-contact-20261227t230203.png

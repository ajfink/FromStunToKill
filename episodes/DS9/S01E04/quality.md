# Quality report: DS9:S01E04 A Man Alone

**Verdict: REVIEW**  (pass 15, note 8, flag 5, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 6 captures (L1, L2, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.7 dB (37.6-39.7), black 41.6 dB; L2: white 38.6 dB (37.2-39.8), black 41.6 dB; M1: white 38.6 dB (37.7-39.5), black 41.5 dB; P1: white 40.3 dB (39.3-41.2), black 41.9 dB; P2: white 41.6 dB (40.5-42.6), black 43.5 dB; P3: white 41.3 dB (40.2-42.4), black 43.2 dB. Orc estimates the stack 5.2 dB cleaner than the best capture alone (about 46.8 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 24,123 in the picture across the captures (L1 4,748, L2 4,210, M1 3,066, P1 3,878, P2 3,686, P3 4,535; 33,265 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | black point: 4.25 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 6, 'top': 6}, SAR 1313:1567, DAR 491062:374513 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.006 → 0.556 (-44.7%), still-area color flicker 1.427 → 0.589 (-58.7%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.302 codes above flat areas (ratio 1.225, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 338,085 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 17,194 concealed from a neighboring frame, 311,297 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.615, samples 2721, std 1.7564 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 6 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 203,580 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 6,708 repaired by prediction; 196,872 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.6 LUFS, LRA 9.9 LU, true peak -0.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.60 s before the speech, on the DVD 0.60 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P1: 1,994 uncorrectable C2 frames, 23,208 samples muted by the decoder, 7 sections missing (decoder rating POOR); chosen from 4 captures decoded. 10 damaged places filled with the same sound from P3: -0:43.6 (5 ms), -0:43.3 (38 ms), 7:21.4 (20 ms), 19:59.9 (19 ms), 24:48.5 (24 ms), 31:28.8 (24 ms), 34:46.8 (24 ms), 39:38.6 (24 ms), 42:40.1 (24 ms), 44:35.7 (18 ms). Still silent, no capture has the sound: 18:27.7 (5 ms), 18:27.7 (2 ms), 18:27.7 (9 ms), 23:44.8 (23 ms), 26:33.6 (6 ms), 26:33.6 (12 ms) |
| Delivery | QC gates | FLAG | pass 12, warn 2, fail 0, skip 0 |
| Delivery | full decode + single black frames | FLAG | single black frame(s) at [65175]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=12; single black frames=1; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [33902] |
| Delivery | absolute A/V | FLAG | constant +10.1 ms, slope -7.0 ppm, rms 6.0 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 16 DVD alignment break(s); 1 window(s) not checked: the DVD alignment line is wrong at LD 44:12–45:29 (it drifts faster than two discs can differ), so it is no reference for sync there |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 2151:2567 (expected 1313:1567) |
| Delivered stream | display_aspect_ratio | PASS | 198:151 (expected 491062:374513) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.8 s: one-frame defect left as captured (copied patch grain ratio 0.67 outside (0.7, 1.4))
- 147.1 s: one-frame defect left as captured (best surround match 7.35 exceeds 6.38 (motion or scene change))
- 515.8 s: one-frame defect left as captured (best surround match 8.99 exceeds 3.69 (motion or scene change))
- 649.8 s: one-frame defect left as captured (best surround match 11.94 exceeds 3.77 (motion or scene change))
- 843.4 s: one-frame defect left as captured (best surround match 20.77 exceeds 3.61 (motion or scene change))
- 946.3 s: one-frame defect left as captured (best surround match 10.14 exceeds 3.32 (motion or scene change))
- 1035.3 s: one-frame defect left as captured (best surround match 19.91 exceeds 3.43 (motion or scene change))
- 1114.7 s: one-frame defect left as captured (best surround match 12.49 exceeds 3.42 (motion or scene change))
- 1330.4 s: one-frame defect left as captured (best surround match 27.09 exceeds 3.44 (motion or scene change))
- 1427.3 s: one-frame defect left as captured (best surround match 7.88 exceeds 3.38 (motion or scene change))
- 1491.1 s: one-frame defect left as captured (best surround match 14.59 exceeds 3.38 (motion or scene change))
- 1626.1 s: one-frame defect left as captured (best surround match 10.73 exceeds 3.75 (motion or scene change))
- 1757.2 s: one-frame defect left as captured (best surround match 15.63 exceeds 3.48 (motion or scene change))
- 1866.0 s: one-frame defect left as captured (best surround match 8.30 exceeds 4.92 (motion or scene change))
- 1884.0 s: one-frame defect left as captured (best surround match 7.80 exceeds 3.72 (motion or scene change))
- 1933.5 s: one-frame defect left as captured (best surround match 8.84 exceeds 3.63 (motion or scene change))
- 2026.5 s: one-frame defect left as captured (best surround match 6.02 exceeds 3.64 (motion or scene change))
- 2186.4 s: one-frame defect left as captured (best surround match 6.58 exceeds 3.45 (motion or scene change))
- 2268.1 s: one-frame defect left as captured (best surround match 8.71 exceeds 4.94 (motion or scene change))
- 2352.1 s: one-frame defect left as captured (best surround match 13.87 exceeds 4.90 (motion or scene change))
- 2468.7 s: one-frame defect left as captured (best surround match 12.89 exceeds 4.05 (motion or scene change))
- 2486.5 s: one-frame defect left as captured (best surround match 21.79 exceeds 4.47 (motion or scene change))
- 2592.1 s: one-frame defect left as captured (best surround match 14.48 exceeds 3.55 (motion or scene change))
- 2722.6 s: one-frame defect left as captured (best surround match 6.71 exceeds 5.28 (motion or scene change))

Contact sheet: episode-contact-20261227t225003.png

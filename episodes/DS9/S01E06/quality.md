# Quality report: DS9:S01E06 Captive Pursuit

**Verdict: REVIEW**  (pass 16, note 8, flag 3, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 39.2 dB (38.3-40.2), black 42.0 dB; M1: white 38.6 dB (37.1-39.8), black 41.5 dB; P1: white 41.6 dB (40.6-42.5), black 43.1 dB; P2: white 41.9 dB (40.9-42.9), black 43.6 dB; P3: white 41.7 dB (40.7-42.6), black 43.3 dB. Orc estimates the stack 4.9 dB cleaner than the best capture alone (about 46.8 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 15,169 in the picture across the captures (L1 2,776, M1 2,633, P1 3,485, P2 3,414, P3 2,861; 20,891 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 6}, SAR 631:753, DAR 235363:179967 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.999 → 0.627 (-37.2%), still-area color flicker 1.209 → 0.473 (-60.9%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.33 codes above flat areas (ratio 1.247, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 295,327 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 18,091 concealed from a neighboring frame, 267,818 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.582, samples 2725, std 1.8364 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 4 video-origin stretch(es), 17.02 s at constant 23.976p (0 interpolated, rest nearest real field); 5 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 170,590 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,743 repaired by prediction; 165,847 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.8 LUFS, LRA 10.2 LU, true peak -0.6 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.50 s before the speech, on the DVD 0.45 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L1: 2,097 uncorrectable C2 frames, 24,444 samples muted by the decoder, 9 sections missing (decoder rating POOR); chosen from 5 captures decoded. 12 damaged places filled with the same sound from M1, P1, P2: -0:49.2 (13 ms), 3:13.4 (24 ms), 4:46.2 (38 ms), 6:51.9 (24 ms), 24:02.0 (0 ms), 25:48.8 (24 ms), 30:25.7 (24 ms), 30:25.8 (24 ms), 32:23.8 (24 ms), 34:24.6 (24 ms), 41:13.0 (25 ms), 45:02.6 (24 ms). Still silent, no capture has the sound: 2:22.5 (3 ms), 2:22.5 (14 ms), 24:02.0 (7 ms), 24:02.0 (7 ms), 24:02.0 (3 ms), 30:25.8 (18 ms), 35:33.9 (2 ms), 35:33.9 (3 ms), 35:33.9 (8 ms), 37:41.4 (10 ms), 37:41.4 (1 ms), 37:41.4 (7 ms) |
| Delivery | QC gates | FLAG | pass 14, warn 1, fail 0, skip 0 |
| Delivery | full decode + single black frames | FLAG | single black frame(s) at [43799]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=16; single black frames=1; 2 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [5582, 65277] |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 4063:4849 (expected 631:753) |
| Delivered stream | display_aspect_ratio | PASS | 17:13 (expected 235363:179967) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.8 s: one-frame defect left as captured (best surround match 4.67 exceeds 3.05 (motion or scene change))
- 98.5 s: one-frame defect left as captured (best surround match 8.51 exceeds 4.28 (motion or scene change))
- 144.8 s: one-frame defect left as captured (best surround match 6.46 exceeds 3.42 (motion or scene change))
- 223.7 s: one-frame defect left as captured (best surround match 13.17 exceeds 7.64 (motion or scene change))
- 342.4 s: one-frame defect left as captured (best surround match 29.33 exceeds 4.08 (motion or scene change))
- 469.6 s: one-frame defect left as captured (best surround match 8.32 exceeds 3.68 (motion or scene change))
- 635.2 s: one-frame defect left as captured (best surround match 11.71 exceeds 3.79 (motion or scene change))
- 823.4 s: one-frame defect left as captured (best surround match 20.72 exceeds 4.01 (motion or scene change))
- 991.1 s: one-frame defect left as captured (best surround match 6.76 exceeds 4.04 (motion or scene change))
- 1162.6 s: one-frame defect left as captured (best surround match 17.90 exceeds 3.52 (motion or scene change))
- 1320.6 s: one-frame defect left as captured (copied patch grain ratio 1.72 outside (0.7, 1.4))
- 1453.1 s: one-frame defect left as captured (best surround match 9.11 exceeds 3.95 (motion or scene change))
- 1501.8 s: one-frame defect left as captured (best surround match 11.41 exceeds 3.35 (motion or scene change))
- 1583.9 s: one-frame defect left as captured (best surround match 16.22 exceeds 3.56 (motion or scene change))
- 1687.0 s: one-frame defect left as captured (best surround match 6.61 exceeds 4.13 (motion or scene change))
- 1948.2 s: one-frame defect left as captured (best surround match 13.47 exceeds 3.41 (motion or scene change))
- 2080.2 s: one-frame defect left as captured (best surround match 17.64 exceeds 3.69 (motion or scene change))
- 2190.4 s: one-frame defect left as captured (best surround match 12.00 exceeds 3.40 (motion or scene change))
- 2293.1 s: one-frame defect left as captured (no defect-free source patch in range)
- 2375.8 s: one-frame defect left as captured (best surround match 17.91 exceeds 4.00 (motion or scene change))
- 2398.5 s: one-frame defect left as captured (best surround match 7.69 exceeds 3.38 (motion or scene change))
- 2433.4 s: one-frame defect left as captured (best surround match 7.90 exceeds 3.48 (motion or scene change))
- 2481.1 s: one-frame defect left as captured (best surround match 6.51 exceeds 3.76 (motion or scene change))
- 2726.7 s: one-frame defect left as captured (best surround match 8.14 exceeds 4.66 (motion or scene change))

Contact sheet: episode-contact-20261227t050330.png

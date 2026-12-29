# Quality report: DS9:S03E17 Visionary

**Verdict: REVIEW**  (pass 16, note 8, flag 3, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 36.7 dB (35.1-37.8), black 39.3 dB; L2: white 36.6 dB (35.5-37.6), black 39.0 dB; P1: white 39.1 dB (37.7-40.1), black 41.1 dB; P2: white 38.7 dB (37.3-39.7), black 40.8 dB; P3: white 38.9 dB (37.5-40.0), black 40.8 dB. Orc estimates the stack 4.3 dB cleaner than the best capture alone (about 43.4 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 13,666 in the picture across the captures (L1 2,075, L2 2,938, P1 3,295, P2 2,579, P3 2,779; 19,242 in all): filled from the other captures by the stack; pixels no capture had clean are left (Dropout Correction was not run on this stack) |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0001 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 13.0 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 8, 'top': 4}, SAR 1062:1267, DAR 16461:12670 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.018 → 0.597 (-41.4%), still-area color flicker 1.343 → 0.45 (-66.5%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.366 codes above flat areas (ratio 1.256, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 233,452 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 17,091 concealed from a neighboring frame, 201,131 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6275, samples 2723, std 1.9113 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.17 s at constant 23.976p (0 interpolated, rest nearest real field); 5 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 232,832 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 8,379 repaired by prediction; 224,453 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.8 LUFS, LRA 11.7 LU, true peak -3.1 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.40 s before the speech, on the DVD 0.40 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | P3: 112 uncorrectable C2 frames, 1,164 samples muted by the decoder, 0 sections missing (decoder rating FAIR); chosen from 5 captures decoded. 1 damaged place filled with the same sound from L1: 4:24.6 (16 ms). Nothing is left silent |
| Delivery | QC gates | FLAG | pass 13, warn 1, fail 0, skip 0 |
| Delivery | full decode + single black frames | FLAG | single black frame(s) at [53179]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=13; single black frames=1; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [47130] |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 3300:3937 (expected 1062:1267) |
| Delivered stream | display_aspect_ratio | PASS | 165:127 (expected 16461:12670) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.5 s: one-frame defect left as captured (best surround match 4.18 exceeds 3.44 (motion or scene change))
- 128.1 s: one-frame defect left as captured (best surround match 10.53 exceeds 3.67 (motion or scene change))
- 220.6 s: one-frame defect left as captured (best surround match 7.13 exceeds 3.98 (motion or scene change))
- 290.2 s: one-frame defect left as captured (best surround match 8.65 exceeds 8.03 (motion or scene change))
- 407.8 s: one-frame defect left as captured (best surround match 6.47 exceeds 3.66 (motion or scene change))
- 570.6 s: one-frame defect left as captured (best surround match 5.22 exceeds 3.62 (motion or scene change))
- 653.9 s: one-frame defect left as captured (best surround match 16.66 exceeds 3.77 (motion or scene change))
- 749.5 s: one-frame defect left as captured (best surround match 5.16 exceeds 3.62 (motion or scene change))
- 873.1 s: one-frame defect left as captured (best surround match 5.73 exceeds 3.60 (motion or scene change))
- 962.9 s: one-frame defect left as captured (best surround match 7.84 exceeds 3.62 (motion or scene change))
- 1038.1 s: one-frame defect left as captured (best surround match 7.75 exceeds 3.70 (motion or scene change))
- 1058.5 s: one-frame defect left as captured (best surround match 8.31 exceeds 3.81 (motion or scene change))
- 1260.4 s: one-frame defect left as captured (best surround match 8.25 exceeds 3.72 (motion or scene change))
- 1521.6 s: one-frame defect left as captured (best surround match 30.51 exceeds 3.96 (motion or scene change))
- 1689.2 s: one-frame defect left as captured (best surround match 31.51 exceeds 3.60 (motion or scene change))
- 1859.8 s: one-frame defect left as captured (best surround match 22.38 exceeds 3.71 (motion or scene change))
- 1963.1 s: one-frame defect left as captured (best surround match 17.69 exceeds 2.96 (motion or scene change))
- 1998.0 s: one-frame defect left as captured (best surround match 22.53 exceeds 10.13 (motion or scene change))
- 2000.3 s: one-frame defect left as captured (best surround match 17.44 exceeds 7.48 (motion or scene change))
- 2232.3 s: one-frame defect left as captured (best surround match 5.04 exceeds 3.48 (motion or scene change))
- 2351.5 s: one-frame defect left as captured (best surround match 4.00 exceeds 3.64 (motion or scene change))
- 2411.3 s: one-frame defect left as captured (best surround match 3.84 exceeds 3.76 (motion or scene change))
- 2543.4 s: one-frame defect left as captured (copied patch grain ratio 0.16 outside (0.7, 1.4))
- 2720.1 s: one-frame defect left as captured (copied patch grain ratio 6.11 outside (0.7, 1.4))

Contact sheet: episode-contact-20261224t110216.png

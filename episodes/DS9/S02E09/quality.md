# Quality report: DS9:S02E09 Second Sight

**Verdict: REVIEW**  (pass 14, note 8, flag 5, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.1 dB (37.0-39.2), black 41.3 dB; L2: white 38.2 dB (37.3-39.2), black 41.2 dB; M1: white 38.2 dB (37.0-39.3), black 41.2 dB; P1: white 41.5 dB (40.5-42.5), black 43.2 dB; P2: white 41.2 dB (40.2-42.1), black 43.0 dB. Orc estimates the stack 4.7 dB cleaner than the best capture alone (about 46.2 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 9,250 in the picture across the captures (L1 2,034, L2 2,428, M1 1,523, P1 1,654, P2 1,611; 12,800 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 6.75 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 10, 'top': 4}, SAR 1273:1519, DAR 474829:364560 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.773 → 0.463 (-40.1%), still-area color flicker 1.196 → 0.363 (-69.6%), on 1 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.289 codes above flat areas (ratio 1.233, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 228,339 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 15,298 concealed from a neighboring frame, 208,466 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6042, samples 2716, std 1.6927 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 9 video-origin stretch(es), 32.03 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | FLAG | 150,044 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 6,104 repaired by prediction; 143,933 left as program material; defects left: 0 gaps too long to fill, 7 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.7 LUFS, LRA 11.2 LU, true peak 0.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.35 s before the speech, on the DVD 0.35 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L2: 1,448 uncorrectable C2 frames, 15,684 samples muted by the decoder, 2 sections missing (decoder rating POOR); chosen from 5 captures decoded. 4 damaged places filled with the same sound from L1, M1: 2:03.5 (24 ms), 16:11.4 (24 ms), 31:17.4 (24 ms), 41:46.5 (24 ms). Still silent, no capture has the sound: 2:03.5 (4 ms), 2:03.5 (2 ms), 3:24.9 (9 ms), 3:24.9 (2 ms), 3:24.9 (10 ms), 14:38.3 (10 ms), 14:38.3 (2 ms), 14:38.3 (10 ms), 16:11.4 (2 ms), 16:11.4 (1 ms), 16:11.4 (2 ms), 16:11.4 (4 ms) and 10 more |
| Delivery | QC gates | FLAG | pass 14, warn 1, fail 0, skip 0 |
| Delivery | full decode + single black frames | FLAG | single black frame(s) at [42303]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=13; single black frames=1 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 8440:10071 (expected 1273:1519) |
| Delivered stream | display_aspect_ratio | PASS | 211:162 (expected 474829:364560) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.3 s: one-frame defect left as captured (copied patch grain ratio 0.57 outside (0.7, 1.4))
- 43.6 s: one-frame defect left as captured (best surround match 11.88 exceeds 3.50 (motion or scene change))
- 339.5 s: one-frame defect left as captured (best surround match 9.19 exceeds 6.74 (motion or scene change))
- 399.9 s: one-frame defect left as captured (copied patch grain ratio 4.84 outside (0.7, 1.4))
- 479.2 s: one-frame defect left as captured (best surround match 3.88 exceeds 3.44 (motion or scene change))
- 553.6 s: one-frame defect left as captured (no defect-free source patch in range)
- 657.3 s: one-frame defect left as captured (best surround match 27.32 exceeds 3.70 (motion or scene change))
- 792.3 s: one-frame defect left as captured (best surround match 5.25 exceeds 3.32 (motion or scene change))
- 1062.4 s: one-frame defect left as captured (best surround match 15.40 exceeds 3.31 (motion or scene change))
- 1143.8 s: one-frame defect left as captured (best surround match 11.64 exceeds 3.43 (motion or scene change))
- 1313.8 s: one-frame defect left as captured (best surround match 37.31 exceeds 3.31 (motion or scene change))
- 1495.3 s: one-frame defect left as captured (best surround match 12.66 exceeds 3.47 (motion or scene change))
- 1643.1 s: one-frame defect left as captured (best surround match 4.95 exceeds 3.37 (motion or scene change))
- 1807.6 s: one-frame defect left as captured (best surround match 10.40 exceeds 3.93 (motion or scene change))
- 1813.4 s: one-frame defect left as captured (best surround match 33.05 exceeds 5.44 (motion or scene change))
- 1825.2 s: one-frame defect left as captured (best surround match 34.01 exceeds 3.38 (motion or scene change))
- 1850.5 s: one-frame defect left as captured (best surround match 4.63 exceeds 3.89 (motion or scene change))
- 1887.6 s: one-frame defect left as captured (best surround match 4.64 exceeds 3.69 (motion or scene change))
- 2112.1 s: one-frame defect left as captured (best surround match 17.41 exceeds 3.39 (motion or scene change))
- 2388.6 s: one-frame defect left as captured (best surround match 11.01 exceeds 3.31 (motion or scene change))
- 2434.7 s: one-frame defect left as captured (best surround match 26.84 exceeds 4.64 (motion or scene change))
- 2489.2 s: one-frame defect left as captured (best surround match 11.37 exceeds 3.63 (motion or scene change))
- 2499.0 s: one-frame defect left as captured (best surround match 13.09 exceeds 4.36 (motion or scene change))
- 2716.8 s: one-frame defect left as captured (copied patch grain ratio 0.45 outside (0.7, 1.4))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S02E09\reports\episode-contact-20261225t171002.png

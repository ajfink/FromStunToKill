# Quality report: DS9:S02E08 Necessary Evil

**Verdict: REVIEW**  (pass 14, note 8, flag 5, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.0 dB (36.9-38.9), black 40.8 dB; L2: white 38.3 dB (37.3-39.2), black 41.0 dB; M1: white 38.2 dB (37.2-39.2), black 41.0 dB; P1: white 40.7 dB (39.5-41.7), black 42.5 dB; P2: white 40.9 dB (39.8-41.9), black 42.9 dB. Orc estimates the stack 4.7 dB cleaner than the best capture alone (about 45.6 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 8,274 in the picture across the captures (L1 1,671, L2 1,842, M1 1,538, P1 1,671, P2 1,552; 11,703 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: 15.5 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 14, 'right': 8, 'top': 4}, SAR 653:779, DAR 243569:186960 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.968 → 0.547 (-43.5%), still-area color flicker 1.522 → 0.502 (-67.0%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.288 codes above flat areas (ratio 1.218, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 202,019 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 16,140 concealed from a neighboring frame, 182,568 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6244, samples 2714, std 1.773 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 6 video-origin stretch(es), 23.86 s at constant 23.976p (0 interpolated, rest nearest real field); 1 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | FLAG | 175,532 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,717 repaired by prediction; 170,814 left as program material; defects left: 0 gaps too long to fill, 1 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.5 LUFS, LRA 9.1 LU, true peak -0.5 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.45 s before the speech, on the DVD 0.40 s before the speech (difference 0.05 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | P1: 1,480 uncorrectable C2 frames, 16,068 samples muted by the decoder, 3 sections missing (decoder rating POOR); chosen from 5 captures decoded. 3 damaged places filled with the same sound from L1: 7:08.0 (24 ms), 28:36.9 (14 ms), 40:17.6 (24 ms). Still silent, no capture has the sound: 8:53.9 (22 ms), 20:02.3 (7 ms), 20:02.3 (1 ms), 20:02.3 (3 ms), 20:02.3 (2 ms), 20:02.3 (4 ms), 20:49.0 (9 ms), 20:49.0 (11 ms), 26:34.0 (2 ms), 26:34.0 (5 ms), 26:34.0 (1 ms), 26:34.0 (1 ms) and 4 more |
| Delivery | QC gates | FLAG | pass 14, warn 1, fail 0, skip 0 |
| Delivery | full decode + single black frames | FLAG | single black frame(s) at [0]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=16; single black frames=1 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 22200:26483 (expected 653:779) |
| Delivered stream | display_aspect_ratio | PASS | 185:142 (expected 243569:186960) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.1 s: one-frame defect left as captured (best surround match 14.60 exceeds 2.99 (motion or scene change))
- 153.5 s: one-frame defect left as captured (best surround match 9.45 exceeds 7.99 (motion or scene change))
- 246.4 s: one-frame defect left as captured (copied patch grain ratio 5.75 outside (0.7, 1.4))
- 319.1 s: one-frame defect left as captured (best surround match 25.02 exceeds 3.44 (motion or scene change))
- 399.4 s: one-frame defect left as captured (copied patch grain ratio 1.50 outside (0.7, 1.4))
- 503.5 s: one-frame defect left as captured (best surround match 4.96 exceeds 3.64 (motion or scene change))
- 578.3 s: one-frame defect left as captured (best surround match 10.46 exceeds 3.85 (motion or scene change))
- 688.9 s: one-frame defect left as captured (best surround match 3.66 exceeds 3.48 (motion or scene change))
- 827.1 s: one-frame defect left as captured (best surround match 3.70 exceeds 3.44 (motion or scene change))
- 918.3 s: one-frame defect left as captured (copied patch grain ratio 1.47 outside (0.7, 1.4))
- 1126.1 s: one-frame defect left as captured (best surround match 19.05 exceeds 3.98 (motion or scene change))
- 1211.0 s: one-frame defect left as captured (copied patch grain ratio 6.61 outside (0.7, 1.4))
- 1328.4 s: one-frame defect left as captured (best surround match 16.62 exceeds 4.30 (motion or scene change))
- 1381.0 s: one-frame defect left as captured (best surround match 11.16 exceeds 3.44 (motion or scene change))
- 1610.2 s: one-frame defect left as captured (best surround match 9.09 exceeds 3.47 (motion or scene change))
- 1715.5 s: one-frame defect left as captured (best surround match 12.53 exceeds 3.62 (motion or scene change))
- 1826.7 s: one-frame defect left as captured (best surround match 5.52 exceeds 3.32 (motion or scene change))
- 2036.2 s: one-frame defect left as captured (best surround match 6.86 exceeds 3.37 (motion or scene change))
- 2114.7 s: one-frame defect left as captured (best surround match 9.55 exceeds 3.48 (motion or scene change))
- 2152.4 s: one-frame defect left as captured (no defect-free source patch in range)
- 2347.8 s: one-frame defect left as captured (best surround match 17.69 exceeds 3.89 (motion or scene change))
- 2382.1 s: one-frame defect left as captured (best surround match 8.92 exceeds 3.46 (motion or scene change))
- 2457.4 s: one-frame defect left as captured (best surround match 15.19 exceeds 3.57 (motion or scene change))
- 2715.8 s: one-frame defect left as captured (copied patch grain ratio 3.17 outside (0.7, 1.4))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S02E08\reports\episode-contact-20261226t171845.png

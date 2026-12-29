# Quality report: DS9:S02E06 Melora

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.2 dB (37.2-39.2), black 41.6 dB; L2: white 38.2 dB (37.1-39.1), black 41.5 dB; M1: white 38.4 dB (37.5-39.3), black 41.6 dB; P1: white 40.5 dB (39.5-41.4), black 43.2 dB; P2: white 41.1 dB (40.1-41.9), black 43.7 dB. Orc estimates the stack 5.1 dB cleaner than the best capture alone (about 46.2 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 11,813 in the picture across the captures (L1 2,177, L2 2,469, M1 2,481, P1 2,041, P2 2,645; 15,447 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: -6.75 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 8, 'top': 4}, SAR 678:809, DAR 21131:16180 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 1.217 → 0.664 (-45.4%), still-area color flicker 1.477 → 0.603 (-59.2%), on 2 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.361 codes above flat areas (ratio 1.276, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 206,472 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 14,517 concealed from a neighboring frame, 187,562 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6019, samples 2723, std 1.749 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 3 video-origin stretch(es), 8.84 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 149,780 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,837 repaired by prediction; 144,943 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -26.1 LUFS, LRA 10.0 LU, true peak -0.6 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.40 s before the speech, on the DVD 0.40 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | PASS | P2: 1,111 uncorrectable C2 frames, 12,528 samples muted by the decoder, 4 sections missing (decoder rating POOR); chosen from 5 captures decoded. 10 damaged places filled with the same sound from L2, M1: -0:49.3 (9 ms), 3:17.6 (24 ms), 6:11.0 (24 ms), 8:13.4 (16 ms), 9:48.9 (24 ms), 32:14.9 (14 ms), 32:26.2 (25 ms), 39:57.6 (22 ms), 40:19.5 (17 ms), 43:45.1 (24 ms). Nothing is left silent |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 9560:11407 (expected 678:809) |
| Delivered stream | display_aspect_ratio | PASS | 239:183 (expected 21131:16180) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.3 s: one-frame defect left as captured (copied patch grain ratio 0.67 outside (0.7, 1.4))
- 52.6 s: one-frame defect left as captured (best surround match 4.88 exceeds 3.93 (motion or scene change))
- 151.1 s: one-frame defect left as captured (best surround match 8.63 exceeds 3.85 (motion or scene change))
- 235.4 s: one-frame defect left as captured (best surround match 9.55 exceeds 6.85 (motion or scene change))
- 354.1 s: one-frame defect left as captured (best surround match 5.26 exceeds 3.83 (motion or scene change))
- 430.5 s: one-frame defect left as captured (best surround match 14.53 exceeds 3.36 (motion or scene change))
- 541.9 s: one-frame defect left as captured (best surround match 8.00 exceeds 3.28 (motion or scene change))
- 770.6 s: one-frame defect left as captured (best surround match 9.42 exceeds 3.35 (motion or scene change))
- 859.2 s: one-frame defect left as captured (best surround match 10.87 exceeds 4.00 (motion or scene change))
- 949.5 s: one-frame defect left as captured (best surround match 16.25 exceeds 3.68 (motion or scene change))
- 1111.5 s: one-frame defect left as captured (best surround match 11.53 exceeds 3.81 (motion or scene change))
- 1231.4 s: one-frame defect left as captured (best surround match 5.91 exceeds 3.58 (motion or scene change))
- 1326.5 s: one-frame defect left as captured (best surround match 3.68 exceeds 3.38 (motion or scene change))
- 1596.9 s: one-frame defect left as captured (best surround match 14.33 exceeds 3.76 (motion or scene change))
- 1704.6 s: one-frame defect left as captured (best surround match 3.91 exceeds 3.56 (motion or scene change))
- 1819.7 s: one-frame defect left as captured (best surround match 18.05 exceeds 3.89 (motion or scene change))
- 1895.9 s: one-frame defect left as captured (best surround match 18.15 exceeds 3.37 (motion or scene change))
- 2020.3 s: one-frame defect left as captured (copied patch grain ratio 2.86 outside (0.7, 1.4))
- 2221.1 s: one-frame defect left as captured (best surround match 7.37 exceeds 3.49 (motion or scene change))
- 2295.8 s: one-frame defect left as captured (no defect-free source patch in range)
- 2371.5 s: one-frame defect left as captured (best surround match 6.89 exceeds 3.82 (motion or scene change))
- 2392.3 s: one-frame defect left as captured (best surround match 8.19 exceeds 4.75 (motion or scene change))
- 2519.5 s: one-frame defect left as captured (best surround match 6.71 exceeds 2.83 (motion or scene change))
- 2723.8 s: one-frame defect left as captured (best surround match 5.62 exceeds 3.71 (motion or scene change))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S02E06\reports\episode-contact-20261224t205400.png

# Quality report: DS9:S02E11 Rivals

**Verdict: REVIEW**  (pass 17, note 8, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 5 captures (L1, L2, M1, P1, P2): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 38.2 dB (36.9-39.3), black 41.3 dB; L2: white 37.9 dB (36.3-39.3), black 41.2 dB; M1: white 38.3 dB (36.8-39.6), black 41.2 dB; P1: white 41.6 dB (39.4-42.8), black 43.6 dB; P2: white 42.0 dB (40.1-43.2), black 44.0 dB. Orc estimates the stack 3.6 dB cleaner than the best capture alone (about 45.6 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 8,783 in the picture across the captures (L1 1,512, L2 1,295, M1 1,907, P1 1,890, P2 2,179; 12,631 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 10, 'top': 4}, SAR 507:605, DAR 63037:48400 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.917 → 0.533 (-41.9%), still-area color flicker 1.513 → 0.464 (-69.3%), on 1 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.414 codes above flat areas (ratio 1.325, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 406,210 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 20,538 concealed from a neighboring frame, 379,045 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5609, samples 2714, std 1.8511 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.84 s at constant 23.976p (0 interpolated, rest nearest real field); 4 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 179,952 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 4,201 repaired by prediction; 175,751 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -23.6 LUFS, LRA 9.8 LU, true peak -0.2 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.45 s before the speech, on the DVD 0.45 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | L2: 2,723 uncorrectable C2 frames, 31,260 samples muted by the decoder, 6 sections missing (decoder rating POOR); chosen from 5 captures decoded. 11 damaged places filled with the same sound from L1, M1: -0:27.6 (24 ms), 5:04.1 (24 ms), 12:07.7 (18 ms), 16:29.5 (16 ms), 19:26.6 (24 ms), 21:17.4 (24 ms), 21:31.4 (24 ms), 28:50.7 (24 ms), 34:05.6 (24 ms), 36:29.0 (24 ms), 43:48.9 (24 ms). Still silent, no capture has the sound: 4:11.7 (20 ms), 12:58.0 (2 ms), 12:58.0 (1 ms), 12:58.0 (4 ms), 12:58.0 (5 ms), 22:43.3 (24 ms), 25:39.2 (1 ms), 25:39.2 (18 ms), 30:48.5 (16 ms), 36:26.3 (5 ms), 36:26.3 (1 ms), 36:26.3 (4 ms) and 6 more |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 8440:10071 (expected 507:605) |
| Delivered stream | display_aspect_ratio | PASS | 211:162 (expected 63037:48400) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 1.0 s: one-frame defect left as captured (best surround match 6.59 exceeds 3.88 (motion or scene change))
- 150.1 s: one-frame defect left as captured (best surround match 10.66 exceeds 3.59 (motion or scene change))
- 255.7 s: one-frame defect left as captured (no defect-free source patch in range)
- 387.3 s: one-frame defect left as captured (best surround match 9.06 exceeds 3.52 (motion or scene change))
- 653.1 s: one-frame defect left as captured (best surround match 10.16 exceeds 3.32 (motion or scene change))
- 761.0 s: one-frame defect left as captured (best surround match 24.80 exceeds 3.26 (motion or scene change))
- 818.2 s: one-frame defect left as captured (best surround match 4.69 exceeds 3.50 (motion or scene change))
- 1009.3 s: one-frame defect left as captured (best surround match 11.13 exceeds 4.10 (motion or scene change))
- 1181.9 s: one-frame defect left as captured (best surround match 20.73 exceeds 3.62 (motion or scene change))
- 1229.1 s: one-frame defect left as captured (best surround match 7.50 exceeds 2.90 (motion or scene change))
- 1293.6 s: one-frame defect left as captured (best surround match 14.04 exceeds 3.26 (motion or scene change))
- 1381.0 s: one-frame defect left as captured (best surround match 15.05 exceeds 4.70 (motion or scene change))
- 1505.7 s: one-frame defect left as captured (no defect-free source patch in range)
- 1560.8 s: one-frame defect left as captured (best surround match 6.60 exceeds 3.59 (motion or scene change))
- 1692.3 s: one-frame defect left as captured (best surround match 9.36 exceeds 3.61 (motion or scene change))
- 1813.6 s: one-frame defect left as captured (best surround match 12.66 exceeds 3.58 (motion or scene change))
- 1890.3 s: one-frame defect left as captured (best surround match 4.63 exceeds 3.57 (motion or scene change))
- 1944.0 s: one-frame defect left as captured (best surround match 10.20 exceeds 3.94 (motion or scene change))
- 2050.6 s: one-frame defect left as captured (best surround match 7.19 exceeds 3.63 (motion or scene change))
- 2257.8 s: one-frame defect left as captured (best surround match 8.03 exceeds 3.37 (motion or scene change))
- 2310.9 s: one-frame defect left as captured (best surround match 15.63 exceeds 3.85 (motion or scene change))
- 2557.7 s: one-frame defect left as captured (best surround match 7.44 exceeds 3.73 (motion or scene change))
- 2691.0 s: one-frame defect left as captured (best surround match 10.15 exceeds 4.32 (motion or scene change))
- 2715.8 s: one-frame defect left as captured (best surround match 5.99 exceeds 4.35 (motion or scene change))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S02E11\reports\episode-contact-20261226t123713.png

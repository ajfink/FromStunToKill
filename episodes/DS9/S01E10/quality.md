# Quality report: DS9:S01E10 Move Along Home

**Verdict: REVIEW**  (pass 16, note 9, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | 6 captures (L1, L2, M1, P1, P2, P3): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | L1: white 36.6 dB (34.8-38.2), black 40.0 dB; L2: white 38.3 dB (37.0-39.3), black 41.5 dB; M1: white 36.0 dB (34.3-37.5), black 39.6 dB; P1: white 40.2 dB (39.2-41.1), black 42.6 dB; P2: white 40.0 dB (38.9-41.0), black 42.5 dB; P3: white 38.3 dB (36.3-40.2), black 41.2 dB. Orc estimates the stack 3.4 dB cleaner than the best capture alone (about 43.6 dB white) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 18,060 in the picture across the captures (L1 2,241, L2 2,629, M1 2,801, P1 3,099, P2 2,845, P3 4,445; 24,883 in all): filled from the other captures by the stack; the few pixels no capture had clean were corrected by Orc's Dropout Correction |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | FLAG | white point: -9.75 |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 16, 'right': 6, 'top': 4}, SAR 367:438, DAR 136891:105120 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.847 → 0.481 (-43.2%), still-area color flicker 1.263 → 0.45 (-64.4%), on 1 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.339 codes above flat areas (ratio 1.28, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 392,995 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 13,530 concealed from a neighboring frame, 362,031 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.5967, samples 2714, std 1.6045 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 1 video-origin stretch(es), 3.67 s at constant 23.976p (0 interpolated, rest nearest real field); 1 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 142,541 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 3,905 repaired by prediction; 138,636 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -24.2 LUFS, LRA 9.7 LU, true peak -6.4 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.40 s before the speech, on the DVD 0.40 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | NOTE | L2: 350 uncorrectable C2 frames, 4,152 samples muted by the decoder, 2 sections missing (decoder rating POOR); chosen from 6 captures decoded. 3 damaged places filled with the same sound from P1, P2: 19:18.0 (24 ms), 42:01.3 (24 ms), 43:50.4 (24 ms). Still silent, no capture has the sound: 19:18.0 (9 ms), 19:18.0 (1 ms), 19:18.0 (3 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 28440:33943 (expected 367:438) |
| Delivered stream | display_aspect_ratio | PASS | 237:182 (expected 136891:105120) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |

## Moments worth a look

- 0.8 s: one-frame defect left as captured (best surround match 9.23 exceeds 2.82 (motion or scene change))
- 134.9 s: one-frame defect left as captured (best surround match 6.45 exceeds 4.18 (motion or scene change))
- 342.6 s: one-frame defect left as captured (best surround match 31.55 exceeds 3.68 (motion or scene change))
- 427.0 s: one-frame defect left as captured (best surround match 10.97 exceeds 3.38 (motion or scene change))
- 526.1 s: one-frame defect left as captured (best surround match 5.60 exceeds 3.28 (motion or scene change))
- 575.8 s: one-frame defect left as captured (best surround match 17.18 exceeds 3.97 (motion or scene change))
- 663.4 s: one-frame defect left as captured (best surround match 7.39 exceeds 3.74 (motion or scene change))
- 744.8 s: one-frame defect left as captured (best surround match 5.84 exceeds 4.07 (motion or scene change))
- 843.8 s: one-frame defect left as captured (best surround match 28.67 exceeds 3.47 (motion or scene change))
- 1077.7 s: one-frame defect left as captured (best surround match 9.37 exceeds 3.57 (motion or scene change))
- 1141.4 s: one-frame defect left as captured (best surround match 11.18 exceeds 3.78 (motion or scene change))
- 1197.9 s: one-frame defect left as captured (best surround match 21.09 exceeds 4.02 (motion or scene change))
- 1290.9 s: one-frame defect left as captured (best surround match 9.17 exceeds 3.93 (motion or scene change))
- 1382.6 s: one-frame defect left as captured (best surround match 10.77 exceeds 3.83 (motion or scene change))
- 1532.8 s: one-frame defect left as captured (best surround match 5.51 exceeds 3.20 (motion or scene change))
- 1628.0 s: one-frame defect left as captured (best surround match 8.64 exceeds 3.38 (motion or scene change))
- 1743.0 s: one-frame defect left as captured (best surround match 16.16 exceeds 3.55 (motion or scene change))
- 1851.0 s: one-frame defect left as captured (best surround match 12.44 exceeds 3.44 (motion or scene change))
- 1966.8 s: one-frame defect left as captured (best surround match 3.30 exceeds 3.06 (motion or scene change))
- 2151.2 s: one-frame defect left as captured (best surround match 10.53 exceeds 3.68 (motion or scene change))
- 2253.2 s: one-frame defect left as captured (best surround match 17.47 exceeds 3.09 (motion or scene change))
- 2406.0 s: one-frame defect left as captured (best surround match 11.25 exceeds 2.98 (motion or scene change))
- 2552.1 s: one-frame defect left as captured (best surround match 9.01 exceeds 3.20 (motion or scene change))
- 2715.0 s: one-frame defect left as captured (best surround match 7.06 exceeds 3.83 (motion or scene change))

Contact sheet: episode-contact-20261228t181549.png

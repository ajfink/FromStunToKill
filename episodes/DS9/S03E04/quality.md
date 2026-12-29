# Quality report: DS9:S03E04 Equilibrium

**Verdict: REVIEW**  (pass 17, note 9, flag 1, fail 0)

| Area | Check | Status | Detail |
|---|---|---|---|
| Source chain | captures stacked | NOTE | Warning: 1 capture, no stacking: its dropouts are not filled and its noise is not averaged. 1 capture (ST1): every capture of the item |
| Source chain | capture signal-to-noise (ld-decode, VITS lines) | NOTE | ST1: white 5.6 dB (0.0-41.2), black 42.9 dB. One capture: this is the master's signal-to-noise (Orc decodes it, no noise reduction) |
| Dropouts | RF dropouts (ld-decode's flags) | PASS | 7 in the picture (305 in all, in 129 fields; longest 19 samples): corrected by Orc's Dropout Correction (interpolated from the nearest clean lines) |
| Levels | crushed blacks (codes <= 1) | PASS | 0.0 (limit 0.02) |
| Levels | clipped whites (codes >= 255) | PASS | 0.0 (limit 0.01) |
| Levels | black/white/mid vs DVD reference | PASS | within tolerance |
| Geometry | active area / aspect lock | PASS | crop {'bottom': 0, 'left': 12, 'right': 8, 'top': 4}, SAR 1340:1599, DAR 12529:9594 |
| Chroma | chroma cleanup | PASS | MVTools Degrain2 on chroma, luma untouched: color noise 0.95 → 0.526 (-44.6%), still-area color flicker 1.505 → 0.534 (-64.5%), on 3 frames |
| Chroma | cross-color (color activity at luma detail, above the color noise) | NOTE | 0.367 codes above flat areas (ratio 1.285, which falls as color noise rises) |
| Dropouts | one-frame defects (fstk's detector, finished frames) | NOTE | 199,215 found where a pixel differs from both neighboring frames while they agree (dropouts, film dirt, sparkle, some motion); 12,900 concealed from a neighboring frame, 184,372 left as they are |
| Grain | grain texture (residual std, flat areas) | NOTE | fine_over_coarse 0.6229, samples 2721, std 1.8362 |
| Grain | finishing proof (luma/grain preserved outside fixes) | PASS | luma bit-identical outside fixes; grain retained |
| Cadence | video-origin stretches | NOTE | CONVERTED: 5 video-origin stretch(es), 14.68 s at constant 23.976p (0 interpolated, rest nearest real field); 3 film plate(s) under an overlay kept as film |
| Audio | LD clicks/gaps (sudden jumps in the waveform) | PASS | 185,773 sudden jumps found by the click detector (any jump the prediction misses, drum hits and consonants included); 9,620 repaired by prediction; 176,153 left as program material; defects left: 0 gaps too long to fill, 0 other |
| Audio | loudness (R128, not normalized) | NOTE | -27.4 LUFS, LRA 10.8 LU, true peak -2.7 dBTP |
| Audio | DVD 5.1 path | NOTE | decoded once from the DVD, exact-ratio resampled, written lossless (no second lossy generation); not passthrough because the time base changes |
| Subtitles | timing vs the DVD's own | PASS | subtitles come up 0.45 s before the speech, on the DVD 0.45 s before the speech (difference 0.00 s, limit 0.25 s) |
| Audio | digital sound errors on the disc (EFM decode) | FLAG | ST1: 742 uncorrectable C2 frames, 8,568 samples muted by the decoder, 2 sections missing (decoder rating POOR); the only capture, so there is no other to take sound from. Still silent, no capture has the sound: 20:04.4 (15 ms), 20:04.5 (2 ms), 32:06.8 (23 ms), 32:17.7 (23 ms), 39:29.5 (13 ms), 41:21.1 (18 ms) |
| Delivery | QC gates | PASS | pass 15, warn 0, fail 0, skip 0 |
| Delivered stream | color_primaries | PASS | bt709 (expected bt709) |
| Delivered stream | color_transfer | PASS | bt709 (expected bt709) |
| Delivered stream | color_space | PASS | bt709 (expected bt709) |
| Delivered stream | color_range | PASS | tv (expected tv) |
| Delivered stream | sample_aspect_ratio | PASS | 2664:3179 (expected 1340:1599) |
| Delivered stream | display_aspect_ratio | PASS | 111:85 (expected 12529:9594) |
| Source chain | stack master is lossless (single lossy generation) | PASS | ffv1 (expected ffv1) |
| Automatic fixes | frames 38604..38604 | NOTE | redrawn from the LD frames either side by RIFE 4.25; grain 0.99 of the neighbor's: missing from every capture; redrawn automatically |

## Moments worth a look

- 1.8 s: one-frame defect left as captured (copied patch grain ratio 2.20 outside (0.7, 1.4))
- 37.3 s: one-frame defect left as captured (copied patch grain ratio 2.65 outside (0.7, 1.4))
- 152.9 s: one-frame defect left as captured (copied patch grain ratio 0.61 outside (0.7, 1.4))
- 237.2 s: one-frame defect left as captured (copied patch grain ratio 1.51 outside (0.7, 1.4))
- 270.0 s: one-frame defect left as captured (copied patch grain ratio 1.65 outside (0.7, 1.4))
- 314.6 s: one-frame defect left as captured (copied patch grain ratio 0.31 outside (0.7, 1.4))
- 471.2 s: one-frame defect left as captured (no defect-free source patch in range)
- 607.7 s: one-frame defect left as captured (copied patch grain ratio 0.23 outside (0.7, 1.4))
- 632.6 s: one-frame defect left as captured (copied patch grain ratio 1.67 outside (0.7, 1.4))
- 682.9 s: one-frame defect left as captured (no defect-free source patch in range)
- 698.4 s: one-frame defect left as captured (no defect-free source patch in range)
- 753.0 s: one-frame defect left as captured (no defect-free source patch in range)
- 812.1 s: one-frame defect left as captured (copied patch grain ratio 0.58 outside (0.7, 1.4))
- 962.5 s: one-frame defect left as captured (copied patch grain ratio 0.67 outside (0.7, 1.4))
- 1442.8 s: one-frame defect left as captured (copied patch grain ratio 0.35 outside (0.7, 1.4))
- 1634.0 s: one-frame defect left as captured (copied patch grain ratio 2.72 outside (0.7, 1.4))
- 1775.1 s: one-frame defect left as captured (copied patch grain ratio 4.76 outside (0.7, 1.4))
- 1893.2 s: one-frame defect left as captured (copied patch grain ratio 2.56 outside (0.7, 1.4))
- 1952.3 s: one-frame defect left as captured (copied patch grain ratio 2.34 outside (0.7, 1.4))
- 2114.7 s: one-frame defect left as captured (no defect-free source patch in range)
- 2126.9 s: one-frame defect left as captured (no defect-free source patch in range)
- 2183.2 s: one-frame defect left as captured (copied patch grain ratio 0.41 outside (0.7, 1.4))
- 2561.9 s: one-frame defect left as captured (copied patch grain ratio 0.62 outside (0.7, 1.4))
- 2723.6 s: one-frame defect left as captured (copied patch grain ratio 3.22 outside (0.7, 1.4))

Contact sheet: ~\FromStunToKill\data\episodes\DS9\S03E04\reports\episode-contact-20261228t204355.png

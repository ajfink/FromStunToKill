# Chroma cleanup test (outside the app)

Measures chroma-only cleanup filters on short stretches of a stack master, against the aligned DVD and with
measures that need no DVD. Nothing here is part of a delivery. First run: DS9 S01E03, 2026-12-12
(project finding `FINDING-CHROMA-CLEANUP-TEST`; results in `W:\FSTK Shared\derainbow-test\`).

## When to run it
On the next two or three episodes, while their stack master, DVD alignment and cadence TFM log are still on disk;
one of them should have obvious rainbows (fine stripes, grilles, small text). The aim is to set the thresholds of a
DVD-free rule before replacing fstk's static-area chroma filter (owner, 2026-12-12: test more first).

## Steps
1. `python cut_clips.py <master.mkv> <dvd.mkv> <probe/...-dvd-alignment-*.tsv> <local folder>`
   (24 stretches of 48 frames, about 30 MB each with its DVD window; use a local disk).
2. `python measure.py <that folder> <probe/full-tfm-log-<slug>.txt> <audio.pad_frames> <out> --sheet a,b,c`
   needs VapourSynth with bestsource, bifrost (PyPI `vapoursynth-bifrost`), mvtools; opencv-python; fstk's `src`.
   The pad is the `Trim(src, N, None)` value in `scripts/cadence-tfm-<slug>.vpy`.
3. Compare `out/results.json` with S01E03's (`summarize` in the finding) and look at `out/stills.png`.

## Candidates (chroma only; luma is checked bit-identical)
base (master), fstk (today's static-area filter), bifrost (temporal derainbow), mvdeg (MVTools Degrain2 on
same-parity fields, chroma planes, thsadc 300), bif+mv.

## Measures
With the DVD: colour error after a per-clip linear colour fit (all / still / moving areas).
Without: fine colour detail in detailed and in flat areas (rainbow vs noise), still-area flicker, colour/luma edge
agreement in motion, fstk's cross_colour_ratio (not usable alone: it rises when flat-area noise falls).

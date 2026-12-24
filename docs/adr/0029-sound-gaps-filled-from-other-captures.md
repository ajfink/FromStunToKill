# ADR 0029: Silenced places in the digital sound are filled from other captures of the disc

Status: accepted (2026-12-24, CP298; owner: "What are your recommendations for moments where a single capture has
silences errors?" … "Proceed")

## Why it is the disc's own sound
Digital sound read cleanly from two captures is the same data. DS9 S02E02, five captures of about 122 million samples:
identical bit for bit at one constant distance, except in 14-23 places per pair. A lost disc-time section shows as
about 1,060 differing samples, 1,030 of them zeros (23 ms). The distance follows from the picture's alignment (pad
frames) to within a sample or so.

## Decision
`efm-select` chooses the capture as before, then (`media/efm_fill.py`):
1. compares the others with it from start to end. A capture whose sound cannot be lined up, or that differs in more
   than 1 % of a stretch (another language), has no say there;
2. in each differing place, a sample two or more captures agree on wins; one other capture is enough only where the
   chosen one is silent. A capture has a say only if it is identical right before and after the place;
3. what no capture has stays silent. Up to 10 ms the prediction in `audio-quality` fills it, as before; longer ones get
   1 ms soft edges and are listed, with their time in the finished file, in the quality report (FLAG) and its moments.

The result is a new file beside the decode (`…-efm-filled.wav`), recorded as `ld_native`; the decode is not changed.
If the comparison fails, the decode is used as it is and the step says so.

## Not done
The disc's analog sound and the DVD's could fill what is lost on the disc itself. Neither is the same recording chain,
so both wait until a disc needs them, and the DVD's would need the owner's approval each time.

# ADR 0049: When a few frame fixes change, only those frames are made again

Status: accepted (2026-12-28, CP335; owner: "Add this to the immediate steps: Faster remakes").

## Before
Choosing five frame fixes for S01E13 took 65 minutes on the Mac: the whole picture was scanned and written losslessly again
(36 minutes), encoded again (17), put into the file (2) and checked (9). A second lossless copy (28 GB) was written each time.

## Decision
1. **The last whole scan is kept** (`work/video-quality-kept`): its measurements, spots and repairs, with the place of each, and
   which lossless file it wrote. When only the operator's frame fixes differ, the changed frames and the two on either side are
   looked at again and the rest is taken from it. The new finishing script reads the earlier lossless file with the changed
   frames from a small file of their own (`media/remake.py`).
2. **The frames around them are read again too, and must be exactly the ones that were kept.** One that is not: whole scan.
3. **An FFV1 encode is put together** from the earlier encode's packets and the changed frames (`stages/splicing.py`). Which frames
   can differ is told from the two finishing scripts: frames made again, repairs that differ or copy from them, and two more on
   either side for the chroma cleanup. Accepted only when every packet is the earlier file's or a changed frame's, at the same
   time, in a stream that describes itself the same way, and the changed frames decode and match the chain.
4. **H.265, H.264 and AV1 are encoded as a whole**, because their frames are built from each other. Their scan is short now too.
5. **The check of the finished file stays whole.** It decodes every frame.
6. Any doubt (a file touched, other settings, another script, more than 5 % of the frames) does the whole episode as before.

## Proof
`tests/integration/test_quick_remake.py`, with the real chain and FFmpeg: the file, the report and the list of repairs are the
ones a whole run gives, bit for bit, also after a second change of the fixes.

## Limits
- The first remake after this version still takes the long way: nothing was kept before.
- The time on a real episode has not been measured yet.
- The kept scan and the changed frames go when the episode's working files are cleared.

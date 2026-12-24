# ADR 0032: Captures are worked on as they arrive

Status: accepted (2026-12-24, CP303; owner: "Could stacking and audio fixes happen as captures are downloaded rather than
waiting for all of them?", then "Go ahead and build this")

## Decision
1. As soon as every file of one capture is downloaded and checked, its digital sound is decoded and its frame map is
   measured (`stages/early.py`), while the other captures still download. Both depend on that capture alone.
2. The alignment, the choice and repair of the sound, and the combine compare captures and still wait for all of them.
3. The work leaves exactly what the steps themselves would make. A decode is saved like one of an interrupted
   `efm-decode`; a frame map goes into `stack/scratch/frame-maps` (`stages/framemaps.py`), tied to the size and date of
   the capture's files, the video system and the Orc version. `stack-reference` measures the captures that are missing
   one by one, then only aligns.
4. It never fails the download. What goes wrong is logged and the step does the work. If aligning with these frame maps
   fails, all captures are measured together, as before.
5. It runs beside another episode's heavy step, in the slot for preparing captures, behind every run of the queue (since
   CP305, ADR 0033; in CP303 it used the one heavy slot and did not start on a computer that was encoding).
6. When the download ends, a piece under way is finished and no other is started. Not used when less than 5 GiB is left
   to download, or for an episode with one capture.

## Cost
Orc reads the capture's TBC while the next one is written to the same drive. On a slow drive this can slow the download.

## Seen on real episodes (2026-12-24)
S02E01 on the Flex: three captures were decoded and measured during the download; `stack-reference` took all their frame
maps over, and 83,103 of about 83,110 frames have three or more sources. S02E06 on the Legion did the same.

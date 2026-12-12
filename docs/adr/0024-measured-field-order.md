# ADR 0024: The master's field order is measured, not assumed

Status: accepted (2026-12-12, CP203)

## Context
fstk's chains told VapourSynth the stack master is top field first (`_FieldBased=2`), carried over from v38
("the cadence LOG was generated with _FieldBased=2"). bestsource does not pass the container's field order on, so
nothing checked it.

Orc's masters are bottom field first:
- DS9 S01E03: tagged `field_order=bb` by Orc; ffmpeg `idet` on three 1,200-frame stretches found 1,201, 1,192
  and 1,192 frames bottom first, none top first.
- TFM, matching on the top field, chose c 63,246 / n 17,966 / p 1,749 (S01E03) and c 63,065 / n 18,962 / p 1,135
  (S03E06, Flex). Top-field-first telecine gives c and p only.

Field matching is nearly order-blind, so the film frames came out right. Everything that uses the fields in time
order did not: QTGMC's repairs (about 3% of frames), the 59.94p bob for video-origin stretches, the film-plate
test, the "every field a frame" chain (each field pair played backwards), and the interlaced delivery's
`-field_order tt` flag.

## Decision
- `cadence-evidence` measures the order (`fstk.media.fieldorder`): the master's tag, and `idet` over three
  400-frame stretches (at least 200 decided frames, 90% agreeing). The two must agree; when one says nothing, the
  other decides; when neither can tell, or they disagree, the step stops.
- It is recorded as `video.field_order` (`tff`/`bff`) and in `cadence.json`.
- Every script made on the master takes the order as a required argument (no default): the TFM log, the
  field-difference test, the IVTC chain (video-trim, frame probe, stretch previews, episode splits), the PAL, bob
  and interlaced chains (znedi3 `field=2` for bottom first). The interlaced encode writes `tt` or `bb` from it.
- A cadence result without a measured order (made before CP203) is out of date (`still_current`): it runs again,
  and the steps after it with it.
- The DVD's own scripts are unchanged (the DVD is another source; its order is not this decision).

## Consequences
- Episodes in progress redo cadence (15–30 min) and everything after it.
- Files delivered before CP203 keep repairs made with the fields in the wrong order; redoing one is the owner's
  choice per episode.

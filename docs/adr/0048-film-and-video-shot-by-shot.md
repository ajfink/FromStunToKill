# ADR 0048: Film and video are measured shot by shot, first as a report only

Status: accepted (2026-12-28, CP333; owner: "Yes" to building it report-only). Changes nothing in the picture. ADR 0046 is kept
for the upscale (project doc `SPEC-UPSCALE-IN-THE-APP`).

## Before
`media/hybrid.py` reads TFM's log in cycles of five frames and calls a stretch video when most frames stay combed, or when
hardly any match changes for a while. It is what decides the treatment today. On the masters looked at it misses most short
effects shots and calls some nearly still film shots video.

## Decision
1. **`media/rhythm.py` judges whole shots from the fields themselves.** In 120 blocks of the picture: how much a field differs from
   the one two later (film repeats one in five), and how combed two neighbors are (every other pair at 30 pictures a second).
   A shot's fields are counted together, so single bad ones do not matter.
2. **The still parts count too.** A repeated field repeats the film's grain, so a field over film differs less from it even where
   nothing moves. This tells credits laid over film from effects shots, and settles most still shots.
3. **Verdicts:** film, 30p, 60i, "video over film" (an effect laid over a film picture), still, unclear. Fades and flashes are not
   listed. Neighboring stretches of one kind are listed as one.
4. **It runs inside the TFM pass** of "Find the film frames" (about 1 ms a frame, no second reading of the master) and writes
   `reports/film-video.json`. If it fails, the report says why and the step goes on. TFM's log is the same with and without it.
5. **It changes no picture.** The final review lists its scenes under "Video-shot scenes" with pictures, beside what the app does
   today. Whether it may choose the treatment is the owner's decision (project doc `PLAN-REDRAWN-FRAMES`, step 3c).

## Measured (2026-12-28, the owner's masters, against the stretches DS9: Redefined marked by hand)

| Episode | Measured | Their 30p and 60p shots | Found, both edges to the frame | The app today | Called video wrongly |
|---|---|---|---|---|---|
| S03E04 | all of it | 5 | 5 | 2, half of each | none (the app: two pieces of a film shot) |
| S01E12 | about 7 minutes in 6 pieces | 4 | 4 | none | none |
| S01E05 | 4 minutes in 6 pieces | 4 at 30p | 4 | none | none |

The logos before the program are also called video, rightly, and are outside the episode. S01E05's end credits are found; two other
stretches they mark 60p there are called film.

## Limits
- The limits were set on the uploader's stacks and S03E04. Season 1 is where they were tried without being changed.
- Of 39 marked shots on the uploader's stacks, 29 are found. Most of the others measure as film: an effect small or short within
  a film shot.
- A quick cut in a fast-moving scene can be missed; the two shots then share one verdict.
- The measurement (about 115 MB an episode) is kept in the probe folder so that limits can be tried again without the master.

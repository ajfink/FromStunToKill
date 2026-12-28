# ADR 0047: A frame that cannot be recovered is redrawn by RIFE

Status: accepted (2026-12-28, CP328; owner: "For situations where we're unable to repair or reconstruct a frame, I agree with them
that a single interpolated frame makes the most sense instead of holding an existing frame longer", "Earlier versions of the app
had this - it's time to re-introduce"). Extends ADR 0004, which removed RIFE. ADR 0046 is kept for the upscale (project doc
`SPEC-UPSCALE-IN-THE-APP`).

## Before
- "Interpolate" in Frame fixes used MVTools. Nothing was redrawn without a person asking. A picture that no capture has stayed
  black, with a warning.
- That warning was also given for black frames of the program: S03E17's frame 53179, after a white flash.

## Measured (2026-12-27)
205 real frames of S03E17, hidden, redrawn from the frames either side and compared with the real one:

| Error (lower is better) | Little motion | Medium | Most motion | Grain kept, most motion |
|---|---|---|---|---|
| Frame before, held | 1.06 | 2.53 | 7.18 | 1.00 |
| MVTools | 0.90 | 1.34 | 2.83 | 0.87 |
| RIFE 4.25 | 0.92 | 1.26 | 2.43 | 0.94 |

Of the 137 frames with real motion RIFE was clearly closer in 40, MVTools in 1. MVTools' failures are plain to see (a turning face
comes out scrambled, a passer-by twice).

## Decision
1. **RIFE 4.25 redraws frames** (`media/rife.py`): for "Redraw" in Frame fixes and its preview, and for item 3. It runs on the
   processor through `ncnn`, a pip package, about half a second a frame. The model (11 MB, MIT) ships in the app. No graphics card
   and nothing to set up. RIFE's own programs are not used: their one special layer is written with ncnn's own.
2. **Where RIFE cannot run, MVTools does it**, as before, and the step and the report say so. No episode is held up by it.
3. **A picture that no capture has is redrawn without asking** (`stages/missingpictures.py`), and the report lists it as an automatic
   fix. Orc's record decides which pictures are missing, never how a frame looks. Not filled, and said: more than two finished
   frames in a row, a hole at a cut, a hole with no good frame on one side. A person's own fix for those frames wins.
4. **A black frame is not called missing** when several captures together have every picture of the disc. With one capture it still
   is: its player may have shown black.
5. The stretches shot on video keep their two treatments (nearest, MVTools). RIFE there needs its own test (project doc
   `PLAN-REDRAWN-FRAMES`, steps 3 to 5).

## Consequences
- **It will rarely act.** In the records of the 14 episodes looked at (S01 to S04, nine of them stacked) no picture was missing from
  every capture. The frames DS9: Redefined redraws by hand show no damage in our files at the six places looked at.
- Every computer's environment is updated once (`ncnn`, about 10 MB).
- The same picture on every computer up to rounding: half precision is off.

## Later
- CP330: the pictures of every replaced frame, before and after, are kept beside the reports and shown in the final review, tab
  "Redrawn frames" (`stages/redrawnpictures.py`, `ui/redrawn.py`).

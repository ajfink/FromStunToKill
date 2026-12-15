# ADR 0025: The chroma cleanup is MVTools Degrain2 on the finished film frames, on for every episode

Status: accepted (2026-12-15, CP223; owner: "Proceed")

## Context
Since CP62 the finishing script could apply a chroma-only temporal filter in static areas (a 3-frame average of
Cb/Cr where luma barely changes, strength 0.5, limit 2 codes), switched on by a measured trigger (Cb/Cr residual
std above 2.5 codes). The trigger was never calibrated; on real episodes the colour noise sits at 1.2–1.8, so it
never fired.

The chroma test (`tools/chroma_test`, CP206–CP222; project doc FINDING-CHROMA-CLEANUP-TEST) compared candidates on
118 stretches of five episodes: S01E01, S01E02 and S01E03 (stacks, with their DVDs) and S04E03 and S04E04 (single
captures, no DVD):
- MVTools' motion-compensated Degrain2 on the chroma planes took about 39% of the colour noise and 54–63% of the
  still-area colour flicker away on every episode, stacked or single. Colour/luma edge agreement in motion rose, and
  the colour error against the DVD moved by at most ±0.1% per episode. The one stretch where it rose by about 1%
  was scrolling end credits, with no visible difference.
- Bifrost (derainbow) changed nothing: none of the five has measurable LaserDisc rainbow.
- The static-area filter did about a third as much and raised the cross-colour excess.
- No threshold separated stretches where the cleanup helped from where it did not, and the planned edge-agreement
  guard did not predict where the DVD error rose.

The test applied Degrain2 to the master's same-parity fields before IVTC. The chain's TFM and TDecimate both use
chroma in their decisions (`chroma=1`), so cleaning there would change matches and dropped frames that the cadence
review approved; TFM's `clip2` (decide on one clip, output another) is ignored by the VapourSynth TIVTC build
(output identical with and without it, 2026-12-15). `tools/chroma_test/placement.py` therefore rebuilt the film
frames from the cleaned fields with TFM's own recorded matches (`TFMMatch`, `TFMField`; checked bit-for-bit
against TFM's frames) and TDecimate's own drops (`FstkN` tags), and compared that with Degrain2 on the finished
film frames, on 72 stretches (S01E01, S01E02 with DVD; S04E03 without). Degrain2 on the film frames did as well or
better on every measure (S01E01: colour noise −44% against −39%, flicker −60% against −57%, DVD error unchanged).

## Decision
- The finishing script's chroma step is MVTools Degrain2 on Cb/Cr of the finished film frames
  (`fstk.media.finish.CHROMA_CLEANUP`: blksize 16, overlap 8, truemotion, thsad 400, thsadc 300, two frames each
  way), luma taken back from the frames as they were. It stays where the old filter was: after dropout
  concealment, before the crop. Nothing upstream changes: every match, drop, repair and probe is as before.
- The mode stays `auto` / `on` / `off` (`video-quality`'s `chroma_denoise` parameter). `auto` and `on` both clean
  every episode; `off` leaves chroma as it is. There is no trigger.
- The quality stage measures colour noise (Cb/Cr std in luma-flat areas) and still-area colour flicker on the
  same quiet frames of the chain and of the finished script, records them in the report
  (`chroma_decision.effect`) and shows them in the episode report; it says so when the cleanup took less than 10 %
  of the colour noise away. The luma proof (bit-identical outside concealed rectangles) is unchanged.
- `quality.chroma_denoise` records `mvtools-degrain2 thsadc 300` or `off`.
- MVTools is already required (QTGMC uses it), so no new tool.

## Consequences
- Episodes finished before CP223 keep their finishing scripts until `video-quality` runs again (a new delivery that
  re-runs it, or a re-encode from the step).
- Reports from before CP223 still read: the episode report shows their trigger-based line as before.
- Revisit if an episode with obvious rainbows (fine stripes, grilles, small text) turns up: `tools/chroma_test`
  measures it in an hour.

# Historical patch package — findings 0001 and 0002 (2026-11-21)

**Do not apply this patch.** It is retained only as a record of the investigation and proposed
changes to the frozen source tree. That tree is read-only; the current application already contains
the relevant audio-origin and trim behavior. The old application instructions and validation notes
are historical, not a request for further action.

The original patch and staged files are preserved alongside this note. See the current
implementations in `../../../../src/fstk/media/audio_origin.py` and
`../../../../src/fstk/media/cadence_map.py`, and the decision records in
`../../../../docs/findings/0001-audio-window-reference-bias.md` and
`../../../../docs/findings/0002-avisynth-negative-trim.md`.

At the time, the patch was checked against an unmodified copy of the source tree. The audio-rate
change was covered by tests; the Windows script change was inspected but not run on Windows.

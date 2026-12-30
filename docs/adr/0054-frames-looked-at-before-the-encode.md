# ADR 0054: Frames are looked at before the encode, and again after they were made again

Status: accepted (2026-12-29, CP343; owner: "With human review enabled, the user should be able to review and choose to regenerate
frames as soon as the data to make that decision is available", and "once a user chooses to regenerate frames, the user should be able
to review and approve those, too")

## Decision
1. "Finish the picture" (`video-quality`) ends in a review of its own, `flagged-frames`, when frames look damaged or when frames were made
   again as a person asked. No such frame: no review.
2. It follows the settings that are there: "Carry on while a review waits" on, the run goes on with the encode and the look is open
   meanwhile; off, the run waits before the encode. "Skip human reviews": nothing waits, and the frames are looked at in the final review.
3. The window is the final review's own, without playback and sync. Before the encode there is no file, so its frames are read from the
   script the encode reads (`quality.look.ScriptFrames`).
4. Frames chosen to be made again turn this result down. The work starts again at `frame-fixes` in the same job (`Stage.redo_from`), an
   encode under way stops, and only the changed frames are measured again (ADR 0049).
5. Then the look opens again on what was made: captured and new side by side at the marked spot. Keep it, go back, or try another way.
6. What was said is kept in the manifest (`quality.frame_review`): frames left as they are, fixes accepted, spots. It is not asked
   again while the master and the trims are the same. Every frame that looks damaged is listed, the plainest first (up to 200), not
   24 at least 2 s apart: a frame hidden behind its neighbor came up when the neighbor was fixed, and looked like the same one.
7. A fix that cannot be made (a frame beside a shot change) no longer stops the others: the frame stays as captured and comes back with
   the reason. The step used to block, which in the same job would have left no window to choose again in.
8. Approving the finished file accepts the picture as well; the look closes with it.

## Also
- `Stage.review_evidence`: a decision is bound to the report and the script, not to the lossless picture of tens of GB beside them.
- `Stage.helps_review_of`: the episode report runs while the final review waits, because that review shows it. What comes after the report
  still waits for the approval.
- A step that finished before its stage had a review needs none to be taken over.
- A delivery takes over what remake jobs made since (`REMAKE_KINDS`).

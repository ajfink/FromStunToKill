# ADR 0031: Human reviews can be skipped

Status: accepted (2026-12-24, CP303; owner: "add a setting to skip human review at all stages … off by default and come
with a warning … Errors, failures, blocks, etc. should/would still stop runs … The final "Check the file" review should
be available for a user to see even with this setting enabled")

## Decision
1. Settings › Processing › "Skip human reviews, so runs finish on their own" (`skip_reviews`, off by default). Turning it on
   shows a warning that a whole run can be wasted, and has to be confirmed.
2. A step that would wait for a review goes on with its result. The step records `review_skipped`; that stays valid when
   the setting is turned off again and when a new run takes the step over. A result the person has rejected still waits.
3. Failed steps, failed gates (a step that calls its own result unusable) and failed checks of the finished file stop the
   run as before.
   So does a DVD 5.1 that failed its own check against the LD's sound (CP324): the check of the finished file accepts it
   only with a person's approval, so going on ends in a certain failure, after the encode.
4. Where the person would choose, the app takes what loses nothing: the whole program when no start is found (at a side
   change only black is cut), the suggested episode starts, the recommended picture, both sounds as separate tracks. The
   record names the app as who chose; a later choice by the person wins. NTSC or PAL of raw captures is still asked.
5. The sync check of the finished file stays open under Reviews (`PendingReview.after`). Until it is approved the episode
   reads "finished, not checked by you", and nothing is cleaned up or offered for clearing.

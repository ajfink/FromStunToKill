# ADR 0034: The run goes on while a review waits

Status: accepted (2026-12-24, CP305; owner: "S5. Proceed")

## Decision
1. When a step asks for a review, the run works on with the step's own result. The review stays listed, as "look when you
   can". Setting: Settings › Processing › "Carry on while a review waits", on by default.
2. Rejected: the steps working from that result are stopped, that step and everything made from it are done again, and
   the new result waits for the person. Approved: nothing is done again.
3. The check of the finished file always waits, and can be approved only when the earlier reviews are decided.
4. It still waits where a person has to choose something (where the program starts, NTSC or PAL), where a result was
   rejected before, and at the sound timing (`dvd-retime`), whose approval the final check reads.
5. Separate from "Skip human reviews" (ADR 0031): there, nobody looks; here, somebody still does, later.

## Cost
A rejected result costs the computer time spent after it. In the logs of 11-24 December "Match LaserDisc to DVD" stopped
for a review 20 times, for 2.2 hours on average, and no result was rejected.

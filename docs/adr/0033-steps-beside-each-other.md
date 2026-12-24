# ADR 0033: Light steps run beside a heavy one

Status: accepted (2026-12-24, CP305; owner: "S1. Proceed", "S2. Proceed", "S8. Proceed" on `claude/DEEP-ANALYSIS-3.md`)

## Decision
1. One heavy job at a time stays the rule for combining, the picture and the encode (`HEAVY`).
2. Preparing captures (`stack-reference`, `efm-decode`, and the work of ADR 0032) has a slot of its own (`PREPARING`): one
   episode at a time, beside another episode's heavy step. It is limited by the drive, not the processor.
3. Lining up captures waits while another episode is being combined from the same drive (`COMBINING`), because both read
   it end to end. Combining never waits for it.
4. The sound decode runs two captures at a time, not four, while a heavy step is running.
5. The sound steps after the match (`dvd-ld-audio`, `dvd-retime`, `audio-quality`, `dvd-free-audio`, `stretch-preview`)
   need no slot: they run beside the same episode's picture.
6. The encode's decode check also collects the sampled pictures the comparison needs, so the finished stream is decoded
   once instead of twice. If anything about that is unusual, the comparison reads them itself, as before.
7. The time left is worked out from what runs beside what, not as the sum of every step. A stage that has always taken
   less than a second counts with that time instead of falling back to a guess of minutes.

## Not changed
What each step makes. Only when it starts.

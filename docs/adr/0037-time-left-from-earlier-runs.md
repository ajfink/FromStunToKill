# ADR 0037: The time left comes from how a step went before

Status: accepted (2026-12-24, CP307; owner: "Yes" to T2-T4 of `claude/DEEP-ANALYSIS-3.md`)

## Decision
1. A finished run of a step is remembered on that computer (`timings.json`, the last nine): its length, how many captures it
   worked on, and what share of its time had passed at each twentieth of its bar (`workflow/learned.py`).
2. The time left is worked out in one of three ways: at the bar's word, by the usual length, or with the bar read as it moved
   before. From three runs on, the runs decide which: each is predicted from the others and the closest way wins, for each
   step by itself.
3. Three steps start with a shape shipped with the app (repair and check sound, finish the picture, encode), the middle of 23
   to 28 runs, until the computer has three runs of its own.
4. Lining up, decoding the sound and combining are compared per capture. With the download still to do, one capture is
   counted for the first two: the others are prepared during it.
5. A download's time left goes by the last hour, not the last minute, and is shown as a range (0.8 to 1.4 times), where the
   true time lay for half of the estimates. The speed shown still follows the last minute.
6. Times left are shown no finer than they are known: to five minutes from an hour on, to the minute from ten minutes on.

## Measured
164 runs from the logs of four computers, 11-24 December, replayed in order; each run was predicted only from earlier runs of
the same computer, and the shipped shapes from the other computers. Median error, before and after: encode 20 → 4 %, finish the
picture 29 → 24, find the film frames 136 → 29, repair and check sound 78 → 17, combine 6 → 2, previews 33 → 4, moving the DVD
sound 43 → 28. Line up the captures 254 → 188 with the old bar and no capture counts in those logs; both changed since (CP306,
point 4), so its real figure is not known yet.

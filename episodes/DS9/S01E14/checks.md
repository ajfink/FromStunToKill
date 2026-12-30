# DS9:S01E14 The Storyteller - delivery QC

- deliverable: `Deep Space 9 - S01E14 - The Storyteller - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=13; single black frames=0 |
| frame count | PASS | 65339 == manifest video.frames |
| absolute A/V | PASS | constant -3.3 ms, slope +2.3 ppm, rms 7.5 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s) |
| between-track sync | PASS | lag +5.5 ms + -0.3 ±0.2 ppm·t, rms 0.3 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2725.204000s, 29216806553 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | f7afbb2acaaef4fae867c5f0c6c84691 (encode match) |
| LD audio hash | PASS | b342c4f132ba9fd0aceb6251c51c44c3 (source match) |
| DVD 5.1 hash | PASS | out=ba1cd510e77073c5c4e82c77964b1e38 src=ba1cd510e77073c5c4e82c77964b1e38 manifest=ba1cd510e77073c5c4e82c77964b1e38 |
| compatibility audio hash | PASS | out=edbe920472ca4b2ba288f57b9e206e9f src=edbe920472ca4b2ba288f57b9e206e9f |
| 5.1 compatibility audio hash | PASS | out=feb2b4f0da613b16a0b94cca94e4c3c3 src=feb2b4f0da613b16a0b94cca94e4c3c3 |
| SRT hash | PASS | out=91660fc64c04b4e1829a846e6e91203f src=91660fc64c04b4e1829a846e6e91203f manifest=91660fc64c04b4e1829a846e6e91203f |
| subtitle timeline | PASS | 866 cues, monotonic=True, sequential=True, 1.016..2673.468s |
| retime output gaps | PASS | 5 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**15 pass, 0 warn, 0 skip, 0 fail/unverified**

## Standing warnings

- validate artifacts, not exit codes: Orc refresh, blackdetect and curl have all returned non-zero while reporting success - check the produced report/log/frame count
- reference DVDs have non-monotonic PTS: never seek them with -ss; decode sequentially and index with showinfo
- ffmpeg select expressions: keep each expression to <=32 terms or extraction silently mis-selects
- never make A/B copies as hardlinks then overwrite them in place (writes through the inode)
- respect the machine profile's resource limits; never run two downloaders for one item
- measure every episode: never copy another episode's AudioSkip, DELTA, rate or trim
- DVD-free deliveries can verify the capture-origin/duration model and exact audio/video endpoint, but cannot claim an external absolute A/V cross-correlation
- retime output gaps below the verifier's position-resolution limit remain WARN/LIMIT, not a confident PASS
- if input-seek audio is truncated while output-seek control succeeds, remux Matroska with -max_interleave_delta 0; this prevents audio-less clusters caused by the default 10 s interleave flush

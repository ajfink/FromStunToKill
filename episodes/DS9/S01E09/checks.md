# DS9:S01E09 The Passenger - delivery QC

- deliverable: `Deep Space 9 - S01E09 - The Passenger - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=20; single black frames=0; 4 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [4137, 4163, 4169, 4183]; 2 black frame(s) of the program not counted (the captures together have every picture of the disc): [101, 29004] |
| frame count | PASS | 65091 == manifest video.frames |
| absolute A/V | PASS | constant +0.6 ms, slope -0.7 ppm, rms 10.3 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 15 DVD alignment break(s) |
| between-track sync | PASS | lag +5.3 ms + -0.0 ±0.1 ppm·t, rms 0.2 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2714.860000s, 28099165235 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | f297e889041b7ee8c2b5a400ddc0d679 (encode match) |
| LD audio hash | PASS | 9c455f5b61271b1b064c5b90277e991f (source match) |
| DVD 5.1 hash | PASS | out=2ac162df146170a54f56297f4424cc65 src=2ac162df146170a54f56297f4424cc65 |
| compatibility audio hash | PASS | out=2c2e6785f014a6b9954746dd047e15fb src=2c2e6785f014a6b9954746dd047e15fb |
| 5.1 compatibility audio hash | PASS | out=7bab21b8a9e58b1e6b156e7e39a9b18a src=7bab21b8a9e58b1e6b156e7e39a9b18a |
| SRT hash | PASS | out=982cdae5fac96a7a5dc6598f9fcd6269 src=982cdae5fac96a7a5dc6598f9fcd6269 |
| subtitle timeline | PASS | 906 cues, monotonic=True, sequential=True, 4.215..2673.368s |
| retime output gaps | PASS | 6 inserted gaps independently matched output silence |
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

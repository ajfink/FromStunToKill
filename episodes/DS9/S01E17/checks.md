# DS9:S01E17 The Forsaken - delivery QC

- deliverable: `Deep Space 9 - S01E17 - The Forsaken - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=11; single black frames=0; 1 more in the last 3 s (end of the program, not counted: frame [65153]); 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [7458] |
| frame count | PASS | 65154 == manifest video.frames |
| absolute A/V | PASS | constant -3.4 ms, slope +1.2 ppm, rms 1.0 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 10 DVD alignment break(s) |
| between-track sync | PASS | lag +4.8 ms + +0.2 ±0.2 ppm·t, rms 0.4 ms over 6 windows away from 8 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2717.488000s, 29645791575 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | e6fe031e0f26b7019f8c75dbe310798d (encode match) |
| LD audio hash | PASS | 5d2e3fd465660f655b9c5244a8e823ca (source match) |
| DVD 5.1 hash | PASS | out=20c87c4465abb1871a3be6266ac43146 src=20c87c4465abb1871a3be6266ac43146 |
| compatibility audio hash | PASS | out=13729b8605251fe68f436694aaa61b03 src=13729b8605251fe68f436694aaa61b03 |
| 5.1 compatibility audio hash | PASS | out=e9a7b5dfcf5341e3ad113aef4af4dcde src=e9a7b5dfcf5341e3ad113aef4af4dcde |
| SRT hash | PASS | out=312a492ce52350c611cd1504d1ca1c08 src=312a492ce52350c611cd1504d1ca1c08 |
| subtitle timeline | PASS | 938 cues, monotonic=True, sequential=True, 0.954..2650.937s |
| retime output gaps | PASS | 7 inserted gaps independently matched output silence |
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

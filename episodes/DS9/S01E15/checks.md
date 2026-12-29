# DS9:S01E15 Progress - delivery QC

- deliverable: `Deep Space 9 - S01E15 - Progress - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=14; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [20207]; 2 black frame(s) of the program not counted (the captures together have every picture of the disc): [57707, 65218] |
| frame count | PASS | 65320 == manifest video.frames |
| absolute A/V | PASS | constant -22.0 ms, slope +13.3 ppm, rms 21.5 ms over 10 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 40 DVD alignment break(s) |
| between-track sync | PASS | lag +5.0 ms + -0.1 ±0.2 ppm·t, rms 0.3 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 750x480 23.976, 4 audio (LD default), 1 subtitle, 2724.411000s, 30302059450 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 175ae2432347846f8b9d5771ea61fa78 (encode match) |
| LD audio hash | PASS | 4d4542fb603339f55f049edfc9949e8e (source match) |
| DVD 5.1 hash | PASS | out=3744531a734cd02ccdbbac6ed6603eac src=3744531a734cd02ccdbbac6ed6603eac |
| compatibility audio hash | PASS | out=b6d231ce847b7b89d48cd3afe3c5f97c src=b6d231ce847b7b89d48cd3afe3c5f97c |
| 5.1 compatibility audio hash | PASS | out=7781e6d3e7668af7ad7144fea757389c src=7781e6d3e7668af7ad7144fea757389c |
| SRT hash | PASS | out=7374036ee54b7328f97f35193b31c072 src=7374036ee54b7328f97f35193b31c072 |
| subtitle timeline | PASS | 826 cues, monotonic=True, sequential=True, 7.488..2672.475s |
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

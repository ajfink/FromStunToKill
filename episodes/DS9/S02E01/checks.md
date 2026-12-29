# DS9:S02E01 The Homecoming-JP - delivery QC

- deliverable: `Deep Space 9 - S02E01 - The Homecoming-JP - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=15; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [27967] |
| frame count | PASS | 65234 == manifest video.frames |
| absolute A/V | PASS | constant -3.0 ms, slope +1.0 ppm, rms 8.1 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 7 DVD alignment break(s) |
| between-track sync | PASS | lag +4.8 ms + +1.1 ±0.5 ppm·t, rms 0.9 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 746x480 23.976, 4 audio (LD default), 1 subtitle, 2720.844000s, 5554552342 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 625f6f7242cd904b77b8819c527bec34 (encode match) |
| LD audio hash | PASS | d163d3eda319f6fb2462ed629c60f961 (source match) |
| DVD 5.1 hash | PASS | out=442a1673c63645772f16bb04c2e9c1b0 src=442a1673c63645772f16bb04c2e9c1b0 |
| compatibility audio hash | PASS | out=c5254d13dc79d393d316568a65aed2da src=c5254d13dc79d393d316568a65aed2da |
| 5.1 compatibility audio hash | PASS | out=fd3b0a998821f161e28291d0a258b7d0 src=fd3b0a998821f161e28291d0a258b7d0 |
| SRT hash | PASS | out=78f6575ebcdee401d04b5a6bf9b38b56 src=78f6575ebcdee401d04b5a6bf9b38b56 |
| subtitle timeline | PASS | 901 cues, monotonic=True, sequential=True, 3.242..2670.297s |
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

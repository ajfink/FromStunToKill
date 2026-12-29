# DS9:S02E11 Rivals - delivery QC

- deliverable: `Deep Space 9 - S02E11 - Rivals - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=10; single black frames=0; 1 more in the last 3 s (end of the program, not counted: frame [65117]) |
| frame count | PASS | 65118 == manifest video.frames |
| absolute A/V | PASS | constant -3.1 ms, slope +0.8 ppm, rms 3.6 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s) |
| between-track sync | PASS | lag +13.3 ms + -14.6 ±10.4 ppm·t, rms 29.7 ms over 13 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected); measured again with more windows because the first fit was marginal; MARGINAL: 15.4 ppm of headroom |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2715.986000s, 29320939120 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | ab85e67aecb8cfeb9c93c0364f0a6209 (encode match) |
| LD audio hash | PASS | 3f8b9d342f4d6c783bc95cb0b6158f5f (source match) |
| DVD 5.1 hash | PASS | out=3114b05e8b647dbd5d37ab313eb9b6d0 src=3114b05e8b647dbd5d37ab313eb9b6d0 |
| compatibility audio hash | PASS | out=52f61d45a907800a8f28e360b61eaa9a src=52f61d45a907800a8f28e360b61eaa9a |
| 5.1 compatibility audio hash | PASS | out=89917e90a7e847b29fa4977dc71cbdcc src=89917e90a7e847b29fa4977dc71cbdcc |
| SRT hash | PASS | out=9969087b8f00f2bc17a04a57bb0d981b src=9969087b8f00f2bc17a04a57bb0d981b |
| subtitle timeline | PASS | 899 cues, monotonic=True, sequential=True, 5.879..2665.997s |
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

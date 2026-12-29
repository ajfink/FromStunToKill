# DS9:S03E17 Visionary - delivery QC

- deliverable: `Deep Space 9 - S03E17 - Visionary - LD-r3.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | WARN | single black frame(s) at [53179]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=13; single black frames=1; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [47130] |
| frame count | PASS | 65337 == manifest video.frames |
| absolute A/V | PASS | constant -9.1 ms, slope +6.2 ppm, rms 8.0 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 12 DVD alignment break(s) |
| between-track sync | PASS | lag +5.2 ms + +0.0 ±0.1 ppm·t, rms 0.1 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 744x480 23.976, 3 audio (LD default), 1 subtitle, 2725.120000s, 5845128064 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 251a772b6e3acd4ae897b79b00ae4c4a (encode match) |
| LD audio hash | PASS | f063e03733fa4a07034a41825dae8e0d (source match) |
| DVD 5.1 hash | PASS | out=9e13bad36ab13eef27814d5bfe70f436 src=9e13bad36ab13eef27814d5bfe70f436 |
| compatibility audio hash | PASS | out=ce9cab5c08bc2defe686c0d794accc0e src=ce9cab5c08bc2defe686c0d794accc0e |
| SRT hash | PASS | out=68ed1607fea4fcb24f836968a34c795e src=68ed1607fea4fcb24f836968a34c795e |
| subtitle timeline | PASS | 983 cues, monotonic=True, sequential=True, 3.577..2670.566s |
| retime output gaps | PASS | 5 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**13 pass, 1 warn, 0 skip, 0 fail/unverified**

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

# DS9:S01E12 Vortex - delivery QC

- deliverable: `Deep Space 9 - S01E12 - Vortex - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=26; single black frames=0; 1 more in the last 3 s (end of the program, not counted: frame [65302]); 3 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [18187, 46596, 46601]; 2 black frame(s) of the program not counted (the captures together have every picture of the disc): [51785, 63950] |
| frame count | PASS | 65303 == manifest video.frames |
| absolute A/V | PASS | constant -9.3 ms, slope +2.5 ppm, rms 15.9 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 10 DVD alignment break(s) |
| between-track sync | PASS | lag +4.3 ms + +1.3 ±0.4 ppm·t, rms 0.8 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 748x480 23.976, 4 audio (LD default), 1 subtitle, 2723.702000s, 28933096527 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 30911276a2de62e889d676dfdd3b0038 (encode match) |
| LD audio hash | PASS | b03815cece0c5c7c64c2a1de92e98c2e (source match) |
| DVD 5.1 hash | PASS | out=7002bd2ec4c89f71e05fbd881e403b38 src=7002bd2ec4c89f71e05fbd881e403b38 |
| compatibility audio hash | PASS | out=ec81186e51a479aefeb4449eb217ca51 src=ec81186e51a479aefeb4449eb217ca51 |
| 5.1 compatibility audio hash | PASS | out=224a647507c3bdef59fa81574384538e src=224a647507c3bdef59fa81574384538e |
| SRT hash | PASS | out=fa15d6729665de12eeda4beae175c400 src=fa15d6729665de12eeda4beae175c400 |
| subtitle timeline | PASS | 791 cues, monotonic=True, sequential=True, 8.216..2672.801s |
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

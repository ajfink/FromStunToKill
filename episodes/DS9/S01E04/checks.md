# DS9:S01E04 A Man Alone - delivery QC

- deliverable: `Deep Space 9 - S01E04 - A Man Alone - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | WARN | single black frame(s) at [65175]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=12; single black frames=1; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [33902] |
| frame count | PASS | 65282 == manifest video.frames |
| absolute A/V | WARN | constant +10.1 ms, slope -7.0 ppm, rms 6.0 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 16 DVD alignment break(s); 1 window(s) not checked: the DVD alignment line is wrong at LD 44:12–45:29 (it drifts faster than two discs can differ), so it is no reference for sync there |
| between-track sync | PASS | lag +7.2 ms + -0.8 ±0.7 ppm·t, rms 1.5 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 748x478 23.976, 3 audio (LD default), 1 subtitle, 2722.826000s, 28473240771 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | b1bd7c2eef4ea33932052dceccd5d1a4 (encode match) |
| LD audio hash | PASS | e8e4c9fd9c9b96e2d7f3dc24bd7dfe62 (source match) |
| DVD 5.1 hash | PASS | out=e81bf2b0410c0aeefa411cc58d39d1dc src=e81bf2b0410c0aeefa411cc58d39d1dc |
| compatibility audio hash | PASS | out=4949df6de648d218758ee58938695238 src=4949df6de648d218758ee58938695238 |
| SRT hash | PASS | out=03192babaddd52b4db340cf9571ef77d src=03192babaddd52b4db340cf9571ef77d |
| subtitle timeline | PASS | 867 cues, monotonic=True, sequential=True, 8.527..2680.265s |
| retime output gaps | PASS | 5 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**12 pass, 2 warn, 0 skip, 0 fail/unverified**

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

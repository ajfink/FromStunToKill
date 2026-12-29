# DS9:S01E13 Battle Lines - delivery QC

- deliverable: `Deep Space 9 - S01E13 - Battle Lines - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=24; single black frames=0; 1 more in the last 3 s (end of the program, not counted: frame [65300]); 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [9978]; 2 black frame(s) of the program not counted (the captures together have every picture of the disc): [45730, 46849] |
| frame count | PASS | 65301 == manifest video.frames |
| absolute A/V | PASS | constant -8.1 ms, slope +0.9 ppm, rms 10.8 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 12 DVD alignment break(s) |
| between-track sync | PASS | lag +5.8 ms + +0.2 ±0.7 ppm·t, rms 1.3 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2723.619000s, 29397808228 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 20070866aecd02cf7fe2234d932dc2b4 (encode match) |
| LD audio hash | PASS | 01cd806890a4bf9460d57ca18ea20d3e (source match) |
| DVD 5.1 hash | PASS | out=aa844213257a06942aa74253400bc61d src=aa844213257a06942aa74253400bc61d |
| compatibility audio hash | PASS | out=e7d3fac80a2906c6e1cf3e4e1135dc1e src=e7d3fac80a2906c6e1cf3e4e1135dc1e |
| 5.1 compatibility audio hash | PASS | out=614cdaab1f654791a49de92c6495e647 src=614cdaab1f654791a49de92c6495e647 |
| SRT hash | PASS | out=7bdea792eaccc4924ad6534f382a314c src=7bdea792eaccc4924ad6534f382a314c |
| subtitle timeline | PASS | 795 cues, monotonic=True, sequential=True, 1.105..2669.568s |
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

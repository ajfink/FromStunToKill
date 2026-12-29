# DS9:S03E04 Equilibrium - delivery QC

- deliverable: `Deep Space 9 - S03E04 - Equilibrium - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=13; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [20361] |
| frame count | PASS | 65304 == manifest video.frames |
| absolute A/V | PASS | constant +2.2 ms, slope -11.1 ppm, rms 13.8 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 17 DVD alignment break(s) |
| between-track sync | PASS | lag +5.3 ms + -0.1 ±0.2 ppm·t, rms 0.5 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 748x480 23.976, 4 audio (LD default), 1 subtitle, 2723.744000s, 28938136230 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | c9c8bc75375940cf2442b8088969c679 (encode match) |
| LD audio hash | PASS | 9066aed5a9488fb44bb69353fd761ad9 (source match) |
| DVD 5.1 hash | PASS | out=10cc73619e69e72b8e1708c4be4dd8f9 src=10cc73619e69e72b8e1708c4be4dd8f9 |
| compatibility audio hash | PASS | out=02d27a2f5d94f60ad61ded8fea4dba01 src=02d27a2f5d94f60ad61ded8fea4dba01 |
| 5.1 compatibility audio hash | PASS | out=c6cc470bac8c5a4b71b64b44861b9ed1 src=c6cc470bac8c5a4b71b64b44861b9ed1 |
| SRT hash | PASS | out=42e660ab06537eaaad0e6aeb1759c095 src=42e660ab06537eaaad0e6aeb1759c095 |
| subtitle timeline | PASS | 798 cues, monotonic=True, sequential=True, 4.683..2672.691s |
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

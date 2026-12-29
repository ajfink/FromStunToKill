# DS9:S01E08 Dax - delivery QC

- deliverable: `Deep Space 9 - S01E08 - Dax - LD-r3.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=17; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [2350] |
| frame count | PASS | 65174 == manifest video.frames |
| absolute A/V | PASS | constant -5.7 ms, slope +4.2 ppm, rms 13.8 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 10 DVD alignment break(s) |
| between-track sync | PASS | lag +5.1 ms + -0.0 ±0.1 ppm·t, rms 0.2 ms over 6 windows away from 7 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 744x480 23.976, 4 audio (LD default), 1 subtitle, 2718.321000s, 27253170810 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | f316e53c8455351561b0075be3561594 (encode match) |
| LD audio hash | PASS | ec0e817c01de23895d46d859859a6546 (source match) |
| DVD 5.1 hash | PASS | out=4109c217c6d660997ba319a23cbccf8b src=4109c217c6d660997ba319a23cbccf8b |
| compatibility audio hash | PASS | out=b45f6817fcba4b9719816ba20f844be5 src=b45f6817fcba4b9719816ba20f844be5 |
| 5.1 compatibility audio hash | PASS | out=1103498b4bf5ae0f1dcc31525e98712c src=1103498b4bf5ae0f1dcc31525e98712c |
| SRT hash | PASS | out=3deb943f320eea9c16e848c0ea76b7bd src=3deb943f320eea9c16e848c0ea76b7bd |
| subtitle timeline | PASS | 823 cues, monotonic=True, sequential=True, 1.360..2675.205s |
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

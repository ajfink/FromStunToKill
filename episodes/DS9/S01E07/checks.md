# DS9:S01E07 Q-Less - delivery QC

- deliverable: `Deep Space 9 - S01E07 - Q-Less - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=12; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [3121] |
| frame count | PASS | 65217 == manifest video.frames |
| absolute A/V | PASS | constant +8.0 ms, slope -4.7 ppm, rms 7.0 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 7 DVD alignment break(s) |
| between-track sync | PASS | lag +5.2 ms + -0.1 ±0.2 ppm·t, rms 0.5 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 3 audio (LD default), 1 subtitle, 2720.115000s, 28145181764 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 7543986c42b4aef01564029107b93eed (encode match) |
| LD audio hash | PASS | 1c2709e54db3c6e46cc980a4b8499e02 (source match) |
| DVD 5.1 hash | PASS | out=65c1b2c3e4f9057a6a482e3919c41931 src=65c1b2c3e4f9057a6a482e3919c41931 |
| compatibility audio hash | PASS | out=5a2666289f38843a5d90433e53b7efee src=5a2666289f38843a5d90433e53b7efee |
| SRT hash | PASS | out=74a2122cbf7087a7852226701f7aaf66 src=74a2122cbf7087a7852226701f7aaf66 |
| subtitle timeline | PASS | 931 cues, monotonic=True, sequential=True, 1.596..2679.044s |
| retime output gaps | PASS | 5 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**14 pass, 0 warn, 0 skip, 0 fail/unverified**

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

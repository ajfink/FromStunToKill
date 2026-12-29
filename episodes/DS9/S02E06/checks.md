# DS9:S02E06 Melora - delivery QC

- deliverable: `Deep Space 9 - S02E06 - Melora - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=21; single black frames=0; 2 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [33042, 58551] |
| frame count | PASS | 65329 == manifest video.frames |
| absolute A/V | PASS | constant -3.2 ms, slope +2.0 ppm, rms 3.6 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s) |
| between-track sync | PASS | lag +5.6 ms + -0.1 ±0.3 ppm·t, rms 0.6 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 748x480 23.976, 4 audio (LD default), 1 subtitle, 2724.787000s, 5783424477 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | cc6f85c10e07e9bd5daad6ff2968724d (encode match) |
| LD audio hash | PASS | e7cfb68aa0dfc5d0ce2de5205d879148 (source match) |
| DVD 5.1 hash | PASS | out=45cfb5f1776858f5bdce10b6266b128a src=45cfb5f1776858f5bdce10b6266b128a |
| compatibility audio hash | PASS | out=83de6e54ddcf2cc7386888c4efe27521 src=83de6e54ddcf2cc7386888c4efe27521 |
| 5.1 compatibility audio hash | PASS | out=666f4e9014f834ef47198883b97a01c1 src=666f4e9014f834ef47198883b97a01c1 |
| SRT hash | PASS | out=03f682ba2798c9c09299e751b8e8a8c3 src=03f682ba2798c9c09299e751b8e8a8c3 |
| subtitle timeline | PASS | 864 cues, monotonic=True, sequential=True, 0.980..2673.638s |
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

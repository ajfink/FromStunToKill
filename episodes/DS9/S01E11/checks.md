# DS9:S01E11 The Nagus - delivery QC

- deliverable: `Deep Space 9 - S01E11 - The Nagus - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=12; single black frames=0; 1 black frame(s) of the program not counted (the captures together have every picture of the disc): [65005] |
| frame count | PASS | 65123 == manifest video.frames |
| absolute A/V | PASS | constant +1.3 ms, slope +1.5 ppm, rms 9.8 ms over 9 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 9 DVD alignment break(s) |
| between-track sync | PASS | lag +4.9 ms + +0.2 ±0.0 ppm·t, rms 0.1 ms over 4 windows away from 4 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 744x480 23.976, 4 audio (LD default), 1 subtitle, 2716.195000s, 28978767803 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 98b0530d167780bb8bd3e7d2ae841ec9 (encode match) |
| LD audio hash | PASS | 31f544705b8c00da7c4705df26bce9f2 (source match) |
| DVD 5.1 hash | PASS | out=0c9face5923fb708ff3d503f732d2bb3 src=0c9face5923fb708ff3d503f732d2bb3 |
| compatibility audio hash | PASS | out=8bee47d9728390040e604dc5ce88ff95 src=8bee47d9728390040e604dc5ce88ff95 |
| 5.1 compatibility audio hash | PASS | out=5bf7d92998e8958084c73e37a3415ddb src=5bf7d92998e8958084c73e37a3415ddb |
| SRT hash | PASS | out=533d70df2a58e1d0515b275ed979e0a1 src=533d70df2a58e1d0515b275ed979e0a1 |
| subtitle timeline | PASS | 865 cues, monotonic=True, sequential=True, 36.431..2665.034s |
| retime output gaps | PASS | 4 inserted gaps independently matched output silence |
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

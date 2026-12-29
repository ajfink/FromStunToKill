# DS9:S01E10 Move Along Home - delivery QC

- deliverable: `Deep Space 9 - S01E10 - Move Along Home - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=12; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [24198] |
| frame count | PASS | 65121 == manifest video.frames |
| absolute A/V | PASS | constant +0.7 ms, slope -4.3 ppm, rms 16.3 ms over 9 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 11 DVD alignment break(s) |
| between-track sync | PASS | lag +5.0 ms + -0.0 ±0.2 ppm·t, rms 0.3 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2716.131000s, 28204783946 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 5ec96267fb546938adce69615324a995 (encode match) |
| LD audio hash | PASS | 56e0b9ee617f28865eb4261ada2cc596 (source match) |
| DVD 5.1 hash | PASS | out=781bdbddcd66b9c211a252a3fc3694e6 src=781bdbddcd66b9c211a252a3fc3694e6 |
| compatibility audio hash | PASS | out=65b0894cf627d0be7ba71884bca153cf src=65b0894cf627d0be7ba71884bca153cf |
| 5.1 compatibility audio hash | PASS | out=dbf485d831ca203b8aa9ef2530d90e8e src=dbf485d831ca203b8aa9ef2530d90e8e |
| SRT hash | PASS | out=6633326880f57c3d30a90f4af7242588 src=6633326880f57c3d30a90f4af7242588 |
| subtitle timeline | PASS | 837 cues, monotonic=True, sequential=True, 10.630..2676.447s |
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

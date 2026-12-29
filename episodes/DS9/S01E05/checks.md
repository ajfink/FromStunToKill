# DS9:S01E05 Babel - delivery QC

- deliverable: `Deep Space 9 - S01E05 - Babel - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=14; single black frames=0; 1 black frame(s) of the program not counted (the captures together have every picture of the disc): [65203] |
| frame count | PASS | 65333 == manifest video.frames |
| absolute A/V | WARN | constant -24.6 ms, slope +14.3 ppm, rms 13.8 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 19 DVD alignment break(s); 1 window(s) not judged: at 43:57 (+128 ms) the DVD's sound lag matches the next window's but its picture match moved, so the alignment, not this file, is off there; look at them in the A/V check |
| between-track sync | PASS | lag +5.3 ms + -0.0 ±0.3 ppm·t, rms 0.5 ms over 5 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x478 23.976, 4 audio (LD default), 1 subtitle, 2724.953000s, 28352326061 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | afee3222515948565fde8c1eeab474ef (encode match) |
| LD audio hash | PASS | b5672487e780602bd5bede8b097b2f51 (source match) |
| DVD 5.1 hash | PASS | out=028173b35e4cd90daea6b4ceb995dd29 src=028173b35e4cd90daea6b4ceb995dd29 |
| compatibility audio hash | PASS | out=932a3253c1cdc08d993fc7a82ffa620f src=932a3253c1cdc08d993fc7a82ffa620f |
| 5.1 compatibility audio hash | PASS | out=a1b0913f070bb759466359eb58b38a7c src=a1b0913f070bb759466359eb58b38a7c |
| SRT hash | PASS | out=267a9c8b2d1b925dead635034dda549f src=267a9c8b2d1b925dead635034dda549f |
| subtitle timeline | PASS | 819 cues, monotonic=True, sequential=True, 8.513..2681.406s |
| retime output gaps | PASS | 5 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**14 pass, 1 warn, 0 skip, 0 fail/unverified**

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

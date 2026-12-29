# DS9:S02E02 The Circle-JP - delivery QC

- deliverable: `Deep Space 9 - S02E02 - The Circle-JP - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=14; single black frames=0 |
| frame count | PASS | 65330 == manifest video.frames |
| absolute A/V | WARN | constant -3.0 ms, slope -0.4 ppm, rms 18.4 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s); 1 window(s) not judged: at 43:26 (-59 ms) the DVD's sound lag matches the next window's but its picture match moved, so the alignment, not this file, is off there; look at them in the A/V check |
| between-track sync | PASS | lag +5.6 ms + -0.0 ±0.2 ppm·t, rms 0.4 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 744x480 23.976, 4 audio (LD default), 1 subtitle, 2724.828000s, 5662395824 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | d9a827d79b00baaa1a5dd438f678c610 (encode match) |
| LD audio hash | PASS | 0f6b768664ebc41c658fb3bb53854425 (source match) |
| DVD 5.1 hash | PASS | out=70b139a3a26ec65052559210d42d111a src=70b139a3a26ec65052559210d42d111a |
| compatibility audio hash | PASS | out=b55206fb1261e9b046a7bf28ae3f8671 src=b55206fb1261e9b046a7bf28ae3f8671 |
| 5.1 compatibility audio hash | PASS | out=2ece060daff40cf38c771e142735cd02 src=2ece060daff40cf38c771e142735cd02 |
| SRT hash | PASS | out=47fbba338588438ec5f4948abaa71d73 src=47fbba338588438ec5f4948abaa71d73 |
| subtitle timeline | PASS | 884 cues, monotonic=True, sequential=True, 0.926..2672.633s |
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

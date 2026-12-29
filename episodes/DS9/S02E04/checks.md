# DS9:S02E04 Invasive Procedures - delivery QC

- deliverable: `Deep Space 9 - S02E04 - Invasive Procedures - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=11; single black frames=0 |
| frame count | PASS | 65313 == manifest video.frames |
| absolute A/V | PASS | constant -2.8 ms, slope +2.2 ppm, rms 6.5 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 9 DVD alignment break(s) |
| between-track sync | PASS | lag +6.0 ms + -0.1 ±0.2 ppm·t, rms 0.5 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 748x480 23.976, 3 audio (LD default), 1 subtitle, 2724.119000s, 6245535281 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | ec2ef2d046028282c9a45e2a2198b6a5 (encode match) |
| LD audio hash | PASS | 126746f77315fbaa755bf155d728e412 (source match) |
| DVD 5.1 hash | PASS | out=e5ba7ec56ff7b228f6d355ddc0333255 src=e5ba7ec56ff7b228f6d355ddc0333255 |
| compatibility audio hash | PASS | out=7fec8814c2913df230abf330b7ef0ffd src=7fec8814c2913df230abf330b7ef0ffd |
| SRT hash | PASS | out=c754e150fd9ea159ea915586dbbd9200 src=c754e150fd9ea159ea915586dbbd9200 |
| subtitle timeline | PASS | 802 cues, monotonic=True, sequential=True, 0.143..2672.741s |
| retime output gaps | PASS | 6 inserted gaps independently matched output silence |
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

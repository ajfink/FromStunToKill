# DS9:S02E08 Necessary Evil - delivery QC

- deliverable: `Deep Space 9 - S02E08 - Necessary Evil - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | WARN | single black frame(s) at [0]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=16; single black frames=1 |
| frame count | PASS | 65134 == manifest video.frames |
| absolute A/V | PASS | constant -17.1 ms, slope +6.4 ppm, rms 8.3 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 9 DVD alignment break(s) |
| between-track sync | PASS | lag -27.3 ms + +16.2 ±10.2 ppm·t, rms 28.1 ms over 13 windows away from 7 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected); measured again with more windows because the first fit was marginal; MARGINAL: 13.8 ppm of headroom |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 4 audio (LD default), 1 subtitle, 2716.654000s, 28704998367 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 06a95a40d96c2ead026b4349cc7fd979 (encode match) |
| LD audio hash | PASS | bae8149245e5da068c8088b7f9fc7640 (source match) |
| DVD 5.1 hash | PASS | out=cd0af758d8d888b6fca2dc710050e7e7 src=cd0af758d8d888b6fca2dc710050e7e7 |
| compatibility audio hash | PASS | out=e5a2a2a97b73bfd1c6521c5745708967 src=e5a2a2a97b73bfd1c6521c5745708967 |
| 5.1 compatibility audio hash | PASS | out=99313c363921d069c0f6443b124a3d5d src=99313c363921d069c0f6443b124a3d5d |
| SRT hash | PASS | out=9f84141736d7c71c777f93dbf0c1fc1c src=9f84141736d7c71c777f93dbf0c1fc1c |
| subtitle timeline | PASS | 913 cues, monotonic=True, sequential=True, 2.947..2663.621s |
| retime output gaps | PASS | 7 inserted gaps independently matched output silence |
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

# DS9:S02E10 Sanctuary - delivery QC

- deliverable: `Deep Space 9 - S02E10 - Sanctuary - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=11; single black frames=0; 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [34843] |
| frame count | PASS | 65337 == manifest video.frames |
| absolute A/V | PASS | constant +7.1 ms, slope -4.3 ppm, rms 9.7 ms over 9 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 6 DVD alignment break(s) |
| between-track sync | PASS | lag +4.9 ms + +0.5 ±0.2 ppm·t, rms 0.5 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 748x480 23.976, 3 audio (LD default), 1 subtitle, 2725.120000s, 5296590988 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 6fb893b5c87a3744790bd63c7f3fed35 (encode match) |
| LD audio hash | PASS | 9f21ae795f652512effef8bb51de5505 (source match) |
| DVD 5.1 hash | PASS | out=4d440973d54dc5815ee8cf9503c8f610 src=4d440973d54dc5815ee8cf9503c8f610 |
| compatibility audio hash | PASS | out=10604550b193e788f86379e347c8959f src=10604550b193e788f86379e347c8959f |
| SRT hash | PASS | out=872e326dc8b71008163ec6fba91bef34 src=872e326dc8b71008163ec6fba91bef34 |
| subtitle timeline | PASS | 923 cues, monotonic=True, sequential=True, 3.204..2673.772s |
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

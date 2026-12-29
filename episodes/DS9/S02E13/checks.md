# DS9:S02E13 Armageddon Game - delivery QC

- deliverable: `Deep Space 9 - S02E13 - Armageddon Game - LD-r2.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=13; single black frames=0 |
| frame count | PASS | 65253 == manifest video.frames |
| absolute A/V | PASS | constant -8.2 ms, slope +3.2 ppm, rms 8.8 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 11 DVD alignment break(s) |
| between-track sync | PASS | lag +5.4 ms + -0.2 ±0.2 ppm·t, rms 0.3 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 3 audio (LD default), 1 subtitle, 2721.617000s, 28476279761 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | eb9f8fe5cd9ef746260111b54a06fda2 (encode match) |
| LD audio hash | PASS | 974e19508c95334ca05bd75add1d68ed (source match) |
| DVD 5.1 hash | PASS | out=bb49e71729c47ecff77d57f06b8dc250 src=bb49e71729c47ecff77d57f06b8dc250 |
| compatibility audio hash | PASS | out=e7214042945100cf8000c90d9a912a2c src=e7214042945100cf8000c90d9a912a2c |
| SRT hash | PASS | out=2763d24fd208b3786029c1060b58077d src=2763d24fd208b3786029c1060b58077d |
| subtitle timeline | PASS | 880 cues, monotonic=True, sequential=True, 1.908..2655.084s |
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

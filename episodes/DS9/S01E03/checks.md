# DS9:S01E03 Past Prologue - delivery QC

- deliverable: `Deep Space 9 - S01E03 - Past Prologue - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=22; single black frames=0; 2 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [59437, 59465] |
| frame count | PASS | 65256 == manifest video.frames |
| absolute A/V | PASS | constant +3.9 ms, slope -2.7 ppm, rms 10.4 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 10 DVD alignment break(s) |
| between-track sync | PASS | lag +5.2 ms + -0.1 ±0.2 ppm·t, rms 0.4 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video ffv1 748x478 23.976, 3 audio (LD default), 1 subtitle, 2721.742000s, 28515765466 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | bd8bceeb37f22dcde6e381515d5c4f14 (encode match) |
| LD audio hash | PASS | 61db23d299a7d2e70ce93a534d5b86c3 (source match) |
| DVD 5.1 hash | PASS | out=79fcf137bf50361bf6516fbb1a29765f src=79fcf137bf50361bf6516fbb1a29765f |
| compatibility audio hash | PASS | out=c46acdfe64dd373efd6dfe36c3030019 src=c46acdfe64dd373efd6dfe36c3030019 |
| SRT hash | PASS | out=3205f6bdc1beaa14f2cd24eb1ba6d645 src=3205f6bdc1beaa14f2cd24eb1ba6d645 |
| subtitle timeline | PASS | 851 cues, monotonic=True, sequential=True, 16.388..2680.460s |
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

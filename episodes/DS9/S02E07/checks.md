# DS9:S02E07 Rules of Acquisition - delivery QC

- deliverable: `Deep Space 9 - S02E07 - Rules of Acquisition - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=15; single black frames=0; 2 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [41958, 43191] |
| frame count | PASS | 65283 == manifest video.frames |
| absolute A/V | PASS | constant +4.4 ms, slope -1.6 ppm, rms 8.4 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s) |
| between-track sync | PASS | lag +5.0 ms + +0.3 ±0.3 ppm·t, rms 0.6 ms over 6 windows away from 5 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 746x480 23.976, 3 audio (LD default), 1 subtitle, 2722.869000s, 5398042919 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | d53d1524c66657c9710af4ca7954aab5 (encode match) |
| LD audio hash | PASS | 01887c1bda971d0493a0837534afb70c (source match) |
| DVD 5.1 hash | PASS | out=cf2c44155ca18a5dc6ba4f574b25b1e9 src=cf2c44155ca18a5dc6ba4f574b25b1e9 |
| compatibility audio hash | PASS | out=18a3b420926929d8613dbbc2ba4407c6 src=18a3b420926929d8613dbbc2ba4407c6 |
| SRT hash | PASS | out=390ed11c9063ca45be77717746fba06c src=390ed11c9063ca45be77717746fba06c |
| subtitle timeline | PASS | 988 cues, monotonic=True, sequential=True, 0.675..2671.635s |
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

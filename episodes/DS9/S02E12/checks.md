# DS9:S02E12 The Alternate - delivery QC

- deliverable: `Deep Space 9 - S02E12 - The Alternate - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | PASS | no decoder errors and no single black frames; blackdetect events=15; single black frames=0; 1 more in the last 3 s (end of the program, not counted: frame [65290]); 1 dark program frame(s) not counted (in a dark scene, the neighbors nearly as dark): [33949] |
| frame count | PASS | 65291 == manifest video.frames |
| absolute A/V | WARN | constant -0.5 ms, slope -5.0 ppm, rms 11.0 ms over 8 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 15 DVD alignment break(s); 1 window(s) not checked: the DVD alignment line is wrong at LD 40:49–41:31 (it drifts faster than two discs can differ), so it is no reference for sync there |
| between-track sync | PASS | lag +15.6 ms + -16.9 ±13.2 ppm·t, rms 35.2 ms over 13 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected); measured again with more windows because the first fit was marginal; MARGINAL: 13.1 ppm of headroom |
| stream inventory | PASS | 1 video ffv1 746x480 23.976, 3 audio (LD default), 1 subtitle, 2723.202000s, 28095383730 bytes |
| audio seekability | PASS | 3 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | da08f57f085e846dfb70c7716b177f2b (encode match) |
| LD audio hash | PASS | 4fb84f648040861e4ed26e76a815eafd (source match) |
| DVD 5.1 hash | PASS | out=5855c4c65bcc642076c095a23383d9cd src=5855c4c65bcc642076c095a23383d9cd |
| compatibility audio hash | PASS | out=4d10e3ff7efebb74d4cc47aa9f37c831 src=4d10e3ff7efebb74d4cc47aa9f37c831 |
| SRT hash | PASS | out=14493bd682158ada74b468c336059587 src=14493bd682158ada74b468c336059587 |
| subtitle timeline | PASS | 867 cues, monotonic=True, sequential=True, 0.858..2671.869s |
| retime output gaps | PASS | 6 inserted gaps independently matched output silence |
| manifest cross-check | PASS | recorded size/hash/counters agree |

**13 pass, 1 warn, 0 skip, 0 fail/unverified**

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

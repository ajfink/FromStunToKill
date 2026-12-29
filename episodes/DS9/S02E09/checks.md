# DS9:S02E09 Second Sight - delivery QC

- deliverable: `Deep Space 9 - S02E09 - Second Sight - LD.mkv`

| gate | status | detail |
|---|---|---|
| full decode + single black frames | WARN | single black frame(s) at [42303]: a picture missing from every capture; look at them in the A/V check and fix with Frame fixes; blackdetect events=13; single black frames=1 |
| frame count | PASS | 65165 == manifest video.frames |
| absolute A/V | PASS | constant -5.9 ms, slope +5.0 ppm, rms 4.9 ms over 7 windows (gates ±100 ms, ±30 ppm, ≤40 ms); cut at 8 DVD alignment break(s) |
| between-track sync | PASS | lag +7.6 ms + -0.6 ±0.6 ppm·t, rms 1.1 ms over 6 windows away from 6 retime switch(es) (gates ≤40 ms, ±30 ppm; constant offset is expected) |
| stream inventory | PASS | 1 video hevc 746x480 23.976, 4 audio (LD default), 1 subtitle, 2717.947000s, 5609205176 bytes |
| audio seekability | PASS | 4 audio track(s), 4 points each; input and output seeks decoded 5.0s windows (±0.15s) |
| video packet hash | PASS | 687d0749d11c0b1f2786ed996e102552 (encode match) |
| LD audio hash | PASS | 5a99d5ad608af11ffddad84ba39cbdc1 (source match) |
| DVD 5.1 hash | PASS | out=d39c041f8190640305452ad5ff5f9bf4 src=d39c041f8190640305452ad5ff5f9bf4 |
| compatibility audio hash | PASS | out=c5542b14141326096d3dfe8e750f07f7 src=c5542b14141326096d3dfe8e750f07f7 |
| 5.1 compatibility audio hash | PASS | out=9ea8ef1e37f14a9ab94e3aba68e6e127 src=9ea8ef1e37f14a9ab94e3aba68e6e127 |
| SRT hash | PASS | out=ca09d83ce4dfa938e0d6e61db33e83fc src=ca09d83ce4dfa938e0d6e61db33e83fc |
| subtitle timeline | PASS | 846 cues, monotonic=True, sequential=True, 1.987..2663.361s |
| retime output gaps | PASS | 6 inserted gaps independently matched output silence |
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

# Development log

Format and rules: see `AGENTS.md` → "Logging". The **Current plan** below is the living work queue for every agent;
checkpoint entries (`## CPnnn`) are appended at the end in commit order. The session notes between them are
history. PC-A and PC-B are the owner's two Windows PCs (the Legion and the Flex); the Mac is the third machine.

---

# Current plan (living — read first, update at every checkpoint)

**HEAD:** CP353 (main on `W:\FromStunToKill` and `Z:\FromStunToKill`). **GitHub** (`ajfink/FromStunToKill`, renamed from
`ds9redefined-ld-pipeline-fork`; `fromstuntokill-app` is its only and official branch) is at CP340 (CP337 to CP340 pushed 2026-12-29 at the owner's request; one test failed on Windows and macOS, see CP341; CP335 and CP336 pushed 2026-12-29, CI green on all three systems; CP333 and CP334 pushed 2026-12-28 at the owner's request, CI green on all three systems; CP330–332 pushed 2026-12-28 at the owner's request, CI green on all three systems; CP327–329 pushed 2026-12-28 at the owner's request; CP318–326 pushed 2026-12-27 at the owner's request; CP307–317 pushed 2026-12-24 and 2026-12-25 at the owner's request; CP301–306 pushed 2026-12-24 at the owner's request; CP283–296 pushed 2026-12-23 at the owner's request, CI green on all three systems; CP280–282 pushed 2026-12-21 at the owner's request; CP278–279 pushed 2026-12-21 at the owner's request; CP268–277 pushed 2026-12-21 at the owner's request; CP265–267 pushed 2026-12-21 at the owner's request; CP264 pushed 2026-12-19 at the owner's request; CP262–263 and the concurrent-download commit pushed 2026-12-19 at the owner's request; CP260–261 pushed 2026-12-18 at the owner's request; CP259 pushed 2026-12-17 at the owner's request; CP250–CP251 pushed 2026-12-17 on the owner's word, after Claude's
review of CP250; CP249 was pushed earlier after the owner confirmed CP248 works on Flex).
Push only when the owner says so.
**Updated:** 2026-12-22 by Claude (CP284: optional BT.470M → BT.709 conversion; earlier: 2026-12-21 by Claude (CP265: borderline LaserDisc sound timing is now a review, not a dead end; earlier: 2026-12-18 by OpenCode (O21 real-episode check complete; CP260–261 pushed to GitHub at the owner's request; backup Z: remains at CP258).))

## In progress / open

| # | Item | Who | State | Next steps |
|---|---|---|---|---|
| O1 | Re-render S04E04 and S04E15 with Orc's Dropout Correction (CP216) | owner (Legion) | S04E04 re-rendered (Legion 2026-12-14: Orc ran the `dropout_correct` node; 82,093 frames; old master kept); its QC failed on a QC bug fixed in CP220. S04E15 not yet | Restart the app (CP220), then run S04E04's delivery again: only QC and the episode report run. Check the report's "RF dropouts" row PASS. Then deliver S04E15 the same way. |
| O2 | Chroma cleanup test | Claude | **done** on five episodes (CP221–CP222): S01E01/E02/E03 (stacks, DVD), S04E03/E04 (single, no DVD). No episode has measurable rainbow | Nothing owed. If an episode with obvious rainbows (stripes, grilles, small text) turns up, run the tool on it (README). |
| O3 | MVTools chroma cleanup replaces the static-area filter (ADR 0025) | Claude | **built** (CP223) | Owner: next deliveries run it automatically (video-quality); check the episode report's "chroma cleanup" row (color noise and flicker before → after). Episodes already finished keep their scripts until video-quality runs again. First real run of the `mv.Degrain2` lines is owed. |
| O4 | S04E03 after the "removed from list" mix-up (CP218) | owner (Legion) | intake done (Legion 2026-12-14 18:01; 1 capture) | Deliver it: dropout correction runs on it automatically (one capture). |
| O11 | Emissary (S01E01/E02) join refused: parts cropped 748 and 746 wide | owner (Flex) | fixed in CP225 | Update the Flex, then press Run to delivery on S01E02 (or retry pair-join): its message names the part whose Video quality to run again ("Restart from here" on that step); that part takes the crop covering both, re-encodes, and the join follows. |
| O5 | Mac: one-time manual step after CP211 | owner (Mac) | open | Start once with `FromStunToKill.command` on the share, or delete `~/Library/Application Support/FromStunToKill/app.new` and `app.old`. |
| O7 | Check other S04-era sidecars: two S04 L1 captures read about 2 dB below earlier L captures | unassigned | idea | Score the S04 items' sidecars (`fstk.workspace.copies.score_sidecar`) when they are downloaded. |
| O8 | Speeding up video-quality option 2 (merge nearby repair spots) | owner | **dropped** (owner 2026-12-24: "Proceed with your recommendation") | On 13 episodes, joining spots up to 10 frames apart repairs 22-80 % more frames, and the pictures QTGMC has to look at stay the same. |
| O9 | Hardware encoders (HW-ENCODING-SPEC, approved 2026-11-25) | unassigned | not started | Build per the spec when the owner asks for it. |
| O36 | BT.470M color option (ADR 0026, CP284) | owner | **built**; not yet run on a full episode | Tick it on one episode (Episode › Disc setup), Make the finished file, and compare. |
| O12 | Optional "Upscale with Topaz": a second `… - LD Upscale.mkv` from Topaz Video AI's CLI (project doc `claude/TOPAZ-UPSCALE-SPEC.md`) | owner | **parked** (owner 2026-12-16: "save this for later"); spec drafted; Legion has the perpetual Video AI 7.1.5 (CLI allowed) | When picked up: owner's stills test of candidates A/B (spec §6.1), then decisions T2–T7, then build. |
| O14 | UI for a first-time user: the walkthrough's 25 changes in batches A–H (plan and progress: `docs/UI-PLAN.md`) | Claude (batches A–H, 2026-12-17) | **done** (CP237–CP243) | Owner: update each machine and try the window as a first-time user would (welcome panel with an empty list, the picker, the stage strip, a review). Follow-ups not in the walkthrough are listed at the end of `docs/UI-PLAN.md`. |
| O15 | Verify the S01E08 delivery resumes after the Windows lock-release fix (CP246) | owner (Flex) | code fixed; real-machine check pending | Update the Flex, then Retry the failed S01E08 delivery. Confirm audio-quality, remux and QC run without a lock-release error; send a new bundle if it recurs. |
| O17 | Retire obsolete legacy inventory and superseded startup docs | OpenCode (2026-12-17) | done (CP250) | None. The audit crosswalk is retired; the frozen reference and import paths remain deliberate. |

| O13 | Season 4 deliveries kept the closed-caption band at the top (fixed in CP229) | owner | S04E03, S04E04, S04E05, S04E06 (and the S04E15 no-DVD test) delivered with the strip; S1–S3 deliveries clean | After the update: "Restart from here" on each one's Video quality step (new crop 4 rows off the top; re-encode, QC, A/V check). S04E15's real run will be cropped right. |

## Done recently (newest first; details in the CP entries)
- CP353 (Claude): an old run whose review a newer run took over leaves the queue.
- CP352 (Claude): a step the run will do again is not shown as a problem, and old notes go.
- CP351 (Claude): Part II takes the picture size of Part I; the room a finished file really needs; an approved file that was moved is not made again; Choose DVD never waits for the DVD's drive.
- CP350 (Claude): a queued episode says what it waits for now, also while no place is free.
- CP349 (Claude): the DVD frame can be picked by eye, and the search for it tries harder (ADR 0055).
- CP348 (Claude): every frame can be mended in every way, neighbors differently; only current reviews are offered.
- CP347 (Claude): the frames to look at before the encode are shown at once.
- CP346 (Claude): "Use the DVD frame" beside every "Redraw this frame", and it finds the frame (ADR 0055); a refused frame holds up no other.
- CP345 (Claude): credits are cleaned to the last letter, and nothing of the scene is taken for one.
- CP344 (Claude): the Redrawn frames tab lists the frames of the file that plays; a quick camera move is no longer taken for a cut.
- CP343 (Claude): flagged frames can be looked at before the encode, and once more after they are made again (ADR 0054).
- CP342 (Claude): an episode record is written also when folders are the labels in a report, and from a local copy into the app folder it is made from.
- CP341 (Claude): a test reads the sound's packet times (ffprobe 9.1 reports another start). Test only.
- CP340 (Claude): developer mode keeps a record of each finished episode in `episodes/`, for GitHub (ADR 0053).
- CP339 (Claude): letters of credits and titles are cleaned from all frames of their card (ADR 0052).
- CP338 (Claude): thin lines, dotted lettering and damage in two frames in a row are mended; any frame can be redrawn from the viewer (ADR 0051).
- CP337 (Claude): the review window no longer shows one frame under two numbers.
- CP336 (Claude): video-shot scenes can be interpolated with RIFE, chosen one by one in the final review (ADR 0050).
- CP335 (Claude): a file made again for a few frame fixes makes only those frames again (ADR 0049).
- CP334 (Claude): the disc's caption signal is no longer listed as dropouts; a file made again finishes and gets its own report.
- CP333 (Claude): a new way to tell video from film, shot by shot, shown in the final review; it changes no picture yet (ADR 0048).
- CP332 (Claude): video-shot scenes that the trims cut off are no longer offered; the button that applies the choice is plain to see.
- CP331 (Claude): flagged frames are shown among their neighbors with the fix beside them; movement is no longer listed as a defect.
- CP330 (Claude): the final review lists every redrawn frame, before and after; the episode report no longer fails a file over a rounded picture shape.
- CP329 (Claude): downloads to an SSD run side by side; hard disks still take one episode at a time.
- CP328 (Claude): RIFE redraws frames; a picture that no capture has is redrawn without asking (ADR 0047).
- CP327 (Claude): S03E04 "Equilibrium" can be added: it comes from the uploader's ready-made stack.
- CP326 (Claude): tests only: the test of early work beside a combine waits for the work to begin, not one second.
- CP325 (Claude): tests only: the test of several downloads at once no longer depends on the computer's clock.
- CP324 (Claude): a DVD 5.1 that fails its own check waits for a person also with "Skip human reviews" on; when the final check fails on it, the banner offers the step that makes it.
- CP323 (Claude): a fill in the quiet between two acts starts there, not after the next scene has begun (S01E08 on the Legion).
- CP322 (Claude): the apps' direct line sends a hand-off only with the files it names; a download that has just begun counts as one (found by the tests on GitHub).
- CP321 (Claude): the final check no longer fails on its own reading of a lossless (FFV1) file; a slipped match no longer puts 9 s of 5.1 one picture off (S02E13 on the Mac).
- CP320 (Claude): the apps on different computers tell each other directly what changed, so a hand-off arrives at once and the sender knows it; the shared folder is the fallback (ADR 0045).
- CP319 (Claude): an episode that came combined from another computer goes straight on to its finished file, also when its DVD is chosen later; a hand-off is read first, looks at the shared folder no longer pile up, a first click reads nothing from it.
- CP318 (Claude): Pause and Resume for one episode; downloads take turns per drive; windows open before a slow drive or the shared folder has answered (ADR 0044).
- CP317 (Claude): work stopped for disk space goes on by itself once there is room.
- CP316 (Claude): the window no longer waits for slow or network drives when an episode is shown or work starts; short stops are logged.
- CP315 (Claude): the captures may go to a faster computer just before they are combined, when both computers have that setting on (ADR 0043).
- CP314 (Claude): "Download and prepare" also combines the captures, and a prepared episode goes on by itself, on a faster free computer or here (ADR 0042); downloads no longer wait for each other.
- CP313 (Claude): after a hand-off the sender deletes only what the other computer copied; S02E08's captures were lost this way (ADR 0041).
- CP312 (Claude): a hand-off can be canceled on either computer until the other one has every file (ADR 0040).
- CP311 (Claude): a DVD that cannot be read to its end no longer gives a 5.1 with silence in it; a check for files finished before; saving waits its turn; one way to start tools; GitHub renders a real QTGMC repair (ADR 0039).
- CP310 (Claude): the sending computer shows a transfer like the receiving one; an episode that came combined no longer reads "Download".
- CP309 (Claude): README brought up to date, with a project status and new screenshots; the project is licensed GPL-2.0-or-later.
- CP308 (Claude): both parts of a two-part episode go to a faster computer together, or not at all (ADR 0038); Part II finds where Part I ends on the DVD also when each part has its own copy of it.
- CP307 (Claude): times left learned from earlier runs, downloads as a range (ADR 0037); automatic hand-offs are taken also while a question is on screen; parts of one story stay together; the pause for an app update says so.
- CP306 (Claude): episodes can go to a faster computer with their captures (second setting); a stopped run shows one failure, not six; reviews of other episodes named; messages without internal names.
- CP305 (Claude): lighter steps run beside heavy ones; the run goes on while a review waits; one episode downloads at a time, with three or four files when faster; combined episodes can go to a faster computer by themselves (ADR 0033-0036).
- CP304 (Claude): a combined master handed over from another computer is used as it is, also when the captures are deleted.
- CP303 (Claude): captures are decoded and lined up while the others still download (ADR 0032); Make the finished file asks before replacing finished work.
- CP302 (Claude): the caption band S03E17 kept is cut (also S03E16, S04E03-E06, E15); Skip human reviews (ADR 0031); a debug log of each finished episode in developer mode.
- CP301 (Claude): two settings in Settings › Folders: copy the DVD into the working folder (ADR 0030), delete captures automatically; faster CI.
- CP300 (Claude): each machine's processor, memory, graphics and system version in its shared `device.json`.
- CP299 (Claude): the digital-sound choice can be restarted from a finished-file run; a new choice reaches the finished file.
- CP298 (Claude): silenced digital sound filled from other captures (ADR 0029); two false alarms in the quality report; Clear working files.
- CP297 (Claude): the folder for finished files holds finished files only, in a folder per series, DS9 included (ADR 0028).
- CP296 (Claude): numbered captures (C1, C2, …) pass the render check; a render Orc finished is checked again, not redone; dropout correction by default really reaches new stacks.
- CP295 (Claude): a waiting restart never holds back a download, also one that was stopped, blocked or cut off and added again.
- CP294 (Claude): the color conversion works with any FFmpeg; the Mac needs no other one.
- CP293 (Claude): a shared folder that does not answer no longer stops the window; a stuck window logs where it is stuck; parts loaded later always match the version that started.
- CP292 (Claude): one pressing per episode, English or another named language (ADR 0027); S02E02's mixed captures repair themselves.
- CP291 (Claude): every text color is readable on every light and dark theme (Settings' help text was invisible on Linux Mint); dropout correction runs on stacked episodes by default.
- CP290 (Claude): the BT.470M → BT.709 conversion is on by default for DS9 and Voyager; untick it to keep the disc's own colors.
- CP288 (Claude): the subtitle timing check compares with the DVD's own timing and flags only a difference.
- CP287 (Claude): the levels check reads the DVD in its own codes (every DVD episode was flagged as brighter than its DVD); a refused keep-awake hold says why and is tried again every 5 minutes.
- CP286 (owner's `remux-aac-fix.patch`, applied by Claude): AAC and AC-3 tracks are whole and in time with FFmpeg before 8.1. The color message names the step the work restarts at (Encode video).
- CP285 (Claude): turning the color conversion on or off says to click “Make the finished file”, with that button in the message.
- CP284 (Claude): optional BT.470M → BT.709 color conversion for DS9 and Voyager, off by default (ADR 0026).
- CP261 (OpenCode): DVD-alignment emissions use slices instead of repeated advanced-index copies; S01E12 real-output equality verified.
- CP260 (OpenCode): review panes are independently resizable; the screenshot's cramped spot viewer can give height to the picture.
- CP259 (OpenCode): Windows FFmpeg 7.0.2 two-pass encoding and failed-encode reuse tests stabilized.
- CP258 (OpenCode): macOS episode-report fixture now preserves SMPTE 170M metadata on newer FFmpeg.
- CP257 (OpenCode): both Ubuntu CI failures fixed in separate commits; clean Linux FFmpeg 7.0.2 suite passes.
- CP256 (OpenCode): Ubuntu DVD-alignment fixture normalized for FFmpeg 7.0.2.
- CP255 (OpenCode): Windows CI portability Groups 1-4 complete; clean Windows-like full suite passes. No GitHub push.
- CP254 (OpenCode): Group 3 shared-path and JSON tests now use host-native paths and UTF-8.
- CP253 (OpenCode): Group 2 path and POSIX-only test assumptions fixed; full suite now has only Groups 3-4 failures.
- CP252 (OpenCode): Group 1 fake tools are runnable on Windows and POSIX; cadence/EFM fakes no longer need runner tools.
- CP251 (Claude): review of CP250; two lint errors from CP248's test fixed (GitHub's `ruff` step would have failed) and a docstring indent CP250 broke
- CP250 (OpenCode): superseded legacy guidance and inventory retired; current wording neutralized while import and safety boundaries stay.
- CP249: Flex confirmed CP248 works; published to the official GitHub branch at the owner's request.
- CP248 (OpenCode): selected episode stage strip refreshes on queue step events.
- CP247 a lost internet connection is said plainly and waited out (30 min); downloads stopped late by a restart resume
- CP246 (OpenCode): WinError 32 during lock cleanup retries; restart wind-down keeps its saved, resumable queue result.
- CP245 a download restarted mid-file reads again only the file it stopped in (sidecars now remembered too)
- CP244 Progress: one row per stage, the earlier run's steps inside it, finished stages green; All episodes sorted by show, season, episode
- CP243 UI plan batch H: plain first sentences in step tooltips, films show their title; README screenshots retaken — UI plan complete
- CP242 UI plan batch G: Files and values tab, Settings labels and grouping, Queue explanation, no machines table on one computer
- CP241 UI plan batches E–F: Progress steps grouped under the eight stages; the sync check as numbered steps; earlier decisions listed
- CP240 UI plan batch D: stage strip under the episode title, episode list by stage, "All episodes" tab
- CP239 UI plan batch C: welcome panel on a first start, Help › How it works / Glossary / Keyboard shortcuts / README, missing-tool notice
- CP238 UI plan batch B: the episode picker speaks plainly (one main button, plain columns, facts first)
- CP237 UI plan batch A: plain step and review names, Run button words, no-episode state, grouped Episode menu, decision dialog, review checklist
- CP236 run time line names what has no timing; "captures" instead of "copies"; US English everywhere
- CP235 About: new thank-you text; tests no longer depend on the machine they run on (CI on Linux and macOS)
- CP234 README screenshots; GitHub CI fixed (it had failed on every push: pytest-qt without a Qt binding)
- CP233 README rewritten for the official FromStunToKill repository
- CP232 a download's space reservation shrinks as it writes (no double count); old temp files in the device folder are swept
- CP231 Help › About opens again
- CP230 About window: Acknowledgements of the projects the app is built on, with links
- CP229 the top caption band is cut again on season 4 discs (one stray frame no longer keeps it)
- CP228 both parts of a linked pair download (intake) at the same time; deliveries still run Part I then Part II
- CP227 frames per second on every progress message that counts frames
- CP226 optional lossy 5.1 compatibility track made from the DVD 5.1 (off by default; AC-3 640 kb/s)
- CP225 the two parts of a linked pair share one crop and aspect, so they join without re-encoding
- CP224 Reviews and Progress agree on an episode's run (a new run replaces one waiting for review); the local-copy setting says it is only for a network-share app folder
- CP223 MVTools chroma cleanup on every episode (ADR 0025); the S01E02 opening pack removed from W: (owner: not wanted)
- CP222 chroma test on S01E01/E02 (Emissary, one DVD) and S04E03
- CP221 chroma cleanup test run on S04E04 without a DVD
- CP220 QC checks the video against its encode, not an earlier deliverable's hash
- CP231 Help › About opens again (CP230's window failed with an import error); pushed with CP229–CP230 (2026-12-16)
- CP220–CP228 pushed to GitHub (2026-12-16)
- CP216–CP219 pushed to GitHub (2026-12-14) · CP219 chroma test without a DVD · CP218 removed episodes added back, never the shown one started · CP217 capture
  SNR, RF dropouts and honest figures in the quality report · CP216 Orc dropout correction (single captures, other
  discs; setting for stacks) · CP213–CP215 download/transfer speeds and time estimates · CP212 opening packs
  S03E07/E11/E12 · CP211 local copy refresh, no restart loop · CP210 stack pair counts, A/V reference faults ·
  CP209 (ajfink) Program Start in Reviews · CP207 (ajfink) Archive reconnect on low speed.

## Owner's standing rules for agents (short; AGENTS.md has the rest)
- Never rewrite history; v38 is read-only; push to GitHub only when told.
- Delete only what the owner asked for. Be mindful not to break existing functionality.
- ruff + the full pytest before handing off; known flaky under `-n 2`: `test_lossless_segments_survive_an_interrupted_scan`,
  `test_qc_stage` single black frame, `test_ui::test_pause_button_drives_the_engine` (they pass alone).

---

## 2026-11-21 — Session 3 (Claude; owner reviewing the session-2 report)

**Owner decisions on the review's questions** (verbatim intent; these override older notes):
- **Quality first, everywhere.** Accepted v38 values are not assumed ideal; where fstk can
  determine a better value automatically it does (no-DVD rate, EFM decode, Orc version).
- **What "done" means:** the final LaserDisc video with time-aligned LD stereo (always the default
  stereo track), plus time-aligned DVD 5.1 and DVD subtitles when a DVD exists. Without a DVD:
  the final video with time-aligned LD audio.
- **Human reviews:** the A/V time-alignment check across several 15-second chunks is a human
  check. **EFM choice is automatic** — when no capture wins on every measure, fstk picks the
  least-bad one by a declared rule. **Encode needs no review** (x265 Main 10, CRF 14, grain tune).
- **DVD picture alignment:** automate as much as possible.
- **Porting order** accepted: alignment → DVD audio rate (center-referenced origin) → retime →
  PAD audit/repair; import S01E12/17/18/20 once alignment exists; per-capture EFM; head+tail
  output fingerprints; H.264 proxy only as a fallback. Validation data: S01E20 and S01E19
  (captures and DVD rips on the owner's drives).
- Space ledger lives beside the machine profile; catalog refreshes when older than 30 days;
  v38 frozen now (`docs/v38-reference.md`); `Z:\FromStunToKill` is a git repo.

### Plan and progress (Session 3, historical — the current plan is at the top of this file)
Owner's order: alignment → DVD audio rate/origin → retime → PAD; only human review = A/V check.

| # | Item | Status |
|---|---|---|
| P1 | DVD picture alignment, automatic acceptance (`dvd-alignment`) | **done**, validated on S01E20 (CP3–CP4) |
| P2 | A/V check as the only review + self-correcting reruns (`av-correction`) | **done** (CP5); DVD episodes need P5 |
| P3 | Exact-ratio resampling: python-soxr VHQ, 24-bit FLAC, one pass (`media/resample.py`, `stages/ldaudio_build.py`) | **done** (CP6) |
| P4 | `dvd-free-audio` on the exact resampler (retire the 0.5 Hz `asetrate` quantization); QC accepts 24-bit | **done** (CP6) |
| P5 | `dvd-ld-audio`: DVD-referenced LD rate + origin (windows of LD vs DVD stereo, mapped to master through the act curves, center-referenced robust fit, cross-checks vs duration model + picture slope), builds corrected/synced, applies A/V corrections | **done** (CP7), validated on S01E20 M1+P2 |
| P6 | `video-trim` (DVD episodes): head at the DVD program's fade-up, tail only for LD-only picture, exact `video.delta_s` via a tagged IVTC probe, verified encode script | **done** (CP9) — needs a first real run on Windows (VapourSynth) |
| P7 | Rerun plan for DVD episodes (A/V check → av-correction → dvd-ld-audio → remux → QC) | **done** (CP7) |
| P8 | Retime DVD 5.1 + SRT onto the LD timeline by **audio** (`dvd-retime`, `media/retime_map.py`, `media/retime_render.py`) | **done** (CP8), map verified on real S01E20 audio |
| P9 | PAD audit/repair port | todo |
| P10 | `cadence-evidence` accepted automatically inside the v38 ranges (12 episodes), review only outside | **done** (CP9) |
| P6b | No-DVD head/tail trims: fade-up after the LD front matter inside the v38 prior (45–58 s; 12 episodes 49.5–52.4 s) | **done** (CP11); finds S01E20's DVD-measured start (1515) |
| P13 | `delivery_plan` + "Run to delivery" button + `fstk plan delivery` (stack render → … → QC for either route) | **done** (CP9) |
| P11 | Import the v38 episodes: all 13 real device manifests import + round-trip; `--v38-profile` resolves their files to absolute paths so they continue in fstk | **done** (CP10); first real continuation run on Windows still owed |
| P12 | EFM: every capture decoded even if one fails, failures recorded + excluded from the automatic choice, Orc identity (version if reported + exe SHA-256) in provenance | **done** (CP12) |
| P14 | Catalog refresh when the snapshot is > 30 days old (`fstk catalog refresh`, startup check) | **done** (CP13) |
| P15 | H.264 review-proxy fallback in the A/V check window | **done** (CP15) |
| P9b | PAD audit/repair port (v38 `audit_pads` / cut-PAD stills) | **done** (CP14; not yet run on Windows VapourSynth/RIFE) |

Validation data on the owner's PC-A: `Z:\ld-pipeline-device\{probe,prores,audio}` (S01E20 descriptors,
stack master, EFM WAVs), DVDs in `Z:\Video\DS9S1D5`, captures on `X:\`. Windows-only tools
(Orc, VapourSynth) cannot run in the Linux device VM: P6 and anything after encode can only be
validated by the owner running the app.

### Checkpoints
- **S3-CP1 — quick decisions.** Ledger beside the profile (old `data_root` ledger migrated once);
  stage outputs ≥ 1 GiB fingerprinted head+tail (`stages.base.output_scope_for`); v38 freeze
  recorded (`docs/v38-reference.md`, AGENTS rules 1–2); inventory statuses refreshed for the
  session-2 ports. 277 tests.
- **S3-CP2 — encode unreviewed; EFM choice automatic.** `encode-final` has no review; `remux`
  needs only the verified `padfixed_video` artifact. `efm-select` falls back to
  `least-audible-damage-v1` (finding 0004): Pareto front, then fewest silenced samples →
  missing sections → interpolated samples → post-C2 → C2 → C1. On real S01E20 data the front is
  M1/P2/P6 and the rule picks **M1** (v38 manual pick was P2). Finding 0004 also proposes
  multi-capture repair using the decoder's flagged regions. 279 tests.
- **S3-CP3 — DVD picture alignment (`dvd-alignment`, `media/alignment.py`).** Ports v38
  descriptors + Viterbi alignment, with three changes:
  - an *unmatched* state, so every master frame is sampled from frame 0 and the DVD origin is
    measured (v38 skipped the first 100 s);
  - an exact linear-time Viterbi (distance transform), identical to v38's matrix form (tested);
  - automatic acceptance. Each segment is confirmed frame by frame, a reverse path must agree,
    and the stage fails a run that hits a search edge, has short non-jitter segments, or has
    > 10 s of interior LD-only picture.

  On failure it is held for the `dvd-alignment` review (the engine now supports
  `StepOutput.needs_review=False`). A wrong DVD blocks. Descriptors of unchanged sources are
  reused. `tools/validate_v38_alignment.py` compares against v38's approved S01E20 path, but
  can't run yet: access to `Z:\ld-pipeline-device` and `Z:\Video\DS9S1D5` was refused by the
  session's safety layer. 287 tests.
- **S3-CP4 — alignment validated on real S01E20; act model (finding 0005).** The owner granted
  `Z:\` and `X:\`. On S01E20's real descriptors the DVD−LD offset drifts within acts (common
  slope −988 ppm ≈ 1000:1001, plus wander), and soft-telecine duplicates tie neighboring
  offsets. Alignment now fits a continuous curve per act (30 s knots, robust, smoothed) between
  refined breaks. Acceptance is the frame-by-frame consistency of the curves plus the reverse
  path.

  S01E20 is **AUTO-ACCEPTED**: consistency 99.69%, reverse 96.5%, origin master frame 1515
  (= v38's 50.5505 s anchor), 97.5% within ±1 of the approved v38 path, and v38's 38-frame
  excursion at 347–350 s avoided. It stays accepted when the DVD descriptors come from another
  FFmpeg build (duplicates placed differently in 13% of rows). Real-sample fixture
  `tests/fixtures/s01e20-alignment-samples.npz`; FFmpeg version recorded in descriptor
  metadata. 289 tests.
- **S3-CP5 — one human review: the A/V check (owner, 2026-11-21).** The owner confirmed the
  automatic EFM rule. `stack-render` and `remux` have no review any more. The delivery review is
  now the A/V check. `qc-report` offers 8 × 15 s chunks across the episode, avoiding black
  (`qc.gates.av_check_chunks`). The reviewer marks each chunk in sync / audio too early / audio
  too late.

  **Approve** needs every chunk in sync. **Rerun with corrections** records the marks as a
  rejected delivery and starts av-correction → dvd-free-audio → remux → qc-report.
  `media/av_correction.py` solves the extra delay D(t) = offset + drift·t from every round's
  marks, with asymmetric detectability windows (45 ms early, 125 ms late). The feasible region
  is bisected inside a trust box that doubles while the marks still push against it. Drift comes
  into play when no offset alone fits. In simulation it converges in 1–6 reruns for offsets up to
  0.9 s and drifts up to ±200 ppm; contradictory marks are reported, not averaged.

  The no-DVD audio applies the correction: rate ÷ (1 + drift), skip × (1 + drift) − offset. The
  QC DVD-free gate checks it against the manifest. Remux reruns write `-r2`, `-r3` … versions.
  DVD-episode reruns wait for the DVD-referenced LD audio stage. 301 tests.
- **S3-CP6 — exact-ratio LD audio (P3, P4).** `media/resample.py` resamples the native EFM WAV
  from the measured rate to 44.1 kHz with python-soxr VHQ at the exact float ratio, in one
  streaming pass. It writes the whole-side `corrected` and the sample-exact `synced` (lead/tail
  silence as needed; a negative origin is allowed) as 24-bit FLAC with deterministic TPDF dither,
  so rebuilds are byte-identical.

  This retires v38's `aresample 88200 → asetrate round(2×rate)` chain, which quantized the rate
  to 0.5 Hz (≈ ±5.7 ppm, ≈ 16 ms over an episode). Test: a 44144.37 Hz clock is restored to
  within 10 mHz at 1 kHz. `dvd-free-audio` uses it through `stages/ldaudio_build.py`, and so
  will `dvd-ld-audio`. `audio.intermediate_asetrate_hz` is no longer written, and
  `audio.asetrate` holds the exact applied rate. QC accepts 16- or 24-bit LD FLAC and checks the
  applied rate = duration rate ÷ (1 + drift correction). New runtime dependency: `soxr`
  (pyproject; `fstk doctor` requires it). **Owner: `pip install soxr` on each machine.** 303 tests.
- **S3-CP7 — DVD-referenced LD audio (P5, P7).** `media/dvd_audio.py` matches 20 s windows of
  the native EFM audio (every 12 s) against the DVD stereo. Matching is two-stage: 50 ms
  envelopes within ±8 s, then 5 ms envelopes with a parabolic peak. The search is bootstrapped
  by one 60 s window against the whole DVD, so no origin is guessed. Each match is mapped to
  master time through the accepted act curves (`ActMap`), and master = intercept + slope·wav is
  fitted center-referenced and robustly (Huber; outliers beyond max(4·MAD, 20 ms) dropped).
  Windows over act breaks, near-silent windows and weak peaks are rejected. A bug fix along the
  way: window starts are snapped to the envelope grids; `int()` truncation had biased the rate
  by 10 ppm in the synthetic test.

  **Validated on S01E20.** M1 measures 44,055.966 Hz (−998.5 ppm ±1.6) with WAV0 at master frame
  18.89 ±0.08. P2 measures 44,055.980 Hz (−998.2 ppm) with WAV0 at 118.99. The two captures agree
  within 0.3 ppm, the pad difference is reproduced (100.10 vs 100 frames), and the rate is
  1000:1001 within 1.5 ppm. Both origins sit +0.9–1.0 frame from the plain capture-pad geometry:
  either v38's known one-frame origin convention or the DVD's own A/V offset, which a single DVD
  cannot separate. The DVD measurement is primary and the A/V check is the safety net. Per-window
  residual MAD is 16 ms and autocorrelated (0.78). That is picture-map error, not audio: one act
  (1803–1953 s) sits ≈ −33 ms off, so P8 must retime by audio matching.

  v38's duration/PAD model does **not** hold for captures with a nonzero pad (its P2 rate
  43,993.6 Hz and −118-frame endpoint residual are that pad), so on S01E20 `dvd-free-audio` would
  correctly refuse.

  `stages/dvdaudio.py` (`dvd-ld-audio`) accepts automatically when there are ≥ 40 windows, ≥ 80%
  coverage, origin SE ≤ 5 ms, rate SE ≤ 5 ppm and a leave-one-out spread ≤ 5 ppm; otherwise it
  is blocked with the numbers. It builds the 24-bit exact-rate track with skip = delta −
  intercept (+ A/V correction) and records cross-checks (origin − pad geometry, rate − 1000:1001)
  and per-act residuals. The A/V-check rerun plan now uses `dvd-ld-audio` for DVD episodes.
- **S3-CP8 — audio-precise retime (P8).** `dvd-retime` replaces v38's two-review retime chain
  (prepare breaks → review → measure edges → review → `retime_dvd_assets`).

  `media/retime_map.py` works in LD WAV time, the output's clock. The windows `dvd-ld-audio`
  matched are split into constant-relation segments wherever `dvd − β·wav` steps by > 15 ms
  (confirmed by the next window). Each edit is located by a fine scan: 3 s windows every 0.25 s,
  checking which segment line explains the audio; ties go to the quietest LD point. DVD-only
  material is dropped; LD-only material becomes LD fill.

  **S01E20, real audio:** 7 edits found, including a 100 ms DVD-only trim at LD 348 s that the
  picture model had folded into an act, and −67 ms / +65 ms LD- and DVD-only bits at 236 s and
  2711 s. Act breaks are +235, −100, +534 and +501 ms. LD fill totals 0.19 s. Verified by
  matching the mapped DVD stereo against the LD audio on 368 ten-second chunks: median −2.5 ms,
  MAD 1.9 ms, max 6.3 ms (v38's picture-based path had ±1-frame = 33 ms local error).

  `media/retime_render.py` renders the 5.1 in one sequential DVD decode. Each DVD piece is
  resampled at its exact ratio with soxr VHQ (no `atempo` WSOLA artifacts; 1.7-cent pitch shift).
  LD-fill pieces copy the time-aligned LD stereo into FL/FR, joins get 2 ms fades, and the length
  is exactly frames × 2002 samples at 48 kHz, written as 24-bit FLAC. Subtitles come from the
  `srt_source` artifact or the DVD's English text stream; cues on DVD-only material are reported.
  The stage then checks the rendered 5.1 against the delivered LD audio (median ≤ 10 ms, ≥ 90%
  within 20 ms, both sides of every edit) and writes `reports/retime-audio-verification.json` for
  QC's "retime output gaps" gate. It sets `deliverable.mux_tracks` = ld, 51, srt.

  The full 5.1 render was tested on synthetic media only; the real S01E20 5.1 render needs
  `video.delta_s` (P6). Bug caught: `stages/__init__.py` had been reflowed by ruff, so the one-line
  import edit for `dvdaudio` silently failed and `dvd-ld-audio` registered only in tests. Added a
  test that every stage module registers through the package import. 310 tests.
- **S3-CP9 — trims/DELTA, cadence automation, one-button delivery (P6, P10, P13).**

  `video-trim` replaces v38's visual trim review and the hand-set `delta_s`. It writes the IVTC
  script untrimmed in **probe mode** (`cadence_map.ivtc_vpy_script(probe_json=…)`): every
  source frame is tagged `FstkN` before TFM/TDecimate, and evaluating it (`vspipe --info`)
  dumps the exact master frame of the head/tail output frames. Inferring TDecimate's choices
  from descriptors would be ambiguous by ±1 frame, i.e. 33 ms of A/V error.

  `media/trim.decide`:
  - **Head:** the alignment origin, walked back ≤ 15 frames to the first fade-up frame, keeping
    2 black master frames before it when they are black.
  - **Tail:** none (as in all 12 v38 episodes) unless ≥ 5 s of textured picture after the last
    act has no DVD match.
  - **`delta_s`** = the exact master frame of output frame 0 / FPS.

  Then it writes the final trimmed script with an asserted frame count and confirms it with
  `vspipe --info`. v38 priors across 12 episodes: `delta_s` 49.5–52.4 s, `tail_trim` 0,
  `head_trim` 1175–1253. S01E15's `delta_s` is exactly master frame 1515, the same as fstk's
  S01E20 origin.

  Untested on real VapourSynth. Check on the first Windows run that TIVTC keeps frame
  properties: the probe fails loudly if `FstkN` is lost.

  `cadence-evidence` is accepted automatically when period-5 ≥ 85%, unmatched = 0, repair ≤ 6%
  and inserts ≤ 12. Those ranges are calibrated on the 12 v38 episodes (89.9–93.1%, 0,
  2.2–4.6%, 2–8). `workflow.plans.delivery_plan` chains everything after intake for the
  episode's route, with disk estimates from real sizes (master 287 KB/frame, delivery
  ≈ 72 KB/frame, both with margin). It is available as `fstk plan delivery <ep>` and the app's
  **Run to delivery** button. The no-DVD route still needs trims recorded (P6b).
- **S3-CP10 — v38 episodes import and can continue (P11).** All 13 real device manifests
  (S01E08–S02E02 on two PCs and a Mac) import and round-trip. Fixed: two registry limits real data
  breaks (S01E18 `retime.max_gap_vs_black_s` −0.72; S02E02 `cut_pad_images_choice`
  "not-available") and a BOM in the CLI import.

  `fstk manifest import … --v38-profile <that device's machine.json>` resolves every
  `{root, name}` file to an absolute path on that machine. v38's flat `probe/` and per-episode
  `audio/S01E20/` can't be expressed as fstk root overrides. The original references are kept
  (`legacy.v38_files_original`) and exported back, so the v38 view still round-trips. README
  documents continuing an episode; S01E20 resolves to the real files on `Z:`.

  Caveats for the first continuation run:
  - descriptors in v38's metadata format are not reused (fstk re-decodes them);
  - fstk's `efm-select` needs fstk-format EFM provenance, so it may re-decode;
  - S01E20 will switch to M1 by the automatic rule.
- **S3-CP11 — no-DVD trims (P6b).** `video-trim` now serves both routes.
  - **No DVD:** it reads the first two minutes of the master (`gray_thumbnails(max_frames=…)`,
    sequential) and takes the fade-up from black (≥ 0.5 s black, then ≥ 80% textured) in
    45–58 s. If there are none or several, it widens to 30–90 s, takes the one nearest 50.6 s,
    and records a note.
  - **Real-data check:** on S01E20's master the only candidate in the window is frame 1515
    (50.55 s), exactly the DVD-measured program start. The others are front matter (2.1 s) and
    the main titles (109.6 s).
  - `delivery_plan`'s no-DVD route now includes `video-trim`, so both routes run start to finish.
- **S3-CP12 — EFM robustness (P12).** `efm-decode` now attempts every capture.
  - **A failure** (an Orc error, an MD5 mismatch, a missing WAV, …) is recorded in
    `audio.efm_decode_failures` (run, reason, source size) with a FAILED provenance JSON, and
    the other captures carry on. The step fails only if nothing decodes.
  - **Selection:** `efm-select` excludes captures whose *current* source failed to decode, and
    still blocks on any capture never attempted. A later successful decode clears the failure.
  - **Orc identity:** provenance records `{version, exe, exe_sha256}`. The version is taken only
    from `orc-cli --version` output that contains a version number; doctor notes Orc may print
    none, and the exe hash identifies the build regardless.
  - **Version policy** (owner: best output): newer Orc is allowed, because the report parser
    fails closed. 321 tests.
- **S3-CP13 — Catalog refresh (P14).** New `catalog/build.py` (port of v38
  `build_archive_catalog.py`, metadata only, injectable fetcher so tests run offline).
  - Snapshots are dated files `<data_root>/catalog/section_31_tree-<UTC stamp>[-n].json.gz`, written
    atomically and never overwritten. Resolution order: profile `catalog_path` (explicit pin) >
    newest refreshed snapshot > the packaged one.
  - Stale = `source.generated_at_utc` older than 30 days (or unreadable).
  - Any listing/item failure aborts the whole refresh; no partial tree is saved.
  - CLI: `fstk catalog status`, `fstk catalog refresh [--force]` (no-op unless stale).
  - GUI: a background check 1.5 s after launch refreshes if stale; offline failures are logged and the
    existing snapshot stays in use.
  - Not exercised against live Archive.org (the container's network is allowlisted): the first run
    on the owner's machine is the real-network check. Next: P15, P9b (both now done; see CP14/CP15).

- **S3-CP14 — PAD audit and repair (P9b).** Owner rules (2026-11-21): RIFE midpoint for a PAD
  that is not on a shot cut; on a cut with a DVD the correct frame is **borrowed from the DVD**,
  scaled to the LD raster and color-matched to the neighboring LD frame; on a cut without a
  DVD the previous frame is held one more frame. New: `media/pads.py` (audit math: blackdetect
  blips ≤ 0.050 s, v38 `(m−pad)*4//5−head` projection, ±2-frame greedy matching, full accounting
  trimmed/inside-break/never-rendered/orphans, flank score `1−NCC(i−1,i+1)` on 48×36 descriptors,
  cut threshold 0.45 with the ambiguous band 0.30–0.75 **treated as a cut**, full-raster
  near-black check), `media/pad_repair.py` (method choice, DVD flank matching — both flanks must
  be found uniquely and exactly 2 DVD frames apart — ECC affine registration, robust per-channel
  gain/offset on stable pixels, post-fit NCC gate, padfix script generator, replacement TSV),
  `tools/rife.py` (v38 recipe: CPU fp32 + TTA), `tools/vapoursynth.py` `serve/scan/frames`
  (one decode serves blackdetect and thumbnails; v38 did two), `stages/pads.py` (`pad-audit`,
  `pad-repair`). `pad-repair` writes `padfix_script` (the base IVTC script plus a Splice; payload
  is a lossless RGB ffv1 clip; holds use `out[i-1]` in the chain's own 10-bit format; frame count
  asserted), `pad_repair_frames` (v38 list read by the QC identity gate), `pad_replacements`
  (TSV), `pad_repair_report`. `encode-final` encodes `padfix_script` when present and **refuses a
  padfix built from an older base script** (SHA recorded in the script header). Both delivery
  routes run `pad-audit → pad-repair` before `encode-final`.
  - Deliberate differences from v38: no curated "Cut Pad Images" stills (owner rule is hold);
    the arithmetic frame map with ±2 tolerance instead of the FstkN tag map; a DVD borrow that
    cannot be proven (no unique flank match, registration/colour fit fails the NCC gate) falls
    back to hold with the reason recorded, never to a guess; the DVD geometry/colour estimate is
    new (v38 did it by hand per episode) and is **unvalidated on real material**.
  - Tests: synthetic cut/DVD scenes (borrow error < 6/255 after tint correction), audit
    accounting, padfix script text, stale-padfix refusal, stage chain with fake VapourSynth/RIFE.
- **S3-CP15 — H.264 review proxies (P15).** `qc-report` now cuts each A/V-check chunk into an
  H.264 8-bit + AAC excerpt (`FFmpeg.av_proxy`, best effort, atomic) under `reports/av-proxy-<run>/`;
  `DeliveryReview.play_chunk` plays the proxy when the chunk has one, else seeks in the
  deliverable. The deliverable itself is unchanged.

---

## 2026-11-21 — Session 2 (Claude; owner present at start, then away)

**Goal:** apply the owner-approved recommendations for findings 0001/0002; build the episode
picker over the DS9/VOY/TNG catalog, intake, EFM decode, QC report, and review windows.

**State at hand-off:** 275 tests pass, ruff clean, synced to `Z:\FromStunToKill` (checksum-verified).
Intake plan is now download → inventory → (stack-reference ∥ efm-decode) → efm-select; `qc-report`
and the two review windows exist. Nothing committed; v38 untouched.

**Owner follow-ups at the time (historical; see the current plan at the top of this file):**
1. Retired request: the patch package is archived for provenance only and must not be applied to
   the frozen source tree.
2. Finding 0003: run `grep -n "issing" <capture>-efm.wav.txt` on any real EFMSink report so the
   missing-sections label can be confirmed.
3. First real run on Windows: `efm-decode` against an episode with EFM (Orc's log wording is
   matched by v38's regexes; confirm on current Orc).
4. QC cannot pass yet for DVD-free episodes (DVD-free sync not ported); DVD episodes need `dvd` and
   `align_npy` artifacts (present on imported v38 episodes).

### Checkpoints
- **S2-CP1 — findings applied.**
  - fstk: `media/audio_origin.py` — window-centre convention, center-referenced fit, and the
    cross-method origin agreement gate; `ORIGIN_AGREEMENT_S` = ¼ output frame ≈ 10.4 ms,
    **provisional until calibrated** on S01E20 saved windows + E07 (no saved audio-rate TSV exists
    on the device yet). Findings 0001/0002 updated with the decisions.
  - The former application: patch prepared in
    `docs/archive/v38-patches/2026-11-21-findings-0001-0002/` (center-referenced
    block in `measure_audio_rate.py` reports + explicit tail-trim/assert in `build_map.ps1` + a new
    v38 test + a `Versioning/` change note). Verified: applies cleanly; v38 non-GUI suite 515 passed
    (512 + 3 new). **The package was never applied** (writing into the live source tree was denied);
    it is now archived for provenance only. `build_map.ps1` change inspected only (no PowerShell here;
    fetching PowerShell to test it was also denied).
  - Catalog: `fstk/catalog/archive.py` (v38 `archive_catalog.py` verbatim; 7 v38 tests + 2
    hand-ported snapshot tests), bundled snapshot `templates/section_31_tree.json.gz` (275 items,
    3.4 MB → 0.5 MB), `fstk/catalog/index.py` picker index (titles from capture filenames,
    selectability rules from v38, natural-language/title search, coverage gaps, per-machine local
    state: workspace / downloaded / partial / remote / lookup-only).
- **S2-CP2 — intake + episode picker.**
  - `tools/archive_http.py`: Python port of `download_archive.ps1` (https archive.org only; TBC/JSON/EFM
    selection; size+MD5 required; TBC↔JSON pairing; never deletes/overwrites; Range resume with the MD5
    continued over streamed bytes; retry on dropped connections/5xx/429, immediate failure on other 4xx;
    v38-compatible `download-manifest.csv`, `download-verified.csv`, `download-status.json`,
    `SOURCE-ITEM.txt`). Tested against a local fake Archive incl. a mid-stream disconnect. Tightened the
    identifier rule (`..` matched v38's regex; .NET had normalized it away).
  - `workspace/local_source.py` (v38 verbatim), `workspace/episodes.py` (workspace from a catalog entry or
    a local folder), stages `archive-download` (space gate on bytes still missing; new `SpaceNeed.target`)
    and `capture-inventory` (identity check, download-manifest cross-check, MD5s carried into the
    manifest's captures); engine: stages may propose declared `sources` updates.
  - `workflow/plans.py` intake template; CLI `fstk catalog search|coverage`, `fstk episode create
    --catalog|--local`, `fstk plan intake`; profile `catalog_path` (optional refreshed snapshot).
  - PySide6 `ui/picker.py` (Series→Season→Episode tree, search, filter, local-state colors, details,
    create/open/local-folder) wired into the main window with "Episodes…" and "Run intake".
    Screenshot `docs/screenshots/episode-picker.png`.
- **S2-CP3 — EFM audio decode + capture selection.**
  - `tools/orc_efm.py`: v38 decode-project builder (byte-identical, characterization-hashed), 7-Zip
    member selection (+ Windows drive paths refused), Orc-log path binding, single report parser,
    comparison table, PCM WAV check, unique-Pareto rule, alignment-map → pad frames.
    `tools/sevenzip.py` (extraction keeps a `.partial` on failure instead of deleting it);
    `Orc.decode_efm` (v38 command line with Orc's own `--log-file`).
  - Stage `efm-decode`: per-capture source checks (size; Archive MD5 for JSON/EFM; EFM MD5+SHA-256
    before/after), `.efm.7z` → `work/efm-decodes/`, project under `references/`, log/WAV/report
    validation, provenance JSON under `reports/`, `audio.efm_provenance` history. Space estimate from
    each capture's own field count. New run folder each time; verified decodes are kept on rerun.
  - Stage `efm-select`: re-hashes every latest WAV/report; unique Pareto winner auto-selected (note
    says so); otherwise blocked with the comparison table until an operator passes `capture` + a
    note (≥ 8 chars). Records `audio.capture`, `audio.pad_frames` (from `stack.alignment_map` in the
    saved project order), `audio.capture_selection` (+ history) and artifact `ld_native`.
  - Intake plan now: inventory → (stack-reference ∥ efm-decode) → efm-select; `--no-efm`; EFM steps
    are left out when the inventory/catalog says the episode has no raw EFM.
  - **Finding 0003**: v38's provenance parser and its report table read "missing sections" from
    different labels, so v38's auto-selection likely never fires on real reports (fail-safe). fstk
    reads both; owner to confirm the label from one real report.
  - Not ported (deliberately): v38 `efm_provisional.py`/`bind_efm_provisional.py` (decode while the
    download continues). The engine already runs `efm-decode` as soon as inventory passes; a
    download-overlapped decode can be added as a separate stage if the time saving matters.
- **S2-CP4 — delivery QC report.**
  - `qc/gates.py` (pure): PAD-aligned single-black rule, stream inventory, four-point input/output
    seek test, SRT timeline, retime-gap status (LIMIT never PASS), allowed-skip/unverified summary,
    review intervals, Markdown. `FFmpeg.blackdetect_decode` (one sequential decode: frame count from
    `-progress`, decoder errors from FFmpeg's own `[error]` level tags) and
    `FFmpeg.audio_window_seconds`.
  - Stage `qc-report` (review `delivery`): writes `reports/qc-<run>.json|.md` every time, then fails
    unless all hard gates pass and nothing required is unverified, so a delivery approval cannot be
    recorded on a failing report. Measured `qc.*` values commit only after approval. New registry key
    `qc.delivered_bytes` (v38 had it; it was in `legacy`).
  - **Not ported yet (reported SKIP → unverified, so QC cannot pass):** replacement identity
    (`verify_pad_identities`), absolute A/V (`av_check_output`), DVD-free sync
    (`ld_only_sync_check`), between-track sync (`sync_check`). Tested against a real
    x265 Main10/FLAC Matroska built by FFmpeg (clean file: every ported gate PASS; a black frame at a
    PAD: FAIL + review interval).
- **S2-CP5 — review windows (PySide6, `ui/reviews.py`).**
  - `EfmCaptureReview`: every verified decode's metrics (best value per Pareto metric in green bold,
    ★ on the automatic pick, current choice marked), pad frames from the stack alignment map, A/B
    audition that keeps the playback position when you switch rows, "Go to" time, required note.
    "Choose selected capture" / "Accept automatic choice" write an `efm-select` plan that the main
    window runs (the stage re-verifies every WAV/report before recording anything).
  - `DeliveryReview`: QC report picker, color-coded gates, flagged intervals (double-click plays the
    deliverable from that point), standing warnings; Approve only for a QC report the engine is
    holding for review *and* with no failing/unverified gate; Reject whenever one is pending.
  - Main window: "EFM capture…" and "Delivery review…" buttons; delivery decisions in the Reviews tab
    route to the delivery window. QtMultimedia is created lazily (windows open without a media
    backend). Screenshots: `docs/screenshots/efm-capture-review.png`, `delivery-review.png`.
- **S2-CP6 — three more QC gates ported (only DVD-free sync remains).**
  - `qc/identity.py`: replacement identity for **every** repaired PAD (v38 sampled three) from one
    sequential 48×36 gray thumbnail decode (`FFmpeg.gray_thumbnails`, exact frame index, no seeking);
    v38 descriptors/thresholds (OpenCV INTER_AREA for the images, own ≥ 0.99, separation ≥ 0.10);
    reads v38's `rife-pad-replacements-local.tsv` layout (or artifact `pad_replacements`). Failing PADs
    become review intervals.
  - `qc/sync.py`: between-track drift (v38 `sync_check`) and absolute A/V through the picture map
    (v38 `av_check_output`: act-cut splitting, content-only offset model, no extrapolation beyond the
    sampled alignment path). DVD audio is decoded sequentially (never seeked); only fstk's own
    deliverable is window-seeked (`FFmpeg.pcm`). v38's act-cut tests ported; synthetic checks recover
    known lags/offsets and reject 400 ppm drift. Wrote down the A/V sign precisely (v38's "positive =
    audio content later (LATE)" reads both ways: positive = the sound belongs to a later DVD moment
    than the picture).
  - Registry: `qc.dvd_audio_map` (setting), `retime.end_black_ld` (v38 had both; they were in `legacy`).
  - QC integration fixture now uses a per-frame-distinct source (testsrc2 ⊕ cellauto) with
    replacement PNGs taken from the pre-encode source; swapped replacements fail identity.
  - Still not ported: DVD-free sync (needs the DVD-free audio timing stage that writes the report it
    verifies). Absolute A/V and between-track are unit/synthetic-tested only — no fstk stage yet
    produces `align_npy`/retimed 5.1, so they run end-to-end only on imported v38 episodes.
- **S2-CP7 — v38 commit, real-Orc evidence, DVD-free audio (owner session, 2026-11-21 evening).**
  - **v38 commit** (owner asked): `035ecc6` on branch `fromstuntokill-v15-app` (worktree of
    `Z:\ld-pipeline`), exactly the four findings-0001/0002 files; the rest of the owner's uncommitted
    V38 work was left untouched; `WORKFLOW_VERSION` not changed. Committed from the Linux VM with
    `core.autocrlf=true` (matches the index: LF blobs) and `core.createObject=rename`; the two lock
    files git could not unlink were removed after the owner granted deletion in `Z:\ld-pipeline`.
    v38 suite (non-GUI, container): 508 passed vs 505 on the same tree without the patch; the same 7
    environment failures (missing `dependencies/`, tkinter) in both.
  - **Real Orc evidence** (`tools/validate_v38_efm_evidence.py`, reads a v38 device episode folder;
    nothing copied into the tree): S01E20, Orc 2.11.1, 12 captures — rebuilt project byte-identical,
    log path binding passes, all six metrics equal v38's; unique-Pareto says "operator must choose"
    (the owner chose P2). Mac logs from S01E11/S01E13 (the quarantined cross-episode S01E10 evidence)
    parse fully and are **rejected** by fstk's log binding when presented as S01E11/S01E13 evidence.
    **Finding 0003 withdrawn**: real reports print both labels with the same value. Parser now prefers
    Part A's `Sections missing` (leading integer). A fresh Orc run could not be done from here: the
    capture share (X:/W:/`\\FILESERVER\media`) and `Z:\ld-pipeline-device` could not be granted to the
    session, and the device shell is a Linux VM (Windows `orc-cli.exe` cannot run there).
  - **`dvd-free-audio` stage** (`stages/dvdfree.py`, v38 `audio_timing_diagnostic --promote-dvd-free`):
    requires the recorded no-DVD choice and LD-only tracks; duration rate, ±1-frame PAD endpoint gate
    (blocks before writing), capture-pad AudioSkip, rate-corrected + exactly-sample-budgeted synced FLACs
    (new names per run), timing report; records the audio.* recipe, `deliverable.*` = LD only, artifacts
    `ld_corrected`/`ld_synced`/`audio_timing_report`.
  - **DVD-free QC gate** (`qc/dvdfree.py`, v38 `ld_only_sync_check`): wired into `qc-report`. With it,
    every QC gate is ported. New end-to-end test: no-DVD episode → dvd-free-audio → x265/FLAC deliverable
    → QC all PASS → awaiting-review → approval → `qc.*` committed.
  - Full review for the owner (built / pitfalls + questions / undefined / suggestions):
    claude.ai doc "FromStunToKill refactor review" (https://claude.ai/artifact/Ci9BWHzrisYntogaxoK4b2).
    Open question raised there worth checking first: EFMSink reports list pipeline warm-up/drain samples
    "carrying no disc data"; if they are in the WAV, the no-DVD duration model is off by ~1.3–2.5 frames.
- **S2-CP8 — shared multi-machine workspace (ADR 0002, owner asked while reviewing).**
  - Studied v38 `shared_workspace.py`: per-device folders `devices/<DEVICE>-<8hex>/` in the release
    tree, machine-local identity, "write only your own folder", explicit no-overwrite publications;
    no way to move an episode between machines.
  - fstk keeps state local and publishes to `profile.shared_root` (never the v38 release tree — refused;
    an existing device folder without an fstk marker is never written). `workspace/device.py`
    (identity beside the profile, ownership marker), `workspace/portable.py` (path tokens
    `{data_root}` `{media_root}` `{root:x}` `{source:x}` `{volume:x}`; new profile field `volumes`
    for disks several machines mount, e.g. a second PC's `media` disk), `workspace/shared.py` (content-addressed
    snapshots + `status.json`, presence, handoff with media inventory, adopt with hash-verified
    snapshot + fresh journal + source journal kept + media check, fork, reclaim).
  - Engine: refuses to run a handed-off workspace; publishes after every run (best effort, event
    `shared-publish`). Episode creation refuses an episode another device has active unless
    `--parallel`. An unreachable share never blocks local work.
  - Approvals travel and stay valid: reports/references travel byte for byte, approval evidence paths
    are re-pointed; manifest/journal/approval paths are tokenised.
  - CLI `fstk share device|status|publish|handoff|adopt|reclaim`; doctor shows the share read-only;
    picker "Other devices" column + "Adopt from other device"; main window "Hand off…" and a
    read-only banner when handed off. Screenshot `docs/screenshots/picker-shared.png`. README section.
  - Tests: two (and three) simulated machines sharing one folder incl. a volume mounted at different
    paths, tampered snapshot, existing workspace, media missing/different, v38 tree guard, CLI, GUI.
  - Not done: importing v38 `devices/` workspaces (the in-flight import task); real two-machine run
    over SMB (Windows ↔ macOS) is untested.

---

## 2026-11-21 — Session 1 summary (read this first)

**State at hand-off:** 191 tests pass, ruff clean. Developed in a Linux container (Python 3.13,
ffmpeg with libx265; no vspipe/Orc/Windows), synced to `Z:\FromStunToKill` with checksum
verification. v38 untouched. No git repository was initialized and nothing was committed.

**Built:** core (identity, fingerprints compatible with v38, atomic IO, locks, redaction) · typed
machine profile + v38 converter · declared manifest registry, journaled store, lossless v38
import/export (all 19 real manifests) · process runner · ffmpeg/Orc/VapourSynth adapters ·
space gate · stage framework · approvals bound to evidence · workflow engine (DAG, resources,
verify-before-commit, deferred commit for reviewed stages, fingerprint-verified resume) ·
stages `dvd-probe`, `stack-reference`, `stack-render`, `cadence-evidence`, `encode-final`, `remux` ·
ported math (cadence, cadence repair map, fade fit, audio timing, retime candidates, PAD audit) ·
CLI · PySide6 shell.

**Needs the owner:**
1. `docs/findings/0001` — v38 audio-rate intercepts carry a drift-proportional origin bias
   (≈ +26 ms at 864 ppm) from window-start referencing; decide the convention.
2. `docs/findings/0002` — v38 Windows AVS `Trim(start, -tail)` keeps only *tail* frames; a
   one-line v38 fix is suggested if you keep that line.
3. Run `cadence-evidence` on Windows VapourSynth against a v38 AviSynth TFM log (Phase 4 exit).
4. `git init` + first commit of `Z:\FromStunToKill` when you are happy with the layout
   (`.gitignore` already excludes `.fstk-local/`, device data and media).
5. Housekeeping: `.fstk-local/` holds the v38 snapshot tar and the last sync tar (safe to delete).

---

## 2026-11-21 — Session 1 (Claude, unattended overnight build)

**Goal:** begin the clean-sheet refactor per `docs/archive/REFACTOR-PLAN-2026-11-20.md`; build as much as possible
without owner input. v38 treated as read-only reference.

### Setup
- v38 snapshot (code, tests, docs, small device data; no media, no `.git`) taken to
  `.fstk-local/v38src.tar` (gitignored) and unpacked in the dev container for reference.
- v38 suite baseline in the container: **512 passed, 11 skipped**; the 13 Tkinter test modules
  cannot be collected without tkinter.

### Done
- **Phase 0 scaffold:** `pyproject.toml` (src layout, `fstk` + `fstk-gui` entry points,
  extras `gui`/`dev`), ruff + pytest config, `.gitignore` (no device data/media in tree),
  `AGENTS.md`, this log, `a temporary crosswalk of the former application's Python/PowerShell
  files (later retired when the porting backlog was superseded).
- **core/**: `errors`, `identity` (series registry DS9/VOY/TNG; DS9 keeps v38 un-namespaced
  paths), `hashing` (full + head/tail fingerprints, **byte-compatible with v38
  `local_source.fingerprint_file`** so imported capture fingerprints can be re-verified),
  `fsio` (atomic write with Windows sharing-violation retry from v38 `manifest_io`, lost-update
  guard, exclusive create, canonical JSON, BOM/UTF-16 aware decoding, owner-reporting lock
  files that are never broken automatically), `timeutil`, `redaction`.
- **config/profile.py**: typed machine profile `fstk-machine-profile-v1`; per-episode layout
  (`data_root/episodes/<SERIES>/<CODE>/{manifest,logs,plans,reports,evidence,...}` and
  `media_root/<slug>/{stack,master,audio,subs,out,probe,scripts,...}`) with per-root volume
  overrides; v38 root names kept (`avs` → `scripts`); v38 `machine.json` converter (drops
  AviSynth keys, maps `darwin`, explains every change).
- **manifest/**: declared field registry (every v38 field with type/unit/kind/minimum;
  `None` and empty strings are never values; tracks rule: `ld` present and first), `Manifest`
  model with per-value provenance (actor, stage, evidence fingerprints, origin), artifact
  specs that cannot escape their root, journaled `ManifestStore` (lock → verify base →
  atomic write → append `journal.jsonl` with old/new per field; `expect_sha256` refuses
  decisions made against a stale manifest; `verify()` detects edits outside the store),
  lossless v38 import/export.
- **Tests:** 73 passing (unit + characterization). All 19 real v38 manifests (S01E12, S01E18,
  S01E20 and their 16 `.bak` copies, plus the template) round-trip; fixtures are redacted.

### Decisions
- Manifest = declared values with provenance + journal instead of free-form sections + `.bak`
  files. Reason: every measurement must be traceable to evidence so approvals can be
  invalidated when inputs change, and history must not depend on snapshot sprawl.
- v38 null/""/[]/{} placeholders import as **unset**. Equivalence for round trips is defined
  modulo those placeholders.
- Profile stays JSON (stdlib read/write); TOML was considered but needs a writer dependency.

### Progress checkpoints
- **CP1** — Phase 0/1 done (73 tests). Owner asked mid-session that the development flow be
  logged in the project for handoff → added `AGENTS.md` + this log; synced to `Z:\FromStunToKill`
  via `.fstk-local/fstk-sync.tar` extracted with `--overwrite` (nothing on the device is deleted).
- **CP2** — Phase 2 foundations (114 tests):
  - `tools/process.py`: single subprocess runner (own process group; \n and \r line splitting
    for ffmpeg progress; redacted logs; timeout/cancel stop the whole tree; `vspipe | ffmpeg`
    pipelines with per-stage return codes). Replaces v38 `_run_child`, `streamutil`,
    `Invoke-LdFfmpeg`.
  - `tools/ffmpeg.py`: probe, decode-counted frames, full null decode with error capture,
    **packet scan + seek refusal for non-monotonic sources** (the DVD `-ss` trap is now enforced
    by code), `frame_selection_chunks` (v38 tests ported verbatim, 6 pass).
  - `tools/orc.py`: v38 refresh-report parsing, Orc reference decision, render-evidence
    validation ported verbatim via AST extraction; v38 tests ported (9 pass); thin `Orc` wrapper
    (`refresh` never renders; `process_project`).
  - `workspace/space.py`: space gate + cross-process reservation ledger (v38 logic) with a
    context-manager reservation.
- Device VM note: the device-side Linux VM has Python 3.10 only, so tests run in the dev
  container, not on the device. Real Windows runs are still owed.

- **CP3** — architecture core (135 tests):
  - `stages/base.py`: `Stage` with declared `requires` (ValueSet, ValueIs, ArtifactExists,
    CapturesAtLeast, ApprovalCurrent, Custom), `writes`, `writes_artifacts`, `resource`,
    `review`; `plan → run → verify`; stages *propose* measurements, never write the manifest.
  - `evidence/approvals.py`: immutable APPROVED/REJECTED records with required note, bound to
    evidence fingerprints + manifest values; `status()` → approved/rejected/stale/missing/historical.
  - `workflow/engine.py`: DAG validation (cycles, unknown deps/stages), per-resource
    concurrency, space reservation per step, **commit only after verify passes** (one
    journaled transaction with input/output fingerprints as evidence), review gating of
    dependents, fingerprint-verified resume with downstream invalidation, refusal to reuse a job
    id for a different plan, durable `state.json`, event stream for UI/CLI.
  - First real stage `dvd-probe` (streams, packet order → seek policy, decode-counted frames,
    SHA-256) with an end-to-end engine test on synthetic MPEG-2/AC-3.
  - `cli/main.py`: `fstk profile init|import|show`, `fstk manifest import|show|verify|history`,
    `fstk stages`, `fstk docs stages` (→ `docs/stage-reference.md`), `fstk run`, `fstk status`,
    `fstk doctor` (new cross-platform read-only doctor in `tools/doctor.py`).
  - Verified by hand: real S01E20 manifest imports through the CLI (18 values, 58 measurements
    correctly unset).

- **CP4** — media algorithms, first batch (153 tests):
  - `tools/port_v38.py`: mechanical, provenance-stamped porter for pure modules and their
    unittest methods (keeps ported logic verbatim; only lint-safe fixes, e.g. `zip(strict=True)`).
  - `media/cadence.py` (v38 `cadence_analysis.py`, 3 v38 tests), `media/fade_fit.py` (fit and
    pairing verbatim; detectors split into pure log parsers; caught and fixed my own
    `blackdetect d=` mismatch against v38 with a test), `media/audio_timing.py` (duration/PAD
    model, resampler chains, envelope correlation, Theil–Sen, sample plan; all 8 v38 tests).
  - **Finding 0001** (`docs/findings/0001-audio-window-reference-bias.md`): an end-to-end
    synthetic validation of the audio-rate method showed that v38's window-*start* referencing
    biases the fitted A/V origin by ≈ drift × 25 s (+26 ms at E07-like 864 ppm); window-centre
    referencing removes it. Slope unaffected. Not applied to ported code — needs owner decision;
    relevant to v38's blocked "origin convention".

- **CP5** — more ports + UI shell (170 tests):
  - `media/retime.py` (v38 `retime_break_candidates.py` minus its manifest-marker check, which
    approvals replace; 10 v38 tests), `media/pads.py` + `tools/orc_project.py` (v38 `pad_audit`
    pure parts; 4 v38 tests + parser tests on the real S01E18 `.orcprj`).
  - `ui/services.py` (UI-agnostic API: episodes, manifest rows with provenance, jobs, pending
    reviews, `decide()` bound to the exact evidence listed, `run_plan`) and `ui/app.py`
    (PySide6 shell: episode list, Manifest/Jobs/Reviews tabs, plan runs on a worker QThread with
    live engine events and cancel, approve/reject dialogs requiring a note). Screenshot:
    `docs/screenshots/app-shell.png`. pytest-qt smoke test runs offscreen.
  - Engine now writes `plans/<job>/plan.json` and records each step's stage id in state.
  - Sync procedure hardened after a stale-read incident (the device received the previous
    tarball once): every sync is now checksum-verified on the device before extraction.

- **CP6** — Orc stack stages (178 tests):
  - `tools/orc_project.build_stack_project` (v38 builder made pure; template shipped as package
    data; 2/6/12-capture generation tested and parsed back).
  - `stages/stack.py`: `stack-reference` (refresh loop ≤3 passes, Orc `suggestedReference` only,
    refuses to silently replace a recorded reference or frame count; records reference,
    alignment map, `stack.frames` = coverage sum, fit stats — v38 had to re-parse its own
    Markdown report for these) and `stack-render` (requires an explicit space estimate + basis,
    refuses to overwrite a master, validates Orc evidence against an independent decode count,
    human review gate `stack-render`). Tested end to end through the engine with a fake Orc that
    exits non-zero on success, an unstable-recommendation case, and a frame-count mismatch.
  - Sync: a second stale delivery was caught by the checksum guard; each sync now stages a
    uniquely named tarball.

- **CP7** — cadence map (182 tests):
  - `media/cadence_map.py`: v38 `build_map.ps1` repair-set rules ported to Python (they were the
    Windows measurement authority), cross-checked against `media/cadence.analyze_tfm_rows` on a
    synthetic log with an interlaced insert, the 65–80 mic band and an unmatched frame;
    `ivtc_vpy_script` = v38 `build_map_vpy.render` with an optional in-script assertion against a
    *measured* frame count. I deliberately did **not** add a TDecimate frame-count formula
    (partial-cycle behavior unverified → would be an invented convention).
  - **Finding 0002** (`docs/findings/0002-avisynth-negative-trim.md`): v38's Windows AVS line
    `Trim(start, -tail)` returns *tail* frames (AviSynth negative = frame count, confirmed in the
    AviSynth+ docs), so the Windows path cannot complete an episode with `tail_trim > 0` (QC gates
    would catch it). Includes a one-line fix suggestion for the owner's v38 line.

- **CP8** — cadence stage (187 tests):
  - Engine: values proposed by a stage that declares a `review` are now held in job state and
    committed only when the approval is current, with the approval record attached as evidence
    (v38 parity: cadence/trim metrics were recorded only after visual approval).
  - `tools/vapoursynth.py` (vspipe→FFmpeg full decode via the shared runner; macOS DYLD env;
    v38 TFM-log script) and `stages/cadence.py` `cadence-evidence`: full-decode count must equal
    `stack.frames − audio.pad_frames`, TFM log must have exactly that many contiguous rows, both
    repair-set implementations must agree; stale TFM logs are moved aside (TFM appends), never
    deleted; the stage creates the probe folder TFM itself would not. Review `cadence-review`.

- **CP9** — final encode (189 tests):
  - `media/encode.py` (v38 x265 recipe verbatim, `-aspect` DAR from SAR, encoded-stream checks;
    expected raster now taken from the stack master instead of v38's hard-coded 768×484) and
    `stages/encode.py` `encode-final`: script frame count must equal `video.frames`; encode to
    `.tmp.mkv`, full verification (profile, pix_fmt, rate, raster, decode-counted frames, clean
    full decode, duration ±2 ms) **before** moving into place; never overwrites; `encode` review.
    Integration test runs the real libx265 recipe on a synthetic y4m and passes every check.
  - `tools/vapoursynth.py`: `info()` (`vspipe --info` parser) and `encode()` (vspipe→FFmpeg).

- **CP10** — remux (191 tests): `media/remux.py` + `stages/remux.py` (v38 recipe: stream copy,
  LD stereo default, 5.1/SRT non-default from their own retimed files, `language=eng`,
  `-max_interleave_delta 0`, packet-MD5 identity per copied stream, write to `.tmp` and move
  only on pass; requires the `encode` approval; `remux` review). Real-media test with
  H.264 + FLAC + AC-3 5.1 + SRT, plus a test proving an over-long audio track (cut by `-t`) is
  caught by the identity gate.

### Next steps
(updated at each checkpoint)
0. Cadence follow-ups: side-by-side raw/TFM review GIFs (v38 `build_cadence_review_assets.py`),
   motion trace stage (v38 `build_motion_trace.py`), IVTC encode-script stage using
   `ivtc_vpy_script` with `expected_frames = video.frames`. **Owner/Windows:** run
   `cadence-evidence` on a real episode on Windows VapourSynth and compare against v38's AviSynth
   TFM log (period-5 %, unmatched, combed spans, frame count) — original refactor-plan exit.
1. EFM decode stage (v38 `efm_decode.py`, `decode_efm_captures.py`, `verify_efm_capture.py`) and
   capture selection as a review.
2. VapourSynth cadence/map stage (v38 `build_map_vpy.py`, `build_motion_trace.py`) — this is
   where the Windows VapourSynth re-validation (archived refactor plan §7.3) happens.
3. Encode/remux/QC stages (v38 `encode_episode_mac.py`, `remux_padfixed_mac.py`, `qc_report.py`).
4. Episode intake stages (local source inventory, Archive download in Python).
2. Wrap them as stages (intake/local-source, stack reference/render via Orc, EFM decode,
   cadence map on VapourSynth, encode/remux, QC).
3. PySide6 shell over the engine's event stream.

## CP16 — 2026-11-22 S01E20 smoke run (unattended)
Full no-DVD chain passed on a 100 s real excerpt (4:2:2 10-bit HEVC out). Fixed: PAD payload fps made output variable-rate
(real bug); QTempGaussMC option spelling is version dependent; smoke auto-approves review gates (labeled) and gained
`--repair pp2` / `--rife-standin`. Missing on the device VM: `resize2` plugin, RIFE. See `docs/smoke/SMOKE-2026-11-22-S01E20.md`.

## CP17 — 2026-11-22 tool requirements: ranges + probes, not exact pins
`fstk.tools.requirements`: minimum (FAIL below), tested_up_to (WARN above), capability probes (ffmpeg libx265 + yuv422p10le,
VapourSynth plugins incl. `resize2`, QTempGaussMC API), pinned drift for Orc / RIFE model / x265. Every engine run writes
`reports/tool-versions.json` (history extends only on change) and emits `tool-version-drift`. Shown in `fstk doctor`.
No binaries are vendored (size, GPL redistribution for x265 builds, per-OS builds); a fetch/lock step is still open.

## CP18 — 2026-11-22 quality layer (video-quality, audio-quality, episode-report)
Owner list implemented under the rule *grain is paramount, DVD is never a pixel source (only cut-PAD frames, crop/aspect locking)*.
- `video-quality` (after pad-repair; encode follows): levels vs DVD (black/white/mid) + clipping, active-area crop and SAR/DAR lock,
  chroma-noise / cross-color metrics with **metric-gated chroma-only denoise** (luma bit-identical, proved), dropout map with
  concealment **only from LD neighbor frames** (real pixel patches, integer even MVs, accepted only if ring match ≤ grain-expected
  cost and patch/ring grain ratio in (0.7, 1.4)), hybrid-cadence plan (advisory; timecodes file when video-origin stretches exist).
  Output: `finish_script` (stale-guarded) which `encode-final` prefers; `quality.dar` becomes the encode `-aspect`.
- `audio-quality` (before remux): click/gap detection per channel, **short** defects only filled by least-squares LPC (order 32),
  longer/ambiguous reported; bit-identical elsewhere (`ld_audio_finished` FLAC only if repaired); channel/phase/LFE/swap checks,
  R128 loudness + true peak (reported, never normalized), DVD 5.1 lossless-path record, subtitle timing vs speech envelope.
- `episode-report` (after qc-report): one JSON/markdown report (verdict CLEAN / REVIEW / FAIL), written next to the deliverable
  (`<name>.quality.md`) and to `reports/`, plus a contact sheet of the worst moments (leftover dropouts, QC intervals, concealed
  dropouts, audio defects left). Shown in the delivery review dialog as the "Episode quality report" tab.
- Not done: hybrid *delivery* (59.94p/29.97p segments + Matroska timecodes) — needs mkvmerge and Windows validation; QC gates assume CFR.
  Encoded-stream color-tag check (`geometry.check_colour_tags` on the delivered file) is not yet wired into QC.

## CP19 — 2026-11-22 lossless stack master
- The Orc stack master was ProRes HQ (`mov-prores`). It is not a QA-only copy: cadence, trim, PAD repair, quality and
  the final encode all read it, so it was a lossy generation ahead of the final x265 encode. The generated Orc project
  now forces `ffmpeg_format: mkv-ffv1` (decode-orc's lossless FFV1/Matroska sink; an old ProRes template is corrected
  and its `prores_profile` dropped), the master is `<code>-stack-master.mkv`, and `stack-render` fails when the
  rendered master's codec is not FFV1. `episode-report` flags an episode whose master is still lossy (re-render).
- Not verified here: the installed Orc build's acceptance of `mkv-ffv1` (Windows only); the render check fails closed.

## CP20 — 2026-11-22 video-origin stretches at constant 23.976p, operator frame fixes, DVD as opt-in
Owner decisions: one constant output rate (the 23.976 film rate); video-origin stretches use the nearest real
frames by default with interpolation as a per-stretch choice; frame fixes chosen from the contact sheet; the DVD
only as a reviewed, opt-in source with side-by-side and in-context previews.
- `fstk.media.hybrid` rewritten for CFR (no VFR/timecodes, no mkvmerge). `cadence-evidence` classifies cycles,
  runs a field-difference pass on candidate stretches and keeps film plates under video overlays as film
  (telecine field repeats measured on quarter-size fields so grain/noise does not swamp motion; checked on the
  S01E20 master, a synthetic plate+overlay, telecined film and true 60i). `hybrid_plan` artifact.
- IVTC script: after TDecimate, video cycles are replaced by bob frames 0,2,5,7 of every 10 (nearest, real
  pixels; QTGMC bob when QTGMC repair is used, znedi3 otherwise), source frames 0,1,2,4 of every 5 for native
  29.97p, or MVTools FlowFPS frames (interpolate). Always 4 per cycle; verified on real VapourSynth (exact frame
  identity, film cycles untouched, probe tags). `video.hybrid_choices` per stretch; `stretch-preview` renders
  side-by-side clips; GUI tab "Video-origin stretches" records the choice and plans a fresh encode.
- `frame-fixes` (after pad-repair; chain = encode script → PAD splice → operator fixes → finishing):
  interpolate (1–3 frames, refused across a cut), ld-patch (region from the neighboring clean LD frame), dvd
  (whole frame or region; PAD-borrow registration + color match), leave. Grain of rebuilt frames is measured
  and flagged. `fix-preview` renders captured/fixed strips (DVD conformed beside LD) and, up to 2 s, in-context
  clips. GUI tab "Frame fixes". Verified on real VapourSynth (untouched frames identical, region bounds exact).
- `encode-final` numbers re-encodes (`-r2`, …) instead of refusing; nothing is overwritten.
- Bug fixed: the IVTC tail trim kept one frame too many (`std.Trim` last is inclusive). video-trim's count check
  refused it, so nothing wrong was encoded; every v38 episode had tail_trim 0.
- Not built: re-stacking a range without the damaged capture (needs Orc on Windows); RIFE for frame fixes and
  stretches (MVTools is used; RIFE remains the PAD engine).

## CP21 — 2026-11-22 ready for the first real Windows run
- `docs/archive/WINDOWS-RUN-2026-11-22.md`: a historical runbook for DS9:S01E20 (setup → smoke → create → intake → delivery
  → review, and what to send back per failure). `tools/windows/setup-fstk.ps1` + `make_profile.py`: Python 3.12
  venv outside Z:, `pip install -e .[gui,media]`, profile from the v38 machine.json with the venv's vspipe, doctor.
- `media` extra: VapourSynth R82 and every plugin from PyPI wheels (all exist for win_amd64, checked, resize2
  included).
- `stack-render` always renders the lossless master to `<code>-stack-master.mkv` from a copy of the stack project
  with the sink forced to FFV1; an imported v38 ProRes master is left untouched; an existing lossless master with
  the right frame count is reused instead of re-rendered. Master estimate 500 KB/frame (FFV1 measured 415 KB on
  S01E20; ProRes was 287).
- `fstk episode dvd <ep> --find | --file | --none`: a fresh episode can now record its DVD (there was no way).
- Archive downloader: a complete file unchanged since a matching *verified* download-manifest row is accepted
  without re-hashing (a 12-capture item is ~1 TB of MD5); changed files are still hashed.
- `fstk smoke` takes tool paths from the machine profile first (RIFE/Orc are not on PATH on Windows).
- Parked: the residual-damage map + masked RIFE fill. Real S02E01 TBC JSON: dropouts in 3641 of 166048 fields per
  capture, median 17 samples; mapping capture fields to stack frames needs Orc's frame-map + alignment semantics,
  to be confirmed on a real render first.

## CP22 — working folders off X:, setup script Python lookup
- fstk writes only to local, owner-chosen folders: default `~/FromStunToKill/{data,work}` (`FSTK_HOME` overrides),
  per-kind override (`roots.out` for finished files). `fstk profile folders`, app **Folders…**, `setup-fstk.ps1
  -DataRoot/-MediaRoot/-OutRoot`. `change_folders` refuses to move a root that already holds episode work (force overrides).
- `fstk smoke` sandbox defaults to `~/FromStunToKill/smoke`. X: and Z:\Video are read-only inputs.
- setup-fstk.ps1: first Windows run failed (`py` not on PATH right after the winget install); now locates a real
  CPython 3.12 by full path (py launcher, then the standard install folders, PATH refreshed), and uses it for the venv.
- 414 tests, ruff clean.

## CP23 — From local folder… reaches shares
- Picker's "From local folder…" is now a dialog: type/paste any path (mapped drive, `\\server\share`), Browse, or start from
  `sources.downloads_root`; a folder of episodes lists the capture folders (≤2 levels) under it to choose from.
  `find_capture_folders` in `workspace/local_source.py`. Validation itself never blocked network paths.

## CP24 — progress, pause/resume
- `workflow/progress.py`: `ProgressTracker` (per-step %, weighted overall %, ETA only with a basis: the step's own rate,
  recorded history, or speed measured on this run), `Timings` (median of the last 9 durations per stage, `<data>/timings.json`),
  `describe_job_state`. Weights default to rough per-stage seconds until real timings exist.
- GUI: **Progress** tab (overall bar, per-step checklist with bars/time/message, indeterminate "working…" where no honest %
  exists), window title "% — step", Windows taskbar progress (ctypes ITaskbarList3; yellow paused, red failed),
  desktop notifications (tray) for review-needed / failed / complete (toggle), saved-state status line so progress survives
  closing the app.
- **Pause/Resume**: `tools/process.PAUSE` suspends running tool trees (psutil: SIGSTOP / NtSuspendProcess) and Python stages
  wait at `ctx.report`/`check_cancel`; the engine starts no new step while paused; paused time is excluded from elapsed/ETA;
  cancel while paused releases and stops. `psutil` is now a dependency.
- Bug fixed: `PlanWorker.engine` was only set after the run finished, so Cancel never reached a running plan. `run_plan(on_engine=)`.
- Real fractions: `tools/progress_lines.LineProgress` parses vspipe `Frame: n/total` (vspipe now run with `-p`; format confirmed on
  the device VM), ffmpeg `frame=`/`time=`/`out_time_us` and generic `NN%`; wired into encode, encode verification,
  cadence TFM + film-plate, QC decode, stack render and EFM decode (Orc's own output format is unconfirmed: best effort, otherwise
  the bar stays indeterminate).

## CP25 — Remove episode
- Left of the episode list: **Remove…** → dialog (None = project only / Just the project files / Everything), then an
  "Are you sure?" box (Remove / Cancel, Cancel default). `workspace/removal.py`: `plan_removal`, `remove_episode`.
  Project record goes last; every path is checked to sit inside its base (data_root, media_root or the output override,
  downloads_root) before anything is deleted. Captures chosen with "From local folder…" and the DVD are never deleted
  (Everything only removes a download fstk made in downloads_root). Refused while a plan runs or the episode is handed off.

## CP26 — disk-space Refresh
- Progress table: a Refresh icon (between Time and "What it is doing") on every step blocked by the disk-space check.
  One click re-measures free space for ALL such steps (`Engine.recheck_space`): those that now fit go back to pending (a running
  engine launches them straight away; otherwise the next run does); still-short ones get the new numbers in their message.
  With no run active it edits the saved job state under the job lock (`recheck_space_offline`). Steps blocked for other reasons
  are untouched. Events `step-unblocked` / `space-rechecked`.
- CP26 follow-up (first real use): refresh icons showed on every row (Qt force-shows direct cell widgets: now inside a
  container); "lock held" when the job is running in another window: friendly message, saved state followed live
  (`job_runner`, 3 s watch, running steps shown as running instead of interrupted).

## CP27 — logging and debug bundle
- `core/applog.py`: rotating `fstk.log` (5×5 MB) under `<home>\logs` — GUI actions, every engine event (progress every 30 s),
  every tool command + exit, warnings/errors, uncaught exceptions (main and threads) with tracebacks, Qt warnings;
  `fstk-crash.log` via faulthandler for hard crashes. Started by the GUI and the real CLI (not by tests).
- `diagnostics.py` / `fstk bundle` / GUI **Save debug bundle…** + **Open logs**: zip of logs, environment (doctor, versions,
  free space, admin?), profile, ledger, timings, and per episode manifest, plans, job state, tool logs (tail-capped);
  home folder → `~`, user name → `<user>`; no media.

## CP28 — restart-safe progress
- Closing the window mid-run asks, then stops the run cleanly (tools ended, state saved) instead of orphaning it.
- `efm-decode`: a stopped run is no longer recorded as a failed capture; the unfinished capture's partial files are removed (markers also let the next start sweep leftovers from a hard kill); captures already verified are saved to `reports/efm-decode-progress.json` and adopted by the next run, so only the rest is decoded.
- `stack-reference`: each finished Orc refresh pass is saved in scratch (keyed by project text + capture sizes/times) and reused after a restart.
- Still restarts from the beginning of the step: encode, cadence, QC and other single long processes.

## CP29 — Settings window, output settings (defaults + per episode)
- `fstk.config.output`: six software encoders (x265 10/12-bit, x264 10/8-bit, SVT-AV1 10-bit, FFV1). x265 always
  `-tune grain`; color range always limited; average-bitrate mode = two passes (x26x only). Audio: LD stereo
  (FLAC default) · DVD 5.1 when present (FLAC default) · lossy compatibility stereo (AAC 256 default, owner: on).
- Defaults in the profile (`output`), per-episode groups in the manifest (`settings.output`, whole-group override).
- `encode-final` uses the effective settings, records `deliverable.video_encoding` (QC checks codec/profile/pix_fmt
  against it). `remux` encodes non-FLAC tracks to their own files first, stream-copies them (identity proof kept),
  records `deliverable.audio_layout`; LD stays a:0 and DVD 5.1 a:1, compatibility last. QC follows both records;
  older deliverables keep the original x265/FLAC expectations.
- UI: Settings… (General, Folders, Video, Audio, Output, Processing, Tools, Logging) with a scope switch; saving
  episode settings for an encoded episode offers a re-encode plan (encode → remux → QC → report).
- App prefs in the profile (`ui`): operator name, notifications, catalog interval, log level, tool priority
  (below normal by default).
- Known: a lossy codec on the *main* LD track adds encoder priming delay (AAC ≈ 21 ms); the A/V gates would catch
  it. Container stays MKV (MP4 not offered). Queue system is next.

## CP30 — Episode queue
- `engine.HEAVY`: one heavy (compute/GPU) job at a time across every run in the app; a run holding it may run
  its own heavy steps; waiters are served by queue position; `step-waiting` event names the holder. Downloads
  and prep never wait. A paused engine with nothing running now waits instead of ending its run.
- `workflow/queue.py`: `QueueStore` (`<data>/queue.json`; running items return to queued on load) and
  `QueueRunner` (2 items at once, one per episode, later items of an episode held until earlier ones are done;
  review/blocked/failed are flagged and skipped; Retry resumes the same job; plans written at start).
- Queue tab: Add to queue (intake / delivery / both / re-encode / several episodes), reorder, retry, stop item,
  remove, clear finished, sleep when done (1-minute grace, cancellable). Closing the app shuts the queue down and
  it resumes on the next start.

## CP31 — deep-review fixes, volume advice, sync-gate uncertainty, override flag, tooltips

Source: `DEEP-REVIEW-1` (project doc). Defects A1–A5 reproduced, then fixed with regression tests in
`tests/unit/test_review_fixes.py`:

- Damaged JSON (profile, queue, caches, progress files) now raises `JsonFileError` (an `FstkError` that is also a
  `ValueError`) naming the file, instead of crashing a window. Queue and profile keep a rolling `.bak`; a damaged queue
  is moved aside as `*.bad-<stamp>` and the app starts clean.
- Queue: three-way merge on save so two windows cannot overwrite each other; single queue runner per machine via
  `queue-runner.lock`; removing an episode is refused while a job runs or the queue holds it (and the queue drops it
  after removal). `_resume_queue` was missing in `ui/app.py` (a saved running queue would have crashed start-up).
- pid liveness uses process start time (`ptime`) so a recycled pid is not mistaken for the lock owner.
- Space block messages end with a concrete suggestion (`workspace/volumes.py`: measured needs from v38; network and
  removable drives are never suggested). The Settings Folders page shows the same advice; the main window warns once at
  start-up when a folder sits on a drive that cannot hold the work.
- Between-track sync gate: limits unchanged (|slope| ≤ 30 ppm, rms ≤ 40 ms). New `slope_verdict` uses the fit's own
  standard error (2σ, 6 ppm margin): pass / marginal / fail / ambiguous. A marginal or ambiguous result is re-measured
  automatically with more windows (`more_sync_points`); the limit is never relaxed. Note for the review's wording:
  E09's +34.7 ppm *failed* v38's gate and was fixed by rate refinement; 4.7–38.2 ppm is the feasible window, not an
  accepted slope.
- Episodes with their own output settings show a flag in the main window (what differs, who, when, and whether the
  defaults changed since). Every interactive control now has a hover tooltip (`ui/tips.py`); `tests/unit/test_tooltips.py`
  fails when a new control is added without one.

## CP32 — one folder, three launchers: install, check, start (Windows, Apple Silicon Mac, Linux)

Owner request: unzip the app (or put it on a share several computers use), start the launcher for the system,
dependencies are checked, installation prompts run, work can begin.

- `src/fstk/install/` (`discover`, `providers`, `wizard`) and `fstk setup [--yes --no-prompt --no-install --check]`:
  find tools in PATH / known per-OS locations, offer package-manager installs after showing the exact command,
  never auto-install Orc or RIFE (version-pinned; guidance only, Orc Flatpak wrapper on Linux), choose a libx265 FFmpeg,
  keep a valid profile and only repair what is missing, check free space with the volume advice, then run the doctor.
- `tools/fstk_launch.py` (stdlib only) builds a **per-machine** venv outside the app folder (no shared venv across OSes),
  `PYTHONPATH=APP/src`, bytecode cache per machine; modes gui/setup/check/cli/env/reset-env. Launchers:
  `FromStunToKill.cmd` + `tools/launch.ps1`, `FromStunToKill.command`, `FromStunToKill.sh` + `tools/launch.sh`; each finds
  Python 3.12–3.15 or offers a sha256-verified python-build-standalone 3.12 under the machine folder.
- VapourSynth on Mac: GitHub search showed the plugin work already exists upstream (community build repos archived in
  favor of PyPI; upstream publishes macOS arm64 wheels, including TIVTC v4). Earlier "no mac wheel" claim was wrong
  (checked the wrong platform tag). Decision: **no source builds**; the tested set is pinned for all platforms in
  `vendor/vapoursynth-plugins/LOCK.json` and the ten unmodified macOS arm64 wheels (~49 MB) are vendored with sha256s
  and provenance (README there). Needs macOS ≥ 15.
- Tests: `tests/unit/test_install.py` (24). Verified here on Linux: clean-HOME env creation + setup, shell-launcher Python
  download path (checksum + unpack). **Not verified (no access to the machines):** the PowerShell launcher, any macOS run,
  installing the vendored wheels on a Mac, Flatpak wrapper, `winget`/`brew` installs, exec bit on SMB shares.

**Repository moved (CP32).** Owner decision: the main git repository is now `W:\FromStunToKill` (= PC-B's
`C:\Swap Folder\FromStunToKill`, shared with the Mac and the folder the launchers run from); `Z:\FromStunToKill` is the
backup copy. Flow: commit in W:, then `git push backup main` (Z: has `receive.denyCurrentBranch=updateInstead`, so its
working tree follows). GitHub (`fromstuntokill-app`) is pushed from W: when the owner asks. History is preserved (W: was
cloned from Z: at c4df2da, then the CP32 work was committed on top).

## CP33 — the Mac's missing dependencies: install what is safe, make the rest findable

First `check` on the M5 Mac: 32 passed, 0 failures, 4 warnings (`vs_plugin_dir`, `rife_engine`, `rife_model_dir`,
`sevenzip`). FFmpeg, FFprobe, vspipe and Orc were all found, and every `vs plugin <ns>` probe passed — the vendored
macOS arm64 wheels load on macOS 27. Causes and fixes for the four warnings:

- `vs_plugin_dir` was **dead**: nothing in `src/` ever read it (a leftover from the AviSynth era; the plugin wheels
  in fstk's own environment autoload, and what actually matters is the per-namespace probe in
  `tools/requirements.py`). Removed from `KNOWN_TOOLS`; `config/profile.py` gains `RETIRED_TOOLS`, dropped from a
  profile on load with a `[retired]` note instead of failing validation, so older profiles still load. A *typo* in
  `tools.*` is still refused.
- `sevenzip` could have been installed and was not: a launcher started from Finder or the Dock inherits the system
  PATH, so neither `7zz` nor `brew` was visible. `install/discover.py` now searches `GUI_PATH` (macOS
  `/opt/homebrew/{bin,sbin}`, `/usr/local/bin`, `/opt/local/bin`, `~/.local/bin`; Linux linuxbrew, `/snap/bin`,
  `~/.local/bin`) on top of the given PATH, and has real 7-Zip (`7zz`/`7z`/`7za`) and RIFE locations for macOS and
  Linux. `install/providers.py` gains `find_manager`, which falls back to the manager's own location
  (`/opt/homebrew/bin/brew`, …) and returns the program, and `install_command(tool, manager, program)` runs the
  manager that was actually found (keeping `sudo` first). A declined or failed install now prints the guidance.
- `rife_engine` / `rife_model_dir` stay manual **by decision** (the model changes the repaired frames, and the Mac
  must use the same one as PC-A: `rife-v4.26`). To make that practical, discovery now also searches
  `<shared_root>/tools` (and `tools/bin`), by file name so a share that dropped the executable bit still works, and
  looks for `rife-v*` model folders there; the macOS guidance names MoltenVK, `~/tools/rife-ncnn-vulkan`, the shared
  folder and the exact model.

Tests: `tests/unit/test_install.py` 24 → 32, plus a retired-tool test in `tests/unit/test_profile.py`. Verified on
Linux only; the macOS behavior (Homebrew install offer, shared-folder pickup) is still owed a real run.

## CP34 — first real Mac run (debug bundle `fstk-debug-20261123-122450`): vspipe, downloads folder, state in the app folder

The Mac launched, set itself up and ran the GUI on macOS 27.2 / Python 3.12.16 (all vendored wheels loaded, FFmpeg
9.0.2 from martin-riedl.de, Orc from `~/Applications/orc-gui.app`). The first intake (DS9:S02E02) failed at `download`.
What the bundle showed:

- **`vspipe --version` exited 1 in the new environment**, on every call (setup, run start, debug bundle), so
  `tool-versions.json` recorded `vspipe: null`. Reproduced on Linux: the pip VapourSynth needs `vapoursynth config`
  once per environment ("Python executable and library path couldn't be determined"); it records the environment's
  `libvsscript` against its Python library in the user's `~/.config/vapoursynth/vapoursynth.toml` (keyed by path, so
  several environments coexist). PC-A only worked because its older environment had been configured by hand.
  Fixes: the launcher runs `vapoursynth config` after building an environment and the stamp carries `vsconfig: 1`, so
  every existing environment is re-run once; `fstk setup` re-tests `vspipe --version` and runs the config when it
  fails (`--check` only reports it); **the doctor treated "printed a line and exited 1" as PASS** and now fails vspipe on
  a non-zero exit and names the fix. Verified on a clean Linux HOME: setup ends with vspipe printing R82.
- **`sources.downloads_root` was empty** (the setup prompts were skipped), and the error did not say where to set it.
  Setup now asks again, on any interactive run, for the source folders that are still unset (not the whole tour), lists
  what is mounted (`/Volumes`, `/media`) as a hint, and the error names Settings → Folders.
- **`data_root` was the app folder itself** (`/Volumes/Swap Folder/FromStunToKill`; the episode's plans and manifest
  were written into the shared source folder, and `roots.out` was the home folder). Not changed for the owner; the
  doctor now WARNs when `data_root` or `media_root` lies inside the app folder (`FSTK_APP_ROOT`, set by the launcher),
  because the folder is meant to be shared read-only and device state is never shared (ADR 0002).

Tests: `tests/unit/test_install.py` 32 → 39. Full suite green; ruff clean.

## CP35 — per-episode DVD choice in the app

Owner question: "where do we input the DVD episode location, per episode?" It was only the command
`fstk episode dvd <episode> --find | --file PATH | --none`; the GUI had no control for it, although the delivery
plan refuses to build until the DVD reference is recorded (or declined).

- New `src/fstk/workspace/dvd.py` holds `find_dvd`, `dvd_status` and `record_dvd`, shared by the command and the app so
  both write exactly the same manifest fields (`artifacts.dvd.path`, `mode.dvd_reference_available`). `find_dvd` now
  ignores spaces in the search code too, and can list every video file (`any_video`) for rips whose name has no
  episode number.
- `Services.dvd_status / dvd_search / set_dvd`; new `src/fstk/ui/dvd.py` (`DvdDialog`): shows what is recorded, searches
  the profile's DVD folder (changeable, with Browse) for files named with the episode number, optionally lists every
  video file, "Choose a file…" for anything else, and "This episode has no DVD" for the LaserDisc-only route.
- Main window: **DVD…** button next to EFM capture / Delivery review, with a tooltip.
- `dvd_status` reports a fourth state, "unfiled": a v38-imported manifest says a DVD exists but names no file (the
  S01E20 fixture is one); the dialog tells the operator to choose the file.

Tests: `tests/unit/test_dvd_choice.py` (5 cases incl. dialog and button), tooltip coverage via `missing_tips`.

## CP36 — second Mac run (debug bundle `fstk-debug-20261123-133116`): no place to set the source folders

State after CP34/CP35: vspipe now exits 0 in the Mac environment (the `vapoursynth config` fix worked), data and work
folders were moved to `~/FromStunToKill/{data,work}` by the owner, the DVD… button was used. Intake of DS9:S02E01 and
S02E02 still failed at `download`: `sources.downloads_root` is empty and the owner could not set it.

- **Cause (ours):** the error said "set it in Settings → Folders", but the Folders dialog only had data / working /
  finished-files rows; nothing in the app wrote `sources.downloads_root` or `sources.dvd_root` (only `fstk setup` did, and
  its prompts had been skipped). The CP34 message pointed at a control that did not exist.
- **Fix:** `change_sources()` in `config/profile.py` (sets/clears `downloads_root` and `dvd_root`, keeps the path as typed,
  creates nothing, saves); two new rows in Settings → Folders, "LaserDisc captures (read only)" and "DVD rips (read
  only)", with Browse and tooltips; they are saved before the data/working change so a declined "work exists" prompt
  does not lose them.
- Run intake / Run delivery with no episode selected used to do nothing (six clicks in the log at 13:30); they now say
  "Pick an episode in the list on the left first."
- Not changed: episodes created before the data folder moved (DS9:S02E02 under `/Volumes/Swap Folder/FromStunToKill`)
  are not visible from the new data folder; the owner starts them again or moves the folder.

Tests: `test_folders.py` +2 (change_sources, dialog); full suite 566 passed.

### CP36b — DVD dialog did not show the chosen file (Mac)

On the Mac, after "Choose a file…" the recorded path was written (the heading line changed) but the rest of the dialog
stayed empty — no folder, no list — so it looked as if nothing had been chosen. The dialog now puts the file's folder in the
search box, lists and selects the file (even when its name lacks the episode number) and says "Recorded for <episode>:
<name>"; reopening an episode with a recorded DVD shows it the same way. New **Remember folder** button saves the folder
as `sources.dvd_root` (same as Settings → Folders) so later episodes start there. Test added; full suite re-run.

## CP37 — Windows run (debug bundle `fstk-debug-20261123-134506`): E20 intake done, delivery render under way

What the bundle shows: the E20 intake finished on PC-A (efm-decode 5.5 h, stack-reference 18.5 h = pass 1 11.3 h + pass 2
7.2 h; reference P6, stack sigma 1.674 vs 1.753 equal-weight, 83,335 frames with 3+ sources; EFM auto-pick M1); the DVD was
recorded (`Z:\Video\DS9S1D5\…mkv`, probe passed, 65,944 frames, monotonic); the delivery plan started with dvd-probe (passed)
and the 7-hour Orc lossless render (about 3 frames/s). Anomalies and what was done:

- **Stale vspipe in the profile.** `tools.vspipe` still named the pre-launcher environment (`%LOCALAPPDATA%\fstk\venv`); the
  app ran in `venvs\6e00de08`. The old one's vspipe now exits 1 ("Python executable and library path couldn't be
  determined"), so the doctor FAILs and `tool-versions.json` has `vspipe: null`; the delivery run only survived because
  its first steps do not call vspipe. `Profile.tool("vspipe")` now follows the running fstk environment when the profile
  names another fstk environment's (`…/venvs/<key>` or `…/venv`); other vspipe paths are left alone.
- **Bogus render progress.** The generic `NN%` parser matched an Orc warning ("misfits by 41%"), pinning the bar at 36 % an
  hour into the render. Log-level lines (`[info]`, `[warning]`…) are no longer read for percentages; the Orc stacker's
  per-block reports (`"frames":[3001,3500]`) now drive the render bar from the known frame count.
- **Crash log noise.** `Windows fatal exception: code 0x8001010d` (COM RPC_E_CANTCALLBACK…, raised inside the Qt event loop)
  is written by `faulthandler` although the app carried on (and the first session ended normally). A clean exit now writes
  `--- session pid=… ended normally` to the crash log so such entries can be told from a real crash.
- **Repeated DVD records.** The journal has five identical "DVD reference" entries (the old dialog gave no feedback, see CP36b);
  recording the same choice again is now a no-op.
- Informational, not changed: all 12 EFM captures are rated POOR by Orc (P8 far worse: post-C2 0.116 %, 23 missing sections);
  the first 1,000 frames of the render log "noise model does not explain the inputs … equal weights" (title/leader frames);
  the manifest stores absolute Windows paths (UNC capture folder, `Z:\` working and DVD folders), which another machine
  must translate; the old `…\fstk\venv` environment is now unused and can be deleted.

## CP38 — Mac: "refresh" on a SPACE FAIL looked like it did nothing

Owner report (DS9:S02E03, delivery plan blocked at stack-render): space was cleared, the refresh icon was pressed, and the
log repeated the same SPACE FAIL (free=96.5 GiB each time), which looked like no re-measurement. The re-check does measure
live (`shutil.disk_usage` on the work folder's volume at every press; nothing is cached), so the figure was really unchanged:
on macOS that call reports only what the system can hand over now (Trash not emptied, purgeable space and local Time Machine
snapshots do not count, unlike Finder's "available"). The UI gave no way to tell "measured again, same" from "not measured".

- A re-check now says so: `… | measured again at HH:MM:SS: free space is unchanged (96.5 GiB, same as last time)` or
  `… free space went from A to B GiB`; the previous figure is kept in the step state (`space_checked`) and falls back to
  the number in the blocking message.
- On macOS the space-blocked message adds the Trash/purgeable/snapshots explanation and the `df -h "<folder>"` command that
  shows the number fstk uses.
- Not changed: the reserve (80 GiB) and the strict free-space figure stay as they are (owner rule: never lowered).

## CP39 — Windows PC without Python: "no Python 3.12 build for x86_64-pc-windows-msvc in release 20261123"

A second Windows PC (no Python installed) accepted the private-Python download and stopped at the release lookup, although
release 20261123 does contain `cpython-3.12.16+20261123-x86_64-pc-windows-msvc-install_only.tar.gz` (checked against the
release's SHA256SUMS). GitHub serves SHA256SUMS as `application/octet-stream`, which Windows PowerShell 5.1 returns from
`Invoke-WebRequest` as a byte array, so splitting it as text never produced a matching line. `tools/launch.ps1` now decodes
the bytes (UTF-8) before searching, and the error says how many lines the list had. Not run on a PC (no PowerShell here);
the Mac/Linux launcher uses curl and was never affected.

CP38b: a missing configured tool (the Mac's `~/tools/ffmpeg/ffmpeg` disappeared between 15:59 and 16:06) now reports that the
file was there when setup ran, to run `FromStunToKill setup`, and any copy found on PATH.

## CP40 — launcher repairs a vanished tool (Mac: ffmpeg gone, `FromStunToKill.command` just started the app)

The launcher ran setup only for a machine with no profile (or on `setup`), so after `~/tools/ffmpeg` disappeared it opened the
app and the failure only showed when a step ran. Now every GUI start in a terminal calls `profile_problems()` (tools the profile
names that no longer exist; required tools never found) and, if any, lists them and asks "Run setup to find or install it now?
[Y/n]"; declining still starts the app. Never asked without a terminal (shortcut, scheduled start). Tests: 2 added.


## CP41 — setup downloads and installs Decode-Orc when it is missing (owner request, second Windows PC)

- The other Windows PC finished setup but was blocked at `[FAIL] tool:orc`. Owner: "Orc should also be downloaded and
  installed if missing." This **reverses the CP-earlier "never auto-install Orc" rule**, at the owner's explicit
  request; the version pin is kept: only 2.11.1 (`providers.ORC_VERSION`) is installed without a second question.
- New `src/fstk/install/orc.py`: reads `api.github.com/repos/decode-orc/decode-orc/releases` at install time,
  picks this system's asset (`Decode-Orc-<v>-windows-x64.msi`, `-macos-arm64.dmg` (Apple silicon only), `-linux.flatpak`),
  verifies size and GitHub's `sha256:` digest when listed, then installs: Windows `msiexec /i … /passive` (UAC once;
  VC++ runtime from aka.ms first if `vcruntime140_1.dll` etc. are absent), macOS `hdiutil attach` → `ditto` to
  `~/Applications` → detach → `xattr -dr com.apple.quarantine`, Linux `flatpak install --user -y` (adds Flathub remote
  for the KDE runtime). Pinned version missing → names the newest and asks (default no). Every failure is a message
  plus the manual guidance; setup continues. `wizard._try_install_orc` hooks it (`run_setup(orc_installer=…)` for tests).
- Fixed a stale Flatpak id: upstream is `io.github.decode_orc.decode-orc` (we had `simoninns`); both are probed and the
  wrapper uses the installed one. Docs link now `decode-orc/decode-orc`.
- 12 new tests with fake runner/fetcher (no network). **Unverified on real machines:** the MSI run (UAC, SmartScreen),
  VC++ redist, DMG mount, Flatpak. The shell here cannot reach GitHub releases, so asset names come from upstream's
  workflows/docs and the digest check is skipped when GitHub lists none.

## CP42 — RIFE engine is downloaded by setup; every start checks every tool (owner request)

- Owner: "RIFE should be included in initial setup downloads, too. All possibly necessary tools should be." and "each
  time the starter script is run, these checks should be made". New `install/rife.py`: newest release of
  `nihui/rife-ncnn-vulkan` → `rife-ncnn-vulkan-<date>-(macos|ubuntu|windows).zip`, size/SHA-256 verified, unpacked
  (zip-slip safe, top folder dropped, exec bit set) into `<tools_dir>/rife-ncnn-vulkan`, which discovery now searches.
- **Model stays pinned, not guessed:** the public zip only has up to `rife-v4.6`; `rife-v4.26` (the owner's) has no
  source I can verify. `_choose` takes `rife-v4.26` automatically when found (next to the engine / shared `tools`),
  otherwise asks in words, default no, even under `--yes`, and says where to put the model.
- `profile_problems` (launcher start check) also reports optional tools never set up (RIFE engine/model, 7-Zip).
  Optional tools the owner declines are therefore reported on every terminal start.
- Not done: a static-FFmpeg download fallback (Homebrew broke on the Mac: old brew vs macOS 27.2.1); I have no
  verifiable source URL/version for FFmpeg 9.x builds. Unverified on real machines: the RIFE download and Metal run.

## CP43 — RIFE model defaults to the most recent version (owner decision; replaces the CP42 "ask, default no")

- Owner: set the most recent RIFE version as the default (4.6 today). `providers.newest_rife_model` compares versions
  numerically (4.26 > 4.6; unversioned folders like rife-HD never win); `_choose` takes it without asking and says so
  when several exist. The `rife-v4.26` pin and the "asked even under --yes" rule are gone.

## CP44 — rife-v4.26 is the standard RIFE model on every platform (owner decision; supersedes CP43)

- Owner: "set 4.26 as the standard across all variants for now". `providers.RIFE_MODEL = "rife-v4.26"` is preferred
  automatically wherever it is found (next to the engine, shared `tools`); the CP43 "newest version wins" rule is
  removed. If only another model exists, setup says the standard is missing and asks in words (default no, even
  under `--yes`). The public engine zip has no 4.26 (stops at 4.6), so the folder must be copied by the owner.

## CP45 — setup downloads the standard RIFE model (4.26) and enforces it at every start (owner request)

- Owner: the launch should check for the latest version (4.26 for now) and install it when missing. "Latest" is the
  pinned standard `providers.RIFE_MODEL`; newer upstream models are not adopted automatically (the model changes the
  output). Source found: TNTwise/rife-ncnn-vulkan `models/rife-v4.26/{flownet.param,flownet.bin}` at commit
  `13338e3…`, fetched from raw.githubusercontent.com (URL verified 200 from the dev container) and verified by size +
  SHA-256 (`rife_inst.MODEL_FILES`); staged in `.rife-v4.26.new`, so no half model is ever visible.
- `_tools`: a configured model that is not the standard is "changed" and re-resolved; `profile_problems` reports it, so
  the launcher offers setup. **Risk, unverified:** the owner's existing `rife-v4.26` conversion could differ from this
  one (fp16/param edits); I could not find it on W: to compare hashes. If it differs, the Mac and Windows would repair
  differently: copy one machine's folder to the others.
- Tests: autouse fixture forbids real network in `test_install.py` (an older test had started a real download).

## CP46 — Settings → Folders gets the Shared workspace row (owner: "no shared folder setting in the popup")

- The docs (and my answer) named a Settings → Folders shared-folder setting that did not exist: `shared_root` could
  only be set by `fstk setup` (asked only on a brand-new profile) or by editing machine.json, so **Hand off…** was
  unreachable from the app. New `config.profile.change_shared_root` (validated like the profile: absolute, not the data
  folder; reverts on error; offline shares accepted) and a "Shared workspace (optional)" row in `ui/folders.py` with
  Browse… and a tooltip. Blank turns it off. Tests: `test_folders.py` (+2).

## CP47 — DVD-alignment review is a picture, not a spreadsheet; Approve carries on by itself (owner)

- Owner: the review stage was a table of numbers, meaningless for a visual review; and **Approve** did not resume the
  job (seen on the Mac). 
- New `media/alignment_visual.py`: after the alignment the stage re-checks real pictures at up to 14 spots (the flagged
  stretches first, then each act's quarters/middle, first and last matched picture). At each spot the LD frame is
  compared (160×120 gray, normalized correlation) with the DVD frames ±3 around the predicted one: *agrees* (best is
  the predicted frame ±1 and alike ≥0.80), *off by frames*, or *no similar picture* (<0.60). Frames come from
  `FFmpeg.frames_by_index` (sequential `select=eq(n,…)` chunks, never seeking). The result is `picture_check`,
  `picture_sheet` and a plain-language `review_summary` in the report, plus a PNG sheet (LD | DVD | difference, per
  spot, verdict-coloured) declared as output + artifact `alignment_sheet`. Best-effort: a failure leaves a note PNG and
  the numeric decision stands (cancel still propagates).
- Reviews tab: the summary is shown first, the sheet inline in a scroll area (PNG listed first among the evidence).
- Approve: `MainWindow.decide` calls `continue_job` after APPROVED, re-running the job's plan so the engine commits the
  approval and carries on; the same for the delivery-decision dialog (`on_delivery_decided`). Qt code path only, so the
  same on Windows, macOS and Linux. Tests: `test_ui.py` (approve resumes and finishes), `test_alignment_visual.py`,
  integration alignment tests assert the sheet and summary.
- **Unverified:** thresholds on real LD/DVD footage (synthetic only).
- Audit of every Approve path (owner: "make sure all Approve buttons advance the work"): Reviews-tab Approve and the
  delivery window's "Approve delivery" both continue the job; the EFM capture review (Accept automatic / manual choice)
  already starts its plan via `plan_ready`. Added `test_delivery_window_approval_carries_the_job_on`.

## CP48 — an approval survives a re-run that changed nothing; only the newest review is offered (Mac debug bundle)

- Bundle 2026-11-23 20:39: Approve *did* resume job …012217 ("continuing job … after the approval"), but a second
  delivery job (…035441, started 20:30) had meanwhile re-run stack-render/cadence/dvd-probe, rewriting
  `stack-render.json`, `hybrid-plan-*.json` and `dvd-probe.json` with identical data and a new `created_utc`. On resume
  the engine saw "output changed", marked them stale and cascaded to everything downstream, including the approved
  dvd-alignment, which would re-decode (5 min), make new time-stamped evidence and ask for the review again: a loop.
  The Reviews tab also listed both jobs' dvd-alignment reviews; all three approvals went to the older job's evidence.
- Fix 1, `core.hashing.SCOPE_JSON` ("json-content"): SHA-256 of a JSON file's canonical content with keys `utc` and
  `*_utc` removed (raw bytes if not JSON; no size check). `stages.base.output_scope_for`/new `input_scope_for` use it
  for `.json` step outputs/inputs; other files unchanged; approvals still bind with `full`. A re-run that measured
  the same thing no longer invalidates later steps; a real change still does (tests).
- Fix 2, `Services.pending_reviews`: one entry per review kind, the one whose evidence is newest (step
  `finished_utc`), so the stale review of an older job is not offered.
- Existing job states keep their recorded `full` fingerprints until those steps run again.

## CP49 — every review is decided by looking and listening, in the app; approvals visibly carry on (owner)

- Owner: all approval stages must have visual/audible elements (no tables or lists of data), previewers baked into
  the app; every approval continues the work; the continued work must be evident in the main window.
- Approval points audited: engine reviews `dvd-alignment`, `cadence-review`, `delivery`; the EFM capture choice
  (window); the delivery window's rerun / stretch / frame-fix decisions. (The DVD file choice is a source choice,
  not a review; unchanged.)
- New `ui/visual.py`: `TimelineBar` (program bar, colored stretches, clickable markers), `WaveStrip` (waveform +
  drop-out marks), `SpotViewer` (thumbnails, large view, view buttons, **Blink** between the first two views),
  `DetailsToggle` (numbers hidden unless asked), `headline_html`.
- Stages describe what to show in a `review_view` block in their JSON report (verdict, tone, headline, timeline,
  sheet, spots with `views[].rect` into the sheet, how-to-look). `alignment_visual.review_view` (LaserDisc / DVD /
  Difference per spot). New `media/cadence_visual.py` + `cadence-evidence` writes `reports/cadence-sheet.png`
  (artifact `cadence_sheet`): when held, the flagged places at their most combed frame — close-up ×2 of the most
  combed area (nearest-neighbor, fields stay visible), the next frame at the same place, the whole frame — plus two
  clean places for comparison; plain-language reasons (`cadence_issues_plain`). Frames come from one sequential
  `frames_by_index` pass at native size, only when held. Best effort: a failure leaves a note picture.
- Reviews tab: headline, timeline, spot viewer, how-to-look; the evidence list moved behind "Show the numbers";
  "Open files" kept for outside apps; delivery reviews say "Open A/V check…". Older reports without `review_view`
  fall back to the picture sheet.
- Delivery window: chunk buttons (grey/green/orange) + big **In sync / Sound too early / Sound too late** buttons;
  marking plays the next unjudged chunk; the episode timeline shows chunks and flagged places (click to play there);
  gates/intervals/warnings behind "Show the automatic checks"; quality tab shows the worst-moments sheet first;
  video stretches are cards with ▶ Preview + choice. Approving closes the window.
- EFM window: one waveform strip per capture with sudden drop-outs in red (`media/audio_overview.py`: exact digital
  silence in both channels with sound within 50 ms either side; fades don't count), read in a background thread and
  cached in `<episode>/cache/efm-overview-<label>.json`; click a strip to hear that capture there; the metrics table
  behind "Show the decoder's measurements".
- Continuation: `MainWindow.start_plan` queues a plan while another run is going (started from `_done`) instead of
  dropping it; `continue_job` says when the running job picks the approval up itself; work started from a review
  window closes it and raises the main window (`run_from_window`); a colored banner above the tabs says what is
  happening ("… approved — continuing: <steps>. Follow it on the Progress tab", queued, rejected, finished, stopped);
  when a run ends waiting for a review the app switches to the Reviews tab with it selected.
- Tests: cadence pictures (fake ffmpeg), audio overview (block boundaries, fades, cache), Reviews tab spot viewer +
  timeline + blink, delivery marking/auto-advance/close, EFM strips + listen, queued plans.
- **Unverified on real footage:** cadence close-up choice and the drop-out detector on real EFM decodes.

## CP50 — PC-A bundle 2026-11-23 21:29: no more failing 8 hours in; resume instead of redo (and the Mac bundle)

- **What happened (PC-A).** A delivery run started at 13:25 with `vspipe --version` already exiting 1 (the profile
  named the old `…\fstk\venv` environment). Orc rendered the stack master for 7 h 13 min, the master was
  decode-counted for 48 min over Z:, and the cadence step then failed ("tools.vspipe points at a missing exe").
  After `setup` repaired the profile, Run to delivery made a *new* job, which started the 48-minute recount again.
  Also: the app's files were synced while it was open, and Settings → Folders… crashed five times on mixed code
  (`ImportError: change_sources`) with nothing shown; Orc's percentage restarted (65% → 10%) and the bar sat at 57%
  for over three hours.
- `config.profile.Profile.tool("vspipe")`: follows the running fstk environment's vspipe *before* the existence check,
  and recognizes an older fstk environment by its path even after it was deleted (the CP-era rule only worked while
  the old one still existed).
- New `workflow/preflight.py`, run by `Engine.run` before anything starts: the tools the plan's stages use
  (`ctx.tool("…")` found per stage module, or a stage's `tools`) must resolve, and ffmpeg/ffprobe/vspipe must answer
  their version flag with exit 0. A configured-but-missing/broken tool stops the plan (`PreflightError`, event
  `preflight-failed`; the app shows a red banner and a dialog saying to restart with the launcher or run setup). A
  tool not set up at all is only a warning (`preflight-warning`): some stages use a tool for some inputs only.
- `Services.resumable_job`: Run to delivery / Run intake resume the unfinished job with the same steps (disk
  estimates ignored) that is furthest along, never a finished one or one running in another window.
- App: notices its own files changing while open (`code_stamp`, checked every 2 min) and says to restart; an
  uncaught error in a button/window is shown in a dialog (with the restart hint when the files changed).
- `LineProgress`: a drop of more than 25 points is a restarted pass and is followed (small dips still ignored).
- Mac bundle 21:32: the still-open pre-CP48 app finished the run and stopped at the DVD-alignment review as expected
  (its picture check ran on 11 spots); restart to get the CP49 viewer.
- Tests: preflight (3), deleted-environment vspipe, resumable job, update notice, restarted percentage. 623 pass.

## CP51 — DVD-alignment pictures on the descriptor grid; a rejected review is redone (Mac screenshot 21:44)

- Mac S02E03: "Automatic picture check: NOT CHECKED … frame extraction from the DVD failed or was incomplete
  (63/77 frames)". Cause: the alignment's DVD frame numbers are positions on the 29.97 grid that the descriptor
  decode produces (ffmpeg's default output timing repeats frames for the DVD's repeat flags: 81,828 positions), but
  `frames_by_index` picked *decoded* frames with `select=n` (67,642 frames). Every spot fetched the wrong picture,
  and the two spots past frame 67,642 did not exist (the 14 missing). ffmpeg also logged "non monotonically
  increasing dts … 91 >= 91" for the `-fps_mode passthrough` output, which can drop frames.
- `FFmpeg.frames_by_index(grid="descriptor")` (default): the exact descriptor decode (no select/fps_mode), streamed
  through new `process.run(on_stdout=…)` chunk by chunk, keeping only the wanted frames; stops after the last
  wanted one. `grid="decoded"` (cadence pictures): `select` + `setpts=N/TB` so shared timestamps cannot drop frames.
  Alignment pictures are now extracted at 240×180 (the sheet's size). Test on a stream with holes in its timing.
- Engine: a review rejected *for the result the step is holding* (rejection recorded after the step finished, bound
  to its outputs) makes the step run again when the job runs (not for `delivery`, whose windows start their own
  reruns); a redone step asks again and is not redone twice. Reviews tab → Reject asks "Redo now / Later".
- 626 tests pass.

## CP52 — QTGMC's motion plugin (`mvu`, mvutensils) joins the pinned set (PC-A bundle 2026-11-24 07:57)

- CP50 worked: after the restart, Run to delivery resumed job …212519 (stack master kept), cadence and DVD alignment
  passed. Then **video-trim** failed in 1.6 s: `vspipe --info ivtc-probe-….vpy` → vsdenoise `core.mvu.Super` →
  "No attribute with the name mvu exists. Did you mean: 'mv'?".
- Cause: vsjetpack 2.2.x (every release, 2.2.0–2.2.7) runs QTempGaussMC's motion search on **mvutensils**
  (namespace `mvu`, myrsloik), which it only installs through its `denoise` extra. Our `media` extra installed plain
  `vsjetpack` + `vapoursynth-mvtools` (namespace `mv`, still used by our own interpolation scripts), so the new
  environment `venvs\6e00de08` built by the launcher had no `mvu`. The Mac's environment has the same list.
- Fix: `vapoursynth-mvutensils` in the `media` extra, pinned to **9** in `vendor/vapoursynth-plugins/LOCK.json`
  (vsjetpack 2.2.7 requires `>=6,<10`; 10 is excluded), with the unmodified PyPI macOS arm64 wheel vendored
  (`macosx_15_0`, sha256 recorded; GPL-2.0). Windows/Linux install 9 from PyPI. The launcher's requirements hash
  changes, so every machine updates its environment at the next launch.
- `requirements.VS_NAMESPACES` gains `mvu` (doctor FAIL when missing), and the start-of-run tool check
  (`preflight.vapoursynth_problems`) now loads the VapourSynth plugins whenever a plan uses VapourSynth, so a missing
  plugin stops the plan at the start instead of at video-trim.
- Note: `fstk-crash.log` "Windows fatal exception: code 0x8001010d" at `app.main` is COM's
  RPC_E_CANTCALLOUT_ININPUTSYNCCALL reported by faulthandler, not a crash (the sessions continued normally).

## CP53 — Orc's CLV time-code PADs removed; the PAD machinery goes (ADR 0004) (2026-11-24)

- Diagnosis (S02E03 alignment, debug bundles 07:57/08:09 + `s02e03-align` frames): the LD→DVD offset is flat
  between seams and slips −0.94 frames at every multiple of 900. Orc's frame maps insert a `PAD_1` for every CLV
  time-code skip (30 fps count vs 29.97 fps video); the rendered PAD is an all-zero frame (7,664-byte packet vs
  ~445 KB median on S01E20). S02E03's master has 84 (83 on the grid, one at 57,653). Project doc
  `FINDING-CLV-PAD-FRAMES.md`; decision in **ADR 0004** (owner: drop the pads, simplify the app).
- `orc_project.strip_timecode_pads`: per capture, the most common phase mod 900; grid gaps must be 900/1800; all
  captures must have the grid and line up after their `alignmentMap` offsets, else `PipelineError`. Irregular
  PADs stay. Verified on the real S01E20 project (83 removed per capture; kept L1 1, L2 1, L3 4, P3 2, P4 1, P5 1),
  redacted fixture `tests/fixtures/orc/s01e20-stack-with-timecode-pads.orcprj`. v38's `source_id_for_capture` /
  `reference_map_ranges` removed (unused).
- `stack-reference` strips the project before rendering and reports `timecode_pads_removed`; `stack.frames` is the
  pad-free count. `stack-render` reusing an old master drops the PADs **losslessly** (FFV1 intra-only: `noise=drop`
  + `setts` bsf, stream copy) after checking keyframes, rising pts, tiny packets and all-zero decodes; the copy's
  packets must equal the originals; the original stays as `…-with-timecode-pads.mkv`. New `FFmpeg.packet_index`,
  `frame_at`, `drop_frames`.
- No-DVD audio (`dvd-free-audio`): native 44,100 Hz + reviewer drift only (`audio.rate_method =
  dvd-free-native-rate`); duration residual tolerance ±2 frames (measured +0.32 E06, +1.32 E07 on the pad-free
  stack). QC accepts v38-recipe deliveries (`dvd-free-duration-pad`) under their own rule. The two v38
  characterization duration tests were rewritten as a **deliberate change** (docstring says so).
- Removed: `pad-audit`, `pad-repair` (stages, `media/pads.py`, `media/pad_repair.py`), the identity QC gate
  (`qc/identity.py`) and the PAD-black gate, RIFE entirely (`tools/rife.py`, `install/rife.py`, smoke stand-in,
  wizard/discover/providers/preflight/requirements; `rife_engine`/`rife_model_dir` are RETIRED_TOOLS so old
  profiles load with a note). Kept: DVD-borrow as `media/frame_replace.py` + `stages/dvdborrow.py` (Frame fixes).
  QC decode gate → "full decode + single black frames": WARN + a review interval per single black frame.
  Registry keeps `pads.*`/`qc.identity_*`/`qc.pad_aligned_black_hits` as legacy. Plans, re-encode chain,
  progress weights, smoke, CLI, docstrings, inventory (`--check` clean) and `docs/stage-reference.md` updated.
- Alignment picture spot check: every flagged stretch gets a point, longest first (cap `MAX_POINTS −
  MIN_ORDINARY`), instead of the first two; a predicted frame within `TIE` (0.02) of the best counts as agreeing,
  and a window where every frame matches equally is "still picture, can't tell" (neutral, not a failure).
- Tests: full suite 602 passed (exit 139 is the known Qt teardown after the summary); ruff clean.
- **Migration on the owner's machines:** the next run of an episode whose master still has PADs rewrites the
  master without them (needs free space equal to the master) and re-runs everything downstream. Delete the
  `…-with-timecode-pads.mkv` originals once satisfied. v38-delivered episodes keep their invented PAD frames until
  re-run.
- Next: re-run S02E03 from stack-render on PC-A and confirm the alignment is flat across the old seams.

## CP54 — a drive read error is not "not all-zero" (PC-A bundle 2026-11-24 13:22)

- First real run of the CP53 migration on S01E20: the packet scan of `Z:\FSTK Working Folder\…\S01E20-stack-master.mkv`
  read the whole file (24.8 s) and 77 PAD frames checked all-zero, then the seek to frame 70,200 hit
  "Read error at pos. 14831058996" (while dvd-probe was hashing the DVD on the same Z: drive); ffmpeg ended
  0xC000013A, `frame_at` returned None and the step said the frame was "not all-zero". The master was not touched.
- `FFmpeg.frame_at` now retries a failed read (3 tries, 2 s/4 s apart, cancellable) and then raises `ToolError`
  with ffmpeg's message; `stack-render` reports "could not read frame N … the drive gave a read error. Nothing was
  changed; run again". Only a frame that really decoded can fail the all-zero check. Test simulates PC-A's
  failure (retry succeeds; persistent failure reported as a read error, master untouched).

## CP55 — CP53 bug: a master could pass with its PADs still in (PC-A bundle 2026-11-24 13:49)

- After the CP54 read error, the next run (13:27) passed stack-render in 27 s without touching the master:
  CP53's first attempt had already rewritten `stack-full-ds9-s01e20.orcprj` without its PADs *before* checking the
  master, so the retry found no PADs, compared the master's 83,335 packets with `stack.frames` = 83,335 (the padded
  count) and passed. dvd-alignment and cadence then ran on the padded master; video-trim stopped on zsmooth
  (below). Nothing was lost: the master and its render project `…-lossless.orcprj` (27 KB, with 83 PADs, whose
  stripped text equals the lossless version of today's project byte for byte — checked on PC-A's files) are
  intact.
- Fix: the render project is the record of what the master holds. `stack-render` reads the PAD positions from it
  (refusing one that is not the current project apart from its PADs), accepts the master with the pad-free count
  plus the PADs or the recorded count, migrates, then rewrites the render project (old one kept as
  `…-lossless-with-timecode-pads.orcprj`; the stack project's original is kept as `…-with-timecode-pads.orcprj`).
- New `Stage.still_current(step_state)` hook, called by the engine's reconcile for every passed step: StackRender
  answers "the stack master still has Orc's time-code PAD frames" while its render project has them, so the
  PC-A's passed step and everything after it (alignment, cadence) run again by themselves.
- Tests: PC-A state rebuilt from the S01E20 fixture (stale → migrated → current); a render project for a
  different project is refused. Full suite 608 passed.
- Same bundle, second fault: video-trim stopped at `vspipe --info` because vsrgtools' median blur inside
  QTempGaussMC calls `core.zsmooth.VerticalCleaner` (vsjetpack 2.2.7 lists `vapoursynth-zsmooth>=0.18` in its
  `deinterlace`/`denoise` extras, which we don't install). Reproduced in a Linux venv with PC-A's exact set
  (VapourSynth R82, mvutensils 9, vsjetpack 2.2.7): same AttributeError. `vapoursynth-zsmooth` joins the `media`
  extra, pinned **0.20.0** (MIT; unmodified PyPI macOS arm64 wheel vendored, sha256 in LOCK), and `zsmooth` joins
  `VS_NAMESPACES`. With it the generated encode script with `repair=qtgmc` renders 96/96 frames end to end.
- So the next plugin vsjetpack reaches for cannot surface hours into a run again: the start-of-run check now runs
  the scripts' own QTGMC lines (`cadence_map.QTGMC_LINES`, shared with the generated script) on a small test clip
  and renders frames (`requirements.probe_qtgmc`, ~0.5 s); any failure is a FAIL that stops the plan at the start
  with the filter's own error. Verified: without zsmooth it reports exactly PC-A's error.
- Full suite 609 passed, 1 skipped (the real-QTGMC probe test needs VapourSynth; run by hand in the venv: PASS); the requirements hash changes, so each machine's launcher updates its environment.

## CP56 — a finished PAD migration is recognized; a step's own input rewrite is not "a change" (PC-B bundle 2026-11-24 14:30)

- S02E02 on PC-B: at 13:46 (CP53/54 code) stack-render removed the 83 PADs (83,229 → 83,146 frames, 6.5 min
  stream copy, original kept). Two faults followed:
  1. The step had rewritten its own input (the stack project, stripped) after the engine fingerprinted it, so the
     next run (14:20) called it stale ("input changed") and ran it again — and marked cadence (32 min) stale too.
  2. CP55 read the PAD positions from the render project, which CP53 had not updated, and tried to remove them a
     second time. The blank-packet screen refused ("frame(s) [884, …] … are not blank packets; not touched"); the
     master was untouched. CP55's frame check was also vacuous in this state (expected derived from actual).
- Fixes: `StepOutput.rewrote_inputs` — inputs a stage deliberately upgraded are re-fingerprinted by the engine after
  success (stack-render declares the stripped project). Stack-render decides from the master itself: every listed
  position a blank packet → migrate; none blank and `…-with-timecode-pads.mkv` kept → already migrated, render
  project brought up to date; anything else → refused with counts. Expected frames are no longer derived from the
  actual count except in those two proven cases.
- Tests: PC-B state (already migrated → passes, no second copy), a partly blank master refused, and a step
  stripping its own project stays current on the next run (fails without the engine change). Full suite 612 passed.

## CP57 — the frame reader gave vspipe an empty environment; stretch previews retry once (PC-A bundle 2026-11-24 15:06)

- S01E20 on PC-A now runs through stack, alignment, cadence, video-trim, frame fixes, LD audio, retime and audio
  quality. Two picture steps failed:
  - **video-quality**: "unsupported or missing y4m header … ''" 0.7 s after start. `VapourSynth.iter_planes` (the
    only direct `Popen` of vspipe) passed `env=self.env()`, which is only *our additions* — on Windows/Linux an empty
    dict — so vspipe started with no environment (no SYSTEMROOT/PATH) and its Python could not start. The pipelines
    were fine (`run_pipeline` merges the additions into `os.environ`). Fixed: full environment, the runner's
    priority/process-group flags, stdin closed, and a missing header now reports vspipe's exit code and stderr. Test
    with a stand-in vspipe that writes nothing without the parent environment (fails without the fix).
  - **stretch-preview at cycle 1220**: vspipe stopped during script evaluation with no message (exit -1; no "Script
    evaluation done", which the 676/809 previews of the same two scripts printed), and ffmpeg reported "Header too
    large" (its message for an input that ends before the header). Not reproduced on Linux with the same VapourSynth
    R82 + plugin set and the same wrapper structure. Not guessed at: the preview is tried once more, and each failure
    message now carries the free memory at that moment (psutil) so the next bundle can confirm or rule out memory.
    The wrapper now closes the scripts it reads (the ResourceWarnings in the log).
  Full suite 617 passed, 1 skipped.

## CP58 — no console windows (owner, 2026-11-24: "a lot of command windows pop up and close during these runs")

- Cause: the launcher starts the app windowless (`pythonw`, DETACHED_PROCESS), so Windows gives every console tool
  the app starts (ffprobe, ffmpeg, vspipe, orc, 7-Zip, taskkill) a console window of its own. A click on one of
  them stops that tool with 0xC000013A (seen on a vspipe and an ffmpeg in today's PC-A bundles).
- Fix: `process.CREATE_NO_WINDOW` in `_popen_kwargs` (all `run`/`run_pipeline` tools) and `process.hidden()` on every
  direct `subprocess` call (frame reader, retime render, resampler, 7-Zip, DVD subtitle extract, encoder list,
  sleep, wizard probes, smoke, taskkill). Pipes, priorities, pause (psutil suspend) and stop (terminate →
  taskkill /T /F) are unchanged: the windowless app could never send CTRL_BREAK to them anyway. Only the setup
  wizard's package-manager installs keep the launcher's console (they may ask questions there).
- Guard: `tests/unit/test_no_console_windows.py` parses every `subprocess` call in `src/` and fails on one started
  without the flags.
- Full suite 619 passed, 1 skipped.

## CP59 — Progress tab: a tooltip per step, resizable columns (owner request 2026-11-24)

- The whole table carried one tooltip ("Every step of the plan …"), which covered the rows whenever the mouse rested
  on the table. Removed. Each row now explains its own step (`ui/step_help.py`, plain language keyed by stage id):
  the stage title, what it does, what it produces, and whether it stops for the person (cadence, DVD alignment,
  delivery). Name cell and progress bar show it; the status cell explains the status (waiting, needs your review,
  blocked …); the time cell says what the guess is based on; the "What it is doing" cell shows the full message.
  Column headers have their own short tips.
- Columns: every column is Interactive (drag the edge); the last fills the leftover width. Starting widths are
  set, and the widths the person chooses are remembered between sessions (`progress_columns` app setting, saved
  0.8 s after the dragging stops; odd values are ignored on restore).
- Tests: every real stage has help (and the retired PAD/RIFE steps none); rows, bars, status and headers carry their
  tips; columns are interactive; a drag is reported and restored; the setting is validated. Full suite 623 passed.

## CP60 — finished steps are kept across restarts, new jobs and unchanged re-runs (ADR 0005)

- Owner: "make sure stages completed are being saved / aren't being rerun when the app is restarted / a session
  resumes." Checked every bundle's history: saved state and same-job resume were sound (a failed or interrupted
  step re-runs alone), but two gaps redid finished work — a new job (any plan difference, e.g. after an update) ran
  everything again, and a re-run that produced the identical result still re-ran everything after it.
- Engine: carry-over into new `intake-`/`delivery-` jobs with per-step proof (fingerprints, upstream, stage check,
  review binding, committed values and artifacts still its own); `Stage.carry_over=False` for archive-download and
  efm-decode (they retry their own gaps). Early cut-off: descendants of a stale step hold their result and are kept
  when the upstream re-run gives the same files and values (`step-kept`). Steps record `committed_artifacts`.
  Progress tab shows carried and kept steps as done.
- Tests: `tests/unit/test_resume.py` (13 scenarios counting real step runs: failure, app closed mid-step, finished
  job, new job with added step and moved estimates, changed source, replaced value, changed params, redo plans,
  opt-out stages, same-result and different-result upstream re-runs, upstream failing then passing). One existing
  test now asserts the new behavior (a second delivery job keeps the first's finished step).
- Full suite 636 passed, 1 skipped.

## CP61 — the video-origin stretches explained (owner, 2026-11-24)

- Owner: the stretch-preview tooltip "doesn't explain the Why and What well" (it is about the effects/CGI shots and
  how they relate to the film scenes). Rewritten around both: DS9's scenes are film (24 pictures/s, recovered
  exactly), most visual effects and some titles were finished on video (a new picture 60 times a second, no film
  pictures to recover), so delivering them at 24/s means choosing moments; plain decimation would hitch. Then the
  two choices with their trade-offs (nearest real frames: real pictures, very slightly uneven motion; interpolated:
  even motion, half computer-made, can warp effects and soften grain), and that the choice is made in the final
  review's "Video-origin stretches" tab. Same words in that tab's introduction and choice tooltip; cadence-evidence's
  tip says it finds these stretches; stage title says "effects finished on video". Stage reference regenerated.

## CP62 — 16:57 bundles (PC-A S01E20, PC-B S02E02): resume confirmed; two fixes; one open item

- Resume worked on both: PC-A's job ran only stretch-preview (passed, 22 min, no retry needed) and
  video-quality; PC-B kept stack-render (36 s check, migration recognized) and re-ran cadence (queued stale
  since 14:20, before CP56/CP60), then DVD alignment, which restarted after the app was closed mid-step.
- Fix 1: a 35 GB input was fully hashed on every resume when its stage named no scope (cadence's master: PC-B
  1 min 49 s of silence after Run, PC-A ~50 s). Inputs ≥ 1 GiB now default to size + head/tail, like large
  outputs (`input_scope_for`). Existing records keep their scope until the step next runs.
- Fix 2: the resume check now tells the Progress tab ("checking the files of finished steps …") instead of silence.
- Open: video-quality on PC-A scans the S01E20 chain at ~4–5 frames/s (10,560 of 65,392 frames in 50 min;
  ~3–4 h total), and the final encode runs the same chain again. Measured here on 2 cores with the same density of
  isolated QTGMC repair ranges (1 per ~55 frames; S01E20 has 1,497 ranges, 3,075 frames): the chain runs ~3× slower
  than without them (16 vs 49 fps), i.e. each isolated repair pays QTGMC's start-up. PC-A is slower still than
  this container, so something machine-side adds to it (not yet measured). Options for the owner: render the
  finished chain once to a lossless intermediate both steps read, and/or batch neighboring repair ranges.
- Tests: large-input scope, verifying note. Full suite 638 passed.

## CP63 — the program start is found positively: the DVD's opening pictures on the LD (PC-B bundle 2026-11-24 17:19)

- S02E02 (PC-B): the alignment review showed spot checks on the LD's warning cards and "Feature Presentation".
  Report: an "act 1" at 4.0–40.0 s whose matches hopped across the DVD (offsets +566 → +54, RMS **52 frames**; real
  acts 0.3–1.0) — the cards each matched some DVD picture loosely. `origin_master_frame` (the head trim's anchor)
  was 4.0 s instead of the real 49.5 s; approving would have started the episode on the warning cards. The owner
  rejected it (right).
- Fix (owner's idea, made the primary rule): `alignment.find_opening` slides the DVD's first ~12 s of textured
  picture, as one sequence, over the first 15 min of the LD; found only with mean NCC ≥ 0.80 and ≥ 0.15 above any
  place more than 45 frames away. A DVD-only logo is skipped by trying the next stretch after a black gap (up to 4).
  Found: that LD frame is the frame-exact program origin and every LD sample before it is set aside as LD-only
  (`ld_only_edges` in the report). Not found, or the first act disagrees with it by > 2 frames: NEEDS-REVIEW with the
  reason. Second safety net: a short edge act whose samples scatter > 5 frames RMS from its own line is LD-only.
- Real data, S01E20 (PC-A descriptors): opening found at LD 1514, NCC 0.974 vs runner-up 0.52, 0.5 s; full
  alignment unchanged (AUTO-ACCEPTED, offset −1453, consistent with the existing head trim at fade-up 1514).
- Tests: junk first act reproduced and removed (both rules), DVD-only logo, opening not found → review.
  Full suite 641 passed.
- Still open for S02E02: a 4.9 s stretch at 19:03.8–19:08.7 where the best DVD picture is 3 frames from the act line
  (NCC 0.93 vs 0.85). Real, not caused by the lead-in; it keeps the review for the owner to look at with Blink.

## CP64 — DVD opening packs: the program start without the DVD (ADR 0006)

- Owner: package the first frames of the DVD releases so people without the DVDs still get the DVD start → LD
  post-title-card alignment; build the feature and package the episodes on hand (`Z:\Video\DS9S1D1`…`DS9S2D1`).
- `fstk.media.opening_pack`: a pack is the DVD's opening run as alignment descriptors (48×36 gray, 30000/1001 grid,
  no viewable pictures), the DVD frame where it starts, the run's length, the ffmpeg that made it, and how distinct
  the run is within the DVD's own first 200 s. Shipped under `src/fstk/data/dvd_openings/DS9/<code>.npz` + `index.json`
  (package data). `fstk openings export|list|check`; export refuses a non-distinctive run unless `--force`.
- 23 packs made (S01E01 pilot as one DVD title, S01E03–E20, S02E01–E04; 7.3 MB). Runner-up NCC within each DVD
  ≤ 0.61 (worst S01E09; real LD match ≈ 0.97). Decoded on PC-A's Linux VM ffmpeg 4.4.2; CP63 measured that the
  build does not move the match.
- `find_opening` improvements found while measuring the 23 DVDs:
  - The run's length adapts: 12 s, or 20/30 s when the run barely changes over half a second (self-NCC at 15 frames
    > 0.95). S01E04 opens on a near-still shot (0.99 at 12 s) → 30 s (0.90). The other 22 pass at 12 s.
  - The runner-up is now the best score outside the peak's own slope (and ≥ 45 frames away). Before, it was often
    just the peak's shoulder at exactly 45 frames (S01E04 0.96, S01E08 0.65), which would have refused good matches.
- Real data, S01E20 LD master (PC-A descriptors): its pack finds LD 1514 (NCC 0.975, next best 0.45) — the same
  frame as the full DVD. The other 22 packs against the same LD: best 0.32, none found. Full-DVD path unchanged
  (1514, 0.974).
- `video-trim`, no-DVD route: with a pack for the episode, the head anchor is the pack's match (note in the trim
  report); if it does not match clearly, the fade-up rule as before, with the best score in the note.
- Tests: pack round trip, long run for a still opening, found behind LD-only cards, other episode's pack not found,
  damaged pack rejected, packaged packs vs index, slope-not-runner-up, trim no-DVD route with a pack, `openings list`.
- Not yet measured: packs against LD masters other than S01E20 (none staged here). S01E02 has no pack (the pilot
  is one DVD title; whether an LD's part 2 should use part 1's pack is open).

## CP65 — device names out of the code tree; Save icon for a DVD's opening pack (owner, 2026-11-24)

- **No device names** (owner: after the README, the rest too). Docs, ADRs, code comments, tests and fixtures now say
  PC-A / PC-B (the owner's two Windows PCs) and generic share, volume, user and device-id examples
  (`\\FILESERVER\media`, `media-hdd`, `C:\Users\user`, `0A1B2C3D`, `op@pc-a`). The Windows shortcut's link-tracking
  block no longer names the machine (its machine-ID field reset; the time-based object IDs, which embed the network
  card's address, zeroed; Windows does not need them to open the shortcut). Earlier commits still hold the old names:
  history is not rewritten (AGENTS rule 2).
- **Save icon beside dvd-probe** (Progress tab). Shown once the DVD has been probed and the episode has a DVD. It
  saves the DVD's opening pack (ADR 0006) to the app's packaged packs, `src/fstk/data/dvd_openings/<series>/<code>.npz`
  in the folder the app runs from; the tooltip says what a pack is and names that file, and says when a pack is
  already there (the click then asks before replacing it). It reuses DVD alignment's DVD thumbnails when they were
  made from the same file, otherwise decodes the DVD's first two minutes on a worker thread (closing the window stops
  it). A non-distinctive opening is not saved unless the owner confirms. `opening_pack.export` is shared with
  `fstk openings export`; `Services.opening_pack_target` / `save_opening_pack`.
- Tests: export reuses or decodes, refuses a repeating opening unless forced, the service writes where the target
  says, the icon appears only after dvd-probe passes and saves through the worker. Full suite 654 passed.

## CP66 — two debug bundles (PC-A S01E20 encode, PC-B S02E02 alignment)

- **S01E20 encode failed after finishing.** vspipe printed "Output 65392 frames", FFmpeg wrote and closed all 65392,
  the stream verified (null decode, frame count) — then vspipe's exit status was 0xC000013A (STATUS_CONTROL_C_EXIT,
  a console control event). fstk had not stopped it (not canceled). The same status hit `ffprobe -version` twice
  that day (0.4 s). Cause outside fstk not found. Now: `process.run` repeats once a run under 30 s that ended so
  without fstk stopping it (not one whose stdout was streamed); `encode` accepts it only when vspipe reported serving
  every expected frame, FFmpeg exited 0 and the stream verifies — said in the report's `notes`.
- **DVD windows read the wrong DVD frames.** `dvd_window_script` used `bs.VideoSource` without `rff=True`, i.e. coded
  frames, while alignment indexes the DVD on the 30000/1001 grid with pulldown honoured. S01E20's DVD is mostly
  soft-telecined, so window n showed ~0.8 n: video-quality's DVD level/area samples were from the wrong moments and
  the last 7 failed ("Trim: invalid first frame specified (beyond clip end)", silently skipped). Frame-fixes' DVD
  borrowing used the same windows (its flank check refuses a wrong window, so it fell back, but borrowed nothing).
  Fixed (`rff=True`); quality reports skipped DVD samples with why (`levels.dvd_samples`). Frame-fixes and
  video-quality should be redone for episodes run before this.
- **S02E02 (PC-B), CP63 opening anchor working:** opening found at LD 1485 (NCC 0.971, next best 0.31); the
  warning-card act is gone (`ld_only_edges` 0–49.3 s). Still held for one reason: 19:03.8–19:08.7 sits 3 DVD frames
  off the act line (picture check NCC 0.93 at −3 vs 0.85 predicted) and agrees again after — a locally different
  edit, for the owner to approve.
- **Redo after a rejected review re-decoded everything** (master descriptors 14 min each time): a held run records
  no artifacts. `_reusable` now also takes the newest descriptor file in the probe folder whose metadata names the
  same source.
- **Start spot check** is 3 s into the program instead of on the fade-up frame (S02E02: "no similar picture" at
  NCC 0.63 on a near-black frame).
- Not changed: the spot check still decodes the whole master once for its 13 pictures (PC-B: 14 min).
- Tests: retry/no-retry cases, encode acceptance only after all frames, window script `rff=True`, held-run rerun
  reuses descriptors. Suite 658 passed.

## CP67 — "Restart from here" on each Progress step (owner, 2026-11-24)

- An icon in each Progress row (beside the disk-space re-check) runs that step again and then the steps after it.
  It asks first — "Are you sure?  This will overwrite previous work." with Continue / Cancel (Cancel is the
  default) — naming the job and the later steps. Shown only on steps that have run or tried to (not pending,
  waiting or running), whose steps before it have all passed (owner: a step that cannot start because its
  dependencies are not met gets no icon), and not while a job runs in this window or another one.
- `engine.restart_from(plan, state, step, manifest, actor)`: the step is marked stale (its uncommitted pending
  result dropped); later steps that had passed keep what they were made from, exactly as when an upstream step
  re-runs on its own — kept if the restarted step gives the same files and values back, run otherwise. The
  restart is recorded in the job state (`restarts`). `Services.restart_from` refuses a job running elsewhere,
  writes the state and returns the plan; the window then runs it.
- Tests: restart keeps later steps when the result is identical and runs them when it changes; unknown step
  refused; the icon's visibility (passed/failed yes, dependency not met no, hidden during a run), the dialog text
  and buttons, Cancel does nothing, Continue restarts and runs. Suite 662 passed.

## CP68 — a passed step says what it did (owner: "Restart from here" on frame-fixes looked like it did nothing)

- The restart worked: frame-fixes ran again (new report 07:50Z) and video-quality started after it. It took 60 ms
  because S01E20 has no frame fixes chosen — frame-fixes only applies fixes picked in the final review, so it writes
  the chain through unchanged. Correction to CP66: frame-fixes borrows DVD frames only for fixes the operator chose
  with the DVD action (and then refuses, never falls back, if the window is wrong); with none chosen it was never
  affected by the DVD window bug. Only video-quality needed redoing.
- A passed step now shows its notes in "What it is doing" (engine `result_note`, event `step-passed` detail,
  saved in the job state). frame-fixes says "no frame fixes chosen in the final review: the picture is passed on
  unchanged" or how many it applied. Suite 663 passed.

## CP69 — retime: small audio edits located by lag (PC-B S02E02 debug bundle 2026-11-25)

- retime failed on S02E02: "1 edit(s) failing" at 31:03.1 (out 1863.1 s). The LD and DVD differ there by one frame
  (33 ms). `locate_switch` decides where the next line takes over by which line's prediction matches better — but
  each match searches ±50 ms (`SCAN_SEARCH_S`), so for a step that small both match equally (score difference 0.0,
  "clear": false) and the switch fell back to a point ~8 s before the real edit. Verification caught it: chunks
  1860–1870 s were +25 ms against −5 ms everywhere else, back to −6 ms by 1885 s.
- Now a step no larger than twice the search is located by the measured lag itself (which line predicts it),
  weighted by correlation; `clear` says whether the split is clean. Larger steps keep the score scan.
- The owner's "Restart from here" on ld-audio would not have helped (same inputs, same placement); restart from
  retime after updating.
- Test: 33 ms, −33 ms and 66 ms steps placed within 0.5 s on synthetic envelopes (the old scan saw 0.0 difference).
  Suite 666 passed.

## CP70 — a failed encode's leftover no longer blocks the next one (PC-A S01E20, overnight 2026-11-25)

- Overnight: the restart from frame-fixes ran video-quality again (00:02–04:04, now with DVD windows on the grid);
  encode then stopped at once, blocked: "temporary output exists; inspect it before retrying" — the 4 GB file of
  the encode that failed on 0xC000013A (CP66). The block waited for a person all night.
- Now encode sets such a leftover aside as `<name>.previous-attempt.mkv` (replacing an older one) and says so in
  the step's plan summary. On PC-A the file was moved aside by hand the same way.
- Test: a leftover `.tmp.mkv` is kept as `.previous-attempt.mkv` and the encode passes. Suite 667 passed.

## CP71 — leftover files go once the final output is approved (owner, 2026-11-25)

- Owner: "delete or overwrite mistake files that can't be used again once the final output is approved".
- `fstk.workspace.leftovers`: when the `delivery` review approves the deliverable (`Services.decide`), these are
  deleted from the episode's own working folders: `*.previous-attempt.*` (a failed encode's file, CP70), any
  `*.tmp.*` / `*.tmp` / `*.partial*` a stopped step left, earlier revisions of the encode and the deliverable in the
  output folder that the manifest no longer names, and the audio a superseded remux encoded for them. Kept: every
  file the manifest names, reports, captures, the DVD. Nothing is removed while a job of the episode runs, every path
  must sit inside the episode's folders, and the list (with sizes and why) is saved as
  `reports/leftovers-removed-<stamp>.json` and written to the log. A rejection removes nothing.
- Tests: what is listed (and not), named files kept, refusal while a job runs, approval clears and records, rejection
  does not. Suite 671 passed.

## CP72 — UI clean-up: menus, one Run button, banner, Progress as the run's home, DS9 palette (ADR 0007)

- Owner: "Implement them all" (every recommendation in the project doc UI-ASSESSMENT), then the DS9 palette
  (#513037 plum, #a2afdb periwinkle, #7d86a7 slate, #54585b gray, #462224 maroon) as accents on a light base.
- Main window (`ui/app.py`): menu bar; one primary Run button (intake until the stack reference exists, then delivery;
  `Services.intake_done`); notifications bell; `Banner` with action buttons and standing "needs you" messages
  (`_needs_you`); tabs Progress · Reviews · Queue · Details (Jobs folded into the run picker, Manifest → Details);
  episode list with title and status (`Services.episode_status`); log strip collapsed by default, opens on failure,
  warnings/errors colored, "Only problems"; *Restart the app* after an update (`restart_app`).
- Progress (`ui/progress_panel.py`, `workflow/progress.py`): headline names the most serious problem (fixes S02E02's
  "ld-audio" for a failed retime); `STATUS_WORDS`; short step names (`step_help.STEP_NAMES`); bar only while running;
  saved durations (`StepProgress.took`); "not started" (`shown_status`); Pause/Cancel beside the bar; run picker
  (`Services.runs`); row right-click menu and double-click message; idle line shows machine time instead of "elapsed 0s".
- Details (`ui/details.py`), DVD dialog leads with the recorded file (reachable? size, opening pack) and opens the
  search on "Change DVD…"; Queue empty hint; picker season rows show counts; Settings nav with icons and spacing;
  `ui/theme.py` and `ui/colours.py` (palette-aware status colors).
- Correction to the assessment: `FoldersDialog` is not a duplicate — Settings › Folders opens it for "Change…". Only
  the main window's never-shown Folders button and its handler were removed.
- Tests: `tests/unit/test_ui_cleanup.py` (headline order, durations, not started, panel names/bars/menus/run picker,
  menus and Run button, banner actions and episode status, log strip, Details grouping, empty states, DVD dialog);
  existing UI tests updated for the new names. Suite 679 passed.

## CP73 — spec only: hardware encoders and the lossless intermediate (no code)

- Owner: spec hardware-accelerated encoding (NVENC and others) with a very visible warning that it smooths away
  LaserDisc grain; then "plan to build for all the encoders", no benchmark first, and make the lossless intermediate a
  visible Settings › General setting that states its extra storage. Not implemented yet.
- `docs/specs/hardware-encoding.md`: the warning text and every place it shows; the encoder suite (NVENC HEVC/AV1/H.264,
  Quick Sync HEVC/AV1, AMF HEVC/AV1, VideoToolbox HEVC/ProRes HQ, VA-API HEVC) with chroma/bit-depth limits;
  detection by probe encode; quality scales; chroma refusal; color-tag and grain-retention checks; fail closed (no
  silent software fallback); `gpu` resource; §7 the `finish-render` intermediate (FFV1 10-bit, ~33 GB per episode
  estimated from the 520 KB/frame figure, measured after the first one; default off; delete or keep after approval).
- Owner follow-up: a hardware encode may be the only delivered copy — a global and per-episode setting (spec §8;
  default "also make an x265 copy afterwards"); the grain-retention check warns and never blocks delivery.

## CP74 — QC checks follow fstk's own pipeline (S01E20 on PC-A, first fstk-built delivery through QC)

- Owner's debug bundle 2026-11-25 11:00: S01E20's QC failed absolute A/V, between-track sync and stream inventory,
  while every hash, the frame count, subtitles and retime gaps passed. All three gates still expected v38 data:
  - **absolute A/V**: needed `retime.breaks` LD blacks, which only v38's retime wrote. With none recorded it now
    cuts the offset model at the measured DVD alignment breaks (`video.dvd_alignment.breaks`, the same master time
    as `align_npy`; `qc.sync.alignment_cuts`), and says which cuts it used. v38 manifests keep their LD blacks.
  - **between-track sync**: with no breaks it saw one segment, so one window ("at least 2 are needed"). It now keeps
    its windows away from the retime map's switches and LD fill pieces (`retime_switch_gaps`); S01E20 gets 6.
  - **stream inventory**: the raster was fixed at 768x484, but video-quality cropped 10+4 px (754x484) — the expected
    raster is now the stack raster less `quality.crop` (`expected_raster`). The LD track was required to be 44.1 kHz,
    but audio-quality finishes it at 48 kHz 24-bit — 44.1 or 48 kHz accepted. Container duration 2727.412 vs
    2727.391 came from the AAC compatibility track ending on a whole AAC frame: durations are now checked per stream
    (picture and lossless audio ±2 ms; a lossy track may run up to 50 ms long, never short).
- Checked against the bundle's own numbers: inventory PASS, 9 offset-model windows, 6 between-track windows. Tests in
  `test_qc_gates.py`. Suite 683 passed.
- To finish S01E20: update and restart the app, then *Restart from here* on qc.


## CP75 — stale old-style lock, Remove leftover files…, the Finished file row, `-final-output.mkv` (owner, 2026-11-25)

- S01E20 (PC-A) passed QC with CP74 and was approved, but the cleanup said the episode was "being worked on" by
  `intake-ds9-s01e20-20261123t015558 (pid 38088)`: a two-day-old lock written before locks recorded `ptime`, whose pid
  Windows had since given to another process. `LockInfo.local_process_alive` now checks an old lock against its
  `started_utc`: a process with that pid that started after the lock was taken is not its owner
  (`pid_alive(..., started_by=)`). Every user of job locks gets this (running jobs, removal, queue, cleanup).
- **Episode › Remove leftover files…** (also on the episode list's right-click menu): the approval-time cleanup again,
  for when it was refused or skipped. Only once the final output is approved (`Services.final_output_approved`); lists
  every file with why and size, default button Cancel.
- Owner: the final output is now `<episode>-23.976-final-output.mkv` (was `-padfixed.mkv`; revisions `-r2`, …). The
  video-only encode keeps its own name; manifest keys are unchanged. Files already delivered keep their names.
- Owner: a delivery or re-encode run's Progress table ends with a **Finished file** row: "not made yet" → "made"
  (after remux) → "✓ ready" (every step done, approval included); its last column links the file (click to play) and
  "show in folder". When such a run finishes, the log says `final output: <path>`, the banner names it with
  **Show in folder**, and the folder opens with the file selected (Explorer `/select`, Finder `open -R`).
- Tests: old-lock staleness, a stale lock no longer blocks the cleanup, the menu helpers, the Finished file row and the
  end-of-run reveal; remux tests use the new name; a UI test's fake lock is now dated now. Suite 688 passed.

## CP76 — a run shows only under its own episode; Remove episode with checkboxes; locks owned by other programs (owner, 2026-11-25)

- PC-A: after *Run intake* on S02E01, S01E20 also showed "running 0%" and the same steps, as if both had started.
  Only S02E01 ran (log 11:48:06): the list's "running %" followed the **selected** episode, and the Progress tab kept
  showing the live run whatever episode was clicked. Now `MainWindow.run_episode` is the run's own episode: only its
  line says running (kept current on each step event when another is selected); another episode shows its own saved
  progress, read only, with "a run of … is going on in this window; select it to follow it"; the window title,
  taskbar, notifications, the end-of-run banner and the final-file reveal follow the run, not the selection.
- The stale S01E20 lock (CP75) still blocked the cleanup on PC-A: the new start-time check did not apply. A lock is
  now also stale when its pid belongs to a program that is not Python (`process_name`, `could_be_fstk`), and the
  start time is read before anything that Windows may refuse. The "being worked on" message names the process and when
  it started (`describe_process`), and says to close it if no window is running that job.
- Owner: **Remove episode…** is now checkboxes: *Just the episode entry in the app* · *Project (manifest, jobs,
  approvals, logs)* · *Working files* · *LaserDisc captures archive* (each with its folders and sizes) · *Everything*
  (grays the others out). Ticking the project ticks (and locks) the entry; nothing is ticked at first and Remove stays
  off until something is; total to free shown. `removal.PARTS`/`parts_of` (the old scope names still work). Removing
  only the entry writes `removed-from-list.json` (the episode leaves the list, its project and files stay); adding the
  episode again (catalog or local folder) brings it back. Captures from a folder the person chose are shown with path
  and size but cannot be ticked: fstk never deletes those.
- Tests: run vs selection, lock owned by another program, independent parts, entry-only hide and re-add, the dialog
  (paths, entry lock, Everything, chosen-folder captures). Suite 693 passed.

## CP77 — captures in a folder you chose can be removed (2026-11-25)

Owner decision: the Remove dialog may delete a capture folder the person pointed fstk at, not only one fstk downloaded.

- `workspace/removal.py`: `Item.chosen`; `unsafe_chosen_folder()` refuses links, files, drive/share roots, the home folder, and any folder that is or contains fstk's own roots (data, media, artifact roots, downloads, DVD, shared). A chosen folder that passes becomes a tickable `captures` item; `captures_kept` is gone. `remove_episode` applies the same check again before deleting.
- `ui/remove.py`: captures box enabled for a chosen folder, note in red ("fstk did NOT download these…"), and an extra confirmation: type the folder name (`confirm_chosen_folder`); a wrong name deletes nothing. "Everything" includes it, behind the same confirmation.
- Tests: chosen folder deleted alone; fstk's own folders refused (3 cases); dialog typed-name flow. Suite 696 passed, 1 skipped.

## CP78 — a file held open no longer stops a removal (2026-11-25)

Removing S01E20's captures failed with WinError 32 on `…-In the Hands of the Prophets-L1.tbc` (held open on the share) and stopped at that file.

- `workspace/removal.py`: `_delete` now carries on past anything that cannot go (clears read-only flags, then retries once) and returns what was left. `remove_episode` deletes all it can, keeps the project record when anything was left so the removal can be retried, and raises one message naming up to five files, the error, and (best effort, `holders`) the local program holding each. The message says a program on the share's own computer may be the holder.
- Test: a held file leaves the rest deleted and the project kept; a retry after release completes. Suite 697 passed, 1 skipped.

## CP79 — Run intake no longer freezes on the EFM step (2026-11-25)

S02E01 "Run intake" went Not Responding at `step-start efm-decode`. The crash log's dump showed the worker in `efm.estimate_wav_bytes` → `json.loads` of the capture's `.tbc.json` (hundreds of MB, one entry per field, read over the network); the parser holds Python's lock, so the window could not repaint.

- `stages/efm.py`: `_field_count_quick` reads only the last and first 4 MiB and regex-matches `numberOfSequentialFields` (ld-decode writes `videoParameters` after the per-field entries). The whole-file parse remains only as a fallback for an unusual file.
- Test: a ~6 MB JSON with the parameters last; `json.loads` is made to fail, so the test proves nothing parses the whole file. Suite 698 passed, 1 skipped.
- Not verified on the Legion yet.

## CP80 — a job lock left by a dead process is taken over (2026-11-25)

After the frozen window (CP79) was force-closed, every Run intake on S02E01 refused at once: "lock held … pid=8404 … owner process is gone (stale)". The lock was provably dead, but only the queue-runner lock was ever taken over; the job lock was reported and left.

- `core/fsio.py`: `exclusive_lock(..., break_stale=False)`. With it, a lock whose owner is gone (this host, process missing, another program, or started after the lock was taken) is removed with a warning in the log and taken over. A live owner's lock, another host's lock and an unreadable one are still refused.
- `workflow/engine.py`: the job lock and the space-recheck lock use `break_stale=True`.
- Tests: stale lock refused by default and taken over when asked; a live owner's lock is never taken. Suite 700 passed, 1 skipped.

## CP81 — adding an episode that already has a project: keep it or replace it (2026-11-25)

"From local folder…" on S01E19 failed with "DS9:S01E19 already has a workspace". Owner: either overwrite the previous manifest or inherit it.

- `workspace/episodes.py`: `existing_for_local(profile, folder)`; `create_from_local(..., existing="error"|"inherit"|"replace")`. `inherit` keeps the project (work, approvals, settings), un-hides it, and sets `sources.downloads_override` to the chosen folder in one manifest transaction (journaled). `replace` deletes the old project record through `remove_episode({"project"})` (refuses while a job runs; media untouched) and creates a fresh manifest. The CLI keeps the old refusal.
- `ui/picker.py`: when the episode has a project, a dialog offers Keep the project / Replace it / Cancel, with what each does. `ui/services.py`: `existing_for_local`, `existing=` passthrough.
- Tests: inherit re-points the sources and keeps the work; replace gives a new manifest and keeps media. Suite 702 passed, 1 skipped.

## CP82 — remove an idle episode while another runs; Archive adds get keep/replace (2026-11-25)

- `ui/app.py`: Remove episode… is refused only for the episode that is running in this window (and the service still refuses a running job or queue item); another episode's run no longer blocks it, and its progress stays on screen.
- `workspace/episodes.py`, `ui/services.py`, `ui/picker.py`: `create_from_catalog(..., existing=)` and `existing_for_catalog` mirror CP81: adding an Archive episode that already has a listed project asks Keep the project (points it at the Archive item, drops an older local-folder override) / Replace it / Cancel.
- Tests: catalog keep/replace; removal allowed for another episode and refused for the running one. (A Qt abort in `test_ui.py` after `test_ui_cleanup.py` is the known ordering problem and occurs without this change.)

## CP83 — QC reads the retime report of the current retime (2026-11-25)

S02E02 delivery QC failed "retime output gaps" (edit@1863.1s) although the current retime verified PASS. A re-run of the retime step writes `retime-audio-verification-<run>.json` when a report already exists (the first run writes the plain name), and QC always read the plain file, which was the first run's FAIL from hours earlier.

- `stages/retime.py`: `verification_report_for(reports, map_name)` → the report with the run stamp of the recorded `retime_map`, else the plain file. `stages/qc.py` uses it.
- Test for the file choice. Suite 705 passed, 1 skipped.
- After updating, re-run QC (Restart from QC) on S02E02.

## CP84 — a reused refresh keeps Orc's project; PAD runs are right-aligned (2026-11-27, S02E01 debug bundle)

`fstk-debug-20261125-151937.zip` held two independent failures (no crash, no stale lock):

- **Delivery `stack-render`: `Invalid alignment map: null`.** `StackReference` cached Orc's decision but rebuilt `scratch/pass{n}.orcprj` from the template on every run, so a cache hit in 165 ms saved the project with an empty `alignmentMap` (and no frame maps) and Orc refused it. `stages/stack.py`: the refreshed text is now written to `scratch/pass{n}.refreshed.orcprj` beside the result and read on reuse; a saved result without its refreshed project runs the pass again (so an old cache cannot be reused half-way).
- **Intake `stack-reference`: "CLV time-code PADs of L3 do not line up (83 vs 155)".** `strip_timecode_pads` only understood `PAD_1`; Orc writes `PAD_2` when a capture also lost the picture just before the disc's skipped number, so P2's `PAD_2` counted as one frame and shifted every later position by one (its grid read 72, and the union of aligned positions 155). `tools/orc_project.py`: PAD tokens are read as runs (adjacent `PAD_n` summed), a run is right-aligned to the time-code boundary (only its last frame is the time code's; the rest stay for the stacker), and a capture's grid is the longest chain of runs one or two periods apart, so its own faults no longer join the grid and an already-stripped project still comes back unchanged.
- `strip_timecode_pads` now fails closed when a project has no measured frame maps at all, instead of reporting "no PADs" and recording a PAD-inclusive `stack.frames` (ADR 0004).
- Tests: the S01E20 PAD fixture unchanged; a `PAD_2` run; a project without maps; the refreshed-project cache and a cache that lost it. Also `tests/unit/test_catalog_index.py`: `truncate()` is only sparse on POSIX, so its local-status test wrote the catalog's real sizes (106 GB) on Windows and filled C: — it now uses 4 KiB files (that fill made 46 unrelated tests fail in one run).
- Measured on the real S02E01 refresh (`pass1.orcprj`): 83 time-code PADs on every capture, union 83 (was 155), kept faults L3 0, L1 1, L2 0, M1 21, P1 1, P2 2; `stack.frames` 83110 → 83027.
- Next: restart the app (it holds the old code), then Restart from `stack-reference` on S02E01 — `pass1.refreshed.orcprj` was seeded from the 15:55 refresh whose cache key still matches, so the pass is reused in seconds instead of re-refreshing for 44 minutes.

## CP85 — the same PC is not "another machine" when its host name changes case (2026-11-28)

Creating a workspace (the step that starts a download) stopped with "Cannot create workspace: …\device.json belongs to machine 'LENOVO-LEGION-5', this profile is 'Lenovo-Legion-5'; profiles and identities are never copied between machines". It is the same PC.

- Cause: `device.json` was written on 2026-11-24 from the v38-imported profile, whose `machine` was upper-case. `fstk setup` later rewrote `machine.json` from `socket.gethostname()` (`Lenovo-Legion-5`). `workspace/device.py` compared the two names exactly, so the machine-local identity (and, next, the shared `devices/<NAME>-<ID>/device.json` marker) looked like another computer's file. Host names are case-insensitive on Windows and macOS.
- `core/fsio.py`: new `same_host(a, b)` (trim + casefold). `workspace/device.py` uses it for `device.json` and the shared device marker; `LockInfo.local_process_alive` uses it so an old lock written with the other spelling is still recognized as this host's (otherwise it would count as another machine's and never be cleared); `workspace/space.py` uses it when pruning dead reservations (a stale row under the other spelling would otherwise keep counting against free space).
- Also normalized the two existing markers on this PC to the profile's spelling (`%APPDATA%\FromStunToKill\device.json` and `W:\FSTK Shared\devices\LENOVO-LEGION-5-4623C9A8\device.json`; same instance id `4623C9A8`, folder name unchanged), so the running app — which still holds the old code — unblocks without a restart.
- Tests: identity and shared marker match the same host in any case; a lock naming this host in upper case is still local; a dead reservation from this host in upper case is pruned. Subset 41 passed; the one failure (`test_presence_handoff_adopt_and_freeze`, symlinked volume path) is the pre-existing Windows symlink-resolution difference, unrelated to this change.

## CP86 - Run intake for another episode while one is running (2026-11-28)

While one episode's plan ran in the window, selecting another episode grayed out Run intake: the gate was "this
window has a run", not "this episode has a run". The owner wants a download to start while processing carries on.

- `ui/app.py`: `set_run_enabled` still reflects the window's own run, but `_allow_intake_beside_run` re-enables Run
  intake (and the main Run button when intake is next) for any other episode. The running episode's own second run
  stays refused, and `run_intake` refuses it again if called directly.
- `run_intake` for another episode adds an intake item to the queue and starts the queue if it is stopped. The
  queue's rules still apply: one heavy job at a time (`engine.HEAVY`), at most two items, and one item per episode,
  so the download can go on while the heavy steps wait and the same episode never runs twice. If another window
  runs the queue, the item is left for it.
- Tooltip says so. Test: `test_ui.py::test_another_episode_may_run_intake_beside_a_run` (run here with a local
  pytest-qt stand-in because this venv has no pytest-qt; the non-GUI `test_ui.py`, `test_queue.py` and
  `test_review_fixes.py` subsets pass).

## CP87 - a job from an older app no longer kills the run; a settled review hides the old one (2026-11-28, Mac bundle)

`fstk-debug-20261128-171602.zip`: no crash. Two failures with one cause: jobs saved before ADR 0004 retired the
PAD stages still name `pad-audit` and `pad-repair`, and nothing checked that before running them.

- 10:16 "Restart from here" on `delivery-ds9-s02e03-20261124t035441` marked the steps to run again, then the run
  died at once with `ERROR: unknown stage 'pad-audit'; known: ...` - the plan was never startable.
- 17:15, after the new delivery had finished with the A/V review waiting, the Reviews tab still offered the *old*
  job's DVD-alignment review. Approving it recorded an approval for the old job and tried to continue it; the same
  unknown-stage error appeared, and the new job's waiting A/V review was never reached.
- `workflow/engine.py`: `retired_steps(plan)` and `retired_steps_message(job, retired)`; `validate_plan` refuses
  such a plan up front and names the steps, saying to start a new run (finished steps are carried over) instead of
  the bare "unknown stage" list.
- `ui/services.py`: `pending_reviews` now looks at every step that settled a review (`awaiting-review` or
  `passed`), not only the waiting ones, and keeps the newest per review. A later job that passed the stage (or is
  itself waiting) settles an older job's review, so it is no longer offered. Steps of stages this version no longer
  has are skipped rather than raising. `restart_from` refuses a retired plan before marking any state.
- `ui/app.py`: `continue_job` checks the job's plan first; a retired plan says so and offers "Run to delivery"
  instead of starting a doomed run.
- Tests: `test_ui.py` (a newer passed stage hides the older waiting review; restart from an older app's plan is
  refused and leaves its state alone), `test_engine.py` (the message names the retired step and says "new run").
  `test_ui.py` 26 passed, `test_engine.py` 24 passed (the Qt teardown abort at process exit is the known one).
- The Mac's own S02E03 needs nothing else: the new job `delivery-ds9-s02e03-20261128t181624` has every step passed
  except the A/V review (`qc`), and that is now the only review offered.

## CP88 - the Mac trusts no certificates, so archive.org cannot be verified (2026-11-28, Mac bundle)

`fstk-debug-20261128-183614.zip`: intake for S02E06 failed in 0.08 s, before any bytes moved.

- `state.json` (job `intake-ds9-s02e06-20261129t023456`, step `download`): "Could not read Archive metadata for
  'DS9-S02E06-LaserDisc-Copies': <urlopen error [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed:
  self-signed certificate in certificate chain>". The item is fine; the doctor was all PASS, because nothing
  checked whether this Python trusts any root at all.
- Cause: a python.org Python on macOS ships an **empty** certificate store until "Install Certificates.command"
  is run. OpenSSL then reports archive.org's chain - which ends in the self-signed "Go Daddy Class 2 Certification
  Authority" root - as "self-signed certificate in certificate chain", which reads like the server's fault.
  `urllib.request.urlopen` was called with no context in all three HTTPS users (archive metadata/download,
  catalog refresh, the Orc installer), so every one of them was affected.
- `core/tls.py` (new): `ssl_context()` builds one context - the default one, plus certifi's bundle, plus the
  system bundles (`/etc/ssl/cert.pem`, the Debian/Fedora/openSUSE paths) - built once, and never weakens
  verification (`CERT_REQUIRED`, hostname checking). `trust_store_size()` reports how many roots it has.
  `tools/archive_http.py` (metadata and every file request), `catalog/build.py` and `install/orc.py` now use it.
- `pyproject.toml`: `certifi>=2024.2.2` is a declared dependency, so the launcher's environment stamp changes and
  the next start updates the environment with a usable bundle (the system bundle already fixes it on most Macs).
- `tools/doctor.py`: new `https:trust store` check - PASS with the root count, FAIL with "restart FromStunToKill"
  when it is zero, so this can never again look like a healthy machine.
- `tools/archive_http.py`: a certificate failure is reported once with that instruction (and is not retried - a
  retry cannot fix a trust store); the metadata and download paths share one hint (`CERT_HINT`).
- Tests: `tests/unit/test_tls.py` (one context, roots present and verification intact, both HTTP users pass it
  through, the certificate message says what to do); `test_tls.py` + `tests/integration/test_archive_http.py`
  11 passed. `test_cli.py` passes. The rest of the unit run is the pre-existing Windows-only set (POSIX paths,
  `ffmpeg.EXE` vs `ffmpeg`, `<user>` redaction, Qt without pytest-qt), unchanged by this work.
- Mac next: restart FromStunToKill (the launcher updates the environment and installs certifi), then Run intake
  for S02E06 again (a new job; the failed one has no downloaded bytes to reuse).

## CP89 - the episode list and Progress tab agree with the queue (2026-11-29)

S02E08 showed "not started" in the left column while the Queue tab had its Intake "Running" at 0%, and the
Progress tab for that episode showed an old/interrupted job. Two causes, both in the same-process case:

- `ui/services.py:episode_status` read only saved job states and a job lock. A queue item running inside this
  process was therefore invisible to the episode list (and "not started" is what an episode with no job yet
  looks like). Nothing refreshed the label as the queue moved anyway.
- `ui/app.py:_show_saved_progress` treated `job_runner(...) == os.getpid()` as "not running" (correct for a
  window run, which has its own live tracker) and so loaded the queue job's saved state with `live=False`,
  stopped the watcher, and showed its steps as "interrupted": a run that is going on looked dead.

- `ui/services.py`: `queue_item(episode)` returns the item that speaks for the episode now (running, else one
  needing attention, else waiting; a finished item is left to the saved job). `episode_status` uses it:
  "running intake 42%" (busy), "waiting in queue" (quiet), "intake failed/blocked/stopped" (bad/warn), and
  "needs you" for a queue item waiting for review. The live percentage and step come from the item while this
  window runs the queue; another window knows only "running intake" (those fields are not saved).
- `ui/app.py`: the Queue tab's `changed`/`finished`/`idle` signals now update the episode list. When the
  selected episode's item starts, the Progress tab switches to the queue's **own live tracker** (the same
  object the queue row updates), so steps, per-step %, messages and ETA are identical in both views; Pause and
  Cancel are hidden (they drive a window run, not a queue item) and Restart is not offered. Each later event
  refreshes that view; when the item settles, the tab returns to its saved result and Restart is offered
  again. A queue running in another window still follows the saved state through the 3 s watcher, now with
  `live=True` and "running in another window (pid …)".
- The 1 s timer now runs while a queue item runs too (`_tick`): it refreshes the labels of running episodes
  once a second (a 4 MB download block is not a reason to re-read every job), while the panel follows the
  queue's events directly. `_done` keeps the timer going when a queue item is still running; the queue going
  idle stops it. A waiting item's saved result is labeled "waiting in the queue", so an old finished run is
  not mistaken for work that is going on.
- Tests: `test_ui.py::test_episode_status_follows_the_queue` (waiting → running 42% → failed → stopped →
  waiting) and `::test_the_progress_tab_follows_a_queue_run_live` (the queue's tracker is shown, 42% → 75%
  bars, label says "running intake 42%", Pause hidden, Restart refused; after a review the saved result is
  shown, Restart offered, label "needs you"). `test_ui` 28 passed; `test_ui` + `test_queue` + `test_engine` +
  `test_review_fixes` + `test_resume` 110 passed, 1 skipped (POSIX zombie), exit code 1 is the known Qt
  teardown abort.
- Restart the app (both machines) to pick this up; the running app still holds the old code.


## CP90 — review of the 2026-11-30 morning runs (Legion S02E08, Flex S02E05, Mac S02E06)
- Mac crash: the opening-pack result was handled by a lambda on the worker thread, so Qt widgets were touched off the
  window thread (abort). Now a bound `@Slot` (`_pack_done_slot`) with the episode kept in `pack_episode`.
- Same episode started twice (Flex, Legion): `run_delivery`/`run_intake` now ask `services.run_blocker(episode)` (job
  locks, queue RUNNING/QUEUED) and show "Already running" instead of starting a second run.
- Delivered-stream check failed on a muxer-rounded sample aspect ratio: SAR now compared with a 1e-4 tolerance; DAR stays exact.
- Episode-quality "worst moments" covered only the opening (the first 500 residual dropouts all lay in the first 12 s and
  equal scores were broken by time). The residual list is now spread evenly over the episode (`spread`), and
  `pick_moments` spreads equal-rank candidates over the episode.
- Tests added for each. Suite 725 passed, 1 skipped.

## CP91 — retime chart + review, per-episode download folder, Show-in-folder fix
- **Retime verification you can look at.** `media/retime_chart.py` draws `retime-audio-verification[-run].png`: offset of the
  retimed 5.1 from the LD audio along the episode (±20 ms band, median, every edit marked red/green, the stretches
  just before/after an edit enlarged, out-of-scale dots pinned with their value) and, below, how alike the two sounds
  were. A mismatch no longer fails the step: `dvd-retime` now has a `retime-audio` review (held only when the check
  fails), with the chart and a plain summary (says when everything except the edit is fine). Downstream audio waits for
  the approval, video steps run on, QC still lists the edits that did not line up. The retime takes about a minute, so
  the review is waiting long before the multi-hour video steps finish (S02E08 failed twice with 5 h of video each).
  The report now also lists `skipped_chunks` (too unlike to trust).
- **Download folder per episode.** The catalog picker has "Download to…" / "Use the app's folder": the choice is stored
  as `sources.downloads_base` on that episode only (`Profile.episode_downloads`: override > base > app root); intake,
  stack, space gate and Remove follow it, Remove treats it as fstk's own download (the chosen-capture-folder rule is only
  for folders the person pointed at). Shows free space and the episode's size. Existing project + "Keep" can change it.
- **Show in folder (Windows).** `explorer /select,"path"` needs the quote around the path only; Qt quoted the whole
  argument when the path had a space and Explorer fell back to Documents. `ui/reveal.py` passes native arguments, and falls
  back to the nearest existing folder.
- Proposal doc (not built): machine scheduling and Emissary.
- Tests: chart/headline, retime PASS run writes the chart, download base (profile, project, removal, picker),
  reveal command. Suite 734 passed.

## CP92 — special extended episode (Emissary) as a linked pair (ADR 0008)
- Picker: "Special extended episode" checkbox → multi-selection; "Create linked pair" for two consecutive episodes of
  one season (`episodes.adjacent_pair`, `create_pair`). Emissary's parts are `pair_only` in the catalog
  (`PAIR_ONLY_REASON`); selecting either one shows `PAIR_NOTE` in the details.
- Each part is an ordinary project; `sources.pair` + `mode.format = two_part` link them. The DVD chosen for one part
  is recorded for the other if it has none. The queue adds both parts for either one, grouped, Part I first; a part
  whose partner was removed queues alone.
- Part II's `dvd-alignment` requires Part I's accepted alignment (same DVD file) and searches the DVD from where
  Part I's last act ends (`alignment.measure(dvd_start=)`, `shift_dvd`), offsets reported in whole-DVD frames, search
  300 s back for Part II's recap/title. Synthetic tests: Part II lines up there; Part I unaffected by the trailing DVD.
- Not yet checked on real discs: Part I's LD audio clock and retime with the DVD continuing past the LD.
- Suite 743 passed.

## CP93 — machines in the shared workspace (scheduling option 1), combined-DVD file names
- `workspace/machines.py`: every running app writes `devices/<DEVICE>-<ID>/machine.json` in the shared folder once a
  minute (off the window thread): idle / running (episode, kind, step, ETA from the progress tracker), its waiting
  queue items, and its own stage medians from `timings.json`. Stale after 5 min ("not heard from since …").
- Queue tab: a Machines table (state, doing, until about, waiting, last heard; "Free now: …"), read in the
  background (`ui/machines_view.load_async`, result delivered on the window thread). Picker: one-line summary.
- Episode › Hand off… is now a window listing every machine with what it is doing, when it is free, and how long the
  rest of this episode's intake/delivery would take there (`services.remaining_stages`, `handoff_estimates`: the next
  plan minus the newest job's passed steps, summed from that machine's medians; stages it never ran are named, not
  guessed). One click hands off; nothing is scheduled automatically.
- DVD search finds a file holding several episodes for any of them (`dvd.names_episode`: "S01E01-2", "S01E01-E02");
  the owner's Emissary DVD is `V:\DS9S1D1\Deep Space 9 - S01E01-2 - Emissary.mkv`.
- Tests: machines status/estimate/services/view/hand-off window, combined DVD names. Suite 750 passed (+ the known
  flaky black-frame test). The intermittent Qt abort in test_trim → test_ui_cleanup → test_ui also happens on CP92 code.

## CP94 — S02E08 QC failure: approved retime edits, two-step edits, LD-only fill placement
- **QC respects the retime-audio approval.** S02E08 (Legion): the review was approved ("Good enough!") at 17:39 and
  QC failed at 17:51 on the same two edits. `qc.retime_acceptance` reads the current `retime-audio` approval; when it
  covers exactly the verification report QC reads (unchanged), `retime_gap_status(..., accepted)` gives WARN naming
  who accepted it and the note; the edits stay in the review intervals. Missing / rejected / stale / another run's
  report → FAIL as before.
- **Edits made of two steps.** The S02E08 failures were real: out 19:45–19:55 measured −60 ms (an ordinary chunk
  too), and the 10 s before 4:21 −300 ms; the steps after both edits were right. The windows `dvd-ld-audio` matches
  are 12 s apart and both lay between the last window and the edit. `retime_map.refine_gaps` scans every gap between
  segments (3 s windows, 0.25 s, ±0.5 s lag against both neighbors) and inserts a segment where ≥ 1.5 s sits at a
  steady third offset; `build_map` then places two switches. Listed as `sub_segments` in the retime map.
- **LD-only fills started late.** For an LD-only edit the stretch neither line matches is the LD-only material
  itself; the score difference there is noise, and the cut landed anywhere in it (2.25 s late for a 2.8 s fill in
  the test, DVD sound from after the gap playing there). Now no-evidence there and the cut is at its start
  (within 0.5 s in 3 seeds × 3 lengths). DVD-only edits unchanged.
- Tests: QC acceptance (approved, other run, changed, rejected), two-step edits (60 ms + 2.1 s, −0.3 + −2.8 s,
  0.3 + 1.0 s), no extra segment for a plain edit, LD-only fill placement. Suite 765 passed.
- Next: re-run S02E08's retime on Legion; if the chart is green, re-run QC (or approve as is and re-run QC only).

## CP95 — delivered file naming: "<Series> - <SxxEyy> - <Title> - LD.mkv"
- Owner: "Deep Space 9 - S02E08 - Necessary Evil - LD.mkv" replaces "S02E08-23.976-final-output.mkv" for future
  deliveries. `remux.final_stem` (series from `SERIES_FILE_NAMES`: Deep Space 9, Voyager, The Next Generation; title
  from the manifest; characters Windows/macOS refuse are dropped, ":" → " -"; no title → the title part is left
  out). Later revisions are "… - LD-r2.mkv". Files already delivered keep their names.
- Leftovers: earlier deliveries in either naming are found (`remux.is_final_output`); other episodes' files never.
- Settings text updated. Tests: naming, remux stage, leftovers. Suite 767 passed.

## CP96 — end-of-run crash on Legion; machine name in debug bundles
- Legion S02E08 QC re-run finished, then "TypeError: cannot unpack non-iterable bool object": CP91's `reveal` unpacked
  `QProcess.startDetached()`, which returns a plain bool on that PySide6 build. `reveal.started` accepts either.
- Debug bundles are named `fstk-debug-<machine>-<time>.zip` (`diagnostics.bundle_name`; app and `fstk bundle`).
- Fresh S02E08 retime with CP94: PASS, median −5.5 ms, 100 % within 20 ms, all 7 edits line up; refine_gaps found the
  −55 ms step before 19:57 (sub-segment 1237.25–1246.75 s wav) and the LD-only fill moved from 4:20.6 to 4:18.1.
- Flex S02E05 analyzed (see the session reply / next CP): a window run of the same episode, started before the
  duplicate-run guard reached Flex, invalidated the queue job's cadence output at close; on restart the queue job
  started again from cadence. S02E07's canceled stack render left a partial master under the final name.

## CP97 — every run through the queue; one job per episode; Progress tab follows the live job (ADR 0009)
- Owner, after the Flex S02E05 restart (a window run of the episode beside the queue's job changed the queue job's
  cadence output; on restart the queue job started again from cadence; the tab showed the dead job): A–F.
- **B** `Engine` holds `.episode-run.lock` (stale owners taken over) around the job lock: a second job of an episode
  stops before touching anything ("already being run by <job>").
- **E** stack-render renders into `…stack-master.partial.mkv` (+ `.partial.orcprj`), renamed after the frame proof;
  a master whose frame count is not the episode's (S02E07: 7,685 of 83,132) is moved aside as `.previous-attempt`
  and rendered again; a complete one is reused as before.
- **D** start-up `Services.sweep_stale_locks` (job, episode, manifest, queue-runner locks of dead local processes,
  logged); queue resume and the interrupted-step rule were already right.
- **C** `Services.current_job`: queue's running job > a live process's job > the job a queue item will carry on >
  newest; used by the Progress tab, the run picker (marks the queue's job) and the episode list. A running queue item's
  tracker shows from its first moment, a waiting one its plan's steps; Pause/Cancel on the tab drive the queue run;
  queue events go to the window log and notifications; the end-of-run banner comes from the queue's end.
- **A/F** `start_plan` → `QueueStore.add_plan` (kind from the job id; `run` for review-window work; not added twice;
  Retry keeps a `run` item's plan); Run intake / Run to delivery → `_run_episode_work`; "Already in the queue:
  delivery, running (qc), place 1 of 3 …" (`describe_queue_item`). The window's own runner is unused (clean-up later).
- The catalog check's QThread no longer belongs to the window (`_BACKGROUND`): a closed window destroyed it while
  running ("QThread: Destroyed while thread is still running") — the intermittent Qt abort in the suite.
- Tests: episode lock, stale-lock sweep, current job (Flex scenario), stack partial/previous-attempt, queue-only runs
  (not twice, end banner, other episode joins), UI tests moved from "window thread" to "queue idle". Suite 774 passed,
  clean exit.

## CP98 — queue never started after a restart; stopped items held new work; LD top band and side bars
- **Run said "started" and nothing ran (Mac S02E09, Flex S02E07).** `QueueRunner.running` is the saved flag; after a
  restart with nothing waiting the window's dispatcher was never started, and `start_plan` only called `start()` when
  the flag was off. `start_plan` now always calls `runner.start()` (idempotent).
- **A stopped item held new work forever (Flex S02E07).** The delivery that failed at 10:11 held the intake and the
  restarted delivery queued at 11:44. `queue.holds`: a waiting/running item always holds later items of the episode
  (or pair); a stopped one (failed, blocked, stopped, review) only holds what was queued before it stopped.
  `QueueStore.holder` names it; `start_plan` says "queued behind its delivery (failed)" instead of "started".
  `add_plan` carries a stopped item of the same job on in its place (Restart from here, Run again).
- S02E07's 7,685-frame master: CP97 already moves it aside and renders again; the run never got that far.
- Debug bundles include `queue.json` and `queue-runner.lock`.
- **LD top band and side bars (FINDING-LD-TOP-BAND-AND-SIDE-BARS).** `geometry.ld_crop` replaces `active_crop` for
  the LD: `edge_band` cuts leading rows that are black, data (line-21 captions) or the half-line (each row against
  the row two away, per half, over the frames); `side_edges` finds each side's edge as the first column holding 90 %
  of the plateau against the column 4 further in (median over frames with picture beside that edge; stretches widen
  it only for a ≥3-column shift); all rounded to even toward the band/bar. 120 sampled frames for geometry (the
  36 for levels and the DVD unchanged). With a DVD: each sample's DVD frame is the best match in its ±4 window,
  `register` (OpenCV ECC) places the DVD on the LD, `lock_geometry` takes the SAR from the registration (DVD SAR ×
  sy / sx) instead of forcing the DVD's DAR, and `dvd_cross_check` flags a trim that cuts picture the DVD shows.
  S02E08's real frames: top 4 (rows 0 data, 1 captions, 2 half-line, 3 one row above the DVD's frame), left 4,
  right 4, bottom 0 → 480 lines.
- Tests: queue holding/carry-on, restart running flag, band/half-line/caption, dark episode, registration + SAR +
  cross-check. Suite 779 passed (the exit-time segfault is back).

## CP99 — resizable panes
- Owner: every pane resizes with the usual drag-the-edge behaviour. `ui/panes.py`: `splitter(...)` / `style(...)` —
  7 px handle, invisible at rest, a soft band on hover/press, resize cursor, "Drag to resize" tip, panes cannot be
  dragged to nothing, positions remembered (`pane_sizes` app setting, saved 0.6 s after a drag settles).
- Main window: episode list | episode area ("episodes"), main | log ("log"). Queue tab: queue | Machines ("queue",
  `QueuePanel.attach_below`). Reviews tab: list | what it shows | how to judge + details ("reviews"). The picker and
  the delivery review window's existing splitters get the same handle.
- Test: handles findable on all four, a dragged edge is remembered by a new window. Suite 780 passed.

## CP100 — Episode picker: Begin download
- "Use the app's folder" is now "Download to default".
- New "Begin download" button, right of "Download to…" and "Download to default"; grayed until an episode is selected (for a linked pair, until a valid pair is). It creates or opens the workspace and starts that episode's intake through the queue.
- Tests: `test_begin_download_needs_a_selection_and_asks_the_app_to_start_intake`.

## CP101 — Resumed download: progress and time left match what is happening
- Cause (S02E10, Flex): after a restart the Download step counted only files it had already reported, so the bar started near 0 % although most bytes were on disk, and re-reading a file already on disk (MD5) reported nothing, so the line showed the previous file's "2.31/2.31 GiB" while the app was really checking another.
- Intake now starts the bar from the bytes already on disk, and shows "Checking <file> already on disk (x/y GiB read)" while it re-reads (cancel works during the check).
- Progress events carry `start_fraction`; the time left uses only what this run has done since it started, so resumed work does not make the estimate absurdly short.
- Tests: `test_resumed_step_time_left_ignores_what_was_already_done`, `test_resumed_download_reports_the_check_of_what_is_on_disk`.

## CP102 — Review 2 items built: build identity, update banner, several-episode start, space forecast, overview board, peer reviews, resume status, encode check, lossless intermediate, media hand-off, install kit (owner, 2026-12-01)
Owner asked for items 1–4 of `claude/DEEP-REVIEW-2.md` plus the encode check, U4–U6, Q3 (as a per-episode setting taken at intake) and P4.

- **P1 build identity** (`fstk/build.py`): checkpoint from the newest `## CPnnn` here + commit from `.git` (no git program), or a `BUILD.json` stamp. Window title, Help › About, debug bundle (`build.json`, name `fstk-debug-<machine>-CPnnn-<time>.zip`), `machine.json` (`build`) and `status.json` (`fstk_build`). Machines table: Version column, a different version flagged; the log notes it once.
- **P4 update ready**: the window compares the folder's build with its own; banner names the new checkpoint; "Restart now" when idle, "Restart when idle" while work runs (`QueueRunner.pause_new`: nothing new starts in this app, not saved; restart once idle, the queue carries on). Settings › General › Updates makes it automatic. `restart_app` now also refuses while the queue is busy (it used to check only window runs).
- **U1 several episodes from the picker**: multi-select; "Begin download (N)" creates each workspace and queues each intake in list order (`MainWindow.start_intakes`); the download line sums their size. Delivery is not queued with it (it needs the DVD choice first).
- **U2 space forecast** (`workspace/forecast.py`, `Services.space_forecast`): waiting queue items added per drive in queue order against free space minus running reservations and the reserve; first item that does not fit named on the Queue tab (red). Measured figures only: download = catalog size minus capture bytes on disk; delivery = plan `planned_gib` (master + encode); unknown until intake measured it is listed as not counted.
- **U4 Overview tab** (`workspace/overview.py`, `ui/overview.py`): every episode on this machine and every peer (from `status.json` jobs) against Download, Stack, Align, Audio, Video, Encode, QC, Delivered (✓ ▶ ● ✗ ◐) plus "Waiting for you"; double-click opens one of this machine's episodes.
- **U5 reviews waiting elsewhere**: `machine.json` carries `awaiting` (this machine's pending reviews); Machines table "Needs a person" column, picker machines line, and a desktop notice for each new one (the window reads peers every minute).
- **U6 resume status**: `StageContext.resume_from(fraction, message)` — the bar starts at the kept share, the message says what is kept, every later report carries `start_fraction` (time left = this run's pace). EFM decode ("kept N finished decode(s) …", "[k of n]" counts all captures), stack reference (a reused refresh pass), and **video-quality now resumes**: `ScanCheckpoint` saves the scan every 3,000 frames (JSON + npz of the sampled luma), keyed on chain text/frames/conceal/chroma/lossless; a new run re-reads only the 6 frames the dropout window needs and continues; removed when the step finishes.
- **Q5 encode check** (`media/fidelity.py`, `FFmpeg.luma_frames`, `encode_fidelity`): 8 places × 3 frames, luma PSNR and SSIM of the encode against its source chain; gross-failure gates (median PSNR < 30 dB, a frame < 24 dB or SSIM < 0.85) fail the encode; figures in `encode-final.json` → `fidelity`. Gates are not measured on real episodes yet: watch the recorded values.
- **Q3 lossless intermediate** (ADR 0012; `tools/lossless.py`): Settings › General checkbox; `mode.lossless_intermediate` set when a new intake plan is written (`Services.record_lossless_choice`), kept until the next intake. With it on, video-quality tees the chain's y4m to intra FFV1 while scanning (`VapourSynth.iter_planes(tee=)`), one segment per resumed run, trimmed and joined by stream copy and frame-counted; finishing is built on a `core.bs.VideoSource` source script carrying the chain SHA; encode accepts it only for the current chain (`lossless_finish_matches`). Unproven → falls back to the chain with the reason in the notes.
- **M1 media travels with a hand-off** (ADR 0010; `workspace/media_transfer.py`): inventory includes capture files and `{volume:…}` reachability; hand-off window "Send this episode's media through the shared folder (N GiB)" (background copy into `<shared>/transfer/<episode>-<time>/`, `complete.json` last; files on a volume the receiver declares are skipped); receiver brings missing files directly or from the transfer folder, verifies size + head/tail hash, removes the transfer folder when done; captures recorded as `downloads_override`; Episode › "Bring the media over" (also offered right after adopting). `machine.json` lists the machine's volume names.
- **P2 install kit** (ADR 0011; `install/kit.py`, `fstk kit build`, launcher `kit`): per platform wheelhouse (`pip download`, `kit.json` with the requirement hash), FFmpeg/FFprobe/7-Zip copies (+ DLLs on Windows), pinned Orc installer with SHA-256. Launcher installs from the wheelhouse with `--no-index` when the hash matches (FSTK_KIT, `<app>/kit`, `<shared>/kit`); setup prefers kit tools (copied to this machine's tools folder, kept only if they run) and installs Orc from the kit. The private Python is still downloaded.
- Fixed on the way: adopting an episode with no captures no longer needs a downloads folder (a modal warning hung a test).
- Tests: `test_build`, `test_forecast`, `test_overview`, `test_fidelity`, `test_lossless`, `test_kit` (new); additions to test_ui, test_picker, test_machines, test_install, test_ui_cleanup, test_stack_stages, test_efm_stages, test_quality_stage, test_encode_stage, test_shared_workspace.
- Not verified on the machines: all of it. Watch first: the update banner after the next sync, the encode check's figures, BestSource indexing time for the FFV1 file, transfer speed over the share, a kit built on Legion used by Flex.

## CP103 — Captures deleted after the stack (one-click), stacked hand-offs without captures, every-byte check for the lossless sources (owner, 2026-12-01)
Owner: disk space allows one episode per drive on most machines, so: "Drop the captures once the stack is approved … make it a one-click prompt (Delete / Don't delete yet)"; "Send only what's still needed on a handoff after the stack"; "Hash the whole file when checking stack masters and lossless intermediates after a transfer, so the lossless-source rule holds". ADR 0013.

- **Captures released** (`workspace/capture_release.py`): `captures_needed(manifest)` is the one rule — not needed once `stack_master` is set and on this disk with `stack.frames`, and (when the episode has EFM) `audio.capture` is chosen. Checked against the code: after `stack-render`, only `archive-download`, `capture-inventory`, `stack-reference`, `efm-decode` and `stack-render` read the capture folder; the delivery reads the master, and `efm-decode` keeps verified decodes without opening the captures. `plan_release` offers deletion only for Archive episodes (a folder the person brought could not be fetched again), not while one of those stages runs, and not while an intake of the episode is queued. Only the inventoried files (and their `.partial`) go; other files in the folder stay; the folder goes when that leaves it empty. Recorded as `sources.captures_released` (utc, by, bytes, files, complete). A failed EFM decode is noted in the prompt (retrying it would mean downloading again).
- **Prompt**: when `stack-render` passes (queue event), the banner asks "… captures (N GiB) are no longer needed and can be downloaded again from the Archive. Delete them to make room?" with **Delete** / **Don't delete yet**. "Don't delete yet" is saved per episode (`captures-release.json` in the state folder) and not asked again; Episode › **Delete the captures…** does it later (confirmed, with the file list). Opening an episode stacked before this shows the prompt once if the banner is free.
- **Stacked hand-offs** (`SharedTree.media_inventory`, `media_transfer.capture_rows(needed=False)`): once `captures_needed` says no, capture rows are listed with `needed: False` and their size, not hashed, not staged into the share, and on the receiver reported as `not needed` instead of missing (`shared.still_missing`, used by the window and the picker). `Services.media_gib` (the hand-off window's size) counts only what is needed.
- **Every-byte check** (`media_transfer.FULL_CHECK` = `stack_master`, `lossless_intermediate`; rows carry `verify: every-byte`): the sender hashes each one as it reads it into the transfer folder (`complete.json` → `sha256_full`; a file already staged by an interrupted run is hashed from the source); the receiver hashes what it reads while copying, then hashes its own copy; all must agree or the copy is removed ("what arrived differs from the sender's file" / "the copy written here differs from what was read"). Brought directly from a shared disk there is no sender hash: the copy must match every byte read. Size + head/tail is still checked first for every file.
- Tests: `test_capture_release` (new: when offered, EFM rule, running/queued intake, only inventoried files, folder removal, record, "Don't delete yet", the banner buttons); `test_shared_workspace`: stacked hand-off without captures, one flipped byte in the middle of a 24 MiB master caught and then accepted when put right, direct-disk every-byte check.
- Not verified on the machines. Watch: the prompt after the next stack render; time the every-byte check adds on Flex's USB HDD; re-running intake after a release downloads the captures again (by design, but it is a large download; the Run button offers delivery once intake is done, and Run › Run intake now asks first, naming the size).

## CP104 — Restart no longer strands the queue; hand-off of a DVD episode fixed, and the DVD travels with it (owner, 2026-12-01)
Two reports from the machines (debug bundles of the Mac and Flex, CP103).

- **Mac: after a restart, Run intake did nothing until Stop/Start on the Queue tab.** The log shows why: "Restart now" started the new copy first and then closed the old one, which took 44 s to stop the EFM decode. The new window started while the old one still held the queue (item running, runner lock alive), so it did not resume; when the old one put the intake back to waiting and let go, nobody looked again. Run intake then found the episode "already in the queue" and only said so. Fixes: (1) `restart_app` closes first; `closeEvent` starts the new copy only after the queue has stopped and its lock is released (`_start_new_copy`); choosing "Keep running" in the close question starts nothing. (2) `QueueRunner.orphaned()`: work waiting in a queue that no live process runs (an item still marked running by a gone process goes back to waiting); the window checks 3 s after start and every 5 s while another window holds the queue (`_adopt_queue`), and resumes it when it was left running. (3) Run intake / Run to delivery on an episode waiting in such a queue starts the queue ("… the queue is running again and it carries on where it stopped") instead of only saying it is queued.
- **Flex: Hand off… crashed** (`file_row() got multiple values for argument 'path'`, from CP102): an artifact recorded by a full path — the DVD the person chose — passed its logical `path` into `file_row`, whose own argument is `path`. Now positional-only. Every DVD episode was affected; the tests only had root/name artifacts.
- **The DVD travels with the hand-off** (owner: "DVD files are fairly small — transfer them during a handover"). A file recorded by the sender's own path is sent like the rest; the receiver, which has no use for that path (a Windows path means nothing on the Mac), brings it into `<its media folder>/<episode>/brought/<file name>` and points the episode's artifact there (`SharedTree._repoint`, at adoption and after bringing). A copy already at the same path on the receiver is used as it is.
- Tests: `test_restart` (a closing window's queue picked up once it lets go, held by a real second process; an item left running by a dead process waits again; the window picks it up; Run starts it; restart starts the new copy only after the lock is released); `test_shared_workspace` (DVD by path: inventory, sent, brought, episode repointed; Windows path names its file on any machine). `test_ui`: the "already running" test now holds the queue lock as a running window does.
- Not verified on the machines.

## CP105 — Closed review windows stop playing and let go of their clips; Remove retries a file Windows still holds (owner, 2026-12-01)
Owner (Legion screenshot): "Removed what could be removed from DS9:S02E10, but 1 file(s) could not be deleted … reports\av-proxy-…\chunk-08.mp4 … open in pythonw.exe (pid 90332)" — "This has been the case with every attempt I've made across all windows devices"; and "the audio/video sync review also keeps the audio playing in the background after approval is given and the approval window is closed".

- Cause: the holder was FromStunToKill itself. `DeliveryReview` / `EfmCaptureReview` are opened with `open()` and only closed, not destroyed, so their `QMediaPlayer` kept its last clip open (and kept playing). Windows refuses to delete an open file; macOS does not, which is why the Mac was not affected.
- `MediaPane.release()` stops the player and clears its source; both review windows call it in `done()` (approve → `accept`, the close button and Escape → `reject`), so closing stops playback and lets go of the file.
- Remove calls `reviews.release_all_media()` (every player in the app) before deleting.
- `removal._retry`: what is left behind is tried again after 0.5, 1, 2 and 3 s (a file just closed, or still read by Defender or the search indexer, stays locked for a moment); folders the retries leave empty go too, never above the folder being removed. What is still held after that is reported as before, and a holder that is the app itself is named "FromStunToKill itself".
- Tests: `test_review_windows` (accept and reject both stop and release the player; `release_all_media`), `test_removal` (a file refused twice is deleted on retry and its emptied folders go; one refused throughout is reported). A real `QMediaPlayer` cannot be made on the headless test machine (no audio device), so the tests use a stand-in player.
- Not verified on the machines.

## CP106 — Hand off… stays available on a handed-off episode: send the media again, hand off again, or take it back (owner, 2026-12-01)
Owner (Flex): "After a failed handover due to disc space, the option to handover is grayed out. It should be re-attemptable."

- Cause: a hand-off freezes the episode on the sender at once; the media copy runs afterwards. When the copy stopped (the shared folder had too little room), the episode stayed frozen, the menu disabled Hand off… for frozen episodes, taking a hand-off back was command-line only (`fstk share reclaim`), and the banner's "Try again" was gone once another message replaced it.
- Episode › Hand off… is now always available. On an episode this machine handed off and nobody has adopted yet it asks: **Send the media again** (when the hand-off asked to send them), **Hand off again…** (takes it back, then the hand-off window: another machine, media or not), or **Take it back** (it runs here again). An episode already adopted elsewhere is not taken back; the person is told it carries on there.
- `SharedTree.reclaim` now also removes that hand-off's own folder under `<shared>/transfer/` (nobody adopted it, so nobody brings those copies), so a retry starts with that room free. `SharedTree.handoff_record`, `Services.handoff_record` / `Services.reclaim`.
- Tests: `test_shared_workspace` (a send that ran out of room, taken back — its transfer folder goes, the others stay — and handed off again), `test_ui` (each choice; an adopted hand-off is not taken back).
- Open (asked the owner): moving media without going through the shared folder's limited space.

## CP107 — Queue order holds for the heavy slot after a restart; an episode running here cannot be handed off (owner, 2026-12-01)
Owner (Flex screenshots): "Resuming ignored the queue order and started a lower-ranked step before the first-ranked step." Queue: 1 S02E07 delivery (running, "audio-quality: waiting for DS9:S02E11 stack-render (one heavy job at a time)"), 3 S02E11 delivery (running, stack-render frame 2500/82899). The same screenshots show S02E11 and S02E12 as "handed off" in the list while S02E11's delivery ran here.

- Cause 1: `HeavyGate` gives the slot to the lowest queue position *among runs already waiting for it*. After a restart every resumed run starts at once; S02E07 (first) spends minutes checking its ten finished steps (hashing large files) before its first scheduling pass, and S02E11 (third) asked first and got the four-hour stack render. Fix: the queue *expects* a run when it starts it (`HEAVY.expect(job, position)`, in the dispatcher for a resumed item and again once the plan is loaded); until that run's first scheduling pass (`HEAVY.arrive(job)` — every ready step has asked by then) a lower-ranked run does not get the slot. The claim also ends if the run stops before scheduling (frozen, preflight). A run that has no heavy step ready (a download) gives up its claim after that first pass, so it does not hold back the heavy work below it.
- Cause 2: `Services.handoff` did not check whether the episode was running here. Now it refuses while a queue item of the episode runs or a job of it holds its lock ("Stop it on the Queue tab first; it carries on from where it stopped on the machine that takes it over"), and removes its waiting items from the queue when the hand-off is made (they would only stop at "handed off").
- Tests: `test_engine` (an expected higher-ranked run keeps the slot from a lower one, not from itself; a run with no heavy step ready gives up its claim), `test_shared_workspace` (running → refused; waiting items removed on hand-off).
- On the Flex now: S02E11's delivery keeps running there until stopped — stop it on the Queue tab if the Mac has adopted it.

## CP108 — Comb-filter comparison: which NTSC 3D comb settings give the cleanest master (owner, 2026-12-01)
Owner: "Let's do it" — render the same short stretch with several comb settings, compare with fstk's own measures and side-by-side stills, keep the winner in the template and record why (project doc `claude/FINDING-CHROMA-DENOISE-AND-TOPAZ.md`, A1b).

Checked first, from the stage manuals shipped with the installed Decode-Orc (Legion): the Video Sink's only noise reduction (`noise_reduction`) is off by default and the template does not set it, so masters have no decoder NR. The template's `adapt_threshold: 0.1` / `chroma_weight: 2` (Orc defaults 1.0 / 1.0) came from the earlier runbook's "sink baseline", unmeasured. Frame Map ranges are stored 0-based (every capture map starts `0-…`).

- `quality/comb_test.py`: for an episode whose captures are on disk, its own stack project (time-code PADs out, as for the master) is rendered once per setting with a **Frame Map between the Stacker and the Video Sink** limited to three 120-frame windows (20/50/80 % of the stack, or `--at` starts); Orc builds only the frames asked for. Settings: template 0.1/2, Orc default 1/1, 0.1/1, 1/2, 3/1 (`noise_reduction: 0` set explicitly in each). Every 3rd frame (4 frames at each window edge skipped: their 3D-comb neighbors are another window) is measured with the video-quality metrics: cross-color ratio, dot crawl in luma and chroma, Cb/Cr noise, luma grain, and the luma change against the template's render. Suggestion: lowest mean of the five cleanliness metrics relative to the template's, excluding any setting that lowers luma grain by more than 3 %. Report: `report.json` + `report.html` (table, and for each window's middle frame a picture and a Cb/Cr ×4 view per setting) in `<reports>/comb-test-<time>/`.
- `FFmpeg.planes()`: chosen frames as Y/Cb/Cr planes (10-bit 4:2:2, for measuring).
- `Services.comb_test_ready` / `Services.comb_test`; CLI `fstk episode comb-test EPISODE [--at FRAME …]`; Episode › **Compare comb-filter settings…** (background, banner with Stop, opens the report when done).
- Tests: `test_comb_test` (the test project: Frame Map wired in, settings set, PADs as the master's; windows; suggestion keeps grain; a full run with a stand-in Orc writing synthetic FFV1 → measured, suggested, report and stills written). Still color conversion checked against FFmpeg's own render of a test pattern.
- Next: the owner runs it on an episode with captures on disk; the winner (confirmed by eye) goes into `templates/stack_template.orcprj` with `noise_reduction: 0`, and the reason into this log and the finding doc.
- CP108 follow-up (owner: "Not possible for S02E09 — the captures were deleted after the stack"): `comb_test_ready` no longer refuses a handed-off episode — the test only reads its captures and stack project and writes its own report folder — so Flex can run it on an episode it handed off before the stack while its captures are still there. Readiness still needs the stack project, `stack.frames` and the captures on this machine; after "Delete the captures" it says so. For a new episode: choose "Don't delete yet" at the prompt after its stack, run the comparison, then Episode › Delete the captures….

## CP109 — Media sent directly from one app to the other over the network (owner, 2026-12-01; ADR 0014)
Owner: "Send directly from one app to the other over your network … let's do this; if full laserdisc rips are sent, the default location should be the receiving app's default laserdisc download location; for the lossless masters and any other files, the working folder should be the default."

- `workspace/direct.py`: `MediaServer` (ThreadingHTTPServer; `/fstk/v1/ping`, `/fstk/v1/media/<episode>/<artifact key>` with Range, `/…/sha256`; whole-file hash cached while streaming a file from its start), `publish_address` / `withdraw_address` (`direct.json` in the device folder), `Remote` (connects to the first published address that answers as that device; `fetch` resumes a `.partial` with Range, restarts if the server sends the whole file, handles 416; `sha256`; no proxy).
- `SharedTree.handoff(..., via="direct")` records `direct.token` (64 hex) instead of a transfer folder; `serve_lookup` (standing hand-off of this machine, token compared with `hmac.compare_digest`, key in the inventory, needed and present); `standing_direct`; `own_device_dir`; `bring_media` builds a `Remote` from the sender's hand-off. `media_transfer.bring(..., remote=)`: after the transfer folder and shared disks, `_fetch` over the network; every-byte check compares with the sender's whole-file hash.
- **Placement** (`capture_folder`): received captures go to the receiver's default LaserDisc download folder unless the recorded folder is its own and already holds them. Artifacts: its working folder (as before); the DVD: `brought/` in its working folder (CP104).
- Fixed on the way: `still_missing` counted "present (not compared)" as missing.
- UI: the Hand off… window's media line is "Send this episode's media (N GiB) … : [directly over the network | through the shared folder]" (direct by default). After a direct hand-off the banner says the media wait here and to keep the app open; the app offers standing direct hand-offs again 2 s after start and stops the server (withdrawing its address) when it closes.
- Tests: `test_direct_transfer` (a stacked episode over the network into the working folder, nothing in the shared folder; captures to the receiver's download folder and the episode pointed there; resume from a partial with Range; a byte damaged on arrival caught by the every-byte check; the server refuses without/with a wrong token, a path, another episode, and after the hand-off is taken back; an unreachable sender explained; a shared disk preferred over the network), `test_machines` (the dialog's choice).
- Not verified on the machines: the firewall prompts (Windows: allow on Private networks; macOS: allow incoming connections), and speed over the 2.5 Gb network.

## CP108 note — comparison progress shows Orc's own output
Owner on Flex: the comparison sat at "0% rendering template" with no CPU or disk activity. Asked for the Orc log and the test project. Meanwhile the banner now shows Orc's latest output line during each render (`orc_line`), so a stall is visible at once.
- CP109 follow-up (Flex comparison stuck at "0% rendering template"): the logs show Orc rendered the 360 frames in 52 s and exited 0; the app then started `ffprobe -count_frames` on the result, which never exited and used no CPU. Likeliest cause: the app's global Pause was on — `PauseControl.sync` suspends every tool process the app starts while paused, this one included (S02E07's delivery also showed "running" with the CPU idle). Now: the comparison's progress says "held: the app is paused (Resume on the Progress tab)" when Pause is on; it reports "counting <setting>'s frames" before ffprobe; `FFmpeg.count_frames` / `_probe_json` take `cancel`, so Stop also ends a waiting ffprobe (before, only Orc and the frame read could be stopped).

## CP110 — A hand-off asks the target machine: Accept / Not now / Decline (owner, 2026-12-01)
Owner: "When a handoff is prompted from one machine, have a popup on the target machine ask if the transfer should be accepted."

- `SharedTree.incoming_handoffs()`: hand-offs other machines published to this device (state handed-off, `handoff.to` = this device) not yet taken over (an adoption record from that device and snapshot) and not declined; `blocked` says why one cannot be taken over as things stand (this machine already has a project of the episode). `decline()` writes `handoff-declined.json` in this machine's own folder for the episode (keyed by the hand-off's time, so a later hand-off is asked again); `declined()`; `declined_handoffs()` lists this machine's standing hand-offs whose target declined. `Services.incoming_handoffs` / `decline_handoff` / `declined_handoffs`.
- Target machine: every peer check (on start and every 60 s with the machine status) reads the incoming hand-offs off the window thread and asks once per hand-off: "<sender> handed <episode — title> to this machine", with the sender's note and how its media come (directly over the network, through the shared folder, or not sent, with the size). **Accept** adopts it, selects it and brings the media (Episode › Bring the media over) when any are missing; **Not now** leaves it (Find or add episode… › Take over still works; asked again after a restart); **Decline** records the decline. A blocked hand-off offers only Not now / Decline and says why.
- Sending machine: the same peer check finds a declined hand-off and says so once (log, notification, banner) with **Take it back**.
- Tests: `test_shared_workspace` (listed until declined or taken over; only the target is asked; a decline reaches the sender; taken back → nothing stands; a new hand-off is asked again; an existing project here blocks it), `test_ui` (asks once; Accept adopts and brings; Decline records; Not now does nothing; a decline is told once with Take it back).
- Owner (same day): "When an episode is accepted, remaining stages should automatically be added to the receiving machine's queue and started in accordance with existing queue order / load rules." `_after_takeover`: after Accept (popup) or Take over (episode picker), the episode's next run — intake until it is done, then delivery, as the Run button chooses — joins the end of this machine's queue (`_queue_next_run`: `run_blocker`, write the plan, `enqueue_plan`, start the dispatcher), so it starts by the queue's order and the one-heavy-job rule. With media still to bring, it is queued only when a bring leaves nothing missing (a failed bring keeps it waiting for Try again). Tests: `test_ui` (nothing to bring → queued at once; media to bring → not queued while a file is missing, queued after the retry brings it).

## CP111 — Comb-filter setting kept (0.1 / 2); Orc noise reduction pinned off; comparison tool removed (2026-12-01)

- Result of the CP108 comparison on S02E11 (three 120-frame windows, NR 0 for every setting; score = mean of five cleanliness metrics relative to the template, lower is cleaner): template 0.1/2 = 1.000; Orc default 1/1 = 1.020; 1/2 = 1.022; 3/1 = 1.022; 0.1/1 = 0.995. Every setting with threshold ≥ 1 is essentially the same and slightly worse. 0.1/1 trades ~5 % less Cb/Cr noise for ~2.5 % more cross-color and ~3 % more luma dot crawl. Grain is within 1 % across all of them. Stills (picture and Cb/Cr views, including the gold brocade costume) show no visible difference. Owner: keep 0.1/2. The comb filter is not the lever for color noise; the chroma denoise after stacking is (claude/FINDING-CHROMA-DENOISE-AND-TOPAZ.md, B4).
- `templates/stack_template.orcprj`: Video Sink `noise_reduction: 0` set explicitly (already Orc's default, i.e. off). New stack projects now match what was measured and stay without decoder NR if Orc's default ever changes. Existing episodes' stack projects are unchanged (same result).
- Removed, at the owner's request now that the question is answered: `quality/comb_test.py`, `FFmpeg.planes()`, `Services.comb_test_ready` / `comb_test`, CLI `fstk episode comb-test`, Episode › Compare comb-filter settings…, `tests/integration/test_comb_test.py`. It is still in history (CP108 and follow-ups) if the question ever comes back. The CP109 follow-up's ffprobe cancel (`_probe_json(..., cancel)`, `count_frames(cancel=)`) stays; it is general.

## CP112 — Machine status shows a hand-off being received or sent (owner, 2026-12-01)

Owner (screenshot): the receiving machine read "idle" in Machines while it brought over 382 GiB of a hand-off's media, and the run waiting for them was not shown. "Let's make sure to update the machine status to show Legion is receiving and queueing files from a handoff."
- `workspace/machines.py`: `RECEIVING` / `SENDING` job kinds. `MachineStatus.state` is "receiving" or "sending" when copying a hand-off's media is all the machine does; with other work it stays "running". `describe()` uses the state. Machines view: teal for both.
- `MainWindow.move_media` keeps each copy's progress (`_media_progress`: done/total, and the rate from the copy's own start, so a resumed copy is not over-estimated). `machine_jobs()` adds the copy as a running job ("19.0 of 382.2 GiB; then joins the queue", until about = remaining bytes at the measured rate, after 10 s) and each taken-over episode waiting for its media as a queued job ("delivery — after its media arrive", source `handoff`). The status is published when a copy starts and when it ends, not up to a minute later.
- Older apps read the new kinds as plain running jobs.
- Tests: `test_machines` (receiving / sending / running with other work), `test_ui` (the copy and the waiting run in the status; published at start and end).

## CP113 — A finished hand-off frees the sending machine (owner, 2026-12-01)

Owner: "Once a handoff is fully complete, file hashes are checked, and the receiving machine is successfully working on the received episode, the originating/sending machine should be informed and the handed-off episode removed and files deleted to free up space."
- Receiver (`SharedTree.confirm_received`): on the first step that passes in its own run of a taken-over episode (queue step-passed event), when every file the sender had that the work left needs is `present` (copied and verified: head/tail fingerprint, every byte for the stack master and lossless intermediate) and the sender's hand-off still stands, it writes `handoff-received.json` in its own device folder: hand-off utc and snapshot, the step that passed, and the files it has. A file it reads on a shared volume is listed by its `{volume:…}` path. Written once per hand-off; while a file is missing or unchecked the log says why and the next passed step asks again. A forked copy never confirms.
- Sender (`completed_handoffs`, every peer check): a standing hand-off with a matching receipt → `Services.finish_handoff` in the background: removes the episode (project, working files, downloaded captures) through the normal removal (path safety checks, retries for held files, project last), the only removal allowed while handed off (`handed_over=True`); drops any transfer folder; marks its shared status `released` (`released_to`), so the episode is never offered as a hand-off again. Kept, and said: a capture folder the person chose (fstk never deletes one unasked) and any folder the receiver reads files from on a shared volume. Told in the log, a notification and the banner ("… is complete on <machine> … Removed here, N GiB freed"); a removal that fails offers Try again (and is retried at the next start, the project being kept).
- Captures listed as not needed (the episode was stacked, ADR 0013) do not hold the receipt back: the sender deletes them with the rest.
- Tests: `test_shared_workspace` (no receipt before the master is here and checked; told once; the sender removes everything but the chosen capture folder and is marked released; a file the receiver reads on a shared volume is kept; no receipt → nothing removed), `test_ui` (receipt asked again until it can be written, then once; the sender's banner; Try again).

## CP114 — Closing during a file transfer asks first; "Restart when idle" waits for transfers (owner, 2026-12-01)

Owner: "Add a warning about in-progress file transfers if a user tries to close the app and provide an option NOT to close; prevent auto-restart from the 'Restart when idle' functionality until all downloads are finished."
- `MainWindow.transfers_here()`: a hand-off's media being brought over or sent into the shared folder (with GiB done), and files another machine is fetching from this one right now (`MediaServer.sending()`: file, peer, bytes sent; also while it hashes a file for a peer's every-byte check; `Services.media_server_sending`).
- Closing with transfers in progress: "Files are being transferred: • …" with **Keep the app open** (the default) and **Close anyway**. Close anyway stops this app's copies (what was copied is kept; the next bring resumes from it); then the usual "a run is in progress" question if a run is going.
- "Restart when idle" (`busy_or_moving`): waits for the running work and for every transfer; the update banner offers it, not "Restart now", while files move.
- Fixed a test-order flake that was a real bug: `run_blocker` matched "pid 1" inside "pid 12345", so another program's lock could be taken for this one's (now matched as a whole number).
- Tests: `test_restart` (the warning lists the transfers; Keep open → not closed, copies untouched; Close anyway → closed, copies stopped; restart-when-idle waits for a transfer), `test_direct_transfer` (the server lists the file while sending it, nothing after).

## CP115 — Taken-over episodes start on their own: queue dispatcher, retried brings (owner, 2026-12-01)

Owner (Legion screenshot): "the transferred episodes didn't automatically start when the transfer was completed. I manually added them to the queue." The Queue tab showed "Queue running · 0 running · 4 waiting" with nothing starting; the log: S02E11's bring stopped with 18 captures "not in the shared folder yet (the sender is still copying it)"; S02E12 "media are here and checked", then "not queued again — already in the queue" (added by hand meanwhile).
Three causes, all fixed:
- **The queue said "running" but no dispatcher ran in this window.** The running flag is saved; the dispatcher thread starts only with `QueueRunner.start()`, which a window called at start only when work was waiting. Legion's queue was empty at start, so later items (added by hand, or queued by a takeover that returned early) sat waiting. Now: at start a queue saved as running gets its dispatcher even when empty (`_adopt_queue`); **Add to queue** starts it when the queue shows as running; and a takeover whose episode is already queued still starts the queue.
- **A bring that found media not sent yet was never tried again.** Episodes waiting for their media are now brought again every 2 minutes (each peer check) until everything is here, then their work joins the queue. Retries are quiet: no banner, and the log speaks only when the count of missing files changes or all are here.
- **The wait did not survive a restart.** `Services.awaiting_media()` rebuilds it from the records: an episode taken over here (not forked), with media still missing per `media.json` / the adoption record, nothing run here and nothing in the queue.
- With CP113, once the first step passes here the sender is told and frees its copy.
- Tests: `test_ui` (Add to queue / start with an empty queue start the dispatcher; an episode queued by hand still starts the queue; retried brings, quiet, then queued), `test_shared_workspace` (`awaiting_media` until the media come).

## CP116 — Stack reference shows Orc's real progress (owner, 2026-12-01)

Owner (screenshot: Stack reference at 0 % after 17 min, "about 2h 57m left (rough)"): "Is there a finer-grained progress reporting metric we can add to the Stack reference stage? The percentage complete bar doesn't really measure actual completed % to 100%."
- Before: the bar moved only between refresh passes, in steps of 1/3 (the most passes allowed), so a whole pass (≈ 35 min for five captures) sat at 0 %, and an episode needing the usual two passes never got past 67 %.
- Orc's own progress lines during `tools refresh` are now read (`tools/orc.py`: `parse_refresh_progress`, `Orc.refresh(on_progress=)`): `[4/6] field_mapping on 'Frame Map P1':  58% Extracting VBI and signal quality data... - Frame 48256 / 83115` → one task per capture's frame map, then the alignment. A pass's share = (finished tasks + this task's percent) / tasks, never going back within a pass (Orc restarts a task's percent for its sub-phases).
- Passes: the first reference candidate is a guess (the first capture) unless one was recorded, and Orc usually prefers another, which a second pass confirms (S02E11: L1 → P2 → P2). So with a guess, pass 1 fills the first half and pass 2 the second; with a recorded reference, one pass fills the bar. A pass reused after a stop starts the bar at its end.
- What it is doing: "refresh pass 1 of 2 (reference candidate L1): Frame Map P1 (4 of 6) 58% — Extracting VBI and signal quality data, frame 48,256 of 83,115". Reported when the percent changes (at most every 2 s otherwise). The time-left estimate now has real progress to go on.
- Tests: `test_stack_stages` (Orc's lines read; the bar follows them through both passes, never back within a pass; frame numbers in the message).

## CP117 — A handed-off episode the target took over can be removed by hand (owner, 2026-12-01)

Owner (Flex screenshot): Remove on a handed-off episode said "was handed off to LENOVO-LEGION-5 … this device no longer runs it" and removed nothing, so its 382 GB of captures could not be freed. (Flex runs CP111: CP113's automatic clean-up arrives with the update.)
- `Services.taken_over_by(episode)`: the hand-off's target once it has taken the episode over (its adoption is published). Then Remove works on the sending machine (`remove_episode(..., handed_over=True)`), and once the project is gone its shared status says `released`, so it is never offered as a hand-off again.
- Not taken over yet: still refused, since removing would lose what the target needs. The Remove window now says which: "Handed off to <machine>, which has taken it over: it can be removed here. Check that its media arrived there first", or in red "… has not taken it over yet …" with Remove disabled.
- Tests: `test_shared_workspace` (refused before the takeover, removed after, status released), `test_removal` (the window's note and Remove button).

## CP118 — "Restart when idle" restarts at the end of the current step, and the work carries on after the relaunch (owner, 2026-12-01)

Owner: "Does the 'Restart when idle' function run at the end of the current individual stage? That's what it should do, rather than the end of a queue item (e.g. intake or delivery)." Then: "And then work should resume upon relaunch."
- Before: it held new queue items and waited for the running item to finish: a whole intake or delivery, hours.
- `Engine.wind_down` (event): the scheduler starts no further step. The steps running now finish and are saved as usual. Then the run ends with the steps not yet started marked `interrupted` ("the app restarts; this step runs after it"). A step waiting for the heavy slot is not started either.
- `queue.outcome`: a run that ended so → the item goes back to **queued**, "resumes at <next step> (stopped between steps for a restart)". It is not started again in this app (`hold_new`).
- `QueueRunner.wind_down()` sets that on every running item (and on one whose engine is still being made); `resume_new()` ("Don't restart") clears it, and the running items carry on with their next steps. The window's own run, if any, winds down the same way.
- `restart_when_idle` uses it; the app restarts once nothing runs or copies (CP114). After the relaunch the queue, saved as running, is resumed by the new window (`_adopt_queue`), and the item continues the **same job**: finished steps are checked and kept, and `interrupted` steps run from the next one.
- Banner: "Will restart with the new version when the step running now has finished (and any file transfers). The queue then carries on from the next step by itself."
- Tests: `test_engine` (wound down during step a: a passed, b and c interrupted, queued "resumes at b"; a second run does only b and c), `test_queue` (wind-down mid-step → queued and not restarted; a relaunched runner carries on with the same job to done).

## CP119 — An idle machine while work waits here: a suggestion to hand it off (owner, 2026-12-01)

Owner chose option 2 of the multi-device review: show it, never move it (machines are assigned by hand).
- `workspace.machines.idle_offers(statuses)`: when this machine is running something and has items waiting, its **last** waiting item (the one that would start latest) is suggested to each other machine that is heard from, idle, has an empty queue and nothing waiting for a person. Skipped: the running episode's own later item, runs waiting for media, episodes already handed off (the window checks `frozen_reason` off the window thread).
- Machines tab (Queue tab): a hint row "<Machine> is idle and S02E12 is waiting behind N other jobs here. Hand it off to start it there now?" with **Hand off…** (selects that episode and opens the usual hand-off window, which shows each machine's own time estimate) and **Not now** (that episode/machine pair is not suggested again until the app restarts).
- Also once per pair: a line in the log and the tray notification "A machine is free".
- Not done: free disk space of the other machine is not in `machine.json`, so the hint cannot say whether it has room; the hand-off window and the receiver's own space check still decide. Adding free space to the status is the next small step if wanted.
- Tests: `test_machines` (offer rule, every no-offer case, own later item/handoff runs/handed set; hint widget signals), `test_ui` (shown once, Hand off… opens for that episode, "Not now" holds, another idle machine is offered next; handed-off episode not offered).

## CP120 — A handed-off episode downloads to the receiver's default folder; Refresh on the queue's space warning (owner, 2026-12-01)

**Bug (owner, with a screenshot of S02E11 on the receiving machine):** after a hand-off the episode kept the sender's per-episode capture folder (`D:\`) and did not use the receiver's default LaserDisc download location (`Z:\`), so its Download step planned 381 GiB on a drive with 0 GiB and stopped at "SPACE FAIL | target=D:\".
- Cause: `sources.downloads_base` / `sources.downloads_override` are one machine's choices. The snapshot carries them; the portable-path encoding only turns paths under a known root or named volume into tokens, so a plain `D:\…` reached the receiver unchanged and `Profile.episode_downloads` used it.
- Fix (`SharedTree.adopt`): the sender's raw choices are dropped from the adopted manifest (and listed in `adopted.json` as `downloads_choices_dropped`). A choice stored as a token of a folder both machines have (a named volume) was decoded for this machine and stays. The episode then downloads under this machine's `downloads_root`, as ADR 0014 says; the brought-captures path still points the episode at wherever they land.
- Repair for episodes adopted before this: `SharedTree.localize_downloads(episode)`, once per adopted episode (`downloads_localized` in `adopted.json`): drops `downloads_base`, and `downloads_override` unless that folder here holds the captures (all inventoried `.tbc` files, or before the inventory any `.tbc`). Called when an intake or delivery plan is written and when space is re-checked (Progress tab Refresh), so the blocked S02E11 mends itself on the next Refresh or start. A folder the person chooses afterwards is kept.
- **Queue Refresh:** the queue's space line gets the same Refresh icon as the Progress tab, shown when the forecast says space is short or an item stopped blocked by space. `Services.recheck_queue_space`: for each item blocked by space, re-check its saved job's steps; if they fit the item waits again (and the queue starts it in turn), if not it shows the fresh numbers; an item with no saved job just waits again (the run checks space first). Items blocked for another reason are left alone; nothing is deleted.
- Tests: `test_shared_workspace` (adoption drops the sender's drive and keeps a shared-volume folder; repair once; override that does not hold the captures is dropped; never-adopted left alone), `test_direct_transfer` (the episode reads the brought captures in the default folder), `test_queue` (icon shows and requeues; shows when short), `test_ui` (`recheck_queue_space`).

## CP121 — No banner for a step blocked only by the step before it (owner, 2026-12-01)

Owner, with a screenshot: the orange banner said "Encode is blocked." while Video quality, the step before it, was still running. The table's status stays as it is; the banner no longer names it.
- `MainWindow._banner_problems`: a step that is `blocked` while any step it waits for (`after`) has not passed is not named. A step blocked for a reason of its own (a space check, a gate) has all its predecessors passed, so it still gets the banner; when the cause is the earlier step itself (blocked or failed) that one is named instead, as before. With nothing else wrong the banner stays away.
- Test: `test_ui` (waiting steps behind a running one: no banner, table still blocked; the earlier step really blocked: the banner names it).

## CP122 — the encode check no longer fails an encode it could not read (2026-12-02)

A five-hour encode on a second machine finished and verified (frame count, duration, raster, decode) and was then
marked failed: the fidelity check's vspipe read of the finishing script exited 0xFFFFFFFF with no message, which
`encode_fidelity` let escape as a hard error. Root cause of the vspipe exit is **undetermined** (not reproducible
here).
- `iter_planes` now writes the exit code (also in hex), vspipe's stderr, the range and the command to
  `logs/iter-planes.log`, so the next bundle shows why.
- `encode_fidelity`: one retry of a failed read, then the same range through FFmpeg (`vs.frames`, gray), then
  `Fidelity.not_run` — a note on the step and `fidelity.not_run` in the report, **not** an issue. This is a
  deliberate policy change (a check that could not look is not evidence against a verified stream) and can be
  reversed by turning `not_run` into an issue.
- Not done: reuse of a finished `.tmp.mkv` by a re-run (plan() still sets it aside and re-encodes).
- Tests: three in `tests/unit/test_fidelity.py`. Suite 902 passed, 1 skipped.

## CP123 — a finished encode is reused when only a later check failed (2026-12-02)

A re-run of encode-final no longer throws away a finished five-hour encode because something *after* the encode
failed (the source comparison, a crash or cancel during verification).
- When the encoder finishes, the stage writes `<out>.tmp.mkv.attempt.json`: the finish script's full hash, the
  master's head/tail hash, the output settings, chroma, preset, frame count and output name, plus the file's size
  and mtime.
- `plan()` no longer moves anything (the space re-check calls it too). If the leftover's record matches the
  current inputs and the file is unchanged, the step reuses it; a record that disagrees is final (set aside,
  re-encode). Encodes made before this build have no record: the step's own failed/cancelled/interrupted previous
  run vouches for it when its plan summary names the same encode and output, its recorded input hashes match
  now, and the file was last written during that run. The engine keeps that run as `prior_attempt`
  (`StageContext.previous`) before a new run overwrites `started_utc`.
- A reused file gets every stream check again (probe, frame count, duration, raster, full decode) and the source
  comparison. If the stream checks fail it is set aside and encoded afresh in the same run (after checking a
  full encode still fits, since a reuse reserves no space). The report records `reused_attempt`; the step's
  result line says what was reused.
- The step's notes (reuse, fidelity not run, vspipe 0xC000013A) now show on the step, not only in the report.

## CP124 — downloads are limited by free space, not by the queue's places (2026-12-02)

Owner: the number of downloads should only be limited by free/expected free space. Downloads were never in the
heavy slot (`archive-download` is `network`), but every queue item, downloading or not, took one of
`max_active` (2) places. Now an intake item whose download has not finished does not take a place, and a queued
intake starts even when the places are full. Each download reserves its planned size in the space ledger, so
parallel downloads cannot over-commit a drive; one that does not fit is blocked by the space check as before.
After its download an intake counts again; its heavy steps wait for the heavy slot in queue order.
Tests: 5 encode-stage reuse cases, 3 queue cases. Suite 910 passed, 1 skipped.

## CP125 — reuse survives "Restart from here"; the app has an icon; space re-check names a moved target (2026-12-02)

From two debug bundles (second laptop on CP124, first on CP120), 2026-12-01 evening:
- **Reuse missed after "Restart from here".** The owner restarted the failed encode-final with "Restart from
  here", not "Run again". `restart_from` stores the outcome as `previous_status` and marks the step stale; the
  next run's reset copies "stale" over it, so `_prior_attempt` found no failed run and the CP123 fallback for a
  pre-CP123 leftover did not apply: the finished encode was set aside and a six-hour encode started. Fixed:
  `restart_from` keeps the outcome in `restart_outcome`, which the launch snapshot reads once and clears.
  Regression test follows that path exactly (fails without the fix).
- **No app icon.** Neither the window nor the application ever set one, so the tray icon was created empty
  ("QSystemTrayIcon::setVisible: No Icon set" on both machines). Windows shows neither an empty tray icon nor its
  messages, so the app's notifications (review needed, finished, failed, a machine is free) most likely never
  appeared on Windows. `app_icon()` draws one in code (a disc on a dark tile, 16–256 px); set on the app, the
  window and the tray.
- **Space re-check across drives.** After the CP120 hand-off fix the download target moved from D:\ (a drive with
  0 bytes free on that machine) to Z:\, and the re-check said "free space went from 0.0 to 648.6 GiB". The
  re-check now records the target and says "the target is now Z:\ (it was D:\, with 0.0 GiB free)".
- Observed, no change: parallel downloads (CP124) ran at ~25–37 MiB/s each, ~60 MiB/s together, so the archive
  caps each connection and parallel downloads add throughput; one 35-minute stretch slowed both at once (2 and
  6.6 MiB/s), which points at the network or the server rather than one connection.
Suite 913 passed, 1 skipped.

## CP126 — running-log times; a handed-over episode says where it came from (2026-12-02)

Owner: "Timestamp entries to the running log at the beginning of each line." and "Reword the parts referring to
transferred episodes from '[also on: <DEVICE> (released)]' to '[Originally on <DEVICE>]'."
- `append_log` shows each line in the running log as `HH:MM:SS  text`; the file log (which stamps its own lines)
  and the one-line status strip keep the bare text.
- The episode title: a peer whose copy is `released` or `handed-off` (the episode was handed over) reads
  `[Originally on <machine>]`, using the machine name the owner set where the peer published one, else its shared
  device id; a peer still active on the episode keeps `[also on: <machine> (active)]`.
- Machine names taken out of the comments and tests added in CP122–CP125 before publishing.
Suite 915 passed, 1 skipped (one run had a timing failure in `test_main_window_smoke`'s banner wait under load;
it passed alone, in its file and in a full re-run).

## CP127 — the app would not start: two helpers sat after the `__main__` guard (2026-12-02)

CP125 appended `app_icon()` (and CP126 `_machine_of()`) to the end of `ui/app.py`, after
`if __name__ == "__main__": raise SystemExit(main())`. Run as the launcher runs it (`-m fstk.ui.app`), `main()` ran
before Python reached those definitions: `NameError: name 'app_icon' is not defined` in `MainWindow.__init__`, on
every launch. Restart-when-idle picked up the new code on the first machine at 22:08 and it has not started since.
The tests import the module, so all of them passed. Fixed by moving both above the guard; new
`test_nothing_is_defined_after_a_modules_main_guard` (ast, every module under src/fstk) fails on the CP126 file.

## CP128 — work that is only waiting for its turn reads "Waiting", not "Running" or "interrupted" (2026-12-02)

Owner: "When [items] are waiting to run (but not BLOCKED by a step), change the value [they're] labeled as (under
'Status' and elsewhere) as 'Waiting' instead of 'Blocked' or 'Running' when it is in fact not running." Seen: an
intake whose efm-decode waited for another episode's encode showed "Running" in the Queue tab, the summary counted it
as running, and the banner said "Stack reference was interrupted: waiting for another run" — the step's saved status
from before the overnight crash was "interrupted", and the wait never replaced it.
- Tracker: `step-waiting` (another run holds the heavy slot) sets the step to `queued` ("waiting"), clearing any
  saved interrupted/failed status; the headline reads "Waiting to start <step> (one heavy job at a time)". Not a
  problem, so no banner.
- Queue: a live `Item.waiting_turn` (running, no step executing, a step waiting for the heavy slot) follows the
  engine's events. `queue.status_text()` gives "Waiting" for it. Used by the Queue tab's Status column and color, its
  summary counts ("1 running · 2 waiting"), the episode picker ("intake waiting"), the "already in the queue"
  message, and this machine's published status (listed as queued, not running, for the other machines).
- A real block or failure is unchanged.
Tests: tracker, queue item, runner events, Queue tab. Suite 920 passed, 1 skipped.

## CP129 — the Details tab lists where the episode's files are; a finished banner names its episode (2026-12-02)

Owner: "Since we have per-episode settings, record file paths for the DVD, laserdisc download, working folder, etc.
for each episode in the 'Details' tab."
- `Services.location_rows(episode)` → a "Locations" section at the top of Details (`paths.*` rows): the DVD file
  (or "none: LaserDisc only"), the LaserDisc download folder (`profile.episode_downloads`, the same call the stages
  make, so per-episode choices and hand-off repairs show), the working folder, the output folder, the episode's data
  folder, then every file the manifest records (stack master, stack project, final…), resolved as the stages resolve
  them. "Set by" says where each path comes from (this episode's own folder, or which Settings → Folders entry);
  a path not present on this machine says so. Built fresh each time the tab loads, from this machine's settings.
- Seen in the same screenshot: S02E15's page showed "Finished: all 15 steps are done. Final output: … S02E07 …".
  A finished banner for a run of another episode now starts with that episode ("DS9:S02E07: Finished: …"), as the
  "Stopped" banner already did.
Suite 921 passed, 1 skipped.

## CP130 — an impossible DVD alignment line is named at review and no longer fails QC (2026-12-02)

S02E12's QC failed "absolute A/V" (rms 45.0 ms > 40) on one window of nine: +120 ms at LD 40:50–41:33, the others
within ±13 ms. That window lies in a 46 s alignment act (2447.4–2493.5 s) whose line drifts 13 frames
(+9419 ppm vs a common +64 ppm) and explains 76% of its frames: it matched the wrong pictures. The lag QC measured
there (4.637 s) is the lag of everything after it, so the audio was fine and the reference line was not; the 5.1
track is retimed from audio (not these acts) and between-track sync passed at 0.1 ms. The act escaped the slope check
(acts ≥ 60 s only) and sat among 16 review reasons behind "... and 4 more"; it was approved "Close enough".
- `media.alignment.impossible_line(slope, common, seconds)`: an act of ≥ 20 s whose line departs from the common
  slope by more than 2500 ppm and by ≥ 2 frames over the act cannot be a speed difference between discs. Replaces
  the ≥ 60 s slope rule (same verdict for long acts). Such acts lead the review reasons (never cut off), in plain words
  with the act's LD clock time; the review summary opens with "WRONG ACT LINE at 40:47–41:33…" and what approving
  means. Acts carry `line_possible` in the report.
- QC `OffsetModel` applies the same test to its own per-stretch fits (common slope = duration-weighted median);
  `absolute_av` leaves windows in such a stretch out (`unchecked`, with why) and fits the rest; still at least 3
  windows or ERROR (fail closed). The gate is WARN, naming the stretch, when the rest pass.
- Replayed on S02E12's real alignment samples: flags 2449–2491 s (+9417 ppm) and 463–524 s (−2622 ppm, already
  flagged by the alignment), nothing else; of QC's windows only the failing one is left out.
Tests: impossible-line cases; synthetic QC with a drifting stretch (left out, passes) and a plausible model (nothing
left out). Suite 924 passed, 1 skipped.

## CP131 — banner buttons pass their own values ("step False is not in job") (2026-12-02)

"Restart from here" in the banner answered "Cannot restart: step False is not in job 'delivery-ds9-s02e12-…'".
The banner connected each action straight to `QPushButton.clicked`, which passes `checked` (False); every action
written as `lambda sid=…: …` had its bound value replaced by False. Affected: "Restart from here" (step False),
"Show details" (row False → the first row) and "Show in folder" (path False). The banner now calls each action with
no arguments. Test clicks a banner button with a bound value (fails without the fix).

## CP132 — QC and the episode report are light work; black at the very end is not a missing picture (2026-12-02)

From S02E12's delivery (owner: "Mark both light work"; "assume black frames at the very end of the episode — maybe the
last 2–3 seconds — aren't errors"):
- QC (one decode of the finished file, ~4 min) and the episode report (~12 s of probing and a contact sheet) were
  `compute`, so each waited for the heavy slot: QC 28 min behind another episode's stack reference, the report
  behind an hour-plus stack render after QC was approved. Both are now `prep`: they no longer take or wait for the
  heavy slot (still one prep step at a time per run).
- `single_black_frames(..., end_s=)` marks a single black frame starting in the last `END_GRACE_S` = 3 s as
  `at_end`; QC does not count those as missing pictures and names them in the detail ("1 more in the last 3 s (end of
  the program, not counted: frame [65291])"). S02E12's only one was its last frame (65291 of 65292).
Suite 926 passed, 1 skipped.

## CP133 — downloads never wait for, or hold up, a restart; the queue says when it waits for one, and can start anyway (2026-12-02)

Owner: "The S01E16 download shouldn't be waiting to start" (a restart for CP131 was waiting for an hour-long stack
render, and the queue starts nothing new meanwhile); "downloads can resume anywhere, so should never factor into the
restart or queue holds"; "add clearer messaging in the queue that steps aren't starting because we're waiting for a
restart, and then add an option to start the queue stage anyway, which would punt the restart until the end of that
new queue item".
- Engine: while winding down for a restart, a run may still start a step whose stage is `network` (the download);
  no other step.
- Queue: while a restart waits, intakes still start (once each) for their download; a delivery waits.
  `busy(ignore_downloads=True)` leaves out intakes still downloading; restart-when-idle, `restart_app` and closing for
  a restart use it, so a download never delays a restart, and the restart stops it without asking (it resumes from
  what is on disk; the item goes back to queued). A window run that is only downloading is treated the same.
- Queue tab: a held item reads "Waiting for restart" (gray) with the reason in "Now"; a running item on its last step
  before the restart says so; the summary line says a restart is waiting. "Start anyway" (shown only then) releases
  the selected held item, or lets a running one carry on past its step: it runs to its end, the restart waits for
  it, and a second update does not stop it again (`start_despite_restart`, `restart_hold`).
- The restart banner says downloads do not hold it up and items started anyway run first.
Tests: engine (download starts while winding, nothing else), queue (only intakes start, once; downloads do not count
as busy for a restart; Start anyway for a held and a running item), Queue tab text and button. Suite 930 passed, 1
skipped; `test_single_black_frame_warns_with_a_review_interval` failed once under load and passes alone (3/3).

## CP134 — the Reviews list stays current; "Pending" for every step not reached yet; opening packs indexed (2026-12-02)

**Reviews (the Mac, S02E13).** "The review stages aren't showing cleared after the retime is approved." Both approval
records on the episode are for DVD alignment (11:47 "Close enough", 13:25 "Keep going", same evidence); none for the
retime. After the first approval the list was rebuilt before the queue run had applied it, so DVD alignment was still
listed; when Retimed 5.1 then came up for review, nothing refreshed the list (a queue run's events never did), and
Approve recorded DVD alignment a second time while retime kept waiting.
- `Services.pending_reviews` no longer offers a step whose newest decision since it was put up for review is an
  approval (`_decided_since`; a rejection left for later can still be changed to an approval).
- `MainWindow.refresh_reviews` rebuilds the list (keeping the selection on the same review), and runs when a queue
  run or this window's run of the episode on screen starts, passes or reaches a review.
- `decide` checks the selected review is still waiting first; if not, it refreshes the list and says so, and
  records nothing.

**Step words (owner: "Make 'Pending' the default for tasks that the stage just hasn't reached yet; this also would
reflect the nature of the status if the app is waiting for a human review").**
- `STATUS_WORDS`: "pending" for `pending` and for a step that never began (`not-started`); "waiting" stays for a step
  ready but waiting its turn at the heavy slot.
- A step the engine marked `blocked` only because a step before it has not passed (`blocked_by`, no issues of its
  own: still to run, or waiting for a review) is read as pending; a real block (space, a gate) stays "blocked".
- After a restart, the queue's tracker read the state just before the engine reset the left-over "interrupted"
  steps to pending: they showed "interrupted" and the banner said "Video trim was interrupted" while the run was going
  (S02E11). The first event of a live run now turns them to pending.

**Opening packs.** The app saves packs into `src/fstk/data/dvd_openings/DS9/` but never listed them in `index.json`;
S02E06 (tracked since 30 Nov, unlisted), S02E11 and S02E14 are added, and `opening_pack.export` now updates the
index when it saves into the packaged folder (`update_index`). S02E14's runner-up is 0.645 against the 0.65 limit:
the least distinct pack so far.
Tests: reviews (decided not offered again; the list follows a queue run; a stale choice records nothing), step words,
interrupted after a restart, index update. Suite 935 passed, 1 skipped.

## CP135 — a permanent app icon: taskbar, shortcuts, Dock (2026-12-02)

The taskbar showed Python's icon: Windows groups windows by the process (`pythonw.exe`), so the icon drawn in CP125
only reached the window itself. Owner: use the existing phaser icon (`launcher-assets` of the v15 app) and roll out
the proposed steps.
- Icon files in the app: `src/fstk/data/icons/fstk.ico` (16–256 px) and `fstk.png` (512 px). `app_icon()` loads
  the .ico on Windows, the .png elsewhere, and falls back to the drawn disc when the files are missing.
- `set_windows_app_id()`: before the first window, the app sets its AppUserModelID (`FromStunToKill.App`), so
  Windows treats it as its own app and shows its icon on the taskbar. `main()` also sets the application icon
  before the window exists.
- `tools/windows/make-shortcut.ps1`, rewritten: it had pointed at an old venv path and started Python directly,
  bypassing the launcher. Its shortcuts (Desktop and Start menu) now start `tools\launch.ps1` (as
  FromStunToKill.cmd does), minimized, with the .ico as their icon and the same AppUserModelID set through the
  shortcut's property store (a small C# helper via Add-Type), so a pinned shortcut and the running window are one
  taskbar button. Not yet run on Windows: the first run is on the owner's machine.
- `FromStunToKill.app` at the top of the app folder (Info.plist, `Contents/MacOS/FromStunToKill`,
  `Resources/fstk.icns`): runs tools/launch.sh without a Terminal window and shows an alert pointing to
  FromStunToKill.command if it does not start. The .icns lives only there.
- `.gitattributes`: .ico/.icns binary; the bundle's script keeps LF. INSTALL.md says how to make the shortcut and
  use the Mac app.
Suite 937 passed, 1 skipped.

## CP136 — an approved delivery continues its job again (CP134 regression) (2026-12-02)

S02E11: "Final delivery approved, but seems stuck on QC." The delivery approval was recorded at 22:43 (job and step in
the record) and nothing continued: the queue item stayed at needs-review. `continue_after_delivery_decision` looked
the job up among the waiting reviews, and since CP134 an approved review is no longer listed as waiting, so it found
nothing. It now continues the job the approval names (`extra.job`), falling back to the waiting list only for a record
without one, and says so if neither finds the run. The existing test had stubbed the waiting list and so could not
see this; a new test records a real approval and continues from it (fails on CP135); another covers the
Continue banner.
- A job whose review is approved but whose run never carried on (as S02E11 now; or the app closed right after an
  approval) is no longer stuck silently: `Services.approved_not_continued` finds it, and when nothing runs for the
  episode the banner says "QC was approved, but its run has not carried on yet" with Continue (`continue_job`).
- While building it, a second `MainWindow._queue_running` (with an argument) silently replaced the existing one and
  14 tests failed; ruff does not flag a method redefined in a class. `test_no_class_defines_a_method_twice` (ast)
  now does. Suite 940 passed, 1 skipped.

## CP137 — a taken-over episode's queued work waits for its media; the interrupted bring resumes (2026-12-02)

S02E15 on Legion: "An interrupted cross-device handoff transfer didn't resume upon app restart and space recheck."
Read from the log: the hand-off was taken over at 22:47 and the bring started; at 23:12, with the bring still copying,
the episode's intake was added to the queue. Its download step planned the captures still missing (303.1 GiB, live
Archive sizes minus bytes present) as an Archive download of the same files the bring was writing, and the space check
blocked it (free space fell from 264 to 222 GiB as the bring copied). The window was closed at 23:20 with the bring in
progress. After the relaunch `awaiting_media` skipped the episode because it had a job and a queue item, so the bring
never resumed. At 23:21:45 the Progress tab's space re-check passed ("step is pending again"), but the queue item
stayed blocked: only the Queue tab's re-check put items back.

- `Services.ran_here`: a job counts as having run here only once one of its steps passed. A queued job, or one that
  stopped before any step passed, no longer hides a taken-over episode from `awaiting_media`, so the bring resumes
  after a restart.
- `QueueRunner.media_gate` (`Services.media_coming`): the queue does not start an item of a taken-over episode whose
  media are still coming over and that has not run here. The item stays queued with "waiting for its media to come
  over from <machine>" and reads "Waiting for media". The check is cached for 10 s; `regate` clears it when the bring
  finishes. A failing check never holds work back.
- When the bring finishes, queue items of the episode that stopped for disk space wait in the queue again
  (`Services.requeue_after_space(episode)`); the download they plan has shrunk to what is still missing.
- The Progress tab's re-check: when every space-blocked step now fits and no engine runs, the job's queue item that
  stopped for space waits again, and the queue starts.
- The log now says when a bring or send starts and ends (how much, and finished, canceled or the error). Before, a
  transfer showed only in the banner, which made this run hard to read.
- Debug bundles carry an episode's `adopted.json` and `media.json` (keys naming a token, secret, password or key are
  hidden), so a stuck hand-off can be read from the bundle.

For S02E15 after updating: on relaunch the bring resumes by itself ("waiting for the media of DS9:S02E15 to come
over"); once the media are all here the blocked intake waits again and the delivery follows.

## CP138 — an episode removed here stops showing as active on the other machines (2026-12-02)

Mac: the episode picker said "DS9:S02E16 is active on LENOVOFLEX" and refused to create it, while the Flex was working
on S01E16. The Flex log: S02E16 was queued on 2026-12-01 at 16:52 and removed (its entry; project kept) at 17:00.
Removal never touched the shared status, so the Flex's `status.json` for S02E16 still said "active". The same was true
on Legion for S02E11, removed at 23:21.

- New shared state "removed" (`SharedTree.mark_removed`): written when an episode, or only its entry, is removed here,
  unless it was handed over (then "released", as before). Peers no longer count it as active, so a new workspace is
  not refused. The status keeps its snapshot details. Working on the episode here again publishes "active".
- `SharedTree.tidy_removed` / `Services.tidy_shared_statuses`, run once at startup in the background: this machine's
  statuses that an older app left "active" for removed or hidden episodes are marked removed, and the log names them.
- The window title no longer lists a peer's removed copy under "also on".

Suite 947 passed, 1 skipped.

## CP139 — a file already brought over is checked and counted, not refused for good (2026-12-03)

S02E15 on Legion, after CP137/138: the bring resumed, but every attempt ended with "capture:L2:tbc:
Z:\DS9-S02E15-LaserDisc-Copies\DS9-S02E15-Paradise-L2.tbc already exists; it is never overwritten". The bring
interrupted at 23:20 had finished L2.tbc (its `.partial` was already renamed into place) before the result was saved
in `media.json`, so the row still read missing, and both `_copy` and `_fetch` refuse an existing file. The queue
then waited for that episode's media indefinitely. Re-sending from the Flex would not help: the receiver fetches the
files, and the Flex correctly refused to hand off again something already taken over.

- `media_transfer.bring` / `_already_here`: when a missing row's file is already in place, it is checked against the
  sender's copy (size and head/tail hash, plus the whole-file hash for rows that need every byte, from the shared
  folder's record or asked from the sending app). If it matches, it counts as present ("already here (checked
  against the sender's)") and is not copied again. If it differs, or there is no sender hash to check it against,
  it is renamed to `<name>.set-aside-<utc>`, never deleted or overwritten, and the fresh copy's note names it.
- The sender's "taken over" hand-off message now explains that the other machine fetches the media itself, and
  where to retry there.

Suite 949 passed, 1 skipped.

## CP140 — a cut-off download never lands under the file's own name; stuck brings back off (2026-12-03)

Read from the Legion and Flex logs of 2026-12-02/03 (S02E15 recovered; S02E14 and S01E16 running on the Flex):

- Where the truncated L2.tbc came from: CP139 set aside a 64,936,214,528-byte `DS9-S02E15-Paradise-L2.tbc`
  (the sender's is 79,463,303,920). `Remote.fetch` stopped reading when `resp.read(n)` returned `b""`, but
  http.client returns `b""` when the connection closes before the announced length instead of raising, so a
  cut-off stream (the app closing at 23:20) looked complete and `_fetch` renamed the `.partial` into place. Now
  `fetch` compares what arrived with the announced length and raises (keeping the part to resume), and `_fetch`
  renames only a part of exactly the row's size.
- The automatic bring retry tried the same impossible file every two minutes from 00:59 to 08:07 (201 times).
  Retries that bring nothing new now double their wait (2, 4, 8 … up to 30 minutes, `bring_retry_after`), and the
  wait goes back to 2 minutes as soon as a retry makes progress. The log line says when the next try is.

Noted, not changed:
- `video-quality` is the slowest step on every machine: about 5.5 h on Legion (S02E10/11/12) and 7.9 h on the Flex
  (S02E14), about 2.3 frames a second, because it reads every frame through the chain and writes the lossless copy
  the encode reuses. While it runs, the Flex's other heavy steps (S01E16, VOY S01E02 stack and EFM) waited all
  night under the one-heavy-job rule. Worth profiling which part dominates (chain or the per-frame measures).
- The update check counts a commit of files it already runs as a new version (Legion restarted at 08:07 for
  "CP139 (3832a9d)" and again at 08:11 for "CP139 (0d4bc11)"), because the sync lands a moment before the commit.

Suite 951 passed, 1 skipped.

## CP141 — video-quality's dropout search about 20× faster, same results (2026-12-03)

Owner: "is there any way to speed this up? Could the GPU be leveraged?" The step took 5.5 h (Legion) to 7.9 h (Flex)
per episode, while the encode, which reads the same chain, takes about 2 h. The difference is the Python work per
frame. A benchmark of the measures at the master's size (760×486, five dropouts a frame; S02E14 found 285,984 in
65,252 frames, about 4.4 a frame) put it at 234 ms a frame: `conceal.plan_fix` 49 ms per dropout,
`dropout_mask` 17 ms.

- `plan_fix` shifted the whole frame twice (`np.roll`) for each of the 98 candidate offsets of every dropout, then
  compared only the few hundred pixels of the ring around it. It now indexes those ring pixels directly, with the
  same wrap-around at the picture's edges that `np.roll` gave, in the same order: identical costs, choices and
  fixes. The frame's grain residual is computed once per frame, not once per dropout.
- `dropout_mask`'s median of three frames uses min/max instead of a sort (`np.median`); identical values.
- Benchmark: 234 ms → 11 ms a frame (2.0 ms per dropout, 2.0 ms for the mask). The step should now be bound by
  reading the chain, so expect it to take about as long as the encode rather than three times longer; the real
  figure shows in the next delivery's log.
- `tests/unit/test_conceal_speed.py` keeps the old `plan_fix` verbatim and checks the new one returns exactly the
  same `Fix` or reason on 12 scenes: dropouts at the edges (wrap-around), a defect in the source frame, with and
  without the current mask and the shared residual, three cost limits. It also checks the median against numpy's.

On the GPU: not needed for this. The cost was wasted copying, not arithmetic. What remains per frame (reading
frames from vspipe, the chain's own filters, the FFV1 writer when the lossless intermediate is on) is the same work
the encode does. A GPU would only help after that point, and moving frames to and from it would cost about as much
as the measures now do.

## CP142 — no restart onto an update still being copied in; a restart that fails leaves a trace (2026-12-03)

Mac: "The Mac version keeps crashing." The Mac log shows no crash. Each disappearance was an automatic restart for
an update ("the app's folder now holds CP138 (97db2bf) (this window runs CP136 (97db2bf))", 23:49; CP139 at 08:08;
CP140 at 12:54) after which no new session started until the app was opened by hand. In each of those the new
checkpoint's DEVLOG was already in the folder but its commit was not: the sync was still writing files. The new
copy started, met half-written code and died before its log was set up, and its output went nowhere. The
restarts that did come back (23:47, 12:50) were onto files already complete.

- An update is acted on only when two checks in a row, two minutes apart, see the same files (count and newest
  change) and the same version. Before that the log says the files are changing.
- Before closing for a restart, the app imports its code in the folder in a separate Python process, without a
  window (`preflight_new_copy`). If that fails it does not restart: the log and banner give the error, and it
  checks again in a few minutes.
- On macOS and Linux the new copy starts in a session of its own (`launch_new_copy`). Anything it prints before
  its own log is set up goes to `fstk-restart.log` in the log folder, which debug bundles include. Windows keeps
  the QProcess restart that has worked there.

Suite 968 passed, 1 skipped (`test_main_window_smoke` failed once under load and passed on rerun, as before).

## CP143 — faster Orc steps: pass 2 keeps the frame maps, EFM decodes run together, checked captures aren't re-read (2026-12-03)

Owner, after FINDING-ORC-SPEEDUPS (project doc): "Yes, proceed" with items 1, 2 and 4. For item 2 the owner chose to
skip the TBC re-check only for files this machine already checked in full and that have not changed since, and to
check hand-off captures against the Archive's MD5 as they arrive.

- **Stack reference, second pass** (`stages/stack.py`, `tools/orc_project.py`, `tools/orc.py`): a pass after the
  first gets the previous pass's measured frame maps by capture label (`frame_map_ranges`, `set_frame_map`,
  `build_stack_project(frame_maps=)`) and runs `orc-cli tools refresh --only source_alignment`. A capture's frame
  map is measured from that capture alone; only the alignment depends on the reference order. If Orc changes a
  kept map anyway, the step fails. The report gives each pass's `frame_maps` ("measured" / "kept from the previous
  pass"). Plan parameter `reuse_frame_maps: false` restores measuring on every pass. Expected saving: about
  25–30 min on Legion when Orc moves the reference (S02E10 and S02E12 both needed it).
- **EFM decode** (`stages/efm.py`):
  - Captures decode several at a time (`_decode_all`): up to 5, and at most half the cores. Plan parameter
    `parallel` sets the number. A `.efm.7z` that has to be unpacked keeps one at a time.
  - A TBC this machine already checked in full against the Archive's MD5, unchanged since, is not read again.
    The provenance records `md5_checked` (how and when) with `hash_scope` head/tail.
  - Any other TBC is hashed alongside the decodes, one file at a time, and stops on cancel. Its decode is recorded
    only after the check passes; a mismatch fails that capture as before. A passing full check is remembered.
  - The JSON and EFM are still hashed in full every time (they are small, and the EFM hash also guards the
    decode's input).
  - Expected on Legion: 22 min → about 3–4 min, or about 13 min where the TBCs still need their check.
- **What counts as checked** (`workspace/verified.py`, new): either the download's `download-manifest.csv`
  (verified, same name, size and MD5, not modified since it was written; the rule the download step already uses
  when it resumes), or `fstk-verified.json` in the same folder, which holds the exact size and modified time
  (nanoseconds) at the time of the check.
- **Hand-offs** (`workspace/media_transfer.bring`, `SharedTree.bring_media`): capture files with an Archive MD5
  are MD5-hashed as the bytes arrive (a resumed download includes the part already here). A copy that differs is
  removed ("what arrived differs from the Archive's MD5"). One that matches is recorded as checked "while it was
  brought over". Before this, the middle of a brought capture was never compared with anything on the receiver.
- **Processor and disk use of every tool** (`tools/process._Usage`): sampled every 30 s and written to the tool's
  log every minute; the end of each run gets a summary line in the tool log and the app log ("usage of orc-cli:
  processor 1180% of 1600% on average (peak 1550%), read 210.3 GiB (410 MB/s since start), wrote 41.0 GiB").
  100% means one core. macOS gives no per-process disk figures, so those lines show the processor only.

Not done: the five frame maps of a pass still run one after another inside Orc (a separate change, possibly
upstream), and Orc's single-entry metadata cache (140 reloads per pass, about 3 min) is an upstream fix still to
write.

Validation still owed: a real two-pass episode with the kept maps should give the same `stack.alignment_map`,
`stack.frames` and coverage as measuring them again. Re-running S02E12's stack reference (captures still present)
and comparing with its recorded values would show it.

Suite 977 passed, 1 skipped.

## CP144 — a lossless intermediate that can't be resumed no longer fails video-quality (2026-12-03)

Legion bundle 14:28 (S02E15). Video-quality started at 13:29 in a window still running CP140's scan code (about
3 frames a second). At 13:47 the app was closed while the step ran ("close-while-running"), at frame 3000, its
latest checkpoint. The relaunched CP143 resumed from frame 3000 and finished the scan at 14:27: about 62,200 frames
in 36 minutes, about 29 frames a second, against 5.5–8 h per episode before CP141.

It then failed: "declared output missing: …chain-lossless-…mkv" and "…lossless-source-…vpy". On resuming, the
FFV1 segments written before the close could not be proven complete (`lossless.prepare_resume`), so by design the
intermediate was given up and the encode was to read the chain (same pictures, only slower). The report records
this ("the frames the interrupted run wrote could not be proven complete…"). But the plan listed both files as
required outputs, so the engine failed a step that had worked.

- `StepPlan.optional_outputs` (new): files a step writes when it can and otherwise goes without, recording why.
  They are fingerprinted when present and never required. Video-quality's lossless intermediate and its source
  script are optional now.
- Test: an interrupted scan whose segments can't be resumed now passes, without a `lossless_intermediate`
  artifact, and its report gives the reason.

For S02E15: run video-quality again (Restart from here). The failed run had already cleared the scan's saved
progress, so the scan runs again in full (about 40 minutes at the new speed).

Suite 978 passed, 1 skipped.

## CP145 — getting ahead of the first real two-part run (Voyager "Caretaker", 2026-12-03)

Owner: "Is there anything we can proactively prep for to get ahead of potential issues 1, 2, and 3?" (1: Part I's
audio clock and retime with the DVD running on past Part I; 2: Part II's alignment starting where Part I ends;
3: Part II's LD-only front). Reviewed every step that reads the DVD for a whole-DVD assumption.

- **Audio clock bootstrap** (`media/dvd_audio.bootstrap`, `ActMap.dvd_span_s`): the first guess matched one 60 s LD
  window against the whole DVD. On a DVD that holds both parts as one feature, the other part could take that
  match, a recurring music cue for example. Part II's clock would then fail ("matched outside the picture map");
  for Part I it is the same risk with Part II's material after it. It now searches only the DVD span of this
  episode's acts, plus `BOOTSTRAP_MARGIN_S` (30 s). For an ordinary episode the acts cover almost the whole DVD,
  so nothing changes there. Test: Part II on a double-length DVD whose Part I holds an exact copy of the bootstrap
  window's sound. It fails with the old whole-DVD search and recovers the rate and origin (within 2 ms) with the
  new one.
- **Tail probe** (`stages/trim.tail_probe`): the IVTC probe read a fixed 3000 output frames (about 2 min) at the
  tail. Part I may end on LD-only material the DVD doesn't have (credits, "to be continued"); a longer tail stopped
  the step ("the tail probe window does not cover the LD-only tail"). The probe now reaches back past wherever the
  LD-only tail starts.
- **Checked, no change needed:**
  - Part II's alignment searches `dvd[end of Part I:]` and its opening search reaches 900 s into the LD, so a recap
    plus title card is found and trimmed like other LD-only front matter.
  - Retime maps through the measured clock windows only: DVD material outside the part is not used, and DVD
    subtitle cues on it are dropped and counted.
  - No step gates on the DVD's total length.
  - A DVD that has the parts as separate files works as two ordinary episodes.
- **Still to watch on the real run:** the head of Part II. When the LD cuts straight from its title card into the
  story, the trim's fade-up rule may keep up to 15 frames (half a second) before the frame-exact start, as it does
  for every episode. Check the first second of Part II's delivered file.

Suite 980 passed, 1 skipped.

## CP146 — a run that never got past its start after a restart (Legion, 2026-12-03)

Owner: "First investigate why the work didn't resume after the app restarted here" (bundle Legion CP145 16:18).

**What the bundle shows.** At 16:07:52 S02E15's delivery stopped between steps for the restart, and S01E16 had
stopped the same way at 15:39. The new copy started at 16:08:07 and resumed both queue items in the same
millisecond (16:08:13.1). Both runs checked their tools: ffmpeg, ffprobe and vspipe `-version`, side by side, all
fine. S01E16 then looked the tool versions up again for its record, logged "verifying" and "verified", and waited
for the heavy slot at its stack render. S02E15 logged nothing more. Its queue item stayed "running" with no step, and
its state file was never written by the new copy. S02E15 is first in the queue, so it held its claim on the heavy
slot (HeavyGate "expected"), and S01E16 waited behind a run that would never ask. A "restart when idle" would also
have waited for it forever.

**Where it stopped.** Between the end of its tool checks and the version record's first program run. In that
window the run does five things: takes the episode lock and the job lock (both fail at once rather than wait),
reads its saved state (local, small), and reads the installed package versions (`importlib.metadata`). On this
machine that last read scans the app's folder on the LenovoFlex share. Two runs were doing it at the same moment,
and only S01E16 got through. Nothing raised; a raise would have ended the item with a message. The bundle cannot
say more: there was no thread dump, and the crash log only dumps on a fatal error. I tried to reproduce two threads
reading package versions at once (150 runs, Linux, Python 3.13) and got no hang. The likeliest cause is the
simultaneous version lookup, but it is not proven.

**Changes**
- **One version lookup at a time** (`tools/requirements.resolve_versions`): a lock serializes it, package versions
  are read once per process, and each program's `-version` is run again only when its file changes (size or
  modified time). Two runs starting together no longer do the same lookups side by side, and a resume no longer
  runs the three programs a second time.
- **The engine says where its start is** (`Engine.phase`/`phase_since`): checking shared status → checking tools →
  episode lock → job lock → reading saved state → recording tool versions → verifying → running → ended.
- **Watchdog for stuck starts** (`QueueRunner.check_stalls`, every dispatch): `STARTUP_STALL_S` = 180 s in a start
  phase (normally seconds; "verifying" and later never count, since hashing can take minutes). When it fires:
  - one WARNING in fstk.log with the phase and the stuck thread's stack;
  - the run's heavy-slot claim is released, so the next run takes the heavy steps;
  - `busy()` stops counting it, so a waiting restart goes ahead;
  - the item reads "stuck while starting (<phase>); close and reopen the app to start it again".

  If the run gets going after all, it is taken off the stuck list and the message clears.
- **Debug bundles carry `threads.txt`**: every thread of the app and where it is. A run that stops silently now
  shows where it waits.
- Tests:
  - stuck-start detection, reported once, releases the heavy claim and the restart hold, and recovers;
  - verifying and running are never called stuck;
  - the report names the waiting function;
  - the engine reports its phases;
  - version lookups are serialized and cached, and re-run after a program update;
  - the bundle carries `threads.txt`.
- Test fix: the UI tests' `queue_idle` now lets the window take the run's last signals before the test looks. The
  quicker resume made "Reviews (1)" and the log line race the check, in 1 of 2 runs of `test_main_window_smoke` and
  the picker test.

**For the owner now:** close and reopen the app on Legion. S02E15 then resumes at audio-quality and S01E16 at
stack-render, in queue order. After this update, a repeat frees S01E16 within 3 minutes and leaves the stack in
the log.

Suite 985 passed, 1 skipped.

## CP147 — the frame counts that read a whole file on one thread (Legion bundle, 2026-12-03 21:14)

Owner sent the next Legion bundle. First: **S02E15 ran all 15 steps to "done"** (the first full delivery with the
CP143–145 work), and the CP146 restart worked: after the reopen S02E15 resumed in 9 s, encoded (65,206 frames, 2 h 5 min,
about 8.7 fps), audio-quality 10 min, remux 4 min, qc 9 min (review, approved), report 12 s. S01E16 took the heavy slot
the moment S02E15's audio-quality ended: stack-render 80 min, cadence 15, dvd-alignment 12 (review), video-trim now.

**What the log shows that is slow and unnecessary.** `ffprobe -count_frames` decodes on one thread (100 % of 1600 %):

| episode | file | time |
|---|---|---|
| S01E16 | stack master, 31.6 GiB | 2,758 s (46 min) |
| S02E15 | stack master | 2,901 s |
| S02E11 | stack master | 2,799 s |
| S02E12 | stack master | 2,820 s |
| S02E15 / S02E12 / S02E11 / S02E10 | the encoded video's check count | 618–893 s |

The cadence step read the same 31.6 GiB master with ffmpeg in 261 s at 1,410 % CPU: 10× faster for the same file. Orc's
render itself was fine this time (34 min at 1,250 % CPU, 370 GiB read).

**Changes**
- `StackRender._decoded_frames`: the master's frames are counted by `ffmpeg … -f null` (`null_decode`: every core, and it
  reports pictures that fail to decode). A decoder error or an unfinished decode stops the step, as it should (every
  later picture step reads this master). Progress shows "decoding the master".
- `FFmpeg.count_packets` (container read, seconds). The encode's stream check had two full decodes of the output (a
  `null_decode`, then ffprobe's count). It now counts packets as the second, independent number; if the packet count is
  not the expected frame count it falls back to the old decode count, so a failure reads as before.
- Expected saving per episode: about 40 min on the stack render and about 12 on the encode.
- Not changed: `lossless.py` counts a resumed segment with `count_frames`; those are short.

Tests: the render counts by the full decode (the fake raises if ffprobe's count is used), and a decoder error or a
non-zero exit fails the render; `count_packets` equals the decoded count on a real clip.

## CP148 — a deleted input threw away the steps made from it (Legion, S01E16, 2026-12-04)

Owner: "The DVD version was deleted and ALL the work after that stage seems to be gone" (screenshot: dvd-probe blocked,
everything after it pending).

**What happened.** At 17:27 UTC the DVD file of S01E16 (`Z:\Video\DS9S1D4\…If Wishes Were Horses.mkv`) was not on
disk. The run's start re-checks every finished step against its recorded files; a missing input counted as "input
changed", so dvd-probe, dvd-alignment, ld-audio and retime were marked out of date and written back that way. The
steps after dvd-alignment were set aside with what they were made from (`held`). The probe then stopped at its
prerequisite check, and nothing ran. The file is back (size, head/tail hash and time agree with the record).

**The work is on disk.** Dry run over the saved state (read-only): every recorded input and output of all 15 steps still
matches, including video-quality's 26.5 GB lossless intermediate, the finished LD audio (flac), and the DVD file; all
the manifest values are still those steps' own. Only the saved *status* was lost.

**Why it would still have gone.** Running delivery again on the older code probes the DVD (seconds), then re-runs
dvd-alignment, ld-audio and retime. dvd-alignment's output names carry a time stamp, so its new result is never
"exactly the same files", and video-trim, frame-fixes, stretch-preview, video-quality (1 h 42 min) and audio-quality run
again, after a second review.

**Changes** (`workflow/engine.py`)
- A recorded input that is not there is no longer "changed". `_still_valid` and `_keep_reason` skip an absent input;
  its outputs must still match. A step stays passed and carries `inputs_not_here`. If the file comes back different, the
  next check catches it; a step that has to run again with the file missing is stopped by its own prerequisite check, as
  before. The same holds for a drive that cannot be reached for a while.
- `_revive_wrongly_stale`, at the start of every run: a step whose record says "input changed:" or "output changed:",
  and whose inputs and outputs and review all match their record now, passes again (event `step-revived`). The steps set
  aside after it are then kept by the existing same-result check. This repairs state an older version wrote, as in
  Legion's S01E16, with no editing of state files. A step the owner restarted ("restarted from here") or whose inputs
  really differ is never revived.
- The progress tracker treats `step-revived` like `step-kept` (shown as done).

Tests (`test_resume.py`): a deleted input leaves the chain passed and nothing runs, also when it returns; a file that
returns different is still caught; work the older logic had thrown away (emulated) is taken back with nothing re-run
(`step-revived` for the changed step, `step-kept` for the others); a really changed input is not revived.

**Owner:** until CP148 reaches Legion, do not press Run to delivery or Restart from here on S01E16 (the older code would
start the re-runs above). With CP148, the next Run to delivery should show dvd-probe, dvd-alignment, ld-audio and
retime as done again in seconds, the others kept, and go on at encode. `C:\Users\finke\FromStunToKill\work\dry` (two small
scripts from the dry run) can be deleted.

Suite 991 passed, 1 skipped; the lossless-segments test failed once in the full run and passes alone (as before).

## CP149 — cadence review shows more than one frame

Voyager S01E01 (Caretaker, Part I): every 30 s window was flagged, so the windows merged into one interval covering
the whole episode, and the review showed one frame per interval — a single most-combed frame, no clean comparison
(no window was clean). `choose_spots` now draws on the finer lists (unmatched runs, video-insert regions, combed runs
of 10+ frames, short intervals) instead of a merged interval that spans many windows; it picks worst kind first,
spread across the program (minimum gap relaxes if there are too few), and when no clean sample exists it uses the
two calmest windows ("calmest place, for comparison"). Unmatched runs always rank first. On the real report: 6 insert
places from 0:06 to 32:16 plus 2 comparison frames. The hold itself (repair 7.88 % > 6 %, 17 inserts > 12) is unchanged.
Tests: tests/unit/test_cadence_spots.py.

## CP150 - a state file being replaced no longer takes the window down (Legion, S01E16, 2026-12-05)

The CP149 bundle's crash log: at 19:27:46 the window died with `PermissionError: [Errno 13]` reading
`...\delivery-ds9-s01e16-20261203t230127\state.json`. The queue run had just started `qc` and the engine replaced
that file atomically (`os.replace`); Windows refuses a reader during that instant. The file itself was intact.

`Services.job_state` read it with a plain `Path.read_text` and `_review_steps` did not catch the error, so any queue
event that refreshed the Reviews list could crash the window. The writer already retried (`replace_with_retry`).

**Changes**
- `core/fsio.read_json` takes `attempts`/`delay` and retries only `PermissionError` (never a missing file or damaged
  JSON). `Services.job_state` asks for 20 tries at 50 ms.
- `_review_steps` skips a job whose state still cannot be read, logs a warning, and the next queue event rebuilds
  the list. `_show_saved_progress` guards its own read the same way.

Tests: a transient sharing violation is retried and a persistent one raises after its attempts; a missing file is
never retried; `pending_reviews` returns [] while a job's state is busy.

## CP151 - a stack project whose captures moved is rebound before the render (Legion, S02E18, 2026-12-05)

The same bundle's queue item failed at `stack-render`: Orc reported `TBC file not found:
'D:\DS9-S02E18-LaserDisc-Copies\...'` and then "produced no stack master". The saved project
(`stack-full-ds9-s02e18.orcprj`, and its `-lossless.partial.orcprj`) still held the intake-time `D:\...` paths;
the captures had been brought over and now live in `Z:\DS9-S02E18-LaserDisc-Copies` (all four, sizes matching the
manifest). `stack-reference` builds a project from the current capture folder; `stack-render` reused the recorded
one verbatim.

**Changes**
- `orc_project.set_source_paths` rewrites only each `tbc_source`'s `input_path`, keeping the measured frame maps,
  alignment and sink; it fails closed if the project and the manifest do not cover the same captures.
- `StackRender.plan` resolves the current capture folder when it will render (a reused master needs none) and
  checks each file's size against the manifest, so a moved, missing or wrong capture stops the step with a clear
  `GateError` naming the label instead of Orc's "no stack master".
- `StackRender.run` hands the rebound project to Orc, records the old-to-new paths in `stack-render.json`, and
  writes the rebound project back (as its own input rewrite, like the time-code PAD upgrade) so a later run reuses
  the master instead of refusing it as "not current".

Tests: the helper changes only source paths (and is idempotent); a project missing a capture fails closed;
stack-render renders with the current paths when the saved project is stale, blocks before Orc when a capture is
gone, and reuses the master on the next run.

## CP152 - the machine profile is never silently reset (Legion, S02E18, 2026-12-05/06)

The CP151 bundle showed the window was fine (the crash in it was CP149's `PermissionError`, in a process started the
day before), but the queue then blocked at `stack-render` with
`artifact:stack_project (missing: C:\Users\...\work\ds9-s02e18\stack\stack-full-ds9-s02e18.orcprj)` � the working
folder had moved from `Z:\FSTK Working Folder` to the system drive, and the profile's `sources`, `output` and `ui`
blocks were gone.

**What happened** (times local, 2026-12-05): `machine.json` was truncated to a single `{` at 19:53:15, at a moment
with no `fstk` session in the log. The truncation came from the test suite: `Profile.save()` on a profile built in
memory falls back to the per-user profile, and `test_damaged_profile_points_at_the_backup` then wrote `{` into it.
The suite had in fact been overwriting the operator's real settings all along. At 21:06:39 `fstk profile show` failed
and promised "the previous version is kept at machine.json.bak" � but the next save had already copied the damaged
file over that backup (`keep_backup` copies whatever is on disk). `fstk setup` was then told to replace the profile
and wrote defaults, which is how `media_root` became `C:\Users\<user>\FromStunToKill\work`. Nothing was written to
`C:`: the missing prerequisite stopped the render first. ~80 GiB of masters would otherwise have gone to the system
drive.

**Changes**
- `fsio.atomic_write_json(backup=True)` now keeps a backup only from a file that still parses
  (`keep_readable_backup`); a damaged file is copied to `<name>.bad-<stamp>` and the last readable `.bak` is left
  alone. New `fsio.copy_aside` (copy, not move: the caller still replaces the original atomically).
- `Profile.load` only offers `.bak` when it parses; otherwise it says so and names the recovery. New
  `fstk profile restore` and `fstk profile restore_backup()` put the backup back (damaged file kept, `.bak`
  untouched); `Profile.save(backup=False)` writes the restored file without re-backing-up.
- `fstk setup`: a profile that cannot be read is now restored from a readable `.bak` (offered, default yes)
  instead of being replaced with defaults, and the prompt no longer claims a `.bak` when there is none. New
  `--reset-profile` is the deliberate non-interactive way to start fresh.
- `tests/conftest.py`: an autouse `FSTK_PROFILE` under `tmp_path`, so no test can ever write the operator's profile.
- `workflow.queue.outcome`: a blocked item names the step that actually stopped (a blocked step with no
  `blocked_by`) instead of the alphabetically first cascaded one � "stack-render", not "audio-quality".

**Repair**: `machine.json` was rebuilt from the CP149 debug bundle's `profile.json` (media root
`Z:\FSTK Working Folder`, shared root `W:\FSTK Shared`, `sources.dvd_root = Z:/Video`, `min_free_gb 10`, the x265
`output` block and `ui.lossless_intermediate`), the reset file kept as `machine.json.bad-20261206T084912162125Z`,
and `.bak` set to the restored content. The S02E18 plan's paths resolve under `Z:` again.

Tests: a damaged file never replaces a readable backup (and is kept aside); a damaged backup is not offered as a
way back; restore puts the backup back, keeps the damaged file and leaves `.bak` alone; non-interactive setup
refuses a damaged profile with no readable backup and `--reset-profile` replaces it; the queue names the root
blocked step.

## CP153 - the "delete the captures" prompt no longer loses a race with the engine's save (Legion, S02E18/S02E20, 2026-12-06/07)

Owner: the prompt to delete the LaserDisc downloads did not appear once the stack/lossless intermediate was made.
The Legion bundle (CP152) shows `stack-render` passing for S02E18 (13:03:13.432) and S02E20 (14:50:11) with no
`release-captures` action and no prompt, while the same prompt worked on S02E15 (12-03).

**Cause.** The prompt is asked from the queue's `step-passed` event for `stack-render`. The engine sets the step's
status to `passed` in memory, emits the event, and saves `state.json` only afterwards (the next step started 73 ms
later in the log). The offer runs on the next Qt tick, reads the saved state, still finds `stack-render` "running",
and `plan_release` answers "stack-render is reading them right now": no banner. `offered` is only recorded when the
banner is shown, so a later chance existed (opening the episode with no other banner showing), but with Reviews and
needs-you banners up that chance rarely came. Nothing was logged, so the miss left no trace.

**Changes**
- `Services._busy_stages`/`capture_release`/`capture_release_offer` take `passed=(job, step id)`; the event names the
  step that just passed and that step is not counted as busy.
- `_queue_event` asks again when `video-quality` passes (the lossless intermediate is made), as well as at
  `stack-render`; the once-per-episode rule and "Don't delete yet" still apply.
- A declined offer logs why (`capture release not offered episode=...: <reason>`), including "Don't delete yet".

Tests: a step announced as passed is not busy (only that job's step); a declined offer says why in the log; the
queue event asks at stack-render and video-quality with the job and step.

## CP154 - QC's absolute A/V points fit a short program (Flex, VOY S01E01 Caretaker Part I, 2026-12-05)

The delivery failed QC on one gate: `absolute A/V: ERROR requested master time 2650.951s is outside the sampled
alignment range 51.552..2618.616s`. Every other gate passed (frame count 61612, between-track sync +5.0 ms rms
0.2 ms, all hashes, retime gaps).

**Cause.** The gate measures at fixed output times `DEFAULT_POINTS = (100, 500, 900, 1400, 1900, 2400, 2600)`, each a
60 s window. Part I's deliverable is 2569.8 s (a full-length episode is longer): the 2600 s window starts after the
file ends, and its master time (delta 50.95 + 2600) is past the last alignment sample. One unfit point stopped the
whole gate. It is a QC sampling fault, not a sync fault, and not specific to the pair as such: any program shorter
than ~2660 s would hit it, and two-part halves are the first that are.

**The two-part checks behind it (all as ADR 0008 expects).** The DVD is the combined feature (5516.5 s). Part I's
alignment covers the whole program in 5 acts (consistency 0.998, reverse agreement 0.991, auto-accepted); the
retime map's last DVD piece ends at DVD 2568.73 s, one frame from the deliverable's end, so the DVD carrying on
into Part II did not leak into Part I's retime or audio (ADR 0008's "not yet checked"); the retime audio
verification holds a steady ~-5 ms.

**Changes.** `qc.sync.av_points(duration, sampled, delta)` keeps the defaults whose window fits between the start
of the alignment and the end of the file (or alignment, whichever is first) and, when it drops any, adds one window
against that end so the last stretch is still measured. `absolute_av` uses it unless points are given, and records
the points it used. Caretaker Part I: 100, 500, 900, 1400, 1900, 2400, 2506. A full-length episode is unchanged.

Tests: the Caretaker numbers give those points; a full episode keeps the defaults; nothing is placed before the
alignment starts; a 900 s program with the DVD running on past it measures and passes with the default points.

## CP155 - the Progress tab's space Refresh works on a queue run (Flex, VOY S01E02, 2026-12-07)

Caretaker Part II's `stack-render` was blocked by space (C: work folder: free 27.5 GiB, planned 41.2 GiB, reserve
5 GiB) while the queue went on with the DVD probe. Its Refresh icon answered "This job is running in another
FromStunToKill window or process (pid 25404)" - the window's own pid.

**Cause.** `MainWindow.recheck_space` only used an engine the window ran itself (`self.worker`), a leftover from
before every run went through the queue (ADR 0009). With none, it re-checked "offline", which takes the job lock,
and the queue's own engine in the same process holds it.

**Change.** It uses `_shown_engine()` (the window's run, else the queue's run of this episode) when that engine runs
the shown job; the running engine re-checks and launches the step at once when it fits.

Tests: the Progress tab's re-check uses the queue run's engine, and not an engine running another job.

## CP156 - a first act that starts after a fade is read back to the DVD's opening (Flex, VOY S01E02, 2026-12-07)

Caretaker Part II's DVD alignment - the first real run of the pair search (`dvd_start` 76923, where Part I ends on
the combined feature DVD) - lined up correctly: opening found at LD 0.7 s with offset 76903 (ncc 0.913, runner-up
0.153), first four acts at +1 ppm common slope, consistency 0.998, reverse agreement 0.982. It went to review for
three reasons; the owner approved it.

One of them was a false alarm: "the DVD's opening is at LD 0.7s, but the first act does not start there with the
same offset". The first act starts at frame 75 with offset 76903.3, the same line; the samples between frame 20 and
75 are a fade (flat), and `decide` only read the act's line at the opening when the act started within one sample
step of it. It now reads it back up to 10 s when no matched picture lies between; a different line, or matched
pictures between, are still caught.

The other two reasons are real and stay: the last 77 s of the LD (47:51-49:08, the closing credits) match no DVD
picture nearby (the feature's credits are not the episode's), so those two acts' lines are wrong and QC leaves that
stretch out. Watch the retime and QC of Part II at the end of the programme.

Also seen in these bundles: CP155's space re-check unblocked Part II's stack-render in the queue's run; CP147's
multi-core frame check took 14 min (749% CPU) on a 88,495-frame master with no single-threaded count left.

Tests: a first act after a flat start is read back to the opening; matched pictures between, or a different
offset, still send it to review.

## CP157 - "<step> was interrupted." no longer stays on the banner while the queue carries on (Legion, S02E22, 2026-12-07)

After CP156 arrived, restart-when-idle waited for S02E22's stack-render, wound the queue down with cadence left
"interrupted" ("resumes at cadence"), and restarted. The new window resumed the queue and showed the episode before
the queue's dispatcher had marked the item running, so `_needs_you` named the interrupted step: "Film cadence was
interrupted." with Run again. Cadence then ran (84% in the owner's screenshot) and the banner stayed: the standing
message was only looked at again when the episode was shown.

**Changes**
- `_banner_problems` leaves out an "interrupted" step while the episode's queue item is queued, running or held
  (`_queue_carries_on`): the queue takes it up by itself. A stopped item still gets the banner.
- A queue `step-start` for the shown episode looks at a standing ("needs") banner again, so one that no longer
  applies goes as soon as the run takes the step up.

Tests: an interrupted step the queue carries on is not on the banner; a stopped item still shows it; a step-start
event clears it.

## CP158 - the unanswered "delete the captures?" prompt stands until answered (Legion, S02E22, 2026-12-07)

S02E22 (The Wire) was delivered with no warnings or crashes (QC: absolute A/V +9.2 ms over 7 windows, between-track
+5.2 ms rms 0.3 ms), but the owner was never asked to delete its captures. The log shows why: `stack-render` passed
at 14:26:37 and nothing declined the offer (CP153's logging is silent there), so the prompt went up; 17 s later the
restart-when-idle onto CP156 restarted the app. In the new window the prompt was only re-offered by `show_episode`
when the banner was hidden, and it never was again: first the stale "Film cadence was interrupted." (CP157), then
the cadence, alignment and delivery reviews. CP157's step-start re-check would also have taken a fresh prompt down
at the next step (it is a "needs" banner and `_needs_you` had no message of its own).

**Changes**
- `_needs_you`: when nothing else needs the person, the unanswered prompt is the episode's standing message (not
  while the episode is frozen), so it survives restarts, reviews and step starts until Delete / Don't delete yet.
- `offer_release_captures` still puts it up at once when the stack or the lossless intermediate passes (once per
  sitting) and now logs `capture release offered`; `_capture_prompt` builds the text for both.
- `show_episode` no longer offers it separately (its `_needs_you` does).

Tests: the prompt stands across a step start, gives way to a review and comes back after it, and is not asked
again after "Don't delete yet".

## CP159 - between-track sync gets enough windows when the retime has no switches (Legion, VOY S01E03, 2026-12-08)

Parallax (intake on the Flex, handed to Legion) failed QC on one gate: `between-track sync: ERROR only 1 sync
window(s); at least 2 are needed for a drift fit`. Everything else passed - absolute A/V +0.7 ms over 7 windows,
all hashes, frame count 66051; the retime audio verification was PASS (median -5.0 ms, 99% within 20 ms).

**Cause.** The DVD covers the whole episode, so the retime map is one DVD piece and a 0.7 s LD fill at the very end,
with no switches. The gate's windows come from v38's `sync_sample_points`: one midpoint per clear segment between act
breaks/switches. With no breaks there is one segment, so one window, and the fit cannot be made. The cleaner the
retime, the less there was to measure. DS9 episodes so far all had switches (LD fill where the DVD differs).

**Change.** `sync_sample_points` keeps v38's midpoints when there are at least 3 (`SYNC_MIN_WINDOWS`; below 3 there
is no rms or slope error) and otherwise adds windows spread through the clear segments (`more_sync_points`) up to
`SYNC_MAX_WINDOWS` (7). Parallax: 35, 455, 875, 1295, 1377, 1855, 2275 s.

Tests: a retime with no switches gives 7 non-overlapping windows spread over the program and clear of the LD tail;
v38's three-midpoint characterization is unchanged.

## CP160 - a two-part story is also delivered as one joined file (Flex, VOY S01E01+E02 Caretaker, 2026-12-08)

Owner: "The individual episode outputs of episodes I and II are fine; but they weren't combined into one video clip,
which is the goal for dual-episodes." ADR 0008 had left the joined file (option C) as "a later stage on top"; this is
that stage, and the ADR is amended.

**`pair-join`** (`stages/pairjoin.py`), the last step of Part II's delivery plan (after `episode-report`, so after
Part II's delivery review). It needs Part I's delivery approved too (`qc.video_md5` committed, file size equal to its
`qc.delivered_bytes`) and both files on this machine; otherwise it is blocked and says which.
- Joins by stream copy (ffmpeg concat demuxer), never re-encoding. It first compares the parts' streams: order,
  codecs, picture size, pixel format, frame rate, color, the video's parameter sets (`extradata_hash`: x265 writes
  them once in the header, so a Part II with different ones would not decode after the join), and the audio formats.
  A mismatch stops the step naming each difference.
- Chapters "Part I" and "Part II", the story's title in the file. Name: `<Series> - S01E01-E02 - <pair title> - LD.mkv`
  in Part II's output folder; a rerun makes `-r2`, nothing is overwritten. The two part files stay.
- Checked (`reports/pair-join.json`): the same tracks as Part I (formats, titles, languages, default flags); video
  packets = Part I frames + Part II frames; duration = the two within 0.25 s; two chapters, Part II's at Part I's
  length; subtitle cues = both parts'; a full decode of the video and every audio track without errors.
- Redeliveries of Part II (re-encode, frame fixes, stretch treatments) end with the join again.
- Part II's recap and title card are already trimmed (the DVD carries on from Part I), so the joined file plays like
  the DVD's feature; Caretaker's two outputs match (HEVC 744x480 23.976, 3 FLAC/audio tracks, SRT).

**For Caretaker now:** its Part II job was made before this step existed. After Part II's delivery is approved, Run to
delivery once: the new plan carries every finished step over and runs only `pair-join`.

Not yet: a Part I redelivered after the join leaves the joined file stale until Part II's delivery is run again
(its input fingerprint then differs and the join is redone).

Tests: integration with real x265/FLAC/SRT parts - joined with a chapter each, track layout and defaults kept, frame
and cue counts; blocked before Part I is approved; refused for parts of different picture size. Unit: only Part II's
delivery plan ends with `pair-join`.

## CP161 - finished work is not redone for a file deleted after use, nor for a review that was not needed (Flex, VOY S01E02, 2026-12-08)

Owner: deleting the padfixed files and then clicking Run on Part II (as advised after CP160) had the app re-encode.
The bundle shows two engine faults behind it, plus a wrong instruction of mine.

1. **A reviewed step that passed on its own checks was never carried over.** `dvd-retime` (review `retime-audio`)
   passed with "review not needed (all automatic checks passed)", so no approval exists; `_adoptable` demanded one.
   Every new delivery job of every DVD episode therefore re-ran retime, audio-quality, remux and QC, and asked for the
   delivery review again. Part II's new job (16 steps, for `pair-join`) took over 9 steps and re-ran retime.
2. **A deleted file counted as changed even when nothing needs it any more.** The encoded video
   (`S01E02-23.976-padfixed-video.mkv`) was deleted after the final file was made and approved; its only reader,
   remux, had passed. Both resume (`_still_valid`) and carry-over treated the missing output as a change, so the
   encode (about 6 h on the Flex) ran again only to remux the same file.
3. My CP160 advice ("Run to delivery once ... runs only the join") was wrong because of (1), and my advice on deleting
   the encoded video did not say that Run would then re-encode.

**Changes** (`workflow/engine.py`, `stages/base.py`, `ui/services.py`, `ui/app.py`)
- The engine records `review_needed` on a reviewed step; carry-over asks for an approval only when the review was
  needed (older states: read from `review_detail`).
- Carry-over takes a missing input as not changed (as resume has since CP148). A step with a missing output is
  taken only if every step that reads it is taken too; otherwise it and everything after it run.
- Resume: a missing output of a passed step is "used up" when every step that reads it has passed and is still
  valid (`_used_up_outputs`, worked out from the last step back). A step with nothing after it, or a reader with
  work left, still needs it: that stays a change.
- `Stage.deliverable` (remux, pair-join): a missing delivered file is always made again.
- The resume picker does not resume an unfinished job that took its steps over from a finished job with more steps
  done; a new job takes over from the finished one instead.
- Episode › **Join the two parts** (Part II only): a one-step `join-…` run of `pair-join`, nothing else redone.

**Caretaker on the Flex now:** the running job has already re-run retime, which registered new retime files, so a new
delivery job cannot take retime and what follows from the finished one; letting it go on means a re-encode and a new
delivery review. Cancel it, update, and use Episode › Join the two parts on Part II: both approved finals exist (Part
II's was remade by remux at 09:32 and approved at 09:51).

Tests: an intermediate deleted after its reader passed is not remade (resume) and is taken over (new job); a deleted
last output, or one still to be read, is remade; a deleted delivered file is always remade; a reviewed step that
needed no review is taken over; a half-run job carried from a fuller finished job is not resumed; the join-only
plan is Part II's alone.

## CP162 - the join compares the parts' parameter sets, not x265's option text (Flex, VOY S01E02, 2026-12-08)

Episode › Join the two parts on Caretaker Part II was blocked: "stream 0 (video) extradata_hash: Part I 'MD5:d0b2…',
Part II 'MD5:071e…'". Every other stream property matched. An HEVC file's header (`hvcC`) holds the VPS/SPS/PPS a
decoder needs and also x265's "info" SEI: its build and full option text, which differs between two encodes whose
parameter sets are identical. Hashing the whole header refused a join that is safe.

**Changes**
- `pair-join` reads both headers (`ffprobe -show_data`), parses the `hvcC` NAL arrays and compares only the VPS, SPS
  and PPS, naming the one that differs. A non-HEVC header is still compared whole. Part I's header (with its SEI)
  is the joined file's.
- Join the two parts pressed again reuses the join already waiting, running or stopped instead of queueing a
  second one (the bundle has a duplicate held behind the blocked one).

Tests: real x265 parts whose option text differs (frame-threads) have different headers and the same parameter
sets, and are joined and decode; parts with a different PPS (no-wpp) are refused naming the PPS; a second press
gives the same join plan.

## CP163 - parts whose SPS differ only in a near-identical pixel aspect ratio are joined (Flex, VOY S01E02, 2026-12-08)

After CP162 the Caretaker join was blocked again: "the video's SPS differs". Every encode setting matched (x265 10-bit
4:2:2, CRF 14, slow, grain); the encode reports differ only in `aspect`: Part I 3131:2410, Part II 682:525 (each
episode's own measurement, 0.02 % apart). x265 writes that ratio into the SPS's VUI, so the SPS bytes differ.

The pixel aspect ratio is display information only: Part II's pictures decode identically under Part I's SPS.
`PairJoin._only_aspect_differs` copies one second of each part with the same ratio written in (`hevc_metadata`
bitstream filter, no decode) and compares the VPS/SPS/PPS again; if they are now identical and the two ratios are
within `SAR_TOLERANCE` (0.5 %), the parts are joined and the report says which ratios were used ("the joined file
shows both with Part I's"). A larger gap is refused ("Part II would look stretched"); any other SPS difference
is refused as before. The one-second excerpts are deleted.

Follow-up worth considering: give both parts of a pair one aspect ratio when they are encoded, so the join never
has to choose.

Tests (real x265): ratios 3131:2410 and 682:525 are joined, decoded and reported, the excerpts removed; 3131:2410
and 4:3 are refused as stretched.

## CP164 - the join keeps the tracks' default flags and checks picture timing itself (Flex, VOY S01E02, 2026-12-08)

With CP163 the Caretaker join ran (stream copy, 3.5 min, 10.7 GiB) and its checks passed for frames (132391 = 61612
+ 70779), duration (5521.871 s), chapters (Part II at 2569.755 s), subtitles (1733 = 828 + 905) and the aspect ratio
(3040:3627 and 2780:3317 as the files report them, 0.006 % apart). Two checks failed, so the file was not kept:

1. **Stream layout.** The concat demuxer does not carry the tracks' default flags: the joined video track lost its
   "default". The step now sets every track's flag from Part I explicitly, and the check names each differing field
   instead of dumping the whole layout.
2. **Full decode.** All 132391 pictures and the audio decoded (exit 0), but ffmpeg 9.0.2 printed 11797 "Application
   provided invalid, non monotonically increasing dts to muxer" lines from frame 61614 on. Those come from the
   throwaway null output, not the decoder, and were counted as decode errors. They are now noted, not failed on; in
   their place a **picture timing** check compares every video picture time of the joined file with the parts' own
   (Part II's moved by Part I's length): all must agree within 1.5 ms (Matroska keeps milliseconds), none repeated or
   reordered. Not reproduced with this container's ffmpeg; the timing check is what decides.

Also: a refused join's `.tmp.mkv` (10.7 GiB here) is replaced by the next run of the same join instead of the next run
moving to an `-r2` name and leaving it behind.

Tests: the video's default flag survives the join; every check passes on real x265 parts, including picture timing;
the timing check fails a Part II moved 40 ms and a repeated picture.

## CP165 - the join keeps every picture's time: AAC priming no longer moves it (Flex, VOY S01E02, 2026-12-08)

The CP164 timing check failed the Caretaker join: "every picture within 21.0 ms of its part's time" (all other checks
passed, default flags included). 21 ms is AAC priming: each part's compatibility track (AAC 256 kb/s) starts 1024
samples (21.3 ms) before zero. Reproduced here: ffmpeg's concat demuxer starts each part at its earliest packet and
makes it as long as its longest stream, and the muxer then moves the whole output so nothing is below zero. The whole
file came out 21 ms late and Part II another 21 ms (sync within each part unchanged; every track moved together).
Part II's priming packets also overlapped the end of Part I's AAC track.

**Changes**
- The concat list gives each part `inpoint 0` and Part I a `duration` of exactly its pictures (frames x 1001/24000),
  and ffmpeg runs with `-copyts`, so the parts' own times go through unchanged.
- A primed track (AAC, MP3, Opus, Vorbis) is not stream copied across the join: it is made again for the whole joined
  program from the lossless track it was made from (`deliverable.audio_layout`: compatibility ← LD audio), with the
  same codec, bitrate and channels. The parts must have been delivered with the same audio layout.
- Every stream's title, language and default flag are set from Part I explicitly (a re-made track would otherwise
  carry its source's title); Part II's chapter starts at Part I's picture length, not its container length.
- A new **sound timing** check does for the LD audio what picture timing does for the video.

The 11797 "non monotonically increasing dts to muxer" lines are confirmed harmless: a single, unjoined x265 part
gives them too when decoded to ffmpeg's null output (17 and 87 for the two test parts here). They stay notes.

Tests: real parts with an AAC compatibility track join with every picture and LD sample within 1.5 ms, the AAC
track re-made with Part I's title, Part II's chapter at Part I's picture length.

## CP166 - from the Mac bundle: the lossless intermediate is counted by packets; an unlistable share no longer crashes the episode list (Mac, DS9 S02E16, 2026-12-08)

The Mac's CP165 bundle: S02E16 intake (5 steps) and delivery (15) done, no tool failures. The delete-the-captures
prompt was offered (00:04, again after the 14:23 restart: CP158 works on the Mac). Two things to fix:

1. **video-quality: a 21-minute single-thread frame count.** `ffprobe -count_frames` decoded the joined lossless
   intermediate (FFV1) on one thread for 1283 s (13:57-14:18) of the step's 131 min. FFV1 here is all key frames
   (`-g 1`), one packet per picture, so `tools.lossless.frame_count` counts packets (container only) and decodes
   only when that does not give the expected number; used for the joined intermediate and for resume trims. The
   same fix as CP147 for the stack master and the encode.
2. **A crash opening the episode list (12-07 10:00, CP155).** `SharedTree.peers()` listed `FSTK Shared/devices` on
   the SMB share while the app was updating and got `OSError: [Errno 22] Invalid argument`; the exception reached
   the window. `peers()` and `all_presence()` now log the listing failure and treat it as no other machines this
   time.

Notes, no change: stretch-preview's 144 min include ~70 min paused by the owner (10:25-11:03, 11:15-11:47); the
progress estimates already leave paused time out. `orc-cli --version` exits 1 ("Unknown option") on the Mac's Orc,
so EFM provenance records the version as unknown and identifies Orc by its SHA-256, as designed. The start-up drive
check warns that the Mac's downloads folder (home, 217 GiB free) is smaller than one episode's 460 GiB.

Tests: the intermediate is counted by packets and decoded only on a mismatch (a short file stays short); a shared
folder that cannot be listed gives no peers and no presence instead of an exception.

## CP167 - from the Flex bundle: a quiet machines read at restart; the DVD message points at the app (Flex, 2026-12-09)

The Flex's CP166 bundle: Caretaker joined (CP165); DS9 S02E23, S02E25 and S02E26 took in overnight (three intakes side
by side, each 5 steps) and went on to delivery; S02E23 waits on its DVD alignment review. No tool failures.

1. **A crash-log entry at every restart.** `machines_view.load_async`'s worker thread emitted its result after the
   window was gone (`RuntimeError: Signal source has been deleted`, 12-07 09:09 and 12-08 14:50, both at
   `restart-app`). Nothing was lost, but it was logged as an uncaught exception. The emit is now dropped quietly
   when its window has closed.
2. **S02E23's delivery was first refused with a command-line hint** ("record the DVD reference first: `fstk episode
   dvd <episode> --find` ..."). The message now names the app's Choose DVD… first (the owner did use the dialog four
   minutes later). Same wording for the A/V-correction plan.

Notes, no change: S02E23's stack render took 3 h 07 min, of which Orc 2 h 52 min for four captures and the CP147
frame check 13 min; S02E25's stack render waited for S02E23's (one heavy job at a time, as designed). `orc-cli
--version` still exits 1 on the Flex's Orc too ("Unknown option"), recorded as an unknown version with Orc's SHA-256.

Tests: a machines read that finishes after its window was deleted raises nothing (fails without the fix).

## CP168 - a Delete button on the Stack render row (owner request, 2026-12-09)

Owner: "a persistent Delete button on the Stack render step in the table; grayed out in all situations EXCEPT when
deletion is on deck following a successful stack render."

- `ProgressPanel`: every Stack render row has a **Delete** button in the icon column (beside Restart from here),
  always shown. It is usable only when the row's step has passed and the window says the captures can be deleted
  now (`set_captures_deletable`); otherwise it is grayed out and its tooltip says why ("the stack render has not
  passed yet", "they are still needed: the EFM audio is not decoded and chosen yet", "there are no captures of this
  episode on this machine", "this episode is being worked on elsewhere", …). The icon column widens to fit it
  without being remembered as the person's width.
- `MainWindow._update_delete_button` asks `Services.capture_release` (the same check as the banner prompt and
  Episode › Delete the captures…), when an episode is shown and on each queue step start/pass of the shown episode
  (with the just-passed step, CP153's race). Clicking it is Episode › Delete the captures…: the confirmation
  listing the files and size, then the deletion and its record.
- "Don't delete yet" leaves the button usable: it only stops the prompt.

Tests: only the Stack render row has it; grayed before the step passes, usable once it has and deletion is on offer,
grayed for a frozen episode and once the captures are gone; clicking asks to confirm.

## CP169 - a hand-off reaches the other machine in about 2 s: the doorbell (owner request, 2026-12-09)

Owner: "the lag from clicking the button to send an episode to another machine and the prompt to accept showing up on
the destination machine is 20+ seconds; what can we do to make this closer to instantaneous?"

**Why it lagged.** The receiver read incoming hand-offs (and declines and completions) only on its status beat,
`machines.EVERY_S` = 60 s: the prompt came 0-60 s after the send, about 30 s on average. Sending itself is quick (the
media inventory reads only the first and last 4 MiB of each file).

**The doorbell.** Machines still write only their own folders in the share:
- `SharedTree.ring(target)` rewrites `devices/<me>/doorbell-<target>.json`. It is rung by `handoff` (to the target),
  `decline` (back to the sender), `confirm_received` (the hand-off is complete) and `adopt` (taken over).
- `SharedTree.doorbells()` stats the doorbell each other machine addressed to this one: one small stat per machine.
- The window looks every 2 s (`DOORBELL_MS`) in the background, one look at a time, keeping one SharedTree for it
  (making one writes the heartbeat). When a doorbell changes it runs `check_peers` at once (logged "doorbell from
  …"); the first look only learns where things stand. The 60 s beat stays as the fallback, so a missed or failed
  ring costs no more than before.

A direct network signal between the apps would be faster still, but firewalls and macOS permissions make it
fragile; the share is already there and works everywhere.

Tests: a ring is heard only by its target, sits in the sender's own folder, changes on a second ring and never rings
itself; a decline rings the sender back; the window reads the share when a doorbell changes, not on the first look,
an unchanged one, or a machine that never rang.

Also in CP169: `test_work_started_from_the_episode_view_goes_through_the_queue_once` failed in two of four full runs
(never alone): CP157's step-start look at a standing banner ran after the step had already gone into review and could
take down the "Waiting for you" banner before the Reviews list caught up. The look now leaves alone a banner that
changed since the step started (test: a banner put up after the step start is not looked over; an unchanged one is).


## CP170 - a capture whose name starts another's no longer fails the stack render (Legion S03E02, 2026-12-09)

Legion DS9 S03E02 (captures L1, M1, P1, P1B, P2): Orc rendered the master correctly (exit 0, 82,952 of 82,952 frames
written and decoded, 5 inputs, 10 pairs), but the step failed: "expected one Loaded line per capture; got 5 lines,
labels={... 'P1': 2, 'P1B': 1 ...}". `validate_render_evidence` counted a Loaded line for a capture when the label
appeared anywhere in the line, and P1B's file name `...-P1B.tbc` contains "P1". First episode with a P1B capture.

Fix: `orc.loaded_label(line, labels)` credits each Loaded line to exactly one capture: the label that ends the file
name (`...-<label>.tbc`), otherwise (older Orc's "Loaded TBC Source P1") the longest label standing as a whole word.
A missing capture is still caught. Tests: tests/unit/test_orc_loaded_lines.py (the S03E02 log; a missing P1 beside
P1B; old-style lines; a label in the episode title does not decide).

The finished master was left as `S03E02-stack-master.partial.mkv`. Renamed to `S03E02-stack-master.mkv` it is
reused by the next run (its frame count matches), saving the 32-minute render.

## CP171 - the Stack render row's button reads "Clean up" (owner request, 2026-12-09)

Owner: change the "Delete" label on the Stack render row of the Progress tab to something friendlier, like "Clean up".
The button reads "Clean up" (tooltip and accessible name "Clean up the captures"); the tooltip still says it deletes
the downloaded captures, and the confirmation that follows still names the deletion plainly ("Delete" / file count /
GiB), since that is the moment the person decides. Test updated (test_capture_release).

## CP172 - any LaserDisc can be added: films and the person's own series (ADR 0015; owner, 2026-12-09)

Owner: "I want to make the app usable for anyone who has ripped laserdiscs to take them and turn them into processed
files." Analysis and plan: project docs FINDING-NON-TREK-LD-ONLY.md and PLAN-ANY-LASERDISC.md. Owner decisions:
FILM:<slug> + user-named series (ADR 0015); raw RF decoded inside fstk (later phase); PAL in the first release;
start phase 1 with naming. This is phase 1, step 1 (A1 + B1 + B3 of the finding).

- `core/identity`: `EpisodeId` is `SERIES:SxxEyy` (episode up to 3 digits) or `FILM:<CODE>`; any well-formed series
  code parses (the registry names series, it no longer gates them; deliberate change, test says so); `film_code`,
  `EpisodeId.film`, `EpisodeId.episode`, `suggest_series_code`; a film's season/number raise.
- `workspace/local_source` (ported, deliberate change): no SxxEyy or several no longer raise and a missing series
  prefix is no longer DS9; the scan says `identified`, `episode_codes`. TNG refused only for Archive items.
- `workspace/episodes`: `ProjectName` (film / series episode), `NeedsName`, `folder_identity`; `create_from_local`
  and `existing_for_local` take a name; the name is kept in `sources.identity` (kind, series name, title, year).
- `stages/intake.folder_disagrees`: the inventory checks only what the folder's names say; a film ignores SxxEyy.
- `stages/remux.final_stem`: films "<Title> (<Year>) - LD", named series "<Series name> - SxxEyy - <Title> - LD"
  (Trek table unchanged); `is_final_output` knows a film's stem (leftovers).
- App: Episode › Add captures from a folder… (Ctrl+Shift+O); a folder that names nothing opens "What is on this
  disc?" (`ui/namedialog.py`: film title/year or series name/code/season/episode/title, guessed from the folder
  name, live preview of project id and delivered file name; series named before keep their code). Neutral hints
  in Settings › Folders and the profile error.
- CLI: `fstk episode create --local FOLDER --film TITLE [--year]` or `--series CODE --season N --number N
  [--series-name] [--title]`.

Tests: tests/integration/test_any_laserdisc.py (8), test_core identity tests; test_intake_flow's "multiple codes"
case now states the ADR 0015 change.

Next (phase 1): A4 program start as a choice (a non-Trek disc stops at video-trim today: the fade-up rule is DS9's),
A2 single capture, A3 analogue sound + track choice, capture labels from any file names (`ALIENS_A.tbc` is refused
by CAPTURE_RE today).

## CP173 - Archive mix-ups are caught before the download: S03E04 is S02E04; S02E23/S02E24 carry others' captures (Flex, 2026-12-09)

Flex CP172 bundle: DS9 S03E04's intake downloaded 657 GB, then the capture inventory blocked it ("capture folder names
several episodes (S02E04, S03E04)"). Not a CP172 regression (the old check refused the same folder, as "multiple
codes"): the Archive item `DS9-S03E04-LaserDisc-Copies` holds S02E04's eight captures, byte for byte (every MD5 the
Archive publishes equals `DS9-S02E04-LaserDisc-Copies`'), named `DS9-S02E04-Invasive Procedures-*`. Nothing of
"Equilibrium" is in it. Comparing every item's MD5s found two more mix-ups:

- `DS9-S02E23` P2-P4 are S02E03's P1-P3 (renamed "Crossover"). Their length (83,230-83,247 frames) is S02E03's
  (own captures 83,222), not S02E23's (83,062-83,070): they are The Siege's.
- `DS9-S02E24` P2-P4 are S02E04's P1-P3; both episodes run ~83,275 frames, so length cannot say whose.

S02E23 on the Flex is clean: its inventory holds only L1-L3, M1, P1 (shared snapshot), none of the copies.

`catalog/integrity.py`: (1) an item whose capture files all name another episode is not that episode (not
startable in the picker; the download refuses it before a byte); (2) a capture byte-identical to another episode
item's goes to the episode whose own captures it matches in length (within 40 frames of their median while the other
is 100+ away), else it is left out of both, each with its reason. Applied in `CatalogIndex` (labels, files, bytes,
warnings, selectability) and in `archive-download`'s plan (`archive_mixups`, on the live Archive selection). The
capture inventory now says "the capture files are named S02E04, not S03E04: this folder holds another episode's
captures" (`file_episode_codes` from the TBC names). Result: S03E04 not startable; S02E03 keeps all 8; S02E23 5;
S02E04 and S02E24 5 each (P1-P3 / P2-P4 left out).

Also in the bundle, no change: S02E23's stretch preview had 5 of ~30 stretches fail their first try with ffmpeg
"Header too large" reading vspipe's y4m pipe (under three downloads at once); each retry worked and the step passed.
The exit-1s are `orc-cli --version` (known).

Tests: tests/unit/test_catalog_integrity.py (8); test_catalog_index counts S03E04 as not startable;
test_intake_flow's wrong-folder case reads the new message.

## CP174 - you choose where a disc's program starts; capture labels from any file names (owner, 2026-12-10)

Phase 1 of making fstk usable for any LaserDisc (project doc PLAN-ANY-LASERDISC.md), steps 4 and 6 of the plan. Owner:
"Offer a thumbnail for each second of material from the first two minutes of material (so, 120) for the user to
pick a starting point. Also offer here, 'Include everything' so they don't need to review if they don't want to."

- New stage `programme-start` (stages/programme_start.py), in the delivery plan only for a project that is not
  Star Trek and has no DVD (`needs_choice`; DS9/VOY/TNG and every DVD route unchanged), after stack-render and
  before video-trim. Without a choice it writes 120 thumbnails (192×144 JPEG; the first master frame at or after
  each whole second: 0, 30, 60, … 3567) and an index to evidence/programme-start/, then stops: "choose where the
  program starts". The choice (`start`: "all" or a second 0-119) is recorded in `video.programme_start` (new
  choice field) and reports/programme-start-choice.json. A choice carries `chosen_utc`: an older job resumed later
  never puts back a choice a newer one replaced. A plain Run keeps the recorded choice.
- `video-trim`: for such a project, requires the choice, takes the choice file as an input (a new choice makes the
  trim out of date by itself) and starts the output exactly at the chosen master frame (`decide(..., exact=True)`:
  no fade-up search, no black lead). "Include everything" starts at master frame 0.
- App: the window "Where does the program start?" (ui/programme_start_view.py): 120 thumbnails labeled m:ss,
  double-click or select + "Start at 0:42", or "Include everything". It writes the delivery plan with the choice
  on its programme-start step (`Services.write_programme_start_plan`), so the delivery carries on by itself. The
  banner says "Choose where the program starts…" with "Choose the start…" and "Include everything" (no review
  needed); Episode › Program start… (shown only for such projects). Step help, overview group, timing default.
- Capture labels (ported local_source, deliberate change): when every TBC name ends in a unique "-L1"-style tag,
  those are the labels as before; otherwise the captures are numbered C1, C2, … in name order (`capture_labels`)
  instead of "cannot derive a safe capture label" (ALIENS_A.tbc, side1.tbc).

Tests: tests/unit/test_programme_start.py (7: plan placement, 120 thumbnails then wait, exact start, include
everything, new choice re-trims and an older job cannot undo it, parse, the window), test_any_laserdisc capture
labels. Full suite 1080 passed.

Next (phase 1): one capture without stacking; analogue sound (ld-decode's <name>.pcm, s16le stereo 44.1 kHz) and
the track choice (one track, or all as separate tracks).

## CP175 - one capture is enough, for any disc and for Star Trek's single-capture episodes (owner, 2026-12-10)

Phase 1 step 3 of PLAN-ANY-LASERDISC.md. Owner, while it was being built: "The single capture functionality needs to
be integrated into the Star Trek workflows, too, since some episodes in Seasons 4 and 5 only have single captures."
The bundled catalog has 47 such items (DS9 S04E03-S05E26 with gaps, VOY S05E01-E14): startable in the picker, but
stack-reference required two captures, so they stopped there.

- `stack-reference` requires one capture. With one (`_single`): the project is TBC source → frame map → video
  sink (`orc_project.build_single_project`, from the weighted-stack template without its source alignment and
  stacker); Orc's refresh measures the frame map; the CLV time-code PADs are taken out as for a stack (a lone
  source has offset 0); `stack.reference` is the capture, `stack.alignment_map` "1+0", `stack.frames` the map's
  frame count (`map_frame_count`). The report says "1 capture: no stacking". Two or more captures: unchanged.
- `stack-render`: the same render path; `validate_render_evidence` with one capture needs no StackerStage, pairs
  or pressing groups (and fails if a StackerStage appears); Loaded line, written frames, decode count and
  unrecoverable samples are checked as before.
- The stack stages find a capture by the TBC file name the inventory recorded (labels need not end the name since
  CP174), else by its "-<label>.tbc" ending.
- Local folders with one TBC are accepted (ported local_source, deliberate change; the test says so); none at all
  says "no TBC capture found". EFM selection already takes the only capture.
- Picker: the single-capture note reads "One capture: nothing to stack; it is decoded on its own" instead of "the
  weighted-stack workflow needs at least two" (catalog/index.py; build.py for future snapshots).

Not yet run against real Orc: the three-node project is new to Orc. First field run: one DS9 S04/S05 episode.

Tests: tests/unit/test_single_capture.py (7: the project's nodes, its PADs stripped, reference, render, evidence,
a one-capture folder, Star Trek's single-capture items). Full suite 1088 passed.

## CP176 - analogue sound, and the choice of one sound or both as separate tracks (owner, 2026-12-10)

Phase 1 step 5 of PLAN-ANY-LASERDISC.md. Owner: "Options should be to select one of the tracks if there are multiple
or to include them all as separate tracks in the output." This completes phase 1; phases 2 and 3 are saved.

- Inventory: ld-decode's analogue sound beside a capture (`<name>.pcm`, raw 16-bit LE stereo 44.1 kHz; a same-named
  .wav/.flac too; `x.efm.pcm`, older ld-decode's decoded digital sound, never) is recorded as the capture's
  `analogue` file (ported local_source; capture-inventory fingerprints it).
- New stage `sound-tracks` (stages/soundtracks.py, plan step "sound"), on the no-DVD route for a project that is
  not Star Trek or whose captures carry analogue sound (a Star Trek episode with only digital sound: unchanged, no
  step, its "LD 2.0 (original Dolby Surround)" title). One kind of sound: it is the track. Both: the step stops
  ("choose the sound") until `choice` is digital, analogue or all (both; digital first), with `chosen_utc` as for
  the program start. Analogue sound comes from the EFM-chosen capture if it has it, else the stack reference,
  else the first with it, and is made into a 44.1 kHz 16-bit stereo WAV (`ld_analogue_native`); its origin is its
  capture's lead-in in the Orc alignment map. Titles from 12 measured 5-s windows: "LD digital stereo", "LD
  analogue mono", "LD analogue (left channel only)". Recorded in `audio.sound_tracks` (new choice field). With no
  digital sound it also records `audio.capture` and `audio.pad_frames` and runs before cadence-evidence (both
  depend on where picture and sound start).
- `dvd-free-audio`: builds each chosen sound with the same native-rate recipe, ±2-frame duration check and exact
  sample budget, each with its own capture's AudioSkip (`sound_sources`); the second as `ld2_synced`;
  `deliverable.mux_tracks` ["ld", "ld2"]. Without a sound choice: exactly as before.
- Remux: "ld2" is delivered after the main LD track, non-default, in the stereo codec, titled as measured
  (`audio_tracks(..., titles, second_ld)`); packet identity covers it ("second LD audio"). QC: the DVD-free gate
  checks the main sound's native WAV and its own lead-in; a "second LD audio hash" gate. `deliverable.tracks`
  registry check allows "ld2".
- App: the banner "This disc has digital and analogue sound" with Digital / Analogue / Both as separate tracks;
  Episode › Sound… (shown only when a disc has both). Step help, overview (Audio), timing default.

Tests: tests/integration/test_sound_tracks.py (7, real FFmpeg: the .pcm found and .efm.pcm not, channel layouts and
titles, plan placement and Star Trek unchanged, analogue-only through dvd-free-audio, mono title, both: wait then
two exact-length tracks that pass the DVD-free QC check, the second track's place); remux with a second LD track.
Full suite 1094 passed (plus the known flaky lossless-segments test, which passes alone).

Untested on real discs: no non-Trek capture has run yet (the plan's test corpus).

## CP177 - "without a DVD" where work starts: the Run menu, Run to delivery, and the episode picker (owner, 2026-12-10)

Owner: "Where is the setting to run an intake and run through WITHOUT a DVD? This option/setting should be available
at intake/run to delivery." Until now it was only Episode › Choose DVD… → "This episode has no DVD"; Run to delivery
without it stopped with "choose the DVD first".

- Run › **Run without a DVD (LaserDisc only)** (also in the Run button's arrow menu): records no DVD
  (`mode.dvd_reference_available` false) and runs the episode's next job (intake until it is done, then delivery). If
  a DVD file is recorded it asks first ("Run it without the DVD instead?").
- **Run to delivery** with nothing recorded asks: Choose DVD… / Without a DVD (LaserDisc only) / Cancel, instead of
  refusing.
- Episode picker: a **No DVD (LaserDisc only)** box beside Begin download; each episode begun with it ticked is
  recorded as having no DVD (one that already has a DVD recorded keeps it, and the log says so).

Tests: test_ui (Run without a DVD: asks before replacing a recorded DVD, runs delivery or intake; Run to delivery asks
when unset; the picker's box). Full suite 1098 passed.

## CP178 - frame rates from the project, and PAL (ADR 0016; owner, 2026-12-10)

Phase 2 steps 1 and 2 of PLAN-ANY-LASERDISC.md. Owner decisions: the plan's order; PAL keeps its original rate
("Keep the original framerates"); video-native defaults to 59.94p with 29.97i as the option; Phase 2 and Phase 3
built now, tested afterwards; "Be mindful not to break existing functionality."

- `media/rates.py` (new): `Rates` and `project_rates(manifest)` from two new fields, `video.system` (measurement,
  NTSC/PAL/PAL-M, read by `capture-inventory` from ld-decode's JSON at either end; captures that disagree are refused)
  and `mode.picture` (choice: film/video/interlaced). Both unset = NTSC film, exactly as before.
- Orc: `bundled_template(system)`; PAL is `video_format: PAL`, decoder `transform3d`, NTSC phase compensation off
  (stack-reference, single capture, EFM decode formats).
- `cadence-evidence`, PAL: no TFM; an empty repair map (a note line, since an empty artifact counts as missing), no
  video-origin stretches, `video.repair_frames` 0; the TFM measurements stay unset.
- Encode script: `ivtc_vpy_script(picture=…)`, chains `ivtc` (unchanged, byte-identical), `match` (PAL film: TFM PP=6,
  no decimation), `bob` (QTGMC double rate) and `interlaced`; their probe map is arithmetic.
- `video-trim`: chain, head probe and the vspipe rate check from the rates; `video.delta_s` and `video.duration_s`
  from the master and output rates; the DVD route refuses anything but NTSC film ("choose no DVD").
- No-DVD sound: duration model, AudioSkip and the exact sample budget from the rates (`summarize_timing(master_fps)`,
  `expected_skip(…, master_fps)`, `target_samples(frames, rates)`), and the QC DVD-free check likewise.
- Encode/remux: stream titles ("fields matched, original speed, 25p", "every field a frame, 59.94p"), BT.470BG color
  for PAL (x265, x264 and the container), interlaced output flagged top field first; the encode check expects the
  project's rate. QC: rate and label, single-black-frame timing, and the PAL raster read from the stack master.
- Program start (thumbnails per second), frame-fix preview clips, the frame-fix tab's moments and the delivery
  plan's size estimate use the rates.
- ruff's import order in install/wizard.py (the committed file did not pass `ruff check` here).

Tests: tests/unit/test_rates_and_pal.py (24): the rate table, unset = NTSC film, the system from a large JSON and
the older flag, mixed systems refused, the PAL Orc template (three lines), the IVTC script unchanged and the three
other chains, the 25 fps trim decision, sample budgets and skips, encode/remux titles and color, programme-start
seconds, the PAL cadence step (no TFM run), a PAL video-trim through the engine (25p script, exact delta), the DVD
route refused, the plan estimate. Full suite 1122 passed.

Owed on real material: a PAL capture through Orc (decoder name, raster, field order) and TFM on a PAL film disc.

## CP179 - video-native output: film, every field a frame, or interlaced (ADR 0016; owner, 2026-12-10)

Phase 2 step 3. Owner: video-native defaults to 59.94p (every field a frame), 29.97i the option.

- New stage `picture` (stages/picture.py; plan step "picture" after cadence, before video-trim) for a project that is
  not Star Trek and has no DVD. NTSC with the film pattern inside the Star Trek ranges: film, recorded without
  asking. Outside them it stops and asks, recommending every field a frame when the steady pattern covers under 50 %
  (`VIDEO_BELOW`), film otherwise. PAL: film without asking. The choice (`mode.picture`, with `chosen_utc`; an older
  job never puts back a newer choice) is written to reports/picture-choice.json, left untouched when unchanged, and
  is an input of video-trim (which requires it).
- `cadence-evidence`: a non-Trek no-DVD project outside the ranges is no longer held for the cadence review (the
  picture step asks); Star Trek is held as before.
- The non-IVTC pictures skip the video-origin stretches: stretch-preview has nothing to render, video-quality's
  cadence row says "no 3:2 pulldown removed (59.94p)", the app's stretch list is empty.
- App: Episode › Picture… (shown where the step applies) and the banner "How should the picture be delivered?" with
  the three choices and their rates, the recommended one first. Services: `picture_choice_view`,
  `write_picture_plan`. Step help, progress estimate, overview group.

Tests: tests/unit/test_picture_choice.py (9: recommendations, film and PAL recorded without asking, video waits then
keeps the choice and its file, older choices never win, the plan's step only off Star Trek without a DVD, the trim
waits, services, the cadence review held for Star Trek only); test_ui (the choice offered with rates, recommended
first, banner and dialog). test_programme_start and test_rates_and_pal set the picture where a non-Trek trim runs.
Full suite 1132 passed.

## CP180 - a film on several sides: the cut at each side change, and the join (ADR 0017; owner, 2026-12-10)

Phase 2 step 4. Owner: "order the sides; choose the cut at each side change from thumbnails; chapters per side";
skipping the thumbnails joins end to end and cuts only detected black or blank at the change.

- Identity: `EpisodeId.film_side` (`FILM:<CODE>-SIDE-<n>`, the code shortened to fit), `ProjectName.film(side=,
  sides=)`; `sources.identity` side/sides/programme; `final_stem` "<Title> (<Year>) - Side <n> - LD".
  `workspace/sides.py` (side_info, all_sides, which changes a side has).
- Naming window: Sides and This is side (from "side B"/"side 3" in the folder name when it says 2 or more).
- New stage `programme-end` (every side but the last): thumbnails of the last two minutes, end before the picked one,
  or `auto` / `all`; `video.programme_end` (new choice field) and its choice file, an input of video-trim (which
  requires it). `programme-start` takes `auto` on a later side.
- `video-trim`: `auto` start = first picture neither black nor blank after the lead-in; `auto` end = the start of
  the closing black/blank run (the whole side read at thumbnail size); a chosen end is the trim's tail cut.
  `tail_probe` scales with the picture's frames per master frame.
- New stage `side-join` on the last side; `pair-join` refactored into the shared `_Join` (N parts; the pair's
  messages, report and file names unchanged). Join action reads "Join the sides" for a last side.
- App: Episode › Side end…, the banners for the side end and a later side's start ("Cut black at the side change"),
  the programme-start window's extra button on a later side. Services: programme_end_needed/view,
  write_programme_end_plan, join_label. Step help, progress, overview.

Tests: tests/integration/test_sides.py (8: sides by name, the three sides' plans, black/blank at a change, the side
end's thumbnails and choice, a middle side trimmed at both changes, a three-side join with chapters (real FFmpeg),
refused before every side is approved, only the last side joins); the naming window's side fields. Pair join tests
pass unchanged. Full suite 1141 passed.

## CP181 - several episodes on one side: suggested starts, exact cuts, one file per episode (ADR 0018)

Phase 2 step 5. Owner (plan): "split one side into several deliverables at points the person marks", with the same
thumbnail picker.

- Naming: "Episodes on this side" on the series page; `ProjectName.series_episode(episodes=)`,
  `sources.identity.episodes`; `final_stem` "<Series> - S02E01-E03 - LD", `episode_stem` per episode.
- New stage `episode-splits` (stages/splits.py): black/blank runs of the whole side → suggestions (longest, spread;
  or nearest rough times), 120 thumbnails around each, waits; "accept" keeps them, "points" (master frames) records
  the person's; mapped to output frames by probing the encode's own chain (`ivtc_vpy_script(probe_indices=)`,
  `video-trim` report's new `script_args`). `video.splits` (new choice field) and its choice file, an encode input.
- Encode: a closed key frame at each episode start (`final_encode_args(keyframes=)`; forced-idr); the key frames
  join the encode's identity (an older encode without them is not reused).
- New stage `episode-split`: after approval, picture by stream copy at the key frames (refused if one is missing),
  sound cut at the exact sample and stored losslessly (lossy tracks remade from their lossless source,
  `split_audio_plan`), the same titles/languages/defaults, each file checked.
- App: Episode › Episodes on this side… (tabs per change, "Use the suggested points", "Use my picks", "Look near"),
  the banner's "Use the suggested points". Services: splits_needed/view, write_splits_plan.

Tests: tests/integration/test_episode_splits.py (8: names, plan, suggestions, picture → output frame, forced key
frames, lossy from lossless, the step through the engine with the IVTC probe, an approved side split into three
files with exact pictures and samples (real FFmpeg)); the naming window. Full suite 1150 passed.

## CP182 - letterbox crop (option) and the disc's own chapters (ADR 0016 addendum)

Phase 2 step 6 (plan items B4 and B6).

- `quality/geometry.py`: `letterbox()` (bars 4–30 % of the height, black on every sample, rounded down),
  `snap_letterbox_dar()` (nearest film ratio within 3 %), `lock_geometry(letterboxed=)`; `check_colour_tags(pal=)`
  (the episode report checked PAL files against SMPTE 170M: fixed).
- `video-quality`: the letterbox crop when `mode.letterbox_crop` (new setting) is on and there is no DVD; its choice
  file is an input. App: Episode › Crop the letterbox bars (checkable, not Star Trek, no DVD); services
  `letterbox_crop`, `set_letterbox_crop`.
- `media/vbi.py` (new): chapter codes, per-frame chapters from the JSON by pattern (memory-mapped), chapter starts
  (a number must hold 3 frames), frame-map expansion. New stage `disc-chapters` (after video-trim, not Star Trek,
  no DVD) → reports/disc-chapters.json; `remux` writes them (`chapters_at`, `remux_tracks_args(chapters=)`).
- `stages/frame_probe.py` (new): master → output frames through the encode's chain, shared by episode-splits and
  disc-chapters (-1 before the first delivered frame, None after the last).

Tests: tests/integration/test_letterbox_and_chapters.py (10). test_engine's helper-module list adds frame_probe.
Full suite 1160 passed (test_ui_cleanup's log-strip test failed once under -n 4 and passes alone and on rerun).

## CP183 - raw RF captures decoded inside fstk (ADR 0019)

Phase 3 step 1. Owner: decode inside fstk; the setup wizard method plus automatic install when needed; offer to
delete the RF files after a good decode.

- `install/lddecode.py` (new): pinned `vhs-decode==0.3.8.1` in its own venv in fstk's tools folder; `tools.lddecode`
  (profile), discovery and the setup wizard's offer (interactive only). `tools/lddecode.py` (new): the adapter
  (`--NTSC/--PAL`, threads, progress from "Frame n/total"), installing on first use; `ctx.tool("lddecode")`.
- `stages/rfdecode.py` (new): `rf-decode` (system from `mode.rf_system`, new choice field, or the file names; asks
  otherwise; each capture once, marker; TBC/JSON/system checks; space estimate). Intake plans start with it for an
  undecoded RF project (`intake_plan(rf_decode=)`, app and CLI).
- `workspace/episodes.py`: a folder of RF captures becomes a project (`_create_from_rf`; always named; decodes into
  `work/decoded`). Services: `rf_view`, `set_rf_system`, `delete_rf_captures` (only when decoded), `keep_rf_captures`.
  App: Episode › Video system…, Episode › Delete the RF captures…, the NTSC/PAL banner, the delete offer.
- `stages/efm.py`: a disc that is not Star Trek with no EFM on its captures passes efm-decode/efm-select ("no digital
  sound"); sound-tracks takes the analogue sound. (Also covers analogue-only decoded folders, which stopped there.)

Tests: tests/integration/test_rf_decode.py (9: the installer, names → system, the RF project and its intake plan, a
capture decoded once, NTSC/PAL asked, a JSON of the other system refused, deleting only when decoded, the adapter's
arguments and progress with a stand-in program, the EFM steps without EFM). Full suite 1169 passed. Checked in this
container: `vhs-decode 0.3.8.1` installs from PyPI into a venv and `ld-decode --help` runs.

## CP184 - Dolby Digital (AC-3) from NTSC raw RF (ADR 0019 addendum)

Phase 3 step 2, the last step of PLAN-ANY-LASERDISC.

- Tools: `sox`, `ldac3demodulate`, `ldac3decode` (optional; setup reports them and says where they come from; never
  installed unasked); providers: SoX install commands and guidance for the AC-3 tools.
- `rf-decode`: with `mode.rf_ac3` (new setting) the decode passes `--AC3` with the three tools first on PATH
  (`LdDecode.decode(ac3_tools=)`), refuses PAL, checks the `.ac3`, and records it in the marker (a decode without it
  counts as not decoded once AC-3 is on).
- New stage `ac3-sound` (plan step "ac3" after ld-audio, not Star Trek, no DVD, AC-3 on): 5.1 FLAC at 48 kHz with
  the LD sound's AudioSkip and the picture's exact sample count → `retimed_51`, `deliverable.mux_tracks` + "51",
  `audio.ac3` (new); a 2.0 AC-3 adds nothing. `audio_tracks` takes a "51" title; remux uses the AC-3's.
- App: Episode › Dolby Digital (AC-3) on this disc (checkable, RF projects that are not PAL); services `set_rf_ac3`.

Tests: test_rf_decode.py + 5 (tools missing then used, NTSC only, the plan, a 5.1 AC-3 cut to the picture and a
2.0 AC-3 skipped, both with real FFmpeg). Full suite 1174 passed.

## CP185 - "no DVD" now approves the LaserDisc-only route (Legion CP181 bundle, 2026-12-10)

DS9 S04E15 (single capture), run without a DVD on the Legion: stack-render passed (the first real-Orc single-capture
render: 82,723 frames, FFV1, no stacker), cadence passed, then the delivery stopped at video-trim: "no-DVD route
needs mode.no_dvd_proceed_approved", and the sound step behind it waited too, with nothing in the app to approve.

- Cause: v38's explicit approval field for the no-DVD route was required by video-trim and dvd-free-audio, but no
  choice in the app ever recorded it; only the DVD flag was set (Choose DVD → no DVD, CP177's Run without a DVD,
  Run to delivery's question, the picker's box, `episode dvd --none`). The tests set it by hand.
- `workspace/dvd.py`: the person's "no DVD" choice records the approval with it (`approve_no_dvd`); choosing a DVD
  later sets it false. Episodes marked before this are healed when their delivery is planned (app and CLI), so the
  blocked S04E15 job carries on from video-trim when run again.

Tests: test_dvd_choice (the approval recorded, not repeated, withdrawn by a DVD, healed on planning). Full suite
1175 passed.

## CP186 - the missing no-DVD approval is recorded whenever a job starts (Legion CP185 bundle, 2026-12-10)

The CP185 healing ran only when a delivery plan was written. On the Legion the owner used the progress panel's
"restart from video-trim", which re-runs the saved job without planning, so S04E15 blocked again with the same message.

- `workflow/engine.py`: as a job starts (after its state is read), `approve_no_dvd` records the approval when the
  episode is marked "no DVD" and the approval was never recorded; logged as `no-dvd-approval`. Every way of starting
  a job goes through it (queue, restart from a step, Continue, the CLI).
- `approve_no_dvd(chosen=)`: an approval explicitly recorded as false is left alone unless the person has just chosen
  "no DVD" again (test_dvd_free_audio's "requires the operator's no-DVD choice" still holds for an explicit false).

Tests: test_dvd_choice + 1 (a job started on an old-style "no DVD" episode records the approval and the trim is not
blocked by it). Full suite 1176 passed.

## CP187 — Star Trek without a DVD: when the start rule finds nothing, the person chooses (2026-12-10)

Legion, DS9 S04E15 without a DVD: video-trim blocked with "no-DVD program start: no fade-up from black between 30
and 90 s". There is no DVD opening pack for any S04 episode, and this LD has no fade-up in that window, so the Star
Trek route had no start and nothing to fall back on.

- `stages/trim.py`: the Star Trek no-DVD start (opening pack, then the fade-up rule) is now `automatic_start`. When it
  finds nothing, the trim's block says to choose the start (Episode › Program start…).
- `stages/programme_start.py`: `offers_choice` (any project without a DVD). For Star Trek the step tries
  `automatic_start` first and passes without making thumbnails when it finds the start; otherwise it makes the 120
  thumbnails and waits, with the rule's reason in the message. A choice recorded for a Star Trek episode wins over
  the rule (the trim reads the choice file when it exists). Not Star Trek is unchanged (`needs_choice`, always asks).
- `workflow/plans.py`: the delivery has programme-start for every no-DVD project. Services `programme_start_needed`
  uses `offers_choice`, so Episode › Program start… shows for Star Trek without a DVD; the letterbox crop offer
  keeps the old rule (new `letterbox_offered`).
- Looked ahead through the rest of the no-DVD delivery against S04E15's manifest (L1 EFM, pad 0, no
  deliverable.tracks): dvd-free-audio (endpoint residual +0.10 frames against ±2), stretch-preview (hybrid_plan is
  there), frame-fixes / video-quality (DVD use gated on an aligned DVD), audio-quality and remux (mux_tracks ["ld"]
  from dvd-free-audio), qc (absolute A/V skipped, DVD-free sync gate) and episode-report found no further DVD-only
  requirement.

Tests: test_programme_start + 2 (Star Trek passes on its own rule with no thumbnails; with no fade-up it asks, the
trim alone points to Program start…, and a chosen second starts the output there); the delivery-plan orders updated.
Full suite 1178 passed.

## CP188 — No empty "Where does the program start?" window (2026-12-10)

Legion, S04E15 after CP187: the owner restarted the old delivery job from video-trim. That job has no programme-start
step, so no thumbnails were ever made; the trim pointed to Episode › Program start…, which opened with nothing to
pick, and "Include everything" was the only way on. Owner: "If there's nothing to choose from the program start, just
progress the step; a user shouldn't have to review nothing."

- `ui/app.py` `_nothing_to_choose`: Episode › Program start… (and Side end…) with no thumbnails does not open the
  window. It writes the delivery plan with the step un-chosen and runs it: the step makes the thumbnails, or (Star
  Trek) finds the start by its own rule and passes with nothing asked. When the step then waits for a choice, the
  window opens by itself with the pictures.
- Services `write_programme_start_plan` / `write_programme_end_plan` take None for "no choice, run the step".
- The banner for a video-trim blocked by "Program start" (an older job) offers "Choose the start…" and "Include
  everything", as the programme-start banner does.

Tests: test_programme_start + 1. Full suite 1179 passed.

## CP189 — A start chosen without pictures can still be changed (2026-12-10)

Follow-on to CP188: S04E15's start was recorded as "Include everything" from the banner before any thumbnails existed.
With CP188 alone, Episode › Program start… would run the step, which kept the choice and still made no pictures, so
nothing opened.

- programme-start / programme-end: a plain run with a choice on record makes the thumbnails when they are missing,
  and passes with the choice kept.
- `ui/app.py`: when the step run from the menu passes with a choice on record and the pictures now exist, the window
  opens with them, so the choice can be changed. When Star Trek's own rule finds the start, nothing opens.

Tests: test_programme_start + 1. Full suite 1180 passed.

## CP190 — A choice made while the episode runs is no longer dropped; dark scenes are not missing pictures (2026-12-10)

**Legion, S04E15:** Program start… and the restart did "nothing". The menu wrote a new delivery plan, but S04E15's
delivery was already running, and the queue keeps the running item and returns it rather than adding a second
one. So the new plan (and with it the thumbnails) never ran; the log only said "already in the queue". The
restarted old job then trimmed from the "Include everything" choice recorded at 15:04 (master frame 0). The fade-up
rule did not find the start.

- `ui/app.py` `_supersede` (every review window's work goes through `run_from_window`): when the episode's queue
  item is waiting with another plan, it takes the new plan (`QueueStore.replace_plan`). When it is running, the
  person is asked to stop it. On yes it is canceled and, once it has stopped, removed and the new plan started;
  finished steps are carried over. On no, the banner says nothing was started.

**Mac, S03E03:** QC flagged frame 48826 as a picture missing from every capture; the owner says it is program
material, a dark scene.

- `qc/gates.split_dark_programme`: each single black frame's luma and its two neighbors' are read from the
  deliverable. A frame whose neighbors are within `DARK_SCENE_STEP` (12 codes of mean luma) is a dark program
  frame: noted in the gate's detail, not counted, no review interval. Black between ordinary pictures is still
  flagged. Grain was tried first and rejected: the encode rings a flat black frame cut in hard (std ≈ 5 codes).
  When the frames cannot be read, all stay flagged.

Tests: test_programme_start + 1 (a waiting item takes the plan; a running one is stopped with a yes and the plan
starts after); test_qc_stage + 2 (black in a dark scene passes; the neighbor rule). Full suite 1183 passed.

## CP191 — The choice really runs; a canceled scan never passes (2026-12-10)

Legion, S04E15 on CP190, two problems in one bundle.

**Program start… still did not run.** The queue held two deliveries for S04E15: the old job (running) and the
15:04 "Include everything" job (stopped earlier, then waiting behind it). CP190 stopped the running one and
removed it, but the new plan was then handed to `add_plan`, which found the other waiting delivery and returned
it. That one ran (Include everything again), and the new plan never did.

- `QueueStore.supersede(episode, plan, job)`: every waiting or stopped item of the same work for the episode
  leaves the queue and this plan takes their place (a running one must be stopped first). `_supersede` /
  `_after_stop` use it, so a review-window choice is what runs.
- `add_plan`, carrying a stopped job on (restart from a step): the episode's other stopped items of the same work
  leave the queue (`_drop_stopped`), so a second delivery does not come back after the restarted one. Their jobs
  stay on disk.

**video-quality passed on 1393 of 66178 frames.** The app was closed mid-scan. `iter_planes` ended quietly on
the cancel, the scan took the frames so far for the whole episode, and the step went on to "levels, geometry,
decisions" and passed.

- `tools/vapoursynth.iter_planes` raises WorkflowError("canceled by operator") on a cancel, instead of ending.
  encode's fidelity read re-raises it instead of retrying.
- `VideoQuality._scan_frames` checks the cancel and that the last frame read is the chain's last; otherwise
  ArtifactError, never a pass.

Tests: test_programme_start + 1 and the supersede test extended (a held second delivery); test_quality_stage + 1.
Full suite 1185 passed (test_lossless_segments_survive_an_interrupted_scan is the known -n 4 flake; it passes alone).

## CP192 — The Mac report's false alarms (2026-12-10)

From the Mac's S03E03 bundle (CP188):

- **Aspect FAIL:** `quality.geometry.check_colour_tags` compares the DAR within the same 1e-4 tolerance as the SAR.
  A DAR measured from the DVD (189857:145760) goes out through ffmpeg's `-aspect`, whose terms are at most 255,
  as 155:119, 8 ppm apart; the exact comparison failed every such episode. 4:3 against it still fails.
- **"300 left as captured":** that was the length of the example list. audio-quality now records `left_count`,
  `left_programme_material` (the detector's catches the prediction check says are program: a drum hit, a
  consonant), `left_long_gaps` and `left_other`, and keeps up to 300 examples, defects first. The report's
  "LD clicks/gaps" row gives the counts and flags only what is not program material. Reports from before CP192
  read as before, marked "examples only".
- **Loudness "LRA None, true peak None":** the report read `lra` / `true_peak_dbtp`; the audio report has
  `lra_lu` / `true_peak_dbfs` (both read now).
- **Share warnings:** `SharedTree.peers` says "could not list the other machines" once until the folder lists
  again (then "listed again"), not every two seconds (4,250 lines in two hours on the Mac).

Tests: test_quality_geometry + 1, test_quality_report + 1, test_audio_quality_stage (the counts), test_review_fixes
+ 1. Full suite 1188 passed.

## CP193 — Episode splits need closed GOPs (2026-12-11)

Another agent's report: `test_an_approved_side_becomes_one_file_per_episode` failed with FFmpeg 9.0.2. x265's
default open GOPs put a forced key frame's leading B-pictures after it in the file. The segment muxer counts
packets, so the key frame of output frame 48 was packet 47 and the cut made parts of 24 and 48 frames, not
24/24/24. `forced-idr=1` alone did not close it there. It did not reproduce with this container's FFmpeg 6.1 / x265
3.5; x264 with `open-gop=1` reproduces the same failure here (parts of 45 and 24, with decode errors).

- `media/encode.final_encode_args`: with episode-split key frames, `:open-gop=0` is appended last to
  `-x265-params` / `-x264-params`, so a person's extra settings cannot reopen it. B-frames stay on. Ordinary
  encodes are unchanged.
- `SPLIT_ENCODERS` (x265, x264, FFV1): SVT-AV1 through FFmpeg ignores `-force_key_frames` (checked here with
  SVT-AV1 1.7, with and without `force-key-frames=1`), so a split encode with it is refused with a clear message.
  FFV1 is intra-only.
- `stages/splits.EpisodeSplit`: before cutting, each split point must be packet n, a key frame, with exactly the
  pictures before it in time ahead of it in the file (`_not_closed`); otherwise it refuses ("encode the side
  again"). After cutting, the parts' packet counts must equal the episode lengths, and an extra part fails too.
  Nothing is published unless every part passes, as before.
- `-segment_times` was not used: the other agent found it gives uneven parts.

Tests: test_episode_splits + 2 (the encode arguments per encoder; an open-GOP side refused with no files written)
and the real-FFmpeg split test now checks each part's decoded frame count and that the source keeps B-frames.
With the GOP check switched off, the cut-count check alone also fails closed. Not run with FFmpeg 9.0.2 here
(this container has 6.1.1). Full suite 1190 passed.

## CP194 — A hand-off during the download takes what is downloaded (2026-12-11)

Owner: check that a hand-off during a download sends the files already downloaded, so the receiving machine carries
the download on. It did not. The hand-off lists captures from `sources.captures`, which capture-inventory writes
after the download, so an episode handed off mid-download listed no captures: nothing was sent, and the receiver
downloaded everything again from the Archive.

- `workspace/media_transfer.capture_files`: when the episode has no inventoried captures yet, the capture files in
  its download folder are listed (`capture:download:<name>`; TBC, JSON, EFM, analogue sound, RF, by suffix;
  not download-manifest.csv or hidden files). Part-downloaded files go too, at the size they have. The hand-off
  already refuses while the download runs on the sender ("stop it first"), so no file is being written while it
  is copied.
- The receiver already holds the episode's queued work until its media are here (`awaiting_media`). Then its
  archive-download resumes: a shorter file with a Range request from where it ends, a complete file checked by
  MD5 and not fetched again; every file's MD5 is checked at the end.

Test: test_shared_workspace + 1, end to end with the fake Archive server. PC-A has L1's JSON and EFM complete,
half its TBC, and nothing of P1. The hand-off lists and sends the three L1 files at their sizes, the Mac waits,
brings them, and its download asks for L1's TBC from the half-way byte, does not fetch the complete ones, fetches
P1 whole, and ends with every file identical. Without the fix the hand-off listed no captures. Full suite 1191 passed.

## CP195 — The DVD-free LD track keeps the disc's 44.1 kHz through audio-quality (2026-12-11)

Legion, S04E15 without a DVD: QC failed "DVD-free sync: delivered LD track has an unexpected format: flac 48000 Hz
2 ch". The DVD-free synced track is the disc's own 44.1 kHz (exact-ratio soxr). audio-quality decoded it at a fixed
48 kHz, so FFmpeg resampled it on the way in, and wrote the repaired file at 48 kHz. The remux then delivered that,
and the DVD-free gate, which requires the disc's rate, failed. With a DVD the synced LD track is 48 kHz already,
so this was only seen without one.

- `stages/audioquality`: the scan, the repair and the repaired file use the LD track's own sample rate (recorded as
  `ld.sample_rate` in the report). Event times use it too. The level windows are still read at 48 kHz: they are
  measurements only.

Test: test_audio_quality_stage + 1 (a 44.1 kHz track: the repaired file is 44.1 kHz FLAC, the same length, and only
the click and the short gap differ). It fails without the fix ("48000" for "44100").

For S04E15: restart the delivery from audio-quality (its inputs have not changed, so it would not run again by
itself); remux and QC follow.

## CP196 — ADR 0020: no color, brightness or saturation correction (2026-12-11)

Documentation only; no code changed. The owner asked whether to grade the LD picture to the DVDs (a DVD-grade
match, a borrowed season grade for episodes without a DVD, and a "standard video ranges" option). A measurement-only
study was run outside the code tree. Its scripts and data are in `W:\FSTK Shared\grade-study\`, and the write-ups are
in the claude.ai project: FINDING-LD-DVD-GRADE, FINDING-LD-HUE-LITERATURE and FINDING-LD-VIRS-PHASE.

What it found:
- fstk's NTSC decode (Orc ntsc3d, burst phase compensation on) is within 1–4° of the DVD in hue (S03E06, S03E08).
  The steady −7° of the older season 1–2 outputs came from the older workflows.
- The discs' line 19 VIRS reference is recorded 11–16° from the burst, the same on five players. Turning the decode
  by that amount made the match to the DVD worse.
- fstk's midtones match the DVD. The DVD is slightly darker in the blacks, a little brighter near white, and about
  20% more saturated.

Owner decision: drop all color, brightness and saturation correction. ADR 0020 records the decision. It also says
to keep the NTSC decoder settings, not to use VIRS as a hue correction, and that level differences against the DVD
are information, not defects.

Next: optionally re-run S01E20 (capture on `X:\DS9-S01E20-LaserDisc-Copies`, DVD on V:) through the current pipeline.
That would confirm on a season 1 disc that the older −10° hue came from the old workflow.

## CP197 — Opening packs saved from the app are listed in the index; 16 packs added (2026-12-11)

The owner's runs had saved opening packs for DS9 S02E16–S03E08 and VOY S01E01–S01E03 into
`src/fstk/data/dvd_openings/`, but none were in `index.json`. The 2026-12-02 fix (S02E06, S02E11, S02E14) updated
the index only when `export()` was called without `out`, which is what the command line does. The app's Save icon
passes the packaged path as `out`, so its packs were never listed.

- `media/opening_pack.export`: updates the index whenever the pack is written to its packaged path, whether or not
  `out` names it. A pack saved anywhere else is still not listed.
- Added 16 packs: DS9 S02E16, S02E17, S02E20, S02E22–S02E26, S03E01–S03E03, S03E05, S03E06, S03E08; VOY S01E01 and
  S01E03. All are distinct in their own DVD's first minutes (runner-up NCC 0.09–0.38).
- DS9 S03E01: the pack's title read "The Search, Part I-L1B" (a capture label); corrected to "The Search, Part I".
  The descriptors are unchanged.
- VOY S01E02 was not added. It was saved from the double-length Caretaker DVD, so it is the same as S01E01 (Part I's
  opening). Part II's LD does not start there, so the pack could never be found and would only cost a search.

Tests: test_opening_pack + 2 (the app's save path lists the pack, and a pack saved elsewhere does not; no packaged
pack is a copy of another). The index check now covers every series folder, not just DS9. The first test fails
without the fix.

## CP198 — Copies to download and stack, chosen from their sidecars (ADR 0021) (2026-12-11)

Owner request: choose how many copies of an episode to download and use. There is a global default (1–12, stock
default 5, with a tooltip carrying the measured table), and each episode can set its own number. Every sidecar is
downloaded first, and only the best copies after it. The number can be raised later, never lowered. With 1 copy, a
warning in the report is enough. The measurement behind this is FINDING-CAPTURE-COUNT (claude.ai project).

- `workspace/copies.py` (new): scores a `.tbc.json` (fields, median wSNR/bPSNR, dropouts), ranks the copies, chooses
  the best n while keeping copies already on disk, predicts the stack noise, writes the ranking report, and gives
  the episode report its row.
- `mode.copies` (registry): the episode's count, recorded when intake starts (`Services.record_copies_choice`).
  Unset on episodes that already have copies, which means every copy.
- `stages/intake.py`, archive-download:
  - with a count below the item's copies, every sidecar is fetched first, then the copies are ranked and only the
    chosen copies' TBC/EFM are fetched;
  - the space check is sized for the largest copies until the sidecars are in (`bound_bytes`);
  - writes `reports/copy-ranking.json`, and `sources.download.copies`.
- capture-inventory: a folder with more copies than the count records the best of them.
- `tools/archive_http.download_item`: the download manifest may gain rows (more copies of the same item); a changed or
  missing row is still refused. Rewritten atomically.
- Services: `copies_status`, `set_copies` (refuses a lower number once anything is downloaded), the app preference
  `copies_default`, and the queue forecast cut to the count.
- UI:
  - Settings › General: "Copies to download and stack".
  - Picker: a copies box beside "No DVD". For an episode already downloaded it starts at its count and offers only
    higher numbers.
  - Right-click › "Use more copies…" on the download and inventory steps: the episode's own predictions per count,
    then intake runs again.
  - Step help updated.
- Episode report: a "copies stacked" row (which copies, how they were chosen, predicted noise). One copy gets the
  warning.

Tests: test_copies (9), test_copies_app (12), test_intake_flow + 2:
- only the best 2 of 4 are downloaded, and raising to 3 adds the third without fetching any copy twice;
- a local folder with 3 copies uses the best 2.

Full suite: 1218 passed, 1 skipped. Two known flaky tests each failed once under `-n 2` and passed alone:
test_quality's lossless_segments and test_qc_stage's single-black-frame. Neither touches this change.

Still owed:
- the direct check, stacking 3, 4 and 5 of S03E06's captures on Windows or the Mac;
- whether Orc's EFM decode needs the TBC (if not, audio could again be chosen from every copy).

## CP199 — Use more copies… while the download runs (2026-12-11)

Legion, S01E03: set to 5 of 6 copies, download running. Right-click › Use more copies… was grayed out: it was
enabled only once the Download step had passed.

- The item is now enabled whenever the episode's Archive item has more copies than the episode uses or is set to
  use (`MainWindow._more_copies_possible`; `ProgressPanel.set_more_copies`). That includes while the download runs.
- When the intake is running, the new number is recorded, the running intake is stopped, and the intake starts
  again with it (`_after_stop`). Finished steps and every byte downloaded are kept: the download re-plans, the
  partial copies on disk are kept, and the next best is added.

Tests: test_copies_app + 2 (the menu follows the item, not the step's status; raising while running stops and
restarts). Full suite 1220 passed, 1 skipped.

## CP200 — A hand-off's "received" note goes straight to the sender (ADR 0022) (2026-12-12)

Legion debug bundle, CP199, 2026-12-12 07:43:
- S03E09 was handed to the Mac at 22:11, and the Mac had fetched every file directly by 22:44.
- The Legion never removed its 410 GB copy, so S01E03's delivery (stack-render: 39.1 GiB free on Z:, 38.7 + 5
  reserve needed) stayed blocked all night.
- Causes:
  - the Mac's first step, Download, was still running at 15:44 UTC, re-reading the 410 GB it had just been sent and
    checked;
  - the note that frees the sender's copy is written only after a step passes there, and only in the shared folder,
    which the Mac loses now and then (owner).

Changes:
- `workspace/direct`: `MediaServer` takes `POST /fstk/v1/received/<episode>` with the hand-off token.
  `Remote.send_receipt`. `Remote.reached` keeps the address that answered.
- `workspace/shared`:
  - `accept_receipt`: the sender checks the token, the target, the snapshot and the time, and keeps the note
    locally.
  - `received` reads the local copy first.
  - `remember_peer` (at adopt and bring): `direct-peer.json`.
  - `confirm_received`: direct first, shared folder as fallback, works from `direct-peer.json` when the share
    cannot be read. `handoff-receipt-sent.json` records when the note was given.
  - `SharedTree.unreachable(profile)`: paths only, nothing touched in the share.
- `Services.confirm_handoff_received` uses `unreachable` when the share is gone. The media server gets
  `receive=tree.accept_receipt`.
- App: a note not given is retried every 5 minutes (`RECEIPT_RETRY_S`). After a finished hand-off frees space,
  blocked-for-space queue items are measured again and started when they fit.
- `tools/archive_http.fetch`: a complete file recorded in `fstk-verified.json`, unchanged since, is
  "previously-verified" (not read again).

Tests: test_direct_transfer + 5, test_copies_app + 1. Full suite 1226 passed, 1 skipped; the known flaky
test_qc_stage single-black-frame test failed once under `-n 2` and passed alone.

Both machines need CP200. Then the Mac's S03E09 download step passes quickly, the note reaches the Legion directly,
and the Legion removes S03E09 and starts S01E03's delivery again.


## CP201 — local copy of the app; resumed downloads re-read only partial files; developer mode (2026-12-12)

Owner requests: confirm hand-offs as soon as the media are here; resumed downloads re-check only partial files; a
local-copy option in Settings › General; the Queue's Now column names "Don't restart"; saving Settings must not clear
the restart notice; Settings opens on General; a Developer mode setting that hides the DVD opening-pack Save icon.

- ADR 0023 (new): local copy. `tools/fstk_launch.py local-copy on|off|status` and `src/fstk/install/localcopy.py`.
  The app watches `FSTK_SOURCE_ROOT` for updates; restarts go through the launcher; an unreadable source is not an
  update. Settings › General › "App code".
- ADR 0022 amended: the receiver confirms once the media are here and checked (a bring with nothing missing included).
  `confirm_received` logs why no note is sent.
- Engine: an unexpected exception in a step is logged with its traceback (Flex S01E14 "internal error: OSError(22)").
- `archive_http.download_item` records every file it fetched or verified in `fstk-verified.json`, so a resumed
  download reads again only the file it stopped in.
- Banner: `kind="app"` for notices about the app itself (newer version, restart waiting, restart not yet possible).
  An episode's message may take the slot; the notice comes back when that clears. Closing it with ✕ keeps it away.
- Queue › Now: "(to keep going: Don't restart, at the top)" in place of "(Start anyway: keep going)".
- Settings opens on General. New app setting `developer_mode` (default off): Settings › General › "Contributing:
  Developer mode". Off hides the DVD probe opening-pack Save icon and the DVD window's pack hint.

Tests: test_install +4, test_copies_app +7, test_ui +2, test_direct_transfer +1, test_opening_pack_save updated.
Full suite 1239 passed, 1 skipped.

Both machines need CP201. On the Mac, turn on Settings › General › App code (or run `fstk_launch.py local-copy on`),
then start the app once through the launcher.


## CP202 — more behind Developer mode (2026-12-12)

Owner: apply the recommendations, except Lossless intermediate (it is what lets the downloaded rips be deleted to
free space, so it stays a user setting).

- Run › "Run a plan file… (advanced)" is shown only in Developer mode (`MainWindow.apply_developer_mode`, applied at
  start and after Settings is saved).
- Version text: `Build.label()` shows the checkpoint only ("CP202"); with Developer mode on (`fstk.build.SHOW_COMMIT`)
  it adds the commit. Used in the window title, About (the Commit line only in Developer mode), the update banner,
  the visible log and the other-machines version lines. Logs on file and debug bundles keep `text()`.
- Settings › Tools: the paths and Browse buttons are read-only unless Developer mode is ticked (live, in the same
  dialog). Check tools stays available.
- Not gated: Pause / Resume. Its tooltip, "Freeze or continue the running tools", read like a separate debugging
  control in CP201's review; it is the ordinary pause.

Tests: test_copies_app +1, test_ui +1, test_build updated. Full suite 1240 passed, 1 skipped; the known flaky
lossless-segments test failed once under `-n 2` and passed alone.


## CP203 — the master's field order is measured (ADR 0024); Settings save fix (2026-12-12)

Owner: build the field-order fix proposed after the DS9: Redefined comparison.

Found: Orc's masters are bottom field first (S01E03 tag `bb`, idet 0 TFF / 3,585 BFF; TFM c/n matches on S01E03
and S03E06). fstk set `_FieldBased=2` (top first) everywhere, from v38. Film frames were right; QTGMC repairs,
video-origin bobs, the film-plate test, the bob chain and the interlaced flag used the fields in the wrong order.

- New `media/fieldorder.py`: tag + idet (three 400-frame stretches), `decide` fails closed on disagreement or no
  answer. `video.field_order` declared in registry.py.
- `cadence-evidence` measures it first (NTSC and PAL), records it in the manifest and `cadence.json`, and uses it
  for the TFM log and field-difference test. `still_current`: a result without it is redone.
- `ivtc_vpy_script` / `_plain_vpy_script` / `tfm_log_script` / `field_diff_script` take `field_order` (required).
  znedi3 bob field 2 for bottom first. video-trim requires `video.field_order` and records it in `script_args`;
  frame probe, stretch previews and episode splits use it. Interlaced encode flag `tt`/`bb`, refused without it.
- Tests: the suite's stand-in masters are taken as bottom first (conftest; `real_field_order` marker measures for
  real). New test_fieldorder (6), test_cadence_stage +2, test_rates_and_pal updated.
- Fix (Mac CP200 report): the start-up drive check stored `volume_advice_seen` among the app settings undeclared,
  so every later Settings save failed with "unknown app setting(s)". Declared and validated; test_copies_app +1.

Full suite 1250 passed, 1 skipped; ruff clean.

Next: once the Legion runs CP203, S01E03's cadence and later steps run again; check its TFM matches are c/p, then
re-run the DS9: Redefined comparison (`W:\FSTK Shared\ivtc-compare\s01e03\NOTES.md`; the master-field mapping
question becomes: master top lines = second field for BFF).


## CP204 — The app's version number follows the log again (2026-12-12)

Owner: the version shown in the app stayed at CP200 after updating. The app reads its checkpoint from the newest
`## CPnnn` heading here; the CP201–CP203 entries were headed `## 2026-12-12 — CPnnn`, which the rule does not see.
Headings put back in the `## CPnnn — … (date)` form. New test: every heading that names a checkpoint starts with it,
so the version the app shows is the newest checkpoint in the log. Machines running CP201–CP203 report CP200 until
they take this one.


## CP205 — TFM's "u" is a match, not "unmatched" (2026-12-12)

Owner: count "u" and "b" alike as matches (deliberate change from v38's rule).

S01E03's cadence, rerun bottom field first under CP203: c 37,224 / p 45,722 / u 55 / n 2; repairs 2,818 -> 1,480
frames. It was held for "55 unmatched field(s)": v38 counted TFM's "u" (next frame, other parity) as unmatched. All
55 had mic 32-54 (repair limit 65); the top-field-first run had 42 equally clean "b" at the same places. v38 only
ran top field first, so it never saw a "u".

- `media/cadence.MATCH_CODES = pcnbu`: unmatched is now a code TFM does not write; `analyze_tfm_rows` and
  `cadence_map.repair_mask` agree on it. Combing (mic) and inserts decide repairs as before.
- `cadence.json` records `match_codes`; a result without it is out of date (`still_current`), so it runs again.
- Tests: test_cadence_map (u not repaired, unknown code repaired, +1 test), test_v38_cadence characterization
  changed and marked as a deliberate change, test_cadence_stage. Full suite 1252 passed, 1 skipped.

S01E03: its cadence step is waiting for review under the old rule. Episode › Restart from here on Film cadence (or
approving it) runs it again under CP205.


## CP206 — Chroma cleanup test kept for later episodes (2026-12-12)

Owner: keep the derainbow / chroma test so it can be run on future episodes before anything changes in the app.
No app code changed.

- `tools/chroma_test/` (outside the app): `cut_clips.py` (stretches of a stack master + aligned DVD windows),
  `measure.py` (candidates base / fstk static filter / Bifrost / MVTools chroma Degrain2 on fields / both; luma
  checked bit-identical; DVD color error, and DVD-free measures), `README.md` (when and how to run).
- S01E03 result (24 stretches): little rainbow (excess fine color detail even across flat and detailed areas:
  color noise); Bifrost changes almost nothing; MVTools cleanup lowers color noise by about a third and still-area
  flicker by 60%, with DVD color error slightly lower (moving areas too) and better colour/luma edge agreement
  in motion. fstk's cross_colour_ratio rises when flat-area noise falls: not a decision measure on its own.
- Next (owner): run it on two or three more episodes, one with obvious rainbows, to set the thresholds of a
  DVD-free rule; then decide on replacing the static-area chroma filter with the MVTools cleanup.

## CP207 - slow Archive downloads reconnect and resume (2026-12-12)

Archive downloads already resumed with HTTP Range after a connection error, but a response that continued delivering
bytes below 10 Mbps could stay connected indefinitely. The ArchiveClient now measures the time spent reading response
bytes per file (not hashing/writing time): after a 30-second startup grace, three consecutive 30-second windows below
10 Mbps trigger an intentional response close. The next request resumes from the exact current file size; the partial
file and in-memory MD5 are kept, so no large prefix is reread. The reset is separate from network-error RETRIES and
keeps the existing size and final MD5 checks.

Reconnects have a 5-minute cooldown. A complete speed window at or above 10 Mbps marks the reconnect effective and
clears the ineffective count. After three reconnects in a row fail to reach 10 Mbps, speed-triggered reconnects are
disabled for that file; the current stream continues and ordinary transport-error retries remain available. Warnings
record the measured Mbps, reconnect count and resume offset; recovery is logged at INFO.

Tests use an injected monotonic clock and controlled responses: persistent low speed resumes exact ranges, three
ineffective reconnects stop without losing bytes, a recovered connection resets the ineffective count, the cooldown
is respected, and a fast download is not interrupted. Tests: test_archive_http + 4; test_intake_flow unchanged.


## CP208 — The local-copy setting takes effect at the next restart; tool checks say why (2026-12-13)

Owner: two Mac bundles (CP207): S03E09 delivered with the field-order fixes; S03E10 stopped on a tool error.

- S03E09 (Mac): cadence measured bottom field first (tag bb, idet 1,188 / 0), c 36,276 / p 46,841 / u 43 / n 2,
  repairs 1.82%, passed without a hold; delivered, verdict REVIEW for reasons not tied to field order (levels vs
  DVD, dropouts left, subtitle shift 0.35 s, one single black frame at 56367).
- S03E10 (Mac): delivery refused before starting: `vspipe --version exits 1` at 16:11, though it ran at 16:09. At
  16:09:28 the share went stale (Errno 22). The local-copy setting had been on since 11:21, but the 13:30 restart
  started the app from the share again: `restart_command` went through the launcher only when already running from
  a copy. Now it also does when the setting is on (and falls back if the app folder cannot be read).
- `preflight.tool_problems` adds the tool's last output line to a failure ("exits 1: ..."); the cause of the
  vspipe failure was not recorded, so it is not proven to be the share (that is the only thing that changed).
- Tests: test_copies_app +1, test_preflight +1. Full suite 1258 passed, 1 skipped.

Mac: after taking CP208, the next restart (or a start through the launcher) runs from the local copy.


## CP209 - Program Start is a choice in Reviews (2026-12-13)

No-DVD delivery for DS9:S04E04 made the 120 Program Start thumbnails, then marked the step blocked because no
automatic fade-up was found. Reviews did not list it, so the existing chooser was only reachable through the episode
menu; the banner could name a downstream blocked step instead of the choice it was waiting for.

- `stages/programme_start.py`: when no automatic start exists, save the thumbnail index as optional evidence and
  finish as an `awaiting-review` choice. The review summary explains the missing fade-up and available choices.
  Automatic starts and recorded choices still pass without binary approval.
- `ui/app.py`: Reviews names the item Program start and offers `Choose start...`, opening the existing thumbnail
  chooser. Choosing a thumbnail or `Include everything` continues through the existing plan-writing and
  queue-supersede flow; it does not record APPROVED/REJECTED.
- `workflow/progress.py`: a blocked downstream branch is not headlined as a failure when all its unfinished
  dependencies trace to a waiting review. A separate failing branch remains visible.
- Tests: Program Start evidence/listing and queue outcome; the Reviews action and choice-only controls; downstream
  blocker headlines, including a merge with an independent blocked branch. Focused UI/stage tests: 118 passed.
  Full suite: 1225 passed, 33 failed, 4 skipped (one Windows-incompatible shell-stub test deselected); failures were
  in other areas, including platform/external-tool assumptions and two opening-pack consistency checks against the
  existing uncommitted pack/index edits. Those opening-pack files were not changed or staged.


## CP210 — Two false failures: stack pair counts with a late capture; A/V windows where the DVD match is wrong (2026-12-14)

Owner: Legion bundles (CP209): S01E06 stack-render failed, S01E05 QC failed.

- S01E06 stack-render: "Orc pair count(s) [6, 10, 10] differ from 5-capture all-pairs expectation 10". P1's alignment
  is +514 frames, so in Orc's first block (frames 1-500) it has no picture (sigma null) and Orc compared the 4 other
  captures (6 pairs). `tools/orc.py`: each block must compare every pair of the captures that have picture in it;
  a capture may be absent only before its alignment offset (`stack.alignment_map`, now passed to the check) or in
  the last 1,500 frames. A capture missing inside its stretch still fails. tests/unit/test_orc_block_pairs.py (4).
- S01E05 QC "absolute A/V": constant -40.5 ms, rms 40.1 ms, slope +30.9 ppm over 9 windows; 6 within +-7 ms. The
  DVD alignment was NEEDS-REVIEW (19 acts, lines of +9,837 / -23,092 ppm, 11 of 14 spot checks to look at) and was
  approved. At 108 s and 2637 s the picture match moved 1.4 and 3.9 frames while the DVD's sound lag equaled the
  neighboring window's within 2 ms. The gate's measured lag compares this file's sound with the DVD's sound (the
  LD audio is the source's, by hash); only the expected lag comes from the picture alignment, so this pattern is a
  reference fault. `qc/sync._reference_faults` leaves such windows out (sound lag within 15 ms of a good neighbor,
  expected moved > 20 ms), reports them as review moments, and judges the rest; the gate is WARN, not PASS, when
  any are left out. With S01E05's rows: 7 judged, rms within 40 ms. A real fault moves the sound lag and is still
  judged. Checked (and not the cause): which act line a window at a jump uses; the alignment's local scatter.
- Not an issue: 13 Dec 05:04 "the new copy would not start: No module named 'fstk'": the app's folder briefly held an
  unfinished version (unknown build); the app waited and restarted onto CP209 later, as designed.
- Tests: +4 (orc block pairs), +1 (A/V reference faults). Full suite 1266 passed, 1 skipped, 1 known UI timing flake
  under -n 2 (test_pause_button_drives_the_engine passes alone, before and after).

S01E05: run QC again. S01E06: run stack-render again.


## CP211 — The local copy refreshes past leftovers; no restart loop when it cannot (2026-12-14)

Owner: Mac bundle (CP208), "anything to learn?".

- Good: the Mac runs from its local copy since CP208; 04:05-04:58 on 13 Dec the share could not be read and the app
  rightly did not restart into it; S03E13 is at its A/V check.
- Restart loop, 13 Dec 18:39-20:04: the launcher's swap failed on an app.old it could not empty ("[Errno 66]
  Directory not empty"), which left app.new behind; every later refresh failed on it ("[Errno 17] File exists"). The
  copy stayed CP208, saw CP209 in the app folder, restarted through the launcher, and so on every 4 minutes (about
  20 restarts) until the share stalled at 20:08. `rmtree(ignore_errors=True)` had hidden why the folders stayed.
- `tools/fstk_launch.py`: leftovers are removed (read-only files made writable) or, when that fails, moved aside as
  `app.*-stale-<ns>` and tidied at a later start; a failed refresh is recorded in `local-copy-error.json` with the
  build it could not copy, and cleared by a good one.
- `ui/app.py`: no restart for a version the copy could not take; the banner says why once. A restart uses the app
  folder's own launcher when the folder can be read, so a launcher fix applies at the next restart (the copy's old
  launcher was the one that kept failing).
- Tests: test_install +2, test_ui +1, test_copies_app (restart_command); full suite 1270 passed, 1 skipped. The Mac still runs CP208's launcher: once,
  remove `~/Library/Application Support/FromStunToKill/app.new` (and app.old if present) or start the app from the
  share's FromStunToKill.command; after that CP211's own launcher does the refreshes.


## CP212 — DVD opening packs from recent runs (2026-12-14)

Owner: commit the packs the app saved on W:.

- Added DS9 S03E07 (Civil Defense, opening at DVD frame 65), S03E11 (Past Tense, Part I, 35), S03E12 (Past Tense,
  Part II, 31), with their index entries. Saved by the app, so the pack records the DVD file, not the disc name
  (index `disc` null).
- Not taken: the app's re-saves of S01E03 and S01E06. They agree with the packaged packs (opening frames 64 and 33)
  but replace the recorded disc name and DVD length with the file name; the packaged ones stay. The re-saves are kept
  on W: under FSTK Shared\opening-pack-resaves. VOY S01E02 stays out (owner, earlier).
- Opening-pack tests: 22 passed.


## CP213 — Downloads show bytes, speed and time left (2026-12-14)

Owner: build the ETA plan of 2026-12-12 with its recommendations (MB/s; transfers in the banner and Machines table;
a ~60 s window blended with the whole run). Part 1 of 3: the estimator and downloads.

- New `core/rate.py` `RateEstimator`: bytes with a phase (move / check / wait); only moving time and bytes moved in
  this run count (a resume does not count what was on disk); the rate blends the last 60 s with the whole run; a
  time left needs 10 s and 64 MB moved; "stalled" after 30 s without bytes; the shown figure changes at most every
  5 s and only by more than a tenth (or a minute). `about()`, `speed()`, `line()` for display.
- `StageContext.report(..., bytes_done, bytes_total, phase)`; the engine passes them in progress events.
- archive-download reports bytes for the download and the sidecars (against the plan's total until the copies are
  chosen) and, while reading files already on disk, the file's read progress as phase "check".
- `ProgressTracker`: a step reporting bytes gets a `RateEstimator` (its time left, also in the run's overall
  estimate) and, while checking, a separate one for reading; `transfer_line()`.
- Progress tab: "152.3 of 410.0 GiB · 46 MB/s — <file>" in What it is doing, "(stalled)" in Time, and the
  percentage with one decimal below 1% (`progress.percent`).
- Tests: test_rate (8), test_progress +2, test_intake_flow +1 (bytes on a real download path). Full suite 1280
  passed, 1 skipped; the known lossless-segments flake under -n 2 passes alone.


## CP214 — Hand-off transfers show speed and time left (2026-12-14)

Owner: ETA plan part 2 of 3, transfers.

- `move_media` (send to / bring from the shared folder) feeds a `RateEstimator`; "checking every byte" passes are
  phase `check` (they do not count toward the speed). Banner: "Bringing over S01E03's media: 152.3 of 410.0 GiB ·
  46 MB/s · about 1 h 30 min left (file)". The estimate counts from this run, so a resumed copy is not flattered.
- The Machines table's "receiving"/"sending" row shows the same speed, and its "until" is the banner's time left
  (the old elapsed-over-copied figure is gone), so the two never disagree.
- Direct hand-off: the sending machine's server measures the rate the peer pulls at; "Restart when idle" and the
  close warning show it ("sending master.mkv for another machine (… · 52 MB/s · about 40 min left)").
- `media_clock()` in app.py is the clock (replaced in tests).
- Tests: `test_ui` +1 (banner and Machines row agree), `test_direct_transfer` (the server's line).


## CP215 — Usual speeds: estimates for downloads and transfers not yet started (2026-12-14)

Owner: ETA plan part 3 of 3, history-based estimates.

- `timings.json` keeps, beside the stage durations, each route's recent speeds (`rates`: archive download, send
  into the shared folder, bring from it, direct over the network; the last 9 runs, the median is the usual speed).
  A run counts only with a basis (64 MiB and 10 s of moving). Durations and speeds re-read the file before
  writing, so a second window or the queue does not lose the other's figures.
- Recorded when a download step passes (`ProgressTracker`) and when a hand-off copy finishes (`move_media`; its
  route from how the files came: `transfer_route`). A copy read off a disk both machines reach is not recorded.
- The overall estimate of a run whose download has not started: the bytes it still needs (catalog download size
  less what the capture folder holds: `Services.download_left`, `bytes_hint`) at the usual speed, instead of the
  median duration of earlier downloads of other sizes. No usual speed yet: no estimate, as before.
- Picker: "Download size: 410.0 GiB · about 2 h 25 min at this machine's usual 50 MB/s" (or "no estimate yet").
- Queue tab: a waiting intake says "download: about … at this machine's usual …" (read at most once a minute).
- Each machine publishes its usual speeds with its status; the hand-off window has a "Moving the media would take"
  column: directly (the receiver's direct speed) and through the shared folder (this machine's send plus the
  receiver's bring), or "not measured yet".
- Tests: `test_progress` +2, `test_rate` +2, `test_machines` +1, `test_intake_flow` +1.


## CP216 — Orc's Dropout Correction on single captures and other discs; a setting for stacks (2026-12-14)

Owner: "Add Orc dropout correction on as default for single-capture episodes and other discs; make it a global
option to run on all captures." Found on S04E04 (one capture, FINDING-SINGLE-CAPTURE-S04E04): the single-capture
project is TBC source → frame map → video sink, so ld-decode's 2,211 RF dropouts in the picture were never corrected.

- `tools/orc_project.lossless_render_project(..., dropout_correct=)`: Orc's `dropout_correct` stage (stage id read
  from the installed plugin) between the node feeding the sink and the sink (single: frame map → correction → sink;
  stack: Stacker → correction → sink). `method: interpolate` (Orc's default, about half the error of line copy),
  `match_chroma_phase: true`, `highlight_corrections: false` written out. `has_dropout_correct()`.
- `stages/stack.dropout_correction_reason`: one capture, or a disc that is not Star Trek (series not DS9/VOY/TNG),
  or the app setting "every episode". `delivery_plan(..., dropouts_every_episode=)` puts `dropout_correct: true`
  (and why) in stack-render's params only when on, so finished stacked episodes keep their plans and masters.
- stack-render: a master rendered the other way is moved aside (`…without-dropout-correction.mkv` /
  `…with-…`; never deleted) and rendered again; records `stack.dropout_correction` ("interpolate (Orc)" / "off")
  and `dropout_correction` in stack-render.json. A master with no render project counts as rendered without.
- App setting `dropout_correction` ("auto" | "all"), Settings › General "Correct dropouts on stacked episodes too";
  the CLI's plan-delivery reads it from the profile.
- Tests: `test_stack_stages` +4.
- **Rerun owed:** S04E04 (and S04E15): a new delivery renders the master again with the correction (about 20-40 min,
  the old 37 GB master kept beside it) and every later step runs again.


## CP217 — Quality report: capture SNR, RF dropouts, and honest dropout/cross-colour/click figures (2026-12-14)

Owner: add capture SNR to the quality report; make the dropout, cross-color and click figures honest.

- `quality/sidecar.py`: per capture, from ld-decode's `.tbc.json`: white SNR and black PSNR (median, p10, p90) and
  RF dropouts (all, and in the picture: active samples and field lines, NTSC 20-259 / PAL 22-308 when the sidecar
  does not say). Kept in `reports/capture-sidecars.json`, read again only when a sidecar changes; kept when the
  download folder is freed. stack-render reads them while the captures are certainly there (CP216 commit);
  episode-report reads or reuses them.
- Episode report rows:
  - "capture signal-to-noise (ld-decode, VITS lines)": per copy; one copy: "this is the master's"; a stack: Orc's
    stack/best-single estimate in dB and the resulting white SNR.
  - "RF dropouts (ld-decode's flags)": one copy: PASS when Orc corrected them, FLAG when not; a stack: filled by
    the stack, and whether the pixels no copy had clean were corrected.
  - fstk's own detector is now "one-frame defects (fstk's detector, finished frames)", always a NOTE, worded for
    what it finds (dropouts, film dirt, sparkle, some motion). It no longer makes every episode REVIEW.
  - Cross-color: new `measure.cross_colour` gives the excess of color activity at luma detail over flat areas
    (codes), which does not move with color noise; the ratio is kept beside it with that caveat.
  - Clicks: "N sudden jumps found by the click detector (…drum hits and consonants included)"; defects left
    counted separately (FLAG only for those).
  - New "digital sound errors on the disc (EFM decode)": C2 uncorrectable, muted samples, missing sections of the
    capture in use (from efm-selection.json).
- S04E04's sidecar through the module: 36.3 dB white (35.3-37.3), 38.9 dB black, 3,157 RF dropouts, 2,211 in the
  picture, longest 84 samples (matches FINDING-SINGLE-CAPTURE-S04E04).
- Tests: `test_capture_sidecar` (2), `test_quality_report` +2 (one updated for the click wording),
  `test_quality_measure` +1, `test_episode_report_stage` +1. Full suite 1298 passed, 1 skipped.


## CP218 — Adding an episode removed from the list no longer starts the episode shown (2026-12-14)

Owner (Legion): "When I try to add S04E03, it tries to download S04E04 again." S04E03 had been removed from the list
on 12 Dec after its download failed (`removed-from-list.json`; project kept). The catalog's `local_status` still
called it a "workspace", so the picker "opened" it without bringing it back; the main list (which leaves removed
projects out) could not select it, and "Begin download" ran `run_intake` on the episode shown, S04E04.

- `catalog.index.local_status`: a removed project is state "removed" ("adding the episode brings it back"). The
  picker treats it like any entry to add: `create_from_catalog` brings the kept project back (existing behavior).
  Picker color and the "on this computer" filters know the state.
- `MainWindow.open_picker`: if the list cannot show the episode the picker chose, nothing is started and the person
  is told (never the episode that happened to be shown).
- Tests: `test_catalog_index` +1, `test_ui` +1. Full suite 1300 passed, 1 skipped (the lossless-segments flake
  passed alone).


## CP219 — Chroma cleanup test without a DVD (2026-12-14)

Owner: "build the no-DVD mode for the chroma test" (FINDING-SINGLE-CAPTURE-S04E04, lesson 3: single captures are
where a color cleanup should matter most, and S04E04/S04E15 have no DVD).

- `tools/chroma_test/cut_clips.py`: `cut_clips.py <master> <out>` cuts stretches spread over the master without its
  first and last 1,500 frames; ffmpeg's scdet/signalstats on the stretch itself move it on (by its own length, up
  to 8 times) when it holds a scene cut (score > 10) or is mostly black (luma < 24 in over half its frames). The
  DVD form is unchanged; one out folder is either with a DVD or without (refused otherwise). Resumable.
- `tools/chroma_test/measure.py`: clips without a DVD get the measures that need none (fine color detail in
  detailed and flat areas, still-area flicker, colour/luma edge agreement in motion, cross_colour ratio and the new
  excess); the still sheet leaves out the DVD column. `--summary <out>...`: per candidate the mean of each measure and
  its change from the master, and the master's detail/flat ratio; writes summary.json/.md. VapourSynth is needed only
  for measuring.
- Checked on real data: 3 stretches of S04E04's present master cut on the Legion in 10 s (one moved off a cut),
  measured here in 22 s. MVTools: fine color in flat areas -39%, still-area flicker -62%, edge agreement +8%;
  Bifrost changes nothing; master detail/flat 1.12 (color noise, not rainbow). S01E03's m03000 measured again in
  DVD mode gives its earlier figures (DVD color error 3.487 against 3.489).
- Tests: `test_chroma_test_tool` (3: cuts and black avoided on a synthetic master with real ffmpeg, the cutter's
  no-DVD run and resume, the summary).
- The real run waits for S04E04's re-render with dropout correction (CP216), and S04E15's if its master is still
  there.
- Also (owner, mid-turn: "Make sure we're logging plans and expected steps for other agents to stay in sync"): a
  living **Current plan** at the top of this file (HEAD, open items with who/state/next steps, owner's to-dos,
  done recently), replacing session 3's stale "Plan and progress" table as the work queue; AGENTS.md "Logging"
  rewritten: read the plan first, claim an item, take the next CP number from W: just before committing, update
  the plan in every checkpoint commit. Mirrored in the project doc `claude/CURRENT-PLAN.md`.


## CP220 — QC checks the deliverable's video against its encode (2026-12-14)

Legion bundle 2026-12-14 19:51 (CP219): S04E04's delivery after CP216 re-rendered the master with Orc's Dropout
Correction (first real run of the node: Orc accepted it, 82,093 frames, `stack-render.json` dropout_correction
applied, old master kept as `…without-dropout-correction.mkv`), ran every later step, and QC failed "video packet
hash": fdb85f3e… (the new deliverable, equal to its encode per remux-r2.json) != manifest a3740daa… — the hash the
first delivery's QC recorded in `qc.video_md5`. QC compared any later deliverable with the first one's picture.

- `stages/qc._hash_gates`: the video is compared with the remux's source, the encode (`padfixed_video`), when it is
  on disk ("(encode match)"); the recorded `qc.video_md5` only when the encode is gone (as the LD audio gate already
  did). QC still records the new hash when it passes.
- Test: `test_qc_stage` +1 (a stale recorded hash with the encode present passes; a deliverable that is not its
  encode fails "!= encode").
- Dropout correction on S04E04, as fstk's own detector saw it: 253,944 one-frame defects found (254,758 before),
  25,566 concealed (26,227); grain 2.56 and color noise 1.40 unchanged; cross-color excess 0.31 codes. Sidecar
  summary written by stack-render (`capture-sidecars.json`: 2,211 RF dropouts in the picture).
- Owner: restart the app and run S04E04's delivery again (only QC and the episode report are left).


## CP221 — Chroma cleanup test on S04E04 (one capture, no DVD) (2026-12-14)

Owner: "S04E04's new master is now ready for the chroma cleanup test. Proceed."

- 24 stretches of S04E04's dropout-corrected master cut on the Legion with CP219's no-DVD mode (3 moved off scene
  cuts), measured in the cloud workspace (VapourSynth R82 from pip; removed afterwards, see O2), pad 0.
- MVTools chroma Degrain: color noise in flat areas 1.79 → 1.07 (−40%), still-area flicker 1.69 → 0.68 (−60%),
  colour/luma edge agreement in motion +16%, cross-color excess −12%; Bifrost changes nothing; fstk's present filter
  −14% / −31% and raises the cross-color excess 20%. Detail/flat 1.16: color noise, no rainbow. Stills of three
  stretches (including the two where edge agreement fell by 0.003/0.006): no smear.
- Against S01E03 (stack, DVD): the single capture is ~40% noisier in color, the ranges do not overlap, and MVTools
  removes the same share on both; on S01E03 the DVD error in motion rose on 4 of 22 stretches by ≤ 0.02 codes, each
  with edge agreement rising: the planned edge-agreement guard does not predict it. Proposal in the project doc
  FINDING-CHROMA-CLEANUP-TEST (owner decision O3).
- `measure.py --summary`: a stretch whose DVD moment could not be measured (null) is left out (S01E03's results
  crashed it). Test: `test_chroma_test_tool` +1.
- Results on `W:\FSTK Shared\derainbow-test\S04E04-{results.json,summary.md,stills.png}`.


## CP222 — Chroma cleanup test on "Emissary" (S01E01/E02, one DVD) and S04E03 (2026-12-14)

Owner supplied S01E01/E02's stack masters, DVD alignments and cadence logs on X:, the shared DVD on
`V:\DS9S1D1\Deep Space 9 - S01E01-2 - Emissary.mkv` (DVD rips are being filed per disc on V:), and S04E03 (one
capture) in the Legion's working folder.

- `tools/chroma_test/cut_clips.py`: the alignment's fields are stripped (S01E01's probe wrote it with CRLF endings:
  "matched\r" never matched, so nothing would have been cut); the aligned part's edge is `EDGE`. A two-part episode
  sharing one DVD needs nothing more: each part's alignment is measured against the whole DVD (S01E02's offsets start
  at about +86,900). Test: `test_chroma_test_tool` +1.
- 24 stretches each, cut on the Legion (about 1 min per part with the DVD), measured here (pads 28 / 5 / 0).
  MVTools on every episode: color noise −39%, still-area flicker −54…−63%, edge agreement +9…+21%; Bifrost nothing;
  no measurable rainbow (master detail/flat 1.11–1.30, at or below each DVD's). S01E02's DVD error +0.08% overall,
  most of it from the scrolling end credits (one stretch +1%, invisible on the still sheet); S01E01 and S01E03 lower.
- The proposal (O3) is final; results and the S01E02 still sheet on `W:\FSTK Shared\derainbow-test\`.


## CP223 — MVTools chroma cleanup replaces the static-area filter, on for every episode (2026-12-15)

Owner: "Proceed" with FINDING-CHROMA-CLEANUP-TEST's proposal; and the app-saved S01E02 opening pack on W: "No
need, and delete it" (done: `DS9/S01E02.npz` deleted and `index.json` restored on W:; `VOY/S01E02.npz` stays
untracked as before).

- Placement measured first (`tools/chroma_test/placement.py`): the test had cleaned the master's fields before
  IVTC, but TFM and TDecimate decide with chroma, and TFM's `clip2` is ignored by the VapourSynth TIVTC build. The
  tool rebuilds the film frames from cleaned fields with TFM's recorded matches (`TFMMatch`/`TFMField`, checked
  bit-for-bit against TFM) and TDecimate's drops, and compares Degrain2 on the finished film frames. 72 stretches
  (S01E01, S01E02 with DVD, S04E03 without): after IVTC took more noise away on every stretch (S01E01 −44% vs
  −39%, S01E02 −45% vs −39%, S04E03 −44% vs −39%; flicker −58…−66% vs −55…−63%), DVD error unchanged (±0.0064
  codes). Results `W:\FSTK Shared\derainbow-test\*-placement.json`.
- `media/finish.py`: `CHROMA_CLEANUP` (MVTools Degrain2, blksize 16, overlap 8, truemotion, thsad 400, thsadc 300,
  two frames each way) on Cb/Cr of the finished frames, luma from the frames as they were; after dropout
  concealment, before the crop. `chroma_denoise=` → `chroma_cleanup=`. Nothing upstream changes.
- `stages/quality.py`: no trigger; `auto`/`on` clean, `off` leaves chroma (anything else is refused). The proof
  measures color noise (Cb/Cr std in luma-flat areas) and still-area flicker (`measure.still_flicker`) on the same
  quiet frames of the chain (cut to the finished raster) and the finished script: `chroma_decision.effect`, with
  `little_effect` under 10 %. `quality.chroma_denoise` = `mvtools-degrain2 thsadc 300` / `off`.
- Episode report: "chroma cleanup" row with noise and flicker before → after (NOTE when it took little); reports
  from before CP223 keep their old line.
- ADR 0025. Tests: `test_quality_stage` (2 changed), `test_quality_report` +1, `test_quality_measure` +1.
  Full suite 1307 passed, 1 skipped (the pause-button flake passed alone).
- Owed: the first real run (Degrain2 lines in a finishing script on Windows/Mac VapourSynth; MVTools is already
  needed by QTGMC).


## CP224 — Reviews and Progress agree on which run an episode is at; the local-copy setting says when it helps (2026-12-15)

Legion bundle CP222 07:43: S04E03's Progress tab showed "Delivery · 14 Dec 20:38 … Waiting for you: Program
start" while the banner and Reviews showed "Delivery A/V check is waiting for your review". The queue held two
deliveries for the episode, both "needs review": the first (04:38 UTC) stopped at Program start; choosing the
start in Reviews wrote a new delivery job (05:23), which ran to QC. The old item stayed in the queue, and
`Services.queue_item` gave the first attention item in queue order, the old one.

- `workflow/queue.py` `add_plan`: a new job of the same work (not "run") takes the place of the episode's items
  waiting for review (their jobs stay on disk; the new job carries their finished steps on). Failed and stopped
  items stay, so "Restart from here" on them still carries the same item on (CP-era tests unchanged).
- `ui/services.py` `queue_item`: within running / attention / waiting, the newest item speaks for the episode, so
  a queue saved before CP224 (as on the Legion now) shows the right run without being touched.
- Settings › General: "Run the app from a copy on this computer (only when the app folder is on a network share)";
  the tooltip says most people leave it off (owner: not expected to be used by most).
- Tests: `test_queue` +2, `test_copies_app` label/tooltip check updated. Full suite 1310 passed, 1 skipped (the
  QC single-black-frame flake passed alone).


## CP225 — the two parts of a linked pair share one crop and aspect, so they join without re-encoding (2026-12-15)

Flex bundle CP224 09:14: Emissary's pair-join was refused, "the two parts cannot be joined without re-encoding:
stream 0 (video) width: Part I 748, Part II 746". video-quality measures each part's crop on its own (S01E02:
left 16, top 4, right 6), so two parts of one story could lock different rasters, and the join is a stream copy.
Re-encoding at the join would be a second lossy generation; the fix is one geometry for both parts.

- `stages/quality.py` `pair_geometry`: for a part of a linked pair whose partner has `quality.crop` recorded, the
  crop is the wider of the two on every side (no part keeps a border the other cut). When that equals the
  partner's crop and the master raster matches, the part takes the partner's whole lock (crop, SAR, DAR), so the
  two match exactly; otherwise it locks the wider crop itself (with its own DVD-registered aspect) and notes that the
  partner needs its Video quality step run again, which then takes this part's lock. Report `geometry_pair`; a step
  note when the crop was widened. Anything that is not a pair is unchanged.
- `stages/pairjoin.py` `crop_mismatch`: before probing, parts of a pair with different `quality.crop` are refused
  with the crops and the part(s) whose Video quality to run again ("Restart from here"), and the crop that covers
  both.
- Emissary now: S01E02 is 16/4/6/0 (746 wide); S01E01's crop is not in the bundle (748 wide). Retrying the join
  names the part to redo; its Video quality → … → QC runs again (its encode changes), then the join.
- Tests: `tests/unit/test_pair_geometry.py` (3), `test_pair_join_stage` +1. Full suite 1314 passed, 1 skipped.


## CP226 — an optional 5.1 compatibility track (2026-12-15)

Owner: "add an option for a non-FLAC 5.1 compatibility audio track".

- `config/output.py`: audio settings `compat51` (off by default), `compat51_codec` (default AC-3, which plays on
  almost every player and receiver), `compat51_bitrate` (default 640 kb/s; the codec's 5.1 bitrates). Lossy codecs
  only; it needs `include_51` (it is made from the DVD 5.1), refused otherwise. Delivered last, non-default, titled
  "DVD 5.1 compatibility (AC-3 640 kb/s)"; only on episodes with a DVD. Saved settings without the keys take the
  defaults (off), so nothing changes for existing episodes.
- `stages/remux.py` encodes it from the retimed DVD 5.1 (the same lossless source as the 5.1 track); QC hashes it
  like the stereo compatibility track ("5.1 compatibility audio hash"); episode splits and the pair join make it
  again from the 5.1 track, as they do the stereo copy from the LD.
- Settings › Audio: "Compatibility 5.1 (made from the DVD 5.1)" box with its tick box, codec and bitrate; grayed
  while the DVD 5.1 track is not included.
- Tests: `test_output_settings` +1, `test_remux_stage` +1. Full suite 1316 passed, 1 skipped.


## CP227 — frames per second on every step that counts frames (2026-12-15)

Owner: "For all steps that measure frames, can we get a FPS measure? Currently some have it, some don't." Only
vspipe and FFmpeg's status line gave a speed (encode, TFM); Orc's frame maps and stacker, FFmpeg ``-progress``
decodes (stack-render's count, encode's verify, QC's decode), video-quality's scan, the film-plate test and
ld-decode gave a count only, and the descriptor and thumbnail decodes gave nothing.

- `core/framerate.py` `FrameRateMeter`, used by `StageContext.report` for every step: a message that counts frames
  ("frame N/M", "frame N of M", "frame N of about M") and gives no speed gets " · N fps", measured over the last
  15 s once 2 s have passed (one decimal under 100 fps). The words before the count, with their numbers masked,
  and the total name the pass: a new pass, total or a count going backwards starts afresh. Tool-reported speeds
  are kept as they are.
- `FFmpeg.gray_thumbnails(progress=…)`: FFmpeg's ``-progress`` lines on stderr beside the pictures (the pictures
  are unchanged; checked on a 3,000-frame FFV1). Counts now shown for dvd-alignment's master and DVD descriptor
  decodes, video-trim/programme-start's head and whole-side reads, and the episode-split side read
  (`alignment.thumbnail_progress`).
- Not counted: dvd-probe's frame count (ffprobe ``-count_frames`` reports nothing while it runs; changing the
  counter would change a measured value).
- Tests: `tests/unit/test_framerate.py` (4). Full suite 1320 passed, 1 skipped.


## CP228 — both parts of a linked pair download at the same time (2026-12-16)

Owner (Legion queue, The Way of the Warrior S04E01/E02): "The downloads for dual episodes should be allowed to
proceed at the same time". Part II's intake showed "Waiting for an earlier item" while Part I's downloaded: the queue
ran every item of a linked pair one after the other. The only dependency between the parts is in the delivery
(`dvd-alignment`: Part II starts on the DVD where Part I ends, `alignment.part_one_end`); download, checks, EFM
and the stack of each part are independent.

- `workflow/queue.py` `paired(item)`: only work after intake waits for the other part. `eligible`, `holder` and the
  dispatcher use it: two intakes of a pair run side by side (downloads are limited by disk space only, CP-era rule);
  a delivery still waits for its own intake, for Part I's items queued before it, and while a delivery of the pair
  runs. The group itself is unchanged (it still names the pair).
- Test `test_linked_pair` +1. Full suite 1321 passed, 1 skipped.


## CP229 — the top caption band is cut even when one frame lights row 0 (2026-12-16)

Mac bundle CP228 21:06, S04E06 "Rejoined": the delivered file kept a strip at the top: row 0 black, row 1 the line-21
closed-caption dashes, row 2 blanked, picture from row 3 (FINDING-LD-TOP-BAND). The report's `geometry_detail.top_rows`
was empty: `edge_band` stopped at row 0. Reproduced on 60 frames of the delivered file: row 0 is black in nearly
every frame but bright in one (its 99.5th percentile 117), so the "black" test (the brightest frame) failed; row 0
is then flat against row 2 in every frame, so its picture vote is "cannot tell" (−1 on both halves), and "cannot
tell" counted as picture: nothing trimmed.

- `quality/geometry.edge_band`: a row is black when it is in `BLACK_SHARE` (90 %) of the sample frames; a row that
  cannot be told on either half is recorded `unknown` and the search goes on (it never counts as picture). On the
  S04E06 frames: rows 0 unknown, 1 data, 2 black → 3 rows, rounded to 4. S02E08's shape is unchanged.
- Scan of the 44 delivered files in `X:\TV\Deep Space 9\DS9 LD to Upscale` (row 1 caption dashes in ≥ 60 % of 4
  frames): every season 4 file has the strip (S04E03, S04E04 -r2, S04E05, S04E06, S04E15 "no DVD test"); all
  S1–S3 files are clean. Those season 4 episodes need their Video quality step run again (plan O13).
- Test `test_quality_geometry` +1. Full suite 1321 passed, 1 skipped (the lossless-segments flake passed alone).


## CP230 — Acknowledgements in the About window (2026-12-16)

Owner: "add an 'Acknowledgements' section to the 'About' window in the app, below the matter that's already
included. Cite the individual projects we've leveraged for this and link their respective GitHub or corresponding
sites."

- `ui/about.py` (new): `ACKNOWLEDGEMENTS` (groups of name, link, what it does here) and `AboutDialog`, a scrollable
  window (`QTextBrowser`, links open in the browser) with the build text as before, a rule, then the list:
  LaserDisc decoding (Decode-Orc, ld-decode, vhs-decode); captures and reference (Internet Archive Section 31,
  DS9: Redefined); video processing (VapourSynth and the pinned plugin set: BestSource, TIVTC, MVTools,
  mvutensils, vs-jetpack/QTGMC, znedi3, EEDI3, zsmooth, resize2, akarin, vszip); encoding, audio and files (FFmpeg,
  x265, libsoxr, python-soxr, SoX, 7-Zip, curl); application (Python, python-build-standalone, PySide6, NumPy,
  OpenCV, Pillow, psutil, certifi). Links are each project's own repository or site (the plugin links as in
  `vendor/vapoursynth-plugins/LOCK.json`, checked against PyPI's project URLs).
- `ui/app.show_about` opens it instead of `QMessageBox.about` (the text above the list is unchanged).
- Tests `tests/unit/test_about.py` (3): every entry has a name, an https link and a reason; every package in
  pyproject's dependencies, media and gui extras and the external tools are listed (a new dependency without an
  entry fails); the window shows the build text, then the list, with working links. Full suite 1324 passed,
  1 skipped (the pause-button flake passed alone).
- Adding a dependency: add one line to `ACKNOWLEDGEMENTS`.


## CP231 — Help › About opens again (2026-12-16)

Flex, CP230: Help › About showed "ImportError: attempted relative import with no known parent package". CP230 opened
the new window with `from .about import AboutDialog` inside `ui/app.py`, but the app starts `ui/app.py` as the main
module, which has no parent package; every other import in that file is absolute. CP230's tests imported the
dialog through the package, so they did not see it.

- `ui/app.show_about`: `from fstk.ui.about import AboutDialog`.
- Test `test_about::test_the_main_window_module_has_no_relative_imports` reads `ui/app.py` and fails on any relative
  import (it fails on CP230's line). Unit suite passed.


## CP232 — Downloads no longer count their space twice; leftover temp files swept (2026-12-17)

Legion, S04E05 (2026-12-16): the 0.5 GiB EFM decode waited from 08:04 to 10:43 on "reserved by others 457.2 GiB"
while free space on the drive rose from 418 to 518 GiB. Two downloads had each reserved their whole size at the
start and kept it while writing, so every byte written was counted once in the lower free space and again in the
reservation. Owner: "fix the space double count, and add the temporary-file cleanup? — yes".

- `workspace/space.py`: a reservation can name the folder it writes into (`grows_in`). The row records that
  folder's size when reserved (`grows_from`); checks count only what is still to come,
  `max(0, reserved − (size now − grows_from))` (`still_to_come`). A folder that cannot be read counts the whole
  reservation (the old behavior); rows without a folder are unchanged. `folder_bytes` sums file sizes (no links).
- `SpaceNeed.grows_in`; intake's download need sets it to the download folder; the engine passes it to the ledger.
- `core/fsio.sweep_stale_temps`: removes the atomic-write temps `_temp_beside` names
  (`.<name>.<pid>.<12 hex>.tmp`) older than an hour; nothing else. `workspace/device.claim_folder` runs it on this
  machine's own device folder after writing the heartbeat, at most once an hour. `W:\FSTK Shared\devices` held
  about 200 (Mac 116, Legion 68, Flex 15): each machine clears its own on its next start; another machine's
  folder is never touched.
- Tests in `test_space.py` (4): a download's reservation shrinks as its folder fills, files already there do not
  count, never below zero, and a second job fits once the bytes are written; an unreadable folder keeps the whole
  reservation; the sweep removes only old temps of that pattern (a fresh one, `heartbeat.json`, `notes.tmp` stay;
  subfolders only when asked); claiming the device folder sweeps it. Full suite 1330 passed, 1 skipped.


## CP233 — README for the official repository (2026-12-17)

Owner: "The app branch is now the official and only branch in this GitHub project (which is also now officially
renamed FromStunToKill). Let's clean up the project's Readme accordingly." The README still described an
early-development rebuild whose production reference was the v38 tree, and most of it was v38 import commands.

- `README.md` rewritten for people who find the project on GitHub: what the app does (sources, stacking, audio,
  picture, delivery, checks, several computers), requirements, install and start (details stay in `INSTALL.md`),
  the four steps of using it, documentation map, development, the v38 import in two lines (`docs/v38-reference.md`),
  and acknowledgements pointing to Help › About / `ui/about.py`. Every relative link checked to exist.
- Not changed: `pyproject.toml` still says `license = "Proprietary"` and the repository has no LICENSE file; the
  README names no license until the owner picks one. The screenshots in `docs/screenshots/` (2026-11-21) predate the
  current window and are not linked.
- The push clone's `origin` now points at `https://github.com/ajfink/FromStunToKill`.


## CP234 — README screenshots; CI runs the tests again (2026-12-17)

Owner: "Go ahead and generate / take some screenshots of the app to include, and then push to GitHub", and, with a
screenshot of GitHub's "All checks have failed" (ci / test on macos-latest, ubuntu-latest, windows-latest):
"Something to note is this repeated error showing in GitHub".

- **CI.** 29 of the repository's last 30 workflow runs failed (the one success was Dependabot's graph update). Every
  test job stopped before running a test: `pytest-qt requires either PySide6, PyQt5 or PyQt6 installed`. The dev
  extra has carried pytest-qt since the baseline, and the workflow installed `.[dev]` without the `gui` extra.
  `.github/workflows/ci.yml` now installs `.[dev,gui]`, runs with `QT_QPA_PLATFORM=offscreen`, installs the Qt
  runtime libraries on Linux, allows 45 minutes, and uses `actions/checkout@v6` and `actions/setup-python@v6`
  (Node 24; the v4/v5 actions drew the Node 20 deprecation warning). Checked here in a clean Python 3.12 venv with
  `.[dev,gui]`: ruff clean, 1330 passed, 1 skipped. The Windows and macOS runners have never run the suite;
  their first results are owed (they may show platform-specific test failures).
- **Screenshots.** `docs/screenshots/` held five images from 2026-11-21 of a window that no longer looks like that;
  none was linked. Replaced with three rendered from the real windows (offscreen, Inter font) on copies of the
  owner's 2026-12-16 debug bundles (S04E05's finished delivery from the Legion, with its real step times; other
  episodes as they stood in those bundles; machine names neutral; the bundles carry no media, so the screenshot
  marks the finished file as present, as it is on the Legion): `progress.png` (Progress tab, all 15 steps done),
  `settings-video.png` (Settings → Video) and `about.png` (Acknowledgements). README shows them.


## CP235 — About window thank-you text; tests independent of the machine (2026-12-17)

**About.** Owner: change the line above the Acknowledgements to "FromStunToKill is built on the hard work work of
these projects and the people behind them. A special shoutout to the DS9 Redefined, Domesday project, and
Decode-Orc teams. Thank you all." `ui/about.acknowledgements_html` uses it, with the doubled "work" written once.

**CI, first run with the tests actually running (CP234, GitHub run 49993583839):** Linux 22 failed, 1307 passed;
Windows stopped at 90% with "There is not enough space on the disk"; macOS not finished when read. Fixed here:
- `test_space` (CP232) wrote 60 and 90 GiB files with `truncate`, which is sparse only on POSIX: on the Windows
  runner it filled the disk and every later test errored. The folder's size is now set through `folder_bytes`
  (monkeypatched); one 1000-byte file checks `folder_bytes` itself.
- `test_orc_project`: two tests read a real v38 Orc project that `.gitignore` (`*.orcprj`) keeps out of the
  repository; they are skipped when it is absent.
- `test_install`: discovery also searches fixed system folders (`/usr/bin/7z` …); the runner has 7-Zip and FFmpeg
  there, so five tests found them. An autouse fixture limits the fixed locations to the test's own folders.
  The package-manager test's fake install now installs the tool it names (it used to create 7-Zip for any install,
  which hid that FFmpeg was also offered).
- The workflow runs `python -m pytest`: run as the `pytest` program, the test process is named `pytest`, which the
  lock code (rightly) does not take for a FromStunToKill process, so 13 lock tests saw their own live lock as stale.
  In the app the process is python/pythonw or fstk; nothing to change there.

**Still failing on the Linux runner, not reproduced here (FFmpeg 6.1 here, 7.0.2 static on the runner):**
- `test_dvd_alignment_stage::test_ld_only_material_mid_programme_is_held_for_review`: the test's own ffmpeg
  command (testsrc2/cellauto/mandelbrot clip) fails on the runner; its stderr was not captured.
- `test_qc_stage::test_single_black_frame_warns_with_a_review_interval`: blackdetect finds no single black frame
  with FFmpeg 7.0.2. The owner's machines run newer FFmpeg builds than 6.1, so this may be a real QC difference:
  check QC's single-black-frame detection against FFmpeg 7/8 before trusting it there.
- `test_efm_stages::test_stopped_run_keeps_finished_decodes_and_resumes_with_the_rest`: the first progress message
  was "verifying sources" instead of "kept 1 finished decode(s)"; passes here.

**macOS runner (CP234's run; log from the owner):** 21 failed, 1214 passed, 96 skipped. Fixed here:
- FFmpeg was missing (setup-ffmpeg has no Apple Silicon build), so 12 cadence tests failed with "tool 'ffmpeg' is
  not configured" instead of skipping: the workflow installs it with Homebrew on macOS.
- `test_install`: Homebrew's 7-Zip in `/opt/homebrew/bin` was found through the folders a double-clicked launcher
  adds to PATH (`GUI_PATH`); the fixture also empties `GUI_PATH` (the test about that list uses the real one).
- `test_review_fixes::test_hint_never_raises`: on a Mac the hint always adds its Mac sentence; the test sets the
  platform to Linux.
Not fixed, not reproducible here: `test_install::test_setup_prefers_the_install_kit_and_runs_a_local_copy` took
FFmpeg from the machine instead of the install kit on macOS.
Windows results are owed after the next push (its CP234 run stopped on the full disk).


## CP236 — Time-left line, "captures", US English (2026-12-17)

Owner (screenshots of S01E09's Progress tab and the episode picker): the line under the headline said "time left:
not known yet (needs timings from earlier runs)" while Video trim's row showed "≈6m 58s left"; the copies tooltip
repeats itself, and "copies" should be "captures"; "All documentation and app text should be in US English
spellings, not UK English spellings."

- **Time left.** `ProgressTracker.without_timing()` lists the unfinished steps with no basis for an estimate (no
  rate of their own, no usual transfer speed, no earlier run of the stage on this machine). When the whole-run figure
  is unknown, the line now gives the running step's own estimate and names those steps:
  "Video trim: about 6m 58s left · whole run: not known yet (LD audio, Retime 5.1, Stretch previews … never timed on
  this machine)". The old sentence remains only when nothing at all can be estimated. Tests in `test_progress.py`.
- **Captures.** `copies.tooltip(note)` is the one text for the setting (Settings › General, the picker, Use more
  captures…), each point said once; the picker adds only "A new episode starts at the number in Settings ›
  General." Every visible "copy/copies" meaning a capture now says capture(s): picker choices ("6 captures"),
  "Captures to use", Settings label, the right-click "Use more captures…" and its window, log lines, step help, the
  episode report's "captures stacked" row and sidecar/EFM rows, the `mode.copies` description. Unchanged: the
  setting keys (`mode.copies`, `copies_default`), `copy-ranking.json`, and "copy" where it means a file copy or the
  local copy of the app. Test `test_copies::test_tooltip_says_captures_and_says_each_thing_once`.
- **US English.** Prose in `src/` and `tools/` (strings with spaces, docstrings, comments), the launchers' messages,
  README, INSTALL, AGENTS and every Markdown file under `docs/` (outside code spans and blocks): colour→color,
  centre→center, programme→program, grey→gray, behaviour, neighbour, honour, favour, labelled, cancelled→canceled,
  signalled, modelled, towards→toward, catalogue, licence, analyse, -ise→-ize, and a few hyphenated compounds
  (cross-color, color-matched, center-referenced, nearest-neighbor …). The status shown for a canceled step now
  reads "canceled". Not changed, because existing episodes, plans and reports use them: data keys and values
  (`cancelled` status, `video.programme_start`, `grain_ratio_vs_neighbour`), stage ids (`programme-start`,
  `programme-end`), schema and file names, Python identifiers, ADR file names (`0020-no-colour-correction.md`), and
  the opening packs' recorded `descriptor` text. "Dialogue" (speech) is US usage and stays. Tests whose expected
  text changed were updated the same way. AGENTS.md now states the rule.
- Full suite: 1331 passed, 1 skipped (the two known `-n 2` flakes passed alone).


## CP237 — UI plan batch A: plain names, no-episode state, grouped menu, review guidance (2026-12-17)

Owner: "Proceed with the recommendations; make sure to log the plan and progress through the plan in case I hand off
some of the work to another agent." Plan: `docs/UI-PLAN.md` (Current plan O14). Batch A = walkthrough items #2, #3,
#4, #5, #6, #9, #11, #17.

- **Step names (#3)** `ui/step_help.STEP_NAMES`: Combine captures, Find the film frames, Match LaserDisc to DVD, Set
  start, end and frame map, Sync LaserDisc stereo, Move DVD 5.1 and subtitles, Finish the picture, Build the file,
  Check the file … The tooltip shows the step id and "formerly “Stack render”" (`FORMER_NAMES`), so the log and older
  notes still match. `STAGES` / `STAGE_OF_GROUP` name the eight stages for batches C–E. Stored step ids unchanged.
- **Run (#4)**: the actions read "Download and prepare" (intake) and "Make the finished file" (delivery); their
  tooltips name the technical word. Banners and messages that said "press Run to delivery" use the new words.
- **No episode (#2)** `MainWindow.show_no_episode()` (first start, last episode removed): Run disabled with "Choose
  or add an episode first", every Episode-menu item but the two add items disabled, disc-specific ones hidden;
  `show_episode` enables them again before its own rules.
- **Episode menu (#17)** `_fill_episode_menu` (menu bar and right-click): add items, then Disc setup ▸, Reviews ▸,
  Free up space ▸, Other computers ▸, Join the two parts, Remove episode…. The two review windows read "Choose the
  digital sound…" and "Sync check and approval…".
- **Reviews (#5, #6, #9)**: `REVIEW_NAMES` are LaserDisc-to-DVD match, Film frames, Program start, Moved DVD 5.1,
  Sync check and approval (ids unchanged). Approve/Reject open "Approve <name>" / "Reject <name>" (was "Approved
  dvd-alignment") with what happens next and, on Approve, a suggested note (`APPROVE_NOTES`); an empty note is
  refused with the reason. `_next_steps` lists person-facing names in plan order without the approved step (Legion
  2026-12-16 banner: "continuing: audio-quality, dvd-alignment, encode and 9 more"); `continue_job(step=)`.
  "What to look for" now sits above the pictures as a numbered checklist (`visual.how_to_look_html`; the DVD
  alignment and cadence visuals write their `how_to_look` as steps, one per line); verdict tags show in sentence
  case (`visual.verdict_words`; reports keep their stored words).
- **Progress (#11)**: the icon column is named "Actions"; "machine time so far" → "work time so far … (the steps'
  own times added up)". The restart icon already had a full tooltip.
- Tests: `test_ui_cleanup` (no-episode state, menu groups, next-steps order and dialog text, checklist and
  verdict case), wording updated in `test_step_help`, `test_ui`, `test_review_windows`. Full suite: 1336 passed,
  1 skipped (the known `-n 2` flake passed alone).


## CP238 — UI plan batch B: the episode picker (2026-12-17)

Walkthrough items #7, #8, #21 (`docs/UI-PLAN.md`). `ui/picker.py`:

- Window "Add an episode". Buttons: **Add and start download** (default; "(2)" with two selected), **Add without
  downloading** (was Create workspace; tooltip says what it is for), **Go to episode** (was Open workspace), **Use my
  own captures…** beside the search box (was From local folder…), **Take over from another computer** (was Adopt
  from other device; shown only with a shared folder), **Change folder…** / **Use the default folder** (were
  Download to… / Download to default). "Two-part episode (joined into one file)" replaces "Special extended
  episode" (box, detail text, `catalog.index.PAIR_NOTE` and `PAIR_ONLY_REASON`, the pair error); with the box ticked
  the add button reads "Add the two parts". "Archive list from 18 Nov 2026 · 241 episodes available".
- Columns: Captures · Digital sound (was EFM) · Size (GiB) · On this computer (Not downloaded, In your list,
  Downloaded, Partly downloaded, Removed, Two-part, Lookup only; the stored state in the tooltip) · On other
  computers (working on it, handing it over, handed over, removed; hidden without a shared folder). Every header
  has a tooltip.
- Detail pane: captures (with how many carry digital sound), download size and time, captures to use, the DVD
  recorded (episodes already in the list only: searching the DVD folder per click would be slow on a share), on
  this computer, "Good to know" warnings in plain words (`plain_warning`: "Only 4 of the 6 captures include the
  digital sound; the best of those 4 is used."), other computers; Archive item, address, kind and the stored state
  under "More details". The shared-folder problem line shows only when a shared folder is set.
- Tests: `test_picker::test_picker_speaks_plainly`; wording in `test_picker`, `test_linked_pair`,
  `test_review_windows`. Full suite: 1337 passed, 1 skipped.


## CP239 — UI plan batch C: welcome panel, Help, missing tools (2026-12-17)

Walkthrough items #1, #10, #25 (`docs/UI-PLAN.md`).

- **`ui/guide.py`** (new) holds the help texts in one place: `STAGE_LINES` (one line per stage, with when it can
  stop for you), `GLOSSARY` (plain word, the technical word, meaning: the walkthrough's table), `how_it_works_html`,
  `glossary_html`, `shortcuts_html`, `GuideDialog`.
- **Welcome panel (#1)** `guide.WelcomePanel`, `MainWindow.welcome`: while the episode list is empty it replaces the
  tabs: "Turn LaserDisc captures into one finished video file", buttons *Find an episode in the Archive…*, *Add my
  own captures…*, *Check setup* (Settings › Tools; `open_settings(page=)` is new), and the eight stages with one line
  each. Selecting an episode brings the tabs back.
- **Help (#10)**: How it works (F1), Glossary, Keyboard shortcuts (from the window's own actions), Open the README
  (the app folder's README.md, else the GitHub page), above the log and bundle items.
- **Missing tools (#25)** `_check_required_tools`, 2.5 s after start: if FFmpeg, FFprobe, Decode-Orc or VapourSynth
  cannot be found (`guide.missing_tools`, profile lookups only, nothing started), the banner names them with a
  *Check setup* button (an app notice, kept until it is replaced).
- Test `test_ui_cleanup::test_a_first_start_shows_where_to_begin_and_help_explains_the_app`. Full suite: 1338
  passed, 1 skipped.


## CP240 — UI plan batch D: stages on screen (2026-12-17)

Walkthrough items #12, #14, #18 (`docs/UI-PLAN.md`).

- **Stage strip (#12)** `ui/stagestrip.StageStrip` under the episode title: Download › Combine › Line up ⚑ › Sound
  ⚑ › Picture › Encode › Check ⚑ › Done, each marked ✓ done, ▶ running, ● waiting for you, ✗ stopped, ◐ partly; the
  first stage not done in bold; ⚑ = may stop for a review (tooltip says when); tooltips from `guide.STAGE_LINES`.
  Filled from `Services.stage_cells` (the Overview's own rule: each step's newest result over every job), refreshed
  on step events of the shown episode. A click opens the Progress tab (`MainWindow.show_stage`).
- **Episode list (#14)** `Services.episode_status`: "Line up: step 2 of 3" (`_stage_progress`), "Picture · running
  42%" (`current_stage`), "needs you: Sync check and approval" (`step_help.REVIEW_NAMES`, now shared with the
  window), "Download and prepare failed" / "… stopped" (`RUN_WORDS`), "downloaded and prepared".
- **All episodes (#18)**: the Overview tab is "All episodes", its stage columns carry the stage names, "Computer"
  for "Machine"; its heading says double-click opens an episode. A separate no-selection home view is not built:
  the list always selects an episode when it has one.
- Progress "Step" column 210 px by default (longer names).
- Tests: `test_ui_cleanup::test_the_stage_strip_places_the_episode_in_the_whole_job`; queue wording in `test_ui`.
  Full suite: 1339 passed, 1 skipped.


## CP241 — UI plan batches E and F: Progress by stage, the sync check, earlier decisions (2026-12-17)

Walkthrough item #13 (`docs/UI-PLAN.md`). `ui/progress_panel.py`:

- A stage row (bold, spanning the table) before each run of steps of one stage, in plan order
  (`stage_layout`, groups from `workspace.overview.GROUPS`, names from `step_help.STAGE_OF_GROUP`). A stage the
  plan returns to later reads "(continued)" (the sound checks after the encode). Its text says ▾/▸, then "✓ done ·
  32m 18s", "running" or "2 of 5 done".
- A click on a stage row shows or hides its steps (`toggle_stage`); a stage whose steps are all done folds once
  by itself, and stays as the person leaves it after that. `scroll_to_stage` opens and scrolls to a stage (the
  stage strip's click, CP240).
- A finished-file run starts with one line per stage that the Download-and-prepare run did, from that run's saved
  state ("Combine · ✓ done · 4m 37s (Download and prepare, 16 Dec)"; `Services.earlier_stage_rows`, set as
  `ProgressPanel.earlier_source`), so one table runs from download to finished file. The download run's own steps
  are still in Run ▾.
- Rows are no longer step indexes: `row_of(step id)` / `step_at(row)` map both ways (stage rows are not steps: no
  menu, no message). Tests changed to look rows up by step id (`test_ui`, `test_ui_cleanup`, `test_step_help`,
  `test_copies_app`); new `test_progress_rows_sit_under_their_stages_and_finished_stages_fold`.

Batch F, walkthrough items #15, #16:

- **The delivery review window** (`ui/reviews.DeliveryReview`) is "Sync check and approval — <episode>" and reads
  as numbered parts: **1. Check sync** (required), with a counter under it (`sync_count`: "4 of 6 chunks marked in
  sync · 1 marked out of step"); tabs "1. Playback", "2. Worst moments (optional)", "3. Video-shot scenes
  (optional)", "Frame fixes (optional)"; **4. Decide:** before the three buttons, and a line under them saying what
  each ending does (`endings`). Approve's tooltip says why it is not available yet ("mark every chunk in sync
  first (4 of 6 done)" or the blockers). Reject's tooltip and the banner after a rejection say that nothing runs by
  itself and how to carry on.
- **Earlier decisions** (`MainWindow.review_history`, `Services.decision_history` over the episode's approval
  files): every decision, newest first, "16 Dec 22:41  LaserDisc-to-DVD match: approved by owner — Checked the
  flagged spots."; double-click reopens the sync-check window (delivery) or shows the full note. It replaces the
  "Also: …" links, which looked like tasks; those windows stay under Episode › Reviews.
- Tests: `test_review_windows` (counter, tabs, endings), `test_ui_cleanup` (earlier decisions). Full suite: 1341
  passed, 1 skipped.


## CP242 — UI plan batch G: Files and values, Settings, Queue (2026-12-17)

Walkthrough items #19, #20, #22 (`docs/UI-PLAN.md`).

- **Files and values (#19)** (was Details): shows the episode's locations by default (DVD, downloads, working and
  output folders, episode data); "Show all recorded values (advanced)" lists the rest as before, and "Show empty
  fields" appears with it. A search shows every match. Double-click a location to open its folder.
- **Settings (#20)**: "Your name" (was Operator name; recorded with your review decisions); "Advanced: Show
  developer tools (tool paths, plan files, encoder tune and options)" (was "Contributing: Developer mode"); captures
  to download and stack, dropout correction and "Finished picture: Save the finished picture once before encoding
  (about halves the video time; about 30 GB more per episode)" (was Lossless intermediate) moved from General to
  Processing; Video "Color detail: Full, as captured (4:2:2) / Standard (4:2:0, plays on more devices)"; the preset
  slider's ends read "faster" and "smaller file, same quality"; encoder tune and extra options show only with
  developer tools (`VideoPage.set_advanced`; the Result line states the tune either way); the window title says
  the scope ("Settings: DS9:S01E01 only"). The Output page stays: it explains the file names and what a later
  settings change re-runs.
- **Queue (#22)**: a line at the top says how the queue and the Run button relate; the empty hint uses the new run
  names. With no shared folder the Computers panel (was Machines) shows one line pointing to Settings › Folders ›
  Shared folder instead of an empty table (`MachinesView.set_single`).
- Tests: `test_copies_app::test_settings_speak_plainly_and_group_processing_choices`,
  `test_ui_cleanup::test_queue_explains_itself_and_one_computer_shows_no_machines_table`, the Details tests
  tick "Show all". Full suite: 1343 passed, 1 skipped.


## CP243 — UI plan batch H: plain first sentences, films by title; the plan is done (2026-12-17)

Walkthrough items #23, #24 (`docs/UI-PLAN.md`).

- **Tooltips (#23)**: every step's help starts with a sentence that needs no background; the technical words
  follow ("Combines all the captures, picture by picture, into one cleaner picture: the combined master file.
  Technically: Decode-Orc's stack, written losslessly (FFV1)…"). Rewritten: download, digital sound decode, line up
  and combine captures, RF decode, sound tracks, set start/end and frame map. A test fails if a first sentence
  names ADR, PAD, FFV1, IVTC, Orc, EFM, TBC or JSON. The film-frame step's notes on the Progress tab now use the
  plain wording the review already had (`cadence_issues_plain`: "6.4% of frames would be repaired (finished
  episodes: up to 6%)"); the report keeps the raw issues.
- **Films (#24)**: a film (`FILM:…`, ADR 0015) shows its title in the heading and the episode list, not its code
  (the code is in the tooltip); the remove item reads "Remove this title…" (`app._is_film`).
- README screenshots taken again (stage strip, folded stages, Color detail).
- **The UI plan is complete (CP237–CP243).** Follow-ups outside the walkthrough are at the end of
  `docs/UI-PLAN.md`. Full suite: 1344 passed, 1 skipped (the known QC black-frame flake passed alone).


## CP244 — Progress: one row per stage with the earlier run inside; All episodes sorted by show (2026-12-17)

Owner, looking at S01E08's finished-file run: the green lines for the Download-and-prepare run's stages repeated
the stages under them ("Combine", then "Combine (continued)"; "Sound" three times) and did not open like the
stage rows. A finished stage should simply turn green.

- **Progress tab**: one row per stage, always in stage order (Download, Combine, Line up, Sound, Picture, Encode,
  Check); a stage the plan comes back to (the sound checks after the encode) no longer gets a "(continued)" row.
  The steps the latest Download-and-prepare run did sit inside their stage, before this run's, as read-only rows
  (name, ✓ done, time, "in the Download and prepare, 15 Dec run"; no bar or actions, a tooltip says to pick that
  run in Run ▾ for its messages). The stage row's count and time include them, they fold with it, and a finished
  stage row is green. `Services.earlier_steps(plan)` (the earlier run's steps in its plan order) replaces
  `earlier_stage_rows`; `stage_layout(steps, earlier)`.
- **All episodes** sorts by show (alphabetically), season, episode by default, numbers as numbers (S03E9 before
  S03E10); the same episode on two computers by computer. A click on a heading still sorts by that column, and
  the choice is kept across refreshes (`overview._Row`, `natural_key`).
- Tests: the stage layout and folding test rewritten, `earlier_steps`, the default sort. Full suite: 1344 passed,
  1 skipped, the known pause-button flake (passes alone).


## CP245 — A restarted download re-reads only the file it stopped in (2026-12-17)

Owner asked to confirm that when the app restarts during a download, only the in-progress download is rechecked.

- **Mostly true already (CP-era 2026-12-12):** each file of the item is recorded in `fstk-verified.json` (size,
  modification time, MD5) the moment it is checked, so after a restart a finished capture is accepted without
  reading it; the file it stopped in has the bytes already on disk read once to continue its MD5, then resumes
  with a Range request.
- **Gap found and fixed:** the sidecars (`.tbc.json`), fetched first to rank the copies (ADR 0021), were not
  recorded by that first fetch. Those the item download had not yet reached were read in full again after a
  restart (and once more by the item download on a first run). `ArchiveDownload` now records each sidecar as soon
  as it is fetched.
- Tests: `test_archive_http::test_a_restart_mid_download_rechecks_only_the_file_it_stopped_in` (downloader) and
  `test_intake_flow::test_a_restarted_download_reads_again_only_the_file_it_stopped_in` (the whole step through
  the engine, with copies ranked; fails without the fix: a sidecar was read again). Full suite: 1348 passed,
  1 skipped.


## CP246 — Lock sharing violations no longer mask restart wind-down (2026-12-17)

The LenovoFlex CP236 bundle's S01E08 delivery had passed encode. The retimed 5.1 had one local mismatch at 3:03,
which was approved as "Close enough"; `audio-quality` had not started. The app was winding down for restart, so
unfinished stages were saved as interrupted. Queue status became failed only because Windows raised WinError 32
while `exclusive_lock` unlinked `.job.lock` during context cleanup, masking the engine's resumable result.

- `core/fsio.py`: lock removal retries only WinError 32 with short bounded backoff, both on release and stale-lock
  takeover. Other permission errors still fail immediately; a persistently held lock raises `LockReleaseError` and is
  not silently treated as free.
- `workflow/engine.py`: if lock cleanup still fails during a restart wind-down, and the saved state has no failed or
  blocked stage, return that state instead of converting it to a queue crash. The queue can report queued (or done); the
  next process reclaims the lock after the old PID exits. Outside that case, the lock error remains visible and fail-closed.
- Tests: transient and persistent WinError 32; a still-live owner cannot be bypassed; restart-wind-down returns a
  queued outcome, and a completed run remains done. Focused lock/engine/stale-lock tests: 9 passed. `compileall` and
  `git diff --check` passed. A broader Windows subset printed 118 passed, 1 skipped and 2 deselected but exited nonzero;
  `ruff` is not installed in the test environment. Real Flex verification remains open under O15.


## CP247 — Lost internet connection: said, waited out, and resumed after a restart (2026-12-17)

Flex debug bundle (CP244, 10:10): an ISP outage around 09:59 stopped three downloads (S01E10, S01E11, S01E13).
What the bundle shows:

- **Nothing said the connection was lost.** The last progress line stayed up; the list read "running 42%". The
  downloader retried silently: no log line per try, no message; a blocked read waits up to its 90 s timeout
  first. Only the Progress tab's Time column could show "(stalled)".
- **Each failed try re-read the whole partial file** (25–75 GB) to rebuild its MD5, with no check for a stop,
  although every byte written had already been hashed. After 8 tries (pauses 2–16 s) the step would fail with a
  raw `urlopen error [Errno 11001] getaddrinfo failed`.
- **The restart at 10:00:31 (to take CP244) left them stopped.** The closing window waits 5 s for downloads; the
  three were stuck in a read or a re-hash and ended 13 s, 1.5 min and 2 min later, as "stopped; Retry continues
  where it stopped", after the queue's shutdown had already put stopped items back in the queue. The new window
  took over the queue at 10:02:46 and found nothing waiting; the downloads sat until the owner pressed Run at
  10:09.

Changes:
- `archive_http.fetch`: a lost connection is retried with doubling pauses (at most 60 s) for as long as bytes
  arrived within 30 min (`OUTAGE_PATIENCE_S`), at least 8 tries; each try is logged and said through `notice` in
  plain words (`connection_problem`: "the internet seems to be down (archive.org's name could not be looked up)",
  "archive.org stopped answering", "the connection … was dropped", "HTTP 503" …), "connection back" is logged when
  bytes arrive. Pauses end at once on a stop; the partial file is re-read only if its size differs from what was
  hashed. Giving up says "No connection to archive.org for 30 min (…). … the N GiB already here are kept; Retry
  continues from there". The metadata read says the same when offline.
- The download step reports the notice as its message (phase "wait"), so the Progress tab, the queue and the
  episode list show it; the list reads "Download · no internet connection, trying again" (warn tone).
- Queue: an item that stops while the queue is shutting down goes back to waiting ("resumes where it stopped"),
  so the next window carries it on.
- Tests: plain retry notices without re-reading, giving up after the patience, a stop during a pause, the plain
  wording, the late-stopping item resuming, the episode list. Full suite on top of OpenCode's CP246: 1358 passed,
  1 skipped.


## CP248 — Queue step events refresh the selected episode stage strip (2026-12-17)

The screenshot showed the Progress panel and episode list reporting an active download while the selected episode's
stage strip still said "Download ? not started." `show_episode` built the strip from saved job state, and window-run
`on_event` refreshed it as steps started; queue-run `_queue_event` refreshed Progress and reviews but not the strip.

- `ui/app.py`: after a queue step event for the selected episode, schedule a stage-strip refresh from saved job state.
  The selected-episode check prevents a late event for another episode from repainting the current strip.
- `test_ui_cleanup.py`: create a saved intake state, select the episode while Download is pending, then deliver a queue
  `step-start` event and assert the strip changes to running.
- Tests: the new UI regression and existing stage-strip test pass individually. `test_ui_cleanup.py` reports 33
  passed, but the Windows process exits with status `-1073740791`; the same exit occurs with the new test deselected
  (32 passed), so it is not caused by this regression. `compileall` and `git diff --check` pass. Ruff is unavailable.
  Owner: update a machine and verify the strip through a real queue download (O16).


## CP249 — Flex confirms the queue stage strip; publish CP248 (2026-12-17)

Owner confirmed the stage-strip fix works on Flex. O16 is complete. At the owner's explicit request, publish CP248
and this confirmation to the official `fromstuntokill-app` branch on GitHub; no app code changed in this checkpoint.


## CP250 — Retire superseded legacy guidance and neutralize current wording (2026-12-17)

- Archived the original refactor plan, the superseded Windows runbook, and the historical patch package. Added explicit warnings not to use the old run instructions or apply the patch; updated the related findings links.
- Retired the generated port inventory and its generator. Removed the obsolete Windows setup scripts and the checked-in shortcut that pointed to the retired launcher. Kept the current launchers, data importers, characterization fixtures, and read-only shared-workspace guard.
- Updated current contributor, install, CLI, profile-error, approval, stage-help, and README wording. Removed retired RIFE setup instructions. Kept calibration provenance in developer-facing records and comments.
- Preserved byte-exact line endings for the archived patch material. The unrelated opening-pack index edit and two untracked packs were left unstaged and untouched.
- Validation: 90 focused tests passed, 1 platform-specific profile test deselected; `compileall`, CLI help checks, and `git diff --cached --check --find-renames` passed. Full suite attempt: 1,163 passed, 33 failed, 160 errors, 4 skipped, 14 subtests passed; this Windows runtime lacks `pytest-qt` (`qtbot`), and the run also hit Windows-path/process and opening-pack fixture mismatches. Ruff is unavailable in the runtime environment (`No module named ruff`).
- GitHub remains at CP249; do not publish without the owner's request.


## CP251 — Review of CP248–CP250; lint made clean again (2026-12-17)

Owner asked Claude to validate OpenCode's V38 cleanup (CP250), check the commit and push if it looked good.

- **CP250 reviewed**: 39 files. Source changes are wording only (CLI help and messages say "legacy" and use
  `PROFILE`/`MANIFEST` metavars; the argument names, the `origin: "v38"` tag in stored approvals and manifests, and
  the importers are unchanged, so imports behave as before). Moves: `REFACTOR-PLAN.md`, `WINDOWS-RUN.md` and the
  v38 patch record went to `docs/archive/` at 100% similarity (the patch file is byte-identical; `.gitattributes`
  covers the new path). Deleted: `docs/v38-inventory.md`, `tools/v38_inventory.py`, `tools/windows/setup-fstk.ps1`,
  `FromStunToKill.cmd/.lnk`, `make_profile.py`. A search found no remaining reference to a deleted or moved file
  outside the archive and the DEVLOG's history; `tools/windows/make-shortcut.ps1` (still used) is kept. The RIFE
  lines dropped from INSTALL.md and README.md match the code (the tool is retired, ADR 0004).
- **Fixed here**: CP248's new test shadowed the `services` fixture (F811) and had unsorted imports (I001), which
  fails the `ruff check src tests tools` step of GitHub's CI; `core/errors.py`'s docstring had a line indented by
  CP250's edit.
- Full suite: 1359 passed, 1 skipped. **GitHub CI is still red for reasons that predate this**: Ubuntu 3 failures
  (tests that depend on the FFmpeg version), macOS 2, Windows 38 (tests that assume Linux paths or tools the runner
  lacks). Not touched here.


## CP252 — Windows CI Group 1: fake tools and subprocess test portability (2026-12-17)

- Added `tests/fake_tools.py`: executable Python-backed stand-ins use POSIX shebangs or Windows `.cmd` wrappers; existence-only tools use the real test interpreter. Updated the install, VapourSynth, preflight, and ld-decode tests to use them.
- Cadence, picture-choice, and PAL tests inject ffmpeg/ffprobe stand-ins, so these unit tests do not depend on runner tools. The EFM resume test now runs serially to make its cancellation scenario deterministic and checks the resume event after source-verification progress. This extra CP251 failure was shared with Ubuntu; no app behavior changed.
- Validation in a clean Windows CI-like worktree with external media tools hidden: Ruff passed; full suite 1,246 passed, 15 failed, 99 skipped, 14 subtests passed. The remaining failures are in Groups 2-4 and are listed in the active O18 work item; the suite is not green yet. The user opening-pack edits were excluded from this clean worktree.
- GitHub remains at CP251; do not publish without the owner's request.


## CP253 — Windows CI Group 2: paths and POSIX-only tests (2026-12-17)

- Made discovery tests split and join PATH with `os.pathsep` and compare normalized `Path` entries. Package-manager command assertions normalize executable suffix casing. The Flatpak executable-bit assertion is isolated to POSIX with a reason; the wrapper content test still runs on Windows.
- The macOS profile conversion test now checks the platform-neutral converted data instead of instantiating a foreign-OS `Path` on Windows. The stale-lock test uses `socket.gethostname()`; the application does not call `os.uname()`.
- No application behavior changed.
- Validation: 80 focused tests passed, 1 POSIX executable-bit test skipped. In a clean Windows CI-like worktree with external media tools hidden, Ruff passed and the full suite reported 1,251 passed, 10 failed, 100 skipped, 14 subtests passed. The remaining 10 failures are the Group 3 path/JSON tests and Group 4 artifact/privacy/process tests.
- GitHub remains at CP251; do not publish without the owner's request.


## CP254 — Windows CI Group 3: shared paths and JSON comparisons (2026-12-17)

- The simulated shared-workspace profiles now use the host's native path semantics, build expected mount paths with `Path`, and read JSON as UTF-8. The picker test parses the manifest and checks `sources.downloads_base` rather than searching serialized JSON for unescaped backslashes.
- No application behavior changed.
- Validation: all 6 focused Group 3 tests passed. Ruff passed. The clean Windows CI-like full suite reported 1,257 passed, 4 failed, 100 skipped, 14 subtests passed. The remaining failures are the four Group 4 project/hash, privacy, process-tree, and single-capture checks.
- GitHub remains at CP251; do not publish without the owner's request.


## CP255 — Windows CI Group 4: artifact, privacy, and process-tree checks (2026-12-17)

- Kept the v38 project hash test's fixture paths POSIX-stable and made the single-capture assertion compare the path in the host's native spelling. Fixed the timeout test's nested child-script quoting so it runs on Windows.
- Fixed two confirmed Windows behavior bugs: diagnostics redaction now recognizes JSON-escaped paths, Windows case variants, and a home-folder 8.3 alias; process timeout/cancel now captures and stops Windows descendants before the root exits on CTRL_BREAK.
- Validation in a clean Windows CI-like worktree with external media tools hidden: Ruff passed; full suite 1,262 passed, 100 skipped, 14 subtests passed. The six focused Group 4 tests passed.
- All four groups are complete. No GitHub push; GitHub remains at CP251. Existing opening-pack changes in the owner worktree were not staged or modified by this checkpoint.


## CP256 — Ubuntu CI: normalize the DVD-alignment test clip (2026-12-17)

- Claimed O19. Test-only change: normalize the concatenated MPEG-2 fixture to 30000/1001 fps, square pixels, and yuv420p; explicitly set the output rate/pixel format and assert the resulting file still decodes to 1,650 frames (600 + 450 + 600).
- This avoids FFmpeg 7.0.2 interpreting the concat's inherited time base as 1,000,000 fps; the application is unchanged.
- Validation: the targeted test passed on Windows FFmpeg 7.0.2 and 7.1. A clean Linux container with Python 3.12 and FFmpeg 7.0.2 passed Ruff and the full suite: 1,358 passed, 4 skipped, 14 subtests passed. The pending CP257 QC-fixture change was also present in that full-suite validation.
- No push: W: is at CP256; backup Z: remains at CP255 and GitHub at CP251.


## CP257 — Ubuntu CI: preserve the injected black frame in the QC fixture (2026-12-17)

- Test-only change: when the QC test deliberately injects a single black frame, encode that fixture at x265 CRF 24. At the previous default CRF 28, compression against the noisy neighboring frames raised enough pixels above blackdetect's threshold that the injected black frame disappeared; ordinary fixtures retain the default quality.
- No application behavior changed.
- Validation in a clean Linux container with Python 3.12 and FFmpeg 7.0.2: Ruff passed; full suite 1,358 passed, 4 skipped, 14 subtests passed. The two Ubuntu failures reported for ec3a1b4 now pass; the full run includes the CP256 DVD fixture fix.
- O19 complete. No push: W: is at CP257; backup Z: remains at CP255 and GitHub at CP251. O20 is claimed separately for the macOS color-tag fixture failure.


## CP258 — macOS CI: set color metadata on the episode-report fixture (2026-12-17)

- Test-only change: the synthetic episode-report clip now explicitly converts to yuv420p and sets limited-range SMPTE 170M frame color properties before H.264 encoding. Newer FFmpeg builds had omitted `color_primaries` and `color_transfer` from the generated file, correctly changing the report's verdict to FAIL instead of the test's intended REVIEW.
- No application behavior changed.
- Validation: the focused test passed with FFmpeg 7.0.2 and 9. In a clean Linux container with Python 3.12 and FFmpeg 7.0.2, Ruff passed and the full suite reported 1,358 passed, 4 skipped, 14 subtests passed.
- O20 complete. No push: W: is at CP258; backup Z: remains at CP255 and GitHub at CP251.


## CP259 — Windows CI: keep x265 two-pass stats local and reuse-test state UTF-8 (2026-12-17)

- Windows x265 parses `-x265-params` as a colon-delimited string, so an absolute `C:\...` stats path is misparsed. The two-pass stage now uses a relative stats basename and sets the encode pipeline's working directory to the temporary output folder. `VapourSynth.encode` accepts that working directory; the integration test exercises both passes.
- The failed-encode reuse test now reads and writes its JSON state as UTF-8; Windows' default text encoding had altered the Unicode arrow in `plan_summary`, preventing reuse.
- Validation with Windows FFmpeg 7.0.2: both targeted regressions pass. Ruff passed; the clean full suite reported 1,361 passed, 6 skipped, 14 subtests passed. The validation snapshot also included O21's uncommitted alignment optimization/tests.
- O22 complete. CP259 is pushed to the official GitHub branch at the owner's request. Z: also resolves to CP259 after that push (no explicit backup push was run). O21 remains uncommitted pending its real-episode check.


## CP260 — make review content panes resizable (2026-12-18)

- Added persisted splitters between the active review and earlier decisions, and between spot thumbnails and the large selected picture. The existing review splitter keeps its measurements pane collapsed when details are hidden. Replaced the thumbnail strip's fixed height and reduced the large image's minimum height so a compact review pane no longer forces its contents to collide.
- Extended the pane GUI test to check findable handles and saved sizes for the new splitters.
- Validation: focused pane test passed. Ruff passed; the clean Windows-like full suite with external media tools hidden reported 1,266 passed, 101 skipped, 14 subtests passed. The skipped tests are media-tool dependent.
- O23 complete; no push. O21 remains open pending real stack-master/DVD descriptors for the requested real-episode comparison. The owner opening-pack changes remain untouched.


## CP261 — optimize DVD-alignment emissions (2026-12-18)

- `emissions()` now maps the contiguous valid offset interval to a DVD array slice instead of copying each candidate matrix with advanced indexing. Empty, multidimensional, or non-contiguous offset arrays fail with `ValueError`; the documented -1 out-of-range scores are unchanged.
- Tests compare scores with the old gather reference at both boundaries and with no overlap, reject invalid offsets, and compare all `align()` result arrays exactly.
- Real S01E12 check using cached descriptors: old gather `al.measure()` 126.409 s; slice version 24.731 s (5.11x). Arrays, complete summary, decision/reasons, and saved alignment path were identical; the saved report and artifact were not modified. The decision remains NEEDS-REVIEW. The recorded full stage took 700.481 s while decoding both descriptors; this is one whole-stage measurement, not a paired before/after timing, so no whole-stage speedup is claimed.
- Validation: 19 alignment unit tests passed; Ruff passed; the clean Windows-like full suite with external media tools hidden reported 1,266 passed, 101 skipped, 14 subtests passed.
- O21 complete. CP260–261 were pushed to the official GitHub branch at the owner's request. Backup Z: remains at CP258; no explicit backup push was run. O23 is complete at CP260; opening-pack changes are untouched.


## CP263 — review of CP262 and the concurrent-download commit (2026-12-19)

- Claude reviewed two changes made without a DEVLOG entry: CP262 (the debug bundle is built on a worker thread, so the window stays responsive; version probes time out after 5 s instead of 30 s) and commit `0d57155` "Download selected episode files concurrently" (an archive item downloads up to two files at once; each file still resumes and is MD5-checked on its own; progress, checking and notice callbacks and the verified record are serialized with locks; the first failure stops the sibling download).
- No output-quality effect: neither touches the picture or sound; downloaded files are checked by MD5 as before.
- Validation: Ruff passed; full suite 1,368 passed, 1 skipped, 14 subtests passed.
- Not committed, left as the owner's: `src/fstk/data/dvd_openings/index.json` and the untracked `DS9/S04E05.npz`, `VOY/S01E02.npz`.


## CP264 — DVD opening pack for DS9 S04E05 (2026-12-19)

- Committed the app-saved opening pack `DS9/S04E05.npz` (Indiscretion, DVD opening frame 32, 19.987 s, runner-up NCC 0.588) and its `index.json` entry, at the owner's request. Opening-pack tests pass (see validation).
- Not committed: `VOY/S01E02.npz` stays out, as the owner decided earlier (CP156-era note); it is still untracked on W:.


## CP265 — borderline LaserDisc sound timing waits for a review (2026-12-21)

- **Found:** the owner's Legion debug bundle (S01E15, CP264): "Sync LaserDisc stereo" (`dvd-ld-audio`) stopped as *blocked* with "origin standard error 6.5 ms" (limit 5.0). The step raised a plain `GateError` for any miss, so there was nothing to approve; the only action was "restart from here", which measures the same files and gets the same number. Everything after it (retime, audio quality, QC, remux, report) waited behind it. 6.5 ms is about one fifth of a LaserDisc frame (33 ms).
- **Change:** a new review, `ld-clock` ("LaserDisc sound timing"). Between the automatic limits (`ACCEPT`: origin ≤ 5 ms, rate ≤ 5 ppm, leave-one-out spread ≤ 5 ppm, ≥ 40 windows, ≥ 80% coverage) and the outer limits (`REVIEWABLE`: ≤ 12 ms / 12 ppm / 12 ppm, ≥ 20 windows, ≥ 50% coverage) the step builds the tracks as before, writes the numbers and a plain explanation into its report, and waits on the Reviews tab (headline "DECIDE"). Approve commits the measured values and the run continues; Reject measures again. Past the outer limits the step still stops, now with a message saying so and pointing at the picture match. A measurement inside the automatic limits needs no review, as before.
- **No quality effect on passing episodes:** the measurement, thresholds for auto-acceptance and the built tracks are unchanged. The later retime check and the delivery A/V check still follow.
- Tests: borderline fit waits, commits nothing, and is applied on the next run once approved; a fit past the outer limits still blocks; limit split unit test. Ruff passed. `docs/stage-reference.md` regenerated (it also picks up earlier drift).
- **To do on S01E15 (owner):** update the machine, then "Restart from here" on Sync LaserDisc stereo; it should now stop at the Reviews tab instead of blocking.


## CP266 — skipped capture and DVD folders now use the app's default folders (2026-12-21)

- **Found:** first Linux run (Minty debug bundle, DS9:S03E16 intake): the `download` step failed within a second with "sources.downloads_root is not set". Setup asked for the capture folder with "(Enter to skip)" and Enter left it unset (`"sources": {}`), while the data and working folders do default under `~/FromStunToKill`. Nothing said the capture folder was needed until the first step failed.
- **Change:** the capture folder defaults to `<app home>/captures` and the DVD folder to `<app home>/dvd` (app home is `~/FromStunToKill`, or `FSTK_HOME`).
  - Setup: the prompts now read "(Enter = <that folder>)"; Enter, or a typed folder that is not reachable, uses the default and creates it. A non-interactive setup gets the defaults too. A profile that still has no capture folder is given the default the next time setup runs.
  - The app: a profile with no capture folder (such as the Minty one) now downloads, looks for local captures and offers the picker's folder under the default, with no setup re-run. A folder set in Settings, or an episode's own choice, still wins. The dialog's empty-field hint says what empty means.
- Not done (proposed in the Minty analysis, owner did not ask): a Settings summary line for the capture folder and a pre-queue check. Note one episode's captures are large (hundreds of GiB); the default is on the home drive, so move it in Settings → Folders if that drive is small.
- Tests: setup skip, unreachable path, non-interactive setup, profile with no folder; the old "download error says where to fix it" test is gone because that error can no longer occur. Ruff passed.


## CP267 — per-file download progress in the Queue and Progress views (2026-12-21)

- Committed the other agent's uncommitted work found on W: (no DEVLOG entry of its own), at the owner's request, after Claude's review. The archive download now reports each file's state (starting, downloading, checking MD5, retrying, verified, stopped); the Progress row and the Queue's "Now" cell list one line per active file with its percent and speed, or "stalled N s". Sidecars report the same way.
- Display only: the bytes written, the MD5 checks and the resume rules are unchanged. A canceled download no longer starts a file that had not begun.
- Validation: Ruff passed; full suite 1,373 passed, 3 skipped, 2 failed. Neither failure comes from this change (both fail on CP266 too):
  - `test_quality_stage.py::test_lossless_segments_survive_an_interrupted_scan`: timing; passes alone.
  - `test_archive_http.py::test_a_restart_mid_download_rechecks_only_the_file_it_stopped_in`: fails about 2 in 3 alone. Since `0d57155` downloads two files at once, a stop can leave two partial files, both re-read on restart; the test still expects one. **Open:** fix the test (or the expectation) — the behavior itself is safe (partial files are only re-read, never trusted).


## CP268 — per-file download rows, a chart in the sound-timing review, dev mode logs in detail, wider window (2026-12-21)

- **Download rows (owner, screenshot of S01E20):** the download step's row is now the summary ("348.7 of 459.4 GiB · 7 MB/s · 2 files downloading"); each file downloading at once has a row of its own right below it (short name, state, its own progress bar, its time left, size done and speed). Two rows are kept per download step (`MAX_PARALLEL_DOWNLOADS`), hidden while unused and folded with their stage. The Queue keeps its bullet lines.
- **Wrong summary speed fixed:** the same screenshot showed 981 MB/s while the two files moved 2.9 and 4.1 MB/s. The sidecars' byte counter (MB) was followed by the item's counter, which starts at what is already on disk; the jump counted as moved bytes. `RateEstimator.rebase` now takes a new counter's starting point as the baseline (`ProgressTracker._bytes`, when the byte total changes). Test reproduces the case (7 MB/s, not hundreds).
- **Sound-timing review had nothing to look at (owner, screenshot of S01E15):** `dvd-ld-audio` now draws `dvd-ld-audio-<run>.png` (`media/clock_chart.py`) when it holds a clock for review: every stretch's distance from the fitted clock, ±1/4 and ±1 frame bands, each picture act's average, how alike the two sounds were. The review shows it, marks each act on the episode bar (green/amber/red by its average), and the summary names the act furthest out. A CP265 report without a chart gets one drawn when the review opens (`refresh_review_view`; the report is not changed), so S01E15 needs no re-measure.
- **Developer mode turns on Detailed (DEBUG) logging**, and turning it off goes back to Normal. Applied at start too (`apply_app_prefs`), unless `FSTK_LOG_LEVEL` is set.
- **Window opens wider:** 1480×820 (was 1280×800), never larger than the screen less a margin.
- Tests: file rows (shown, hidden, folded, finished), file row words, rate rebase, dev-mode logging (prefs and the Settings switch), window size, review chart and legacy-report chart. Ruff passed.
- Owner next: update the Legion, open Reviews on S01E15 (the chart should appear), decide; watch a download's rows on S01E20.


## CP269 — the sound-timing review only when the sync could be a frame off (2026-12-21)

- **Why (owner):** "Do we even need to flag errors like this if they're fine?" S01E15's clock (start ±6.5 ms, rate ±4.0 ppm) was held for review although the worst sync error it allows is about 17 ms, half a frame, and the A/V check on the finished file follows anyway. Its uncertainty comes from a poor LaserDisc-to-DVD picture match (only 12 of 41 act lines plausible), which had already been reviewed; refitting on the plausible acts only moved the start estimate between 6 and 26 ms without narrowing it, so the review gave the owner nothing to decide on.
- **Rule now** (`stages/dvdaudio.py`): inside `ACCEPT`, accepted as before. Between `ACCEPT` and `REVIEWABLE`, accepted without a person when (1) the worst case, start error + rate error × episode length (rate error = max(standard error, half the leave-one-out spread)), is at most one picture frame (33.4 ms) and (2) the measured start is within 2 frames of the capture's own geometry. Otherwise the `ld-clock` review, which now says which of the two failed in plain words ("the sound could be up to 50 ms off somewhere in the episode"). Past `REVIEWABLE`: still stops.
- **Geometry limit from data:** seven well-measured episodes (S01E01, S01E02, S01E05, S01E08, S03E13, S04E05, S04E06; from debug bundles) sit +0.24 to +1.58 frames past the geometry, so a 1-frame limit would have flagged good episodes; 2 frames. Their worst cases are 3–7 ms.
- **Reports:** `worst_case_ms`, `worst_case_limits`, `accepted_on` (e.g. "worst case 17 ms (under one frame); outside the automatic limits: origin standard error 6.5 ms") and the step's note.
- **A step already waiting** (S01E15): `Stage.review_waived` (new hook, default None) lets the engine settle an `awaiting-review` step a newer rule no longer asks about; the app treats it as settled too (Reviews tab, banner "… no longer needs a review … Continue"). Checked against S01E15's real report: "at worst 17 ms off anywhere in the episode (under one frame), start +0.62 frames from the capture geometry".
- Tests: accepted on worst case; held when over a frame (then approved); a waiting step carries on with no decision; S01E15's numbers. Ruff passed.
- Owner next: update the Legion; on S01E15 press Continue on the banner (or Make the finished file). The A/V check on the finished file is the place to correct any offset.


## CP270 — a download's summary speed and time left agree with its files' rows (2026-12-21)

- **Found (Minty, S03E16 screenshot):** the summary said "14.6 of 75.8 GiB · 6.2 MB/s", about 2 h 42 min left; its only file below said 2.6 MB/s, about 6 h 57 min. With two files at once, one re-read its partial data (the MD5 check) while the other downloaded. Every check report switched the step's estimator to "check" and every download report back to "move", and the estimator counts the time after a "check" report as not moving. So most download seconds went uncounted while all the bytes counted; the inflated speed then stayed in its whole-run average long after (reproduced: the longer the overlap, the higher the error).
- **Fix** (`workflow/progress.py`): (1) the summary's speed is now the sum of its downloading files' own speeds, and its time left is the item's remaining bytes divided by that sum (one source for both rows; one file left → the same speed and time). "stalled" only when every downloading file is. (2) A check report no longer switches the step's estimator while another file is still downloading. Steps without file rows (transfers, hand-offs) are unchanged.
- Test replays the screenshot's case through the real events; it fails on CP269 and passes now. Ruff passed.


## CP271 — Decode-Orc's Flatpak on Linux: found, used without questions, proven to run, repaired at start (2026-12-21)

- **Found (Minty, first Linux machine):** setup installed the Flatpak and wrote the wrapper `~/.local/share/fstk/tools/bin/orc-cli`, then asked for a path anyway. `discover._locations` searched fstk's own tools folder by the tool's id (`…/bin/orc`), not its file names (`orc-cli`), so neither setup nor the app found the wrapper. Same miss on every platform for that folder; only Linux relies on it.
- **Changes (owner asked for all five):**
  1. `discover`: fstk's tools folder is searched by the tool's `path_names` (`orc-cli`, `orc`).
  2. `wizard`: an installed Decode-Orc Flatpak is used without a question, also with `--check`/non-interactive (`_orc_flatpak`; only when a `flatpak` program is on PATH, read-only `flatpak info`). The wrapper question after an install is gone too.
  3. `wizard.heal_tools`, run by the launcher on every start before `profile_problems`: on Linux, when the profile's Decode-Orc path is missing, gone or a wrapper, and the Flatpak is installed, the wrapper is (re)written and the profile pointed at it. An owner's own non-Flatpak Decode-Orc is left alone. The launcher prints what it repaired.
  4. Setup runs `orc-cli --version` through the wrapper (a failure is a setup problem with the command to try), reads the version from `flatpak info`, says "Decode-Orc 2.11.1 runs (Flatpak …)", and on a version other than the pinned one says so and offers the pinned install.
  5. The wrapper adds `--die-with-parent`, so stopping `flatpak run` (Pause, Cancel, a timeout) also ends Decode-Orc inside the sandbox; older wrappers are rewritten when setup sees them. `--filesystem=host` still gives the sandbox the whole file system except host `/tmp`; fstk never hands Decode-Orc files there (checked).
- Tests: the Minty case end to end (no question, wrapper found, proven to run, version said); lookup in fstk's tools folder; a wrapper that does not run; a different version; start-up repair (gone path, once only, own Decode-Orc left alone, not on Windows); old wrapper rewritten. Ruff passed.
- **Owed (Minty):** after the update, `sh FromStunToKill.sh check` (or setup) should show Decode-Orc 2.11.1 running through the Flatpak; then confirm a Cancel during an Orc step leaves no `orc-cli` process (`pgrep -a orc-cli`).


## CP272 — SoX and the AC-3 programs offered and fetched (2026-12-21)

- **Why (owner):** "can we bundle download prompts in for these?" (`fstk check` on Minty warned about sox, ld-ac3-demodulate, ld-ac3-decode).
- **Found:** the pinned ld-decode (vhs-decode 0.3.8.1, PyPI's newest) runs `sox | ld-ac3-demodulate | ld-ac3-decode`. The current upstream bundle (v0.4.0 / tbc-tools 3.2.5) has neither program: only `ac3-decoder` (the decode half, other arguments) and no demodulator, though v0.4.0's ld-decode still calls the old two. The matching 0.3.8 release has them: Windows suite 7z (listed) and the Linux tbc-tools AppImage (read without running it); both SHA-256s from GitHub's release metadata, re-hashed on download. No 0.3.8 build for macOS or Linux arm64. Owner chose to stay on 0.3.8 (ADR 0019 addendum).
- **Changes:**
  - `install/ac3tools.py` (new): pinned bundles, size + SHA-256 check, unpack (Windows: 7-Zip, then the DLLs the two programs import, read from their PE import tables, closure; Linux: tar → AppImage → `unsquashfs -o <offset>` when present, else the AppImage's own `--appimage-extract usr/bin/ld-ac3-*`), into `<tools>/ld-ac3`. `resolve()` finds the profile's/PATH's copy, else fstk's own.
  - Setup: SoX offered with its package-manager command, the two programs offered as one download; Enter means No; never under `--yes`. Where no build exists, setup says so and how to build them.
  - `rf-decode`: when AC-3 is on and only the two programs are missing, the step downloads them before decoding (as ld-decode installs itself); a missing SoX still blocks, now with the exact command for the platform.
  - Turning Episode › Dolby Digital (AC-3) on says what this machine still needs (or that the intake fetches the programs).
  - `discover` also looks in `<tools>/ld-ac3`.
- Tests: PE import reading and DLL closure, squashfs offset, cut-off and altered downloads refused, Windows and Linux unpacking (faked), setup questions (No by default, once for both, never under `--yes`), the intake fetching them, SoX missing. Ruff passed.
- **Owed:** a real install on Windows (Legion) and Linux (Minty) — that the two programs start; and, as before, a real AC-3 RF disc to prove the decode.


## CP273 — the review pane gives the picture the room (2026-12-21)

- **Why (owner, Flex screenshot, window 1420×824):** "By default the UI on this review pane is too cramped." The LaserDisc/DVD picture, the thing judged, got about 30 px; a one-item review list (~75 px), a long headline listing every flagged point (~45 px), "What to look for" (~90 px) and an empty "Earlier decisions" (~130 px) took the rest. Owner chose proposals 1, 2, 5 and 8 of 9.
- **Changes (`ui/app.py`, `ui/visual.py`, `ui/panes.py`, `ui/services.py`):**
  1. The spot picture keeps at least 17 text lines of height (≈280 px at normal size) and gets the spare space; the thumbnail strip is exactly one row (96×72 icons, time and verdict, scroll bar).
  2. Folded what is empty or repeated: the review list shows only when more than one review waits (sized to at most 3 rows); "What to look for" is a toggle, open the first time each kind of review is shown on the machine and folded after (`how_to_seen` app setting); "Earlier decisions (n)" is a one-line toggle, closed by default (the page splitter `review_page` is gone); the headline is one line (`short_headline`, without repeating the verdict chip, plus "· n spots to look at"), the full text in its tooltip and at the top of "the numbers".
  5. Remembered pane positions are saved as shares of the whole, not pixels, and applied once a splitter has its real size; older pixel saves load as shares (`panes.proportions`). A big screen's layout no longer squeezes a small one.
  8. With one review there is no list, so its tooltip no longer covers the headline.
- Rendered at 1420×824 (offscreen): picture ≈330 px with the steps folded, ≈260 px the first time with them open (was ≈30).
- Tests: the Flex case (no list for one review, one-line headline with the rest in the tooltip, history folded, steps open once then folded, picture height), list sized for several reviews, shares saved and old pixel saves loaded. Ruff passed.
- Not done (owner may pick later): side-by-side layout on wide screens (3), vertical thumbnails (4), "Look closer" and keys (6), font-relative sizes elsewhere (7), hideable episode list (9).


## CP274 — the DVD window searches in the background (2026-12-21)

- **Found (Minty debug bundle, three times):** Episode › Disc setup › Choose DVD froze the app for 45–60 s until the system offered Force Quit. The log has `action open-dvd` and then nothing from the window's thread until the restart. The dialog searched the DVD folder at once, on the window's thread: `find_dvd` was `rglob("*")` over the whole tree, and Minty's DVD folder is `/mnt/TimeCapsule`, a network share that also holds Time Machine backups (enormous numbers of files).
- **Fix:**
  - `workspace/dvd.find_dvd` walks with `os.scandir`, at most 6 folders deep, never into hidden folders, backups or bundles (`Backups.backupdb`, `*.sparsebundle`, `*.backupbundle`, `*.photoslibrary`, `*.app`, `$RECYCLE.BIN`, `System Volume Information`, …), never through links; it can be stopped (`cancel`), has a time limit, reports progress, and says how it ended (`SearchResult.folders`, `.stopped`). Files are only checked when their name already matches.
  - `ui/dvd.DvdDialog` runs the search (including the "can this folder be reached" check) on a background thread: the window opens at once and stays usable, shows "Searching … n folders looked in", Search becomes Stop, a new search or closing the window stops the old one, and after 60 s it stops and keeps what it found, saying to point it at a narrower folder. Recording a file lists it without searching again.
- Tests: the search skips backups, hidden and deep folders; it stops when asked and on its time limit; the window opens and stays responsive while a slow search runs, then shows the result; closing mid-search leaves nothing running. Ruff passed.
- Thread safety: the search is a plain daemon thread (it never holds up quitting); its news is signals carrying the search's number, connected queued to the window's own methods, so a closed window or a replaced search gets nothing (a first version calling lambdas could run window code from the search thread; one parallel test run crashed a worker in a GUI test).
- Found, not fixed (pre-existing, also on CP273): running `test_dvd_choice`, `test_ui_cleanup` and `test_diagnostics` together ends with "QThread: Destroyed while thread '' is still running" (CP273: the process hangs at exit; now it aborts at exit after all tests pass). Some window thread other than the bundle and DVD search is still running when the test process ends. Open item O29.
- **Owner (Minty):** after the update, Choose DVD should open at once. Searching the whole Time Capsule can still take a while: point the DVD folder (Settings → Folders, or the window's Remember folder) at the folder that holds the rips, not the share's top.


## CP275 — the drive check sees network drives; file-manager shares are warned about (2026-12-21)

- **From:** a review of Minty's CP272 debug bundle, handed over by the owner. Each point was checked against the code.
- **Drive check read the wrong disk (confirmed):** it said the captures folder was "on / with 130 GiB free"; `/mnt/DriveE` has 1,356 GiB. `psutil.disk_partitions(all=False)` leaves out network file systems on Linux and macOS, so `volume_of` fell back to `/`. `workspace/volumes.list_volumes` now adds network mounts from `all=True`. They are measured on daemon threads, 2 s for all of them together (the check runs on the window's thread; a dead share must not freeze it, cf. CP274). One that does not answer stays listed as "not answering", and a folder on it is "could not measure", never the drive below it. The space gate was never affected: it measures the folder itself.
- **File-manager (GVfs) shares:** Minty's shared folder was `/run/user/1000/gvfs/…`; it worked at 09:02 and was unreachable by 09:34. `desktop_mount_advice` warns for any of the profile's folders on such a path: in the log at start, in Settings > Folders, and in `check` (which setup prints at its end).
- **No change needed:** the profile's `vspipe` points at the environment of the old home-folder copy, but `Profile.tool` already uses the running environment's own `vspipe`, and the log shows it did.
- **Open, for the owner:** nothing keeps a computer awake during a run, on any system (confirmed: no such code). O31.
- Tests: `tests/unit/test_volumes.py`. Ruff passed.


## CP276 — the computer stays awake while work runs (2026-12-21)

- **Owner:** yes to O31, as proposed: only while a run is active, only on mains power, the screen may turn off, a switch in Settings.
- `tools/keepawake.py`: Windows `SetThreadExecutionState` (system, never display); macOS `caffeinate -i -w <pid>`; Linux `systemd-inhibit --what=sleep:idle --mode=block ... cat`, where `cat` reads a pipe from the app, so the hold ends even when the app is killed. A helper that ends or is missing is logged once per stretch of work, not retried every tick.
- `MainWindow.check_awake`, every 10 s: held while a window run or queue item runs (not paused) or files are being transferred. No battery counts as mains; a battery whose state cannot be read counts as not plugged in. Released at close.
- Settings > General > Sleep (`keep_awake`, on by default).
- Known limits: closing a laptop's lid or choosing Sleep still puts Windows and macOS to sleep. On Linux with systemd 257 or later the inhibitor also refuses a suspend from the menu or the lid while work runs on mains.
- **O29, cause found:** the "QThread: Destroyed while thread '' is still running" at exit is the Archive catalog refresh (`check_catalog_age`), started with the window and neither stopped nor waited for at close. Not fixed here.
- Tests: `tests/unit/test_keepawake.py` (hold and release, helper gone or missing, Windows flags, power states, the window's rule, a killed app). Ruff passed. **Owed:** a look on each real system (Windows: `powercfg /requests` as administrator; Mac: `pmset -g assertions`; Linux: `systemd-inhibit --list`).


## CP277 — clean endings: interrupted lossless file, catalog refresh, debug bundle; O26 and O29 closed (2026-12-21)

- **Lossless intermediate lost on an interruption (O26; a real bug, not a flaky test):** on a cancel, restart or error `SegmentWriter.abort` killed FFmpeg, which still held frames. Measured on a 45-frame test: 28 or 42 frames in the file against saved progress at 40; with 28 the next run could not prove the file complete and gave the intermediate up (safe, but the encode then runs the chain again). FFmpeg now gets its input closed and up to 30 s (`FINISH_S`) to write out what it has, and is killed only after that. An app killed from outside is not covered.
- **Restart-mid-download test (O26):** the behavior was right; the test assumed one download at a time. It now takes the partial files from the disk: at most two, only those are re-read, finished ones are not fetched again.
- **Catalog refresh at close (O29):** it ran on a QThread that nothing stopped, over a thread pool Python waits for at exit; a slow Archive could keep a closed app running or make Qt abort. Now daemon threads with a cancel (`build.CatalogCanceled`), set when the window closes; a stopped refresh writes no snapshot.
- **Crash after saving a debug bundle (found on the way, in the app since CP262):** the finished thread and the window could both delete the worker. The window now waits for the thread to end, as the other two window threads already did. The bundle test alone crashed in 4 of 30 runs on CP276 and 0 of 30 now; it was also the crashed worker in the parallel run before CP274.
- Tests: the writer keeps every frame it was given; a refresh is stopped while the Archive does not answer; closing the window stops the refresh. Both former flaky tests passed 15 of 15. Ruff passed.


## CP278 — Windows CI: six tests from CP265-CP275; parts of the owner's Ubuntu CI patch (2026-12-21)

- **GitHub run 50926587852 (CP277, pushed on the owner's word):** Ubuntu and macOS passed; Windows 6 failed, 1411 passed. All six were tests: a leftover copy to `/tmp`; the executable bit; a zero-second search limit against Windows' coarse clock (`find_dvd` now stops at the limit, not just past it); fake programs that are `.cmd` files on Windows; two Linux mount-point checks (skipped there).
- **`ubuntu-ci-fix.patch` (owner, written against CP267; does not apply to CP277):** its thread fix is replaced by CP277's daemon threads, so `finish_background` and its test were not taken. Taken: no test crawls archive.org (`tests/conftest.py`), and the restart-mid-download test reads which files are finished from `download-verified.csv` (a whole file not yet verified is re-read).
- Full suite on Linux: 1421 passed, 3 skipped; ruff passed. **Owed:** the Windows fixes have not run on Windows; confirm on the next GitHub run.


## CP279 — CI: Ubuntu gets FFmpeg from its own packages; a run without FFmpeg fails (2026-12-21)

- **CP278 on GitHub (run 50932937435):** all three systems green, so the Windows fixes are confirmed there (1416 passed, 8 skipped; macOS 1421 passed, 3 skipped). Ubuntu passed 1319 but skipped 105: `setup-ffmpeg` could not download FFmpeg ("fetch failed"; also in the CP267 run) and `continue-on-error` let the run go on, so the video tests were skipped in a green run.
- Now Ubuntu installs `ffmpeg` with apt; `setup-ffmpeg` is used on Windows only, without `continue-on-error`; a new step on every system runs `ffmpeg` and `ffprobe` and stops the job when either is missing. Workflow only; no app or test change.


## CP280 — review pane: the picture buttons stay in view while "What to look for" is open (2026-12-21)

- **Owner (Legion, S01E20):** the steps say "Press Blink", but with them open the row with LaserDisc / DVD / Difference / Blink was missing; it came back when the steps were folded.
- **Cause (CP273):** the picture panel had a fixed minimum of 17 text lines and the pane around it a fixed 50 px, so when the steps took height Qt cut off the panel's bottom, where the buttons are.
- **Fix:** neither has a fixed minimum now; the layout's own counts, so the picture shrinks (never under 100 px) and the buttons stay. With the steps folded the picture gets the same room as before.
- Test at 1480x820 and 1280x768 with the steps open and folded; it fails on the old code. Full suite on Linux: 1423 passed, 3 skipped; ruff passed.


## CP281 — captures already in the folder are the ones the episode uses; Change folder works for a listed episode (2026-12-21)

- **Owner (Minty, S01E19):** "SPACE FAIL ... planned=459.1 GiB" on `/mnt/DriveD`, though the captures were already there. The Flex had downloaded and verified 6 of the item's 12 captures to its D: (493 GB of 986 GB); the project made on Minty found them but had no capture count.
- **Cause:** `record_copies_choice` left the count unset whenever captures were on disk, and unset means every copy (ADR 0021, for episodes older than the count). So the step asked for the other 6.
- **Fix:** captures found in the folder become the count: a finished download or the person's own folder, exactly those; an unfinished download, the app's default or what is there if more. Only an episode with inventoried captures stays unset.
- **Also:** in the Add an episode window, "Change folder..." did nothing for an episode already in the list. It now changes that episode's download folder (`Services.set_downloads_base`), and refuses, saying where they are, when its captures would be left behind and downloaded again. "Download to" shows the folder the episode really uses and how many captures are there (it showed the app's folder).
- Tests: a new project on a finished download goes through the real download step and fetches nothing. Full suite on Linux: 1429 passed, 3 skipped; ruff passed. **Owed:** S01E19 on Minty.


## CP282 — a vspipe that ends without a word is started again; a finished lossless intermediate is reused (2026-12-21)

- **Legion, S01E20 (bundle CP279, 21:21):** video-quality failed at 18:13 with "missing y4m header ... vspipe exit 4294967295 (0xFFFFFFFF) with no message". The 27-minute scan and the lossless intermediate were complete; what failed was one read of one frame (22) in the proof after them. The owner's "Restart from here" at 21:16 passed in 3 minutes, and the same script read fine before and after, so the script and the episode are sound.
- **Cause of the exit: still undetermined** (seen before: CP122, 2026-12-01, and a stretch-preview on 2026-11-24). No crash code, nothing on stderr, and free memory was not recorded.
- **Fix 1:** `VapourSynth.iter_planes` starts vspipe again, up to 3 starts in all, when it ends before its first byte with no message. Nothing has been handed on by then, so no frame can be doubled or lost. One that gives a reason is not started again. `iter-planes.log` now also has the time and the free memory.
- **Fix 2:** the failed run had joined its segments into the finished intermediate, so the next run found no segments, called it unproven and let the encode run the slow chain. The finished file is now recorded with the scan's progress and reused when the chain is the same and the file unchanged; its frames are counted again first.
- Full suite on Linux: 1433 passed, 3 skipped; ruff passed.


## CP283 — captures in the folder are used on every way of starting, and the Add an episode window sees them (2026-12-21)

- **Owner (Minty, CP282, S01E19):** still "planned=459.1 GiB" with 6 of 12 captures in the folder and 6 chosen.
- **Cause: CP281 was incomplete.** It recorded the count only when a *new* intake was written. S01E19's blocked job was resumed (`resumable_job`), and `write_intake_plan` returned it before that line. CP281's test made a new job, so it passed.
- **Fix:** the count is recorded before a job is resumed and when space is re-checked (the Refresh icon). As a backstop the download step itself, with no count recorded, uses a finished download or the person's own folder as it is.
- **The Add an episode window** now looks in the chosen folder: "6 captures are already there; nothing to download" (it said "this episode needs 918.6 GiB", the whole item), or how much the chosen number still needs. The box moves up to the captures found there. A number picked by hand is kept as long as it covers them.
- **Queue (owner, same evening):** S01E19's blocked intake stayed in the queue beside the new intake made with "Add captures from a folder". A new job of the same work now takes a blocked item's place (as it did one waiting for review), replacing a project clears its queue items, and a queue saved with such a leftover is put right when the app starts. It held nothing up.
- Tests: a blocked job from CP279 is resumed and takes the captures there; the download step with no count at all fetches nothing; the window with 6 of S01E19's 12 captures. **Owed:** S01E19 on Minty.
- Full suite on Linux: 1438 passed, 3 skipped; ruff passed.

## CP284 — optional BT.470M → BT.709 color conversion for DS9 and Voyager (2026-12-22)

- **Owner:** a checkbox in intake/download for DS9 and Voyager, "BT.470M -> BT.709", with a tooltip saying it can be converted later.
- **ADR 0026** (amends ADR 0020). Off by default. Add an episode window: its own line under the download controls; an episode already listed shows its own setting and is changed only if clicked. Later: Episode › Disc setup › BT.470M → BT.709 Colorspace, then Make the finished file.
- **Pipeline:** `media/convert470m.py` holds the published command; the final encode applies it and tags BT.709, its source comparison converts the source the same way, and remux, QC and the episode report expect BT.709 for such a file. A new hook use: `EncodeFinal.still_current` redoes the encode when the choice changes, including over a finished job's carried-over step. No new download or stack.
- **Checked with real FFmpeg:** tags and pixels of a 4:2:2 and a 4:2:0 encode; off → on → off through the engine. **Not checked:** a full episode, the tooltip and checkbox on a real screen, the Mac's FFmpeg (without zscale the encode step refuses and says so).
- Full suite on Linux: 1443 passed, 3 skipped; ruff passed.

## CP285 — the color setting says what to click for it to take effect (2026-12-22)

- **Owner (S01E20):** "be clearer when the colorspace change is enabled that the user needs to click the \"Make the finished file\" button to rerun the encode/etc."
- The message now depends on the episode: already encoded the other way (says the file has not changed yet, names the steps that run again, and carries a Make the finished file button), not encoded yet, running or queued, not prepared yet, or nothing to redo. Also shown after changing it for a listed episode in Add an episode. The tooltip says the file does not change until the button is clicked.
- **`remux-aac-fix.patch` (Minty, S03E16) reviewed, not applied:** correct on FFmpeg 6.1, 7.0 and 9.0; needs one conflict with CP284 resolved. See the project doc FINDING-REMUX-AAC-PATCH.
- Full suite on Linux: 1444 passed, 3 skipped; ruff passed.

## CP286 — AAC/AC-3 timing fix applied; the color message names the restart step (2026-12-22)

- **`remux-aac-fix.patch` (Minty, S03E16):** `-copyts` and 2 ms more on `-t` in the final mux. Conflict with CP284 resolved by keeping `converted`. Measurements: project doc FINDING-REMUX-AAC-PATCH.
- **Owner:** "Specify which step the workflow re-starts at to inherit the colorspace rework." The message and tooltip now say the work restarts at “Encode video”, with Build the file and Check the file after it and earlier steps kept.
- **From the same screenshot (S01E20):** a run that starts by redoing an out-of-date step now reads "Restarting at …" instead of "Stopped at …: it is out of date"; the color message leaves when another episode is selected (its button works on the episode shown).
- Full suite on Linux: 1448 passed, 3 skipped; ruff passed.

## CP287 — two Minty bundles (S01E19, S03E16 on CP286): the levels flag was the check's own error (2026-12-22)

- **CP286 confirmed on Minty (FFmpeg 8.0.1):** both episodes had failed at remux with "compatibility audio packet hash changed" (00:41 and 09:49), passed on CP286, QC 15/15, A/V check approved.
- **Levels vs DVD:** `VapourSynth.frames(pix_fmt="gray")` used `format=gray`, which stretches video range to 0-255: the DVD's 37 was read as 24 on every episode with a DVD (S01E19, S01E20, S03E16). It takes the luma plane now. Undone by hand on the three reports the median differs by 0 to 3 codes (limit 6). S03E16's white point then reads about 7.5 codes above the DVD, just over the limit of 6. Report only (ADR 0020). The fallback read of the encode check used the same path and could have failed a good encode.
- **Keep-awake:** `systemd-inhibit` ended with exit code 1 on 6 of 11 tries, each within 30 s, among them 00:31, after which nothing held sleep off until 06:59. The reason was thrown away, so the cause is **undetermined**. Now logged, and tried again every 5 minutes while work runs. The renders' logs show the computer did not sleep.
- **Subtitles "best shift 0.5 s" (all three episodes):** not a retiming error. S01E20's own DVD subtitles against the DVD's own sound measure 0.50 s; the delivered file 0.55 s. The check should compare with the DVD's own lead; not changed yet.
- Full suite on Linux: 1451 passed, 3 skipped (one new test corrected after the run and run alone); ruff passed.

## CP288 — subtitle timing is judged against the DVD's own (2026-12-22)

- **Owner:** "Go ahead and add the DVD subtitle timing check." DS9's DVDs show subtitles about half a second before the speech, so the old check (limit 0.25 s against the speech) flagged files that keep the DVD's timing.
- `dvd-retime` measures the source subtitles against the DVD's own sound, both of which it already decodes (`retime.srt_source_shift_s`). `audio-quality` compares: PASS within 0.25 s of the DVD's figure, FLAG beyond it. The report row says both figures.
- An episode retimed before this has no DVD figure: the row is a NOTE, never a flag. "Restart from here" on the retime step measures it.
- Only an overall shift is seen; the "between-track sync" and "retime output gaps" gates look at the edits.
- Measured on the DVDs: S01E19 0.55 s (file 0.55), S01E20 0.50 (file 0.55), S03E16 0.50 (file 0.50).
- Full suite on Linux: 1456 passed, 3 skipped; ruff passed.

## CP289 — a keep-awake retry never asks for a password (2026-12-22)

- **Owner (in another session):** Mint asks for a password before it allows the hold. CP287's retry every 5 minutes could have brought that prompt up every 5 minutes. Retries now pass `--no-ask-password` (systemd 257 or later); the first try of a stretch of work may still ask.
- Full suite on Linux: 1457 passed, 3 skipped; ruff passed.

## CP290 — the color conversion is on by default for DS9 and Voyager (2026-12-22)

- **Owner, after comparing S01E20 both ways:** "The updates one is better; let's make it the default and the user needs to UNtick the box to disable it." ADR 0026 amended.
- Order of precedence: the person's tick or untick; else, for an episode already encoded, the color it was made with (no finished file goes out of date by itself); else the other part of a linked pair; else on. PAL discs are off by default.
- **Mac:** Homebrew's plain `ffmpeg` has no `zscale`, so a converted encode stops there with the commands to run. Setup now installs and prefers `ffmpeg-full`, and the setup check warns when the filters are missing. The owner's Mac reports a plain "9.1" build: **probably affected, not confirmed**.
- Full suite on Linux: 1458 passed, 3 skipped; ruff passed.

## CP291 — readable text on every theme; dropout correction on stacks by default (2026-12-22)

- **Owner (Minty, Settings › Folders):** "some of the color-bulleted labels are missing … check for each target platform / across the board." The help labels used `color: palette(mid)`, which Mint's theme sets to near-white. All text colors now go through `ui/colours.readable` (same hue, moved until the contrast is 4.5 or more against the window and list backgrounds; tooltips against their own). Also fixed: dozens of fixed grays, reds and blues that suited only a light window; the plum episode title and the periwinkle progress bar on a dark one; the highlighted menu item (white on pale gray on Windows 11).
- `tests/unit/test_readable_colors.py`: the main windows on six simulated themes (Windows, Mac, Mint; light and dark), and a check that no new label takes a fixed or theme-role color directly. The real Windows 11 and macOS styles cannot run here: **the highlighted menu item on Windows 11 is not yet seen on a real screen.**
- **Owner:** 'Enable "Correct dropouts on stacked episodes too" by default.' Every computer had saved the old default ("auto"), so "auto" now reads as on and unticking saves "single". A stack that is already rendered keeps what it was made with: otherwise the next Make the finished file would render it again, from captures that may be deleted.
- Full suite on Linux: 1475 passed, 3 skipped; ruff passed.

## CP292 — English and other pressings (2026-12-23)

- **Found (Legion bundle, S02E02, twice):** `stack-reference` failed after 31 and 37 minutes with "Orc source-alignment report lacks sourceCount/suggestedReference". One of the six captures was `JP-P1`, a Japanese disc cut to another length. Orc leaves the suggestion out, with status "success", when the sources share no stretch at the same position (`capture_comparison.cpp`); the saved project's alignment map was empty.
- **Owner:** "Add functionality to specify English vs. Non-English pressings (and clarify which languages the non-English ones are)." ADR 0027: `workspace/pressing.py`, `ui/pressingdialog.py`, `mode.pressing`, `mode.pressing_marks`.
- Fixed with it: `JP-P1` and `P1` were taken for one capture; `L3-BAD` was always downloaded, whatever the number of captures; a reference recorded for other captures no longer refuses a new stack.
- An episode whose capture list mixes pressings and was never combined lists its captures again when it continues.
- Not covered: the language of the delivered sound track (always `eng`).

## CP293 — the window does not wait for the shared folder (2026-12-23)

- **Found (Minty bundle, CP291):** "app.py is not responding", force-quit after about four minutes. The window stopped at 10:18:17 while Orc kept working. Of all the window's timers only one reads a network folder on the window's own thread: the look for new app files (every 2 minutes, 190 files on `/mnt/SwapFolder`), and it was due in that second. **Most likely, not proven:** nothing recorded where the window was.
- That look runs in the background now, one at a time. Showing an episode waits at most 1.5 s for the shared folder, then shows what was last known. Still on the window's thread, only when an episode is shown: one lookup each of the DVD file and the capture folder.
- **`ui/hangwatch.py`:** a window that has not answered for 10 s writes its stack into the log, and how long it lasted when it answers again. The next bundle will say where it was.
- **`core/frozen.py`:** Remove episode's ImportError (Legion 2026-12-22 12:50) came from new files loaded into an older running window. The app's code is kept in memory soon after the start and parts loaded later come from there.
- Full suite on Linux: 1496 passed, 3 skipped; ruff passed.

## CP294 — the color conversion needs no special FFmpeg (2026-12-23)

- **Owner:** "The mac doesn't have Brew so the earlier terminal command to update ffmpeg didn't work; recommend a different route." The Mac's profile names `/opt/homebrew/bin/ffmpeg` (9.1); its build has probably no zscale, which was never checked there.
- zscale only changed each color's gamma from 2.2 to 2.4. `filter_chain` does it with `scale`, `lutyuv` and `lutrgb`, on every machine. `colorspace` alone does not (dark grays come out much darker). Compared with the recipe on FFmpeg 6.1 and 9.0.2; about 67 frames/s against 104 for the filters alone, far above the encoder's speed.
- **Same kind of gap:** the retimed 5.1 asked FFmpeg for the soxr resampler without checking that the build has it. It is asked for only when it is there; the LaserDisc sound is not resampled at that point.
- `brew install ffmpeg-full` (CP290) is `ffmpeg` again.
- **Windows CI (CP293 run 51451915227, twice):** "not enough space on the disk". A CP283 test made six empty 80 GB captures; Windows sets that space aside. The files are a millionth of the size now.
- Full suite on Linux: 1497 passed, 3 skipped; ruff passed.

## CP295 — a waiting restart never holds back a download (2026-12-23)

- **Owner:** "Change it so downloads don't stop and wait for an update before beginning if added while a restart-blocking stage is active."
- Since 2026-12-02 an intake may start while a restart waits, but each item only once. One that was stopped, blocked for space or cut off and then added again or retried read "Waiting for restart" until the restart (reproduced with the real engine; a download added for the first time did start). Seen on the Flex: S02E04's intake waiting while S02E03 encoded. That this was the reason there is likely, not confirmed (its log is not on the share).
- Now the rule is whether the job's download is finished (`QueueRunner._may_download`). When it is, the item waits for the restart; its later steps are the ones that would hold the restart up. A run that puts itself back in the queue without downloading is tried again after a minute.
- The restart still does not wait for downloads: it stops them and they carry on from what is on disk.
- Full suite on Linux: 1501 passed, 3 skipped; ruff passed.

## CP296 — S02E02's good render was refused; dropout correction never reached new stacks (2026-12-23)

- **Found (Legion bundle, CP295, S02E02):** CP292 worked (5 US captures lined up, 83,146 frames rendered in 44 min, whole master decoded), then `stack-render` failed with "expected one Loaded line per capture; … labels={'C5': 0, …}". The check looked for each capture's label at the end of its file name. Captures are numbered C1, C2, … when the names are not all plain labels (`L3-BAD`, two pressings), so it could never match: no numbered set of captures could pass. The check now goes by the recorded file names. The bundle's own log passes it.
- **A finished render is not thrown away:** when Orc ended by itself with every frame written, from the same project text, the next run checks that file again (`finished_render`). If it is refused once more, the run after that renders afresh.
- **CP291's default did not work:** `stack-reference` names the master before it exists, which `dropout_correction_reason` read as "already rendered". So a stack lined up since then was rendered without the correction, whatever the setting: S02E02 for certain. It now goes by what a render or a later step recorded. Stacks already rendered keep what they had, as decided on 2026-12-22.
- Full suite on Linux: 1504 passed, 3 skipped; ruff passed.

## CP297 — the finished files' folder (2026-12-23)

- **Owner:** the chosen folder gets only the finished `.mkv`; "Also give DS9 a /DS9/ folder tier to match /VOY/ so they're treated the same." ADR 0028.
- The encoded picture (`…-padfixed-video.mkv`) goes to the episode's `work` folder. The finished file's space is now reserved before it is written, and both are in the space forecast.
- `<chosen folder>/DS9/S02E02/`. DS9 episodes with files in `<chosen folder>/S02E02/` stay there whole; nothing is moved. A folder moved by hand to the new place is found too.
- Full suite on Linux: 1509 passed, 3 skipped; ruff passed.

## CP298 — silences filled from other captures; two false alarms; Clear working files (2026-12-24)

- **Sound (ADR 0029):** `efm-select` fills the chosen capture's silenced places with the same samples from the other captures. Checked on S02E02's five real captures (Legion): the chosen one, C8, had 13 silences in both channels; all were filled and none is left, in 26 s. Every filled place but one had two or more captures agreeing on every sample. A place no capture has gets soft edges and is listed with its time in the finished file.
- An episode already past that step gets it when "Select the EFM audio capture" is run again, with the sound steps, the final file and its checks after it.
- **False alarms (Minty, S02E05):** levels are measured on the picture without its borders, for the LaserDisc and the DVD, so black side strips no longer read as "crushed blacks" or a low black point. The crop check against the DVD no longer says picture was trimmed where the LaserDisc itself is black in those columns.
- **Episode › Free up space › Clear working files…** (`workspace/clear.py`): for an approved episode, deletes what the finished file was made with. Keeps the finished file and everything else in its folder except the old encoded picture, the captures, the DVD and the project. Refused when the finished file is missing, a job runs, or another episode uses a file there. A list of what went is kept in the reports.
- Full suite on Linux: 1526 passed, 3 skipped; ruff passed.

## CP299 — start again at "Choose the best digital sound" (2026-12-23)

- **Owner:** "There's no option to start at the "Choose best digital sound" step". That step belongs to the Download and prepare run, whose rows a finished-file run shows without actions.
- The row now has Restart from here in a finished-file run. The step is put into that run before the sound steps (`engine.with_sound_choice`), so one click redoes the choice, the sound steps, and the finished file and its checks. The picture is kept. It reads the decoded WAVs, not the captures, so it works after the captures are deleted (as on S02E02).
- **Found on the way:** choosing another capture's sound in Reviews could leave the finished file on the old sound. The sound steps compared their old input file with itself, and it had not changed. They now also check that it is still the file the project names (`Stage.reads_artifacts`), on resume and when a new run takes finished steps over.
- Full suite on Linux: 1529 passed, 3 skipped; ruff passed.

## CP300 — each machine's basic properties in the shared folder (2026-12-23)

- **Owner:** "Record basic system properties for devices in the files inside W:\FSTK Shared\devices. E.g., processor, RAM, OS version, etc."
- `devices/<machine>/device.json` has a `system` block (`workspace/sysinfo.py`): model, processor, cores and threads, memory, graphics, system drive size, operating system with version and build. Each machine writes its own when the app starts, and again only when something changed.
- No serial numbers, addresses or user names. What a system does not tell is left out; reading it never stops the app. On Windows it is read from the registry, so no console programs run.
- Full suite on Linux: 1535 passed, 3 skipped; ruff passed.

## CP301 — DVD copied into the working folder; captures deleted automatically; faster CI (2026-12-23)

- **Owner:** two settings, both in Settings › Folders ("Episode files"), both off by default.
- **Copy the DVD file into the working folder as soon as it is chosen:** ADR 0030. The copy goes with a hand-off.
- **Delete the captures automatically once they are no longer needed:** the same deletion as the "Delete / Don't delete yet" prompt, without asking, when the combined master passes (again after the picture and the file check, in case the app was closed). Only Archive captures; "Don't delete yet" stands; a capture whose sound failed to decode still asks.
- The prompt goes by a master file being there. For deleting without asking that is not enough: after new captures (another pressing) the old master is still there until it is made again. The setting also requires the newest render to have passed after the newest download, list, line-up and decode (`Services.captures_auto_release`).
- **CI:** tests run on every processor core (`pytest -n auto`); a newer push stops the run it replaces; a push of notes only starts none; `[skip ci]` in the commit message skips it. CP300 took 25 min: 7.6 min of tests on Ubuntu, 13 on Windows, 19 on macOS plus 5 waiting for a Mac.
- Full suite on Linux: 1555 passed, 3 skipped; ruff passed.

## CP302 — the caption band at the top; skip human reviews; a log of each finished episode (2026-12-24)

- **Owner:** S03E17 (Mac) has "fragments of the subtitle bar at the top; determine how this slipped through … (but also doesn't cut out actual episode frame area)".
- **Cause**, reproduced from the delivered frames (rows 0 black, 1 caption dashes, 2 black, picture from 3). Two faults together:
  1. The level of black came from the whole width. The blank side strips (level 1) are over 2 % of it, so "black" was 1 and row 0, at picture black (16-18), was not black.
  2. The deinterlacer rebuilt 3 of the 120 sample frames and spread the dashes over rows 0-2. Row 0 matched row 2 in those three. In the other 117 both were flat, which did not count: "3 of 3" made row 0 picture, and nothing was trimmed. CP229 fixed the same symptom for one stray frame only.
- **Fix** (`geometry.edge_band`): the side strips are left out of the black level, and a row that is flat while the rows just past the band have detail counts against it.
- **Checked on 19 finished files**, old rule against new: 14 whose band had been cut lose nothing (their first rows score 0.72-1.0; 0.6 is needed). Band rows score at most 0.12. Still showing the band: S04E03, E04-r2, E05, E06, E15-r2 (and S03E16 by its report). S03E17 now trims 4 rows (3, rounded to even; the DVD's own picture starts 4.9 rows down).
- The DVD check said "keeps LD picture the DVD does not show" and passed it. More than 3 rows beyond the DVD's picture at the top or bottom is now flagged.
- A finished picture step whose report shows the miss is out of date (`band_was_missed`): Make the finished file redoes the picture, the encode and what follows.
- **Skip human reviews:** ADR 0031, Settings › Processing, off by default, with a warning to confirm.
- **Developer mode:** when every step of a finished-file run is done, a debug bundle (`fstk-debug-<machine>-<CP>-<episode>-<time>.zip`) goes to the episode's work folder and to the shared folder when there is one.
- Full suite on Linux: 1571 passed, 3 skipped; ruff passed.

## CP303 — captures are worked on while the others download; a question before finished work is replaced (2026-12-24)

- **Owner:** "Go ahead and build this" (work on each capture as it arrives), and "if something is going to be overwritten, have the user confirm that's what they want".
- **During the download (ADR 0032):** a capture that is here and checked has its sound decoded and its frame map measured. `efm-decode` and `stack-reference` take these over. The Progress tab shows them in a row of their own under the download.
- Expected to save most of the line-up: S03E17 on the Mac spent 895 of 899 s on frame maps, one capture after another. **Not yet run with the real Orc**: tested with a stand-in. The nodes of the one-capture project are the same as in the stack project.
- A saved decode is now taken over only when it was made from the very files in the capture list (names and sizes), not by label alone.
- The download says a file is verified only after recording it as checked; before, a reader could look just too early.
- **Make the finished file** (also Run without a DVD): `Engine.look_ahead` works out, without saving anything, which finished steps would run again. If any made files, or a new finished file would be made beside an existing one, a question lists them; Cancel is the default. The look runs off the window's thread and tells files by size and date.
- Full suite on Linux: 1588 passed, 3 skipped; ruff passed.

## CP304 — a handed-over master is not made again (2026-12-24)

- **Owner:** "S02E01 blocked on Mint at the "Combine capture" stage even though the stack master was shared over and the captures already deleted from LenovoFlex."
- **Cause:** whether a master was made with Orc's Dropout Correction was read from its render project (`…-lossless.orcprj`), which does not travel with a hand-off. Without it the master counted as made without the correction. Since CP291 the correction is on for stacks, so the step wanted to move the good master aside and render it again: "capture folder missing". Nothing was changed on disk: the step stopped before that.
- **Fix** (`stages/stack.py`): without the render project, the value the render recorded (`stack.dropout_correction`, in the manifest, which does travel) decides. And a finished master made the other way is kept, with a note in the report, when the captures to make it again are not on this computer.
- To carry on: Retry on the Queue tab.
- Full suite on Linux: 1590 passed, 3 skipped; ruff passed.

## CP305 — less waiting: steps side by side, reviews, downloads, and work between computers (2026-12-24)

- **Owner:** S1, S2, S3, S5, S8 of the deep analysis: proceed; S4: proceed, automatically; S6 and S7: explain first (not built).
- **Steps beside each other (ADR 0033):** lining up captures and decoding their sound no longer wait for another episode's heavy step; the sound steps after the match run beside the picture; the encode is decoded once instead of twice for its two checks.
- **Reviews (ADR 0034):** the run goes on with its own result and does the work again if it is rejected. The Progress tab says "done, review open".
- **Downloads (ADR 0035):** `tools/lanes.py` tries three and four files at once and keeps them only while faster; one episode at a time.
- **Between computers (ADR 0036):** free space in the shared status and the Computers table; automatic sending and taking (`workspace/auto_share.py` decides, `ui/auto_share.py` acts), off by default. **Not yet run between two real computers**: tested with two profiles and a shared folder on one.
- **"Stalled"** (owner, S02E06: "just say that"): when every file is here and the last capture is still being worked on, the download row says "All 382.3 GiB are here · Decoding the sound of capture P2 (40%)". "Stalled" is left for a file that receives nothing.
- **Choose DVD** says where the copy in the working folder is, that it is being made, or why there is none.
- **Time left (T1 of the analysis):** a step that takes less than a second no longer hides the total; steps that run beside each other are not added up.
- Tests of the reviews themselves run with "Carry on while a review waits" off (`reviews_wait` in conftest).
- Full suite on Linux: 1638 passed, 3 skipped; ruff passed.

## CP306 — captures sent too; batch 1 of the deep analysis (2026-12-24)

- **Owner:** automatic sending of captures as a second checkbox: yes. Batch 1: yes. S7 (merge repair spots): dropped. S6 (encode in two halves): parked.
- **Captures sent too:** ADR 0036, points 8-11. A finished-file run about to start is held for one look at the other computers (seconds). A run that has started but only waits behind another episode's heavy step can go as well (`QueueRunner.end_waiting`). **Not yet run between two real computers.**
- **Line-up's bar (T2):** measuring the captures fills 92 % of it; it kept half for a second look that takes seconds. With frame maps made during the download it had also gone back from 90 % to 0. Its messages say what it does ("Measuring capture P1 (4 of 5)").
- **One failure looks like one (U1)** and **a cut-off step no longer says "running" (U2):** `workflow/stepstate.py` reads a saved status for the screen; the Progress table, stage strip, episode list, All episodes and the status other computers see use it.
- **Reviews tab (U3):** "Also waiting for you: S03E17 — ..." with links; the empty page speaks of this episode only.
- **Internal names:** `step_help.plain` turns step ids, recorded values and files in messages into the names on screen (Queue, Progress, banners, notifications). The log keeps the original. Files and values has readable names. Orc's "expected one Loaded line per capture" now names the captures not read.
- Full suite on Linux: 1661 passed, 3 skipped; ruff passed.

## CP307 — times left learned from earlier runs; two gaps in automatic sending (2026-12-24)

- **Owner:** "Yes" to the better time estimates (T2-T4). ADR 0037, with the replay on the logs.
- **Owner:** "Confirm that machines opted into the auto-transfer will automatically accept transfers." They do. Two gaps closed: an open question about another hand-off held the automatic one up, and a hiccup of the shared folder during the takeover was not tried again.
- **Owner:** "How are two-part/dual episodes handled by the auto-transfer approach?" Never sent. That was decided by whether both parts were on this computer; it now goes by the episode's own record, so a part whose other half has gone is not sent either. Same for the sides of a film.
  Owner: "Two-part episodes should stay on the originating machine for now."
- **Owner:** S02E04's files were arriving on the Legion "but an episode entry isn't in the episode list". Reproduced with a note `removed-from-list.json` left from when a computer had the episode before: taking an episode over did not clear it. It does now, a note older than the takeover is ignored and removed, and the list says "files arriving 27%".
- **Owner:** S02E06 read "Stopped at Encode video: the run was interrupted; run again to continue" while the app waited to update: "that's the update pause - make that clearer". The Progress tab, the episode list and the queue now say that the app updates itself, what it waits for, and that the run goes on by itself. When the pause happens is unchanged.
- Full suite on Linux: 1674 passed, 3 skipped; ruff passed.

## CP308 — both parts of a two-part episode go to a faster computer together (2026-12-24)

- **Owner:** "Make recommendations for how the move-together version would work", then "Proceed" on the plan (project doc `claude/PLAN-PAIR-AUTO-SEND.md`, ADR 0038).
- **Part II's place on the DVD, fixed first:** whether both parts read the same DVD was decided by comparing paths. A hand-off can bring the DVD into each part's own folder; Part II was then searched against the whole DVD. `dvdcopy.same_dvd` compares the files (recorded hash, else size and head/tail hash, else the name when one is gone). Found by reading the code, not in a run.
- **Order here:** Part I stops after combining when a computer would take both; Part II is combined ahead of its turn (`QueueStore.ahead`, not saved); then the question is asked again. Nobody: Part I goes on, Part II waits as before.
- **One offer, one answer:** `Services._pair_offer` counts both parts; `handoff_both` hands off both or neither; the records carry `together`. The receiver answers when it sees both. An older version is passed over (`auto_share_pairs` in the shared status).
- **Files:** Part II's files come after Part I's, and the DVD they share is a second name of the same file where the drive allows. Neither part starts before all files of both are there; the sender deletes nothing before the receipt for both.
- **By hand:** "Send both parts of this two-part episode" in the hand-off window, ticked; the other computer is asked once; taking back one takes back both.
- **Not yet run between two real computers**: tested with two profiles, a shared folder and the real file server on one.
- `test_pause_button_drives_the_engine` could lose a race with its own tiny run; it holds the run now.
- Full suite on Linux: 1704 passed, 3 skipped; ruff passed.

## CP309 — README up to date; the project is GPL (2026-12-24)

- **Owner:** "Make all the recommended updates; all the work we've done is GPL."
- **README:** three things were wrong since CP250: color is converted for DS9 and Voyager by default (CP290), "Run to delivery" is "Make the finished file", and the run goes on while a review waits (CP305). Added: what has and has not been tried on real discs, PAL, sides, filled sound gaps, work between computers, sizes and times, the folder per series.
- **Screenshots:** Progress taken again; a review (S02E13's moved 5.1, whose two edits do not line up) in place of Settings and About, which are removed. From the owner's debug bundles, no media: the review's chart was drawn again from its report, the finished file is marked as present. No frame of a program is shown.
- **License:** the owner said GPL and named no version. Chosen: GPL-2.0-or-later, because TIVTC, MVTools, mvutensils and znedi3 are GPL-2.0 and akarin is LGPL-3.0; "2 or later" fits both. `LICENSE`, `pyproject.toml`, the README, Help › About and AGENTS.md say so, and a test keeps them the same.
- **Bundled plugins:** `vendor/vapoursynth-plugins/README.md` says where the source of each GPL and LGPL version is; akarin's wheel has no license text, so it is in `licenses/`.
- **Checked:** the scripts of ds9redefined (that repository states no license) were compared with this one line by line: 7 of 1,347 longer lines are the same, all everyday Python (`except FileNotFoundError:`). Nothing of it is included.
- Full suite on Linux: 1705 passed, 3 skipped; ruff passed.

## CP310 — a transfer is shown on both computers; where an episode that came over stands (2026-12-24)

- **Owner:** "Similar to the transfer status visible on a machine receiving an episode transfer, match the info on the sending machine as well for further visibility."
- **The sending side** knew only single files. The receiver now says with each file how much of the whole it has (`X-FSTK-Progress`), and `MediaServer.episodes` makes one transfer of it, with the same amount, speed and time left. Shown as "files being sent 27%" in the episode list, in the banner (which covers no other message, and stays closed once closed), in the warning when the app is closed, and as "sending" in the shared status. With a receiver on an older version, only the files asked for so far are counted.
- Sending does not make a computer count as busy for automatic sending.
- **Owner** (M5 Mac, S02E04): "the label in the episode pane incorrectly labels it as downloading". It came combined from the Legion, so Download never ran there, and the label named the first stage not done. `overview.current_group`: the stage that runs; else the first one not done, leaving out leading ones that never ran here. The strip marks those as done, and its tooltip says that was before the work started on this computer. This also held for episodes added from a folder.
- **Automatic sending worked between two real computers for the first time:** S02E04, combined on the Legion, was offered at 23:01:07 UTC, taken by the Mac 22 s later, complete and removed from the Legion at 23:04:44. The two parts of a two-part episode have still only been tried with simulated computers.
- Full suite on Linux: 1711 passed, 3 skipped; ruff passed.

## CP311 — deep analysis 4: a silent 5.1, saves that clash, one way to start tools, real picture checks (2026-12-25, ADR 0039)

- **Owner**, on `claude/DEEP-ANALYSIS-4.md` and the four checkpoints proposed for it: "Do 1-4 all in one commit instead of four".
- **A 5.1 that goes silent partway (fault 1).** Reproduced: with half a DVD, `render_51` wrote a track of full length, silent in its second half, and reported success. The check after it left the silent part out as too unlike to compare. Now a source that ends more than 0.5 s early stops the step with the time reached and what FFmpeg said. Silent stretches of 2 s or more where the LaserDisc has sound go to review, and 10 s or more stop the step when the DVD's own stereo has sound there.
- **Files finished before:** Run › "Check the sound of finished files…" (`fstk check-sound`) compares both tracks and changes nothing. The last 2.5 to 6 minutes of all 61 finished files on V: were read from the Legion on 2026-12-25 (a DVD that ended early leaves silence to the end). 59 have a 5.1, and none has the fault. S04E03 and S04E04 have no 5.1.
- **Saves (faults 2 to 4):** two steps that end together both save the manifest, and a lock left by a crash is taken over; two windows that change the queue at the same moment lose nothing; a run's state is saved again for about half a minute when the disk refuses. The job locks and the queue-runner lock are unchanged.
- **Starting tools (fault 5 and B):** `process.Stream` for tools read or written block by block. The frame reader, the lossless writer, the 5.1 render, the resampler, the DVD subtitles and 7-Zip can now be canceled while the tool hangs, and are logged. The priority is set after the start, not in the child. Short tools are noticed as finished sooner (first look after 0.01 s instead of 0.2 s).
- **Versions (fault 6 and D):** pyproject.toml limits mvutensils to what vsjetpack 2.2 takes; the launcher waits for `LOCK.json` and stops without it; the check before a run asks for the versions pyproject.toml asks for (a test compares them).
- **Queue (C):** what may start is worked out without the lock that the window needs for a click.
- **Stages declare their tools**, and a test compares that with the calls they make. The stage reference lists them (it was also out of date about which steps run beside others).
- **GitHub (H):** new job `picture-chain`: a QTGMC repair through the real VapourSynth on each system, with the plugin versions users get. `weekly.yml` runs the same with the newest ones allowed. The unit tests also run on Python 3.15. Tried here on Linux with both plugin sets.
- Left for later: the split of the largest files (E), F, G, and the rest of A.
- Full suite on Linux: 1777 passed, 6 skipped; ruff passed. On Python 3.15 (beta 4): 1775 passed, 6 skipped. The picture chain with the real plugins: 3 passed.

## CP312 — canceling a hand-off (2026-12-25, ADR 0040)

- **Owner:** "We need a mechanism for cancelling handoffs". A hand-off could be taken back only before the other computer accepted it, and an automatic one is accepted within seconds.
- **Episode › Other computers › Cancel the hand-off…** on both computers, and a button in the banner while files are copied. The other computer stops its copy, deletes what it received and answers; then the episode carries on here. Rules in `workspace/handoff_cancel.py`, what the window asks and says in `ui/handoff_cancel.py`.
- Refused by the other computer when it has begun to work on the episode; possible there, where it asks first. With no answer the episode can be taken back without waiting.
- A canceled episode is not sent automatically again until somebody hands it off by hand.
- Fixed with it: an episode removed again on the computer that took it over could not be taken back; an acceptance and a take-back at the same moment left it on both computers.
- The banner's buttons are no longer made anew every two seconds while the figures of a copy change: a click could be lost.
- **CP311 on GitHub:** all system and picture checks passed (Windows, Mac, Linux; Python 3.15 on Linux) except the Linux tests on Python 3.12, where one new test looked at a process that ended between two looks. Test fixed. It was the first real run of the new way of starting tools on Windows and the Mac.
- Tried with two simulated computers only.
- Full suite on Linux: 1799 passed, 6 skipped, and one test added after it; ruff passed.

## CP313 — a hand-off no longer deletes the only copy (2026-12-25, ADR 0041)

- **Owner:** "It seems like LenovoFlex deleted the captures for S02E08 and only transferred over the DVD to Minty". True: 386 GiB, five captures, not combined yet. Minty's capture folder is the Flex's drive over the network; it found the Flex's files there, confirmed them as its own, and the Flex deleted them. S02E08 has to be downloaded again.
- The receiver now records what it copied itself, and the sender deletes a folder only when everything in it that the other computer needs was copied. Otherwise the folder stays and the message says why.
- A receiver does not confirm to a sender with an older version while a file was only found, not copied.
- Canceling a hand-off had the same mistake for a drive that came back between the takeover and the copy: fixed.
- Tried with two simulated computers that share a drive under two names (`tests/integration/test_same_files.py`); the first of them failed before the fix the way S02E08 did.
- Full suite on Linux: 1808 passed, 6 skipped; ruff passed.

## CP314 — prepared means combined, and it goes on by itself (2026-12-25, ADR 0042)

- **Owner:** the combined master is made in "Download and prepare", so that an episode is ready to move when that ends. Then a free, faster computer gets the master and what belongs to it, not the captures, and adds "Make the finished file" to its queue; when this computer is the fastest, it adds it to its own.
- `stack-render` is the last step of the intake plan. The delivery plan keeps it and takes the master over from intake without reading it (`Engine._carry_master`).
- `AutoShare.prepared` queues the finished file when intake is done; the queue's `gate` now looks for a faster computer before every finished-file run, not only with the second setting. It applies with "Send episodes to a faster computer…" on.
- Not by itself: no DVD choice (asked for, then it goes on), finished work that would be replaced, the other part of a two-part story not prepared.
- **Found on the way, fixed:** a master was reused after a capture was added when the number of frames was the same. Analog and AC-3 sound without a DVD is read from beside the captures after combining, but the captures counted as no longer needed. A step taken over twice (from run to run to run) ran again.
- **Owner:** "get rid of the one download at a time default rule, it doesn't seem to be helping". Off by default, also where the old default was saved. The setting stays in Settings > Processing.
- Tried with simulated computers and a stand-in for Orc; not yet with a real episode.
- Full suite on Linux: 1824 passed, 6 skipped; ruff passed.

## CP315 — captures sent before combining, for new episodes too (2026-12-25, ADR 0043)

- **Owner:** asked whether full downloads still go to computers with the flag. They did not for new episodes: CP314 combines in the first part, and sending was only asked about after it. "Let's do it".
- Combining is now the last step of intake, after the sound choice. Just before it the run asks (`AutoShare.decide`, `Services.lined_up`); if a flagged computer has room and is done sooner, the run ends there and the captures go. Asked again while the step waits for the heavy slot and when a stopped run starts again.
- Tried with simulated computers, and the ending of the run with the real queue and engine; not yet with a real episode.
- Full suite on Linux: 1834 passed, 6 skipped; ruff passed.

## CP316 — a window that does not wait for the network (2026-12-25)

- **Owner:** "I'm running into mild app responsiveness issues on Minty". Minty's captures folder, shared folder and app folder are on other computers' drives. The bundle sent was 151 bytes (attached while it was being written), so this rests on the Minty bundle of that morning and on measuring a simulated Minty.
- **Showing an episode** asked the captures folder 18 to 30 questions on the window's thread. With 20 ms an answer a click took 671 ms, now 37 ms; a refresh 613 ms, now 18 ms. New `ui/seen.py`: asked on another thread, waited for 0.15 s at most, shown again when a slow drive answers with something new. What deletes still asks the drive itself. The other computers' state of an episode was waited for up to 1.5 s: the same now.
- **Starting the keep-awake helper** held the window for 67 s, 21 s and 36 s on 2026-12-24, while files were copied to a network drive (`hang-watch` in the log). It runs on its own thread now (`keepawake.Keeper`).
- A refresh showed the selected episode twice: once now.
- The log notes stops of a second or more, in one line with the place, the same place at most every 10 minutes (it was 10 s and more only).
- A debug bundle gets its name only when it is complete.
- Full suite on Linux: 1840 passed, 6 skipped; ruff passed.

## CP317 — work stopped for disk space goes on by itself (2026-12-25)

- **Owner:** "Yes" to fixing it. Legion: S02E12's "Combine captures" stopped for disk space at 22:30 UTC while the download of S01E03 kept about 350 GiB. The download went to the Flex, 365 GiB came free, and the episode stayed "blocked" with nothing else to do until someone pressed Refresh. (The exact message was not seen; the figures come from the shared status.)
- Every minute, off the window's thread, the window compares the figures of each such message with the drive (`Services.space_is_back`). What fits is planned again and waits in the queue again, in queue order. Two items that fit only one at a time do not both start. An item put back is not put back again within 10 minutes. Nothing happens while the queue is stopped, in another window, or for an episode handed to another computer.
- The banner says it in words ("Combine captures waits for disk space: it needs 39 GiB on Z:, where 372 GiB is free, 350 GiB of it kept for other work … It goes on by itself once there is room.") with a "Check again now" button.
- Unpacking a digital-sound file without room uses the same message, so it goes on by itself too.
- Full suite on Linux: 1848 passed, 6 skipped; ruff passed. Tried with the real queue and engine and a drive of made-up size; not yet on the Legion.

## CP318 — pause per episode, downloads per drive, no slow file work in the window (2026-12-25)

- **Owner:** "We're getting a lot of (Not responding) on Windows on Legion and LenovoFlex today", "Pause/Resume needs to be per-download / per-episode", and of the proposals: "Just do these". What the logs showed, and the decisions: ADR 0044.
- **Pause** belongs to one run: `tools/process.Cancel` carries the switch, `pause_of` finds it, a tool of no run is never paused. A paused run lends the heavy step's turn to others and takes it back in its turn (`HeavyGate.lend`/`take_back`). Pause and Resume are on the Progress tab, in the menus (the shown episode) and on the Queue tab (the selected one); the queue saves it. A paused episode is not sent automatically.
- **Downloads:** Settings › Processing › Downloads: one episode at a time on each drive (default), one at a time, all at once. The old check mark is retired, also where it was on.
- **The window:** `ui/background.py` (`ask`, `Latest`, `waiting`). The add-episode window shows the list at once and fills in "On this computer" and "On other computers"; the hand-off window opens before the size is known; the files of a hand-off are read in the background, by hand (a small notice) and automatically (the episode can still be kept here meanwhile); the Queue tab's space line and Refresh; free space after a removal. The size of a hand-off no longer reads the files, also when the app looks for a faster computer. The shared folder is listed once for all episodes, not once per episode. The app's parts load in the background after the start.
- `machines_view.load_async` uses the same code: its thread could be the last to let go of a window's object, which crashed one test run in five here with the first version of `ui/background.py`.
- Measured with 30 ms added to every file call: the add-episode window opened in 28 s with 914 questions on the window's thread before, in 0.1 s with none now.
- Full suite on Linux: 1864 passed, 6 skipped; ruff passed. Not yet tried on the Flex or the Legion with a busy disk.

## CP319 — a combined episode goes on by itself; lighter use of the shared folder (2026-12-26)

- **Owner:** "Legion accepted a post-stack transfer from LenovoFlex, but it's refusing to start work because it thinks it needs to do a download"; before that, S01E03's hand-off took minutes to show up on the Legion.
- **S01E03 on the Legion.** It came combined and without a DVD choice. Its finished file could not be planned, which was only said in the log, and choosing the DVD later started nothing. "Add to queue: intake, then delivery" then queued a real intake: 454 GiB to download again, behind S01E08's download on the same drive, with the finished file held behind it.
  - The finished file now takes its place in the queue at once and waits there for the DVD choice, also across a restart (`Services.dvd_wait`). The same for an episode prepared here.
  - "Add to queue" no longer offers Download and prepare for an episode that came combined. One already in the queue ends as done, and what waits behind it starts (`Services.nothing_to_prepare`, `QueueRunner._already_done`). Tried with the Legion's own records from the bundle. Asking for it in the episode's menu still downloads it again, after a question.
  - The queue's menus use the buttons' names (Download and prepare, Make the finished file).
- **A hand-off is read first.** The doorbell names the episode: only that one is read (`SharedTree.rung_for`), then the rest.
- **Looks no longer pile up** (`background.Lane`): the questions asked every minute run one after the other, and one that still runs is not asked again.
- **Fewer steps for each question:** the shared folder was checked, and this machine's heartbeat written, before every question to it. Now every 5 minutes. A status file is read without asking first whether it is there.
- **A first click reads nothing from the app's folder.** PySide looks into a part's file when an `import` statement first names it; `importlib`, used in CP318, does not count as one.
- Full suite on Linux: 1871 passed, 6 skipped; ruff passed. Not yet tried on the Flex or the Legion.

## CP320 — the apps tell each other directly what changed (2026-12-26)

- **Owner:** "Is there a stronger direct peer-to-peer connection setup we could enable between sessions on different machines…", then "get started on the bigger networking project for CP320". Decisions: ADR 0045.
- `workspace/link.py`: `OwnFolder` (this computer's shared files, written here first and copied to the shared folder behind it), `Mirror` (a copy of another computer's), `Link` (asks the others, answers them, both signed). The media server carries it (`POST /fstk/v1/link`). `SharedTree.folder_of` decides where a computer's folder is read.
- **In the window:** a hand-off is asked about when it is made. The sender's log says when the other app has it, or after 15 s that it does not answer and that handing it off again does not help. The computers table has a "Connection" column. Settings › Folders has a switch, on by default.
- **Without the shared folder:** a test makes every access to it fail; hand-off, decline, taking back and the computers' status still work, and the shared folder gets it all when it answers again.
- An intake stopped for disk space does not start again by itself when its episode came combined (S01E03 on the Legion had begun one under CP318).
- **Measured** with 0.3 s added to every question to the shared folder, two computers and 45 episodes each of two older ones: a hand-off arrived after 23.9 s with CP319 and after less than 0.1 s now; the sending window was busy for 18.6 s, now less than 0.1 s. The shared folder had it all after 13.3 s.
- Full suite on Linux: 1882 passed, 6 skipped; ruff passed. Not yet run on Windows or the Mac, nor between two real computers.

## CP321 — S02E13 failed its final check on the Mac (2026-12-26)

- **Owner:** "Before we push anything to github, let's stamp out this Mac issue". The finished file failed twice, with "between-track sync" and "retime output gaps". Two separate faults, neither special to the Mac.
- **Between-track sync: the check read the sound wrongly.** FFmpeg's seek starts at a packet of the picture, and each soundtrack with its own next packet. With FFV1 every picture can be sought to, so each track began up to 80 ms late, by its own amount. H.265 hides it: its seek goes back to an earlier key picture. A made-up file in perfect sync: 44 ms rms as FFV1 (limit 40; S02E13 had 41.5), 0.1 ms as H.265. `ffmpeg.exact_cut` seeks to 3 s before and decodes up to the wanted moment: 0.1 ms and 0.0 ms. Used by `pcm`, `pcm_f32` and the A/V review clips. The limits are unchanged.
- **Retime output gaps: a real error in the 5.1, 33 ms for 9 s at 21:16.** After a 1.04 s cut the next segment fitted for 6 s, then the match slipped by 30 ms for 2 s, then it fitted again. `refine_gaps` took the 2 s for a segment of its own, which then began at the cut. A run now counts as a segment only when the first line does not fit after it, nor the second one before it. The pattern was measured on S02E13's own soundtracks, from the file delivered on 2026-12-03, which has the same 33 ms there; the whole retime step was not run on them.
- S02E13: "Restart from here" on "Retime DVD 5.1 + subtitles onto the LD timeline". The picture is not encoded again.
- Made on CP319, without CP320, so the Mac can have it first.
- Full suite on Linux: 1879 passed, 6 skipped; ruff passed. Not yet run on the Mac.

## CP322 — what the tests on GitHub found in CP318 and CP320 (2026-12-27)

- **Owner:** S02E13 passed on the Mac with CP321 (14 of 14 checks, sync 0.3 ms rms, the false edit is gone); "go ahead and push it". The run on GitHub failed on all three systems, each time in one test, and hung on Linux with Python 3.15.
- **A hand-off could arrive before its files** (Linux; CP320). `Link` notes what changed, then reads each file again to send it. A status written in between went out under the old one's name, before the snapshot it names. The same on the way into the shared folder. A file that is newer than the last look now waits for the next one, which follows at once. A test makes this happen every time.
- **Two downloads to one drive** (Windows; CP318). Between the start of a run and the moment the engine has read its steps, its download did not count, so the next one to the same drive could begin beside it.
- **Tests only:** the shared Archive line in `test_lanes` keeps its speed also where a sleep takes longer than asked (Mac); an app that closes may cut the line under its last answer.
- **The hang is not explained.** Python 3.15.3, FFmpeg 8.0.1, one test process and one `ffmpeg` left over. Not seen again here with 3.15 beta 4: the full suite with and without this checkpoint, the FFmpeg tests three times with that FFmpeg, and 6,400 cuts with `exact_cut`. The runs on GitHub now stop a test after 5 minutes, name it and show where it stood.
- Full suite on Linux: 1892 passed, 6 skipped; ruff passed.

## CP323 — S01E08: the next scene's 5.1 began 1.6 s early at 3:03 (2026-12-27)

- **Owner:** Legion bundle (CP321), "retime output gaps". The check was right: the one edit it named was cut in the wrong place. Not the fault of CP321.
- **What happened.** The LD has 1.6 s of black between two acts that the DVD lacks. The first segment fits exactly until the music has faded (228.5 s in the LD's sound), the second from 230.8 s. In the quiet between, the DVD's next scene, lying 1.6 s early, seemed to match the LD again: both rise. `locate_switch` compared the two lines everywhere, also inside the fill, and cut at 232.0 s.
- **Fix.** For a fill the cut is now where the first line before it and the second line after the fill match best together. What the scan says inside the fill does not count, since the LD's own sound plays there.
- Checked with S01E08's own sound, the whole episode through `build_map` old and new, output put together from mono copies: 275 ms off before the edit with the old code (the app had measured 240), 0.2 ms with the new. One of the three other fills moved by 0.25 s, the rest stayed. All edits within 3 ms.
- S01E08: restart at "Move DVD 5.1 and subtitles" (stage Audio). Restarting only the check cannot help: it reads the same 5.1 again.
- **GitHub, CP322:** Windows, Mac and Linux passed (the Mac job once found no free machine and was started again). The hang on Python 3.15 did not come back; still not explained.
- Full suite on Linux: 1895 passed, 6 skipped; ruff passed. Not yet run on Windows or the Mac.

## CP324 — a DVD 5.1 that does not line up is stopped where it is made (2026-12-27)

- **Owner:** "Yes" to both changes proposed after S01E08 failed its final check a second time. The first was also found independently in the project's `FINDING-LOGS-2026-12-27` (item 1).
- **The 5.1 step's failed check waits** (`DvdRetime.must_be_reviewed`), also with "Skip human reviews" on. It was waved through, and the final check, which takes such a 5.1 only with a person's approval, refused the finished file (S01E08: 77 minutes later). The picture is still encoded meanwhile, as without the setting. A 5.1 already waved through by an older version stands. ADR 0031 and the setting's tip say so.
- **The banner's button.** When the final check failed on "retime output gaps", it says that checking again does not help and offers "Restart from “Move DVD 5.1 and subtitles”". Before, "Restart from here" ran the check again on the same 5.1. A run that did not make the 5.1 itself keeps the old button. Also right after a queue run, which gave no button at all.
- **Why S01E08 failed twice on the Legion:** the 5.1 was made again at 14:04 by CP322; CP323 was in the folder but the window restarted into it at 14:07. An update of W: cut off by a time limit had left half a DEVLOG there, and the window took it for a version ("CP120") and restarted at 14:01. Updates of W: now run to their end, detached from the time limit.
- S01E08 passed its final check with CP323 at 15:02.
- Full suite on Linux: 1898 passed, 6 skipped; ruff passed. Not yet run on Windows or the Mac.

## CP325 — the test of several downloads at once keeps its own time (2026-12-27)

- **GitHub, CP324:** Linux passed (Python 3.12 and 3.15), the picture chain passed on all three. Windows and the Mac each failed one test, the same one: `test_lanes::test_a_whole_item` (Windows: 1891 others passed; Mac: 1896). The app is not at fault.
- The test measures the speed of a made-up Archive for 0.2 s. The computers on GitHub stand still now and then, so a third file looked 14% faster on a shared line (Windows) and a fourth slower on lines of its own (Mac). CP322's correction only made up for sleeps up to 50 ms late.
- `Lanes` now gets a clock that the delivered data moves. With coarse sleeps and random stalls of 50 to 250 ms the old test failed 3 of 20 runs, the new one none of 12, in all three variants.

## CP326 — the test of early work beside a combine waits for the work to begin (2026-12-27)

- **GitHub, CP325:** the corrected download test passed. Linux with Python 3.12 passed; Windows and Linux with 3.15 each failed one other test, the same one: `test_early_work::test_nothing_is_lined_up_from_a_drive_being_combined_from`. The Mac jobs found no free machine and never started.
- The test looked after exactly one second whether the first capture's sound was being decoded. That begins after 0.1 s here; with six busy processes and random stalls after up to 0.8 s (60 starts each). The delays spread with the load and do not gather at one second, so no missed wake-up in the app. The test now waits for the first decode, then 0.8 s more for what must not happen.
- The whole suite once on a computer made slow (two busy processes beside four test processes, coarse sleeps, random stalls of 50 to 250 ms): 1898 passed, 6 skipped. ruff passed.

## CP327 — S03E04 "Equilibrium" from the uploader's ready-made stack (2026-12-27)

- **Owner:** "Add it to the app", after DS9: Redefined was seen working on S03E04, which CP173 had to refuse: its Archive item holds S02E04's captures.
- `catalog/readystack.py`: an episode whose own item holds another episode's captures is offered from the uploader's season item (`DS9-S03-LaserDisc-1-of-3`), only its own three files (76 GiB). It runs as one capture, labeled ST1. Only S03E04 is affected; every other episode is still stacked by the app from its captures (owner, 2026-12-12).
- **Names:** the stack is `…-Equilibrium-v2.tbc`, its sound `…-Equilibrium.efm`. The app finds a sound by its picture's name, so both are saved as `…-Equilibrium-ST1.*`; `RemoteFile.remote` keeps the Archive's name for the request.
- **The sound is another capture's, not the stack's:** in 164 of the uploader's 166 stacks the EFM is byte for byte one capture's. Measured against the stack's picture on three episodes, that capture begins 10 or 20 fields earlier or 12 later (S03E08's changes to 60 on the way). With a DVD the app measures the start. Without one it would stop, S03E04's sound being 14 fields longer than its picture. The picker says that the DVD is needed.
- A project kept from before CP173 and removed from the list is pointed at the stack when the episode is added again; the refusal of the wrong item says so.
- **Checked on the Archive's own files:** the list and names; the whole sidecar (166,260 fields, none missing or out of order; 305 dropouts in 129 fields; median 42.9 dB, S04E03's one capture 38.8); six frames, which show "Equilibrium". Not yet run: the download, Orc on the stack, the sound against the DVD.
- Full suite on Linux: 1905 passed, 6 skipped; ruff passed. Not yet run on Windows or the Mac.

## CP328 — frames that cannot be recovered are redrawn by RIFE (2026-12-28)

- **Owner:** "a single interpolated frame makes the most sense instead of holding an existing frame longer", "Earlier versions of the app had this - it's time to re-introduce", and "Yes" to adding RIFE and filling single missing frames. Decisions and measurements: ADR 0047.
- `media/rife.py`: RIFE 4.25 on the processor through `ncnn` (a pip package for Windows, Linux and the Mac; every computer's environment is updated once). The model ships in the app. Same pictures as `rife-ncnn-vulkan` to its 8-bit rounding, about half a second a frame here on two cores. It draws the frames for "Redraw" in Frame fixes and its preview; where it cannot run MVTools does, as before, and the report says which.
- `stages/missingpictures.py`: a picture that every capture lost, by Orc's own frame maps, is redrawn in the finished frames that show the hole, and the report lists it as an automatic fix. A cut, more than two frames in a row or no good frame beside it: left to a person, and said.
- **The check called the program's own black frames missing.** S03E17 frame 53179 is black for one frame after a white flash; five captures have it. When several captures together have every picture of the disc, such a frame is no longer flagged. With one capture it still is.
- **It will rarely act:** in the records of 14 episodes no picture was missing from every capture.
- Real picture chain with VapourSynth and RIFE on Linux: one lost picture at each of the five pulldown positions, with and without a QTGMC repair around it. The hole is redrawn to within 4 of 255 of the real picture and every other frame is the same bit for bit. The picture-chain job on GitHub now runs this too.
- Full suite on Linux: 1922 passed, 11 skipped (5 of them the new real-chain tests, run apart: passed); ruff passed. Not yet run on Windows or the Mac: RIFE on Apple Silicon is owed.

## CP329 — an SSD takes several downloads at once (2026-12-28)

- **Owner:** "Let's undo the one-download-per-drive if the drive is an SSD."
- `workspace/drivekind.py` asks the system what a drive is: Windows whether seeking costs it time, macOS `diskutil`, Linux `rotational` (through partitions, encryption, LVM and RAID). A drive that says it is an SSD makes no episode wait. Everything else, network drives and USB cases that do not say among them, still takes one at a time. The log names each drive's answer once.
- Settings › Processing: "One episode at a time on each hard disk (recommended)" is still the default; the other two choices are unchanged. "Start anyway" on the Queue tab still starts one beside another.
- Full suite on Linux: 1927 passed, 11 skipped; ruff passed. Later the same day: Windows named the Legion's Z: as an SSD, and downloads ran side by side there; the tests passed on GitHub's Windows, Linux and Mac (with CP328: RIFE runs on Apple Silicon). A real Mac's answer about a drive is still to be seen.

## CP330 — every redrawn frame can be seen (2026-12-28)

- **Owner:** "Where am I able to review frames generated by RIFE for each episode?" A frame the app had redrawn by itself was only a line of text in the episode report. "Proceed" to a list of them.
- Sync check and approval has a new tab, **Redrawn frames**: every range that a fix replaced, chosen by the app or by a person (redrawn, copied region, DVD), with the time, the method and the reason. The chosen frame is shown as captured beside as redrawn, with the real frame on either side one click away, and "Play this moment" plays the finished file from two seconds before.
- `stages/redrawnpictures.py`: "Apply your frame fixes" keeps the pictures as JPEGs in `reports/redrawn-<run>`, so they go along with a hand-off and stay when working files are deleted. Of a range over 48 frames, 48 spread over it. If they cannot be kept, the step says so and goes on. The debug bundle leaves them out.
- Episodes made before this have no pictures; the list says so. The app's Interpolated treatment of video-shot scenes is not in the list: it has its own previews.
- **The episode report failed S01E05 on the Mac over a rounded number:** the shape 100337:76719 is written into the file as 17:13, 0.012% away; the limit was 0.01%. It is now 0.07%, about half a pixel of picture width: a file can only name shapes with terms up to 255. The file itself was right.
- Full suite on Linux, the real picture chain with RIFE included: 1942 passed, 2 skipped; ruff passed. Not yet run on Windows or the Mac.

## CP331 — flagged frames are shown, and only those worth a look (2026-12-28)

- **Owner,** on S01E10's Frame fixes tab: "I'm not sure how to actually preview the problem frames here", "if the user is being asked to review or make a decision on a visual item, it needs to be visually displayed to them in a cogent way" (now a rule in `AGENTS.md`), and "All of the identified frames in "Worst moments" look absolutely fine; it would be good to know WHY".
- **Why they were listed:** the check marks spots that differ from both neighboring frames while those agree. The app repairs what it can; a spot whose surroundings do not match, because the picture moves, is refused. Refused spots ranked first, so the list was mostly movement. All 24 of S01E10's, looked at in an earlier encode at full size: hands, poles, glitter, ship lights.
- `measure.dropout_strength`: a left-over spot counts as a likely dropout only when it stands out from the lines above and below (a dropout hits one line of one field), clearly more than the picture around it varies, is at least 8 pixels long, and is not found a little to the side in the next or previous frame. On 72 frames of S01E10 none of 2,343 spots passes; of streaks drawn into the same frames, 95 % of those 15 pixels or longer that the check marks do. 27 spots in 40 random frames of S02E04 and S02E09: none passes. The limits were set on S01E10. No real left-over dropout has been seen by it yet.
- The report lists likely dropouts (plainest first), QC's intervals and sound defects. Repaired spots are no longer listed. Movement listed by older reports is left out, and the tab says how many. **What the app repairs has not changed.**
- **New tab "2. Flagged frames"** in place of "Worst moments" and "Frame fixes": the flagged frame between two frames on either side, read from the finished file, the spot enlarged, and one button per choice. A chosen redraw (RIFE) or copied spot is shown beside it at once. A click opens a large view to flip through with the arrow keys. No reason has to be typed. Choices are kept when the window closes. Ranges, the DVD and the exact preview (a job, as before) are under "More"; that preview no longer closes the window.
- "Video-shot scenes" shows five pictures of each scene.
- Full suite on Linux: 1954 passed, 2 skipped, and one test added after it, run by itself: passed; ruff passed. Not yet run on Windows or the Mac.

## CP332 — only video-shot scenes that are in the episode are offered (2026-12-28)

- **Owner,** on S01E10: "I've selected to rerun with interpolation but there doesn't seem to be a button/action to do so." The button was there ("Re-encode with these choices…"), but nothing said it was the one, and the choice would have done nothing.
- **The scene was not in the episode.** It lies in the disc's lead-in (output frames 140 to 227; the episode starts at 1202). `video_stretches` moved everything before the start to 0:00, so CP331 showed the episode's own opening beside it. No preview exists because the preview step had already seen that it is cut off. `hybrid.in_episode` now decides for the list and the preview alike.
- The episode's real opening shot is film: on the uploader's stack one field in five repeats all through it once it has faded in.
- The tab's name says how many scenes there are. Under them: whether the choices differ from the finished file, and "Make the episode again with these choices…", which asks once and wants no typed reason. The sound button is now "Rerun with sound corrections".
- Full suite on Linux: 1957 passed, 2 skipped; ruff passed. Not yet run on Windows or the Mac.

## CP333 — film and video measured shot by shot, as a report only (2026-12-28)

- **Owner,** asked whether to build the report-only detection: "Yes. The requested folder on V:\ has several episodes worth of material to draw from for the wider analysis, plus S03E04 here on the Legion."
- `media/rhythm.py`, measured inside the TFM pass of "Find the film frames"; `reports/film-video.json` (in the debug bundle). TFM's log, the plan and the picture are unchanged. Reasons, results and limits: ADR 0048.
- On the owner's masters: all 13 marked shots of S03E04, S01E12 and S01E05 (its 30p ones) found with exact edges; the app today finds parts of two. S03E04 was measured whole: nothing in the episode called video wrongly.
- Final review, "Video-shot scenes": the scenes it finds, five pictures each, "Watch", and what the app does with them today; also scenes the app treats as video and it calls film. Only runs from now on have it; nothing finished is redone.
- CP330–332 passed GitHub's run on Windows, Linux and the Mac.
- Full suite on Linux: 1966 passed, 2 skipped; one line of step help changed after it, its tests run again; ruff passed. Pushed 2026-12-28; GitHub's run: passed on Windows, Linux and the Mac.

## CP334 — caption signal is not a dropout; a file made again finishes (2026-12-28)

- **Owner:** the Mac's CP333 bundle, S01E13. No picture was wrong; three things in the app were.
- **"Likely disc dropouts" that were not.** The check looks at the uncropped picture. Of the 200 plainest of its 1,835, 199 lie in the first four rows: closed captions (line 21), which come and go. Those rows are cut off. The owner had six good frames redrawn for them, in two remakes. CP331's limits were set on frames that had been cropped already, so this never showed.
- Now spots outside the delivered picture neither count nor get repaired (`measure.in_picture`); the report says how many there were. Lists from older reports are filtered when shown. 5,423 of S01E13's 24,948 automatic repairs were in the cut-off rows and columns as well.
- **The file made again was held** for the rejection that had asked for it, although "Skip human reviews" is on, and so got no episode report; the review went on showing the old list. A rejection now counts only for the result it was given for (`ApprovalStore.status`).
- **"size … != recorded …"** compared the new file with the one it replaces. Now only a check of the same file is compared.
- The look for locks of a closed app at every start read all of the data folder four times, in the window's own thread (the Mac stood still for 10 s in it). Now once, without the folders of logs and reports.
- Full suite on Linux: 1970 passed, 2 skipped, before the lock change; its tests and those of the queue and engine run after it; ruff passed. Pushed 2026-12-28; passed on Windows, Linux and the Mac.

## CP335 — a few changed frames are made again alone (2026-12-28)

- **Owner:** "Add this to the immediate steps: Faster remakes: fixing five frames in S01E13 took about 65 minutes, because the app rescans and re-encodes the whole episode."
- "Picture quality" keeps its last whole scan and the lossless picture; a remake with other frame fixes reads only the frames around them. With FFV1 the encode is put together from the earlier one and the changed frames, and every packet is compared. Everything else, and any doubt, takes the whole way. Reasons and limits: ADR 0049.
- A remake no longer writes a second lossless copy of the episode.
- The first remake of an episode made before this version is still a whole one.
- Found on the way: the BT.709 conversion is not the same twice (up to 2 of 1,023, FFmpeg's dithering on several threads). Invisible; the test allows for it.
- Full suite on Linux: 1974 passed, 2 skipped, and one test added after it, run by itself: passed; ruff passed. Not yet run on Windows or the Mac, nor on a whole episode.

## CP336 — video-shot scenes interpolated with RIFE, by choice (2026-12-29)

- **Owner:** "RIFE does seem to be marginally smoother" (after the comparison of MVTools, RIFE 4.6 and 4.25 on seven shots of his masters), then "Yes" to: RIFE for "Interpolated", the nearest real picture where a screen switches at once, the measured scenes as choices, nothing redrawn automatically, and the quick remake for scene choices too. Reasons and limits: ADR 0050.
- Final review, tab "Video-shot scenes": one list, the measured scenes and what the older look adds, each with its pictures, a side-by-side preview and the choice. An episode finished before this version has a "Make the previews" button there.
- "Interpolated" no longer goes into the encode script. `frame-fixes` lays the drawn scene over it, so a changed choice starts there and not at `video-trim`.
- The quick rescan reads its frames as a stream now (a scene is hundreds of frames; before, all of them were held in memory).
- Found on the way: an episode with nothing at all to repair got an empty repair list, which counted as missing and would have held it before `video-trim`. It is written with a line of text now.
- Full suite on Linux: 1988 passed, 2 skipped, 1 failed: the step-help test said RIFE is not in use, which was true until now; corrected and run again: passed; ruff passed. Not yet run on Windows or the Mac, nor on a whole episode.

## CP337 — the review window shows every frame under its own number (2026-12-29)

- **Owner**, with two screenshots of S01E17: the same broken line in 28784 and 28785 (also 17820/17821 and 20562/20563). The file has it in the first of each pair only; the window showed that frame twice.
- **Cause:** the finished file's AAC sound starts at -23 ms, half a frame before the picture. FFmpeg 9 (Legion) filled the gap by giving one frame twice, and every frame after it stood under a number one too high. Older FFmpegs (4.4 and 6.1 tried) count `-ss` from the start of the sound and gave every frame one too early.
- **What it touched:** the pictures in "Flagged frames", "Flip through the frames" and "Video-shot scenes", and the quick look at a fix there: for a flagged frame shown twice, "the frame after" was the damaged frame itself, so redraw and copy looked worse than they are. The finished file was never affected: its fixes read frames by number.
- **Fix** (`quality/look.py` `grab`): `-seek_timestamp 1` and `-fps_mode passthrough`. On the owner's file eight places gave exactly the frames asked for, with FFmpeg 4.4 and 9.0. The new test fails without the fix in both ways, with 6.1 and 9.0.
- Other findings from the same frames (lines the app refuses to repair, torn credits it does not see, false flags at a star) are open: the project's `FINDING-LINES-AND-TORN-CREDITS.md`.
- Full suite on Linux: 1990 passed, 2 skipped; ruff passed.

## CP338 — lines, dotted letters and two bad frames in a row are mended; any frame can be redrawn (2026-12-29)

- **Owner:** "Also proceed with these": the four points of `FINDING-LINES-AND-TORN-CREDITS.md`, and "make it so any frame viewed in the review can be regenerated (so in the individual frame viewer, have that option), not just the 'Spot' determined."
- **Repairs** (`quality/mend.py`, ADR 0051): dark dots in bright, still picture (credits, lit windows); dropout lines along their whole length, also in moving shots; the same spot damaged in two frames in a row. All from real picture of the same LaserDisc. The places of the dots reach the finishing script as a small lossless clip `work/dots-*.mkv` with checksums; the step's proof covers them and the quick remake (ADR 0049) reads them.
- **No longer flagged:** stars that come in at the edge, stars that flicker among others, lines that slope (a screen on the set), a clean frame between two damaged ones (the owner's 6447 on S01E18).
- **Found on the way:** random windows of six other episodes showed the first version erasing real stars (S01E13, 31990 to 32013), smearing a glittering surface (S01E13, 9765) and wiping half-drawn text on a screen (S01E18, 10978). Each has a rule and the first and last a test.
- **Viewer** ("Flip through the frames"): "Redraw this frame" for any frame, flagged or not, up to three in a row, with the result shown there; the arrow keys go on past the first pictures; "Look at this frame…" in the playback part opens it at the player's place; the pictures of a scene open it too.
- **Costs:** a kept scan from an earlier version is not used, so the first remake of an episode after this scans it all once. The scan takes some 6 ms more for each frame here, about six minutes for an episode.
- **Not done:** dots in a moving shot stay (parts of S01E18, 60838). Not yet run on a whole episode.
- Full suite on Linux: 2003 passed, 2 skipped; ruff passed.

## CP339 — credits and titles cleaned from their whole card (2026-12-29)

- **Owner**, about CP338's before and after: "Is there a way to make the text even cleaner / better?", and about the trial: "That looks fantastic, roll it in".
- **What it does** (`quality/cards.py`, ADR 0052): finds rows of letters that stand still, measures the card's exact frames, proves that it is laid over the picture, and gives every letter the middle value over the card. The echo stripes beside the letters are taken off dark surroundings. The picture behind stays the frame's own.
- **Where:** after the repairs of CP338, before the color cleanup. `work/cards-*.mkv` holds three small pictures for each card. The report has a row and a list, with the places that were left alone and why.
- **Checked** on S01E17 (40 cards), S04E05 (11) and S02E05 (17), and for false hits on about 40,000 frames of nine episodes: two in the first version, refused since.
- **Costs:** the kept scan of an earlier version is not used once more (`SCAN_VERSION` 3). About two minutes for an episode.
- Not yet run on a whole episode.
- **README** (owner): a section with moving and still "Original / Fixed" credits, line and dot repairs, stacking, a filled sound gap and the film cadence, in `docs/images/`. Real material: S01E17 through this version of the step, four captures of S01E16 (12,299 dropouts up to field 160,000, none in the same place in all four), the 24 ms gap at 1630.6 s of S01E15.
- Full suite on Linux: 2014 passed, 2 skipped; ruff passed.

## CP340 — records of finished episodes, kept with the code (2026-12-29)

- **Owner:** "let's have our runs store episode diagnostic data here (no media files, but ancillary timing, trimming, fixing files, etc. - the episode choices and blueprints). Make this a functionality that is enabled when Developer Mode is enabled. Let's also push these to github ... it can overwrite the old records ... These should NOT be deleted when an episode is cleaned up."
- **Built** (`workspace/records.py`, ADR 0053): `episodes/<SERIES>/<CODE>/` with `episode.json` and up to 20 reports, written when a delivery is finished. People, computers and folders are taken out; when a name is still found, nothing is written.
- **Filled** with 27 episodes from the debug bundles in the shared folder (`tools/records_from_bundles.py`).
- The old `episodes/DS9/S02E02` on the shared drive (a failed preparation of 2026-11-23, never in Git) is moved out of the way.
- **Ideas for new users** (told the owner, not built): compare a run with the record, show which captures and DVD it used, and offer its trims and scenes to confirm.
- Full suite on Linux: 2019 passed, 2 skipped; ruff passed.

## CP341 — a test for FFmpeg 9.1 (2026-12-30)

- CI of CP340 on Windows and macOS (FFmpeg 9.1): `test_sound_that_starts_before_the_picture_moves_no_frame` failed in its own preparation. The file is the same as before (first AAC packet at -21 ms, picture at 0); ffprobe 9.1 now gives the stream's start as 0. The test reads the packets' times instead.
- **The app** reads the right frames with 9.1 (all 55 places of that test), and nothing in it uses a sound stream's reported start. The picture chain passed on Windows and Linux in the same run.
- Test only: not brought to the shared folder while the machines are working, because a new commit there offers them an update.

## CP342 — records from the Mac (2026-12-30)

- **Seen:** the Mac finished S01E14 on CP340 and wrote no record. `stack-render.json` lists the captures' folders as labels (`path_rewrites`), only values were cleaned, so the last search found a user's name and refused, as it should.
- **Fix:** labels are cleaned as well, and that list is left out. A local copy of the app wrote into itself, where the next refresh would have removed the record: it now writes to the app folder it is made from (`localcopy.watched_root`).
- S01E14's and S01E18's records made from their debug bundles (S01E18's was written, but into the Mac's own copy of the app).
- Tests of the records and of the settings: 20 passed; ruff passed. Full suite not run again. Not brought to the shared folder yet: the machines are working.

## CP343 — frames are looked at before the encode, and again once they are made (2026-12-30)

- **Owner:** see ADR 0054. Also: "the same error frames I chose to repair still show up", and the Redrawn frames tab "doesn't allow the images to be zoomed in upon".
- **What the bundles of S01E14 and S01E18 (Mac, CP340) show:** the redrawn frames were gone from the new list. But frames he had left came back as "not looked at yet"; the list kept 2 s between places, so 61170 took the place of 61152; and S01E14's delivery was run once more after its approval, which made frames, encode and file again and brought back the whole review.
- **Built:** the review `flagged-frames` after "Finish the picture"; the look at frames made again (captured and new, at the marked spot); answers that are kept; the episode report before the final review; the large view from the Redrawn frames tab; a delivery takes over the results of remake jobs.
- **A fix that cannot be made** no longer stops the others (Legion, S01E15: frame 32219, taken for one beside a cut, blocked a remake of four places). The frame comes back with the reason.
- **Times:** a remake of a few frames has times of its own. S01E14's showed an end 70 minutes off and took 2.
- Tried with S01E17's real frames 20562 and 28784, and from the first look to the encode with the real VapourSynth on a short clip. Not yet run on a whole episode, nor on Windows or the Mac.
- Full suite on Linux: 2035 passed, 2 skipped; ruff passed.

## CP344 — the list beside the file it belongs to; a move is not a cut (2026-12-30)

- **Owner (Mac, S01E18):** "when I click "Play this moment" in the "Redrawn frames" tab, the video that plays does not include the fixed frames".
- **Cause:** the list came from the newest frame fixes, the player had the newest *checked* file. In S01E18's remake those were 37 minutes apart (fixes made 20:33, file checked 21:10); a window opened in between, or before it, showed the new list with the file from before.
- **Fix:** the list, and the frames to look at again, are those of the file that is chosen under "QC report" (`Services._fixes_report`, by time). When newer fixes were made since, the tab says so.
- **Frame 32219 of S01E15** was refused as a shot change. Owner: "the frames before and after are in the same shot". Right: the camera moves fast across leaves, and the two frames are only 0.37 alike (limit 0.6). Now each step from frame to frame is compared with the steps beside it (`frame_replace.same_shot`). On 9,000 frames of the episode with 62 cuts, 115 frames that no cut is near were refused before, 2 now; 5 beside a cut are let through where the picture hardly changes at it.

- Full suite on Linux after CP343; for this change the unit tests (1594 passed, 2 skipped) and the real remake tests; ruff passed.

## CP345 — the whole of every letter (2026-12-30)

- **Owner (S01E17, r3):** "this doesn't seem to have the intro/outro text fixes ... when I hit Play". The fixes were in the file, but about 5% of the letters' pixels were not cleaned (CP339) and went on flickering; a still frame can look clean. My check of CP340's result had looked at stills only.
- **Left out were** strokes damaged in more than half of the frames, letters where the cards before and after have one too (H, M, J, the line "Sound Mixer"), and lines of small letters under a name ("Major Kira").
- **Too much was** pieces of the scene that hold still while the card is up: patches of a face and a wall in S01E15 (frames 8647 to 8692 and others) stood still for two seconds.
- **Now** letters are told by standing in lines (`cards._whole_letters`); a card that starts with the letters of the one before is no longer taken for the same one.
- **Measured** on the cards of S01E15 and S01E17 (Legion's lossless files, read only): flicker in the letters, pixels a frame, S01E17's credits 145 to 1,367 before, 0 after by the same measure; no card lost.
- A remake does not need a new scan for this: the cards' pictures have checksums, and changed ones are encoded again. "Restart from here" on "Finish the picture".
- Owner on review: flagged frames are decided one by one; no "redraw all in this scene".
- Unit tests of the cards and the real letter, mending and remake tests passed; the full suite was run after CP343, the unit tests after CP344.

## CP346 — a frame at a cut (2026-12-30)

- **Owner (S01E18, Mac, CP340):** after a frame at the edge of a scene was refused, no other frame could be chosen; and "Use DVD frame" belongs wherever "Redraw frame" is.
- **Stuck:** the refused frame stayed in the list. A neighbor was joined with it and refused too; a frame up to three away got its message instead of its own picture. Now a choice that cannot be made is taken back with the reason (`reviews._refused`), also one kept from before; a message stays with its frame.
- **"Use the DVD frame"** is in the large view and in the tab, for every frame, with the result shown there. Without a lined-up DVD the button is gray and says why.
- **It hardly ever worked:** see ADR 0055. The old search found 2 of 54 frames beside a cut in S01E15, the new one 53.
- `Look`: what a person chose is made even when he goes on to the next frame, and nothing is made twice at a time.
- Tests: 1,602 unit tests passed, 2 skipped (Linux); new real-tools test `test_dvd_frame_fix.py` through a telecined MPEG-2 DVD; mending, letters and quick remake passed on CP345. Not yet tried on a whole episode.

## CP347 — the look before the encode opens at once (2026-12-30)

- **Owner (S01E01, Legion):** "The frame image load times are problematic", "This isn't a good user experience".
- **Cause:** before the encode the pictures come from the finishing script. S01E01's has 17,120 dropout repairs, and every place looked at set all of them up again (and once more to ask for the size), while the encode kept the computer busy.
- **Now** "Finish the picture" makes the pictures of all waiting frames ready in one go (`look.make_ready`, up to 400 frames, in `work/look`), and any other frame is read with only the repairs near it (`look.script_for`). Pixel for pixel the same (tested with the real tools).
- **Measured** with S01E01's script on a two-core machine: one place 9.8 s before, 1.8 to 2.9 s now; 22 places made ready in 6.7 s, then 0.01 s each.
- The look stays before the encode: later it would not be faster to read, and fixes would mean encoding again.
- Tests: the unit tests and the look, remake and DVD tests with the real tools passed (Linux).

## CP348 — every frame, and only current reviews (2026-12-30)

- **Owner (S01E01):** 10649 and 10650 are damaged at one place, only 10650 was flagged, and 10649 could only be redrawn, which was refused. "ALL frames should be editable".
- **The large view** has all four ways for every frame: redraw, the DVD's frame, copy the spot from the frame before or after. The spot is the one marked nearby (three frames at most) or a box drawn with the mouse.
- **Neighbors may have different fixes** as long as none is made from the other (`manual_fix.clashes`); the same side chosen for both makes one run, taken from the first good frame. A frame cannot be redrawn from one that is being mended: said with what to do instead.
- **Owner (S01E01):** after "Make the chosen frames again" the review "is still here as it originally was". A "no" to the frames now settles their look, and the Reviews tab says which frames are being made. In the log the fixes started eight minutes later: the check of the old file did not stop, then reported "QC gate failed: absolute A/V" because its sound had been cut short. The check now stops at once and reports nothing.
- **Owner (S01E17):** the "In sync" button did nothing; "unclear which reviews are current and old". The final check of an earlier file was offered while its remake ran. It is offered only for the newest file, and not while a newer one is being made (`Services.outdated`). An earlier file can still be watched, without buttons; the list of files says name, time, newest or earlier. A message about one episode no longer stands over another.
- Tests: 1,608 unit tests passed, 2 skipped (Linux).

## CP349 — the DVD frame picked by eye (2026-12-30)

- **Owner (S01E18, Mac):** frame 60885 "cannot be taken from the DVD: the DVD's picture could not be laid on the LaserDisc's"; "The user should be able to pick a DVD frame manually if one can't automatically be found".
- **The window** (`flagged.PickDvd`) opens by itself when the search fails, and from "Pick on the DVD…" in the large view: the frame on the left, the DVD's picture on the right, small ones before and after. It opens at the picture most like the frame, else at the same moment; arrow keys go one picture on, Page Up and Down one second. Repeated pictures are left out.
- **The pick** is part of the fix (`dvd_frame`, the DVD's 29.97 grid) and is made whatever it looks like (`frame_replace.lay_dvd_frame`): laid on and matched in color as well as it goes, the damage left out of the fitting.
- **The search:** with S01E18's own finished file and DVD, 60885 and 60867 are found here, wherever in the window they lie, so the Mac's failure is not explained. When the fine fitting does not settle, the picture is now laid on by whole-picture correlation or at its usual place, a second try looks 2.5 s to each side, and a failure writes its numbers to the log.
- Tests: 1,612 unit tests passed, 2 skipped (Linux); the real-tools DVD tests passed.

## CP350 — what a queued episode waits for (2026-12-30)

- **Owner (S02E04, Legion):** "reporting the wrong block reason; there is a DVD selected". The queue looked at the reason only when a place was free; both were taken when the DVD was chosen, so "choose its DVD" stayed. Nothing held the episode but the two running ones.
- **Now** the reason is looked at also then, and an episode that only waits for a place says so ("ready; starts when a running one is done").

## CP351 — Emissary's two parts, and three findings from a day on all machines (2026-12-30)

- **Two parts, one size (owner: "the second half should just inherit the first if that's workable").** Part I was cut 12/4/8/0 (748 x 480), Part II measured 16/4/6/0 and took the wider crop, so the finished Part I would have had to be made again. Measured on the real files: both pictures are about 748 columns wide, Part II's lies about 3 columns further right (another disc side). The part made second now takes the first one's size and pixel shape, laid over its own picture in steps of two (`quality.fit_crop`): Part II is cut 14/4/6/0, with two half-dark columns left at its edge. Only when more than 4 black columns or rows would stay in is the wider crop taken as before.
- The join compares how much was cut, not where, and names Part II as the part to finish again.
- **The banner** cut a reason off after 160 characters, in the middle of what to do. It now shows whole sentences (up to 420), and for this case offers "Restart from “Finish the picture”" in place of trying the join again. Also for a join that stopped with the older message.
- **Room for a finished file (S02E04).** The estimate used the plan's 110 KB a frame, whatever the format, and left the lossless working copy out: 51 GiB for what takes about 120, so the episode was sent to a drive it could not be finished on. The estimate now uses the figures the steps themselves ask room for, and the room left on a drive also counts what running episodes will still write. Limit: the sender's output format is used, not the receiver's.
- **Approved and moved (S01E15).** The finished file was moved to its library while the run went on after the approval; the run took it for changed, made and checked it again (22 min), and asked for approval again. A finished file that is gone counts as taken away when its check was just approved and no later step reads it. A run started over on a finished episode makes it again, as before.
- **Choose DVD (S02E04).** With the DVD on another computer's drive and its copy under way, the window stood still 10 s at a time for five minutes, also after it was closed: its timer was never stopped. Recording the choice and every look at the file are off the window's thread now.
- Tests: 1,624 unit tests passed, 2 skipped; the integration tests of the picture step, quick remakes, sending, sharing, joining, remux, the final check and early work passed. Not tried yet: a real Emissary Part II run with Part I's size.

## CP352 — steps still to come are not problems (2026-12-30)

- **Owner (S01E02):** "Are this frame mismatch warnings appropriate?" The banner said "Encode video is out of date: 5 frame(s) differ from …" while the restarted run was on its way to that step. The reason shown was how the encode before had gone; the join still showed why it had stopped the time before. The run itself had put both back to "to do"; the window never took that in.
- **Now** the window does so when the run has looked its steps over: such a step reads "will run again", with no old note or time, and the banner says nothing of it. Before the run begins, an out-of-date step gives the reason it is out of date, and the headline reads "To run again from …".
- Tests: 1,626 unit tests passed, 2 skipped.

## CP353 — a finished episode no longer "needs you" (2026-12-31)

- **Owner (S01E02):** "Flagging that it needs me, but there are no reviews". Emissary was done and joined. Its first run still stood in the queue as waiting for the check of a file that two remakes had replaced. The Reviews list knew that; the episode list, the Progress tab and the Queue tab went by the queue.
- **Now** such an item leaves the queue when the newer run starts making its own file, or has settled or taken over what the old one waited for; at the start of the app also those left from before. An item that waits for anything of its own stays. Its run stays in the run picker. This also ends the two rows per episode in the Queue tab.
- The Emissary join of CP351 is proven on the real files: Part II at Part I's 748 x 480, one file of 90.9 minutes with a chapter for each part.
- Tests: 1,629 unit tests passed, 2 skipped.

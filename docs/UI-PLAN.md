# UI plan: a first-time user can follow the app (owner, 2026-12-17)

Source: the walkthrough doc "FromStunToKill: first-time user walkthrough and UI recommendations"
(https://claude.ai/artifact/Q3eCimwmdTkyGxudHcxZ55). Owner: "Proceed with the recommendations; make sure to log the plan
and progress through the plan in case I hand off some of the work to another agent."

**How to use this file.** Each batch is one checkpoint. Take a batch by writing your name and the date in its "Who"
cell (in the same commit as your first change), tick items as they land, and add the CP number. Rules that hold for
every batch:

- Nothing the app shows today is lost: ids, raw values and technical names move to tooltips, logs or an Advanced
  section, never out of the app.
- Stored data does not change: step ids, review ids, manifest keys, statuses, file names stay as they are. Only what
  a person reads changes (AGENTS.md, US English rule).
- Every visible change gets a test (`tests/unit/test_ui*.py`, `test_step_help.py`, `test_picker.py` …). Tests that
  assert old wording are updated to the new wording, not deleted.
- The eight stages are `workspace/overview.GROUPS`. Their person-facing names live in one place (`ui/step_help.STAGES`,
  added in batch A) and every view uses them.

## Stage names (used everywhere from batch A on)

| Group in `overview.GROUPS` | Person-facing stage |
|---|---|
| Download | Download |
| Stack | Combine |
| Align | Line up |
| Audio | Sound |
| Video | Picture |
| Encode | Encode |
| QC | Check |
| (Delivered) | Done |

## Step names (batch A)

| Step id | Today | New |
|---|---|---|
| archive-download / download | Download | Download captures |
| capture-inventory / inventory | Capture inventory | List the captures |
| stack-reference | Stack reference | Line up the captures |
| stack-render | Stack render | Combine captures |
| efm-decode | EFM audio decode | Decode digital sound |
| efm-select | EFM audio choice | Choose the best digital sound |
| cadence-evidence / cadence | Film cadence | Find the film frames |
| dvd-probe | DVD probe | Check the DVD file |
| dvd-alignment | DVD alignment | Match LaserDisc to DVD |
| video-trim | Video trim | Set start, end and frame map |
| dvd-ld-audio / ld-audio | LD audio | Sync LaserDisc stereo |
| dvd-retime / retime | Retime 5.1 | Move DVD 5.1 and subtitles |
| stretch-preview | Stretch previews | Preview video-shot scenes |
| frame-fixes | Frame fixes | Apply your frame fixes |
| video-quality | Video quality | Finish the picture |
| encode-final / encode | Encode | Encode video |
| audio-quality | Audio quality | Repair and check sound |
| remux | Remux | Build the file |
| qc-report / qc | QC | Check the file |
| episode-report | Episode report | Write the episode report |

Steps not in this table (rf-decode, programme-start, sound, picture, splits, joins …) keep their names unless they
use a term from the glossary below; then they get the glossary's plain word.

## Batches

| Batch | Items (walkthrough #) | Who | State | CP |
|---|---|---|---|---|
| A | Wording and small fixes: #2 menus/Run with no episode, #3 step names, #4 Run button words, #5 decision dialog, #6 approval banner (bug), #9 review how-to + sentence-case verdicts, #11 Progress Actions column + restart tooltip + "Work time", #17 Episode submenus | Claude 2026-12-17 | **done** | CP237 |
| B | Picker: #7 buttons, #8 columns and status words, #21 detail pane | Claude 2026-12-17 | **done** | CP238 |
| C | First window and Help: #1 welcome panel, #10 Help › How it works / Glossary / Shortcuts / README, #25 missing-tool banner | Claude 2026-12-17 | **done** | CP239 |
| D | Stages on screen: #12 stage strip, #14 episode list by stage, #18 Overview as "All episodes" home | Claude 2026-12-17 | **done** (home view: see log) | CP240 |
| E | #13 Progress grouped by stage, intake and delivery in one table | Claude 2026-12-17 | **done** | CP241 |
| F | Reviews: #15 A/V check window as numbered steps, #16 Earlier decisions list | Claude 2026-12-17 | **done** | CP241 |
| G | #19 Details → Files and values, #20 Settings regroup and labels, #22 Queue explanation + Machines panel | Claude 2026-12-17 | **done** (Output page kept: see log) | CP242 |
| H | #23 plain first sentence in tooltips/messages, #24 films say the title | Claude 2026-12-17 | **done** | CP243 |

## Item specs

Each item's full text is in the walkthrough doc. Short specs for handoff:

- **#1 Welcome panel** — while the episode list is empty, the Progress page shows: "Turn LaserDisc captures into one
  finished video file." + buttons *Find an episode in the Archive* (picker), *Add my own captures…* (add from folder),
  *Check setup* (Settings › Tools) + the stage strip (batch D; until then a one-line list of the eight stages).
- **#2** — no episode: Run button disabled (tooltip "Choose or add an episode first"); Episode menu shows only the
  add items enabled; disc-specific items hidden as they are once an episode is selected.
- **#4** — Run button: "Download and prepare" until intake is done, then "Make the finished file". Run menu items:
  "Download and prepare (intake)", "Make the finished file (delivery)".
- **#5** — decision dialog title "Approve <review name>" / "Reject <review name>"; note prefilled on Approve (editable,
  still required non-empty); Reject asks "What was wrong?"; the dialog says what happens next.
- **#6** — `_next_steps`: plan order, person-facing names, skip the step just approved, "and N more steps".
- **#7** — picker buttons: *Add and start download* (default), *Add without downloading*, *Go to episode* (row already
  in the list), *Use my own captures…* by the search box, *Take over from another computer* only with a shared folder,
  "Download to … (default) · Change…", window title "Add an episode", *Two-part episode (joined into one file)*,
  "Archive list from <date> · N episodes available" + Refresh.
- **#8** — columns: Captures (tooltip), Digital audio, Size (GB), Local → *Not downloaded / In your list / Two-part /
  Downloaded / Partly downloaded / Removed*, Other devices → *On other computers* with "Working on it / Finished, copy
  kept / Removed / Handed off".
- **#9** — reviews: how-to as numbered checklist at the top, normal text; verdict words sentence case.
- **#10** — Help: How it works (one dialog: eight stages, review stops, intake vs delivery), Glossary (the walkthrough's
  table), Keyboard shortcuts, Open the README.
- **#11** — Progress: Actions column header; ⏮ tooltip "Run again from this step"; "machine time" → "Work time … (sum of
  the steps' own times)".
- **#12** — stage strip under the episode title: 8 segments, done ✓ / running ▶ / waiting for you ●, review-stop
  marks; click a segment scrolls Progress to it.
- **#13** — Progress table rows grouped under stage headers, intake and delivery steps together; finished stages fold.
- **#14** — episode list second line: "<stage> · step i of n" or "needs you: <review>".
- **#15** — A/V check window: numbered steps 1 Check sync (required, counter "4 of 6 chunks marked"), 2 Worst
  moments (optional), 3 Video-shot scenes (optional), 4 Decide; Approve disabled until 1 is complete (already true:
  add the reason); short lines under the three ending buttons.
- **#16** — Reviews tab: "Earlier decisions" list (review, decision, who, when, note, reopen) instead of the "Also"
  links.
- **#17** — Episode menu: Disc setup ▸, Reviews ▸, Free up space ▸, Other computers ▸; add items stay at the top.
- **#18** — Overview → "All episodes", shown when no episode is selected; double-click opens an episode; stage names.
- **#19** — Details → "Files and values": Locations first with Open folder, the rest under "All recorded values
  (advanced)".
- **#20** — Settings: General keeps name, notifications, updates, catalog; captures, dropout correction, lossless
  move to Processing; "Your name"; "Advanced: Show developer tools"; Video "Color detail"; tune/extra options only in
  developer mode; preset ends labeled; Output page folded into Video/Audio notes; scope in the window title.
- **#21** — picker detail pane: title, captures, size and time, DVD found or not, warnings in plain words; Archive
  item/URL/kind under "More details".
- **#22** — Queue: one-line explanation of Run vs Add to queue; Machines panel hidden with no shared folder (one line
  pointing to Settings › Folders).
- **#23** — step tooltips and common messages: first sentence plain, details after; no ADR numbers or tool internals
  in the first sentence.
- **#24** — a film (no episode number) shows its title, and menus say "this title".
- **#25** — on start, if a required tool is missing, the banner names it and links to Settings › Tools.

## Progress log

(newest last; one line per checkpoint)

- 2026-12-17 plan written (Claude). Batch A started.
- CP237 batch A done (Claude): step names (`step_help.STEP_NAMES`, old names in `FORMER_NAMES` shown in the tooltip),
  `STAGES` / `STAGE_OF_GROUP` added for later batches; Run actions "Download and prepare" / "Make the finished
  file"; no-episode state (`MainWindow.show_no_episode`); Episode menu submenus (`_fill_episode_menu`, also the
  right-click menu); review names (`REVIEW_NAMES`: LaserDisc-to-DVD match, Film frames, Moved DVD 5.1, Sync check
  and approval); decision dialog (`decision_prompt`, `APPROVE_NOTES`); `_next_steps` fixed; "What to look for"
  checklist above the review pictures (`visual.how_to_look_html`), verdicts in sentence case
  (`visual.verdict_words`); Progress "Actions" column, "work time so far". Batch B started.
- CP238 batch B done (Claude): picker "Add an episode" — `BEGIN_TEXT` "Add and start download" (default button),
  "Add without downloading", "Go to episode", "Use my own captures…" beside the search, "Take over from another
  computer" and the "On other computers" column only with a shared folder; columns Digital sound, Size (GiB), On
  this computer (`STATE_WORDS`, `state_words`), header tooltips (`HEADER_TIPS`); detail pane facts first
  (`plain_warning`, `_dvd_line` for episodes already in the list), Archive details under "More details";
  "Two-part episode (joined into one file)" (`PAIR_NOTE`, `PAIR_ONLY_REASON` reworded). Batch C started.
- CP239 batch C done (Claude): new `ui/guide.py` holds the texts (`STAGE_LINES`, `GLOSSARY`, `how_it_works_html`,
  `glossary_html`, `shortcuts_html`), `WelcomePanel` (shown instead of the tabs while the list is empty;
  `MainWindow.welcome`), `GuideDialog`, `missing_tools`. Help menu: How it works (F1), Glossary, Keyboard
  shortcuts, Open the README. `MainWindow.open_settings(page=)`; `_check_required_tools` 2.5 s after start. Batch D
  started; the stage strip should reuse `guide.STAGE_LINES` for its tooltips.
- CP240 batch D done (Claude): `ui/stagestrip.StageStrip` under the episode title (`MainWindow.stage_strip`,
  `update_stage_strip`, refreshed on step events; click → `show_stage`, which calls
  `progress_panel.scroll_to_stage(name)` once batch E adds it); `Services.stage_cells`, `current_stage`,
  `_stage_progress`; episode list says "Line up: step 2 of 3", "Picture · running 42%", "needs you: <review name>",
  "Download and prepare failed" (`Services.RUN_WORDS`); `step_help.REVIEW_NAMES` shared by window and services.
  Overview tab renamed "All episodes" with stage-name columns. Not done from #18: "shown when no episode is
  selected" — the list always selects an episode when it has one, so the tab is the home view; revisit if the
  owner wants a no-selection state. Batch E started.
- CP241 batch E done (Claude): Progress rows under stage rows (`progress_panel.stage_layout`, `_add_stage_row`,
  `toggle_stage`, `scroll_to_stage`, `row_of`; a stage the plan comes back to is "(continued)"); done stages fold
  once by themselves, a click opens them; a finished-file run shows the earlier Download-and-prepare run's stages
  as lines on top (`Services.earlier_stage_rows`, `ProgressPanel.earlier_source`). Rows are no longer step
  indexes: tests use `panel.row_of(step id)`. The intake run's own steps are still reached with Run ▾ (the lines on
  top summarize them).
- CP241 also batch F done (Claude): the delivery review window is "Sync check and approval" with numbered parts
  (1. Check sync, required, with `sync_count` "4 of 6 chunks marked in sync"; tabs "1. Playback", "2. Worst
  moments (optional)", "3. Video-shot scenes (optional)", "Frame fixes (optional)"; "4. Decide:" with `endings`
  saying what each button does; Approve's tooltip says why it is not available). After a Reject the banner says
  nothing runs by itself and how to continue. Reviews tab: "Earlier decisions" (`review_history`,
  `Services.decision_history`, `_open_decision`) replaces the "Also: …" links. Batch G started.
- CP242 batch G done (Claude): Details tab → "Files and values" (`DetailsPanel.show_all`, locations only by
  default, double-click a location opens its folder); Settings (`Your name`, `Advanced: Show developer tools`,
  captures / dropout correction / finished picture under Processing, `Color detail` with plain choices, preset ends
  labeled, tune and extra options only with developer tools via `VideoPage.set_advanced`, scope in the window
  title); Queue explanation (`QueuePanel.explain`); `MachinesView.set_single` with no shared folder. Kept: the
  Output page (it explains the file names and what a later settings change re-runs; folding it would hide that).
  Batch H started.
- CP243 batch H done (Claude): every step tooltip starts with a sentence that needs no background (technical words
  after it; a test checks the first sentence); the cadence step's notes on the Progress tab use
  `cadence_issues_plain` (the report keeps the raw issues); a film shows its title in the heading and the list, and
  "Remove this title…" (`app._is_film`). README screenshots taken again from the new window.
- **All batches done (CP237–CP243).** Open follow-ups, not in the walkthrough: a no-selection "All episodes" home
  view (#18 note); the download run's own steps inside the finished-file table (today: one summary line per stage,
  steps in Run ▾); other status messages beyond the step tooltips and cadence notes still use technical words in
  places (#23 covered the tooltips and the most visible note).
- CP244 owner's look at the Progress tab (2026-12-17, Claude): the earlier run's green summary lines repeated the
  stages below them and did not open. Now one row per stage, in stage order (no "(continued)"); the
  Download-and-prepare run's steps sit inside their stage as read-only rows ("in the Download and prepare, 15 Dec
  run"), and the stage row's count and time include them; a finished stage row is green
  (`stage_layout(steps, earlier)`, `Services.earlier_steps`, replacing `earlier_stage_rows`). Also: "All episodes"
  sorts by show, season, episode by default (numbers as numbers; same episode on two computers by computer).

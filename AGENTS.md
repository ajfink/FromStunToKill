# AGENTS.md — handoff guide for anyone (human or agent) continuing this work

Read this file first, then the current plan at the top of `docs/DEVLOG.md`. Consult the relevant ADRs and specifications
for the task.

## What this is

`fstk` (FromStunToKill) is a desktop application for turning LaserDisc captures into stacked, IVTC'd, audio-synced
video, optionally referenced against a DVD. The **goal is output quality**: local CPU time does not matter, and
replacing or improving components (including Orc) is allowed.

## Hard rules

1. **v38 is a frozen, read-only reference** (owner decision 2026-11-21). The reference is commit
   `035ecc6` on branch `fromstuntokill-v15-app` of `Z:\ld-pipeline` (worktree
   `Z:\fromstuntokill-v15-app`), plus the working-tree snapshot
   `.fstk-local/v38-now-20261121.tgz` (sha256 `8a010d58…7dac`). See `docs/v38-reference.md`.
   Never modify, commit to, or attach either tree. Behavior differences found later are judged
   against that reference, not against whatever the trees contain now.
2. **Commits.** The main repository is `W:\FromStunToKill` (branch `main`; the same folder is what the launchers run
   from, see `INSTALL.md`). `Z:\FromStunToKill` is the **backup copy**: it receives `git push backup main` from W:
   (`receive.denyCurrentBranch=updateInstead` there), so never commit in Z: directly. Agents commit in W: after each
   verified sync, with the session trailers; they never rewrite history and push to GitHub only when the owner has
   said so.
3. **Measured, not assumed.** Unknown values stay unset. Never default, never copy another
   episode's numbers, never infer an undocumented convention. Enforce these invariants in code + a test.
4. **Validate artifacts, not exit codes.** Every tool call is followed by an artifact check.
5. **Fail closed.** Unparseable or skipped input fails the check; report expected vs checked.
6. **No device data in the code tree.** Profiles, manifests, logs, and media live under the
   profile's `data_root` / `media_root`. Test fixtures copied from devices are redacted. The one exception is
   `episodes/` (ADR 0053): records of finished episodes, written by the app in developer mode. Text only, without
   people, computers or folders. Commit them with the code; clearing up an episode never removes them.
7. **Log your work** in `docs/DEVLOG.md` (see "Logging" below) before you stop.

## Decisions already made (do not reopen without the owner)

- UI: **PySide6** (optional extra `fstk[gui]`), over a service API; the UI never edits manifests directly.
- **App first, CLI for scripting.** OpenCode/Qwen runbooks are retired.
- **VapourSynth on every platform.** The old AviSynth processing chain is retired.
- **License: GPL-2.0-or-later** (owner 2026-12-24: "all the work we've done is GPL"). Version 2 "or later" fits every
  plugin the app loads (some are GPL-2.0, one is LGPL-3.0). Take in no code whose license does not allow that; a
  project that states no license does not. Bundled files of others stay under `vendor/`, with their licenses and sources.
- Existing profiles and episode manifests can be imported without changing their source files.
  Imported approvals are historical and must be reconfirmed.

## Layout

```
src/fstk/
  core/       errors, identity, hashing/fingerprints, atomic IO + locks, time, redaction
  config/     machine profile (typed, legacy-profile importer)
  manifest/   field registry, Manifest model, journaled store, legacy-manifest importer
  tools/      process runner + external tool adapters (ffmpeg/ffprobe/orc/vspipe/7z)
  media/      pure algorithms (no I/O side effects)
  stages/     declared stages: inputs, outputs, gates, plan/run/verify
  evidence/   review assets + approval records
  workflow/   DAG engine, state, resume
  workspace/  episode workspace, space gate, shared tree
  ui/         PySide6 app
  cli/        `fstk` entry point
tests/{unit,characterization,integration,fixtures}
docs/  DEVLOG.md, adr/, findings/, specs/, archive/
```

## Working conventions

- Python ≥ 3.12, `pip install -e .[dev]` (add `[gui]` for the app).
- Run `ruff check src tests tools` and `pytest -q` before you hand off; both must be clean.
- Characterization tests use pinned historical tests or evidence to preserve behavior **before** improving it.
  Record deliberate behavior changes in the test name/docstring and in DEVLOG.
- Every manifest field is declared in `fstk/manifest/registry.py`; never write ad hoc keys.
- New architectural decisions get an ADR in `docs/adr/NNNN-title.md`.
- Start tools only through `fstk.tools.process` (`run`, `run_pipeline`, `Stream`), and name them in the stage's `tools`
  (ADR 0039; tests check both).
- **Who is asked to judge a picture sees it** (owner, 2026-12-28): a review shows the frames in question among the good frames
  around them, the flagged ones marked, at once and without starting a job. Never only a frame number or a reason text. And list
  only what is worth a person's look.
- **US English** in everything a person reads (app text, messages, docs, comments): color, center, program, gray,
  behavior, canceled, analyze, -ize (owner, 2026-12-17). Data keys, stage ids, file and schema names that already
  use UK spelling (`programme-start`, `video.programme_start`, status `cancelled`) stay as they are: renaming them
  would break existing episodes.

## Logging

`docs/DEVLOG.md` has two parts:

1. **"Current plan" at the top** — the one living work queue for everyone (the owner, Claude sessions, other
   agents). Start there. It says what the repo's HEAD is, what is in progress and who has it, what the owner has
   still to do or decide, and the next steps of each open item, precise enough for a cold start.
2. **Checkpoint entries** `## CPnnn — title (date)`, appended **at the end** in commit order (the app's version is
   the newest such heading, and a test checks the format). Each says what changed (files/modules), why, test
   counts, decisions (with reasons), known gaps/risks and what is owed (runs on real machines, owner checks).

Rules for keeping several agents in step (owner, 2026-12-14: "log plans and expected steps for other agents"):

- **Before starting:** bring your copy up to date with `W:\FromStunToKill` `main` and read the Current plan. Take an
  open item by putting your name and the date in its "Who" column in your first commit; don't start an item someone
  else has taken unless the owner moves it.
- **Checkpoint numbers:** the next number is the highest `## CPnnn` on W: `main` at the moment you commit, plus one.
  Fetch W: just before committing; if another agent took your number meanwhile, renumber yours (never rewrite theirs).
- **At every checkpoint:** update the Current plan in the same commit: move finished items to "Done recently", add
  what the work left open, and write the owner's next steps (what to run, what to look at, what to decide).
- **Before you stop:** the Current plan must say what is half done and how to continue it.
- Small decisions go in the DEVLOG; anything structural also gets an ADR.
- The claude.ai project doc `claude/CURRENT-PLAN.md` mirrors the Current plan for sessions without the repo; the
  DEVLOG is the authority when they differ.

## Syncing a dev container to the owner's machine

Session 1 developed in a cloud container and synced to the repo (since CP32: `W:\FromStunToKill`) by writing one
tarball to the gitignored `.fstk-local/fstk-sync.tar` and extracting it in place with
`tar --overwrite` (the device bridge cannot delete files, so nothing is ever removed this way;
renamed/deleted files must be cleaned up by the owner). **Always compare the tarball's SHA-256
on the device with the source before extracting** — one sync silently delivered the previous
tarball. `.fstk-local/v38src.tar` is a read-only snapshot of the v38 tree for reference.

## Environment notes (from the first session)

- Development so far ran in a Linux container (Python 3.13, ffmpeg present; no vspipe/orc/Windows).
  Windows-specific behavior (file sharing violations, process trees, UTF-16 logs) is covered by
  tests that simulate it; real Windows runs are still owed.
- The v38 suite baseline in that container: 512 passed, 11 skipped (13 Tkinter test modules
  cannot load without tkinter).

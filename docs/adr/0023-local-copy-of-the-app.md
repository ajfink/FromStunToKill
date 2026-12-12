# ADR 0023: Run the app from a local copy of a shared folder

Status: accepted (2026-12-12, CP201)

## Context
The Mac runs FromStunToKill from an SMB share. When the share went stale overnight (22:50–07:41, Errno 22), 152
restart attempts failed, and parts of the app that load late could not be read.

## Decision
- An app-wide, per-computer setting: Settings › General › "Run the app from a copy on this computer", or
  `tools/fstk_launch.py local-copy on|off|status`. It is kept in `launch.json` in the machine folder, beside the
  launcher's other files, and not in the profile.
- When it is on, the launcher copies `src`, `tools`, `pyproject.toml` and the start scripts into
  `machine_dir()/app`. It writes `BUILD.json` and `LOCAL-COPY.json`, swaps `app.new` in via `app.old`, and starts
  the app from there with `FSTK_SOURCE_ROOT` set to the shared folder. It shares the virtual environment, which is
  keyed on the source folder.
- The running app watches the source folder for updates, not its own copy. If the source cannot be read, that is
  not counted as an update. A restart goes through the launcher, which refreshes the copy before starting.

## Consequences
- An unreadable share no longer stops a running app or a restart. The last good copy runs.
- An update reaches the computer only when the share can be read and the files have settled (two checks in a row).

# ADR 0030: The DVD can be copied into the episode's working folder

Status: accepted (2026-12-23, CP301; owner: "Add a setting to have the DVD file import into the working folder … it
should start importing as soon as it's selected; this should be the version the app references for the whole run when
it's brought in" and "When a DVD is already imported into the working folder, it should be sent with a transferred
episode")

## Decision
1. Settings › Folders › "Copy the DVD file into the working folder as soon as it is chosen" (`dvd_copy`, off by default).
2. Choosing a DVD starts a background copy into `<work>/dvd/`. It is read back and compared by SHA-256; then the manifest's
   `dvd` artifact names the copy, and `sources.dvd_copy` says where it came from (`workspace/dvdcopy.py`).
3. It is not a step. A queued finished-file run waits for it (`QueueRunner.dvd_gate`), so plans keep their shape and no
   finished step is redone when the setting changes. An episode whose DVD steps have begun keeps its original.
4. If the copy fails (no room, share gone) the episode stays on the original, and the app says so.
5. A hand-off sends the copy like other working files, also when the receiver could read it on a shared drive: the sender's
   working files are deleted once the hand-off is complete.
6. The two parts of a two-part story each have a copy (a hard link where the drive allows). "The same DVD" is decided by
   the original (`original_of`).
7. Clear working files deletes the copy and points the episode back at the original, only while the original is readable.

# ADR 0022 — A hand-off's "received" note goes straight to the sending app

Date: 2026-12-12 · Status: accepted (owner, 2026-12-12) · Amends ADR 0014 (media sent directly)

## Context

Legion → Mac, S03E09, 2026-12-11 22:11. The Mac fetched all of S03E09's media directly by 22:44. The Legion still
held the episode's 410 GB the next morning, and S01E03's delivery on the Legion stayed blocked all night for disk
space.

- The sender frees its copy only once the receiver writes `handoff-received.json` in the shared folder. The
  receiver writes it after a step of its own run passes, once every file the sender had is there and checked.
- The Mac loses its SMB connection to the shared folder now and then. Writing the note there, and reading the
  sender's status there first, both depend on that connection.
- The Mac's first step, Download, read again every byte it had just been sent (about 410 GB), so no step passed for
  hours. The download step ignored `fstk-verified.json`, which the hand-off writes as it checks each capture against
  the Archive's MD5.
- A blocked-for-space queue item was not measured again when space came free.

## Decision

1. **The note goes straight across.**
   - The receiver POSTs it to the sending app's media server: `POST /fstk/v1/received/<episode>`, with the hand-off's
     token in `X-FSTK-Token`.
   - The sender takes it only for its standing hand-off, checking the token, the target device, the snapshot and
     the hand-off time, and keeps it beside its hand-off record. `completed_handoffs` reads that copy first.
   - The shared folder copy is still written when the folder can be reached. It is the fallback.
2. **The receiver remembers the sender.** When it adopts the episode and when it brings the media, it keeps the
   sender's device, the hand-off's token, snapshot and time, and the address that answered (`direct-peer.json`).
   With the shared folder unreachable, those details and that address are used (`SharedTree.unreachable`). Nothing
   is read from or written to the shared folder then.
3. **Retried.** A note that could not be given is tried again every 5 minutes, not only when the next step passes.
   It counts as given (`handoff-receipt-sent.json`) only once the sender, or the shared folder, has it.
4. **Files checked as they arrived count as checked.** `archive_http.fetch` accepts a complete file that
   `workspace.verified` records as MD5-checked and unchanged since, as it already accepted the download manifest.
5. **Space freed, space re-checked.** When a finished hand-off removes the sender's copy, the sender measures
   blocked-for-space queue items again. Those that now fit wait in the queue again.

## Consequences

- The direct note needs a direct hand-off: one with a token and a sender app that is open, as media sent directly
  already do. A hand-off through the shared folder still confirms through the shared folder.
- Both machines need this version: an older sender answers 404 to the note, and the shared folder copy then stands.


## Amendment (2026-12-12, CP201)
The receiver gives the note once the media are here and checked (the download step's checks, or a bring-over
with nothing missing), not after a later step passes. When no note is sent, the log says why: a fork, no sender,
already told, or the hand-off no longer standing.

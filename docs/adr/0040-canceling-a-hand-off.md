# ADR 0040: A hand-off can be canceled until the other computer has every file

Status: accepted (2026-12-25, CP312; owner: "We need a mechanism for cancelling handoffs"). Extends ADR 0010, 0014, 0022,
0036 and 0038.

## Before
A hand-off could be taken back only while the other computer had not accepted it, from inside "Hand off to another
machine…". An automatic one is accepted within seconds, so it could not be stopped at all.

## Decision
1. **Episode › Other computers › Cancel the hand-off…**, on both computers, and a button in the banner while files are copied.
   It is possible until the other computer has confirmed that every file is there. Until then the sender keeps its copy, so
   nothing can be lost.
2. **Not handed over yet** (automatic sending has chosen a computer): the episode stays. **Not accepted yet:** it is back at once.
3. **Accepted:** the sender asks (`handoff-cancel.json` in its own shared folder, and the doorbell). The other computer stops
   its copy, deletes what it received, and answers. The sender then takes the episode back.
4. **While that is open** the sender gives out no more files and removes nothing of its own, even if a confirmation that
   everything arrived comes in.
5. **Work that has begun there is not thrown away from here.** The other computer says no by itself. Somebody there can still
   give the episode back, after being told that the work done there goes.
6. **No answer after a minute, or a computer that is off:** the episode can be taken back without waiting. The other computer
   finds the request when the app runs there again and clears its side, unless it has begun to work. Then both have the
   episode and the message says so.
7. **What is deleted there:** files that were not there at the takeover, and files made in the episode's working folders since.
   Never the sender's own file on a disk both reach, and never anything older. First it is checked that the sender's own status
   says it still has the episode.
8. **Both parts of a two-part story** come back together, or neither does.
9. **It is not sent automatically again** (`stay-here.json`) until somebody hands it off by hand. Work the app had sent by
   itself goes back in the queue.

## Fixed with it
- A computer that took an episode over and removed it again still counted as having it, so the sender could not take it back.
- An acceptance and a take-back at the same moment could leave the episode on both computers. The request is now also left when
  nobody seemed to have accepted, and undoes that.

## Not covered
A computer with an older version does not answer. Not waiting is offered there too, but it clears nothing by itself until it is
updated.

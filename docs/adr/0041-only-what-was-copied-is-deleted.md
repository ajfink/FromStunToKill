# ADR 0041: After a hand-off, the sender deletes only what the other computer copied

Status: accepted (2026-12-25, CP313; owner: "It seems like LenovoFlex deleted the captures for S02E08 and only transferred
over the DVD to Minty"). Extends ADR 0010, 0014 and 0040.

## What happened
The Flex handed S02E08 to Minty before its captures were combined. Minty's folder for captures is the Flex's own drive, reached
over the network. Minty looked there, found every capture with the right size and content, and listed them as "present". It
copied only the DVD and two small files, and confirmed that it had everything. The Flex then deleted its captures: 386 GiB, the
only copy. Nothing told either computer that both were looking at the same files, because the drive was not entered as a shared
volume.

## Decision
1. **Found is not copied.** The receiver records each file it writes itself (`own-copies.json`), and its confirmation says for
   every file whether it is its own copy (`own`).
2. **The sender deletes a folder only when every file in it that the other computer needs was copied there.** Otherwise it keeps
   the folder and says so. The episode itself still moves: the other computer goes on reading the files where they are.
3. **A sender with an older version** deletes without looking. It is therefore not told that everything is there while a file was
   only found (`keeps_shared` in the hand-off record says that the sender looks). It keeps everything.
4. **Canceling a hand-off** deletes on the receiver only what it wrote itself, for the same reason.

## Cost
A receiver that really had its own earlier copy of a file cannot be told apart from one that sees the sender's. The sender then
keeps files that could go. They can be deleted by hand; a deleted only copy cannot be brought back.

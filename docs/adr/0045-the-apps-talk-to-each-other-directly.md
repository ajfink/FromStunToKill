# ADR 0045: The apps tell each other directly what changed

Status: accepted (2026-12-26, CP320; owner: "Is there a stronger direct peer-to-peer connection setup we could enable between
sessions on different machines if writing and checking files on a shared folder isn't quick or resilient enough?"). Extends ADR
0002, 0014 and 0022.

## Before
Big files already went from app to app (ADR 0014). Everything else went through the shared folder: that there is a hand-off, a
cancel, a decline, what each computer is doing. On 2026-12-26 S01E03's hand-off took 2 min 40 s to be noticed on the Legion. The
direct transfer ran at 128 MB/s at the same time, while one small question to the shared folder took about half a second, and one
look asked hundreds. Nobody could tell whether the hand-off had arrived, so it was made a second time, which started the wait
again.

## Decision
1. **Each computer's folder of the shared tree travels, not single messages.** Every computer writes only in its own folder there
   and reads the others' (ADR 0002). So a copy of a folder has one writer and cannot conflict, and all the rules of hand-offs,
   cancels and receipts stay as they are. Only where a file is read changed: `SharedTree.folder_of`.
2. **The own folder is kept on this computer and written there first** (`link.OwnFolder`). A thread copies what changed into the
   shared folder behind it, a snapshot before the status that names it. What did not get there is copied later, also after a
   restart.
3. **Each app keeps a copy of the other apps' folders** (`link.Mirror`). It sends the other app a list of what it has, and gets
   what differs. The other app holds its answer until something changes, 25 seconds at most. So a change arrives when it is
   made, and only the asking side needs to get through.
4. **The shared folder is read as before for every computer that is not reached directly**: its app is closed or older, or its
   firewall refuses. An app that closes says so. Asked again after 2 seconds, then less often, up to once a minute, and at once
   when the other app asks something.
5. **The sender is told.** The list an app sends shows what it has. So the sending window says "Lenovo-Legion-5 has the hand-off",
   or after 15 seconds that there is no answer yet and that handing it off again does not help.
6. **Signed with a shared key.** The first app writes `direct-key.json` into the shared folder; each keeps a copy. Requests and
   answers carry a signature over their whole content and a number used once. Without the key nobody gets an answer or is
   believed. A file is only taken when it is a name such a folder can hold.
7. The same port as the transfers (47820), now open while the app runs and not only while something is offered. One app per
   computer does this; a command, or a second app, works in the shared folder as before and leaves nothing old behind.
8. Settings › Folders › "Talk to the apps on the other computers directly", on by default. The computers table on the Queue tab
   shows for each computer whether it is reached directly, and if not, why.

## Consequences
- Hand-offs, cancels and declines work while the shared folder does not answer, between apps that found each other before.
- The first start copies the small files of this computer's own episodes from the shared folder. Until that is done, others
  read them there.
- Not encrypted. What travels is what lies in the shared folder, on the network at home.

## Not covered
- A computer whose firewall refuses incoming connections reads the others directly, but they read it in the shared folder.
- Media sent "through the shared folder" still go there.
- The key can only be found in the shared folder: a computer that never saw it cannot join.

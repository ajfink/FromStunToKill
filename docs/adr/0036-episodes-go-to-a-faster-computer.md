# ADR 0036: Combined episodes go to a faster computer by themselves

Status: accepted (2026-12-24, CP305; owner: "S4. Proceed, but let's add a level of automation")

## Decision
1. Each computer's shared status has the free and total space of the drives its working folder and captures are on, and
   what is left once the work running and waiting there is done and the reserve is kept.
2. Setting, off by default: Settings › Folders › "Send episodes to a faster computer, and take them from slower ones,
   automatically". Both computers must have it on.
3. When a run has combined an episode's captures, before the next step starts, it asks where the rest should go. The same
   is asked about once a minute for combined episodes waiting in the queue. A computer is chosen when it
   - is heard from, and has nothing of its own to compute (a download, and what waits for it, does not count);
   - is faster at the steps left, both computers having measured the picture and the encode;
   - has room for the copied files and everything its steps will write;
   - would finish at least 15 minutes sooner, with the copying counted in.
   Of several, the one that is done first.
4. Copying time comes from the speed measured between those two computers; else the slower of what each has reached; else a
   cautious 60 MB/s. Never from the connection's nominal speed.
5. The hand-off is the ordinary one (ADR 0010, 0014): copied directly, checked, and the sender deletes its copy, captures
   included, only after the receiver has every file.
6. The receiver looks again with what is true at that moment, and takes the episode or says why not. Refused, or not
   answered within 8 minutes: the sender takes it back, carries on, and does not offer that episode again for an hour.
   The receiver takes no offer older than 4 minutes, so the two never both have it.
7. Not sent: an episode with a review open, one whose captures the person chose to keep, and the sides of a film.
   (The two parts of a two-part episode go together since CP308: ADR 0038.)

## Also before the captures are combined (CP306; owner, on "should we also enable this for episode captures": "Yes")
8. A second setting under the first, off by default: "Also before the captures are combined, sending the captures too".
   Both computers need it.
9. An episode goes with its captures (about 400 GB) when its captures are prepared and its finished file is asked for: just
   before that run would start here, or while it waits its turn. Lined up and with its sound chosen, nothing of that is
   done again there. An episode that is only being downloaded and prepared is not sent: nobody asked for its file yet.
10. It must be done at least 15 minutes sooner than the better of the two other ways: everything here, or combining it here
    and sending the rest then. From a computer that combines in half an hour the copying costs more than it saves.
11. Room is counted per drive: the captures on the drive for captures, the rest on the drive of the working folder, added up
    when that is one drive.

# ADR 0038: The two parts of a two-part episode go to a faster computer together

Status: accepted (2026-12-24, CP308; owner: "Make recommendations for how the move-together version would work", then
"Proceed" on the plan). Extends ADR 0036, whose rule 7 kept both parts where they were.

## Decision
1. Both parts go under one decision, one offer and one answer. The setting is the one of ADR 0036; there is no new one.
2. They go when both are combined and nothing after that has started for either. Part II normally waits for all of Part I,
   so when Part I is combined and a computer would be chosen, Part I stops there, Part II is combined next
   (`QueueStore.ahead`), and the question is asked again. If nobody takes them then, Part I goes on and Part II waits as
   before. Part II failing, being stopped or removed, or the setting turned off lets Part I go on at once.
3. Time, copying and room are counted for both, the joined file included, the DVD they share once. The margin is the same
   15 minutes.
4. Not sent: a review open on either part, captures of either kept by choice, Part I past combining, a part on another
   computer, a finished file asked for only one of them, a disc sound not chosen yet. Captures of a two-part episode are
   never sent (about 900 GB for Emissary).
5. Both hand-off records name the pair (`together`: an id and the parts). The receiver answers when it sees both, looks at
   both before it takes the first (`check_adoptable`), and refuses both or takes both. Taking over Part I settles it: if
   Part II cannot be read at that moment it is taken at a later check, however late, and the sender takes neither back.
6. There, nothing starts until every file of both is there and checked. Part I is queued before Part II.
7. The sender deletes its copies only when the other computer has confirmed both.
8. A computer that does not report `auto_share_pairs` (an older version) is passed over: it would take Part I and refuse
   Part II, being busy with Part I.
9. "Hand off to another machine…" offers "Send both parts of this two-part episode", ticked. The other computer is asked
   once for both. Taking back one takes back both.

## Fixed with it
Part II's match to the DVD starts where Part I's ends only if both name the same DVD file. That was decided by comparing
paths, and a hand-off can put a copy of the DVD into each part's own folder. The files are compared now
(`dvdcopy.same_dvd`). Without that, Part II was searched against the whole DVD.

## Not covered
Films on several sides still stay on one computer. They could use the same records.

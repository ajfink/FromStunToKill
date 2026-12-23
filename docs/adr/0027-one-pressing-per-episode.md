# ADR 0027: An episode uses the captures of one pressing, by language

Status: accepted (2026-12-23, CP292; owner: "Add functionality to specify English vs. Non-English pressings (and
clarify which languages the non-English ones are)").

## Context
The Archive items of DS9 S02E01 (5 of 11 captures) and S02E02 (4 of 9) now also hold captures of the Japanese discs,
named `…-JP-L1`. S02E02 on the Legion used five US captures and one Japanese one. Orc measured every frame map
(31 and 37 minutes), then lined nothing up and named no reference; the step failed both times.

Measured on S02E02 (JP-P1 against L1, the same pictures by time code): the picture is 958, 947, 949, 954, 956, 877 and
876 frames later on the US disc, from the start to the end. The programs are cut differently, so no single offset
aligns them. The app also read `JP-P1` and `P1` as one capture, and always downloaded `L3-BAD`.

## Decision
1. **One pressing per episode.** The language comes from the marker before the capture's label (JP, DE, FR, …). A name
   that says nothing is English. English is used when there is an English capture, else the pressing with the most.
2. **The person chooses** in Episode › Disc setup › Pressing…: each language found, with its number of captures, and a
   table where a capture's language can be corrected. The Archive's list is read when it has not been read yet.
3. Only that pressing is ranked, counted, downloaded and stacked. Files already here are never deleted.
4. A choice restarts the last intake at its first step. Without a choice, a capture list that mixes pressings is made
   again when the episode continues, unless a stack was already made from it.
5. A copy its uploader named BAD ranks after every other complete one.

## Consequences
- The delivered LaserDisc sound is labeled English whatever the pressing: the spoken language is not detected.
- An episode finished with a mixed stack is left alone.
- Captures whose names do not say they differ still fail in Orc; the message now says so and names the window.

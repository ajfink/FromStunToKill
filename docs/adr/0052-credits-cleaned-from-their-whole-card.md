# ADR 0052: Letters of credits and titles are cleaned from their whole card

Status: accepted (2026-12-29, CP339; owner, about the trial: "That looks fantastic, roll it in")

## Before
Dark dots and notches in lettering were mended from the frame before and after (ADR 0051). In heavily damaged episodes those frames are
damaged as well, so single dots stayed and the letters shimmered. Faint green and red stripes beside the letters stayed too.

## Decision (`quality/cards.py`, `stages/quality.py`, `media/finish.py`)
A card stands still for one to four seconds while the picture behind it moves.
1. **Finding:** the scan looks at every third frame for rows of at least seven letter-like pieces that stand still for a second.
2. **Measuring:** every frame around such a place is read again. That gives the card's exact first and last frame. Frames in which it
   fades are left to ADR 0051.
3. **Proof that it is laid over the picture**, or it is left alone: the letters come or go while the picture around them goes on (they are
   really gone, not moved), or they stay while the picture changes; and their edges are as steep as only generated letters are.
4. **Using it:** a letter's pixel is the middle value over the card. Beside the letters that holds only where the picture behind them
   stands still as well. The echo stripes stand still too, so they are measured and taken off dark surroundings. Everything else is
   the frame's own.

It is applied after the repairs of ADR 0051 and before the color cleanup. The cards travel as a small lossless clip in the working
folder (three pictures for each: the card, how much of it, what is taken off), with checksums, so a quick remake (ADR 0049) knows what
changed. All of it is real picture of the same LaserDisc. The letters get cleaner, not sharper than the disc has them.

## Proof
- `tests/unit/test_cards.py`: exact frames, fades, one card after another, a card over a cut, a scan taken up again; and what is left
  alone: a sign, a filmed screen, lights in a row, a camera that comes to rest, a flash.
- `tests/integration/test_letters.py`: through the real chain. The step's own proof compares letters and surroundings in three cards.
- On the owner's episodes: 23 cards at the start and 17 at the end of S01E17, 11 at the start of S04E05 and 17 at the end of S02E05, every one
  that was there in those parts. About 40,000 frames from the middle of nine episodes: two false hits in the first version (lights on
  a panel, light strips after a camera move, both S01E17), refused since; no other.

## Limits
- Moving lettering (crawls, titles that grow) and cards under a second are not touched.
- Cards with fewer than seven letters are not looked for.
- A card that begins and ends exactly with a shot looks like part of it and is left alone.
- The scan of an earlier version is not used: the first remake after this scans the episode once. The scan takes about 1 ms more for
  each frame, the second look about a minute for an episode.

# ADR 0051: Lines, dotted letters and damage in two frames in a row are mended

Status: accepted (2026-12-29, CP338; owner: "Also proceed with these", for the four points below).

## Before
The dropout repair looked at one box at a time and copied it from the frame before or after, when the surroundings matched and the
grain of the copied patch was that of the ring around it. The owner found what it misses on S01E17 and S01E18:
- thin lines it had found and refused to repair: for a strip a few rows high on a bright edge the grain test says little, and a
  moving camera spoiled the match;
- credits with dark dots at the edges of the letters, one or two pixels wide, in some frames and in one field. The detector wants
  five pixels in a row. A clean frame between two such frames was even flagged itself;
- a bright star coming in at the edge of the picture, flagged as a dropout.

## Decision (`quality/mend.py`, `stages/quality.py`, `media/finish.py`)
1. **Dots** are looked for first, in every frame: darker than the lines above and below *and* than both other frames, where the picture
   is bright and stands still, in groups, and not when both other frames have as many
   there. They take the middle value of the frames and lines around; the color around them the middle of the three frames.
   Everything after this works on the mended pictures.
2. **Lines**: a spot that is plainly a disc dropout is mended along its whole length in pieces of 24 pixels, each from where the lines
   around it are found again in the frame before or after, up to 16 pixels away. No grain test: the frames next to each other
   have the same grain. A piece that does not fit is left, and the spot is listed as before.
3. **Two frames in a row**: both are compared with the frames before and after the two, and each is mended from the good one next to it.
4. **Not damage**: a short bright point on dark sky when the next or last frame has one near; a spot in a frame that agrees with the
   frames two away while its neighbors do not; a short bright point among many others like it (stars thinner than a line flicker:
   S01E13, 31990 to 32013, where the first version of this erased them); lines that slope (a screen on the set, S01E18, 10978).

All of it is real picture of the same LaserDisc, as before. The places of the dots go into the finishing script as a small lossless
clip in the working folder, with a checksum for each frame, so the quick remake (ADR 0049) can tell which frames differ.

## Proof
- `tests/integration/test_mending.py`: planted dots, lines and two-frame damage through the real chain; the finished pictures are the clean
  ones, frames beside them are untouched, and a quick remake equals a whole run. The step's own proof compares the script's mended
  luma with the scan's.
- On the owner's pictures: 83 short cut-outs of the finished files of ten episodes went through the scan, the script and VapourSynth. The
  lines at S01E17 7762, 9404, 17820, 20562 and 28784 are gone, the credits at 63472, 63806 and 64044 are clean or nearly so, and the ordinary
  cut-outs get the same dropout repairs as before. Random windows of S01E03, 05, 08, 10, 12 and 13 (some 11,000 frames) were looked at where
  most was changed: dots in one to eight frames of a hundred, a line in about one of 150, and after the rules for stars, slopes and
  standing still no good picture altered.

## Limits
- A kept scan from an earlier version is not used: the first remake after this scans the whole episode once.
- The scan does about 6 thousandths of a second more work for each frame, some six minutes for an episode.
- Dots in a moving shot stay (parts of S01E18, 60838): a rule that took them also smeared a glittering surface (S01E13, 9765).
- Where the damage comes from is open: it is in the stack master, with and without Orc's Dropout Correction.

# ADR 0043: The captures may go to a faster computer before they are combined

Status: accepted (2026-12-25, CP315; owner: "Let's do it; I've enabled the full captures flag on Legion and the Mac"). Restores
for new episodes what ADR 0036's second setting did before ADR 0042. Extends ADR 0036 and 0042.

## Before
Since CP314 the captures are combined in "Download and prepare". Automatic sending was only asked about after that, so the
setting "Also before the captures are combined, sending the captures too" had no effect on episodes started from then on, and a
slow computer always combined its own.

## Decision
1. **Combining is the very last step** of the first part. It waits until the digital sound is chosen too, which is ready by then
   on every computer measured. So a faster computer has everything it needs.
2. **Just before it**, with the second setting on, the run asks where the episode should go. A computer is chosen that takes part
   with that setting, is free, has room for the captures and the work, and is done at least 15 minutes sooner than by the better
   of two ways here: combining and finishing here, or combining here and sending the rest.
3. The run then ends before combining, and the captures are sent with the rest. The other computer combines them and makes the
   finished file.
4. **Nobody fits: they are combined here at once.** It is asked again while the step waits behind another heavy one, and when a
   stopped run starts again. After combining, ADR 0042 applies.
5. Not sent this way: an episode without a DVD choice, one with finished work, and the two parts of a two-part story.

## Not covered
Captures that the other computer already reads on a shared drive are counted as if they were copied. They are not copied
(ADR 0041), so the app then expects it to take longer than it does.

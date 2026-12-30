# ADR 0055: The DVD's frame is found by following the LaserDisc's frames through it

Status: accepted (2026-12-30, CP346; owner: "Make sure where "Redraw frame" is a button/option, "Use DVD frame" is also for the frames on the
edge of cuts")

## Context
A frame at a cut cannot be redrawn from its neighbors: they show two different pictures. The DVD has that very frame. But "Use the DVD"
compared the two discs' pictures as they are, with their different edges and widths, wanted each neighbor alike and unlike everything
else in the window, and took one frame in five out of a one-second window first. On S01E15 it found 4 of 214 places, 2 of 54 beside a cut.

## Decision
1. The DVD is laid on the LaserDisc first: from where the two samplings usually put it, then exactly (ECC, `register_affine`).
2. All whole pictures of the window are kept (29.97 a second). Up to three LaserDisc frames on either side are followed through them in
   their order (`follow`): the next picture is one or two DVD frames on. The frame itself counts half: it is mostly whole.
3. The neighbors must be there (0.97 alike at a quarter of the raster), or the frame is refused with the reason.
4. Colors are matched with a 3x3 matrix, not a gain per channel: the LaserDisc's hue is turned a few degrees, and red cloth came out
   crimson. The reference is the frame itself, or the side it belongs to when it is too damaged.
5. The review shows the DVD's frame at once, tried on the picture that is shown, as it does for a redrawn one.
6. Still only when a person chooses it (owner, 2026-11-22).

## Measured
S01E15, two stretches of 2,000 frames, the frame itself hidden or damaged: 53 of 54 beside a cut and 160 of 160 elsewhere; the right
frame in each; none found in 90 windows of another place. About a second a frame.

## Also
A choice that turns out to be impossible is taken back by itself, with the reason. It used to stay in the list, and every frame within
three of it was then refused with it (S01E18). In a run, the frame chosen last is the one that goes.

## Added in CP349
When the search fails, or finds the wrong one, a person picks the DVD's frame by eye (owner, 2026-12-30). The pick is stored in the fix
(`dvd_frame`) and is made without the checks of points 2 and 3.

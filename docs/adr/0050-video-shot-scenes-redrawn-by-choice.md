# ADR 0050: A video-shot scene is redrawn at even moments when a person chooses it

Status: accepted (2026-12-29, CP336; owner: "RIFE does seem to be marginally smoother", then "Yes" to building it by choice).

## Before
Scenes shot or finished on video have 30 or 60 pictures a second, the finished file 23.976. "Interpolated" made the pictures in
between with MVTools, inside the encode script, for the coarse stretches of the cadence log. MVTools broke lines and letters, and
the measurement of ADR 0048 finds scenes the coarse one misses.

## Decision
1. **RIFE 4.25 draws the pictures** (`media/scenes.py`, `stages/scenedraw.py`). Every fourth output frame is the captured picture of
   its exact moment, untouched; the three between are drawn. From the field-matched frames for 30 pictures a second, from the
   separate fields for 60.
2. **Where a drawn picture would be a smear, the nearer real one is taken** (`scenes.guard`). A computer screen changes at once; what
   is drawn between two of its states is neither. Each 16-pixel block of the drawn picture is looked for near its place in both
   neighbors, also half a pixel off; an area where it is not found is taken from the real picture. Movement is found and left alone.
3. **The scene is laid over the finished picture chain**, like a frame fix: the encode script stays as it was, frame numbers, trims
   and sound do not move, and the quick remake of ADR 0049 covers it (its limit is 3,000 frames or 5 % of the episode now).
4. **One list in the final review**: the measured scenes, exact to the frame, and the older stretches they do not cover, marked when
   the measurement calls them film. Each can be previewed side by side and chosen. The pictures drawn for a preview are used when
   the scene is chosen.
5. **Nothing is redrawn without a person's choice.** Real pictures only is the default.
6. **Video effects over film are listed but cannot be chosen:** redrawing would change the film under them.
7. Where RIFE cannot run, the scene stays as it is and the report says so. MVTools is no stand-in.

Choices made before (`video.hybrid_choices`) still count: the next time the file is made such a scene is drawn by RIFE, and an
encode script that has MVTools pictures in it is written again.

## Proof
`tests/integration/test_scene_redraw.py`, with the real chain and RIFE: a scene that moves at a known speed shows every output
frame at its own place, no frame outside it changes, the quick remake equals a whole run bit for bit, and taking the choice back
gives the first file again. The guard was set on seven shots of the owner's masters: it changed something in 5 to 18 % of the drawn
pictures of the longer ones, all of it smears by eye in the ones looked at.

## Limits
- About half a second for each drawn picture: a ten-second scene takes about a minute and a half on four processor threads.
- A scene of more than 30 seconds is previewed by its first ten.
- Movement on a scene's first and last picture is as uneven as before: nothing is drawn across a cut.
- Not run on a whole episode yet.

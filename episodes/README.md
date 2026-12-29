# Records of finished episodes

One folder for each episode that was finished with FromStunToKill: which captures were used, what was chosen, what was
measured and what was repaired. They are meant as a reference for other people working on the same disc. There is no picture,
sound or subtitle text in them, and nothing about the people or computers.

The app writes a record when an episode is finished with **Settings › General › Show developer tools** turned on. A new
run of the same episode replaces it.

| File | What it holds |
|---|---|
| `episode.json` | The captures with their checksums, the choices, every measured value (trims, offsets, crop, frame count) and how each step ended |
| `capture-inventory.json`, `capture-sidecars.json` | The captures and what their own metadata says |
| `stack-reference.json`, `stack-render.json` | How the captures were lined up and combined, and how much noise that took away |
| `sound-selection.json`, `sound-timing.json`, `quality-sound.json` | Which capture's sound was used, the gaps filled from others, its timing, clicks and loudness |
| `dvd-probe.json`, `dvd-alignment.json`, `dvd-retime-map.json` | The DVD's structure, how it lines up with the LaserDisc and how its sound was moved |
| `video-trim.json`, `cadence.json`, `film-video.json` | Where the program starts and ends, the film pattern, and which scenes are film or video |
| `frame-fixes.json`, `dropout-fixes.tsv` | Frames that were repaired by choice, and every dropout repair |
| `quality-video.json`, `quality.md`, `checks.md` | The picture's measurements and the final checks |

Frame numbers count from the first frame of the finished file unless a report says otherwise. They fit another run only when
it uses the same captures and trims: compare the checksums and `measured` › `video.frames` in `episode.json` first.

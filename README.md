# FromStunToKill

FromStunToKill (`fstk`) turns LaserDisc captures into finished video files. It combines several captures of the
same disc into one cleaner picture and decodes the disc's digital audio. It also restores the original film frames
and encodes a single Matroska file, optionally checked against the DVD of the same program. The app
started with *Star Trek: Deep Space Nine* and *Voyager* LaserDiscs. It is built to take any LaserDisc: films, and
series you name yourself (see [Project status](#project-status) for what has been tried on real discs).

**Output quality is the goal.** Every decision the app makes is measured on the disc itself, and nothing it cannot
measure is guessed. When a decision needs a person (for example, whether picture and sound are in sync), the
app asks, shows you what it measured, and records your answer.

![A finished episode: the eight stages along the top, each stage done with its time, and the finished file](docs/screenshots/progress.png)

## Project status

FromStunToKill is in active development and changes often. It is updated from this branch; there are no numbered
releases yet.

| | |
|---|---|
| **Used on real discs** | *Deep Space Nine* and *Voyager* episodes from the Internet Archive, with and without a DVD, from several captures or a single one, on Windows, Apple Silicon Macs and Linux |
| **Built, not yet tried on a real disc** | PAL discs, programs made on video, films on several sides, several episodes on one side, raw RF captures, Dolby Digital from RF |
| **New** | Sending episodes to a faster computer automatically (off by default). It has worked between two real computers; sending both parts of a two-part episode has only been tested with simulated ones |

If you try it on something in the second or third row, please [open an issue](https://github.com/ajfink/FromStunToKill/issues)
and say how it went.

## See the difference

All pictures and sounds here come from real *Deep Space Nine* LaserDisc captures that went through the app. Nothing in them is
redrawn: every repair uses picture or sound from the same disc.

### Credits and titles

LaserDisc captures can leave dark dots, notches and colored stripes on bright lettering. A credit stands still for seconds while
the picture behind it moves. So the app builds each letter from every frame of its card and leaves the moving picture as it is.

![Moving comparison of three credits: the original with flickering dots on the left, the fixed one on the right](docs/images/credits.webp)

![The same credits as still frames, original and fixed](docs/images/credits.jpg)

### Lines and dots

Thin lines where the player lost the signal are repaired along their whole length, also while the camera moves. Dots in bright,
still parts of the picture are filled from the frames around them.

![Four frames with broken lines or dots, original and fixed](docs/images/repairs.jpg)

### Stacking: several copies, one clean picture

Each copy of a disc is damaged in other places. Combined, they fill each other's gaps, and the noise goes down.

![One frame in four captures, one of them with a line through it, and the clean stacked frame; below, how often damage is in the same place in several copies](docs/images/stacking.jpg)

### Sound: gaps filled from another copy

![Three waveforms: a capture with a 24 ms gap, another capture that is intact there, and the filled result](docs/images/sound.png)

### The original film frames

![Ten video fields on the disc become four film frames](docs/images/cadence.png)

## What it does

- **Sources.** Downloads *Star Trek* LaserDisc captures from the Internet Archive's
  [Section 31](https://archive.org/details/@section_31) collection, or adds your own captures from a folder. Raw RF
  captures (`.ldf`, `.lds`, as made with a Domesday Duplicator) are decoded with ld-decode inside the app.
- **Discs.** NTSC and PAL; film, or programs made on video. A film on several sides becomes one file; several episodes on
  one side become a file each.
- **Stacking.** Several captures of one disc are combined with [Decode-Orc](https://github.com/decode-orc/decode-orc),
  so dropouts and noise in one copy are filled from the others. With a single capture, dropout correction runs on it instead.
- **Audio.** The disc's digital (EFM) stereo is decoded and corrected to the disc's measured clock. Where one capture's
  sound has gaps, they are filled from the other captures of the disc. Analog sound can be used too. With a DVD, its
  5.1 track and subtitles are retimed to the LaserDisc picture. An optional lossy 5.1 compatibility track can be added.
- **Picture.** The app measures the film cadence and restores the original film frames. Combed frames are repaired,
  as are the blank frames of CLV discs. Dropouts, thin lines and dots are repaired from the frames around them, and the
  letters of credits from their whole card. Motion-compensated chroma cleanup removes color noise. The picture is
  cropped to the measured image area.
- **Color.** For *Deep Space Nine* and *Voyager*, colors are converted from the 1953 NTSC standard (BT.470M) to
  BT.709 by default; untick it for an episode to keep the disc's own colors. Other discs keep theirs. No other color
  correction is applied.
- **Delivery.** One x265 encode, remuxed with the audio, chapters and subtitles into
  `<Series> - S01E03 - <Title> - LD.mkv` or `<Title> (<Year>) - LD.mkv`. Finished files go into a folder of your choice,
  sorted by series. Two-part episodes are joined into one file.
- **Quality checks.** Every delivery is checked against its own measurements, and a report is written for each episode.
- **Time and space.** Captures are lined up and their sound decoded while the rest still download. Once an episode no
  longer needs its downloaded captures, the app can delete them (off by default).
- **Several computers.** Windows PCs, Macs and Linux machines can work together through one shared folder. Each shows
  what the others are doing, and an episode can be handed from one to another mid-way. If you turn it on, combined
  episodes go to a faster, free computer by themselves; the two parts of a two-part episode always go together.

## Requirements

- Windows 10/11, an Apple Silicon Mac with macOS 15 or newer, or Linux.
- Plenty of disk space: the captures of one episode are usually 300 to 600 GB. The app checks free space before every
  step.
- Time: after the download, an episode takes roughly 3 to 10 hours, depending on the computer. Runs can be stopped and
  carry on where they were.
- The launcher installs or finds everything else: a private Python, FFmpeg (with x265), VapourSynth and its plugins,
  Decode-Orc and 7-Zip. It asks before installing anything.

## Install and start

Download or clone this repository, then start the launcher for your system:

| System | Start |
|---|---|
| Windows | `FromStunToKill.cmd` |
| Apple Silicon Mac | `FromStunToKill.command` (or `FromStunToKill.app`) |
| Linux | `./FromStunToKill.sh` |

On first start a setup wizard finds or installs the tools and asks where to keep your data and media. The app folder
itself is never written to, so one copy on a network share can serve several computers. Full instructions,
including offline install kits for more machines: [`INSTALL.md`](INSTALL.md).

## Using the app

1. **Add an episode or film.** Pick one from the Archive catalog, or choose "Add from folder…" for your own captures.
2. **Point it at the DVD** of the same program, if you have one. It is optional; without it the app delivers
   from the LaserDisc alone.
3. **Download and prepare.** This fetches the captures, lines them up, decodes their sound and combines them into one
   master. After that the captures are no longer needed.
4. **Make the finished file.** This does everything from the master to the checked file. Steps run from the
   queue, and each shows its progress. A step whose result is still current is not run twice. With automatic sending
   turned on, this starts by itself: on a faster computer of yours that is free, or here.
5. **Answer the reviews.** Some decisions need a person, such as the check that picture and sound are in sync. By default
   the run carries on with its own result meanwhile, and does that work again if you reject it. In Settings you can make
   it wait for you instead, or skip reviews altogether.

![A review: the DVD's 5.1 sound measured against the LaserDisc's, with two edits that do not line up marked in red](docs/screenshots/review.png)

Much of this can also be done on the command line: run the launcher with `cli --help`.

## Documentation

- [`INSTALL.md`](INSTALL.md): installing, updating, install kits, where each computer keeps its files.
- [`docs/adr/`](docs/adr/): the design decisions, one per file (for example
  [several machines](docs/adr/0002-shared-multi-machine-workspace.md),
  [any LaserDisc](docs/adr/0015-titles-beyond-star-trek.md),
  [raw RF decoding](docs/adr/0019-raw-rf-decoding.md),
  [the color conversion](docs/adr/0026-optional-bt470m-conversion.md),
  [automatic sending](docs/adr/0036-episodes-go-to-a-faster-computer.md)).
- [`docs/stage-reference.md`](docs/stage-reference.md): every processing step, its inputs and outputs (generated).
- [`episodes/`](episodes/): records of finished episodes: captures, choices, trims, timing and repairs. No media.
- [`docs/findings/`](docs/findings/): measurements behind the quality decisions.
- [`docs/DEVLOG.md`](docs/DEVLOG.md): the development log and current plan.

## Development

```
python -m pip install -e ".[dev,gui,media]"
ruff check src tests tools
pytest -q
```

Read [`AGENTS.md`](AGENTS.md) before contributing: it has the project's rules (measured values only, no history
rewrites, an ADR for each design decision) and the checkpoint log format. The code is in `src/fstk/`; its layout
is described in [`docs/adr/0001-architecture.md`](docs/adr/0001-architecture.md). Contributions are taken under the
project's own license (see below).

Existing profiles and episode manifests can be imported without changing their source files (`fstk profile import`,
`fstk manifest import`). See the [legacy import notes](docs/v38-reference.md).

## License

FromStunToKill is free software: you can redistribute it and/or modify it under the terms of the GNU General Public
License as published by the Free Software Foundation, either version 2 of the License, or (at your option) any later
version. It comes with no warranty. The full text is in [`LICENSE`](LICENSE).

The VapourSynth plugins in [`vendor/`](vendor/vapoursynth-plugins/README.md) are other projects' unmodified builds, each
under its own license; that page lists the licenses and where the source code is. The LaserDisc captures, DVDs and the
programs on them are not part of this project and are not covered by its license.

## Acknowledgements

FromStunToKill is built on the work of many open-source projects. Among them are Decode-Orc, ld-decode, VapourSynth
and its plugins, FFmpeg and x265, SoX and libsoxr, and Qt for Python. The LaserDisc captures come from the Internet
Archive's Section 31 collection. The
[DS9: Redefined](https://github.com/ds9redefined/ds9redefined) project was the reference this app's methods were
compared against. The full list, with links, is in the app under **Help › About**, and in
[`src/fstk/ui/about.py`](src/fstk/ui/about.py).

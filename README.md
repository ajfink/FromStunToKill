# FromStunToKill

FromStunToKill (`fstk`) turns LaserDisc captures into finished video files. It combines several captures of the
same disc into one cleaner picture and decodes the disc's digital audio. It also restores the original film frames
and encodes a single Matroska file, optionally checked against the DVD of the same programme. The app
started with *Star Trek: Deep Space Nine* and *Voyager* LaserDiscs; it works with any LaserDisc: films, and series
you name yourself.

**Output quality is the goal.** Every decision the app makes is measured on the disc itself, and nothing it cannot
measure is guessed. When a decision needs a person (for example, whether picture and sound are in sync), the
app asks, shows you what it measured, and records your answer.

![A finished episode: the eight stages along the top, each stage done with its time, and the finished file](docs/screenshots/progress.png)

## What it does

- **Sources.** Downloads *Star Trek* LaserDisc captures from the Internet Archive's
  [Section 31](https://archive.org/details/@section_31) collection, or adds your own captures from a folder. Raw RF
  captures (`.ldf`, `.lds`, as made with a Domesday Duplicator) are decoded with ld-decode inside the app.
- **Stacking.** Several captures of one disc are combined with [Decode-Orc](https://github.com/decode-orc/decode-orc),
  so dropouts and noise in one copy are filled from the others. With a single capture, dropout correction runs on it instead.
- **Audio.** The disc's digital (EFM) stereo is decoded and corrected to the disc's measured clock. With a DVD, its
  5.1 track and subtitles are retimed to the LaserDisc picture. An optional lossy 5.1 compatibility track can be added.
- **Picture.** The app measures the film cadence and restores the original film frames. Combed frames are repaired,
  as are the blank frames of CLV discs. Motion-compensated chroma cleanup removes color noise. The picture is
  cropped to the measured image area. No color correction is applied.
- **Delivery.** One x265 encode, remuxed with the audio, chapters and subtitles into
  `<Series> - S01E03 - <Title> - LD.mkv` or `<Title> (<Year>) - LD.mkv`. Two-part episodes are joined into one file.
- **Quality checks.** Every delivery is checked against its own measurements, and a report is written for each episode.
- **Several computers.** Windows PCs, Macs and Linux machines can share one queue and one shared folder. An episode
  can be handed from one machine to another mid-way.

## Requirements

- Windows 10/11, an Apple Silicon Mac with macOS 15 or newer, or Linux.
- Plenty of disk space: one episode needs several hundred GiB while it is being worked on. The app checks free space
  before every step.
- The launcher installs or finds everything else: a private Python, FFmpeg (with x265), VapourSynth and its plugins,
  Decode-Orc, RIFE and 7-Zip. It asks before installing anything.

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
3. **Run to delivery.** Steps run from the queue, and each step shows its progress. A step whose evidence is still
   current is never run twice.
4. **Answer the reviews.** The app stops for the decisions that need a person, such as the A/V sync check, and continues after you answer.

Everything the app does is also available on the command line: run the launcher with `cli --help`.

<p>
<img src="docs/screenshots/settings-video.png" alt="Settings, Video page: x265 10-bit, full color detail, constant quality" width="49%">
<img src="docs/screenshots/about.png" alt="The About window's acknowledgements" width="40%">
</p>

## Documentation

- [`INSTALL.md`](INSTALL.md): installing, updating, install kits, where each computer keeps its files.
- [`docs/adr/`](docs/adr/): the design decisions, one per file (for example
  [several machines](docs/adr/0002-shared-multi-machine-workspace.md),
  [any LaserDisc](docs/adr/0015-titles-beyond-star-trek.md),
  [raw RF decoding](docs/adr/0019-raw-rf-decoding.md)).
- [`docs/stage-reference.md`](docs/stage-reference.md): every processing step, its inputs and outputs (generated).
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
is described in [`docs/adr/0001-architecture.md`](docs/adr/0001-architecture.md).

FromStunToKill began as a rebuild of an earlier script pipeline ("v38"). Data from that pipeline can still be
imported, read-only (`fstk profile import`, `fstk manifest import`); see
[`docs/v38-reference.md`](docs/v38-reference.md).

## Acknowledgements

FromStunToKill is built on the work of many open-source projects. Among them are Decode-Orc, ld-decode, VapourSynth
and its plugins, FFmpeg and x265, SoX and libsoxr, and Qt for Python. The LaserDisc captures come from the Internet
Archive's Section 31 collection. The
[DS9: Redefined](https://github.com/ds9redefined/ds9redefined) project was the reference this app's methods were
compared against. The full list, with links, is in the app under **Help › About**, and in
[`src/fstk/ui/about.py`](src/fstk/ui/about.py).

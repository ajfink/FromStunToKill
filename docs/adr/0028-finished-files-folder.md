# ADR 0028: The folder for finished files holds finished files, by series

Status: accepted (2026-12-23, CP297; owner: "chosen folder gets only the finished .mkv, with the video-only file kept
in the working folder … Proceed. Also give DS9 a /DS9/ folder tier to match /VOY/ so they're treated the same").

## Decision
1. The encoded picture (`…-padfixed-video.mkv`) is written to the episode's `work` folder, not to `out`. The finished
   file, joined pairs and the episodes cut from one disc side stay in `out`.
2. A folder chosen for a kind of file (`roots.*`) is laid out `<folder>/<series>/<episode>/` for every series.

## Existing files
Nothing is moved. A DS9 episode with files in `<folder>/<episode>/` keeps using that folder, encodes made before are
found where they are (the manifest names their folder), and an attempt left in the output folder is finished there.

## Consequences
- The working drive needs room for the encode (`SpaceNeed("work")`); the finished files' drive for the finished file,
  which is now reserved and forecast as well.
- While the finished file is written it is named `….tmp.mkv` in the output folder; a refused one and earlier versions
  stay until the episode is approved, as before.

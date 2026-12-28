# ADR 0021 — How many copies to download and stack, chosen from their sidecars

Date: 2026-12-11 · Status: accepted (owner, 2026-12-11)

## Context

An Archive item holds 4–12 copies (captures) of an episode. Each is about 82 GB (TBC ~79.6 GB, EFM ~2.5 GB, sidecar
`.tbc.json` ~45 MB), so an episode was 330–985 GB to download, all of it stacked.

The measurement is in the claude.ai project, `FINDING-CAPTURE-COUNT.md`:
- **Orc's own estimate across 40 stacked episodes:** a stack has 0.52–0.71 (median 0.60) of the best single
  copy's noise. It also fills dropouts, which each copy has in different places (2,400–7,700 per episode).
- **A model fitted to 36 episodes:** each copy's noise is disc noise every copy shares (13% of the best copy's noise
  power) plus playback noise. L and M players have 3.8 dB more playback noise than P. Orc weights each copy by the
  inverse of its noise. The model gives the stack's noise against the best single copy as: best 3 0.69, best 4 0.65,
  best 5 0.61, all (up to 12) 0.61.
- **The sidecar alone ranks the copies.** It records ld-decode's per-field VITS signal-to-noise, dropouts and field
  count. On six episodes it showed the player effect (P 40.3–41.4 dB against L/M 37.5–38.8 dB) and the outlier
  copies (S02E01 M1: 36,347 dropouts).
- **Orc's "suggested reference" is not a quality ranking.** In all six episodes it was the most complete copy.

## Decision

1. **The copy count.** Settings › General has "Copies to download and stack", 1–12, default 5 for a new profile
   (app preference `copies_default`). Its tooltip carries the table above.
   - Each episode records its own count, `mode.copies`, when its intake starts: the default as it is then, the
     way `mode.lossless_intermediate` is taken.
   - The picker's download row has a copies box, starting at the default, so an episode can be given another
     number before its download.
2. **Every sidecar first, then the best copies** (`archive-download`):
   - When the item has more copies than the count, every `.tbc.json` is downloaded and checked first.
   - The copies are ranked (`workspace/copies.py`):
     - *incomplete* copies last: more than 1% fewer fields than the most complete one;
     - then copies with *many dropouts*: more than 3× the item's median dropout pixels;
     - the rest by median wSNR (bPSNR when there is none), higher first, then fewer dropout pixels.
   - The best ones are downloaded with their EFM.
   - The space check, before the sidecars are here, is sized for the largest copies (`bound_bytes`). The queue's
     forecast uses the same bound.
   - The ranking, each copy's reason and the predicted noise for every count are written to
     `reports/copy-ranking.json`.
3. **A count is only raised.**
   - Copies whose TBC is on disk, whole or in part, are always kept: the choice is those first, then the best
     others. So raising the count adds the next best and nothing is fetched twice.
   - Before anything is downloaded, any number may be picked. After that, the number can only go up: in the
     picker, only higher numbers can be picked, and `Services.set_copies` refuses a lower one. To raise it after a
     download: the picker's box, or right-click › "Use more copies…" on the download or inventory step. That dialog
     shows, for each higher count, that episode's own predicted noise, the copies it adds and about how much more
     it downloads. Then the intake runs again, and the stack and every step after it with it.
   - `download-manifest.csv` may grow by new rows; every earlier row must stay unchanged. Anything else is still
     refused.
4. **Older episodes keep every copy.** An episode whose captures are already inventoried when its intake starts keeps
   `mode.copies` unset, which means every copy, unless its number is raised.
   - A new project that finds captures in its folder records those as its count (CP281): another machine finished
     them, or they are the person's own. Unset, it asked the Archive for every copy nobody had chosen. An unfinished
     download (no `download-manifest.csv`) goes on to the app's default.
5. **Local folders.** `capture-inventory` ranks the pairs of a folder holding more copies than the episode's count,
   and records only the best. Nothing in the folder is touched.
6. **Audio.** The EFM decode is built on each copy's TBC, so the digital audio is chosen from the copies in use.
7. **One copy.** It is rendered unstacked, as before (CP175). The episode report carries "Warning: 1 copy, no
   stacking: its dropouts are not filled …" as a note. It does not block anything.
8. **No captures of its own (CP327).** When an episode's Archive item holds another episode's captures (S03E04), the
   uploader's ready-made stack is used as its one copy (`catalog/readystack.py`). An episode with captures never uses
   it.

## Consequences

- At the default of 5, an 8-copy item downloads about 250 GB less, and a 12-copy item about 575 GB less, for about
  4% more noise than stacking every copy (the model's median, 0.35 dB).
- The ranking is an estimate from ld-decode's own measurements. The direct check, stacking 3, 4 and 5 of S03E06's
  captures and comparing Orc's `stack_sigma`, is still owed.
- If Orc's EFM decode turns out not to need the TBC, audio could again be chosen from every copy's EFM, which is
  small.

# ADR 0053: Records of finished episodes are kept with the code

Status: accepted (2026-12-29, CP340; owner: "let's have our runs store episode diagnostic data here (no media files, but ancillary timing,
trimming, fixing files, etc. - the episode choices and blueprints) ... The goal: References for other developers or users.")

## Decision (`workspace/records.py`, `Services.save_episode_record`)
- When a delivery is finished and developer mode is on, the app writes `episodes/<SERIES>/<CODE>/` in its own folder: `episode.json`
  (captures with checksums, choices, measured values, how each step ended) and the newest report of each kind under a plain name.
- A new run replaces the record. Clearing up or removing an episode works on the data and media folders and never reaches it.
- They are committed and pushed with the code. The app itself does not commit or push.
- This is the one exception to "no device data in the code tree" (ADR 0001).

## Privacy
The repository is public. Records are made from a list of known reports, never by copying a folder. Marks of who and where are left out,
folders become file names, and the names of users and computers are taken out. The text is searched again before it is written; when a
name is still there, no record is written and the log says so. A test searches the committed records too.

## Consequences
- About 0.9 MB for each episode, much of it the list of dropout repairs; Git packs it to about a fifth.
- `tools/records_from_bundles.py` makes records from debug bundles. The first 27 were made that way.
- On a shared app folder a record changes files that Git knows: commit them there before new code is merged.

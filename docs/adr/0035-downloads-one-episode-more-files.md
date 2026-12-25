# ADR 0035: One episode downloads at a time, with as many files as pay off

Status: accepted (2026-12-24, CP305; owner: "S3. Proceed")

## Decision
1. A download starts with two files at once. When that speed has been measured (after a minute to settle, over three
   minutes), a third is tried and then a fourth. Each stays only while the total is at least 10 % faster. Otherwise the
   newest file gives way, and more files are tried again an hour later (`tools/lanes.py`).
2. If the Archive refuses a connection (HTTP 429 or 503), the download goes back to two files until it ends.
3. A file that gives way keeps its bytes and its running checksum and carries on later without reading them again.
4. Files keep their order, so captures still complete one after the other for the work of ADR 0032.
5. The limit below which a slow connection is made again is lowered in proportion with three or four files at once.
6. One episode downloads at a time on a computer; others wait in the queue and say for which one. This replaces the
   owner's rule of 2026-12-01 (only disk space limits downloads). Settings › Processing › "Download one episode at a
   time", on by default; Start anyway on the Queue tab starts one beside it. **Off by default since CP314** (owner
   2026-12-25: "it doesn't seem to be helping"), on every computer: a saved "on" was only the old default written down.

## Not yet known
Whether the Archive gives three or four connections more than two. The log says what was measured ("3 files at once are
38% faster", or "not faster").

# Historical proposed core changes (2026-11-21; not applied to the source tree)

> **Historical record only. Do not copy or apply these changes to the frozen source tree.** The
> current application already contains the relevant behavior; see the parent README.

Source: findings from the fstk rebuild (`Z:\FromStunToKill\docs\findings\`). These were proposed as
core workflow changes under `WORKFLOW_VERSIONING.md`; the frozen source tree was not modified.

## 1. Window-centre audio-rate origin (fstk finding 0001)
* **Files:** `scripts/measure_audio_rate.py`, `tests/test_audio_rate_centre_reference.py` (new).
* **Reason:** each 50 s correlation window was referenced at its start. Correlating a window
  between clocks differing by r ppm aligns window *centers*, so start-referenced pairs bias the
  fitted intercept (A/V origin) by ≈ r × 25 s (+21.6 ms at 864 ppm) while the slope is unchanged.
* **Change (additive, report-only):** the window TSV gains `master_equivalent_centre_time_s`
  (the matched DVD-audio window center mapped through the same picture map); the summary JSON
  (live and `summarize_saved_report`) gains a `centre_referenced` block with OLS/Theil–Sen fits of
  center pairs. Older TSVs without the column get a labeled approximation (`exact: false`) via
  the picture-map slope. Existing fields, columns and their meanings are unchanged; nothing
  approves or writes `ld_corrected`/`skip_s`.
* **Validation:** new tests (exact column, approximation path, mask handling); full non-GUI
  suite in the fstk container: 515 passed, 11 skipped (Tkinter modules not collectable there).
  No real-media run: no saved audio-rate TSV exists on the device yet.

## 2. Windows map: explicit tail trim (fstk finding 0002)
* **File:** `scripts/build_map.ps1`.
* **Reason:** AviSynth `Trim(first, -n)` returns n frames, so `.Trim($TrimStart, -$TrimEnd)` kept
  only `$TrimEnd` frames whenever `video.tail_trim > 0`. All delivered/worked examples used
  `tail_trim = 0`, so no shipped output was affected.
* **Change:** decimated clip is named `dec`; output is `dec.Trim($TrimStart, dec.FrameCount - 1 - $TrimEnd)`;
  when the manifest has a measured `video.frames`, the generated script also asserts
  `out.FrameCount == video.frames`.
* **Validation:** reviewed by inspection only — PowerShell/AviSynth were not available in the
  container. At the time, the owner was asked to run a DryRun and inspect a generated `.avs`;
  that request is retired along with this patch package.

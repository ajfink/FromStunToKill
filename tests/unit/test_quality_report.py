from fstk.quality import report


def _video(resid=0):
    return {"levels": {"clipping": [{"check": "crushed blacks (codes <= 1)", "value": 0.001, "limit": 0.02, "status": "PASS"}]},
            "dropouts": {"found": 5, "concealed": 4, "residual_count": resid,
                         "residual": [{"frame": 240, "reason": "too tall"}] * resid},
            "proof": {"issues": []}, "chroma_decision": {"measured_chroma_std": 1.2, "trigger": 2.5, "applied": None},
            "hybrid": {"status": "NOT NEEDED", "reason": "all film cadence"}}


def test_clean_episode_is_clean():
    rep = report.build("DS9:S01E20", "t", video=_video(), audio={"ld": {"events_found": 0, "repaired": 0}},
                       qc={"summary": {"pass": 9, "warn": 0, "fail": 0}}, fixes=[], duration_s=100.0, frames=2400)
    assert rep["verdict"] == "CLEAN"
    assert "Verdict: CLEAN" in report.render_markdown(rep)


def test_missing_stage_or_leftover_dropout_asks_for_review_and_failed_proof_fails():
    rep = report.build("e", "", video=_video(resid=1), audio=None, qc={"summary": {"fail": 0}}, fixes=[{"frame": 480}],
                       duration_s=100.0, frames=2400)
    assert rep["verdict"] == "REVIEW"
    assert [m["time_s"] for m in rep["moments"]] == [10.0]                # 240/24 s residual; the repair at 480 is not listed
    bad = _video()
    bad["proof"]["issues"] = ["luma changed"]
    assert report.build("e", "", video=bad, audio=None, qc=None, fixes=[], duration_s=1, frames=24)["verdict"] == "FAIL"


def test_moments_are_spread_out_and_ranked():
    spots = [{"frame": f, "reason": "", "strength": 100 + f} for f in (24, 30, 36, 240)]        # 1.0 s, 1.25 s, 1.5 s, 10 s
    ms = report.pick_moments({"dropouts": {"likely_count": 4, "residual": spots}}, None, None, duration_s=100.0, frames=2400)
    assert [m["time_s"] for m in ms] == [1.5, 10.0]                      # the plainest of a cluster


def test_movement_is_no_reason_to_look():
    """S01E10 on Minty (2026-12-28): all 24 "worst moments" were moving hands, poles and glitter. The repair had refused
    them because the picture moved there, and refused spots ranked first."""
    why = "best surround match 9.23 exceeds 2.82 (motion or scene change)"
    old = {"dropouts": {"residual": [{"frame": 20, "reason": why}, {"frame": 240, "reason": "no clean surround to compare"}]}}
    assert [m["time_s"] for m in report.pick_moments(old, None, None, duration_s=100.0, frames=2400)] == [10.0]
    new = {"dropouts": {"likely_count": 1, "residual_count": 900, "residual": [
        {"frame": 480, "reason": why, "strength": 4000.0}, {"frame": 20, "reason": why, "strength": 0.0},
        {"frame": 960, "reason": "no clean surround to compare", "strength": 0.0}]}}
    (one,) = report.pick_moments(new, None, None, duration_s=100.0, frames=2400)
    assert one["time_s"] == 20.0 and one["reason"].startswith(report.LIKELY) and not report.MOVEMENT.search(one["reason"])
    row = next(r for r in report._video_rows(new) if r["area"] == "Dropouts")
    assert "1 of those look like real disc dropouts" in row["detail"]


def test_operator_fixes_are_listed_and_smoothed_ones_flagged():
    ops = [{"first": 10, "last": 11, "action": "interpolate", "note": "dropout", "grain_ratio_vs_neighbour": 0.6,
            "grain_flag": True},
           {"first": 50, "last": 70, "action": "dvd", "rect": [0, 0, 64, 20], "note": "rot band"}]
    rep = report.build("e", "", video=_video(), audio={"ld": {}}, qc={"summary": {}}, fixes=[], duration_s=10,
                       frames=240, operator_fixes=ops)
    rows = [r for r in rep["rows"] if r["area"] == "Operator fixes"]
    assert [r["status"] for r in rows] == ["FLAG", "NOTE"] and "DVD" in rows[1]["detail"] and "64x20" in rows[1]["detail"]


def test_equally_ranked_moments_are_spread_over_the_episode_not_the_opening():
    spots = [{"frame": f, "reason": "no clean surround to compare"} for f in [*range(10, 400, 10), 2200]]
    ms = report.pick_moments({"dropouts": {"residual": spots}}, None, None, duration_s=100.0, frames=2400, limit=4)
    assert len(ms) == 4
    assert max(m["time_s"] for m in ms) > 50


def test_audio_row_counts_everything_left_and_reads_the_loudness_it_was_given():
    """Mac 2026-12-10, S03E03: "300 left as captured" was the length of the example list (213,962 were left, nearly
    all program material the detector caught), and the loudness row read keys the report never had (LRA None)."""
    from fstk.quality.report import _audio_rows

    ld = {"events_found": 219211, "repaired": 5249, "left_count": 213962, "left_programme_material": 213960,
          "left_long_gaps": 2, "left_other": 0, "left_as_captured": [{"time_s": 1.0}] * 300,
          "loudness": {"integrated_lufs": -24.5, "lra_lu": 11.7, "true_peak_dbfs": -2.2}}
    rows = {r["check"]: r for r in _audio_rows({"ld": ld})}
    clicks = rows["LD clicks/gaps (sudden jumps in the waveform)"]
    assert clicks["status"] == "FLAG" and "213,960 left as program material; defects left: 2 gaps" \
        in clicks["detail"]
    assert clicks["detail"].startswith("219,211 sudden jumps found by the click detector")   # CP217: what it counts
    assert rows["loudness (R128, not normalized)"]["detail"] == "-24.5 LUFS, LRA 11.7 LU, true peak -2.2 dBTP"
    ld.update(left_count=5, left_programme_material=5, left_long_gaps=0)
    assert {r["check"]: r for r in _audio_rows({"ld": ld})}[
        "LD clicks/gaps (sudden jumps in the waveform)"]["status"] == "PASS"


def test_fstks_one_frame_detector_is_a_note_and_rf_dropouts_decide_the_flag():
    """S04E04 (CP217): "254758 found, 225341 left" was fstk's frame-to-frame detector (stacked episodes find as
    many), flagged as dropouts; ld-decode's RF dropouts (2,211 in the picture) had no line at all."""
    from fstk.quality import sidecar

    video = {"dropouts": {"found": 254758, "concealed": 26227, "residual_count": 225341, "residual": []}}
    row = next(r for r in report._video_rows(video) if r["area"] == "Dropouts")
    assert row["status"] == "NOTE" and "one-frame defects" in row["check"] and "film dirt" in row["detail"]
    one = {"L1": {"label": "L1", "white_snr_db": {"median": 36.3, "p10": 35.3, "p90": 37.3},
                  "black_psnr_db": {"median": 38.9, "p10": 38.0, "p90": 39.7},
                  "dropouts": {"count": 3157, "samples": 40862, "in_picture": 2211, "in_picture_samples": 27791,
                               "fields_with": 3054, "longest_samples": 83}}}
    snr, rf = sidecar.rows(one, labels=["L1"], corrected=False, stack_gain_db=None)
    assert "white 36.3 dB (35.3-37.3), black 38.9 dB" in snr["detail"] and "master's signal-to-noise" in snr["detail"]
    assert rf["status"] == "FLAG" and rf["detail"].startswith("2,211 in the picture (3,157 in all")
    assert sidecar.rows(one, labels=["L1"], corrected=True, stack_gain_db=None)[1]["status"] == "PASS"
    two = {**one, "P1": {**one["L1"], "label": "P1", "white_snr_db": {"median": 41.6, "p10": 40.6, "p90": 42.5}}}
    snr, rf = sidecar.rows(two, labels=["P1", "L1"], corrected=False, stack_gain_db=4.4)
    assert "stack 4.4 dB cleaner than the best capture alone (about 46.0 dB white)" in snr["detail"]
    assert rf["status"] == "PASS" and "filled from the other captures" in rf["detail"]


def test_cross_colour_is_reported_as_an_excess_and_the_disc_sound_errors_get_a_row():
    rows = report._video_rows({"cross_colour_ratio": 1.164, "cross_colour_excess": 0.81})
    assert rows[0]["detail"].startswith("0.81 codes above flat areas (ratio 1.164")
    sel = {"capture": "L1", "comparison": [{"capture": "L1", "assessment": "POOR", "c2_uncorrectable": 175,
                                            "muted_samples": 2076, "missing_sections": 1}]}
    row = report.efm_row(sel)
    assert row["status"] == "NOTE" and "175 uncorrectable C2 frames, 2,076 samples muted" in row["detail"]
    assert "the only capture" in row["detail"] and report.efm_row(None) is None


def test_the_chroma_cleanup_row_gives_its_effect_before_and_after():
    """ADR 0025: what the cleanup took away, on the same frames; a note when it took little."""
    cd = {"mode": "auto", "measured_chroma_std": 1.8, "applied": {"method": "mvtools-degrain2"},
          "effect": {"noise_before": 1.8, "noise_after": 1.1, "noise_change_pct": -38.9, "flicker_before": 1.7,
                     "flicker_after": 0.7, "flicker_change_pct": -58.8, "frames": 3, "little_effect": False}}
    row = report._chroma_row(cd)
    assert row["status"] == "PASS" and "color noise 1.8 → 1.1 (-38.9%)" in row["detail"]
    little = report._chroma_row({**cd, "effect": {**cd["effect"], "noise_after": 1.75, "noise_change_pct": -2.8,
                                                  "little_effect": True}})
    assert little["status"] == "NOTE" and "took little away" in little["detail"]
    assert report._chroma_row({"mode": "off", "measured_chroma_std": 1.8, "applied": None})["detail"].startswith("off")
    old = report._chroma_row({"measured_chroma_std": 1.2, "trigger": 2.5, "applied": None})   # before CP223
    assert old["check"] == "chroma noise" and "trigger 2.5" in old["detail"]


def test_the_subtitle_row_says_how_the_file_and_the_dvd_compare():
    from fstk.quality.audio import judge_subtitles
    from fstk.quality.report import _audio_rows

    def row(sub):
        return next(r for r in _audio_rows({"ld": {}, "subtitles": sub}) if r["area"] == "Subtitles")

    early = {"best_shift_s": 0.55, "status": "FLAG"}
    r = row(judge_subtitles(early, 0.5))
    assert r["status"] == "PASS" and "0.55 s before the speech, on the DVD 0.50 s before the speech" in r["detail"]
    assert row(judge_subtitles(early, -0.2))["status"] == "FLAG"
    assert row(early)["status"] == "NOTE"                                    # a report from before the comparison

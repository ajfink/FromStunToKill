"""Plain-language help for each step, shown as the tooltip of its row in the Progress tab.

Keyed by stage id (a plan step names its stage). Each entry: what the step does, what it produces, and whether a
person is asked to look/listen before the run goes on. Kept here, next to the UI, so the words are written for the
person running the app rather than for the code; ``tests/unit/test_step_help.py`` checks every stage has one.
"""
from __future__ import annotations

import re

#: The short name a person sees for each step (the stage id stays in the tooltip, for the log and bug reports).
STEP_NAMES: dict[str, str] = {
    "archive-download": "Download captures", "capture-inventory": "List the captures",
    "efm-decode": "Decode digital sound", "efm-select": "Choose the best digital sound",
    "stack-reference": "Line up the captures", "stack-render": "Combine captures",
    "cadence-evidence": "Find the film frames", "dvd-probe": "Check the DVD file", "dvd-alignment": "Match LaserDisc to DVD",
    "video-trim": "Set start, end and frame map", "dvd-ld-audio": "Sync LaserDisc stereo",
    "dvd-free-audio": "Sync LaserDisc stereo (no DVD)", "dvd-retime": "Move DVD 5.1 and subtitles",
    "stretch-preview": "Preview video-shot scenes", "frame-fixes": "Apply your frame fixes",
    "fix-preview": "Preview your frame fixes", "video-quality": "Finish the picture", "encode-final": "Encode video",
    "audio-quality": "Repair and check sound", "remux": "Build the file", "qc-report": "Check the file",
    "av-correction": "Correct the sync", "episode-report": "Write the episode report",
    "pair-join": "Join the two parts", "programme-start": "Program start", "sound-tracks": "Sound",
    "picture": "Picture", "programme-end": "Side end", "side-join": "Join the sides",
    "episode-splits": "Episode starts", "episode-split": "One file per episode", "disc-chapters": "Chapters",
    "rf-decode": "Decode the RF capture", "ac3-sound": "Dolby Digital",
}

#: the names the steps had before the plain names (UI plan batch A, 2026-12-17); shown in the tooltip so the log,
#: older notes and bug reports still match
FORMER_NAMES: dict[str, str] = {
    "archive-download": "Download", "capture-inventory": "Capture inventory", "efm-decode": "EFM audio decode",
    "efm-select": "EFM audio choice", "stack-reference": "Stack reference", "stack-render": "Stack render",
    "cadence-evidence": "Film cadence", "dvd-probe": "DVD probe", "dvd-alignment": "DVD alignment",
    "video-trim": "Video trim", "dvd-ld-audio": "LD audio", "dvd-free-audio": "LD audio (no DVD)",
    "dvd-retime": "Retime 5.1", "stretch-preview": "Stretch previews", "frame-fixes": "Frame fixes",
    "fix-preview": "Fix preview", "video-quality": "Video quality", "encode-final": "Encode",
    "audio-quality": "Audio quality", "remux": "Remux", "qc-report": "QC", "av-correction": "A/V correction",
    "episode-report": "Episode report", "rf-decode": "Decode RF",
}

#: reviews by their person-facing name (ids unchanged)
REVIEW_NAMES: dict[str, str] = {"dvd-alignment": "LaserDisc-to-DVD match", "cadence-review": "Film frames",
                                "programme-start": "Program start", "retime-audio": "Moved DVD 5.1",
                                "delivery": "Sync check and approval", "ld-clock": "LaserDisc sound timing",
                                "flagged-frames": "Look at the frames"}

#: the eight stages a person sees (UI plan): (name, overview.GROUPS group or "Delivered")
STAGES: list[tuple[str, str]] = [("Download", "Download"), ("Combine", "Stack"), ("Line up", "Align"),
                                 ("Sound", "Audio"), ("Picture", "Video"), ("Encode", "Encode"), ("Check", "QC"),
                                 ("Done", "Delivered")]
STAGE_OF_GROUP: dict[str, str] = {group: name for name, group in STAGES}


def step_name(stage_id: str, fallback: str = "") -> str:
    """Short person-facing name of a stage (falls back to the given text, then the id)."""
    return STEP_NAMES.get(stage_id) or fallback or stage_id


#: a plan's step id where it is not its stage's (the ids stay in the log and in saved files)
STAGE_OF_STEP: dict[str, str] = {
    "download": "archive-download", "inventory": "capture-inventory", "cadence": "cadence-evidence",
    "ld-audio": "dvd-ld-audio", "retime": "dvd-retime", "encode": "encode-final", "qc": "qc-report",
    "ac3": "ac3-sound", "sound": "sound-tracks",
}

#: recorded files by what they are, for Files and values and for messages
FILE_NAMES: dict[str, str] = {
    "align_npy": "Match to the DVD, frame by frame", "alignment_report": "Match to the DVD, report",
    "alignment_sheet": "Match to the DVD, pictures", "alignment_summary": "Match to the DVD, summary",
    "audio_quality_report": "Sound check, report", "audio_timing_report": "Sound timing, report",
    "cadence_sheet": "Film frames, pictures", "cadence_summary": "Film frames, report",
    "di_map": "Frames to repair", "disc_chapters": "Chapters", "dvd": "DVD",
    "encode_script": "Script: film frames", "manualfix_script": "Script: your frame fixes",
    "finish_script": "Script: finished picture", "lossless_script": "Script: saved finished picture",
    "episode_contact_sheet": "Episode in pictures", "episode_quality_report": "Episode report",
    "hybrid_plan": "Scenes shot on video", "ld_analogue_native": "LaserDisc analog sound",
    "ld_audio_finished": "LaserDisc sound, finished", "ld_corrected": "LaserDisc sound, repaired",
    "ld_native": "LaserDisc digital sound", "ld_synced": "LaserDisc sound, in sync",
    "ld_descriptors": "LaserDisc picture index", "dvd_descriptors": "DVD picture index",
    "lossless_intermediate": "Finished picture, saved", "manualfix_report": "Your frame fixes, report",
    "quality_fixes": "Picture repairs", "quality_video_report": "Picture check, report",
    "retime_map": "DVD timing map", "retimed_51": "DVD 5.1 sound, moved", "retimed_srt": "DVD subtitles, moved",
    "stack_master": "Combined picture", "stack_project": "Decode-Orc project of the captures",
    "stretch_previews": "Previews of video-shot scenes", "tfm_log": "Film frame log",
}


def step_label(step_id: str) -> str:
    """"stack-render" or "encode" (a step's or a stage's id) → "Combine captures", "Encode video"; "" for others."""
    return STEP_NAMES.get(STAGE_OF_STEP.get(step_id, step_id), "")


_LEAD = re.compile(r"^([a-z0-9]+(?:-[a-z0-9]+)*): ")
_IDS = re.compile(r"(?<![\w./\\-])(" + "|".join(sorted((re.escape(i) for i in {*STEP_NAMES, *STAGE_OF_STEP} if "-" in i),
                                                       key=len, reverse=True)) + r")(?![\w/\\-]|\.\w)")
_NOT_SET = re.compile(r"value:(\S+) \((?:\S+) is not measured/recorded yet\)")
_NO_FILE = re.compile(r"artifact:(\w+) \((?:missing or empty: )?(.*?)\)(?=;|$)")


def plain(text: str) -> str:
    """A message for the screen: steps and files by the names the window uses, no internal ids. The log keeps the
    original (owner 2026-12-24, batch 1 of the deep analysis: "run video-quality again" named no button)."""
    if not text:
        return text
    lead = _LEAD.match(text)
    if lead and (name := step_label(lead[1])):
        rest = text[lead.end():]
        while (again := _LEAD.match(rest)) and step_label(again[1]) == name:       # "stack-render: stack-render: …"
            rest = rest[again.end():]
        return f"{name}: {plain(rest)}"
    text = text.replace("prerequisites not met: ", "something it needs is not there: ")
    text = _NOT_SET.sub(lambda m: f"“{m[1].split('.', 1)[-1].replace('_', ' ').replace('.', ' ')}” is not measured yet", text)
    text = _NO_FILE.sub(lambda m: f"the file “{FILE_NAMES.get(m[1], m[1].replace('_', ' '))}” is missing"
                        + (f" ({m[2]})" if "is not declared" not in m[2] else ""), text)
    text = re.sub(r"\bresumes at ([a-z0-9-]+)", lambda m: f"resumes at “{step_label(m[1]) or m[1]}”", text)
    text = re.sub(r" ?\(ADR \d{4}\)", "", text)
    return _IDS.sub(lambda m: f"“{step_label(m[1])}”", text)


#: (what it does, what you get, when it stops for you — "" when it never does)
STEP_HELP: dict[str, tuple[str, str, str]] = {
    "archive-download": (
        "Downloads this episode's LaserDisc captures from the Internet Archive and checks every file (size and MD5). "
        "Every capture's small sidecar (JSON) comes first; the captures are ranked from it and only the best are "
        "downloaded (the episode's captures number, from Settings › General). An interrupted download resumes where it "
        "stopped. As soon as one capture is here, its sound is decoded and it is prepared for lining up while the "
        "others still download.",
        "The capture files in your downloads folder, and the ranking of the captures (reports/copy-ranking.json).",
        ""),
    "capture-inventory": (
        "Pairs each capture's picture, metadata and audio files, names the captures (L1, M1, P1 …) and confirms "
        "they are all the same episode. A folder with more captures than the episode's number uses the best of them.",
        "The list of captures every later step uses.",
        ""),
    "efm-decode": (
        "Decodes each capture's digital sound and checks it. (Technically: the EFM data, decoded with Decode-Orc.) "
        "Captures already decoded during the download are kept.",
        "One verified audio file per capture, with how much of it was damaged.",
        ""),
    "efm-select": (
        "Picks the capture whose digital audio is least damaged (fewest silenced samples). You can override the "
        "choice with a note.",
        "The audio capture the rest of the episode uses.",
        ""),
    "stack-reference": (
        "Lines up all the captures and chooses the best one as the reference, so every picture can be built from "
        "all of them. Technically: Decode-Orc's alignment; its CLV time-code padding frames are left out of the plan "
        "(ADR 0004). What was measured during the download is used, so then this takes much less time.",
        "The stack plan: reference capture, how the captures line up, and the frame count.",
        ""),
    "stack-render": (
        "Combines all the captures, picture by picture, into one cleaner picture: the combined master file. "
        "Technically: Decode-Orc's stack, written losslessly (FFV1). An existing master is reused; one still holding "
        "time-code padding frames loses them by a lossless copy.",
        "The stack master that every picture step reads.",
        ""),
    "cadence-evidence": (
        "Measures the film cadence (which fields belong to which film frame) across the whole episode, finds the "
        "stretches that need repair, and finds the visual-effects stretches that were finished on video rather "
        "than film (see “Preview video-shot scenes”). In the same pass every shot is measured field by field, which finds "
        "video-shot scenes exactly to the picture; the final review offers those to interpolate.",
        "The cadence map, the repair ranges and the list of video-origin stretches for video-trim.",
        "Stops for your review only when the measurements fall outside what earlier episodes showed."),
    "dvd-probe": (
        "Checks the DVD rip: its streams, timestamps, frame count, and a fingerprint of the file.",
        "A verified description of the DVD the alignment and audio steps use.",
        "Optional: once it is done, the Save icon beside its name saves this DVD's opening pack, so people without the DVD "
        "can still find the episode's start on the LD."),
    "dvd-alignment": (
        "Matches every LaserDisc picture to its DVD picture, act by act, and checks the match on real pictures.",
        "Which DVD frame each LD frame shows, used for trims, audio timing and DVD frame fixes.",
        "Stops for your review (pictures side by side) when any automatic check is unsure."),
    "programme-end": (
        "For a film on several sides, on every side but the last: makes one picture per second of the side's last two "
        "minutes, so you can choose where it ends before the next side, or cut only black at the change.",
        "Where this side ends in the joined film.",
        "Waits for your choice (Episode › Side end…, or the banner's buttons)."),
    "side-join": (
        "On the last side of a film on several sides, once every side's delivery is approved: puts the sides end to "
        "end in one file by stream copy, a chapter per side, and checks it.",
        "The film as one file, named for the film; each side's own file stays.",
        "Waits until every side is approved; Episode › Join the sides runs it again on its own."),
    "rf-decode": (
        "Turns raw RF captures (a Domesday Duplicator's .ldf/.lds files) into ordinary captures: picture, analogue "
        "sound and digital sound. Technically: ld-decode writes a TBC capture with its JSON and EFM in the episode's "
        "own folder; the app installs ld-decode the first time.",
        "The decoded captures the intake goes on with; afterwards the app offers to delete the RF files.",
        "Asks NTSC or PAL when the file names do not say (Episode › Video system…)."),
    "ac3-sound": (
        "For NTSC raw RF with Dolby Digital turned on: the disc's AC-3, placed exactly like the LD sound and cut to "
        "the picture, stored losslessly.",
        "The file's 5.1 track, titled as the disc's Dolby Digital (a 2.0 AC-3 adds nothing).",
        "Runs by itself."),
    "disc-chapters": (
        "For a disc that is not Star Trek: reads the chapter numbers the disc carries in its capture and places each "
        "on the delivered picture.",
        "The delivered file's chapters (none when the disc has no chapter numbers).",
        "Runs by itself; refuses only when a chapter cannot be placed exactly."),
    "episode-splits": (
        "For a side with several episodes: suggests where each episode starts (the black between them) and shows the "
        "two minutes around each, so you can keep the suggestions or pick the first picture yourself.",
        "Where the side is cut into episodes; the encode puts a key frame at each.",
        "Waits for you (Episode › Episodes on this side…, or the banner's buttons)."),
    "episode-split": (
        "Once the side's delivery is approved: one file per episode, the picture copied from its key frame, every "
        "sound cut at the exact sample, and each file checked.",
        "The episodes as their own files, named by series and episode; the side's file stays.",
        "Waits until the side's delivery is approved."),
    "picture": (
        "For a disc that is not Star Trek and has no DVD: decides whether the picture is film (pulldown removed, or "
        "PAL fields matched), video (every field a frame) or kept interlaced, from the film pattern measured before.",
        "The delivered picture's rate: 23.976p or 25p for film, 59.94p or 50p for video, 29.97i or 25i interlaced.",
        "Waits for your choice only when the film pattern is unclear (Episode › Picture…, or the banner's buttons)."),
    "sound-tracks": (
        "Finds the disc's sound tracks, digital and analogue, and measures whether each is stereo or mono. (The "
        "digital one is decoded from the EFM data; the analogue one is written by ld-decode next to the capture.)",
        "Which sound the delivered file carries, and the track titles.",
        "Waits for your choice only when the disc has both (Episode › Sound…, or the banner's buttons)."),
    "programme-start": (
        "Without a DVD: makes one picture per second of the first two minutes, so you can pick where the program "
        "starts, or include everything. Star Trek first tries the DVD opening pack and the fade-up from black, and "
        "asks only when neither finds the start.",
        "Your choice, which the video trim starts the output at.",
        "Waits for your choice (Episode › Program start…, or Include everything in the banner); Star Trek passes "
        "on its own when its rule finds the start."),
    "video-trim": (
        "Decides which LaserDisc picture becomes which film frame, finds where the program starts and ends, and "
        "writes the script the final encode runs. (The film-frame map is also called IVTC.)",
        "The verified encode script and the trims.",
        ""),
    "dvd-ld-audio": (
        "Times the LaserDisc stereo against the DVD through the picture alignment and builds a sample-exact LD "
        "track at the measured rate. If the timing is only a little less precise than the automatic limit, it "
        "waits for you on the Reviews tab (Approve, or Reject to measure again); a much worse one stops.",
        "The LD stereo track, in sync with the picture.",
        ""),
    "dvd-free-audio": (
        "Without a DVD: uses the LaserDisc stereo at the disc's own 44.1 kHz and places it from the capture "
        "geometry, after checking its length against the picture.",
        "The LD stereo track, in sync with the picture.",
        ""),
    "dvd-retime": (
        "Moves the DVD's 5.1 audio and English subtitles onto the LaserDisc timeline (finding the DVD's edits "
        "automatically) and checks the result against the LD audio.",
        "The retimed 5.1 track and subtitles.",
        ""),
    "stretch-preview": (
        "<b>Why:</b> DS9's scenes were shot on film (24 pictures a second), but many of its visual effects (space "
        "shots, phasers, transporter beams, computer screens) and some titles were finished on video, which has 30 or 60 "
        "pictures a second. For film the app recovers the original 24 pictures exactly. A video scene has no hidden film "
        "pictures to recover, so at the same 24 a second as the rest some of its pictures are left out, and movement can "
        "hitch."
        "<br><br><b>What:</b> for each such scene this makes a short side-by-side clip. Left, the scene as it is: real "
        "pictures only. Right, <i>interpolated</i>: even movement; one picture in four is the captured one and RIFE, a "
        "program that draws the picture between two others, makes the three between. Where a drawn picture would be a "
        "smear, the real one is used. The drawn pictures are kept and used if you choose the scene.",
        "Preview clips and the drawn pictures; nothing here is delivered unless you choose it.",
        "None in this step. In the final review (tab “Video-shot scenes”) you watch each clip and choose "
        "for each scene; the default needs no action."),
    "frame-fixes": (
        "Applies the frame fixes you chose in the final review (redraw, patch a region, or borrow from the "
        "DVD) and interpolates the video-shot scenes you chose there. A single picture that none of the captures has "
        "is redrawn from the frames on either side without "
        "asking, and the episode report lists it. With neither, the picture is passed on unchanged. Every replaced frame "
        "can be seen before and after in the final review, tab “Redrawn frames”.",
        "The picture chain the final encode reads.",
        ""),
    "fix-preview": (
        "Shows one proposed frame fix before you choose it: the frames around it as captured and as fixed.",
        "Preview pictures and clips; nothing here is delivered.",
        ""),
    "video-quality": (
        "One pass over every picture: levels, grain, chroma noise, dropouts and the active picture area. Builds "
        "the finishing script: dropouts and thin lines repaired with picture from the frame before or after, dark dots in "
        "bright letters and windows filled from the frames around, the letters of credits and titles cleaned from all frames "
        "they stand still in, crop, and color noise reduced. Everywhere else the "
        "brightness, and with it the grain, stays exactly as it is.",
        "The finishing script and the picture-quality measurements.",
        "When frames look damaged, you can look at them here, before the encode, and have them made again. You then see how they "
        "came out. Nothing waits when “Skip human reviews” is on."),
    "encode-final": (
        "The one final video encode, with the episode's output settings (default x265 10-bit 4:2:2), checked "
        "frame by frame before it is used.",
        "The delivered video stream, kept in the working folder.",
        ""),
    "audio-quality": (
        "Finds clicks and digital gaps in the LD stereo and fills only short, clearly broken ones; checks channels, "
        "phase and layout; measures loudness without changing it; checks subtitle timing against speech.",
        "The finished audio tracks and their measurements.",
        ""),
    "remux": (
        "Puts the encoded video, the LD stereo, the DVD 5.1 and the subtitles (when there are any) into one file, "
        "without re-encoding the video.",
        "The deliverable file.",
        ""),
    "qc-report": (
        "Checks the deliverable end to end: decodes every frame, counts frames, lists streams, tests seeking, "
        "and flags single black frames and retime gaps.",
        "The QC report.",
        "Ends in the delivery review: you watch and listen at the points it picks, then approve or ask for fixes."),
    "av-correction": (
        "Records what you heard in the A/V check (in sync, audio early, audio late) and works out the correction "
        "the audio, remux and QC steps then apply.",
        "The next audio offset/drift correction.",
        ""),
    "episode-report": (
        "Gathers every quality and QC result into one report next to the deliverable and makes a contact sheet "
        "of the places worth a look.",
        "The episode report and contact sheet.",
        ""),
    "pair-join": (
        "Puts the approved Part I and Part II of a two-part story end to end in one file, without re-encoding, with "
        "a chapter at the start of each part, and checks it decodes and holds every frame and subtitle of both.",
        "The joined file next to Part II's (e.g. \"Voyager - S01E01-E02 - Caretaker - LD.mkv\"); the two parts stay.",
        "Waits until both parts' deliveries are approved and their files are on this machine."),
}

STATUS_HELP = {
    "pending": "Waiting for the steps it needs to finish.",
    "running": "Working now.",
    "passed": "Finished and checked.",
    "failed": "Stopped with a problem; the message on the right says what. Fix it and run again: finished steps "
              "are kept.",
    "blocked": "Cannot start yet (for example, not enough free disk space, or an earlier step is not done). Work in the "
               "queue that waits for disk space goes on by itself once there is room.",
    "awaiting-review": "Waiting for you: open the Reviews tab to look or listen and decide.",
    "stale": "Its inputs changed since it finished, so it will run again.",
    "again": "Its turn comes in this run. It ran before; if it was done and what it is made from comes out the same, it is kept "
             "as it is.",
    "cancelled": "It was running when the run was stopped; it starts over next time.",
    "not-started": "The run was stopped before this step began; it runs next time.",
    "interrupted": "Will run again: the app closed while it was running.",
}


def step_tooltip(stage_id: str, title: str = "") -> str:
    """Rich-text tooltip for a step row."""
    from fstk.ui.colours import readable

    what, result, review = STEP_HELP.get(stage_id, ("", "", ""))
    gray = readable("#808080", tooltip=True).name()
    head = f"<b>{step_name(stage_id, title)}</b>" + (f" <span style='color:{gray}'>({stage_id})</span>"
                                                       if stage_id in STEP_NAMES else "")
    if stage_id in FORMER_NAMES:
        head += f"<br><span style='color:{gray}'>formerly “{FORMER_NAMES[stage_id]}”</span>"
    if title and title != step_name(stage_id, title) and title != FORMER_NAMES.get(stage_id):
        head += f"<br><span style='color:{gray}'>{title}</span>"
    if not what:
        return head
    parts = [head, what, f"<i>Produces:</i> {result}"]
    parts.append(f"<i>Your part:</i> {review}" if review else "<i>Your part:</i> none, it runs on its own.")
    return "<qt>" + "<br><br>".join(parts) + "</qt>"

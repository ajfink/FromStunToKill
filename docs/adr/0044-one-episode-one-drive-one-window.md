# ADR 0044: A pause is one episode's, downloads take turns per drive, the window asks no drive itself

Status: accepted (2026-12-25, CP318; owner: "Pause/Resume needs to be per-download / per-episode", and of the proposals made after
the "Not responding" report: "Just do these"). Replaces the app-wide pause, and ADR 0042's "downloads no longer wait for each other".

## Before
On 2026-12-25 the windows on the Flex and the Legion stopped answering for 20 to 69 seconds, over and over. Three things came
together:
- **Pause held everything.** One switch for the whole app: pausing S01E04 also held S01E06's download on another drive, and the
  debug bundle, which runs a tool to collect the versions.
- **All episodes downloaded at once**, several files each, to one USB hard disk that was also being read to send an episode. The
  disk was busy 96 % of the time, and a question to it took from half a second to several seconds.
- **The window asked that disk, and the shared folder, itself**: 900 questions to open the add-episode window, a reading of every
  capture to open the hand-off window. While it waited, it could not answer.

## Decision
1. **A pause belongs to one episode's run.** Its cancel switch carries its own pause switch, and every tool of the run gets it from
   there. A tool that belongs to no run (version checks, the debug bundle) is never paused.
2. **A paused run gives its turn away.** While it is paused, another episode's heavy step may run. Resumed, it waits until that
   step is over: two heavy steps never run at once.
3. A paused item in the queue does not start, does not count as active, holds up no download, and is not sent to another computer
   by itself. The pause is saved, so it outlasts a restart.
4. **Downloads take turns per drive.** Setting "Downloads": one episode at a time on each hard disk (default), one at a time, or all at
   once. Folders on the same drive count as one. The old check mark "Download one episode at a time" is retired; everybody starts
   at the default.
5. **The window's own thread asks neither a drive nor the shared folder for anything a click has to wait for.** `ui/background.py`:
   `ask` brings the answer when it has come, `Latest` does so for questions of which only the last one matters, and `waiting` shows a
   small notice for what the person asked for and cannot go on without. A window opens with what the app knows, says what it is
   still asking, and everything that does not need the answer works at once.
6. A hand-off reads the files that go along in the background. After that it is asked once more whether the episode is still
   idle here and still wanted elsewhere: an automatic one can be kept here during the reading.
7. The thread of a question holds nothing of Qt. An object of the window that another thread lets go of last crashes the app.
8. The app's parts are loaded in the background after the start, so that the first click on Settings does not read them from a busy
   shared folder.

## Later
CP329 (2026-12-28, owner: "Let's undo the one-download-per-drive if the drive is an SSD"): downloads to a drive that says it is
an SSD wait for nobody (`workspace/drivekind.py`). A drive that does not say, a network drive among them, is treated as a hard
disk.

## Not covered
- Leaving room on the network when an episode is sent (proposed, not chosen).
- Small questions about the one episode that is shown (its settings and manifest, in the working folder) are still asked by the
  window.
- Taking over an episode still reads the shared folder in the window.

# ADR 0039: Tools are started one way, stages declare them, and short locks belong to the system

Status: accepted (2026-12-25, CP311; owner on the findings of `claude/DEEP-ANALYSIS-4.md`: "Do 1-4 all in one commit
instead of four"). Carries out rule 3 of ADR 0001.

## Why
A review on 2026-12-24 found six faults with a common cause: the same thing done in several places, one of them wrong.
The worst: a DVD whose sound could not be read to its end gave a 5.1 of full length whose rest was silent, and the check
after it called the silent part "too unlike to compare" and passed.

## Decision
1. **Every tool is started in `fstk.tools.process`**: `run`/`run_pipeline`, or `Stream` for one that the app reads or
   writes block by block (the frame reader, the lossless writer, the 5.1's decoders and encoder, the resampler). Each gives
   a log, what the tool said, its exit code, cancel (also while it hangs), pause, and an end to everything it started. A
   test refuses `subprocess` elsewhere in `src/fstk`, except the app's own restart, the system's helpers and the installer.
2. **The priority is set from outside**, after the start (`_start`), not in the child before it: Python calls that unsafe in a
   program with threads, and Python 3.12 and later warn about it.
3. **A stage names its tools** (`tools = (...)`), and the check before a run asks for these. A test follows each stage's calls
   and compares.
4. **A source that ends early stops the step.** `render_51` allows half a second (the map asks for up to 0.05 s more than a
   DVD's listed length on three of 28 episodes) and otherwise raises, with the time reached and the decoder's words.
   Silence in the 5.1 where the LaserDisc has sound (`fstk.media.silence`: 2 s or more) fails its check. 10 s or more, where the
   DVD's own stereo has sound too, stops the step.
5. **Short sections are guarded by a lock of the operating system** (`fsio.system_lock`): it goes when its owner ends, however
   it ends. Used for saving a manifest and the queue, and for the disk space ledger. The manifest's old lock file is still
   written beside it for a window that runs an older version during an update. The job locks and the queue-runner lock are held
   for hours and stay as they were.
6. **The queue decides what may start without holding its lock**, and looks again under the lock before it starts it.
7. **A save of a run's state is tried again** for about half a minute before the run ends over it.
8. **Without `LOCK.json` nothing is installed**: the launcher waits a few seconds, then says so. The newest plugins do not all
   work together (mvutensils 10 and later are outside what vsjetpack 2.2 takes; pyproject.toml now says it).
9. **GitHub renders a real QTGMC repair** on each system with the plugin versions users get, and once a week with the newest
   that pyproject.toml allows. The unit tests also run on Python 3.15.

## Files finished before
Run › "Check the sound of finished files…" (`fstk check-sound`) compares each finished file's 5.1 with its LaserDisc sound and
changes nothing. On 2026-12-25 the ends of the 59 finished files with a 5.1 on the Legion's drives were checked (a DVD that
ended early leaves silence to the end): none has the fault.

## Left out
Splitting the four largest files, and the full plan/run separation of the stages (findings A and E to G of the review).

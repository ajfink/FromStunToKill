# ADR 0042: "Download and prepare" ends with the combined picture, and the episode goes on by itself

Status: accepted (2026-12-25, CP314; owner: "Let's move producing the Stack master and any other necessary collateral into
the "Download and prepare" phase", "so there's a complete Download -> keep working on the best machine flow"). Extends ADR
0032, 0036 and 0038.

## Before
The captures were combined as the first step of "Make the finished file". An episode could therefore move without its captures
only after somebody had started that second part, on the computer it was going to leave.

## Decision
1. **The first part also combines the captures.** `stack-render` is the last step of the intake plan. It starts when the
   captures are lined up, beside the decoding of their sound, and takes its turn as a heavy step.
2. **After it nothing reads the captures.** What moves is the combined master, the chosen disc sound, the stack project and
   the DVD, about 40 GB in place of about 400 GB. Exception: analog or Dolby Digital sound without a DVD is still read from
   beside the captures by the second part. Such an episode keeps its captures and stays where it is until that is done.
3. **The second part keeps the step.** It takes the master over from the first part without reading it, checks one that came
   from another computer, and combines an episode that an older version prepared.
4. **With automatic sending on, the second part joins the queue by itself** when the first is done. Before it starts, the queue
   asks where it should go: a computer that takes part, is free (downloads do not count), has room and is done at least 15
   minutes sooner. There it joins the queue when the files have arrived. Otherwise it starts here.
5. **It does not start by itself** without a DVD choice (the app asks, then goes on), when finished work would be replaced, or
   while the other part of a two-part story is not prepared. A queue that somebody stopped stays stopped.
6. **A master is made again when the captures are not the ones it was made from.** It was reused whenever the number of frames
   was the same, so a capture added later was left out. The earlier master is kept as `….other-captures.mkv`.

## Cost
Combining now always runs on the computer that downloaded, also when that is the slowest (3 hours on the Flex, 20 minutes on the
Mac). Sending the captures first would take about an hour and the room for them twice.

## Not covered
The choice looks at what is free now. It does not wait for a faster computer that is nearly done.

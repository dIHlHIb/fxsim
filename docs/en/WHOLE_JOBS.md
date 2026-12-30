# 180 whole jobs: an agent with fxsim, the same agent with MATLAB

29 December 2026. The same small model (Claude Haiku 5.5) was given 180 design jobs twice: once with fxsim and without MATLAB, once with MATLAB, Simulink and Fixed-Point Designer R2026b and without fxsim. Every design it handed in was then built and run in the real Simulink by a grader that did not know which side it came from.

The fxsim measured was a candidate of 29 December (package `f23feeb5f988`). It was never published and was withdrawn the same evening for faults that we found ourselves; a search of the files found none of them in the hand-ins of this test.

| | with fxsim | with MATLAB |
|---|---:|---:|
| **right** | **157 (87.2 %)** | **171 (95.0 %)** |
| 95 % interval, if the jobs were independent | 81.6 to 91.3 % | 90.8 to 97.3 % |
| wrong | 22 | 6 |
| nothing finished handed in | 1 | 3 |

Both right in 150 jobs, only fxsim in 7, only MATLAB in 21, neither in 2.

**What this does not show.** Before the run we had written down one claim: that the agent with fxsim is not worse by more than 10 points. **It is not shown.** The gap is 7.8 points against fxsim; the cautious bound laid down beforehand is 15.7 points against fxsim, beyond the 10 allowed; drawing the 15 authors anew, 11.7; and fewer than 90 % were right with fxsim.

An ordinary paired sign test on the 28 jobs that only one side got right (7 with fxsim, 21 with MATLAB) gives p = 0.013, two-sided, if the jobs were independent; they are not, since each author wrote twelve. By the rule laid down beforehand, MATLAB would be called better only if the cautious bound over jobs and the interval over the 15 authors both left out zero: the authors' interval does (2.2 to 12.8 points for MATLAB), the cautious bound does not (it reaches 0.5 points the other way), so neither side is called better.

Without the 8 pairs in which a line shown to the agent was cut by our program, 86.6 % against 95.3 % were right; without the 4 pairs ended by a limit, 87.5 % against 96.6 %. The claim is not shown there either.

## Time, memory and price

24 of the 180 pairs, drawn before the first session, two of each kind in each of its two forms, were run once more, alone on a quiet computer (Mac with M4), with the programs of v0.3.0-preview (timed as `115bbc1bd1f0`, which differs from it in pages only; the 180 ran on the candidate `f23feeb5f988`). They are for the clock only and were not judged.

| Middle value of 24 jobs | with fxsim | with MATLAB | fxsim lower in |
|---|---:|---:|---:|
| time the tools ran (the agent's calls of fxsim, or of MATLAB with its start) | 5.7 s | 58 s | 24 of 24 |
| processor time of the tools | 4.5 s | 74 s | 24 of 24 |
| most memory held by the tools | 111 MB | 2,688 MB | 24 of 24 |
| whole session, waiting for the model included | 120 s | 212 s | 22 of 24 |

Most of a session is waiting for the model: 106 of the 120 s, 149 of the 212 s. On the 24 the model cost 2.4 cents a job with fxsim and 2.7 with MATLAB (middle values), 0.73 against 0.66 USD together: about the same.

Added up over the 24 jobs: sessions 3,141 against 5,531 s, tools 313 against 1,954 s, processor 249 against 2,366 s. MATLAB stayed open during a session: it was started once in 17 of the 24, two to eight times in the others. The tools' time includes the starts of MATLAB. One session with fxsim ended at its money limit and is counted, which can only shorten its time. **Bounds:** one computer, one model, 24 jobs, middle values without an interval; fxsim ran in a Linux container whose own machine is not in its numbers, MATLAB directly on the Mac; the final check of a design in Simulink is on neither side. The 180 ran four pairs at a time on a busy computer, so their times are not given. One session hung on its first request to the model for ten minutes; it was ended from outside and run again, by the rule laid down; the broken try is not counted.

The model cost 2.66 cents a job with fxsim and 2.83 with MATLAB, on the 150 jobs that both got right; 3.2 and 3.1 cents for each job done right.

## Where fxsim lost

By our reading of the sessions, each job counted once:

| Jobs | Cause |
|---:|---|
| 12 | **An output that never changes.** Driven by constants alone, such a port has no period in Simulink unless one is written. The job asked for the period; the agent did not write it, and that candidate of fxsim did not say so clearly. The version of 30 December says so and lists the ports of an exported design (for some scripts it says that it cannot). It is possible, not proved, that this would have helped. |
| 7 | **Ports:** a name (4) or the order (3) other than the job asked. |
| 2 | **A feedback loop of vectors,** which fxsim refused: one session then ran out of its limit, one built it by hand and failed. |
| 2 | **A slip of the agent's own:** a sign; a type and a port name lost when it rebuilt the design by hand. |

In none of the 23 did we find that a number computed by fxsim differs from Simulink's.

## The jobs, and what they are not

15 authors, each a separate AI session that had never seen fxsim, wrote 12 jobs each: six kinds of design, each in a basic and an extended form, in equal thirds easy, middle and hard. All are discrete fixed-point designs built from a written specification. **Not covered:** changing an existing model, continuous time, code generation, large models, and larger language models. The jobs, their reference designs and their graders were made by AI; no human has checked them.

A session had 60 replies, 30 minutes and a limit of money. A limit reached counts as not right, on both sides.

## What went wrong on our side

- **One grader fault.** Eight hand-ins stopped their graders, which could not read an output without a period. The judge first took this for infinite values and counted them wrong, and withdrew that once the sides were known. A session that knew neither side nor result mended the graders of the six authors concerned, and all 142 hand-ins for their jobs, both sides, were graded again under new numbers. **No result changed;** the eight are now wrong by their graders' own check of the period, which all eight jobs ask for.
- **The first two gradings were void:** the folders lay one level too deep, and every hand-in was turned away unread. They were graded again from the start.
- **The computer failed once** during the run. Four pairs were run again, both sides; their first tries do not count.
- **The plan was changed once,** before the first session: the rule for running on battery.
- **Other work ran on the same computer for hours.** This is why the times are not given.
- **Some lines were cut** from what the agent was shown, more often with fxsim: our program took bare check sums for secrets.
- **The 180 jobs are not judged again** with a newer version, which was repaired with their causes in view.
- The jobs of one author resemble each other. The intervals over jobs are therefore narrower than they should be; that is why the authors were drawn anew as well.

# One small model, 180 design jobs, with fxsim and with MATLAB

All of it, the jobs, the reference designs and the counting, was made by AI agents; **no human has checked it.** The model (Claude Haiku 5.5) did each job twice. Right with fxsim **157**, with MATLAB **171**. The fxsim used was a candidate of 29 December 2026, withdrawn before release for faults we found ourselves; we found none of them in the designs handed in. v0.3.0-preview came a day later. [How it was done, what it does not show](../../docs/en/WHOLE_JOBS.md).

- `jobs/ID/task.md`: the job, word for word as the model got it.
- `jobs/ID/reference_build.m`: the author's own solution, a MATLAB script that builds the design.
- `jobs/ID/fxsim/`, `jobs/ID/matlab/`: what the model handed in, its wrong comments and other faults left as they were: 179 with fxsim, 151 of 177 with MATLAB. Four sessions ended at a limit and handed in nothing. A `design.slx` under `fxsim/` was written by fxsim's own export; it was graded with the author, version, revision and date fields emptied, everything else the same, compared part by part.
- `RESULTS_180.csv`: job by job, right, wrong or not done on both sides, and the cause of each loss; four of the causes are the reading of an AI agent, the column `cause_source` says which.
- `CLOCK_24.csv`: time, processor, memory and price of the 24 pairs that were run again for the clock, with the programs of v0.3.0-preview; right and wrong were not judged there.
- `NOT_HERE.csv`: which hand-ins are missing, and why.

**Not here:** 26 of MATLAB's 177 hand-ins: 13 are model files saved by MATLAB, which carry the name of the computer's user, and 13 come from sessions in which MATLAB's help text was on the screen. Transcripts of the sessions are not published, because some hold that help text.
**Later:** the graders and the machine-readable job rules. A new exam of the same form is being written; published now they would spoil it. They follow when its jobs are sealed.
**Good for looking and for finding steps back, no longer a fresh test:** once public, a model or a tool may have seen them.

The scripts under `fxsim/` and `matlab/` were written by a small AI model. Read one before you run it.

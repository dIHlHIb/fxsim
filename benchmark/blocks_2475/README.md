# 2,475 small designs, block by block, against your own Simulink

This is the test behind the [table of the blocks](../../docs/en/COVERAGE.md). **The values Simulink gave are not in here.** Your own MATLAB makes them, then the test can run.

You need MATLAB R2026b with Simulink, Fixed-Point Designer, DSP System Toolbox, DSP HDL Toolbox and HDL Coder, and an installed fxsim.

1. In a new MATLAB, in this folder: `record`. It does not start while a Simulink model is open. **While it runs, open no model of yours in that MATLAB:** it closes them all without saving. It tries 2,323 of the designs in Simulink (30 of them are expected not to run; the other 152 are left out: 93 whose export was checked instead, 55 refused ones and 4 that are not compared) and writes what came out to `simulink_1_of_1.jsonl`. On a Mac with M4 it took ten minutes with three MATLABs at once (`record(1,3)`, `record(2,3)`, `record(3,3)`), and should take about half an hour with one. A run that was stopped goes on where it ended; to start anew, remove the `simulink_*.jsonl` files.
2. In a terminal: `python3 check.py ../..`. It asks fxsim all 2,475 designs again, compares every recorded case, word by word and type by type, and writes `outcomes.csv`; half a minute on that Mac. It ends with status 1 if one differs.

With fxsim v0.3.0-preview and Simulink R2026b on a Mac it ends with:

```
 1953  same words as Simulink
  390  refused
   98  answered; its export passed in Simulink (not run again here)
   30  left out: Simulink does not run it
    4  answered, not compared
```

- **refused:** fxsim did not answer; `REFUSED_390.csv` says why, design by design. For 55 of them Simulink is not asked.
- **its export passed:** 98 designs, 93 left out by the recorder and 5 that stop in it; the model fxsim exports of them passed its own check in Simulink. This script does not run that again.
- **left out:** Simulink itself does not run the design, and that was foretold before it was asked.
- **answered, not compared:** neither way was open.

With another release of MATLAB, or without one of the toolboxes, designs stop or differ for that reason. `designs.jsonl.gz` holds what fxsim is asked, `models.json.gz` the same designs as Simulink blocks and settings, `notes.csv` the designs that are not simply compared. We knew these designs while we mended fxsim: no difference was found in those compared; they show how far fxsim reaches in what we worked on, not what it does with designs of yours. Made by AI agents, checked by no human.

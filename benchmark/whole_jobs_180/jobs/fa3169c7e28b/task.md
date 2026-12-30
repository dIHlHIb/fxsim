# Track curvature at stamped marks

A strip profiler samples continuously but reports curvature only from equally spaced stamped marks. A seam begins a new strip. Keep idle measurements and the preceding strip out of the result.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | height | fixdt(1,13,5) | scalar (1) | 0.0625 | mm | [-4096, 4095] |
| In 2 | mark | fixdt(0,3,0) | scalar (1) | 0.0625 | flag | [0, 1] |
| In 3 | seam | fixdt(0,3,0) | scalar (1) | 0.0625 | flag | [0, 1] |
| Out 1 | ready | fixdt(0,3,0) | scalar (1) | 0.0625 | flag | [0, 1] |
| Out 2 | bend | fixdt(1,10,4) | scalar (1) | 0.0625 | mm | [-512, 511] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.0625 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Begin with no marks. Each tick first discard all history if seam is 1. Then append the current height exactly once if mark is 1, even on a seam tick or on successive high ticks. Ignore all other heights. Report ready as 1 if at least three marks now belong to this strip, else 0.

With ready = 0 report bend = 0. Otherwise let (a,b,c) be the latest three accepted heights in chronological order. Return c − 2b + a in mm, rounded toward negative infinity to a multiple of 1/16 mm and then saturated to the bend port range. On idle ticks without a seam both outputs retain their values.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | 24, 1, 0 | 0, 0 |
| 1 | -999, 0, 0 | 0, 0 |
| 2 | 39, 1, 0 | 0, 0 |
| 3 | 77, 1, 0 | 1, 11 |
| 4 | 87, 1, 0 | 1, -14 |
| 5 | 0, 0, 1 | 0, 0 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

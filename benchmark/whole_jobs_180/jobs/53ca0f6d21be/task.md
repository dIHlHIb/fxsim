# Dispatch full trays from a parts feeder

A feeder delivers varying batches to a tray loader. Report completions and the number still waiting without losing surplus parts between ticks.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | arrivals | fixdt(0,5,0) | scalar (1) | 0.5 | parts | [0, 9] |
| Out 1 | packed | fixdt(0,3,0) | scalar (1) | 0.5 | trays | [0, 1] |
| Out 2 | loose | fixdt(0,5,0) | scalar (1) | 0.5 | parts | [0, 10] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.5 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Before tick zero four parts are already in the open tray. Add this tick’s arrivals and immediately release every full tray of 11. Report the number released this tick on packed, including a release on an exact fill.

Report loose after releases. Keep every remaining part toward the next fill. There is no loss or reset during a run. All counts are exact integers.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | 3 | 0, 7 |
| 1 | 4 | 1, 0 |
| 2 | 0 | 0, 0 |
| 3 | 6 | 0, 6 |
| 4 | 5 | 1, 0 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

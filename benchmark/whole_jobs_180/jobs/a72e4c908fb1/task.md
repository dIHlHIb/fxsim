# Route packets after a pair of weighings

Two inline checkweighers measure signed mass error relative to the fill target. A third scale supplies an independent audit. Send a single trusted residual and a diverter command together to the packing cell.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | pre | fixdt(1,13,4) | scalar (1) | 0.125 | g | [-4096, 4095] |
| In 2 | post | fixdt(1,13,4) | scalar (1) | 0.125 | g | [-4096, 4095] |
| In 3 | audit | fixdt(1,13,4) | scalar (1) | 0.125 | g | [-4096, 4095] |
| Out 1 | residual | fixdt(1,13,4) | scalar (1) | 0.125 | g | [-4096, 4095] |
| Out 2 | route | fixdt(1,5,0) | scalar (1) | 0.125 | code | [-1, 1] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

At each tick, if pre and post differ by at most 0.75 g in absolute value, residual is the larger signed reading of those two. Otherwise residual is audit. Either source is equivalent for equal readings.

Set route to −1 below −1 g, +1 above +1 g and 0 throughout the closed interval [−1, +1] g, using this tick’s residual. There is no history or setup sample.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | -21, -25, -120 | -21, -1 |
| 1 | 8, 15, -41 | 15, 0 |
| 2 | 29, 25, 15 | 29, 1 |
| 3 | -19, -16, 61 | -16, 0 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

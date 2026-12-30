# Read a prism wheel against a movable zero

An optical fixture selects one of sixteen detents. Convert its measured angle to a signed tilt relative to the current reference.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | notch | fixdt(0,5,0) | scalar (1) | 0.25 | notch | [0, 15] |
| In 2 | datum | fixdt(1,12,4) | scalar (1) | 0.25 | mrad | [-576, 576] |
| Out 1 | tilt | fixdt(1,10,3) | scalar (1) | 0.25 | mrad | [-512, 511] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.25 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Read the current notch as a zero-based address. The calibrated angles in address order, in units of 1/16 mrad, are [−521, −408, −325, −247, −180, −121, −70, −23, 23, 70, 121, 180, 247, 325, 408, 521]. Subtract the simultaneous datum in mrad from the calibrated angle in mrad. Round downward toward negative infinity to an eighth of a mrad, then saturate to the tilt port range. The map has no state.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | 0, 15 | -268 |
| 1 | 4, 0 | -90 |
| 2 | 7, -12 | -6 |
| 3 | 10, 34 | 43 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

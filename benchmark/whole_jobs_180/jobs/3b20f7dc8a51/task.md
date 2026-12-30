# Regulate rinse flow with a decaying trim

A rinse manifold has a nominal feedforward setting. Use measured flow to update a bounded trim voltage that bleeds back toward zero between corrections.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | demand | fixdt(1,13,5) | scalar (1) | 0.125 | L/s | [0, 3072] |
| In 2 | flow | fixdt(1,13,5) | scalar (1) | 0.125 | L/s | [0, 3072] |
| Out 1 | trim | fixdt(1,11,6) | scalar (1) | 0.125 | V | [-192, 320] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Start with a previous trim of −0.5 V. Each tick retain 7/8 of the previous reported trim and add 3/16 V per L/s times (demand − flow) from this tick. Limit this sum to [−3, 5] V, then round down to the next multiple of 1/64 V, leaving exact multiples unchanged. Output the result immediately and use that same quantized voltage for the next update. The gain already includes the tick duration.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | 384, 256 | 20 |
| 1 | 385, 300 | 49 |
| 2 | 320, 320 | 42 |
| 3 | 515, 490 | 46 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

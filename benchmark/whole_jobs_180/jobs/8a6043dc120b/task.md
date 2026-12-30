# Control a tensioner through jog and hold

A winding machine drives a tensioner from a signed error voltage. Automatic control must respect the actuator slew limit, suppress integral windup and resume predictably after manual operation.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | errorV | fixdt(1,12,6) | scalar (1) | 0.03125 | V | [-1024, 1024] |
| In 2 | mode | fixdt(0,3,0) | scalar (1) | 0.03125 | mode | [0, 2] |
| In 3 | jog | fixdt(1,12,6) | scalar (1) | 0.03125 | V | [-512, 512] |
| Out 1 | drive | fixdt(1,12,6) | scalar (1) | 0.03125 | V | [-384, 384] |
| Out 2 | bias | fixdt(1,12,6) | scalar (1) | 0.03125 | V | [-256, 256] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.03125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Work in stored voltage words of 1/64 V. Both previous drive U and previous bias B start at zero. Each tick report both updated words and carry those words forward. Mode 1 holds both unchanged. Mode 2 sets drive to jog clipped to [−384,384] and bias to that drive clipped to [−256,256], with no slew restriction. Neither mode uses errorV.

In mode 0 ignore jog. With E the current errorV word, let C be B + floor(E/8) clipped to [−256,256]. Request R = C + floor(E/2). Report drive equal to R clipped to the intersection of [U−24,U+24] and [−384,384]. Floors round toward negative infinity, including for negative inputs.

In mode 0 retain the previous bias B if R exceeds the reported drive while E is positive, or R is below the reported drive while E is negative. In every other case report C as the new bias. This decision does not revise the current drive.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

Use the specified results for every legal stream. The checker exercises the example and undisclosed ordinary, boundary and changed sequences. It checks every stored output word exactly from the first tick through the last, including component order.

## Example from startup

Stored words in port order, with brackets for vector components.

| Tick | Inputs | Outputs |
| --- | --- | --- |
| 0 | 16, 0, 0 | 10, 2 |
| 1 | 24, 0, -10 | 17, 5 |
| 2 | -14, 1, 50 | 17, 5 |
| 3 | 0, 2, 30 | 30, 30 |
| 4 | -8, 0, 0 | 25, 29 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

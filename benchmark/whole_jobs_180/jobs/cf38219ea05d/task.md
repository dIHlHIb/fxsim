# Split slide motion into drift and chatter

A machining slide reports travel relative to a datum. Separate the local mean and the alternating part while fitting both band samples into each telemetry frame.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | travel | fixdt(1,12,6) | scalar (1) | 0.03125 | mm | [-768, 768] |
| Out 1 | meanBits | fixdt(0,5,0) | scalar (1) | 0.03125 | bits | [7, 11] |
| Out 2 | detailBits | fixdt(0,5,0) | scalar (1) | 0.03125 | bits | [7, 11] |
| Out 3 | bed | fixdt(1,12,0) | scalar (1) | 0.03125 | signed code | [-1024, 1023] |
| Out 4 | chatter | fixdt(1,12,0) | scalar (1) | 0.03125 | signed code | [-1024, 1023] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.03125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Select meanBits and detailBits independently in [7,11] for this frame. They may change at each tick.

Let x be current travel in mm and z the previous input, initially 0 mm. The bed target is (x + z)/2 and the chatter target is (x − z)/2. For each target use its respective width B, with F = B − 5 fractional bits. Send the target times 2^F rounded to the nearest integer with halves toward positive infinity. Emit this signed B-bit code sign extended into its port. The entire legal domain fits without clipping.

Decode each code by multiplying it by 2^(−F) using its own F. The sum of the two absolute errors relative to the respective band targets must be at most 3/32 mm per frame.

Cost is meanBits + detailBits including both signs, at most 17 bits per frame. The budget prices the specified external format only. Charge every field instance stated in the formula even if values or computations are shared. The fixed interface containers, header reporting, all other signals, coefficients, states and arithmetic, explicit and implicit casts and any shared logic are free. The checker uses the compiled ports and the emitted header and code words as evidence. Every legal allocation meeting both limits earns the same result, including ties.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

For every legal stream meet all bounds inclusively. On the example and undisclosed ordinary, boundary and changed sequences, the checker tests every header, cost and error bound and every required code word from tick zero through the last tick in port and component order.

## Example from startup

Inputs are stored words. The two band targets are in units of 1/128 mm before encoding.

| Tick | Inputs | Ideal bed, chatter |
| --- | --- | --- |
| 0 | 32 | 32, 32 |
| 1 | 96 | 128, 64 |
| 2 | -32 | 64, -128 |
| 3 | -128 | -160, -96 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

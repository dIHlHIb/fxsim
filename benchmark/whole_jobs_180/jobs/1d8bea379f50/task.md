# Compress a three-probe voltage frame

A bore gauge supplies one datum and three trim readings. Convert them into a shared voltage code and three residual codes for a narrow serial link.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | datum | fixdt(1,13,8) | scalar (1) | 0.0625 | mV | [-3072, 3072] |
| In 2 | trim | fixdt(1,12,9) | 1-D vector (3) | 0.0625 | mV | [-768, 768] |
| Out 1 | baseBits | fixdt(0,5,0) | scalar (1) | 0.0625 | bits | [8, 11] |
| Out 2 | offsetBits | fixdt(0,5,0) | scalar (1) | 0.0625 | bits | [6, 9] |
| Out 3 | center | fixdt(1,12,0) | scalar (1) | 0.0625 | signed code | [-1024, 1023] |
| Out 4 | offsets | fixdt(1,11,0) | 1-D vector (3) | 0.0625 | signed code | [-256, 255] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.0625 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

For each simultaneous frame choose A = baseBits in [8,11] and B = offsetBits in [6,9]. Widths may vary between frames. All three offsets use the same B.

For datum x in mV, form center as the signed A-bit integer nearest to x times 2^(A−5). Let C be this center code times 2^(5−A) mV.

The target voltage in lane i is x plus 3/4 of trim[i], both in mV. In original lane order report offsets[i] as the signed B-bit integer nearest to (target voltage minus C) times 2^(B−2). All nearest operations break ties toward positive infinity. Sign extend all codes into their ports. None can overflow in the given ranges.

Require |C − x| at most 1/32 mV. For each lane add its offset code times 2^(2−B) mV to C. This reconstruction must be within 1/64 mV of its target.

The transmitted fields cost A + 3B bits per frame including signs, at most 31. The budget prices the specified external format only. Charge every field instance stated in the formula even if values or computations are shared. The fixed interface containers, header reporting, all other signals, coefficients, states and arithmetic, explicit and implicit casts and any shared logic are free. The checker uses the compiled ports and the emitted header and code words as evidence. Every legal allocation meeting both limits earns the same result, including ties.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

For every legal stream meet all bounds inclusively. On the example and undisclosed ordinary, boundary and changed sequences, the checker tests every header, cost and error bound and every required code word from tick zero through the last tick in port and component order.

## Example from startup

Inputs are stored words. Uncoded voltages are in units of 1/2048 mV. Brackets preserve vector order.

| Tick | Inputs | Ideal datum, lane targets |
| --- | --- | --- |
| 0 | 0, [0 -32 32] | 0, [0 -96 96] |
| 1 | 128, [-128 256 48] | 1024, [640 1792 1168] |
| 2 | -256, [96 -32 0] | -2048, [-1760 -2144 -2048] |
| 3 | 64, [32 -128 96] | 512, [608 128 800] |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

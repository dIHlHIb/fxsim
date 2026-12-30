# Size a bridge pressure packet

A pressure bridge sends millivolts. Convert the offset reading to gauge pressure and choose one signed binary format that fits the transmitter and preserves calibration.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | bridge | fixdt(1,12,7) | scalar (1) | 0.25 | mV | [-2048, 2047] |
| Out 1 | bits | fixdt(0,5,0) | scalar (1) | 0.25 | bits | [8, 12] |
| Out 2 | places | fixdt(0,5,0) | scalar (1) | 0.25 | bits | [2, 6] |
| Out 3 | packet | fixdt(1,12,0) | scalar (1) | 0.25 | signed code | [-2048, 2047] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.25 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Choose one word length B from 8 through 12 and one fractional length F from 2 through 6. Report B on bits and F on places as identical constants at every tick across all runs.

The exact target P in kPa is 13/8 times bridge in mV minus 3/8. At this tick send packet equal to P times 2^F rounded to the nearest integer (exact halves toward positive infinity), then limited to [−2^(B−1), 2^(B−1)−1]. Sign extend that B-bit two’s complement word into the declared port.

The absolute difference between packet times 2^(−F) and P must be at most 1/32 kPa.

One pressure field travels per tick. Cost is B bits including sign and fraction, with an upper limit of 11. The budget prices the specified external format only. Charge every field instance stated in the formula even if values or computations are shared. The fixed interface containers, header reporting, all other signals, coefficients, states and arithmetic, explicit and implicit casts and any shared logic are free. The checker uses the compiled ports and the emitted header and code words as evidence. Every legal allocation meeting both limits earns the same result, including ties.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

For every legal stream meet all bounds inclusively. On the example and undisclosed ordinary, boundary and changed sequences, the checker tests every header, cost and error bound and every required code word from tick zero through the last tick in port and component order.

## Example from startup

Inputs are stored words. Ideal pressures use units of 1/1024 kPa before encoding.

| Tick | Inputs | Ideal pressure |
| --- | --- | --- |
| 0 | -128 | -2048 |
| 1 | 0 | -384 |
| 2 | 128 | 1280 |
| 3 | 256 | 2944 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

# Fit a coating duty map in calibration memory

A coating head chooses nozzle duty by surface finish and conveyor speed. Store one calibration bank for three materials under a shared memory budget. Produce the duty for the current operating point.

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. The design must run unattended in normal simulation from a clean session with no external files, other add-ons, hardware, code generation, network or GUI.

## Interface

Match every port below, including its root name, direction, number, real fixed-point type, dimensions and period. There are no other root ports.

| Port | Name | Type | Dimensions | Period (s) | Unit | Word bounds |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | finish | fixdt(0,3,0) | scalar (1) | 0.125 | material index | [0, 2] |
| In 2 | speed | fixdt(0,5,2) | scalar (1) | 0.125 | m/s | [0, 12] |
| Out 1 | widths | fixdt(0,5,0) | 1-D vector (3) | 0.125 | bits | [6, 9] |
| Out 2 | duty | fixdt(0,13,12) | scalar (1) | 0.125 | fraction | [0, 4095] |

In fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned and a stored word w denotes w times 2^(-F) in the indicated unit. The last column gives inclusive stored-word bounds per component. All combinations of legal inputs and arbitrary sequence lengths are admissible.

The checker sets a discrete fixed step of 0.125 s, starts at zero and ends on the last input tick. All ports have zero offset. Supply one result at every tick, including tick zero, with no extra latency. Each run starts afresh.

## Required behavior

Choose one constant unsigned fractional word length per finish. Report the three choices on widths in order 0, 1, 2 at every tick across all runs. Each length is 6 through 9 bits, all fractional.

At speeds 0, 1, 2 and 3 m/s respectively the nominal duty fractions are the following integers divided by 1024. Finish 0 uses [164, 299, 557, 801], finish 1 uses [111, 366, 610, 907] and finish 2 uses [69, 340, 732, 965]. For each row with length W, round each nominal duty to the nearest multiple of 2^(−W), breaking halves upward. All entries fit without clipping.

Select the finish row and use its quantized knots. At a knot return that value. Between successive knots return their exact linear interpolation at speed, with no further rounding. Every result is representable on duty.

The sum of absolute deviations of all twelve quantized knots from their nominal values must be at most 19/1024. This is a bank requirement independent of how often a row is read.

Count all twelve coefficients. Cost is 4 times the sum of the three widths, at most 92 bits. Only the specified calibration bank is charged. Charge every field instance stated in the formula even if values or computations are shared. The fixed interface containers, header reporting, other signals, any coefficients outside this bank, states and arithmetic, explicit and implicit casts and any shared logic are free. The checker uses the compiled ports and the emitted header and code words as evidence. Every legal allocation meeting both limits earns the same result, including ties.

Choose the internal graph, numeric formats and construction method freely. Evaluate the requirements as exact arithmetic. No wraparound, clipping or rounding changes the required results except where specified.

For every legal stream meet all bounds inclusively. On the example and undisclosed ordinary, boundary and changed sequences, the checker tests every header, cost and error bound and every required code word from tick zero through the last tick in port and component order.

## Example from startup

Inputs are stored words. The right column shows the ideal unquantized map multiplied by 4096 before choosing memory widths.

| Tick | Inputs | Nominal duty × 4096 |
| --- | --- | --- |
| 0 | 0, 0 | 656 |
| 1 | 0, 5 | 1454 |
| 2 | 2, 10 | 3394 |
| 3 | 2, 12 | 3860 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

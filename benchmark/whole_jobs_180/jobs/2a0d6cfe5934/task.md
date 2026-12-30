# Condition the pickup of an impact monitor

An impact monitor streams a peak envelope once per tick and a signed departure to two independent triggers. The triggers compare the current vibration magnitude with the envelope just before release.

Let p be the ideal envelope in volts from the previous tick, initially zero. The ideal `departure` is the magnitude of the current `wave` voltage minus p. The new ideal `envelope` is the greater of that magnitude and p − 3/64 V. Carry this new ideal envelope into the next tick. These definitions use exact values and never feed a transmitted approximation back into the target calculation. Long quiet periods and sign reversals are legal.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.001953125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `wave` | `fixdt(1,12,8)` | scalar (1) | 0.001953125 | V | -1792 to 1792 |
| Out 1 | `envelope` | `fixdt(0,7,4)` or `fixdt(0,8,5)` or `fixdt(0,9,6)` or `fixdt(0,10,7)` | scalar (1) | 0.001953125 | V | type range |
| Out 2 | `departure` | `fixdt(1,8,4)` or `fixdt(1,9,5)` or `fixdt(1,10,6)` or `fixdt(1,11,7)` | scalar (1) | 0.001953125 | V | type range |

## Payload budget

Choose one listed type per output at design time, fixed over all lanes, ticks and runs. W is its full compiled word length including sign and fraction bits. The allocated payload 1 × 1 × W(envelope) + 2 × 1 × W(departure) must be at most 29 bits. The first factor of each term counts physical copies, the second counts lanes. Count every copy and lane even for equal data or shared computations. The receiver takes the full width after any explicit or implicit cast at the interface. The bill covers only these output payloads. Inputs, internal signals, constants, coefficients, states, intermediate casts and all other implementation resources are free. Compiled output types and the type and words in each recorded series supply the evidence. All passing choices are equal in merit. There is no further optimization or tie break.

## Acceptance

For `envelope` the absolute error in V must be at most 1/64 at every tick in every lane. For `departure` the absolute error in V must be at most 1/128 at every tick in every lane. Compare the decoded output to the unrounded target. Choose rounding freely, including tie direction, subject to these limits. Saturate to the selected type at overflow. Wraparound is forbidden. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Inputs are stored words and outputs are ideal values in the listed units. The error bounds apply here too.

| n | wave | envelope | departure |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 1 | 0 | 0 | 0 |
| 2 | -576 | 9/4 | 9/4 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

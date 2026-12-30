# Encode a scale reading for a parcel sorter

A sorter sends two copies of net mass to its weighing and labelling stations, plus one signed capacity indication to the diverter. Fit these fields into a fixed payload while resolving small differences around tare.

For a bridge voltage x in mV, subtract the 1/4 mV tare and convert the result at 13/8 kg per mV. Treat a negative result as zero. This is the ideal `mass`. The rated limit is 12 kg and the display span is 16 kg. The ideal `room` is (12 − mass)/16, using the ideal mass in kg. Preserve negative room above the rated limit. Each tick is independent and both targets use exact real arithmetic.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `bridge` | `fixdt(1,14,9)` | scalar (1) | 0.125 | mV | -1024 to 5120 |
| Out 1 | `mass` | `fixdt(0,8,4)` or `fixdt(0,9,5)` or `fixdt(0,10,6)` or `fixdt(0,11,7)` | scalar (1) | 0.125 | kg | type range |
| Out 2 | `room` | `fixdt(1,6,5)` or `fixdt(1,7,6)` or `fixdt(1,8,7)` or `fixdt(1,9,8)` | scalar (1) | 0.125 | fraction of span | type range |

## Payload budget

Choose one listed type per output at design time, fixed over all lanes, ticks and runs. W is its full compiled word length including sign and fraction bits. The allocated payload 2 × 1 × W(mass) + 1 × 1 × W(room) must be at most 27 bits. The first factor of each term counts physical copies, the second counts lanes. Count every copy and lane even for equal data or shared computations. The receiver takes the full width after any explicit or implicit cast at the interface. The bill covers only these output payloads. Inputs, internal signals, constants, coefficients, states, intermediate casts and all other implementation resources are free. Compiled output types and the type and words in each recorded series supply the evidence. All passing choices are equal in merit. There is no further optimization or tie break.

## Acceptance

For `mass` the absolute error in kg must be at most 1/64 at every tick in every lane. For `room` the absolute error in fraction of span must be at most 1/256 at every tick in every lane. Compare the decoded output to the unrounded target. Choose rounding freely, including tie direction, subject to these limits. Saturate to the selected type at overflow. Wraparound is forbidden. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Inputs are stored words and outputs are ideal values in the listed units. The error bounds apply here too.

| n | bridge | mass | room |
| --- | --- | --- | --- |
| 0 | 128 | 0 | 3/4 |
| 1 | 640 | 13/8 | 83/128 |
| 2 | 2176 | 13/2 | 11/32 |
| 3 | 4224 | 13 | -1/16 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

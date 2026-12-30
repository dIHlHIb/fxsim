# Interpolate an optical scanner calibration

A moving mirror changes both the lateral registration of a scan line and the required exposure. A single stage reads the registration shift. Three camera heads each receive a copy of the exposure value.

The calibration below is in physical units. At a knot use the exact row. Between consecutive angles each ideal output varies linearly with angle between its two tabulated values. Below the first angle use the first row and above the last angle use the last row. There is no dependence on previous samples or direction of motion. The error limits refer to exact interpolation before any quantization.

| Angle (degrees) | shift (mm) | exposure (ms) |
| --- | --- | --- |
| −3 | −1.25 | 12 |
| −1 | 0.5 | 5.5 |
| 0 | −0.25 | 6.25 |
| 4 | 2.375 | 13 |
| 6 | 1 | 9 |

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.0625 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `angle` | `fixdt(1,12,7)` | scalar (1) | 0.0625 | degrees | -2048 to 2047 |
| Out 1 | `shift` | `fixdt(1,7,4)` or `fixdt(1,8,5)` or `fixdt(1,9,6)` or `fixdt(1,10,7)` | scalar (1) | 0.0625 | mm | type range |
| Out 2 | `exposure` | `fixdt(0,7,3)` or `fixdt(0,8,4)` or `fixdt(0,9,5)` or `fixdt(0,10,6)` | scalar (1) | 0.0625 | ms | type range |

## Payload budget

Choose one listed type per output at design time, fixed over all lanes, ticks and runs. W is its full compiled word length including sign and fraction bits. The allocated payload 1 × 1 × W(shift) + 3 × 1 × W(exposure) must be at most 35 bits. The first factor of each term counts physical copies, the second counts lanes. Count every copy and lane even for equal data or shared computations. The receiver takes the full width after any explicit or implicit cast at the interface. The bill covers only these output payloads. Inputs, internal signals, constants, coefficients, states, intermediate casts and all other implementation resources are free. Compiled output types and the type and words in each recorded series supply the evidence. All passing choices are equal in merit. There is no further optimization or tie break.

## Acceptance

For `shift` the absolute error in mm must be at most 1/128 at every tick in every lane. For `exposure` the absolute error in ms must be at most 1/32 at every tick in every lane. Compare the decoded output to the unrounded target. Choose rounding freely, including tie direction, subject to these limits. Saturate to the selected type at overflow. Wraparound is forbidden. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Inputs are stored words and outputs are ideal values in the listed units. The error bounds apply here too.

| n | angle | shift | exposure |
| --- | --- | --- | --- |
| 0 | -384 | -5/4 | 12 |
| 1 | -128 | 1/2 | 11/2 |
| 2 | 0 | -1/4 | 25/4 |
| 3 | 512 | 19/8 | 13 |
| 4 | 768 | 1 | 9 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

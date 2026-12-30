# Report forces and moments at a gripper jaw

A test rig moves a three-axis force and moment reading from the sensor origin to the centre of a gripper jaw. Two monitors consume the jaw force vector and a single logger consumes the moment vector. Choose precisions for this link.

All vectors use right-handed x, y, z order. Work in physical units. In sensor coordinates the ideal force F in newtons is obtained from the three `cell` voltages in mV with gains 3/4, 5/8 and 7/8 N/mV respectively. The `couple` input is the measured moment M in newton metres at the sensor origin. The vector from sensor origin to jaw centre is r = (1/2, 0, −1/4) metres in sensor coordinates.

The moment at the jaw centre in sensor coordinates is M − r × F, where × is the right-handed cross product. Express a vector v in jaw coordinates as R(v) = (v_z, −v_x, −v_y). The ideal outputs are `jawForce` = R(F) and `jawMoment` = R(M − r × F). Both targets use the unrounded force from this tick. All frames are independent, with no state or startup correction.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.015625 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `cell` | `fixdt(1,13,8)` | 1-D vector (3) | 0.015625 | mV | -4096 to 4095 |
| In 2 | `couple` | `fixdt(1,13,8)` | 1-D vector (3) | 0.015625 | N m | -4096 to 4095 |
| Out 1 | `jawForce` | `fixdt(1,9,4)` or `fixdt(1,10,5)` or `fixdt(1,11,6)` or `fixdt(1,12,7)` | 1-D vector (3) | 0.015625 | N | type range |
| Out 2 | `jawMoment` | `fixdt(1,8,2)` or `fixdt(1,9,3)` or `fixdt(1,10,4)` or `fixdt(1,11,5)` | 1-D vector (3) | 0.015625 | N m | type range |

## Payload budget

Choose one listed type per output at design time, fixed over all lanes, ticks and runs. W is its full compiled word length including sign and fraction bits. The allocated payload 2 × 3 × W(jawForce) + 1 × 3 × W(jawMoment) must be at most 93 bits. The first factor of each term counts physical copies, the second counts lanes. Count every copy and lane even for equal data or shared computations. The receiver takes the full width after any explicit or implicit cast at the interface. The bill covers only these output payloads. Inputs, internal signals, constants, coefficients, states, intermediate casts and all other implementation resources are free. Compiled output types and the type and words in each recorded series supply the evidence. All passing choices are equal in merit. There is no further optimization or tie break.

## Acceptance

For `jawForce` the absolute error in N must be at most 1/64 at every tick in every lane. For `jawMoment` the absolute error in N m must be at most 1/32 at every tick in every lane. Compare the decoded output to the unrounded target. Choose rounding freely, including tie direction, subject to these limits. Saturate to the selected type at overflow. Wraparound is forbidden. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Inputs are stored words and outputs are ideal values in the listed units. The error bounds apply here too.

| n | cell | couple | jawForce | jawMoment |
| --- | --- | --- | --- | --- |
| 0 | [448, 0, -192] | [0, 0, 0] | [-21/32, -21/16, 0] | [0, 0, 0] |
| 1 | [0, 0, 0] | [256, 320, -384] | [0, 0, 0] | [-3/2, -1, -5/4] |
| 2 | [-896, 0, 384] | [96, 64, 0] | [21/16, 21/8, 0] | [0, -3/8, -1/4] |
| 3 | [0, 0, 0] | [0, 0, 0] | [0, 0, 0] | [0, 0, 0] |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

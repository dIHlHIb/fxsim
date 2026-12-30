# Reorder a reversible inspection head

A four-contact probe travels in either direction along a strip. Its electronics must present the four simultaneously measured voltages in traversal order, starting at the selected contact.

Use zero-based element indices for this specification. The control **words** are codes. The `origin` word names the first contact from 0 to 3. A `backward` word of 0 selects increasing indices and 1 selects decreasing indices. Copy the starting contact to element 0 of `pins`, then copy the next three contacts in order, wrapping between 3 and 0 as necessary. Reverse direction leaves the starting contact in place. Both controls apply to the current frame, including tick zero. Copy words without scaling, clipping or rounding. There is no state.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.0078125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `strip` | `fixdt(1,13,7)` | 1-D vector (4) | 0.0078125 | V | -4096 to 4095 |
| In 2 | `origin` | `fixdt(0,3,1)` | scalar (1) | 0.0078125 | contact code | 0 to 3 |
| In 3 | `backward` | `fixdt(0,2,1)` | scalar (1) | 0.0078125 | direction code | 0 to 1 |
| Out 1 | `pins` | `fixdt(1,13,7)` | 1-D vector (4) | 0.0078125 | V | type range |

## Acceptance

For `pins` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | strip | origin | backward | pins |
| --- | --- | --- | --- | --- |
| 0 | [3, 4, 11, -1] | 0 | 0 | [3, 4, 11, -1] |
| 1 | [5, 7, 9, 11] | 0 | 1 | [5, 11, 9, 7] |
| 2 | [-30, 0, 1, -12] | 0 | 0 | [-30, 0, 1, -12] |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

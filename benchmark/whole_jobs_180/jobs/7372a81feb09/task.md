# Transfer a dosing valve between manual and automatic flow control

A metering valve must follow a hand lever in manual mode and regulate flow in automatic mode. Manual operation tracks the commanded position for the next transfer. In automatic mode prevent integration that would push further against a travel limit.

The `autoMode` word is 1 for automatic and 0 for manual. Use stored words for all calculations below. One flow word is 1/16 L/min and one travel word is 1/16 of a percentage point. The gains below include the unit conversion. Initialize the trim state I to 24 words before tick zero.

On every tick let e be target minus flow. Set P to floor(3e/8) and D to floor(e/4), where floor rounds toward negative infinity. Let clamp(v) limit v to [0, 224].

* In manual mode output `valve` = clamp(lever). The provisional new trim is this limited valve word minus P.
* In automatic mode use the old trim to form q = P + I and output `valve` = clamp(q). Keep I as the provisional trim if q ≥ 224 and e > 0, or if q ≤ 0 and e < 0. In every other automatic case use I + D.

Limit the provisional trim to [−80, 304] and output it as `trim` on this tick. This is I for the next tick. Use exact arithmetic apart from the specified floors and limits. Mode changes take effect immediately.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.125 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `target` | `fixdt(0,10,4)` | scalar (1) | 0.125 | L/min | 0 to 1023 |
| In 2 | `flow` | `fixdt(0,10,4)` | scalar (1) | 0.125 | L/min | 0 to 1023 |
| In 3 | `lever` | `fixdt(1,11,4)` | scalar (1) | 0.125 | % travel | -1024 to 1023 |
| In 4 | `autoMode` | `fixdt(0,2,1)` | scalar (1) | 0.125 | mode code | 0 to 1 |
| Out 1 | `valve` | `fixdt(1,11,4)` | scalar (1) | 0.125 | % travel | type range |
| Out 2 | `trim` | `fixdt(1,11,4)` | scalar (1) | 0.125 | % travel | type range |

## Acceptance

For `valve` every stored word must match exactly from tick zero onward. For `trim` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | target | flow | lever | autoMode | valve | trim |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 400 | 333 | 0 | 1 | 49 | 40 |
| 1 | 355 | 340 | 0 | 1 | 45 | 43 |
| 2 | 260 | 283 | 0 | 1 | 34 | 37 |
| 3 | 300 | 300 | 0 | 1 | 37 | 37 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

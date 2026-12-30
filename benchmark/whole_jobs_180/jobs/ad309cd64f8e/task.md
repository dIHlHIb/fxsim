# Count shallow and deep crimps through gaps in production

A crimp press gauges depth on occupied strokes. A downstream gate reacts to recent rejects, with hysteresis so a single good part cannot immediately undo a trip.

The control inputs are stored codes, where word 1 means asserted and 0 means inactive. Start each run with an empty part history and an inactive gate inhibit. A `purge` clears the history and the inhibit immediately, ignoring the other inputs on that tick. Otherwise a `present` stroke contributes exactly one inspected part. Absent strokes do nothing to the history. A part is good if its `depth` word lies from 310 to 330 inclusive. All other depths are bad.

After processing the stroke, `badCount` is the number of bad parts among the last five inspected parts since the most recent purge, or all available parts if fewer. At three or more bad parts assert `inhibit`. At one or fewer release it. At exactly two retain its previous value. Output physical integer counts and physical 1 for asserted or 0 for released, all exact without rounding or overflow.

## Interface and operating conditions

Build a discrete-time design from scratch using only MATLAB, Simulink and Fixed-Point Designer (R2026b Update 1). The design must build and simulate in a clean batch session on all legal sequences, with no other dependencies, interactive steps, generated code, network access or external data.

Match the real, zero-offset root ports below in the indicated order, including compiled types and dimensions. Use the listed period of 0.25 s on every port, with one output frame at every input tick n starting at time 0 and no extra latency. Runs start independently. Each input lane may take any stored integer in its listed inclusive interval on any tick. A type `fixdt(S,W,F)` carries the stored integer times 2^(-F), with W bits and S equal to 1 for signed two's complement or 0 for unsigned. Vector order is the port element order. Bounds are inclusive unless stated otherwise.

| Port | Name | Type | Dimensions | Period (s) | Unit | Legal words |
| --- | --- | --- | --- | --- | --- | --- |
| In 1 | `depth` | `fixdt(0,10,5)` | scalar (1) | 0.25 | mm | 0 to 1023 |
| In 2 | `present` | `fixdt(0,2,1)` | scalar (1) | 0.25 | presence code | 0 to 1 |
| In 3 | `purge` | `fixdt(0,2,1)` | scalar (1) | 0.25 | clear code | 0 to 1 |
| Out 1 | `badCount` | `fixdt(0,5,1)` | scalar (1) | 0.25 | parts | type range |
| Out 2 | `inhibit` | `fixdt(0,3,1)` | scalar (1) | 0.25 | on/off | type range |

## Acceptance

For `badCount` every stored word must match exactly from tick zero onward. For `inhibit` every stored word must match exactly from tick zero onward. Use any internal architecture and precision. Internal rounding and overflow handling are free wherever they preserve the required behavior. The checker applies the same rules to this example and to other legal inputs, including boundary values and changed histories.

### Example from startup

Both sides are stored words.

| n | depth | present | purge | badCount | inhibit |
| --- | --- | --- | --- | --- | --- |
| 0 | 350 | 1 | 0 | 2 | 0 |
| 1 | 320 | 1 | 0 | 2 | 0 |
| 2 | 286 | 1 | 0 | 4 | 0 |
| 3 | 351 | 1 | 0 | 6 | 2 |

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

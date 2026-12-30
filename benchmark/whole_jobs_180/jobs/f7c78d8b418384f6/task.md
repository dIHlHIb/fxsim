# Condenser alarm retention

Drive the three lamps of a condenser panel. Reject isolated high readings and keep genuine alarms visible until the corresponding compartment is safe and an operator acknowledges it.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `head` | `fixdt(0,11,4)` | vector [3] | 0.5 | kPa | 0 to 320 |
| In | 2 | `accept` | `fixdt(0,3,0)` | scalar | 0.5 | acknowledgment | 0 to 1 |
| Out | 1 | `alarm` | `fixdt(0,3,0)` | vector [3] | 0.5 | lamp state | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

Lane order is inlet, core, outlet on both vectors. Every lamp starts off and the preceding pressure for every lane starts at zero. Apply these rules independently in each lane at each tick.

* Turn the lamp on if the present and immediately preceding `head` readings are both at least 6.5 kPa.
* Clear the lamp if the present reading is strictly below 4 kPa and the shared `accept` is 1.
* In all other cases keep the preceding lamp state.

Report the resulting `alarm` vector immediately, using 1 for on and 0 for off. Remember each present pressure for the next tick, even when acknowledgment is active. Acknowledgment is level-sensitive. All comparisons use exact readings without rounding, saturation or wrapping.

At every tick, match the specified stored word of `alarm` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `head` = [[112, 88, 0], [120, 112, 64], [91, 131, 119], [65, 74, 138], [63, 16, 118]], `accept` = [0, 0, 0, 0, 1]. The required response is `alarm` = [[0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 1], [0, 0, 1]].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

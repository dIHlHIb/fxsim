# Web tension handover controller

Regulate roll tension on a winding line. Track the operator’s hand setting during setup and prevent further integration into a saturated actuator during automatic winding.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `demand` | `fixdt(1,12,4)` | scalar | 0.03125 | N | 0 to 800 |
| In | 2 | `loadCell` | `fixdt(1,12,4)` | scalar | 0.03125 | N | 0 to 800 |
| In | 3 | `autoRun` | `fixdt(0,3,0)` | scalar | 0.03125 | mode | 0 to 1 |
| In | 4 | `hand` | `fixdt(1,10,4)` | scalar | 0.03125 | V | -240 to 240 |
| Out | 1 | `drive` | `fixdt(1,10,4)` | scalar | 0.03125 | V | — |
| Out | 2 | `trim` | `fixdt(1,16,4)` | scalar | 0.03125 | V | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

The control law below is in stored words, including the force-to-voltage gains. At each tick let E = demand − loadCell, P = floor(3 E / 4), and I be the preceding trim word, initially zero. Floor means toward negative infinity, including for negative errors.

* When `autoRun` is 0, emit `drive` = hand and `trim` = hand − P. This takes effect even on the first tick.
* When `autoRun` is 1, form J = I + floor(E / 4). Hold `trim` at I if either E > 0 and P + J > 240, or E < 0 and P + J < −240. In every other automatic case use J as `trim`, including exact contact with a rail. Emit `drive` = P plus this tick’s trim, clipped to [−240, 240].

The emitted trim carries into the next tick in either mode. There are no further limits, roundings or wraps. Hand settings have no direct effect during automatic winding.

At every tick, match the specified stored word of `drive` exactly in every lane.

At every tick, match the specified stored word of `trim` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `demand` = [300, 320, 300, 270], `loadCell` = [300, 300, 300, 300], `autoRun` = [0, 1, 1, 1], `hand` = [32, 0, 50, -1]. The required response is `drive` = [32, 52, 37, 6], `trim` = [32, 37, 37, 29].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

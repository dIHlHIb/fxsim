# Lightbox bias servo

Close the brightness loop around a lightbox with a leaky correction. Preserve its calibrated black level when a large error releases the controller from a limit.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `target` | `fixdt(1,12,4)` | scalar | 0.5 | lx | 0 to 1200 |
| In | 2 | `measured` | `fixdt(1,12,4)` | scalar | 0.5 | lx | 0 to 1200 |
| Out | 1 | `bias` | `fixdt(1,10,4)` | scalar | 0.5 | mA | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

Let E be the current target word minus the current measured word. Let B be the preceding emitted bias word, with initial B = 8 before tick zero. The requested bias word is (7 B + 3 E) / 8. This equation includes the light-to-current gain in the stated units.

Round this request once to the nearest integer, choosing the even integer for an exact tie of either sign. Clamp the resulting integer to [−211, 267] and emit it as `bias` on this tick. Feed back the clamped word. There is no wrapping.

At every tick, match the specified stored word of `bias` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `target` = [512, 528, 543, 544], `measured` = [512, 512, 512, 536]. The required response is `bias` = [7, 12, 22, 22].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

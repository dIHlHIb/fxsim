# Dust monitor spark rejection

Reject isolated electrical sparks in a dust monitor while preserving sharp sustained changes. Keep a narrow diagnostic channel for the discarded signed component.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `scatter` | `fixdt(1,13,3)` | scalar | 0.25 | mV | -4096 to 4095 |
| Out | 1 | `trend` | `fixdt(1,13,3)` | scalar | 0.25 | mV | — |
| Out | 2 | `impulse` | `fixdt(1,10,3)` | scalar | 0.25 | mV | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

At tick k, `trend` is the median of the three raw readings ending at k, counting repetitions. For each of ticks −2 and −1 use 3.25 mV. Use the unmodified input history even if a diagnostic limit was reached.

The signed diagnostic `impulse` is the current reading minus this tick’s trend, clipped to the representable range of its port. The trend is never clipped. All values are already on the output grids, so there is no rounding or wrapping.

At every tick, match the specified stored word of `trend` exactly in every lane.

At every tick, match the specified stored word of `impulse` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `scatter` = [26, 32, 48, 66]. The required response is `trend` = [26, 26, 32, 48], `impulse` = [0, 6, 16, 18].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

# Runout triage for a spindle pair

A balancing station has one inspection channel for two displacement probes. Send the larger actionable departure from center to that channel while preserving the direction of the departure.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `west` | `fixdt(1,13,5)` | scalar | 0.125 | µm | -4096 to 4095 |
| In | 2 | `east` | `fixdt(1,13,5)` | scalar | 0.125 | µm | -4096 to 4095 |
| Out | 1 | `probe` | `fixdt(0,5,1)` | scalar | 0.125 | probe code | — |
| Out | 2 | `excursion` | `fixdt(1,13,5)` | scalar | 0.125 | µm | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

At each tick compare the absolute physical displacements. If both are strictly less than 1.375 µm, set both outputs to zero. Otherwise select the larger magnitude, giving east priority for an exact tie. Output its original signed displacement on `excursion` and its probe code on `probe` (physical value 1 for west or 2 for east).

There is no state. Include the full magnitude of the most negative input. Neither wrapping nor clipping is part of the specified values and no rounding is needed.

At every tick, match the specified stored word of `probe` exactly in every lane.

At every tick, match the specified stored word of `excursion` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `west` = [3, 88, 39, 0], `east` = [-2, 24, -62, 0]. The required response is `probe` = [0, 2, 4, 0], `excursion` = [0, 88, -62, 0].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

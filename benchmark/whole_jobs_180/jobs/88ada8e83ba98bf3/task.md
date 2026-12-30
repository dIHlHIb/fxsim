# Carousel seam counter

Track a reversible indexing carousel with 37 tool pockets numbered 0 through 36. Produce a signed seam event for the turn counter on every move that crosses between the last and first pockets.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `teeth` | `fixdt(1,6,0)` | scalar | 0.125 | teeth | -6 to 11 |
| Out | 1 | `pocket` | `fixdt(0,7,0)` | scalar | 0.125 | pocket index | — |
| Out | 2 | `crossing` | `fixdt(1,4,0)` | scalar | 0.125 | turns | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

The pocket just before tick zero is 3. At each tick apply the signed displacement `teeth` in full, moving forward for positive values. Report the new `pocket` immediately, wrapping circularly at either end. Report `crossing` as +1 for a forward passage from 36 to 0, −1 for a reverse passage from 0 to 36 and 0 otherwise. Reaching 0 in reverse does not cross the seam until the next reverse tooth.

The event lasts only for that move. Count every move, even if successive displacements agree. Arithmetic is integral. The only wrap is the 37-pocket cycle.

At every tick, match the specified stored word of `pocket` exactly in every lane.

At every tick, match the specified stored word of `crossing` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `teeth` = [11, 11, 11, 2, 0, 4]. The required response is `pocket` = [14, 25, 36, 1, 1, 5], `crossing` = [0, 0, 0, 1, 0, 0].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

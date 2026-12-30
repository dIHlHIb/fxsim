# Kiln flight inventory

A tile kiln transports batches through preheat, soak and cool positions. Keep its inventory aligned to actual mechanical advances, even during a stop or an emergency purge.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `feed` | `fixdt(0,5,0)` | scalar | 1 | tiles | 0 to 7 |
| In | 2 | `advance` | `fixdt(0,3,0)` | scalar | 1 | step command | 0 to 1 |
| In | 3 | `purge` | `fixdt(0,3,0)` | scalar | 1 | clear command | 0 to 1 |
| Out | 1 | `delivered` | `fixdt(0,5,0)` | scalar | 1 | tiles | — |
| Out | 2 | `soak` | `fixdt(0,5,0)` | scalar | 1 | tiles | — |
| Out | 3 | `inventory` | `fixdt(0,6,0)` | scalar | 1 | tiles | — |
| Out | 4 | `busy` | `fixdt(0,3,0)` | scalar | 1 | status | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

All three positions start empty. Apply exactly one action at each tick, using the following priority.

1. If `purge` = 1, discard all contents, ignore feed and advance, and deliver zero.
2. Otherwise, if `advance` = 1, deliver the previous cool batch, move the old soak batch to cool, move the old preheat batch to soak and put the current feed in preheat. A zero feed still advances the other batches.
3. Otherwise hold all positions unchanged, ignore feed and deliver zero.

Emit `delivered` for the current action. Emit `soak` for the middle position after that action and `inventory` for the sum of all three positions after it. Set `busy` to 1 when this inventory is at least 13 tiles and 0 otherwise. All quantities are exact integers with no wrapping, rounding or saturation.

At every tick, match the specified stored word of `delivered` exactly in every lane.

At every tick, match the specified stored word of `soak` exactly in every lane.

At every tick, match the specified stored word of `inventory` exactly in every lane.

At every tick, match the specified stored word of `busy` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `feed` = [2, 5, 0, 4, 6, 0], `advance` = [1, 1, 1, 1, 1, 0], `purge` = [0, 0, 0, 0, 0, 0]. The required response is `delivered` = [0, 0, 0, 2, 5, 0], `soak` = [0, 2, 5, 0, 4, 4], `inventory` = [2, 7, 7, 9, 10, 10], `busy` = [0, 0, 0, 0, 0, 0].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

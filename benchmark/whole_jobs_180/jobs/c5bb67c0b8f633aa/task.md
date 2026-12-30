# Platen squareness correction

A print carriage needs a height correction at every sampled location. Reconstruct the calibrated surface, including the shared vertical edge between its two cells.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. The model must run headlessly in discrete time without external data, extra products, hardware or code generation.

Match the following real, fixed-size root ports exactly, including direction, number, name, binary-point type, shape and period. A scalar has width one. Vectors are one-dimensional in the listed lane order. In `fixdt(s,w,f)`, s is the signed flag, w includes any sign bit and stored integer n represents n times 2^(-f) in the given unit. Signed words use two’s complement.

| Direction | Port | Name | Type | Shape | Period (s) | Unit | Allowed input words |
|---|---:|---|---|---|---:|---|---|
| In | 1 | `across` | `fixdt(0,7,2)` | scalar | 0.0078125 | mm | 0 to 32 |
| In | 2 | `along` | `fixdt(0,6,2)` | scalar | 0.0078125 | mm | 0 to 16 |
| Out | 1 | `trim` | `fixdt(1,12,4)` | scalar | 0.0078125 | µm | — |

All intervals include both endpoints unless an inequality says otherwise. Any finite sequence of legal input words is valid, independently per tick and lane. Produce one sample at every tick k starting at time zero, with zero offset and no extra latency. Tick k is at k times the listed period. Each run starts fresh. Only the history explicitly specified below affects the first sample.

## Required behavior

The knot coordinates are physical millimeters. The six entries are signed **stored words** of the trim port (1/16 µm per step).

| along / across | 0 mm | 4 mm | 8 mm |
|---|---:|---:|---:|
| 0 mm | 5 | −19 | 35 |
| 4 mm | 21 | 25 | −30 |

At the current location use bilinear interpolation on the enclosing rectangle. With u and v equal to fractional distances from its smaller across and along coordinates, weights on the four corners are (1−u)(1−v), u(1−v), (1−u)v and uv in increasing across order within increasing along order. Both rectangles agree on the shared edge. Include the outer edges and corners.

Round the interpolated word only once, to nearest with half steps toward positive infinity (so −2.5 becomes −2). Output this word on `trim`. There is no state, clipping or wrapping.

At every tick, match the specified stored word of `trim` exactly in every lane.

Choose the internal graph and construction method freely. Use exact mathematical values in the specification until a stated rounding or limit. Internal representation and arithmetic may vary if all observable requirements hold. The checker tests initial samples, normal operation, boundaries and new input sequences.

## Example

Starting from initialization, use these stored words in tick order. `across` = [0, 8, 16, 16, 0], `along` = [0, 8, 0, 16, 16]. The required response is `trim` = [5, 8, -19, 25, 21].

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

# Report two-axis lens registration

A microscope stage compensates for lateral walk as zoom and focus change. Export the two table-based corrections using a short message shared by both axes.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Zoom` | `fixdt(0,8,6)` | scalar | 0.015625 | scale units |
| Inport | 2 | `Focus` | `fixdt(0,6,5)` | scalar | 0.015625 | travel fraction |
| Outport | 1 | `Across` | `fixdt(1,W,W-3)`, W = 7…13 | scalar | 0.015625 | mm |
| Outport | 2 | `Along` | `fixdt(1,W,W-3)`, W = 7…13 | scalar | 0.015625 | mm |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Zoom may be any representable value in [0, 2] and Focus any representable value in [0, 1], all limits inclusive. Values may jump independently each tick. There is no state.

## Required behavior

Each cell below is the ordered pair (Across, Along) in mm.

| Focus | Zoom 0 | Zoom 1 | Zoom 2 |
| --- | --- | --- | --- |
| 0 | (−1.5, 0.5) | (0.25, −0.75) | (1.75, 0.125) |
| 1 | (−0.125, 1.75) | (−1.25, 0.125) | (2.625, −2.25) |

On each tick use the exact bilinear interpolant of the four corners of the containing rectangle, separately for each coordinate. This means linear interpolation on each Focus row in Zoom, then linear interpolation between the two results in Focus. At Zoom = 1 either adjacent rectangle gives the same target. Use the table values at the nodes. Compute errors against these unrounded targets. Any rounding and tie handling within tolerance is allowed. No wrap or range clipping is needed or permitted on the outputs.

Choose one integer W per variable-width output in its inclusive range, fixed across all ticks and runs and shared by all lanes on that port. The total cost must be at most 20 bits per tick, counting each output’s compiled word length once per lane, summed across all output ports.

This is a packed output link. There is no padding or sharing credit, even for identical signals. Inputs, internal signals, state, coefficients, constants, operations and implicit conversions cost zero. Only the final port type after any casts counts. Compiled types and observed samples supply all evidence. Any feasible allocation passes, including ties.

At every tick and in every lane, the absolute error of `Across` against its exact target must be at most 1/128 mm. At every tick and in every lane, the absolute error of `Along` against its exact target must be at most 1/256 mm.

For example, the following run uses physical values in the units above. For tolerance checks the table shows ideal targets.

| k | Zoom | Focus | Across | Along |
| ---: |  ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | -1.5 | 0.5 |
| 1 | 0.5 | 0 | -0.625 | -0.125 |
| 2 | 1 | 0 | 0.25 | -0.75 |
| 3 | 1.5 | 0 | 1 | -0.3125 |
| 4 | 2 | 0 | 1.75 | 0.125 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

# Separate camera flicker from the light level

A line camera exports a slowly varying photodiode level and a fast detail channel. Reduce sample noise while preserving a short light pulse in the detail channel. Fit both readings into the output link.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Light` | `fixdt(1,10,6)` | scalar | 0.00390625 | mV |
| Outport | 1 | `Level` | `fixdt(1,W,W-4)`, W = 8…13 | scalar | 0.00390625 | mV |
| Outport | 2 | `Flash` | `fixdt(1,W,W-5)`, W = 8…13 | scalar | 0.00390625 | mV |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Light can take any representable value from −8 through 7.984375 mV inclusive.

## Required behavior

Let x be Light and take x[k] = 0 before tick 0. The exact Level target at k is (x[k] + 3x[k−1] + 3x[k−2] + x[k−3])/8. The Flash target is x[k−1] minus that exact Level target at k. Both are emitted at k.

Use real-valued targets before any rounding. Any quantization and tie rule meeting the error bounds is valid. Do not wrap outputs. At a representable limit, clipping is allowed only within those same bounds.

Choose one integer W per variable-width output in its inclusive range, fixed across all ticks and runs and shared by all lanes on that port. The total cost must be at most 21 bits per tick, counting each output’s compiled word length once per lane, summed across all output ports.

This is a packed output link. There is no padding or sharing credit, even for identical signals. Inputs, internal signals, state, coefficients, constants, operations and implicit conversions cost zero. Only the final port type after any casts counts. Compiled types and observed samples supply all evidence. Any feasible allocation passes, including ties.

At every tick and in every lane, the absolute error of `Level` against its exact target must be at most 1/128 mV. At every tick and in every lane, the absolute error of `Flash` against its exact target must be at most 1/64 mV.

For example, the following run uses physical values in the units above. For tolerance checks the table shows ideal targets.

| k | Light | Level | Flash |
| ---: |  ---: | ---: | ---: |
| 0 | 0 | 0 | 0 |
| 1 | 2 | 0.25 | -0.25 |
| 2 | 4 | 1.25 | 0.75 |
| 3 | 2 | 2.5 | 1.5 |
| 4 | 0 | 2.5 | -0.5 |
| 5 | 0 | 1.25 | -1.25 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

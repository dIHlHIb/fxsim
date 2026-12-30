# Scale a spring gauge for a compact readout

A spring gauge has different sensitivities in tension and compression. Convert the pickup voltage to a signed force and choose the readout word length.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Pickup` | `fixdt(0,11,3)` | scalar | 0.03125 | mV |
| Outport | 1 | `LoadN` | `fixdt(1,W,W-6)`, W = 8…14 | scalar | 0.03125 | N |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Pickup may be any representable value in [0, 255.875] mV inclusive. Each tick is independent and there is no state.

## Required behavior

The unloaded reading is 80.25 mV. For displacement d equal to Pickup minus that reading in mV, the force is (3/16)d N when d < 0 and (5/32)d N when d ≥ 0. The exact target for LoadN is that force clipped to [−12, 24] N inclusive. Evaluate the target without intermediate rounding. Rounding and ties in the design are free within the stated error bound. Do not wrap.

Choose one integer W per variable-width output in its inclusive range, fixed across all ticks and runs and shared by all lanes on that port. The total cost must be at most 11 bits per tick, counting each output’s compiled word length once per lane, summed across all output ports.

This is a packed output link. There is no padding or sharing credit, even for identical signals. Inputs, internal signals, state, coefficients, constants, operations and implicit conversions cost zero. Only the final port type after any casts counts. Compiled types and observed samples supply all evidence. Any feasible allocation passes, including ties.

At every tick and in every lane, the absolute error of `LoadN` against its exact target must be at most 1/32 N.

For example, the following run uses physical values in the units above. For tolerance checks the table shows ideal targets.

| k | Pickup | LoadN |
| ---: |  ---: | ---: |
| 0 | 80.25 | 0 |
| 1 | 84.25 | 0.625 |
| 2 | 96.25 | 2.5 |
| 3 | 120.25 | 6.25 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

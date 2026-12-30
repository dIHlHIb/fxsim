# Encode a three-axis magnetic probe

Correct the cross-axis sensitivity and thermal drift of a magnetic probe. The data link carries a three-component field reading and a scalar measure of its spread.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Bridge` | `fixdt(1,11,7)` | 1-D vector of 3 | 0.0078125 | mV |
| Inport | 2 | `Thermal` | `fixdt(1,9,4)` | scalar | 0.0078125 | °C from nominal |
| Outport | 1 | `Flux` | `fixdt(1,W,W-5)`, W = 8…14 | 1-D vector of 3 | 0.0078125 | µT |
| Outport | 2 | `Spread` | `fixdt(0,W,W-5)`, W = 7…14 | scalar | 0.0078125 | µT |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

The three Bridge lanes (a, b, c) may independently take any representable value in [−8, 7.9921875] mV. Thermal is a signed temperature difference t in [−16, 15.9375] °C. Limits are inclusive. Every tick is independent with no initial state.

## Required behavior

Use the current numerical input values in the stated units. The exact Flux target in µT is [X, Y, Z] in that order.

- X = (29a + 3b − 2c − t)/32 + 1/8
- Y = (−4a + 31b + c + 2t)/32 − 1/4
- Z = (2a − 3b + 33c − 3t)/32 + 1/16

Spread targets the largest minus the smallest of those three exact components in µT, before any output rounding. Use the stated error bounds even when components coincide. Any rounding and tie handling that meet the bounds are acceptable. Do not wrap or clip the outputs.

Choose one integer W per variable-width output in its inclusive range, fixed across all ticks and runs and shared by all lanes on that port. The total cost must be at most 45 bits per tick, counting each output’s compiled word length once per lane, summed across all output ports.

This is a packed output link. There is no padding or sharing credit, even for identical signals. Inputs, internal signals, state, coefficients, constants, operations and implicit conversions cost zero. Only the final port type after any casts counts. Compiled types and observed samples supply all evidence. Any feasible allocation passes, including ties.

At every tick and in every lane, the absolute error of `Flux` against its exact target must be at most 1/128 µT. At every tick and in every lane, the absolute error of `Spread` against its exact target must be at most 1/32 µT.

For example, the following run uses physical values in the units above. For tolerance checks the table shows ideal targets.

| k | Bridge | Thermal | Flux | Spread |
| ---: |  ---: | ---: | ---: | ---: |
| 0 | [0, 0, 0] | 0 | [0.125, -0.25, 0.0625] | 0.375 |
| 1 | [1, -2, 3] | 0 | [0.65625, -2.21875, 3.40625] | 5.625 |
| 2 | [4, 4, -1] | 0 | [4.1875, 3.09375, -1.09375] | 5.28125 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

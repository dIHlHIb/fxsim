# Regulate the tilt of a solar reflector

The positioning drive moves faster under gravity. Track a requested tilt as closely as the two travel limits permit, without overshoot.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Demand` | `fixdt(1,9,3)` | scalar | 0.03125 | degrees |
| Outport | 1 | `Angle` | `fixdt(1,9,3)` | scalar | 0.03125 | degrees |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Demand may change arbitrarily among the representable values from −32 through 31.875 degrees, inclusive.

## Required behavior

Angle immediately before tick 0 is 0 degrees. Use the last issued Angle as the drive position. From that position the drive can move at most 0.375 degrees upward or 0.625 degrees downward in one tick, both inclusive. Output the reachable angle closest to the current Demand, including the full allowed motion when needed. Reaching the demand exactly takes priority over further motion. All positions are exact multiples of 0.125 degrees. Never wrap or round the result.

Every stored integer of `Angle` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | Demand | Angle |
| ---: |  ---: | ---: |
| 0 | 0 | 0 |
| 1 | 0.25 | 0.25 |
| 2 | 1.375 | 0.625 |
| 3 | 1.625 | 1 |
| 4 | 2.25 | 1.375 |
| 5 | 2.25 | 1.75 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

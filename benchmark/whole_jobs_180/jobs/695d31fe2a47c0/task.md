# Track shock levels at both ends of a rail

Two pickups report rail velocity in left, right order. Suppress isolated overrange excursions, let displayed shocks fade, and show which end is more active.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Motion` | `fixdt(1,10,4)` | 1-D vector of 2 | 0.001953125 | mm/s |
| Outport | 1 | `Crest` | `fixdt(0,10,4)` | 1-D vector of 2 | 0.001953125 | mm/s |
| Outport | 2 | `Balance` | `fixdt(1,11,4)` | scalar | 0.001953125 | mm/s |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Each Motion lane is independent and may take any representable value in [−32, 31.9375] mm/s at every tick.

## Required behavior

Use the following rule independently at each end. Previous velocity and previous Crest both start at zero. On each tick, the new shock is the absolute difference between current and previous velocity, limited to 40 mm/s inclusive. The fading level is 7/8 of the previous Crest rounded down to the next lower or equal multiple of 1/16 mm/s. The new Crest is the larger of the shock and the fading level. Remember the actual velocity even when the difference was limited.

Output both new Crests in pickup order and their signed difference Balance (left minus right) on that same tick. Use exact differences, with no wrap, other clipping or further rounding.

Every stored integer of `Crest` must match the specified result exactly. Every stored integer of `Balance` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | Motion | Crest | Balance |
| ---: |  ---: | ---: | ---: |
| 0 | [0, 0] | [0, 0] | 0 |
| 1 | [2, -1] | [2, 1] | 1 |
| 2 | [2, -1] | [1.75, 0.875] | 0.875 |
| 3 | [6, -2] | [4, 1] | 3 |
| 4 | [6, -2] | [3.5, 0.875] | 2.625 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

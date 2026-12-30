# Route oversized fruit to the front of an inspection queue

A line scans three fruit simultaneously. The inspection head reads the large fruit first. Preserve conveyor order within each size group and keep every measurement paired with its source lane.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Size` | `fixdt(0,9,3)` | 1-D vector of 3 | 0.0625 | mm |
| Inport | 2 | `Gate` | `fixdt(0,9,3)` | scalar | 0.0625 | mm |
| Outport | 1 | `Queue` | `fixdt(0,9,3)` | 1-D vector of 3 | 0.0625 | mm |
| Outport | 2 | `Lane` | `fixdt(0,3,1)` | 1-D vector of 3 | 0.0625 | lane number |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

The three Size lanes and Gate each accept every representable value in [0, 63.875] mm inclusive. All may change independently each tick. Lanes are numbered 1, 2, 3 in input order. There is no state.

## Required behavior

At every tick, Queue contains all three current measurements. Place those greater than or equal to Gate first, in increasing original lane number, then all those strictly below Gate, also in increasing original lane number. There is no size ranking within a group. Lane gives the corresponding original lane numbers in Queue order, even for equal values. Copy measurements exactly and report exact integer lane numbers. No rounding, clipping, wrap or extra delay is allowed.

Every stored integer of `Queue` must match the specified result exactly. Every stored integer of `Lane` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | Size | Gate | Queue | Lane |
| ---: |  ---: | ---: | ---: | ---: |
| 0 | [12.5, 1.25, 11.25] | 8 | [12.5, 11.25, 1.25] | [1, 3, 2] |
| 1 | [2.5, 7.5, 1.25] | 6.25 | [7.5, 2.5, 1.25] | [2, 1, 3] |
| 2 | [6.875, 7.625, 9.625] | 2.5 | [6.875, 7.625, 9.625] | [1, 2, 3] |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

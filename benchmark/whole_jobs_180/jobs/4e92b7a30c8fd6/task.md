# Index a seal inspection tray

A press loads seals into a circular tray. Reject short contacts and advance exactly once for each sustained contact. Report both the acceptance strobe and the tray position after each sample.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Force` | `fixdt(1,11,3)` | scalar | 0.015625 | N |
| Outport | 1 | `Seat` | `fixdt(0,2,1)` | scalar | 0.015625 | flag |
| Outport | 2 | `Pocket` | `fixdt(0,5,1)` | scalar | 0.015625 | positions |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Force can be any representable value from −128 through 127.875 N, inclusive. Runs may start under load.

## Required behavior

A contact is a maximal uninterrupted run of samples at or above 24.5 N. Treat all prehistory as unloaded. Seat is 1 on the third sample of a contact and 0 on all other ticks, even if the load persists. One sample below the threshold is enough to end a contact.

There are 13 pockets numbered 0 through 12. Start at 0 before tick 0. On a Seat pulse, advance one position, wrapping 12 to 0. Otherwise hold. Pocket gives the updated position on the same tick. Positions and flags are exact integers. Do not round the force before testing or saturate the counter.

Every stored integer of `Seat` must match the specified result exactly. Every stored integer of `Pocket` must match the specified result exactly.

For example, forces in N of [25, 24.5, 26.5, 24.75, 15, 28.125, 30, 24.5] give Seat [0, 0, 1, 0, 0, 0, 0, 1] and Pocket [0, 0, 1, 1, 1, 1, 1, 2].

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

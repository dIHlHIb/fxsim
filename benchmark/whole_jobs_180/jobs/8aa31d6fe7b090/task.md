# Select a corroborated acoustic arrival

Three independent detectors estimate the arrival time of a pulse. Choose the pair in closest agreement and forward the earlier of its two estimates only when the agreement is good enough.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `PickA` | `fixdt(0,10,4)` | scalar | 0.0009765625 | µs |
| Inport | 2 | `PickB` | `fixdt(0,10,4)` | scalar | 0.0009765625 | µs |
| Inport | 3 | `PickC` | `fixdt(0,10,4)` | scalar | 0.0009765625 | µs |
| Outport | 1 | `Arrival` | `fixdt(0,10,4)` | scalar | 0.0009765625 | µs |
| Outport | 2 | `Pair` | `fixdt(0,3,1)` | scalar | 0.0009765625 | pair code |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

The three estimates are measured from the same trigger and may independently take any representable value in [0, 63.9375] µs inclusive. One trigger is processed per tick. There is no state.

## Required behavior

For each pair take the absolute difference in arrival times. Choose the smallest difference, resolving any tie in this fixed priority order, first A with B (code 1), then B with C (code 2), then A with C (code 3). If that difference is at most 0.75 µs, set Pair to the chosen code and Arrival to the smaller time of the chosen pair. Otherwise both outputs are zero. A valid arrival time of zero keeps its nonzero pair code. Use exact input values and output words on the current tick, with no rounding, saturation or wrap.

Every stored integer of `Arrival` must match the specified result exactly. Every stored integer of `Pair` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | PickA | PickB | PickC | Arrival | Pair |
| ---: |  ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 1.5 | 10 | 1 | 1 |
| 1 | 2.8125 | 0.6875 | 0.875 | 0.6875 | 2 |
| 2 | 0.125 | 18.75 | 0.0625 | 0.0625 | 3 |
| 3 | 6.25 | 12.5 | 18.75 | 0 | 0 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

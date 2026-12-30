# Count air pockets along a sampling tube

A moving probe takes an echo sample at each spatial strobe. Count liquid–air interfaces in the most recent five spatial observations and expose the phase at the oldest location.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Echo` | `fixdt(0,9,2)` | scalar | 0.0625 | mV |
| Inport | 2 | `Strobe` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |
| Inport | 3 | `Flush` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |
| Outport | 1 | `Interfaces` | `fixdt(0,4,1)` | scalar | 0.0625 | transitions |
| Outport | 2 | `Oldest` | `fixdt(0,2,1)` | scalar | 0.0625 | flag |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Echo may be any representable value in [0, 127.75] mV inclusive. Strobe and Flush each take exactly 0 or 1. Any combination or sequence is legal.

## Required behavior

Start with five liquid observations. Air has code 1 and liquid code 0. On Flush = 1 replace all five observations with liquid, ignoring Strobe. Otherwise, on Strobe = 1 discard the oldest observation and insert one new observation, air if Echo is at least 12.25 mV and liquid otherwise. Consecutive high strobes each insert a sample. With both flags zero, retain the whole history.

Use the updated window on the same tick. Interfaces counts the adjacent pairs with different codes among its four neighboring pairs, including any initialized positions. Do not connect the two ends. Oldest gives the oldest code in that window. Compare exact input values and report exact integers, with no rounding, saturation or wrap.

Every stored integer of `Interfaces` must match the specified result exactly. Every stored integer of `Oldest` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | Echo | Strobe | Flush | Interfaces | Oldest |
| ---: |  ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 1 | 0 | 0 | 0 |
| 1 | 14 | 1 | 0 | 1 | 0 |
| 2 | 0 | 0 | 0 | 1 | 0 |
| 3 | 3 | 1 | 0 | 2 | 0 |
| 4 | 12.75 | 1 | 0 | 3 | 0 |
| 5 | 19.5 | 1 | 0 | 3 | 0 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

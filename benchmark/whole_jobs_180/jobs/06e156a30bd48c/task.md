# Correct the registration of a reversible print drum

Each of twelve stations on a removable drum has a measured lateral correction. Convert the observed drum mark to a signed shift in the press frame for either mounting direction.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `Mark` | `fixdt(0,5,1)` | scalar | 0.125 | station number |
| Inport | 2 | `Reverse` | `fixdt(0,2,1)` | scalar | 0.125 | flag |
| Outport | 1 | `Shift` | `fixdt(1,7,4)` | scalar | 0.125 | mm |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

Mark is an integer from 0 through 11 inclusive. Reverse is exactly 0 or 1. Each tick is independent, with no initial state.

## Required behavior

In forward mounting (Reverse = 0) the correction in units of 1/16 mm, in order from mark 0 through mark 11, is

`[−18, 7, −3, 11, 0, 25, −9, 13, −11, 4, 16, −6]`.

In reverse mounting (Reverse = 1), observed mark i corresponds to forward station 11 − i, and positive lateral displacement on the drum points in the negative press direction. Output the correction for that station with the sign reversed. Shift is the exact correction in mm for the current tick, without interpolation, rounding, clipping or wrap.

Every stored integer of `Shift` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | Mark | Reverse | Shift |
| ---: |  ---: | ---: | ---: |
| 0 | 0 | 0 | -1.125 |
| 1 | 1 | 0 | 0.4375 |
| 2 | 5 | 0 | 1.5625 |
| 3 | 9 | 0 | 0.25 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

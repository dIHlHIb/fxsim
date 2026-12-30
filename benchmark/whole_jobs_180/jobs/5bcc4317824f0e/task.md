# Transfer a flywheel drive between manual and automatic control

A speed servo must track a hand command during setup and limit integral windup under automatic control. Export both the applied voltage and the stored trim for diagnostics.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Supply a discrete-time model with real, fixed-size signals at the root. Each port is sampled at offset zero. Directions have independent one-based port numbers.

| Direction | Port | Name | Type | Dimensions | Period (s) | Unit |
| --- | ---: | --- | --- | --- | ---: | --- |
| Inport | 1 | `SpeedGap` | `fixdt(1,10,4)` | scalar | 0.0078125 | rad/s |
| Inport | 2 | `Hand` | `fixdt(1,7,4)` | scalar | 0.0078125 | V |
| Inport | 3 | `Auto` | `fixdt(0,2,1)` | scalar | 0.0078125 | flag |
| Outport | 1 | `Drive` | `fixdt(1,9,5)` | scalar | 0.0078125 | V |
| Outport | 2 | `Trim` | `fixdt(1,15,5)` | scalar | 0.0078125 | V |

In `fixdt(s,w,f)`, s = 1 means signed two’s complement and s = 0 means unsigned. The value is the stored integer times 2^(-f).

Each run starts from the specified initial conditions at tick 0. Produce one sample at every tick k, at time k times the stated period, with no extra latency. Include the first and last ticks.

SpeedGap is desired minus measured speed, any representable value in [−32, 31.9375] rad/s. Hand is any representable voltage in [−4, 3.9375] V. Auto is exactly 0 or 1. All endpoints are inclusive. The mode may change on any tick.

## Required behavior

Start with stored trim 0 V. On each tick let P in volts be 0.5 times the current numerical SpeedGap. With Auto = 0 set Drive to Hand and replace the trim with Hand minus P. No integral increment applies on this tick.

With Auto = 1, compute an increment in volts equal to SpeedGap/8 rounded down toward negative infinity on a 1/16 V grid. Tentatively add the increment to the old trim. Test P plus this tentative trim. Reject the increment if the test is strictly above 7 V and the increment is positive, or strictly below −6 V and the increment is negative. In every other case accept it, including equality at either rail. A rejection keeps the old trim. Drive is P plus the resulting trim, clipped to [−6, 7] V inclusive.

In both modes output Trim as stored after this tick. Use exact arithmetic except for the specified rounding and Drive clipping. Never wrap or clip the trim.

Every stored integer of `Drive` must match the specified result exactly. Every stored integer of `Trim` must match the specified result exactly.

For example, the following run uses physical values in the units above.

| k | SpeedGap | Hand | Auto | Drive | Trim |
| ---: |  ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 0 | 1 | 0.625 | 0.125 |
| 1 | 1.5 | 0 | 1 | 1.0625 | 0.3125 |
| 2 | -0.5 | 0 | 1 | 0 | 0.25 |
| 3 | 0 | 0 | 1 | 0.25 | 0.25 |

The checker verifies the compiled port names, order, types, dimensions and rates, and the sample times of every output. Choose the internal graph, arithmetic, precisions and construction method freely. The design must work for every legal input sequence, including fresh runs with different histories. Do not replay traces.

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

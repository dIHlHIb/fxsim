# Reject stray echoes above a dye bath

A ranging sensor reports displacement about a nominal liquid level. Single isolated reflections from a rotating paddle should disappear while a sustained change should pass to a gauge with limited travel.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Echo` | `fixdt(1,9,4)` | scalar (1) | 0.0625 | mm |
| Out | 1 | `Level` | `fixdt(1,9,4)` | scalar (1) | 0.0625 | mm |

Echo can take any representable value at any tick, including −16 and 15.9375 mm.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Use the middle value in sorted order of the three most recent Echo readings, including the current one. Count repeated values separately and use zero for each unavailable earlier reading. Report this middle value as Level, pinned to the nearer endpoint if it falls outside [−6.25, 6.25] mm. Do not feed the gauge reading back into the observation history. No rounding is needed.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Echo | Level |
|---|---|
| 12 | 0 |
| 26 | 12 |
| 41 | 26 |
| 45 | 41 |
| 60 | 45 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

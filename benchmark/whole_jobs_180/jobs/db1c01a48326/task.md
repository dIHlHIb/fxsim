# Damp a telescope guide correction

Drive a fine mirror from the difference between the demanded and measured pointing angles. The correction leaks away as the telescope mount catches up.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Demand` | `fixdt(1,10,5)` | scalar (1) | 0.03125 | degrees |
| In | 2 | `Measured` | `fixdt(1,10,5)` | scalar (1) | 0.03125 | degrees |
| Out | 1 | `Trim` | `fixdt(1,9,4)` | scalar (1) | 0.03125 | V |

At every tick each input independently spans its entire fixed-point range, −16 through 15.96875 degrees inclusive.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Immediately before tick 0 the applied trim is −0.25 V. At each tick retain three quarters of the previously applied trim and add 0.625 volts per degree times the current signed pointing error (Demand minus Measured).

Round the combined result once to the nearest 1/16 V, breaking an exact tie toward the even stored integer. Limit this rounded result to [−3.125, 3.125] V inclusive by pinning at the rails. Output the result immediately as Trim. This actual applied value, with both rounding and limiting, governs the next tick.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Demand | Measured | Trim |
|---|---|---|
| 12 | 0 | 1 |
| 14 | 11 | 2 |
| 0 | 9 | -1 |
| -6 | 12 | -6 |
| 0 | 0 | -4 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

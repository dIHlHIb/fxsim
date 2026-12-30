# Wax bath thermal emulator

Build a closed-loop discrete emulator for commissioning a wax bath. Temperature is measured above ambient. The measured heat draw includes disturbances from cold or preheated moulds.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `request` | `fixdt(1,13,4)` | scalar (width 1) | 0.5 | °C above ambient | 0 to 20 |
| 2 | `draw` | `fixdt(1,13,4)` | scalar (width 1) | 0.5 | °C per tick | −3 to 3 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `effort` | `fixdt(1,13,4)` | scalar (width 1) | 0.5 | °C per tick | −1.25 to 2 |
| 2 | `bath` | `fixdt(1,13,4)` | scalar (width 1) | 0.5 | °C above ambient | 0 to 20 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

The bath starts at 6 °C above ambient before tick zero. Carry its reported value into the next tick.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

Use the temperature at the start of the tick for feedback. The desired change is three quarters of the difference between the request and that temperature. Round to the nearest 1/16 °C, breaking halfway ties toward positive infinity. Active cooling and heating have different limits. Emit this rounded change clipped to [−1.25, 2] on `effort`. Emit the updated temperature on `bath` after adding effort and subtracting draw from the starting temperature, then clipping the result to [0, 20]. Match both stored words exactly at every tick.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | request | draw | effort | bath |
|---|---|---|---|---|
| 0 | 128 | 2 | 24 | 118 |
| 1 | 160 | 4 | 32 | 146 |
| 2 | 176 | 0 | 23 | 169 |
| 3 | 175 | 1 | 5 | 173 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

# Resume a drying tunnel blower without windup

A dryer can pause between fabric rolls. Regulate airflow from temperature excess in production, retain trim across a pause and provide a re-prime operation for a new material.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Excess` | `fixdt(1,9,3)` | scalar (1) | 0.5 | °C above target |
| In | 2 | `Control` | `fixdt(0,2,0)` | scalar (1) | 0.5 | mode |
| Out | 1 | `Blower` | `fixdt(0,7,5)` | scalar (1) | 0.5 | V |
| Out | 2 | `Reserve` | `fixdt(0,7,5)` | scalar (1) | 0.5 | V |

Excess is the measured temperature minus the target and can take any representable value from −32 to 31.875 °C inclusive. Control can change on every tick. Its legal values are 0 (pause), 1 (produce) and 2 (re-prime).

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

The reserve immediately before tick 0 is 0.5 V. A pause forces Blower to zero and keeps the reserve. Re-prime forces Blower to zero and sets the reserve to 0.5 V. Both modes ignore the current temperature.

In production let z be the reserve entering the tick. The requested drive is z + 0.5 × Excess in volts. Pin this to [0, 3] V to obtain Blower. If the request strictly exceeds 3 V with positive Excess or is strictly below 0 V with negative Excess, freeze the reserve. Otherwise add 0.25 × Excess volts to z and pin the new reserve to [0, 3] V. A request exactly at either endpoint permits the update.

In every mode report Reserve after this decision. It is the reserve entering the next tick. All specified values lie on the output grids and need no rounding.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Excess | Control | Blower | Reserve |
|---|---|---|---|
| 4 | 1 | 24 | 20 |
| 8 | 1 | 36 | 28 |
| -3 | 1 | 22 | 25 |
| 10 | 1 | 45 | 35 |
| 0 | 2 | 0 | 16 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

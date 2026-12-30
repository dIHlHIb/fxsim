# Select one guide rail correction

An alignment display has room for only one axis. Show the rail deviation that most urgently needs attention relative to the tolerance for its own axis.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Lateral` | `fixdt(1,9,4)` | scalar (1) | 0.125 | mm |
| In | 2 | `Vertical` | `fixdt(1,9,4)` | scalar (1) | 0.125 | mm |
| Out | 1 | `Axis` | `fixdt(0,2,0)` | scalar (1) | 0.125 | axis code |
| Out | 2 | `Error` | `fixdt(1,9,4)` | scalar (1) | 0.125 | mm |

Both inputs independently admit any grid value from −16 to 15.9375 mm inclusive on each tick.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Use only the present readings, starting at tick 0. The attention thresholds are 1.25 mm laterally and 2.5 mm vertically. Compare the magnitude of each reading with its threshold, including equality as requiring attention. If neither qualifies, report Axis = 0 and Error = 0.

Otherwise select the larger ratio of magnitude to its own threshold. Vertical wins exact ties. Report Axis = 1 for Lateral or 2 for Vertical and pass the selected original signed reading as Error. Compare ratios exactly, even for the most negative representable input. No output rounding or wrap is permitted.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Lateral | Vertical | Axis | Error |
|---|---|---|---|
| 5 | -9 | 0 | 0 |
| 23 | 11 | 1 | 23 |
| -30 | 71 | 2 | 71 |
| 18 | -55 | 2 | -55 |
| 0 | 0 | 0 | 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

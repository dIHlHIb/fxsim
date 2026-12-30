# Route cartons through a split gate

Each carton can be sent through one of two openings or diverted for manual handling. Preserve the wider usable opening for later traffic whenever possible. The openings are remeasured independently on every tick.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `parcel` | `fixdt(0,10,3)` | scalar (1) | 0.5 | cm | 0 to 1023 |
| In | 2 | `leftBay` | `fixdt(0,10,3)` | scalar (1) | 0.5 | cm | 0 to 1023 |
| In | 3 | `rightBay` | `fixdt(0,10,3)` | scalar (1) | 0.5 | cm | 0 to 1023 |
| Out | 1 | `bay` | `fixdt(0,3,0)` | scalar (1) | 0.5 | route code | — |
| Out | 2 | `clearance` | `fixdt(1,12,3)` | scalar (1) | 0.5 | cm | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.5 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Reserve exactly 5/8 cm in addition to the parcel width. A bay fits if its opening is at least the total required width. Among bays that fit, choose the smallest opening, preferring left on a tie. Report bay 1 for left, 2 for right and 0 if neither fits.

Report clearance as the selected opening minus the total required width. For route 0 use the larger of the two openings in this subtraction, so the result is a signed shortfall. This mapping has no state or rounding.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 40, 45, 66 | 1, 0 |
| 1 | 55, 44, 80 | 2, 20 |
| 2 | 21, 10, 24 | 0, -2 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

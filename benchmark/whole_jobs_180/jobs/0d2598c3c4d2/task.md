# Compensate a lift probe across temperature

A calibrated probe has a piecewise planar correction surface. Preserve the measured ridges between alternate calibration points, including at clipped inputs.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `lift` | `fixdt(1,9,2)` | scalar (1) | 0.5 | mm | -256 to 255 |
| In | 2 | `temperature` | `fixdt(1,9,1)` | scalar (1) | 0.5 | °C | -256 to 255 |
| Out | 1 | `correction` | `fixdt(1,12,5)` | scalar (1) | 0.5 | mV | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.5 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

The table entries are correction stored words in units of 1/32 mV. Columns are lift in mm, rows are temperature in °C. Clip lift to [0, 8] mm and temperature to [5, 13] °C independently before using the table.

| °C / mm | 0 | 4 | 8 |
|---|---|---|---|
| 5 | 213 | 104 | −7 |
| 9 | 79 | 191 | −61 |
| 13 | −117 | 43 | 164 |

Each of the four rectangles has a diagonal joining the central calibration point (4 mm, 9 °C) to the outer corner of the full grid within that rectangle. On each resulting triangle use the unique affine function matching its three vertex words. Either neighboring triangle gives the same value along a shared edge.

Report correction as that interpolated word rounded once down toward negative infinity to an integer. Use no history or other rounding.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 0, 10 | 213 |
| 1 | 6, 11 | 183 |
| 2 | 8, 14 | 202 |
| 3 | 16, 18 | 191 |
| 4 | 22, 24 | 125 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

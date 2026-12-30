# Pack active sonar echoes

Three receivers feed a burst buffer that reads valid echoes first. It needs the original signed values and their physical receiver numbers even when two readings coincide.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `echo` | `fixdt(1,11,5)` | vector (3) | 0.03125 | mV | -1024 to 1023 |
| In | 2 | `threshold` | `fixdt(0,11,5)` | scalar (1) | 0.03125 | mV | 0 to 1024 |
| Out | 1 | `burst` | `fixdt(1,11,5)` | vector (3) | 0.03125 | mV | — |
| Out | 2 | `source` | `fixdt(0,3,0)` | vector (3) | 0.03125 | lane index | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.03125 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

At each tick retain exactly those echo lanes whose absolute value is greater than or equal to threshold, including a zero echo when the threshold is zero. Place their unchanged signed values consecutively at the front of burst in increasing original lane order, then pad on the right with zeros. Evaluate magnitudes mathematically, including the most negative input.

In each occupied position of source report the corresponding original lane number (1 through 3). Use 0 in padding positions only. The mapping is memoryless and requires no rounding.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | [1, 20, 30], 20 | [20, 30, 0], [2, 3, 0] |
| 1 | [23, 2, 25], 4 | [23, 25, 0], [1, 3, 0] |
| 2 | [1, 0, 0], 10 | [0, 0, 0], [0, 0, 0] |
| 3 | [3, 4, 5], 2 | [3, 4, 5], [1, 2, 3] |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

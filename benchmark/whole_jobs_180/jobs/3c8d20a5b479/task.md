# Track coating consistency across inspected tiles

The inspection station sees empty carrier slots as well as coated tiles. Two short-term counts distinguish sustained high gloss from an alternating pattern.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `score` | `fixdt(0,9,2)` | scalar (1) | 0.0625 | gloss units | 0 to 511 |
| In | 2 | `valid` | `fixdt(0,3,0)` | scalar (1) | 0.0625 | flag | 0 to 1 |
| In | 3 | `startLot` | `fixdt(0,3,0)` | scalar (1) | 0.0625 | flag | 0 to 1 |
| Out | 1 | `hits` | `fixdt(0,3,0)` | scalar (1) | 0.0625 | count | — |
| Out | 2 | `changes` | `fixdt(0,3,0)` | scalar (1) | 0.0625 | count | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.0625 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Keep the last five accepted classifications in chronological order, initially five zeros. If startLot is 1 replace the entire history with five zeros and discard this tick even if valid is 1. Otherwise accept exactly when valid is 1, dropping the oldest entry and appending 1 for score at least 9.25 gloss units or 0 for a smaller score. When neither action applies, retain the history. Report the number of ones after the action on hits.

Report on changes the number of unequal adjacent pairs among the four neighboring pairs in that same updated history. Count the initial padding like ordinary entries. Do not compare the last and first entries. Both counts are exact integers.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 37, 1, 0 | 1, 1 |
| 1 | 36, 1, 0 | 1, 2 |
| 2 | 90, 1, 0 | 2, 3 |
| 3 | 0, 1, 0 | 2, 4 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

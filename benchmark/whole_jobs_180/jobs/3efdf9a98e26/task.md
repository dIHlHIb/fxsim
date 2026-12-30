# Transfer a winding brake between manual and automatic control

A torque brake must retain a useful integral bias through pauses, follow a hand control during threading and avoid winding up against either stop.

## Interface

Use MATLAB, Simulink and Fixed-Point Designer only. Start from an empty directory. Use real discrete-time signals, with no external files, GUI steps, hardware, network or code generation.

Each direction starts at port 1. Dimensions are scalar or one-dimensional as marked. In `fixdt(s,W,F)`, s is 1 for signed two’s complement or 0 for unsigned, W is the total bit count and F is the number of fractional bits. A stored integer word w represents w × 2^(−F) in the stated units. All input intervals below are inclusive stored words, independently legal per tick and per lane.

| Direction | Port | Name | Type | Dimensions | Period (s) | Units | Legal input words |
|---|---|---|---|---|---|---|---|
| In | 1 | `goal` | `fixdt(1,10,4)` | scalar (1) | 0.03125 | N·m | -512 to 511 |
| In | 2 | `measured` | `fixdt(1,10,4)` | scalar (1) | 0.03125 | N·m | -512 to 511 |
| In | 3 | `mode` | `fixdt(0,3,0)` | scalar (1) | 0.03125 | selector | 0 to 3 |
| In | 4 | `hand` | `fixdt(1,10,4)` | scalar (1) | 0.03125 | N·m | -512 to 511 |
| Out | 1 | `command` | `fixdt(1,9,4)` | scalar (1) | 0.03125 | N·m | — |
| Out | 2 | `bias` | `fixdt(1,9,4)` | scalar (1) | 0.03125 | N·m | — |

## Required behavior

Match every root name, order, fixed-point type, dimension and sample period in the table, with zero offset. At tick n starting at zero, read the current inputs at time n × 0.03125 seconds and emit one sample per output at that same time, with no additional latency. Return every lane in the listed order at every tick, including tick zero and the last tick. The design must run from a fresh start under fixed-step discrete simulation at the stated period and work on new legal sequences.

Each run starts independently. Use the initialization below for any history. No other prior inputs are available. The internal graph, construction method and internal arithmetic are open. Unless a tolerance is stated, every output must match its specified stored integer exactly. Treat the defining arithmetic as exact until the stated rounding or limiting step. No wraparound or other overflow error is allowed.

Use stored torque words for all calculations below. The retained bias B starts at 0. At every tick form error E = goal − measured and proportional term P = floor(3E/4), rounding down toward negative infinity. A command limit clips to [−96, 96] and a bias limit clips to [−80, 80], endpoints included.

Mode 3 clears the bias and commands zero. Mode 0 commands zero while preserving the previous bias. Mode 2 issues the command-limited hand word and sets the new bias to the bias-limited difference between that issued command and P. Only mode 2 uses hand.

In mode 1 add E/8 rounded to the nearest integer (exact halves toward positive infinity) to the previous bias and apply the bias limit to obtain a candidate C. Reject C exactly if P + C > 96 with E positive or P + C < −96 with E negative. Keep the old bias on rejection and adopt C otherwise. Reaching a limit exactly does not trigger rejection.

In mode 1 issue the command-limited sum of P and the newly selected bias. In every mode output the issued value on command and the updated retained value on bias in the current tick. No additional rounding applies.

## Example

One fresh run in stored words, with each row shown in port order. Brackets group vector lanes.

| Tick | Inputs | Outputs |
|---|---|---|
| 0 | 110, 0, 1, 0 | 96, 14 |
| 1 | 16, 8, 1, 0 | 21, 15 |
| 2 | 18, 2, 0, 99 | 0, 15 |
| 3 | 0, 0, 1, 0 | 15, 15 |
| 4 | 0, 0, 3, -40 | 0, 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

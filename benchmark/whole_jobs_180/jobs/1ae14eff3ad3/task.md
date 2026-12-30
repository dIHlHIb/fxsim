# Reversible stencil carriage

The detents on a manual stencil press call for calibrated coil voltages. The fourth position engages a different gear, so preserving the measured dip matters.

### Root Inports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `notch` | `fixdt(1,7,1)` | scalar (width 1) | 0.0625 | detent | integers from −6 to 6 |

### Root Outports in port order

| # | Name | Type | Dimensions | Period (s) | Units | Legal values |
|---|---|---|---|---|---|---|
| 1 | `coil` | `fixdt(1,11,5)` | scalar (width 1) | 0.0625 | V | −4.21875 to 4.0625 |

## Signal contract

Use exactly the listed real, fixed-size root ports with the specified names, order, compiled types, dimensions, periods and zero offsets.

Each independent run starts at t = 0 and emits one result per port on every tick k at t = k times the listed period, including tick zero, with no extra latency.

This is a memoryless calibration. There is no initial offset.

In `fixdt(s,w,f)`, s is 1 for signed two’s complement and 0 for unsigned, w counts all bits and each stored integer is worth 2^(-f) in the listed units. All ranges include their endpoints. Every representable input in the stated domain is legal on every tick. Use exact arithmetic for the specification. No rounding, wrap or clipping is intended except where stated. Internal structure and arithmetic are free provided the required behavior is met.

The forward calibration in stored output units is given below. The column index is the magnitude of the detent.

| Magnitude | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| Forward word | 0 | 24 | 49 | 76 | 68 | 109 | 130 |

For reverse motion only, apply a preload of 5 more output counts in the reverse direction. Emit the forward word for a nonnegative detent and the negative of the forward word minus 5 for a negative detent on `coil`. Match every stored word exactly.

## Check by hand

This fresh run shows stored integers in port order.

| Tick | notch | coil |
|---|---|---|
| 0 | 2 | 24 |
| 1 | 0 | 0 |
| 2 | 8 | 68 |
| 3 | 6 | 76 |

## Execution

The self-contained model must build or load and simulate from a clean directory using only MATLAB, Simulink and Fixed-Point Designer (R2026b), with standard discrete-time blocks and no GUI, external files, hardware, code generation or network.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

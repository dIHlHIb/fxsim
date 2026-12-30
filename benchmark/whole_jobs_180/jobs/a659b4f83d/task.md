# Condition two motion pickups with a limited delay store

A rail inspection head needs a curvature channel to reject tilt and a second channel sensitive to rapid changes in wheel travel. Choose the sample widths retained in the delay store to meet the joint distortion and storage limits.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Travel | fixdt(1,11,6) | 1-D vector of 2 | 0.0078125 | mm | -1024 to 1023 |
| Out | 1 | Detail | fixdt(1,13,8) | 1-D vector of 2 | 0.0078125 | mm | -4096 to 4095 |
| Out | 2 | Memory | fixdt(1,11,6) | 1-D vector of 3 | 0.0078125 | mm | -1024 to 1023 |
| Out | 3 | Bits | fixdt(0,5,0) | 1-D vector of 2 | 0.0078125 | bits | 7 to 11 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.0078125 s with zero offset. Tick k occurs at k × 0.0078125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

All samples before tick zero and their stored versions are zero. Read the previous memory before incorporating the current pair.

## Required behavior

Use two fixed widths a and b from 7 through 11 bits inclusive. Bits reports [a, b] every tick, with the same choices on every run. Each retained reading is signed two’s complement with five integer bits including the sign. When a new pair enters memory, round each reading down toward negative infinity to the chosen width, a on lane 1 and b on lane 2. Thus a w-bit retained reading is a multiple of 2^(11−w) Travel words.

Let x and y be the two current unrounded Travel values in mm. Memory must reproduce exactly, in order, the retained lane 1 reading one tick ago (p), its retained reading two ticks ago (q), and the retained lane 2 reading one tick ago (r). Detail must be [(x − 2p + q)/4, (y − r)/2] in mm, exactly on its output grid. Do not round current operands. No other visible rounding, clipping or wrap is allowed.

The ideal Detail uses the same expressions with original, unrounded past readings. At each tick the sum of absolute errors across both lanes must be at most 20 Detail words inclusive. Check this against the ideal even on the first two ticks.

Charge 2a + b bits for the three logical delay fields with a limit of 26 bits inclusive. Both older lane 1 fields count separately even if replicated elsewhere, shared or implicit. Bits and the exact Memory trace are the width evidence. Ports, other signals, coefficients, arithmetic, any other state and all implicit or explicit casts are excluded. Internal graph and implementation are open. All qualifying designs tie.

## Example

Travel and the ideal, full-history Detail are in stored words. The required Detail, Memory and Bits depend on your allocation.

| tick | Travel | Ideal Detail |
| --- | --- | --- |
| 0 | [8, -24] | [8, -48] |
| 1 | [48, 80] | [32, 208] |
| 2 | [104, 64] | [16, -32] |
| 3 | [120, -48] | [-40, -224] |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

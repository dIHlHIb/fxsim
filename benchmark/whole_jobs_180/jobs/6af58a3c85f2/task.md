# Reject vibration shared by three probes

Three displacement probes on a spindle share frame motion. Remove their common displacement and smooth the remaining local motion while preserving probe identity.

## Signals and timing

The table gives the complete root interface in numbered order within each direction.

| Direction and order | Name | Type | Dimensions | Period (s) | Unit | Input words, inclusive |
|---|---|---|---|---|---|---|
| In 1 | `heads` | `fixdt(1,12,4)` | 1-D vector (3) | 0.0078125 | µm | -2048 to 2047 |
| Out 1 | `localMotion` | `fixdt(1,12,4)` | 1-D vector (3) | 0.0078125 | µm | — |

All ports are real signed binary fixed point. In `fixdt(1,W,F)` a W-bit two’s-complement stored word w represents w divided by 2^F. Dimensions are fixed. A vector, where present, is one-dimensional in the listed lane order. All input word combinations in the table are legal independently at every tick and in every lane.

Every port samples at the listed period with zero offset. Tick n starts at time n times the period for n = 0, 1, …, with one output sample per port on that same tick and no additional latency. Each run starts fresh at time zero in fixed-step discrete simulation with one step per tick. The preceding unsmoothed residual of each probe is zero before tick zero.

## Required behavior

Use stored words throughout. On each tick take the middle value of the three current probe words sorted in nondecreasing order, including duplicates. For each lane i in input order define dᵢ as its reading minus that middle value.

The corresponding output word is the nearest integer to (3 dᵢ + previous dᵢ) / 4, with exact half ties going to the greater integer even for negative results. Then clip to [−700, 700] inclusive. Carry the full original dᵢ into the next tick regardless of clipping.

Every output stored word must agree exactly on every tick, including startup and endpoints. Use exact integer arithmetic in the specification, with no wrap or implicit rounding.

## Example

This short run starts fresh. All entries except the tick are stored words.

| Tick | heads | localMotion |
|---|---|---|
| 0 | (32, 8, 0) | (18, 0, -6) |
| 1 | (16, 12, 24) | (6, -3, 4) |
| 2 | (36, 36, 8) | (0, -1, -19) |
| 3 | (0, 0, 0) | (0, 0, -7) |

## Delivery

The design must run for arbitrary legal histories using only MATLAB, Simulink and Fixed-Point Designer, with no other dependencies, external files, code generation or user interaction. Choose the internal representation, graph and construction method freely. Internal rounding and overflow handling are free provided all specified results hold.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

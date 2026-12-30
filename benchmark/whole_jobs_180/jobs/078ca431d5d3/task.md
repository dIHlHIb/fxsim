# Audit tote returns on a carousel

Operators need to know whether a passing tote was among the last three accepted returns, and which tote falls out of that window as the carousel runs.

Use a self-contained discrete-time design with only MATLAB, Simulink and Fixed-Point Designer (R2026b). It must run headlessly with a fixed step equal to the port period, without files, additional products, code generation, external services, hardware or user interaction.

## Interface

Use exactly the real, fixed-size root ports listed below in the given order. In fixdt(s,w,f), s is 1 for signed two’s complement and 0 for unsigned. A stored integer q represents q × 2^(-f) in the stated units.

| Direction | Port | Name | Simulink type | Dimensions | Period (s) | Units |
|---|---|---|---|---|---|---|
| In | 1 | `Tag` | `fixdt(0,6,0)` | scalar (1) | 0.25 | tote number |
| In | 2 | `Action` | `fixdt(0,2,0)` | scalar (1) | 0.25 | operation |
| Out | 1 | `Age` | `fixdt(0,3,0)` | scalar (1) | 0.25 | accepted positions |
| Out | 2 | `Evicted` | `fixdt(0,6,0)` | scalar (1) | 0.25 | tote number or zero |

Tag is an integer from 1 through 63 inclusive. All four Action codes are legal on any tick, with any legal Tag, even when the tag is ignored.

Start a fresh run at time zero and produce one sample at every listed period, including tick 0, with zero offset and no extra pipeline delay.

## Required behavior

Start with no recorded returns. Only an acceptance advances the window. Retain duplicates as separate returns. For a query or acceptance, Age describes the history just before this tick. Return 1 if the most recent acceptance matches Tag, 2 if the newest match is one entry farther back, 3 if only the oldest of three matches, and 0 for no match.

* Action 0 is idle. Keep history and report two zeros.
* Action 1 accepts Tag. Report Age and add the tag as newest, even on a match. Report the tag removed from the old three-entry window as Evicted, or 0 if the window was not full.
* Action 2 empties the history immediately and reports two zeros.
* Action 3 queries Age, leaves the window untouched and reports Evicted = 0.

All values are exact integers. No wrapping or rounding applies.

Exact real arithmetic defines the target up to each specified quantization. Avoid unintended overflow or rounding. Internal signal formats, state representation, graph and construction method are free.

The checker compares every output stored word exactly at every tick, including initialization, on the example and on separate routine, boundary and changed input histories.

## Example

The rows are consecutive ticks from a fresh start. Entries are stored integers in port order.

| Tag | Action | Age | Evicted |
|---|---|---|---|
| 4 | 1 | 0 | 0 |
| 6 | 1 | 0 | 0 |
| 4 | 1 | 2 | 0 |
| 9 | 1 | 0 | 4 |
| 6 | 1 | 3 | 6 |
| 1 | 2 | 0 | 0 |

## Delivery

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

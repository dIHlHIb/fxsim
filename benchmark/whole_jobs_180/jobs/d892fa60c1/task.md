# Fit a dye recipe card into local memory

A label printer selects two dye doses by shade number. Choose the two column widths of its six-row recipe card so the storage limit and the dosing tolerance both hold. The ports expose the decoded card for inspection.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Shade | fixdt(0,3,0) | scalar (1) | 0.25 | recipe number | 0 to 5 |
| Out | 1 | Amber | fixdt(0,10,8) | scalar (1) | 0.25 | mL | 0 to 1023 |
| Out | 2 | Blue | fixdt(0,10,8) | scalar (1) | 0.25 | mL | 0 to 1023 |
| Out | 3 | AmberBits | fixdt(0,5,0) | scalar (1) | 0.25 | bits | 6 to 10 |
| Out | 4 | BlueBits | fixdt(0,5,0) | scalar (1) | 0.25 | bits | 6 to 10 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.25 s with zero offset. Tick k occurs at k × 0.25 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

Use Shade as a direct zero-based address with no interpolation. The nominal amounts below are integer words in units of 1/256 mL. Each column uses an unsigned word with two integer bits including leading zeros. For width b, round its nominal entry down to a multiple of 2^(10−b) nominal words. Return the two rounded amounts on Amber and Blue exactly, in their original units.

| Shade | Amber | Blue |
|---|---|---|
| 0 | 48 | 96 |
| 1 | 135 | 256 |
| 2 | 269 | 421 |
| 3 | 379 | 509 |
| 4 | 641 | 703 |
| 5 | 804 | 928 |

Choose two constant integer widths from 6 through 10 inclusive, one per column, common to all rows, ticks and runs. Emit them on AmberBits and BlueBits on every tick. All amount words must agree with those widths. No other rounding, clipping or wrap is allowed.

At every address the sum of both shortfalls from nominal must be at most 9 nominal words inclusive.

Count 6 × (AmberBits + BlueBits) bits for the card, at most 90 bits inclusive. All six fields in each column count, even if duplicated, shared or computed. Only this card is priced. Port containers, width indicators, other signals, coefficients, state, arithmetic and implicit or explicit casts are free. Internal graph and implementation are open. All qualifying allocations tie.

## Example

These are nominal stored words before compression. Actual results follow your chosen widths. Report the widths too.

| tick | Shade | Ideal Amber | Ideal Blue |
| --- | --- | --- | --- |
| 0 | 0 | 48 | 96 |
| 1 | 1 | 135 | 256 |
| 2 | 0 | 48 | 96 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

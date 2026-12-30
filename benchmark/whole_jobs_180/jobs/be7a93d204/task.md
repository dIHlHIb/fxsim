# Phase a six-pocket seed wheel

Use a single light barrier to keep the seed dropper aligned to a wheel. A wide opening can illuminate the sensor for several samples. Count that opening exactly once and mark every completed revolution.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Light | fixdt(0,9,3) | scalar (1) | 0.015625 | mW | 0 to 511 |
| Out | 1 | Pocket | fixdt(0,3,0) | scalar (1) | 0.015625 | pocket number | 0 to 5 |
| Out | 2 | Lap | fixdt(0,3,0) | scalar (1) | 0.015625 | one-tick indicator | 0 to 1 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.015625 s with zero offset. Tick k occurs at k × 0.015625 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

Immediately before tick zero the last light level was 0 mW and pocket 0 was active.

## Required behavior

A new opening occurs on the first sample at or above 18 mW following a sample strictly below 18 mW. Each new opening advances one pocket in order 0 through 5 then back to 0. Pocket reports the resulting number on the opening tick itself and stays there until the next opening.

Lap is 1 only on an advance from 5 to 0 and 0 on every other tick. Cycling the pocket number is intentional.

All specified output words must match exactly on every legal history. Use exact arithmetic for the requirements, with rounding and clipping only where stated. No wraparound or other visible overflow is allowed. The internal graph, arithmetic formats and construction method are yours to choose.

## Example

The following short run gives inputs and required outputs in stored words in port order.

| tick | Light | Pocket | Lap |
| --- | --- | --- | --- |
| 0 | 0 | 0 | 0 |
| 1 | 157 | 1 | 0 |
| 2 | 141 | 1 | 0 |
| 3 | 155 | 2 | 0 |
| 4 | 0 | 2 | 0 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

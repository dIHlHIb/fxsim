# Remove supply drift from a pair of strain bridges

Condition a pair of strain bridges sharing a drifting supply. The raw readings immediately before start are both zero and the old shared offset is zero. At each tick the new offset before rounding is 75% of the old shared offset plus 25% of the mean of this tick's two sensors.

Report baseline as the new offset rounded down to a multiple of 1/32 mV and retain that reported value for the next tick. For each clean lane, subtract the new reported baseline from the arithmetic mean of its present and preceding raw reading. Preserve lane order. Round each difference to the nearest eighth of a millivolt with exact halves going to the even stored integer, then saturate to the clean port's range.

## Interface and timing

Use exactly these real root ports in the listed order, with the indicated names, compiled types and dimensions. Every port has one sample at zero and one at every stated period thereafter, with no extra samples. Each run starts fresh at tick 0. Apply the requirements at every tick, including the first, using that tick's inputs with zero additional latency.

| Direction | Number | Name | Data type | Dimensions | Period (s) | Unit | Range or meaning |
|---|---:|---|---|---|---:|---|---|
| Inport | 1 | `sensors` | `fixdt(1,9,4)` | 1-D vector (2) | 0.0078125 | mV | −16 to 15.9375 per lane |
| Outport | 1 | `baseline` | `fixdt(1,12,5)` | scalar (1) | 0.0078125 | mV | shared offset estimate |
| Outport | 2 | `clean` | `fixdt(1,7,3)` | 1-D vector (2) | 0.0078125 | mV | −8 to 7.875 per lane |

In `fixdt(s,w,f)`, the w-bit stored integer is unsigned for s=0 and two's complement for s=1. Multiply it by 2 to the power −f for the signal value. Ranges include both ends and cover every representable input in between. Input sequences may change arbitrarily each tick. Vector positions, where present, are numbered from 1.

Return exact stored words. Keep the mathematical precision up to each stated rounding and allow only the specified saturation.

## Example from a fresh start

Consecutive sensor pairs [2, 2] and [2, 2] mV give baselines 0.5 and 0.875 mV and clean pairs [0.5, 0.5] and [1.125, 1.125] mV.

## Delivery

Start from an empty directory. Use MATLAB, Simulink and Fixed-Point Designer R2026b only, with ordinary discrete-time operation. The checker runs a fixed-step discrete solver at 0.0078125 s. Choose your internal architecture, numeric formats, rounding and overflow behavior freely wherever they preserve the required external behavior. The model must run unattended and accept new legal input sequences.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

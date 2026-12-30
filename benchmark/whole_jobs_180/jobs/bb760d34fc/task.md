# Scale a bridge reading for a bipolar logger

An instrument head contains one calibration register and two alternating sample slots. Allocate the register and slot widths for a bipolar strain logger. The offset must be removed on the sensor side of the gain.

## Interface

Match the compiled port table exactly, including names, order, real fixed-point types, dimensions and periods.

| Direction | Port | Name | Type | Dimension | Period (s) | Units | Word bounds |
|---|---|---|---|---|---|---|---|
| In | 1 | Bridge | fixdt(1,13,8) | scalar (1) | 0.001953125 | mV | -4096 to 4095 |
| Out | 1 | Level | fixdt(1,12,8) | scalar (1) | 0.001953125 | V | -2048 to 2047 |
| Out | 2 | Scale | fixdt(0,9,8) | scalar (1) | 0.001953125 | V/mV | 0 to 255 |
| Out | 3 | GainBits | fixdt(0,5,0) | scalar (1) | 0.001953125 | bits | 4 to 8 |
| Out | 4 | DataBits | fixdt(0,5,0) | scalar (1) | 0.001953125 | bits | 7 to 12 |

For fixdt(S,W,F), S is 1 for signed two’s complement or 0 for unsigned, W counts all bits and each stored integer word represents that integer times 2^−F in the indicated units. Bounds in the table are inclusive stored words per element. Any sequence of legal inputs is possible.

The checker runs fixed-step discrete simulation at 0.001953125 s with zero offset. Tick k occurs at k × 0.001953125 s starting with k = 0. Each run starts fresh. Return one result per output per tick including the first and last. No extra latency is permitted.

There is no prior history. Each answer depends only on the current inputs.

## Required behavior

Choose a fixed GainBits count g from 4 through 8 and a fixed DataBits count d from 7 through 12, all bounds inclusive. Report both choices on every tick, unchanged across inputs and runs. Scale exposes the actual gain and Level the decoded sample. These four outputs together must verify both widths.

The nominal gain is 91/128 V/mV. Store the greatest multiple of 2^−g no larger than that gain in an unsigned g-bit fraction. Return it exactly on Scale. The unrounded level in V equals (Bridge in mV − 0.5) times that stored gain plus 0.375. The sample is a signed d-bit two’s complement value with four bits including sign to the left of the binary point. Round the unrounded level down toward negative infinity to that grid, then saturate to its range [−8, 8 − 2^(4−d)] V. Report the result exactly on Level. No other visible rounding or overflow is allowed.

For the ideal comparison level use the same physical formula with the nominal gain and clip to [−8, 2047/256] V without rounding. At every tick absolute Level error relative to that ideal must be at most 1/32 V inclusive.

Charge g + 2d bits, at most 27 inclusive. Count one gain and two complete sample slots even if storage is shared, constant or implicit. Only these logical fields count. All ports, width reports, other signals, coefficients, arithmetic, state and implicit or explicit conversions are free. Choose any internal graph and implementation. All feasible choices tie.

## Example

Bridge is shown in input words. The ideal column is the high-resolution comparison target before choosing widths. Return all four actual ports according to your allocation.

| tick | Bridge | Ideal level in 1/32768 V |
| --- | --- | --- |
| 0 | 128 | 12288 |
| 1 | 640 | 58880 |
| 2 | -384 | -34304 |
| 3 | 1152 | 105472 |

## Environment and delivery

Use only MATLAB, Simulink and Fixed-Point Designer on R2026b Update 1. Start from an empty project. The design must run unattended without external data, hardware, code generation or other dependencies.

The model must load or build, compile and simulate successfully on every run with those settings.

Deliver exactly one self-contained file in `submission/`. Supply either `submission/design.slx` or `submission/build.m`, a function named `build` that takes no arguments and returns the name of a loaded Simulink model. Use root Inports and Outports with the names, order, types, dimensions and sample periods specified in this task. Include no test stimulus in the model or builder. Nothing else may be needed to run the model. The checker supplies the inputs through the root Inports, runs the model and reads the root Outports. Please describe evidence of your own run in your final reply. That evidence never affects the verdict.

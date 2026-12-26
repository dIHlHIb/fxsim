# Known limits

What fxsim does not support it refuses, with a code and the place. This page lists what can surprise you although a run succeeded, and the refusals met most often. A measured set is no proof for every design: replay yours in Simulink.

## A run succeeds, but note this

1. **Inputs of different lengths** are refused (`BAD_INPUT`): give every input the same number of samples.
2. **Floating-point signals** can differ from Simulink in the last digit, also between an Intel or AMD machine and an ARM machine. NaN bits are those of x86-64; on arm64 they are the processor's. Such an answer has the Outports only, each value as `vals` and as its exact bits in `hex`, and counts no overflows.

3. **An exported model named like a MATLAB function** does not run (`simulink`, `fixdt`) or fails its check (`sum`, `sin`). Choose another `name`.
4. **A Multiport Switch with ports that its control type can never choose:** the check of the exported model says `FAIL`, because Simulink warns of those ports. The model is right.
5. Write option texts exactly as shown. In rare cases a different upper or lower case is answered where the exact spelling is refused; for example, a decimal input sample that is infinite, NaN or out of range can then be answered instead of refused. No wrong answer is known from this.

## Often refused

- **A `double` or `single` signal in a fixed-point design,** but for one form: an Inport straight into one Data Type Conversion with a written type ([Inputs](docs/en/GRAPH.md#inputs)). In a design with such an entrance an output converted back to `double`, or floating-point arithmetic in the middle, is refused; designs that compute in floating point are answered in a few recorded shapes ([which](docs/en/GRAPH.md#floating-point-signals-double--single)).
- **Tapped Delay, Bit Reduce, Assertion, Rounding Function and all blocks with complex signals,** in every form: too few recordings of plain designs yet.
- **A feedback loop without a written output type.** Every loop needs one: write `OutDataTypeStr`, such as `fixdt(1,16,8)` or `int16`, at the block the message names ([which blocks count](docs/en/GRAPH.md#feedback-loops)).
- **Types with a slope or a bias:** write a binary point, `fixdt(s,w,f)`. An integrator whose gain is no power of two needs its output type written.
- **`InternalRulePriority` `Precision` at a lookup table:** leave it at `Speed`.
- **Also refused, though they can look answered:** lookup tables with the table or breakpoints from a port; Relational Operator `isNaN`, `isInf`, `isFinite`; Product `Matrix(*)`; Direct Lookup Table with `Column`; Selector with a written `IndexOptions`; Discrete Filter `Direct form I` and `Direct form II transposed`.
- **This release has no Step, Ramp or Sine block.** Feed the samples through an Inport.
- **A vector into one of these blocks:** Discrete-Time Integrator, lookup tables, Discrete Filter, Discrete Transfer Fcn, Biquad Filter, Sqrt, Dead Zone, Rate Limiter, Wrap To Zero, the Detect blocks, Compare To Zero, Bit Slice, Bit Shift, Bit Rotate, Bit Concat. Write one block for each element.
- **Also refused:** a Product, a MinMax and nearly every Switch of a `double` Constant and fixed-point operands (give the Constant a written type); a lookup table on a floating-point input with a written `IntermediateResultsDataTypeStr`; the internal rule written out at a Math Function; Bit Concat with a boolean input, or with 3, 5, 6, 7 or 9 to 12 inputs; Gain `Matrix(K*u) (u vector)`; `int8(4)` or `2+3` as `iBit` of Bit Clear.
- **An output that hangs on constants alone is refused, unless a block with a state (Unit Delay, Delay, a filter, an integrator, Rate Limiter, a Detect block) stands before it.** Drive it from an Inport.
- **`hw.FixedStep`,** if written, must be the design's one sample time: leave it out or write the same; `"auto"` is refused. With `hw.FixedStep` other than 1 every Inport must write its `SampleTime`. With `stop_time` write `hw.FixedStep` or the Inports' `SampleTime`; with `nsteps` alone an Inport without one runs at 1.
- **This release has no Bus Creator or Bus Selector:** wire the signals singly, or join signals of one type with a Mux.
- **A line between two kinds of blocks that was never compared with Simulink in this combination** is refused, with the two named: `this release has not compared a <A> feeding <port> of a <B> with Simulink`.
- **Block types that are not in this release:** `BusCreator`, `BusSelector`, `BusAssignment`, `Ground`, and every type that [BLOCKS.md](docs/en/BLOCKS.md) does not name.
- **Rare options:** Lagrange, evenly spaced and extrapolating lookup tables, a written `FractionDataTypeStr`, tables of three dimensions and more, other filter structures than the usual, `Accumulation` integrators, `rSqrt`, the Trigonometric Function, the HDL NCO ([the list](docs/en/GRAPH.md#blocks-and-lines)). At a lookup table write `"ExtrapMethod": "Clip"`: the default is refused.
- **A type with a word length only,** such as `fixdt(1,16)`: write the fraction length too.
- **A fraction length outside -256 to 256.**
- **A Reshape behind a vector that mixes a Constant with a sampled signal,** and a Selector or Demux there whose elements cannot be followed.
- **Older or table-heavy designs** are refused more often than newly drawn plain ones.
- **The MATLAB Function block** is not supported in this package: a design with one is refused.
- **Floating-point designs** outside the recorded shapes, and `diagnostics` or inner signals asked of one ([the shapes](docs/en/GRAPH.md#floating-point-signals-double--single)).
- **Blocks that are missing:** Relay, Memory, Backlash, Saturation Dynamic and the other Dynamic limits, all forms of the Discrete PID Controller.
- **A feedback loop through a vector signal or a Math Function:** write it once for each element. Through Goto / From a loop is answered where the From feeds the delay of the loop.
- **Export of a Discrete-Time Integrator or a Rate Limiter behind an input whose period is not 1.** `fxgraph` answers, `fxexport` refuses it at some periods (0.5 and 2, for example; not at 0.1); writing a sample time on the block does not help. For a forward Euler integrator two ways do, with the same values: give the input the period 1 and put the step time into `gainval`; or build it from a Gain with the step time, a Sum and a Unit Delay.
- **Export of a Math Function `square` with a rounding other than `Floor`.** `fxgraph` answers, `fxexport` refuses: use `Floor`, or a Product with two inputs.
- **In a request:** a name that is not known, also one with other capitals; `Infinity` as a sample in `vals`; a field that does not belong beside `ints`, `vals` or `hex`; `null` for a number (leave the field out).
- **A Relational Operator with a boolean at its second input,** or with a boolean at the first and anything but a signed fixed-point signal of 1 to 31 fraction bits at the second. Convert each boolean to `int16` first. Against a `double` or `single` signal there is no way in this release.
- **Variables:** parameters are numbers, arithmetic on numbers, `pi` and `sqrt`; no workspace variables.

## Platforms

- **Linux** was tested in Ubuntu 24.04 under WSL2 on Windows, on x86-64. **macOS on Apple silicon** is tested less.
- fxsim's own folder must be writable: by default exports and logs go into its `runs/`. An export may name another new folder inside it; three [environment variables](docs/en/ENGINE.md#environment-variables) can move fxgraph's logs elsewhere.
- The strict check of a request guards against mistakes. It is no security boundary.

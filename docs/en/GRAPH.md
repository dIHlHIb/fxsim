# fxgraph simulation within recorded configuration domains

**This version answers designs whose signals are real scalars or plain vectors, with integer, binary-point, Boolean, `double` or `single` types; with one sample rate, or several in the shapes that were compared; and enabled, triggered or resettable parts in a few shapes.** No matrix signals, no complex signals, no MATLAB Function block, no scripts. See [what is new](NEW.md) and [what is refused](REFUSED.md); the reply to your own request is what holds.

**Ask instead of guessing.** A form described on these pages can still be refused where that combination was never compared with Simulink. As a rule the reply then names the block and says what to change. **What a page or a refusal tells you to write instead makes another design,** unless it says that the values are the same: types, rounding or timing can differ from the one that was refused. Say what you changed, and replay the design that you hand in.

`python3 -I engine/fxgraph < request.json` simulates a block diagram step by step. Bit-exact comparisons apply within the supported, recorded domains. The engine refuses what it knows to lie outside its ranges; an answer is no proof that the combination was compared ([known limits](../../KNOWN_LIMITS.md)). A range can include combinations that were not individually tested.
Simulation returns outputs and compiled types. Supply one JSON request (which can span several lines) or a JSONL batch with one request and one result per line. [Ground rules and errors](README.md)

## Request

```json
{"design": {"blocks": {"x": {"type": "Inport","SampleTime":"1"},
                       "S": {"type": "Sum", "Inputs": "++", "OutDataTypeStr": "fixdt(1,20,16)"},
                       "D": {"type": "UnitDelay", "InitialCondition": "0"},
                       "A": {"type": "Gain", "Gain": "0.75", "ParamDataTypeStr": "fixdt(1,16,14)",
                             "OutDataTypeStr": "fixdt(1,20,16)"},
                       "y": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "S", "dport": 1}, {"src": "A", "dst": "S", "dport": 2},
                      {"src": "S", "dst": "D"}, {"src": "D", "dst": "A"}, {"src": "S", "dst": "y"}]},
 "inputs": {"x": {"s": 1, "wl": 16, "fl": 14, "ints": [0, 1627, 3190]}},
 "diagnostics": true}
```

| Field | Meaning | Default |
|---|---|---|
| `design` | `blocks` (name -> `{"type": ..., parameters}`) and `lines` | required |
| `inputs` | one sequence per Inport (forms below) | required when the design has Inports |
| `hw` | target hardware, see README | host |
| `nsteps` | number of steps; may shorten the inputs, not lengthen them | input length |
| `outputs` | `"outports"`, `"all"` (every signal left after wiring is resolved; a Selector or Mux has no entry of its own: put an Outport behind it), or a list of block names to record | `"outports"` |
| `diagnostics` | per-block overflow / saturation / division-by-zero counts | `false` |
| `detail` | `"summary"`: answer with the summary only and write the full result to a file | `"full"` |
| `engine` | `"auto"` (C core when possible), `"c"`, `"python"`; where both engines answer, the results are identical. What `"c"` refuses is listed under "Python path only" below; also a word of more than 128 bits, unsigned of 128 (`UNSUPPORTED_WIDTH`) | `"auto"` |
| `stop_time` | simulate up to this time (a decimal or rational string). Give each input samples up to it at its own sample time; without it a design of several rates can stop at the input that ends first (look at `t` of each output). A fixed-point design of one rate takes only an instant at which a sample falls (else `BAD_PARAM`), and some take none: use `nsteps`. Write one of the two; if both stand there, they must agree | |

### Blocks and lines

**What is refused, setting by setting:** [REFUSED.md](REFUSED.md), made by asking v0.3.0-preview. Where a paragraph below says otherwise, that page and the reply hold.

- Block names are the keys of `blocks`. `type` is the name in [BLOCKS.md](BLOCKS.md) (a lookup table is `Lookup1D` or `Lookup2D`); parameters use the Simulink dialog names
  and Simulink-style string values (`"0.75"`, `"[0.25 0.5 0.25]"`, `"fixdt(1,20,16)"`). Numeric parameters may also be
  plain arithmetic on numeric literals (`"2^-8"`, `"1/3"`, `"pi/4"`, `"[1 2 3]*0.5"`, and list elements such as
  `"[1/3 0.1; -0.7 2/3]"`), evaluated in double precision as MATLAB does. Not taken: `"10^-3"` (write `"1e-3"`), `"-(1/3)"` (write `"-1/3"`), `"0.5*[1 2 3]"` (the bracket first), `pi` or `sqrt` inside a bracket, and any arithmetic in `Numerator` and `Denominator`; the `Table` of a `DirectLookupND` takes arithmetic at its single elements (`"[0 1/2 1]"`, not `"[0 1 2]/2"`) and a few whole formulas ([NEW.md](NEW.md)); workspace variables, other functions, a class such as `int8(3)` or a `0x1F` beside other values of a bracket are refused. The block registry with its
  parameters and defaults is [BLOCKS.md](BLOCKS.md).
- A `{"type": "Terminator"}` block is taken as a sink: it has no effect on types or values and is left out of the run. A block that takes its output type by back propagation and drives a Terminator
  only is refused, but for a Sum or Product of two inputs and a Gain: these are left out of the run.
- An output driven by constants alone is answered behind some blocks (a Gain, for example) and refused behind others. Simulink logs such an output once, at t = 0; the reply repeats the value at every step and names the output in `simulink_logs_once`. If it has to run at the period, write `SampleTime` = the period at every Inport and at every Constant that leads to it: such an output is logged at every step. The reply warns in `port_warning`. Behind a single Constant the time may also stand at the Outport, or at the one Gain or Data Type Conversion between them. On fixed-point and integer signals this is answered where only Gain, Sum, Data Type Conversion, Mux, Demux, Selector or Unit Delay stand between the Constants and the output. Refused there are other blocks between (a Bias, a Product, a Saturation or a comparison, for example), an Inport without `SampleTime`, `-1` at the Constant and a time at one of several Constants only. In `double` or `single` some designs are answered in these cases, and the note about one sample can be wrong there ([known limits](../../KNOWN_LIMITS.md#checks-and-port-numbers)). Another period than the design's at the Constant is refused. In a design without an Inport no period is known, and none is advised. The number of a root port is the order in which its block stands in `blocks`, unless you write `Port`; its name is the block's name.
- A line is `{"src", "dst", "sport", "dport"}`; ports count from 1 and default to 1. An input port driven twice is
  `BAD_CONNECTION`; an undriven input port is refused (`UNSUPPORTED`: Simulink grounds it to 0 and runs, which is not
  supported here -- connect it), with one exception: a Sum of two inputs with written signs (`"+-"`) is answered with 0 at the open one, and `warnings` says so
  (for ASIC / FPGA write its output and accumulator types). A feedback loop must pass through a Unit Delay, a Delay or a (Forward Euler) Discrete-Time Integrator
  (`ALGEBRAIC_LOOP`, which names the blocks on the cycle).
- Data types: `fixdt(s,w,f)` (a written type has 1 to 128 bits, signed 2 at least, and a fraction length of -256 to 256; an input may be wider; see [ENGINE.md](ENGINE.md) for which path runs wide types), `int8` .. `uint32`, `boolean`, and the `Inherit: ...` strings
  the parameter offers in Simulink (`Inherit: Inherit via internal rule`, `Inherit: Same as input`, ...). Floating
  point signals (`double`, `single`) run on the floating-point path, for recorded shapes and a set of further blocks (see
  [Floating-point signals](#floating-point-signals-double--single) below); floating-point designs beyond them are refused. Decimal samples
  for a fixed-point design: see [Inputs](#inputs).
- **Write output types where you can.** Simulink carries a type back to a source with `Inherit: Inherit via back
  propagation` through every block that keeps its input's type, from far down the design. When the source feeds a
  two-input Sum or MinMax with the internal rule and, further on, a Sum, Product or MinMax of three or more inputs, a
  Switch, or (ASIC / FPGA) a typed Outport has another type, the design is refused (`UNSUPPORTED`, the message names
  both blocks): give the source an explicit output type.
- `Inherit: Inherit via back propagation` on a Constant or a Data Type Conversion (the latter's library default)
  takes its type from the one block it drives: the other input of a Relational Operator, of a Switch's data ports, or
  of a two- / three-input Sum or two-input MinMax (three inputs: the other input in the larger word class -- 8 / 16 / 32 bits -- on a tie the lower port, whatever
  the sign or fraction length, as recorded in Simulink); the
  explicit output type of a Gain; of a two- / three-input Product, the other input's type as for a Sum (a boolean
  other input counts as 8 bits and makes the source boolean); an Outport's explicit type (also through one Unit
  Delay). A Sum, MinMax or Product with an explicit output type gives that output type instead when its word class
  (the smallest native word holding it: 8 / 16 / 32 / 64 bits) is larger than the other input's (Sum / MinMax: host,
  signed types up to 32 bits; Product: host and ASIC/FPGA, up to 128 bits). On ASIC/FPGA an internal-rule Sum whose
  output reaches an Outport with an explicit type in a larger word class is rejected, as Simulink rejects it. The value is then quantised as for an explicit type. Destinations that would make it double (a Gain with
  the internal rule, an untyped Outport, a Switch / Multiport Switch control port), more than one destination, and
  other blocks are refused by the fixed-point engine; the recorded floating-point shapes (a Constant or Data Type
  Conversion into untyped Outports, see Floating-point signals) run on the floating-point path in double instead. A Sum's `Inherit: Same as accumulator` output is its accumulator type. When the internal-rule
  Sum or the MinMax the source feeds drives a Switch or Multiport Switch (directly or through blocks with inherited
  types), the design is refused: Simulink compiles source and block as double there (control port), takes the other
  data port's type (data port) or rejects the model. Two recorded shapes are answered: a Data Type Conversion with an
  inherited type in between ends the chain (the source keeps the other input's type); and on the host an
  internal-rule Sum reaching a Switch data port only through Unit Delays, Abs, Saturation, Unary Minus or
  internal-rule Sums, when the Switch's two data inputs then have the same type (otherwise refused: Simulink
  rejects it where the types disagree).
- A two-input Sum or Product with back propagation takes a typed Outport's type (also through a Unit Delay); into a
  Gain, a Product input or an untyped Outport it takes its first input's type, or the second input's when that one's
  word class is larger (host, inputs up to 32 bits; recorded with `RndMeth` Floor and saturation off only -- other
  settings are refused).
- A Constant of type `boolean` is true for any non-zero value (`true` / `false` may be written); a Data Type
  Conversion to `boolean` gives (input != 0), whatever its rounding and overflow settings.
- A Mux's inputs must share one data type (Simulink rejects mixed types); a Selector's `InputPortWidth` must be the
  input's width or `-1`. Left out, a Selector takes the library values `Indices` `[1 3]` and `InputPortWidth` 3; `IndexParamArray` is not taken -- give `Indices`. `IndexMode` `Zero-based` counts the indices from 0.
- Discrete-Time Integrator methods: Integration or Accumulation, each with Forward Euler, Backward Euler or Trapezoidal; the formulas here are those of Integration
  (for double / single signals see Floating-point signals). K, times the step, is first rounded to its own type; the reply
  shows it under `parameter_quantization`. With h_k = round(K u_k) in the state type (K/2 for Trapezoidal, whose internal-rule type has one fraction
  bit more): Forward Euler y_k = x_k, x_k+1 = x_k + h_k; Backward Euler x_k = x_k-1 + h_k, y_k = x_k; Trapezoidal
  y_k = x_k-1 + h_k, x_k = y_k + h_k (each clamped to the output limits when LimitOutput is on). Backward Euler and
  Trapezoidal are answered outside feedback loops, with the internal-rule output type or with an explicit `fixdt`. Inside a feedback loop they are refused.
  Where K T is no power of two, the internal-rule type can have a slope: multiply each stored integer by the `slope` of the reply. Any other
  case that was not recorded is refused, and the message names it.
- A Discrete-Time Integrator's output type is the internal rule or an explicit fixdt; other `Inherit:` rules are
  refused. A fixed-point vector with the internal rule is mostly refused where a gain times the step is no power of two, in every
  method and also with one gain for all: write the type. With `LimitOutput` on, its limits must be finite numbers inside the state type (the library default
  `-inf` / `inf` is a parameter overflow in Simulink).
- Explicit types are the safe choice. Many feedback loops need one block whose output type is written; where that is so, the reply names the block. See [Feedback loops](#feedback-loops).
- A block name is not empty and has no blank at its ends and no control character. A `/` stands only between the parts of a path: `S/T/b1` is the block `b1` in the subsystem `T` in `S`.
- A `GotoTag` is a letter, then letters, digits and `_`.
- An index, as in `Indices`, is a whole number, not `true` or `false`.
- A loop through Goto / From that no block outside it feeds is refused.
- `Inputs` holds no blank. Sum: a positive whole number, or signs `+` `-` `|`. Product: a number, or signs `*` `/`. MinMax and Logical Operator: a number.
- Discrete Filter, Discrete Transfer Fcn and Biquad Filter are answered only in the recorded shapes, in a single-rate design at the base step on the host (a Discrete Filter
  in the shapes of the first input class below also on ASIC / FPGA, where an inherited product is the full product of
  its operands and an inherited accumulator adds ceil(log2(terms)) guard bits to it), 2 to 4
  coefficients per polynomial (at least one delay, a0 = 1 or 2 -- Simulink keeps the coefficients and divides the
  feedback sum by a0 --, numerator not all zero; Biquad: up to 2 sections). Two
  input classes: a signed input of 12 to 16 bits with 8 to 14 fraction bits, or exactly fixdt(1,8,6),
  fixdt(1,10,8), fixdt(1,12,10) (a dense recording of every input value). On the first: explicit internal types as
  the wide set (state fixdt(1,24,16), coefficients fixdt(1,16,14), products fixdt(1,32,26), accumulators
  fixdt(1,40,26), multiplicand fixdt(1,24,16), output fixdt(1,16,10)) or the narrow set (12,8 / 10,8 / 20,12 /
  20,12 / 12,8 / 12,8); inherited types all left to the library, optionally with the output
  fixdt(1,16,10), Direct form II only. On the small inputs: Direct form II / Transfer Fcn with everything
  inherited, or only the output fixdt(1,16,12), or only both products fixdt(1,24,18), or the dense explicit set
  (state fixdt(1,24,18), coefficients fixdt(1,16,14) / fixdt(1,16,13), products and accumulators fixdt(1,32,24),
  multiplicand fixdt(1,24,18), output fixdt(1,16,12)); Floor and wrap there. A Discrete Filter on exactly fixdt(1,16,14) / fixdt(1,16,8) inputs
  also with only the products and accumulators explicit -- fixdt(1,32,28) / fixdt(1,40,28) or
  fixdt(1,24,20) / fixdt(1,32,20) -- or those of fixdt(1,32,28) with the state and output fixdt(1,32,28) too, the rest
  left to the library (the output then the numerator accumulator). And on exactly fixdt(1,32,16) / fixdt(1,24,12) /
  fixdt(1,18,9) / fixdt(1,20,16) / fixdt(1,8,0) / fixdt(1,16,15) inputs (host): Direct form II / Transfer Fcn with every
  internal type left to the library -- an inherited product is 32 bits, or 64 when the operand words add up to more
  than 32, the accumulator likewise -- optionally with the output fixdt(1,32,24) / fixdt(1,24,16); a Biquad with the
  accumulator's output type or those two. A non-zero InitialStates only in its recorded combinations. Biquad:
  output the accumulator's type or fixdt(1,16,10) (small inputs: fixdt(1,16,12), Direct form II transposed,
  and there a scalar IC: every state starts at it); scale values typed by the coefficients' magnitude rule, ScaleValues 1 or one per section plus one. Outside them the refusal names the recording that would
  open the shape.
- A wider span (native grid, every step and the compiled output type equal): a Discrete Transfer Fcn with some
  internal types written (signed; the multiplicand left to the library) and the others -- the coefficient types among
  them -- left to the library, on signed inputs of 8 to 32 bits, 1 to 4 / 2 to 4 coefficients, a0 = 1, any rounding,
  zero initial states. Where a sum can leave an accumulator whose width the recordings do not fix, or a type would
  need more than 64 bits, the design is refused unless the rule below covers it. Direct form II with every internal type left to the library is
  answered on inputs of 2 to 32 bits (ASIC / FPGA 3 to 32) and with every rounding.
- What those spans refuse is asked of one rule for both blocks: signed inputs of 2 to 52 bits; 1 to 4 / 2 to 4 coefficients, leading denominator coefficient 1,
  zero initial states, any rounding, saturation on or off, host and ASIC / FPGA; internal types left to the library
  (products and accumulators up to 128 bits), or some of them written for a Discrete Transfer Fcn. Still refused: an inherited output of more than 64 bits, and an inherited host
  denominator accumulator coarser than the sum's first term with `Convergent`, or with `Nearest`, `Round` or `Zero` and saturation.
- Discrete Filter (`DiscreteFilter`) and Discrete Transfer Fcn (`DiscreteTransferFcn`): `Numerator`,
  `Denominator` (lists of coefficients), one signed fixed-point scalar input; the internal types
  `StateDataTypeStr`, `NumCoefDataTypeStr`, `DenCoefDataTypeStr`, `NumProductDataTypeStr`, `DenProductDataTypeStr`,
  `NumAccumDataTypeStr`, `DenAccumDataTypeStr`, `MultiplicandDataTypeStr`, `OutDataTypeStr` explicit `fixdt` or left
  to the library; `RndMeth` Floor (default) / Nearest / Zero, `SaturateOnIntegerOverflow` on / off (default off), and
  the leading denominator coefficient 1 after quantisation (2 in a few recorded settings: `Floor`, saturation off, the output type left out). Either every internal type is explicit, or all are left
  to the library (the output type may still be written); other mixes are answered in the spans above only. A coefficient
  outside an explicit coefficient type is refused as Simulink stops (`PORT_TYPE_INVALID`).
  - The library's types: coefficients at the best precision of the whole coefficient list with the input's word
    length; state and multiplicand = the input type; products 32 bits with the summed fraction lengths;
    accumulators 32 bits with their product's fraction length; output = the numerator accumulator.
  - `FilterStructure`: `Direct form II` (the default); the other structures in the forms of [NEW.md](NEW.md).
  - The coefficients are rounded (nearest) to their coefficient types; every product is cast to its product type,
    sums are formed in the accumulator types, the state is cast to the state type and the result to the output type.
  - A Discrete Filter's coefficients are powers of z^-1 (aligned left); a Discrete Transfer Fcn's are powers of z,
    so a shorter numerator is aligned right (`[1]` over `[1 -0.9]` is z^-1 / (1 - 0.9 z^-1)).
  - `InitialStates`: one scalar, every state.
  - Directly behind a Math Function `square`, `magnitude^2` or `reciprocal` with `Inherit: Inherit via internal rule`
    these filters are refused: write the type of the Math Function. A Biquad Filter there was refused with a written type too.
- Biquad Filter (`BiquadFilter`, the DSP library block): `BiQuadCoeffs` (one row `[b0 b1 b2 1 a1 a2]` per
  section), `ScaleValues` (one per section, optionally one more for the output; a gain of 1 is skipped),
  `IIRFiltStruct` `Direct form II transposed` (the default), `Direct form I` or `Direct form II`; one signed fixed-point
  input. Every data type stays at the library's mode except the output (`outputMode` `Same as accumulator`, or
  `Binary point scaling` with `outputWordLength` / `outputFracLength`): then every product, accumulator, state and
  section input / output is in the input type, numerator and denominator coefficients at their best precision with
  the input's word length, scale values with 14 fraction bits; Floor and wrap by default. Other type modes are refused. Besides the input classes above, a Biquad is answered on any
  signed input of 8 to 32 bits with 0 to word - 1 fraction bits (int8 / int16 / int32 too), on the host and on
  ASIC / FPGA, with 1 to 3 sections, the output in the input type or written signed with 8 to 32 bits and 0 to
  word - 1 fraction bits, coefficient magnitudes up to 1.9091 (numerator) / 1.902 (denominator), ScaleValues 1 or
  one per section in 0.5 .. 1 plus 1 for the output, IC 0. Of `IIRFiltStruct`, `roundingMode` and `overflowMode` one may differ from its library value, in the forms of [NEW.md](NEW.md) more than one, on words of up to 32 bits; not `Simplest`. An unsigned fixed-point input is refused as Simulink stops on it.

### Feedback loops

- Every round of a loop passes a Unit Delay, a Delay or a Forward Euler Discrete-Time Integrator (else `ALGEBRAIC_LOOP`).
- Some loops are answered with no type written in them ([NEW.md](NEW.md)). The others need, in every round, a block with a written output type, such as `"OutDataTypeStr": "fixdt(1,16,8)"`: a Sum, Gain, Product, Switch,
  Multiport Switch, MinMax, Data Type Conversion, Saturation, Abs or Discrete-Time Integrator. A comparison or a Logical Operator with
  boolean output counts too. A Signal Specification, a lookup table, a FIR or another filter does not count. Else the design is refused:
  "write OutDataTypeStr at" and the name of a block.
- Only some loops of vectors are answered. On fixed-point signals one with a Sum that is not exact is refused as a rule: write at the Sum an `OutDataTypeStr` that holds both inputs exactly and leave `AccumDataTypeStr` out.
- A loop through a Math Function is refused on fixed-point signals; in `double` and `single` most of those tried were answered.

### Inputs

**Write the sample time.** With none written anywhere the design runs at 1 second a step. That is harmless for gains and delays, but an integrator, a Rate Limiter and a counter's clock then compute for 1 second. For a control loop of 1 ms write `"SampleTime": "0.001"` at each Inport.

**Real numbers, quantised at the entrance.** An Inport may be fed `double` or `single` values if it goes straight into a Data
Type Conversion with a written fixed-point, integer or boolean type; everything behind runs in fixed point:

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"},
                       "q": {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(1,16,12)", "RndMeth": "Nearest", "SaturateOnIntegerOverflow": "on"},
                       "g": {"type": "Gain", "Gain": "0.75", "OutDataTypeStr": "fixdt(1,16,12)"},
                       "y": {"type": "Outport"}},
            "lines": [{"src": "x", "dst": "q"}, {"src": "q", "dst": "g"}, {"src": "g", "dst": "y"}]},
 "inputs": {"x": {"type": "double", "vals": [0.1, -0.25, 1.5, 9.0]}}}
```

- Scalars and plain vectors (`x[1]`, `x[2]`, ...). Start with one conversion behind each such Inport. Some designs with several are answered; if
  yours is refused, feed a second Inport the same values.
- Not together with `detail` or `outputs`, not even as `false`: leave them out. With `diagnostics` the answer comes, but without counts: `"diagnostics": {"available": false, "why": ...}`.
- With decimal inputs give every input exactly `nsteps` samples, or leave `nsteps` out.
- The value is multiplied by 2^(fraction length) in its own floating type, rounded by `RndMeth` (`Simplest`: toward zero), then saturated or
  wrapped. A boolean is 1 for every value but zero.
- Refused at the entrance: NaN, infinity, a denormal value, and a value that leaves the normal range of its type when it is multiplied by
  2^(fraction length). Zero, also negative zero, is taken. A denormal value is answered where the conversion drives an Outport directly and
  its fraction length is not negative.
- A decimal beyond the range of `single` becomes infinity in `single`. Where a Conversion to int8, uint8, int32, fixdt(1,8,4),
  fixdt(1,16,8), fixdt(0,16,8) or fixdt(1,32,16) feeds an Outport directly it is answered as Simulink does (the type's limit with saturation, 0 without); elsewhere it is refused.
- Refused in a design with such an entrance: a `double` or `single` that goes into any other block outside the shapes of
  [Floating-point signals](#floating-point-signals-double--single), and floating-point
  arithmetic in the middle of a fixed-point design. A conversion back to `double` or `single` at the end is answered in some designs.

**Stored integers.** `ints` are stored integers: real value x 2^fl, already quantised. `"type"` may also be a name: `"int16"`, `"uint8"`, `"fixdt(1,16,8)"`.

- Fixed point: `{"s": 1, "wl": 16, "fl": 14, "ints": [...]}` or `{"type": {"s": 1, "wl": 16, "fl": 14}, "ints": [...]}`.
  `s`, `wl`, `fl` and every sample must be JSON integers.
- Boolean: `{"type": "boolean", "ints": [0, 1, 1, 0]}`. Booleans drive logic blocks and the control of a Switch. A Multiport Switch
  takes one as control with int8, int16 or boolean data. Into arithmetic a boolean counts as `uint8` 0 / 1: a Gain, a Data Type Conversion, a Sum of two or three inputs, and a
  Product with the boolean at port 1 and an operand with fraction bits at port 2 are answered. Before a Sum of four or more, or a Product in another form, convert it to `uint8`.
  `Inherit: Same as first input` after a boolean first operand is rejected, as in Simulink. A boolean into a Gain with internal-rule parameter and output types: the parameter (= output)
  type is the shortest word holding the gain exactly at best precision -- on the host the first of 8 / 16 / 32 bits
  (32 when none is exact), on ASIC/FPGA any length (gain 1 there is refused, gain 0 on both).
- A boolean at a Relational Operator is compared with a fixed-point or integer signal, signed or unsigned: 948 such designs, 2 to 64 bits,
  were compared with Simulink on a Mac, all equal (the boolean at the first input in all but 42). It counts as the number 0 / 1, but against some types with
  31 or more bits behind the point Simulink itself takes true for another number, and fxsim does the same: for -1 at the first input against a signed signal
  of fewer than 32 bits, 31 of them behind the point ([CORRECTIONS](CORRECTIONS.md), no. 13). Types with a fraction length of -2, -3 and -8 were refused:
  convert each boolean to `int16` first. Against a `double` or `single` signal there is no way in this release. Boolean data mixed with fixed-point data on a two-data-port Switch / Multiport Switch: under the
  internal rule the boolean counts as `uint8`; the data input with the greater integer range gives the output type
  (boolean output: the selected value != 0; fixed-point output: a selected boolean becomes 0 / 1); a fixed-point type
  whose greatest value is 255 is refused, and so is a written output type; put the boolean on the last data port. A Switch with `Inherit: Same as first input` takes the first data port's type.
- A one-input Logical Operator (AND, OR, NAND, NOR, XOR, NXOR with `Inputs` 1) over a vector reduces its elements to
  one boolean; NOT works element by element. A Multiport Switch takes vector data ports with a scalar control.
- Bitwise Operator `BitMask` may be written as MATLAB evaluates it: `0xFF`, `bin2dec('11011001')`, `2^4-1`, `uint8(200)`,
  `bitshift(1,3)`, `bitcmp(uint8(5))`, `pow2(5)`; `0b1010` and `intmax('uint8')` are refused there: write the number.
  `BitShiftNumber` of Shift Arithmetic takes `0x2`, `0b10`, `2^1`, `uint8(2)`; an integer-class mask acts by its value, like a plain number. `true` / `false` for an integer parameter is
  refused (Simulink makes it boolean and Shift Arithmetic rejects it).
- Bit blocks on vectors: Bitwise Operator with one input and no mask reduces the elements (AND / OR / XOR / NAND / NOR
  across them); with a mask or two inputs it works element by element. Shift Arithmetic works per element, also with a
  vector `BitShiftNumber`. A negative `BitShiftNumber` with direction Left / Right leaves the input unchanged.
- Extract Bits: `numBits` 0 acts as 1; a field reaching below bit 0 (a negative index, or more bits from the MSB than
  the word has) shifts the input up; a descending `bitIdxRange` [a b] extracts bit a alone.
- A Constant written `true` / `false` with its default type is boolean.
- Detect Increase, Detect Decrease and Detect Change refuse a boolean input: convert it to `uint8` first.
- Compare To Zero (`relop`, output boolean or uint8) compares the input's value with 0 (a boolean as 0 / 1). Detect
  Rise Positive / Rise Nonnegative / Fall Negative / Fall Nonpositive output (u REL 0) AND NOT the previous step's
  (u REL 0); the previous result starts as `vinit` != 0 and is held in the output type, so a `vinit` the output type
  cannot hold (uint8, -1) is a parameter overflow as in Simulink.
- Dead Zone, Rate Limiter, Wrap To Zero (scalar fixed-point / integer inputs of 4 to 48 bits, fraction length -2 to
  the word length - 1; non-finite parameters, Dead Zone / Wrap To Zero inside a feedback loop
  refused; output type = input type; full rules and evidence under each block in BLOCKS.md). The parameters
  are rounded to nearest (ties up) into the input type, and an overflow beyond one LSB is a parameter overflow, as in
  Simulink (`PORT_TYPE_INVALID` at the parameter). A negative Start with an unsigned input, Threshold 10 in
  sfix8_En4, or a rising slew of 4 in sfix8_En8 are examples.
  - Dead Zone: 0 between Start and End, u - End above, u - Start below; that difference saturates
    (`SaturateOnIntegerOverflow` on, the library default) or wraps (off) into the input type, which matters when
    Start > 0 or End < 0. Library defaults are -0.5 / 0.5. Start above End is refused.
  - Wrap To Zero: 0 where u > Threshold, else u. Threshold defaults to the library's 255.
  - Rate Limiter: single-rate designs at sample period 1 or 2, inherited sample-time mode; other periods in the forms of [NEW.md](NEW.md). With T the period, the
    output is y_prev + R*T where u - y_prev > R*T, y_prev + F*T where u - y_prev < F*T, and u otherwise (y_prev
    starts at the initial condition). Defaults are R = 1, F = -1 and initial condition 0. R*T is held in the input
    type (Simulink's Weighted Rise Limit); the falling limit is not: -1 runs with an unsigned input. A positive
    falling limit, a negative rising limit, a falling limit whose magnitude (times T) exceeds the input type or has a
    fraction of an LSB of one half or more, and at period 2 a limit times 2 that is not a whole number of LSBs in the type are refused; a falling limit times 2
    beyond the type is Simulink's parameter overflow (Weighted Fall Limit).
- The table of a 1-D / 2-D Lookup Table may
  be written `reshape([v1 ... vk], m, n)` with numeric literals (filled column by column, as MATLAB does).
- Delay with `DelayLengthSource` `Input port` (a uint8 / uint16 / uint32 / int8 / int16 / ufix4 length on port 2,
  an integer `DelayLengthUpperLimit` 1 to 64 that port can hold; each step's length is clamped into 0 .. the limit,
  length 0 passes the input through), for data of 8 to 32 bits with a fraction
  of 0 up to the word length. With the length from a port, `PreventDirectFeedthrough` `on` reads a length below 1
  as 1; it is answered only as recorded -- host, int8 data, an int8 length port, `DelayLengthUpperLimit` 4, a dialog initial
  condition, `DiagnosticForDelayLength` `None`; inside a feedback loop only the recorded accumulator forms.
- Gain `Multiplication` `Matrix(K*u)`: `Gain` is an m x n matrix (`[a b; c d]`) and the input a vector of n, the output
  a vector of m (row i = the sum of K(i,j) * u(j)). The parameter type is the whole matrix's best precision (internal
  rule) or explicit. With the internal-rule output the products are exact and the sum takes the product type. With an
  explicit output type every product is first rounded into the output type (by `RndMeth`, then wrapped or saturated),
  and the row is accumulated in the output type, wrapping or saturating at every addition (rounding the exact sum
  once is wrong). Answered inside the recorded range: input fixdt with 4 to 32 bits and a fraction of
  0 up to the word length (signed or unsigned); an m x n matrix with m 1 to 4 and n 2 to 4; parameter type internal
  rule or one of fixdt(1,8,0) / fixdt(1,8,5) / fixdt(1,8,6) / fixdt(1,8,7) / fixdt(1,16,8) / fixdt(1,16,12) /
  fixdt(1,16,14) / fixdt(1,16,15); output internal rule, 'Same as input' or fixdt with 6 to 32 bits and a fraction of
  0 up to the word length; any `RndMeth`, saturation on or off, host or ASIC hardware. An unsigned 32-bit output type is
  answered only with an explicit parameter type, and either products whose fraction is below the output's, or products
  that need no shift into the output and are 25 to 40 bits wide with fraction 0, or 24 to 40 bits wide with fraction 4.
  Integer products into fixdt(0,32,0): when the parameter type and the input type are both built-in integers (8, 16 or
  32 bits, fraction 0) and the products have at most 24 bits, the row is summed exactly and saturated or wrapped once,
  as Simulink does; otherwise each product is cast into the output first. Answered with the parameter types
  fixdt(1,4,0), fixdt(1,6,0), fixdt(1,8,0), fixdt(1,12,0), fixdt(1,16,0) and fixdt(0,8,0), signed 4- to 32-bit or
  unsigned 4- to 16-bit integer inputs, products of at most 40 bits, any `RndMeth`. The parameter type fixdt(1,16,0)
  with the output fixdt(0,32,4) is answered for signed 16- to 24-bit inputs with fraction 4, 1 to 3 rows by 2 or 3
  columns, Floor, saturation on, host hardware. Outside it, the individually recorded settings are still answered, and five more regions are answered over their recorded values (each of input type, parameter type, output type, `RndMeth`, saturation and shape among the values recorded crossed with another axis in that region on that hardware, engine/matgain_regions.json; a value recorded only in one-axis variants is answered only in its recorded setting): products rounded into a fixdt(0,32,f) output; products whose fraction equals the output's; an internal-rule parameter into fixdt(0,32,0) (an unsigned input gives an unsigned parameter, so a negative gain is a parameter overflow, as in Simulink); integer products of other parameter / input types into fixdt(0,32,0); and matrices of 5 or more rows or columns; any other
  width, shape or parameter type is refused, naming the field that is outside. Other matrix modes, and Product `Matrix(*)`, are refused, but for scalars: `Matrix(u*K)` with a scalar gain on a scalar and `Matrix(*)` of two scalars are answered.
- Demux `Outputs`: a number k splits the vector evenly into k outputs; a bracketed list gives the widths. For a
  single output write `1`, not `[4]`. One of the widths may be `-1`: it takes the rest (`[-1 2]` on four elements gives 2 and 2). Four elements into `3` outputs give the widths 2, 1, 1, with a warning in Simulink. A 0 width or
  fewer than one output is rejected as in Simulink; bus selection mode is not supported.
- MinMax with three or more inputs of unlike fractions is refused, but for recorded forms ([CORRECTIONS](CORRECTIONS.md), no. 4). Else: on ASIC/FPGA the exact selection, Floor-cast to the output type. On other
  hardware Simulink sometimes selects on a grid coarser than the output, or wraps an input outside the output's range;
  the same answer is given there only when every input has at
  least the output's fraction bits and a range inside the output type, and not when the first two inputs are
  unsigned and a later one is signed (Simulink then compares in an unsigned intermediate type) -- otherwise refused
  (UNSUPPORTED).
- A matrix parameter value (`[1 2; 3 4]`: more than one row and column) stands in a Gain with
  `Multiplication` `Matrix(K*u)` and in the tables only. Gain `Multiplication: Matrix(K*u)`
  is described above. A row (`[1 2 3]`) is accepted on vector signals, a column (`[1; 2; 3]`) is refused; a Gain's
  row K on a scalar input gives a vector of numel(K) elements, each K(i) times the input; `Matrix(K*u)`
  needs a vector of two or more elements at the input.
- Sqrt: Operator `sqrt` with `AlgorithmType` Exact (the default) and an explicit fixed-point output type: the exact root
  of the input's value, rounded by RndMeth (Floor, Zero, Ceiling, Nearest; Convergent and Round give the Nearest
  answer, as the root never falls exactly half way when the input has at most twice the output's fraction bits) and always saturated to the output type.
  An input fraction length above twice the output's is answered for Floor / Zero / Ceiling (the correctly rounded
  root) and refused for Nearest (Simulink's result there is not determined). A negative input
  value fails the run at that step, as Simulink's simulation fails (fxpSqrt_negativeinputnotsupported). The internal
  output rule for Exact sqrt is answered for the recorded inputs, fixed-point words of 7 to 32 bits among them, and refused for others. `Inherit: Same as input` and `signedSqrt` on fixed point are rejected as Simulink rejects them.
- Signum of an unsigned input with a fraction length or an unusual word (`ufixN_Ek`) gives `sfixN` (0 / 1); `uint8`,
  `uint16`, `uint32`, `uint64`-shaped inputs are refused (Simulink keeps built-in integers unsigned).
- Relational / Logical Operator output: `boolean` (default), or `fixdt(1,16,0)`,
  `fixdt(0,8,0)`, `fixdt(0,1,0)`, `fixdt(1,32,0)` holding 0 / 1. `Inherit: Logical (see Configuration Parameters:
  Optimization)` is refused as not supported (Simulink accepts it; its result type is not recorded).
- A numeric Constant at its library default or explicitly typed double produces binary64 values on both targets.
  Scalars and one-dimensional row or column literals feed recorded floating-point shapes. Vector element names
  follow the Inport convention below. NaN Constant values have no established cross-host sign. Matrix-valued
  double Constants and downstream blocks outside the floating-point domain receive a located refusal.
  A default Constant can also feed a two-input Relational Operator against fixed point of up to 40 bits.
- Abs with internal-rule output returns the unsigned magnitude with the input's word and fraction lengths on host
  and ASIC/FPGA. The recorded range is unsigned 1–128 or signed 2–128 bits, fraction length −128 through 256.
  Forced C accepts the widths its integer core can represent. Back propagation into a typed Outport and double output have separate recorded host configurations.
- Signals are scalars or vectors; no rows, columns or matrices, neither as an Inport nor arising in the design.
  `PortDimensions` `[n 1]` or `[1 n]` is refused: write `n`.
- A vector Inport `x` of width w: give `x[1]` .. `x[w]`; vector outputs come back as `y[1]` .. `y[w]`.
  `PortDimensions` may be left out: an Inport without it that is fed `x[1]` .. `x[w]` (w of 2 or more, no `x` itself)
  takes the width w from the data.

## Result

A reply holds these fields and no others; those from `warnings` on stand there only when they say something:

```json
{"status": "ok",
 "summary": {"outputs": {"y": {"type": "fixdt(1,8,4)", "steps": 4, "min": 0.625, "max": 6.25, "last": 6.25},
                         "flag": {"type": "boolean", "steps": 4, "ones": 2}}},
 "outputs": {...}, "compiled_types": {...}, "compiled_port_types": {...}, "parameter_quantization": {...},
 "hw": {"ProdHWDeviceType": "Intel->x86-64 (Windows64)"}, "hw_default": true, "diagnostics": {...}, "input_sha256": "..."}
```

| Key | Contents |
|---|---|
| `summary` | holds `outputs` only; per recorded block: `type`, `steps` (sample count) and the real-value range (`min`, `max`, `last`; `ones` for a boolean). A value that a double cannot hold exactly, as outputs over 53 bits can have, is never rounded: a fraction comes as exact decimal text, not as a number (`"0.1000000000000000055..."`), a whole number with all its digits (read it with integers of any length) |
| `outputs` | per recorded block: `{"type", "s", "wl", "fl", "ints"}`, `{"type": "boolean", "bool": [...]}`, or for floating point `{"type", "vals", "hex"}`. With several rates also `t`, the times of the samples, as numbers, and `period`, as text; with the request field `times` set to `exact` the times are text. A design of one rate often has neither |
| `compiled_types` | the compiled output type of every block; pure wiring (Selector, Mux) can be missing |
| `compiled_port_types` | for a block with several outputs, the types of the second and later ones, by port number |
| `parameter_quantization` | per parameter location (`design.blocks.<name>.<parameter>`), a parameter the engine does not use as written: `{"written", "type", "used", "why"}`, where `why` is "rounded to the type's precision" (Simulink warns: parameter precision loss), "rounded to the type's precision (the Biquad Filter gives no precision-loss warning)" (the DSP Biquad Filter rounds its coefficients, scale values and IC without that warning) or "saturated to the type's bound" (up to one LSB above the maximum, or with `hw.ParameterOverflowMsg` `warning` / `none`). The list is not complete: a rate limit of a Rate Limiter and a boolean value written as an expression can be missing. A list parameter is reported per element, 1-based, a scalar unindexed, a matrix as `[r,c]` (a Gain Matrix's `Gain[r,c]`, a matrix Constant's `Value[r,c]`, a 2-D Lookup Table's `Table[r,c]`); the element copies of a vector block, a Gain Matrix's products report under the user block's own parameter (`design.blocks.<gain>.Gain`); 1-D tables and breakpoints element by element, on the floating-point path too (`...BreakpointsForDimension1[2]`, a Discrete FIR's `Coefficients[2]`, a Discrete Filter's or Discrete Transfer Fcn's `Numerator[1]` / `Denominator[2]`, a Biquad Filter's `BiQuadCoeffs[j]` for one section or `BiQuadCoeffs[r,c]`, its `ScaleValues[j]` and `IC`); filter coefficients are reported against the coefficient type actually used, written or chosen by the library rule; a Discrete-Time Integrator's InitialCondition and saturation limits are reported against its state type; a Bias value against the input type |
| `hw`, `hw_default` | fixed-point answers (a floating-point answer leaves them out): the hardware used (pass it back unchanged); `hw_default: true` when none was given |
| `diagnostics` | only when asked for, see below |
| `warnings` | when something happened or a setting deserves a word: `[{"code", "block", "message"}]`, some with `first_step` and `count`. Codes: `SAMPLE_OUTSIDE_TYPE`, `INDEX_OUTSIDE`, `LIBRARY_VALUE_USED`, `NO_EFFECT`, `ROUNDED_TO_ZERO`, `COMPUTED_IN_DOUBLE`, `NOT_CONNECTED`, `LEFT_OUT` (a parameter you left out has another value in a model file, and it would change this answer) |
| `overflow` | when a value left its type: `[{"block", "first_step", "wraps" or "saturations"}]`. Beyond 50,000 steps times blocks one line instead: not checked, ask with `"diagnostics": true`. On some routes, floating-point ones among them, a line that begins with "not counted on this route". **Neither line means that nothing overflowed** |
| `export` | what fxgraph can tell of an export. `"possible": false`: a plain export is refused; `why` or `message` says why. With `"draft": true` beside it ask fxexport with `"mode": "script"`, as `next_step` says: it writes a script for the PID block. **Only the reply of fxexport holds:** if you need the Simulink model, ask it early |
| `not_used` | fields of your request that this tool does not use, such as `name` and `out`: the same request may go to both tools |
| `defaults_used` | per block, parameters you left out and the value taken for each. Nothing to do if the value is what you meant; `fxexport` writes it into the model and lists it as `assumed_defaults` |
| `port_warning` | one line of text for each output in `simulink_logs_once`: its number and name, that Simulink logs it once and, where the period is known, where to write `SampleTime` |
| `simulink_logs_once` | the outputs driven by constants alone, which Simulink logs once, at t = 0 |
| `sample_time` | when no sample time is written and the design counts by time: the 1 that was assumed |
| `source_sample_times` | for each time-based Pulse Generator: the step it runs at, taken from `Period`, `PulseWidth` and `PhaseDelay` as Simulink does |
| `slope` | at an output of an integrator, or of a PID controller, with the library's type at a period such as 0.01: real value = integer times `slope`, not integer / 2^`fl` |
| `input_sha256` | the sha256 of the request's text (UTF-8): of a request on one line, the line without its line feed; of one over several lines, the text without the blanks and line ends around it. fxexport takes every byte that it was sent |
| `full_result` | only with `"detail": "summary"`, see below |

**The saved file does not hold `overflow`:** keep what the command printed as well. With `"detail": "summary"` the answer includes `summary`, `hw` and `full_result`: a file path (relative to the
tree directory, named by the request hash, so a retry finds the same file) holding the full result, with the fields above. Use it for long
runs.

### Diagnostics (`"diagnostics": true`)

- An event is a value leaving the type of one of a block's quantisation points (output, accumulator, product,
  cast), then wrapped or saturated as the block's overflow setting says. A Free-Running Counter's designed wrap is
  not an event, and neither is a Saturation block that clips at its limits: compare its input with the limits to count those.
- `diagnostics.blocks.<b>`: `wraps`, `saturations`, `divisions_by_zero`, the first step of each (steps from 0),
  `type`, and the output range seen, `min` / `max` (real values) and `stored_min` / `stored_max`.
- `diagnostics.summary` has the totals (`total_wraps`, `total_saturations`, `blocks_wrapped`, `blocks_saturated`,
  `blocks_divided_by_zero`) and `first_event`: `[step, block, "wrap" | "saturation"]`; events at the same step are ordered
  as Simulink reports them: data flow first, then, between independent branches, the branch feeding the
  lower-numbered Outport (or Sum / block input port) first.
- Counted on the C core when the design runs there (`"engine": "auto"` or `"c"`), with the same counts, first steps
  and ranges as the Python path (`"engine": "python"`); designs the C core does not take run on the Python path under
  `auto` and are refused under `c`. Outputs are identical to a run without diagnostics. An HDL Counter's
  wrap-around is its design, not an event.
- Diagnostics name your blocks only. A block that is built from several internal operations (Bias, for example)
  reports their events as its own. A block on a vector signal is reported per element, `G[1]`, `G[2]`,
  ... (in `compiled_types`, `diagnostics` and `first_event` alike), as its outputs are.
- The counts are of what fxgraph computes, also in a branch that a Switch does not choose; Simulink may not run that branch.
- An overflow in the state update after the last output is not counted: give the inputs one step more to see it.
- Beside a Gain with `Multiplication` `Matrix(K*u)` the answer comes without counts: `{"available": false, "why": ...}`.
- No events means none on these inputs. It is not a proof for other inputs.

### Python path only

With `"engine": "auto"`, the default, fxsim chooses the path itself and falls back to Python by itself: nothing to do. Only with `"engine": "c"` a design that has
no form in the C program is refused, with status `error` and one of these:

| `code` | `where` | when |
|---|---|---|
| `UNSUPPORTED_WIDTH` | the block, or `engine` | a block, a type or a floating-point design without a form in the C program, or an intermediate wider than 126 bits |
| `UNSUPPORTED` | `engine` | a recorded design that is answered on the Python path only |
| `CORE_FAILED` | `engine` | on Apple silicon: a floating-point Product `*/` that divides 0 by 0 straight from an Inport; a Unary Minus whose floating-point input holds a NaN (`auto` and `python` answer it) |

Send the same request with `"engine": "auto"` or `"python"`. Where both paths answer, their results are identical.

## Floating-point signals (double / single)

A design whose signals include `double` or `single` (a floating-point input, a block with `OutDataTypeStr` `double` /
`single`, a Constant or Data Type Conversion at its library default, back propagation into an untyped Outport) runs on
the floating-point path in auto mode. Forced C supports the recorded single-rate fixed-input Lookup1D graphs with an inherited double result in `engine/lookup_double_c_domain.json`, and single-rate graphs of the C floating-point plan (see "Python path only"). Other floating-point shapes refuse forced C. The path handles the block
shapes Simulink was recorded on (Constant, Data Type Conversion, Gain, Sum, Product, Abs, Unary Minus, MinMax, Switch,
1-D / 2-D Lookup Table, Discrete-Time Integrator, Direct Lookup Table (n-D) with an inherited (double) table,
Outport: the input types, output rules, rounding / saturation and hardware of `engine/float_domain.json`). Other
blocks have paths of their own for recorded forms, a `DiscreteTransferFcn` in `double` for example ([NEW](NEW.md)). What none of them takes goes to the fixed-point engine, which takes floating-point signals only at the entrance ([Inputs](#inputs)).
- The floating-point path records the Outports only and computes no overflow diagnostics: with
  `"diagnostics": true` the answer says so (`"available": false`); `"outputs": "all"` and a block other than an Outport in `outputs` are refused there:
  leave them out.
- Discrete-Time Integrator on a double / single signal (Forward Euler, Backward Euler, Trapezoidal; LimitOutput on or
  off): the integration coefficient and the number of output samples through `stop_time` use the same signal period.
  An inherited root Inport supplies period 1. Finite block periods must agree, and an explicit `hw.FixedStep` must be
  that period. Decimal, exponent and rational spellings of one period are equivalent. When every block inherits or
  is constant, supply an explicit step. An unresolved automatic step returns `UNSUPPORTED_RATE` at `hw.FixedStep`.
  A stop time just below a signal hit may fall inside the native solver tolerance. Use the exact hit time when
  this boundary returns `UNSUPPORTED_RATE` at `stop_time`. On both targets, a double Constant directly driving a Forward Euler integrator with limits off and one untyped
  Outport supports periods 1, 0.5, 0.25 and 0.1. An isolated single/double Inport → integrator → Outport supports
  periods 1 and 0.1 on the host and, with Forward Euler and limits off, on ASIC/FPGA. Other recorded host compositions require Forward Euler and period 1, with limits off or with double limits on. Forced C answers floating
  integrators in single-rate designs with the same words. `gainval` must be positive
  (0, -0 or a negative value is refused `BAD_PARAM`, as Simulink rejects it); on a single signal an
  `InitialCondition` or (LimitOutput on) a limit outside the single range stops like Simulink's fxpParameterOverflow
  (`PORT_TYPE_INVALID`), one that single cannot hold exactly is listed in `parameter_quantization` (type `single`).
- Direct Lookup Table (n-D) with an inherited table (double): Element 1-D / 2-D / 3-D. The table is
  a bracketed list of numeric literals or `reshape(...)`; text MATLAB cannot evaluate (a doubled comma, reshape sizes
  without commas) is refused `BAD_PARAM`. A table entry off the type's grid is rounded; `parameter_quantization`
  shows it (`Table[j]`, in a 2-D table `Table[r,c]`).
- Input: `{"type": "double" | "single", "vals": [...]}` or `{"type": ..., "hex": [IEEE bit patterns]}`; fixed-point
  inputs as usual.
- Fixed to double accepts binary-point signed words of 2–64 bits and unsigned words of 1–64 bits with fraction
  length −256 through 256. Real World Value rounds the exact scaled integer to binary64, nearest-even. Stored
  Integer rounds the unscaled integer. Both targets support all seven rounding names and saturation settings.
  Zero-bias root declarations with a supported power-of-two slope resolve to the same binary point. Other slopes
  or biases require a different stimulus representation. Multiword inputs above 64 bits can round differently.
  In single-rate designs forced C gives the same words, for fixed-point inputs of up to 64 bits.
- Result: each floating-point Outport gives `{"type", "vals", "hex"}` -- `vals` is `null` for NaN / Inf, `hex` is the
  exact IEEE bit pattern (compare on it); `compiled_types` gives every block's type.
- Rules (from the recordings): IEEE arithmetic; with any double input the block computes in double and rounds once
  into a single output, an all-single chain rounds every step; a NaN operand propagates with its sign, a NaN that
  an operation makes is written `fff8000000000000` (`double`) or `ffc00000` (`single`) if the request itself holds no NaN
  (in Simulink its sign is the processor's), a NaN Constant has no established sign across hosts (compare it as NaN), negation leaves a NaN unchanged; float -> fixed point rounds the exact
  value by `RndMeth` (`Simplest` toward zero), saturates or wraps, NaN gives 0, +-Inf the type's limit with saturation
  on and 0 with it off. NaN results of Sum, Product, Gain and Unary Minus are answered
  (compare them as NaN, not by their bits, when checking on another platform). A signalling
  NaN operand (quiet bit clear) is answered only where recorded (double Unary Minus quietens it; Gain, a two-input
  Sum adding it, a Product multiplying it or dividing by a nonzero number) and refused elsewhere.
- Sum of one or two fixed-point inputs and a double Constant with the internal-rule accumulator, straight into an untyped
  Outport: the operands are added as doubles, the first one with a plus sign first, and the sum is converted once into a written
  output type or a fixed-point first input's (types of 4 to 32 bits, fraction length -1 to word length + 1; `Simplest`
  toward zero), or stays double with the internal-rule output; host and ASIC / FPGA.
- Lookup Table with fixed-point inputs straight into untyped Outports (1-D / 2-D): the output compiles to double and the
  table is interpolated in double (Linear point-slope, Flat, Nearest), host and ASIC / FPGA.
- Lookup Table on floating-point signals (1-D / 2-D): Linear point-slope `(y1 - y0) * f + y0`, Flat; dimension 1 first; single rounds every operation; Linear extrapolation only
  when input, table and output are all floating point (otherwise refused as Simulink rejects it, `PORT_TYPE_INVALID`);
  `Nearest` takes the upper table value unless `u - bp[i] < bp[i+1] - u` (a tie and a NaN go up) and does not
  extrapolate; Linear point-slope into a fixed-point output is answered only with `IntermediateResultsDataTypeStr`
  at its default `Inherit: Same as output`, for 1-D and 2-D tables (2 to 9 breakpoints per
  dimension), double or single inputs, a double, `fixdt(1,16,2)` or `fixdt(1,16,8)` table (a fixed-point table value
  is stored to the nearest step, a tie rounded up), an output `fixdt(1,16,2..12)`, `fixdt(0,8,4)`, `fixdt(0,12,4)` or
  `fixdt(1,32,20)`, any `RndMeth`, Clip, `UseLastTableValue` on or off, host hardware, and on ASIC / FPGA with
  `Floor`, `Nearest` or `Simplest` and an output of 8, 16 or 32 bits: each interpolation
  casts `y0` into the output type and `(y1 - y0) * f` (computed in double for a double table, in the input's type for a
  fixed-point one, the operands converted to that type first) into it as well, then adds in the output type (saturating
  or wrapping; `Simplest` casts a double table value toward zero and a fixed-point one down); when the table's type is the
  output type the product is only rounded, not range-limited, before the sum; a later dimension interpolates the earlier
  results as values of the output type, also when `UseLastTableValue` took a table value directly; with saturation off
  the stages wrap in the output's container word (8 / 16 / 32 bits) and only the result wraps into its own word
  length (so a `fixdt(0,12,4)` output carries a 16-bit value between dimensions). Other types are refused.
- A 1-D Lookup Table with `OutDataTypeStr` `Inherit: Inherit via back propagation` whose destinations are only
  untyped Outports or Data Type Conversions with an explicit `fixdt` compiles to double, as in Simulink (neither
  passes a type back): the table is stored in its own type (a tie rounded up; `Inherit: Same as output` keeps it
  double), the breakpoints in the input's type, then the double rule above. Answered on host hardware for fixed-point
  inputs of 8 to 18 bits, tables of 10 to 32 bits (or double), Flat / Nearest / Linear point-slope, Clip (Linear
  extrapolation with a fixed-point input or table is rejected as Simulink rejects it), `UseLastTableValue` off or on; a
  Data Type Conversion after it only into `fixdt(1,24,12)` or `fixdt(1,16,14)` with `Floor`, saturation off, or into
  `fixdt(0,16,8)` / `fixdt(1,32,16)` with `Floor`, `Nearest` or `Zero`, saturation off or on.
- A Sum whose operands mix a double (for example a Constant at its library default) with
  fixed-point operands of 6 to 32 bits compiles to double and computes in double, each fixed-point operand entering
  as its exact value (host and ASIC/FPGA). A Delay with such operands is refused, and so are Product, MinMax
  and nearly every Switch: give the Constant a written type.
- Fixed-point 1-D Lookup Table, Linear point-slope, `IntermediateResultsDataTypeStr` `Inherit: Inherit via internal
  rule`, `InternalRulePriority` `Speed` on host hardware: with a signed 16-bit table of fraction 10 to 14, or a signed
  32-bit table of fraction 0 with `UseLastTableValue` off, the intermediate type is signed 32 bits with the table's
  fraction (one bit less for the 32-bit table), for inputs of 8 to 16 bits, the outputs `Inherit: Same as first
  input`, `fixdt(1,16,8)` or `fixdt(1,20,14)`, `Floor` / `Nearest` / `Zero` / `Simplest`, saturation off, inherited
  breakpoint and fraction types; other Speed tables only for the recorded tuples with `Simplest` or `Floor`.


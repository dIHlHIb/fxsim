# Block reference (generated)

**This version answers designs whose signals are real scalars or plain vectors, with integer, binary-point, Boolean, `double` or `single` types; with one sample rate, or several in the shapes that were compared; and enabled, triggered or resettable parts in a few shapes.** No matrices, no complex signals, no MATLAB Function block, no scripts. See [what is new](NEW.md) and [what is refused](REFUSED.md); the reply to your own request is what holds.

For the block types in this registry (`"type"` in design JSON):

- **parameters**: the names accepted in design JSON (Simulink dialog parameter names). A few more are
  accepted that the tables do not repeat, such as `SampleTime` at a Constant and `OutDataTypeStr` and `Port` at an Inport. Any other name is
  refused, as a rule with `BAD_PARAM`, one that differs only in capitals with `UNSUPPORTED` and the right spelling.
- **defaults**: the value a JSON design gets when it leaves the parameter out -- the default of a block
  freshly taken from the Simulink R2026b library.
- **required**: as a rule no default; without it a design is as a rule refused, mostly with `MISSING_FIELD`; for `h` of
  the FIR rate blocks and `Table` of the 1-D and 2-D lookup tables with `UNSUPPORTED`, naming the library's own value, which is not taken.
- **must write**: the library default exists but is not supported; leaving it out gives `UNSUPPORTED`
  (write a supported value).
- **values**: the registry’s accepted values. Specialised forms such as a port-sourced lookup table also depend on the wiring and types described in [GRAPH.md](GRAPH.md).
- A blank default means the parameter has no single library value in the registry (typically an output
  type whose rule depends on the inputs); the result's `compiled_types` shows the type that was used.

With one rate the sample time is written on the Inports (`SampleTime`, the same on all); every other block runs at it, but for sources, which write their own. Several rates come from blocks that change the rate, or from Inports with different sample times. The counters are sources with a sample time of their own (`tsamp`, at the HDL Counter `CountSampTime`): leave it out, or write the design's one sample time. A design without an Inport needs `nsteps` in the request. Some block types and specialised configurations are handled during lowering; see [graph shapes](GRAPH.md). Types: `fixdt(s,w,f)`, `int8` .. `uint32`,
`boolean`, and the `Inherit: ...` strings a parameter offers in Simulink.

**Also answered, not in the tables below:** `DiscreteFilter`, `DiscreteTransferFcn`, `BiquadFilter`, `Mux` (`Inputs`), `Demux` (`Outputs`),
`Selector` (`Indices`, `InputPortWidth`, `IndexMode`), `Goto` / `From` (`GotoTag`) and `Terminator`. The list of accepted types in an
`UNKNOWN_BLOCK_TYPE` message does not name them.

**Sample times are in seconds**, as in Simulink, not in ticks: 1 ms is `0.001`.

## What is open

Which settings are answered and which are refused: [REFUSED.md](REFUSED.md), block by block.

## Abs

Simulink library: `simulink/Math Operations/Abs`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` |  |  |
| `RndMeth` |  |  |
| `SaturateOnIntegerOverflow` | `off` | left out in a model file: `on` |

## Bias

Simulink library: `simulink/Math Operations/Bias`.

| parameter | default | note |
|---|---|---|
| `Bias` | `0.0` |  |
| `SaturateOnIntegerOverflow` | `off` | left out in a model file: `on` |

## BitClear

Simulink library: `simulink/Logic and Bit Operations/Bit Clear`.

| parameter | default | note |
|---|---|---|
| `iBit` |  | required |

## BitConcat

Simulink library: `hdlsllib/Logic and Bit Operations/Bit Concat`.

| parameter | default | note |
|---|---|---|
| `numInputs` | `2` |  |

## BitRotate

Simulink library: `hdlsllib/Logic and Bit Operations/Bit Rotate`.

| parameter | default | note |
|---|---|---|
| `N` |  | required |
| `mode` |  | required |

## BitSet

Simulink library: `simulink/Logic and Bit Operations/Bit Set`.

| parameter | default | note |
|---|---|---|
| `iBit` |  | required |

## BitShift

Simulink library: `hdlsllib/Logic and Bit Operations/Bit Shift`.

| parameter | default | note |
|---|---|---|
| `N` | `0` |  |
| `mode` | `Shift Left Logical` |  |

## BitSlice

Simulink library: `hdlsllib/Logic and Bit Operations/Bit Slice`.

| parameter | default | note |
|---|---|---|
| `lidx` | `7` |  |
| `ridx` | `0` |  |

## BitwiseOperator

Simulink library: `simulink/Logic and Bit Operations/Bitwise Operator`.

| parameter | default | note |
|---|---|---|
| `BitMask` | `bin2dec('11011001')` |  |
| `BitMaskRealWorld` | `Stored Integer` |  |
| `NumInputPorts` | `1` |  |
| `UseBitMask` | `on` |  |
| `logicop` | `AND` |  |

## CompareToConstant

Simulink library: `simulink/Logic and Bit Operations/Compare To Constant`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` | `boolean` |  |
| `const` | `3.0` |  |
| `relop` | `<=` |  |

## CompareToZero

Simulink library: `simulink/Logic and Bit Operations/Compare To Zero`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` | `boolean` |  |
| `relop` | `<=` |  |

## Concatenate

Simulink library: `simulink/Commonly Used Blocks/Vector Concatenate`.

| parameter | default | note |
|---|---|---|
| `ConcatenateDimension` | `1` |  |
| `Mode` | `Vector` | `Vector` only |
| `NumInputs` | `2` | 2 .. 4 |

## Constant

Simulink library: `simulink/Sources/Constant`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` | `Inherit: Inherit from 'Constant value'` |  |
| `Value` | `1` |  |
| `VectorParams1D` |  | values: `on` |

## CounterFreeRunning

Simulink library: `simulink/Sources/Counter Free-Running`.

| parameter | default | note |
|---|---|---|
| `NumBits` | `16` |  |
| `tsamp` |  | the one sample time of the design, also a fraction |

## CounterLimited

Simulink library: `simulink/Sources/Counter Limited`.

| parameter | default | note |
|---|---|---|
| `tsamp` |  | the one sample time of the design, also a fraction |
| `uplimit` | `7` |  |

## DataTypeConversion

Simulink library: `simulink/Signal Attributes/Data Type Conversion`.

| parameter | default | note |
|---|---|---|
| `ConvertRealWorld` | `Real World Value (RWV)` |  |
| `OutDataTypeStr` | `Inherit: Inherit via back propagation` |  |
| `RndMeth` | `Floor` | left out in a model file: `Zero` |
| `SaturateOnIntegerOverflow` | `off` | left out in a model file: `on` |

## DataTypeDuplicate

Simulink library: `simulink/Signal Attributes/Data Type Duplicate`.

| parameter | default | note |
|---|---|---|
| `NumInputPorts` | `2` |  |

## DeadZone

Simulink library: `simulink/Discontinuities/Dead Zone`.

| parameter | default | note |
|---|---|---|
| `LowerValue` | `-0.5` |  |
| `SaturateOnIntegerOverflow` | `on` |  |
| `UpperValue` | `0.5` |  |

Simulink `simulink/Discontinuities/Dead Zone`. Answered for one fixed-point or integer scalar input of 4 to 48 bits with fraction length -2 .. word length - 1; output type = input type. Start (`LowerValue`) and End (`UpperValue`) are rounded to nearest (ties up) into the input type; up to one LSB above the maximum they saturate (with a quantisation note), beyond that -- or one LSB or more below the minimum -- Simulink stops with `fxpParameterOverflow` and the engine refuses with `PORT_TYPE_INVALID` at that parameter. Output: 0 where Start <= u <= End, u - End above, u - Start below; that difference saturates (`SaturateOnIntegerOverflow` `on`, the default) or wraps (`off`) into the input type -- it leaves the type when Start > 0 or End < 0 (e.g. unsigned u below a positive Start). Refused: Start above End (after rounding; not recorded), other fixed-point types, vectors, boolean inputs. A `double` or `single` signal is answered in some designs. Evidence: Simulink R2026b recordings of 50 + 48 designs (single, after a Gain, before a Sum; periods 1 and 2; host and ASIC/FPGA).

## DecrementRealWorld

Simulink library: `simulink/Additional Math & Discrete/Additional Math: Increment - Decrement/Decrement Real World`.

| parameter | default | note |
|---|---|---|

## DecrementStoredInteger

Simulink library: `simulink/Additional Math & Discrete/Additional Math: Increment - Decrement/Decrement Stored Integer`.

| parameter | default | note |
|---|---|---|

## Delay

Simulink library: `simulink/Discrete/Delay`.

| parameter | default | note |
|---|---|---|
| `DelayLength` | `2` |  |
| `DelayLengthSource` |  | values: `Dialog` / `Input port` (see [GRAPH.md](GRAPH.md)) |
| `ExternalReset` |  | values: `None` / `Rising` / `Falling` / `Either` / `Level` / `Level hold`, outside most feedback loops, up to 32 bits, one such port at a block |
| `InitialCondition` | `0` |  |
| `InitialConditionSource` |  | values: `Dialog` / `Input port` |
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `PreventDirectFeedthrough` |  | values: `off` / `on` (see [GRAPH.md](GRAPH.md)) |
| `ShowEnablePort` |  | values: `off` / `on`, outside most feedback loops, up to 32 bits, one such port at a block |

## DetectChange

Simulink library: `simulink/Logic and Bit Operations/Detect Change`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectDecrease

Simulink library: `simulink/Logic and Bit Operations/Detect Decrease`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectFallNegative

Simulink library: `simulink/Logic and Bit Operations/Detect Fall Negative`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectFallNonpositive

Simulink library: `simulink/Logic and Bit Operations/Detect Fall Nonpositive`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectIncrease

Simulink library: `simulink/Logic and Bit Operations/Detect Increase`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectRiseNonnegative

Simulink library: `simulink/Logic and Bit Operations/Detect Rise Nonnegative`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DetectRisePositive

Simulink library: `simulink/Logic and Bit Operations/Detect Rise Positive`.

| parameter | default | note |
|---|---|---|
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `boolean` |  |
| `vinit` | `0` |  |

## DirectLookupND

Simulink library: `simulink/Lookup Tables/Direct Lookup Table (n-D)`.

| parameter | default | note |
|---|---|---|
| `DiagnosticForOutOfRangeInput` | `Warning` |  |
| `InputsSelectThisObjectFromTable` | `Element` |  |
| `NumberOfTableDimensions` | `2` |  |
| `RemoveProtectionInput` | `off` |  |
| `Table` | `[4 5 6;16 19 20;10 18 23]` |  |
| `TableDataTypeStr` | `Inherit: Inherit from 'Table data'` | the default gives a `double` output; behind a decimal input write a type |

## DiscreteFir

Simulink library: `simulink/Discrete/Discrete FIR Filter`.

| parameter | default | note |
|---|---|---|
| `AccumDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `CoefDataTypeStr` | `Inherit: Same word length as input` |  |
| `CoefSource` |  | values: `Dialog parameters` / `Input port` (one scalar coefficient, `fixdt(1,16,14)` data, host only) |
| `Coefficients` | `[0.5 0.5]` |  |
| `ExternalReset` |  | values: `None` |
| `FilterStructure` | `Direct form` | values: `Direct form` / `Direct form transposed`; `Lattice MA` in one narrow form |
| `InitialStates` | `0` |  |
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `OutDataTypeStr` | `Inherit: Same as input` |  |
| `ProductDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
| `ShowEnablePort` |  | values: `off` |
| `StateDataTypeStr` | `Inherit: Same as accumulator` |  |
| `TapSumDataTypeStr` | `Inherit: Inherit via internal rule` |  |

## DiscreteIntegrator

Simulink library: `simulink/Discrete/Discrete-Time Integrator`.

| parameter | default | note |
|---|---|---|
| `ExternalReset` | `none` | values: `none` / `rising` / `falling` / `either` / `level` / `sampled level`, outside most feedback loops, up to 32 bits, one such port at a block |
| `IgnoreLimit` |  | values: `off` |
| `InitialCondition` | `0` |  |
| `InitialConditionSetting` |  | values: `Auto`; `Output` in a few forms |
| `InitialConditionSource` | `internal` | values: `internal` / `external` (a signal of the output's type) |
| `IntegratorMethod` | `Integration: Forward Euler` | values: `Integration: ` or `Accumulation: ` with `Forward Euler` / `Backward Euler` / `Trapezoidal` |
| `LimitOutput` | `off` |  |
| `LowerSaturationLimit` | `-inf` |  |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` | with this default a fixed-point vector is mostly refused where `gainval` times the sample time is no power of two, in every method: write the type |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
| `ShowSaturationPort` |  | values: `off` |
| `ShowStatePort` |  | values: `off` |
| `UpperSaturationLimit` | `inf` |  |
| `gainval` | `1.0` | with a written output type: times the sample time from 1/10000 to 256; in a feedback loop a power of two, other gains in a few forms |

## ExtractBits

Simulink library: `simulink/Logic and Bit Operations/Extract Bits`.

| parameter | default | note |
|---|---|---|
| `bitIdxRange` | `[0 7]` |  |
| `bitsToExtract` | `Upper half` | values: `Upper half` / `Lower half` / `Range starting with most significant bit` / `Range ending with least significant bit` / `Range of bits` |
| `numBits` | `8` |  |
| `outScalingMode` | `Preserve fixed-point scaling` |  |

## Gain

Simulink library: `simulink/Math Operations/Gain`.

| parameter | default | note |
|---|---|---|
| `Gain` | `1` |  |
| `Multiplication` |  | values: `Element-wise(K.*u)` / `Matrix(K*u)` with a matrix of up to 4 x 4; `Matrix(u*K)` for a scalar gain on a scalar |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `ParamDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## HDLCounter

Simulink library: `hdlsllib/Sources/HDL Counter`.

| parameter | default | note |
|---|---|---|
| `CountDataType` | `Unsigned` |  |
| `CountDirPort` | `off` | values: `off` / `on`; one such port at a block, or none |
| `CountEnbPort` | `off` | values: `off` / `on`; one such port at a block, or none |
| `CountFracLen` | `0` |  |
| `CountFrom` | `0` |  |
| `CountFromType` | `Initial value` |  |
| `CountHitOutputPort` | `off` |  |
| `CountInit` | `0` |  |
| `CountLoadPort` | `off` | values: `off` / `on`; one such port at a block, or none |
| `CountMax` | `25` |  |
| `CountResetPort` | `off` | values: `off` / `on`; one such port at a block, or none |
| `CountSampTime` | `1` | 1, 2 or 4 |
| `CountStep` | `1` |  |
| `CountType` | `Count limited` |  |
| `CountWordLen` | `8` |  |

## IncrementRealWorld

Simulink library: `simulink/Additional Math & Discrete/Additional Math: Increment - Decrement/Increment Real World`.

| parameter | default | note |
|---|---|---|

## IncrementStoredInteger

Simulink library: `simulink/Additional Math & Discrete/Additional Math: Increment - Decrement/Increment Stored Integer`.

| parameter | default | note |
|---|---|---|

## Inport

Simulink library: `simulink/Sources/In1`.

| parameter | default | note |
|---|---|---|
| `SampleTime` |  |  |
| `UseBusObject` |  | leave it out |

## LogicalOperator

Simulink library: `simulink/Logic and Bit Operations/Logical Operator`.

| parameter | default | note |
|---|---|---|
| `AllPortsSameDT` |  | values: `off` / `on` |
| `Inputs` | `2` |  |
| `Operator` | `AND` |  |
| `OutDataTypeStr` |  |  |

## Lookup1D

Simulink library: `simulink/Lookup Tables/1-D Lookup Table`.

| parameter | default | note |
|---|---|---|
| `ApplyAccurateEfficientRounding` |  | values: `off` |
| `ApplyFullPrecisionForLinearInterpolation` |  | values: `off` |
| `BreakpointsForDimension1` |  |  |
| `BreakpointsForDimension1DataTypeStr` | `Inherit: Same as corresponding input` |  |
| `BreakpointsForDimension1FirstPoint` | `1` | with `Even spacing` |
| `BreakpointsForDimension1Source` |  | values: `Dialog` |
| `BreakpointsForDimension1Spacing` | `1` | with `Even spacing` |
| `BreakpointsForDimension2Source` |  |  |
| `BreakpointsForDimension3Source` |  |  |
| `BreakpointsSpecification` | `Explicit values` | values: `Explicit values` / `Even spacing` |
| `DataSpecification` |  | values: `Table and breakpoints` |
| `DiagnosticForOutOfRangeInput` |  | values: `None` |
| `ExtrapMethod` | `Linear` | write `Clip`; the default is refused |
| `FractionDataTypeStr` | `Inherit: Inherit via internal rule` | leave it out |
| `InputSameDT` |  | values: `on` |
| `IntermediateResultsDataTypeStr` | `Inherit: Same as output` |  |
| `InternalRulePriority` | `Speed` | values: `Speed` / `Precision` (up to 32 bits, a 2-D table up to 24); a model file that leaves it out means `Precision` |
| `InterpMethod` | `Linear point-slope` | values: `Linear point-slope` / `Flat` / `Nearest` |
| `LookupTableObject` |  | values: `` |
| `NumberOfTableDimensions` |  | values: `1` |
| `OutDataTypeStr` | `Inherit: Same as first input` |  |
| `RemoveProtectionInput` |  | values: `off` |
| `RndMeth` | `Simplest` | left out in a model file: `Floor` |
| `SaturateOnIntegerOverflow` | `off` |  |
| `SupportTunableSize` |  | values: `off` |
| `SupportTunableTableSize` |  | values: `off` |
| `Table` |  | required; up to 1,024 entries |
| `TableDataTypeStr` | `Inherit: Same as output` |  |
| `TableSource` |  | values: `Dialog` |
| `UseLastTableValue` |  | values: `off` / `on` |
| `UseOneInputPortForAllInputData` |  | values: `off` |

## Lookup2D

Simulink library: `simulink/Lookup Tables/2-D Lookup Table`.

| parameter | default | note |
|---|---|---|
| `ApplyAccurateEfficientRounding` |  | values: `off` |
| `ApplyFullPrecisionForLinearInterpolation` |  | values: `off` |
| `BreakpointsForDimension1` |  |  |
| `BreakpointsForDimension1DataTypeStr` | `Inherit: Same as corresponding input` |  |
| `BreakpointsForDimension1FirstPoint` | `1` | leave it out |
| `BreakpointsForDimension1Source` |  | values: `Dialog` |
| `BreakpointsForDimension1Spacing` | `1` | leave it out |
| `BreakpointsForDimension2` |  |  |
| `BreakpointsForDimension2DataTypeStr` | `Inherit: Same as corresponding input` |  |
| `BreakpointsForDimension2FirstPoint` | `1` |  |
| `BreakpointsForDimension2Source` |  | values: `Dialog` |
| `BreakpointsForDimension2Spacing` | `1` |  |
| `BreakpointsForDimension3Source` |  |  |
| `BreakpointsSpecification` | `Explicit values` | `Explicit values` only |
| `DataSpecification` |  | values: `Table and breakpoints` |
| `DiagnosticForOutOfRangeInput` |  | values: `None` |
| `ExtrapMethod` | `Linear` | write `Clip`; the default is refused |
| `FractionDataTypeStr` | `Inherit: Inherit via internal rule` | leave it out, or `fixdt(0,16,15)`; for more than 16 entries on x86-64 write the latter |
| `InputSameDT` |  | values: `off` |
| `IntermediateResultsDataTypeStr` | `Inherit: Same as output` |  |
| `InternalRulePriority` | `Speed` | values: `Speed` / `Precision` (up to 32 bits, a 2-D table up to 24); a model file that leaves it out means `Precision` |
| `InterpMethod` | `Linear point-slope` | values: `Linear point-slope` / `Flat` / `Nearest` |
| `LookupTableObject` |  | values: `` |
| `NumberOfTableDimensions` |  | values: `2` |
| `OutDataTypeStr` | `Inherit: Same as first input` |  |
| `RemoveProtectionInput` |  | values: `off` |
| `RndMeth` | `Simplest` | left out in a model file: `Floor` |
| `SaturateOnIntegerOverflow` | `off` |  |
| `SupportTunableSize` |  | values: `off` |
| `SupportTunableTableSize` |  | values: `off` |
| `Table` |  | required; up to 1,024 entries, above 16 on words of up to 24 bits, on wider ones in part |
| `TableDataTypeStr` | `Inherit: Same as output` |  |
| `TableSource` |  | values: `Dialog` |
| `UseLastTableValue` | `off` | values: `off` / `on` |
| `UseOneInputPortForAllInputData` |  | values: `off` |

## ManualSwitch

Simulink library: `simulink/Signal Routing/Manual Switch`.

| parameter | default | note |
|---|---|---|
| `sw` |  | required |

## Math

Simulink library: `simulink/Math Operations/Math Function`.

| parameter | default | note |
|---|---|---|
| `Operator` | `exp` | values: `square` / `magnitude^2` / `reciprocal`; on a scalar also `conj`, `transpose` and, for `fixdt(1,16,8)`, `hermitian`; the default is refused |
| `OutDataTypeStr` | `Inherit: Same as first input` | with `Inherit: Inherit via internal rule` a recursive filter directly behind `square`, `magnitude^2` or `reciprocal` is refused: write the type |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `on` |  |

## MinMax

Simulink library: `simulink/Math Operations/MinMax`.

| parameter | default | note |
|---|---|---|
| `CollapseMode` |  | values: `All dimensions` |
| `Function` | `min` |  |
| `InputSameDT` |  | values: `off` |
| `Inputs` | `1` |  |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## MultiportSwitch

Simulink library: `simulink/Signal Routing/Multiport Switch`.

| parameter | default | note |
|---|---|---|
| `AllowDiffInputSizes` |  | values: `off` |
| `DataPortForDefault` | `Last data port` |  |
| `DataPortIndices` |  | leave it out |
| `DataPortOrder` | `One-based contiguous` | values: `One-based contiguous` / `Zero-based contiguous` |
| `DiagnosticForDefault` | `Error` |  |
| `InputSameDT` |  | values: `off` / `on` |
| `Inputs` | `3` |  |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` | left out in a model file: `on` |

## Outport

Simulink library: `simulink/Sinks/Out1`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` |  |  |
| `UseBusObject` |  | leave it out |

## Product

Simulink library: `simulink/Math Operations/Product`.

| parameter | default | note |
|---|---|---|
| `CollapseMode` |  | values: `All dimensions` |
| `InputSameDT` |  | values: `off` / `on` |
| `Inputs` | `2` |  |
| `Multiplication` |  | values: `Element-wise(.*)`; `Matrix(*)` for two scalars |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## RateLimiter

Simulink library: `simulink/Discontinuities/Rate Limiter`.

| parameter | default | note |
|---|---|---|
| `FallingSlewLimit` | `-1` |  |
| `InitialCondition` | `0` |  |
| `RisingSlewLimit` | `1` |  |
| `SampleTimeMode` | `inherited` |  |

Simulink `simulink/Discontinuities/Rate Limiter`. Answered for one fixed-point or integer scalar input of 4 to 48 bits with fraction length -2 .. word length - 1, `SampleTimeMode` `inherited`, in a single-rate design at sample period 1 or 2, at others in the forms of [NEW.md](NEW.md) (also inside feedback loops); output type = input type. With T the period, R = `RisingSlewLimit` x T is rounded to nearest (ties up) into the input type (Simulink's Weighted Rise Limit: its overflow is `fxpParameterOverflow`, refused as `PORT_TYPE_INVALID`), F = `FallingSlewLimit` x T is not held in the input type (-1 runs with an unsigned input), the initial condition is rounded into the input type. Each step: d = u - y_prev (y_prev = initial condition at the first step); y = y_prev + R if d > R, y_prev + F if d < F, else u (never overflows). Refused: a negative rising or positive falling limit, a falling limit whose magnitude x T exceeds the input type's maximum by more than one LSB or has a fraction of an LSB of one half or more (below one half it rounds to the whole LSBs, recorded at -0.25 LSB), at period 2 any limit x T that is not a whole number of LSBs within the type, multirate designs, other types, vectors. Evidence: Simulink R2026b recordings of 50 + 16 designs (incl. 9 Unit Delay loops and 7 at period 2).

## RelationalOperator

Simulink library: `simulink/Logic and Bit Operations/Relational Operator`.

| parameter | default | note |
|---|---|---|
| `InputSameDT` |  | leave it out |
| `Operator` | `<=` | left out in a model file: `>=` |
| `OutDataTypeStr` |  |  |
| `RndMeth` |  |  |

## Reshape

Simulink library: `simulink/Math Operations/Reshape`.

| parameter | default | note |
|---|---|---|
| `OutputDimensionality` | `1-D array` | `1-D array` only |
| `OutputDimensions` | `[1,1]` | leave it out |

## Saturation

Simulink library: `simulink/Discontinuities/Saturation`.

| parameter | default | note |
|---|---|---|
| `LowerLimit` | `-0.5` |  |
| `OutDataTypeStr` |  |  |
| `RndMeth` | `Floor` |  |
| `UpperLimit` | `0.5` |  |

The input is first converted to the output type (`OutDataTypeStr`, rounded by `RndMeth`), then limited to `[LowerLimit, UpperLimit]` in that type: a value just above the upper limit can round down to it before the comparison, so size the limits and the output type together. A value beyond the output type's range is limited, never wrapped. Both limits must fit the output type (`UpperLimit` 10 in `fixdt(1,8,4)` is refused: Simulink stops with fxpParameterOverflow). There is no `SaturateOnIntegerOverflow` parameter (writing it is `BAD_PARAM`): the block always limits.

## ShiftArithmetic

Simulink library: `simulink/Logic and Bit Operations/Shift Arithmetic`.

| parameter | default | note |
|---|---|---|
| `BinPtShiftNumber` | `0` |  |
| `BitShiftDirection` | `Bidirectional` |  |
| `BitShiftNumber` | `8` | with `Bidirectional` a positive number shifts right, a negative one left: 2 divides by 4, -2 multiplies by 4; with `Left` or `Right` it counts the places. Left out in a model file: `0` |
| `BitShiftNumberSource` |  | values: `Dialog` / `Input port` |

## SignalSpecification

Simulink library: `simulink/Signal Attributes/Signal Specification`.

| parameter | default | note |
|---|---|---|
| `Dimensions` | `-1` |  |
| `OutDataTypeStr` | `Inherit: auto` |  |

## Signum

Simulink library: `simulink/Math Operations/Sign`.

| parameter | default | note |
|---|---|---|

## Sqrt

Simulink library: `simulink/Math Operations/Sqrt`.

| parameter | default | note |
|---|---|---|
| `AlgorithmType` |  |  |
| `IntermediateResultsDataTypeStr` |  | leave it out |
| `Iterations` |  |  |
| `Operator` | `sqrt` | `rSqrt` is refused |
| `OutDataTypeStr` | `Inherit: Same as first input` | write a fixed-point type; the default is refused |
| `OutputSignalType` |  | leave it out |
| `RndMeth` | `Floor` | refused: `Simplest` |
| `SaturateOnIntegerOverflow` | `on` |  |
| `SqrtAlgorithmType` |  | leave it out |


## Sum

Simulink library: `simulink/Math Operations/Add` or `simulink/Math Operations/Sum`.

| parameter | default | note |
|---|---|---|
| `AccumDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `CollapseMode` |  | values: `All dimensions` |
| `InputSameDT` |  | values: `off` |
| `Inputs` | `++` |  |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` | in a loop of vectors: see [Feedback loops](GRAPH.md#feedback-loops) |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## Switch

Simulink library: `simulink/Signal Routing/Switch`.

| parameter | default | note |
|---|---|---|
| `AllowDiffInputSizes` |  | values: `off` |
| `Criteria` | `u2 > Threshold` | left out in a model file: `u2 >= Threshold` |
| `InputSameDT` |  | values: `off` / `on` |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` | left out in a model file: `on` |
| `Threshold` | `0` |  |

## UnaryMinus

Simulink library: `simulink/Math Operations/Unary Minus`.

| parameter | default | note |
|---|---|---|
| `SaturateOnIntegerOverflow` | `off` |  |

## UnitDelay

Simulink library: `simulink/Discrete/Unit Delay`.

| parameter | default | note |
|---|---|---|
| `InitialCondition` | `0` |  |
| `InputProcessing` |  | values: `Elements as channels (sample based)` |

## WrapToZero

Simulink library: `sl_discontinuities/Wrap To Zero`.

| parameter | default | note |
|---|---|---|
| `Threshold` | `255` |  |

Simulink `simulink/Discontinuities/Wrap To Zero` (a masked subsystem). Answered for one fixed-point or integer scalar input of 4 to 48 bits with fraction length -2 .. word length - 1; output type = input type. `Threshold` (library default 255) is rounded to nearest (ties up) into the input type, with the same overflow rule as Dead Zone. Output: 0 where u > Threshold, else u. Refused: other types, vectors. Evidence: Simulink R2026b recordings of 50 + 12 designs (thresholds inside the type, at its maximum, on half LSBs).

## Blocks without a table of their own

Answered in this version, in the forms that were compared ([what is refused](REFUSED.md)). Each line: the block's settings with Simulink's own library value. A setting left out has this value.

**BiquadFilter:** `BiQuadCoeffs` `[1 0.3 0.4 1 0.1 0.2]`, `CoeffSource` `Specify via dialog`, `FilterObject` `BQF`, `FilterSource` `Dialog parameters`, `IC` `0`, `ICden` `0`, `ICnum` `0`, `IIRFiltStruct` `Direct form II transposed`, `InputProcessing` `Columns as channels (frame based)`, `ScaleValueMode` `Specify via input port (g)`, `ScaleValues` `1`, `a0Flag` `Warning`, `accumFracLength` `30`, `accumMode` `Same as product output`, `accumWordLength` `32`, `allowOverrides` `on`, `denAccumFracLength` `30`, `denProdOutputFracLength` `30`, `firstCoeffFracLength` `15`, `firstCoeffMode` `Same word length as input`, `firstCoeffWordLength` `16`, `memoryFracLength` `15`, `memoryMode` `Same as accumulator`, `memoryWordLength` `16`, `multiplicandFracLength` `30`, `multiplicandMode` `Same as output`, `multiplicandWordLength` `32`, `optimizeScaleValues` `on`, `outputFracLength` `15`, `outputMode` `Same as accumulator`, `outputWordLength` `16`, `overflowMode` `off`, `prodOutputFracLength` `30`, `prodOutputMode` `Same as input`, `prodOutputWordLength` `32`, `roundingMode` `Floor`, `scaleValueFracLength` `14`, `secondCoeffFracLength` `15`, `secondCoeffMode` `Same as numerator`, `secondCoeffWordLength` `16`, `secondMemoryFracLength` `15`, `stageInputFracLength` `15`, `stageInputMode` `Same as input`, `stageInputWordLength` `16`, `stageOutputFracLength` `15`, `stageOutputMode` `Same as section input`, `stageOutputWordLength` `16`.

**BitReduce:** `mode` `AND`.

**Demux:** `DisplayOption` `bar`, `Outputs` `2`.

**DiscreteFilter:** `DenAccumDataTypeStr` `Inherit: Inherit via internal rule`, `DenCoefDataTypeStr` `Inherit: Inherit via internal rule`, `DenProductDataTypeStr` `Inherit: Inherit via internal rule`, `Denominator` `[1 0.5]`, `DenominatorSource` `Dialog`, `ExternalReset` `None`, `FilterStructure` `Direct form II`, `InitialDenominatorStates` `0`, `InitialStates` `0`, `InitialStatesSource` `Dialog`, `InputProcessing` `Elements as channels (sample based)`, `MultiplicandDataTypeStr` `Inherit: Same as input`, `NumAccumDataTypeStr` `Inherit: Inherit via internal rule`, `NumCoefDataTypeStr` `Inherit: Inherit via internal rule`, `NumProductDataTypeStr` `Inherit: Inherit via internal rule`, `Numerator` `[1]`, `NumeratorSource` `Dialog`, `OutDataTypeStr` `Inherit: Inherit via internal rule`, `RTWStateStorageTypeQualifier` (empty), `RndMeth` `Floor`, `SampleTime` `-1`, `SaturateOnIntegerOverflow` `off`, `StateDataTypeStr` `Inherit: Same as input`, `StateSignalObject` `[]`, `StateStorageClass` `Auto`, `a0EqualsOne` `off`.

**DiscretePIDController:** `AntiWindupMode` `none`, `Controller` `PID`, `ControllerParametersSource` `internal`, `D` `0`, `DifferentiatorICPrevScaledInput` `0`, `ExternalReset` `none`, `FilterMethod` `Forward Euler`, `Form` `Parallel`, `I` `1`, `IgnoreLimit` `off`, `InitialConditionForFilter` `0`, `InitialConditionForIntegrator` `0`, `InitialConditionSource` `internal`, `IntegratorMethod` `Forward Euler`, `Kb` `1`, `Kt` `1`, `LimitIntegrator` `off`, `LimitOutput` `off`, `LinearizeAsGain` `off`, `LowerIntegratorSaturationLimit` `-inf`, `LowerSaturationLimit` `-inf`, `N` `100`, `P` `1`, `RndMeth` `Floor`, `SampleTime` `-1`, `SatLimitsSource` `internal`, `SaturateOnIntegerOverflow` `off`, `TimeDomain` `Discrete-time`, `TrackingMode` `off`, `TunerSelectOption` `Transfer Function Based (PID Tuner App)`, `UpperIntegratorSaturationLimit` `inf`, `UpperSaturationLimit` `inf`, `UseExternalDerivativeSource` `off`, `UseExternalTs` `off`, `UseFilter` `on`, `UseKiTs` `off`.

**DiscreteTransferFcn:** `DenAccumDataTypeStr` `Inherit: Inherit via internal rule`, `DenCoefDataTypeStr` `Inherit: Inherit via internal rule`, `DenProductDataTypeStr` `Inherit: Inherit via internal rule`, `Denominator` `[1 0.5]`, `DenominatorSource` `Dialog`, `ExternalReset` `None`, `FilterStructure` `Direct form II`, `InitialDenominatorStates` `0`, `InitialStates` `0`, `InitialStatesSource` `Dialog`, `InputProcessing` `Elements as channels (sample based)`, `MultiplicandDataTypeStr` `Inherit: Same as input`, `NumAccumDataTypeStr` `Inherit: Inherit via internal rule`, `NumCoefDataTypeStr` `Inherit: Inherit via internal rule`, `NumProductDataTypeStr` `Inherit: Inherit via internal rule`, `Numerator` `[1]`, `NumeratorSource` `Dialog`, `OutDataTypeStr` `Inherit: Inherit via internal rule`, `RTWStateStorageTypeQualifier` (empty), `RndMeth` `Floor`, `SampleTime` `-1`, `SaturateOnIntegerOverflow` `off`, `StateDataTypeStr` `Inherit: Same as input`, `StateSignalObject` `[]`, `StateStorageClass` `Auto`, `a0EqualsOne` `off`.

**Downsample:** `AllowArbitraryFixedInput` `on`, `DownsamplingFactor` `2`, `FactorSource` `Dialog parameter`, `InitialConditions` `0`, `InputProcessing` `Columns as channels (frame based)`, `RateOptions` `Enforce single-rate processing`, `SampleOffset` `0`.

**EnablePort:** `Interpolate` `on`, `OutDataTypeStr` `double`, `PortDimensions` `1`, `PropagateVarSize` `Only when enabling`, `SampleTime` `-1`, `ShowOutputPort` `off`, `StatesWhenEnabling` `held`.

**Goto:** `GotoTag` `A`, `IconDisplay` `Tag`, `TagVisibility` `local`.

**Mux:** `DisplayOption` `bar`, `Inputs` `2`.

**PulseGenerator:** `Amplitude` `1`, `Period` `10`, `PhaseDelay` `0`, `PulseType` `Time based`, `PulseWidth` `5`, `SampleTime` `1`, `TimeSource` `Use simulation time`, `VectorParams1D` `on`.

**RateTransition:** `Deterministic` `on`, `InitialCondition` `0`, `Integrity` `on`, `OutPortSampleTime` `-1`, `OutPortSampleTimeMultiple` `1`, `OutPortSampleTimeOpt` `Specify`.

**Repeat:** `FactorSource` `Dialog parameter`, `InputProcessing` `Columns as channels (frame based)`, `N` `5`, `Nmax` `16`, `RateOptions` `Enforce single-rate processing`, `ic` `0`, `mode` `Unused parameter value`.

**Selector:** `IndexMode` `One-based`, `IndexOptions` `Index vector (dialog)`, `Indices` `[1 3]`, `InputPortWidth` `3`, `NumberOfDimensions` `1`, `OutputSizes` `1`, `RuntimeRangeChecks` `on`, `SampleTime` `-1`.

**TappedDelay:** `DelayOrder` `Oldest`, `NumDelays` `4`, `includeCurrent` `off`, `samptime` `-1`, `vinit` `0.0`.

**TriggerPort:** `AsynchronousFunction` `off`, `FunctionName` (empty), `FunctionPrototype` (empty), `FunctionVisibility` `global`, `GeneratePreprocessorConditionals` `off`, `InitialTriggerSignalState` `compatibility (no trigger on first evaluation)`, `Interpolate` `on`, `IsSimulinkFunction` `off`, `OutDataTypeStr` `Inherit: auto`, `OutputDataType` `auto`, `PortDimensions` `1`, `PropagateVarSize` `During execution`, `SampleTime` `1`, `SampleTimeType` `triggered`, `ScheduleAsAperiodic` `on`, `ScopeName` (empty), `ShowOutputPort` `off`, `StatesWhenEnabling` `held`, `TriggerSignalSampleTime` `-1`, `TriggerTime` `on message available`, `TriggerType` `rising`, `Variant` `off`, `VariantControl` `(inherit)`.

**Upsample:** `FactorSource` `Dialog parameter`, `InitialConditions` `0`, `InputProcessing` `Columns as channels (frame based)`, `MaxUpsamplingFactor` `16`, `RateOptions` `Enforce single-rate processing`, `SampleOffset` `0`, `UpsamplingFactor` `3`, `mode` `Unused parameter value`.

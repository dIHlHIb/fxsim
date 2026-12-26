# Block reference (generated)

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A form described on this page can still be refused: a design is answered only when each option and each class of value at its blocks, and at a block with several inputs the classes of the first two input types, stand in at least three recordings. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The message names the block and, where one is the cause, the parameter.

For the block types in this registry (`"type"` in design JSON):

- **parameters**: the names accepted in design JSON (Simulink dialog parameter names). Any other name is
  refused with `BAD_PARAM`, one that differs only in capitals with `UNSUPPORTED` and the right spelling.
- **defaults**: the value a JSON design gets when it leaves the parameter out -- the default of a block
  freshly taken from the Simulink R2026b library.
- **required**: as a rule no default; without it a design is as a rule refused, mostly with `MISSING_FIELD`; for `h` of
  the FIR rate blocks and `Table` of the 1-D and 2-D lookup tables with `UNSUPPORTED`, naming the library's own value, which is not taken.
- **must write**: the library default exists but is not supported; leaving it out gives `UNSUPPORTED`
  (write a supported value).
- **values**: the registry’s accepted values. Specialised forms such as a port-sourced lookup table also depend on the wiring and types described in [GRAPH.md](GRAPH.md).
- A blank default means the parameter has no single library value in the registry (typically an output
  type whose rule depends on the inputs); the result's `compiled_types` shows the type that was used.

A sample time is written on the Inports only (`SampleTime`, the same on all); every other block runs at that rate. The counters are sources with a sample time of their own (`tsamp`, at the HDL Counter `CountSampTime`): leave it out or write 1. A design without an Inport needs `nsteps` in the request. Some block types and specialised configurations are handled during lowering; see [graph shapes](GRAPH.md). Types: `fixdt(s,w,f)`, `int8` .. `uint32`,
`boolean`, and the `Inherit: ...` strings a parameter offers in Simulink.

**Also answered, not in the tables below:** `DiscreteFilter`, `DiscreteTransferFcn`, `BiquadFilter`, `Mux` (`Inputs`), `Demux` (`Outputs`),
`Selector` (`Indices`, `InputPortWidth`, `IndexMode`), `Goto` / `From` (`GotoTag`) and `Terminator`. The list of accepted types in an
`UNKNOWN_BLOCK_TYPE` message does not name them.

**Sample times are in seconds**, as in Simulink, not in ticks: 1 ms is `0.001`.

## Abs

Simulink library: `simulink/Math Operations/Abs`.

| parameter | default | note |
|---|---|---|
| `OutDataTypeStr` |  |  |
| `RndMeth` |  |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## Bias

Simulink library: `simulink/Math Operations/Bias`.

| parameter | default | note |
|---|---|---|
| `Bias` | `0.0` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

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
| `Mode` | `Vector` |  |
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
| `tsamp` |  |  |

## CounterLimited

Simulink library: `simulink/Sources/Counter Limited`.

| parameter | default | note |
|---|---|---|
| `tsamp` |  |  |
| `uplimit` | `7` |  |

## DataTypeConversion

Simulink library: `simulink/Signal Attributes/Data Type Conversion`.

| parameter | default | note |
|---|---|---|
| `ConvertRealWorld` | `Real World Value (RWV)` |  |
| `OutDataTypeStr` | `Inherit: Inherit via back propagation` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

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

Simulink `simulink/Discontinuities/Dead Zone`. Answered for one fixed-point or integer scalar input of 4 to 48 bits with fraction length -2 .. word length - 1; output type = input type. Start (`LowerValue`) and End (`UpperValue`) are rounded to nearest (ties up) into the input type; up to one LSB above the maximum they saturate (with a quantisation note), beyond that -- or one LSB or more below the minimum -- Simulink stops with `fxpParameterOverflow` and the engine refuses with `PORT_TYPE_INVALID` at that parameter. Output: 0 where Start <= u <= End, u - End above, u - Start below; that difference saturates (`SaturateOnIntegerOverflow` `on`, the default) or wraps (`off`) into the input type -- it leaves the type when Start > 0 or End < 0 (e.g. unsigned u below a positive Start). Refused: Start above End (after rounding; not recorded), other types, vectors, boolean / double inputs. Evidence: Simulink R2026b recordings of 50 + 48 designs (single, after a Gain, before a Sum; periods 1 and 2; host and ASIC/FPGA).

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
| `ExternalReset` |  | values: `None` |
| `InitialCondition` | `0` |  |
| `InitialConditionSource` |  | values: `Dialog` |
| `InputProcessing` |  | values: `Elements as channels (sample based)` |
| `PreventDirectFeedthrough` |  | values: `off` / `on` (see [GRAPH.md](GRAPH.md)) |
| `ShowEnablePort` |  | values: `off` |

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
| `FilterStructure` | `Direct form` | `Direct form` only |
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
| `ExternalReset` | `none` | values: `none` |
| `IgnoreLimit` |  | values: `off` |
| `InitialCondition` | `0` |  |
| `InitialConditionSetting` |  | values: `Auto` |
| `InitialConditionSource` | `internal` | values: `internal` |
| `IntegratorMethod` | `Integration: Forward Euler` | values: `Integration: Forward Euler` / `Integration: Backward Euler` / `Integration: Trapezoidal` |
| `LimitOutput` | `off` |  |
| `LowerSaturationLimit` | `-inf` |  |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
| `ShowSaturationPort` |  | values: `off` |
| `ShowStatePort` |  | values: `off` |
| `UpperSaturationLimit` | `inf` |  |
| `gainval` | `1.0` |  |

## ExtractBits

Simulink library: `simulink/Logic and Bit Operations/Extract Bits`.

| parameter | default | note |
|---|---|---|
| `bitIdxRange` | `[0 7]` |  |
| `bitsToExtract` | `Upper half` |  |
| `numBits` | `8` |  |
| `outScalingMode` | `Preserve fixed-point scaling` |  |

## Gain

Simulink library: `simulink/Math Operations/Gain`.

| parameter | default | note |
|---|---|---|
| `Gain` | `1` |  |
| `Multiplication` |  | values: `Element-wise(K.*u)` / `Matrix(K*u)` |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `ParamDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## HDLCounter

Simulink library: `hdlsllib/Sources/HDL Counter`.

| parameter | default | note |
|---|---|---|
| `CountDataType` | `Unsigned` |  |
| `CountDirPort` | `off` |  |
| `CountEnbPort` | `off` |  |
| `CountFracLen` | `0` |  |
| `CountFrom` | `0` |  |
| `CountFromType` | `Initial value` |  |
| `CountHitOutputPort` | `off` |  |
| `CountInit` | `0` |  |
| `CountLoadPort` | `off` |  |
| `CountMax` | `25` |  |
| `CountResetPort` | `off` |  |
| `CountSampTime` | `1` |  |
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
| `BreakpointsForDimension1FirstPoint` | `1` | leave it out |
| `BreakpointsForDimension1Source` |  | values: `Dialog` |
| `BreakpointsForDimension1Spacing` | `1` | leave it out |
| `BreakpointsForDimension2Source` |  |  |
| `BreakpointsForDimension3Source` |  |  |
| `BreakpointsSpecification` | `Explicit values` | `Explicit values` only |
| `DataSpecification` |  | values: `Table and breakpoints` |
| `DiagnosticForOutOfRangeInput` |  | values: `None` |
| `ExtrapMethod` | `Linear` | write `Clip`; the default is refused |
| `FractionDataTypeStr` | `Inherit: Inherit via internal rule` | leave it out |
| `InputSameDT` |  | values: `on` |
| `IntermediateResultsDataTypeStr` | `Inherit: Same as output` |  |
| `InternalRulePriority` | `Speed` | `Speed` only |
| `InterpMethod` | `Linear point-slope` | values: `Linear point-slope` / `Flat` / `Nearest` |
| `LookupTableObject` |  | values: `` |
| `NumberOfTableDimensions` |  | values: `1` |
| `OutDataTypeStr` | `Inherit: Same as first input` |  |
| `RemoveProtectionInput` |  | values: `off` |
| `RndMeth` | `Simplest` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
| `SupportTunableSize` |  | values: `off` |
| `SupportTunableTableSize` |  | values: `off` |
| `Table` |  | required |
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
| `FractionDataTypeStr` | `Inherit: Inherit via internal rule` | leave it out |
| `InputSameDT` |  | values: `off` |
| `IntermediateResultsDataTypeStr` | `Inherit: Same as output` |  |
| `InternalRulePriority` | `Speed` | `Speed` only |
| `InterpMethod` | `Linear point-slope` | values: `Linear point-slope` / `Flat` / `Nearest` |
| `LookupTableObject` |  | values: `` |
| `NumberOfTableDimensions` |  | values: `2` |
| `OutDataTypeStr` | `Inherit: Same as first input` |  |
| `RemoveProtectionInput` |  | values: `off` |
| `RndMeth` | `Simplest` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
| `SupportTunableSize` |  | values: `off` |
| `SupportTunableTableSize` |  | values: `off` |
| `Table` |  | required |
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
| `Operator` | `exp` | values: `square` / `magnitude^2` / `reciprocal`; the default is refused |
| `OutDataTypeStr` | `Inherit: Same as first input` |  |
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
| `SaturateOnIntegerOverflow` | `off` |  |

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
| `Multiplication` |  | values: `Element-wise(.*)` |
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

Simulink `simulink/Discontinuities/Rate Limiter`. Answered for one fixed-point or integer scalar input of 4 to 48 bits with fraction length -2 .. word length - 1, `SampleTimeMode` `inherited`, in a single-rate design at sample period 1 or 2 (also inside feedback loops); output type = input type. With T the period, R = `RisingSlewLimit` x T is rounded to nearest (ties up) into the input type (Simulink's Weighted Rise Limit: its overflow is `fxpParameterOverflow`, refused as `PORT_TYPE_INVALID`), F = `FallingSlewLimit` x T is not held in the input type (-1 runs with an unsigned input), the initial condition is rounded into the input type. Each step: d = u - y_prev (y_prev = initial condition at the first step); y = y_prev + R if d > R, y_prev + F if d < F, else u (never overflows). Refused: a negative rising or positive falling limit, a falling limit whose magnitude x T exceeds the input type's maximum by more than one LSB or has a fraction of an LSB of one half or more (below one half it rounds to the whole LSBs, recorded at -0.25 LSB), at period 2 any limit x T that is not a whole number of LSBs within the type, periods other than 1 and 2, multirate designs, other types, vectors. Evidence: Simulink R2026b recordings of 50 + 16 designs (incl. 9 Unit Delay loops and 7 at period 2).

## RelationalOperator

Simulink library: `simulink/Logic and Bit Operations/Relational Operator`.

| parameter | default | note |
|---|---|---|
| `InputSameDT` |  | leave it out |
| `Operator` | `<=` |  |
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
| `BitShiftNumber` | `8` |  |
| `BitShiftNumberSource` |  | values: `Dialog` |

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
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |

## Switch

Simulink library: `simulink/Signal Routing/Switch`.

| parameter | default | note |
|---|---|---|
| `AllowDiffInputSizes` |  | values: `off` |
| `Criteria` | `u2 > Threshold` |  |
| `InputSameDT` |  | values: `off` / `on` |
| `OutDataTypeStr` | `Inherit: Inherit via internal rule` |  |
| `RndMeth` | `Floor` |  |
| `SaturateOnIntegerOverflow` | `off` |  |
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

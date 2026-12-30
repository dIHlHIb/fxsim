# What this version refuses, block by block

Made by asking v0.3.0-preview when it was packed; the few settings refused since stand in the [corrections](CORRECTIONS.md): every setting below stood in designs drawn at random; up to eight of them were asked. **Answered** means that at least one was, not that every design with it is. **Refused** means that none was. A setting that stands nowhere here was not tried. The numbers in a design (types, gains, periods) count too: the reply to your request is what holds. What a refusal tells you to write instead makes another design, whose values can differ.

**Some refusals hang on how the blocks are connected, and no table here shows them:** a fixed-point vector into a Discrete-Time Integrator without a written type (also Trapezoidal, also with one gain for all), a loop of fixed-point vectors with a Sum that is not exact, a recursive filter directly behind a Math Function with the internal rule. What to write there: [known limits](../../KNOWN_LIMITS.md). For PID controllers the table [PID.md](PID.md) holds, cell by cell.

## Block types refused in every design tried

| Block | Tried | What the reply says |
|---|---:|---|
| `ComplexToRealImag` | 4 | the block RealImagToComplex is not answered in this design |
| `DownSample` | 2 | block type 'DownSample' is written Downsample here; it changes a sample rate: some such designs are answered, and only with InputProcessing 'Elements as channels (sample |
| `HDLNCO` | 8 | the block HDLNCO is not answered in this design |
| `LookupND` | 8 | the block LookupND is not answered in this design |
| `RealImagToComplex` | 4 | the block RealImagToComplex is not answered in this design |
| `UnitDelayEnabledResettableSynchronous` | 8 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `UnitDelayEnabledSynchronous` | 8 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `UnitDelayResettableSynchronous` | 8 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |

## Settings

### Abs

Answered: `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | Abs back propagation on ASIC/FPGA is outside the recorded domain |

### Bias

Answered: `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### BiquadFilter

Answered: `IIRFiltStruct` `Direct form I`, `Direct form II`, `Direct form II transposed`; `InputProcessing` `Columns as channels (frame based)`; `outputMode` `Binary point scaling`; `overflowMode` `off`, `on`; `roundingMode` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Zero`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `IIRFiltStruct` `Direct form I transposed` | 8 | IIRFiltStruct 'Direct form I transposed' of BiquadFilter is not answered by the path that this design takes |
| `InputProcessing` `Elements as channels (sample based)` | 2 | BiquadFilter InputProcessing 'Elements as channels (sample based)': only the library value 'Columns as channels (frame based)' was recorded |
| `roundingMode` `Simplest` | 2 | roundingMode 'Simplest' of BiquadFilter is not answered by the path that this design takes |

### BitReduce

Answered: `mode` `AND`, `OR`, `XOR`.

No setting tried is refused in itself.

### BitRotate

Answered: `mode` `Rotate Left`, `Rotate Right`.

No setting tried is refused in itself.

### BitShift

Answered: `mode` `Shift Left Logical`, `Shift Right Arithmetic`, `Shift Right Logical`.

No setting tried is refused in itself.

### BitwiseOperator

Answered: `BitMaskRealWorld` `Real World Value`, `Stored Integer`; `UseBitMask` `off`, `on`; `logicop` `AND`, `NAND`, `NOR`, `NOT`, `OR`, `XOR`.

No setting tried is refused in itself.

### CompareToConstant

Answered: `relop` `<`, `<=`, `==`, `>`, `>=`, `~=`.

No setting tried is refused in itself.

### CompareToZero

Answered: `relop` `<`, `<=`, `==`, `>`, `>=`, `~=`.

No setting tried is refused in itself.

### Concatenate

Answered: `Mode` `Vector`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `Mode` `Multidimensional array` | 8 | Mode 'Multidimensional array' of Concatenate gives a matrix; the shape cannot be said in this release |

### Constant

Answered: `OutDataTypeStr` `Inherit: Inherit from 'Constant value'`, `Inherit: Inherit via back propagation`; `VectorParams1D` `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `VectorParams1D` `off` | 2 | Sum s: block Sum with output type fixdt(1,32,8) is not recorded together in a controlled cross (recorded with block Sum: fixdt(1,16,0), fixdt(1,16,8)) |

### DataTypeConversion

Answered: `ConvertRealWorld` `Real World Value (RWV)`, `Stored Integer (SI)`; `OutDataTypeStr` `Inherit: Inherit via back propagation`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### DeadZone

Answered: `LinearizeAsGain` `off`, `on`; `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### Delay

Answered: `DelayLengthSource` `Input port`; `DiagnosticForDelayLength` `Error`, `None`, `Warning`; `ExternalReset` `Either`, `Falling`, `Level`, `Level hold`, `Rising`; `InitialConditionSource` `Input port`; `InputProcessing` `Elements as channels (sample based)`; `PreventDirectFeedthrough` `off`; `RemoveDelayLengthCheckInGeneratedCode` `off`, `on`; `ShowEnablePort` `on`; `UseCircularBuffer` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for Delay (only 'Elements as channels (sample based)') |
| `InputProcessing` `Inherited` | 2 | InputProcessing 'Inherited': Simulink has here 'Columns as channels (frame based)', 'Elements as channels (sample based)' |
| `PreventDirectFeedthrough` `on` | 2 | PreventDirectFeedthrough='on' is not supported for Delay (only 'off') |

### Demux

Answered: `BusSelectionMode` `off`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `BusSelectionMode` `on` | 2 | Demux BusSelectionMode 'on': not supported |

### DetectChange

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for DetectChange (only 'Elements as channels (sample based)') |

### DetectDecrease

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for DetectDecrease (only 'Elements as channels (sample based)') |

### DetectFallNegative

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | DetectFallNegative InputProcessing 'Columns as channels (frame based)' is not supported (sample based only) |

### DetectFallNonpositive

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | DetectFallNonpositive InputProcessing 'Columns as channels (frame based)' is not supported (sample based only) |

### DetectIncrease

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for DetectIncrease (only 'Elements as channels (sample based)') |

### DetectRiseNonnegative

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | DetectRiseNonnegative InputProcessing 'Columns as channels (frame based)' is not supported (sample based only) |

### DetectRisePositive

Answered: `InputProcessing` `Elements as channels (sample based)`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | DetectRisePositive InputProcessing 'Columns as channels (frame based)' is not supported (sample based only) |

### DirectLookupND

Answered: `DiagnosticForOutOfRangeInput` `Error`, `None`, `Warning`; `InputsSelectThisObjectFromTable` `Column`, `Element`; `RemoveProtectionInput` `off`; `TableDataTypeStr` `Inherit: Inherit from 'Table data'`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `RemoveProtectionInput` `on` | 2 | double or single inside a fixed-point design is not answered here: the table of u (DirectLookupND) has no written type and is therefore double |

### DiscreteFilter

Answered: `DenAccumDataTypeStr` `Inherit: Inherit via internal rule`; `DenCoefDataTypeStr` `Inherit: Inherit via internal rule`; `DenProductDataTypeStr` `Inherit: Inherit via internal rule`; `ExternalReset` `Either`, `Falling`, `Rising`; `FilterStructure` `Direct form I`, `Direct form I transposed`, `Direct form II`, `Direct form II transposed`; `InputProcessing` `Elements as channels (sample based)`; `NumAccumDataTypeStr` `Inherit: Inherit via internal rule`; `NumCoefDataTypeStr` `Inherit: Inherit via internal rule`; `NumProductDataTypeStr` `Inherit: Inherit via internal rule`; `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `StateDataTypeStr` `Inherit: Same as input`; `a0EqualsOne` `off`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `DenominatorSource` `Input port` | 2 | DiscreteFilter on a vector signal: write one DiscreteFilter for each element, each fed from an Inport of its own; a Mux may join the results |
| `ExternalReset` `Level` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Level hold` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `InitialStatesSource` `Input port` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `InputProcessing` `Columns as channels (frame based)` | 2 | DiscreteFilter InputProcessing 'Columns as channels (frame based)': only 'Elements as channels (sample based)' was recorded |
| `InputProcessing` `Inherited` | 2 | InputProcessing 'Inherited': Simulink has here 'Columns as channels (frame based)', 'Elements as channels (sample based)' |
| `NumAccumDataTypeStr` `Inherit: Same as numerator product output` | 2 | DiscreteFilter NumAccumDataTypeStr 'Inherit: Same as numerator product output': an explicit fixdt or the library's 'Inherit: Inherit via internal rule' was recorded |
| `NumeratorSource` `Input port` | 2 | DiscreteFilter on a vector signal: write one DiscreteFilter for each element, each fed from an Inport of its own; a Mux may join the results |
| `a0EqualsOne` `on` | 2 | DiscreteFilter a0EqualsOne 'on': only 'off' was recorded |

### DiscreteFir

Answered: `AccumDataTypeStr` `Inherit: Inherit via internal rule`; `CoefDataTypeStr` `Inherit: Same word length as input`; `FilterStructure` `Direct form`, `Direct form symmetric`, `Direct form transposed`, `Lattice MA`; `InputProcessing` `Elements as channels (sample based)`; `OutDataTypeStr` `Inherit: Same as accumulator`, `Inherit: Same as input`; `ProductDataTypeStr` `Inherit: Inherit via internal rule`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `StateDataTypeStr` `Inherit: Same as accumulator`; `TapSumDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as input`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `CoefSource` `Input port` | 2 | The runtime coefficient and data inputs must both be scalar. |
| `ExternalReset` `Either` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Falling` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Level` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Level hold` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Rising` | 6 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `FilterStructure` `Direct form antisymmetric` | 8 | FilterStructure 'Direct form antisymmetric' of DiscreteFir is not answered by the path that this design takes |
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for DiscreteFir (only 'Elements as channels (sample based)') |
| `InputProcessing` `Inherited` | 2 | InputProcessing 'Inherited': Simulink has here 'Columns as channels (frame based)', 'Elements as channels (sample based)' |
| `ShowEnablePort` `on` | 6 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |

### DiscreteIntegrator

Answered: `ExternalReset` `either`, `falling`, `level`, `none`, `rising`, `sampled level`; `IgnoreLimit` `off`; `InitialConditionSetting` `Auto`; `InitialConditionSource` `external`; `IntegratorMethod` `Accumulation: Backward Euler`, `Accumulation: Forward Euler`, `Accumulation: Trapezoidal`, `Integration: Backward Euler`, `Integration: Forward Euler`, `Integration: Trapezoidal`; `LimitOutput` `off`, `on`; `OutDataTypeStr` `Inherit: Inherit via internal rule`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `IgnoreLimit` `on` | 2 | IgnoreLimit='on' is not supported for DiscreteIntegrator (only 'off') |
| `InitialConditionSetting` `Compatibility` | 2 | InitialConditionSetting='Compatibility' is not supported for DiscreteIntegrator (only 'Auto') |
| `InitialConditionSetting` `Output` | 2 | InitialConditionSetting='Output' is not supported for DiscreteIntegrator (only 'Auto') |
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | Discrete-Time Integrator u: OutDataTypeStr 'Inherit: Inherit via back propagation' is not supported (with back propagation Simulink compiles the integrator as double; the |
| `ShowSaturationPort` `on` | 2 | ShowSaturationPort='on' is not supported for DiscreteIntegrator (only 'off') |
| `ShowStatePort` `on` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |

### DiscretePIDController

Answered: `AntiWindupMode` `back-calculation`, `clamping`, `none`; `Controller` `I`, `P`, `PD`, `PI`, `PID`; `ExternalReset` `either`, `falling`, `level`, `rising`; `FilterMethod` `Backward Euler`, `Trapezoidal`; `Form` `Ideal`, `Parallel`; `IntegratorMethod` `Backward Euler`, `Forward Euler`, `Trapezoidal`; `LimitOutput` `on`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `UseFilter` `off`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `FilterMethod` `Forward Euler` | 2 | DiscretePIDController: a Discrete PID Controller with fixed-point signals is answered so: P alone; I alone at the sample times 0.125 and 1; PI only with a written Precisi |
| `LimitIntegrator` `on` | 2 | LimitIntegrator is answered only at the library's value off |
| `TrackingMode` `on` | 2 | design.blocks.PID requires one input, the error |

### DiscreteTransferFcn

Answered: `DenAccumDataTypeStr` `Inherit: Inherit via internal rule`; `DenCoefDataTypeStr` `Inherit: Inherit via internal rule`; `DenProductDataTypeStr` `Inherit: Inherit via internal rule`; `ExternalReset` `Rising`; `InputProcessing` `Elements as channels (sample based)`; `NumAccumDataTypeStr` `Inherit: Inherit via internal rule`; `NumCoefDataTypeStr` `Inherit: Inherit via internal rule`; `NumProductDataTypeStr` `Inherit: Inherit via internal rule`; `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `StateDataTypeStr` `Inherit: Same as input`; `a0EqualsOne` `off`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `DenominatorSource` `Input port` | 2 | DiscreteTransferFcn on a vector signal: write one DiscreteTransferFcn for each element, each fed from an Inport of its own; a Mux may join the results |
| `ExternalReset` `Either` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Falling` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Level` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `ExternalReset` `Level hold` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `InitialStatesSource` `Input port` | 2 | this release answers designs with one sample rate and without conditions, on scalars and plain vectors, and beyond them only what was recorded, setting by setting; here s |
| `InputProcessing` `Columns as channels (frame based)` | 2 | DiscreteTransferFcn InputProcessing 'Columns as channels (frame based)': only 'Elements as channels (sample based)' was recorded |
| `InputProcessing` `Inherited` | 2 | InputProcessing 'Inherited': Simulink has here 'Columns as channels (frame based)', 'Elements as channels (sample based)' |
| `NumAccumDataTypeStr` `Inherit: Same as numerator product output` | 2 | DiscreteTransferFcn NumAccumDataTypeStr 'Inherit: Same as numerator product output': an explicit fixdt or the library's 'Inherit: Inherit via internal rule' was recorded |
| `NumeratorSource` `Input port` | 2 | DiscreteTransferFcn on a vector signal: write one DiscreteTransferFcn for each element, each fed from an Inport of its own; a Mux may join the results |
| `a0EqualsOne` `on` | 2 | DiscreteTransferFcn a0EqualsOne 'on': only 'off' was recorded |

### Downsample

Answered: `InputProcessing` `Elements as channels (sample based)`; `RateOptions` `Allow multirate processing`.

No setting tried is refused in itself.

### EnablePort

Answered: `StatesWhenEnabling` `held`, `reset`.

No setting tried is refused in itself.

### EnabledOutport

Answered: `OutputWhenDisabled` `held`, `reset`.

No setting tried is refused in itself.

### ExtractBits

Answered: `bitsToExtract` `Lower half`, `Range ending with least significant bit`, `Range of bits`, `Range starting with most significant bit`, `Upper half`; `outScalingMode` `Preserve fixed-point scaling`, `Treat bit field as an integer`.

No setting tried is refused in itself.

### Gain

Answered: `Multiplication` `Element-wise(K.*u)`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Inherit via internal rule`, `Inherit: Same as input`; `ParamDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### Goto

Answered: `TagVisibility` `global`, `local`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `TagVisibility` `scoped` | 2 | TagVisibility 'scoped' is not supported: local or global |

### HDLCounter

Answered: `CountDataType` `Signed`, `Unsigned`; `CountDirPort` `off`, `on`; `CountEnbPort` `on`; `CountHitOutputPort` `off`, `on`; `CountLoadPort` `on`; `CountResetPort` `off`, `on`; `CountType` `Count limited`, `Free running`, `Modulo`.

No setting tried is refused in itself.

### Inport

Answered: `Interpolate` `on`; `LatchByDelayingOutsideSignal` `off`; `SignalType` `auto`, `real`; `Unit` `inherit`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `Interpolate` `off` | 2 | parameter Interpolate of Inport is a valid Simulink parameter this engine does not read; leave it out (or at its default) to run the design |
| `LatchByDelayingOutsideSignal` `on` | 2 | parameter LatchByDelayingOutsideSignal of Inport is a valid Simulink parameter this engine does not read; leave it out (or at its default) to run the design |
| `OutDataTypeStr` `Inherit: auto` | 2 | Declare a fixed-point, integer or boolean root type for typed stimulus. |

### LogicalOperator

Answered: `AllPortsSameDT` `off`, `on`; `IconShape` `distinctive`, `rectangular`; `Operator` `AND`, `NAND`, `NOR`, `NOT`, `NXOR`, `OR`, `XOR`.

No setting tried is refused in itself.

### Lookup1D

Answered: `BeginIndexSearchUsingPreviousIndexResult` `off`, `on`; `BreakpointsForDimension1DataTypeStr` `Inherit: Same as corresponding input`; `BreakpointsSpecification` `Even spacing`; `DiagnosticForOutOfRangeInput` `None`, `Warning`; `ExtrapMethod` `Clip`; `FractionDataTypeStr` `Inherit: Inherit via internal rule`; `IndexSearchMethod` `Binary search`, `Evenly spaced points`, `Linear search`; `InputSameDT` `off`, `on`; `IntermediateResultsDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as output`; `InternalRulePriority` `Precision`, `Speed`; `InterpMethod` `Flat`, `Linear point-slope`, `Nearest`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Same as first input`; `RemoveProtectionInput` `off`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `SupportTunableTableSize` `off`; `TableDataTypeStr` `Inherit: Same as output`; `UseLastTableValue` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `BreakpointsForDimension1DataTypeStr` `Inherit: Inherit from 'Breakpoint data'` | 2 | "Inherit: Inherit from 'Breakpoint data'" is not supported ('Inherit: Same as corresponding input') |
| `DiagnosticForOutOfRangeInput` `Error` | 2 | Lookup1D DiagnosticForOutOfRangeInput 'Error' is not supported: Simulink stops the run at the first input outside the breakpoints, which this engine does not model; with |
| `ExtrapMethod` `Akima spline` | 2 | ExtrapMethod 'Akima spline': Simulink has here 'Clip', 'Linear', 'Cubic spline' |
| `ExtrapMethod` `Cubic spline` | 2 | ExtrapMethod 'Cubic spline' of Lookup1D is not answered by the path that this design takes |
| `ExtrapMethod` `Linear` | 2 | ExtrapMethod 'Linear' of Lookup1D is not answered by the path that this design takes |
| `InterpMethod` `Above` | 2 | InterpMethod 'Above' of Lookup1D is not answered by the path that this design takes |
| `InterpMethod` `Akima spline` | 2 | InterpMethod 'Akima spline' of Lookup1D is not answered by the path that this design takes |
| `InterpMethod` `Cubic spline` | 2 | InterpMethod 'Cubic spline' of Lookup1D is not answered by the path that this design takes |
| `InterpMethod` `Linear Lagrange` | 8 | InterpMethod 'Linear Lagrange' of Lookup1D is not answered by the path that this design takes |
| `OutDataTypeStr` `Inherit: Inherit from table data` | 2 | 1-D Lookup Table: explicit fixdt or 'Inherit: Same as first input' only (back propagation gives double) |
| `RemoveProtectionInput` `on` | 2 | RemoveProtectionInput='on' is not supported for Lookup1D (only 'off') |
| `SupportTunableTableSize` `on` | 2 | SupportTunableTableSize='on' is not supported for Lookup1D (only 'off') |
| `TableDataTypeStr` `Inherit: Inherit from 'Table data'` | 2 | "Inherit: Inherit from 'Table data'" is not supported ('Inherit: Same as output') |

### Lookup2D

Answered: `BeginIndexSearchUsingPreviousIndexResult` `off`, `on`; `BreakpointsForDimension1DataTypeStr` `Inherit: Same as corresponding input`; `BreakpointsSpecification` `Explicit values`; `DiagnosticForOutOfRangeInput` `None`, `Warning`; `ExtrapMethod` `Clip`; `FractionDataTypeStr` `Inherit: Inherit via internal rule`; `IndexSearchMethod` `Binary search`, `Evenly spaced points`, `Linear search`; `InputSameDT` `off`, `on`; `IntermediateResultsDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as output`; `InternalRulePriority` `Precision`, `Speed`; `InterpMethod` `Flat`, `Linear point-slope`, `Nearest`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Same as first input`; `RemoveProtectionInput` `off`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`; `SupportTunableTableSize` `off`; `TableDataTypeStr` `Inherit: Same as output`; `UseLastTableValue` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `BreakpointsForDimension1DataTypeStr` `Inherit: Inherit from 'Breakpoint data'` | 2 | "Inherit: Inherit from 'Breakpoint data'" is not supported ('Inherit: Same as corresponding input') |
| `DiagnosticForOutOfRangeInput` `Error` | 2 | Lookup2D DiagnosticForOutOfRangeInput 'Error' is not supported: Simulink stops the run at the first input outside the breakpoints, which this engine does not model; with |
| `ExtrapMethod` `Akima spline` | 2 | ExtrapMethod 'Akima spline': Simulink has here 'Clip', 'Linear', 'Cubic spline' |
| `ExtrapMethod` `Cubic spline` | 2 | ExtrapMethod 'Cubic spline' of Lookup2D is not answered by the path that this design takes |
| `ExtrapMethod` `Linear` | 2 | ExtrapMethod 'Linear' of Lookup2D is not answered by the path that this design takes |
| `InterpMethod` `Above` | 2 | InterpMethod 'Above': Simulink has here 'Flat', 'Nearest', 'Linear point-slope', 'Linear Lagrange', 'Cubic spline', 'Akima spline' |
| `InterpMethod` `Akima spline` | 2 | InterpMethod 'Akima spline' of Lookup2D is not answered by the path that this design takes |
| `InterpMethod` `Cubic spline` | 2 | InterpMethod 'Cubic spline' of Lookup2D is not answered by the path that this design takes |
| `OutDataTypeStr` `Inherit: Inherit from table data` | 2 | 2-D Lookup Table: explicit fixdt or 'Inherit: Same as first input' only |
| `RemoveProtectionInput` `on` | 2 | RemoveProtectionInput='on' is not supported for Lookup2D (only 'off') |
| `SupportTunableTableSize` `on` | 2 | SupportTunableTableSize='on' is not supported for Lookup2D (only 'off') |
| `TableDataTypeStr` `Inherit: Inherit from 'Table data'` | 2 | "Inherit: Inherit from 'Table data'" is not supported ('Inherit: Same as output') |

### Math

Answered: `Operator` `conj`, `hermitian`, `reciprocal`, `square`, `transpose`; `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `Operator` `exp` | 2 | Operator 'exp' of Math is not answered by the path that this design takes |
| `Operator` `hypot` | 2 | Operator 'hypot' of Math is not answered by the path that this design takes, and those that are take one input: draw it: two Products '**' that square the inputs, a Sum ' |
| `Operator` `log` | 2 | Operator 'log' of Math is not answered by the path that this design takes |
| `Operator` `log10` | 2 | Operator 'log10' of Math is not answered by the path that this design takes |
| `Operator` `mod` | 8 | Operator 'mod' of Math is not answered by the path that this design takes, and those that are take one input: draw it: q, a Product '*/' of the input and the divisor with |
| `Operator` `pow` | 2 | Operator 'pow' of Math is not answered by the path that this design takes, and those that are take one input: for a whole exponent multiply with Products |
| `Operator` `rem` | 8 | Operator 'rem' of Math is not answered by the path that this design takes, and those that are take one input: draw it: q, a Product '*/' of the input and the divisor with |
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | Math Function square with OutDataTypeStr 'Inherit: Inherit via back propagation': recorded with Inherit: Same as first input / fixdt(1,24,12), an explicit fixdt or the in |

### MinMax

Answered: `Function` `max`, `min`; `InputSameDT` `off`, `on`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### MultiportSwitch

Answered: `AllowDiffInputSizes` `off`; `DataPortForDefault` `Last data port`; `DataPortOrder` `One-based contiguous`, `Zero-based contiguous`; `DiagnosticForDefault` `Error`, `None`, `Warning`; `InputSameDT` `off`, `on`; `OutDataTypeStr` `Inherit: Inherit via internal rule`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `AllowDiffInputSizes` `on` | 2 | AllowDiffInputSizes='on' is not supported for MultiportSwitch (only 'off') |
| `DataPortForDefault` `Additional data port` | 2 | input port 5 is not connected; Simulink grounds an unconnected input (0) and runs, which is not supported here -- connect it (a Constant 0 of the right type where a zero |
| `DataPortOrder` `Specify indices` | 2 | DataPortOrder 'Specify indices' of MultiportSwitch is not answered by the path that this design takes |
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | output data type rule 'Inherit: Inherit via back propagation' is not implemented |

### Mux

Answered: `DisplayOption` `bar`, `signals`.

No setting tried is refused in itself.

### Outport

Answered: `OutDataTypeStr` `Inherit: auto`; `SignalType` `auto`, `real`; `Unit` `inherit`.

No setting tried is refused in itself.

### Product

Answered: `InputSameDT` `off`, `on`; `Multiplication` `Element-wise(.*)`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `OutDataTypeStr` `Inherit: Keep LSB` | 2 | data type 'Inherit: Keep LSB' is a valid Simulink type this engine does not take here; write fixdt(s, w, f) with integer literals, a built-in integer name up to 32 bits ( |
| `OutDataTypeStr` `Inherit: Keep MSB` | 2 | data type 'Inherit: Keep MSB' is a valid Simulink type this engine does not take here; write fixdt(s, w, f) with integer literals, a built-in integer name up to 32 bits ( |

### PulseGenerator

Answered: `PulseType` `Sample based`.

No setting tried is refused in itself.

### RateLimiter

Answered: `LinearizeAsGain` `off`, `on`; `SampleTimeMode` `inherited`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `SampleTimeMode` `continuous` | 2 | Rate Limiter SampleTimeMode 'continuous': only 'inherited' is recorded |

### RateTransition

Answered: `OutPortSampleTimeOpt` `Specify`.

No setting tried is refused in itself.

### RelationalOperator

Answered: `InputSameDT` `off`, `on`; `Operator` `<`, `<=`, `==`, `>`, `>=`, `isFinite`, `isNaN`, `~=`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `Operator` `isInf` | 2 | Relational Operator 'isInf' (one input) is not supported: Simulink's output for it has not been recorded; a fixed-point or boolean signal is never Inf, so use a boolean C |
| `OutDataTypeStr` `Inherit: Logical (see Configuration Parameters: Optimization)` | 2 | RelationalOperator output type 'Inherit: Logical (see Configuration Parameters: Optimization)': recorded are boolean and fixdt(0,1,0), fixdt(0,8,0), fixdt(1,16), fixdt(1 |

### Repeat

Answered: `InputProcessing` `Elements as channels (sample based)`; `RateOptions` `Allow multirate processing`.

No setting tried is refused in itself.

### ResetPort

Answered: `ResetTriggerType` `either`, `falling`, `level`, `rising`.

No setting tried is refused in itself.

### Reshape

| Refused | Tried | What the reply says |
|---|---:|---|
| `OutputDimensionality` `Column vector (2-D)` | 8 | OutputDimensionality 'Column vector (2-D)' of Reshape gives a matrix; the shape cannot be said in this release |
| `OutputDimensionality` `Customize` | 2 | OutputDimensionality 'Customize' of Reshape gives a matrix; the shape cannot be said in this release |
| `OutputDimensionality` `Derive from reference input port` | 2 | OutputDimensionality 'Derive from reference input port' of Reshape gives a matrix; the shape cannot be said in this release |
| `OutputDimensionality` `Row vector (2-D)` | 8 | OutputDimensionality 'Row vector (2-D)' of Reshape gives a matrix; the shape cannot be said in this release |

### Saturation

Answered: `LinearizeAsGain` `off`, `on`; `OutDataTypeStr` `Inherit: Same as input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | Saturation: 'Same as input' or an explicit fixdt |

### Selector

Answered: `IndexMode` `One-based`; `IndexOptions` `Index vector (dialog)`, `Select all`, `Starting index (dialog)`.

No setting tried is refused in itself.

### ShiftArithmetic

Answered: `BitShiftDirection` `Bidirectional`, `Left`, `Right`; `BitShiftNumberSource` `Input port`.

No setting tried is refused in itself.

### SignalSpecification

Answered: `OutDataTypeStr` `Inherit: auto`.

No setting tried is refused in itself.

### Sqrt

Answered: `AlgorithmType` `Exact`; `IntermediateResultsDataTypeStr` `Inherit: Inherit via internal rule`; `Operator` `sqrt`; `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `OutputSignalType` `auto`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `AlgorithmType` `Newton-Raphson` | 2 | Sqrt with Operator sqrt, AlgorithmType / RsqrtAlgorithmType 'Newton-Raphson' (the rSqrt method; Simulink runs sqrt Exact) and the default intermediate type is not recorde |
| `IntermediateResultsDataTypeStr` `Inherit: Same as output` | 2 | Sqrt with intermediate type 'Inherit: Same as output' is not supported: Simulink's result there is not the exactly rounded root and its rule is not determined; only the d |
| `Operator` `rSqrt` | 2 | Operator 'rSqrt' of Sqrt is not answered by the path that this design takes |
| `Operator` `signedSqrt` | 2 | Operator 'signedSqrt' of Sqrt is not answered by the path that this design takes |
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | Sqrt output type 'Inherit: Inherit via back propagation': only an explicit fixed-point type, the internal rule on its recorded span, or 'Same as first input' on its recor |
| `OutputSignalType` `real` | 2 | OutputSignalType='real' is not supported for Sqrt (only 'auto') |
| `RndMeth` `Simplest` | 2 | Sqrt output type 'Inherit: Same as first input': only an explicit fixed-point type, the internal rule on its recorded span, or 'Same as first input' on its recorded tuple |

### Sum

Answered: `AccumDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `IconShape` `rectangular`, `round`; `InputSameDT` `off`, `on`; `OutDataTypeStr` `Inherit: Inherit via back propagation`, `Inherit: Inherit via internal rule`, `Inherit: Same as accumulator`, `Inherit: Same as first input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `OutDataTypeStr` `Inherit: Keep LSB` | 2 | data type 'Inherit: Keep LSB' is a valid Simulink type this engine does not take here; write fixdt(s, w, f) with integer literals, a built-in integer name up to 32 bits ( |
| `OutDataTypeStr` `Inherit: Keep MSB` | 2 | data type 'Inherit: Keep MSB' is a valid Simulink type this engine does not take here; write fixdt(s, w, f) with integer literals, a built-in integer name up to 32 bits ( |

### Switch

Answered: `AllowDiffInputSizes` `off`; `Criteria` `u2 > Threshold`, `u2 >= Threshold`, `u2 ~= 0`; `InputSameDT` `off`, `on`; `OutDataTypeStr` `Inherit: Inherit via internal rule`, `Inherit: Same as first input`; `RndMeth` `Ceiling`, `Convergent`, `Floor`, `Nearest`, `Round`, `Simplest`, `Zero`; `SaturateOnIntegerOverflow` `off`, `on`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `AllowDiffInputSizes` `on` | 2 | AllowDiffInputSizes='on' is not supported for Switch (only 'off') |
| `OutDataTypeStr` `Inherit: Inherit via back propagation` | 2 | output data type rule 'Inherit: Inherit via back propagation' is not implemented |

### TappedDelay

Answered: `DelayOrder` `Newest`, `Oldest`; `includeCurrent` `off`, `on`.

No setting tried is refused in itself.

### TriggerPort

Answered: `TriggerType` `either`, `falling`, `rising`.

No setting tried is refused in itself.

### UnaryMinus

Answered: `SaturateOnIntegerOverflow` `off`, `on`.

No setting tried is refused in itself.

### UnitDelay

Answered: `InputProcessing` `Elements as channels (sample based)`; `StateMustResolveToSignalObject` `off`.

| Refused | Tried | What the reply says |
|---|---:|---|
| `InputProcessing` `Columns as channels (frame based)` | 2 | InputProcessing='Columns as channels (frame based)' is not supported for UnitDelay (only 'Elements as channels (sample based)') |
| `InputProcessing` `Inherited` | 2 | InputProcessing 'Inherited': Simulink has here 'Columns as channels (frame based)', 'Elements as channels (sample based)' |

### Upsample

Answered: `InputProcessing` `Elements as channels (sample based)`; `RateOptions` `Allow multirate processing`.

No setting tried is refused in itself.

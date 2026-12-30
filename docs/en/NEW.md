# What is new since v0.2.0-preview

中文：[docs/zh/NEW.md](../zh/NEW.md)

Every example here was run on this very version when it was packed. The forms are narrow: a neighbour of an example can still be refused. [What is refused](REFUSED.md), block by block. See [known limits](../../KNOWN_LIMITS.md) for vectors into a Discrete-Time Integrator, feedback loops of vectors, and recursive filters directly behind a Math Function.

**What v0.2.0-preview answered and this version refuses.** Of 40,543 recorded designs that v0.2.0-preview answered, v0.3.0-preview answers 40,024, and v0.3.1-preview the same: the 204 designs that its changes could touch were asked again. In 330 of them the result is another, each time the one that Simulink gave. It refuses 519: 439 are a MinMax of three or more inputs with unlike fractions, 35 a Lookup Table with `UseLastTableValue`, 32 bits or more and a very wide input. For the MinMax: a Data Type Conversion before each input into one type that holds them all is answered in most such designs, but it is another design: its output type and its rounding can differ from those of the original.

## Discrete PID Controller

`DiscretePIDController`. What is answered, cell by cell: [PID.md](PID.md). On a fixed-point input `P`, `I` and `PI` without limits are answered with no type written (`P` and `I` outside a loop only); with a derivative part or with limits the types of the block must be written; how, that page says.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscretePIDController", "Controller": "PI", "P": "0.75", "I": "0.5", "Precision": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

For the export write `"mode": "script"`: a MATLAB script that builds the model and checks it.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscretePIDController", "Controller": "PI", "P": "0.75", "I": "0.5", "LimitOutput": "on", "UpperSaturationLimit": "1", "LowerSaturationLimit": "-1", "AntiWindupMode": "clamping", "Precision": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

For the export write `"mode": "script"`: a MATLAB script that builds the model and checks it.

## Relay and Rate Limiter

On fixed-point signals both were answered at the eight periods tried, 0.001 to 2. In `double` a Relay at 0.001, 0.01, 0.1 and 1, a Rate Limiter also at 0.02 and 0.05.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "Relay", "OnSwitchValue": "0.5", "OffSwitchValue": "-0.5", "OnOutputValue": "1", "OffOutputValue": "0"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "RateLimiter", "RisingSlewLimit": "50", "FallingSlewLimit": "-50"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## Discrete-Time Integrator

With a written type ordinary gains are answered, but for a few close to an edge ([CORRECTIONS](CORRECTIONS.md), no. 3), no longer only powers of two in loops; also with a reset and with limits.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteIntegrator", "gainval": "0.3", "OutDataTypeStr": "fixdt(1,32,20)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "r": {"type": "Inport", "SampleTime": "0.01", "OutDataTypeStr": "boolean"}, "i": {"type": "DiscreteIntegrator", "gainval": "1", "ExternalReset": "rising", "LimitOutput": "on", "UpperSaturationLimit": "5", "LowerSaturationLimit": "0", "OutDataTypeStr": "fixdt(1,32,20)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "i"}, {"src": "r", "dst": "i", "dport": 2}, {"src": "i", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}, "r": {"type": "boolean", "ints": [0, 1, 1, 0, 0, 1, 1, 0]}}}
```

## Several sample rates

`ZeroOrderHold`, `Downsample`, `Upsample`, `Repeat`, `RateTransition`, in the shapes that were compared. Give each input samples up to `stop_time` at its own sample time. Without `stop_time` the run can stop at the input that ends first. The reply then holds for each output `t`, the times of its samples, as numbers; with the request field `times` set to `exact`, as text.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"}, "b": {"type": "ZeroOrderHold", "SampleTime": "2"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}, "stop_time": "7"}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"}, "b": {"type": "Downsample", "DownsamplingFactor": "2", "InputProcessing": "Elements as channels (sample based)", "RateOptions": "Allow multirate processing"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}, "stop_time": "7"}
```

## Enabled, triggered and resettable subsystems

The blocks of a subsystem `S` are written `S/name`. The control line goes into its port block (`EnablePort`, `TriggerPort`, `ResetPort`); an output leaves through an `EnabledOutport`, at a resettable one straight from its block. In narrow shapes only.

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.0001"}, "c": {"type": "Inport", "SampleTime": "0.0001"}, "S/enable": {"type": "EnablePort", "StatesWhenEnabling": "held"}, "S/i": {"type": "DiscreteIntegrator", "gainval": "1", "InitialCondition": "0", "OutDataTypeStr": "fixdt(1,24,12)"}, "S/out": {"type": "EnabledOutport", "OutputWhenDisabled": "reset", "InitialOutput": "1"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/enable", "dport": 1}, {"src": "u", "dst": "S/i", "dport": 1}, {"src": "S/i", "dst": "S/out", "dport": 1}, {"src": "S/out", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 1, "wl": 24, "fl": 12, "ints": [0, 1, 1048575, 4096, -999297, 271108, 491027, 496012]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, -10, -1, 2, -11]}}}
```

Simulated; not exported yet: fxgraph answers this design, fxexport cannot write it yet: S/enable (EnablePort) stands in a composition that has no check script.

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.01"}, "c": {"type": "Inport", "SampleTime": "0.01"}, "S/trigger": {"type": "TriggerPort", "TriggerType": "rising"}, "S/d": {"type": "UnitDelay", "InitialCondition": "0"}, "S/out": {"type": "EnabledOutport", "InitialOutput": "1"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/trigger", "dport": 1}, {"src": "u", "dst": "S/d", "dport": 1}, {"src": "S/d", "dst": "S/out", "dport": 1}, {"src": "S/out", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 0, "wl": 16, "fl": 8, "ints": [0, 1, 8191, 256, 3902, 8046, 2604, 5745]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, -6, 1, 8, -12]}}}
```

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.01"}, "c": {"type": "Inport", "SampleTime": "0.01"}, "S/reset": {"type": "ResetPort", "ResetTriggerType": "either"}, "S/i": {"type": "DiscreteIntegrator", "gainval": "0.5", "InitialCondition": "0.5", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/reset", "dport": 1}, {"src": "u", "dst": "S/i", "dport": 1}, {"src": "S/i", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 1, 4095, 256, -3263, 1413, 809, 1218]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, 11, -9, 14, -6]}}}
```

Simulated; not exported yet: fxgraph answers this design, fxexport cannot write it yet: S/reset (ResetPort) stands in a composition that has no check script.

## Loops without a written type

Many are answered now. Where one is refused, the message names the block at which to write `OutDataTypeStr`.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "s": {"type": "Sum", "Inputs": "++"}, "z": {"type": "UnitDelay"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "s"}, {"src": "z", "dst": "s", "dport": 2}, {"src": "s", "dst": "z"}, {"src": "z", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## Sources

`Step`, `Sin` and `PulseGenerator`, each with a sample time of its own. A Step is answered with `Before` and `After` left out (from 0 to 1); with values written there it was refused in every design tried. `Ramp` takes no `SampleTime`: it runs at the fixed step of the model, `hw.FixedStep`; `slope` 1, 3 and 0.3 were answered, 2 was refused.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "k": {"type": "PulseGenerator", "PulseType": "Sample based", "Amplitude": "1", "Period": "4", "PulseWidth": "2", "PhaseDelay": "0", "SampleTime": "0.01"}, "q": {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(1,16,8)"}, "s": {"type": "Sum", "Inputs": "++", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "k", "dst": "q"}, {"src": "x", "dst": "s"}, {"src": "q", "dst": "s", "dport": 2}, {"src": "s", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## A wave table

`DirectLookupND` read by a counter or by a whole-number index; the table as numbers, or, with a fixed-point type written in `TableDataTypeStr`, as a sine `sin(2*pi*(0:255)/256)`, also of another length when an index from outside reads it; which other forms of a formula are read, the refusal says.

```json
{"design": {"blocks": {"c": {"type": "CounterFreeRunning", "NumBits": "8", "tsamp": "0.01"}, "t": {"type": "DirectLookupND", "NumberOfTableDimensions": "1", "Table": "sin(2*pi*(0:255)/256)", "TableDataTypeStr": "fixdt(1,16,14)"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "t"}, {"src": "t", "dst": "y"}]}, "inputs": {}, "nsteps": 8}
```

## More filter structures

Discrete Filter in `Direct form I`, `Direct form I transposed` and `Direct form II transposed`; Discrete FIR in `Direct form symmetric`; a Biquad Filter whose `roundingMode` and `overflowMode` both differ from the library.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteFilter", "FilterStructure": "Direct form I", "Numerator": "[0.5 0.25]", "Denominator": "[1 -0.5]", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

Simulated; not exported yet: fxgraph answers this design, fxexport cannot write it yet: b (DiscreteFilter) stands in a composition that has no check script.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "BiquadFilter", "BiQuadCoeffs": "[0.5 0.25 0.125 1 -0.75 0.125]", "roundingMode": "Nearest", "overflowMode": "on"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## Floating point

Many plain designs in `double` or `single` at ordinary periods.

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteTransferFcn", "Numerator": "[0.1]", "Denominator": "[1 -0.9]"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"type": "double", "vals": [0.0, 1.0, -1.0, 0.3, 0.2, 0.1, 2.0, 0.5]}}}
```

# 相比 v0.2.0-preview 新增了什么

[English](../en/NEW.md)

这里的每个例子，打包时都在这一版上跑过。能答的写法范围还比较窄：和例子相近的写法仍可能被拒答。逐块的拒答列表见 [REFUSED.md](../en/REFUSED.md)（英文）。向量进入离散时间积分器、向量的反馈回路，以及直接接在 Math Function 后的递归滤波器，限制见[已知的限制](../../KNOWN_LIMITS.md)（英文）。

**v0.2.0-preview 能答、这一版拒答的。** 录过的设计里，v0.2.0-preview 答过 40,543 个，v0.3.0-preview 答其中 40,024 个，v0.3.1-preview 也一样（改动可能涉及的 204 个重新问过）；有 330 个结果和以前不同，每次都是 Simulink 给出的那个。拒答 519 个：439 个是三个以上输入、小数位数不同的 MinMax，35 个是打开了 `UseLastTableValue`、32 位以上、输入又很宽的查表。对这种 MinMax，在每个输入前接一个 Data Type Conversion，都转成一种能装下全部输入的类型，这样的设计大多能答，但那是另一个设计：输出类型和舍入可能和原来的不同。

## 离散 PID 控制器

`DiscretePIDController`。能答什么，逐格列在 [PID.md](PID.md)。输入是定点、不设限幅时，`P`、`I`、`PI` 不写类型也能答（`P` 和 `I` 只限不在环路里）；带微分或限幅时，块的类型要写明，写法见那一页。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscretePIDController", "Controller": "PI", "P": "0.75", "I": "0.5", "Precision": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

导出时请写 `"mode": "script"`，得到一个建模并核对的 MATLAB 脚本。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscretePIDController", "Controller": "PI", "P": "0.75", "I": "0.5", "LimitOutput": "on", "UpperSaturationLimit": "1", "LowerSaturationLimit": "-1", "AntiWindupMode": "clamping", "Precision": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

导出时请写 `"mode": "script"`，得到一个建模并核对的 MATLAB 脚本。

## 继电器与限速器

定点信号：试过的八个周期（0.001 到 2）都能答。`double`：Relay 在 0.001、0.01、0.1 和 1 能答，Rate Limiter 另外还能答 0.02 和 0.05。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "Relay", "OnSwitchValue": "0.5", "OffSwitchValue": "-0.5", "OnOutputValue": "1", "OffOutputValue": "0"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "RateLimiter", "RisingSlewLimit": "50", "FallingSlewLimit": "-50"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## 离散时间积分器

写明输出类型时，平常的增益大多能答，紧靠边界的少数会被拒（见[更正](CORRECTIONS.md)第 3 条），回路里也不再限于 2 的整数次幂；也可以带复位和限幅。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteIntegrator", "gainval": "0.3", "OutDataTypeStr": "fixdt(1,32,20)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "r": {"type": "Inport", "SampleTime": "0.01", "OutDataTypeStr": "boolean"}, "i": {"type": "DiscreteIntegrator", "gainval": "1", "ExternalReset": "rising", "LimitOutput": "on", "UpperSaturationLimit": "5", "LowerSaturationLimit": "0", "OutDataTypeStr": "fixdt(1,32,20)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "i"}, {"src": "r", "dst": "i", "dport": 2}, {"src": "i", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}, "r": {"type": "boolean", "ints": [0, 1, 1, 0, 0, 1, 1, 0]}}}
```

## 多个采样率

`ZeroOrderHold`、`Downsample`、`Upsample`、`Repeat`、`RateTransition`，限于比对过的形状。各输入按自己的采样时间提供到 `stop_time` 的数据。省略它时，仿真可能在最早结束的输入处停止。每个输出还带 `t`，即各个采样的时刻，以数字给出；请求里把 `times` 写成 `exact`，则以文字给出。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"}, "b": {"type": "ZeroOrderHold", "SampleTime": "2"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}, "stop_time": "7"}
```

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "1"}, "b": {"type": "Downsample", "DownsamplingFactor": "2", "InputProcessing": "Elements as channels (sample based)", "RateOptions": "Allow multirate processing"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}, "stop_time": "7"}
```

## 使能、触发和可复位子系统

子系统 `S` 里的块写作 `S/名字`。控制线接到它的端口块（`EnablePort`、`TriggerPort`、`ResetPort`）；输出经 `EnabledOutport` 引出，可复位子系统则直接从块引出。只限比对过的少数形状。

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.0001"}, "c": {"type": "Inport", "SampleTime": "0.0001"}, "S/enable": {"type": "EnablePort", "StatesWhenEnabling": "held"}, "S/i": {"type": "DiscreteIntegrator", "gainval": "1", "InitialCondition": "0", "OutDataTypeStr": "fixdt(1,24,12)"}, "S/out": {"type": "EnabledOutport", "OutputWhenDisabled": "reset", "InitialOutput": "1"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/enable", "dport": 1}, {"src": "u", "dst": "S/i", "dport": 1}, {"src": "S/i", "dst": "S/out", "dport": 1}, {"src": "S/out", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 1, "wl": 24, "fl": 12, "ints": [0, 1, 1048575, 4096, -999297, 271108, 491027, 496012]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, -10, -1, 2, -11]}}}
```

能仿真，目前还不能导出。

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.01"}, "c": {"type": "Inport", "SampleTime": "0.01"}, "S/trigger": {"type": "TriggerPort", "TriggerType": "rising"}, "S/d": {"type": "UnitDelay", "InitialCondition": "0"}, "S/out": {"type": "EnabledOutport", "InitialOutput": "1"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/trigger", "dport": 1}, {"src": "u", "dst": "S/d", "dport": 1}, {"src": "S/d", "dst": "S/out", "dport": 1}, {"src": "S/out", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 0, "wl": 16, "fl": 8, "ints": [0, 1, 8191, 256, 3902, 8046, 2604, 5745]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, -6, 1, 8, -12]}}}
```

```json
{"design": {"blocks": {"u": {"type": "Inport", "SampleTime": "0.01"}, "c": {"type": "Inport", "SampleTime": "0.01"}, "S/reset": {"type": "ResetPort", "ResetTriggerType": "either"}, "S/i": {"type": "DiscreteIntegrator", "gainval": "0.5", "InitialCondition": "0.5", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "S/reset", "dport": 1}, {"src": "u", "dst": "S/i", "dport": 1}, {"src": "S/i", "dst": "y", "dport": 1}]}, "inputs": {"u": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 1, 4095, 256, -3263, 1413, 809, 1218]}, "c": {"s": 1, "wl": 8, "fl": 0, "ints": [0, 1, 15, 1, 11, -9, 14, -6]}}}
```

能仿真，目前还不能导出。

## 没有写类型的回路

现在很多都能答。被拒答时，消息会点名应在哪个块上写 `OutDataTypeStr`。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "s": {"type": "Sum", "Inputs": "++"}, "z": {"type": "UnitDelay"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "s"}, {"src": "z", "dst": "s", "dport": 2}, {"src": "s", "dst": "z"}, {"src": "z", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## 信号源

`Step`、`Sin`、`PulseGenerator`，各写自己的采样周期。Step 不写 `Before` 和 `After`（从 0 到 1）时能答；写了数值的，试过的都被拒。`Ramp` 不收 `SampleTime`，按模型的固定步长 `hw.FixedStep` 运行；`slope` 为 1、3、0.3 能答，2 被拒。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "k": {"type": "PulseGenerator", "PulseType": "Sample based", "Amplitude": "1", "Period": "4", "PulseWidth": "2", "PhaseDelay": "0", "SampleTime": "0.01"}, "q": {"type": "DataTypeConversion", "OutDataTypeStr": "fixdt(1,16,8)"}, "s": {"type": "Sum", "Inputs": "++", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "k", "dst": "q"}, {"src": "x", "dst": "s"}, {"src": "q", "dst": "s", "dport": 2}, {"src": "s", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## 波形表

`DirectLookupND`，由计数器或整数下标读取；表写成数字，或在 `TableDataTypeStr` 里写明定点类型后写成正弦公式 `sin(2*pi*(0:255)/256)`，由外部下标读取时也可以是别的长度；还能读哪些写法，拒答里会列出。

```json
{"design": {"blocks": {"c": {"type": "CounterFreeRunning", "NumBits": "8", "tsamp": "0.01"}, "t": {"type": "DirectLookupND", "NumberOfTableDimensions": "1", "Table": "sin(2*pi*(0:255)/256)", "TableDataTypeStr": "fixdt(1,16,14)"}, "y": {"type": "Outport"}}, "lines": [{"src": "c", "dst": "t"}, {"src": "t", "dst": "y"}]}, "inputs": {}, "nsteps": 8}
```

## 更多滤波器结构

Discrete Filter 的 `Direct form I`、`Direct form I transposed`、`Direct form II transposed`；Discrete FIR 的 `Direct form symmetric`；Biquad Filter 的 `roundingMode` 和 `overflowMode` 可以同时不同于库默认值。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteFilter", "FilterStructure": "Direct form I", "Numerator": "[0.5 0.25]", "Denominator": "[1 -0.5]", "OutDataTypeStr": "fixdt(1,16,8)"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

能仿真，目前还不能导出。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "BiquadFilter", "BiQuadCoeffs": "[0.5 0.25 0.125 1 -0.75 0.125]", "roundingMode": "Nearest", "overflowMode": "on"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"s": 1, "wl": 16, "fl": 8, "ints": [0, 256, -256, 100, 50, 300, -20, 7]}}}
```

## 浮点

许多 `double` 或 `single` 的平常设计，平常的采样周期。

```json
{"design": {"blocks": {"x": {"type": "Inport", "SampleTime": "0.01"}, "b": {"type": "DiscreteTransferFcn", "Numerator": "[0.1]", "Denominator": "[1 -0.9]"}, "y": {"type": "Outport"}}, "lines": [{"src": "x", "dst": "b"}, {"src": "b", "dst": "y"}]}, "inputs": {"x": {"type": "double", "vals": [0.0, 1.0, -1.0, 0.3, 0.2, 0.1, 2.0, 0.5]}}}
```

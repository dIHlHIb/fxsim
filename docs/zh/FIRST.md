# 第一页：从一件活到一个核对过的设计

[English](../en/FIRST.md)

普通的活只读这一页就够：门限、锁存、计时、计数、滤波、斜坡、简单的回路，一种采样时间。只有回复叫你去看，或者你要用的块不在下面的表里，才去开别的页。

fxsim 像 Simulink 那样计算由定点块组成的设计，并把它写成带核对脚本的 Simulink 模型。这里没有 MATLAB：核对由你的用户来跑。先运行一次 `sh install.sh`；所有命令都在包的文件夹里运行。

## 交出设计之前

- **端口：** 不写 `Port` 时，Inport 和 Outport 的编号就是它们在 `blocks` 里写下的次序，名字就是块的名字。第一次运行之前，就照任务的要求写好这两样。
- **交出之前，拿 `fxexport` 回复里的 `ports` 逐行对照任务：** 编号、名字、类型、宽度、采样时间。不写 `Port` 时，端口的编号就是各个 Outport 在 `blocks` 里写下的次序，Inport 也一样。没有把握的地方写着 `not told`。如果导出的只是脚本（只有 `main.m`），模型里的块叫 `b1`、`b2` 等，`ports` 里两种名字都有。
- **只由常数驱动的输出**，在 Simulink 里采样时间是 Inf，只在 t = 0 记录一次；`fxgraph` 和 `fxexport` 的回复一般会在 `port_warning` 里提醒（有些模块后面漏了，见[已知的限制](../../KNOWN_LIMITS.md#checks-and-port-numbers)，英文）。如果它必须按周期运行，就在每一个 Inport 和通向它的每一个 Constant 上都写 `SampleTime`，值是那个周期（[例子](../en/EXPORT.md#an-output-driven-by-constants)）。定点信号上，中间只有 Gain、Sum、Data Type Conversion、Mux、Demux、Selector 或 Unit Delay 时能答；试过的别的块，如 Bias、Product、Saturation、Abs 和比较，都被拒。

## 一件完整的活

*一个水箱：把水位平滑一下；低于 2 米开泵，高于 5 米关泵；泵连续开了 5 秒就报警。* 把下面存成 `job.py`，运行 `python3 job.py`，再改成你自己的。

```python
import json, subprocess

T = "0.1"                                          # 采样时间，单位秒，所有 Inport 都一样
LEVEL, FINE, COUNT = "fixdt(1,16,8)", "fixdt(1,32,16)", "uint8"
blocks, lines = {}, []

def add(name, type, *sources, **parameters):       # sources 按这个块的输入口次序写
    blocks[name] = dict(parameters, type=type)
    lines.extend({"src": s, "dst": name, "dport": i} for i, s in enumerate(sources, 1))

def ask(tool, request):                            # "fxgraph" 计算，"fxexport" 写出 Simulink 模型
    p = subprocess.run(["python3", "-I", "engine/" + tool], input=json.dumps(request), capture_output=True, text=True)
    r = json.loads(p.stdout)
    if r["status"] != "ok": raise SystemExit("%s at %s: %s" % (r["code"], r["where"], r["message"]))
    return r

add("level", "Inport", SampleTime=T)
# 平滑：y = y + (level - y) / 8
add("diff", "Sum", "level", "y_was", Inputs="+-", AccumDataTypeStr=FINE, OutDataTypeStr=FINE)
add("part", "Gain", "diff", Gain="1/8", ParamDataTypeStr="fixdt(1,16,15)", OutDataTypeStr=FINE, RndMeth="Nearest")
add("y", "Sum", "y_was", "part", Inputs="++", AccumDataTypeStr=FINE, OutDataTypeStr=FINE)
add("y_was", "UnitDelay", "y", InitialCondition="3")
# 锁存：低了就开，一直开到高了为止
add("low", "CompareToConstant", "y", relop="<", const="2")
add("not_high", "CompareToConstant", "y", relop="<=", const="5")
add("stay", "LogicalOperator", "pump_was", "not_high", Operator="AND", Inputs="2")
add("pump", "LogicalOperator", "low", "stay", Operator="OR", Inputs="2")
add("pump_was", "UnitDelay", "pump", InitialCondition="0")
# 计时：泵开着就逐个采样往上数，数到 51（距第一个采样 5 秒）为止，泵一停就回到 0
add("one", "Constant", Value="1", OutDataTypeStr=COUNT)
add("zero", "Constant", Value="0", OutDataTypeStr=COUNT)
add("plus", "Sum", "n_was", "one", Inputs="++", AccumDataTypeStr=COUNT, OutDataTypeStr=COUNT)
add("most", "Saturation", "plus", LowerLimit="0", UpperLimit="51", OutDataTypeStr=COUNT)
add("n", "Switch", "most", "pump", "zero", Criteria="u2 ~= 0", OutDataTypeStr=COUNT)
add("n_was", "UnitDelay", "n", InitialCondition="0")
add("long", "CompareToConstant", "n", relop=">=", const="51")
add("pump_on", "Outport", "pump")
add("alarm", "Outport", "long")
add("smooth", "Outport", "y")

metres = [3.0] * 5 + [1.0] * 80 + [6.0] * 40       # 你自己的测试：每个门限、计时和复位都要碰到
request = {"design": {"blocks": blocks, "lines": lines},
           "inputs": {"level": {"s": 1, "wl": 16, "fl": 8, "ints": [round(v * 256) for v in metres]}}}

out = ask("fxgraph", dict(request, diagnostics=True))
print("warnings:", out.get("warnings", []))
print("overflows:", out["diagnostics"]["summary"])
pump, alarm = out["outputs"]["pump_on"]["bool"], out["outputs"]["alarm"]["bool"]
y = [v / 2 ** out["outputs"]["smooth"]["fl"] for v in out["outputs"]["smooth"]["ints"]]

# 用普通 Python 把同样的规则再算一遍：设计做的是不是用户要的？
state, was, run = 3.0, False, 0
for k, v in enumerate(metres):
    state += (v - state) / 8
    was = state < 2 or (was and state <= 5)
    run = run + 1 if was else 0
    assert (bool(pump[k]), bool(alarm[k])) == (was, run >= 51) and abs(y[k] - state) < 0.001, k
print("as asked at all", len(metres), "samples; pump on at", pump.index(1), "alarm at", alarm.index(1))

e = ask("fxexport", dict(request, name="tank", out="runs/tank"))     # 每次换一个新的 `out`，或者写 "replace": True
print("in", e["out"], "run", e.get("check_batch_command_here", "main.m"))
```

最后两行是 `as asked at all 125 samples; pump on at 10 alarm at 60` 和 `in runs/tank run matlab -batch ...`。

## 六步

1. **先写下用户没说清的地方**（正好等于门限时怎样、第一个采样怎样、两个按钮同时按怎样）以及你怎么定的，交结果时一并说明。
2. **选类型**（见下），画出各块，给 Inport 写上采样时间。
3. **计算**，输入要碰到每个门限、限幅和复位。看 `warnings` 和溢出的次数。
4. **用你自己的另一套算法核对答案**，像上面那样。fxsim 告诉你这些块会算出什么，不告诉你该不该用这些块。
5. **早点导出**，不要等到改完美了再试：有些设计能计算，还不能导出。
6. **把文件夹和命令交给用户。** `PASS`：在这些采样上，Simulink 给出同样的值、类型和时间。还没有人跑过之前，要说明 Simulink 还没有核对过这个设计。如果只写出了 `main.m`，就运行它：它会打印 `PASS` 或 `FAIL`。

## 采样怎么送进去、怎么读出来

| 用户的信号 | `inputs` |
|---|---|
| 已经是整数，小数点后 8 位 | `{"s": 1, "wl": 16, "fl": 8, "ints": [768, -256]}` |
| 真 / 假 | `{"type": "boolean", "ints": [0, 1]}` |
| 小数 | `{"type": "double", "vals": [0.1, 2.5]}`，并且这个 Inport 唯一的一条线接到一个 `DataTypeConversion`，写明类型，`RndMeth` 写 `Nearest`，`SaturateOnIntegerOverflow` 写 `on` |

所有输入的采样个数要相同。回复里，整数和定点输出在 `ints` 下（值 = 整数 / 2^`fl`），真/假输出在 `bool` 下。用小数输入时不统计溢出：范围要自己核对，或者再用整数输入测一次。

## 类型

- `fixdt(1,16,8)`：有符号，16 位，其中 8 位在小数点后，从 -128 到 127.996，每步 1/256。`fixdt(0,16,8)`：无符号。还有 `int8` 到 `uint32`、`boolean`。
- **每个 Sum、Gain、Product、Constant、Switch、Saturation、MinMax、Sqrt 和类型转换都写 `OutDataTypeStr`；每个 Sum 写 `AccumDataTypeStr`；每个 Gain 写 `ParamDataTypeStr`。** 未写类型的数值 Constant 可能让运算变成 `double`，也可能导致拒答。
- 整数部分的位数：要装得下最大的值，求和时每翻一倍多加一位。小数点后的位数：慢的滤波和斜坡要比信号多 8 到 14 位，否则小的变化会被舍入成零。
- **Sum、Gain、Product 和 Data Type Conversion 的定点结果默认向下舍入，溢出时回绕。** 要改就写 `"RndMeth": "Nearest"`、`"SaturateOnIntegerOverflow": "on"`。参数的舍入规则可能不同，请查看回复里的 `parameter_quantization`。Saturation 总是限幅，不接受 `SaturateOnIntegerOverflow`。

## 普通的活会用到的块

| `type` | 输入口，按次序 | 参数 |
|---|---|---|
| `Inport`、`Outport` | | 每个 Inport 写 `SampleTime`，都一样 |
| `Constant` | 没有 | `Value`、`OutDataTypeStr` |
| `Sum` | 每个符号一个 | `Inputs` `"+-"`、`AccumDataTypeStr`、`OutDataTypeStr` |
| `Gain` | 1 | `Gain`、`ParamDataTypeStr`、`OutDataTypeStr` |
| `Product` | 2 | `Inputs` `"2"`；写 `"*/"` 就是第一个除以第二个；`OutDataTypeStr` |
| `UnitDelay` | 1 | `InitialCondition` |
| `Delay` | 1 | `DelayLength`（不写就是 2）、`InitialCondition` |
| `Switch` | 为真时取的、控制、为假时取的 | `Criteria` `"u2 ~= 0"`、`OutDataTypeStr` |
| `CompareToConstant` | 1 | `relop`（`<` `<=` `==` `~=` `>=` `>`）、`const` |
| `RelationalOperator` | 2 | `Operator`，同样这六种 |
| `LogicalOperator` | `Inputs` 个 | `Operator` `AND` `OR` `XOR` `NAND` `NOR` `NOT`、`Inputs` `"2"` |
| `Saturation` | 1 | `LowerLimit`、`UpperLimit`、`OutDataTypeStr` |
| `MinMax` | `Inputs` 个，最多 8 个，三个以上时类型要都一样；更多就几个接起来用 | `Function` `min` 或 `max`、`Inputs` `"2"`、`OutDataTypeStr` |
| `Sqrt` | 1 | `OutDataTypeStr` |
| `DataTypeConversion` | 1 | `OutDataTypeStr`、`RndMeth`、`SaturateOnIntegerOverflow` |

参数的值都写成文本。每个回路里都要有一个 `UnitDelay`、一个 `Delay`，或一个用 Forward Euler 方法的 `DiscreteIntegrator`。

## 可以拼起来用的小件

| 要什么 | 怎么画 |
|---|---|
| 一个门限开，另一个门限关 | 上面的 `pump`：`on = low OR (was AND NOT high)` |
| 只要按下按钮的那一刻，不管按多久 | `x AND NOT x_was`，`x_was` 是 x 的 UnitDelay |
| 一直开着，直到复位 | `on = set OR (was AND NOT reset)`：同时来时 set 优先。`(set OR was) AND NOT reset`：reset 优先 |
| 连续这么久才算；或者结束后再保持这么久 | 前者见上面的 `n`。后者：用 Switch，为真时装入那个数，否则往下数到 0 |
| `en` 为假时保持上一个值 | Switch：信号、`en`、它自己的 UnitDelay |
| 每隔 N 个采样一次 | 从 0 数到 N-1：拿 UnitDelay 与 N-1 比较，相等时 Switch 用 0 代替那个和 |
| 每个采样最多变 d 的斜坡 | 把（目标 - 上一个值）用 `Saturation` 限在 -d..d，再加到 `was`（上一个值）上；d = 速率乘采样时间，小数点后留 22 位左右 |
| 平滑 | 上面的 `y`：每个采样走 1/8，时间常数约为 8 个采样 |
| 最近 N 个采样的平均 | 和 = 上一个和 + x - 延迟 N 个采样的 x，小数点后的位数都与信号相同，就不会漂；再接一个 1/N 的 Gain（N 是 2 的幂时才精确） |

现成的 PI、PID、取余等：[RECIPES.md](../en/RECIPES.md)（英文）。

## 被拒答时

拒绝会给出 `code`、`where` 和要改什么。照 `message` 说的做，不要自己把值算出来顶替。照它改出来的是另一个设计，类型、舍入或时间可能不同：请说明改了什么；有六处提示[不要照做](../../KNOWN_LIMITS.md#do-not-follow-this-advice)（英文）。第一次用 fxsim 的 agent 是在这些地方停下的：

- **定点旁边有 `double`**：小数输入没有直接接到类型转换上。没写类型的 Constant 也算。
- **几种采样时间**：改用一种采样时间，配上“每隔 N 个采样一次”，并在各个 UnitDelay 前面放 Switch。
- **表**：写数字，不写公式，并写 `TableDataTypeStr`；一维表的 `ExtrapMethod` 写 `Clip`。

`ALGEBRAIC_LOOP` 的意思是有一个回路里，UnitDelay、Delay 和 Forward Euler 的 DiscreteIntegrator 一个都没有。

更多（英文）：[哪些会被拒答](../en/REFUSED.md)、[各块](../en/BLOCKS.md)、[已知的限制](../../KNOWN_LIMITS.md)。

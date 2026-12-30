# fxsim：把 Simulink 设计当作数据

[English](../../README.md)

**不用 MATLAB，就能算日常的定点 Simulink 设计。工具用时只要原版的十分之一，内存只要 4%；180 件完整的设计任务，AI agent 用它做对 157 件，用 MATLAB 做对 171 件。** 把设计写成 JSON，fxsim 逐步给出每个输出的值，目标是与 Simulink R2026b 逐位一致。需要时还能写出这个设计的 Simulink 模型，并附上在原版里核对的脚本；有些设计还不能导出。它是给 AI agent 用的，也主要由 AI agent 开发。

## 成绩

**工具用时、处理器时间和内存都远少于 MATLAB，测的 24 对全部如此；** 整场用时有 22 对更短。同一个 AI agent、同样的整件设计任务、同一台 Mac（[怎么测的](WHOLE_JOBS.md)）：

| 24 题的中位数 | 用 fxsim | 用 MATLAB R2026b | fxsim 只需 |
|---|---:|---:|---:|
| 工具运行的时间，含 MATLAB 的启动 | **5.7 秒** | 58 秒 | **10%** |
| 处理器时间 | **4.5 秒** | 74 秒 | **6%** |
| 占用内存的最高值 | **111 MB** | 2,688 MB | **4%** |
| 整场用时，含等模型回复 | **120 秒** | 212 秒 | **56%** |

时间和内存都只算工具本身；fxsim 跑在 Linux 容器里，容器自己的开销不计在内。

**180 件完整的设计任务：用 fxsim 做对 157 件，用 MATLAB 做对 171 件。** 任务种类：计数、控制、滤波、逻辑、类型转换、查表。同一个小模型分别用 fxsim 和 MATLAB 各做一遍，模型费用差不多。用 fxsim 丢的 23 题里，19 题是端口的周期、名字或次序和任务要求的不一样。**按 AI 对这些会话的查阅，没有一题是 fxsim 把数算错。** [完整经过，以及它说明不了什么](WHOLE_JOBS.md)。

**1,953 个小设计与 Mac 上的 Simulink 逐位比对，没有发现不同。** 它们出自围绕 96 种日常用的块写的 2,475 个设计，fxsim 回答了其中 2,055 个。另有 98 个导出模型后，在 Simulink 里通过了核对。[逐块的表](../en/COVERAGE.md)（英文）。

**宁可拒绝，也不猜。** 没有和 Simulink 比过的写法大多拒答，并说明位置、原因，往往还有改写的办法。

**普通的活（门限、计时、计数、滤波、斜坡，一种采样时间）？先读[第一页](FIRST.md)就可以动手：** 里面有一件从头做到尾的活、用得到的块，以及被拒答时怎么办。它没讲到的，再看别的页。

## 开始使用

需要 Python 3.12 或更新版本，而且要是 `PATH` 里排在最前的 `python3`；还需要 C 编译器（clang 或 gcc）；可在 Linux、macOS 或 WSL2 上运行。仿真不需要 MATLAB，不联网，不需要其他 Python 包。解压后进入文件夹：

```sh
sh install.sh
engine/fxgraph < examples/accumulator.json
```

这是一个会回绕的 8 位累加器，小数点后两位，输入 31 和 2。回复里 `outputs.y.ints` 是 `[124, -124]`：31 存成 124，31 + 2 回绕成 -31。整数和定点输出在 `ints` 下，布尔输出在 `bool` 下，浮点输出在 `vals` 和 `hex` 下。

导出 Simulink 模型和核对脚本：

```sh
engine/fxexport < examples/accumulator_export.json
```

它写出 `runs/accumulator/`，里面有模型、输入输出的值和 `check_accumulator.m`。每次导出要换一个新的 `out`。在装有 MATLAB、Simulink 和 Fixed-Point Designer（R2026b）的电脑上，进入那个文件夹运行：

```sh
matlab -batch "r = check_accumulator; fprintf('FXSIM_VERDICT %s\n', r.verdict)"
```

脚本在 Simulink 里跑这个模型，逐个比对值、类型和时间，最后打印 `FXSIM_VERDICT PASS`、`FAIL` 或 `INCOMPLETE`。**交出之前，拿 `fxexport` 回复里的 `ports` 逐行对照任务：** 编号、名字、类型、宽度、采样时间。不写 `Port` 时，端口的编号就是各个 Outport 在 `blocks` 里写下的次序，Inport 也一样。 **请尽早试一次导出**：有些设计能仿真，但目前还不能导出。

## 被拒答时

先看这三处：每个 Constant 都写明 `OutDataTypeStr`；反馈回路里，在消息点名的那个块上写输出类型；读它点名的位置和原因。照拒答的提示改写，可能就成了另一个设计，其中六条提示不要照做（见下面“已知的限制”）：交出去之前请在 Simulink 里核对。

## 限制，以及可以信到什么程度

**这是预览版，代码没有经过人工审阅。正式采用之前，请先把设计拿到 Simulink 里核对一遍**，并先读[已知的限制](../../KNOWN_LIMITS.md)（英文）。

- **答案仍可能和 Simulink 不同。** 它的规则也会放行一些没有人比过的组合。
- **还有做不到的。** 2,475 个小设计里，390 个拒答，4 个答了但没有比对，30 个 Simulink 自己也不运行。剩下的 95 种块里，36 种的设计全部答出，59 种答出五分之四以上（含那 36 种），9 种一个也没答。这些设计是我们自己写的，修改 fxsim 时也已经知道，所以只说明我们做过的范围，不能用来估计你的设计。
- **180 题用的是前一天的候选版，** 它因为我们自己发现的错误在发布前撤下；在交上来的设计里没有找到这些错误。我们事先写下的主张“差距不超过 10 个百分点”，没有得到证明：实际差距是 7.8 个百分点，按事先定的谨慎算法，界限到了 15.7，超过 10。
- **计时只有 24 题，** 用 v0.3.0-preview 的程序重跑，那一遍不判对错。

**在 Windows 上，** 一个没有参与编写引擎的检查者，把 5,143 个在 Simulink R2026b 里录过的设计重新问了 v0.3.0-preview：3,545 个相同，1,398 个拒答，195 个 Simulink 自己会停下，5 个没有录制；**没有一个不同。** 较早的状态还和 18 组设计比过，没有发现不同的答案，有 1 个没有证据，有几组只比了一部分。每组的数字和脚注见 [EVIDENCE.md](../en/EVIDENCE.md)。

随机抽题只能说明常见的情况，照不到每个角落：没有抽到的设计仍可能算错。

这些数字说明不了的：如果输入从没触及某个选项或溢出，就证明不了那个选项是对的；长时间的运行也很少。

## 已知的限制

**页面或拒答里叫你改写成的，是另一个设计**，除非写明数值相同：类型、舍入或时间可能和被拒的那个不同。请说明你改了什么，并在 Simulink 里核对你要交出的那个设计。

- **检查脚本并非样样比到最后一位：** 导出包的检查对输出数值、有无符号、字长、小数位和偏移都精确比较；不是 2 的整数次幂的比例只比到 4 个末位单位以内，采样时间比到 8 个末位单位以内。
- **写了 `Port` 编号、块又换了次序：** 含 Increment、Decrement 或 Math Function `square` / `magnitude^2` 的一些设计会因此被拒（试了 400 个，拒 32 个），这 400 个里没有一个给出别的数值。不写 `Port`，或按信号流向排列各块即可。
- **`double` 和 `single` 以 Windows（x86-64）上的 Simulink 为准。** 在 Apple 芯片的 Mac 上，Simulink 自己的结果也可能差最后一位。64 位整数转成 `single`，Windows 上只舍入一次；向量舍入两次，见于在 Mac 上录的另一些设计。fxsim 对一到三个元素的 Data Type Conversion 按 Windows 的结果作答，并在回复里注明。其他块（增益、求和、乘积、滤波器、积分器、PID、一维查找表、延迟等）取 195 个有答案的设计，含标量和短向量，在 Windows 上与 Simulink 比过，每个数到最后一位都相等。带浮点状态的使能、触发、复位子系统，在 Windows 上只比过内含一个标量 Unit Delay 的（22 个设计，全部相等）；其他浮点状态还没有 Windows 录制。**日常请求里含 `double` 或 `single`、v0.3.0-preview 能答而 v0.2.0-preview 返回错误的，有 218 个只在 Mac 上与 Simulink 比过（比的是输出的数值和类型），在 Windows 上的比较还没有做。**另有 20 个在 Windows 上比过。
- **只在 Mac 上比过。** 这一版比 v0.2.0-preview 多回答的设计，特别是向量、回路以及 `double` 或 `single` 的设计，大部分只和 Apple 芯片 Mac 上的 Simulink 比过；其中只有一小部分问过 Windows 上的 Simulink。请在你要用它的电脑上，把自己设计的核对脚本跑一遍。
- **长短不一的浮点输入：** 没写 `OutDataTypeStr` 的浮点输入，又没给 `nsteps` 或 `stop_time` 时，运行到最短的输入为止，多出来的样点被丢掉，不作提示。请数一数回来的样点数。别的情况下，同一采样时间的输入样点数不同会被拒（`BAD_INPUT`）。
- **六处拒绝的提示会变成另一个设计，数会不同，请不要照做**（数没有算错）：
  - 三个以上输入、小数位数不同的 MinMax：在每个输入前接一个 Data Type Conversion，都转成一种能装下全部输入的类型，这样的设计大多能答，但那是另一个设计：输出类型和舍入可能和原来的不同。
  - 用带符号整数复位 Discrete-Time Integrator：上升沿、下降沿、双沿要在前面放 `>` 的 CompareToZero；提示里的 `~=` 只对 level 对。
  - 小写的 `subtract`、`divide`：请写 `Subtract`、`Divide`；照提示只写 Sum 或 Product 会变成相加、相乘。
  - 向量上的 Biquad：Simulink 默认把它当一帧，不是逐个元素；每个元素各放一个滤波器，数会不同。
  - 二维查表的两个输入类型不同、其中一个是 `uint8`：提示的 `fixdt(1,16,8)` 在输入超过 127 时会回绕。请选能装下整个输入范围的类型。
  - 向量上的 Discrete-Time Integrator，各元素增益不同，又没写 `OutDataTypeStr`：Simulink 按全部增益给所有元素同一个类型；照提示每个元素各放一个积分器，类型会各不相同，数可能不同。请写明 `OutDataTypeStr`：这样试过的 20 个设计，两种做法逐个元素相同。
- **有些回复不统计溢出**：回复的 `overflow` 以 "not counted on this route" 开头时，不代表没有发生溢出。
- **Bus Creator 的 `Inputs`** 只收写成数字的整数，如 `2`；写 `2.0` 会被拒，因为 Simulink 在那里会报错停下。
- **按时间工作的 Pulse Generator** 用的步长由 `Period`、`PulseWidth` 和 `PhaseDelay` 决定，和 Simulink 自动取步长时一样；旁边写的 `SampleTime` 不起作用。回复里的 `source_sample_times` 给出这个步长。
- **最小的那几个 `double` 和 `single` 值**，如 5e-324，转成小数位数为负的类型（如 Data Type Conversion 转成 `fixdt(0,16,-1)`）时还要再缩小，这时会被拒：`RndMeth` 为 Ceiling 时，Simulink 在那里给出的数和本程序的规则算出的不同。转换直接接到 Outport 时，转成 `fixdt(0,16,0)` 照常回答；后面接别的块时会被拒。
- **落在类型边缘的数和负零会被拒**，请照下面改写：
  - 数据是浮点、控制口是定点的 Switch，`Threshold` 不能由控制口的类型精确表示：数据是 `double`、控制口带符号时，写它能表示的整数，如 1。试过的别的写法也都被拒：0.5 这样的小数（即使类型能表示）、无符号的控制口、`single` 数据、`u2 ~= 0`；
  - 从浮点信号进入定点类型的 Saturation，限值不能由输出类型精确表示：接在“定点输入加没写类型的 Constant”的 Sum 后面时，写类型能表示的限值，例如 `fixdt(1,16,8)` 里用 26/256 代替 0.1；信号来自 `double` 或 `single` 的 Inport 时，紧接 Inport 放一个写明定点类型的 Data Type Conversion，这时 0.1 也能答；
  - 输出类型的斜率不是 2 的整数次幂的 Discrete-Time Integrator（例如周期 0.01 时库里默认的类型）的限值：即使正好是整数步，多数设计也会被拒。请把输出类型写成 `fixdt(s,w,f)`；
  - 负零：多种采样时间的设计里的任何参数、浮点 PID 控制器的限值、浮点块里算出来是负零的公式：写 0；
  - `double` 和 `single` 混着相加或相乘，两个 NaN 相遇或 NaN 除以 0，又不在录过的写法之内：先把输入转成同一种浮点类型。
- **浮点 Constant，关于只记录一次的提示：** 周期写在别的块后面，或 Constant 的 `SampleTime` 写 -1 时，fxsim 可能说 Simulink 只记录一次（`simulink_logs_once`、`port_warning`、`ports` 里的 `Inf`），导出的脚本也按这个核对，会报 FAIL；其实 Simulink 每步都记录。办法：把周期直接写在 Constant 上，提示就没有了，Simulink 也每步都记录。经过某些块（例如 Bias）时，`fxexport` 这时会拒绝导出。经过 Abs、Sqrt、Signum、DeadZone、UnaryMinus、Trigonometry 时，该有的提示没有：只由没写时间的 Constant 驱动的输出，在那里也只记录一次。这几种情况，`fxgraph` 给的数都是对的。
- **按时间算的 Pulse Generator，如果它自己的步长不是 1：** 导出的脚本按步长 1 跑，自己的核对会失败，`ports` 里的采样时间也写成 1。`fxgraph` 的回复在 `source_sample_times` 里给出这个步长 h，它给的数是对的。请改写成 `Sample based`：`Period` 和 `PulseWidth` 按 h 数，`SampleTime` 写 h。
- **有些设计能仿真，还不能导出**：请尽早试一次导出。

## 更新与更正

- **这一版新增了什么**：[NEW.md](NEW.md)
- **哪些会被拒答**：[逐块列表](../en/REFUSED.md)（英文），由程序向 v0.3.0-preview 逐项询问得出
- **以前各版的更正**：[CORRECTIONS.md](CORRECTIONS.md)。v0.3.0-preview：有些 Simulink 不肯运行的设计也给了答案；另有四处数值或类型不同：零的正负号，名字写在子系统里面的 Inport，有一个输入没有连线的 Sum，和 Constant 数值的两种形式：`uint8(3)+(1.4-0.9)`（应为 3，fxsim 给了 4）、`int8(1/(-0)^1)`（应为 -128，fxsim 给了 127）。v0.2.0-preview：十五处，其中十四处会给出错误的数或类型、或者该拒的给了答案，而没有警告，用过那一版的请务必看
- v0.1.0 不要再用：它把 0^0.5 算成 1，且没有警告

## 它不做什么

不运行 MATLAB 脚本，也不支持 MATLAB Function 块；没有连续模块、变步长和图形界面。本项目与 The MathWorks, Inc. 无关。

## 页面

中文页面只有这一页、[第一页](FIRST.md)、[新增内容](NEW.md)、[180 道完整任务](WHOLE_JOBS.md)、[PID 能答什么](PID.md)和[更正](CORRECTIONS.md)。其余参考页面是英文的，入口见 [README.md](../../README.md#pages)。许可证：MIT，见 [LICENSE](../../LICENSE)。

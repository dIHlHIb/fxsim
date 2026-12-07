# fxsim v0.1.0

fxsim is an independent rewrite of a subset of the fixed-point DSP design workflow in MathWorks Fixed-Point Designer and Simulink. Claude and Codex did most of the development. With fxsim, an agent can write fixed-point arithmetic, build a discrete model, try word lengths and export a candidate for a final check in the original tools.

Much of the interface of industrial design software was designed for an engineer at a workstation. We wanted an agent to be able to try a change, inspect its result and retry on its own. With familiar commands, machine-readable results and a small local process for each run, several agents can explore different designs on the same machine. The goal is to fit more design iterations into a day, shorten development cycles and let engineers finish more designs. The measurements below show how far this first version gets.

## At a glance

- **Reliable where it answers.** On a fresh, sealed sample scored by native MATLAB/Simulink, fxsim answered 8,530 items with 0 wrong answers and did 92.6–94.8% of the items correctly; known differences, such as the sign of a zero result, are listed under Known limits. A configuration it has not verified is refused with a code, location and reason rather than answered, and every export ships with a checker that replays it in MATLAB/Simulink.
- **Faster tool calls.** In a 40-task exam, on the 37 tasks both arms solved, tool execution took 198 s with fxsim against 432 s with MATLAB. On two small designs, the median time to a checked result with one worker was 0.052–0.080 s, against 0.073–0.398 s for a warm MATLAB session (v0.1-preview build; later speed-ups are listed under "Against the previous build").
- **Light on hardware.** In the same exam, the median peak memory per task was 34 MB against 1,060 MB, and child-process CPU time was 186 s against 879 s, so several agents can explore designs on one machine at the same time.
- **Familiar to agents.** For supported scripts, write the same `fi`, `fimath` and `numerictype` code and Simulink commands, and run the same `.m` file with `fxsim-matlab -batch`. An agent given only the documentation solved 37 of 40 new tasks with 0 wrong answers (MATLAB/Simulink: 40 of 40).
- **Not yet faster end to end.** Refused requests cost an agent extra turns, so the paired median end-to-end time of the fxsim arm was 1.10 times the MATLAB time: model-building tasks were faster (0.74 times) and export tasks much slower. See [Measured results](#measured-results).

## Measured results

**Correctness.** We measured the engine on a fresh, sealed sample of designs and tasks. The scoring ran native MATLAB/Simulink and involved no language model. The measured engine was an earlier build of this release; the release copy re-ran every engine request of the formal sample, 19,272 in all (its 9,699 designs, each on the Python and C backends where they were run), and every response was bit-identical to the scored one. An item counts as correct only if fxsim's answer matches the native result; a refusal counts as not correct. Lower bounds are one-sided 97.5% confidence bounds.

| Set | Correct | Rate | Lower bound |
|---|---:|---:|---:|
| Basic blocks, census of configurations | 2,178 / 2,317 | 94.0% | 93.0% |
| Basic blocks, tasks | 2,031 / 2,193 | 92.6% | 91.4% |
| High-frequency blocks, census of configurations | 2,055 / 2,167 | 94.8% | 93.8% |
| High-frequency blocks, tasks | 2,197 / 2,329 | 94.3% | 93.3% |

No item in any set was answered wrongly; every item not counted as correct was refused or left unanswered, in whole or in part (for 67 basic and 2 high-frequency items the answer given matched the native result, but the promised second backend or the export refused). Our release thresholds were at least 90% for basic blocks, at least 80% for high-frequency blocks and at most 0.1% wrong answers per tier; all were met (basic blocks: 4,276 answered items, 0 wrong; high-frequency blocks: 4,254 answered items, 0 wrong; upper 97.5% bound on the wrong rate 0.086% and 0.087%). Output sample times of single-rate designs were checked separately through native replay of their exports: for all 7,657 such designs the values in the export equal the scored answer, and every passing export check compares the times.

**An agent new to fxsim.** Claude Sonnet 5.5 received sealed tasks with only the documentation and skill files, and up to 60 turns per task; a native MATLAB replay graded every answer. The other arm gave the same agent MATLAB/Simulink. Neither arm gave a wrong answer in either exam.

| Exam | fxsim solved | MATLAB/Simulink solved | Tool execution, tasks both solved | End to end, paired median |
|---|---|---|---|---|
| 20 tasks | 19 (17 within 40 turns) | 20 | 102 s against 197 s (19 tasks) | 1.10 times the MATLAB time |
| 40 new tasks, written by an independent author; warm MATLAB sessions | 37 (35 within 40 turns) | 40 | 198 s against 432 s (37 tasks) | 1.10 times the MATLAB time |

In the 40-task exam, the median peak memory per task was 34 MB with fxsim against 1,060 MB with MATLAB, and child-process CPU time was 186 s against 879 s. That exam was re-graded independently on a second host with native MATLAB/Simulink: all 40 fxsim final answers and 6 of the MATLAB answers, 46 grades in all, each identical to the first grading.

The tools ran about twice as fast with fxsim, but end to end the fxsim arm was not faster: refused requests cost the agent extra turns. Model-building tasks were faster with fxsim (0.74 times the MATLAB time); export tasks were much slower. End-to-end time depends on how often an agent runs into a refusal.

### Simulation time and memory on two small designs (v0.1-preview build)

We ran the v0.1-preview build of fxsim (2026-11-24) and MATLAB/Simulink on one Apple M4 Mac. We tested two single-rate designs, a 128-sample Unit Delay and a 15-tap FIR filter with 4,096 samples. Each ends in a fixed-point conversion. The repeat workload ran the same 12-bit output eight times. The sweep used the same input and changed the output conversion from 9 through 16 bits, once per width.

Each table entry is **correct results per second** for one batch of eight requests, shared among the indicated number of workers. Timing ran from batch dispatch through verification of the last result. We checked the output type and every stored integer against an independent integer reference. All 288 timed outputs passed, as did six separate smoke checks. Each configuration ran once, so run-to-run variation is unknown.

fxsim started a fresh `fxgraph` process for every request. Warm MATLAB kept one session per worker, loaded the model and completed a checked warm-up before timing. It used Fast Restart for repeats and `set_param` plus `sim` for the sweep. Cold MATLAB started a new session for each request, with startup and model loading inside the timed interval. All arms used normal operating-system file caches.

| Design | Workload | Workers | fxsim | Warm MATLAB | Cold MATLAB |
|---|---|---:|---:|---:|---:|
| Unit Delay | Repeat | 1 | 18.39 | 10.56 | 0.055 |
| Unit Delay | Repeat | 2 | 24.47 | 15.58 | 0.068 |
| Unit Delay | Repeat | 4 | 34.74 | 18.73 | 0.093 |
| Unit Delay | Sweep | 1 | 17.90 | 4.25 | 0.045 |
| Unit Delay | Sweep | 2 | 23.32 | 6.01 | 0.065 |
| Unit Delay | Sweep | 4 | 40.57 | 9.54 | 0.101 |
| FIR | Repeat | 1 | 18.71 | 12.23 | 0.037 |
| FIR | Repeat | 2 | 20.87 | 14.65 | 0.063 |
| FIR | Repeat | 4 | 41.61 | 20.49 | 0.110 |
| FIR | Sweep | 1 | 11.90 | 2.49 | 0.042 |
| FIR | Sweep | 2 | 20.20 | 3.54 | 0.057 |
| FIR | Sweep | 4 | 38.77 | 10.53 | 0.111 |

With one worker, the four design/workload combinations gave the following ranges of median request latency. The memory and CPU ranges cover all three worker counts.

| Measurement | fxsim | Warm MATLAB | Cold MATLAB |
|---|---:|---:|---:|
| Median time from request dispatch to checked output, one worker | 0.052–0.080 s | 0.073–0.398 s | 16.42–24.52 s |
| Largest single child process peak RSS in each batch | 36.2–38.1 MB | 1.86–2.30 GB | 1.86–2.28 GB |
| Total child-process CPU time per eight requests | 0.40–0.85 s | 21.92–199.73 s | 173.75–377.53 s |

CPU time covers each child process from startup to exit, including the warm sessions’ setup and warm-up. With four workers, peak sampled RSS summed over the benchmark’s process groups was 6.73–7.37 GB for warm MATLAB and 7.35–8.15 GB for cold MATLAB (decimal units). The 100 ms sampler captured at most one timed fxsim sample per four-worker batch, too few to estimate its concurrent memory use.

These timings cover simulation and output checking on the two designs, with the 2026-11-24 preview build. The speed work came after it: on the benchmark workloads under "Against the previous build", this release runs 3–29 times faster than the earlier build measured there (the optimizer 1.0–8.7 times).

### Against the previous build

We compared this release with the earlier build of this release used for the correctness measurement above, using the same benchmark on two hosts; both builds produced byte-identical outputs. Each figure is this release's speed-up on one workload; do not multiply figures across workloads. Other work shared the hosts during parts of the runs; ratios are paired on the same host.

| Workload | x86 (Ryzen 9 7940H, WSL2) | Mac (Apple M4, 24 GB) |
|---|---|---|
| Single request | 4.5–4.6x | 3.2–5.2x |
| README scripts | 3.2–11.9x | 3.5–6.3x |
| Word-length sweep | 3.7–11.5x | 3.6–10.4x |
| NCO with diagnostics | up to 26.7x | up to 29.4x |
| Export | 3.8–11.5x | 4.2–6.0x |
| Optimizer | 1.0–4.1x | 1.1–8.7x |
| Throughput, 8 clients | 21.4/s against 1.78/s | 35.1/s against 2.84/s |

## Using MATLAB code

**If you already write MATLAB, the workflow for supported scripts is essentially the same.** Write `fi`, `fimath` and `numerictype` expressions or use Simulink commands such as `new_system`, `add_block` and `sim`. Run the same `.m` file with `fxsim-matlab -batch`. This dedicated wrapper is still rough. It supports a subset of MATLAB and flat, discrete models. We are sharing the first version early so people can try it while we improve the interface and expand the engine.

The batch interface can read and write selected numeric variables in Level 5 MAT files, run scripts with interleaved local functions, and flush redirected text output as each line is printed. Supported flat models carry output sample times through export. [Batch examples and limits](skill/fxsim/MATLAB.md)

## Try the same code with fxsim

Clone the repository and open a shell in its root directory. fxsim runs on macOS and Linux. The build uses Python 3, its standard library and the system Clang C99 compiler. MATLAB is required only for the independent native replay; exported models and check scripts are written for MATLAB R2026b. From the repository root, run the following commands. On a Linux system without `shasum`, check the files with `sha256sum -c MANIFEST.sha256` instead.

```sh
shasum -a 256 -c MANIFEST.sha256 && sh engine/build.sh
export PATH="$PWD/engine:$PATH"
mkdir -p runs/entry-demo
cd runs/entry-demo
```

### An eight-bit accumulator

Save this function as `accumulate_frame.m`. It adds 31 and 2 using a signed eight-bit accumulator with two fractional bits. Under wrap arithmetic the result is −31, stored as the integer −124.

```matlab
function y = accumulate_frame(x)
T = numerictype(1,8,2);
F = fimath('RoundingMethod','Floor','OverflowAction','Wrap', ...
           'SumMode','SpecifyPrecision','SumWordLength',8,'SumFractionLength',2);
u = fi(x,T,F);
y = fi(0,T,F);
for k = 1:numel(u)
    y(:) = y + u(k);
end
end
```

Check all eight bits. The command prints `10000100`.

```sh
fxsim-matlab -batch "y=accumulate_frame([31;2]); assert(strcmp(bin(y),'10000100')); disp(bin(y));"
```

### Build, simulate and save a model

Save this script as `delay_demo.m` in the same directory. It connects an input to a Unit Delay and an output, applies three samples half a second apart, and checks both the values and the times before saving the model.

```matlab
m='delay_demo';
new_system(m);
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep','0.5','StopTime','1',...
    'SaveOutput','on','SaveTime','on','SaveFormat','Dataset','ReturnWorkspaceOutputs','on');
add_block('simulink/Sources/In1',[m '/x'],'OutDataTypeStr','fixdt(1,8,2)','SampleTime','0.5');
add_block('simulink/Discrete/Unit Delay',[m '/d'],'InitialCondition','0');
add_block('simulink/Sinks/Out1',[m '/y']);
add_line(m,'x/1','d/1','autorouting','on');
add_line(m,'d/1','y/1');
ds=Simulink.SimulationData.Dataset;
ds=ds.addElement(timeseries(fi([1;-2;3],1,8,2),(0:0.5:1)'), 'x');
set_param(m,'LoadExternalInput','on','ExternalInput','ds');
out=sim(m);
sig=out.yout.getElement(1).Values;
assert(isequal(double(sig.Data),[0;1;-2]));
assert(isequal(sig.Time,[0;0.5;1]));
save_system(m,[m '.slx']);
close_system(m,0);
```

```sh
fxsim-matlab -batch "run('delay_demo.m');"
```

The expected output values are `[0;1;-2]` at times `[0;0.5;1]`. The command writes `delay_demo.slx`, `delay_demo_io.json`, `delay_demo_manifest.json` and `check_delay_demo.m`. To check this export, bring all four files to a host with licensed MATLAB, Simulink and Fixed-Point Designer. From their directory, run

```sh
matlab -batch "check_delay_demo;" > native-check.log 2>&1 && grep -Fx 'PASS delay_demo flat model output replay' native-check.log
```

The checker compares the saved model's output types, sample times and stored bits with the expected values. A successful check produces the exact line shown in the command. For the supported script forms and model settings, see the [MATLAB syntax guide](skill/fxsim/MATLAB.md) and the [Python API guide](skill/fxsim/PYTHON.md).

### Explore word lengths

For a three-tap FIR filter, the quickstart supplies the design, the eight expected samples and the commands to simulate, search word lengths and export the result. From the repository root, create `runs/qs/` and follow section 3. The JSON tools report outputs and diagnostics that an agent can read directly. [FIR quickstart](skill/fxsim/QUICKSTART.md#3-the-command-chain-simulate-optimise-export-check-in-simulink)

After the export, run the native check from the repository root on a licensed host. Read the checker's verdict. On macOS, MATLAB can return process status 0 after a failed model check.

```sh
(cd runs/qs/fir3 && matlab -batch "check_fir3;") | python3 -I docs/en/read_verdict.py fir3 --package runs/qs/fir3
```

The reader requires one matching `PASS` record. For `FAIL`, inspect `reason` and `first_diff`. For `INCOMPLETE`, inspect `reason`. A missing record leaves the model unverified. [Export guide](docs/en/EXPORT.md)

## Known limits and verification

- The wrapper supports selected `fi` operations and flat fixed-step models. General MATLAB programs, interactive sessions and arbitrary third-party SLX edits are outside its current scope. For graph support, check the block, parameter and type combination you need. [Block and graph reference](docs/en/GRAPH.md)
- The sign of a zero result can differ: fxsim shows `0` where MATLAB may show `-0` for a `fi` product of zero and a negative operand, a `fi` sum that rounds to zero from below, and a subscripted assignment that rounds with `Round` or writes into an unsigned target.
- Most error and display messages are fxsim's own English wording; a few common MATLAB run-time messages are given in MATLAB's words so that scripts behave the same. Errors carry MATLAB's error identifiers, such as `MATLAB:badsubscript`. Match on the identifier, not on the message text. Numeric JSON spellings can differ from MATLAB. Use the numeric value for comparisons that require binary64 precision.
- A configuration that fxsim has not verified against MATLAB/Simulink is refused with a code, location and reason rather than answered. Some refusal reasons can be inaccurate and some diagnostics can be missing. Preserve the request when reporting a refusal.
- When the output quantisation step reaches the requested tolerance, the lookup-table optimiser places breakpoints without an error margin and can miss a feasible table. Treat a failed search in this case as inconclusive.
- On Apple silicon, tests against Simulink found differences in floating-point NaN sign bits after 0/0, subtraction with a NaN, Unary Minus and Abs of a negative NaN. MinMax can also select a different zero sign on a +0 / −0 tie. These cases concern single and double signals. Verified export supports selected fixed-input lookup graphs with an inherited double result. Other floating-point designs are refused.
- Exported models number input and output ports separately in declaration order; an explicit `Port` reserves that number. When reading `yout` by index or assembling an external Dataset, use the order in the package manifest. Exports use typed root Inports with `Interpolate=off`; after the final external sample a root input supplies zero. To replay a held value, extend the series through StopTime at the input period.
- With an inherited root input rate and automatic fixed step, the stimulus spacing and the saved model's native clock can differ. Set an explicit Inport SampleTime and a compatible FixedStep. For a native replay, declare each root Inport `OutDataTypeStr`: Simulink can compile an inherited root to double even when the external Dataset contains fixed-point samples. A model is saved only after a verified replay.
- Every export ships with its own checker, which compares the saved model's output types, sample times and stored bits with the values fxsim computed and rejects a package whose expected values were altered. Run the checker supplied with your own export to verify its inputs and outputs.

The self-contained FIR is the recommended starting point. Some other manual examples use external models. [Agent guide](docs/en/AGENT_GUIDE.md) · [Worked examples](docs/en/WORKED_EXAMPLES.md)

## Changes since v0.1-preview

**Faster.** Speed work done after the formal measurement makes simulation requests, model scripts, word-length sweeps, exports and diagnostics several times faster than the measured build; the table under "Against the previous build" gives the factors per workload. The two builds in that comparison produced byte-identical outputs.

**Fixed.** These defects were present in v0.1-preview and are fixed in this release:

- MATLAB scripts under `fxsim-matlab`: a file in the current folder with a built-in's name now takes precedence as in MATLAB; functions in `private/` folders and class-folder methods resolve as in MATLAB; a local function parameter named `nargin` or `nargout`, `varargin` that was not a cell array, repeated parameter names, and an empty loop variable now behave as in MATLAB; `floor(-0)`, `min` / `max` with NaN, `if` on NaN, `printf`-style formats and integer constructors now match MATLAB.
- In long loops, a built-in such as `double`, `sqrt` or `mod` that the script later assigns as a variable, or that a closure captured, was still called as the built-in; such scripts now give MATLAB's result or error.
- A complex Unit Delay whose initial condition is not exact in its type ended in an internal error; it is now refused with the block and parameter named.
- The checker written next to a saved model needed MATLAB with Java; it now also runs on MATLAB without Java.

**New.** Both coverage tiers now meet the coverage and wrong-answer thresholds of the formal assessment (see "Measured results"). The refusal-reason and diagnostics checks, where the preview's high-frequency tier failed, were not repeated for this release. Refusals count as not correct. Of the formal sample's 19,272 engine requests, 2,358 were refused with a code, the same on the release build; of its 9,006 scored items, 545 were not correct. The stated refusal reasons were not checked against native MATLAB/Simulink. Exported models record each output's sample time in the package manifest. `fxsim-matlab` reads and writes selected numeric variables in Level 5 MAT files and runs scripts with interleaved local functions. fxgraph accepts a JSONL batch of independent requests and answers each on its own line.

**Known difference.** The sign of a zero result can differ: fxsim shows `0` where MATLAB may show `-0` for (1) a `fi` product of zero and a negative operand, (2) a `fi` sum that rounds to zero from below, and (3) a subscripted assignment that rounds with `Round` or writes into an unsigned target.

## Development and licence

Claude (Anthropic) contributed implementation and coordination. Codex (OpenAI) contributed the MATLAB-style interface, independent review, evaluation tools and packaging. The team wrote fxsim from scratch and checked its behaviour against input/output observations from licensed native tools. One numeric routine, the real fractional power, adapts Sun fdlibm. [Third-party notice](NOTICE)

We plan to improve compatibility, broaden the supported designs and make the wrapper easier to use. The same approach may extend to related engineering software. fxsim is distributed under the MIT License. MATLAB and Simulink are MathWorks trademarks. fxsim is an independent project. [Licence](LICENSE) · [Trademark notice](NOTICE)

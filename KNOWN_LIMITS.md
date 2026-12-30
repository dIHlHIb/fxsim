# Known limits

What fxsim does not support it refuses, with a code and the place. This page lists what can surprise you although a run succeeded, and the refusals met most often. A measured set is no proof for every design: replay yours in Simulink.

**What a page or a refusal tells you to write instead makes another design,** unless it says that the values are the same: types, rounding or timing can differ from the one that was refused. Say what you changed, and replay the design that you hand in.

## A run succeeds, but note this

1. **Inputs of the same sample time** need the same number of samples; else they are refused (`BAD_INPUT`). With several rates give each input samples up to `stop_time` at its own sample time: without `stop_time` the run can stop at the input that ends first. Look at `t` of each output. Exception: floating-point inputs without a written `OutDataTypeStr`, with neither `nsteps` nor `stop_time`: the run ends with the shortest input and the samples beyond it are dropped, without a word. Count the samples you get back.
2. **`double` and `single`: Simulink on Windows (x86-64) is the reference.** Simulink itself can give another last bit on a Mac with Apple silicon. A 64-bit integer turned into `single` is rounded once on Windows; in vectors, rounding twice was seen in the recordings made on a Mac, of other designs. fxsim answers a Data Type Conversion of one to three elements as Windows does and says so in the reply. Beyond this case, 195 answered designs with scalars and short vectors were compared with Simulink on Windows, and every value was equal to the last bit (a NaN counts as a NaN): Abs, Delay, Demux, the discrete filters, integrators and PID controllers, 1-D tables, Gain, MinMax, Mux, Product, Relational Operator, Saturation, Selector, Sum, Switch, Unary Minus, Unit Delay, conversions. Enabled, triggered and resettable subsystems with floating-point states: compared on Windows only with one scalar Unit Delay inside (22 designs, all equal); other floating-point states in them have no Windows recording yet. **Of the everyday requests with `double` or `single` in them that this version answers and for which v0.2.0-preview returned an error, 218 were compared with Simulink on a Mac only, output words and types: there the comparison on Windows is still to come.** 20 others were compared on Windows. A floating-point Inport drawn into two or more lines was recorded on a Mac. A floating-point answer has the Outports only, each value as `vals` and as its exact bits in `hex`.
   **Overflows are not counted everywhere:** where `overflow` in the reply begins with "not counted on this route", it does not say that none happened.

   **Compared on a Mac only.** What this version answers beyond v0.2.0-preview, vectors, loops and `double` or `single` designs above all, was compared for the most part with Simulink on a Mac with Apple silicon. Simulink on Windows has been asked about a small part of them only. Run the check of your own design on the computer where you will use it.

3. **A caution: do not name an exported model like a MATLAB function** (`simulink`, `sum`, `sin`). The export writes it, but in MATLAB the two names meet.
4. **An output with `slope` in the reply:** its value is the stored integer times `slope`, not the integer divided by 2^`fl`. An integrator without a written output type gives it where gain times step is no power of two.
5. **A time-based Pulse Generator** runs at the step that Simulink takes from `Period`, `PulseWidth` and `PhaseDelay` when the fixed step is left to it. A `SampleTime` written beside them has no effect. The reply names the step in `source_sample_times`.

## Do not follow this advice

Five refusals give advice that makes another design with other values. No number is wrong; do not follow these:

- **A MinMax of three or more inputs with unlike fractions:** a Data Type Conversion before each input into one type that holds them all is answered in most such designs, but it is another design: its output type and its rounding can differ from those of the original.
- **A signed integer as the reset of a Discrete-Time Integrator:** put a CompareToZero with `>` in front for rising, falling and either; the advised `~=` is right for level only.
- **Types `subtract` and `divide` in small letters:** write `Subtract` and `Divide`; a plain Sum or Product, as advised, adds or multiplies.
- **A Biquad on a vector:** Simulink's default treats it as one frame, not element by element: one filter for each element gives other values.
- **A 2-D Lookup Table whose two inputs have different types, one of them `uint8`:** the advised `fixdt(1,16,8)` wraps for inputs above 127. Choose a type that holds the input's whole range.

## Numbers at the edge of a type, and minus zero

These are refused. Write instead:

- the `Threshold` of a Switch with floating-point data and a fixed-point control, where the control's type does not hold it exactly. With `double` data and a signed control type write a whole number that the type holds, such as 1. Every other form tried was refused too: a fraction such as 0.5 even where the type holds it, an unsigned control, `single` data, `u2 ~= 0`;
- a limit of a Saturation from a floating-point signal into a fixed-point type, where the output type does not hold it exactly. Behind a Sum of a fixed-point input and an untyped Constant write a limit that the type holds: 26/256 instead of 0.1 for `fixdt(1,16,8)`. Where the signal comes from a `double` or `single` Inport, put a Data Type Conversion with a written fixed-point type directly behind the Inport; then 0.1 is answered too;
- a limit of a Discrete-Time Integrator with an output type whose slope is no power of two (the library's type at a period such as 0.01): refused in most designs, even where the limit is a whole number of steps. Write an output type `fixdt(s,w,f)`;
- minus zero: any parameter in a design of several sample rates, a limit of a floating-point PID controller, a formula in a floating-point block whose result is minus zero: write 0;
- a Sum or Product of `double` and `single` signals in which two NaN meet, or a NaN is divided by 0, beyond the recorded forms: convert the inputs to one floating-point type first.

## What is refused

[REFUSED.md](docs/en/REFUSED.md) lists it block by block, made by asking this version. The reply names the code, the place and the reason.

**Simulated, but not exported:** some designs are answered by `fxgraph` and refused by `fxexport`. Ask for the export early. Known: a Discrete PID Controller on fixed-point signals is exported with `"mode": "script"` only, and some of its forms not at all; some designs with a Discrete-Time Integrator.

**Tables made of formulas, PID blocks, several rates and conditional parts** are answered in narrow forms: see [what is new](docs/en/NEW.md).

## Checks and port numbers

- **`Port` written and the blocks in another order.** Some designs with Increment, Decrement or a Math Function `square` / `magnitude^2` are answered as written, but refused when their Inports or Outports carry `Port` numbers and the blocks stand in another order in the request: 32 of 400 tried. It was never another value. Leave `Port` out, or put the blocks in signal order.
- **An output driven by constants alone** is logged by Simulink once, at t = 0. The check script accepts that one sample for all steps, and only where the script itself marks the output so (`once`). The reply of `fxgraph` names such outputs in `simulink_logs_once`.
- **Floating-point Constants, the note about one sample.** Where the period is written behind another block, or the Constant has `SampleTime` -1, fxsim can say that Simulink logs the output once (`simulink_logs_once`, `port_warning`, `Inf` in `ports`), and the exported script checks for that and fails; Simulink logs every step. The way out: write the period at the Constant itself; then the note is gone and Simulink logs every step. Behind some blocks, a Bias for example, `fxexport` then refuses the design. Behind Abs, Sqrt, Signum, DeadZone, UnaryMinus and Trigonometry the note is missing where it should stand: an output driven only by a Constant without a time is logged once there too. The values of `fxgraph` are right in all of these.
- **A time-based Pulse Generator whose own step is not 1:** its exported script runs at step 1 and fails its check, and `ports` gives the sample time 1. The reply of `fxgraph` names that step h in `source_sample_times`; its values are right. Write the pulse `Sample based`: `Period` and `PulseWidth` counted in steps of h, `SampleTime` h.
- **A floating-point loop with written port numbers:** its check passed in Simulink as written. That it also stops a changed value was tried for the other kinds of check, not for this one.
- **Not everything is compared to the last bit.** A package's check compares output values, sign, word length, fraction length and bias exactly, but the slope of an output type that is no power of two only to 4 units in the last place, and sample times to 8 ([EXPORT.md](docs/en/EXPORT.md)).
- **Vectors at an output, logged with time first.** The check scripts read a logged output of several lanes with time as the last dimension, as Simulink gave it in every recording there is. Not all of them read the series' own mark `IsTimeFirst`. If a Simulink version or setting ever logged such an output with time first, a script could take lanes for samples; with data built so by hand one check passed. Simulink was never seen to do it.
- **`period` and `t` are often missing** from the reply of a design of one rate. That does not mean a period of 1: it is the one your request states.
- **The general check script** compares values, types and times of the outputs. It does not compare warnings or settings, and its PASS says so. `Tag` and `Description` are not written into a script.
- **A feedback loop of fixed-point or integer signals in which no block writes a type** is refused where values of unlike types enter it, and also where a block behind the loop writes its output type and unlike types stand outside the loop (a boolean that only controls does not count): write `OutDataTypeStr` at one block of the loop. Such loops of `double` or `single` signals are answered (compared on a Mac, not yet on Windows).
- **Feedback loops of vectors** are answered only in part. On fixed-point signals one with a Sum that is not exact is refused: write at the Sum an `OutDataTypeStr` that holds both inputs exactly and leave `AccumDataTypeStr` out, or draw one loop for each element. A loop through a Math Function is refused, of single values too.
- **A recursive filter directly behind a Math Function** `square`, `magnitude^2` or `reciprocal` is refused where the Math Function has `OutDataTypeStr` `Inherit: Inherit via internal rule`: write its type, such as `fixdt(1,32,16)`.
- **A Discrete PID Controller** on fixed-point signals is exported with `"mode": "script"` only, and not in every form that is calculated. Refused are, for example, types written at single inner fields (such as `PGainOutDataTypeStr` alone), and some forms at 0.01 s: `I` with no type written, `PI` with limits and `Precision` `fixdt(1,16,8)`. Ask fxexport.
- **A Data Type Conversion or a Constant that inherits its type from behind** (`Inherit: Inherit via back propagation`, the library value of the conversion) is refused in a design with a `single` signal: write `single` or `double` in its `OutDataTypeStr`.
- **Block names with a blank**, such as `Unit Delay1`, get some designs refused, mostly in `double` or `single` or with several rates; the message then does not name the cause. Write `UnitDelay1`.
- **A Repeating Sequence Stair** with an integer or `fixdt` type ends with `INTERNAL`. Leave the type `double` and put a Data Type Conversion behind it, or feed the values through an Inport.
- **A vector into a Discrete-Time Integrator** without a written output type, in every method: on fixed-point signals it is mostly refused where a gain times the step is no power of two, also with one gain for all elements; write `OutDataTypeStr`. On `double` and `single` signals one gain for all elements was answered, unlike gains were refused. Or draw one integrator for each element. With unlike gains Simulink reckons the vector by one precision for all its elements, so an element can get other values there than the same element drawn alone (compared on a Mac; not yet on Windows).
- **`Inputs` of a Bus Creator** is taken as a whole number in digits, such as `2`: written `2.0` it is refused, for there Simulink stops with an error.
- **The smallest `double` and `single` values there are**, such as 5e-324, are refused where a type with a negative fraction length scales them down still further, as `fixdt(0,16,-1)` does at a Data Type Conversion: with `RndMeth` Ceiling Simulink gave another number there than the rule would. Into `fixdt(0,16,0)` they are answered where the conversion drives an Outport directly; before other blocks they are refused.
- **Formulas in a parameter** are read only in the forms that were compared with Simulink, such as `0.9*cos(2*pi*(0:255)/256)` or `(0:16)*0.25`. `linspace`, `round`, `0:0.1:1` or a number times a list are refused: write the numbers.
- **A caution, not a finding: `sin`, `exp`, `log` and the like** come from your machine's own library. The last bit of a floating-point result could therefore differ from Simulink's.

## Platforms

- **Linux** was tested in Ubuntu 24.04 under WSL2 on Windows, on x86-64. **macOS on Apple silicon** is tested less.
- fxsim's own folder must be writable: by default exports and logs go into its `runs/`. An export may name another new folder inside it; three [environment variables](docs/en/ENGINE.md#environment-variables) can move fxgraph's logs elsewhere.
- The strict check of a request guards against mistakes. It is no security boundary.

# Corrections of published versions, by name

## What v0.3.1-preview changes in v0.3.0-preview

Four places were found where fxsim gave other values than Simulink, or another type, without saying so: the sign of a zero at a Saturation, an Inport named as if inside a subsystem, a Sum with an input that has no line, and a Constant's value written in one of two forms: `uint8(3)+(1.4-0.9)`, which is 3 (fxsim gave 4), and `int8(1/(-0)^1)`, which is -128 (fxsim gave 127) (the first five points). Apart from them, fxsim answered some designs that Simulink refuses to run; look here if you wrote one of these settings.

- Saturation in double or single whose two limits are zeros of unlike sign, such as `UpperLimit` `-0` and `LowerLimit` `0`: an input of zero gives the upper limit in Simulink, with its sign; earlier versions gave the lower one. In a design of several sample rates one zero limit was enough: an input of `-0` at a limit of `0` stayed `-0`, where Simulink gives `0`. Of designs of one rate, all 36 such pairs of limits we tried came out so, and none of 60 other Saturations with a zero limit; of the other blocks where two zeros meet, those we tried agree.
- An Inport or Outport whose name stands inside a subsystem, such as `A/v`, is refused by `fxgraph` now, as `fxexport` did. fxgraph took the samples of such an Inport as if it stood at the top level, and every value after it was reckoned with them; in Simulink an Inport inside a subsystem that nothing feeds gives 0. Name it without a slash and draw the line to the block inside.
- A Sum with an input that has no line is refused in two forms, where its type hangs on that input: input 1 open, `AccumDataTypeStr` `Inherit: Same as first input` and a written `OutDataTypeStr`; or either input open, the accumulator left to the internal rule and `OutDataTypeStr` `Inherit: Same as accumulator`. Earlier versions took the type of the other input: of 26 designs of the first form 5 had other values than Simulink, of 20 of the second 4 had another type. The reply said that the input counts as 0, not that a value or type can differ. Connect a Constant 0 of a written type, or write `AccumDataTypeStr`; the values can differ with the type you choose. The other 399 Sums with an open input that we compared were equal, and are answered as before.
- A Constant whose `Value` is an expression with an integer class: `uint8(3)+(1.4-0.9)`, a sum one step below a half, was rounded as the double is, and **the value was not Simulink's** (4, where Simulink gives 3), with no warning. Such texts, where the last bit of the double decides the rounding, are refused now; write the number itself. Refused too: a logical with an integer class (`true+int8(3)`), where Simulink stops and earlier versions answered; and, for want of a comparison, most divisions of an integer class by 0.
- An odd power of a minus zero in a Constant's `Value`, `int8(1/(-0)^3)`, lost its sign, and **the value was the other end of the class** (127, where Simulink gives -128). It is corrected. Of 606 Constants written with such texts that earlier versions answered, 43 differed from Simulink, all in these two forms.
- Some port settings that earlier versions passed over are refused now. Simulink stops at these two: `PortDimensions` of an Outport that is not the width of its signal (earlier versions answered one double or single signal under a width of 2, and the exported script failed in Simulink); `StateSignalObject` written as `[]` or as an empty text at a Unit Delay, Delay, Memory, Discrete FIR Filter or Discrete-Time Integrator (leave it out).
- `PortDimensions` of two numbers, such as `[2 1]`, is refused: write the number of elements, `2`; Simulink runs some of these designs and stops at others; earlier versions answered both kinds at a Relay, Rate Limiter, Discrete Filter and Discrete Transfer Fcn.
- Port numbers with a gap or 0, where Simulink stops, are refused in double and single too, as they were in fixed point.
- One port number used twice is refused: Simulink runs such a model, with numbers of its own.
- An Outport's `PortDimensions` written as an expression that the Inport already read (such as `1+1` or `(2)`) is now answered, as Simulink reads it.
- A Gain with `Multiplication` `Matrix(K*u) (u vector)` and one gain, on a signal of several elements in a design with a Relay, Rate Limiter, Discrete Filter or Discrete Transfer Fcn, is refused: Simulink stops there, and earlier versions answered. To multiply each element, write `Element-wise(K.*u)`.
- A parameter name that the block does not have is refused, as a rule with `BAD_PARAM`. Our own list held 14 names at 29 kinds of block that Simulink does not know there, above all `OutMin` and `OutMax` at bit blocks and counters; they are struck. In the designs we tried, earlier versions had refused them already, for another reason. A Memory takes no name but its own now; earlier versions answered with one that it does not have.
- A number with a very large negative exponent, such as `1e-99999999`, kept earlier versions busy for minutes in some settings, a Gain or a Constant for example. A number that a double holds only as 0 or Inf, written with an exponent of 1000 or more, up or down, is refused at once now, and the message says which. What a double holds is read as before, however it is written: `1e-0005`, `0.00001e310`.
- `PortDimensions` written as `-1` or `[-1]` at a root Inport with several elements is refused; earlier versions answered. (Written as an expression, such as `(-1)`, it is still answered: [known limits](../../KNOWN_LIMITS.md).) Simulink stops at such a design unless something else sets the width, an Outport for example; we know 10 such designs that it runs and that earlier versions answered rightly. Write the number of elements.
- `OutDataTypeStr` written as `Inherit: auto` at a root Inport whose samples are not double: Simulink stops there (`LoadingDataTypeMismatch`) unless the signal goes into a subsystem level, and earlier versions answered some designs at which it stops. It is refused now: leave the setting out, or write the type of the samples.
- A block with the name of a subsystem, such as `S` beside `S/g`: Simulink stops there; `fxgraph` answered such designs and refuses them now, as `fxexport` did.
- A sample time below `1e-310` was answered, though Simulink stopped at `1e-315` and below in the designs we tried; it is refused now.
- A setting whose reckoning leaves the range of a double, such as a Discrete Filter `Numerator` of `1.79e308`, ended in `INTERNAL`; it is refused with its reason now.

## The faults of v0.2.0-preview

Fifteen faults of v0.2.0-preview (archive `fxsim-v0.2.0-preview.tgz`, sha256 beginning `e4fe06914620`). All but the second gave wrong numbers, a wrong type or an answer that should have been a refusal, with status `ok` and no warning. In this version 1, 2, 3, 6, 8, 9, 10 and 13 are mended; what 4, 5, 7, 11, 12, 14 and 15 got wrong is refused. Simulink's numbers in entries 4 to 15 were recorded on a Mac (R2026b). Entries 7 to 15 were found on 29 December 2026. If you worked with v0.2.0-preview, look here whether a design of yours is touched, and run it again.

## 1. The late integrator: a value one step old

**When:** the design has a feedback loop closed through a Forward Euler Discrete-Time Integrator, and beside it, outside that loop, a second Forward Euler integrator with a written output type whose gain times sample time is no power of two. A block that reads the second integrator could get its value of the step before. Whether it happened hung on the names of the blocks.

**Not touched:** designs without such a loop; an integrator whose gain times sample time is a power of two.

**Now:** only the integrators on the loop are read ahead of time; every other is read after it has its value.

## 2. The check script could close MATLAB

**When:** the check script of an exported model asked Java for a checksum. MATLAB R2026b on Windows and Linux comes without Java; there MATLAB ended after two or three check scripts in one session, with "invalid vector subscript".

**Not touched:** every verdict printed before that; the models and the expected values.

**Now:** the script reckons the checksum itself. A package exported earlier may stay as it is if you start MATLAB anew for each check script; or export it again.

## 3. An integrator whose step constant rounds up to a power of two: wrong numbers

**When:** a Discrete-Time Integrator multiplies its input by the constant gain times sample time, held in as many bits as the types leave it. If this constant lies so close below a power of two that it ends on just half a step in those bits, it was rounded up to that power, one bit too coarse, and the output drifted off Simulink's. Example, recorded in Simulink: `IntegratorMethod` Integration: Forward Euler, `gainval` 0.29296875, `SampleTime` 0.1, `RndMeth` Round, input and `OutDataTypeStr` `fixdt(1,9,6)`. Simulink holds the constant as 15/2^9, v0.2.0-preview held 8/2^8:

| | stored integers |
|---|---|
| input | 255 -256 254 128 127 129 85 192 |
| Simulink | 0 7 -1 6 10 14 18 20 |
| v0.2.0-preview | 0 8 0 8 12 16 20 23 |

With more fraction bits in the output type (`fixdt(1,16,12)`) both versions answer the same; with `fixdt(1,16,6)` the fault is there too.

**How rare:** of 20,000 integrators drawn with ordinary gains and periods v0.2.0-preview answered 7,936, and none of them was touched. Of 4,694 drawn close to such an edge on purpose 498 were.

**Now:** the constant is rounded once, in the bits Simulink keeps; the example above gives Simulink's numbers. Close to such an edge a few designs are refused.

## 4. MinMax of three or more inputs whose fractions are not all alike: wrong numbers

**When:** a MinMax has at least three inputs, and they have not all the same number of bits behind the point. Simulink takes the inputs in turn, each step in a type of its own, and can round an input before it is compared; v0.2.0-preview compared some of them unrounded, or rounded twice. Two examples, recorded in Simulink:

| | inputs, stored integers | output | Simulink | v0.2.0-preview |
|---|---|---|---:|---:|
| `min` of three, `RndMeth` Floor | 400 in `fixdt(1,12,6)`, 5 in `fixdt(1,8,6)`, 2 in `fixdt(1,32,16)` | internal rule: `fixdt(1,32,16)` | 0 | 2 |
| `min` of four, `RndMeth` Nearest | 600000 and 700000 in `fixdt(0,24,0)`, 8104455 in `fixdt(0,24,4)`, 4000000 in `fixdt(0,32,2)` | `fixdt(1,32,0)` | 506528 | 506529 |

In the first the error can be up to one step of the coarser input. An exported model's check held the same wrong expectation, so it says FAIL.

**Not touched:** a MinMax of two inputs; one whose inputs all have the same type.

**Now:** refused, but for the types, rounding and hardware that were recorded and are right. A Data Type Conversion before each input into one type that holds them all is answered in most such designs, but it is another design: its output type and its rounding can differ from those of the original.

## 5. A Gain just below a power of two on a boolean: wrong output type

**When:** the input is boolean, the gain's type is left to the library, and the gain lies so close below a power of two that it rounds to that power in 32 bits. Example, recorded in Simulink: `Gain` 0.9999999999 on a boolean that is true:

| | output type | stored integer | value |
|---|---|---:|---|
| Simulink | `fixdt(0,32,32)` | 4294967295 | 0.99999999977 |
| v0.2.0-preview | `fixdt(0,32,31)` | 2147483648 | 1 |

The values lie less than a billionth apart, but the type is another, and every block behind that inherits it can round otherwise.

**Not touched:** the power of two itself; ordinary gains such as 0.999999; a gain with its type written in `ParamDataTypeStr`.

**Now:** refused on a boolean, and also on every input that has not 8 bits, where nobody has compared it; in a list of gains and with a `double` output too. Inputs of 8 bits are answered, for there the recordings agree. Write the power of two itself, or the gain's type.

## 6. Biquad Filter: a coefficient a last digit beside a power of two: wrong numbers

**When:** a coefficient of a Biquad Filter whose types are left to the library differs from a power of two, positive or negative, only in the last digits a `double` holds, as a design program can write it. v0.2.0-preview took it for the power itself and chose the fraction length one bit off. Two examples, recorded in Simulink, input and output `fixdt(1,8,6)`:

| `BiQuadCoeffs` | input | Simulink | v0.2.0-preview |
|---|---|---|---|
| `[7.999999999999999 0 0 1 0 0]` | 8 | 63 | 64 |
| `[-16.000000000000004 0.125 0 1 0 0]` | 64 0 | second sample 16 | second sample 8 |

**Not touched:** a coefficient that is the power of two itself, or as far from it as 7.9999.

**Now:** the exponent is worked out exactly; both examples give Simulink's numbers.

## 7. A line to an input that the block does not have: answered

**When:** a line names an input port beyond the block's last one, for instance `dport` 8 of a Bitwise Operator with two inputs, and a Selector, Mux or Demux stands in the same design. v0.2.0-preview could answer it, with the inputs taken in the order of their numbers. Simulink cannot hold such a line.

**Now:** refused with `BAD_CONNECTION`. If you worked with v0.2.0-preview, check the `dport` of your lines.

## 8. A 2-D Lookup Table of `uint8` values: last digit

**When:** both inputs, the table and the output are `uint8`, `RndMeth` is Nearest and the intermediate results are "Same as output". Example, recorded in Simulink: breakpoints `[0 14]` and `[0 2]`, table `[0 0;7 7]`, inputs 1 and 0: Simulink 1, v0.2.0-preview 0.

**Now:** answered as Simulink does.

## 9. A 1-D Lookup Table with an 8-bit input: last digit at half a step

**When:** the input and the table have up to 8 bits, the output or the intermediate type has 16 or 32, and the exact result lies just between two steps of the output. Example, recorded in Simulink: input `uint8`, table `int8` `[0 7]`, breakpoints `[0 14]`, output `int16`, `RndMeth` Nearest, `ExtrapMethod` Clip:

| input | 1 | 3 | 11 | 13 |
|---|---:|---:|---:|---:|
| Simulink | 0 | 1 | 6 | 7 |
| v0.2.0-preview | 1 | 2 | 5 | 6 |

**Now:** answered as Simulink does. Of the fifteen this is the one an ordinary design meets most easily: a table behind an 8-bit sensor.

## 10. A 2-D Lookup Table with a finer intermediate type: last digits

**When:** `IntermediateResultsDataTypeStr` is written and has many more bits behind the point than the table. Example, recorded in Simulink, stored integers: table `fixdt(0,16,0)` `[1 1;3 3]`, breakpoints `[0 7]` and `[0 7]`, inputs `fixdt(1,17,1)`, intermediate type `fixdt(1,16,13)`, output `fixdt(1,20,17)`, `RndMeth` Convergent, `UseLastTableValue` on, `ExtrapMethod` Clip:

| inputs | 1 and 6.5 | 2.5 and 6 | 4.5 and 4 |
|---|---:|---:|---:|
| Simulink | 168528 | 224688 | 299600 |
| v0.2.0-preview | 168512 | 224704 | 299584 |

**Now:** answered as Simulink does.

## 11. A Lookup Table with a very wide input, up to the last point: last digits

**When:** `UseLastTableValue` is on, the input has more than 32 bits and the table 32 bits or more. Example, recorded in Simulink: table `fixdt(1,32,0)` `[-2147483648 2147483647]`, breakpoints `[0 8796093022205]`, output `fixdt(1,32,0)`, internal rule, Round, saturation on, input `fixdt(0,44,0)`: at 8796093022203 Simulink gives 2147483646, v0.2.0-preview 2147483647.

**Now:** refused.

## 12. A 32-bit Lookup Table whose neighbours lie almost the whole range apart

**When:** two neighbouring values of a 32-bit table are almost as far apart as the type reaches. In 1-D with saturation the last digit can be wrong; in 2-D, also without saturation, the value can be wrong altogether. Example, recorded in Simulink: 1-D, table `fixdt(1,32,2)` `[-536870912.0 536870911.75]`, breakpoints `[0 5]`, output `fixdt(1,32,2)`, internal rule, Round, saturation on, input `fixdt(1,12,0)`: at 5 Simulink gives the stored integer 2147483646, v0.2.0-preview 2147483647.

**Now:** refused.

## 13. A boolean compared with a signal of 31 fraction bits: wrong answer near zero

**When:** a Relational Operator compares a boolean with a signed fixed-point signal of fewer than 32 bits, 31 of them behind the point. Simulink compares there in a type in which true is the most negative value: true < 2^-30 is true. v0.2.0-preview compared the exact values and said false.

**Now:** answered as Simulink does. In v0.2.0-preview, put a Data Type Conversion behind the boolean first.

## 14. A signed 32-bit Lookup Table with a narrower output: wrong numbers

**When:** 1-D, `SaturateOnIntegerOverflow` on, a narrower output or intermediate type with the table's fraction, and two neighbouring table values more than half the range of the table's type apart. Example, recorded in Simulink: table `[-536870912.0 0.75]` in `fixdt(1,32,2)`, breakpoints `[0 4]`, output `fixdt(1,24,2)`, Nearest, input 4: Simulink gives the stored integer -1, v0.2.0-preview 3.

**Now:** refused.

## 15. Saturation from a floating signal into a fixed type: one step low at a limit

**When:** a Saturation gets a `double` or `single` signal inside the design, for instance behind a Sum of a fixed-point input and a `double` Constant; its output is a fixed-point type, `RndMeth` is Floor, and a limit is no exact value of that type. Simulink rounds the limit to the nearest value, whatever `RndMeth` says; v0.2.0-preview rounded it down. Example, recorded in Simulink on a Mac: input `fixdt(1,16,0)` plus a Constant 0.1 (Sum with `SaturateOnIntegerOverflow` on), `UpperLimit` 3.3, `LowerLimit` 0.3, output `fixdt(1,16,8)`:

| input | 0 | 1 | 5 | -30 |
|---|---:|---:|---:|---:|
| Simulink, stored integers | 77 | 281 | 845 | 77 |
| v0.2.0-preview | 76 | 281 | 844 | 76 |

All four designs asked with Floor were wrong at a limit, all four with Nearest were right.

**Not touched:** values between the limits; `RndMeth` Nearest; limits that the output type holds exactly; a design that is fixed-point throughout.

**Now:** refused with every `RndMeth`. Write limits that the output type holds, here `845/256` and `77/256`: the values to which Simulink rounds these two.

## Found earlier and named before

These stood on the page of v0.2.0-preview's follower already: signals of more than 128 bits asked for by name; a vector input whose elements had different numbers of samples; the sign of a zero in a table whose first entry was written `-0.0`.

# HDL-style blocks: accepted settings (generated)

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A form described on this page can still be refused: a design is answered only when each option and each class of value at its blocks, and at a block with several inputs the classes of the first two input types, stand in at least three recordings. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The message names the block and, where one is the cause, the parameter.

These settings come from the engine’s parameter tables.

What is accepted comes from Simulink R2026b recordings, in two forms:

- **sets**: the exact values or combinations recorded (tables below marked so, e.g. the wide counters);
- **ranges**: for some numeric parameters (the HDL Counter's word length, limit, step, initial value), any
  value between the lowest and the highest recorded one, each parameter checked on its own -- so a
  combination inside the ranges may not have been recorded as such.

The tables name what was recorded; a few further settings are answered too. As a rule the engine returns a refusal outside the supported domains. Invalid Simulink parameter values can have a specific code such as `BAD_PARAM`. Parameter names and
defaults: [BLOCKS.md](BLOCKS.md).

## HDLCounter

- Each step the counter outputs its value, then updates: reset > load > enable; Free running adds / subtracts
  the step modulo the word; Count limited goes back to `CountInit` when the value is exactly `CountMax`
  (whatever the direction), otherwise steps and wraps; Modulo counts `CountInit` .. `CountMax`.
- `CountSampTime`: leave it at 1, and give the Inports of such a design the sample time 1. The reset, load, enable and direction ports are refused in
  this release. count_hit is the condition alone; a Count
  limited hit also fires when the next step leaves the word. Modulo takes fraction length 0 only.
  A negative step counts the other way in every type.
- **Swept ranges** (a systematic recording of 108 counters): inside these word and fraction lengths any
  CountMax, CountInit and CountStep the type holds is accepted, a CountStep of 0 excepted. A Free
  running counter does not use CountMax: any value is accepted, even one the word cannot hold.
  The fraction length is at most the word length when unsigned and below it when signed (Simulink refuses
  the rest):

| CountType | unsigned word lengths | signed word lengths | fraction lengths |
|---|---|---|---|
| Count limited | 1 .. 34 | 2 .. 32 | 0 .. 4 |
| Free running | 1 .. 33 | 5 .. 32 | 0 .. 3 |
| Modulo | 1 .. 32 | 2 .. 32 | 0 .. 0 |

Outside the sweep (for example, a signed Free running counter below 5 bits):

| parameter | recorded range (each on its own) |
|---|---|
| `CountWordLen` | 4 .. 16 |
| `CountFracLen` | 0 .. 2 |
| `CountMax` | 5 .. 25 |
| `CountStep` | -1 .. 5 |
| `CountInit` | -3 .. 10 |

Beyond those ranges, these exact settings only (unsigned, fraction length 0, no count_hit output):

| CountType | CountWordLen | CountMax | CountStep | CountInit |
|---|---|---|---|---|
| Count limited | 10 | 1023 | 1 | 0 |
| Count limited | 10 | 1023 | 1 | 923 |
| Count limited | 16 | 65535 | 1 | 0 |
| Count limited | 16 | 65535 | 1 | 65435 |
| Count limited | 20 | 25 | 1 | 0 |
| Count limited | 3 | 7 | 1 | 0 |
| Count limited | 8 | 200 | 1 | 0 |
| Count limited | 8 | 255 | 1 | 0 |
| Free running | 12 | - | 100 | 0 |
| Free running | 20 | - | 1 | 0 |
| Free running | 20 | - | 30000 | 0 |
| Free running | 24 | - | 1 | 0 |
| Free running | 24 | - | 1000 | 0 |
| Free running | 24 | - | 100000 | 0 |
| Free running | 3 | - | 1 | 0 |
| Free running | 32 | - | 1 | 0 |
| Free running | 32 | - | 50000000 | 0 |
| Modulo | 10 | 1000 | 1 | 0 |
| Modulo | 10 | 1000 | 1 | 900 |

## Bit operations (Bit Slice, Bit Concat, Bit Shift, Bit Rotate, Bit Set, Bit Clear)

- **BitSlice**: the bits ridx .. lidx of the input's two's-complement pattern, as an unsigned integer of
  lidx - ridx + 1 bits; bits above the input word read 0 (no sign extension). Inputs of 1 .. 128 bits,
  signed or unsigned, fraction lengths -3 .. 31 (the result ignores the scaling); 0 <= ridx <= lidx,
  lidx up to 200, ridx up to 127. ridx > lidx and negative indices are refused like Simulink.
- **BitConcat**: the inputs' bit patterns side by side, input 1 most significant; the
  output is an unsigned integer as wide as the inputs together (shown uint8 / 16 / 32 / 64 at those
  widths). numInputs 1, 2, 4 or 8 (other counts, such as 3, are refused); each input a fixed-point word, no boolean (convert it to `fixdt(0,1,0)` first); output up to 326 bits, inputs up to 64 bits. Fraction lengths: any
  for 2 .. 4 inputs; -16 .. 48 for other counts.
- **BitShift** (Shift Left Logical, Shift Right Logical, Shift Right Arithmetic): N 0 .. 95, an arithmetic right shift at most the input's width; output up to 96 bits. **BitRotate** (Rotate Left, Rotate Right): N 0 .. 64; output up to 128 bits.
- **BitSet**: iBit -1 .. 51; **BitClear**: iBit -1 .. 51; output up to 128 bits.
- Bit Slice, Bit Shift and Bit Rotate refuse boolean inputs. Bit Set and Bit Clear accept boolean bit 0 on the Python path, returning true and false respectively. Bit Slice requires Python when the input or result exceeds 126 bits or ridx reaches the input width. Bit Concat results over 120 bits require Python.

## Math Function, Increment / Decrement Real World

- **Math Function** (fixed-point inputs):
  - `square`, `magnitude^2`, `reciprocal`: any fixed-point input, the block's RndMeth and saturation, an
    explicit output type, or `OutDataTypeStr` left out; element by element on vectors. The internal rule written out is refused.
    1 / 0 is the type's maximum.
  - `rem` / `mod`: refused in this release.
  - `transpose`, `hermitian`: refused in this release.
- **Increment / Decrement Real World**: 1.0 is put in the input type like a Bias -- nearest, half up,
  saturated to the maximum (an LSB of 2 adds one LSB, an LSB of 4 or more adds nothing; a type without
  integer bits adds its maximum); where 1.0 is beyond the maximum + 1 LSB Simulink stops and fxsim refuses.
- **Bit Set / Bit Clear**: iBit -1 .. 51 (-1, and a bit at or above the word length, leave the input
  unchanged); bit 0 of a boolean gives true / false. iBit and the other bit indices may be written in MATLAB
  integer forms (int8(4), 2+3, 3.0); at Bit Clear write a plain number.


# The Discrete PID Controller: what this version answers

中文：[docs/zh/PID.md](../zh/PID.md)

Made by asking this very version when it was packed: 672 requests, 312 answered. Gains `P` 0.5, `I` 0.5, `D` 0.25 with `N` 1, types `fixdt(1,32,16)`, limits -1 and 1, sample times 1, 0.01 and 0.001; everything else as the library has it. **Other values can be refused; the reply to your request is what holds.**

`Precision` is fxsim's own field: one type for every type field of the block that inherits (in Simulink there are 51 of them). The model you take to Simulink must carry the type in all of these fields.

Where it is refused, build the controller from blocks: [RECIPES.md](RECIPES.md).

| Controller | Types | Place | Input | Answered |
|---|---|---|---|---|
| `P` | nothing written | outside a loop | `fixdt(1,16,8)` | no limits: every period asked |
| `P` | nothing written | outside a loop | `fixdt(1,16,0)` | no limits: every period asked |
| `P` | nothing written | outside a loop | `double` | no limits: 0.01, 0.001 |
| `P` | nothing written | in a loop | `double` | limits: every period asked |
| `P` | the type at every type field of the block | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `P` | the type at every type field of the block | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `P` | the type at every type field of the block | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `P` | the type at every type field of the block | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `P` | `Precision` | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `P` | `Precision` | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `P` | `Precision` | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `P` | `Precision` | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `I` | nothing written | outside a loop | `fixdt(1,16,8)` | no limits: every period asked |
| `I` | nothing written | outside a loop | `fixdt(1,16,0)` | no limits: 1 |
| `I` | the type at every type field of the block | outside a loop | `fixdt(1,16,8)` | no limits: 1; limits: 1 |
| `I` | the type at every type field of the block | outside a loop | `fixdt(1,16,0)` | no limits: 1; limits: 1 |
| `I` | `Precision` | outside a loop | `fixdt(1,16,8)` | no limits: 1; limits: 1 |
| `I` | `Precision` | outside a loop | `fixdt(1,16,0)` | no limits: 1; limits: 1 |
| `PI` | nothing written | outside a loop | `fixdt(1,16,8)` | no limits: every period asked |
| `PI` | nothing written | outside a loop | `fixdt(1,16,0)` | no limits: every period asked |
| `PI` | nothing written | outside a loop | `double` | no limits: 0.01, 0.001 |
| `PI` | nothing written | in a loop | `fixdt(1,16,8)` | no limits: every period asked |
| `PI` | nothing written | in a loop | `fixdt(1,16,0)` | no limits: every period asked |
| `PI` | nothing written | in a loop | `double` | no limits: every period asked; limits with clamping: every period asked |
| `PI` | the type at every type field of the block | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | the type at every type field of the block | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | the type at every type field of the block | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | the type at every type field of the block | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | `Precision` | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | `Precision` | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | `Precision` | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PI` | `Precision` | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PD` | nothing written | outside a loop | `double` | no limits: 0.01, 0.001 |
| `PD` | nothing written | in a loop | `double` | no limits: every period asked |
| `PD` | the type at every type field of the block | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: 1 |
| `PD` | the type at every type field of the block | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: 1 |
| `PD` | the type at every type field of the block | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `PD` | the type at every type field of the block | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `PD` | `Precision` | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: 1 |
| `PD` | `Precision` | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: 1 |
| `PD` | `Precision` | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked |
| `PD` | `Precision` | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked |
| `PID` | nothing written | outside a loop | `double` | no limits: 0.01, 0.001 |
| `PID` | nothing written | in a loop | `double` | no limits: every period asked; limits with back-calculation: every period asked |
| `PID` | the type at every type field of the block | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | the type at every type field of the block | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | the type at every type field of the block | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | the type at every type field of the block | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | `Precision` | outside a loop | `fixdt(1,16,8)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | `Precision` | outside a loop | `fixdt(1,16,0)` | no limits: every period asked; limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | `Precision` | in a loop | `fixdt(1,16,8)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |
| `PID` | `Precision` | in a loop | `fixdt(1,16,0)` | no limits: every period asked; limits with clamping: every period asked; limits with back-calculation: every period asked |

## Refused in every way asked

- in a loop, nothing written, input `fixdt(1,16,8)` or `fixdt(1,16,0)`: `P`, `I`, `PD`, `PID`
- outside a loop, nothing written, input `double`: `I`
- in a loop, nothing written, input `double`: `I`
- in a loop, the type at every type field of the block, input `fixdt(1,16,8)` or `fixdt(1,16,0)`: `I`
- in a loop, `Precision`, input `fixdt(1,16,8)` or `fixdt(1,16,0)`: `I`
- outside a loop, nothing written, input `fixdt(1,16,8)` or `fixdt(1,16,0)`: `PD`, `PID`

# Worked examples by design task

**This release answers designs with one sample rate, whose signals are real scalars or plain vectors (no complex values, no rows, columns or matrices) with integer, binary-point, Boolean, `double` or `single` types (no slope and bias), and without conditions:** no rate changers, no enabled, triggered, resettable or action parts, no block with an enable, reset, trigger or external-initial-value port, no MATLAB Function block, and no scripts. A design with any of these is refused, with the block and the parameter named.

A form described on this page can still be refused: a design is answered only when each option and each class of value at its blocks, and at a block with several inputs the classes of the first two input types, stand in at least three recordings. The exact word lengths, and the combination of options, may never have been recorded together. Not in this count, but checked by rules of their own: sample times, port numbers, Terminator blocks and written type strings. What only changes the look of a block (position, colour, font) is not counted either. The message names the block and, where one is the cause, the parameter.

Run each block from the directory containing `engine/`. The JSON requests below are in `examples/`.

## Simulate a stateful design with several stimuli

The feedback example adds the input to a scaled, one-sample-delayed output. Change the inlet samples on the same graph and call fxgraph once for each independent experiment. Each call starts with the design's initial state. Channels that interact in one design belong together in the same request.

```python
import json
import subprocess
from pathlib import Path

q = json.loads(Path("examples/01_sim_iir.json").read_text())
for stimulus in ([0, 0, 0], [8192, 0, 0]):
    q["inputs"]["x"]["ints"] = stimulus
    call = subprocess.run(["python3", "-I", "engine/fxgraph"], input=json.dumps(q),
                          text=True, capture_output=True)
    r = json.loads(call.stdout)
    if r["status"] != "ok":
        raise SystemExit(r)
    y = r["outputs"]["y"]
    print([v * 2.0**(-y["fl"]) for v in y["ints"]], r["diagnostics"]["summary"]["first_event"])
```

The zero input stays at zero. The impulse produces `[0.5, 0.375, 0.28125]`. Both runs report no overflow event. For a file of little-endian binary64 physical samples, the standard library can read it with `struct.iter_unpack("<d", path.read_bytes())`. Send them as `{"type": "double", "vals": [...]}` into a Data Type Conversion with a written type ([Inputs](GRAPH.md#inputs)). A file of stored codes already contains the quantised values.


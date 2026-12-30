# Worked examples by design task

**This version answers designs whose signals are real scalars or plain vectors, with integer, binary-point, Boolean, `double` or `single` types; with one sample rate, or several in the shapes that were compared; and enabled, triggered or resettable parts in a few shapes.** No matrices, no complex signals, no MATLAB Function block, no scripts. See [what is new](NEW.md) and [what is refused](REFUSED.md); the reply to your own request is what holds.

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


"""Connected and unconnected fraction ports retain the compiled fraction type."""
import json
from pathlib import Path
import subprocess

root = Path(__file__).resolve().parents[2]
for connected in (False,True):
    for engine in ("python","auto","c"):
        blocks = dict(u=dict(type="Inport"), split=dict(type="Prelookup", BreakpointsData="[0 0.25 0.5 0.75 1]",
                ExtrapMethod="Clip",FractionDataTypeStr="fixdt(0,32,31)"), k=dict(type="Outport"))
        lines = [dict(src="u",dst="split"),dict(src="split",dst="k")]
        if connected:
            blocks["f"] = dict(type="Outport",Port="2")
            lines.append(dict(src="split",sport=2,dst="f"))
        q = dict(design=dict(blocks=blocks,lines=lines),inputs=dict(u=dict(s=1,wl=16,fl=8,ints=[0,1,96])),engine=engine)
        answer = json.loads(subprocess.run([root/"engine/fxgraph"],input=json.dumps(q),text=True,capture_output=True).stdout)
        assert answer["status"] == "ok", answer
        t = answer["compiled_port_types"]["split"]["2"]
        assert t == "fixdt(0,32,31)" and (not connected or answer["outputs"]["f"]["type"] == t), answer
print("PASS fraction type, two wirings on three routes")

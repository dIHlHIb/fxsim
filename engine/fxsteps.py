"""Single-rate fallback. Only consulted after all established paths decline.

This reader validates the whole request independently. For example a controller
may have failed at block-name validation, before any wire or input was examined.
A miss here leaves the caller's previous error intact.
"""
import math
import re
import fxclock
import fxperiods
import sys
from fractions import Fraction

import fxgraph_lib as G

HOST = "Intel->x86-64 (Windows64)"
ROUND = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent", "Simplest")
SAMPLE = "Elements as channels (sample based)"
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?")
TYPES = {"RateLimiter", "DiscreteTransferFcn", "DiscreteFilter", "Delay", "EnablePort", "ResetPort", "DiscreteIntegrator", "DiscretePIDController"}
EDGES = ("None", "Rising", "Falling", "Either", "Level", "Level hold")
STATE = {"StateName":"", "StateMustResolveToSignalObject":"off", "StateSignalObject":"",
         "StateStorageClass":"Auto", "RTWStateStorageTypeQualifier":""}


def listed(t):
    return t == (0,1,0) or (t[1] in (8,16,32) and t[2] == 0)


def edge(mode, r, a, b):
    # Crossings on arrival at zero count once. The following departure
    # toward the same side of the line must not repeat that event.
    rise = a < 0 <= r or (a == 0 < r and b >= 0)
    fall = a > 0 >= r or (a == 0 > r and b <= 0)
    return {"None":False, "Rising":rise, "Falling":fall, "Either":rise or fall,
            "Level":bool(a or r), "Level hold":bool(r)}[mode]


class Outside(Exception):
    """The extension has no prediction."""


def require(condition):
    if not condition:
        raise Outside


def number(raw):
    text = str(raw).strip()
    require(DECIMAL.fullmatch(text))
    x = float(text)
    require(math.isfinite(x) and (abs(x) >= sys.float_info.min or
                                (not x and not re.search("[1-9]", text.lower().split("e")[0]))))
    return x


def period(raw):
    text = str(raw).strip()
    if text.startswith("[") and text.endswith("]"):
        pair = re.fullmatch(r"(.+?)(?:\s*,\s*|\s+)([^,\s]+)", text[1:-1].strip())
        require(pair and number(pair[2]) == 0)
        text = pair[1]
    return fxclock.number(text)


def grid(text):
    if text in ("int64", "uint64"):
        return int(text == "int64"), 64, 0
    t = G.fc._named_type(text)
    require(isinstance(t, tuple) and len(t) == 3 and t[0] in (0,1))
    return t


def data_grid(t):
    require(isinstance(t, tuple) and 2 <= t[1] <= 64 and -12 <= t[2] <= t[1]+14)
    return t


def fields(b, varying, fixed=None):
    """Verify all written settings, including disabled fields and storage."""
    fixed = fixed or {}
    for key, value in b.items():
        if key != "type" and key not in varying:
            require(key in fixed and value == fixed[key])


def stop(name, ids, remedy):
    error = G.GraphError("PORT_TYPE_INVALID", "design.blocks."+name, " ".join(ids)+". "+remedy)
    error.more = {"native_ids": ids, "error_id": " ".join(ids), "next_step": remedy}
    raise error


class Graph:
    multirate = False

    def __init__(self, q, read_inputs, limit):
        require(isinstance(q, dict) and q.keys() <= {"design","inputs","outputs","nsteps","stop_time","engine",
                                                        "diagnostics","hw","cost","detail"} and q.get("cost",False) is False)
        require(q.get("engine", "auto") in ("auto", "python") and q.get("diagnostics", False) is False)
        hw = q.get("hw", {})
        require(isinstance(hw, dict) and hw.keys() <= {"ProdHWDeviceType", "FixedStep", "ParameterOverflowMsg"})
        require(hw.get("ProdHWDeviceType", HOST) == HOST and hw.get("ParameterOverflowMsg", "error") == "error")
        design = q.get("design")
        require(isinstance(design, dict) and design.keys() == {"blocks", "lines"})
        blocks, lines = design["blocks"], design["lines"]
        require(isinstance(blocks, dict) and isinstance(lines, list) and 3 <= len(blocks) <= 12)
        self.blocks = {}
        self.inports = []
        self.notes = {}
        self.lanes = 1
        self.slope = None
        clocks, out, labels = set(), [], set()
        anchored = False
        for n, raw in blocks.items():
            require(isinstance(raw, dict) and isinstance(raw.get("type"), str))
            require(all(p and p.strip() == p for p in n.split("/")) and not re.search(r"[\x00-\x1f\x7f]", n))
            require(all(type(v) in (str, int, float) and (type(v) != float or math.isfinite(v)) for v in raw.values()))
            self.blocks[n] = b = {k: str(v).strip() for k,v in raw.items()}
            kind = raw["type"]
            require(kind == b["type"])
            if "SampleTime" in b or kind == "Inport":
                t = period(b.get("SampleTime","1"))
                if t != -1:
                    clocks.add(t)
                    if kind not in ("Outport", "Gain", "Sum", "EnablePort", "EnabledOutport"):
                        anchored = True
            if kind in ("Inport", "Outport"):
                require("/" not in n and not re.search(r"\[[0-9, ]*\]$", n))
                fields(b, {"Port", "SampleTime", "PortDimensions", "OutDataTypeStr"},
                       {"SignalType":"real", "Interpolate":"off", "OutMin":"[]", "OutMax":"[]", "LockScale":"off"}
                       if kind == "Inport" else {"OutMin":"[]", "OutMax":"[]", "LockScale":"off"})
                if kind == "Inport":
                    self.inports.append(n)
                    if "Port" in b:
                        require(b["Port"] not in labels)
                        labels.add(b["Port"])
                else:
                    require(b.get("Port", "1") == "1")
                    out.append(n)
        require(self.inports and len(out) == 1 and labels <= {str(i+1) for i in range(len(self.inports))})
        self.y = out[0]
        if "FixedStep" in hw:
            clocks.add(fxclock.number(hw["FixedStep"]))
            require(all(period(self.blocks[n].get("SampleTime", "-1")) != -1 for n in self.inports))
        require(anchored and len(clocks) == 1)
        self.step = clocks.pop()
        kinds = {b["type"] for b in self.blocks.values()}
        # The sampled integral and controller studies also cover the
        # interval above the clock reader's ordinary graph envelope.
        integrating = kinds & {"DiscreteIntegrator","DiscretePIDController"}
        require(fxclock.ordinary(self.step) or (integrating and .25 < self.step < .5))
        self.wires = {}
        for line in lines:
            require(isinstance(line, dict) and line.keys() <= {"src", "dst", "sport", "dport"})
            require(all(isinstance(line.get(k), str) and line[k] in blocks for k in ("src", "dst")))
            require(str(line.get("sport", 1)) == "1")
            port = str(line.get("dport", 1))
            require(port in ("1", "2", "3", "4"))
            key = line["dst"], int(port)
            require(key not in self.wires)
            self.wires[key] = line["src"]
        self.consumers = tuple((src, dst) for (dst, _), src in self.wires.items())
        self.remaining = set(blocks) - {self.y}
        if ("DiscreteIntegrator" in kinds and len(self.inports)==1 and
                isinstance(q.get("inputs"),dict) and self.inports[0] not in q["inputs"]):
            from fxperiod_integrator import read_lanes
            self.types, self.xs, count = read_lanes(q,self,read_inputs)
        else:
            self.types, self.xs, count = read_inputs(q, self)
        for n in [*self.inports,self.y]:
            require(self.blocks[n].get("PortDimensions","-1") in ("-1",str(self.lanes)))
        require(count and all(isinstance(t, tuple) and t[1] <= 64 for t in self.types.values()))
        for n in self.inports:
            self.port_type(n, self.types[n])
        self.n = fxperiods.horizon(q, count, self.step)
        require(self.n*len(blocks)*self.lanes <= limit)
        self.xs = {n: row[:self.n] for n, row in self.xs.items()}
        self.want = q.get("outputs", "outports")
        self.default = "ProdHWDeviceType" not in hw

    def port_type(self, n, t):
        text = self.blocks[n].get("OutDataTypeStr", "Inherit: auto")
        require(text == "Inherit: auto" or grid(text) == t)

    def take(self, n, *kinds):
        require(n in self.remaining and self.blocks[n]["type"] in kinds)
        self.remaining.remove(n)
        return n

    def src(self, n, port=1):
        require((n, port) in self.wires)
        return self.wires.pop((n, port))

    def input(self, n, port=1):
        return self.take(self.src(n, port), "Inport")

    def ready(self, observable):
        require(not self.remaining and not self.wires)
        if self.want == "outports":
            self.want = [self.y]
        elif self.want == "all":
            self.want = list(self.blocks)
        require(isinstance(self.want, list) and self.want and all(isinstance(k,str) for k in self.want))
        if self.lanes>1:
            names = {key:self.lane_names(key) for key in observable}
            self.want = [n for k in self.want for n in names.get(k,[k])]
            observable = {n for group in names.values() for n in group}
        require(all(k in observable for k in self.want) and len(set(self.want)) == len(self.want))

    def lane_names(self,key):
        return [key+"["+str(i+1)+"]" for i in range(self.lanes)]

    def finish(self, name, t, values, vector=None):
        if self.slope is not None:
            # Only a terminal wire has evidence for an arbitrary real slope.
            require(all(dst == self.y for src, dst in self.consumers if src == name))
            require(self.blocks[self.y].get("OutDataTypeStr","Inherit: auto") == "Inherit: auto")
        else:
            self.port_type(self.y, t)
        self.types[name] = self.types[self.y] = t
        self.xs[name] = self.xs[self.y] = values
        if vector:
            self.types = {k:v for key,v in self.types.items() for k in self.lane_names(key)}
            self.xs = {k:a for key,rows in vector.items() for k,a in zip(self.lane_names(key),rows,strict=True)}
        compiled = {k:G._tstr(v) for k,v in self.types.items()}
        if self.slope is not None:
            compiled[name] = compiled[self.y] = G.fc.slope_type_name(*t[:2],Fraction(self.slope))
        stamps = fxclock.stamps(self.step,self.n)
        outputs = {}
        for k in self.want:
            s,w,f = self.types[k]
            outputs[k] = dict(type=compiled[k], s=s, wl=w, fl=f, ints=self.xs[k], t=stamps)
            if self.slope is not None and k in (name,self.y):
                outputs[k]["slope"] = str(Fraction(self.slope))
        return dict(status="ok", _ordinary_slope=self.slope is not None, outputs=outputs, compiled_types=compiled, compiled_port_types={},
                    hw={"ProdHWDeviceType": HOST}, hw_default=self.default, parameter_quantization=self.notes,
                    metrics=dict(engine="python", nblocks=len(self.blocks), nsteps=self.n),
                    export=dict(possible=False, code="UNSUPPORTED", where="design",
                                message="This single-rate simulation has no export path."))


def run(g):
    gates = [n for n,b in g.blocks.items() if b["type"] in ("EnablePort","ResetPort")]
    if gates:
        from fxperiod_state import subsystem
        require(len(gates) == 1)
        return subsystem(g, gates[0])
    require(all("/" not in n for n in g.blocks))
    n = g.take(g.src(g.y), *(TYPES - {"EnablePort"}))
    b = g.blocks[n]
    if b["type"] == "Delay":
        from fxperiod_state import controlled
        return controlled(g, n)
    if b["type"] == "DiscreteIntegrator":
        from fxperiod_integrator import standalone
        return standalone(g,n)
    x = g.input(n)
    t = data_grid(g.types[x])
    if b["type"] == "RateLimiter":
        from fxperiod_scalar import rate
        g.ready(g.blocks)
        out, values = rate(g, n, t, g.xs[x])
    elif b["type"] in ("DiscreteTransferFcn", "DiscreteFilter"):
        from fxperiod_transfer import transfer
        out, values = transfer(g, n, t, g.xs[x])
    elif b["type"] == "DiscretePIDController":
        from fxperiod_pid import controller
        out, values = controller(g, n, t, g.xs[x])
    return g.finish(n, out, values)


def answer(q, read_inputs, limit):
    design = q.get("design") if isinstance(q, dict) else None
    blocks = design.get("blocks") if isinstance(design, dict) else None
    if not isinstance(blocks, dict) or not any(
            isinstance(b, dict) and isinstance(b.get("type"), str) and b["type"] in TYPES
            for b in blocks.values()):
        return None
    try:
        graph = Graph(q, read_inputs, limit)
        result = run(graph)
        if "Sum" in {b["type"] for b in graph.blocks.values()} and "DiscreteIntegrator" in {
                b["type"] for b in graph.blocks.values()}:
            import fxloop_export
            result["_step_export"] = fxloop_export.describe(graph, q, result)
        return result
    except G.GraphError as error:
        if getattr(error, "more", {}).get("native_ids") or getattr(error,"more",{}).get("next_step"):
            raise
    except (Outside, ValueError, ArithmeticError, LookupError, TypeError):
        pass
    return None

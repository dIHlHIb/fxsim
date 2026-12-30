"""Last-resort real floating graphs. No host math-library substitutions."""
import re
from graphlib import TopologicalSorter

import fxclock
import fxdialog
import fxdialog_float
import fxfloat_network as network
import fxgraph_lib as G
import fxperiods
import fxreal
import fxsrcwave
import fxstate
import fxword
from fxstate_defaults import FIR, DF, TF, DTI, SAME
from fxword import B, D, FLOAT, require

EXTRA = ("Bias", "Trigonometry", "UnaryMinus", "Lookup1D", "Lookup2D")
SAME_OUTPUT = ("Abs", "Math", "Sqrt", "Saturation", "Inport", "Outport")


def open_point(k, message):
    """A sample the recordings leave open. The reply names the block instead of an earlier, unrelated refusal."""
    error = G.GraphError("UNSUPPORTED", "design.blocks."+k, message)
    error.open_point = True
    return error


def sample(text):
    if isinstance(text, str) and text.strip().startswith("["):
        m = re.fullmatch(r"\[\s*([^,\s\]]+)(?:\s*,\s*|\s+)([^,\s\]]+)\s*\]", text.strip())
        require(m and fxclock.number(m[2]) == 0)
        text = m[1]
    return fxclock.number(text)


def synchronized(q):
    """Check every clock before using the indexed grammar for structural validation."""
    d = q["design"]
    require(isinstance(d, dict) and isinstance(d["blocks"], dict) and isinstance(q.get("hw", {}), dict))
    blocks, written = {}, {}
    hw = dict(q.get("hw", {}))
    clocks = {fxclock.number(hw.pop("FixedStep"))} if "FixedStep" in hw else set()
    for k, raw in d["blocks"].items():
        require(isinstance(raw, dict) and all(isinstance(v, str) for v in raw.values()))
        b = blocks[k] = raw.copy()
        op = b["type"]
        require(op not in network.FILTERS or op in (FIR, DF, TF, DTI))
        if op == "Constant" and b.get("SampleTime", "inf") in ("inf", "Inf"):
            b["SampleTime"] = "inf"
        elif "SampleTime" in b or op == "Inport":
            require(op not in ("Memory", "CompareToConstant"))
            t = sample(b.pop("SampleTime", "1"))
            if t != -1:
                clocks.add(t)
            if op == "Inport":
                b["SampleTime"] = "1"
        if op in SAME_OUTPUT and b.get("OutDataTypeStr") in FLOAT:
            written[k] = b.pop("OutDataTypeStr")
        if op == "Gain" and re.fullmatch(r"[+-]?[0-9]+\s*/\s*[0-9]+", b.get("Gain", "")):
            b["Gain"] = repr(fxclock.number(b["Gain"]))
        if op == FIR:
            if b.get("StateDataTypeStr") == SAME:
                del b["StateDataTypeStr"]  # same real input and accumulator precision
            m = re.fullmatch(r"ones\(\s*1\s*,\s*([1-9][0-9]?)\s*\)\s*/\s*([1-9][0-9]?)",
                             b.get("Coefficients", "").strip())
            if m:
                n = int(m[1])
                require(2 <= n <= 16 and n == int(m[2]))
                b["Coefficients"] = "[" + " ".join([repr(1./n)]*n) + "]"
    step, = clocks
    require(fxclock.ordinary(step) or step == 1)
    indexed = dict(q, hw=hw, design=dict(d, blocks=blocks))
    if "stop_time" in q:
        require("nsteps" not in q)
        indexed["nsteps"] = fxperiods.horizon(q, None, step)
        del indexed["stop_time"]
    return indexed, step, written


class Dialog(fxstate.Dialog):
    validated_clock = True
    max_taps = 16


class Plan(network.Plan):
    extra = EXTRA
    dialog_class = Dialog

    def __init__(self, q, limit):
        indexed, step, self.written = synchronized(q)
        super().__init__(indexed, limit)
        self.step = step
        require(self.n <= 3000 or fxclock.legacy(step))
        if "stop_time" in q:
            for x in q["inputs"].values():
                require(len(x.get("hex", x.get("vals", x.get("ints")))) == self.n)
        # Deleting all explicitly typed vertices must destroy every cycle.
        untyped = {k for k, b in self.blocks.items() if k not in self.written
                   and b.get("OutDataTypeStr") not in FLOAT}
        TopologicalSorter({k: [v for v, _ in self.wires[k] if v in untyped]
                           for k in untyped}).prepare()
        self.tables = {}

    def circulating(self, result, signature):
        # Comparisons may drive the selector. The delayed data must still
        # match the full signature, checked again on each write.
        return super().circulating(result, signature) or network.shape(result) == (B, signature[1])

    def store(self, k, j, port):
        require(port.t in (*FLOAT, B) and len(port.lanes) <= 4)
        if k in self.written:
            require(port.t == self.written[k])
        super().store(k, j, port)

    def table(self, k, ports):
        ts = [p.t for p in ports]
        if k not in self.tables:
            self.tables[k] = fxdialog.dialog(self.blocks[k], ts)
        b, out, table, grids, mat, raw = self.tables[k]
        require(out in FLOAT and all(t == out for t in ts))

        def lookup(row, i, width):
            return fxdialog_float.trace(b, ts, out, table, grids, mat, raw, [[x] for x in row])[0]
        return fxreal.point(ports, out, lookup)

    def compute(self, k, tick):
        b = self.blocks[k]
        op = b["type"]
        if op not in EXTRA and not (op == "Sqrt" and b.get("Operator") == "rSqrt"):
            return super().compute(k, tick)
        ports = [self.values[e] for e in self.wires[k]]
        if op in ("Lookup1D", "Lookup2D"):
            return self.table(k, ports)
        x, = ports
        require(x.t in FLOAT)
        if op == "Sqrt":
            root = fxreal.evaluate(op, dict(network.fields(b), Operator="sqrt"), ports, 1, None)

            def invert(row, i, width):
                require(row[0] > 0)
                return fxword.binary(1., row[0], "/", x.t)
            return fxreal.point([root], x.t, invert)
        if op == "Trigonometry":
            defaults = G.DEFAULTS[op]
            require(x.t == D and b.keys() <= defaults.keys() | {"type"})
            require(all(b.get(f, value) == value for f, value in defaults.items() if f != "Operator"))
            # N1c uses the same recorded kernel on Windows and Apple silicon.
            fn = {"sin": fxsrcwave.fsin, "cos": fxsrcwave.fcos}[b.get("Operator", defaults["Operator"])]
        else:
            defaults = G.DEFAULTS[op]
            require(b.keys() <= defaults.keys() | {"type"})
            require(b.get("SaturateOnIntegerOverflow", defaults["SaturateOnIntegerOverflow"]) in ("on", "off"))
            if op == "Bias":
                v = fxreal.param(b.get("Bias", defaults["Bias"]), x.t)
                def fn(u):
                    if v == 0:  # recorded in double: a zero Bias hands the input on, -0 included
                        if x.t != D and u == 0 and fxword.word(u, x.t)[0] == "8":
                            raise open_point(k, "A zero Bias on -0 is recorded in double only")
                        return u
                    return fxword.binary(u, v, "+", x.t)
            else:
                def fn(u):
                    return -u
        return fxreal.point(ports, x.t, lambda row, i, width: fn(row[0]))

    def evaluate(self):
        result = super().evaluate()
        times = fxclock.stamps(self.step, self.n)
        for row in result["outputs"].values():
            row["t"] = times
        result["export"] = dict(possible=False, code="UNSUPPORTED", where="design",
                                message="This floating composition has simulation only")
        return result


def solve(q, limit):
    try:
        plan = Plan(q, limit)
        return plan, plan.evaluate()
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, StopIteration, AttributeError) as e:
        raise G.GraphError("UNSUPPORTED", "design", "Outside synchronous real floating graphs") from e

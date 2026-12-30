"""Compile a scalar error loop with one or two explicit, cascaded first-order lags."""
from fractions import Fraction

from fxirule import cast
import fxgraph_lib as G
from pid_dialog import require, number
from pid_regions import GRID
from pid_step import nearest

ARITH = dict(RndMeth="Floor", SaturateOnIntegerOverflow="off")
COEF = (1, 32, 30)


class Plant:
    def __init__(self, design, pid):
        self.blocks = blocks = design["blocks"]
        self.pid = pid
        require(set(design) == {"blocks", "lines"} and isinstance(design["lines"], list),
                "design.lines", "blocks and a list of scalar connections")
        require(len(blocks) <= 16 and all(isinstance(b, dict) for b in blocks.values()),
                "design.blocks", "one controller and one or two scalar lag stages")
        wires = {n: {} for n in blocks}
        for i, line in enumerate(design["lines"]):
            path = f"design.lines[{i}]"
            require(isinstance(line, dict) and set(line) <= {"src", "dst", "sport", "dport"}, path,
                    "src, dst and optional sport and dport")
            src, dst = line.get("src"), line.get("dst")
            require(all(isinstance(x, str) and x in blocks for x in (src, dst)), path, "two existing blocks")
            sp, dp = line.get("sport", 1), line.get("dport", 1)
            require(type(sp) is int and sp == 1, path+".sport", "1")
            require(type(dp) is int and 1 <= dp <= 4 and dp not in wires[dst], path+".dport",
                    "one driver per port, numbered from 1")
            wires[dst][dp] = src

        used = {pid}
        def visit(n, kind, arity):
            path = "design.blocks."+n
            require(n not in used and blocks[n].get("type") == kind, path+".type", "a distinct "+kind)
            require(set(wires[n]) == set(range(1, arity+1)), path, f"{arity} connected inputs")
            used.add(n)
            return tuple(wires[n][i+1] for i in range(arity))

        y, = self.only_output()
        self.sensor, = visit(y, "Outport", 1)
        state, = visit(self.sensor, "DataTypeConversion", 1)
        require(1 in wires[pid], "design.lines", "the error on controller input 1")
        self.error = wires[pid][1]
        self.reference, fb = visit(self.error, "Sum", 2)
        require(fb == self.sensor and blocks[self.reference].get("type") == "Inport",
                "design.lines", "reference minus the measured output at the controller input")
        self.stages = []
        while state != pid:
            require(len(self.stages) < 2, "design.lines", "one or two delayed lags")
            update, = visit(state, "UnitDelay", 1)
            held, change = visit(update, "Sum", 2)
            diff, = visit(change, "Gain", 1)
            source, sub = visit(diff, "Sum", 2)
            require(held == sub == state, "design.lines", "the same delayed state at both plant sums")
            gain = number(blocks[change].get("Gain"), f"design.blocks.{change}.Gain")
            require(0 < gain <= 1 and nearest(gain*(1 << 30)) > 0, f"design.blocks.{change}.Gain",
                    "a positive lag coefficient at most 1, e.g. 0.125")
            self.stages.insert(0, (state, update, change, diff, gain))
            state = source
        require(self.stages, "design.lines", "a delay between controller and sensor")
        for n in set(blocks)-used:
            visit(n, "Inport", 0)
        # The ordinary scalar compiler validates the remaining control ports
        # and the root inputs. This projection never changes the submitted graph.
        self.core = dict(blocks={n: b for n, b in blocks.items() if n in (pid, y) or b.get("type") == "Inport"},
                         lines=[dict(src=self.reference if i == 1 else source, dst=pid, dport=i)
                                for i, source in wires[pid].items()]+[dict(src=pid, dst=y)])

    def only_output(self):
        outputs = [n for n, b in self.blocks.items() if b.get("type") == "Outport"]
        require(len(outputs) == 1, "design.blocks", "one sensor Outport")
        return outputs

    def measured(self, t):
        return (len(self.stages) == 1 and self.stages[0][-1] == (Fraction(1, 64) if t == .001 else Fraction(5, 32)))

    def prepare(self, types):
        self.input_type = types[self.reference]
        text = G._tstr(self.input_type)
        def verify(n, **args):
            b = self.blocks[n]
            for k in b:
                require(k in args or k in ("type", "SampleTime"), f"design.blocks.{n}.{k}", "removal")
            for k, value in args.items():
                choices = [value]
                if k in ("OutDataTypeStr", "AccumDataTypeStr") and value in ("fixdt(1,16,0)", "fixdt(1,32,0)"):
                    choices.append("int"+value.split(",")[1])
                require(b.get(k) in choices, f"design.blocks.{n}.{k}", value)

        def summation(n, signs, grid):
            verify(n, Inputs=signs, AccumDataTypeStr=grid, OutDataTypeStr=grid, **ARITH)
        summation(self.error, "+-", text)
        verify(self.sensor, OutDataTypeStr=text, **ARITH)
        types[self.error] = types[self.sensor] = self.input_type
        for state, update, change, diff, gain in self.stages:
            verify(state, InitialCondition="0")
            summation(update, "++", G._tstr(GRID))
            summation(diff, "+-", G._tstr(GRID))
            verify(change, Gain=self.blocks[change]["Gain"], ParamDataTypeStr=G._tstr(COEF),
                   OutDataTypeStr=G._tstr(GRID), **ARITH)
            for n in (state, update, change, diff):
                types[n] = GRID

    def run(self, pid, data, ticks, signals):
        flow = self.stages
        held = [0]*len(flow)
        gains = [nearest(s[-1]*(1 << COEF[2])) for s in flow]
        log = {n: [] for stage in flow for n in stage[:4]}
        log[self.error], log[self.sensor], log[self.pid] = [], [], []
        def fit(x, f=16, g=GRID):
            return cast(x, f, g, "Floor", False)

        for i in range(ticks):
            sensed = fit(held[-1], 16, self.input_type)
            error = fit(data["x"][i]-sensed, self.input_type[2], self.input_type)
            log[self.sensor].append(sensed)
            log[self.error].append(error)
            command = pid.advance(error, **{k.lower(): data[k][i] for k in pid.d.ports[1:]})
            log[self.pid].append(command)
            source = fit(command, pid.grid[2])
            for j, (state, update, change, diff, _) in enumerate(flow):
                z = held[j]
                delta = fit(source-z)
                inc = fit(delta*gains[j], 16+COEF[2])
                held[j] = fit(z+inc)
                log[state].append(z)
                log[diff].append(delta)
                log[change].append(inc)
                log[update].append(held[j])
                # All stages publish old state before any state is committed.
                source = z
        signals.update(log)
        return log[self.sensor]

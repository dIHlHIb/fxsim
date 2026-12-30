"""A Discrete PID Controller drawn out in basic blocks, with its own types, constants and order of operations.

Fixed point: the parts are those of pid_step.py, one block for each of its casts: Gain, Sum, Unit Delay, Saturation, Switch. The
integrator is its step constant (a Gain of the type the block gives it), a Sum and a Unit Delay. Double: the parts are the operations
of fxstate_pid.py in their order. Every type is written, so the rules for loops of basic blocks need to infer nothing inside the
controller. Only the error port is drawn: no reset, no external start values."""
from fractions import Fraction
import sys

import fxgraph_lib as G
from pid_dialog import BACK, BE, FE, HIGH, I0, LOW, TR, require
from pid_inner import power, text
from pid_names import every, type_field
from pid_step import Controller, coefficient


PLAIN = dict(RndMeth="Floor", SaturateOnIntegerOverflow="off")


def real(value):
    """The shortest decimal of a stored value. Codes of up to 53 bits are exact."""
    x = float(value)
    require(Fraction(x) == value, "Precision", "words that a binary64 number holds")
    return repr(x)


def factor_type(value):
    """An unsigned word that holds a positive constant exactly."""
    f = value.denominator.bit_length()-1
    return "fixdt(0,%d,%d)" % (max(2, value.numerator.bit_length()), f)


class Parts:
    """Fixed point on one written grid."""
    def __init__(self, name, dialog, taken):
        self.dialog, self.name, self.taken = dialog, name, taken
        self.constants()
        self.blocks, self.lines = {}, []

    def constants(self):
        c = self.c = Controller(self.dialog)
        self.grid = G._tstr(c.grid)
        self.unit = Fraction(2)**-c.grid[2]
        self.ar = dict(RndMeth=c.mode, SaturateOnIntegerOverflow="on" if c.saturate else "off")
        self.accumulator = dict(AccumDataTypeStr=self.grid)
        self.rail = c.low*self.unit, c.high*self.unit
        self.integral_step, self.filter_step, self.notes = c.step, c.filter_step, c.notes

    def put(self, part, kind, *sources, **settings):
        n = self.name+" "+part
        while n in self.taken:
            n += "_"
        self.blocks[n] = dict(type=kind, **settings)
        for port, source in enumerate(sources, 1):
            if source is not None:
                self.wire(source, n, port)
        return n

    def wire(self, source, n, port=1):
        self.lines.append(dict(src=source, sport=1, dst=n, dport=port))

    def value(self, field):
        return self.c.k[field]*self.unit

    def gain(self, part, source, value, kind=None):
        return self.put(part, "Gain", source, Gain=real(value), ParamDataTypeStr=kind or self.grid, OutDataTypeStr=self.grid, **self.ar)

    def sum(self, part, signs, *sources):
        return self.put(part, "Sum", *sources, Inputs=signs, OutDataTypeStr=self.grid, **self.accumulator, **self.ar)

    def delay(self, part, source, start):
        return self.put(part, "UnitDelay", source, InitialCondition=real(start))

    def between(self, part, source, low, high):
        return self.put(part, "Saturation", source, LowerLimit=real(low), UpperLimit=real(high), OutDataTypeStr="Inherit: Same as input")

    def step(self, part, source, value):
        require(isinstance(value, Fraction), "SampleTime", "a period whose step constant fits 32 bits")
        return self.gain(part, source, value, factor_type(value))

    def derivative(self, x):
        c, d = self.c, self.dialog
        u = self.gain("D gain", x, self.value("D"))
        start = self.value(d.d0)
        if not d.fm:
            s, w, _ = c.grid
            wide = coefficient(c.reciprocal, s, 16 if w <= 16 else 32)
            now = self.gain("rate", u, c.reciprocal, G._tstr(wide))
            return self.sum("difference", "+-", now, self.delay("last", now, start))
        if d.fm == FE:
            state = self.delay("filter", None, start)
            out = self.gain("N gain", self.sum("filter error", "+-", u, state), self.value("N"))
            self.wire(self.sum("filter next", "++", state, self.step("filter step", out, self.filter_step)), state)
            return out
        state = self.delay("filter", None, start)
        now = self.sum("filter now", "+-", u, self.gain("filter pole", state, c.alpha*self.unit))
        self.wire(now, state)
        back = self.gain("filter minus", state, Fraction(-1), "fixdt(1,8,0)")
        change = self.sum("filter change", "++", now, back)
        return self.gain("N gain", self.gain("filter scale", change, c.beta*self.unit), self.value("N"))

    def total(self, part, x, p, m, dv):
        """The sum of the branches, in their order, before the output limits."""
        d = self.dialog
        terms = [t for t in (x if d.ideal else p, m, dv) if t is not None]
        out = terms[0] if len(terms) == 1 else self.sum(part+"sum", "+"*len(terms), *terms)
        return self.gain(part+"P gain", out, self.value("P")) if d.ideal else out

    def limited(self, part, raw):
        return self.between(part+"limits", raw, self.value(LOW), self.value(HIGH)) if self.dialog.limited else raw

    def feedback(self, drive, raw):
        d = self.dialog
        if d.aw == BACK:
            gap = self.sum("excess", "+-", self.limited("back ", raw), raw)
            return self.sum("integrand", "++", drive, self.gain("Kb gain", gap, self.value("Kb")))
        # Above the upper limit only a drive that leads back counts, below the lower one likewise.
        sign = self.value("P") if d.ideal else 1
        if not sign:
            return drive
        low, high = self.rail
        down, up = self.between("falling", drive, low, Fraction(0)), self.between("rising", drive, Fraction(0), high)
        if sign < 0:
            down, up = up, down
        switch = dict(OutDataTypeStr=self.grid, InputSameDT="off", **{k: v for k, v in PLAIN.items() if self.ar})
        above = self.put("above", "Switch", down, raw, drive, Criteria="u2 > Threshold", Threshold=real(self.value(HIGH)), **switch)
        return self.put("below", "Switch", above, raw, up, Criteria="u2 >= Threshold", Threshold=real(self.value(LOW)), **switch)

    def draw(self, x):
        """The name of the block that carries the output."""
        d = self.dialog
        dv = self.derivative(x) if "D" in d.c else None
        p = self.gain("P gain", x, self.value("P")) if "P" in d.c and not d.ideal else None
        if "I" not in d.c:
            return self.limited("", self.total("", x, p, None, dv))
        drive = self.gain("I gain", x, self.value("I"))
        state = self.delay("integral", None, self.value(I0))
        if d.im == FE:
            raw = self.total("", x, p, state, dv)
            if d.aw != "none":
                drive = self.feedback(drive, raw)
            self.wire(self.sum("integral next", "++", state, self.step("step", drive, self.integral_step)), state)
            return self.limited("", raw)
        if d.aw != "none":
            # The feedback of an implicit integrator reads the state that came in.
            drive = self.feedback(drive, self.total("back ", x, p, state, dv))
        delta = self.step("step", drive, self.integral_step)
        now = self.sum("integral now", "++", state, delta)
        self.wire(self.sum("integral next", "++", now, delta) if d.im == TR else now, state)
        assert d.im in (BE, TR)
        return self.limited("", self.total("", x, p, now, dv))


class Inner(Parts):
    """Fixed point where the types are not all one, as pid_inner.py settles them: every inner block with its coefficient, output and accumulator type
    written. An integrator that keeps the period in its unit is drawn on the binary unit beside it, and the constant follows on the way to the sum."""
    def constants(self):
        from pid_inner import Controller as Rule
        c = self.c = Rule(self.dialog)
        self.dialog.check(not c.slope, type_field(self.dialog), f"{every()}: here the output would be {text(c.output)}, and no loop was recorded with "
                          "a period inside the type of the controller's output")
        self.ar = dict(RndMeth=c.mode, SaturateOnIntegerOverflow="on" if c.saturate else "off")
        self.notes = c.notes
        self.drawn = {}          # what each part is drawn on: (word, binary unit)
        for n, (word, unit) in c.types.items():
            while unit.numerator.bit_count() != 1 or unit.denominator.bit_count() != 1:
                unit = Fraction(2)**(unit.numerator.bit_length()-unit.denominator.bit_length())
            self.drawn[n] = word, unit

    def scaled(self, part, source, value, kind, out):
        return self.put(part, "Gain", source, Gain=real(value), ParamDataTypeStr=kind, OutDataTypeStr=text(out), **self.ar)

    def codes(self, part, source, factor, before, after):
        """after = before*factor in codes, where each is drawn on its own binary unit; nothing to draw where that changes nothing."""
        (w0, u0), (w1, u1) = before, after
        factor = factor*u1/u0
        if factor == 1 and before == after:
            return source
        size = factor.numerator.bit_length()
        self.dialog.check(size <= 32, "SampleTime", f"a period whose constant fits 32 bits inside a loop, it takes {size}")
        return self.scaled(part, source, factor, factor_type(factor), after)

    def times(self, name, into, source, part=None):
        c, kind, out = self.c, self.c.params[name], self.c.types[name]
        full = c.types[into][0], c.types[into][1]*kind[1]
        if power(full[1]) and power(out[1]):
            return self.scaled(part or name, source, c.k[name]*kind[1], text(kind), self.drawn[name])
        self.dialog.check(c.k[name] > 0, name[0], "a positive coefficient behind a type with the period in it")
        return self.codes(part or name, source, c.k[name]*c.ratio("product", full, out), self.drawn[into], self.drawn[name])

    def add(self, name, signs, terms, part=None):
        """terms: (what it is in the rule, the block)."""
        c, acc, out = self.c, self.c.types[name+" acc"], self.c.types[name]
        into = []
        for i, (kind, block) in enumerate(terms):
            if not power(c.types[kind][1]) or not power(acc[1]):
                block = self.codes(f"{part or name} term {i}", block, c.ratio("sum", c.types[kind], acc), self.drawn[kind], self.drawn[name+" acc"])
            into.append(block)
        direct = acc == out or power(acc[1]) and power(out[1])
        total = self.put((part or name)+("" if direct else " accumulator"), "Sum", *into, Inputs=signs, OutDataTypeStr=text(self.drawn[name if direct else name+" acc"]),
                         AccumDataTypeStr=text(self.drawn[name+" acc"]), **self.ar)
        return total if direct else self.codes(part or name, total, c.ratio("sum", acc, out), self.drawn[name+" acc"], self.drawn[name])

    def stepped(self, name, source):
        """The increment of an integrator on the type of its state."""
        k = self.c.k[name]
        self.dialog.check(isinstance(k, Fraction), "SampleTime", "a period whose step constant fits 32 bits")
        return self.codes(name+" step", source, k, self.drawn[self.into[name]], self.drawn[name])

    def grow(self, part, name, a, b):
        kind = text(self.drawn[name])
        return self.put(part, "Sum", a, b, Inputs="++", OutDataTypeStr=kind, AccumDataTypeStr=kind, **self.ar)

    def combine(self, part, blocks):
        c, d = self.c, self.dialog
        if len(c.terms) == 1:
            out = blocks[c.terms[0]]
        else:
            out = self.add("sum", "+"*len(c.terms), [(n, blocks[n]) for n in c.terms], part+"sum")
        return self.times("P gain", "sum", out, part+"P gain") if d.ideal else out

    def draw(self, x):
        d, c = self.dialog, self.c
        self.unit = c.output[1]          # (of the limits)
        self.into = dict(integral="integrand" if d.aw == BACK else "I gain", filter="N gain")
        now = {"x": x}
        if "P" in d.c and not d.ideal:
            now["P gain"] = self.times("P gain", "x", x)
        if "D" in d.c:
            u = self.times("D gain", "x", x)
            if d.fm:
                state = self.delay("filter", None, Fraction(0))
                now["N gain"] = self.times("N gain", "filter error", self.add("filter error", "+-", [("D gain", u), ("filter", state)]))
                self.wire(self.grow("filter next", "filter", state, self.stepped("filter", now["N gain"])), state)
            else:
                kind = text(self.drawn["difference"])
                u = self.codes("rate", u, c.k["difference"], self.drawn["D gain"], self.drawn["difference"])
                now["difference"] = self.put("difference", "Sum", u, self.delay("last", u, Fraction(0)), Inputs="+-", OutDataTypeStr=kind, AccumDataTypeStr=kind, **self.ar)
        if "I" not in d.c:
            return self.limited("", self.combine("", now))
        word, unit = self.drawn["integral"]
        drive, state = self.times("I gain", "x", x), self.delay("integral", None, c.start(I0, c.types["integral"][1])*unit)
        raw = self.combine("", dict(now, integral=state)) if d.im == FE else None
        if d.aw != "none":
            before = raw or self.combine("back ", dict(now, integral=state))
            if d.aw == BACK:
                gap = self.add("excess", "+-", [("raw", self.limited("back ", before)), ("raw", before)])
                drive = self.add("integrand", "++", [("I gain", drive), ("Kb gain", self.times("Kb gain", "excess", gap))])
            else:
                w, u = self.drawn["I gain"]
                self.grid, self.rail = text((w, u)), (-(1 << (w-1))*u, ((1 << (w-1))-1)*u)
                drive = self.feedback(drive, before)
        delta = self.stepped("integral", drive)
        after = self.grow("integral now", "integral", state, delta)
        self.wire(self.grow("integral next", "integral", after, delta) if d.im == TR else after, state)
        return self.limited("", raw or self.combine("", dict(now, integral=after)))


class Binary64(Parts):
    """Double precision: each part is one binary64 operation."""
    def constants(self):
        d = self.dialog
        t = float(d.period)
        self.c, self.grid, self.ar, self.accumulator, self.notes = None, "double", {}, {}, {}
        self.rail = -sys.float_info.max, sys.float_info.max
        self.integral_step = 1.0 if d.ki_ts else t
        if d.im == TR:
            self.integral_step /= 2
        self.filter_step = t/2 if d.fm == TR else t

    def value(self, field):
        return float(self.dialog.values[field])

    def gain(self, part, source, value, kind=None):
        return self.put(part, "Gain", source, Gain=repr(float(value)), OutDataTypeStr="double")

    def step(self, part, source, value):
        return self.gain(part, source, value)

    def derivative(self, x):
        d = self.dialog
        if d.fm == FE:
            return Parts.derivative(self, x)
        u, start = self.gain("D gain", x, self.value("D")), self.value(d.d0)
        if not d.fm:
            now = self.gain("rate", u, 1.0/float(d.period))
            return self.sum("difference", "+-", now, self.delay("last", now, start))
        q = self.filter_step*self.value("N")
        scale = 1.0/(1.0+q)
        state = self.delay("filter", None, start)
        now = self.sum("filter now", "++", u, self.gain("filter pole", state, (1.0-q)*scale if d.fm == TR else scale))
        self.wire(now, state)
        change = self.sum("filter change", "+-", now, state)
        return self.gain("N gain", self.gain("filter scale", change, scale), self.value("N"))


def expand(design, name, dialog):
    """The design with the controller drawn out, and the drawing. The last part keeps the name of the controller."""
    parts = (Parts if dialog.grid else Inner if dialog.library else Binary64)(name, dialog, design["blocks"])
    source = next(line["src"] for line in design["lines"] if line["dst"] == name)
    last = parts.draw(source)
    blocks = {n: dict(b) for n, b in design["blocks"].items() if n != name}
    blocks[name] = parts.blocks.pop(last)
    blocks.update(parts.blocks)
    drawn = [dict(line, **{end: name for end in ("src", "dst") if line[end] == last}) for line in parts.lines]
    lines = [dict(line) for line in design["lines"] if line["dst"] != name]
    return dict(blocks=blocks, lines=lines+drawn), parts

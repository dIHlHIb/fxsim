"""One Discrete PID Controller whose inner blocks are ordinary blocks, each with its own type fields. Host Intel, signed input, no reset.

A field that is not written keeps the rule of the ordinary block (ref/fxcore.py), here with units that need not be powers of two:
Gain: a coefficient of the input's word with the finest fraction that holds it; the full product in 8, 16 or 32 bits, or beyond 32 in its own word.
Integrator: the running sum of its raw input; the unit is the input's unit times T (T/2 for Trapezoidal). With a written type the step is a constant.
Sum: the widest word and the range of the term that reaches furthest, so the period may stay in the unit; 32 bits at least where the terms do not meet
by a shift. Its accumulator by the rule of the Sum, where a unit with the period in it counts with the next power of two.
A term comes to another unit by one stored constant, signed, of the word that the term itself has; in words other than 8, 16 and 32 bits by a product in double.
Where the types go round in a circle and no written field opens it, Simulink stops: the filter, and back-calculation.
With every field on one type this is pid_step.py, which answers those designs. Types here are (word, unit of one code)."""
import math
from fractions import Fraction

import fxgraph_lib as G
from pid_dialog import BACK, FE, HIGH, I0, LOW, TR
from pid_names import every
from pid_step import nearest, scaled

FIRST, SAME = "Inherit: Same as first input", "Inherit: Same as input"
RULES = ("Inherit: Inherit via internal rule", "Inherit: Inherit via back propagation")


def container(n):
    return next((b for b in (8, 16, 32) if b >= n), n)


def power(t):
    return t.numerator.bit_count() == t.denominator.bit_count() == 1


def hold(value, word):
    """The finest signed constant of that word: (code, unit)."""
    f = G.fc.gain_param_fl(value, 1, word, False)
    return nearest(scaled(value, f)), Fraction(2)**-f


def ceil_log2(q):
    n = q.numerator.bit_length()-q.denominator.bit_length()-1
    while Fraction(2)**n < q:
        n += 1
    return n


def text(t):
    """The type as a request writes it; a unit that is no power of two stands as a slope."""
    word, unit = t
    if power(unit):
        return G._tstr((1, word, unit.denominator.bit_length()-unit.numerator.bit_length()))
    return f"fixdt(1,{word},{float(unit)!r},0)"


class Circle(Exception):
    """The types of the inner blocks depend on each other all the way round."""


class Controller:
    """The interface of pid_step.Controller."""
    slope = None

    def __init__(self, d, watch=None):
        self.d, self.notes, self.tick, self.events, self.first, self.watch = d, {}, 0, 0, None, watch
        self.mode = d.b["RndMeth"].replace("Simplest", "Floor")
        self.saturate = d.b["SaturateOnIntegerOverflow"] == "on"
        self.x = d.x[1], Fraction(2)**-d.x[2]
        self.read = set()
        self.k, self.types, self.params = {}, {}, {}          # constants, types and coefficient types of the inner blocks
        self.build()
        word, unit = self.output
        self.grid = 1, word, unit.denominator.bit_length()-unit.numerator.bit_length()
        if not power(unit):
            self.slope = unit
        self.state = self.start(I0, self.types["integral"][1]) if "I" in d.c else 0
        self.filter = self.last = 0

    # ---- types
    def note(self, *seen):
        if self.watch:
            self.watch.seen.update(seen)

    def said(self, key, *choices):
        """The written type of a field, one of the choices, or None for the rule."""
        field = key+"DataTypeStr"
        self.read.add(field)
        v = self.d.fields.get(field)
        if v is None or v in RULES:
            return None
        if v in choices:
            self.note(f"{field}: {v}")
            return v
        t = G.fc._type_key(v)
        self.d.check(isinstance(t, tuple) and t[0] == 1 and t[1] in (8, 16, 32), field, "the library's rule, or a signed type of 8, 16 or 32 bits such as fixdt(1,16,8)")
        self.note(f"{field}: written")
        return t[1], Fraction(2)**-t[2]

    def inert(self):
        """A written field that no inner block reads must belong to a part that this controller has not. (Recorded: with all fields on one type
        the fields of absent parts change nothing.)"""
        d = self.d
        gone = ["Kt", "PProd", "IProd", "DProd", "NProd", "PCopy", "NCopy", "UngainTs", "UintegralTs", "ExternalSaturation", "SumI3", "SumI4"]
        gone += [] if "P" in d.c else ["P"]
        gone += [] if "I" in d.c else ["I", "Clamping"]
        gone += [] if d.aw == BACK else ["Kb", "SumI1", "SumI2"]
        gone += [] if d.aw == "clamping" else ["Clamping"]
        gone += [] if d.limited else ["Saturation"]
        gone += [] if "D" in d.c else ["D", "N", "Filter", "SumD", "SumNum", "Udiff", "Reciprocal"]
        gone += ["FilterDiff", "FilterDen", "SumDen", "SumNum", "Divide", "Reciprocal"] if d.fm == FE else []
        gone += ["Differentiator", "Udiff", "NTs"] if d.fm else ["N", "Filter", "SumD", "SumNum", "Divide"]
        for field in sorted(d.fields):
            d.check(field in self.read or field.startswith(tuple(gone)), field, f"the library's value, or {every()}: it is not known which inner type this field alone sets here")

    def constant(self, name, key, field, word):
        """A coefficient: on its written type, or on the finest one of the word that it multiplies."""
        value, t = self.d.values[key], self.said(field)
        self.d.check(value != 0, key, "a gain other than 0 here, for example 1")
        if t:
            word, unit = t
            code = nearest(value/unit)
            self.d.check(-(1 << (word-1)) <= code < 1 << (word-1) and code, key, f"a value that {text(t)} holds and does not round to 0")
        else:
            code, unit = hold(value, word)
        self.k[name], self.params[name] = code, (word, unit)
        if code*unit != value:
            self.notes[self.d.where+key] = dict(written=self.d.b[key], type=text((word, unit)), used=G.exact_value(code*unit), why="rounded to the type's precision")

    def gain(self, name, key, into, param=None, out=None):
        self.constant(name, key, param or key+"Param", into[0])
        word, unit = self.params[name]
        t = self.said(out or key+"GainOut", SAME)
        self.types[name] = into if t == SAME else t or (container(word+into[0]), into[1]*unit)
        self.d.check(self.types[name][0] <= 64, (out or key+"GainOut")+"DataTypeStr",
                     f"a written type such as fixdt(1,32,16): the library's rule would give a word of {self.types[name][0]} bits here")

    def add(self, name, key, inputs):
        out, acc = self.said(key+"Out", FIRST), self.said(key+"Accum", FIRST)
        out, acc = (inputs[0] if t == FIRST else t for t in (out, acc))
        reach = [u*2**(w-1) for w, u in inputs]
        shifts = all(power(u/inputs[0][1]) for _, u in inputs)
        if not out:
            word = max(w for w, _ in inputs)
            self.d.check(not 32 < word < 64, key+"OutDataTypeStr", f"a written type such as fixdt(1,32,16): one term has {word} bits, and the library's rule for this sum, which goes on "
                         "to 64 bits in Simulink, is not followed here")
            unit = max(reach)/2**(word-1)
            if word < 32 and any(not power(u/unit) for _, u in inputs):
                word, unit = 32, unit*Fraction(2)**(word-32)
                self.note("sum: 32 bits, its terms do not meet by a shift")
            out = word, unit
        if not acc:
            # The accumulator rule of the Sum (fxcore._sum_acc_rule), read with units.
            fine = min(u for _, u in inputs)
            whole, places = ceil_log2(sum(Fraction(2)**ceil_log2(u)*2**(w-1) for w, u in inputs))+1, ceil_log2(1/fine)
            if whole > ceil_log2(sum(reach))+1:
                self.note("accumulator: a unit with the period in it takes one more bit")
            if whole+places <= 32 and shifts:
                acc = 32, fine
                self.note("accumulator: the exact sum in 32 bits")
            elif not power(out[1]):
                acc = out
                self.note("accumulator: the type of the output")
            else:
                word = max(32, out[0])
                kept = min(-ceil_log2(out[1]), places)
                long = max(64, -(-(whole+places)//32)*32)
                other = places-(long-word) if self.saturate else min(places, word-whole)-(64-word) if word > 32 else word-whole
                acc = word, Fraction(2)**-max(kept, other)
                self.note("accumulator: fewer places than the inputs")
        self.types[name], self.types[name+" acc"] = out, acc

    def integrator(self, name, key, method, into):
        t = self.said(key+"Out")
        step = self.d.period/(2 if method == TR else 1)
        if not t:
            self.types[name], self.k[name] = (into[0], into[1]*step), Fraction(1)
            return
        self.types[name] = t
        ratio = step*into[1]/t[1]
        if power(ratio):
            self.k[name] = ratio
            self.note(f"{key}: a shift")
            return
        self.d.check(power(into[1]), key+"OutDataTypeStr", "the library's rule here: behind a type with the period in it nothing was compared with Simulink")
        from fxperiod_gain import coefficients
        fi, fo = -ceil_log2(into[1]), -ceil_log2(t[1])
        c, = coefficients([math.ldexp(float(step), fo-fi)], (1, into[0], fi), None)
        self.k[name] = c if isinstance(c, float) else Fraction(c[0], 1 << c[1])
        self.note(f"{key}: {'a product in double' if isinstance(c, float) else 'a stored constant'}")

    def ring_of_filter(self, t):
        """The filter error, N and the filter state stand in a circle: begin at a written type."""
        d = self.d
        def rest(first):
            order = ["error", "N", "state"]
            i = order.index(first)
            for part in order[i+1:]+order[:i+1]:
                if part == "error":
                    self.add("filter error", "SumD", [t["D gain"], t["filter"]])
                elif part == "N":
                    self.gain("N gain", "N", t["filter error"])
                else:
                    self.integrator("filter", "Filter", d.fm, t["N gain"])
        for part, name, key in (("state", "filter", "FilterOut"), ("error", "filter error", "SumDOut"), ("N", "N gain", "NGainOut")):
            first = self.said(key)
            if first:
                t[name] = first
                self.note(f"filter: opened by {key}DataTypeStr")
                rest(part)
                return rest(part)          # (once more, now that every type is there)
        raise Circle

    def ring_of_correction(self, t):
        """The type that enters the integral under back-calculation, before the integral has one."""
        d = self.d
        if self.said("IntegratorOut"):
            self.note("back-calculation: opened by IntegratorOutDataTypeStr")
            t["integral"] = self.said("IntegratorOut")
            return
        first = self.said("SumI1Out")
        name = "SumI1Out"
        if not first:
            kb = self.said("KbOut")
            name = "KbOut"
            if kb:
                t["Kb gain"] = kb
            else:
                gap, out = self.said("SumI2Out"), self.said("SumOut")
                name = "SumI2Out" if gap else "SumOut"
                if gap:
                    t["excess"] = gap
                elif out and not d.ideal:
                    self.add("excess", "SumI2", [out, out])
                else:
                    raise Circle
                self.gain("Kb gain", "Kb", t["excess"], "KbParam", "KbOut")
            self.add("integrand", "SumI1", [t["I gain"], t["Kb gain"]])
            first = t["integrand"]
        self.note(f"back-calculation: opened by {name}DataTypeStr")
        self.integrator("integral", "Integrator", d.im, first)

    def build(self):
        d, t = self.d, self.types
        terms = ["x"] if d.ideal else []
        t["x"] = self.x
        if "P" in d.c and not d.ideal:
            self.gain("P gain", "P", self.x)
            terms.append("P gain")
        if "I" in d.c:
            self.gain("I gain", "I", self.x)
            if d.aw == BACK:
                self.ring_of_correction(t)
            else:
                self.integrator("integral", "Integrator", d.im, t["I gain"])
            terms.append("integral")
        if "D" in d.c:
            self.gain("D gain", "D", self.x)
            if d.fm:
                d.check(d.fm == FE, "FilterMethod", f"{FE} where the types are not all one")
                self.ring_of_filter(t)
                terms.append("N gain")
            else:
                own = self.said("DifferentiatorOut")
                t["difference"] = own or (t["D gain"][0], t["D gain"][1]/d.period)
                self.k["difference"] = Fraction(1)
                if own:
                    ratio = t["D gain"][1]/d.period/own[1]
                    if not power(ratio):
                        code, unit = hold(Fraction(1/float(d.period)), 16 if own[0] <= 16 else 32)
                        ratio = code*unit*t["D gain"][1]/own[1]
                    self.k["difference"] = ratio
                terms.append("difference")
        self.terms = terms
        if len(terms) == 1:
            t["sum"] = t["sum acc"] = t[terms[0]]
        else:
            self.add("sum", "Sum", [t[n] for n in terms])
        self.raw = "sum"
        if d.ideal:
            self.gain("P gain", "P", t["sum"])
            self.raw = "P gain"
        self.output = t["raw"] = t[self.raw]
        if d.limited:
            own = self.said("SaturationOut", SAME)
            d.check(own in (None, SAME, self.output), "SaturationOutDataTypeStr", "the library's value, Inherit: Same as input, or the type that comes in, "+text(self.output))
            for key in (LOW, HIGH):
                self.k[key] = self.start(key, self.output[1], self.output[0])
        if d.aw == BACK:
            self.add("excess", "SumI2", [self.output, self.output])
            self.gain("Kb gain", "Kb", t["excess"], "KbParam", "KbOut")
            self.add("integrand", "SumI1", [t["I gain"], t["Kb gain"]])
            self.integrator("integral", "Integrator", d.im, t["integrand"])

    def start(self, key, unit, word=None):
        """A limit or a start value in codes."""
        word = word or self.types["integral"][0]
        value = self.d.values[key]
        code = nearest(Fraction(float(value/unit)))          # (reckoned in double: it shows beyond 53 bits)
        if code != nearest(value/unit):
            self.note(f"{key}: rounded in double")
        self.d.check(-(1 << (word-1)) <= code < 1 << (word-1), key, f"a value that {text((word, unit))} holds")
        if code*unit != value:
            self.notes[self.d.where+key] = dict(written=self.d.b[key], type=text((word, unit)), used=G.exact_value(code*unit), why="rounded to the type's precision")
        return code

    # ---- words
    def fit(self, n, word, at):
        rail = 1 << (word-1)
        if -rail <= n < rail:
            return n
        if self.watch:
            self.watch.overflow(at, self.saturate)
        if self.first is None:
            self.first = self.tick
        self.events += 1
        return min(rail-1, max(-rail, n)) if self.saturate else (n+rail) % (2*rail)-rail

    def ratio(self, name, a, b):
        """What brings a code of type a to type b: a shift, one stored constant of the word of a, or the ratio in double."""
        r = a[1]/b[1]
        if power(r):
            return r
        # Compared with the original on a Mac, 28 December 2026: of 497 drawn around it 155 had other last bits, none of them in these three cases; with one type for all
        # inner types, or the library's, no such one is known (186 recorded designs and the plain draws).
        finer = b[1] < a[1]
        self.d.check(not self.d.fields or (a[0], b[0], finer) in ((32, 32, False), (16, 32, True)) or (a[0], b[0], finer) == (16, 32, False) and self.mode in ("Floor", "Ceiling"), "SampleTime",
                     f"a power of two such as 0.25, or one type for all inner types: some of these types are written, and here a value of {a[0]} bits whose unit holds the period is brought to {b[0]} bits with a "
                     f"{'finer' if finer else 'coarser'} unit, and Simulink's last bits differ there")
        if a[0] not in (8, 16, 32):
            self.note(f"{name}: a product in double between two units, from {'more' if a[0] > 32 else 'less'} than 32 bits")
            return Fraction(float(r))
        code, unit = hold(r, a[0])
        self.note(f"{name}: a stored constant between two units")
        return code*unit

    def cast(self, n, a, b, at):
        return n if a == b else self.rounded(n*self.ratio(at, a, b), b[0], at)

    def rounded(self, q, word, at):
        q = Fraction(q)
        if self.watch:
            self.watch.round(at, q.numerator, q.denominator, self.mode)
        return self.fit(G.fc._round_quot(q.numerator, q.denominator, self.mode), word, at)

    def times(self, name, n, into):
        full, out = (into[0], into[1]*self.params[name][1]), self.types[name]
        # The product has more bits than its factor: on the unit of the output it still has to be brought into the word.
        return self.rounded(n*self.k[name]*self.ratio("product", full, out), out[0], "product")

    def sum(self, name, terms):
        acc, y = self.types[name+" acc"], None
        for sign, n, t in terms:
            v = self.cast(n, t, acc, "sum")
            y = v if y is None else self.fit(y+sign*v, acc[0], "sum")
        return self.cast(y, acc, self.types[name], "sum")

    def total(self, now):
        """The branches in their order, before the limits."""
        t = self.types
        y = now[self.terms[0]] if len(self.terms) == 1 else self.sum("sum", [(1, now[n], t[n]) for n in self.terms])
        return self.times("P gain", y, t["sum"]) if self.d.ideal else y

    def limit(self, y):
        return min(self.k[HIGH], max(self.k[LOW], y)) if self.d.limited else y

    def advance(self, x):
        d, t, now = self.d, self.types, {"x": x}
        if "P" in d.c and not d.ideal:
            now["P gain"] = self.times("P gain", x, self.x)
        if "D" in d.c:
            u = self.times("D gain", x, self.x)
            if d.fm:
                error = self.sum("filter error", [(1, u, t["D gain"]), (-1, self.filter, t["filter"])])
                now["N gain"] = self.times("N gain", error, t["filter error"])
                self.filter = self.fit(self.filter+self.rounded(now["N gain"]*self.k["filter"], t["filter"][0], "filter"), t["filter"][0], "filter")
            else:
                held = self.rounded(u*self.k["difference"], t["difference"][0], "filter") if self.k["difference"] != 1 else u
                now["difference"], self.last = self.fit(held-self.last, t["difference"][0], "filter"), held
        if "I" in d.c:
            drive, now["integral"], word = self.times("I gain", x, self.x), self.state, t["integral"][0]
            if d.aw != "none":
                raw = self.total(now)
                y = self.limit(raw)
                if d.aw == BACK:
                    gap = self.sum("excess", [(1, y, self.output), (-1, raw, self.output)])
                    if gap:
                        self.note(f"correction: {d.im}")
                    drive = self.sum("integrand", [(1, drive, t["I gain"]), (1, self.times("Kb gain", gap, t["excess"]), t["Kb gain"])])
                else:
                    asked = drive
                    if (raw-y)*drive*(self.k["P gain"] if d.ideal else 1) > 0:
                        drive = 0
                    if self.watch:
                        self.watch.clamp(asked, drive, raw-y, d.im)
            delta = self.rounded(drive*self.k["integral"], word, "step") if self.k["integral"] != 1 else drive
            after = self.fit(self.state+delta, word, "state")
            if d.im != FE:
                now["integral"] = after
            self.state = self.fit(after+delta, word, "state") if d.im == TR else after
        self.tick += 1
        raw = self.total(now)
        if self.watch and d.limited:
            self.watch.limits(raw, self.k[LOW], self.k[HIGH], d)
        return self.limit(raw)

    def type_text(self):
        return text(self.output)

    def diagnostics(self, name, words):
        from pid_step import Controller as Pinned
        self.f = self.grid[2]
        return Pinned.diagnostics(self, name, words)

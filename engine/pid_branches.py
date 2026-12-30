"""Which branches of the PID rule did this run go through, and was each of them recorded?

A form in pid_alone_cells.csv or pid_loop_cells.csv says that such a controller was compared with Simulink. It does not say that its limits were
ever reached, that clamping ever stopped the integral, or that a word ever wrapped. So the controller runs once more under watch, and every
branch that its words really took must stand in pid_branches.csv with a recorded design that took it too: one written type
(written), types that are not all one or not written (inner) and double apart, since they are three rules. A branch without a recording is refused, and the refusal names it. Admission only: no word comes from here."""
import csv
from pathlib import Path

import fxgraph_lib as G
import pid_step
from pid_dialog import D0, FE, HIGH, I0, LOW, PREV, TR

FIELD = dict(limit="LimitOutput", clamping="AntiWindupMode", correction="AntiWindupMode", rounding="RndMeth", tie="RndMeth",
             wrap="SaturateOnIntegerOverflow", saturation="SaturateOnIntegerOverflow", step="SampleTime", rate="SampleTime", input="Precision", period="SampleTime", accumulator="Precision")


def recorded():
    with Path(__file__).with_name("pid_branches.csv").open(newline="") as rows:
        return {(r[0], r[1]) for r in list(csv.reader(rows))[1:]}


class Watch:
    """The set of branches taken so far; the word before the colon says which setting it belongs to."""
    def __init__(self):
        self.seen = set()

    def round(self, at, n, den, mode):
        """The rounding counts where it had something to do; a mode counts where Floor would give another word."""
        rest = n % den
        if not rest:
            return
        self.seen.add(f"rounding: {at}")
        if mode == "Floor" or G.fc._round_quot(n, den, mode) != n//den:
            self.seen.add(f"rounding: {mode}")
        if 2*rest == den:
            self.seen.add(f"tie: {mode}")

    def overflow(self, at, saturate):
        self.seen.add(f"{'saturation' if saturate else 'wrap'}: {at}")

    def limits(self, raw, low, high, d):
        if raw > high:
            self.seen.add("limit: upper reached")
        if raw < low:
            self.seen.add("limit: lower reached")

    def clamp(self, before, after, outside, im):
        if outside and before:
            self.seen.add(f"clamping: {'stops the integral' if not after else 'lets the integral come back'}, {im}")


def constants(d, used=()):
    """What the dialog alone decides."""
    out = set()
    for k in d.active:
        v = d.values.get(k)
        if k in ("P", "I", "D", "N", "Kb") and v is not None:
            if v < 0:
                out.add(f"{k}: negative")
            elif not v:
                out.add(f"{k}: zero")
        if k in (I0, D0, PREV) and v:
            out.add(f"{k}: not zero")
    if d.limited and not d.values[LOW] < 0 < d.values[HIGH]:
        out.add("limit: zero is a limit" if not d.values[LOW]*d.values[HIGH] else "limit: both limits are above zero" if d.values[LOW] > 0 else "limit: both limits are below zero")
    out |= {f"{k.rpartition('.')[2]}: rounded" for k in used}
    return out


def factor(kind, scale):
    if isinstance(scale, float):
        return f"{kind}: a product in double"
    return f"{kind}: {'a shift' if scale.numerator.bit_count() == scale.denominator.bit_count() == 1 else 'a stored constant'}"


class Written(pid_step.Controller):
    """pid_step.Controller under watch. One written type."""
    def __init__(self, d):
        self.watch, self.at = Watch(), "setup"
        super().__init__(d)
        seen = self.watch.seen
        seen |= constants(d, self.notes)
        if "I" in d.c:
            seen.add(factor("step", self.step))
        if d.fm == FE:
            seen.add(factor("step", self.filter_step).replace("step", "step of the filter"))
        if "D" in d.c and not d.fm:
            seen.add(factor("rate", self.reciprocal))
        gap = d.x[2]-d.grid[2]
        seen.add(f"input: {'finer than' if gap > 0 else 'coarser than' if gap < 0 else 'on'} the written type's grid")

    def fit(self, word):
        if not self.low <= word <= self.high:
            self.watch.overflow(self.at, self.saturate)
        return super().fit(word)

    def ratio(self, n, den):
        self.watch.round(self.at, n, den, self.mode)
        return super().ratio(n, den)

    def within(self, at, rule, *args):
        before, self.at = self.at, at
        try:
            return rule(*args)
        finally:
            self.at = before

    def factor(self, code, scale):
        at = self.at if self.at == "filter" else "product" if scale is self.input_unit else "step"
        if isinstance(scale, float):
            self.watch.seen.add("rounding: step in double")
        return self.within(at, super().factor, code, scale)

    def derivative(self, z):
        return self.within("filter", super().derivative, z)

    def output(self, p, m, derivative):
        raw, y = self.within("sum", super().output, p, m, derivative)
        if self.d.limited:
            self.watch.limits(raw, self.k[LOW], self.k[HIGH], self.d)
        return raw, y

    def feedback(self, drive, raw, y):
        out = self.within("feedback", super().feedback, drive, raw, y)
        if self.d.aw == "clamping":
            self.watch.clamp(drive, out, raw != y, self.d.im)
        elif raw != y:
            self.watch.seen.add(f"correction: {self.d.im}")
        return out

    def advance(self, *args, **more):
        self.at = "state"
        return super().advance(*args, **more)


class Double:
    """The operations of pid_parts.Binary64, each one binary64 operation, under watch."""
    def __init__(self, d):
        self.d, self.watch = d, Watch()
        self.watch.seen |= constants(d)
        self.v = {k: float(v) for k, v in d.values.items() if v is not None}
        t = float(d.period)
        self.step = t/2 if d.im == TR else t
        self.rate = 1.0/t
        q = (t/2 if d.fm == TR else t)*self.v.get("N", 0.0)
        self.scale = 1.0/(1.0+q)
        self.pole = (1.0-q)*self.scale if d.fm == TR else self.scale
        self.t = t
        self.integral = self.v[I0] if "I" in d.c else 0.0
        self.delay = self.v[d.d0] if "D" in d.c else 0.0

    def derivative(self, x):
        u, w, method = x*self.v["D"], self.delay, self.d.fm
        if not method:
            self.delay = u*self.rate
            return self.delay-w
        if method == FE:
            y = (u-w)*self.v["N"]
            self.delay = w+y*self.t
            return y
        self.delay = u+w*self.pole
        return (self.delay-w)*self.scale*self.v["N"]

    def limited(self, raw):
        return min(self.v[HIGH], max(self.v[LOW], raw)) if self.d.limited else raw

    def total(self, x, m, dv):
        d = self.d
        terms = [t for t in (x if d.ideal else x*self.v["P"], m, dv) if t is not None]
        out = terms[0]
        for t in terms[1:]:
            out += t
        return out*self.v["P"] if d.ideal else out

    def advance(self, x):
        d, v = self.d, self.v
        dv, m = self.derivative(x) if "D" in d.c else None, None
        if "I" in d.c:
            drive, m = x*v["I"], self.integral
            if d.aw != "none":
                raw = self.total(x, m, dv)
                gap = self.limited(raw)-raw
                if d.aw == "clamping":
                    after = 0.0 if -gap*drive*(v["P"] if d.ideal else 1.0) > 0 else drive
                    self.watch.clamp(drive, after, gap, d.im)
                    drive = after
                else:
                    if gap:
                        self.watch.seen.add(f"correction: {d.im}")
                    drive += gap*v["Kb"]
            delta = drive*self.step
            now = m+delta
            self.integral = now+delta if d.im == TR else now
            if d.im != FE:
                m = now
        raw = self.total(x, m, dv)
        if d.limited:
            self.watch.limits(raw, v[LOW], v[HIGH], d)
        return self.limited(raw)


def watched(d):
    if not d.grid and not d.library:
        return Double(d)
    if d.library:
        import pid_inner
        watch = Watch()
        c = pid_inner.Controller(d, watch)
        watch.seen |= constants(d, c.notes)
        # (Request 03: the same rule failed with 8-bit inputs and in words beyond 32 bits, so each has to show itself.)
        watch.seen.add(f"input: {d.x[1]} bits")
        watch.seen |= {f"word beyond 32 bits: {n}" for n, (word, _) in c.types.items() if word > 32}
        if any(not pid_inner.power(unit) for _, unit in c.types.values()):
            watch.seen.add("period: inside a type")
        if c.slope:
            watch.seen.add("period: inside the type of the output")
        c.inert()
        return c
    return Written(d)


def check(d, seen):
    """Refuse a run that took a branch which no recording took."""
    types = "written" if d.grid else "inner" if d.library else "double"
    known = recorded()
    for branch in sorted(seen):
        if (types, branch) not in known:
            word, _, what = branch.partition(": ")
            field = FIELD.get(word, word if word in d.b or word in d.fields else "Precision")
            change = {"RndMeth": "Floor", "P": "a positive gain such as 1", "I": "a positive gain such as 1", "D": "a positive gain such as 1",
                      "SaturateOnIntegerOverflow": "on" if word == "wrap" else "off"}.get(field)
            hint = f"{change}, which changes the arithmetic" if change else "a run that Simulink was recorded on"
            d.check(False, field, f"{hint}: here the controller takes a branch no recording took ({branch})")

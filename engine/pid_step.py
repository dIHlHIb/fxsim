"""One synchronous discrete controller. All changing quantities are stored integers."""
from fractions import Fraction

import fxgraph_lib as G
from pid_dialog import BACK, BE, FE, HIGH, I0, LOW, TR


def scaled(value, f):
    return value * Fraction(2)**f


def nearest(value):
    return G.fc._round_quot(*value.as_integer_ratio(), "Nearest")


def coefficient(value, sign, width):
    """Finest fitting fraction for a strictly positive inherited coefficient."""
    f = width-sign + value.denominator.bit_length() - value.numerator.bit_length() + 1
    while nearest(scaled(value, f)) >= 1 << (width-sign):
        f -= 1
    return sign, width, f


def clock_factor(t, grid):
    """A binary shift is exact. A non-shift is a stored unsigned multiplier, by the one rule of fxperiod_gain.py."""
    if t.numerator.bit_count() == t.denominator.bit_count() == 1:
        return t
    from fxperiod_gain import coefficients
    factor, = coefficients([float(t)], grid, None)
    return factor if isinstance(factor, float) else Fraction(factor[0], 1 << factor[1])


def reset(mode, now, last, prior, delay):
    if mode == "none":
        return False
    if mode == "level":
        return bool(now or last)
    if delay:
        rising = last < 0 <= now or last == 0 < now and prior >= 0
        falling = last > 0 >= now or last == 0 > now and prior <= 0
    else:
        rising, falling = last <= 0 < now, last > 0 >= now
    return rising if mode == "rising" else falling if mode == "falling" else rising or falling


class Controller:
    def __init__(self, dialog):
        d = self.d = dialog
        self.mode = d.b["RndMeth"].replace("Simplest", "Floor")
        self.saturate = d.b["SaturateOnIntegerOverflow"] == "on"
        self.step = (1 if d.ki_ts else d.period) / Fraction(2 if d.im == TR else 1)
        self.pi_scale = self.slope = None
        self.filter_step = d.period
        if d.grid and d.extended:
            self.step = clock_factor(self.step, d.grid)
            self.filter_step = clock_factor(d.period, d.grid)
        self.input_unit = Fraction(2)**-d.x[2]
        self.notes = {}
        self.k = {}
        if d.grid:
            self.grid = d.grid
            for field in d.active:
                self.parameter(field, d.grid)
        else:
            s, w, f = d.x
            for branch in d.c:
                gain = coefficient(d.values[branch], s, w)
                self.parameter(branch, gain)
            bits = next((b for b in (8, 16, 32) if b >= 2*w), 2*w)
            # Inheritance changes the state unit. One drive code is one increment.
            shift = 0
            if d.c == "PI":
                # Unit gains on the same full-product grid. Retain the raw
                # integral word and convert its T-scaled unit at the sum.
                # Fit the positive ratio once, including a possible carry
                # over the signed rail. Keep the comparison off the draw.
                _, _, places = coefficient(self.step, s, bits)
                self.pi_stored = scaled(Fraction(nearest(scaled(self.step, places))), -places)
                self.pi_scale = self.pi_stored if d.stored_publication else self.step
            elif d.c == "I":
                if self.step.numerator.bit_count() == self.step.denominator.bit_count() == 1:
                    shift = self.step.denominator.bit_length() - self.step.numerator.bit_length()
                else:
                    self.slope = scaled(self.step, -f-gain[2])
                    shift = self.step.denominator.bit_length()-self.step.numerator.bit_length()
            self.grid = s, bits, f + gain[2] + shift
            self.step = Fraction(1)
        s, w, self.f = self.grid
        self.low, self.high = -(s << (w-s)), (1 << (w-s))-1
        self.unit = 1 << max(0, self.f)
        self.tick = self.integral = self.delay = self.last = self.prior = 0
        self.events = 0
        self.first = None
        if "D" in d.c:
            self.prepare_filter()

    def parameter(self, field, grid):
        requested = self.d.values[field]
        word = self.k[field] = nearest(scaled(requested, grid[2]))
        used = scaled(Fraction(word), -grid[2])
        if requested != used:
            self.notes[self.d.where+field] = dict(written=self.d.b[field], type=G._tstr(grid),
                                                  used=G.exact_value(used), why="rounded to the type's precision")

    def fit(self, word):
        if self.low <= word <= self.high:
            return word
        if self.first is None:
            self.first = self.tick
        self.events += 1
        if self.saturate:
            return min(self.high, max(self.low, word))
        return self.low + (word-self.low) % (1 << self.grid[1])

    def ratio(self, n, den):
        return self.fit(G.fc._round_quot(n, den, self.mode))

    def multiply(self, a, b):
        return self.ratio(a*b, self.unit)

    def factor(self, code, scale):
        if isinstance(scale, float):
            value = code*scale
            if self.d.b["RndMeth"] == "Simplest":
                return self.fit(int(value))
            return self.ratio(*value.as_integer_ratio())
        return self.ratio(code*scale.numerator, scale.denominator)

    def prepare_filter(self):
        t, method = self.d.period, self.d.fm
        if not method:
            self.reciprocal = 1/t
            if t.numerator & (t.numerator-1):
                # A non-shift clock is a rounded binary64 sample-time coefficient.
                x = Fraction(1/float(t))
                s, w, _ = self.grid
                _, _, f = coefficient(x, s, 16 if w <= 16 else 32)
                self.reciprocal = scaled(Fraction(nearest(scaled(x, f))), -f)
        elif method != FE:
            lead = self.fit(self.unit+self.k["N"])
            self.d.check(lead > 0, "N", "a positive converted 1+N, e.g. N=0.5")
            self.beta = self.ratio(self.unit*self.unit, lead)
            tail = -self.unit if method == BE else self.fit(self.k["N"]-self.unit)
            self.alpha = self.multiply(tail, self.beta)

    def derivative(self, z):
        w, method = self.delay, self.d.fm
        if not method:
            self.delay = self.factor(z, self.reciprocal)
            return self.fit(self.delay-w)
        if method == FE:
            y = self.multiply(self.k["N"], self.fit(z-w))
            self.delay = self.fit(w+self.factor(y, self.filter_step))
            return y
        self.delay = self.fit(z-self.multiply(self.alpha, w))
        difference = self.fit(self.delay+self.fit(-w))
        return self.multiply(self.k["N"], self.multiply(self.beta, difference))

    def output(self, p, m, derivative):
        if self.pi_scale is not None:
            published = self.factor(m, self.pi_scale)
            if self.pi_scale != self.pi_stored:
                # Inherited PI uses Floor and wrap. Compare before the
                # common modular addition, without counting extra events.
                stored = (m*self.pi_stored.numerator) // self.pi_stored.denominator
                if published != stored:
                    self.d.check(False, "Precision", f"an explicit grid such as fixdt(1,32,16) "
                                 f"(inherited PI scale conversions disagree at tick {self.tick})")
            m = published
        raw = self.fit(p+m) if "I" in self.d.c else p
        if "D" in self.d.c:
            raw = self.fit(raw+derivative)
        if self.d.ideal:
            raw = self.multiply(self.k["P"], raw)
        y = min(self.k[HIGH], max(self.k[LOW], raw)) if self.d.limited else raw
        return raw, y

    def feedback(self, drive, raw, y):
        if self.d.aw == BACK:
            correction = self.multiply(self.k["Kb"], self.fit(y-raw))
            return self.fit(drive+correction)
        sign = self.k["P"] if self.d.ideal else 1
        return 0 if (raw-y)*drive*sign > 0 else drive

    def advance(self, x, rst=0, i0=None, d0=None):
        """Load, publish and commit one tick. Keep both edge histories across calls."""
        d = self.d
        initial = self.tick == 0
        old = self.integral
        if "I" in d.c and (initial or reset(d.reset, rst, self.last, self.prior, False)):
            self.integral = i0 if d.external else self.k.get(I0, 0)
            if initial and not d.external:
                old = self.integral
        if "D" in d.c and (initial or reset(d.reset, rst, self.last, self.prior, d.fm != FE)):
            self.delay = d0 if d.external else self.k[d.d0]
        self.prior, self.last = self.last, rst

        def product(gain):
            value = self.k[gain]*x
            return self.factor(value, self.input_unit) if d.grid else value

        derivative = self.derivative(product("D")) if "D" in d.c else 0
        if d.ideal:
            p = self.factor(x*self.unit, self.input_unit)
        else:
            p = product("P") if "P" in d.c else 0
        published = self.integral
        if "I" in d.c:
            drive = product("I")
            if d.im == FE:
                raw, y = self.output(p, published, derivative)
            elif d.aw != "none":
                # A separate sum sees the incoming state even on a reset tick.
                raw, y = self.output(p, old, derivative)
            if d.aw != "none":
                drive = self.feedback(drive, raw, y)
            delta = self.factor(drive, self.step)
            self.integral = self.fit(self.integral+delta)
            if d.im != FE:
                published = self.integral
            if d.im == TR:
                self.integral = self.fit(published+delta)
        if "I" not in d.c or d.im != FE:
            _, y = self.output(p, published, derivative)
        self.tick += 1
        return y

    def type_text(self):
        if self.slope is not None:
            return f"fixdt({self.grid[0]},{self.grid[1]},{float(self.slope)!r},0)"
        return G._tstr(self.grid)

    def diagnostics(self, name, words):
        sat = self.events if self.saturate else 0
        wraps = self.events-sat
        action = "saturation" if self.saturate else "wrap"
        scale = self.slope or Fraction(2)**-self.f
        row = dict(type=self.type_text(), wraps=wraps, saturations=sat, divisions_by_zero=0,
                   first_wrap_step=self.first if wraps else None, first_saturation_step=self.first if sat else None,
                   first_division_by_zero_step=None, stored_min=min(words), stored_max=max(words),
                   min=G.exact_value(min(words)*scale),
                   max=G.exact_value(max(words)*scale))
        summary = dict(total_wraps=wraps, total_saturations=sat, blocks_divided_by_zero=[],
                       blocks_wrapped=[name] if wraps else [], blocks_saturated=[name] if sat else [],
                       first_event=[self.first, name, action] if self.events else None)
        return dict(summary=summary, blocks={name: row},
                    definition="Overflows at controller arithmetic casts, excluding output limiting.")

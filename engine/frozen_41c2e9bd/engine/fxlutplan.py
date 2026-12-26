""
from dataclasses import dataclass, field

RM_NAMES = ("Floor", "Ceiling", "Zero", "Nearest", "Round", "Convergent")
MAX_WL = 4096


class PlanError(Exception):
    ""


def _need(cond, what):
    if not cond:
        raise PlanError("lookup compile record: " + what)


def _type(t, what):
    _need(isinstance(t, tuple) and len(t) == 3 and all(isinstance(v, int) and not isinstance(v, bool) for v in t),
          "%s must be an (s, w, f) tuple of ints, got %r" % (what, t))


    _need(t[0] in (0, 1) and 1 <= t[1] <= MAX_WL, "%s %r: signedness 0/1 and word 1..%d" % (what, t, MAX_WL))
    return t


def _table_type(t):
    ""
    return t if t == "double" else _type(t, "table type")


def _word(t, what):
    _need(isinstance(t, tuple), "%s %r has no word length for the cost counter" % (what, t))
    return t[1]


def trange(t):
    s, w = t[0], t[1]
    return (-(1 << (w - 1)), (1 << (w - 1)) - 1) if s else (0, (1 << w) - 1)


def _ints(v, what):
    v = tuple(v)
    _need(all(isinstance(x, int) and not isinstance(x, bool) for x in v), "%s must be integers" % what)
    return v


def _increasing(v, what):
    _need(len(v) >= 2 and all(b > a for a, b in zip(v, v[1:])), "%s must be at least 2 and strictly increasing" % what)


def _within(v, t, what):
    lo, hi = trange(t)
    _need(all(lo <= x <= hi for x in v), "%s outside %r" % (what, t))


def _source(s, what):
    _need(s in ("explicit", "same as output", "same as input", "inherited rule", "internal rule"),
          "%s source %r" % (what, s))
    return s


def _check_cast(tok, frm, to, rounding, saturate, what):
    ""
    want = (frm[2] - to[2], RM_NAMES.index(rounding), to[0], to[1], 1 if saturate else 0)
    try:
        got = tuple(int(v) for v in str(tok).split())
    except ValueError:
        got = None
    _need(got == want, "%s cast %r does not match %r -> %r (%s, %s): expected %r"
          % (what, tok, frm, to, rounding, "saturate" if saturate else "wrap", " ".join(map(str, want))))


def _check_align(sa, sb, in_t, bp_t, what):
    ""
    F = max(in_t[2], bp_t[2])
    _need((sa, sb) == (F - in_t[2], F - bp_t[2]), "%s alignment shifts (%d, %d) do not match input %r and breakpoints "
          "%r: expected (%d, %d)" % (what, sa, sb, in_t, bp_t, F - in_t[2], F - bp_t[2]))


def _check_dsh(dsh, table_type, it, what):
    tf = table_type[2] if isinstance(table_type, tuple) else it[2]
    _need(dsh == max(tf, it[2]) - it[2], "%s step shift %d does not match table %r and intermediate %r"
          % (what, dsh, table_type, it))


@dataclass(frozen=True)
class LutIndex:
    ""
    block: str
    method: str
    in_type: tuple
    bp_type: tuple
    table_type: tuple
    out_type: tuple
    sa: int
    sb: int
    bps: tuple
    outs: tuple


    table_conv: tuple = None
    op: str = field(default="LUT", init=False)

    def __post_init__(self):
        _need(self.method in ("Flat", "Nearest"), "method %r" % self.method)
        for k in ("in_type", "bp_type", "out_type"):
            _type(getattr(self, k), k)
        _table_type(self.table_type)
        object.__setattr__(self, "bps", _ints(self.bps, "breakpoints"))
        object.__setattr__(self, "outs", _ints(self.outs, "outputs"))
        _increasing(self.bps, "breakpoints")
        _need(len(self.outs) == len(self.bps), "one output value per breakpoint")
        _need(self.sa >= 0 and self.sb >= 0, "alignment shifts >= 0")
        _check_align(self.sa, self.sb, self.in_type, self.bp_type, "index table")
        _within(self.bps, self.bp_type, "breakpoints")
        _within(self.outs, self.out_type, "output values")

    @property
    def mode(self):
        return 0 if self.method == "Flat" else 1

    def stored_bits(self):
        ""
        return len(self.bps) * (_word(self.table_type, "table type") + self.bp_type[1])


def _named_word(declared, source, compiled, out_type):
    ""
    if declared is not None:
        return declared[1]
    if source == "same as output" and out_type:
        return out_type[1]
    return compiled[1]


@dataclass(frozen=True)
class LutLinear:
    ""
    block: str
    in_type: tuple
    bp_type: tuple
    table_type: tuple
    intermediate: tuple
    intermediate_source: str
    intermediate_declared: object
    frac_type: tuple
    frac_source: str
    frac_declared: object
    out_type: tuple
    out_cast: str
    rounding: str
    saturate: bool
    use_last: bool
    sa: int
    sb: int
    bps: tuple
    tab: tuple
    slopes: tuple
    dsh: int
    table_conv: tuple = None


    magnitude_slope: bool = False

    frac_carry: bool = False
    frac_round1_stop: bool = False


    unsigned_falling: bool = False
    op: str = field(default="LUTL", init=False)

    def __post_init__(self):
        for k in ("in_type", "bp_type", "intermediate", "frac_type", "out_type"):
            _type(getattr(self, k), k)
        _table_type(self.table_type)
        for k in ("intermediate_declared", "frac_declared"):
            if getattr(self, k) is not None:
                _type(getattr(self, k), k)
        _source(self.intermediate_source, "intermediate")
        _source(self.frac_source, "fraction")
        _need(self.rounding in RM_NAMES, "rounding %r" % self.rounding)
        for k in ("bps", "tab", "slopes"):
            object.__setattr__(self, k, _ints(getattr(self, k), k))
        _increasing(self.bps, "breakpoints")
        _need(len(self.tab) == len(self.bps) == len(self.slopes) and self.slopes[-1] == 0,
              "one table value and one slope per breakpoint (last slope 0)")
        _need(self.sa >= 0 and self.sb >= 0 and self.dsh >= 0, "shifts >= 0")
        _within(self.bps, self.bp_type, "breakpoints")
        _within(self.tab, self.intermediate, "table values")
        _need(self.frac_type[0] == 0, "the interpolation fraction type is unsigned")
        _check_cast(self.out_cast, self.intermediate, self.out_type, self.rounding, self.saturate, "output")
        _check_align(self.sa, self.sb, self.in_type, self.bp_type, "1-D linear")
        _check_dsh(self.dsh, self.table_type, self.intermediate, "1-D linear")

    @property
    def rm(self):
        return RM_NAMES.index(self.rounding)

    @property
    def term_type(self):
        ""
        it = self.intermediate
        return (1, it[1] + (0 if it[0] else 1), it[2])

    def stored_bits(self):
        ""
        return len(self.bps) * (_word(self.table_type, "table type") + self.bp_type[1]) +\
            _named_word(self.intermediate_declared, self.intermediate_source, self.intermediate, self.out_type) +\
            (self.frac_declared or self.frac_type)[1]


@dataclass(frozen=True)
class Lut2D:
    ""
    block: str
    method: str
    in_types: tuple
    bp_types: tuple
    table_type: tuple
    out_type: tuple
    shifts: tuple
    bps: tuple
    tab: tuple
    intermediate: object = None
    intermediate_source: object = None
    intermediate_declared: object = None
    frac_type: object = None
    frac_source: object = None
    frac_declared: object = None
    out_cast: object = None
    rounding: object = None
    saturate: bool = False
    use_last: bool = False
    tab_steps: tuple = ()
    dsh: int = 0
    table_conv: tuple = None
    op: str = field(default="LUT2", init=False)

    def __post_init__(self):
        _need(self.method in ("Flat", "Nearest", "Linear point-slope"), "method %r" % self.method)
        _need(len(self.in_types) == 2 and len(self.bp_types) == 2 and len(self.bps) == 2 and len(self.shifts) == 4,
              "two dimensions")
        object.__setattr__(self, "in_types", tuple(_type(t, "input type") for t in self.in_types))
        object.__setattr__(self, "bp_types", tuple(_type(t, "breakpoint type") for t in self.bp_types))
        _table_type(self.table_type)
        _type(self.out_type, "output type")
        object.__setattr__(self, "shifts", _ints(self.shifts, "shifts"))
        _need(all(v >= 0 for v in self.shifts), "shifts >= 0")
        object.__setattr__(self, "bps", tuple(_ints(b, "breakpoints") for b in self.bps))
        for b, t in zip(self.bps, self.bp_types):
            _increasing(b, "breakpoints")
            _within(b, t, "breakpoints")
        for d_ in (0, 1):
            _check_align(self.shifts[2 * d_], self.shifts[2 * d_ + 1], self.in_types[d_], self.bp_types[d_],
                         "2-D dimension %d" % (d_ + 1))
        object.__setattr__(self, "tab", _ints(self.tab, "table"))
        _need(len(self.tab) == len(self.bps[0]) * len(self.bps[1]), "table size = n1 x n2")
        if self.linear:
            _type(self.intermediate, "intermediate type")
            _type(self.frac_type, "fraction type")
            for k in ("intermediate_declared", "frac_declared"):
                if getattr(self, k) is not None:
                    _type(getattr(self, k), k)
            _source(self.intermediate_source, "intermediate")
            _source(self.frac_source, "fraction")
            _need(self.rounding in RM_NAMES, "rounding %r" % self.rounding)
            _need(self.frac_type[0] == 0, "the interpolation fraction type is unsigned")
            object.__setattr__(self, "tab_steps", _ints(self.tab_steps, "table steps"))
            _need(len(self.tab_steps) == len(self.tab) and self.dsh >= 0, "table at its precision: same size")
            _within(self.tab, self.intermediate, "table values")
            _check_cast(self.out_cast, self.intermediate, self.out_type, self.rounding, self.saturate, "output")
            _check_dsh(self.dsh, self.table_type, self.intermediate, "2-D linear")
        else:
            _within(self.tab, self.out_type, "table values")
            _need(self.tab_steps == () and self.intermediate is None and self.frac_type is None,
                  "index methods have no interpolation types")

    @property
    def linear(self):
        return self.method == "Linear point-slope"

    @property
    def mode(self):
        return {"Flat": 0, "Nearest": 1, "Linear point-slope": 2}[self.method]

    @property
    def rm(self):
        return RM_NAMES.index(self.rounding) if self.linear else 0

    @property
    def term_type(self):
        ""
        return self.intermediate

    def core_fields(self):
        ""
        if not self.linear:
            return (0, 0, 1, 0, 0, 0, 1, 1, 0, 0), "0 0 1 64 0", [0] * len(self.tab)
        ft, it = self.frac_type, self.intermediate
        return (ft[2], ft[0], ft[1], self.rm, 1 if self.saturate else 0, it[0], it[1], 1 if self.use_last else 0,
                it[2], self.dsh), self.out_cast, list(self.tab_steps)

    def stored_bits(self):
        n1, n2 = len(self.bps[0]), len(self.bps[1])
        c = n1 * n2 * _word(self.table_type, "table type") + n1 * self.bp_types[0][1] + n2 * self.bp_types[1][1]
        if self.linear:
            c += _named_word(self.intermediate_declared, self.intermediate_source, self.intermediate, self.out_type) +\
                (self.frac_declared or self.frac_type)[1]
        return c

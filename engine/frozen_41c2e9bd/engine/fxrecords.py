""
from dataclasses import dataclass
from fractions import Fraction


class RecordError(Exception):
    ""


def _need(cond, what):
    if not cond:
        raise RecordError("compile record: " + what)






@dataclass(frozen=True)
class CounterParams:
    limit: int

    def __post_init__(self):
        _need(isinstance(self.limit, int) and self.limit >= 0, "counter limit %r" % (self.limit,))


@dataclass(frozen=True)
class DetectParams:
    relop: str
    vinit: float

    def __post_init__(self):
        _need(self.relop in ("~=", ">", "<"), "detect relation %r" % (self.relop,))


@dataclass(frozen=True)
class FirParams:
    coefs: tuple
    init: tuple
    structure: str

    def __post_init__(self):
        _need(len(self.coefs) >= 1, "FIR without coefficients")
        _need(len(self.init) == max(len(self.coefs) - 1, 0) or len(self.coefs) == 1,
              "FIR initial states %d for %d taps" % (len(self.init), len(self.coefs)))


@dataclass(frozen=True)
class HoldParams:
    ic: float


@dataclass(frozen=True)
class DtiParams:
    gain: Fraction
    ic: float
    limits: object

    def __post_init__(self):
        _need(isinstance(self.gain, Fraction), "integrator gain %r" % (self.gain,))




@dataclass(frozen=True)
class CounterRecord:
    block: str
    kind: str
    limit: int
    out_type: tuple

    def __post_init__(self):
        _need(self.kind in ("CounterLimited", "CounterFreeRunning"), "counter kind %r" % (self.kind,))
        t = self.out_type
        _need(isinstance(t, tuple) and len(t) == 3 and t[0] == 0 and t[2] == 0 and t[1] >= 1,
              "counter %s output type %r must be an unsigned integer" % (self.block, t))
        _need(isinstance(self.limit, int) and 0 <= self.limit <= (1 << t[1]) - 1,
              "counter %s limit %r outside its output type %r" % (self.block, self.limit, t))
        if self.kind == "CounterFreeRunning":
            _need(self.limit == (1 << t[1]) - 1, "free-running counter %s must wrap at 2^%d - 1" % (self.block, t[1]))


DETECT_OPS = {"DetectChange": "~=", "DetectIncrease": ">", "DetectDecrease": "<"}


@dataclass(frozen=True)
class DetectRecord:
    block: str
    kind: str
    relop: str
    vinit: float
    vinit_stored: int
    in_type: tuple
    out_type: object

    def __post_init__(self):
        _need(self.kind in DETECT_OPS and self.relop == DETECT_OPS[self.kind], "detect %s relation %r for %s"
              % (self.block, self.relop, self.kind))
        t = self.in_type
        _need(isinstance(t, tuple) and len(t) == 3, "detect %s input type %r must be fixed point" % (self.block, t))
        lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1) if t[0] else (0, (1 << t[1]) - 1)
        _need(isinstance(self.vinit_stored, int) and lo <= self.vinit_stored <= hi,
              "detect %s initial value %r outside its input type %r" % (self.block, self.vinit_stored, t))


@dataclass(frozen=True)
class DtiRecord:
    block: str
    gain: object
    ic: float
    limits: object
    x0_stored: int
    limits_stored: object
    in_type: tuple
    out_type: tuple

    def __post_init__(self):
        from fractions import Fraction
        _need(isinstance(self.gain, Fraction) and self.gain > 0, "integrator %s gain %r" % (self.block, self.gain))
        t = self.out_type
        _need(isinstance(t, tuple) and len(t) == 3, "integrator %s output type %r" % (self.block, t))
        lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1) if t[0] else (0, (1 << t[1]) - 1)
        _need(lo <= self.x0_stored <= hi, "integrator %s initial state outside %r" % (self.block, t))
        if self.limits_stored is not None:
            a, b = self.limits_stored
            _need(lo <= a <= hi and lo <= b <= hi, "integrator %s limits outside %r" % (self.block, t))
            _need(self.limits is not None, "integrator %s stored limits without limits" % self.block)


@dataclass(frozen=True)
class SumRecord:

    TYPE_ROLES = (("AccumDataTypeStr", "acc_type"), ("OutDataTypeStr", "out_type"))
    block: str
    signs: tuple
    in_types: tuple
    acc_type: tuple
    acc_source: str
    out_type: tuple
    first: object

    def __post_init__(self):
        _need(len(self.signs) == len(self.in_types) and all(sg in "+-" for sg in self.signs),
              "sum %s signs %r for %d inputs" % (self.block, self.signs, len(self.in_types)))
        _need(self.acc_source in ("explicit", "same_first", "internal_rule"), "sum %s accumulator source %r"
              % (self.block, self.acc_source))
        a = self.acc_type
        _need(isinstance(a, tuple) and len(a) == 3 and a[1] >= 1, "sum %s accumulator type %r" % (self.block, a))
        _need(self.first == (self.signs.index("+") if "+" in self.signs else None),
              "sum %s first added input %r" % (self.block, self.first))


@dataclass(frozen=True)
class GainRecord:

    TYPE_ROLES = (("ParamDataTypeStr", "param_type"), ("OutDataTypeStr", "out_type"))
    block: str
    gain: float
    param_type: tuple
    param_stored: int
    in_type: object
    out_type: object

    def __post_init__(self):
        t = self.param_type
        _need(isinstance(t, tuple) and len(t) == 3 and t[1] >= 1, "gain %s parameter type %r" % (self.block, t))
        lo, hi = (-(1 << (t[1] - 1)), (1 << (t[1] - 1)) - 1) if t[0] else (0, (1 << t[1]) - 1)
        _need(isinstance(self.param_stored, int) and lo <= self.param_stored <= hi,
              "gain %s stored parameter %r outside %r" % (self.block, self.param_stored, t))


@dataclass(frozen=True)
class ProductRecord:

    TYPE_ROLES = (("OutDataTypeStr", "out_type"),)
    block: str
    ops: str
    in_types: tuple
    out_type: tuple
    rounding: str
    rounding_quotient: str
    saturate: bool

    def __post_init__(self):
        _need(len(self.ops) == len(self.in_types) and self.ops and not set(self.ops) - set("*/"),
              "product %s operators %r for %d inputs" % (self.block, self.ops, len(self.in_types)))
        _need(isinstance(self.out_type, tuple) and len(self.out_type) == 3, "product %s output type %r"
              % (self.block, self.out_type))


@dataclass(frozen=True)
class FirRecord:

    TYPE_ROLES = (("CoefDataTypeStr", "coef_type"), ("ProductDataTypeStr", "product_type"),
                  ("AccumDataTypeStr", "acc_type"), ("OutDataTypeStr", "out_type"))
    block: str
    in_type: tuple
    coef_type: tuple
    product_type: tuple
    acc_type: tuple
    state_type: tuple
    out_type: tuple
    tapsum_type: tuple
    coefs_stored: tuple

    def __post_init__(self):
        for nm in ("in_type", "coef_type", "product_type", "acc_type", "state_type", "out_type", "tapsum_type"):
            t = getattr(self, nm)
            _need(isinstance(t, tuple) and len(t) == 3, "FIR %s %s %r" % (self.block, nm, t))
        c = self.coef_type
        lo, hi = (-(1 << (c[1] - 1)), (1 << (c[1] - 1)) - 1) if c[0] else (0, (1 << c[1]) - 1)
        _need(all(lo <= q <= hi for q in self.coefs_stored), "FIR %s stored coefficient outside %r" % (self.block, c))


@dataclass(frozen=True)
class HoldRecord:
    block: str
    ic_stored: int
    out_type: object

    def __post_init__(self):
        _need(isinstance(self.ic_stored, int), "hold %s initial value %r" % (self.block, self.ic_stored))




RECORD_OF = {"Sum": SumRecord, "Gain": GainRecord, "Product": ProductRecord, "DiscreteFir": FirRecord}


def compiled_role_types(rec):
    ""
    return {k: getattr(rec, f) for k, f in type(rec).TYPE_ROLES}

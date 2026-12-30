"""One signed fixed-point filter on a host, after the established routes.

The structural reader and result builder are the same as for sampled channels.
There is no period retry, reset segmentation or retyping of an existing answer.
"""
from fractions import Fraction

import fxchannels as channels
import fxiir
import fxscalar
from fxchannels import accept, number
from fxlanes import Port, cast, vector
from fxstate_defaults import DF, TF, FIR, BQ, LIB

CLOCKS = (.0001, .001, .01, .1, 1.)
GRIDS = {(1, 8, 0), (1, 16, 0), (1, 16, 8), (1, 16, 12), (1, 16, 14),
         (1, 32, 0), (1, 32, 16)}
FILTERS = (DF, TF, BQ, FIR)
FIELDS = {"Inport": "SampleTime", "Outport": "",
          **{kind: " ".join(LIB[kind]) for kind in FILTERS}}

# The three partial type declarations use the same host arithmetic as
# the all-inherited section. Do not supply unrequested grids to the compiler.
STATE = dict(State=(1, 16, 12), NumCoef=(1, 16, 14), DenCoef=(1, 16, 14), Out=(1, 16, 8))
SUMS = dict.fromkeys(("NumProduct", "DenProduct", "NumAccum", "DenAccum"), (1, 32, 16))
HIGH = dict(Out=(1, 16, 12))


def defaults(b, varied):
    base = LIB[b["type"]]
    accept(all(k == "type" or k in varied or base.get(k) == v for k, v in b.items()))


def taps(b, key, scale, bound):
    text = b[key].strip()
    accept(text.startswith("[") and text.endswith("]"))
    values = fxscalar.row(text, key)
    accept(all(abs(z) <= bound and (scale*z).is_integer() for z in values))
    return values


def section(name, b, x, aux, notes):
    defaults(b, {"Numerator", "Denominator", "InitialStates", "ExternalReset", "RndMeth",
                 "SaturateOnIntegerOverflow", *fxscalar.PIN_KEYS.values()})
    pins = {k: fxscalar.pin(b[field], field, "") for k, field in fxscalar.PIN_KEYS.items()
            if field in b and b[field] != LIB[b["type"]][field]}
    # Only the written signed fixdt spellings were drawn.
    accept(all(b[fxscalar.PIN_KEYS[k]] == "fixdt(%d,%d,%d)" % v for k, v in pins.items()))
    a = taps(b, "Denominator", 16, 2)
    u = taps(b, "Numerator", 16, 1)
    accept(len(a) == len(u) and len(a) in (2, 3) and any(u))
    mode = b.get("ExternalReset", "None")
    ic = number(b.get("InitialStates", "0"))
    method = b.get("RndMeth", "Floor"), b.get("SaturateOnIntegerOverflow", "off")
    resets = None
    if mode != "None":
        accept(mode in ("Rising", "Either", "Level") and len(aux) == 1)
        r, = aux
        accept(r.t == (0, 8, 0) and r.width == 1 and all(z in (0, 1) for z in r.lanes[0]))
        resets = r.lanes[0]
    else:
        accept(not aux)
    if ic or resets is not None:
        accept(not pins and a[0] == 1 and method == ("Floor", "off"))
        accept(ic in (0, -.5, .5, .25))
        accept(not ic or resets is None)
    elif a[0] != 1:
        accept(not pins and a[0] in (1.25, 1.5, 2) and method == ("Zero", "off"))
    elif pins == HIGH:
        accept(len(u) == 2 and u[0] == -u[1] and method == ("Nearest", "on"))
    elif pins == SUMS:
        accept(method == ("Floor", "on"))
    elif pins == STATE:
        accept(method == ("Floor", "off") and all(v < 2 for v in a))
    else:
        # Do not extend ordinary first-order clock coverage here.
        accept(not pins and len(a) == 3 and method == ("Floor", "off"))
    d = fxscalar.Dialog(name, b)
    bank = [fxscalar.transfer(d, x.t, row, mode, resets, pins=pins) for row in x.lanes]
    notes.update(d.notes)
    return Port(bank[0][0], [words for _, words in bank])


def biquad(name, b, x, aux, notes):
    defaults(b, {"BiQuadCoeffs", "IC", "ScaleValues", "roundingMode", "overflowMode"})
    accept(not aux and x.width == 1)
    coeff = taps(b, "BiQuadCoeffs", 8, 1)
    accept(len(coeff) == 6 and coeff[3] == 1)
    ic = number(b.get("IC", "0"))
    mode = b.get("roundingMode", "Floor"), b.get("overflowMode", "off")
    if ic:
        accept(ic in (.125, -.25, .5) and mode == ("Floor", "off"))
        loc = "design.blocks." + name + ".IC"
        fxiir.coef_note(notes, loc, ic, fxiir._quant(Fraction(ic), x.t), x.t, fxiir.WHY_BIQUAD)
    else:
        accept(mode in (("Nearest", "on"), ("Convergent", "on")))
    # The channel kernel checks scale shape, processes every state in
    # the input grid and fits each product and addition separately.
    accept(vector(b.get("ScaleValues", "1"), "ScaleValues") in ([1], [1, 1], [.5, 1]))
    return channels.filters(b, [x])


def runtime_fir(b, x, aux):
    defaults(b, {"CoefSource"})
    accept(b.get("CoefSource") == "Input port" and "Coefficients" not in b)
    coeff, = aux
    accept(x.t == coeff.t and x.t[1] == 16 and x.t[2] in (0, 8, 14))
    accept(1 <= coeff.width <= 4)
    # Direct form stores data history. All coefficients are sampled now
    # and shared by every channel. A wrap of a full-precision 32-bit sum
    # vanishes in the final 16-bit wrap since 32 - fraction >= 16.
    def lane(row):
        for i in range(len(row)):
            total = sum(c[i] * row[i-j] for j, c in enumerate(coeff.lanes) if i >= j)
            yield cast(total, 2*x.t[2], x.t, "Floor", False)
    return Port(x.t, [list(lane(row)) for row in x.lanes])


class Circuit(channels.Circuit):
    fields = FIELDS

    def compute(self):
        accept(self.period in CLOCKS and 3 <= len(self.blocks) <= 4)
        name = self.root
        b = self.blocks[name]
        k = b["type"]
        accept(k in FILTERS and self.blocks[self.y] == {"type":"Outport"})
        self.used.add(name)
        x, *aux = [self.source(edge) for edge in self.ins[name]]
        accept(len(self.blocks) == 3 + len(aux))
        accept(x.t in GRIDS and 1 <= x.width <= 4)
        self.notes = {}
        # The existing scalar Transfer Fcn owns its clock coverage.
        accept(k != TF or x.width > 1)
        if k in (DF, TF):
            return section(name, b, x, aux, self.notes)
        if k == BQ:
            return biquad(name, b, x, aux, self.notes)
        return runtime_fir(b, x, aux)


def answer(q, read, limit):
    if not any(b["type"] in FILTERS for b in q["design"]["blocks"].values()):
        return
    try:
        plan = Circuit(q, read, limit)
        result = plan.reply(q)
        result["parameter_quantization"] = plan.notes
        return result
    except channels.Outside:
        return

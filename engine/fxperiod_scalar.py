"""Scalar dialog conversion. Weight rates before converting to stored words."""
import math
import sys

import fxgraph_lib as G
from fxsteps import fields, number, require, stop


class Dialog:
    def __init__(self, graph, name):
        self.name = name
        self.block = graph.blocks[name]
        self.notes = graph.notes
        self.bad = set()

    def where(self, key):
        return "design.blocks."+self.name+"."+key

    def convert(self, key, value, t, index=0, size=1):
        where = G._elem_where(self.where(key), index, size)
        try:
            G._param_overflow(value, t, where, key, notes=self.notes)
        except G.GraphError as err:
            if err.code != "PORT_TYPE_INVALID":
                raise
            self.bad.add(key)
        return G.fc._quant_param(value, *t)

    def finish(self):
        require(len(self.bad) <= 1)
        if self.bad:
            stop(self.name, ["SimulinkFixedPoint:util:fxpParameterOverflow"],
                 "Bring "+next(iter(self.bad))+" within the conversion range.")


def rate(g, n, t, xs):
    d = Dialog(g, n)
    keys = ("RisingSlewLimit", "FallingSlewLimit")
    fields(d.block, (*keys, "InitialCondition"), {"SampleTimeMode":"inherited", "LinearizeAsGain":"off"})
    g.port_type(g.y,t)
    limits = []
    for sign, key in zip((1, -1), keys):
        text = d.block.get(key, str(sign))
        weighted = number(text) * g.step
        require(math.isfinite(weighted) and sign*weighted >= sys.float_info.min)
        # A limit times the period that ends on half a code was not compared with Simulink.
        part = abs(math.ldexp(weighted, t[2])) % 1
        require(abs(part - .5) > 1e-6)
        magnitude = sign < 0 and not t[0]
        code = d.convert(key, -weighted if magnitude else weighted, t)
        limits.append(-code if magnitude else code)
        note = d.notes.get(d.where(key))
        if note:
            note.update(weighted=note["written"], written=text, period=g.step,
                        written_units="units/second", weighted_and_used_units="units/tick",
                        convention="unsigned magnitude, subtract used" if magnitude else "signed increment")
    up, down = limits
    y = d.convert("InitialCondition", number(d.block.get("InitialCondition", "0")), t)
    d.finish()
    result = []
    for x in xs:
        y += max(down, min(up, x-y))
        result.append(y)
    return t, result

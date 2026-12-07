"""The verified span of linear Lookup Tables with a falling segment on an unsigned intermediate type: per design the
key [dimensions, relation of the table type to the intermediate type (same / narrower / wider / signed / other), intermediate
word, ASIC, saturation]; answered only with the explicit fraction type fixdt(0,16,15), inputs of 8..16 bits, Clip.
The keys are listed in engine/lu_domain.json; this module holds the key helpers."""


def relation(it, tt):
    if tuple(tt) == tuple(it):
        return "same"
    if tt[0] == 1:
        return "signed"
    return "narrower" if tt[1] < it[1] else ("wider" if tt[1] > it[1] else "other")


def key(dims, it, tt, asic, sat):
    return [int(dims), relation(it, tt), int(it[1]), bool(asic), str(sat)]


def recorded(domain_, dims, it, tt, asic, sat, rnd):
    """The key, or the key with the rounding for the cells verified by a single design, is in the domain."""
    k = key(dims, it, tt, asic, sat)
    return k in domain_ or k + [str(rnd)] in domain_

#!/usr/bin/env -S python3 -I
"""The recorded span of linear Lookup Tables with a falling segment on an unsigned intermediate type
(120 models run, and the single-axis variants of one of them): per design the key [dimensions, relation of the
table type to the intermediate type (same / narrower / wider / signed), intermediate word, ASIC, saturation]; answered
only with the explicit fraction type fixdt(0,16,15) the recordings use, inputs of 8..16 bits, Clip. Writes
engine/lu_domain.json; --check compares it with the recordings."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "ref"))
import fxcore as fc  # noqa: E402
OUT = os.path.join(HERE, "lu_domain.json")
D0 = os.path.join(ROOT, "golden", "lut_g1235_native", "g235")
D1 = os.path.join(ROOT, "golden", "lut_nd3_stepoverflow_native")


def relation(it, tt):
    if tuple(tt) == tuple(it):
        return "same"
    if tt[0] == 1:
        return "signed"
    return "narrower" if tt[1] < it[1] else ("wider" if tt[1] > it[1] else "other")


def key(dims, it, tt, asic, sat):
    return [int(dims), relation(it, tt), int(it[1]), bool(asic), str(sat)]


def _sources():
    """(cases by id, record file) of the recordings that answer the span: the lu_* set, and the single-axis variants
    of lu_019 (R2_D*: x86-64, saturation off, an 8-bit intermediate)."""
    cases = {c["id"]: c for f in ("LU_0", "LU_1") for c in json.load(open(os.path.join(D0, "cases", f + ".json"), encoding="utf-8"))}
    out = [(cases, os.path.join(D0, "rec_%s.jsonl" % f), None) for f in ("LU_0", "LU_1")]
    cases = {c["id"]: c for c in json.load(open(os.path.join(D1, "cases_all.json"), encoding="utf-8"))}
    out.append((cases, os.path.join(D1, "rec_step_overflow.jsonl"), "R2_D"))
    return out


def domain():
    keys = set()
    for cases, path, prefix in _sources():
        for ln in open(path, encoding="utf-8"):
            if not ln.strip():
                continue
            r = json.loads(ln)
            if r["status"] != "ok" or (prefix and not r["id"].startswith(prefix)):
                continue
            c = cases[r["id"]]
            b = [x for x in c["blocks"] if x["name"] == c["dut"]][0]
            p = b["params"]
            if str(p.get("FractionDataTypeStr", "")).strip() != "fixdt(0,16,15)":
                continue
            it, tt = fc._named_type(p["IntermediateResultsDataTypeStr"]), fc._named_type(p["TableDataTypeStr"])
            dims = 2 if "2-D" in b["lib"] else 1
            asic = str((r.get("hw") or {}).get("ProdHWDeviceType", "")).startswith("ASIC")
            k = key(dims, it, tt, asic, p.get("SaturateOnIntegerOverflow", "off"))
            if prefix:   # a single design per cell: locked to its rounding too (recorded(): key + [RndMeth])
                k.append(str(p.get("RndMeth", "Floor")))
            keys.add(json.dumps(k))
    return sorted(json.loads(k) for k in keys)


def recorded(domain_, dims, it, tt, asic, sat, rnd):
    """The key, or the key with the rounding for the cells recorded by a single design, is in the domain."""
    k = key(dims, it, tt, asic, sat)
    return k in domain_ or k + [str(rnd)] in domain_


if __name__ == "__main__":
    d = domain()
    if "--check" in sys.argv:
        ok = json.load(open(OUT, encoding="utf-8")) == d
        print("lu domain %d keys, %s" % (len(d), "matches the recordings" if ok else "DIFFERS"))
        print("FAILURES: %d" % (0 if ok else 1))
        sys.exit(0 if ok else 1)
    json.dump(d, open(OUT, "w", encoding="utf-8"), indent=0)
    print("wrote %d keys" % len(d))

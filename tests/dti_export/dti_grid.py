"""Replay a deterministic DTI grid via the two forced fxgraph CLI backends and an integer oracle."""
import argparse
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path
import random
import subprocess
import sys

MODES = ("Floor", "Simplest", "Ceiling", "Zero", "Nearest", "Round", "Convergent")
RULE = "Inherit: Inherit via internal rule"


def bounds(t):
    signed, width, _ = t
    return -(signed << (width - 1)), (1 << (width - signed)) - 1


def rounded(x, mode):
    if mode in ("Floor", "Simplest"):
        return x.__floor__()
    if mode == "Ceiling":
        return x.__ceil__()
    if mode == "Zero":
        return int(x)
    if mode == "Nearest":
        return (x + Fraction(1, 2)).__floor__()
    if mode == "Round":
        n = (abs(x) + Fraction(1, 2)).__floor__()
        return n if x >= 0 else -n
    return round(x)


def overflow(n, t, sat):
    lo, hi = bounds(t)
    return max(lo, min(hi, n)) if sat else (n - lo) % (hi - lo + 1) + lo


def signal(dtype, words):
    s, wl, fl = dtype
    return dict(s=s, wl=wl, fl=fl, ints=words)


def example(it, ot, e, mode, sat, *, method="Integration: Forward Euler", period=1,
            limit=False, ic=0, words=None, seed=246, gain=None, extra=None):
    rng = random.Random(seed)
    lo, hi = bounds(it)
    if words is None:
        words = [lo, hi, lo+1, hi-1, lo//2, hi//2, min(hi,1), max(lo,-1), 0]
        words += [rng.randint(lo, hi) for _ in range(5)]
    gain = 2.0**e if gain is None else gain
    p = dict(type="DiscreteIntegrator", OutDataTypeStr="fixdt(%d,%d,%d)" % ot if ot else RULE,
             gainval=str(gain), IntegratorMethod=method, RndMeth=mode,
             SaturateOnIntegerOverflow="on" if sat else "off", InitialCondition=str(ic),
             SampleTime=str(period))
    if limit:
        p.update(LimitOutput="on", LowerSaturationLimit="-2", UpperSaturationLimit="2")
    if extra:
        p.update(extra)
    req = dict(design=dict(blocks={"u":dict(type="Inport",SampleTime=str(period)), "a":p, "y":dict(type="Outport")},
                          lines=[dict(src="u",dst="a"),dict(src="a",dst="y")]),
               inputs={"u":signal(it, words)}, nsteps=len(words))
    return req


def expected(req):
    b = req["design"]["blocks"]["a"]
    u = req["inputs"]["u"]
    method = b["IntegratorMethod"]
    k = Fraction(b["gainval"]) * (Fraction(b["SampleTime"]) if method.startswith("Integration") else 1)
    scale = k / (2 if method.endswith("Trapezoidal") else 1)
    if b["OutDataTypeStr"] == RULE:
        exponent = scale.numerator.bit_length() - scale.denominator.bit_length()
        out = u["s"], u["wl"], u["fl"] - exponent
    else:
        out = tuple(map(int,b["OutDataTypeStr"][6:-1].split(",")))
    unit = Fraction(2)**out[2]
    state = overflow(rounded(Fraction(b["InitialCondition"]) * unit, "Nearest"), out, True)
    sat = b["SaturateOnIntegerOverflow"] == "on"
    factor = scale * unit / Fraction(2)**u["fl"]
    def advance(x, inc):
        y = overflow(x + inc, out, sat)
        if b.get("LimitOutput") == "on":
            l, h = (rounded(Fraction(b[key])*unit, "Nearest") for key in ("LowerSaturationLimit","UpperSaturationLimit"))
            return max(l,min(h,y))
        return y
    trace = []
    for raw in u["ints"]:
        inc = overflow(rounded(raw*factor,b["RndMeth"]),out,sat)
        if method.endswith("Forward Euler"):
            trace.append(state)
            state = advance(state,inc)
        else:
            state = advance(state,inc)
            trace.append(state)
            if method.endswith("Trapezoidal"):
                state = advance(state,inc)
    return out, trace


def directed():
    def case(*args, **kwargs):
        return example(*args, **kwargs)
    signed = (1,16,15)
    coarse = (1,24,0)
    for name, e, mode in (("tiny", -3,"Floor"), ("half_up",-1,"Nearest"), ("half_even",-1,"Convergent"),
                           ("half_away",-1,"Round"), ("exact",0,"Floor"), ("tiny_simple",-3,"Simplest")):
        yield name, case(signed,coarse,e,mode,False,words=([-7,8192,-1,-32768,32767,0,1,-22000]*8))
    yield "tiny_unsigned", case((0,16,16),coarse,-3,"Ceiling",False)
    yield "limits", case(signed,coarse,-3,"Floor",True,ic=1,limit=True)
    yield "wrap", case((1,8,0),(1,4,0),1,"Nearest",False)
    yield "saturate", case((1,8,0),(1,4,0),1,"Nearest",True)
    yield "wide", case((1,64,0),(1,64,0),0,"Floor",False,words=[2**53+1,-2**53-1,2**62+3,9,0])
    yield "period", case(signed,coarse,-1,"Floor",False,period=0.25)
    yield "accum", case(signed,coarse,-1,"Nearest",False,method="Accumulation: Forward Euler",period=0.25)
    for i, method in enumerate(("Forward Euler","Backward Euler","Trapezoidal")):
        yield "internal"+str(i), case((1,16,8),None,-1,"Nearest",False,method="Integration: "+method)


def cases(seed):
    for name, q in directed():
        yield name,q,None
    pairs = [((1,16,15),(1,24,0)), ((1,8,4),(0,8,-2)), ((0,8,8),(1,8,0)),
             ((0,8,4),(0,8,0)), ((1,12,4),(1,8,8)), ((1,64,0),(1,64,0)),
             ((1,8,-2),(1,8,-2)), ((1,8,0),(0,4,0))]
    for i,(types, e, mode, sat, method) in enumerate(product(pairs, (-3,-1,0,2), MODES, (False,True),
                                            ("Integration: Forward Euler","Accumulation: Forward Euler"))):
        it, ot = types
        q = example(it,ot,e,mode,sat,method=method,seed=seed+i)
        refused = sat and ot[2]<it[2] and mode in ("Ceiling","Zero","Convergent")
        yield "grid_"+str(i),q,("UNSUPPORTED" if refused else None)
    for method in ("Integration: Backward Euler","Accumulation: Trapezoidal"):
        yield "explicit_"+method, example((1,16,8),(1,16,8),0,"Floor",False,method=method), "UNSUPPORTED"
    yield "non_dyadic",example((1,16,8),(1,16,8),0,"Floor",False,gain=0.3),"UNSUPPORTED"
    for i,changes in enumerate((dict(ExternalReset="rising"),dict(InitialConditionSource="external"))):
        q=example((1,16,8),(1,16,8),0,"Floor",False,extra=changes)
        q["design"]["blocks"]["v"]=dict(type="Inport")
        q["design"]["lines"].append(dict(src="v",dst="a",dport=2))
        zeros=[0]*q["nsteps"]
        q["inputs"]["v"] = dict(type="boolean",ints=zeros) if i==0 else signal((1,16,8),zeros)
        yield "external"+str(i),q,"UNSUPPORTED"


def batch(root, queries):
    body = "".join(json.dumps(q)+"\n" for q in queries)
    p = subprocess.run([str(root/"engine/fxgraph")], input=body, text=True, capture_output=True, timeout=120)
    rows = [json.loads(line) for line in p.stdout.splitlines()]
    if len(rows) != len(queries):
        raise RuntimeError(f"{len(rows)} of {len(queries)} CLI results: {p.stderr[-2000:]}")
    return rows


def run(root, seed, evidence):
    counts = Counter()
    defects = []
    signatures = Counter()
    matrix = list(cases(seed))
    for start in range(0,len(matrix),24):
        group = matrix[start:start+24]
        rows = batch(root,[dict(q,engine=b) for _,q,_ in group for b in ("python","c")])
        for (name,q,refusal),py,c in zip(group,rows[::2],rows[1::2]):
            if refusal:
                ok = all(r.get("status")=="error" and r.get("code")==refusal for r in (py,c)) and all(
                    py.get(k)==c.get(k) for k in ("where","message","refusal_kind"))
                counts["matched_expected_refusals"] += ok
                if not ok: defects.append([name,"refusal",py.get("code"),c.get("code"),py.get("where"),c.get("where")])
                continue
            t, trace = expected(q)
            clean = True
            for engine,r in (("python",py),("c",c)):
                if r.get("metrics",{}).get("engine")!=engine:
                    defects.append([name,engine,"backend missing",r.get("code"),r.get("message")])
                    clean=False
                    continue
                v = r["outputs"]["y"]
                if tuple(v[k] for k in ("s","wl","fl"))!=t or len(v["ints"])!=len(trace):
                    defects.append([name,engine,"type or sample count"])
                    clean=False
                    continue
                wrong = [j for j,(a,b) in enumerate(zip(v["ints"],trace)) if a!=b]
                if wrong:
                    j=wrong[0]
                    defects.append([name,engine,len(wrong),j,v["ints"][j],trace[j]])
                    block=q["design"]["blocks"]["a"]
                    signatures[(engine,block["RndMeth"],block["SaturateOnIntegerOverflow"])] += 1
                    clean=False
            counts["both_backends_and_oracle_match"] += clean
            counts["compared_output_words_per_backend"] += len(trace)
    result=dict(seed=seed,cases=len(matrix),counts=dict(counts),failures=len(defects),first_differences=defects,
                mismatch_groups={" / ".join(k):v for k,v in sorted(signatures.items())})
    if evidence:
        evidence.write_text(json.dumps(result,indent=2)+"\n")
    print({k:v for k,v in result.items() if k not in ("first_differences","mismatch_groups")})
    if defects:
        print("First mismatch:",defects[0])
    return int(bool(defects))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree",type=Path)
    parser.add_argument("--seed",type=int,default=246)
    parser.add_argument("--evidence",type=Path)
    args=parser.parse_args()
    sys.exit(run(args.tree.resolve(),args.seed,args.evidence))

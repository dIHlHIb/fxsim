"""Dialog Lookup_n-D on one or two scalar axes, Clip only."""
from bisect import bisect_right
from fractions import Fraction as F
from fxsampled import (G, Port, RULE, bounds, cast, choice, parameter,
                     require, rounding, rows, vector, written)

FIELDS = ("NumberOfTableDimensions InputSameDT BreakpointsSpecification IndexSearchMethod "
          "BeginIndexSearchUsingPreviousIndexResult InterpMethod ExtrapMethod UseLastTableValue "
          "Table TableDataTypeStr OutDataTypeStr FractionDataTypeStr IntermediateResultsDataTypeStr "
          "InternalRulePriority RndMeth SaturateOnIntegerOverflow " +
          " ".join(f"BreakpointsForDimension{i}{suffix}" for i in (1,2)
                   for suffix in ("", "FirstPoint", "Spacing", "DataTypeStr")))
INVALID = "Simulink:Parameters:InvParamSetting Simulink:dialog:ParameterValiditySignFinitenessErrorMessage"
FRACTION = "Simulink:blocks:PreLookupFractionOverflow"


def grid(b, dim, t, length, search, even):
    key = f"BreakpointsForDimension{dim}"
    axis = written(b[key+"DataTypeStr"], f=62, minimum=3, bottom=-2) if key+"DataTypeStr" in b else t
    unit = F(2)**-axis[2]
    require(3 <= length <= 9, f"grid {dim} has {length} points", "Use 3..9 points per dimension")
    if even:
        require(key not in b and key+"FirstPoint" in b and key+"Spacing" in b,
                "incomplete evenly spaced axis", f"Write {key}FirstPoint and {key}Spacing only")
        start = vector(b[key+"FirstPoint"],key+"FirstPoint",-24 if dim==1 else -8,6.4)
        step = vector(b[key+"Spacing"],key+"Spacing")
        require(len(start) == len(step) == 1, "non-scalar spacing or start", "Write two scalars")
        require(step[0] > 0, f"{key}Spacing is not positive", "Use one positive grid quantum", INVALID)
        require(step[0] <= (28 if dim==1 else 20), "spacing exceeds sampled range",
                f"Use {key}Spacing={float(unit)}")
        delta = F(step[0])/unit
        require(delta.denominator == 1 and delta < 1 << axis[1], f"{key}Spacing is inexact or too large",
                f"Use {key}Spacing={float(unit)}", "Simulink:blocks:LookupNdBreakpointsSpacingDoesNotFitInDerivedDatatype")
        first = parameter(start[0], axis, key+"FirstPoint")
        data = [unit*(first+i*int(delta)) for i in range(length)]
    else:
        require(key in b and key+"FirstPoint" not in b and key+"Spacing" not in b,
                "missing or conflicting breakpoint vector", f"Write {key} as a single row")
        data = vector(b[key],key,-36 if dim==1 else -39.6,140 if dim==1 else 120)
    require(len(data) == length, f"{key} length differs from Table", f"Use {length} breakpoints")
    codes = [G.fc._quant_param(x,*axis) for x in data]
    if any(a >= b for a,b in zip(codes,codes[1:])) and all(a < b for a,b in zip(data,data[1:])):
        require(False, f"{key} loses monotonicity on conversion", "Use a wider axis or larger spacing",
                "SimulinkBlock:Foundation:LookupNonMonotonicErrRuntimeParam")
    pts = [parameter(x, axis, key)*unit for x in data]
    gaps = [v-u for u,v in zip(pts,pts[1:])]
    require(min(gaps) > 0, f"{key} coalesces or decreases", "Increase spacing or axis precision",
            "Simulink:blocks:PreLookupNonMonotonicErr")
    require(search != "Evenly spaced points" or len(set(gaps)) == 1, "uneven grid",
            "Choose IndexSearchMethod=Binary search")
    return axis,pts


def lookup(b, ports, period):
    dims = int(choice(b.get("NumberOfTableDimensions"), ("1","2"), "NumberOfTableDimensions"))
    require(len(ports) == dims and period == 1 and all(p.width == 1 for p in ports),
            "lookup axes or clock", f"Wire {dims} scalar fixed inputs at SampleTime=1")
    require(dims == 2 or not any(k.startswith("BreakpointsForDimension2") for k in b),
            "extra second dimension", "Remove dimension 2 settings")
    types = [p.t for p in ports]
    for t in types:
        bounds(t, f=65, bottom=-3)
    choice(b.get("InputSameDT","off"), ("off",), "InputSameDT")
    choice(b.get("BeginIndexSearchUsingPreviousIndexResult","off"), ("off","on"), "BeginIndexSearchUsingPreviousIndexResult")
    search = choice(b.get("IndexSearchMethod","Binary search"),
                    ("Binary search","Linear search","Evenly spaced points"), "IndexSearchMethod")
    even = choice(b.get("BreakpointsSpecification","Explicit values"), ("Explicit values","Even spacing"),
                  "BreakpointsSpecification") == "Even spacing"
    require(even == (search=="Evenly spaced points"), "grid settings disagree",
            "Use Even spacing with Evenly spaced points or an explicit row with Binary search")
    nearest = choice(b.get("InterpMethod","Linear point-slope"), ("Linear point-slope","Nearest"), "InterpMethod") == "Nearest"
    last = choice(b.get("UseLastTableValue","off"), ("off","on"), "UseLastTableValue") == "on"
    speed = choice(b.get("InternalRulePriority","Speed"), ("Precision","Speed"), "InternalRulePriority") == "Speed"
    rnd, sat = rounding(dict({"RndMeth":"Simplest"}, **b))
    spec = b.get("OutDataTypeStr")
    out = types[0] if spec == "Inherit: Same as first input" else written(spec,32,29,8,-1)
    table = written(b["TableDataTypeStr"],32,27,8,1) if "TableDataTypeStr" in b else out
    require("Table" in b, "missing Table", "Write Table=[0 1 0] or one row per first-axis point")
    mat = rows(b["Table"],"Table")
    require(len(set(map(len,mat))) == 1 and (dims == 2 or len(mat)==1), "Table shape",
            "Use a row for 1-D or a rectangular matrix for 2-D")
    if dims == 1:
        mat = [[v] for v in mat[0]]
    require(b.get("ExtrapMethod") == "Clip", "fixed extrapolation including the default is unsupported",
            "Write ExtrapMethod=Clip")
    ft = written(b["FractionDataTypeStr"],32,32,8,7) if "FractionDataTypeStr" in b else None
    def check_fraction():
        require(not ft or ft[2] <= ft[1]-ft[0]-int(not last), "fraction cannot hold the upper endpoint",
                "Use FractionDataTypeStr=fixdt(0,16,15)", FRACTION)
    if even:
        check_fraction()
    axes, points = zip(*(grid(b,i+1,t,n,search,even)
                         for i,(t,n) in enumerate(zip(types,(len(mat),len(mat[0]))))))
    require(not nearest or tuple(types) == axes, "Nearest axis type differs from input",
            "Omit the breakpoint type to inherit the input", "Simulink:blocks:PreLookupNearestUAndBpDataTypeMismatch")
    if not even:
        check_fraction()
    spec = b.get("IntermediateResultsDataTypeStr")
    if spec == RULE:
        require(not speed or nearest, "automatic Speed working precision", "Write IntermediateResultsDataTypeStr=fixdt(1,24,12)")
        mid = (1,32,table[2]+31-table[1])
    else:
        mid = out if spec is None else written(spec,32,27,12,-1)
    storage = 8 if mid[1]<=8 else 16 if mid[1]<=16 else 32
    span = table[1]-table[2]+mid[2]
    if not nearest:
        require(table[0] and table[1]<32 and mid[0] and mid[1]<=32, "unsigned or wide interpolation",
                "Use TableDataTypeStr=fixdt(1,12,8) and IntermediateResultsDataTypeStr=fixdt(1,24,12)")
        require(speed or span < storage, "Precision lacks a difference bit", "Reduce working fraction length or use a narrower signed table")
    if dims == 2:
        span = max(span,mid[1])
    if all(not t[0] and t[1]<=16 for t in (*types,*axes)):
        span = max(span,16)
    places = min(31+last,span) if speed else 31+last
    require(nearest or ft or places>=1, "unresolved fraction precision", "Write FractionDataTypeStr=fixdt(0,16,15)")
    if not ft:
        ft = (0,1,0) if nearest else (0,places+int(not last),places)
    top = (1 << (ft[1]-ft[0]))-1
    def rounded(x):
        return G.fc._round_quot(x.numerator, x.denominator, "Floor" if rnd=="Simplest" else rnd)
    def locate(x, pts):
        # Any legal initial search index reaches the same right-open interval.
        i = min(len(pts)-2,max(0,bisect_right(pts,x)-1))
        ratio = min(1,max(0,(x-pts[i])/(pts[i+1]-pts[i])))
        if nearest:
            return i+int(2*ratio>=1),None
        if last and ratio == 1:
            return i+1,None
        code = rounded(ratio*(1<<ft[2]))
        require(not speed or "FractionDataTypeStr" not in b or code<=top,
                "interior Speed fraction carries out", "Use fixdt(0,16,15) for the fraction")
        return i,F(min(code,top),1<<ft[2])
    def blend(col,pos,second=False):
        i,f = pos
        if nearest:
            return col[i]
        base = rounded(col[i])
        delta = 0 if f is None else col[i+1]-col[i]
        term = delta*(f or 0)
        # The second 32-bit Speed pass subtracts a rounded magnitude.
        descending = second and speed and mid[1]==32 and delta<0
        inc = -rounded(-term) if descending else rounded(term)
        limit = 1 << (storage-1)
        require(all(-limit <= v <= limit-1 for v in (base,delta,inc,base+inc)),
                "aligned value exceeds signed host storage", "Reduce the working fraction or table span")
        return base+inc
    # Represent the ordinates in working counts, retaining sub-count bits.
    scale = F(2)**((table if nearest else mid)[2]-table[2])
    cols = [[parameter(x,table,"Table")*scale for x in col] for col in zip(*mat)]
    def sample(row):
        idx = [locate(x*unit,g) for x,unit,g in zip(row,units,points)]
        strip = [blend(col,idx[0]) for col in cols]
        value = strip[0] if dims==1 else blend(strip,idx[1],True)
        return cast(int(value), (table if nearest else mid)[2], out, rnd, sat)
    units = [F(2)**-t[2] for t in types]
    return Port(out, [[sample(row) for row in zip(*(p.lanes[0] for p in ports))]])

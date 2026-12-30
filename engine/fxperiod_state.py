"""One controlled memory with separate detector history and stored output."""
from collections import deque
import math
import sys
from fractions import Fraction

from fxsteps import (EDGES, G, ROUND, SAMPLE, STATE, data_grid, edge, fields, grid,
                        listed, number, require)

fc = G.fc
ARITH = {"RndMeth", "SaturateOnIntegerOverflow"}
STORAGE = {k:v for k,v in STATE.items() if k != "RTWStateStorageTypeQualifier"}
STORAGE.update(CodeGenStateStorageTypeQualifier="", InputProcessing=SAMPLE)
DELAY = dict(STORAGE, DelayLengthSource="Dialog", DelayLengthUpperLimit="100",
             InitialConditionSource="Dialog", PreventDirectFeedthrough="off",
             DiagnosticForDelayLength="None", RemoveDelayLengthCheckInGeneratedCode="off",
             UseCircularBuffer="off")


def in_range(g, n, key, t, default="0"):
    text = g.blocks[n].get(key, default)
    v = Fraction(number(text))
    s,w,f = t
    unit = Fraction(2)**-f
    high = (2**(w-s)-1)*unit
    if v > high and Fraction(text) == high:
        # At a very wide all-ones rail the literal itself can be exact.
        v = high
    require(-s*2**(w-s)*unit <= v <= high)
    G._param_note(v,t,"design.blocks."+n+"."+key,g.notes)
    return fc._quant_param(v,*t)


def arithmetic(b):
    require(b.get("RndMeth","Floor") in ROUND and b.get("SaturateOnIntegerOverflow","off") in ("on","off"))
    return fc._blk_fm(b)


def feedback(g, state):
    driver = g.src(state)
    add = None
    if g.blocks[driver]["type"] == "Sum":
        add = g.take(driver,"Sum")
        b = g.blocks[add]
        fields(b, ARITH | {"SampleTime","AccumDataTypeStr","OutDataTypeStr"}, {"Inputs":"++"})
        require(g.src(add,2) == state)
        driver = g.src(add)
    return add,driver


def check_sum(g, add, t):
    if add:
        b = g.blocks[add]
        require(grid(b.get("AccumDataTypeStr","")) == grid(b.get("OutDataTypeStr","")) == t)
        g.types[add] = t
        return arithmetic(b)


def delay_config(g, n, outer=False):
    b = g.blocks[n]
    fields(b, {"DelayLength","ExternalReset","ShowEnablePort","SampleTime","InitialCondition"}, DELAY)
    length = b.get("DelayLength","2")
    require(length in ("1","2","3","4","5","8","12","16"))
    enable = b.get("ShowEnablePort","off")
    mode = b.get("ExternalReset","None")
    require(enable in ("on","off") and mode in EDGES and (not outer or enable == "off"))
    en = g.input(n,2) if enable == "on" else None
    rst = g.input(n,3 if en else 2) if mode != "None" else None
    require(outer or en or rst)
    for key in (en,rst):
        if key:
            require(listed(g.types[key]))
    return int(length), en, rst, mode


def controlled(g, n):
    add,driver = feedback(g,n)
    x = g.take(driver,"Inport")
    t = g.types[n] = data_grid(g.types[x])
    fm = check_sum(g,add,t)
    length,en,rst,mode = delay_config(g,n)
    g.ready(g.blocks)
    ic = in_range(g,n,"InitialCondition",t)
    queue = deque([ic]*length)
    prev = before = held = 0
    ys = []
    if add:
        g.xs[add] = []
    for i,v in enumerate(g.xs[x]):
        r = g.xs[rst][i] if rst else 0
        active = not en or g.xs[en][i] > 0
        if active and edge(mode,r,prev,before):
            queue = deque([ic]*length)
        # Even a disabled Delay consumes a crossing.
        before,prev = prev,r
        if active:
            held = queue.popleft()
        if add:
            v = fc._overflow(v+held,*t[:2],fm["om"])
            g.xs[add].append(v)
        if active:
            queue.append(v)
        ys.append(held)
    return g.finish(n,t,ys)


METHODS = ("Integration: Forward Euler","Integration: Backward Euler","Integration: Trapezoidal")


def integrator(g, n, data, loop):
    from fxperiod_gain import coefficients
    from fxdtiwide import TRIGGER
    b = g.blocks[n]
    fields(b, ARITH | {"SampleTime","InitialCondition","ExternalReset","gainval","IntegratorMethod","OutDataTypeStr"},
           dict(STATE, InitialConditionSetting="Auto", InitialConditionSource="internal", OutMin="[]", OutMax="[]",
                LowerSaturationLimit="-inf", UpperSaturationLimit="inf", LimitOutput="off", LockScale="off",
                IgnoreLimit="off", ShowStatePort="off", ShowSaturationPort="off"))
    method = b.get("IntegratorMethod", METHODS[0])
    require(method in METHODS and (not loop or method == METHODS[0]))
    out = data_grid(grid(b.get("OutDataTypeStr","")))
    require(out[0] == data[0] and (not loop or out == data))
    mode = b.get("ExternalReset","none")
    require(mode in TRIGGER or mode == "none")
    rst = g.input(n,2) if mode != "none" else None
    if rst:
        data_grid(g.types[rst])
    v = number(b.get("gainval","1")) * g.step
    require(v >= sys.float_info.min)
    factor, = coefficients([math.ldexp(v,out[2]-data[2]-int(method == METHODS[2]))],data,n)
    return out,rst,TRIGGER.get(mode),factor,method


def unit_delay(b):
    fields(b, {"SampleTime","InitialCondition"}, STORAGE)


def subsystem(g, gate):
    from fxperiod_gain import weight
    require(gate.count("/") == 1)
    scope = gate.split("/")[0]+"/"
    for name,b in g.blocks.items():
        if b["type"] not in ("Inport","Outport"):
            require(name.startswith(scope) and name.count("/") == 1)
    gate = g.take(gate,"EnablePort","ResetPort")
    control = g.input(gate)
    b = g.blocks[gate]
    enabled = b["type"] == "EnablePort"
    if enabled:
        data_grid(g.types[control])
        fields(b, {"StatesWhenEnabling"}, {"ShowOutputPort":"off","SampleTime":"-1",
                                           "OutMin":"[]","OutMax":"[]","ZeroCross":"on"})
        restart = b.get("StatesWhenEnabling","held")
        boundary = g.take(g.src(g.y),"EnabledOutport")
        port = g.blocks[boundary]
        fields(port, {"OutputWhenDisabled","InitialOutput"}, {"OutMin":"[]","OutMax":"[]","SampleTime":"-1"})
        disabled = port.get("OutputWhenDisabled","held")
        require("InitialOutput" in port and restart in ("held","reset") and disabled in ("held","reset"))
    else:
        fields(b,{"ResetTriggerType"})
        require(listed(g.types[control]))
        trigger_mode = b.get("ResetTriggerType","rising")
        require(trigger_mode in tuple(e.lower() for e in EDGES[1:]))
        boundary = g.y
    memory = ("UnitDelay","Delay","DiscreteIntegrator")
    state = g.take(g.src(boundary), *memory)
    tail = None
    if g.blocks[state]["type"] == "UnitDelay" and g.blocks.get(g.wires.get((state,1)),{}).get("type") in memory:
        tail = state
        unit_delay(g.blocks[tail])
        state = g.take(g.src(tail), *memory)
    add,driver = feedback(g,state)
    gain = None
    if g.blocks[driver]["type"] == "Gain":
        gain = g.take(driver,"Gain")
        driver = g.src(gain)
    x = g.take(driver,"Inport")
    data = out = data_grid(g.types[x])
    modes = []
    if add:
        modes.append(check_sum(g,add,data))
    if gain:
        b = g.blocks[gain]
        fields(b,ARITH | {"ParamDataTypeStr","OutDataTypeStr","Gain","SampleTime"})
        gt = grid(b.get("ParamDataTypeStr",""))
        require(gt[0] and gt[1] in (8,16,32) and gt[2] in (2,4,6) and grid(b.get("OutDataTypeStr","")) == data)
        require(number(b.get("Gain","1")) in (-1,-.75,.3,.375,.5,1.25))
        scale = in_range(g,gain,"Gain",gt,"1")
        modes.append(arithmetic(b))
        g.types[gain] = data
    b = g.blocks[state]
    integral = b["type"] == "DiscreteIntegrator"
    length, rst, mode = 1,None,"None"
    if integral:
        out,rst,trigger,factor,method = integrator(g,state,data,add)
        modes.append(arithmetic(b))
    elif b["type"] == "Delay":
        length,_,rst,mode = delay_config(g,state,outer=True)
    else:
        unit_delay(b)
    if modes:
        fm = modes[0]
        require(all(f == fm for f in modes))
    require(enabled or rst is None)
    g.types[state] = out
    terminal = tail or state
    g.ready([*g.inports, boundary, g.y] if enabled else [*g.inports,terminal,g.y])
    ic = in_range(g,state,"InitialCondition",out)
    held = init = in_range(g,boundary,"InitialOutput",out) if enabled else 0
    last = older = 0
    if tail:
        g.types[tail] = out
        saved = tail_ic = in_range(g,tail,"InitialCondition",out)
    queue = deque([ic]*length)
    running = False
    prev = before = 0
    j = ic
    ys = []
    for i,v in enumerate(g.xs[x]):
        ctl = g.xs[control][i]
        if enabled and ctl <= 0:
            running = False
            if disabled == "reset":
                held = init
            ys.append(held)
            continue
        # Disable freezes the local detector, even if the policy reloads
        # all numeric states on re-entry. A local event touches only state.
        if enabled:
            reload = not running and restart == "reset"
        else:
            reload = edge(trigger_mode.capitalize(),ctl,last,older)
            older,last = last,ctl
        running = True
        if tail and reload:
            saved = tail_ic
        r = g.xs[rst][i] if rst else 0
        hit = (trigger and trigger(prev,r)) if integral else edge(mode,r,prev,before)
        before,prev = prev,r
        if reload or hit:
            j = ic
            queue = deque([ic]*length)
        if gain:
            v = fc._cast(v*scale,data[2]+gt[2],*data,fm)
        if add:
            v = fc._overflow(v+(j if integral else queue[0]),*data[:2],fm["om"])
        if integral:
            h = weight(v,factor,out,fm,b.get("RndMeth")=="Simplest")
            if method != METHODS[0]:
                j = fc._overflow(j+h,*out[:2],fm["om"])
            y = j
            if method != METHODS[1]:
                j = fc._overflow(j+h,*out[:2],fm["om"])
        else:
            y = queue.popleft()
            queue.append(v)
        if tail:
            y,saved = saved,y
        held = y
        ys.append(held)
    return g.finish(boundary if enabled else terminal,out,ys)

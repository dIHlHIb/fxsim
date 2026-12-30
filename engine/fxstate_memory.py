"""Single-clock real integration, hysteresis, slew and controlled storage."""
from fxfloat import integrator_weight
from fxstate_defaults import AUTO, METHODS, TR, FE, BE, ENABLE, DELAY


def integrator(ctx,width, *, split=False):
    ctx.vary("IntegratorMethod gainval ExternalReset InitialConditionSource InitialConditionSetting "
             "InitialCondition LimitOutput LowerSaturationLimit UpperSaturationLimit OutDataTypeStr "
             "StatesWhenEnabling OutputWhenDisabled InitialOutput ResetTriggerType")
    method = ctx.choice("IntegratorMethod",METHODS)
    ctx.choice("ExternalReset", ("none","rising","falling","either","level","sampled level"))
    ctx.choice("OutDataTypeStr", (AUTO,ctx.t))
    external = ctx.choice("InitialConditionSource",("internal","external"))=="external"
    publish = ctx.choice("InitialConditionSetting",("Auto","Output"))=="Output"
    limited = ctx.choice("LimitOutput",("on","off"))=="on"
    gain = ctx.number("gainval",wide=True)
    weight = ctx.cast(integrator_weight(gain, ctx.step, method == TR),"gainval")
    if ctx.where+".gainval" in ctx.pq:   # (what is rounded is the gain times the period, or half of it, not the gain that was written)
        ctx.pq[ctx.where+".gainval"].update(written=ctx.p["gainval"], why="the gain times %s is used, rounded to signal precision" % (
            "half the sample time" if method == TR else "the sample time"))
    ctx.check(weight>0, "gainval", "Use a positive, representable weighted gain")
    if (method == TR and weight != ctx.round(gain * ctx.step / 2)
            and "StatesWhenEnabling" not in ctx.p and "ResetTriggerType" not in ctx.p):
        # Previously refused here. A new half-step answer needs evidence too.
        from fxstate_time import check_cell
        check_cell(ctx.k,ctx.p,width,ctx.t,ctx.where,half=True)
    initial = ctx.number("InitialCondition")
    ctx.check(not external or initial==0, "InitialCondition", "Omit the internal IC with external IC")
    def bound(key,default):
        if not limited and ctx.p[key]==default:
            return float(default)
        return ctx.number(key)
    lo = bound("LowerSaturationLimit","-inf")
    hi = bound("UpperSaturationLimit","inf")
    if limited:
        ctx.check(lo<hi,"UpperSaturationLimit","Use ordered finite limits")
        ctx.check(external or lo<=initial<=hi,"InitialCondition","Use an IC inside the limits")

    def limit(x):
        if not limited:
            return x
        return lo if x<lo else hi if x>hi else x

    if split:
        ctx.check(method==FE and not external and ctx.p["ExternalReset"]=="none",
                  "IntegratorMethod", "Only an internally initialized forward Euler stage breaks a loop")
        return limit(initial), lambda a,s,x: limit(a.mac(s,weight,x))

    # Conditional subsystems have their own enable/trigger. They have no
    # independent external IC or reset port on the child in this region.
    enabled = "StatesWhenEnabling" in ctx.p
    restart = clear = False
    off = 0.0
    if enabled:
        restart = ctx.choice("StatesWhenEnabling", ("held","reset")) == "reset"
        clear = ctx.choice("OutputWhenDisabled", ("held","reset")) == "reset"
        off = ctx.number("InitialOutput")
    if "ResetTriggerType" in ctx.p:
        ctx.choice("ResetTriggerType", ("rising","falling","either","level","level hold"))

    def run(a,data,hits):
        started = running = False
        visible = off
        state = last = initial
        for j,x in enumerate(data["x"]):
            if enabled and data["e"][j] <= 0:
                running = False
                if clear:
                    visible = off
                yield visible
                continue
            load = not started or hits[j] or (restart and not running)
            # Output IC holds the last *active child output* on return.
            # It is independent of a reset of the outer disabled outport.
            resume = enabled and not running and not load and publish
            if load:
                state = limit(data["ic"][j] if external else initial)
            elif resume:
                state = last
            y = state if method==FE or (load and publish) or resume else limit(a.mac(state,weight,x))
            state = y if method==BE else limit(a.mac(y,weight,x))
            last = visible = y
            started = running = True
            yield y
    return run


def memory(ctx,width):
    delay = ctx.k == DELAY
    length = 1
    if delay:
        ctx.vary("DelayLength InitialCondition ShowEnablePort ExternalReset")
        length = int(ctx.choice("DelayLength", tuple("123456")))
        enabled = ctx.choice("ShowEnablePort",("on","off"))=="on"
        mode = ctx.choice("ExternalReset",("None","Rising","Falling","Either","Level","Level hold"))
        ctx.check(enabled or mode!="None","ShowEnablePort","This rule needs enable or reset")
    initial = [ctx.number("InitialCondition")]*length
    out0,clear,restart = 0.,False,False
    if ctx.k == ENABLE:
        clear = ctx.choice("OutputWhenDisabled",("held","reset"))=="reset"
        restart = ctx.choice("StatesWhenEnabling",("held","reset"))=="reset"
        out0 = ctx.number("InitialOutput")
    elif not delay:
        ctx.choice("ResetTriggerType",("rising","falling","either","level","level hold"))

    def run(a,data,hits):
        s,held,running = initial,out0,False
        for j,x in enumerate(data["x"]):
            if "e" in data and data["e"][j]<=0:
                running = False
                if clear:
                    held = out0
            else:
                if hits[j] or restart and not running:
                    s = initial
                running = True
                held = s[0]
                s = s[1:]+[a.add(x,held) if ctx.feedback else x]
            yield held
    return run


def rate(ctx,width):
    ctx.vary("RisingSlewLimit FallingSlewLimit InitialCondition")
    initial = ctx.number("InitialCondition")
    step = ctx.round(ctx.step)
    def delta(key):
        return ctx.cast(ctx.number(key)*step,key+".step")
    up,down = delta("RisingSlewLimit"),delta("FallingSlewLimit")
    ctx.check(down<0<up,"RisingSlewLimit","Use positive rise and negative fall")

    def run(a,data,hits):
        y = initial
        for x in data["x"]:
            d = a.add(x,y,True)
            y = a.add(y,up) if d>up else a.add(y,down) if d<down else x
            yield y
    return run


def relay(ctx,width):
    ctx.vary("OnSwitchValue OffSwitchValue OnOutputValue OffOutputValue ZeroCross")
    ctx.choice("ZeroCross",("off","on"))
    hi,lo = ctx.number("OnSwitchValue"),ctx.number("OffSwitchValue")
    ctx.check(hi>=lo,"OnSwitchValue","The upper threshold must be at least the lower one")
    on,off = ctx.number("OnOutputValue"),ctx.number("OffOutputValue")

    def run(a,data,hits):
        y = off
        for x in data["x"]:
            if x>=hi:
                y = on
            elif x<=lo:
                y = off
            yield y
    return run

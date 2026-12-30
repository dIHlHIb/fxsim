"""Standalone, self-checking exports of validated channel state graphs."""
import hashlib
import json
import re
import fxclock

# FX87's channel script writer. Adapt its circuit input to the ports already
# validated by fxperiods, including scalar branches and secondary outputs.
from fxlanes import G, BOOL, CHANGE, EDGE, SAMPLE, RULE
from fxperiods import DEFAULTS, COUNTER_DEFAULTS, run

LIB = {
    'FromWorkspace': 'simulink/Sources/From Workspace',
    'Outport': 'simulink/Sinks/Out1',
    'HDLCounter': 'hdlsllib/Sources/HDL Counter',
    'DiscreteIntegrator': 'simulink/Discrete/Discrete-Time Integrator',
    'UnitDelay': 'simulink/Discrete/Unit Delay',
    'Delay': 'simulink/Discrete/Delay',
    'TappedDelay': 'simulink/Discrete/Tapped Delay',
    'Memory': 'simulink/Discrete/Memory',
    'DeadZone': 'simulink/Discontinuities/Dead Zone',
    'WrapToZero': 'simulink/Discontinuities/Wrap To Zero',
    'SaturationDynamic': 'simulink/Discontinuities/Saturation Dynamic',
    'Ground': 'simulink/Sources/Ground',
    'SignalSpecification': 'simulink/Signal Attributes/Signal Specification',
    'ZeroOrderHold': 'simulink/Discrete/Zero-Order Hold',
    'CompareToZero': 'simulink/Logic and Bit\nOperations/Compare\nTo Zero',
    **{k:'simulink/Logic and Bit\nOperations/Detect\n'+k[6:] for k in CHANGE},
    **{k:'simulink/Logic and Bit\nOperations/Detect '+k[6:10]+'\n'+k[10:] for k in EDGE},
    **{k:'hdlsllib/Logic and Bit\nOperations/Bit '+k[3:] for k in
       ('BitSlice','BitRotate','BitShift','BitReduce','BitConcat')},
}
# Match the simulation defaults even when the library defaults differ.
STATE = dict(StateName='', StateMustResolveToSignalObject='off', StateStorageClass='Auto')
DIALOG = {
    'UnitDelay': dict(STATE, CodeGenStateStorageTypeQualifier='', InitialCondition='0',
                      InputProcessing=SAMPLE, SampleTime='-1'),
    'Delay': dict(STATE, **DEFAULTS['Delay'], CodeGenStateStorageTypeQualifier='',
                  InitialCondition='0', DelayLength='2', InputProcessing=SAMPLE, SampleTime='-1'),
    'DiscreteIntegrator': dict(STATE, **DEFAULTS['DiscreteIntegrator'], RTWStateStorageTypeQualifier='',
        OutMin='[]', OutMax='[]', LockScale='off', IntegratorMethod='Integration: Forward Euler',
        gainval='1', InitialCondition='0', InitialConditionSetting='Auto', SampleTime='-1',
        OutDataTypeStr=RULE, RndMeth='Floor', SaturateOnIntegerOverflow='off', LimitOutput='off',
        UpperSaturationLimit='inf', LowerSaturationLimit='-inf'),
    'HDLCounter': COUNTER_DEFAULTS,
    'Memory': dict(InitialCondition='0', InheritSampleTime='off'),
    'TappedDelay': dict(NumDelays='4', includeCurrent='off', DelayOrder='Oldest', vinit='0', samptime='-1'),
    'DeadZone': dict(ZeroCross='off', SaturateOnIntegerOverflow='on'),
    'SaturationDynamic': dict(OutDataTypeStr='Inherit: Same as second input', RndMeth='Floor', DoSatur='off'),
    'CompareToZero': dict(ZeroCross='off', relop='<=', OutDataTypeStr='boolean'),
    **{k: dict(vinit='0', InputProcessing=SAMPLE, OutDataTypeStr='boolean') for k in (*CHANGE,*EDGE)},
    'BitSlice': dict(lidx='7', ridx='0'),
    'BitShift': dict(mode='Shift Left Logical', N='0'),
    'BitReduce': dict(mode='AND'),
    'BitConcat': dict(numInputs='2'),
}


def stream(p):
    s,w,f = (0,1,0) if p.t == BOOL else p.t
    mask = (1 << w)-1
    bits = ''.join(format(v & mask, f'0{w}b') for row in p.lanes for v in row)
    return dict(logical=p.t==BOOL,sg=s,bits=w,frac=f,width=p.width,words=bits)


def describe(blocks, wires, signals, period, ticks, stop, pack):
    """Use one eligibility test for fxgraph metadata and the actual writer."""
    if (ticks < 2 or sum(p.bits*p.width*ticks for p in signals.values()) > 16000000
            or any(len(n)>50 or not n.isascii() for n in blocks)):
        return None
    outs = G.ordered_ports(blocks, 'Outport')
    nodes = []
    # Create Outports in numeric order. A block cannot jump past a missing port.
    for name in [n for n in blocks if n not in outs] + outs:
        b = blocks[name]
        k = b['type']
        signal = []
        if k == 'Inport':
            k = 'FromWorkspace'
            if pack:
                signal = stream(signals[name,1])
            p = dict(VariableName='stim_'+name, SampleTime=str(period), Interpolate='off',
                     OutputAfterFinalValue='Holding final value', ZeroCross='off', OutDataTypeStr='Inherit: auto')
        else:
            p = dict(DIALOG.get(k, {}))
            p.update((key,str(v)) for key,v in b.items() if key!='type')
            if k == 'Outport':
                p['Port'] = str(outs.index(name)+1)
            if k == 'HDLCounter' and 'CountFrom' not in b:
                p['CountFrom'] = p['CountInit']
        if k not in LIB or any(not v.isascii() or re.search(r"['%\\!@{}\r\n]",v) for v in p.values()):
            return None
        if pack:
            nodes.append(dict(name=name,kind=k,library=LIB[k],fields=p,signal=signal))
    if not pack:
        return True
    edges = [dict(src=src,dst=n,sp=sp,dp=j) for n,links in wires.items()
             for j,(src,sp) in sorted(links.items())]
    records = [dict(y=y,expected=stream(signals[y,1])) for y in outs]
    grids = [G._tstr(signals[y,1].t) for y in outs]
    end = (ticks-1)*period if stop is None else fxclock.number(stop)
    return dict(step=str(period),stop=str(end),n=ticks,blocks=nodes,wires=edges,outputs=records),grids


def prepare(req):
    """Keep the earlier refusal on an unsupported form, stop or disagreement."""
    import fxregion_api as graph
    if not isinstance(req,dict) or req.get('mode','auto') not in ('auto','script'):
        return None
    if set(req)-{'name','out','design','inputs','hw','nsteps','stop_time','mode','engine'}:
        return None
    q = {k:v for k,v in req.items() if k not in ('name','out','mode')}
    try:
        answer, prepared = run(q,graph._inputs,graph.MAX_WORK,package=True)
        if prepared is None:
            return None
        return prepared
    except (G.GraphError,ArithmeticError,ValueError,TypeError,AttributeError,LookupError):
        return None


def package(req,prepared,*,controlled=False):
    model=req.get('name')
    if not isinstance(model,str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,49}',model) or model in (
            'break case catch classdef continue else elseif end for function global if otherwise parfor '
            'persistent return spmd switch try while').split():
        raise G.GraphError('BAD_PARAM' if 'name' in req else 'MISSING_FIELD','name','Use a valid model name.')
    payload,grid=prepared
    text=json.dumps(payload,ensure_ascii=True,separators=(',',':'))
    parts=['\''+text[i:i+768].replace("'","''")+'\'' for i in range(0,len(text),768)]
    call="fxchannel('"+model+"',[ ...\n    "+' ...\n    '.join(parts)+"]);\n"
    from fxchannel_export import runtime
    if controlled:
        from pathlib import Path
        checker=Path(__file__).with_name('fxcontrol_check.m.in').read_bytes()+b'\n'
    else:
        checker=runtime(payload, 'fxperiod_check.m.in')
    data=call.encode('ascii')+checker
    outputs = [dict(outport=r['y'],output_type=g,lanes=r['expected']['width'])
               for r,g in zip(payload['outputs'],grid,strict=True)]
    return {'main.m':data},dict(model=model,format='script',script='main.m',
          samples=payload['n'],files={'main.m':hashlib.sha256(data).hexdigest()},
          **(outputs[0] if len(outputs)==1 else dict(outputs=outputs)))

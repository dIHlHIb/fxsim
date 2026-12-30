"""Standalone, self-checking exports of validated channel state graphs."""
import hashlib
import json
from pathlib import Path
import re

import fxchannels as C
from fxchannels import G, BOOL, CHANGE, accept

LIB = {
    'FromWorkspace': 'simulink/Sources/From Workspace',
    'Outport': 'simulink/Sinks/Out1',
    'BiquadFilter': 'dsparch4/Biquad Filter',
    'HDLCounter': 'hdlsllib/Sources/HDL Counter',
    'CounterLimited': 'simulink/Sources/Counter\nLimited',
    'CounterFreeRunning': 'simulink/Sources/Counter\nFree-Running',
    'Constant': 'simulink/Sources/Constant',
    'DiscreteIntegrator': 'simulink/Discrete/Discrete-Time Integrator',
    'DiscreteFilter': 'simulink/Discrete/Discrete Filter',
    'UnitDelay': 'simulink/Discrete/Unit Delay',
    'Delay': 'simulink/Discrete/Delay',
    **{k:'simulink/Signal Routing/'+k for k in ('Demux','Mux','Switch')},
    **{k:'simulink/Math Operations/'+k for k in ('Gain','Sum')},
    **{k:'simulink/Logic and Bit\nOperations/Detect\n'+k[6:] for k in CHANGE},
}
STATE = {'DiscreteIntegrator','UnitDelay','Delay','DiscreteFilter','BiquadFilter',
         'HDLCounter','CounterLimited','CounterFreeRunning',*CHANGE}


def candidate(req):
    design = req.get("design") if isinstance(req,dict) else None
    blocks = design.get("blocks") if isinstance(design,dict) else None
    xs = req.get("inputs",{}) if isinstance(req,dict) else None
    if not isinstance(blocks,dict) or not isinstance(xs,dict):
        return False
    kinds = {b["type"] for b in blocks.values() if isinstance(b,dict) and isinstance(b.get("type"),str)}
    return (bool(kinds & STATE) and kinds <= LIB.keys() | {"Inport"} and
            ("Mux" in kinds or any("[" in n for n in xs)))


def stream(p):
    s,w,f = (0,1,0) if p.t == BOOL else p.t
    mask = (1 << w)-1
    bits = ''.join(format(v & mask, f'0{w}b') for row in p.lanes for v in row)
    return dict(logical=p.t==BOOL,sg=s,bits=w,frac=f,width=p.width,words=bits)


def prepare(req, *, expected=None):
    """None leaves the original refusal intact. Never export a predicted stop."""
    import fxregion_api as graph
    if not candidate(req) or req.get('mode','auto') not in ('auto','script'):
        return None
    if set(req)-{'name','out','design','inputs','hw','nsteps','mode','engine'}:
        return None
    q = {k:v for k,v in req.items() if k not in ('name','out','mode')}
    try:
        c = C.Circuit(q,graph._inputs,graph.MAX_WORK)
        answer = c.reply(q)
        if expected is not None:
            # A preview may concern a request for extra taps or an output subset.
            for key, row in answer["outputs"].items():
                if key in expected:
                    accept(row == {k: v for k, v in expected[key].items() if k != "t"})
        accept(c.ports[c.y].width >= 2 and c.ticks >= 2)
        accept(sum(p.bits*p.width*c.ticks for p in c.ports.values()) <= 16000000)
        accept(all(len(n)<=50 and n.isascii() for n in c.blocks))
        nodes=[]
        for name,b in c.blocks.items():
            k=b['type']
            signal=[]
            if k=='Inport':
                k='FromWorkspace'
                signal=stream(c.ports[name])
                p=dict(VariableName='stim_'+name,SampleTime=str(c.period),Interpolate='off',
                       OutputAfterFinalValue='Holding final value',ZeroCross='off')
            else:
                p={key:v for key,v in b.items() if key!='type'}
                if k=='Outport':
                    p.setdefault('Port','1')
                if k=='DiscreteIntegrator':
                    p.setdefault('InitialConditionSetting','Auto')
                if k=='BiquadFilter':
                    p.setdefault('InputProcessing','Columns as channels (frame based)')
                if k in ('DiscreteFilter','Delay','UnitDelay'):
                    p.setdefault('InputProcessing',C.SAMPLE)
                if k in ('DiscreteFilter','DiscreteIntegrator','Delay','UnitDelay','Gain','Sum','Switch'):
                    p.setdefault('SampleTime','-1')
            accept(all(v.isascii() and not re.search(r"['%\\!@{}\r\n]",v) for v in p.values()))
            # jsondecode may return cells for differently ordered object keys.
            # Keep the order of the individual block's dialog settings intact.
            nodes.append(dict(name=name,kind=k,library=LIB[k],fields=p,signal=signal))
        edges=[dict(src=src,dst=n,sp=sp,dp=j) for n,wires in c.ins.items()
               for j,(src,sp) in enumerate(wires,1)]
        return dict(step=str(c.period),n=c.ticks,blocks=nodes,wires=edges,y=c.y,
                    expected=stream(c.ports[c.y])),C.dtype(c.ports[c.y].t)
    except (G.GraphError,C.Outside,KeyError,ValueError,IndexError,TypeError,ArithmeticError):
        return None


def needs_order(block):
    if block['kind'] != 'HDLCounter':
        return False
    # A complete mask in the recorded grid-first order already works. An
    # omitted selector could otherwise be supplied in the default prefix.
    fields = block['fields']
    grid = ('CountType', 'CountWordLen', 'CountDataType', 'CountFracLen')
    values = ('CountMax', 'CountInit', 'CountFromType', 'CountFrom', 'CountStep')
    relevant = tuple(k for k in fields if k in grid + values)
    return relevant != grid + values


def runtime(payload, template="fxchannel_check.m.in"):
    script = Path(__file__).with_name(template).read_bytes()
    # Leave scripts without an affected mask byte-for-byte unchanged.
    if not any(needs_order(b) for b in payload['blocks']):
        before, section = script.split(b'    % Begin HDL Counter\n')
        _, after = section.split(b'    % End HDL Counter\n')
        return before + after
    return script


def package(req,prepared):
    model=req.get('name')
    if not isinstance(model,str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,49}',model) or model in (
            'break case catch classdef continue else elseif end for function global if otherwise parfor '
            'persistent return spmd switch try while').split():
        raise G.GraphError('BAD_PARAM' if 'name' in req else 'MISSING_FIELD','name','Use a valid model name.')
    payload,grid=prepared
    text=json.dumps(payload,ensure_ascii=True,separators=(',',':'))
    parts=['\''+text[i:i+768].replace("'","''")+'\'' for i in range(0,len(text),768)]
    call="fxchannel('"+model+"',[ ...\n    "+' ...\n    '.join(parts)+"]);\n"
    data=call.encode('ascii')+runtime(payload)
    return {'main.m':data},dict(model=model,format='script',script='main.m',outport=payload['y'],
          output_type=grid,samples=payload['n'],lanes=payload['expected']['width'],
          files={'main.m':hashlib.sha256(data).hexdigest()})

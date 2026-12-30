"""Emit a standalone checked script for explicit, sampled IIR graphs."""
import hashlib
import json
import re
from pathlib import Path

import fxgraph_lib as G
from fxlanes import names
from fxrate_script import KEYWORDS
from fxstate_defaults import LIB, BQ
from fxexplicit_graph import TYPES


def package(request,result):
    model = request.get('name')
    if not isinstance(model,str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,49}',model) or model in KEYWORDS:
        raise G.GraphError('BAD_PARAM' if 'name' in request else 'MISSING_FIELD','name',
                           'Use a non-keyword model name of 1 to 50 letters, digits or underscores')
    q = request['design']
    outs = result['outputs']
    ticks = result['metrics']['nsteps']
    nodes,signals,roots = {},{},{}
    for name,b in q['blocks'].items():
        kind = b['type']
        width = 1 if name in outs else sum(key.startswith(name+'[') for key in outs)
        rows = [outs[key] for key in names(name,width)]
        grid = [rows[0][k] for k in ('s','wl','fl')]
        signals[name] = dict(grid=grid,codes=[x for row in rows for x in row['ints']])
        p = dict(LIB[kind]) if kind in (*TYPES,BQ) else {}
        p.update({k:v for k,v in b.items() if k!='type'})
        if kind=='Inport':
            from fractions import Fraction
            step = format(float(Fraction(p.get('SampleTime','1'))),'.17g')
            kind = 'FromWorkspace'
            p = dict(VariableName='data_'+name,SampleTime=step,Interpolate='off',
                     OutputAfterFinalValue='Holding final value',ZeroCross='off')
        if kind=='Outport':
            p = dict(Port='1',PortDimensions='-1',SampleTime='-1',OutDataTypeStr='Inherit: auto',SignalType='real')
            for key in names(name,width):
                roots[key] = dict(type=outs[key]['type'],samples=ticks)
        nodes[name] = dict(kind=kind,p=p)
    wires = [dict(src=e['src'],dst=e['dst'],sport=1,dport=e.get('dport',1)) for e in q['lines']]
    spec = dict(n=ticks,width=width,step=step,signals=signals,blocks=nodes,lines=wires)
    text = json.dumps(spec,separators=(',',':'),ensure_ascii=True)
    chunks = ["'"+text[i:i+160].replace("'","''")+"'" for i in range(0,len(text),160)]
    call = "checkIIR('%s',[...\n    "%model+" ...\n    ".join(chunks)+"]);\n"
    runtime = Path(__file__).with_name('fxexplicit_script.m.in').read_text(encoding='ascii')
    # Leave even the bytes of older standalone packages unchanged.
    if any(node['kind']==BQ for node in nodes.values()):
        runtime = runtime.replace('switch kind\n', "switch kind\n    case 'BiquadFilter', lib='dsparch4/Biquad Filter';\n")
        runtime = runtime.replace('h=add_block(', "if strcmp(kind,'BiquadFilter'), load_system('dsparch4'); end\nh=add_block(")
    payload = (call+runtime).encode('ascii')
    return {'main.m':payload},dict(model=model,format='script',script='main.m',outputs=roots,
                                    files={'main.m':hashlib.sha256(payload).hexdigest()})

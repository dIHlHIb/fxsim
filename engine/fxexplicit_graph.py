"""Explicit fixed IIR paths on sampled host graphs, after the established routes."""
import math
import re
from fractions import Fraction
from graphlib import TopologicalSorter

import fxgraph_lib as G
from fxexplicit import Arithmetic, Grids, Section, MODES, rails
from fxlanes import HOST, names, Port
from fxstate_defaults import DF, TF, II, IIT, IIRS, LIB

TYPES = (DF,TF)
PERIODS = (1/48000, .0005, .001, .01, .125, 1)
SIMPLE = {'Gain': 'Gain ParamDataTypeStr', 'DataTypeConversion': '',
          'Sum': 'Inputs AccumDataTypeStr', 'Saturation': 'LowerLimit UpperLimit'}
UNSIGNED = ('MATLAB:MException:MultipleErrors','SimulinkBlock:Foundation:SignedOnlyPortDType')
BAD_FORM = ('Simulink:blocks:unsupportedStructure',)


class NativeStop(G.GraphError):
    def __init__(self, block, ids):
        why = 'Use Direct form II' if ids == BAD_FORM else 'Use a signed filter input'
        super().__init__('SIMULINK_ERROR','design.blocks.'+block,why+'. '+' '.join(ids))
        self.more = dict(error_id=' '.join(ids),native_ids=list(ids),
                         phase='SETUP' if ids == BAD_FORM else 'STOP')


class Outside(ValueError):
    pass


def check(ok):
    if not ok:
        raise Outside()


def number(text):
    check(isinstance(text,str) and re.fullmatch(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?',text.strip()))
    v = float(text)
    check(math.isfinite(v))
    return v


def row(text):
    text = text.strip()
    if text.startswith('[') and text.endswith(']'):
        text = text[1:-1].strip()
    check(text and len(text)<1024)
    return tuple(number(s) for s in re.split(r'\s*,\s*|\s+',text))


def grid(t,wide=False,unsigned=False):
    s,w,f = t
    check(s==1 or (unsigned and s==0))
    check((32<=w<=64 if wide else 8<=w<=32) and 0<=f<w)
    return t


def pin(b,key,wide=False,unsigned=False):
    m = re.fullmatch(r'fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(\d+)\s*\)',b[key+'DataTypeStr'])
    check(m)
    return grid(tuple(map(int,m.groups())),wide,unsigned)


def arithmetic(b):
    mode = b['RndMeth']
    sat = b['SaturateOnIntegerOverflow']
    check(mode in MODES and sat in ('on','off'))
    return Arithmetic(mode,sat=='on')


def quant(r,v,t):
    lo,hi = rails(t)
    check(lo-1 < Fraction(v)*(1<<t[2]) <= hi+1)
    return r.coefficient(v,t)


def validate(b,vary):
    check(all(k=='type' or k in vary or LIB[b['type']].get(k)==v for k,v in b.items()))


def polynomial(b):
    k = b['type']
    pins = ('State','Multiplicand','Out','NumCoef','DenCoef','NumProduct','DenProduct','NumAccum','DenAccum')
    validate(b,{'Numerator','Denominator','FilterStructure','InitialStates','InitialDenominatorStates',
                'RndMeth','SaturateOnIntegerOverflow'} | {p+'DataTypeStr' for p in pins})
    form = b['FilterStructure']
    check(form in IIRS)
    r = arithmetic(b)
    mem,mult,out = (pin(b,p) for p in pins[:3])
    def branch(prefix):
        return Grids(pin(b,prefix+'Coef'),pin(b,prefix+'Product',True),pin(b,prefix+'Accum',True),mem)
    u,d = branch('Num'),branch('Den')
    num,den = row(b['Numerator']),row(b['Denominator'])
    check(1<=len(num)<=7 and 2<=len(den)<=7 and .75<=den[0]<=2)
    check(all(abs(v)<=2 for v in num+den))
    if k==TF:
        check(len(num)<=len(den))
        num = (0,)*(len(den)-len(num))+num
    else:
        check(len(num)==len(den) or form==IIT and len(num)==len(den)+1)
    check(all(number(b.get(key,'0'))==0 for key in ('InitialStates','InitialDenominatorStates')))
    num = tuple(quant(r,v,u.coef) for v in num)
    den = tuple(quant(r,v,d.coef) for v in den)
    check(den[0]>0)
    return Section(form,u,d,mult,out,num,den,r)


def simple(b,ports):
    k = b['type']
    fields = set(SIMPLE[k].split()) | {'type','OutDataTypeStr','RndMeth'}
    if k!='Saturation':
        fields.add('SaturateOnIntegerOverflow')
    check(set(b)==fields and len(ports)==(2 if k=='Sum' else 1))
    r = arithmetic(dict(b,SaturateOnIntegerOverflow='on') if k=='Saturation' else b)
    out = pin(b,'Out',unsigned=True)
    t = ports[0].t
    if k=='Sum':
        check(b['Inputs']=='++')
        acc = pin(b,'Accum',True)
        def step(x,y):
            a = r.convert(x,t[2],acc,'operand')
            c = r.convert(y,ports[1].t[2],acc,'operand')
            return r.convert(r.bound(a+c,acc,'addition'),acc[2],out,'output')
    elif k=='Gain':
        coef = pin(b,'Param')
        gain = quant(r,number(b['Gain']),coef)
        def step(x):
            return r.convert(x*gain,t[2]+coef[2],out,'gain')
    elif k=='Saturation':
        lo,hi = [quant(r,number(b[p+'Limit']),out) for p in ('Lower','Upper')]
        check(lo<=hi)
        def step(x):
            return min(hi,max(lo,r.convert(x,t[2],out,'clip')))
    else:
        def step(x):
            return r.convert(x,t[2],out,'convert')
    return Port(out,[list(map(step,*rows)) for rows in zip(*(p.lanes for p in ports),strict=True)])


def run(q,read,limit):
    check(set(q)<={'design','inputs','outputs','engine','detail','hw','nsteps'})
    check(q.get('engine','auto') in ('auto','python') and q.get('hw',{}) in ({},{'ProdHWDeviceType':HOST}))
    spec,data = q['design'],q['inputs']
    check(set(spec)=={'blocks','lines'} and isinstance(data,dict))
    blocks = spec['blocks']
    check(isinstance(blocks,dict) and 3<=len(blocks)<=8 and isinstance(spec['lines'],list))
    wires = {n:{} for n in blocks}
    keys,periods,cells = {},set(),[]
    for n,b in blocks.items():
        check(re.fullmatch('[A-Za-z][A-Za-z0-9_]*',n) and isinstance(b,dict) and all(isinstance(v,str) for v in b.values()))
        k = b['type']
        if k=='Inport':
            check(set(b)<={'type','SampleTime'})
            ts = float(Fraction(b.get('SampleTime','1')))
            check(ts in PERIODS)
            periods.add(ts)
            w = 1 if n in data else sum(x.startswith(n+'[') for x in data)
            check(1<=w<=8)
            keys[n] = names(n,w)
        elif k in TYPES:
            cells.append(k)
        elif k=='Outport':
            check(set(b)=={'type'})
        else:
            check(k in SIMPLE)
    check(cells in ([DF],[DF,DF],[TF]) and len(periods)==1 and len({len(x) for x in keys.values()})==1)
    for edge in spec['lines']:
        check(isinstance(edge,dict) and set(edge)<={'src','dst','sport','dport'})
        i,j = edge.get('sport',1),edge.get('dport',1)
        src,dst = edge['src'],edge['dst']
        check(type(i) is int and i==1 and type(j) is int and 1<=j<=2 and j not in wires[dst])
        check(blocks[src]['type']!='Outport')
        wires[dst][j] = src
    used = {s for row_ in wires.values() for s in row_.values()}
    check(used=={n for n,b in blocks.items() if b['type']!='Outport'})
    order = list(TopologicalSorter({n:list(v.values()) for n,v in wires.items()}).static_order())
    # One filter or a pair on separate sources, each optionally preceded
    # by one explicit conversion or gain. Only the pair may feed a Sum.
    def shape(n):
        k = blocks[n]['type']
        kinds = [blocks[src]['type'] for src in wires[n].values()]
        if k=='Inport':
            return not kinds
        if k in ('DataTypeConversion','Gain'):
            return kinds==['Inport']
        if k in TYPES:
            return len(kinds)==1 and kinds[0] in ('Inport','DataTypeConversion','Gain')
        if k=='Sum':
            return kinds==[DF,DF] and len(set(wires[n].values()))==2
        if k=='Saturation':
            return kinds==[DF]
        return len(kinds)==1 and kinds[0] in (*TYPES,'Sum','Saturation')
    check(all(shape(n) for n in blocks))
    check(len(keys)==len(cells) and sum(b['type']=='Outport' for b in blocks.values())==1)
    check(len(spec['lines'])==len(blocks)-1)
    class Inputs:
        inports = [x for bank in keys.values() for x in bank]
        multirate = False
    grids,words,length = read(q,Inputs)
    ticks = q.get('nsteps',length)
    check(type(ticks) is int and 1<=ticks<=min(length,G.MAX_STEPS) and ticks*len(blocks)*8*24<=limit)
    signals,logged,compiled,roots = {},{},{},[]
    stop = None
    for n in order:
        b = blocks[n]
        k = b['type']
        edges = wires[n]
        ports = [signals[edges[j+1]] for j in range(len(edges))]
        if n in keys:
            t = grid(grids[keys[n][0]],unsigned=True)
            check(not ports and all(grids[x]==t for x in keys[n]))
            z = Port(t,[words[x][:ticks] for x in keys[n]])
        elif k=='Outport':
            z, = ports
            roots.extend(names(n,z.width))
        elif k in TYPES:
            x, = ports
            sec = polynomial(b)
            if k==TF and sec.form!=II:
                stop = NativeStop(n,BAD_FORM)
            elif not x.t[0]:
                check(len(cells)==1)
                stop = NativeStop(n,UNSIGNED)
            # Validate downstream settings and output requests before declaring a stop.
            z = Port(sec.out,[[0]*ticks if stop else list(sec.run(x.t,xs)) for xs in x.lanes])
        else:
            z = simple(b,ports)
        signals[n] = z
        for key,values in zip(names(n,z.width),z.lanes):
            compiled[key] = G._tstr(z.t)
            logged[key] = dict(type=compiled[key],s=z.t[0],wl=z.t[1],fl=z.t[2],ints=values)
    want = q.get('outputs','outports')
    select = roots if want=='outports' else list(logged) if want=='all' else want
    check(roots and isinstance(select,list) and select and all(k in logged for k in select))
    if stop:
        raise stop
    exportable = ticks>=2 and all(len(n)<=40 for n in blocks) and not any(
        'tap_'+n in blocks for n in blocks)
    export = (dict(possible=True,next_step='Run fxexport in script mode with a new name and directory')
              if exportable else dict(possible=False,code='UNSUPPORTED',where='design',
                                      message='Use two or more samples and short names distinct from tap names'))
    return dict(status='ok',compiled_types=compiled,compiled_port_types={},outputs={k:logged[k] for k in select},
                hw={'ProdHWDeviceType':HOST},hw_default=not q.get('hw'),
                metrics=dict(engine='python',nsteps=ticks,nblocks=len(blocks)),
                export=export)


def answer(q,read,limit):
    try:
        return run(q,read,limit)
    except NativeStop:
        raise
    except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError,G.GraphError):
        return None  # Defer to the established diagnosis.


def route(q,read,limit,writer):
    if not isinstance(q,dict) or not isinstance(q.get('design'),dict):
        return
    blocks = q['design'].get('blocks')
    if not isinstance(blocks,dict) or not any(isinstance(b,dict) and b.get('type') in TYPES for b in blocks.values()):
        return
    if writer is None:
        return answer(q,read,limit)
    if q.get('mode','auto') not in ('auto','script'):
        return
    import fxregion_api as graph
    clean = {k:v for k,v in q.items() if k not in ('mode','out','name')}
    result = answer(dict(clean,outputs='all'),graph._inputs,graph.MAX_WORK)
    if result is None or not result['export']['possible']:
        return
    import fxexplicit_script
    return writer(lambda request: fxexplicit_script.package(request,result))

"""Last route for sampled, explicitly typed, zero-state Biquad Filter graphs."""
import re
from fractions import Fraction
from graphlib import TopologicalSorter, CycleError

import fxgraph_lib as G
from fxexplicit import Arithmetic, Grids, MODES
from fxexplicit_graph import SIMPLE, PERIODS, NativeStop, Outside, number, row, pin, quant
from fxlanes import HOST, names
from fxstate_defaults import BQ, IT, II, IIRS, LIB, SAMPLE
from fxsos_plan import Plan, section

BINARY = 'Binary point scaling'
DSP_UNSIGNED = ('MATLAB:MException:MultipleErrors','dspshared:block:inDataTypeNotFloatSIntSFixpt')
GRIDS = ('stageInput','stageOutput','firstCoeff','secondCoeff','memory','multiplicand',
         'output','prodOutput','accum')
AUX = ('scaleValue','denProdOutput','denAccum','secondMemory')
REQUIRED = ('InputProcessing','IIRFiltStruct','BiQuadCoeffs','ScaleValues','roundingMode','overflowMode',
            *(k+s for k in GRIDS for s in ('Mode','WordLength','FracLength')),
            *(k+'FracLength' for k in AUX))
DEFAULT = dict(InputProcessing=SAMPLE,IIRFiltStruct=II,roundingMode='Floor',overflowMode='off',
               BiQuadCoeffs='[0.5 0 0 1 -0.25 0]',ScaleValues='[1 1]')


def need(ok, where, hint):
    if not ok:
        error = G.GraphError('UNSUPPORTED',where,hint)
        error.more = dict(next_step=hint)
        raise error


def mode(block, where, dsp=False):
    key, flag = ('roundingMode','overflowMode') if dsp else ('RndMeth','SaturateOnIntegerOverflow')
    need(block.get(key) in MODES,where+'.'+key,f'Set {key} to Floor.')
    need(block.get(flag) in ('on','off'),where+'.'+flag,f'Set {flag} to on.')
    return Arithmetic(block[key],block[flag]=='on')


def cascade(b, where):
    for key,value in b.items():
        if key not in REQUIRED and key!='type':
            need(key in LIB[BQ],where+'.'+key,f'Remove {key} from the Biquad dialog.')
            need(LIB[BQ][key]==value,where+'.'+key,f'Set {key} to {LIB[BQ][key]}.')
    for key in DEFAULT:
        need(key in b,where+'.'+key,f'Write {key} explicitly, for example {DEFAULT[key]}.')
    need(b['InputProcessing']==SAMPLE,where+'.InputProcessing',f'Set InputProcessing to {SAMPLE}.')
    form = b['IIRFiltStruct']
    need(form in IIRS,where+'.IIRFiltStruct','Set IIRFiltStruct to Direct form II.')
    ar = mode(b,where,True)

    def length(key,lo,hi,example):
        v = b.get(key,'')
        need(re.fullmatch(r'[0-9]{1,3}',v) and lo<=int(v)<=hi,where+'.'+key,
             f'Set {key} to {example} (range {lo} to {hi}).')
        return int(v)

    def width(k):
        need(b.get(k+'Mode')==BINARY,where+'.'+k+'Mode',f'Set {k}Mode to Binary point scaling.')
        hi = 64 if k in ('prodOutput','accum') else 32
        return length(k+'WordLength',32 if hi==64 else 8,hi,hi)

    widths = {k:width(k) for k in GRIDS}
    def grid(k,f=None):
        w = widths[k]
        return 1,w,length((f or k)+'FracLength',0,w-1,w-4)

    u = Grids(grid('firstCoeff'),grid('prodOutput'),grid('accum'),grid('memory'))
    # The second width is a dialog constraint. The stored denominator uses
    # the first width with the independent second fraction, even beyond W.
    dc = (1,u.coef[1],grid('secondCoeff')[2])
    d = Grids(dc,grid('prodOutput','denProdOutput'),grid('accum','denAccum'),grid('memory','secondMemory'))
    need(form==IT or u.mem==d.mem,where+'.secondMemoryFracLength',
         f'Set secondMemoryFracLength to {u.mem[2]} to match memoryFracLength.')
    mult,entry,exit_grid,out = (grid(k) for k in ('multiplicand','stageInput','stageOutput','output'))
    sg = grid('firstCoeff','scaleValue')
    text = b['BiQuadCoeffs'].strip()
    field = where+'.BiQuadCoeffs'
    need(text.startswith('[') and text.endswith(']'),field,'Enclose the SOS rows in square brackets.')
    lines = text[1:-1].split(';')
    need(1<=len(lines)<=4,field,'Use at most four SOS rows per Biquad block.')
    rows = []
    for j,line in enumerate(lines,1):
        try:
            vals = row(line)
        except Outside:
            vals = ()
        need(len(vals)==6 and all(abs(v)<=2 for v in vals) and vals[3]==1,   # (another a0 is a warning of Simulink's that this route does not carry)
            
             field,f'Use six finite taps of magnitude at most 2 in row {j}, with a0 = 1.')
        # a0Flag = Warning ignores the written fourth entry.
        rows.append((tuple(ar.coefficient(v,u.coef) for v in vals[:3]),
                     tuple(ar.coefficient(v,d.coef) for v in vals[4:])))
    try:
        gains = row(b['ScaleValues'])
    except Outside:
        gains = ()
    unit = 1 << sg[2]
    unity = '['+' '.join(['1']*(len(rows)+1))+']'
    need(len(gains)==len(rows)+1 and all(.25<=g<=1.25 for g in gains),
         where+'.ScaleValues',f'Set ScaleValues to {unity}, one gain before each section and one after the last.')
    need(all(ar.coefficient(g,sg)==g*unit for g in gains),where+'.scaleValueFracLength',
         f'Use exactly representable scales, for example ScaleValues = {unity} with scaleValueFracLength = {sg[1]-4}.')
    gains = tuple(ar.coefficient(g,sg) for g in gains)
    bypass = form in (IT,II)
    def lane(p,x):
        for i,(num,den) in enumerate(rows):
            if not bypass or gains[i]!=unit:
                x = p.scale(ar,x,entry,gains[i],sg)
            dst = exit_grid
            if bypass and gains[i+1]==unit:
                dst = out if i+1==len(rows) else u.acc
            x = section(p,ar,form,u,d,mult,dst,num,den,x)
        return p.scale(ar,x,out,gains[-1],sg)
    return lane


def surrounding(b,where):
    k = b['type']
    fields = set(SIMPLE[k].split()) | {'type','OutDataTypeStr','RndMeth'}
    if k!='Saturation':
        fields.add('SaturateOnIntegerOverflow')
    need(set(b)==fields,where,f'Use the explicit {k} fields '+', '.join(sorted(fields-{'type'}))+'.')
    ar = mode(dict(b,SaturateOnIntegerOverflow='on') if k=='Saturation' else b,where)
    def typed(prefix,wide=False):
        try:
            return pin(b,prefix,wide,prefix=='Out')
        except Outside:
            key = prefix+'DataTypeStr'
            need(False,where+'.'+key,f'Set {key} to '+('fixdt(1,32,24).' if wide else 'fixdt(1,16,12).'))
    out = typed('Out')
    def param(key,t):
        try:
            return quant(ar,number(b[key]),t)
        except Outside:
            need(False,where+'.'+key,f'Use a representable scalar for {key}, for example 0.')
    if k=='Gain':
        t = typed('Param')
        gain = param('Gain',t)
        return lambda p,x:p.scale(ar,x,out,gain,t)
    if k=='Sum':
        need(b['Inputs']=='++',where+'.Inputs','Set Inputs to ++ for a two-branch mix.')
        acc = typed('Accum',True)
        return lambda p,x,y:p.scale(ar,p.add(ar,x,y,acc),out)
    if k=='Saturation':
        lo,hi = (param(key+'Limit',out) for key in ('Lower','Upper'))
        need(lo<=hi,where,'Swap LowerLimit and UpperLimit.')
        return lambda p,x:p.clip(ar,x,out,lo,hi)
    return lambda p,x:p.scale(ar,x,out)


def clock(text,where):
    try:
        t = float(Fraction(text))
    except (ValueError,ArithmeticError):
        t = None
    need(t in PERIODS,where,'Set all Inport sample periods to 0.001 seconds.')
    return t


def run(q,read,limit):
    spec, data = q['design'], q.get('inputs')
    blocks = spec['blocks']
    forbidden = set(q)-{'design','inputs','outputs','engine','detail','hw','nsteps'}
    for key in sorted(forbidden):
        need(False,key,f'Remove {key} for explicit sampled Biquad simulation.')
    engine = q.get('engine','auto')
    need(engine in ('auto','python','c'),'engine','Set engine to auto.')
    need(q.get('hw',{}) in ({},{'ProdHWDeviceType':HOST}),'hw','Use the default host target by omitting hw.')
    need(set(spec)=={'blocks','lines'} and isinstance(spec.get('lines'),list),'design','Supply only blocks and lines.')
    need(isinstance(data,dict),'inputs','Supply integer rows for every Inport.')
    need(3<=len(blocks)<=12,'design','Use one output with one or two Biquad branches.')
    wires = {n:{} for n in blocks}
    kinds, keys, filters, roots, clocks = {}, {}, [], [], set()
    for n,b in blocks.items():
        loc = 'design.blocks.'+n
        need(re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,62}',n),loc,'Use a short block name starting with a letter.')
        need(isinstance(b,dict) and all(isinstance(v,str) for v in b.values()),loc,'Write block parameters as strings.')
        k = kinds[n] = b.get('type')
        if k=='Inport':
            need(set(b)<={'type','SampleTime'},loc,'Keep only type and SampleTime on this Inport.')
            clocks.add(clock(b.get('SampleTime','1'),loc+'.SampleTime'))
            w = 1 if n in data else sum(key.startswith(n+'[') for key in data)
            need(1<=w<=8,'inputs.'+n,'Use one to eight sample channels with consecutive lane indices starting at 1.')
            keys[n] = names(n,w)
        elif k=='Outport':
            need(set(b)=={'type'},loc,'Use an Outport with only its type specified.')
            roots.append(n)
        elif k==BQ:
            filters.append(n)
        else:
            need(k in SIMPLE,loc,'Feed the Biquad from a typed Inport, optionally through a conversion or gain.')
    need(1<=len(filters)<=2 and len(roots)==1 and len(keys)==len(filters),'design',
         'Use one Inport per Biquad branch and a single root Outport.')
    need(len(clocks)==1,'design','Set every source to the same sample period, for example 0.001.')
    need(len({len(a) for a in keys.values()})==1,'inputs','Give both branches the same number of channels.')
    for edge in spec['lines']:
        need(isinstance(edge,dict) and set(edge)<={'src','dst','sport','dport'},'design.lines','Use direct port-to-port lines.')
        src,dst = edge.get('src'),edge.get('dst')
        i,j = edge.get('sport',1),edge.get('dport',1)
        need(isinstance(src,str) and isinstance(dst,str) and src in blocks and dst in blocks and
             type(i) is int and i==1 and type(j) is int and 1<=j<=2 and j not in wires[dst],
             'design.lines','Connect one source port 1 to each distinct input port.')
        wires[dst][j] = src
    need({s for ports in wires.values() for s in ports.values()}==set(blocks)-set(roots)
         and len(spec['lines'])==len(blocks)-1,'design.lines','Connect each non-root block to one downstream input.')
    try:
        order = list(TopologicalSorter({n:list(src.values()) for n,src in wires.items()}).static_order())
    except CycleError:
        need(False,'design.lines','Remove external feedback and keep state inside the SOS blocks.')
    class Inputs:
        inports = [x for group in keys.values() for x in group]
        multirate = False
    types,words,count = read(q,Inputs)
    ticks = q.get('nsteps',count)
    need(type(ticks) is int and 1<=ticks<=min(count,G.MAX_STEPS),'nsteps','Use a positive nsteps within the shortest supplied row.')
    p, signals, ports = Plan(), {}, {}
    stop = None
    for n in order:
        k,b,links = kinds[n],blocks[n],wires[n]
        loc = 'design.blocks.'+n
        need(sorted(links)==list(range(1,len(links)+1)),loc,'Start the input port numbering at 1.')
        inputs = [links[i+1] for i in range(len(links))]
        parents = [kinds[name] for name in inputs]
        if k=='Inport':
            need(not inputs,loc,'Disconnect incoming lines to the Inport.')
            t = types[keys[n][0]]
            need(isinstance(t,tuple) and 8<=t[1]<=32 and 0<=t[2]<t[1] and all(types[x]==t for x in keys[n]),
                 'inputs.'+n,'Use one 8 to 32 bit binary grid on all channels, for example fixdt(1,16,13).')
            lane_ids = [p.source(t,words[x]) for x in keys[n]]
        elif k=='Outport':
            need(len(parents)==1 and parents[0] in (BQ,'Saturation','Sum'),loc,'Connect the filter or mix to Outport 1.')
            lane_ids = signals[inputs[0]]
        else:
            if k=='Sum':
                need(parents==[BQ,BQ],loc,'Connect two independent Biquad outputs to the Sum.')
            elif k=='Saturation':
                need(parents in ([BQ],['Sum']),loc,'Place Saturation immediately before the root.')
            elif k==BQ:
                need(parents in (['Inport'],['Gain'],['DataTypeConversion']),loc,'Feed this filter from an Inport, conversion or gain.')
            else:
                need(parents==['Inport'] or k=='Gain' and parents==['DataTypeConversion'],loc,'Feed this block directly from an Inport.')
            op = cascade(b,loc) if k==BQ else surrounding(b,loc)
            if k==BQ and not p.otype[signals[inputs[0]][0]][0]:
                need(len(filters)==1,loc,'Insert signed Data Type Conversion before the unsigned branch.')
                stop = NativeStop(n,DSP_UNSIGNED)
                stop.more['next_step'] = 'Insert a signed Data Type Conversion before the Biquad.'
            lane_ids = [op(p,*xs) for xs in zip(*(signals[s] for s in inputs),strict=True)]
        signals[n] = lane_ids
        ports.update(zip(names(n,len(lane_ids)),lane_ids,strict=True))
    want = q.get('outputs','outports')
    select = list(ports) if want=='all' else names(roots[0],len(signals[roots[0]])) if want=='outports' else want
    need(isinstance(select,list) and select and all(isinstance(k,str) and k in ports for k in select),
         'outputs','Set outputs to all to record every lane.')
    if stop:
        raise stop
    if ticks*len(p.slots)>limit:
        raise G.GraphError('LIMIT_EXCEEDED','nsteps','Reduce nsteps to fit the expanded Biquad plan.')
    record = list(dict.fromkeys(ports[k] for k in select))
    used,logs = p.execute(engine,ticks,record)
    grids = {key:p.otype[x] for key,x in ports.items()}
    compiled = {key:G._tstr(t) for key,t in grids.items()}
    outputs = {key:dict(type=compiled[key],s=grids[key][0],wl=grids[key][1],fl=grids[key][2],
                        ints=logs[ports[key]]) for key in select}
    eligible = ticks>=2 and all(len(n)<=40 and 'tap_'+n not in blocks for n in blocks)
    export = (dict(possible=True,next_step='Use fxexport in script mode with a new name and directory.')
              if eligible else dict(possible=False,code='UNSUPPORTED',where='design',
                                    message='Use two or more samples and short names distinct from tap names.'))
    return dict(status='ok',outputs=outputs,compiled_types=compiled,compiled_port_types={},
                hw={'ProdHWDeviceType':HOST},hw_default=not q.get('hw'),
                metrics=dict(engine=used,nsteps=ticks,nblocks=len(blocks)),export=export)


def route(q,read,limit,writer):
    if writer is None:
        return run(q,read,limit)
    need(q.get('mode','auto') in ('auto','script'),'mode','Use script mode for an explicit Biquad graph.')
    import fxregion_api as graph
    import fxexplicit_script
    clean = {k:v for k,v in q.items() if k not in ('mode','out','name')}
    result = run(dict(clean,outputs='all',engine='python'),graph._inputs,graph.MAX_WORK)
    need(result['export']['possible'],'design',result['export'].get('message','Use script mode.'))
    return writer(lambda request: fxexplicit_script.package(request,result))

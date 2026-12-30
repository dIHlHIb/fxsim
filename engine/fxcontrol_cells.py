"""Recorded conditional-state cells, after all earlier routes.

Validate the entire graph before testing the control mechanism. State and
boundary semantics require joint support. Independent data axes each need
their own support in the clean traces. No admission from request IDs.
"""
from fxcontrol_evidence import axes, mechanism, excluded, supported
import fxclock
import fxperiods
import math
import re
from types import SimpleNamespace
import fxgraph_lib as G
import fxfloat as F
from fxstate_defaults import METHODS, FE, BE, TR, SAMPLE, LIB, SAME
from fxstate import names
from fxcontrolled import HOST
from fxhdl import COUNTER_DEFAULTS

SYNC = 'UnitDelayEnabledResettableSynchronous'
FLOAT = ('single', 'double')
CONTROLS = ('EnablePort', 'TriggerPort', 'ResetPort')
EDGES = ('rising', 'falling', 'either')
MODES = EDGES + ('level', 'level hold')
FIR, DF, DTI = 'DiscreteFir', 'DiscreteFilter', 'DiscreteIntegrator'
FIELDS = {
    'Inport': 'SampleTime', 'Outport': '', 'ResetPort': 'ResetTriggerType',
    'EnablePort': 'StatesWhenEnabling', 'TriggerPort': 'TriggerType',
    'EnabledOutport': 'InitialOutput OutputWhenDisabled',
    'UnitDelay': 'InitialCondition', SYNC: 'InitialCondition',
    'Memory': 'InitialCondition InheritSampleTime',
    'Delay': 'InitialCondition DelayLength ShowEnablePort ExternalReset',
    'Switch': 'Criteria Threshold OutDataTypeStr',
    'Sum': 'Inputs OutDataTypeStr AccumDataTypeStr RndMeth SaturateOnIntegerOverflow',
    'HDLCounter': ' '.join(COUNTER_DEFAULTS),
    FIR: 'FilterStructure Coefficients InitialStates StateDataTypeStr ShowEnablePort ExternalReset CoefDataTypeStr '
         'ProductDataTypeStr AccumDataTypeStr OutDataTypeStr InputProcessing RndMeth SaturateOnIntegerOverflow',
    DF: 'FilterStructure Numerator Denominator InitialStates ExternalReset StateDataTypeStr '
        'NumCoefDataTypeStr DenCoefDataTypeStr NumProductDataTypeStr DenProductDataTypeStr '
        'NumAccumDataTypeStr DenAccumDataTypeStr OutDataTypeStr InputProcessing RndMeth SaturateOnIntegerOverflow',
    DTI: 'InitialCondition InitialConditionSource InitialConditionSetting IntegratorMethod '
         'ExternalReset gainval OutDataTypeStr',
}


class Outside(Exception):
    pass


def need(test):
    if not test:
        raise Outside


def number(txt):
    need(isinstance(txt, str) and len(txt) <= 40 and
         re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,2})?', txt))
    x = float(txt)
    need(math.isfinite(x))
    return x


def read(v):
    need(isinstance(v, dict))
    if v.get('type') in FLOAT:
        t = v['type']
        need(v.keys() == {'type','vals'} and isinstance(v['vals'], list))
        data = []
        for x in v['vals']:
            need(type(x) in (float,int) and abs(x) < 1e12)
            data.append(F.to_single(float(x)) if t == 'single' else float(x))
        return t, data
    xs = v.get('ints')
    need(isinstance(xs,list) and all(type(i) is int for i in xs))
    if v.get('type') == 'boolean':
        need(v.keys() == {'type','ints'} and all(i in (0,1) for i in xs))
        return 'boolean', xs
    need(v.keys() == {'s','wl','fl','ints'})
    t = s,w,f = v['s'],v['wl'],v['fl']
    need(all(type(i) is int for i in t) and s in (0,1) and w in (4,8,10,12,16,24,32) and 0 <= f < w-s)
    need(all(-(s << (w-s)) <= i < 1 << (w-s) for i in xs))
    return t,xs


def label(t):
    return t if isinstance(t,str) else 'fixdt(%d,%d,%d)' % t


def match(text,t):
    return text == label(t) or (isinstance(t,tuple) and not t[2] and t[1] in (8,16,32)
                                and text == ('int' if t[0] else 'uint')+str(t[1]))


def quant(t,x):
    if t in FLOAT:
        v = F.to_single(x) if t=='single' else float(x)
        need(math.isfinite(v))
        return v
    s,w,f = t
    return (math.floor(x) + (s << (w-s))) % (1 << w) - (s << (w-s))


def parameter(t,txt):
    v = number(txt)
    if t in FLOAT:
        need(abs(v) < 1e9)
        return quant(t,v)
    a = v * 2**t[2]
    need(a == quant(t,a))
    return int(a)


def compile_plan(q,limit):
    need(isinstance(q,dict) and set(q) <= {'design','inputs','engine','hw','nsteps','detail','stop_time','outputs','diagnostics','cost'}
         and q.get('engine','auto') in ('auto','python')
         and q.get('detail','full') in ('full','summary')
         and q.get('outputs','outports')=='outports'
         and q.get('diagnostics',False) is False and q.get('cost',False) is False)
    hw=q.get('hw',{})
    need(isinstance(hw,dict) and hw.keys()<={'ProdHWDeviceType','FixedStep'}
         and hw.get('ProdHWDeviceType',HOST)==HOST)
    d,inputs = q.get('design'),q.get('inputs')
    need(isinstance(d,dict) and d.keys()=={'blocks','lines'} and isinstance(inputs,dict))
    b,lines = d['blocks'],d['lines']
    need(isinstance(b,dict) and isinstance(lines,list) and 3<=len(b)<=16 and len(lines)<=18)
    groups,src = {},{}
    for n,v in b.items():
        need(isinstance(n,str) and re.fullmatch(r'[A-Za-z]\w{0,52}(/[A-Za-z]\w{0,52}){0,2}',n,re.ASCII))
        need(isinstance(v,dict) and all(isinstance(x,str) and len(x)<180 for x in v.values()))
        k = v.get('type')
        need(k in FIELDS and set(v) <= {'type',*FIELDS[k].split()})
        groups.setdefault(k,[]).append(n)
    for l in lines:
        need(isinstance(l,dict) and set(l)<={'src','dst','sport','dport'})
        s,a,i = l.get('src'),l.get('dst'),l.get('dport',1)
        need(isinstance(s,str) and isinstance(a,str) and s in b and a in b and
             type(i) is int and 1<=i<=4 and (a,i) not in src and
             type(l.get('sport',1)) is int and l.get('sport',1)==1)
        src[a,i]=s

    unused=set(b)
    def take(n):
        need(n in unused)
        unused.remove(n)
        return b[n]
    def source(n,i=1):
        need((n,i) in src)
        return src.pop((n,i))

    p=SimpleNamespace(levels=[], roles={}, compiled={}, enable=None,reset=None,
                      mode='none',invalid=[],add=None,tap=False,external=False,ic='0',length=1)
    ys=groups.get('Outport',[])
    need(len(ys)==1 and '/' not in ys[0])
    p.default_hw='ProdHWDeviceType' not in hw
    p.ports={}
    p.filter_stop=None
    p.boundaries=[]
    p.count=len(b)
    p.y=ys[0]
    take(p.y)
    end=source(p.y)
    times=set()
    if 'FixedStep' in hw:
        times.add(fxclock.number(hw['FixedStep']))
    lengths=set()
    consumed=set()
    def port(n,role,scalar=True):
        v=take(n)
        need(v['type']=='Inport' and '/' not in n and 'SampleTime' in v)
        clock=fxclock.number(v['SampleTime'])
        if clock!=-1:
            times.add(clock)
        count=1 if n in inputs else sum(key.startswith(n+'[') for key in inputs)
        need(1<=count<=4 and (not scalar or count==1))
        ty=None
        rows=[]
        for key in names(n,count):
            t,xs=read(inputs.get(key))
            consumed.add(key)
            need(ty is None or ty==t)
            lengths.add(len(xs))
            p.compiled[key]=label(t)
            ty=t
            rows.append(xs)
        p.roles[role]=rows
        p.ports[role]=(n,ty)
        if scalar and ty==(0,4,0) and getattr(p,'kind','')==SYNC:
            p.invalid.append((n, 'Enable' if role=='e' else 'Reset'))
        elif scalar:
            need(ty in (*FLOAT,'boolean') or (ty[2]==0 and ty[1] in (8,16,32)))
        return ty
    scope=''
    gates=sorted((n for k in CONTROLS for n in groups.get(k,[])),key=lambda x:x.count('/'))
    need(len(gates)<=2)
    for j,g in enumerate(gates):
        v=take(g)
        k=v['type']
        parent=g.rpartition('/')[0]
        need(parent and parent+'/'!=scope and parent.rpartition('/')[0]==scope.rstrip('/')
             and parent not in b and (not j or p.levels[0][0]=='EnablePort' and k!='EnablePort'))
        scope=parent+'/'
        gt=port(source(g),'g'+str(j))
        p.compiled[g]=label(gt)
        setting='held'
        clear=False
        start='0'
        if k=='EnablePort':
            setting=v.get('StatesWhenEnabling','held')
            need(setting in ('reset','held'))
        elif k=='ResetPort':
            setting=v.get('ResetTriggerType','rising')
            need(setting in MODES)
        else:
            setting=v.get('TriggerType','rising')
            need(setting in EDGES)
        if k!='ResetPort' and b[end]['type']=='EnabledOutport' and end.rpartition('/')[0]==parent:
            p.boundaries.append(j)
            a=take(end)
            need(a.get('OutputWhenDisabled','held') in ('held','reset') and 'InitialOutput' in a)
            clear=a.get('OutputWhenDisabled')=='reset'
            need(k!='TriggerPort' or not clear)
            start=a['InitialOutput']
            end=source(end)
        else:
            need(k!='EnablePort')
        p.levels.append((k,setting,clear,start,gt))

    def inner(n):
        need(n.rpartition('/')[0]==scope.rstrip('/'))
        return take(n)

    if b[end]['type']=='Inport':
        need(gates and p.levels[-1][0]=='TriggerPort')
        p.kind='Sample'
        data=end
    else:
        if b[end]['type']=='Sum':
            p.tap=True
            p.observed=end
            end=source(end,2)
        state=end
        spec=inner(state)
        p.kind=k=spec['type']
        data=source(state)
        p.ic=spec.get('InitialCondition',spec.get('InitialStates','0'))
        p.mode=spec.get('ExternalReset','none').lower()
        allowed=EDGES+('level','sampled level') if k==DTI else EDGES if k in (FIR,DF) else MODES
        need(p.mode=='none' or p.mode in allowed)
        need('ExternalReset' not in spec or spec['ExternalReset']==(p.mode if k==DTI else p.mode.capitalize()))
        need(spec.get('ShowEnablePort','off') in ('on','off'))
        if k=='Switch':
            need(not gates and spec.get('Criteria')=='u2 > Threshold' and spec.get('Threshold')=='0')
            p.enable=port(source(state,2),'e')
            n=source(state,3)
            u=inner(n)
            need(u['type']=='UnitDelay' and source(n)==state)
            p.ic=u.get('InitialCondition','0')
        elif k=='HDLCounter':
            need(not gates and spec.keys()=={'type',*COUNTER_DEFAULTS})
            need(spec['CountType']=='Free running' and spec['CountDataType']=='Unsigned'
                 and spec['CountFromType']=='Initial value' and spec['CountFrom']==spec['CountInit']
                 and spec['CountWordLen'] in ('10','12','16') and spec['CountFracLen']=='0'
                 and spec['CountHitOutputPort']==spec['CountDirPort']=='off'
                 and spec['CountResetPort']==spec['CountEnbPort']==spec['CountLoadPort']=='on')
            times.add(fxclock.number(spec['CountSampTime']))
            need(all(re.fullmatch('[0-9]{1,5}',spec[k]) for k in ('CountInit','CountStep','CountMax')))
            need(port(data,'r')==port(source(state,2),'load')==port(source(state,4),'e')=='boolean')
            data=source(state,3)
            p.ic=spec['CountInit']
            p.step=number(spec['CountStep'])
            need(p.step in (1,2,3,5) and number(spec['CountMax'])==2**int(spec['CountWordLen'])-1)
        else:
            need(k in ('Memory','Delay','UnitDelay',FIR,DF,DTI,SYNC))
            pos=2
            if k==SYNC or spec.get('ShowEnablePort')=='on':
                p.enable=port(source(state,pos),'e')
                pos+=1
            if k==SYNC or p.mode!='none':
                p.reset=port(source(state,pos),'r')
                pos+=1
            if k==SYNC:
                need(not gates and p.enable not in FLOAT and p.reset not in FLOAT)
            if k=='Delay':
                need(spec.get('DelayLength','2') in tuple('123456'))
                p.length=int(spec.get('DelayLength','2'))
            if k=='Memory':
                need(spec.get('InheritSampleTime')=='on')
            if k==DTI:
                need(spec.get('InitialConditionSource','internal') in ('internal','external'))
                p.external=spec.get('InitialConditionSource')=='external'
                if p.external:
                    need('InitialCondition' not in spec)
                    ic_type=port(source(state,pos),'ic',False)
                p.method=spec.get('IntegratorMethod',FE)
                need(p.method in METHODS and spec.get('InitialConditionSetting') in ('Auto','Output'))
                p.publish=spec['InitialConditionSetting']=='Output'
            if b[data]['type']=='Sum':
                need(k=='UnitDelay')
                p.add=inner(data)
                need(p.add.get('Inputs','++')=='++' and p.add.get('SaturateOnIntegerOverflow','off')=='off'
                     and p.add.get('RndMeth','Floor')=='Floor')
                need(data==p.observed if p.tap else source(data,2)==state)
                data=source(data)
            else:
                need(not p.tap)
    t=p.t=port(data,'x',False)
    need(t!='boolean' and (t in FLOAT or t[1]>=8) and not unused and not src
         and len(p.invalid)<=1 and inputs.keys()==consumed)
    need(len(times)==len(lengths)==1)
    p.period=times.pop()
    need(fxclock.ordinary(p.period) or p.period==1)
    n=lengths.pop()
    p.w=len(p.roles['x'])
    p.n=fxperiods.horizon(q,n,p.period)
    need(type(p.n) is int and 1<=p.n<=n<=G.MAX_STEPS and p.n*p.w*len(b)<=limit)
    # Each extension has its own wiring boundary. Do not silently compose
    # independently tested controls into a larger state machine.
    levels=tuple(x[0] for x in p.levels)
    if len(levels)==2:
        need(p.kind=='UnitDelay' and not p.add)
    if p.kind in (DF,FIR,'Delay',DTI):
        need(levels in ((),('EnablePort',)))
        if levels:
            need(p.enable is None and (p.reset is None or p.kind in ('Delay',DTI)) and not p.external)
    if p.kind=='Memory':
        need(levels in (('EnablePort',),('ResetPort',)))
    if p.kind=='HDLCounter':
        need(t==(0,int(spec['CountWordLen']),0) and p.w==1)
    elif p.kind=='Switch':
        need(match(spec.get('OutDataTypeStr'),t))
    elif p.kind==DTI:
        need(t in FLOAT and match(spec.get('OutDataTypeStr',t),t))
        need(not p.external or (ic_type==t and len(p.roles['ic'])==p.w))
        gain=number(spec.get('gainval','1'))
        need(0<gain<=100)
        p.weight=quant(t,gain*(p.period/(2 if p.method==TR else 1)))
    elif p.kind in (FIR,DF):
        need(spec.get('InputProcessing')==SAMPLE and spec.get('RndMeth')=='Floor'
             and spec.get('SaturateOnIntegerOverflow')=='off')
        if t in FLOAT:
            # Use the library profile when the caller omits the type fields.
            # Never reinterpret an explicitly invalid setting as inheritance.
            for key,value in spec.items():
                if key.endswith('DataTypeStr'):
                    need(value==LIB[p.kind][key] or (key=='StateDataTypeStr' and value==SAME))
        else:
            if p.kind==FIR:
                need('StateDataTypeStr' not in spec)
        def row(key):
            a=spec.get(key,'')
            need(a.startswith('[') and a.endswith(']'))
            values=[number(v) for v in a[1:-1].split()]
            need(all(abs(x)<=1 and x*16==int(x*16) for x in values))
            return [quant(t,x) if t in FLOAT else x for x in values]
        if p.kind==FIR:
            need(spec.get('FilterStructure')=='Direct form')
            p.num=row('Coefficients')
            need(2<=len(p.num)<=4)
            pin=('Product','Accum')
            coefs=('Coef',)
            p.length=len(p.num)-1
        else:
            need(spec.get('FilterStructure')=='Direct form II')
            p.num=row('Numerator')
            den=row('Denominator')
            need(len(p.num)==len(den)==2 and den[0]==1)
            p.a=den[1]
            pin=('State','NumProduct','DenProduct','NumAccum','DenAccum')
            coefs=('NumCoef','DenCoef')
        if t not in FLOAT:
            for key in coefs:
                need(spec.get(key+'DataTypeStr')=='fixdt(1,16,12)')
            pins = [spec.get(key+'DataTypeStr') for key in (*pin, 'Out')]
            if t[0]:
                need(all(match(v,t) for v in pins))
            else:
                # Signed coefficients require signed FIR product, accumulator
                # and output. The input itself need not be signed. A recursive
                # filter rejects the unsigned input even with signed pins.
                signed = (1, t[1], t[2])
                need(all(match(v,t) or match(v,signed) for v in pins))
                if p.kind == DF:
                    p.filter_stop = (state, 'SimulinkBlock:Foundation:SignedOnlyPortDType',
                                     'DiscreteFilter requires a signed data input. Use signed input data.')
                elif any(match(v,t) for v in pins):
                    p.filter_stop = (state, 'Simulink:blocks:DiscreteFirAllDataTypeMustBeSigned',
                                     'Signed FIR coefficients require signed product, accumulator and output types.')
    if p.add:
        need(all(match(p.add.get(k),t) for k in ('AccumDataTypeStr','OutDataTypeStr')))
    need(gates or p.enable or p.reset or p.external or p.kind=='HDLCounter')
    p.initial=parameter(t,p.ic)
    p.starts=[parameter(t,z[3]) for z in p.levels]
    for n,v in b.items():
        if v['type']!='Inport' and n not in p.compiled:
            p.compiled.update({a:label(t) for a in names(n,p.w)})
    return p


def lane(p,index):
    t=p.t
    def Q(x):
        return quant(t,x)
    xs={k:cols[index if len(cols)>1 else 0] for k,cols in p.roles.items()}
    # Detector 0 belongs to the outer scope, 1 to the inner scope and
    # 2 to the block. Inactive parents suspend all their descendants.
    last=[(0,0,False)]*3
    def edge(at,c,mode,trigger=False):
        b,a,seen=last[at]
        last[at]=a,c,True
        if trigger and not seen:
            return False
        if mode=='sampled level':
            return c!=0
        if p.kind==DTI and at==2 and mode in EDGES:
            return (mode!='falling' and a<=0<c) or (mode!='rising' and a>0>=c)
        return G.fc.delay_reset(mode.capitalize(),c,a,b)
    running=False
    initialized=False
    visible=p.starts.copy()
    held=Q(0.)  # last executed child output, independent of the boundary
    bank=[p.initial]*p.length
    for i,x in enumerate(xs['x'][:p.n]):
        skip=None
        load=False
        for j,(k,mode,clear,_,_) in enumerate(p.levels):
            c=xs['g'+str(j)][i]
            if k=='EnablePort':
                if c<=0:
                    if clear:
                        visible[j]=p.starts[j]
                    skip=j
                    break
                if not running and mode=='reset':
                    load=True
                    last[1]=(0,0,False)
                    if len(visible)>1:
                        visible[1]=p.starts[1]
            elif k=='ResetPort':
                load=edge(j,c,mode) or load
            elif not edge(j,c,mode,True):
                skip=j
                break
        if skip is not None:
            if load:
                bank=[p.initial]*p.length
                initialized=False
            y=visible[skip]
            visible[:skip]=[y]*skip
            running=skip!=0
            yield y
            continue
        e='e' not in xs or xs['e'][i]>0
        r=xs['r'][i] if 'r' in xs else 0
        if p.mode!='none':
            load=edge(2,r,p.mode) or load
        if p.kind=='HDLCounter':
            y=bank[0]
            bank=[p.initial if r else x if xs['load'][i] else Q(y+p.step) if e else y]
        elif p.kind==SYNC:
            y=bank[0]
            bank=[p.initial if r else x if e else y]
        elif p.kind=='Switch':
            y=x if e else bank[0]
            bank=[y]
        elif not e:
            y=held
        else:
            if load or not initialized:
                bank=[xs['ic'][i] if p.external else p.initial]*p.length
            s=bank[0]
            if p.kind=='Sample':
                y=x
            elif p.kind==DTI:
                inc=Q(p.weight*x)
                if p.publish and not running and initialized and not load and p.method!=FE:
                    y=held
                elif p.method==FE or p.publish and (load or not initialized):
                    y=s
                else:
                    y=Q(s+inc)
                bank=[y if p.method==BE else Q(y+inc)]
            elif p.kind in (FIR,DF):
                u=x if p.kind==FIR else Q(x-Q(p.a*s))
                y=Q(u*p.num[0])
                for c,z in zip(p.num[1:],bank,strict=True):
                    y=Q(y+Q(c*z))
                bank=[u]+bank[:-1]
            else:
                u=Q(x+s) if p.add else x
                y=u if p.tap else s
                bank=bank[1:]+[u]
        held=y
        running=initialized=True
        visible=[y]*len(p.levels)
        yield y


def evaluate(p):
    out={}
    for i,n in enumerate(names(p.y,p.w)):
        row=list(lane(p,i))
        if p.t in FLOAT:
            out[n]=dict(type=p.t,vals=row,hex=[F.bits(x,p.t) for x in row])
        else:
            s,w,f=p.t
            out[n]=dict(type=label(p.t),s=s,wl=w,fl=f,ints=row)
    stamps=fxclock.stamps(p.period,p.n)
    for row in out.values():
        row['t']=stamps
    return dict(status='ok',outputs=out,compiled_types=p.compiled,compiled_port_types={},
                hw={'ProdHWDeviceType':HOST},hw_default=p.default_hw,parameter_quantization={},
                metrics=dict(engine='python',nblocks=p.count,nsteps=p.n))


def recorded(q,limit):
    """Apply the mechanism and axis tests only after the earlier routes decline."""
    from fxcontrol_counts import TRACES, STOPS, AXES
    try:
        plan = compile_plan(q,limit)
        if excluded(plan):
            return None
        if plan.filter_stop:
            return plan
        key = mechanism(plan)
        if plan.invalid:
            # The only fixed control tested here is the four-bit diagnostic.
            # Never turn a stop into a trace or extrapolate its data grid.
            if (STOPS.get(key, 0) >= 3 and plan.t == (1,16,5) and plan.w == 1
                    and all(t in ((0,4,0), (0,8,0), (1,8,0), (1,16,0))
                            for k, (_, t) in plan.ports.items() if k in ('e','r'))):
                return plan
        elif TRACES.get(key, 0) >= 3:
            values = set(axes(plan))
            if all(AXES.get(k, 0) >= 3 for k in values) and supported(key, values):
                return plan
    except (Outside, G.GraphError, ArithmeticError, ValueError, TypeError, AttributeError, LookupError):
        return None


def script(q,p,answer,pack):
    if p.kind!='HDLCounter':
        if p.n < 2 or any(len(n.split('/')[-1]) > 50 for n in q['design']['blocks']):
            return None
        return (q,p,answer) if pack else True
    from fxlanes import Port, BOOL
    from fxperiod_export import describe
    d=q['design']
    wires={name:{} for name in d['blocks']}
    for line in d['lines']:
        wires[line['dst']][line.get('dport',1)]=line['src'],1
    ports={(n,1):Port(BOOL if t=='boolean' else t,[p.roles[k][0][:p.n]])
           for k,(n,t) in p.ports.items()}
    ports[p.y,1]=Port(p.t,[answer['outputs'][p.y]['ints']])
    return describe(d['blocks'],wires,ports,p.period,p.n,q.get('stop_time'),pack)


def route(q,limit,writer):
    if writer:
        if not isinstance(q,dict) or q.get('mode','auto') not in ('auto','script'):
            return
        from fxregion_api import MAX_WORK
        limit=MAX_WORK
        q={k:v for k,v in q.items() if k not in ('name','mode','out')}
    p=recorded(q,limit)
    if p is None:
        return
    if p.filter_stop:
        state, native, reason = p.filter_stop
        ids = ([native] if p.kind == FIR else
               ['MATLAB:MException:MultipleErrors', native, 'Simulink:DataType:PropForwardDataTypeError'])
        err = G.GraphError('PORT_TYPE_INVALID', 'design.blocks.'+state, f'{reason} ({native})')
        err.more = dict(native_ids=ids, next_step=reason, phase='STOP')
        raise err
    if p.invalid:
        n,role=p.invalid[0]
        ids = ['MATLAB:MException:MultipleErrors', 'Simulink:DataType:Invalid'+role+'InputDataType',
               'Simulink:DataType:PropForwardDataTypeError']
        error = G.GraphError('PORT_TYPE_INVALID', 'inputs.'+n, 'Invalid '+role+' control fixdt(0,4,0)')
        error.more = dict(native_ids=ids, phase='STOP', next_step='Use a Boolean or an unscaled int8 control.')
        raise error
    try:
        answer=evaluate(p)
    except (Outside, ArithmeticError, ValueError):
        return
    payload=script(q,p,answer,writer is not None)
    if writer:
        if payload is not None:
            if p.kind!='HDLCounter':
                from fxcontrol_export import package
                return writer(lambda req: package(req,*payload))
            from fxperiod_export import package
            return writer(lambda req: package(req,payload,controlled=True))
        return
    answer['export']=(dict(possible=True,next_step='Run fxexport with a valid name and a new out for a checked script')
                      if payload else dict(possible=False,code='UNSUPPORTED',where='design',
                                           message='Use two or more samples and block names of at most 50 characters.'))
    return answer

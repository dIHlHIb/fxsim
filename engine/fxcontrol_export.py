"""Checked library export for the validated single-rate control graph."""
import hashlib
from pathlib import Path
import re
import struct
from matlab_text import quoted

import fxclock
from fxcontrol_cells import FLOAT, SYNC, G, label, names
from fxstate_defaults import LIB, STATE, ARITH, SAMPLE

LIBRARY={
    'Delay':'simulink/Discrete/Delay','UnitDelay':'simulink/Discrete/Unit Delay',
    'Memory':'simulink/Discrete/Memory','Sum':'simulink/Math Operations/Sum',
    'DiscreteFir':'simulink/Discrete/Discrete FIR Filter','DiscreteFilter':'simulink/Discrete/Discrete Filter',
    'DiscreteIntegrator':'simulink/Discrete/Discrete-Time Integrator','Switch':'simulink/Signal Routing/Switch',
    'HDLCounter':'hdlsllib/Sources/HDL Counter',SYNC:'hdlsllib/Discrete/Unit Delay Enabled Resettable\nSynchronous',
    'Inport':'simulink/Sources/In1','Outport':'simulink/Sinks/Out1',
    'Source':'simulink/Sources/From Workspace','Tap':'simulink/Sinks/To Workspace',
    'enabled':'simulink/Ports & Subsystems/Enabled Subsystem',
    'trigger':'simulink/Ports & Subsystems/Triggered Subsystem',
    'reset':'simulink/Ports & Subsystems/Resettable Subsystem'}
GATE={'enabled':'Enable','trigger':'Trigger','reset':'Reset'}


def quote(s):
    if isinstance(s,(int,float)):return str(s)
    if isinstance(s,list):return '{'+','.join(quote(e) for e in s)+'}'
    if s == LIBRARY[SYNC]:return "sprintf('"+s.replace('\n','\\n')+"')"
    return quoted(s)


def args(params):
    return [v for pair in params.items() for v in pair]


def matrix(xs):
    return '{'+', ...\n    '.join(quote(x) for x in xs)+'}'


def dialog(b):
    k=b['type']
    defaults={'UnitDelay':dict(InitialCondition='0',InputProcessing=SAMPLE,SampleTime='-1',
                                CodeGenStateStorageTypeQualifier='',**STATE),
              'Memory':dict(InitialCondition='0',InheritSampleTime='on',LinearizeMemory='off',
                            LinearizeAsDelay='off',**STATE),
              'Sum':dict(Inputs='++',IconShape='rectangular',InputSameDT='off',CollapseMode='All dimensions',
                         CollapseDim='1',SampleTime='-1',**ARITH),
              'Switch':dict(InputSameDT='off',ZeroCross='off',AllowDiffInputSizes='off',SampleTime='-1',**ARITH),
              'EnablePort':dict(ShowOutputPort='off',ZeroCross='off',SampleTime='-1',OutMin='[]',OutMax='[]'),
              'TriggerPort':dict(StatesWhenEnabling='held',ShowOutputPort='off',OutputDataType='auto',
                                 SampleTime='-1',ZeroCross='off'),
              'ResetPort':dict(ShowOutputPort='off',SampleTime='-1',ZeroCross='off'),
              SYNC:dict(InitialCondition='0',SampleTime='-1'),'HDLCounter':{}}
    p=dict(LIB[k] if k in LIB else defaults[k])
    p.update({a:z for a,z in b.items() if a!='type'})
    return p

def ioport(n,w,t,inside,output,gate=None):
    a=dict(Port=str(n),PortDimensions=str(w) if inside else '-1',SampleTime='-1',
           OutDataTypeStr=label(t) if inside and not output else 'Inherit: auto',SignalType='real',
           OutMin='[]',OutMax='[]',LockScale='off',Unit='inherit',VarSizeSig='No',IconDisplay='Port number')
    if output:
        a.update(EnsureOutportIsVirtual='off',MustResolveToSignalObject='off',SignalName='',StorageClass='Auto')
        if gate and gate['k']!='reset':
            a.update(OutputWhenDisabled='reset' if gate['clear'] else 'held',InitialOutput=gate['start'])
    else:
        a.update(Interpolate='off',LatchByDelayingOutsideSignal='off',LatchInputForFeedbackSignals='off')
    return a

def stream(name,t,rows):
    values = (x for sample in zip(*rows,strict=True) for x in sample)
    if t in FLOAT:
        fmt = '>f' if t == 'single' else '>d'
        words = ''.join(struct.pack(fmt,x).hex() for x in values)
    else:
        words = ' '.join(str(x) for x in values)
    grid = list(t) if isinstance(t,tuple) else [0,0,0]
    return [name,label(t),len(rows),grid,[words[i:i+192] for i in range(0,len(words),192)]]


def render(q,p):
    """Route each input separately through every crossed library boundary."""
    nodes,wires,feeds = [],[],[]
    b=q['design']['blocks']
    reserved={n.split('/')[0] for n in b}

    def put(name,kind,fields,template=''):
        nodes.append([name,LIBRARY[kind] if kind else '',template,args(fields)])

    def link(scope,src,dst,port=1):
        wires.append([scope.rstrip('/'),src,dst,str(port)])

    aliases={}
    signals={}
    order=('x','g0','g1','e','r','ic')
    for role in order:
        if role not in p.ports:
            continue
        name,t=p.ports[role]
        rows=[row[:p.n] for row in p.roles[role]]
        signals[name]=(t,len(rows))
        aliases[name]=name
        z=stream(name,t,rows)
        if role not in ('x','ic') and isinstance(t,tuple):
            z[1]=('int' if t[0] else 'uint')+str(t[1])
        feeds.append(z)
        put(name,'Source',dict(VariableName='feed_'+name,SampleTime=str(p.period),
            OutDataTypeStr='Inherit: auto',Interpolate='off',
            OutputAfterFinalValue='Holding final value',ZeroCross='off'))
        tap='tap_'+name
        while tap in reserved:
            tap+='X'
        reserved.add(tap)
        put(tap,'Tap',dict(VariableName='log_'+name,SaveFormat='Timeseries',MaxDataPoints='inf',
                           Decimation='1',SampleTime='-1',FixptAsFi='on'))
        link('',name,tap)

    gate_names=sorted((n for n,v in b.items() if v['type'] in ('EnablePort','TriggerPort','ResetPort')),
                      key=lambda n:n.count('/'))
    paths=['']
    for j,name in enumerate(gate_names):
        scope=name.rpartition('/')[0]+'/'
        parent=paths[-1]
        paths.append(scope)
        leaf=scope[len(parent):-1]
        k,_,clear,start,_=p.levels[j]
        k={'EnablePort':'enabled','TriggerPort':'trigger','ResetPort':'reset'}[k]
        put(scope[:-1],k,dict(TreatAsAtomicUnit='on',MinAlgLoopOccurrences='off',
            RTWSystemCode='Auto',PermitHierarchicalResolution='All'),GATE[k])
        put(scope+'gate',None,dialog(b[name]))
        link(parent,aliases.pop(p.ports['g'+str(j)][0]),leaf,GATE[k])
        for idx,key in enumerate(aliases,1):
            t,w=signals[key]
            local='data'+str(idx)
            put(scope+local,None if idx==1 else 'Inport',ioport(idx,w,t,True,False))
            link(parent,aliases[key],leaf,idx)
            aliases[key]=local
        put(scope+'out',None,ioport(1,p.w,p.t,True,True,dict(k=k,clear=clear,start=start)))

    scope=paths[-1]
    used={n[0] for n in nodes}
    for name,spec in b.items():
        k=spec['type']
        if k in ('Inport','Outport','EnabledOutport','EnablePort','TriggerPort','ResetPort'):
            continue
        local=name.split('/')[-1]
        while scope+local in used:
            local+='X'
        used.add(scope+local)
        aliases[name]=local
        fields=dialog(spec)
        if k in ('DiscreteFir','DiscreteFilter') and p.t in FLOAT:
            fields['StateDataTypeStr']='Inherit: Same as input'
        for field in ('Numerator','Denominator','Coefficients'):
            if field in fields:
                fields[field]=' '.join(fields[field].split())
        put(scope+local,k,fields)
    put(p.y,'Outport',ioport(1,p.w,p.t,False,True))
    for line in q['design']['lines']:
        src,dst=line['src'],line['dst']
        if dst in gate_names:
            continue
        if b[dst]['type'] in ('Outport','EnabledOutport'):
            if b[src]['type']!='EnabledOutport':
                end=aliases[src]
        else:
            link(scope,aliases[src],aliases[dst],line.get('dport',1))
    for j in reversed(range(len(gate_names))):
        link(paths[j+1],end,'out')
        end=paths[j+1][len(paths[j]):-1]
    link('',end,p.y)
    return nodes,wires,feeds


def call(model,q,p,answer):
    nodes,wires,feeds=render(q,p)
    rows=[answer['outputs'][n]['vals' if p.t in FLOAT else 'ints'] for n in names(p.y,p.w)]
    expected=stream(p.y,p.t,rows)
    stop=fxclock.number(q['stop_time']) if 'stop_time' in q else (p.n-1)*p.period
    return ("fx95check("+quote(model)+","+quote(str(p.period))+","+quote(str(stop))+","+str(p.n)+", ...\n    "+
            ", ...\n    ".join(matrix(z) for z in (nodes,wires,feeds))+", ...\n    "+quote(expected)+");\n")


def package(req,q,p,answer):
    model=req.get('name')
    if not isinstance(model,str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_]{0,49}',model) or model in (
            'break case catch classdef continue else elseif end for function global if otherwise parfor '
            'persistent return spmd switch try while').split():
        raise G.GraphError('BAD_PARAM' if 'name' in req else 'MISSING_FIELD','name','Use a valid model name.')
    runtime=Path(__file__).with_name('fxconditional_check.m.in').read_bytes()
    data=call(model,q,p,answer).encode('ascii')+runtime
    return {'main.m':data},dict(model=model,format='script',script='main.m',outport=p.y,
        output_type=label(p.t),samples=p.n,lanes=p.w,files={'main.m':hashlib.sha256(data).hexdigest()})

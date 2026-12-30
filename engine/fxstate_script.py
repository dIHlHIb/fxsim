"""Standalone native replay of a validated floating stage and its source taps."""
from pathlib import Path
import re
import hashlib
import fxfloat as F
import fxgraph_lib as G
import fxstate
from matlab_text import quoted
from fxstate_defaults import BQ, ENABLE, RESET, SAMPLE, STATE, ARITH, DTI, RATE, PID, LIB

BASE = "built-in/"
MASK = "dsparch4/Biquad Filter"


def cell(a):
    if isinstance(a,int):
        return str(a)
    if isinstance(a,str):
        if len(a)>2048:
            return "["+" ...\n".join(cell(a[i:i+2048]) for i in range(0,len(a),2048))+"]"
        return quoted(a)
    return "{"+",".join(map(cell,a))+"}"


def linear(params):
    return [z for pair in params.items() for z in pair]


LIBRARY={DTI:'simulink/Discrete/Discrete-Time Integrator',RATE:'simulink/Discontinuities/Rate Limiter',
  ENABLE:'simulink/Ports & Subsystems/Enabled Subsystem',RESET:'simulink/Ports & Subsystems/Resettable Subsystem',
  PID:'simulink/Discrete/Discrete PID Controller'}


def time_graph(plan):
    k,w,t = plan.kind,plan.width,plan.inputs['x'].type
    q=plan.parameters
    p={key:q[key] for key in LIB[DTI]} if k in (ENABLE,RESET) else q
    blocks=[];wires=[]
    def add(name,path,values):blocks.append([name,path,linear(values)])
    if k in (ENABLE,RESET):
        add('b',LIBRARY[k],dict(TreatAsAtomicUnit='on',MinAlgLoopOccurrences='off',
                                   RTWSystemCode='Auto',PermitHierarchicalResolution='All'))
        common=dict(Port='1',PortDimensions=str(w),OutDataTypeStr=t,SignalType='real',SampleTime='-1',
                    OutMin='[]',OutMax='[]',LockScale='off',VarSizeSig='No',Unit='inherit',
                    OutputFunctionCall='off',UseBusObject='off',BusOutputAsStruct='off',
                    IconDisplay='Port number')
        add('b/In1','',dict(**common,Interpolate='off',LatchByDelayingOutsideSignal='off',
                                    LatchInputForFeedbackSignals='off'))
        if k==ENABLE:
            add('b/Enable','',dict(StatesWhenEnabling=q['StatesWhenEnabling'],
                ShowOutputPort='off',OutMin='[]',OutMax='[]',SampleTime='-1',ZeroCross='off'))
            wires.append(['','e','b','Enable'])
        else:
            add('b/Reset','',dict(ResetTriggerType=q['ResetTriggerType'],
                ShowOutputPort='off',SampleTime='-1',ZeroCross='off'))
            wires.append(['','r','b','Reset'])
        add('b/state',LIBRARY[DTI],p)
        add('b/Out1','',dict(**common,OutputWhenDisabled=q.get('OutputWhenDisabled','held'),
            InitialOutput=q.get('InitialOutput','[]'),EnsureOutportIsVirtual='off',
            MustResolveToSignalObject='off',SignalName='',StorageClass='Auto'))
        wires.extend([['b','In1','state','1'],['b','state','Out1','1'],['','x','b','1']])
    else:
        add('b',LIBRARY[k],p)
        for j,name in enumerate((n for n in ('x','r','ic') if n in plan.inputs),1):
            wires.append(['',name,'b',str(j)])
    return blocks,wires


def graph(plan):
    p,t,k = plan.parameters,plan.inputs['x'].type,plan.kind
    blocks=[]
    wires=[]
    def block(name,op,params):
        blocks.append([name,MASK if op==BQ else BASE+op,linear(params)])
    def wire(a,b,port=1,scope=''):
        wires.append([scope,a,b,str(port)])
    if k in (ENABLE,RESET):
        block('b','SubSystem',dict(TreatAsAtomicUnit='on',MinAlgLoopOccurrences='off',
                                   RTWSystemCode='Auto',PermitHierarchicalResolution='All'))
        common=dict(Port='1',PortDimensions=str(plan.width),OutDataTypeStr=t,SignalType='real',SampleTime='-1',
                    OutMin='[]',OutMax='[]',LockScale='off',VarSizeSig='No',Unit='inherit',
                    OutputFunctionCall='off',UseBusObject='off',BusOutputAsStruct='off',
                    IconDisplay='Port number')
        block('b/in','Inport',dict(**common,Interpolate='off',LatchByDelayingOutsideSignal='off',
                                    LatchInputForFeedbackSignals='off'))
        if k==ENABLE:
            block('b/control','EnablePort',dict(StatesWhenEnabling=p['StatesWhenEnabling'],
                   ShowOutputPort='off',OutMin='[]',OutMax='[]',SampleTime='-1',ZeroCross='off'))
            wire('e','b','Enable')
        else:
            block('b/control','ResetPort',dict(ResetTriggerType=p['ResetTriggerType'],
                  ShowOutputPort='off',SampleTime='-1',ZeroCross='off'))
            wire('r','b','Reset')
        block('b/state','UnitDelay',dict(InitialCondition=p['InitialCondition'],InputProcessing=SAMPLE,
              SampleTime='-1',CodeGenStateStorageTypeQualifier='',**STATE))
        if plan.feedback:
            block('b/add','Sum',dict(Inputs='++',IconShape='rectangular',InputSameDT='on',
                  CollapseMode='All dimensions',CollapseDim='1',SampleTime='-1',
                  OutDataTypeStr=t,AccumDataTypeStr=t,**ARITH))
            wire('in','add',1,'b')
            wire('state','add',2,'b')
            wire('add','state',1,'b')
        else: wire('in','state',1,'b')
        block('b/out','Outport',dict(**common,OutputWhenDisabled=p.get('OutputWhenDisabled','held'),
              InitialOutput=p.get('InitialOutput','[]'),EnsureOutportIsVirtual='off',
              MustResolveToSignalObject='off',SignalName='',StorageClass='Auto'))
        wire('state','out',1,'b')
        wire('x','b')
    else:
        block('b',k,p)
        # Physical order is part of the experiment, independent of dictionary order.
        for port,name in enumerate([x for x in ('x','e','r','ic') if x in plan.inputs],1):
            wire(name,'b',port)
    return blocks,wires



def render(model,plan,outs,request=None):
    def group(rows):
        return '{'+', ...\n     '.join(map(cell,rows))+'}'
    def pack(t,xs):
        if t in ('int8','boolean'):
            return ''.join(f'{x & 255:02x}' for x in xs[:plan.n])
        return ''.join(F.bits(x,t) for x in xs[:plan.n])

    ins = [[name,s.type,[pack(s.type,x) for x in s.lanes]] for name,s in plan.inputs.items()]
    blocks,wires = time_graph(plan) if request is not None else graph(plan)
    t = plan.inputs['x'].type
    words = []
    for key in fxstate.names(plan.port,plan.width):
        out = outs.get(key,{})
        fxstate.require(out.get("type")==t and len(out.get("hex",[]))==plan.n,key,"Expected a complete real output")
        words.append("".join(out["hex"]))
    args = [model,repr(plan.step)]
    if request is not None:
        # Clock expressions were checked by fxclock, with no direct evaluation.
        root = next(b for b in request["design"]["blocks"].values() if b["type"]=="Inport")
        step = root.get("SampleTime","1")
        from fxstate_time import sample
        if step.strip().startswith("[") or sample(step) != plan.step:
            step = repr(plan.step)
        stop = str(request.get("stop_time", repr((plan.n-1)*plan.step)))
        args += [step,stop]
    head = ','.join(map(cell,[*args,plan.n,plan.width]))
    return ('fxstate_check('+head+', ...\n    '+group(ins)+', ...\n    '+group(blocks)+', ...\n    '+
            group(wires)+', ...\n    '+cell(plan.port)+','+cell([t,words])+');\n')


def package(request, *, timed=False, expected=None):
    import fxregion_api as cli
    allowed = ("design","inputs","hw","nsteps","name","out")
    G.check_request_fields(request, allowed + (("stop_time",) if timed else ()))
    model = request.get("name")
    if not isinstance(model,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",model) or model in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while").split():
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD","name",
                           "Use a non-keyword model name of 1 to 50 letters, digits or underscores")
    q = {k:v for k,v in request.items() if k not in ("name","out")}
    plan = fxstate.compile_request(q,cli.MAX_WORK,timed=timed)
    result = fxstate.evaluate(plan)
    if expected is not None:
        for key, signal in result["outputs"].items():
            earlier = expected.get(key, {})
            fxstate.require(all(earlier.get(f) == signal[f] for f in ("hex", "type")), key,
                            "A clocked script must reproduce the earlier output words")
    call = render(model,plan,result["outputs"],q if timed else None)
    template = "fxstate_time.m.in" if timed else "fxstate_script.m.in"
    source = (call+Path(__file__).with_name(template).read_text(encoding="ascii")).encode("ascii")
    return {"main.m":source},dict(model=model,format="script",script="main.m",outport=plan.port,
                                  output_type=plan.inputs["x"].type,width=plan.width,samples=plan.n,
                                  files={"main.m":hashlib.sha256(source).hexdigest()})

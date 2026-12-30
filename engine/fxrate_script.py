"""Self-contained native check of the root Outports of a validated sampled graph."""
import hashlib
import re
import struct
from fractions import Fraction

import fxgraph_lib as G
import fxrates as R

PATHS = {
    "Inport":"built-in/Inport", "Outport":"built-in/Outport",
    R.RT:"simulink/Signal Attributes/Rate Transition",
    R.ZOH:"simulink/Discrete/Zero-Order Hold",
    R.DOWN:"dspsigops/Downsample", R.UP:"dspsigops/Upsample", R.REPEAT:"dspsigops/Repeat",
    R.DELAY:"simulink/Discrete/Unit Delay", R.FIR:"simulink/Discrete/Discrete FIR Filter",
    "Gain":"simulink/Math Operations/Gain", "Sum":"simulink/Math Operations/Sum",
    R.CONVERT:"simulink/Signal Attributes/Data Type Conversion",
}
KEYWORDS = set(("break case catch classdef continue else elseif end for function global if "
                "otherwise parfor persistent return spmd switch try while").split())


def dialog(b, t, width, index):
    k = b["type"]
    if k in ("Inport","Outport"):
        # Inherit at the sink. Writing the nominal DSP output period here
        # could change the last bits of its inferred clock.
        p = dict(Port=str(index), SampleTime="-1", PortDimensions=str(width),
                 OutDataTypeStr="Inherit: auto")
        if k == "Inport":
            p.update(SampleTime=b["SampleTime"], Interpolate="off", OutDataTypeStr=R.label(t))
        return p
    p = {}
    if k in R.MATH:
        p.update(OutMin="[]", OutMax="[]", LockScale="off", SampleTime="-1")
    if k in R.DSP:
        p.update(InputProcessing=R.SAMPLE, FactorSource="Dialog parameter")
    if k == R.DOWN:
        p["AllowArbitraryFixedInput"] = "on"
    if k == R.FIR:
        p.update(R.FIR_SETTINGS)
    if k == R.DELAY:
        p.update(InputProcessing=R.SAMPLE, SampleTime="-1")
    if k == "Gain":
        p.update(ParamMin="[]", ParamMax="[]", Multiplication="Element-wise(K.*u)")
    if k == "Sum":
        p.update(InputSameDT="off", IconShape="rectangular")
    p.update({key:b[key] for key in R.FIELDS[k].split() if key in b})
    return p


def metadata(k):
    # Release-specific inactive mask fields and state/code-generation defaults.
    state = dict(StateName="",StateMustResolveToSignalObject="off",StateStorageClass="Auto")
    if k == R.DELAY:
        return dict(state,CodeGenStateStorageTypeQualifier="")
    if k == R.FIR:
        return dict(state,TapSumDataTypeStr=R.RULE,StateDataTypeStr="Inherit: Same as accumulator",
                    RTWStateStorageTypeQualifier="",StateSignalObject="")
    if k == R.REPEAT:
        return dict(Nmax="32",mode="Unused parameter value",SampleTime="-1",OutMin="[]",OutMax="[]")
    if k == R.UP:
        return dict(MaxUpsamplingFactor="32",mode="Unused parameter value")
    if k == "Sum":
        return dict(CollapseMode="All dimensions",CollapseDim="1")
    return {}


def quote(s):
    if not s.isascii() or not s.isprintable():
        raise G.GraphError("UNSUPPORTED","design","Use printable ASCII dialog fields for script export")
    return "'"+s.replace("'","''")+"'"


def cell(xs, sep=","):
    return "{"+sep.join(xs)+"}"


def chunks(data):
    return cell((quote(data[j:j+256]) for j in range(0,len(data),256)), ", ...\n      ")


def stream(name,t,cols,times):
    """Flat time-major words. Floating data and timestamps travel as exact hex."""
    ordered = (v for row in zip(*cols,strict=True) for v in row)
    if t in R.FLOAT:
        info = "[0 0 0]"
        data = chunks("".join(ordered))
    else:
        info = "[0 1 0]" if t==G.BOOL else "[%d %d %d]" % t
        values = list(map(str,ordered))
        data = "["+" ...\n      ".join(" ".join(values[j:j+32]) for j in range(0,len(values),32))+"]"
    stamps = chunks("".join(struct.pack(">d",x).hex() for x in times))
    return cell([quote(name),quote(R.label(t)),info,str(len(cols)),str(len(cols[0])),data,stamps])


def render(model, plan, outputs):
    blocks,src,types,width,data,base,step,last = plan
    nodes,lines,inputs,expected = [],[],[],[]
    counts = {}
    for n,b in blocks.items():
        k,t = b["type"],types[n]
        counts[k] = counts.get(k,0)+1
        p = dialog(b,t,width,counts[k])
        args = cell(quote(x.strip()) for pair in p.items() for x in pair)
        extra = cell(quote(x) for pair in metadata(k).items() for x in pair)
        nodes.append(cell([quote(n),quote(PATHS[k]),args,extra]))
        for i,a in enumerate(src[n],1):
            lines.append(cell([quote(a),quote(n),str(i)]))
        if k=="Inport":
            rows = data[n][:1+last//step[n]]
            if t in R.FLOAT:
                fmt = ">d" if t=="double" else ">f"
                cols = [[struct.pack(fmt,x).hex() for x in xs] for xs in zip(*rows)]
            else:
                scale = 1 if t==G.BOOL else 1<<t[2]
                cols = [[int(x*scale) for x in xs] for xs in zip(*rows)]
            h = float(base*step[n])
            inputs.append(stream(n,t,cols,(j*h for j in range(len(rows)))))
        if k=="Outport":
            lanes = [outputs[x] for x in R.lanes(n,width)]
            key = "hex" if t in R.FLOAT else "bool" if t==G.BOOL else "ints"
            expected.append(stream(n,t,[v[key] for v in lanes],(float(Fraction(x)) for x in lanes[0]["t"])))
    if not expected:
        raise G.GraphError("UNSUPPORTED","design.blocks","Connect at least one root Outport")
    fields = [quote(model),quote(str(base)),quote(format(last*float(base),".17g"))]
    fields.extend(cell(rows,", ...\n    ") for rows in (nodes,lines,inputs,expected))
    return "fxrate("+", ...\n    ".join(fields)+");\n"


def package(request):
    import fxregion_api as graph
    G.check_request_fields(request, ("design","inputs","hw","stop_time","name","out"))
    name = request.get("name")
    if not isinstance(name,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",name) or name in KEYWORDS:
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD","name",
                           "Use a valid non-keyword model name up to 50 characters")
    q = {k:v for k,v in request.items() if k not in ("name","out")}
    plan = []
    result = R.answer(q,graph._inputs,graph.MAX_WORK,plan)
    outputs = result["outputs"]
    call = render(name,plan,outputs)
    payload = (call+RUNTIME).encode("ascii")
    return {"main.m":payload}, dict(model=name,format="script",script="main.m",
             outputs={n:dict(type=v["type"],samples=len(v["t"])) for n,v in outputs.items()},
             files={"main.m":hashlib.sha256(payload).hexdigest()})


RUNTIME = r"""
function fxrate(m,step,stop,blocks,wires,inputs,expected)
try
    fxmodel(m,step,stop,blocks,wires,inputs,expected);
    fprintf('%s PASS\n',m);
catch ex
    msg = [ex.identifier ' ' ex.message];
    if ~isempty(ex.cause)
        msg = [msg ' ' ex.cause{1}.identifier ' ' ex.cause{1}.message];
    end
    fprintf('%s FAIL %s\n',m,regexprep(msg,'\s+',' '));
end
end

function fxmodel(m,step,stop,blocks,wires,inputs,expected)
new_system(m);
guard = onCleanup(@() close_system(m,0)); %#ok<NASGU>
load_system('simulink');
hw = 'Intel->x86-64 (Windows64)';
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete', ...
    'SolverMode','SingleTasking','FixedStep',step,'StartTime','0','StopTime',stop, ...
    'SimulationMode','normal','AutoInsertRateTranBlk','off','ProdHWDeviceType',hw, ...
    'ParameterOverflowMsg','error','ParameterDowncastMsg','error', ...
    'ParameterPrecisionLossMsg','none','IntegerOverflowMsg','none','IntegerSaturationMsg','none', ...
    'SaveTime','off','SaveState','off','SignalLogging','off','ReturnWorkspaceOutputs','on', ...
    'SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset', ...
    'LimitDataPoints','off','Decimation','1');
assert(strcmp(get_param(m,'SolverMode'),'SingleTasking') && ...
    strcmp(get_param(m,'Solver'),'FixedStepDiscrete') && ...
    strcmp(get_param(m,'ProdHWDeviceType'),hw) && strcmp(get_param(m,'AutoInsertRateTranBlk'),'off'), ...
    'fxsim:Configuration','Unexpected model configuration');
for j=1:numel(blocks)
    b=blocks{j};
    if startsWith(b{2},'dspsigops/'), load_system('dspsigops'); end
    path=[m '/' b{1}];
    pos=[45 50 159 96]+[1 0 1 0]*210*mod(j-1,6)+[0 1 0 1]*116*floor((j-1)/6);
    add_block(b{2},path,'Position',pos);
    args=b{3};
    set_param(path,args{:});
    meta=b{4};
    if ~isempty(meta)
        fields=get_param(path,'DialogParameters');
        for h=1:2:numel(meta)
            if isfield(fields,meta{h}) && ~isequal(get_param(path,meta{h}),meta{h+1})
                set_param(path,meta{h},meta{h+1});
            end
        end
    end
end
for j=1:numel(wires)
    a=wires{j};
    add_line(m,[a{1} '/1'],sprintf('%s/%d',a{2},a{3}),'autorouting','on');
end
stimulus=Simulink.SimulationData.Dataset;
for j=1:numel(inputs)
    u=inputs{j};
    v=fxdata(u);
    tc=u{7};
    time=hex2num(reshape([tc{:}],16,[]).');
    stimulus=stimulus.addElement(timeseries(v,time(:)),u{1});
end
in=Simulink.SimulationInput(m);
in=in.setExternalInput(stimulus);
in=in.setModelParameter('ReturnWorkspaceOutputs','on');
so=sim(in);
y=so.get('yout');
assert(numElements(y)==numel(expected),'fxsim:Count','Unexpected Outport count');
for j=1:numel(expected)
    e=expected{j};
    el=y.get(j);
    assert(strcmp(el.BlockPath.getBlock(1),[m '/' e{1}]),'fxsim:Port','Expected Outport %s',e{1});
    fxcompare(el.Values,e);
end
end

function v=fxdata(u)
data=u{6};
switch u{2}
    case 'double'
        v=hex2num(reshape([data{:}],16,[]).');
    case 'single'
        v=typecast(uint32(hex2dec(reshape([data{:}],8,[]).')),'single');
    case 'boolean'
        v=logical(data);
    otherwise
        g=u{3};
        v=fi(data.*2^(-g(3)),g(1),g(2),g(3));
        assert(all(double(storedInteger(v))==data),'fxsim:Input','Loss converting %s',u{1});
end
v=reshape(v,u{4},u{5}).';
end

function fxcompare(ts,e)
name=e{1}; kind=e{2}; g=e{3}; w=e{4}; n=e{5};
t=ts.Time(:); v=ts.Data;
assert(numel(t)==n && numel(v)==n*w && isreal(v),'fxsim:Shape','%s expected %d by %d',name,n,w);
tc=e{7};
want=reshape([tc{:}],16,[]).';
j=find(any(num2hex(t)~=want,2),1);
if ~isempty(j), error('fxsim:Time','%s tick %d',name,j-1); end
if ts.IsTimeFirst
    v=reshape(v,n,w).';
else
    v=reshape(v,w,n);
end
v=v(:);
data=e{6};
switch kind
    case {'single','double'}
        assert(isa(v,kind),'fxsim:Type','%s expected %s',name,kind);
        got=num2hex(v);
        want=reshape([data{:}],size(got,2),[]).';
        bad=any(got~=want,2);
    case 'boolean'
        assert(islogical(v),'fxsim:Type','%s expected logical',name);
        bad=double(v)~=data(:);
    otherwise
        if isinteger(v), v=fi(v); end
        assert(isfi(v) && isfixed(v),'fxsim:Type','%s expected %s',name,kind);
        T=numerictype(v);
        assert(issigned(v)==g(1) && T.WordLength==g(2) && T.Slope==2^(-g(3)) && T.Bias==0, ...
            'fxsim:Type','%s expected %s',name,kind);
        bad=double(storedInteger(v))~=data(:);
end
j=find(bad,1);
if ~isempty(j)
    error('fxsim:Word','%s tick %d lane %d',name,floor((j-1)/w),mod(j-1,w)+1);
end
end
"""

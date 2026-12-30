"""One-file native replay of a validated dialog graph. No interpolation in MATLAB."""
from hashlib import sha256
import re

import fxdialog as D
import fxgraph_lib as G
from matlab_text import quoted


def literal(s):
    # Long tables and traces must not require an unbounded physical line.
    parts = [quoted(s[i:i+1024]) for i in range(0,len(s),1024)]
    if len(parts) < 2:
        return parts[0] if parts else "''"
    return "[" + " ...\n".join(parts) + "]"


def cell(items):
    return "{" + ",".join(items) + "}"


def rows(items):
    return "{"+", ...\n    ".join(items)+"}"


def stream(n, v):
    if "hex" in v:
        return cell([literal(n),literal(v["type"]),"0","0","0",literal("".join(v["hex"]))])
    s,w,f = v["s"],v["wl"],v["fl"]
    mask = (1<<w)-1
    bits = "".join(format(x & mask, f"0{w}b") for x in v["ints"])
    return cell([literal(n),"'fixed'",str(s),str(w),str(f),literal(bits)])


def render(model, q, dialogs, signals, answer):
    blocks = q["design"]["blocks"]
    ins, outs = [G.ordered_ports(blocks,k) for k in ("Inport","Outport")]
    steps = answer["metrics"]["nsteps"]
    nodes, lines, inputs, outputs = [], [], [], []
    def node(n,k,b,col,row):
        args = cell(literal(s) for pair in b.items() for s in pair)
        x,y = 40+260*col, 40+120*row
        nodes.append(cell([literal(n), literal(k), args, f"[{x} {y} {x+135} {y+62}]"]))
    for i,n in enumerate(ins):
        t,xs = signals[n]
        node(n,"Inport",dict(Port=str(i+1),SampleTime="1",PortDimensions="1",
                             OutDataTypeStr=D.text(t),Interpolate="off"),0,i)
        inputs.append(stream(n,D.pack(t,xs[:steps])))
    for i,(n,b) in enumerate(dialogs.items()):
        # Set dimension and source selectors before their dependent fields.
        # Inactive fields (e.g. N1 and the alternative grid) are unnecessary.
        keys = ["NumberOfTableDimensions","DataSpecification","TableSource",
                "BreakpointsSpecification","IndexSearchMethod","InterpMethod","ExtrapMethod"]
        p = {k:b[k] for k in keys}
        for j in range(1,int(b["NumberOfTableDimensions"])+1):
            key = f"BreakpointsForDimension{j}"
            for suffix in ("Source","DataTypeStr"):
                p[key+suffix] = b[key+suffix]
            for suffix in (("FirstPoint","Spacing") if b["BreakpointsSpecification"]=="Even spacing" else ("",)):
                p[key+suffix] = b[key+suffix]
        p.update({k:b[k] for k in D.DEFAULT})
        p.update({k:b[k] for k in D.CONSTANT})
        p["Table"] = b["Table"]
        node(n,"Lookup_n-D",p,1,i)
    for i,n in enumerate(outs):
        node(n,"Outport",dict(Port=str(i+1),PortDimensions="1",SampleTime="-1",
                              OutDataTypeStr=blocks[n].get("OutDataTypeStr","Inherit: auto")),2,i)
        outputs.append(stream(n,answer["outputs"][n]))
    for edge in q["design"]["lines"]:
        lines.append(cell([literal(edge["src"]),literal(edge["dst"]),str(edge.get("dport",1))]))
    return "fxcheck("+", ...\n    ".join([literal(model),str(steps),rows(nodes),rows(lines),
                                         rows(inputs),rows(outputs)])+");\n"


def package(request):
    import fxregion_api as graph
    G.check_request_fields(request, ("design","inputs","hw","nsteps","stop_time","name","out","engine"))
    name = request.get("name")
    if not isinstance(name,str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}",name) or name in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while fxcheck fxbuild main").split():
        raise G.GraphError("BAD_PARAM","name","Use a non-keyword model name starting with a letter, up to 50 characters")
    q = {k:v for k,v in request.items() if k not in ("name","out")}
    D.check(D.candidate(q), "mode", "Use script for Inports, dialog lookup tables and Outports only")
    try:
        answer, dialogs, signals = D.evaluate(q,graph.MAX_WORK)
    except (ValueError,OverflowError,ZeroDivisionError) as exc:
        raise G.GraphError("BAD_PARAM","design",f"Use finite decimals and a unit clock ({exc})") from exc
    call = render(name,q,dialogs,signals,answer)
    data = (call+RUNTIME).encode("ascii")
    return {"main.m":data}, dict(model=name,format="script",script="main.m",
        samples=answer["metrics"]["nsteps"],outports=list(answer["outputs"]),
        files={"main.m":sha256(data).hexdigest()})


RUNTIME = r"""
function fxcheck(m,n,blocks,lines,inputs,expected)
try
    fxbuild(m,n,blocks,lines,inputs,expected);
    fprintf('%s PASS\n',m);
catch ex
    msg = [ex.identifier ' ' ex.message];
    if ~isempty(ex.cause)
        msg = [msg ' ' ex.cause{1}.identifier ' ' ex.cause{1}.message];
    end
    fprintf('%s FAIL %s\n',m,regexprep(msg,'\s+',' '));
end
end

function fxbuild(m,n,blocks,lines,inputs,expected)
new_system(m);
cleanup = onCleanup(@() close_system(m,0));
time = (0:n-1)';
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep','1', ...
    'StartTime','0','StopTime',sprintf('%d',n-1),'ReturnWorkspaceOutputs','on', ...
    'SaveOutput','on','OutputSaveName','yout','SaveFormat','Dataset', ...
    'LimitDataPoints','off','Decimation','1','ParameterOverflowMsg','error');
set_param(m,'ProdHWDeviceType','Intel->x86-64 (Windows64)');
assert(strcmp(get_param(m,'ProdHWDeviceType'),'Intel->x86-64 (Windows64)'), ...
    'fxsim:Target','Unexpected target');
for j = 1:numel(blocks)
    b = blocks{j};
    path = [m '/' b{1}];
    add_block(['built-in/' b{2}],path,'Position',b{4});
    args = b{3};
    set_param(path,args{:});
end
for j = 1:numel(lines)
    a = lines{j};
    add_line(m,[a{1} '/1'],sprintf('%s/%d',a{2},a{3}),'autorouting','on');
end
stimulus = Simulink.SimulationData.Dataset;
for j = 1:numel(inputs)
    u = inputs{j};
    if strcmp(u{2},'fixed')
        T = numerictype(u{3},u{4},u{5});
        v = fi(zeros(n,1),T);
        z = fi(0,T);
        words = reshape(u{6},u{4},n).';
        for i = 1:n
            z.bin = words(i,:);
            v(i) = z;
            assert(strcmp(bin(v(i)),words(i,:)),'fxsim:Input','Input bits differ on %s',u{1});
        end
    else
        if strcmp(u{2},'single')
            words = reshape(u{6},8,n).';
            v = typecast(uint32(hex2dec(words)),'single');
        else
            words = reshape(u{6},16,n).';
            v = hex2num(words);
        end
        v = v(:);
        assert(isequal(lower(num2hex(v)),words),'fxsim:Input','Input bits differ on %s',u{1});
    end
    stimulus = stimulus.addElement(timeseries(v,time),u{1});
end
in = Simulink.SimulationInput(m);
in = in.setExternalInput(stimulus);
in = in.setModelParameter('ReturnWorkspaceOutputs','on');
so = sim(in);
yout = so.get('yout');
assert(numElements(yout)==numel(expected),'fxsim:Count','Wrong Outport count');
for j = 1:numel(expected)
    e = expected{j};
    el = yout.get(j);
    assert(strcmp(el.BlockPath.getBlock(1),[m '/' e{1}]),'fxsim:Port','Unexpected Outport');
    tt = el.Values.Time(:);
    v = el.Values.Data;
    assert(numel(tt)==n && numel(v)==n && isreal(v),'fxsim:Shape','Expected %d real scalar samples',n);
    assert(isequal(tt,time),'fxsim:Time','Sample times differ');
    if strcmp(e{2},'fixed')
        if isinteger(v), v = fi(v); end
        assert(isfi(v) && isfixed(v),'fxsim:Type','Expected fixed-point, got %s',class(v));
        T = numerictype(v);
        assert(issigned(v)==e{3} && T.WordLength==e{4} && T.Slope==2^(-e{5}) && T.Bias==0, ...
            'fxsim:Type','Expected fixdt(%d,%d,%d), got sign %d width %d slope %.17g bias %.17g', ...
            e{3},e{4},e{5},issigned(v),T.WordLength,T.Slope,T.Bias);
        want = reshape(e{6},e{4},n).';
        got = repmat('0',n,e{4});
        for i = 1:n
            got(i,:) = bin(v(i));
        end
    else
        assert(isa(v,e{2}),'fxsim:Type','Expected %s, got %s',e{2},class(v));
        got = lower(num2hex(v(:)));
        want = reshape(e{6},size(got,2),n).';
    end
    tick = find(any(got~=want,2),1);
    if ~isempty(tick)
        error('fxsim:Word','%s tick %d expected %s got %s',e{1},tick-1,want(tick,:),got(tick,:));
    end
end
end
"""

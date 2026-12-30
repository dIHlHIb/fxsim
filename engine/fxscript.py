"""Self-contained native builds for the two single-rate scalar compilers.

Take expected words from fxgraph, including its precedence for overlapping
plain forms. The MATLAB code has no arithmetic model of a block.
"""
import hashlib
import re

import blockspec
import fxcontrolled as C
import fxgraph_lib as G
import fxiir
import fxrequest
import fxscalar as S
from matlab_text import quoted


def _literal(x):
    return quoted(x)


def _cell(xs):
    return "{" + ",".join(xs) + "}"


def _type_text(value):
    t = G.fc._type_key(value)
    return "fixdt(%d,%d,%d)" % t if isinstance(t, tuple) else t


def _rows(xs):
    return "{" + ", ...\n     ".join(xs) + "}"


def _stream(t, xs):
    s, w, f = t
    mask = (1 << w) - 1
    # No integer touches a MATLAB numeric literal, even an unsigned 64-bit
    # input or a 128-bit transfer function output. Bound source line lengths.
    bits = "".join(format(x & mask, f"0{w}b") for x in xs)
    chunks = [_literal(bits[i:i+1024]) for i in range(0, len(bits), 1024)]
    text = chunks[0] if len(chunks) == 1 else "strjoin({\n" + "\n".join(chunks) + "},'')"
    return _cell([str(s), str(w), str(f), text])


def _params(b, step):
    """Only called after the appropriate compiler consumed the whole dialog."""
    k = b["type"].removeprefix("built-in/")
    if k == "Relay":
        p = dict(OutDataTypeStr=S.ALL, ZeroCross="off")
    elif k == "DiscreteTransferFcn":
        p = dict(fxiir.DEFAULTS)
    elif k == "EnablePort":
        p = dict(StatesWhenEnabling="held", ShowOutputPort="off")
    elif k == "ResetPort":
        p = dict(ResetTriggerType=C.EDGES[0])
    elif k == "EnabledOutport":
        k = "Outport"
        p = dict(Port="1", OutputWhenDisabled="held", SampleTime="-1",
                 PortDimensions="1", OutDataTypeStr="Inherit: auto")
    else:
        p = dict(blockspec.DEFAULTS[k])
        if k == "Delay":
            p.update(DelayLengthSource="Dialog", DelayLength="2", InitialConditionSource="Dialog",
                     ShowEnablePort="off", ExternalReset="None")
        if k in ("Delay", "UnitDelay"):
            p.update(InputProcessing="Elements as channels (sample based)")
        if k == "DiscreteIntegrator":
            # A controlled standalone integrator with no setting starts in
            # Output. The subsystem compiler requires an explicit Auto.
            p.update(InitialConditionSetting="Output", ShowStatePort="off", ShowSaturationPort="off")
        if k == "Gain":
            p.update(Multiplication="Element-wise(K.*u)")
        if k == "Sum":
            p.update(InputSameDT="off")
        if k != "RateLimiter":
            p["SampleTime"] = step
    for key, value in b.items():
        if key == "type":
            continue
        value = str(value).strip()
        if key.endswith("DataTypeStr"):
            value = _type_text(value)
        if key in ("Numerator", "Denominator"):
            value = " ".join(value.split())
        p[key] = value
    if k == "DiscreteIntegrator" and p["InitialConditionSource"] == "external":
        del p["InitialCondition"]
    return k, p


def _names(blocks, scope):
    # Preserve the user's names where possible. Internal boundary names must
    # never alias a design block, even when the subsystem and an input share a name.
    used = set()

    def new(name):
        if not name.isascii() or len(name) > 100 or not name.isprintable():
            name = "block"
        while name in used:
            name += "_"
        used.add(name)
        return name

    paths = {n: new(n) for n in sorted(blocks) if "/" not in n}
    sub = new(scope[:-1]) if scope else ""
    if scope:
        used.clear()
        for n in sorted(blocks):
            if "/" in n:
                paths[n] = sub + "/" + new(n[len(scope):])
    return paths, sub, new


def _ordered(ports, blocks):
    order = {int(blocks[n]["Port"]): n for n in ports if "Port" in blocks[n]}
    free = iter(n for n in ports if "Port" not in blocks[n])
    return [order[i] if i in order else next(free) for i in range(1, len(ports)+1)]


def _render(model, design, name, c, types, samples, answer):
    blocks = design["blocks"]
    if c is None:
        dialog = S.Dialog(name, blocks[name])
        mode = S.settings(dialog)
        ports, y = S.wiring(design, name, mode)
        period, _ = S.clock(blocks, ports, y, dialog)
    else:
        ports, y, period = c.inports, c.y, c.clocks()
    step = str(period)
    out = answer["outputs"][y]
    count = len(out["ints"])
    scope = c.scope if c else ""
    paths, sub, new = _names(blocks, scope)
    nodes, wires, inputs = [], [], []

    def node(path, kind, p, col, row):
        args = _cell(_literal(v) for pair in p.items() for v in pair)
        x, z = 45 + 190*col, 56 + 114*row
        pos = f"[{x} {z} {x+98} {z+46}]"
        nodes.append(_cell([_literal(path), _literal(kind), args, pos]))

    def wire(system, src, dst, port):
        wires.append(_cell([_literal(system), _literal(src), _literal(dst), str(port)]))

    for i, n in enumerate(_ordered(ports, blocks), 1):
        p = dict(Port=str(i), SampleTime=step, PortDimensions="1",
                 OutDataTypeStr="fixdt(%d,%d,%d)" % types[n], Interpolate="off")
        node(paths[n], "Inport", p, 0, i-1)
        inputs.append(_cell([_literal(paths[n]), _stream(types[n], samples[n][:count])]))

    boundary = {}
    if scope:
        node(sub, "SubSystem", dict(TreatAsAtomicUnit="on"), 1, 0)
        # Port 1 carries data. A local reset is another DATA port. The
        # outer enable/reset is a distinct subsystem handle, never port 2.
        data = [c.x] + ([c.reset] if c.enabled and c.reset else [])
        for i, n in enumerate(data, 1):
            boundary[n] = new("data" if i == 1 else "localReset")
            node(sub + "/" + boundary[n], "Inport",
                 dict(Port=str(i), SampleTime="-1", PortDimensions="1", OutDataTypeStr="Inherit: auto"), 0, i-1)
            wire("", paths[n], sub, i)
        if c.resettable:
            dest = new("result")
            node(sub + "/" + dest, "Outport",
                 dict(Port="1", SampleTime="-1", PortDimensions="1", OutDataTypeStr="Inherit: auto"), 6, 0)

    # Construct the control port before configuring a conditional Outport.
    for n in sorted(blocks, key=lambda key: (key != name, key)):
        b = blocks[n]
        if b["type"] in ("Inport", "Outport"):
            continue
        kind, p = _params(b, step)
        col = {"Gain": 1, "Sum": 2, "UnitDelay": 3, "Outport": 6}.get(kind, 3 if c else 1)
        if c and c.tail == n:
            col = 4
        node(paths[n], kind, p, col, 2 if kind in ("ResetPort", "EnablePort") else 0)
    node(paths[y], "Outport", dict(Port="1", SampleTime=step, PortDimensions="1",
                                  OutDataTypeStr=_type_text(blocks[y].get("OutDataTypeStr", "Inherit: auto"))),
         2 if sub or not c else 4, 0)
    for line in design["lines"]:
        src, dst, port = line["src"], line["dst"], int(line.get("dport", 1))
        if not scope:
            wire("", paths[src], paths[dst], port)
        elif dst == name:
            wire("", paths[src], sub, 0)
        elif dst == y:
            if c.resettable:
                wire(sub, paths[src].split("/")[1], dest, 1)
            wire("", sub, paths[y], 1)
        else:
            source = boundary[src] if src in boundary else paths[src].split("/")[1]
            wire(sub, source, paths[dst].split("/")[1], port)
    expected = _stream((out["s"], out["wl"], out["fl"]), out["ints"])
    call = ", ...\n    ".join([_literal(model), _literal(step), str(count), _rows(nodes),
                              _rows(wires), _rows(inputs), _literal(paths[y]), expected])
    return "fxcheck(" + call + ");\n"


def package(request, control, scalar):
    import fxregion_api as graph
    G.check_request_fields(request, ("design", "inputs", "hw", "nsteps", "stop_time", "name", "out"))
    model = request.get("name")
    if not isinstance(model, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,49}", model) or model in (
            "break case catch classdef continue else elseif end for function global if otherwise parfor "
            "persistent return spmd switch try while").split():
        raise G.GraphError("BAD_PARAM" if "name" in request else "MISSING_FIELD", "name",
                           "Use a non-keyword model name of 1 to 50 letters, digits or underscores starting with a letter.")
    q = {k: v for k, v in request.items() if k not in ("name", "out")}
    design = q["design"]
    name = control if control is not None else scalar
    # Capture the exact decoded input grids (including nested type records)
    # and topology from the same call that produces the Outport oracle.
    def read_inputs(req, topology):
        nonlocal c, types, samples
        if isinstance(topology, C.Circuit):
            c = topology
        types, samples, n = graph._inputs(req, topology)
        return types, samples, n

    c = types = samples = None
    compiler = S if design["blocks"][name]["type"] in fxrequest.SCALAR else C
    if compiler is S:
        answer = S.simulate(q, name, read_inputs, graph.MAX_WORK, graph.plain_segment)
    else:
        answer = C.simulate(q, name, read_inputs, graph.MAX_WORK)
    call = _render(model, design, name, c, types, samples, answer)
    data = (call + RUNTIME).encode("ascii")
    y, out = next(iter(answer["outputs"].items()))
    return {"main.m": data}, dict(model=model, format="script", script="main.m", outport=y,
                                  output_type=out["type"], samples=len(out["ints"]),
                                  files={"main.m": hashlib.sha256(data).hexdigest()})


RUNTIME = r"""
function fxcheck(m,step,n,blocks,lines,inputs,port,expected)
try
    fxbuild(m,step,n,blocks,lines,inputs,port,expected);
    fprintf('%s PASS\n',m);
catch ex
    msg = [ex.identifier ' ' ex.message];
    if ~isempty(ex.cause)
        msg = [msg ' ' ex.cause{1}.identifier ' ' ex.cause{1}.message];
    end
    fprintf('%s FAIL %s\n',m,regexprep(msg,'\s+',' '));
end
end

function fxbuild(m,step,n,blocks,lines,inputs,port,expected)
new_system(m);
cleanup = onCleanup(@() close_system(m,0));
time = (0:n-1)' * str2double(step);
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep',step, ...
    'StartTime','0','StopTime',sprintf('%.17g',time(end)),'ReturnWorkspaceOutputs','on', ...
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
    sys = m;
    if ~isempty(a{1}), sys = [m '/' a{1}]; end
    if a{4} == 0
        ph = get_param([sys '/' a{3}],'PortHandles');
        src = get_param([sys '/' a{2}],'PortHandles');
        fields = setdiff(fieldnames(ph),{'Inport','Outport'});
        gate = [];
        for k = 1:numel(fields)
            p = ph.(fields{k});
            if ~isempty(p), gate = [gate p(:)']; end
        end
        assert(isscalar(gate),'fxsim:Gate','Expected one subsystem control');
        add_line(sys,src.Outport(1),gate);
    else
        add_line(sys,[a{2} '/1'],sprintf('%s/%d',a{3},a{4}),'autorouting','on');
    end
end
stimulus = Simulink.SimulationData.Dataset;
for j = 1:numel(inputs)
    u = inputs{j};
    t = u{2};
    w = t{2};
    assert(numel(t{4})==n*w,'fxsim:Bits','Wrong bit count on %s',u{1});
    T = numerictype(t{1},w,t{3});
    v = fi(zeros(n,1),T);
    z = fi(0,T);
    words = reshape(t{4},w,n).';
    for i = 1:n
        z.bin = words(i,:);
        v(i) = z;
        assert(strcmp(bin(v(i)),words(i,:)),'fxsim:Input','Input bits differ on %s',u{1});
    end
    stimulus = stimulus.addElement(timeseries(v,time),u{1});
end
in = Simulink.SimulationInput(m);
in = in.setExternalInput(stimulus);
in = in.setModelParameter('ReturnWorkspaceOutputs','on');
so = sim(in);
yout = so.get('yout');
assert(numElements(yout)==1,'fxsim:Count','Expected one Outport');
el = yout.get(1);
assert(strcmp(el.BlockPath.getBlock(1),[m '/' port]),'fxsim:Port','Unexpected Outport');
tt = el.Values.Time(:);
v = el.Values.Data;
assert(numel(tt)==n && numel(v)==n && isreal(v),'fxsim:Shape','Expected %d real scalar samples',n);
assert(all(isfinite(tt) & abs(tt-time)<=8*eps(abs(time))),'fxsim:Time','Sample times differ');
if isinteger(v), v = fi(v); end
assert(isfi(v) && isfixed(v),'fxsim:Type','Expected fixed-point, got %s',class(v));
T = numerictype(v);
s = expected{1}; w = expected{2}; f = expected{3};
assert(issigned(v)==s && T.WordLength==w && T.Slope==2^(-f) && T.Bias==0, ...
    'fxsim:Type','Expected fixdt(%d,%d,%d), got sign %d width %d slope %.17g bias %.17g', ...
    s,w,f,issigned(v),T.WordLength,T.Slope,T.Bias);
assert(numel(expected{4})==n*w,'fxsim:Expected','Wrong number of expected bits');
want = reshape(expected{4},w,n).';
for i = 1:n
    got = bin(v(i));
    if ~strcmp(got,want(i,:))
        error('fxsim:Word','%s tick %d expected %s got %s',port,i-1,want(i,:),got);
    end
end
end
"""

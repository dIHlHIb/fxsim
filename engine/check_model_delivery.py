"""Exercise model clocks, interfaces and delivery via the shipped public entry points."""
import json
import os
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import fxsim as fx

HERE = ROOT / "runs"
IN, OUT = "simulink/Sources/In1", "simulink/Sinks/Out1"
DEL, RT = "simulink/Discrete/Unit Delay", "simulink/Signal Attributes/Rate Transition"
LOGIC = "simulink/Logic and Bit Operations/"
H = Fraction(1,32000)


def refused(fn, text):
    try:
        fn()
    except fx.FxError as err:
        assert text.lower() in str(err).lower(), str(err)
    else:
        raise AssertionError("Expected refusal: " + text)


STRUCTURE_CODE = "UNSUPPORTED_STRUCTURE_EXPORT"
STRUCTURE_TEXT = "Native wiring has not been verified for structure-only SLX files"


def snapshot(folder):
    return sorted((str(f.relative_to(folder)), f.stat().st_size, f.stat().st_mtime_ns)
                  for f in Path(folder).rglob("*") if f.is_file())


def structure_refused(fn, folder):
    """A structure-only save is refused with the stable code and writes nothing."""
    before = snapshot(folder)
    try:
        fn()
    except fx.FxError as err:
        assert err.code == STRUCTURE_CODE and STRUCTURE_TEXT in err.message, str(err)
    else:
        raise AssertionError("Expected refusal: " + STRUCTURE_CODE)
    assert snapshot(folder) == before


def graph_structure_refused(req, folder):
    before = snapshot(folder)
    result = graph("fxexport", req)
    assert result.get("code") == STRUCTURE_CODE and STRUCTURE_TEXT in result.get("message", ""), result
    assert not Path(req["out"]).exists() and snapshot(folder) == before


def graph(tool, req):
    run = subprocess.run([sys.executable, "-I", "-B", str(ROOT/"engine"/tool)],
                         input=json.dumps(req), capture_output=True, text=True)
    return json.loads(run.stdout)


def python_checks(work):
    m=fx.new_system("delivered")
    fx.set_param(m,"Solver","FixedStepDiscrete")
    x=fx.add_block(IN,m+"/z","OutDataTypeStr","fixdt(1,16,0)")
    fx.add_block(DEL,m+"/d")
    y=fx.add_block(OUT,m+"/y")
    fx.add_line(m,"z/1","d/1"); fx.add_line(m,"d/1","y/1")
    stimulus=[2,9,4,7,6,5,3,1]
    data={"z":fx.fi(stimulus,1,16,0)}
    path=work/(m+".slx")
    assert fx.get_param(m,"FixedStep")=="auto"
    refused(lambda:fx.sim(m,inputs=data),"FixedStep")
    refused(lambda:fx.save_system(m,path,inputs=data),"FixedStep")
    assert not path.exists()
    fx.set_param(m,"SolverMode","SingleTasking","FixedStep","1/32000")
    fx.set_param(x,"SampleTime","1/32000")
    fx.set_param(y,"SampleTime","[0.0000625 0.00003125]")
    out=fx.sim(m,inputs=data,stop_time="7/32000")
    # tout is the facade's grid on the exact step; logged stamps are the engine's binary64 clock hits.
    assert out.tout==[i*H for i in range(8)]
    assert out.yout.getElement(1).Values.Time==[Fraction(float(i*H)) for i in (1,3,5,7)]
    assert out.yout.getElement(1).Values.storedInteger==[2,4,6,3]
    # binary64 clocks: 2*fl(1/32000) == fl(0.0000625) and fl(0.00003125) == fl(1/32000), so 1/32000 divides the
    # Outport clock (8 samples above); a step that divides neither the input nor the Outport clock stays refused.
    fx.set_param(m,"FixedStep","3/64000")
    refused(lambda:fx.sim(m,inputs=data,stop_time="7/32000"),"does not divide a compiled signal clock")
    fx.set_param(m,"FixedStep","1/32000")
    files=fx.save_system(m,path,inputs=data,stop_time="7/32000")
    assert files["check"].is_file()
    fx.close_system(m)
    m=fx.new_system("facade")
    fx.set_param(m,"FixedStep","1/32000","SolverMode","SingleTasking","StopTime","7/32000")
    fx.add_block(IN,m+"/x","SampleTime","1/32000","OutDataTypeStr","fixdt(1,16,0)")
    fx.add_block(RT,m+"/r","Integrity","off","Deterministic","off","OutPortSampleTime","[0.0000625 0.00003125]")
    fx.add_block(OUT,m+"/y")
    fx.add_line(m,"x/1","r/1"); fx.add_line(m,"r/1","y/1")
    output=fx.sim(m,inputs={"x":data["z"]})
    assert output.yout.getElement(1).Values.Time==[Fraction(float(i*H)) for i in (1,3,5,7)]
    assert output.yout.getElement(1).Values.storedInteger==[9,7,5,1]
    for period, ticks in (("[3/32000 1/32000]", (1,4,7)), ("[4/32000 2/32000]", (2,6))):
        fx.set_param(m+"/r","OutPortSampleTime",period)
        output=fx.sim(m,inputs={"x":data["z"]})
        series=output.yout.getElement(1).Values
        assert series.Time==[Fraction(float(i*H)) for i in ticks]
        assert series.storedInteger==[stimulus[i] for i in ticks]
    fx.set_param(m+"/r","OutPortSampleTime","[5/32000 1/32000]")
    refused(lambda:fx.sim(m,inputs={"x":data["z"]}),"offset")
    fx.set_param(m+"/r","OutPortSampleTime","[0.0000625 0.00003125]",
                 "Deterministic","on","Integrity","on")
    refused(lambda:fx.sim(m,inputs={"x":data["z"]}),"offset")
    path=work/(m+".slx")
    structure_refused(lambda:fx.save_system(m,path,inputs={"x":data["z"]}),work)
    assert not path.exists() and not (work/("check_"+m+".m")).exists()
    fx.set_param(m+"/r","Integrity","off","Deterministic","off","OutPortSampleTime","[2*Ts Ts]")
    structure_refused(lambda:fx.save_system(m,path,inputs={"x":data["z"]}),work)
    assert not path.exists()
    fx.set_param(m+"/r","OutPortSampleTime","0.0000625")
    verified=fx.save_system(m,path,inputs={"x":data["z"]})
    assert verified["check"].exists() and verified["io"].exists()
    fx.set_param(m+"/r","OutPortSampleTime","[2*Ts Ts]")
    structure_refused(lambda:fx.save_system(m,path,inputs={"x":data["z"]}),work)
    assert verified["check"].exists() and verified["io"].exists()
    fx.close_system(m)
    m=fx.new_system("nativeinput")
    fx.set_param(m,"FixedStep","1")
    fx.add_block(IN,m+"/x","SampleTime","1")
    fx.add_block(OUT,m+"/y")
    fx.add_line(m,"x/1","y/1")
    inputs={"x":fx.fi([1,2,3],1,8,2)}
    refused(lambda:fx.sim(m,inputs=inputs),"OutDataTypeStr")
    for dest in (work/"nativeinput.slx",work/"input_package"):
        structure_refused(lambda:fx.save_system(m,dest,inputs=inputs,stop_time="2"),work)
        assert not dest.exists()
    fx.set_param(m+"/x","OutDataTypeStr","fixdt(1,8,2)")
    assert fx.save_system(m,work/"nativeinput.slx",inputs=inputs)["check"].exists()
    fx.close_system(m)
    m=fx.new_system("floatports")
    fx.set_param(m,"FixedStep","1")
    fx.add_block(IN,m+"/x","SampleTime","1","OutDataTypeStr","double")
    fx.add_block(OUT,m+"/y")
    fx.add_line(m,"x/1","y/1")
    float_data={"x":{"type":"double","vals":[3,4,5]}}
    structure_refused(lambda:fx.save_system(m,work/(m+".slx"),inputs=float_data),work)
    assert not (work/(m+".slx")).exists()
    fx.close_system(m)


def masked_ram_checks(work):
    m = fx.new_system("ram_delivery")
    fx.set_param(m, "FixedStep", "1")
    src = "hdlsllib/HDL RAMs/Single Port RAM"
    fx.add_block(src, m+"/ram", "ram_size", "2", "dout_type", "Old data")
    for i,(n,dtype) in enumerate((("data","fixdt(1,16,8)"),("addr","fixdt(0,2,0)"),("we","boolean")),1):
        fx.add_block(IN, m+"/"+n, "OutDataTypeStr", dtype, "SampleTime", "1")
        fx.add_line(m, n+"/1", "ram/"+str(i))
    fx.add_block(OUT, m+"/y")
    fx.add_line(m, "ram/1", "y/1")
    structure_refused(lambda: fx.save_system(m, work/"unstimulated"), work)
    assert not (work/"unstimulated").exists()
    inputs = {"data":dict(s=1,wl=16,fl=8,ints=[25,63,97]),
              "addr":dict(s=0,wl=2,fl=0,ints=[0,0,1]),
              "we":dict(type="boolean",ints=[1,0,1])}
    assert fx.sim(m,inputs=inputs,nsteps=3).yout.getElement(1).Values.storedInteger == [0,0,25]
    fx.close_system(m)
    graph_ram = dict(type="HDLRAM", RAMType="Single port", AddressBits="2", WriteOutputValue="Old data")
    req = dict(mode="model_only", design=dict(blocks={"ram":graph_ram},lines=[]),name="json_ram",out=str(work/"json_ram"))
    graph_structure_refused(req, work)
    req["library_paths"] = {"ram":"hdlsllib/HDL RAMs/Dual Port RAM"}
    req["out"] = str(work/"conflicting")
    graph_structure_refused(req, work)


def logic_checks():
    m=fx.new_system("logic")
    fx.set_param(m,"FixedStep","1","SolverMode","SingleTasking")
    for name in ("z","a"):
        fx.add_block(IN,m+"/"+name,"SampleTime","1","OutDataTypeStr","fixdt(1,8,0)")
    for name in ("last","first"):
        fx.add_block(OUT,m+"/"+name)
    fx.set_param(m+"/a","Port","1")
    fx.set_param(m+"/first","Port","1")
    assert [fx.get_param(m+"/"+n,"Port") for n in ("a","z","first","last")]==["1","2","1","2"]
    fx.add_block(LOGIC+"Compare To Constant",m+"/cmp","const","1","relop",">")
    fx.add_block(LOGIC+"Relational Operator",m+"/rel","Operator","<=")
    fx.add_block(LOGIC+"Logical Operator",m+"/and","Operator","AND","Inputs","2")
    for a,b in [("z/1","cmp/1"),("a/1","rel/1"),("z/1","rel/2"),("rel/1","and/1"),
                ("cmp/1","and/2"),("and/1","last/1"),("cmp/1","first/1")]:
        fx.add_line(m,a,b)
    inputs={n:fx.fi(v,1,8,0) for n,v in (("z",[0,2,4]),("a",[1,3,4]))}
    result=fx.sim(m,inputs=inputs)
    assert result.yout.getElement(1).Values.storedInteger==[0,1,1]
    assert result.yout.getElement(2).Values.storedInteger==[0,0,1]
    refused(lambda:fx.add_block(LOGIC+"MissingBlock",m+"/bad"),"no block named")
    fx.close_system(m)


def matlab_checks(work):
    prefix="""m='batchclock'; new_system(m); set_param(m,'Solver','FixedStepDiscrete','StopTime','4');
add_block('simulink/Sources/In1',[m '/z'],'OutDataTypeStr','fixdt(1,8,0)');
add_block('simulink/Discrete/Unit Delay',[m '/d']); add_block('simulink/Sinks/Out1',[m '/y']);
add_line(m,'z/1','d/1'); add_line(m,'d/1','y/1');
ds=Simulink.SimulationData.Dataset;
ds=ds.addElement(timeseries(fi([2;3;4],1,8,0),(0:2:4)'), 'z');
set_param(m,'LoadExternalInput','on','ExternalInput','ds');
"""
    def batch(script):
        return subprocess.run([str(ROOT/"fxsim-matlab"),"-batch",script],cwd=work,
                              capture_output=True,text=True,env=dict(os.environ,FXSIM_ROOT=str(ROOT)))
    for action in ("o=sim(m);","save_system(m);"):
        r=batch(prefix+action)
        assert r.returncode and "FixedStep" in r.stderr and not (work/"batchclock.slx").exists(),r.stderr
    r=batch(prefix+"disp(get_param(m,'FixedStep')); set_param(m,'FixedStep','2','SolverMode','SingleTasking'); o=sim(m); assert(isequal(o.tout,[0;2;4])); save_system(m);")
    assert r.returncode==0 and "auto" in r.stdout,r.stderr
    r=batch("""m='logicpath'; new_system(m); set_param(m,'FixedStep','1/32000','SolverMode','SingleTasking');
    add_block('simulink/Logic and Bit Operations/Compare To Constant',[m '/c'],'relop','>','const','2');
    add_block('simulink/Logic and Bit Operations/Relational Operator',[m '/r'],'Operator','<=');
    add_block('simulink/Logic and Bit Operations/Logical Operator',[m '/l'],'Operator','AND');
    """)
    assert r.returncode==0,r.stderr


def slow_clock_checks(work):
    blocks = {"source":dict(type="Inport", SampleTime="1"),
              "slower":dict(type="RateTransition", OutPortSampleTime="2", Integrity="off", Deterministic="off"),
              "memory":dict(type="UnitDelay", SampleTime="2"), "monitor":dict(type="Outport")}
    req = dict(design=dict(blocks=blocks, lines=[dict(src="source", dst="slower"),
        dict(src="slower", dst="memory"), dict(src="memory", dst="monitor")]),
        inputs={"source":dict(s=1, wl=16, fl=0, ints=[4,-2,9,3,7,-3,1])}, stop_time="6")
    dest = work / "slowclock"
    result = graph("fxexport", dict(req, mode="verified", name="slowclock", out=str(dest)))
    assert result.get("roundtrip"), result
    output = json.loads((dest / "slowclock_io.json").read_text())["outputs"][0]
    assert output["t"] == [0,2,4,6] and list(map(int, output["ints"])) == [0,4,9,7]

    blocks["relay"] = dict(type="UnitDelay")
    req["design"]["lines"] = [dict(src="source", dst="slower"), dict(src="slower", dst="relay"),
                             dict(src="relay", dst="memory"), dict(src="memory", dst="monitor")]
    dest = work / "slowchain"
    result = graph("fxexport", dict(req, mode="verified", name=dest.name, out=str(dest)))
    assert result.get("roundtrip", {}).get("outputs_equal") == ["monitor"], result
    output = json.loads((dest / "slowchain_io.json").read_text())["outputs"][0]
    assert output["t"] == [0, 2, 4, 6] and list(map(int, output["ints"])) == [0, 0, 4, 9]

    script = """m='workspaceslow'; new_system(m);
set_param(m,'FixedStep','1','Solver','FixedStepDiscrete','StopTime','6');
stim=timeseries(fi([4;-3;9;5],1,8,0),(0:2:6)');
add_block('simulink/Sources/From Workspace',[m '/stimulus'],'VariableName','stim', ...
    'SampleTime','2','OutDataTypeStr','fixdt(1,8,0)','Interpolate','off','OutputAfterFinalValue','Holding final value');
add_block('simulink/Discrete/Unit Delay',[m '/memory']); add_block('simulink/Sinks/Out1',[m '/monitor']);
add_line(m,'stimulus/1','memory/1'); add_line(m,'memory/1','monitor/1'); save_system(m);"""
    proc = subprocess.run([str(ROOT / "fxsim-matlab"), "-batch", script], cwd=work, text=True,
                          capture_output=True, env=dict(os.environ, FXSIM_ROOT=str(ROOT)))
    assert proc.returncode == 0, proc.stderr
    record = json.loads((work / "workspaceslow_io.json").read_text())
    assert record["tout"] == list(range(7)) and record["outputs"][0]["t"] == [0,2,4,6]
    omitted = script.replace(",'OutputAfterFinalValue','Holding final value'", "")
    env = dict(os.environ, FXSIM_ROOT=str(ROOT))
    sim = subprocess.run([str(ROOT / "fxsim-matlab"), "-batch", omitted.replace("save_system(m)", "o=sim(m)")],
                         cwd=work, env=env, text=True, capture_output=True)
    assert sim.returncode and "UNSUPPORTED_WORKSPACE_FINAL_VALUE" in sim.stderr
    before = snapshot(work)
    save = subprocess.run([str(ROOT / "fxsim-matlab"), "-batch", omitted], cwd=work, env=env,
                          text=True, capture_output=True)
    assert save.returncode and STRUCTURE_CODE in save.stderr and STRUCTURE_TEXT in save.stderr, save.stderr
    assert snapshot(work) == before


def vector_port_checks(work):
    blocks = {"bus": dict(type="Inport", SampleTime="1", PortDimensions="2", Port="2"),
              "tap": dict(type="Outport", Port="2"),
              "aux": dict(type="Inport", SampleTime="1"), "other": dict(type="Outport")}
    inputs = {k:dict(s=1, wl=8, fl=0, ints=v) for k,v in
              {"bus[1]":[1,2,3], "bus[2]":[7,8,9], "aux":[-8,4,6]}.items()}
    req = dict(design=dict(blocks=blocks, lines=[dict(src="bus", dst="tap"),
                                                 dict(src="aux", dst="other")]), inputs=inputs)
    result = graph("fxgraph", req)
    assert {k:v["ints"] for k,v in result["outputs"].items()} == {
        "other":[-8,4,6], "tap[1]":[1,2,3], "tap[2]":[7,8,9]}
    dest = work / "vectorports"
    assert graph("fxexport", dict(req, name="vectorports", out=str(dest))).get("roundtrip")
    io = json.loads((dest / "vectorports_io.json").read_text())
    assert [r["port"] for r in io["inputs"]] == ["aux", "bus"]
    assert [(r["port"], r["index"], r["element"]) for r in io["outputs"]] == [
        ("other",1,1), ("tap",2,1), ("tap",2,2)]
    blocks["aux"]["Port"] = "2"
    assert graph("fxgraph", req)["code"] == "BAD_PARAM"


def saved_port_order(work):
    name = fx.new_system("ordered_flat")
    try:
        fx.set_param(name, "FixedStep", "1")
        for source, target in (("z", "last"), ("a", "first")):
            fx.add_block(IN, name + "/" + source, SampleTime="1")
            fx.add_block(OUT, name + "/" + target)
            fx.add_line(name, source + "/1", target + "/1")
        exported = json.loads(json.dumps(fx.design_json(name), sort_keys=True))
        assert [exported["blocks"][n]["Port"] for n in ("z", "last", "a", "first")] == ["1","1","2","2"]
        structure_refused(lambda: fx.save_system(name, work / (name + ".slx")), work)
        assert not (work / (name + ".slx")).exists()
    finally:
        fx.close_system(name)


def structural_rate_transition(work):
    name = fx.new_system("deferredclock")
    try:
        fx.set_param(name, "Solver", "FixedStepDiscrete", "StopTime", "4")
        fx.add_block(IN, name + "/x", OutDataTypeStr="fixdt(1,16,0)")
        fx.add_block(RT, name + "/r", Integrity="off", Deterministic="off", OutPortSampleTime="[2*Ts Ts]")
        fx.add_block(OUT, name + "/y")
        fx.add_line(name, "x/1", "r/1")
        fx.add_line(name, "r/1", "y/1")
        inputs = {"x": fx.fi([1, 3, 5, 7, 9], 1, 16, 0)}
        refused(lambda: fx.save_system(name, work / (name + ".slx"), inputs=inputs), "SampleTime")
        fx.set_param(name, "FixedStep", "1")
        refused(lambda: fx.sim(name, inputs=inputs), "SampleTime")
        for dest in (work / (name + ".slx"), work / "clockpackage"):
            structure_refused(lambda: fx.save_system(name, dest, inputs=inputs), work)
            assert not dest.exists()
    finally:
        fx.close_system(name)


def json_checks(work):
    blocks = {"z":{"type":"Inport","SampleTime":"1"}, "a":{"type":"Inport","SampleTime":"1"},
              "last":{"type":"Outport"}, "first":{"type":"Outport"}}
    req = dict(design=dict(blocks=blocks,lines=[dict(src="z",dst="last"),dict(src="a",dst="first")]),
               inputs={n:dict(s=1,wl=8,fl=0,ints=values) for n,values in (("z",[1,3,5]),("a",[0,2,4]))})
    graph_structure_refused(dict(design=req["design"],name="nobench",out=str(work/"nobench")),work)
    for i, (inputs, outputs) in enumerate([(["z","a"],["last","first"]),(["a","z"],["first","last"])]):
        if i:
            blocks["a"]["Port"]="1"
            blocks["first"]["Port"]="1"
        dest=work/("ordered"+str(i))
        result=graph("fxexport",dict(req,name="ordered",out=str(dest)))
        assert result.get("roundtrip"),result
        with ZipFile(dest/"ordered.slx") as archive:
            tree=ET.fromstring(archive.read("simulink/systems/system_root.xml"))
            for kind, names in (("Inport",inputs),("Outport",outputs)):
                ports=sorted(tree.findall(f"Block[@BlockType='{kind}']"),
                             key=lambda b:int(b.findtext("P[@Name='Port']","1")))
                assert [b.get("Name") for b in ports]==names
            assert not tree.findall("Block[@BlockType='FromWorkspace']")
    req["design"] = dict(blocks={"x":{"type":"Inport","SampleTime":"1"},"y":{"type":"Outport"}},
                         lines=[dict(src="x",dst="y")])
    req["inputs"]={"x":{"type":"double","vals":[5,7,11]}}
    result=graph("fxgraph",req)
    assert result["summary"]["exportable"] is False
    assert result["summary"]["export_reason"]["code"]=="UNSUPPORTED_EXPORT"
    package=graph("fxexport",dict(req,name="floating",out=str(work/"floating")))
    assert package["code"]=="UNSUPPORTED_EXPORT" and "no verified export for this floating-point design" in package["message"]
    assert not (work/"floating").exists()
    blocks={"x":{"type":"Inport","SampleTime":"1/32000"},"y":{"type":"Outport","SampleTime":"[2 1]"}}
    req["design"]["blocks"]=blocks
    req["inputs"]={"x":dict(s=1,wl=16,fl=0,ints=[1,2,3,4])}
    req["stop_time"]="3/32000"
    refused_case=graph("fxgraph",req)
    assert refused_case["code"]=="UNSUPPORTED_RATE" and "insert a Rate Transition" not in str(refused_case)


if __name__=="__main__":
    HERE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=HERE) as folder:
        work=Path(folder)
        python_checks(work)
        masked_ram_checks(work)
        logic_checks()
        matlab_checks(work)
        slow_clock_checks(work)
        vector_port_checks(work)
        saved_port_order(work)
        structural_rate_transition(work)
        json_checks(work)
    print("PASS model clock refusals, saved grids, offset samples, catalog delivery, ordered ports and facade spellings")

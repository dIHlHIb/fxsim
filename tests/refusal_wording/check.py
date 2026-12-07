"""Run public wording and behavior locks on a disposable copy of a product tree."""
import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile


@dataclass
class Case:
    name: str
    entry: str
    request: object
    where: str = ""
    pattern: str = ""
    code: str = "UNSUPPORTED"
    expected: object = None


def batch_cases():
    def bad(name, script, where, pattern):
        return Case(name, "batch", script, where, pattern)

    def ok(name, script, value):
        return Case(name, "batch", script, expected=value)

    cases = [
        bad("unbound_local", "K=7; disp(getK());\nfunction y=getK()\ny=K;\nend", "K",
            r"Variable 'K' is unbound in this scope and no zero-argument function resolved this name\."),
        bad("unbound_other", "disp(otherLocal);", "otherLocal", r"Variable 'otherLocal' is unbound in this scope .*"),
        ok("passed_local", "K=7; disp(getK(K));\nfunction y=getK(K)\ny=K;\nend", "7"),
        ok("bare_local_function", "disp(getK);\nfunction y=getK()\ny=9;\nend", "9"),
        ok("bare_file_function", "disp(zeroarg);", "11"),
        ok("bare_builtin", "disp(isreal(pi));", "1"),
        bad("explicit_unknown_call", "unknownfn();", "unknownfn", "unknownfn not supported by fxsim"),
        bad("bare_resolved_function_error", "disp(needone);", "missingArg", r"Variable 'missingArg' is unbound in this scope .*"),
        bad("known_builtin_arity", "storedInteger();", "storedInteger", "Expected 1 arguments, got 0"),
        bad("wide65", "disp(storedInteger(fi(1,1,65,0)));", "storedInteger",
            r"storedInteger received a 65-bit fi\. The widest supported storage word is 64 bits\."),
        bad("wide97", "disp(storedInteger(fi(1,0,97,1)));", "storedInteger", r"storedInteger received a 97-bit fi\..*64 bits\."),
        bad("complex", "disp(storedInteger(fi(1+2i,1,8,0)));", "storedInteger",
            r"storedInteger received a complex 8-bit fi\. This operation requires a real fi input\."),
        ok("stored_fi", "v=storedInteger(fi(-2,1,8,0)); disp(class(v)); disp(v);", "int8\n   -2"),   # MATLAB disp of an integer scalar: 3-space pad
        ok("stored64", "v=storedInteger(fi(3,0,64,0)); disp(class(v)); disp(v);", "uint64\n   3"),
        bad("dynamic_read", "s=struct('entry',7);\nk='entry';\ndisp(s.(k));", "(",
            r"Dynamic field access \.\(expression\) is unsupported in batch scripts\..*"),
        bad("dynamic_write", "s=struct('entry',7); k='entry'; s.(k)=2;", "(", r"Dynamic field access .*"),
        ok("literal_field_parentheses", "s=struct('entry',7); disp((s.entry));", "7"),
        bad("missing_field", "s=struct('entry',7); disp(s.other);", "other", r"Field 'other' is absent from this struct\."),
        bad("missing_property", "disp(int8(1).DataType);", "DataType", r"Field 'DataType' cannot be read on this int8 value\."),
        bad("mat_fraction", "disp(mat2str([0.25 0.5]));", "mat2str real integer matrix", r"mat2str requires real integer entries .*"),
        bad("mat_precision", "disp(mat2str([1 2],17));", "mat2str", r"mat2str takes one input and returns one output here\..*2 input.*"),
        bad("mat_class", "disp(mat2str(int8(1)));", "mat2str", r"mat2str requires a double array here\."),
        ok("mat_integers", "disp(mat2str([1 2]));", "[1 2]"),
        bad("num_precision", "disp(num2str(1/48000,17));", "num2str", r"num2str supports default formatting .*2 inputs\."),
        bad("num_fraction_vector", "disp(num2str([0.5 1]));", "num2str integer row", r"num2str row formatting requires .*"),
        bad("num_fraction_scalar", "disp(num2str(0.25));", "integer argument", r"A finite integer-valued scalar is required here\."),
        ok("num_integer", "disp(num2str(17));", "17"),
        bad("linspace_arity", "disp(linspace(0,1));", "linspace", r"linspace requires three inputs .*2 input.*"),
        bad("linspace_type", "disp(linspace(0,[1 2],3));", "linspace", r"linspace requires scalar double arguments here\."),
        bad("linspace_start", "disp(linspace(1,3,3));", "linspace", r"linspace requires positive zero as the start, .*"),
        ok("linspace_supported", "x=linspace(0,2,3); disp(x(2));", "1"),
        bad("missing_second_output", "[v,i]=max([3 1]);", "multiple assignment",
            r"The right-hand expression returned 1 output\(s\) for 2 assignment targets\."),
        ok("two_outputs", "[v,i]=min([3 1]); disp(i);", "2"),
        bad("reshape_empty", "disp(reshape([1 2],2,[]));", "real scalar", "A scalar double or logical value is required here."),
        ok("reshape_dims", "x=reshape([1 2],2,1); disp(x(2));", "2"),
        bad("mixed_product", "disp(4*(1>0));", "* operand class", r"Operator '\*' cannot combine double and logical operands here\."),
        ok("cast_product", "disp(4*double(1>0));", "4"),
        bad("large_mat", "s=load('large.mat');", "MAT level 5", r"load accepts MAT files up to 32065536 bytes\."),
        bad("text_load", "load('values.txt');", "MAT level 5", r"'values.txt' has no recognized MAT Level 5 header\..*"),
        ok("mat_roundtrip", "sample=3; save('values.mat','sample'); s=load('values.mat'); disp(s.sample);", "3"),
        bad("fprintf_unknown", "fprintf(94,'x');", "fprintf", r"fprintf received file identifier 94, which is not open in this session\."),
        bad("fprintf_readonly", "f=fopen('values.txt','r'); fprintf(f,'x');", "fprintf",
            r"fprintf received file identifier [0-9]+, which is open for reading\."),
        bad("fwrite_char", "f=fopen('temp.bin','w'); fwrite(f,'x','char');", "fwrite character precision or range",
            r"fwrite accepts character data as ASCII with uint8 precision\. Received precision 'char'\."),
        ok("write_file", "f=fopen('temp.bin','w'); fprintf(f,'x'); disp(fwrite(f,'y','uint8')); fclose(f);", "1"),
        bad("missing_savedir", "new_system('probeModel'); save_system('probeModel','absent/probeModel.slx');",
            "save_system destination", r"save_system requires an existing destination directory\..*absent'\."),
    ]
    cases.extend([
        bad("failed_fopen", "f=fopen('absent/words.bin','w'); fwrite(f,3,'double');","fwrite",
            r"fwrite received file identifier -1, which is not open in this session\."),
        bad("missing_file_identifier","fwrite();","fwrite",r"fwrite requires an open file identifier\."),
        bad("class_timeseries","disp(class(timeseries([1;2],[0;1])));","class",
            r"This class call requires an array\. Received timeseries\."),
        bad("formatted_assert","assert(true,'mismatch in %s','port');","assert",
            r"assert requires an array condition and accepts one optional message\..*"),
        ok("assert_plain","assert(true,'condition'); disp(1);","1"),
        bad("save_arguments","save_system('w','w.slx','inputs',3);","save_system",
            r"save_system accepts a model and an optional destination path here\."),
        bad("mfilename_no_flag","disp(mfilename());","mfilename",r"This batch entry supports mfilename.*"),
        ok("mfilename_in_file","p=mfilename('fullpath'); disp(isfolder(fileparts(p)));","1"),
        bad("fi_wrong_class_field","v=fi(2,1,8,0); disp(v.Unknown);","Unknown",
            r"Field 'Unknown' cannot be read on this embedded.fi value\."),
    ])
    workspace = """
m='feed';new_system(m);set_param(m,'FixedStep','1','StopTime','1','Solver','FixedStepDiscrete');
add_block('simulink/Sources/From Workspace',[m '/src'],'VariableName','stim','SampleTime','1',...
          'Interpolate','INTERP','ZeroCross','ZERO','OutputAfterFinalValue','Holding final value');
add_block('simulink/Sinks/Out1',[m '/y']);add_line(m,'src/1','y/1');
stim=timeseries(fi([1;2],1,8,0),[0;1]);EXTERNAL
out=sim(m);disp(out.yout.getElement(1).Values.Data(2));
"""
    for label, interp, zero, external, where, message in (
            ("workspace_interp","on","on","","src.Interpolate",r"From Workspace simulation requires Interpolate set to off\."),
            ("workspace_zero","off","off","","src.ZeroCross",r"From Workspace simulation requires ZeroCross set to on\."),
            ("workspace_dataset","off","on","ds=Simulink.SimulationData.Dataset; ds=ds.addElement(stim,'src'); set_param(m,'LoadExternalInput','on','ExternalInput','ds');",
             "src.Interpolate",r"From Workspace simulation requires Interpolate off and no external Dataset\."),
            ("workspace_ok","off","on","","","")):
        script=workspace.replace("INTERP",interp).replace("ZERO",zero).replace("EXTERNAL",external)
        cases.append(bad(label,script,where,message) if where else ok(label,script,"2"))
    for value, kind in (("int8(1)", "int8"), ("uint16(1)", "uint16"), ("1", "double"),
                        ("true", "logical"), ("'a'", "char"), ("struct()", "struct")):
        cases.append(bad("storage_" + kind, f"disp(storedInteger({value}));", "storedInteger",
                         rf"storedInteger requires a real fi input of at most 64 bits\. Received {kind}\."))
    for op in ("sqrt", "sin", "cos", "exp", "atan", "sign"):
        cases.append(bad("fi_" + op, f"disp({op}(fi(1,1,8,4)));", op,
                         rf"{op} requires one double array in this batch interface\. Received embedded.fi\."))
    cases.append(ok("double_sqrt", "disp(sqrt(4));", "2"))
    model = """
m='wave'; new_system(m);
set_param(m,'SolverType','Fixed-step','Solver','FixedStepDiscrete','FixedStep','1','StopTime','1');
add_block('simulink/Sources/In1',[m '/x'],'SampleTime','1','OutDataTypeStr','fixdt(1,8,0)');
add_block('simulink/Sinks/Out1',[m '/y']); add_line(m,'x/1','y/1');
ds=Simulink.SimulationData.Dataset; ds=ds.addElement(timeseries(DATA,[0;1]),'x');
set_param(m,'LoadExternalInput','on','ExternalInput','ds');
out=sim(m); disp(out.yout.getElement(1).Values.Data(2));
"""
    for data, kind in (("int8([1;2])", "int8"), ("[1;2]", "double")):
        cases.append(bad("input_" + kind, model.replace("DATA", data), "x.timeseries type",
                         rf"External timeseries data at 'x' requires fi or logical samples here\. Received {kind}\."))
    saved = model.replace("DATA","fi([1;2],1,8,0)") + "\nsave_system(m,'wave.slx');\n"
    cases.append(ok("save_valid",saved+"save_system(m,'wave.slx');","2"))
    cases.append(bad("changed_package",saved+"f=fopen('wave.slx','a'); fwrite(f,'x','uint8'); fclose(f); "
                     "save_system(m,'wave.slx');","save_system existing package",
                     r"The files at the destination do not match a flat-package manifest .*"))
    cases.append(ok("input_fi", model.replace("DATA", "fi([1;2],1,8,0)"), "2"))
    cases.append(bad("stop_grid", model.replace("'StopTime','1'", "'StopTime','1/3'").replace("DATA","fi([1;2],1,8,0)"),
                     "StopTime", r"StopTime 1/3 divided by input period 1 is 1/3, which is not an integer number of steps\."))
    cases.append(bad("clock_no_input", """
m='clk';new_system(m);set_param(m,'FixedStep','1','StopTime','2','Solver','FixedStepDiscrete');
add_block('simulink/Sources/Counter Free-Running',[m '/c'],'tsamp','1');
add_block('simulink/Sinks/Out1',[m '/y']); add_line(m,'c/1','y/1'); sim(m);
""", "input clock", r"This batch simulation cannot infer its input clock without a root input port\."))
    return cases


def graph_cases():
    def request(block, input_type=(1,16,15), word=1):
        s, w, f = input_type
        return dict(design=dict(blocks={"x":{"type":"Inport"}, "unit":block, "y":{"type":"Outport"}},
                                lines=[{"src":"x","dst":"unit"},{"src":"unit","dst":"y"}]),
                    inputs={"x":dict(s=s,wl=w,fl=f,ints=[word])}, nsteps=1)
    cases = []
    for kind in ("DiscreteFilter", "DiscreteTransferFcn"):
        cfg = dict(type=kind, FilterStructure="Direct form II", Numerator="[0.25 0.5 0.25]",
                   Denominator="[1 -0.6 0.2]", OutDataTypeStr="fixdt(1,24,18)", RndMeth="Nearest")
        types = {key+"DataTypeStr": f"fixdt(1,{w},{f})" for key,w,f in
                 (("State",24,18), ("NumCoef",16,14), ("DenCoef",16,14), ("NumProduct",40,32),
                  ("DenProduct",40,32), ("NumAccum",42,32), ("DenAccum",42,32))}
        cases.append(Case(kind + "_written", "fxgraph", request(dict(cfg, **types)),
                          "design.blocks.unit.DenAccumDataTypeStr",
                          kind + r" Direct form II cannot use this combination of input .* and written type settings "
                                 r"\(DenAccumDataTypeStr=.*StateDataTypeStr=.*\) in this configuration\."))
        cases.append(Case(kind + "_supported", "fxgraph", request({"type":kind, "Numerator":"[1]", "Denominator":"[1 -0.5]",
                              "OutDataTypeStr":"fixdt(1,16,15)"}), expected=[1] if kind=="DiscreteFilter" else [0]))
    sqrt = dict(type="Sqrt", Operator="rSqrt", RsqrtAlgorithmType="Newton-Raphson", OutDataTypeStr="fixdt(0,24,20)")
    cases.append(Case("reciprocal_sqrt", "fxgraph", request(sqrt, (0,16,12), 1024),
                      "design.blocks.unit.OutDataTypeStr",
                      r"Sqrt rSqrt with AlgorithmType Newton-Raphson: the output type fixdt\(0,24,20\) \(recorded: ufix8 / "
                      r"ufix16 / ufix32 and sfix16\) is not recorded \(recorded: intermediate 'Inherit: Inherit from input' .*\)"))
    cases.append(Case("square_root", "fxgraph", request(dict(sqrt,Operator="sqrt",RsqrtAlgorithmType="Exact"), (0,16,12),1024),
                      expected=[524288]))
    for label, table, storage, msg in (
        ("out_of_range","[0 1]","fixdt(1,16,15)",r"table value 1 is outside the representable range of fixdt\(1,16,15\)"),
        ("off_grid","[0 0.05]","fixdt(0,16,15)",""),
        ("on_grid","[0 0.5]","fixdt(0,16,15)",""),
    ):
        block = dict(type="DirectLookupND",NumberOfTableDimensions="1",Table=table,TableDataTypeStr=storage)
        cases.append(Case(label, "fxgraph", request(block,(0,8,0)), "design.blocks.unit.Table" if msg else "", msg,
                          expected=([1638] if label == "off_grid" else [16384]) if not msg else None))
    return cases


def make_slx(path, step, delay, *, mix=False, counter=False):
    # Minimal project-generated reader input: root -> downsample -> delay -> output.
    root = ET.Element("System")
    def block(kind, name, sid, **params):
        node = ET.SubElement(root, "Block", BlockType=kind, Name=name, SID=str(sid))
        for key, value in params.items():
            ET.SubElement(node, "P", Name=key).text = value
    block("Inport","x",1,SampleTime="1")
    if counter:
        block("Reference","counter",2,SourceBlock="simulink/Sources/Counter Free-Running",
              SourceType="Counter Free-Running",NumBits="3",tsamp="4")
    elif mix:
        block("Gain","clock",2,Gain="1",SampleTime="1")
    else:
        block("DownSample","down",2,DownsamplingFactor="8",InputProcessing="Elements as channels (sample based)",
              RateOptions="Allow multirate processing")
    block("UnitDelay","slow",3,SampleTime=delay)
    block("Outport","y",4)
    for sid in ((2,3) if counter else (1,2,3)):
        node=ET.SubElement(root, "Line")
        ET.SubElement(node,"P",Name="Src").text=f"{sid}#out:1"
        ET.SubElement(node,"P",Name="Dst").text=f"{sid+1}#in:1"
    with zipfile.ZipFile(path,"w") as model:
        for name, data in (("simulink/systems/system_root.xml",ET.tostring(root)),
                           ("simulink/configSet0.json",json.dumps({"SolverName":"FixedStepDiscrete","FixedStep":step}))):
            model.writestr(zipfile.ZipInfo(name), data)


def slx_cases():
    cases = []
    for step, delay in (("1","8"),("0.5","3")):
        cases.append(Case("slx_period_"+delay,"fxslx",(step,delay,{}),"slx:slow.SampleTime",
                          re.escape(f"The SLX reader cannot use the explicit UnitDelay period {delay} with model base step {float(step)} at this block."),"UNSUPPORTED_PARAM"))
    cases.extend([
        Case("slx_inherited","fxslx",("1","-1",{}),expected="Downsample/8"),
        Case("slx_base","fxslx",("1","1",{}),expected="Downsample/8"),
        Case("slx_expression","fxslx",("1","workspaceClock",{}),"slx:slow.SampleTime",
             r"the reader cannot resolve sample time 'workspaceClock' as a numeric period here","UNSUPPORTED_PARAM"),
        Case("slx_offset","fxslx",("1","[8 1]",{}),"slx:slow.SampleTime",
             r"sample time offset 1 \(only 0 is supported\)","UNSUPPORTED_PARAM"),
        Case("slx_auto_mixed","fxslx",("auto","8",{"mix":True}),"model",
             r"several sample times \[1.0, 8.0\] with no fixed base step: this reader cannot combine them here"),
        Case("slx_counter","fxslx",("auto","1",{"counter":True}),"model",
             r"several sample times \[1.0, 4.0\] include a counter's tsamp: this reader cannot combine those clocks in this configuration"),
    ])
    return cases


def run_case(case, tree, wd):
    env = dict(os.environ, FXSIM_ROOT=str(tree), PYTHONDONTWRITEBYTECODE="1")
    if case.entry == "batch":
        (wd/"probe.m").write_text(case.request+"\n")
        (wd/"zeroarg.m").write_text("function y=zeroarg()\ny=11;\nend\n")
        (wd/"needone.m").write_text("function y=needone(missingArg)\ny=missingArg;\nend\n")
        if case.name=="large_mat":
            with (wd/"large.mat").open("wb") as stream:
                stream.truncate(32065537)
        (wd/"values.txt").write_text("1 2 3\n")
        run = subprocess.run([sys.executable,"-B",str(tree/"fxsim-matlab"),"-batch","run('probe.m')"],
                             cwd=wd,env=env,capture_output=True,text=True,timeout=60)
        if run.returncode:
            d=json.loads(run.stderr.splitlines()[-1])
            assert d["file"]=="probe.m" or case.name=="bare_resolved_function_error" and d["file"]=="needone.m", d
            assert type(d["line"]) is int and d["line"] >= 1, d
            # Both the human-facing and structured diagnostics must carry the specific reason.
            assert any(d["message"] in line for line in run.stderr.splitlines()[:-1]), d
            return {"status":"error", "exit":run.returncode, "stdout":run.stdout, **d}
        return dict(status="ok",exit=0,value=run.stdout.strip())
    if case.entry=="solver":
        # Test the grid predicate directly at the step cap, without allocating millions of samples.
        code = """
from fractions import Fraction
from fxsim._backend import FxError
from fxsim._mbuild import State
import json, sys
try:
    step=State('model').grid_step({}, {'metrics':{}}, Fraction(1), Fraction(sys.argv[1]))
    print(json.dumps({'status':'ok','value':str(step)}))
except FxError as error:
    print(json.dumps({'status':'error',**error.detail}))
    sys.exit(1)
"""
        run=subprocess.run([sys.executable,"-B","-c",code,case.request],cwd=tree,env=env,
                           capture_output=True,text=True,timeout=30)
        return dict(exit=run.returncode,**json.loads(run.stdout))
    request=case.request
    if case.entry=="fxslx":
        step, delay, options = case.request
        path=wd/"model.slx"
        make_slx(path,step,delay,**options)
        request={"op":"read","path":path.relative_to(tree).as_posix()}
    run=subprocess.run([sys.executable,"-B",str(tree/"engine"/case.entry)], input=json.dumps(request),
                       cwd=wd,env=env,capture_output=True,text=True,timeout=60)
    reply=json.loads(run.stdout)
    if reply["status"]=="error":
        return dict(exit=run.returncode,**reply)
    if case.entry=="fxslx":
        down=reply["design"]["blocks"]["down"]
        return dict(status="ok",exit=run.returncode,value=down["type"]+"/"+down["DownsamplingFactor"],
                    design=reply["design"])
    return dict(status="ok",exit=run.returncode,value=reply["outputs"]["y"]["ints"],
                outputs=reply["outputs"],compiled_types=reply["compiled_types"])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree",type=Path,default=Path(__file__).resolve().parents[2])
    parser.add_argument("--record",type=Path,help="Write the structured observations to this file (for comparing two trees).")
    args=parser.parse_args()
    cases=batch_cases()+graph_cases()+slx_cases()
    cases += [
        Case("compiled_grid_fraction","solver","5/3","StopTime",
             r"StopTime 5/3 divided by solver step 1 is 5/3, which is not an integer number of steps\."),
        Case("compiled_grid_cap","solver","2000000","StopTime",
             r"StopTime requires 2000000 solver steps\. The limit is 1999999\."),
        Case("compiled_grid_last","solver","1999999",expected="1"),
    ]
    observations={}
    failed=[]
    with tempfile.TemporaryDirectory() as tmp:
        tree=Path(tmp)/"product"
        shutil.copytree(args.tree,tree,ignore=shutil.ignore_patterns(".git","runs","__pycache__"))
        # test-only: prepare checked-hash bytecode in the copy once (an edited source is never served from it), so the
        # many tool launches below do not each compile the same sources again
        subprocess.run([sys.executable,"-m","compileall","-q","--invalidation-mode","checked-hash","engine","ref","fxsim"],
                       cwd=tree,capture_output=True)
        for case in cases:
            wd=tree/"work"/case.name
            wd.mkdir(parents=True)
            try:
                obs=run_case(case,tree,wd)
                observations[case.name]=obs
                if case.where:
                    assert (obs["status"],obs["code"],obs["where"])==("error",case.code,case.where),obs
                    assert re.fullmatch(case.pattern,obs["message"]),obs["message"]
                    if case.entry=="batch":
                        assert obs["exit"]==1,obs
                    if case.name in ("dynamic_read","unbound_local"):
                        assert obs["line"]==3,obs
                else:
                    assert obs["status"]=="ok" and obs["exit"]==0 and obs["value"]==case.expected,obs
            except Exception as exc:
                print(f"FAIL {case.name}: {exc}",flush=True)
                failed.append(case.name)
    if args.record:
        args.record.write_text(json.dumps(observations,indent=2,sort_keys=True)+"\n")
    print(f"{len(cases)-len(failed)}/{len(cases)} passed")
    return int(bool(failed))


if __name__=="__main__":
    sys.exit(main())

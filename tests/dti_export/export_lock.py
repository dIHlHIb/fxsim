"""Generate open packages and check physical widths, element/part identities, CLI metadata and file digests."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from dti_grid import directed, expected, signal


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(f):
    return json.loads(f.read_text())


def save(f,obj):
    f.write_text(json.dumps(obj,indent=2,sort_keys=True)+"\n")


def ports(kinds):
    blocks, lines, inputs = {}, [], {}
    for idx, kind in enumerate(kinds,1):
        y = "y"+str(idx)
        x = "u"+str(idx)
        blocks[x]=dict(type="Inport",SampleTime="1")
        blocks[y]=dict(type="Outport",Port=str(idx))
        t=(1,16,6)
        v=[-17,0,29,18,-3,1]
        if kind in ("complex","zero_imag"):
            imag, z = "v"+str(idx), "z"+str(idx)
            blocks[imag]=dict(type="Inport",SampleTime="1")
            blocks[z]=dict(type="RealImagToComplex")
            inputs[x]=signal(t,v)
            inputs[imag]=signal(t,[0]*len(v) if kind=="zero_imag" else list(reversed(v)))
            lines.extend([dict(src=x,dst=z),dict(src=imag,dst=z,dport=2),dict(src=z,dst=y)])
        elif isinstance(kind,int):
            blocks[x]["PortDimensions"]=str(kind)
            for j in range(1,kind+1):
                inputs[x+"["+str(j)+"]"]=signal(t,[n*j for n in v])
            lines.append(dict(src=x,dst=y))
        else:
            inputs[x]=signal(t,v)
            lines.append(dict(src=x,dst=y))
    return dict(design=dict(blocks=blocks,lines=lines),inputs=inputs,nsteps=6)


def specs():
    for name,kinds in (("real",["real"]),("vector",[3]),("complex",["complex"]),("zeroimag",["zero_imag"]),
                       ("mixed",[2,"complex","real"]),("second",["real","zero_imag"]),("twocx",["complex","complex"])):
        yield name,ports(kinds),[(k if isinstance(k,int) else 1, k in ("complex","zero_imag")) for k in kinds],None
    for name,q in directed():
        # A separate-period DTI has a documented export refusal. Exercise it in the simulation grid.
        if name not in ("period","accum"):
            yield "dt_"+name,q,[(1,False)],expected(q)[1]


def contract(io,mf,shape):
    assert len(mf["outputs"])==io["root_outputs"]==len(shape)
    parts=defaultdict(list)
    for o in io["outputs"]:
        parts[o["index"]].append(o)
    for i,(width,is_complex) in enumerate(shape,1):
        entries=parts[i]
        summary=mf["outputs"][i-1]
        assert summary["width"]==width, (i,summary["width"],width)
        want={(j,p) for j in range(1,width+1) for p in (("re","im") if is_complex else ("",))}
        assert len(entries)==len(want) and {(x["element"],x["part"]) for x in entries}==want
        for row in entries:
            assert row["width"]==width and row["root_block"]==summary["root_block"] and row["port"]==summary["port"]
            assert len(row["t"])==summary["samples"]


def run(tree,dest):
    plans=[]
    dest.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix="width_regression_",dir=tree) as temp:
        for name,q,shape,trace in specs():
            model="probe_"+name
            folder=Path(temp)/model
            result=subprocess.run([tree/"engine/fxexport"],input=json.dumps(dict(q,name=model,out=str(folder))),
                                  text=True,capture_output=True,timeout=90)
            out=json.loads(result.stdout)
            assert out["status"]=="ok", (name,out)
            mf=read(folder/"manifest.json")
            io=read(folder/(model+"_io.json"))
            assert mf["outputs"]==out["outputs"]
            for f,h in mf["files"].items():
                assert sha(folder/f)==h
            contract(io,mf,shape)
            if trace is not None:
                assert [int(n) for n in io["outputs"][0]["ints"]]==trace, name
            def add_case(case, verdict, reason="", field="", bad_index=None):
                target=dest/case
                shutil.copytree(folder,target,dirs_exist_ok=True)
                mf2=read(target/"manifest.json")
                if bad_index is not None:
                    if field=="missing":
                        del mf2["outputs"][bad_index]["width"]
                    else:
                        mf2["outputs"][bad_index]["width"]+=1
                    save(target/"manifest.json",mf2)
                elif field=="missing_part":
                    io2=read(target/(model+"_io.json"))
                    io2["outputs"].pop()
                    save(target/(model+"_io.json"),io2)
                    mf2["files"][model+"_io.json"]=sha(target/(model+"_io.json"))
                    save(target/"manifest.json",mf2)
                plans.append(dict(case_id=case,model=model,verdict=verdict,reason=reason,
                                  port=mf["outputs"][bad_index]["port"] if bad_index is not None else "",
                                  manifest=sha(target/"manifest.json"),entries=len(io["outputs"]),
                                  words=sum(len(o["t"]) for o in io["outputs"])))
            add_case(name,"PASS")
            if name in ("complex","vector","mixed","second"):
                idx=1 if name in ("mixed","second") else 0
                add_case(name+"_badwidth","FAIL","MANIFEST_OUTPUT_MISMATCH","width",idx)
            if name=="complex":
                add_case(name+"_nowidth","FAIL","MANIFEST_OUTPUT_MISMATCH","missing",0)
                add_case(name+"_incomplete","FAIL","IO_INCOMPLETE","missing_part")
    save(dest/"plan.json",plans)
    print("Verified",len(plans),"package fixtures including",sum(p["verdict"]=="FAIL" for p in plans),"negative controls")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("tree",type=Path)
    p.add_argument("packages",type=Path)
    a=p.parse_args()
    run(a.tree.resolve(),a.packages.resolve())

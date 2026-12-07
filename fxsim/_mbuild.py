"""Flat model state and MATLAB data/logging adaptation around the engine core."""
import re
import math
from dataclasses import dataclass, field
import struct
from fractions import Fraction
from pathlib import Path

from engine import fxnum
from . import _model as api
from ._mparse import Parser
from ._backend import FxError, core, gate, operation, options, root
from ._fixed import numerictype
from ._marray import Array, LIMIT, integer, need, scalar

def binary64(value, where):
    """The double a facade time value evaluates to: the engine reports compiled clocks and the horizon as exact
    binary64 values, so a facade step or clock is compared with them only after the same rounding. A ratio a/b is
    evaluated as fl(a)/fl(b), as the engine and the MATLAB evaluator do; an exact rational rounds once."""
    try:
        if isinstance(value, str):
            text = value.strip()
            if "/" in text:
                a, b = text.split("/")
                return Fraction(float(a) / float(b))
            return Fraction(float(text))
        return Fraction(float(value))
    except (ValueError, ZeroDivisionError, OverflowError):
        raise FxError("UNSUPPORTED", where, f"{value!r} has no finite binary64 value.")


def output_times(row, count, period, solver):
    if row.get("period") == "constant":
        need(count == 1 and row.get("t") == ["0"], "constant output time grid")
        return (0.0,)
    clock = binary64(Fraction(row.get("period", period)), "output sample period")
    offset = Fraction(row.get("offset", 0))
    step = binary64(solver, "FixedStep")
    need(clock > 0 and (clock / step).denominator == 1, "output sample period")
    need(0 <= offset < clock and (offset / step).denominator == 1, "output sample offset")
    if "t" in row:
        need(len(row["t"]) == count, "output sample count")
        # the engine reports MATLAB stamps: fl(fl(o) + fl(k * fl(h))) 
        need(all(float(Fraction(stamp)) == float(offset) + i * float(clock) for i, stamp in enumerate(row["t"])),
             "irregular output sample time")
    # MATLAB logs are indexed by the port hit count. tout has its own solver grid.
    return tuple(float(offset) + i * float(clock) for i in range(count))


IN = "simulink/Sources/In1"
OUT = "simulink/Sinks/Out1"
FROM = "simulink/Sources/From Workspace"
ADD = "simulink/Math Operations/Add"
SUM = "simulink/Math Operations/Sum"
DT = re.compile(r"fixdt\(\s*([01])\s*,\s*(\d+)\s*,\s*(-?\d+)\s*\)")
ONOFF = ("on","off")
CONFIG = {"SolverType":("Fixed-step",),"Solver":("FixedStepDiscrete",),"SolverMode":("SingleTasking",),"StartTime":("0",),
          "SaveFormat":("Dataset",),"SaveOutput":ONOFF,"SaveTime":ONOFF,"SaveState":("off",),
          "ReturnWorkspaceOutputs":("on",),"SignalLogging":ONOFF,"SignalLoggingName":("logsout",),
          "OutputSaveName":("yout",),"TimeSaveName":("tout",),"LoadExternalInput":ONOFF,
          "MinMaxOverflowLogging":("UseLocalSettings",),"DataTypeOverride":("UseLocalSettings",)}
DEFAULT = {"FixedStep":"auto","StopTime":"10.0","StartTime":"0.0","SaveFormat":"Dataset","SaveOutput":"on","SaveTime":"on",
           "SignalLogging":"on","OutputSaveName":"yout","TimeSaveName":"tout","SignalLoggingName":"logsout",
           "LoadExternalInput":"off"}


@dataclass(frozen=True)
class Series:
    Data: Array
    Time: Array


@dataclass(frozen=True)
class Dataset:
    elements: tuple = ()

    def get(self,key):
        if isinstance(key,str):
            match=[e for e in self.elements if e["Name"]==key]
            need(len(match)==1,"Dataset.getElement",f"No unique logged signal named {key!r}")
            return match[0]
        i=integer(key)
        need(1<=i<=len(self.elements),"Dataset.getElement index")
        return self.elements[i-1]


class SimOutput(dict):
    """Named workspace variables returned from sim."""


class UnresolvedRootClock(FxError):
    """Simulation cannot propagate an inherited root clock across this path."""


@dataclass(frozen=True)
class Port:
    path: str
    number: int


INVALID_SETTING = "Simulink:Parameters:InvParamSetting"
INVALID_TYPE = "SimulinkBlock:Foundation:UdtInvalidValue"


def reject_parameter(key, reason, identity=INVALID_SETTING):
    raise FxError("NATIVE_REJECTION", key, reason, native_id=identity)


def output_type(source, raw):
    key = "OutDataTypeStr"
    need(isinstance(raw, str), key, "Specify the output type as text.")
    text = raw.strip()
    if text.startswith("Inherit:"):
        common = {"Inherit: Inherit via internal rule", "Inherit: Inherit via back propagation"}
        choices = ({"Inherit: Same as input"} if source.endswith("/Gain") else
                   {"Inherit: Same as first input", "Inherit: Same as accumulator"})
        if text not in common | choices:
            reject_parameter(key, "Invalid output type inheritance option for this block.", INVALID_TYPE)
    elif text.lower().startswith("inherit:") or text.startswith("<"):
        reject_parameter(key, "Invalid output type expression.")
    elif not text or text == "boolean":
        reject_parameter(key, "The block requires a numeric output type.", INVALID_TYPE)
    elif re.match(r"fixdt\s*\(", text, re.I):
        if not fxnum._balanced(text):
            reject_parameter(key, "Unbalanced data type expression.", INVALID_TYPE)
        parser = Parser(text)
        expr = parser.expr()
        if (parser.t.s != "<EOF>" or expr[0] != "apply" or expr[1][0] != "var"
                or expr[1][1].lower() != "fixdt" or not expr[3]):
            reject_parameter(key, "Expected a single fixdt call with arguments.", INVALID_TYPE)
    return text


def dialog_value(key, text):
    need(isinstance(text, str), key, "Specify a numeric expression as text.")
    if not text.strip():
        reject_parameter(key, "A parameter value is required.")
    if fxnum._NUM_RE.fullmatch(text.strip()):
        return float(text)
    value = fxnum._arith_value(text)
    if isinstance(value, tuple) and len(value) == len(value[0]) == 1:
        return value[0][0]
    return value


def check_delay(text):
    key = "DelayLength"
    value = dialog_value(key, text)
    if value is None:
        # An unresolved name may be supplied when the model is compiled.
        if api.ID.fullmatch(text.strip()):
            return
        decoded = core(root()).matlab_int_expr(text)
        need(decoded is not None and decoded[1] != "logical", key, "Cannot validate this delay length expression.")
        value = decoded[0]
    if isinstance(value, tuple) or not (0 <= value <= 2147483647 and int(value) == value):
        reject_parameter(key, "Delay length must be a real scalar integer from 0 to 2147483647.",
                         "SimulinkBlocks:Delay:ParameterDelayLengthIsInvalid")


def check_saturation(limits):
    values = {}
    invalid = []
    for key, forbidden in (("UpperLimit", -math.inf), ("LowerLimit", math.inf)):
        value = dialog_value(key, limits[key])
        if value is None:
            need(api.ID.fullmatch(limits[key].strip()), key, "Cannot validate this limit expression.")
            continue
        values[key] = value if isinstance(value, tuple) else ((value,),)
        if any(math.isnan(x) or x == forbidden for row in values[key] for x in row):
            invalid.append(key)
    if len(invalid) == 2:
        reject_parameter("Saturation limits", "Both limits contain invalid values.", "MATLAB:MException:MultipleErrors")
    if invalid:
        reject_parameter(invalid[0], "Invalid infinite or NaN saturation bound.")
    if len(values) == 2:
        upper, lower = values["UpperLimit"], values["LowerLimit"]
        uh, uw = len(upper), len(upper[0])
        lh, lw = len(lower), len(lower[0])
        need((uh,uw) == (lh,lw) or (1,1) in ((uh,uw),(lh,lw)),
             "Saturation limits", "Only equal shapes and scalar expansion are supported.")
        if any(upper[i % uh][j % uw] < lower[i % lh][j % lw]
               for i in range(max(uh,lh)) for j in range(max(uw,lw))):
            reject_parameter("Saturation limits", "Every upper limit must be at least its lower limit.",
                             "Simulink:dialog:ParameterCrossValidationFailure")


@dataclass
class State:
    name: str
    settings: dict = field(default_factory=dict)
    blocks: dict = field(default_factory=dict)
    logs: dict = field(default_factory=dict)
    path: Path = None
    dirty: bool = True
    package_graph: dict = None

    def configure(self,opts):
        if self.package_graph is not None:
            for key in ("FixedStep", "SolverMode", "SolverType", "Solver"):
                need(key not in opts or opts[key] == self.settings[key], key, "The export package solver is fixed.")
        for key,v in opts.items():
            if key in ("StopTime","FixedStep"):
                if not isinstance(v, str):
                    raise FxError("BAD_PARAM", key, f"{key} requires a text value.")
                need((key=="FixedStep" and v=="auto" or
                     re.fullmatch(r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?(?:/[1-9][0-9]*)?",v)
                     and (api.rational(v,key)>0 or key=="StopTime" and api.rational(v,key)==0)),key,v)
            elif key=="ExternalInput":
                need(isinstance(v,str) and api.ID.fullmatch(v),key)
            else:
                need(key in CONFIG and v in CONFIG[key],key,f"{key}={v!r} not supported by fxsim")
        self.settings.update(opts)
        self.dirty=True

    def edit(self,path,opts,source=None):
        local=path.partition("/")[2]
        old=self.blocks.get(local)
        if source is None:
            need(old is not None,path)
            source=old["source"]
        opts = dict(opts)
        if "RndMeth" in opts:
            modes = ("Ceiling", "Convergent", "Floor", "Nearest", "Round", "Simplest", "Zero")
            opts["RndMeth"] = next((v for v in modes if v.casefold() == str(opts["RndMeth"]).casefold()), None)
            need(opts["RndMeth"] is not None, "RndMeth")
        if "SaturateOnIntegerOverflow" in opts:
            switch = {"yes":"on","on":"on","no":"off","off":"off"}
            value = str(opts["SaturateOnIntegerOverflow"]).lower()
            need(value in switch, "SaturateOnIntegerOverflow")
            opts["SaturateOnIntegerOverflow"] = switch[value]
        if source == "simulink/Math Operations/Gain" and "Gain" in opts:
            gain = opts["Gain"]
            need(isinstance(gain, str), "Gain", "Specify the gain as text.")
            if not fxnum._balanced(gain):
                need(not any(c in gain for c in "'\"%"), "Gain",
                     "Cannot validate quoted or commented gain expressions with unmatched delimiters.")
                reject_parameter("Gain", "The brackets in the gain expression must match.")
            if not gain.strip():
                reject_parameter("Gain", "A gain expression is required.")
        if source in ("simulink/Math Operations/Gain", SUM) and "OutDataTypeStr" in opts:
            opts["OutDataTypeStr"] = output_type(source, opts["OutDataTypeStr"])
        if source in (SUM, ADD) and "Inputs" in opts:
            value = str(opts["Inputs"])
            need(re.fullmatch(r"[1-9][0-9]*",value) or re.fullmatch(r"[|+-]+",value) and value.strip("|"), "Inputs")
        if source == "simulink/Discrete/Delay" and "DelayLength" in opts:
            check_delay(opts["DelayLength"])
        if source == "simulink/Signal Routing/Switch" and "Criteria" in opts:
            need(opts["Criteria"] in ("u2 > Threshold","u2 >= Threshold","u2 ~= 0"), "Criteria")
        if source == "simulink/Discontinuities/Saturation" and {"UpperLimit","LowerLimit"} & opts.keys():
            limits = {**api.DEFAULTS["Saturation"], **(old["params"] if old else {}), **opts}
            check_saturation(limits)
        backend = IN if source==FROM else SUM if source==ADD else source
        if backend not in api.CATALOG:
            raise FxError("UNKNOWN_BLOCK_TYPE",source,f"No block named '{source}' in the fxsim library catalog.")
        p=dict(opts)
        if "Position" in p:
            pos=p.pop("Position")
            need(isinstance(pos,Array) and (pos.rows,pos.cols)==(1,4)
                 and all(isinstance(v,float) and v.is_integer() for v in pos.data), "Position")
            opts=dict(opts,Position=[int(v) for v in pos.data])
        if source==FROM:
            recorded = api.CATALOG[FROM]["defaults"]
            need(set(p) <= recorded.keys() and all(isinstance(v,str) for v in p.values()),source)
            # The graph adapter supplies only type and period to its synthetic Inport.
            p = {k:v for k,v in p.items() if k in ("SampleTime","OutDataTypeStr")}
            # Mixed root external-input ports and internal workspace sources have
            # different port-number domains; never collapse them into one list.
            need(not any(b["source"]==IN for b in self.blocks.values()),"mixed root sources")
        elif source==IN:
            need(not any(b["source"]==FROM for b in self.blocks.values()),"mixed root sources")
        if old is None or not self.blocks.get(local):
            if source==ADD:
                p.setdefault("IconShape","rectangular")
                p.setdefault("Inputs","++")
            api.add_block(backend,path,**p)
            self.blocks[local]={"source":source,"params":{}}
        else:
            api.set_param(path,**p)
        self.blocks[local]["params"].update(opts)
        if "Port" in opts:
            model = api.model(self.name)
            for n in model.ports(model.blocks[local]["type"]):
                self.blocks[n]["params"]["Port"] = model.blocks[n]["Port"]
        self.dirty=True

    def get(self,path,key):
        if path==self.name:
            if key=="Name":return self.name
            if key in self.settings:
                return self.settings[key]
            need(key in DEFAULT,key)
            return DEFAULT[key]
        n=path.partition("/")[2]
        need(n in self.blocks,path)
        b=self.blocks[n]
        if key=="PortHandles":
            # One-output blocks only; multi-output sampling must use explicit ports.
            need(b["source"]!=OUT and api.model(self.name).blocks[n]["type"] not in ("HDLNCO",),"PortHandles")
            return {"Outport":Port(path,1)}
        if key in b["params"]:
            v=b["params"][key]
            return Array(1,4,tuple(map(float,v))) if key=="Position" else v
        if b["source"] in (SUM,ADD) and key=="IconShape":
            return "round" if b["source"]==SUM else "rectangular"
        if b["source"]==FROM:
            if key in api.CATALOG[FROM]["defaults"]:
                return api.CATALOG[FROM]["defaults"][key]
            need(key=="Name",key)
        return api.get_param(path,key)

    def connect(self,source,dest,args):
        m=api.model(self.name)
        for endpoint,is_output in ((source,True),(dest,False)):
            match=re.fullmatch(r"([^/]+)/([1-9][0-9]*)",endpoint) if isinstance(endpoint,str) else None
            if not match or match[1] not in m.blocks:
                raise FxError("BAD_CONNECTION",str(endpoint),"Expected an existing block/port")
            b=m.blocks[match[1]]
            kind=b["type"]
            entry=api.CATALOG[m.sources[match[1]]]
            b={**entry["defaults"], **b}
            layout = api.structural_ports(entry, b, match[1])
            if layout is not None:
                ports = layout[1 if is_output else 0]
            elif is_output:
                ports=entry["outputs"]
                if kind=="ComplexToRealImag":
                    ports=2 if b["Output"]=="Real and imag" else 1
                if kind=="HDLFIFO":
                    ports=1+sum(b[k]=="on" for k in ("show_empty","show_full","show_num"))
                if kind=="HDLNCO":
                    ports=2+int(b.get("Waveform")=="Sine and cosine")+int(b.get("PhasePort")=="on")
            else:
                ports=entry["inputs"]
                if kind in ("BitConcat","Concatenate"):
                    count=b["numInputs" if kind=="BitConcat" else "NumInputs"]
                    need(count.isdecimal(),kind+" input count")
                    ports=int(count)
                if kind=="MultiportSwitch" and b["Inputs"].isdecimal():
                    ports=int(b["Inputs"])+1+int(b["DataPortForDefault"]=="Additional data port")
                if kind=="RealImagToComplex":
                    ports=2 if b["Input"]=="Real and imag" else 1
                if kind=="Trigonometry":
                    ports=2 if b.get("Operator")=="atan2" else 1
                if kind=="HDLFIFO":
                    ports=3+int(b["rst_port"]=="on")
                if kind == "RelationalOperator":
                    ports = 1 if b.get("Operator") in ("isInf","isNaN","isFinite") else 2
                if kind == "LogicalOperator":
                    need(b.get("Operator") == "NOT" or b["Inputs"].isdecimal(), kind+".Inputs")
                    ports = 1 if b.get("Operator") == "NOT" else int(b["Inputs"])
                if kind in ("Sum","Product","MinMax"):
                    desc=b.get("Inputs",api.DEFAULTS.get(kind,{}).get("Inputs","2"))
                    ports=int(desc) if desc.isdecimal() else len(desc.replace("|",""))
                if kind == "DiscreteFir" and b.get("CoefSource") == "Input port":
                    ports = 2
                if kind=="ShiftArithmetic" and b.get("BitShiftNumberSource")=="Input port":
                    ports=2
                if kind=="Delay":
                    ports=1+int(b.get("DelayLengthSource")=="Input port")+int(b.get("ShowEnablePort")=="on")+int(b.get("InitialConditionSource")=="Input port")+int(b.get("ExternalReset","None")!="None")
                if kind=="HDLNCO":
                    ports=1+int(b.get("ResetAction")=="on")+sum(b.get(k)=="Input port" for k in ("PhaseIncrementSource","PhaseOffsetSource","DitherSource"))
            if int(match[2])>ports:
                raise FxError("BAD_CONNECTION",endpoint,"Port is absent or outside the supported block configuration")
        api.add_line(self.name,source,dest,*args)

    def log(self,port,opts):
        for k,v in opts.items():
            need(k in ("DataLogging","DataLoggingNameMode","DataLoggingName"),k)
            need(isinstance(v,str) and (v in ONOFF if k=="DataLogging" else
                 v=="Custom" if k=="DataLoggingNameMode" else bool(v)),k)
        self.logs.setdefault(port.path.split("/")[1],{}).update(opts)
        self.dirty=True

    def require_model_clock(self, *, structural=False):
        roots = api.model(self.name).ports("Inport")
        if roots:
            for name in roots:
                try:
                    self.root_clock(name)
                except UnresolvedRootClock as error:
                    if not (structural and self.can_save_clock(error)):
                        raise
        elif self.settings.get("FixedStep","auto") == "auto":
            clocks = [str(b["params"].get(k,"-1")).strip().lower() for b in self.blocks.values()
                      for k in ("SampleTime","tsamp","samptime","CountSampTime","OutPortSampleTime")]
            need(any(t not in ("-1","inf","") for t in clocks), "FixedStep",
                 "Set a positive model FixedStep or an explicit discrete sample time.")

    def can_save_clock(self, error):
        return isinstance(error, UnresolvedRootClock) and self.settings.get("FixedStep", "auto") != "auto"

    def root_clock(self, name):
        source = self.blocks[name]
        period = source["params"].get("SampleTime", "-1")
        if str(period).strip() == "-1":
            step = self.settings.get("FixedStep", "auto")
            hint = "Set an explicit Inport SampleTime or a positive model FixedStep."
            need(source["source"] == IN, name + ".SampleTime", "Specify the workspace source SampleTime.")
            # Along a plain single-rate signal path a unique written period
            # constrains its inherited root. Rate-changing blocks require an
            # explicit boundary clock until their back-propagation is supported.
            adjacent = {n: set() for n in self.blocks}
            for edge in api.model(self.name).lines:
                a, b = edge["src"], edge["dst"]
                adjacent[a].add(b)
                adjacent[b].add(a)
            pending, seen, clocks = [name], set(), set()
            while pending:
                n = pending.pop()
                if n in seen:
                    continue
                seen.add(n)
                pending.extend(adjacent[n] - seen)
                block = self.blocks[n]
                kind = api.CATALOG.get(block["source"], {}).get("kind")
                single_rate_fir = (kind == "DiscreteFir" and step != "auto" and
                                   block["params"].get("InputProcessing", "Elements as channels (sample based)")
                                   == "Elements as channels (sample based)")
                if kind not in ("Inport", "Outport", "UnitDelay", "Delay", "Gain", "Sum",
                                "Product", "DataTypeConversion", "Saturation") and block["source"] != ADD and not single_rate_fir:
                    raise UnresolvedRootClock("UNSUPPORTED", name + ".SampleTime",
                                              "Set an explicit Inport SampleTime for this clock path.")
                value = str(block["params"].get("SampleTime","-1")).strip()
                if value != "-1":
                    clock, phase = api.clock(value)
                    need(clock > 0 and not phase, name + ".SampleTime", hint)
                    clocks.add(clock)
            need(len(clocks) <= 1, name + ".SampleTime", hint)
            if clocks:
                return clocks.pop(), Fraction(0)
            need(step != "auto", name + ".SampleTime / FixedStep", hint)
            period = step
        return api.clock(period)

    def check_workspace_simulation(self,name):
        opts = self.blocks[name]["params"]
        need(opts.get("Interpolate")=="off",name+".Interpolate",
             "From Workspace simulation requires Interpolate set to off.")
        need(api.ID.fullmatch(str(opts.get("VariableName",""))),name+".VariableName")
        final_value = opts.get("OutputAfterFinalValue", api.CATALOG[FROM]["defaults"]["OutputAfterFinalValue"])
        if final_value not in ("Holding final value", "Setting to zero"):
            raise FxError("UNSUPPORTED_WORKSPACE_FINAL_VALUE", name + ".OutputAfterFinalValue",
                          "With Interpolate off, set OutputAfterFinalValue to Holding final value or Setting to zero.")
        need(opts.get("ZeroCross","on")=="on",name+".ZeroCross",
             "From Workspace simulation requires ZeroCross set to on.")

    def inputs(self,workspace,saving=False):
        need(self.settings.get("Solver")=="FixedStepDiscrete","Solver","Select the supported FixedStepDiscrete solver")
        m=api.model(self.name)
        ports=m.ports("Inport")
        cfg={**DEFAULT,**self.settings}
        stop=api.rational(cfg["StopTime"], "StopTime")
        dataset=None
        if cfg["LoadExternalInput"]=="on":
            external = cfg.get("ExternalInput")
            if not saving and external and external not in workspace:
                raise FxError("NATIVE_REJECTION", "sim.ExternalInput",
                              f"Cannot resolve {external!r} in the base workspace.",
                              native_id="MATLAB:MException:MultipleErrors")
            dataset=workspace.get(external)
            need(isinstance(dataset,Dataset) and len(dataset.elements)==len(ports),"ExternalInput")
        data={}
        synthetic=[]
        periods=set()
        for i,n in enumerate(ports):
            b=self.blocks[n]
            opts=b["params"]
            series=dataset.elements[i]["Values"] if dataset else None
            if b["source"]==FROM:
                self.check_workspace_simulation(n)
                need(dataset is None and opts.get("Interpolate")=="off",n+".Interpolate",
                     "From Workspace simulation requires Interpolate off and no external Dataset.")
                var=opts.get("VariableName")
                need(var,n+".VariableName")
                series=workspace.get(var)
                if series is None:
                    need(saving,var,"Workspace timeseries is missing")
                    synthetic.append(n)
            if series is not None:
                need(isinstance(series,Series),n+".timeseries")
            dt,offset=self.root_clock(n)
            need(offset==0,n+".SampleTime offset")
            need(dt>0 and 0<=stop/dt<LIMIT,n+".SampleTime")
            periods.add(dt)
            count=int(stop/dt)+1
            if series:
                t=series.Time.data
                x=series.Data
                need(x.cols==1 and series.Time.cols==1 and len(x.data)==len(t)
                     and all(v in (float(j*dt), j*float(dt)) for j,v in enumerate(t)),n+".timeseries grid")
                if len(t)<count:
                    need(len(t)>0 and (b["source"]==FROM or self.package_graph is not None),n+".input horizon")
                    fill=0 if self.package_graph is not None or opts.get("OutputAfterFinalValue")=="Setting to zero" else x.data[-1]
                else:
                    fill=0
                codes=list(x.data[:count])+[fill]*max(0,count-len(t))
                if x.kind=="logical":
                    data[n]=dict(type="boolean",ints=list(map(int,codes)))
                elif x.kind == "double" and opts.get("OutDataTypeStr", "").strip() == "double":
                    need(all(isinstance(v, (int, float)) for v in codes), n+".timeseries type",
                         "A real double Inport requires scalar real double samples.")
                    data[n] = dict(type="double", hex=[struct.pack(">d", v).hex() for v in codes])
                else:
                    need(isinstance(x.kind,numerictype),n+".timeseries type",
                         f"External timeseries data at {n!r} requires fi or logical samples here. Received {x.kind}.")
                    data[n]=dict(x.kind.record(),ints=codes)
            else:
                typ=opts.get("OutDataTypeStr","")
                if typ=="boolean":
                    data[n]=dict(type="boolean",ints=[0]*count)
                else:
                    mt=DT.fullmatch(typ)
                    need(mt,n+".OutDataTypeStr","Explicit root type required for zero input")
                    data[n]=dict(numerictype(*map(int,mt.groups())).record(),ints=[0]*count)
        if not periods:
            raise FxError("UNSUPPORTED", "input clock", "This batch simulation cannot infer its input clock "
                                                       "without a root input port.")
        need(len(periods)==1,"input clock","One common positive root sample clock is required")
        dt=periods.pop()
        step=self.settings.get("FixedStep","auto")
        need(step=="auto" or (dt/api.rational(step, "FixedStep")).denominator==1,"FixedStep","The step must divide the input period")
        return data,dt,stop,synthetic

    def require_root_types(self):
        for name, block in self.blocks.items():
            dtype = block["params"].get("OutDataTypeStr", "Inherit: auto")
            if block["source"] == IN and dtype.replace(" ", "") == "Inherit:auto":
                raise FxError("UNSUPPORTED_INHERITED_ROOT_TYPE", name + ".OutDataTypeStr",
                              "Set Inport OutDataTypeStr explicitly for replay. External samples do not "
                              "determine the compiled root type.")

    def request_data(self,workspace,saving=False):
        data,dt,stop,synth=self.inputs(workspace,saving)
        self.require_root_types()
        req=api.request(self.name,data,stop_time=str(stop))
        if self.package_graph is not None:
            req.update(self.package_graph)
            return req,dt,stop,synth
        for b in req["design"]["blocks"].values():
            if b["type"] in ("Downsample","Upsample","CICDecimation","FIRInterpolation","FIRDecimation","RateTransition"):
                defaults=api.DEFAULTS.get(b["type"],{})
                for key in ("RateOptions","framing","InputProcessing","OutPortSampleTimeOpt"):
                    if key in defaults:
                        b.setdefault(key,defaults[key])
        for n in data:
            if self.blocks[n]["params"].get("SampleTime","-1")=="-1":
                req["design"]["blocks"][n]["SampleTime"]=str(dt)
        return req,dt,stop,synth


    def grid_step(self,req,raw,dt,stop):
        step=self.settings.get("FixedStep","auto")
        clocks=[binary64(dt,"input clock")]
        if "stop_time" in raw["metrics"]:
            all_rows=api.run_model("fxgraph",dict(req,outputs="all"))["outputs"]
            need(set(api.model(self.name).blocks)<=set(all_rows),"multirate solver grid")
            for row in all_rows.values():
                if row.get("period")=="constant":
                    continue
                need("period" in row,"multirate period")
                clocks.append(Fraction(row["period"]))
                if row.get("offset"):
                    clocks.append(Fraction(row["offset"]))
        scale=math.lcm(*(c.denominator for c in clocks))
        base=Fraction(math.gcd(*(int(c*scale) for c in clocks)),scale)
        # The compiled clocks are binary64 values; the step divides them only as the double it evaluates to.
        if step=="auto":
            solver=dt if binary64(dt,"input clock")==base else base
            native=base
        else:
            solver=api.rational(step, "FixedStep")
            native=binary64(str(step),"FixedStep")
            need(native==binary64(solver,"FixedStep"),"FixedStep",
                 "The step's operands round differently in binary64; write the step as one literal.")
        need(native>0 and (base/native).denominator==1,"FixedStep","Step does not divide a compiled signal clock")
        ticks = stop / solver
        if ticks.denominator != 1:
            raise FxError("UNSUPPORTED", "StopTime", f"StopTime {stop} divided by solver step {solver} "
                                                    f"is {ticks}, which is not an integer number of steps.")
        need(ticks<LIMIT,"StopTime",f"StopTime requires {ticks} solver steps. The limit is {LIMIT-1}.")
        return solver

    @operation
    def simulate(self,workspace):
        req,dt,stop,_=self.request_data(workspace)
        observed=[n for n,v in self.logs.items() if v.get("DataLogging")=="on"]
        if observed:
            req["outputs"]=list(dict.fromkeys(api.model(self.name).ports("Outport")+observed))
        raw=api.run_model("fxgraph",req)
        solver=self.grid_step(req,raw,dt,stop)
        result=SimOutput()
        m=api.model(self.name)
        logged=[]
        cfg={**DEFAULT,**self.settings}
        outs=m.ports("Outport")
        need(set(outs+observed)==set(raw["outputs"]),"vector or complex output shape")
        series={}
        for n in raw["outputs"]:
            row=raw["outputs"][n]
            if "ints" in row:
                typ=numerictype(row["s"],row["wl"],row["fl"])
                if row["fl"] == 0 and row["wl"] in (8,16,32,64):
                    typ = ("int" if row["s"] else "uint") + str(row["wl"])
                arr=Array(len(row["ints"]),1,tuple(row["ints"]),typ)
            elif "bool" in row:
                arr=Array(len(row["bool"]),1,tuple(map(bool,row["bool"])),"logical")
            elif row["type"] in ("single","double"):
                fmt=">d" if row["type"]=="double" else ">f"
                values=tuple(struct.unpack(fmt,bytes.fromhex(h))[0] for h in row["hex"])
                arr=Array(len(values),1,values,row["type"])
            else:
                need(False,n+".Data type")
            times=output_times(row, arr.rows, dt, solver)
            ser=Series(arr,Array(len(times),1,times))
            series[n]=ser
        outputs=[{"Name":"","Values":series[n]} for n in outs]
        for src in observed:
            opts=self.logs[src]
            need(opts.get("DataLoggingNameMode")=="Custom" and opts.get("DataLoggingName"),"DataLoggingName")
            logged.append({"Name":opts["DataLoggingName"],"Values":series[src]})
        if cfg["SaveOutput"]=="on":
            result["yout"]=Dataset(tuple(outputs))
        if cfg["SignalLogging"]=="on" and logged:
            result["logsout"]=Dataset(tuple(logged))

        if cfg["SaveTime"]=="on":
            count=int(stop/solver)+1
            result["tout"]=Array(count,1,tuple(i*float(solver) for i in range(count)))
        gate()
        return result

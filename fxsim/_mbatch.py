"""Command-line entry point for the supported MATLAB batch language."""
import errno
import json
import math
import os
import re
import stat
import sys
import zipfile
import platform
from dataclasses import dataclass, replace
from functools import lru_cache
import time
from itertools import repeat
from pathlib import Path

from . import _mdisplay, _mio, _mplain, _mloop, _mtypedloop
from . import _marith as ar, _pyfixed as fx, _mhelpers as helpers
from . import _fixed as fixed, _model as api, _msave
from ._backend import FxError, core, options, prestart, root
from ._marray import BlockData, ALL, LIMIT, Array, binary, grid, index, integer, need, number, scalar, selection, sequence, typed_equal, EmptyCharLiteral, EMPTY_CHAR_LITERAL
from ._mbuild import Dataset, Port, Series, SimOutput, State
from ._mouter import Outer
from ._mparse import IDENT, Parser

VOID=object()


@dataclass(frozen=True)
class Handle:
    path: str


@dataclass(frozen=True)
class Fixdt:
    numeric_type: fixed.numerictype


def arity(args,n,name):
    need(len(args)==n,name,f"Expected {n} arguments, got {len(args)}")


def real_data(x):
    need(isinstance(x,Array) and x.kind!="cell","numeric data")
    if isinstance(x.kind,fixed.numerictype):
        f=-x.kind.FractionLength
        if not ar.complex_data(x):return tuple(map(ar.floating_code,x.data,repeat(f)))
        return tuple(complex(ar.floating_code(v.real,f),ar.floating_code(v.imag,f)) for v in x.data)
    return tuple(v if isinstance(v,complex) else float(v) for v in x.data)


class Flow(Exception):
    def __init__(self,kind):
        self.kind=kind


@dataclass
class Closure:
    names: list
    expr: tuple
    workspace: dict
    origin: object = None   # the file the handle was created in (its names resolve there, private/ included)
    local_functions: dict = None   # that file's local functions (a caller's local functions do not apply)


@lru_cache(maxsize=64)
def parse_file(path,source):
    return Parser(source).functions()


# Names MATLAB reports as built-in (exist(name,'builtin') == 5, for every name fxsim dispatches):
# a file of the same name in the current folder or on the path does not replace them at call time (MATLAB warns
# and calls the built-in), while an M-file function (mean, num2str, fliplr ...) is replaced. private/ files and local
# functions still shadow them.
NATIVE_BUILTINS = frozenset([
    "NaN", "abs", "add_block", "add_line", "all", "any", "assert", "atan", "bin2dec", "bitshift", "cd", "ceil",
    "cell", "char", "class", "complex", "contains", "cos", "cumsum", "dec2bin", "delete_line", "disp", "display",
    "double", "error", "exp", "fclose", "floor", "fopen", "fprintf", "fread", "fwrite", "get", "get_param",
    "getenv", "imag", "isa", "iscell", "isempty", "isequal", "isfolder", "isreal", "jsonencode", "length", "load",
    "log2", "logical", "lower", "max", "mfilename", "min", "mod", "nan", "new_system", "numel", "ones",
    "open_system", "prod", "real", "realmax", "repmat", "reshape", "round", "save", "set_param", "sign", "sim",
    "sin", "size", "sprintf", "sqrt", "sscanf", "startsWith", "strcmp", "strcmpi", "strncmp", "struct", "sum",
    "tic", "toc", "typecast", "which", "zeros"])
# Who takes a call when a file of the same name is in the current folder or on the path, per function and argument
# class, taken only from MATLAB behaviour. "builtin": the built-in keeps the call (with fi / complex, mod's built-in itself errors); "file": the
# file is called. A class / arity not listed for a function is refused: MATLAB's behaviour is not known for it.
_NUMERIC = frozenset(["double", "complex", "logical", "int8", "uint8", "empty", "fi"])
SHADOW_RECEIPTS = {
    "abs": {"builtin": _NUMERIC | {"char"}, "file": {"handle", "cell", "struct", "none"}},
    "floor": {"builtin": _NUMERIC | {"char"}, "file": {"handle", "cell", "struct", "none"}},
    "round": {"builtin": _NUMERIC, "file": {"char", "handle", "cell", "struct"}},
    "sum": {"builtin": _NUMERIC, "file": {"char", "handle", "cell", "struct"}},
    "max": {"builtin": _NUMERIC, "file": {"char", "handle", "cell", "struct"}},
    "numel": {"builtin": _NUMERIC, "file": {"char", "handle", "cell", "struct"}},
    "mod": {"builtin": _NUMERIC | {"char"}, "file": {"handle", "cell", "struct"}},
    # (a numeric first argument)
    "ceil": {"builtin": {"double"}, "file": set()}, "sign": {"builtin": {"double"}, "file": set()},
    "sqrt": {"builtin": {"double"}, "file": set()}, "length": {"builtin": {"double"}, "file": set()},
    "min": {"builtin": {"double"}, "file": set()}, "repmat": {"builtin": {"double"}, "file": set()},
    "double": {"builtin": {"int8", "int16", "fi"}, "file": set()},
    # (with a file of the name in the folder: the built-in takes these double calls ...)
    "log": {"builtin": {"double"}, "file": set()}, "log10": {"builtin": {"double"}, "file": set()},
    "atan2": {"builtin": {"double"}, "file": set()}, "hypot": {"builtin": {"double"}, "file": set()},
    "filter": {"builtin": {"double"}, "file": set()}, "find": {"builtin": {"double"}, "file": set()},
    "diff": {"builtin": {"double"}, "file": set()},
    # (... while a histc.m in the folder takes histc([1 2 2 3], [1 2 3]))
    "histc": {"builtin": set(), "file": {"double"}},
    # (a realmax.m in the folder takes realmax and realmax('double'))
    "realmax": {"builtin": set(), "file": {"none", "char"}},
    # (a cwd int8.m / uint32.m does not replace the constructor of a double)
    "int8": {"builtin": {"double"}, "file": set()}, "uint32": {"builtin": {"double"}, "file": set()},
    # (a cwd fix.m does not take fix(2.5); eps / eps() / pi() / true() / Inf() go to the file)
    "fix": {"builtin": {"double"}, "file": set()},
    "eps": {"builtin": set(), "file": {"none"}}, "pi": {"builtin": set(), "file": {"none"}},
    "true": {"builtin": set(), "file": {"none"}}, "Inf": {"builtin": set(), "file": {"none"}},
}
SHADOW_ALWAYS_FILE = frozenset(["sprintf", "zeros"])        # not protected: a file replaces them for every call
SHADOW_LATER_CELL_FILE = frozenset(["max", "mod"])           # a cell in a later argument sends the call to the file
# integer constructors are protected built-ins too (see above for int8 / uint32; the others are refused when a
# file shadows them)
NATIVE_BUILTINS = NATIVE_BUILTINS | {"int8", "int16", "int32", "int64", "uint8", "uint16", "uint32", "uint64"} | {"fix", "eps", "pi", "true", "Inf"} | {   # exist(...,"builtin") == 5
    "atan2", "diff", "filter", "find", "histc", "hypot", "log", "log10", "realmin"}   # exist 5 (see above; realmin none)
# fi methods: the method iff the FIRST argument is a fi (bitsra(fi,1), bitsra(fi,fi): method; bitsra(8,fi),
# bitsra(int8(8),1), bitsra(8,1): the path file)
FI_METHODS = frozenset(["bitsra"])
_X86_HOST = platform.machine().lower() in ("x86_64", "amd64")
# names fxsim computes itself (MATLAB): built-ins without per-function rules (exist 5), a
# folder / class-method name (bin) and method-only names (exist 0) are refused when a file shadows them; for the
# M-files (exist 2) and P-files (exist 6) among them, a file in the folder or on the path takes the call
# fi first argument with a same-name file visible (MATLAB): these call the file ...
FI_FIRST_FILE = frozenset(["cumsum", "diff", "prod", "flipud"])
# ... while these are embedded.fi methods that take the call (refused: the methods are not modelled here)
FI_METHOD_NAMES = frozenset([
    "bitget", "bitset", "bitand", "bitor", "bitxor", "bitrol", "bitror", "bitsrl", "bitsliceget", "bitconcat", "add",
    "sub", "mpy", "rescale", "lsb", "upperbound", "lowerbound", "range", "issigned", "isfixed", "isboolean",
    "isdouble", "issingle", "isscaledtype", "isscalingbinarypoint", "bitcmp", "convergent", "nearest", "hex", "oct",
    "dec", "sdec", "numberofelements", "stripscaling", "sort", "transpose", "intmax", "intmin"])
# M-files / P-files fxsim computes itself (MATLAB exist 2 / 6, and M-files): with a folder file of the
# name the file takes the call, except where a fi first argument may select the fi class's method
IMPLEMENTED_MFILES = frozenset([
    "addpath", "conv", "deal", "fi", "fileparts", "fimath", "fixdt", "flipud", "freqz", "fullfile", "histcounts",
    "idivide", "linspace", "load_system", "mat2str", "numElements", "numerictype", "pwd", "quantize",
    "reinterpretcast", "removefimath", "save_system", "setfimath", "timeseries", "bdclose", "bdIsLoaded",
    "close_system", "mean", "fliplr", "num2str", "repmat"])
UNRECORDED_IMPLEMENTED = frozenset([
    "bin",                                                                             # exist 7 (folder, method)
    "addElement", "getElement", "isfimathlocal"])                                      # exist 0 (methods only)
# fi methods supported only with a fi first argument (bitsll, isfi, storedInteger of a fi keep the method over a
# path file); any other first argument is refused
FI_METHODS_FI_ONLY = frozenset(["bitsll", "isfi", "storedInteger"])


def _arg_class(v):
    if isinstance(v, str):
        return "char"
    if isinstance(v, dict):
        return "struct"
    if isinstance(v, Closure):
        return "handle"
    if isinstance(v, Array):
        if ar.isfi(v):
            return "fi"
        if v.kind == "cell":
            return "cell"
        if v.kind == "logical":
            return "logical"
        if v.kind == "double":
            if not v.data:
                return "empty"
            return "complex" if ar.complex_data(v) else "double"
        if isinstance(v.kind, str) and ar.INTEGER.fullmatch(v.kind):
            return v.kind
    return None


def shadowed_call(n, a):
    """With a file named n in the current folder or on the path: 'file' (call the file), 'builtin' (the built-in or
    fi method keeps the call) or 'refuse' (no verified behaviour for this function / argument class)."""
    if n in FI_METHODS:
        return "builtin" if a and ar.isfi(a[0]) else "file"
    if n in FI_METHODS_FI_ONLY:
        return "builtin" if a and ar.isfi(a[0]) else "refuse"
    if n in UNRECORDED_IMPLEMENTED:
        return "refuse"
    if a and ar.isfi(a[0]) and n in FI_FIRST_FILE:
        return "file"      # MATLAB: cumsum / diff / prod / flipud of a fi call the folder file
    if a and ar.isfi(a[0]) and n in FI_METHOD_NAMES:
        return "refuse"    # MATLAB: the embedded.fi method takes these over a folder file; fxsim does not model them
    if a and ar.isfi(a[0]) and n in ("conv", "mean", "removefimath"):
        return "builtin"   # MATLAB: the fi method takes conv / mean / removefimath of a fi over a folder file
    if a and ar.isfi(a[0]) and n == "fliplr":
        return "file"      # MATLAB: fliplr(fi) calls the folder fliplr.m
    if a and ar.isfi(a[0]) and n in IMPLEMENTED_MFILES:
        # a function fxsim computes itself, called with a fi first argument: the fi class may have a method of that
        # name that takes the call before the folder file (MATLAB: conv / mean / removefimath yes, fliplr no);
        # not supported yet for the others, so refused. Plain user functions on the path receiving a fi are not affected
        # (MATLAB calls the path file for them)
        return "refuse"
    if n == "divide":   # MATLAB: divide(numerictype, fi, fi) is the method even with a divide.m in the folder
        return "builtin" if a and isinstance(a[0], fx.numerictype) else "refuse"
    if n not in NATIVE_BUILTINS or n in SHADOW_ALWAYS_FILE:
        return "file"   # an M-file function, or a built-in a file replaces outright
    rec = SHADOW_RECEIPTS.get(n)
    if rec is None:
        return "refuse"
    for later in a[1:]:
        cls = _arg_class(later)
        if cls == "cell" and n in SHADOW_LATER_CELL_FILE:
            return "file"
        if cls not in _NUMERIC:
            return "refuse"
    cls = _arg_class(a[0]) if a else "none"
    if cls in rec["builtin"]:
        return "builtin"
    if cls in rec["file"]:
        return "file"
    return "refuse"


def _no_logical_nan(v, where):
    """MATLAB: converting a double NaN to logical (if / while / ~ / && / || / & / | / logical()) is an error"""
    if isinstance(v, Array) and v.kind == "double" and any(x != x for x in v.data if not isinstance(x, complex)):
        raise FxError("NATIVE_REJECTION", where, "NaN's cannot be converted to logicals.", native_id="MATLAB:nologicalnan")


def _int64_text(x):
    """Whether MATLAB %d / %i prints x as an integer: a double in [-2^63, 2^63) with no fraction, or an
    integer-class value inside the int64 range; anything else is printed with %e."""
    if isinstance(x, bool):
        return True
    if isinstance(x, int):
        return -2**63 <= x <= 2**63 - 1
    if isinstance(x, float):
        return math.isfinite(x) and x.is_integer() and -2.0**63 <= x < 2.0**63
    return True


def _needs_rewrite(form, x):
    if isinstance(x, float) and not math.isfinite(x):
        return True
    return form[-1] in "di" and not _int64_text(x)


def fmt_values(fmt,args):
    need(isinstance(fmt,str),"format string")
    fmt=re.sub(r"\\([nrt\\])",lambda m:{"n":"\n","r":"\r","t":"\t","\\":"\\"}[m[1]],fmt)
    need(not re.search(r"\\[^nrt\\]",fmt),"format escape")
    vals=[]
    fi_slots=set()   # positions of values that came from a fi argument
    for a in args:
        if isinstance(a,Array) and ar.isfi(a):
            fi_slots.update(range(len(vals),len(vals)+len(a.data)))
        if isinstance(a,str):
            vals.append(a)
        elif isinstance(a,Array) and isinstance(a.kind,str) and re.fullmatch("u?int(8|16|32|64)",a.kind):
            vals.extend(a.data)
        else:
            vals.extend(real_data(a))
    fields=re.findall(r"%(?:%|[-+ 0]*\d*(?:\.\d+)?[difsge])",fmt)
    need(len(fields)==fmt.count("%")-fields.count("%%"),"format conversion")
    width=sum(f!="%%" for f in fields)
    need((not vals and width==0) or width and len(vals)%width==0,"format arity")
    out=[]
    for start in range(0,len(vals) or 1,width or 1):
        v=vals[start:start+width]
        for k_,(form,x) in enumerate(zip((f for f in fields if f!="%%"),v)):
            need(isinstance(x,str) if form.endswith("s") else isinstance(x,(int,float)), "format argument")
            if (start+k_) in fi_slots and form[-1] in "di" and isinstance(x,float) and not x.is_integer():
                # MATLAB rounds a non-integer fi for %d / %i (half away from zero); not modelled: refused
                raise FxError("UNSUPPORTED","format argument","%d / %i of a non-integer fi value is not supported")

        row_fmt=fmt
        vals_row=list(v)
        forms=[f for f in fields if f!="%%"]
        if any(_needs_rewrite(f,x) for f,x in zip(forms,vals_row)):
            pieces=re.split(r"(%(?:%|[-+ 0]*\d*(?:\.\d+)?[difsge]))",fmt)
            k=0
            for i,piece in enumerate(pieces):
                if i%2==1 and piece!="%%":
                    x=vals_row[k]
                    flags=re.match(r"%([-+ 0]*)(\d*)",piece)
                    if piece[-1] in "fgedis" and isinstance(x,float) and not math.isfinite(x):
                        # MATLAB: NaN / Inf / -Inf; Inf takes the + or space flag, NaN no sign; spaces pad the width
                        sign="-" if x<0 else "+" if "+" in flags[1] else " " if " " in flags[1] else ""
                        pieces[i]="%"+("-" if "-" in flags[1] else "")+flags[2]+"s"
                        vals_row[k]="NaN" if math.isnan(x) else sign+"Inf"
                    elif piece[-1] in "di" and not _int64_text(x):
                        pieces[i]=piece[:-1]+"e"   # MATLAB: a non-integer or out-of-range value in %d / %i -> %e
                        vals_row[k]=float(x)
                    k+=1
            row_fmt="".join(pieces)
        out.append(row_fmt%tuple(vals_row))
    return "".join(out)


class Session:
    def __init__(self):
        self.base_workspace = {}
        self.workspace = self.base_workspace
        self.display_style="short"
        self.models={}
        self.libraries=set()
        self.files=[]
        self.code_files=[]   # the file whose code is running: a script / function file, or a handle's origin file
        self.index_end=[]
        self.locals=[]
        self.persist={}
        self.handles={}
        self.search_path=[]
        self.last_tic=None
        self.timer_ids=set()
        self.directory_files={}
        self.resolved_names={}
        self.requested=1

    def private_file(self,name):
        """private/<name>.m next to the file whose code is running: the running script or function file, or, inside
        a function handle's body, the file the handle was created in (None at the command level)."""
        where=self.code_files[-1] if self.code_files else None
        if where is None:
            return None
        if where.parent.name=="private":   # a file in private/ sees its siblings first (MATLAB)
            p=where.parent/(name+".m")
        else:
            p=where.parent/"private"/(name+".m")
        return p if p.is_file() else None

    def _workspace_type_names(self,opts):
        """a *DataTypeStr value that names a variable of the workspace (T = fixdt(1,8,3); ... 'OutDataTypeStr','T'):
        MATLAB resolves it; the engine takes literal type strings only, so this is refused as not supported rather
        than reported as a malformed type"""
        for key,value in opts.items():
            if (isinstance(key,str) and key.lower().endswith("datatypestr") and isinstance(value,str)
                    and IDENT.fullmatch(value.strip()) and value.strip() in self.workspace):
                raise FxError("UNSUPPORTED",key,f"{key} {value!r} names a workspace variable; type objects and "
                              "variables are not resolved here (write fixdt(s, w, f), a built-in name or boolean)")

    def _is_script(self,path):
        """a script (no function header); a file that does not parse is left to file(), which reports the parse
        error with that file and line"""
        try:
            return parse_file(path, path.read_text())[0] is None
        except FxError:
            return False

    def class_method(self,name):
        """An @<class>/<name>.m in the current folder or a path folder (class-method dispatch is not modelled)."""
        for directory in [Path.cwd(),*self.search_path]:
            key=("@",directory)
            if key not in self.directory_files:
                self.directory_files[key]={p.stem for p in directory.glob("@*/*.m") if p.is_file()}
            if name in self.directory_files[key]:
                return True
        return False

    def locate(self,name):
        if name in self.resolved_names:
            return self.resolved_names[name]
        for directory in [Path.cwd(),*self.search_path]:
            if directory not in self.directory_files:
                self.directory_files[directory]={p.stem:p for p in directory.glob("*.m") if p.is_file()}
            if name in self.directory_files[directory]:
                self.resolved_names[name]=self.directory_files[directory][name]
                return self.resolved_names[name]
        self.resolved_names[name]=None
        return None

    def state(self,path):
        if isinstance(path,(Handle,Port)):
            path=path.path
        need(isinstance(path,str),"model path")
        name=path.split("/")[0]
        if name not in self.models:
            raise FxError("NO_MODEL",name,"Model is not loaded")
        return self.models[name]

    def read_model(self,arg):
        need(isinstance(arg,str),"load_system name")
        if arg in {path.split("/")[0] for path in api.CATALOG}:
            self.libraries.add(arg)
            return Handle(arg)
        if arg in self.models:
            return Handle(arg)
        path=Path(arg)
        if path.suffix=="":
            path=path.with_suffix(".slx")
        need(path.suffix==".slx","load_system file type")
        path=path.resolve()
        spec=_msave.load(path)
        name=path.stem
        if name in self.models:
            need(self.models[name].path==path,"model name conflict")
            return Handle(name)
        self.call("new_system",[name])
        s=self.models[name]
        try:
            s.configure(spec["settings"])
            for n,b in spec["blocks"].items():
                opts=dict(b["params"])
                if api.CATALOG.get(b["source"], {}).get("kind") == "HDLNCO" and opts.get("RoundingMethod") == "Floor":
                    # An older flat blueprint can carry the stored value of this read-only property.
                    del opts["RoundingMethod"]
                if "Position" in opts:
                    opts["Position"]=Array(1,4,tuple(map(float,opts["Position"])))
                s.edit(name+"/"+n,opts,b["source"])
            for e in spec["lines"]:
                api.add_line(name,f"{e['src']}/{e['sport']}",f"{e['dst']}/{e['dport']}")
            s.logs=spec["logs"]
            s.package_graph=spec.get("package_graph")
            s.path,s.dirty=path,False
        except BaseException:
            api.close_system(name)
            del self.models[name]
            raise
        return Handle(name)

    def run_script(self, spelling):
        path = Path(spelling)
        bare = spelling == path.name
        missing = f"Script not found: {spelling}."
        invalid = f"run cannot execute '{spelling}': run needs a valid MATLAB script file"
        if os.path.basename(spelling) in ("", ".", ".."):
            raise FxError("UNSUPPORTED", "run", f"A script filename is required: {spelling!r}")
        if path.suffix not in ("", ".m") or not IDENT.fullmatch(path.stem):
            raise FxError("UNSUPPORTED", "run", f"fxsim requires a .m script with a supported identifier as its filename: {spelling!r}")
        script = path if path.suffix else path.with_suffix(".m")
        try:
            mode = script.stat().st_mode
        except (FileNotFoundError, NotADirectoryError):
            if script.is_symlink():
                raise FxError("UNSUPPORTED", "run", f"Script symlink target is missing: {script}") from None
            found = self.locate(script.stem)
            if bare and found is not None:
                return self.file(found, [], True)
            if not path.parent.is_dir() or (not bare and (not path.suffix or found is not None)):
                raise FxError("NATIVE_REJECTION", "run", missing, native_id="MATLAB:run:FileNotFound") from None
            # An installed MATLAB function with the same name can change the MATLAB error identifier.
            # Keep the stored text for an ordinary missing script and report the local cause.
            message = missing if bare else invalid
            raise FxError("FILE_NOT_FOUND", "run", message, reason=f"Missing script: {script}",
                          search_scope="fxsim script path" if bare else "explicit path") from None
        except PermissionError as err:
            if err.errno == errno.EACCES and path.parent.is_dir() and not os.access(path.parent, os.X_OK):
                folder = os.path.join(os.getcwd(), os.path.dirname(spelling))
                raise FxError("NATIVE_REJECTION", "run", f"Cannot change the current folder to '{folder}' (permission denied).",
                              native_id="MATLAB:cd:PermissionDenied") from None
            raise FxError("UNSUPPORTED", "run", f"Cannot inspect script {script}: {err.strerror}", errno=err.errno) from None
        if not stat.S_ISREG(mode):
            if stat.S_ISDIR(mode) and path.suffix == ".m":
                if bare:
                    found = self.locate(script.stem)
                    if found is not None:
                        return self.file(found, [], True)
                raise FxError("NATIVE_REJECTION", "run", missing if bare else invalid,
                              native_id="MATLAB:run:FileNotFound" if bare else "MATLAB:run:CannotExecute")
            raise FxError("UNSUPPORTED", "run", f"Script path is not a regular file: {script}")
        return self.file(script, [], True)

    def file(self,path,args,script=False,change_directory=True):
        path=Path(path).resolve()
        need(path.suffix == ".m", "run", f"Expected a .m script or function: {path}")
        need(stat.S_ISREG(path.stat().st_mode), "run", f"Script or function path is not a regular file: {path}")
        need(len(self.files) < 32, "run", "fxsim supports at most 32 nested script or function calls")
        before=Path.cwd()
        self.files.append(path)
        self.code_files.append(path)
        locals_depth=len(self.locals)
        old=self.workspace
        try:
            try:
                source = path.read_text()
                prestart(source)
            except PermissionError as err:
                if script and change_directory and err.errno == errno.EACCES and os.access(path.parent, os.X_OK):
                    raise FxError("NATIVE_REJECTION", "run", f'The file "{path}" was accessible before and cannot be accessed now.',
                                  native_id="MATLAB:fileHasDisappeared") from None
                raise FxError("UNSUPPORTED", "run", f"Cannot read {path}: {err.strerror}", errno=err.errno) from None
            header,body,functions=parse_file(path,source)
            for h_ in [header]+[f_[0] for f_ in functions.values()]:
                if h_ and len(set(h_[1]))!=len(h_[1]):   # MATLAB: a parse error, before anything runs
                    dup=next(p_ for p_ in h_[1] if h_[1].count(p_)>1)
                    raise FxError("NATIVE_REJECTION","function",f"repeated input argument '{dup}' in the declaration of {h_[0]}",
                                  native_id="MATLAB:mir_error_repeated_input")
                if h_ and len(set(h_[2]))!=len(h_[2]):
                    dup=next(p_ for p_ in h_[2] if h_[2].count(p_)>1)
                    raise FxError("NATIVE_REJECTION","function",f"repeated output argument '{dup}' in the declaration of {h_[0]}",
                                  native_id="MATLAB:mir_error_repeated_output")
            self.locals.append(functions)
            if script:
                need(header is None,"run","A function file requires a function call")
                need(path.stem not in functions,"run","A script cannot define a local function with its own name")
                if change_directory:
                    os.chdir(path.parent)
                    self.resolved_names.clear()
                try:
                    self.execute(body)
                except Flow as flow:
                    need(flow.kind == "return", flow.kind)
                return VOID
            need(header and header[0]==path.stem,path.stem,"Function/file name mismatch")
            return self.invoke(header,body,args)
        except FxError as e:
            e.detail.setdefault("file",path.name)
            raise
        finally:
            self.workspace=old
            del self.locals[locals_depth:]
            self.code_files.pop()
            self.files.pop()
            if script and change_directory and Path.cwd()==path.parent:
                os.chdir(before)
                self.resolved_names.clear()

    def invoke(self,header,body,args):
        name,params,outputs=header
        variadic=bool(params) and params[-1]=="varargin"
        need(variadic or len(args)<=len(params),name,"Too many input arguments")
        before=self.workspace
        requested=self.requested
        self.requested=1
        prev_keep=getattr(self,"active_keep",None)
        # one store per function: keyed by the file that defines it (through a handle: the handle's origin file)
        keep=self.persist.setdefault((self.code_files[-1] if self.code_files else self.files[-1],name),{})
        self.active_keep=keep
        fixed=params[:-1] if variadic else params
        bound=dict(zip(fixed,args))
        if variadic:   # varargin: a 1 x N cell of the arguments after the named ones (0 x 0 with none: MATLAB)
            rest=tuple(args[len(fixed):])
            bound["varargin"]=Array(1,len(rest),rest,"cell") if rest else Array(0,0,(),"cell")
        self.workspace=dict(dict(nargin=scalar(len(args)),nargout=scalar(requested)),**bound)   # a parameter named nargin / nargout is that parameter
        self.workspace.update(keep)
        try:
            try:
                self.execute(body)
            except Flow as e:
                need(e.kind=="return",e.kind,"Loop control outside a loop")
            if outputs and outputs[-1]=="varargout":
                # varargout: the named outputs first, then the cell's elements (MATLAB: a = f2(5) is the first
                # element, a double, not the cell)
                fixed_out=outputs[:-1]
                wanted=max(requested,1)
                named=[self.workspace[k] for k in fixed_out[:wanted] if k in self.workspace]
                if len(named)<min(wanted,len(fixed_out)):
                    if requested==0: return VOID
                    raise FxError("NATIVE_REJECTION",name,f'Output argument "{fixed_out[len(named)]}" (and possibly '
                                  f'others) not assigned a value in the execution with "{name}" function.',
                                  native_id="MATLAB:unassignedOutputs")
                rest=wanted-len(named)
                if rest>0:
                    extra=self.workspace.get("varargout")
                    if requested==0 and not named and (extra is None or (isinstance(extra,Array) and not extra.data)):
                        return VOID   # a statement call may leave varargout empty ({} or cell(1,0))
                    need(isinstance(extra,Array) and extra.kind=="cell",name,"varargout is not a cell")
                    if len(extra.data)<rest:   # MATLAB: Output argument "varargout{3}" ... not assigned
                        raise FxError("NATIVE_REJECTION",name,f'Output argument "varargout{{{len(extra.data)+1}}}" (and '
                                      f'possibly others) not assigned a value in the execution with "{name}" function.',
                                      native_id="MATLAB:unassignedOutputs")
                    named+=list(extra.data[:rest])
                return tuple(named) if requested>1 else named[0]
            chosen=outputs[:max(requested,1)]
            need(requested<=max(1,len(outputs)),name,"Too many output arguments")
            if requested==0 and not all(k in self.workspace for k in chosen):
                return VOID   # a statement call (nargout 0) may leave its output unassigned (MATLAB)
            missing=[k for k in chosen if k not in self.workspace]
            if missing:   # MATLAB: an output the caller requests but the function never assigned
                raise FxError("NATIVE_REJECTION",name,f'Output argument "{missing[0]}" (and possibly others) not '
                              f'assigned a value in the execution with "{name}" function.',
                              native_id="MATLAB:unassignedOutputs")
            values=[self.workspace[k] for k in chosen]
            return tuple(values) if requested>1 else values[0] if values else VOID
        finally:
            for k in keep:
                if k in self.workspace: keep[k]=self.workspace[k]
            self.workspace=before
            self.requested=requested
            self.active_keep=prev_keep

    def call(self,name,a, *, bare=False):
        try:
            return self.dispatch(name,a,bare=bare)
        except FxError as e:
            e.detail.setdefault("operation",name)
            raise
        except (ValueError,TypeError,AttributeError,IndexError,KeyError,OverflowError,OSError,zipfile.BadZipFile) as e:
            err=FxError("UNSUPPORTED",name,str(e) or f"Invalid arguments for {name}",operation=name)
            raise err from e

    def dispatch(self,n,a, *, bare=False):
        if self.locals and n in self.locals[-1]:
            return self.invoke(*self.locals[-1][n],a)
        if n!="run" and IDENT.fullmatch(n):
            private=self.private_file(n)
            if private is not None:   # private/ of the running file shadows even a built-in
                return self.file(private,a)
            if self.class_method(n):
                raise FxError("UNSUPPORTED",n,f"{n} has a class method folder (@class/{n}.m) in the current folder or on "
                              f"the path; method dispatch on argument class is not supported")
            found=self.locate(n)
            if found is not None and a and self._is_script(found):
                # a script of the name: MATLAB (length.m a script in the folder, length(ones(2,5))) raises
                # MATLAB:scriptNotAFunction; for other built-in names that is not supported yet
                if n in NATIVE_BUILTINS and n != "length":
                    raise FxError("UNSUPPORTED", n, f"{found.name} is a script named like the built-in {n}; it is not "
                                  f"verified which one takes this call")
                raise FxError("NATIVE_REJECTION", n, f"Attempt to execute SCRIPT {n} as a function: {found}",
                              native_id="MATLAB:scriptNotAFunction")
            if found is not None:
                decision=shadowed_call(n,a)   # per-function rule
                if decision=="file":
                    return self.file(found,a)
                if decision=="refuse":
                    raise FxError("UNSUPPORTED",n,f"{n} is shadowed by {found.name} and it is not verified whether "
                                  f"the built-in or the file takes this call (argument classes "
                                  f"{', '.join(str(_arg_class(v)) for v in a) or 'none'})")
        if n in ("tic","toc"):
            now=time.perf_counter_ns()
            if n=="tic":
                arity(a,0,n)
                self.timer_ids.add(now)
                return scalar(now,"uint64")
            need(len(a)<=1,n)
            if a:
                token=a[0]
                need(isinstance(token,Array) and token.kind=="uint64" and len(token.data)==1 and token.data[0] in self.timer_ids,n)
                start=token.data[0]
            else:
                start=self.last_tic
            need(start is not None,n)
            return scalar((now-start)*1e-9)
        if n=="cd":
            need(len(a)<=1 and (not a or isinstance(a[0],str)),n)
            before=os.getcwd()
            if a:
                os.chdir(Path(a[0]).expanduser())
                self.resolved_names.clear()
            return before
        if n=="save":
            need(False,"save output","save must be used as a statement")
        if n=="load":
            need(self.requested==1,n)
            return _mio.mat_load(a)
        if n=="which":
            need(len(a)==1 and isinstance(a[0],str) and IDENT.fullmatch(a[0]),n)
            found=self.locate(a[0])
            need(found is not None,n,"Only resolved file paths are supported")
            return str(found)
        if n == "jsonencode":
            need(len(a) == 1 and self.requested == 1, n)
            return _mio.json_text(a[0])
        if n == "isfolder":
            need(len(a) == 1 and isinstance(a[0], str) and self.requested == 1, n)
            return scalar(bool(a[0]) and Path(a[0]).is_dir(), "logical")
        if n=="getenv":
            need(len(a)==1 and isinstance(a[0],str),n)
            return os.environ.get(a[0],"")
        if n=="addpath":
            need(a and all(isinstance(v,str) for v in a),n)
            last=a[-1] in ("-end","-begin")
            paths=a[:-1] if last else a
            dirs=list(dict.fromkeys(Path(d).expanduser().resolve() for v in paths for d in v.split(os.pathsep)))
            need(dirs and all(d.is_dir() for d in dirs),n)
            previous=[d for d in self.search_path if d not in dirs]
            oldpath=os.pathsep.join(map(str,self.search_path))
            self.resolved_names.clear()
            self.search_path=previous+dirs if a[-1]=="-end" else dirs+previous
            return oldpath
        if a and isinstance(a[0],Outer):
            x=a[0]
            if n in ("sum","mean"):
                need(len(a) in (1,2) and self.requested==1,n)
                return x.reduce(n,integer(a[1]) if len(a)==2 else 1)
            if n=="size" and len(a)==1 and self.requested==2:
                return scalar(x.rows),scalar(x.cols)
            if n=="size" and len(a)==1: return Array(1,2,(float(x.rows),float(x.cols)))
            if n=="size" and len(a)==2:
                d=integer(a[1])
                need(d>=1,n)
                return scalar(x.rows if d==1 else x.cols if d==2 else 1)
            if n=="numel" and len(a)==1:return scalar(x.rows*x.cols)
            if n=="length" and len(a)==1:return scalar(max(x.rows,x.cols))
            if n=="class" and len(a)==1:return x.kind
            need(False,"large implicit expansion "+n)
        value=_mplain.builtin(n,a,self.requested)
        if value is not None: return value
        if n=="min" and self.requested==2 and len(a)==1:
            x=a[0]
            need(isinstance(x,Array) and x.kind=="double" and x.data and (x.rows==1 or x.cols==1),n)
            need(not any(isinstance(v,complex) for v in x.data),"min of complex values")
            # NaN is ignored (MATLAB: [m,i]=min([NaN 5 3]) is 3 3); all NaN gives NaN at index 1
            idx=[k for k,v in enumerate(x.data) if v==v]
            if not idx:
                return scalar(math.nan),scalar(1)
            k=min(idx,key=lambda j:(x.data[j],j))
            return scalar(x.data[k]),scalar(k+1)
        if n=="deal":
            need(len(a)==self.requested,n)
            return tuple(a) if self.requested>1 else a[0]
        if n=="size" and len(a)==1 and self.requested==2 and isinstance(a[0],Array):
            return scalar(a[0].rows),scalar(a[0].cols)
        if n in ("fi","fimath","numerictype"):
            if n=="fi": return ar.construct(a)
            if n=="fimath":
                if len(a)==1 and ar.isfi(a[0]): return a[0].fimath or fx._Math()
                return ar.make_fimath(a)
            if len(a)==1 and ar.isfi(a[0]): return a[0].kind
            arity(a,3,n)
            return fx.numerictype(*map(integer,a))
        if n in ("setfimath","removefimath"):
            need(len(a)==(2 if n=="setfimath" else 1) and ar.isfi(a[0]),n)
            need(n!="setfimath" or isinstance(a[1],fx._Math),n)
            if ar.has_zero_sign(a[0]):
                # MATLAB: removefimath of a -0 keeps -0 or gives +0 depending on the fimath (Convergent unsigned
                # and Floor signed give +0, the default keeps -0); unmodelled, so the sign becomes unresolved
                return replace(a[0],fimath=a[1] if len(a)==2 else None,
                               data=tuple(ar.UNRESOLVED_ZERO if isinstance(v,type(ar.NEGATIVE_ZERO)) else v for v in a[0].data))
            return replace(a[0],fimath=a[1] if len(a)==2 else None)
        if n=="isfimathlocal":
            need(len(a)==1 and ar.isfi(a[0]),n)
            return scalar(a[0].fimath is not None,"logical")
        if n=="complex":
            need(len(a)==2,n)
            return ar.combine(*a,stored_imaginary=True)
        if n=="typecast":
            arity(a,2,n)
            return _mio.typecast(*a)
        if n=="reinterpretcast":
            if a and isinstance(a[0],Array) and isinstance(a[0].kind,str) and ar.INTEGER.fullmatch(a[0].kind):
                a=[ar.construct([a[0]]),*a[1:]]
            need(len(a)==2 and ar.isfi(a[0]) and isinstance(a[1],fx.numerictype)
                 and a[0].kind.WordLength==a[1].WordLength,n)
            t=a[1]
            need(not ar.complex_data(a[0]),n+" complex")
            vals=tuple(fx._engine()._overflow(v,t.SignednessBool,t.WordLength,"Wrap") for v in a[0].data)
            return replace(a[0],kind=t,data=ar.transformed_codes(vals,a[0]))
        if n == "quantize":
            need(len(a) in (2, 4) and ar.isfi(a[0]) and isinstance(a[1], fx.numerictype)
                 and not ar.complex_data(a[0]), n)
            need(all(2 <= t.WordLength <= 8 for t in (a[0].kind, a[1])), n,
                 "Quantize conversions are supported for 2–8 bit input and output types.")
            rounding, overflow = a[2:] if len(a) == 4 else ("Floor", "Wrap")
            need(isinstance(rounding, str) and isinstance(overflow, str), n)
            policy = fx.fimath(RoundingMethod=rounding, OverflowAction=overflow)
            return replace(ar.cast(a[0], a[1], policy), fimath=None)
        if n=="divide":
            need(len(a)==3 and isinstance(a[0],fx.numerictype),n)
            return ar.element("divide",a[1],a[2],t=a[0].record())
        if n in ("abs","bitshift","bitsra","bitsll") and a and ar.isfi(a[0]):
            if n=="abs":
                arity(a,1,n)
                return ar.element("abs",a[0])
            arity(a,2,n)
            k=integer(a[1])
            need(-128<=k<=128 and (n=="bitshift" or k>=0),n)
            if n=="bitsll":
                t=a[0].kind
                if t.WordLength == 1:
                    raise FxError("NATIVE_REJECTION", n, "Logical shift requires a multi-bit fi.", native_id="fixed:fi:notDefinedForOneBitFi")
                data=tuple(fx._engine()._overflow(v<<k,t.SignednessBool,t.WordLength,"Wrap") for v in a[0].data)
                return replace(a[0],data=ar.transformed_codes(data,a[0]))
            if n=="bitsra" and a[0].kind.WordLength == 1:
                t=a[0].kind
                recorded=not t.SignednessBool and t.FractionLength == 0
                if recorded and k == 0:   # MATLAB: bitsra(fi(1,0,1,0),0) returns a
                    return a[0]
                if recorded and k == 1:   # MATLAB: bitsra(fi(1,0,1,0),1) errors
                    raise FxError("NATIVE_REJECTION", n, "Arithmetic shift requires a multi-bit fi.",
                                  native_id="fixed:fi:notDefinedForOneBitFi")
                raise FxError("UNSUPPORTED", n, f"bitsra of a 1-bit fi is supported only for an unsigned fi with fraction "
                              f"length 0 shifted by 0 or 1 (got shift {k})")
            return ar.element("bitshift",a[0],k= -k if n=="bitsra" else k)
        if n in ("reshape","isreal","class","iscell","isfi"):
            if not a or not isinstance(a[0],Array):
                received = helpers.value_type(a[0]) if a else "no argument"
                raise FxError("UNSUPPORTED", n, f"This {n} call requires an array. Received {received}.")
            x=a[0]
            if n=="reshape":
                need(len(a) == 3 or len(a) == 2 and isinstance(a[1], Array)
                     and (a[1].rows, a[1].cols) == (1, 2), n)
                h,w=helpers.dims(a[1:])
                return replace(x,rows=h,cols=w)
            arity(a,1,n)
            if n=="isreal": return scalar(not ar.complex_data(x),"logical")
            if n=="class": return "embedded.fi" if ar.isfi(x) else x.kind
            return scalar({"isfi":ar.isfi(x),"iscell":x.kind=="cell","isreal":all(not isinstance(v,complex) for v in x.data)}[n],"logical")
        if n in ("fopen","fclose","fread","fwrite"):
            value=_mio.io_call(self.handles,n,a,self.requested)
            if n=="fclose":
                self.resolved_names.clear()
                self.directory_files.clear()
            return value
        value=helpers.builtin(n,a)
        if value is not helpers.MISSING:
            return value
        if n=="run":
            arity(a,1,n)
            need(isinstance(a[0],str),n)
            return self.run_script(a[0])
        if n in ("new_system","open_system","load_system","bdIsLoaded"):
            arity(a,1,n)
            if n=="new_system":
                need(a[0] not in {p.split("/")[0] for p in api.CATALOG},"new_system library name")
                name=api.new_system(a[0])
                self.models[name]=State(name)
                return Handle(name)
            if n=="bdIsLoaded":
                return scalar(a[0] in self.models or a[0] in self.libraries,"logical")
            return self.read_model(a[0])
        if n in ("close_system","bdclose"):
            if n=="bdclose" and a==["all"]:
                self.libraries.clear()
                for m in list(self.models):
                    self.call("close_system",[m,scalar(0)])
                return VOID
            need(len(a) in (1,2) if n=="close_system" else len(a)==1,n)
            if a[0] in self.libraries:
                need(len(a)==1 or len(a)==2 and integer(a[1])==0,n)
                self.libraries.remove(a[0])
                return VOID
            s=self.state(a[0])
            if len(a)==2:
                flag=integer(a[1])
                need(flag in (0,1),n)
                if flag:
                    self.call("save_system",[s.name])
            elif n=="close_system":
                need(not s.dirty,n,"Closing an unsaved model requires close_system(model,0) or save_system")
            api.close_system(s.name)
            del self.models[s.name]
            return VOID
        if n=="add_block":
            need(len(a)>=2,n)
            src,dest=a[:2]
            need(isinstance(dest,str) and isinstance(src,str),"add_block paths")
            s=self.state(dest)
            need(s.package_graph is None, n, "Reopened export packages support simulation only.")
            need(dest.partition("/")[2] not in s.blocks,dest,"Block already exists")
            opts_=options(a[2:],{},n)
            self._workspace_type_names(opts_)
            s.edit(dest,opts_,src.replace("\n", " "))
            self.libraries.add(src.split("/")[0])
            return Handle(dest)
        if n in ("get_param","set_param"):
            need(len(a)>=2,n)
            p=a[0]
            if isinstance(p,str) and p in api.CATALOG and n=="get_param":
                arity(a,2,n)
                self.libraries.add(p.split("/")[0])
                defaults=api.CATALOG[p]["defaults"]
                need(a[1] in defaults,p+"."+a[1])
                return defaults[a[1]]
            s=self.state(p)
            if n=="set_param" and s.package_graph is not None:
                need((p.path if isinstance(p,Handle) else p)==s.name,n,"A reopened export package has a fixed graph.")
            if isinstance(p,Port):
                need(n=="set_param",n)
                s.log(p,options(a[1:],{},n))
                return VOID
            p=p.path if isinstance(p,Handle) else p
            if n=="get_param":
                arity(a,2,n)
                return s.get(p,a[1])
            opts=options(a[1:],{},n)
            self._workspace_type_names(opts)
            if p==s.name:
                s.configure(opts)
            else:
                s.edit(p,opts)
            return VOID
        if n in ("add_line","delete_line"):
            need(len(a)>=3,n)
            m=a[0]
            s=self.state(m)
            need(s.package_graph is None, n, "A reopened export package has a fixed graph.")
            if n=="add_line":
                s.connect(a[1],a[2],a[3:])
            else:
                arity(a,3,n)
                lines=api.model(m).lines
                hits=[l for l in lines if (f"{l['src']}/{l['sport']}",f"{l['dst']}/{l['dport']}")==tuple(a[1:])]
                need(len(hits)==1,n,"Line does not exist")
                lines.remove(hits[0])
            s.dirty=True
            return VOID
        if n=="save_system":
            need(len(a) in (1,2),n,"save_system accepts a model and an optional destination path here.")
            s=self.state(a[0])
            need(s.package_graph is None,n,"Use the original design to edit or re-export this package.")
            path=Path(a[1]) if len(a)==2 else s.path or Path(s.name+".slx")
            if not path.suffix:
                path=path.with_suffix(".slx")
            _msave.save(s,path.absolute(),self.base_workspace)
            return VOID
        if n=="sim":
            need(a,n)
            s=self.state(a[0])
            for blk in (getattr(s,"blocks",None) or {}).values():
                if isinstance(blk,dict):
                    self._workspace_type_names(blk.get("params") or {})
            opts=options(a[1:],{},n)
            old,dirty=s.settings,s.dirty
            try:
                s.settings=dict(old)
                s.configure(opts)
                return s.simulate(self.base_workspace)
            finally:
                s.settings,s.dirty=old,dirty
        if n=="Simulink.SimulationData.Dataset":
            arity(a,0,n)
            return Dataset()
        if n=="timeseries":
            arity(a,2,n)
            x,t=a
            need(isinstance(x,Array) and isinstance(t,Array) and t.kind=="double" and
                 (x.rows==1 or x.cols==1) and (t.rows==1 or t.cols==1) and len(x.data)==len(t.data),n)
            return Series(Array(len(x.data),1,x.data,x.kind,x.fimath),Array(len(t.data),1,t.data))
        if n=="addElement" and isinstance(a[0],Dataset):
            need(len(a) in (2,3) and isinstance(a[1],Series) and (len(a)==2 or isinstance(a[2],str)),n)
            return Dataset(a[0].elements+({"Name":a[2] if len(a)==3 else "","Values":a[1]},))
        if n in ("getElement","get") and isinstance(a[0],Dataset):
            arity(a,2,n)
            return a[0].get(a[1])
        if n=="numElements" and isinstance(a[0],Dataset):
            arity(a,1,n)
            return scalar(len(a[0].elements))
        if n=="fixdt":
            arity(a,3,n)
            return Fixdt(fixed.numerictype(*map(integer,a)))
        if n=="bin":
            arity(a,1,n)
            x=a[0]
            need(isinstance(x,Array) and isinstance(x.kind,fixed.numerictype) and len(x.data)==1 and not ar.complex_data(x),n)
            w=x.kind.WordLength
            return format(x.data[0]%(1<<w),f"0{w}b")
        if n in ("double","logical") and len(a)==1 and isinstance(a[0],Array) and a[0].kind=="cell":
            raise FxError("NATIVE_REJECTION",n,f"Conversion to {n} from cell is not possible.",
                          native_id="MATLAB:invalidConversion")
        if n in ("double","storedInteger","logical"):
            arity(a,1,n)
            x=a[0]
            if n=="storedInteger":
                if not ar.isfi(x):
                    raise FxError("UNSUPPORTED", n, f"storedInteger requires a real fi input of at most "
                                                    f"64 bits. Received {helpers.value_type(x)}.")
                width = x.kind.WordLength
                if width > 64:
                    raise FxError("UNSUPPORTED", n, f"storedInteger received a {width}-bit fi. "
                                                    "The widest supported storage word is 64 bits.")
                if ar.complex_data(x):
                    raise FxError("UNSUPPORTED", n, f"storedInteger received a complex {width}-bit fi. "
                                                    "This operation requires a real fi input.")
                w=next(w for w in (8,16,32,64) if w>=x.kind.WordLength)
                return Array(x.rows,x.cols,tuple(map(int,x.data)),("int" if x.kind.SignednessBool else "uint")+str(w))
            if n=="logical":
                _no_logical_nan(x,"logical")
            data=real_data(x)
            return Array(x.rows,x.cols,tuple(map(bool,data)) if n=="logical" else data,"logical" if n=="logical" else "double")
        if n in ("size","numel","length"):
            need(len(a)==1 or n=="size" and len(a)==2,n)
            v=a[0]
            need(isinstance(v,(str,Array)),n)
            # MATLAB: the '' literal is 0x0 (size('') is 0 0)
            shape=((0,0) if isinstance(v,EmptyCharLiteral) else (1,len(v))) if isinstance(v,str) else (v.rows,v.cols)
            if n=="size":
                if len(a)==2:
                    dim=integer(a[1])
                    need(dim>0,n)
                    return scalar(shape[dim-1] if dim<=2 else 1)
                return Array(1,2,tuple(map(float,shape)))
            return scalar(math.prod(shape) if n=="numel" else max(shape) if all(shape) else 0)
        if n in ("zeros","ones"):
            need(1<=len(a)<=2,n)
            if len(a)==1 and isinstance(a[0],Array) and (a[0].rows,a[0].cols)==(1,2):
                a=[scalar(v) for v in a[0].data]
            h,w=integer(a[0]),integer(a[-1])
            need(h>=0 and w>=0 and h*w<=LIMIT,n)
            return Array(h,w,(float(n=="ones"),)*(h*w))
        if n in ("floor","round","abs","fix"):
            arity(a,1,n)
            x=a[0]
            need(isinstance(x,Array) and x.kind=="double",n)
            need(n!="fix" or not ar.complex_data(x),"fix of a complex value")
            if n=="floor" and ar.complex_data(x):
                return replace(x,data=tuple(complex(math.floor(v.real),math.floor(v.imag)) for v in x.data))
            def rounded(v):
                frac,whole=math.modf(v)
                return whole+math.copysign(1,v) if abs(frac)>=0.5 else whole
            def floored(v):   # IEEE floor: -0 stays -0
                r=float(math.floor(v)) if math.isfinite(v) else v
                return math.copysign(0.0,v) if r==0 else r
            def truncated(v):   # IEEE trunc: fix(-0.5) is -0
                return math.copysign(float(math.trunc(v)),v) if math.isfinite(v) else v
            fn={"floor":floored,"round":rounded,"abs":abs,"fix":truncated}[n]
            if n=="abs" and ar.complex_data(x) and not _X86_HOST:
                # complex magnitude goes through the host libm hypot; only x86-64 hosts match MATLAB to the bit
                raise FxError("UNSUPPORTED", n, "abs of a complex value is supported only on x86-64 hosts (the host "
                              "hypot is not bit-identical to MATLAB elsewhere)")
            return Array(x.rows,x.cols,tuple(float(fn(v)) for v in x.data))
        if n=="bitshift":
            arity(a,2,n)
            x=a[0]
            k=integer(a[1])
            if (isinstance(x, Array) and x.kind == "double" and abs(k) <= 63
                    and all(isinstance(v, float) and math.isfinite(v) for v in x.data)
                    and any(v < 0 or not v.is_integer() for v in x.data)):
                raise FxError("NATIVE_REJECTION", n, "Double inputs must be nonnegative integers for the default assumed type.",
                              native_id="MATLAB:bitshift:outOfRange")
            need(x.kind=="double" and abs(k)<=63 and all(v.is_integer() and 0<=v<2**53 for v in x.data),n)
            codes=[(int(v)<<k) % 2**64 if k>=0 else int(v)>>-k for v in x.data]
            need(all(int(float(v))==v for v in codes),n+" precision")
            return Array(x.rows,x.cols,tuple(map(float,codes)))
        if n=="isempty":
            arity(a,1,n)
            v=a[0]
            need(isinstance(v,(str,Array,dict)),n)
            return scalar(not v.data if isinstance(v,Array) else not v if isinstance(v,str) else False,"logical")
        if n=="strcmp":
            arity(a,2,n)
            need(all(isinstance(v,str) for v in a),n)
            return scalar(a[0]==a[1],"logical")
        if n=="struct":
            d=options(a,{},n)
            need(all(IDENT.fullmatch(k) and not (isinstance(v,Array) and v.kind=="cell") for k,v in d.items()),n)
            return d
        if n=="isequal":
            need(len(a)>=2,n)
            return scalar(all(typed_equal(a[0],v) for v in a[1:]),"logical")
        if n=="assert":
            need(len(a) in (1,2) and isinstance(a[0],Array),n,
                 "assert requires an array condition and accepts one optional message. Format arguments are unsupported here.")
            condition = a[0]
            need(ar.isfi(condition) or condition.kind in ("logical","double") or ar.INTEGER.fullmatch(condition.kind),n)
            need(not ar.complex_data(condition),n)
            if len(condition.data) != 1:
                raise FxError("NATIVE_REJECTION", n, "Assertion condition must be scalar.", native_id="MATLAB:assertion:LogicalScalar")
            if condition.kind == "double" and math.isnan(condition.data[0]):
                raise FxError("NATIVE_REJECTION", n, "Assertion condition must be convertible to a logical scalar.",
                              native_id="MATLAB:assertion:LogicalScalar")
            if not condition.data[0]:
                raise FxError("ASSERTION_FAILED", n, str(a[1]) if len(a) == 2 else "Assertion failed",
                              native_id="MATLAB:assertion:failed")
            return VOID
        if n in ("fprintf","sprintf"):
            need(a,n)
            output = sys.stdout
            if n=="fprintf" and isinstance(a[0],Array):
                key=integer(a[0])
                need(len(a)>=2,n)
                if key in (1,2):
                    output = sys.stdout if key == 1 else sys.stderr
                else:
                    need(key in self.handles,n,f"fprintf received file identifier {key}, which is not open in this session.")
                    stream,_=self.handles[key]
                    need(stream.writable(),n,f"fprintf received file identifier {key}, which is open for reading.")
                    data=fmt_values(a[1],a[2:]).encode("utf-8")
                    return scalar(stream.write(data))
                a = a[1:]
            msg=fmt_values(a[0],a[1:])
            if n=="sprintf":
                return msg
            output.write(msg)
            output.flush()
            return scalar(len(msg.encode()))
        if n in ("nan", "NaN", "realmax"):
            arity(a, 0, n)
            # The MATLAB scalar NaN has the negative quiet-NaN bit pattern in MAT files.
            return scalar(sys.float_info.max if n == "realmax" else -math.nan)
        if n=="num2str":
            need(len(a)==1,n,f"num2str supports default formatting with one input here. Received {len(a)} inputs.")
            x = a[0]
            if isinstance(x, Array) and x.kind == "double" and x.rows == 1 and x.cols > 1:
                need(all(isinstance(k, (int, float)) and math.isfinite(k) and k == int(k)
                         and abs(k) <= 999999999 for k in x.data), "num2str integer row",
                     "num2str row formatting requires finite integer entries of magnitude at most 999999999.")
                fields = [str(int(k)) for k in x.data]
                width = max(len(field.lstrip("-")) for field in fields) + 2
                return "".join(v.rjust(width) for v in fields).lstrip()
            v=integer(a[0])
            need(abs(v)<=2**53,n,"Only integer scalar default text is supported")
            return str(v)
        if n=="display":
            # A standalone display statement is handled with its source argument name.
            # Reaching dispatch means a caller is requesting an output.
            need(a and isinstance(a[0], Array) and a[0].kind == "double", n)
            raise FxError("NATIVE_REJECTION", n, "Too many output arguments.", native_id="MATLAB:maxlhs")
        if n=="disp":
            arity(a,1,n)
            self.print_value(a[0])
            return VOID
        if n in ("pwd","mfilename","fileparts","fullfile"):
            if n=="pwd":
                arity(a,0,n)
                return str(Path.cwd())
            if n=="mfilename":
                need(a==["fullpath"] and self.files,n,
                     "This batch entry supports mfilename('fullpath') while executing a script or function file.")
                return str(self.files[-1].with_suffix(""))
            if n=="fileparts":
                arity(a,1,n)
                return os.path.dirname(a[0])
            need(a and all(isinstance(v,str) for v in a),n)
            return os.path.join(*a)
        if bare:
            raise FxError("UNSUPPORTED", n, f"Variable {n!r} is unbound in this scope and "
                                            "no zero-argument function resolved this name.")
        need(False,n)

    def field(self,x,k):
        receiver=x
        if isinstance(x,dict):
            if k not in x:
                raise FxError("UNSUPPORTED", k, f"Field {k!r} is absent from this {helpers.value_type(x)}.")
            return x[k]
        if isinstance(x,Series) and k in ("Time","Data"):
            return getattr(x,k)
        if isinstance(x,Dataset) and k=="numElements":
            return scalar(len(x.elements))
        if isinstance(x,Array) and isinstance(x.kind,fixed.numerictype):
            if k=="numerictype": return x.kind
            if k=="fimath": return x.fimath or fx._Math()
            if k=="int": return self.call("storedInteger",[x])
            if k=="Signed":
                return scalar(bool(x.kind.SignednessBool),"logical")
            x=x.kind
        if isinstance(x,Fixdt):
            x=x.numeric_type
        if isinstance(x,fixed.numerictype) and k in ("SignednessBool","WordLength","FractionLength"):
            return scalar(getattr(x,k))
        if isinstance(x,fx._Math) and k in x.__dataclass_fields__:
            v=getattr(x,k)
            return v if isinstance(v,str) else scalar(v,"logical" if isinstance(v,bool) else "double")
        raise FxError("UNSUPPORTED", k, f"Field {k!r} cannot be read on this {helpers.value_type(receiver)} value.")

    def guarded_power(self, node):
        """Report only errors independent of how signed powers and transposes bind."""
        _, prefix, op, last, exposed_transpose, final_power = node
        left = prefix
        while left[0] == "transpose":
            left = left[1]
        if left[0] != "binary" or left[1] not in ("^", ".^"):
            need(False, "signed power chain", "Parenthesize intermediate powers.")
        first_op, first, middle = left[1:]

        def pure(term):
            # Inspection must never run a function or read a file. Only probe
            # small real numeric operands and homogeneous numeric array literals.
            kind = term[0]
            if kind == "number":
                return math.isfinite(float(term[1]))
            if kind == "var":
                v = self.workspace.get(term[1])
                return (isinstance(v, Array) and v.kind == "double" and 0 < len(v.data) <= 64
                        and all(isinstance(x, float) and math.isfinite(x) for x in v.data))
            if kind in ("transpose", "unary"):
                return pure(term[1] if kind == "transpose" else term[2])
            return (kind == "grid" and not term[2] and 0 < sum(map(len, term[1])) <= 64
                    and all(pure(child) for row in term[1] for child in row))

        def pure_numeric_leaf(term):
            while term[0] in ("transpose", "unary"):
                term = term[1] if term[0] == "transpose" else term[2]
            return term[0] in ("number", "var")

        if all(pure(term) for term in (first, middle, last)):
            a, b = self.eval(first), self.eval(middle)
            if first_op == ".^" and b.kind == "double" and len(b.data) == 1 and b.data[0] in (0, 1, 2):
                # A real base to this scalar power has no MATLAB domain error.
                # An invalid literal in the next operand fails in either grouping.
                self.eval(last)
            elif final_power and op == "^":
                # Both possible first powers in a ^ b ^ c are invalid if
                # their outer operands are nonsquare, regardless of transposes.
                if first_op == "^" and a.rows != a.cols and pure_numeric_leaf(last):
                    c = self.eval(last)
                    invalid = c.rows != c.cols
                else:
                    # (a .^ ~b) ^ c and a .^ ~(b ^ c) both require powering
                    # a nonsquare array when a and b are matching vectors.
                    invalid = (first_op == ".^" and prefix is left and not exposed_transpose
                               and middle[:2] == ("unary", "~") and a.kind == "double"
                               and a.rows != a.cols and (a.rows, a.cols) == (b.rows, b.cols)
                               and pure_numeric_leaf(last))
                if invalid:
                    raise FxError("NATIVE_REJECTION", "^", "Matrix power needs a scalar and a square matrix.",
                                  native_id="MATLAB:mpower:notScalarAndSquareMatrix")
        need(False, "signed power chain", "Parenthesize intermediate powers.")

    def eval(self,node, *, logical_consumer=None):
        t=node[0]
        if t=="lambda":
            if len(set(node[1]))!=len(node[1]):   # MATLAB: a parse error (repeated input in an anonymous function)
                dup=next(p_ for p_ in node[1] if node[1].count(p_)>1)
                raise FxError("NATIVE_REJECTION","anonymous function",f"repeated input argument '{dup}'",
                              native_id="MATLAB:mir_error_repeated_input")
            return Closure(node[1],node[2],dict(self.workspace),self.code_files[-1] if self.code_files else None,
                           self.locals[-1] if self.locals else {})
        if t=="char":
            return node[1] if node[1] else EMPTY_CHAR_LITERAL   # the '' literal is 0x0 (MATLAB)
        if t=="number":
            v=float(node[1])
            need(math.isfinite(v),"number")
            return scalar(v)
        if t=="imag":
            value = number(self.eval(node[1]))
            return scalar(value) if value == 0 else Array(1,1,(complex(0,value),))
        if t=="end":
            need(self.index_end,"end outside array index")
            return scalar(self.index_end[-1])
        if t=="all":
            return ALL
        if t=="var":
            k=node[1]
            if k in self.workspace:
                return self.workspace[k]
            if k in ("true","false","pi","Inf","inf"):
                if (self.locals and k in self.locals[-1]) or self.private_file(k) is not None:
                    return self.call(k,[],bare=True)
                if self.locate(k) is not None and IDENT.fullmatch(k):
                    # MATLAB with a file of the name in the folder: bare true / Inf stay the built-in, bare pi
                    # (like eps) calls the file; other spellings are not verified
                    if k=="pi":
                        return self.call(k,[],bare=True)
                    if k not in ("true","Inf"):
                        raise FxError("UNSUPPORTED",k,f"{k} is shadowed by {self.locate(k).name} and it is not "
                                      f"verified whether the bare name takes the built-in or the file")
            if k in ("true","false"):
                return scalar(k=="true","logical")
            if k in ("Inf","inf"):   # (INF / iNf are not names: MATLAB undefined)
                return scalar(math.inf)
            if k=="pi":
                return scalar(math.pi)
            return self.call(k,[],bare=True)
        if t=="guarded_power":
            return self.guarded_power(node)
        if t=="grid":
            return grid([[self.eval(v) for v in row] for row in node[1]],node[2])
        if t=="range":
            return sequence(*(self.eval(v) for v in node[1:]))
        if t=="binary" and node[1] in ("&&","||"):
            def condition(operand):
                operand_value = self.eval(operand)
                _no_logical_nan(operand_value, node[1])
                value = number(operand_value)
                if isinstance(value, complex):
                    raise FxError("NATIVE_REJECTION", node[1], "Short-circuit operands must be real.", native_id="MATLAB:nologicalcomplex")
                return bool(value)
            left=condition(node[2])
            if (node[1]=="&&" and not left) or (node[1]=="||" and left):
                return scalar(left,"logical")
            return scalar(condition(node[3]),"logical")
        if t=="binary":
            op = node[1]
            a = self.eval(node[2])
            consumer = (op if op in ("&", "|") and isinstance(a, Array)
                        and a.kind in ("double", "logical") and len(a.data) == 1 else None)
            b = self.eval(node[3], logical_consumer=consumer)
            if (logical_consumer and op in ("^", ".^") and isinstance(a, Array) and isinstance(b, Array)
                    and a.kind == b.kind == "double" and len(a.data) == len(b.data) == 1):
                base, exponent = a.data[0], b.data[0]
                if (isinstance(base, float) and isinstance(exponent, float) and math.isfinite(base)
                        and -2.0**64 <= base <= -2.0**-64 and 2.0**-52 <= abs(exponent) <= 1
                        and not exponent.is_integer()):
                    # The logical operation only needs to know that the result
                    # is complex; do not synthesize unsupported complex bits.
                    raise FxError("NATIVE_REJECTION", logical_consumer, "Logical operators require real values.",
                                  native_id="MATLAB:math:mustBeReal")
            if op in ("&", "|"):
                _no_logical_nan(a, op); _no_logical_nan(b, op)
            if ar.isfi(a) or ar.isfi(b):
                return ar.binary(node[1],a,b)
            if isinstance(a,Array) and isinstance(b,Array) and any(isinstance(v.kind,str) and ar.INTEGER.fullmatch(v.kind) for v in (a,b)):
                return helpers.intbinary(node[1],a,b)
            return binary(node[1],a,b)
        if t=="unary":
            v=self.eval(node[2])
            if ar.isfi(v) and node[1]=="-": return ar.element("neg",v)
            if isinstance(v,Array) and isinstance(v.kind,str) and ar.INTEGER.fullmatch(v.kind) and node[1]=="-":
                return replace(v,data=tuple(helpers.clamp_int(-x,v.kind) for x in v.data))
            need(isinstance(v,Array) and (v.kind=="double" or node[1]=="~" and v.kind=="logical"),node[1])
            if node[1]=="~":
                _no_logical_nan(v,"~")
                if ar.complex_data(v):
                    raise FxError("NATIVE_REJECTION", "~", "Logical negation requires real operands.", native_id="MATLAB:Not:operandsNotReal")
                return Array(v.rows,v.cols,tuple(not n for n in v.data),"logical")
            return v if node[1]=="+" else Array(v.rows,v.cols,tuple(-n for n in v.data))
        if t=="transpose":
            v=self.eval(node[1])
            need(isinstance(v,Array),"transpose")
            out=v.transpose()
            if node[2] and ar.complex_data(out):
                need(not ar.isfi(out),"complex fi conjugate transpose")
                out=replace(out,data=tuple(n.conjugate() for n in out.data))
            return out
        if t=="field":
            if qualified(node)=="Simulink.SimulationData.Dataset":
                return self.call(qualified(node),[])
            return self.field(self.eval(node[1]),node[2])
        _,base,op,args=node
        name=qualified(base)
        if op=="(" and (base[0]=="var" and name not in self.workspace or name=="Simulink.SimulationData.Dataset"):
            previous=self.requested
            self.requested=1
            try:
                if len(args) == 1 and name in ("int64", "uint64") and not (self.locals and name in self.locals[-1]) and self.private_file(name) is None and self.locate(name) is None:
                    value = helpers.wide_literal(name, args[0])
                    if value is not None:
                        return scalar(value, name)
                arguments = [self.eval(v) for v in args]
            finally: self.requested=previous
            return self.call(name,arguments)
        if base[0]=="field" and op=="(":
            x=self.eval(base[1])
            if isinstance(x,fx._Math) and base[2] in ("add","sub","mpy"):
                argv=[self.eval(v) for v in args]
                need(len(argv)==2 and all(ar.isfi(v) for v in argv),"fimath method")
                argv = ar.expand_pair(*argv)
                result = ar.element({"add":"add","sub":"sub","mpy":"mul"}[base[2]],*(replace(v,fimath=x) for v in argv))
                return replace(result, fimath=None)
            if isinstance(x,Dataset):
                return self.call(base[2],[x]+[self.eval(v) for v in args])
            if isinstance(x,SimOutput) and base[2]=="get":
                argv=[self.eval(v) for v in args]
                arity(argv,1,"get")
                return self.field(x,argv[0])
            v=self.field(x,base[2])
        else:
            v=self.eval(base)
        if isinstance(v,Outer):
            need(op=="(" and len(args)==2,"large implicit expansion index")
            indices=[]
            for arg,length in zip(args,(v.rows,v.cols)):
                self.index_end.append(length)
                try:indices.append(integer(self.eval(arg))-1)
                finally:self.index_end.pop()
            i,j=indices
            need(0<=i<v.rows and 0<=j<v.cols,"array index")
            return scalar(v.at(i,j),v.kind)
        if isinstance(v,Closure) and op=="(":
            # arguments request one output each, also when the handle itself is called as a statement (nargout 0)
            outer_requested=self.requested
            self.requested=1
            try: argv=[self.eval(arg) for arg in args]
            finally: self.requested=outer_requested
            need(len(argv)==len(v.names),"anonymous function")
            before=self.workspace
            self.workspace=dict(v.workspace,**dict(zip(v.names,argv)))
            self.code_files.append(v.origin)
            self.locals.append(v.local_functions if v.local_functions is not None else {})
            try: return self.eval(v.expr)
            finally:
                self.workspace=before
                self.locals.pop()
                self.code_files.pop()
        argv=self.index_args(v,args)
        if isinstance(v,Dataset) and op=="{":
            arity(argv,1,"Dataset index")
            return v.get(argv[0])
        if isinstance(v,Port) and op=="(" and len(argv)==1 and integer(argv[0])==1:
            return v
        return index(v,argv,op=="{")

    def index_args(self,value,args):
        if isinstance(value,Array):
            shape=value.rows,value.cols
        elif isinstance(value,str):
            shape=1,len(value)
        else:
            return [self.eval(a) for a in args]
        need(len(args) in (1,2),"array index rank")
        sizes=(math.prod(shape),) if len(args)==1 else shape
        values=[]
        for a,n in zip(args,sizes):
            self.index_end.append(n)
            try:
                values.append(self.eval(a))
            finally:
                self.index_end.pop()
        return values

    def assign(self,lhs,value):
        need(value is not VOID,"assignment","Command has no supported return value")
        t=lhs[0]
        if t=="discard": return
        if t=="var":
            self.workspace[lhs[1]]=value
        elif t=="field":
            parent=lhs[1]
            obj={} if parent[0]=="var" and parent[1] not in self.workspace else self.eval(parent)
            if ar.isfi(obj) and lhs[2]=="fimath" and isinstance(value,fx._Math):
                self.assign(parent,replace(obj,fimath=value))
                return
            if ar.isfi(obj) and lhs[2]=="int":
                need(isinstance(value,Array) and isinstance(value.kind,str) and ar.INTEGER.fullmatch(value.kind)
                     and (obj.rows,obj.cols)==(value.rows,value.cols),"fi.int assignment")
                t=obj.kind
                need(all(fx._engine()._overflow(v,t.SignednessBool,t.WordLength,"Saturate")==v for v in value.data),"fi.int range")
                self.assign(parent,replace(obj,data=value.data))
                return
            need(type(obj) is dict,lhs[2])
            self.assign(parent,{**obj,lhs[2]:value})
        elif t=="apply":
            _,base,op,args=lhs
            if base[0]=="var" and base[1] not in self.workspace:
                if op=="{": old=Array(0,0,(),"cell")
                else:
                    need(isinstance(value,Array),"indexed assignment type")
                    old=replace(value,rows=0,cols=0,data=())
            elif base[0]=="field" and isinstance(self.eval(base[1]),dict) and base[2] not in self.eval(base[1]):
                old=Array(0,0,(),"cell" if op=="{" else "double")
            else:
                old=self.eval(base)
            need(isinstance(old,Array),"indexed assignment")
            argv=self.index_args(old,args)
            old=self.grow(old,argv)
            h,w,inds=selection(old,argv)
            if op=="{":
                need(old.kind=="cell" and len(inds)==1,"cell assignment")
                values=[value]
            else:
                if ar.isfi(old):
                    value=ar.cast(value,old.kind,old.fimath,signed_zero="assign")   # the assignment's zero-sign rule (ar.zero_sign)
                    if len(args) == 1 and len(value.data) > 1 and len(value.data) != len(inds):
                        raise FxError("NATIVE_REJECTION", "indexed assignment",
                                      "The number of right-hand values must match the selected elements.",
                                      native_id="fixed:fi:IndexAssignElementCountMismatch")
                    if ar.complex_data(value) and not ar.complex_data(old):
                        old=ar.combine(old,replace(old,data=(0,)*len(old.data)))
                    elif ar.complex_data(old) and not ar.complex_data(value):
                        value=ar.combine(value,replace(value,data=(0,)*len(value.data)))
                need(isinstance(value,Array) and value.kind==old.kind and (len(value.data)==1 or
                     len(value.data)==len(inds) and (len(args)==1 or (value.rows,value.cols)==(h,w)
                        or min(h,w)==1 and min(value.rows,value.cols)==1)),"indexed assignment shape")
                values=value.data if len(value.data)!=1 else value.data*len(inds)
            data=BlockData.update(old.data,inds,values)
            self.assign(base,replace(old,data=data))
        else:
            need(False,"assignment target")

    def grow(self,old,argv):
        bounds=[max(v.data,default=0) if isinstance(v,Array) and v.kind=="double" else 0 for v in argv]
        h,w=old.rows,old.cols
        if len(argv)==1 and bounds[0]>len(old.data):
            need(h==1 or w==1 or h==w==0,"indexed growth")
            if w==1 and h!=1: h=int(bounds[0])
            else: h,w=1,int(bounds[0])
        elif len(argv)==2:
            h,w=max(h,int(bounds[0])),max(w,int(bounds[1]))
        if (h,w)==(old.rows,old.cols): return old
        need(h*w<=LIMIT,"array growth")
        fill=Array(0,0,()) if old.kind=="cell" else 0.0 if old.kind=="double" else 0
        return replace(old,rows=h,cols=w,data=tuple(old.at(r,c) if r<old.rows and c<old.cols else fill
                                                      for c in range(w) for r in range(h)))

    def print_value(self, value, name=None):
        """disp (name None) and auto-display (name given). Doubles use the supported display rules; char disp prints
        the text; logical uses the forms supported (auto-display of a scalar, disp of a scalar or a row).
        Every other class / shape has no supported layout (MATLAB prints headers, class lines, fi property blocks,
        cell braces) and is refused rather than printed bare."""
        if isinstance(value, Array) and value.kind == "double":
            print(_mdisplay.double_text(value, self.display_style, name), end="", flush=True)
            return
        if name is None and isinstance(value, str):
            if value:   # MATLAB: disp('') prints nothing
                print(value, flush=True)
            return
        if isinstance(value, Array) and value.kind == "logical" and value.rows == 1 and value.cols >= 1:
            row = "".join("   %d" % bool(x) for x in value.data)
            if name is None:   # MATLAB: a blank line follows each disp of a logical
                print(row + "\n", flush=True)
                return
            if value.cols == 1:
                print("\n%s =\n\n  logical\n\n%s\n" % (name, row), flush=True)
                return
        if (isinstance(value, Array) and isinstance(value.kind, str) and ar.INTEGER.fullmatch(value.kind)
                and value.rows == value.cols == 1):
            # MATLAB: disp(int32(-3)) is '   -3' and a blank line; w2 = int8(20) shows the header and class line
            text = "   %d\n" % value.data[0]
            if name is None:
                print(text, flush=True)
            else:
                print("\n%s =\n\n  %s\n\n%s" % (name, value.kind, text), flush=True)
            return
        kind = helpers.value_type(value) if not isinstance(value, Array) else (
            value.kind if isinstance(value.kind, str) else "fi")
        raise FxError("UNSUPPORTED", "disp" if name is None else "display",
                      f"{'disp' if name is None else 'Auto-display'} of this {kind} value "
                      f"({getattr(value, 'rows', 1)}x{getattr(value, 'cols', 1)}) has no supported display layout")

    def display_statement(self, nodes):
        values = [self.eval(node) for node in nodes]
        if not values:
            raise FxError("NATIVE_REJECTION", "display", "Not enough input arguments.", native_id="MATLAB:minrhs")
        if len(values) > 2:
            raise FxError("NATIVE_REJECTION", "display", "Too many input arguments.", native_id="MATLAB:maxrhs")
        value = values[0]
        need(isinstance(value, Array) and value.kind == "double", "display", "Only double arrays are supported")
        name = ""
        if len(values) == 2:
            name = values[1]
            if not isinstance(name, str):
                raise FxError("NATIVE_REJECTION", "display", "The second input of display must be a character vector holding the name of the displayed variable.",
                              native_id="MATLAB:display:NameMustBeString")
        elif nodes[0][0] == "var" and nodes[0][1] in self.workspace:
            name = nodes[0][1]
        self.print_value(value, name)

    def execute(self,body):
        for line,kind,*args in body:
            try:
                if kind=="statement":
                    dest,expr,muted=args
                    # Opaque simulation objects are readable, never writable as structs.
                    if dest and dest[0]=="grid":
                        need(not dest[2] and len(dest[1])==1,"multiple assignment")
                        targets=dest[1][0]
                        if len(targets) > 1 and expr[0] in ("apply", "var"):
                            vname_ = expr[1][1] if expr[0] == "apply" and expr[1][0] == "var" else expr[1]
                            v_ = self.workspace.get(vname_) if isinstance(vname_, str) else None
                            # MATLAB: [p,q] = v(1) for an array, char, struct or cell variable, and [p,q] = h with
                            # a handle variable named bare, give one value (MATLAB:needMoreRhsOutputs); a fi variable
                            # gives MATLAB:maxlhs; a handle called with arguments may return several outputs
                            one_value = v_ is not None and (expr[0] == "var" or (
                                expr[2] == "(" and not isinstance(v_, Closure)))
                            if one_value and isinstance(v_, Array) and ar.isfi(v_) and expr[0] == "apply":
                                raise FxError("NATIVE_REJECTION", "multiple assignment", "Too many output arguments.",
                                              native_id="MATLAB:maxlhs")
                            if one_value and (isinstance(v_, (Array, str, dict, Closure))):
                                raise FxError("NATIVE_REJECTION", "multiple assignment",
                                              "Insufficient number of outputs from right hand side of equal sign to satisfy assignment.",
                                              native_id="MATLAB:needMoreRhsOutputs")
                        before=self.requested
                        self.requested=len(targets)
                        try: value=self.eval(expr)
                        finally: self.requested=before
                        if (not isinstance(value,tuple) and value is not VOID and expr[0] == "apply"
                                and expr[1][0] == "var" and isinstance(self.workspace.get(expr[1][1]), Closure)):
                            # MATLAB: an anonymous function returns one value ([p,q] = h(5) with h = @(x) x)
                            raise FxError("NATIVE_REJECTION", "multiple assignment",
                                          "Insufficient number of outputs from right hand side of equal sign to satisfy assignment.",
                                          native_id="MATLAB:needMoreRhsOutputs")
                        if not isinstance(value,tuple) or len(value)!=len(targets):
                            count = len(value) if isinstance(value, tuple) else int(value is not VOID)
                            raise FxError("UNSUPPORTED", "multiple assignment",
                                          f"The right-hand expression returned {count} output(s) "
                                          f"for {len(targets)} assignment targets.")
                        for target, item in zip(targets, value):
                            self.assign(target, item)
                            if not muted and target[0] == "var" and isinstance(item, Array) and item.kind == "double":
                                self.print_value(item, target[1])
                        continue
                    bare=expr[1] if expr[0]=="var" else qualified(expr[1]) if expr[0]=="apply" else ""
                    if dest is None and expr[0] == "var" and bare not in self.workspace and not (
                            self.locals and bare in self.locals[-1]):
                        path = self.locate(bare)
                        if path and parse_file(path, path.read_text())[0] is None:
                            self.file(path, [], script=True, change_directory=False)
                            continue
                    builtin_command = (bare in ("freqz","save","format","display") and bare not in self.workspace
                            and not (self.locals and bare in self.locals[-1]) and self.private_file(bare) is None
                            and self.locate(bare) is None)
                    if dest is None and builtin_command:
                        if bare == "display":
                            need(expr[0] == "var" or expr[2] == "(", "display")
                            self.display_statement([] if expr[0] == "var" else expr[3])
                            continue
                        if bare == "format":
                            need(expr[0] == "var" or expr[2] == "(", "format")
                            modes = [] if expr[0] == "var" else [self.eval(arg) for arg in expr[3]]
                            need(not modes or modes == ["short"] or modes == ["long"], "format")
                            self.display_style = modes[0] if modes else "short"
                            continue
                        need(bare=="save","freqz plot")
                        need(expr[0]=="apply","save selected numeric variables")
                        arguments=[self.eval(arg) for arg in expr[3]]
                        try:
                            _mio.mat_save(arguments,self.workspace)
                        except (OSError,ValueError,TypeError,OverflowError) as err:
                            raise FxError("UNSUPPORTED","save",str(err),operation="save") from err
                        continue
                    named_variable = expr[0] == "var" and bare in self.workspace
                    # a user function called as a statement (no output requested) sees nargout 0 (MATLAB)
                    statement_call = (dest is None and not named_variable and expr[0] in ("apply", "var") and bare
                                      and ((self.locals and bare in self.locals[-1]) or self.private_file(bare)
                                           or self.locate(bare)
                                           or (expr[0] == "apply" and isinstance(self.workspace.get(bare), Closure))))
                    previous_requested = self.requested
                    if statement_call:
                        self.requested = 0
                    try:
                        value=self.eval(expr)
                    finally:
                        self.requested = previous_requested
                    if dest is None and bare == "load" and bare not in self.workspace and not (self.locals and bare in self.locals[-1]) and self.locate(bare) is None:
                        self.workspace.update(value)
                        continue
                    if dest is None and bare in ("tic","toc","cd","addpath","fprintf") and bare not in self.workspace and not (self.locals and bare in self.locals[-1]) and self.locate(bare) is None:
                        if bare=="tic": self.last_tic=value.data[0]
                        if bare=="toc": print(f"Elapsed time is {number(value):.6f} seconds.", flush=True)
                        if bare=="cd" and (expr[0]=="var" or not expr[3]): print(value, flush=True)
                        continue
                    if dest:
                        self.assign(dest,value)
                    elif not named_variable and value is not VOID and not isinstance(value,Handle):
                        self.workspace["ans"]=value
                    if not muted and value is not VOID and not isinstance(value,Handle):
                        if dest is None:
                            self.print_value(value, bare if named_variable else "ans")
                        elif dest[0] == "var":
                            self.print_value(value, dest[1])
                        elif (dest[0] == "apply" and dest[1][0] == "var"
                              and isinstance(self.workspace[dest[1][1]], Array)
                              and self.workspace[dest[1][1]].kind == "double"):
                            name = dest[1][1]
                            self.print_value(self.workspace[name], name)
                        else:
                            # MATLAB displays the whole updated variable (struct field list, cell braces, fi
                            # property block); none of those layouts is supported, so refused instead of echoing the
                            # right-hand side
                            raise FxError("UNSUPPORTED","display","Display after an unsuppressed assignment to a "
                                          "struct field, cell element or fi element has no supported layout")
                elif kind in ("break","return","continue"):
                    raise Flow(kind)
                elif kind=="clear_functions":
                    need(getattr(self,"active_keep",None) is None
                         and "functions" not in self.workspace and "clear" not in self.workspace
                         and not (self.locals and "clear" in self.locals[-1]) and self.locate("clear") is None,
                         "clear functions","Requires a script or base workspace and an unshadowed command")
                    need(not any(path in self.files and values for (path,_),values in self.persist.items()),
                         "clear functions","Active file has local persistent state")
                    self.persist.clear()
                    self.resolved_names.clear()
                    self.directory_files.clear()
                elif kind=="persistent":
                    need(self.files and self.locals,"persistent")
                    # The invocation owns this frame, including recursive calls.
                    keep=self.active_keep
                    for k in args[0]:
                        self.workspace[k]=keep.setdefault(k,Array(0,0,()))
                elif kind=="switch":
                    expr,cases,other=args
                    key=self.eval(expr)
                    if isinstance(key,Array) and key.kind!="cell" and len(key.data)!=1:
                        # MATLAB: switch [] / [1 2] / zeros(1,0) is MATLAB:badSwitchExpression
                        raise FxError("NATIVE_REJECTION","switch","SWITCH expression must be a scalar or a character vector.",
                                      native_id="MATLAB:badSwitchExpression")
                    for label,branch in cases:
                        v=self.eval(label)
                        items=v.data if isinstance(v,Array) and v.kind=="cell" else (v,)
                        if any(typed_equal(key,item) for item in items):
                            self.execute(branch)
                            break
                    else:
                        self.execute(other)
                else:
                    var,cond,yes,no=args
                    v=self.eval(cond)
                    if kind=="if":
                        need(isinstance(v,Array) and v.kind in ("logical","double"),"if")
                        if v.kind=="double" and any(x!=x for x in v.data):
                            raise FxError("NATIVE_REJECTION","if","NaN's cannot be converted to logicals.",
                                          native_id="MATLAB:nologicalnan")
                        self.execute(yes if v.data and all(v.data) else no)
                    elif kind=="while":
                        count=0
                        _no_logical_nan(v,"while")
                        while isinstance(v,Array) and v.kind in ("double","logical") and v.data and all(v.data):
                            count+=1
                            need(count<=LIMIT,"while iteration limit")
                            if self.loop_body(yes): break
                            v=self.eval(cond)
                            _no_logical_nan(v,"while")
                        need(isinstance(v,Array) and v.kind in ("double","logical"),"while condition")
                    else:
                        if isinstance(v, Array) and v.kind == "cell" and v.rows == 1 and v.cols:
                            for item in v.data:
                                self.workspace[var] = Array(1, 1, (item,), "cell")
                                if self.loop_body(yes):
                                    break
                            continue
                        need(isinstance(v,Array) and v.kind=="double" and v.rows==1,"for")
                        if not v.data:   # MATLAB: an empty range leaves the loop variable empty (0 x 0)
                            self.workspace[var]=Array(0,0,())
                            continue
                        guarded=("min","max","sqrt","idivide","bitshift","double","fi","mod","numel","length","abs","floor","round","bitsra","int8","int16","int32","int64","uint8","uint16","uint32","uint64")
                        # only names the loop uses, and only where a file could take the call: a local function, a
                        # private/ file, a class method or a path file
                        used=self.loop_names(yes) if len(v.data)>=64 else set()
                        # any shadowing file of a used guarded name keeps the loop in the interpreter: the lowering
                        # folds calls for argument classes that are not verified (length(cell), min(int8,int8))
                        shadowed=any(self.locals and k in self.locals[-1] or self.private_file(k) or self.class_method(k) or
                                     self.locate(k) for k in guarded if k in used)
                        if not shadowed and _mloop.try_loop(self.workspace,var,v.data,yes): continue
                        if not shadowed and _mtypedloop.try_typed(self.workspace,var,v.data,yes,Closure,self.locals[-1] if self.locals else {}): continue
                        for n in v.data:
                            self.workspace[var]=scalar(n)
                            if self.loop_body(yes): break
            except FxError as e:
                e.detail.setdefault("line",line)
                raise

    def loop_names(self,body):
        """Names a lowered loop may evaluate: the body's, plus those inside the local functions and handle bodies it
        reaches (they are inlined), transitively."""
        names=_mtypedloop.mentions(body,set())
        todo=list(names); seen=set()
        local_fns=self.locals[-1] if self.locals else {}
        while todo:
            k=todo.pop()
            if k in seen: continue
            seen.add(k)
            more=set()
            if k in local_fns:
                _mtypedloop.mentions(local_fns[k][1],more)
            v=self.workspace.get(k)
            if isinstance(v,Closure):
                _mtypedloop.mentions(v.expr,more)
            for m in more-names:
                names.add(m); todo.append(m)
        return names

    def loop_body(self,body):
        try: self.execute(body)
        except Flow as e:
            if e.kind=="return": raise
            return e.kind=="break"
        return False

    def run(self,text):
        prestart(text)
        self.directory_files.clear()
        self.resolved_names.clear()
        hdr,body,local=Parser(text).functions()
        need(hdr is None and not local,"batch function declaration")
        try:
            self.execute(body)
        except Flow as e:
            need(e.kind=="return",e.kind)
        finally:
            for stream,_ in self.handles.values(): stream.close()
            self.handles.clear()


def qualified(node):
    if node[0]=="var":
        return node[1]
    if node[0]=="field":
        return qualified(node[1])+"."+node[2]
    return ""


def display(v):
    if isinstance(v,Outer): need(False,"display large implicit expansion")
    if isinstance(v,str):
        return v
    if isinstance(v,Array) and v.kind!="cell":
        vals=real_data(v)
        return "\n".join("   ".join(format(vals[c*v.rows+r],".12g") for c in range(v.cols)) for r in range(v.rows))
    return type(v).__name__


def main(argv=None):
    a=sys.argv[1:] if argv is None else argv
    while a and a[0] in ("-nodisplay","-nosplash"):
        a=a[1:]
    if len(a)!=2 or a[0]!="-batch":
        print('Usage: fxsim-matlab -batch "<statements>"',file=sys.stderr)
        return 2
    try:
        Session().run(a[1])
        return 0
    except (FxError,OSError,RecursionError,ValueError,TypeError,ArithmeticError,IndexError,KeyError,AttributeError) as e:
        d=e.detail if isinstance(e,FxError) else dict(code="UNSUPPORTED",where="batch",message=str(e))
        prefix="not supported by fxsim: " if d["code"]=="UNSUPPORTED" and "not supported by fxsim" not in d["message"] else ""
        print(f"Error using {d.get('operation',d['where'])}\n{prefix}{d['message']}\n"+json.dumps(d,ensure_ascii=False),file=sys.stderr,flush=True)
        return 1

"""The typed-loop lowering of fi loops (fxsim/_mtypedloop.py: 5-argument fi(v,s,w,f,F) with loop-invariant arguments,
double-scalar abs / floor / round / min / max, bitsra on fi, numel / length of an unassigned array, a first
assignment that may change a variable's type) gives the interpreter's bytes.

1. Differential (generator families: FIR constructor forms, word-length sweeps, loop-variant arguments, NCO
   helpers, invalid numerictypes, targeted cases, and shape-dependent arguments -- numel / length / size / ndims /
   isempty / end of scalars, rows, columns, matrices and empty arrays): the 12 hand scripts (m/*.m) and the generated scripts (gen.py, seeds below) are run through the
   batch entry twice in this process -- once with the typed lowering switched off (the interpreter, the only
   reference) and once as shipped -- and must agree on exit code, stdout and stderr byte for byte. At least a fifth
   of the generated scripts must actually take the lowered path (counted), so the comparison is not vacuous.
2. Three name-resolution scripts (names/: a handle rebound in the loop, a closure whose builtin name the caller
   assigns afterwards, a local function parameter named nargin) exit 0 with the same one-character output on both
   paths.
3. Mutation controls: each mutant of the lowering code is loaded in place of the module and must change the
   bytes of at least one script of the same set. (Mutants that cannot change a result are not listed: a fimath
   variable can only change by an assignment the lowering refuses; the signedness range check only repeats
   numerictype's own; a self-reference read describes the variable first; a first-written variable that skips the
   kill check never gets a slot and falls back; the shadowed-numel check exists at two sites, so it is mutated at
   both.)
usage: check.py [N_GENERATED] [--no-mutants]   (default 800, with mutants)"""
import contextlib
import io
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(HERE)]
sys.dont_write_bytecode = True
from fxsim import _mbatch as mb  # noqa: E402
from fxsim import _mtypedloop as TL  # noqa: E402
import gen  # noqa: E402

SEED0 = 20261205
FM0 = "fm0=self.ws.get(args[4][1]);ensure(isinstance(fm0,fx._Math))\n                try:"
MUTANTS = {
    "bitsra shift off by one": ('kernel.plan("bitshift",kind[0],None,kind[1],-k)',
                                'kernel.plan("bitshift",kind[0],None,kind[1],-k-1)'),
    "round sign dropped": ("whole+math.copysign(1,v) if", "whole+1 if"),
    "floor as ceil": ("    r=float(math.floor(v))\n    return math.copysign(0.0,v) if r==0 else r",
                      "    r=float(math.ceil(v))\n    return math.copysign(0.0,v) if r==0 else r"),
    "floor loses the sign of zero": ("    r=float(math.floor(v))\n    return math.copysign(0.0,v) if r==0 else r",
                                     "    r=float(math.floor(v))\n    return r"),
    "numel off by one": ('return float(math.prod(shape)) if e[1][1]=="numel"', 'return float(math.prod(shape))+1 if e[1][1]=="numel"'),
    "end of an empty array lowered": ('ensure(len(self.ws[name].data) > 0)   # end of an empty array: the interpreter\'s own error',
                                      'pass'),
    "signedness flipped": ("%styp=fx.numerictype(sg,wl,fl)" % FM0, "%styp=fx.numerictype(1-sg,wl,fl)" % FM0),
    "word length 1 as 2": ("%styp=fx.numerictype(sg,wl,fl)" % FM0, "%styp=fx.numerictype(sg,2 if wl==1 else wl,fl)" % FM0),
    "word length capped at 64": ("%styp=fx.numerictype(sg,wl,fl)" % FM0, "%styp=fx.numerictype(sg,min(wl,64),fl)" % FM0),
    "4-argument signedness flipped": ("ensure(sg in (0,1))\n                try:typ=fx.numerictype(sg,wl,fl)",
                                      "ensure(sg in (0,1))\n                try:typ=fx.numerictype(1-sg,wl,fl)"),
    "fi source loses its fimath": ('return f"{self.bind(cast)}({v})",(typ,fm)\n                ensure(kind=="double")',
                                   'return f"{self.bind(cast)}({v})",(typ,None)\n                ensure(kind=="double")'),
    "literal loses its fimath": ("ensure(type(value.data[0]) is int)  # signed-zero marker codes stay in the interpreter\n"
                                 "                return repr(value.data[0]),(typ,fm)",
                                 "ensure(type(value.data[0]) is int)  # signed-zero marker codes stay in the interpreter\n"
                                 "                return repr(value.data[0]),(typ,None)"),
    "literal cast with the default fimath": ("value=ar.cast(scalar(self.const(args[0])),typ,fm)",
                                             "value=ar.cast(scalar(self.const(args[0])),typ,ar.make_fimath([],None))"),
    "invariance check removed": ("ensure(n not in self.assigned and n in self.ws)", "ensure(n in self.ws)"),
    "loop variable not invariant-checked": ("self.assigned=assigned(body)|{var}", "self.assigned=assigned(body)"),
    "signed-zero literal guard removed": (
        "value=ar.cast(scalar(self.const(args[0])),typ,fm)\n                ensure(type(value.data[0]) is int)",
        "value=ar.cast(scalar(self.const(args[0])),typ,fm)\n                pass"),
    "4-argument signed-zero literal guard removed": (
        "value=ar.cast(scalar(self.const(args[0])),typ,None)\n                ensure(type(value.data[0]) is int)",
        "value=ar.cast(scalar(self.const(args[0])),typ,None)\n                pass"),
    "non-integral argument truncated": ("sg,wl,fl=[integral(self.const(a)) for a in args[1:4]]\n                ensure(sg in (0,1) and args[4]",
                                        "sg,wl,fl=[int(self.const(a)) for a in args[1:4]]\n                ensure(sg in (0,1) and args[4]"),
    "4-argument non-integral argument truncated": (
        "sg,wl,fl=[integral(self.const(a)) for a in args[1:4]]\n                ensure(sg in (0,1))\n",
        "sg,wl,fl=[int(self.const(a)) for a in args[1:4]]\n                ensure(sg in (0,1))\n"),
    "length as numel": ('return float(math.prod(shape)) if e[1][1]=="numel" else float(max(shape) if all(shape) else 0)',
                        'return float(math.prod(shape))'),
    "length ignores an empty dimension": ('else float(max(shape) if all(shape) else 0)', 'else float(max(shape))'),
    "a builtin assigned later in the loop treated as a builtin": (
        'ensure(not (name in getattr(self,"assigned",()) and name not in self.ws and name not in self.kinds))', 'pass'),
    "assigned names not shadowed": ('return name in self.ws or name in self.kinds or name in getattr(self,"assigned",())',
                                    'return name in self.ws or name in self.kinds'),
    "4-argument fi source cast with the default fimath": (
        'cast=negzero_guard(kernel.convert_type(kind[0],typ,ar.mathopts(kind[1])),kind[1],kind[0],typ)',
        'cast=negzero_guard(kernel.convert_type(kind[0],typ,ar.mathopts(None)),kind[1],kind[0],typ)'),
    "4-argument fi source drops its fimath": (
        'return f"{self.bind(cast)}({v})",(typ,kind[1])', 'return f"{self.bind(cast)}({v})",(typ,None)'),
    "4-argument literal fraction length off by one": (
        'value=ar.cast(scalar(self.const(args[0])),typ,None)',
        'value=ar.cast(scalar(self.const(args[0])),fx.numerictype(sg,wl,fl+1),None)'),
    "a rebound handle called as its old function": (
        'ensure(name not in getattr(self,"assigned",()) and name not in self.kinds)\n                ensure(len(args)==len(obj.names))',
        'ensure(len(args)==len(obj.names))'),
    "mod in a closure body resolved in the caller's workspace": (
        'if name=="mod" and (self.lexical is not None or (name not in self.ws and name not in self.kinds)) and len(args)==2:',
        'if name=="mod" and name not in self.ws and name not in self.kinds and len(args)==2:'),
    "constant product as sum": ('v=a+b if e[1]=="+" else a-b if e[1]=="-" else a*b',
                                'v=a+b if e[1]=="+" else a-b if e[1]=="-" else a+b'),
    "constant unary minus dropped": ('v=self.const(e[2]);return -v if e[1]=="-" else v',
                                     'v=self.const(e[2]);return v'),
    "shadowed numel not checked (both sites)": [
        ('if name in ("numel","length") and not self.shadowed(name) and len(args)==1:',
         'if name in ("numel","length") and len(args)==1:'),
        ('ensure(n not in self.assigned and isinstance(self.ws.get(n),Array) and not self.shadowed(e[1][1]))',
         'ensure(n not in self.assigned and isinstance(self.ws.get(n),Array))')],
    "double max as min": ("return f\"{self.bind(_nanmin if name == 'min' else _nanmax)}({left},{right})\", \"double\"",
                          "return f\"{self.bind(_nanmax if name == 'min' else _nanmin)}({left},{right})\", \"double\""),
    "double min / max without the NaN rule": (
        "return f\"{self.bind(_nanmin if name == 'min' else _nanmax)}({left},{right})\", \"double\"",
        "return f\"{name}({left},{right})\", \"double\""),
}


def run_script(src, lower=True, files=None):
    """exit / stdout / stderr of one batch run; files (relative path -> text) are written into a fresh temporary
    folder that is the current folder of the run ('@DIR@' in src is that folder)."""
    if files is None:
        return _run_script(src, lower)
    import os
    import tempfile
    here_ = os.getcwd()
    with tempfile.TemporaryDirectory(prefix="typed_loop_fi5_") as d:
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            Path(d, rel).write_text(text)
        os.chdir(d)
        try:
            return _run_script(src.replace("@DIR@", d), lower)
        finally:
            os.chdir(here_)


def _run_script(src, lower=True):
    orig = mb._mtypedloop.try_typed
    hit = [0]
    if lower:
        def counting(*a, **k):
            ok = orig(*a, **k)
            hit[0] += bool(ok)
            return ok
        mb._mtypedloop.try_typed = counting
    else:
        mb._mtypedloop.try_typed = lambda *a, **k: False
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                rc = mb.main(["-batch", src])
            except SystemExit as e:
                rc = e.code
    finally:
        mb._mtypedloop.try_typed = orig
    return (rc, out.getvalue(), err.getvalue()), hit[0]


def mutant_module(src):
    m = types.ModuleType("fxsim._mtypedloop")
    m.__package__ = "fxsim"
    m.__file__ = TL.__file__
    exec(compile(src, TL.__file__, "exec"), m.__dict__)
    return m


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n_gen = int(args[0]) if args else 800
    with_mutants = "--no-mutants" not in sys.argv
    scripts = [("hand_" + p.stem, p.read_text(), None) for p in sorted((HERE / "m").glob("*.m"))]
    scripts += [g if len(g) == 3 else g + (None,) for g in (gen.gen(SEED0 + k) for k in range(n_gen))]
    ref, fails, lowered = [], [], 0
    for name, text, files in scripts:
        want, _ = run_script(text, lower=False, files=files)
        got, hit = run_script(text, lower=True, files=files)
        ref.append(want)
        lowered += hit > 0 and not name.startswith("hand_")
        if got != want:
            fails.append((name, want[0], got[0], want[1][-120:], got[1][-120:], got[2][-160:]))
    if lowered * 5 < n_gen:
        fails.append(("too few scripts took the lowered path", lowered, n_gen))
    base = Path(TL.__file__).read_text()
    survived = []
    for label, edits in (MUTANTS.items() if with_mutants else ()):
        edits = edits if isinstance(edits, list) else [edits]
        src = base
        for old, new in edits:
            if src.count(old) != 1:
                fails.append(("mutant target not unique", label, src.count(old)))
            src = src.replace(old, new)
        saved = mb._mtypedloop
        mb._mtypedloop = mutant_module(src)
        try:
            caught = any(run_script(text, files=files)[0] != want for (_, text, files), want in zip(scripts, ref))
        finally:
            mb._mtypedloop = saved
        if not caught:
            survived.append(label)
    # the gate in _mbatch: a user file or local function of a name the lowering evaluates keeps the loop in the
    # interpreter; with the six names taken out of it, some shadowing script must differ
    if with_mutants:
        msrc = Path(mb.__file__).read_text()
        six = '"numel","length","abs","floor","round","bitsra",'
        if msrc.count(six) != 1:
            fails.append(("gate mutant target not unique", msrc.count(six)))
        else:
            gate = types.ModuleType("fxsim._mbatch")
            gate.__package__ = "fxsim"
            gate.__file__ = mb.__file__
            exec(compile(msrc.replace(six, ""), mb.__file__, "exec"), gate.__dict__)
            real = sys.modules["fxsim._mbatch"]
            caught = False
            try:
                sys.modules["fxsim._mbatch"] = gate
                globals()["mb"] = gate
                caught = any(run_script(text, files=files)[0] != want for (n_, text, files), want in zip(scripts, ref)
                             if n_.startswith("shadow"))
            finally:
                sys.modules["fxsim._mbatch"] = real
                globals()["mb"] = real
            if not caught:
                survived.append("six names missing from the typed-loop gate")
    # the interpreter binds a parameter named nargin / nargout to the argument, not the count: with that reverted, a
    # nargin_param script must differ
    if with_mutants:
        msrc = Path(mb.__file__).read_text()
        fixed = "self.workspace=dict(dict(nargin=scalar(len(args)),nargout=scalar(requested)),**bound)"
        if msrc.count(fixed) != 1:
            fails.append(("nargin mutant target not unique", msrc.count(fixed)))
        else:
            mut = types.ModuleType("fxsim._mbatch")
            mut.__package__ = "fxsim"
            mut.__file__ = mb.__file__
            exec(compile(msrc.replace(fixed, "self.workspace=dict(bound,nargin=scalar(len(args)),"
                                             "nargout=scalar(requested))"), mb.__file__, "exec"), mut.__dict__)
            real = sys.modules["fxsim._mbatch"]
            try:
                sys.modules["fxsim._mbatch"] = mut
                globals()["mb"] = mut
                caught = any(run_script(text, files=files)[0] != want for (n_, text, files), want in zip(scripts, ref)
                             if n_.startswith("nargin_param"))
            finally:
                sys.modules["fxsim._mbatch"] = real
                globals()["mb"] = real
            if not caught:
                survived.append("parameter named nargin bound to the argument count")
    if survived:
        fails.append(("mutants not caught", survived))
    # three name-resolution scripts (64 iterations; stdout is one character): both paths agree
    for fname in ("rebound_handle.m", "captured_mod.m", "local_nargin.m"):
        src = (HERE / "names" / fname).read_text()
        got = [run_script("run('%s');" % fname, lower=lower, files={fname: src})[0] for lower in (False, True)]
        if got[0] != got[1] or got[0][0] != 0 or len(got[0][1]) != 1:
            fails.append(("name resolution", fname, got[0][:2], got[1][:2]))
    for f in fails[:20]:
        print("FAIL", f)
    print("%d scripts (%d generated, %d of them lowered), %d mutants, %d failures"
          % (len(scripts), n_gen, lowered, len(MUTANTS), len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

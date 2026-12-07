"""Random MATLAB scripts for the typed-loop lowering of fi loops (the 5-argument fi(v,s,w,f,F) constructor with
loop-invariant arguments, double-scalar abs / floor / round / min / max, bitsra on fi, a first assignment that may
change a variable's type). Every script is valid input for the interpreter; many of them are meant to fall back.
gen(seed) -> (scenario, script text) or (scenario, script text, files)."""
import random

RM = ["Floor", "Nearest", "Round", "Convergent", "Zero", "Ceiling"]
OM = ["Wrap", "Saturate"]
MODES = ["FullPrecision", "KeepMSB", "KeepLSB", "SpecifyPrecision"]


def fimath(r, name="F"):
    sm, pm = r.choice(MODES), r.choice(MODES)
    s = "'RoundingMethod','%s','OverflowAction','%s','SumMode','%s','ProductMode','%s'" % (
        r.choice(RM), r.choice(OM), sm, pm)
    if sm != "FullPrecision":
        s += ",'SumWordLength',%d" % r.randint(8, 48)
    if sm == "SpecifyPrecision":
        s += ",'SumFractionLength',%d" % r.randint(-4, 34)
    if pm != "FullPrecision":
        s += ",'ProductWordLength',%d" % r.randint(8, 48)
    if pm == "SpecifyPrecision":
        s += ",'ProductFractionLength',%d" % r.randint(-4, 34)
    return "%s = fimath(%s);" % (name, s)


def word(r):
    return r.choice([1, 2, 7, 8, 12, 16, 24, 31, 32, 33, 40, 63, 64, 65, 100, 127, 128] + list(range(6, 30)))


def ctor(r, sg, aw, af):
    lit = r.choice(["0", "0.5", "-0.25", "-0", "0.75", "-1.5", "1e-3"])
    return r.choice([
        ("lit5", "fi(%s,%d,%d,%d,F)" % (lit, sg, aw, af)),
        ("var3", "fi(0,T,F)"),
        ("expr5", "fi(%s,%d,wl+0,fl*1,F)" % (lit, sg)),
        ("expr5neg", "fi(%s,sg,wl-1+1,-fl+2*fl,F)" % lit),
        ("numel5", "fi(0,%d,numel(b)+%d,%d,F)" % (sg, aw, af)),
        ("fisrc5", "fi(u(1)*2,%d,%d,%d,F)" % (sg, aw, af)),
        ("dblsrc5", "fi(x(1),%d,%d,%d,F)" % (sg, aw, af)),
        ("arg4", "fi(%s,%d,%d,%d)" % (lit, sg, aw, af)),
        ("arg4expr", "fi(%s,%d,wl+0,fl*1)" % (lit, sg)),
        ("fisrc4", "fi(u(1)*2,%d,%d,%d)" % (sg, aw, af)),
        ("fisrc4plain", "fi(u(1),%d,%d,%d)" % (sg, aw, af)),
    ])


def fir(r):
    sg, w = r.randint(0, 1), r.randint(4, 24)
    f = r.randint(-2, w + 2)
    aw, af = word(r), r.randint(-6, 40)
    N, nt = r.choice([70, 96, 130]), r.randint(2, 7)
    form, c = ctor(r, sg, aw, af)
    L = [fimath(r),
         "x = %s*sin((0:%d)'*%.3f) + %s;" % (r.choice(["0.3", "0.9", "1.9", "3.5", "-2.2"]), N - 1,
                                             r.uniform(0.01, 0.6), r.choice(["0", "0.1", "-0.2"])),
         "b = %s;" % r.choice(["(1:%d)/%d" % (nt, nt * nt), "sin(1:%d)/4" % nt, "-(1:%d)/7" % nt]),
         "u = fi(x,%d,%d,%d,F); bq = fi(b,1,%d,%d,F);" % (sg, w, f, w, r.randint(0, w - 1)),
         "T = numerictype(%d,%d,%d); wl = %d; fl = %d; sg = %d;" % (sg, aw, af, aw, af, sg),
         "y = zeros(%d,1); pk = 0; cnt = 0; ph = fi(0,%d,%d,%d,F);" % (N, sg, max(aw, 2), af)]
    upd = r.choice(["acc(:) = acc + u(n-j+1)*bq(j);", "acc = acc + u(n-j+1)*bq(j);", "acc(:) = acc - u(n-j+1);"])
    tail = r.choice(["y(n) = double(acc);", "y(n) = floor(double(acc)*4);", "y(n) = round(double(acc)*8)/8;",
                     "y(n) = abs(double(acc));"])
    extra = r.choice(["", "pk = max(pk,abs(double(acc)));", "if abs(double(acc))>0.5, cnt = cnt+1; end",
                      "pk = min(pk,double(acc));", "ph = bitsra(acc,%d);" % r.randint(0, 6),
                      "ph = bitsra(acc,%d);" % r.choice([-1, 129, 200])])
    loopn = r.choice(["numel(bq)", str(nt), "length(b)"])
    L += ["for n = %d:numel(u)" % nt, "  acc = %s;" % c, "  for j = 1:%s" % loopn, "    " + upd, "  end",
          "  " + tail] + (["  " + extra] if extra else []) + ["end",
          "disp(sum(y)); disp(pk); disp(cnt); disp(bin(acc)); disp(double(acc)); disp(bin(ph));"]
    return "fir_" + form, "\n".join(L) + "\n"


def fir4(r):
    """the textbook FIR with the 4-argument constructor (no fimath argument): accumulators re-built each sample,
    sources with and without a local fimath."""
    sg, w = r.randint(0, 1), r.randint(6, 20)
    aw, af = r.choice([16, 24, 32, 33, 40, 64, 65]), r.randint(0, 31)
    usef = r.random() < 0.5
    L = [fimath(r), "x = %s*sin((0:99)'*%.3f);" % (r.choice(["0.4", "0.9", "1.7"]), r.uniform(0.02, 0.5)),
         "b = sin(1:%d)/4;" % r.randint(3, 8),
         ("u = fi(x,%d,%d,%d,F); bq = fi(b,1,%d,%d,F);" if usef else "u = fi(x,%d,%d,%d); bq = fi(b,1,%d,%d);")
         % (sg, w, w - 2, w, w - 3), "y = zeros(100,1);",
         "for n = numel(b):100", "  acc = fi(0,%d,%d,%d);" % (1, aw, af), "  for j = 1:numel(b)",
         "    acc(:) = acc + u(n-j+1)*bq(j);", "  end", "  y(n) = double(acc);", "end",
         "disp(sum(y)); disp(bin(acc));"]
    return "fir4", "\n".join(L) + "\n"


def sweep(r):
    """word-length sweeps: the constructor arguments vary between iterations of an outer loop."""
    sg = r.randint(0, 1)
    L = [fimath(r), "x = 0.7*sin((0:79)'*0.21); err = 0; last = 0;",
         "for wl = %d:%d" % (r.randint(4, 10), r.randint(11, 20)),
         "  u = fi(x,%d,wl,wl-2,F);" % sg,
         "  for n = 1:numel(u)",
         "    acc = fi(0,%d,%s,%s,F);" % (sg, r.choice(["wl+4", "wl", "2*wl"]), r.choice(["wl-2", "wl", "3"])),
         "    acc(:) = acc + u(n);",
         "    err = max(err,abs(double(acc)-x(n)));",
         "  end",
         "  last = double(acc);",
         "end", "disp(err); disp(last);"]
    return "sweep", "\n".join(L) + "\n"


def variant(r):
    """an argument assigned inside the loop (loop variable, while counter, body assignment, fimath change)."""
    kind = r.choice(["loopvar", "bodyassign", "while", "fimathchange", "shadow", "condretype", "killed"])
    L = [fimath(r), fimath(r, "G"), "x = 0.5*cos((0:89)'*0.13); s = 0; wl = 16; fl = 8;"]
    if kind == "loopvar":
        L += ["n = 5;", "for n = 1:90", "  a = fi(0.3,1,n+8,n,F);", "  s = s + double(a);", "end"]
    elif kind == "bodyassign":
        L += ["for n = 1:90", "  a = fi(0.3,1,wl,fl,F);", "  fl = 3 + mod(n,5);", "  s = s + double(a);", "end"]
    elif kind == "while":
        L += ["k = 0;", "while k < 90", "  k = k + 1;", "  a = fi(0.125,1,k+4,4,F);", "  s = s + double(a);", "end"]
    elif kind == "fimathchange":
        L += ["for n = 1:90", "  a = fi(0.3,1,wl,fl,F);", "  F = G;", "  s = s + double(a);", "end"]
    elif kind == "shadow":
        L += ["numel = 10:20; i = [1 2 3];", "for n = 1:90", "  s = s + numel(i) + length(x);", "end"]
    elif kind == "condretype":
        L += ["v = 0;", "for n = 1:90", "  if mod(n,2)", "    v = fi(0.5,1,wl,fl,F);", "  end",
              "  s = s + double(v);", "end"]
    else:
        L += ["for n = 1:90", "  t = fi(x(n)*0+0.5,1,wl,fl,F);", "  t = double(t) + 1;", "  s = s + t;", "end"]
    L += ["disp(s);"]
    return "variant_" + kind, "\n".join(L) + "\n"


def nco(r):
    sg = r.randint(0, 1)
    w = r.choice([16, 24, 31, 32, 33, 40])
    L = [fimath(r), "inc = fi(%d,%d,%d,0,F); ph = fi(0,%d,%d,0,F); lut = sin(2*pi*(0:1023)/1024); y = zeros(200,1);" % (
            r.randint(1, 2 ** 20), sg, w, sg, w),
         "for n = 1:200", "  ph(:) = ph + inc;",
         "  " + r.choice(["k = floor(double(ph)/2^%d);" % (w - 10), "k = mod(floor(double(ph)*2^-%d),1024);" % (w - 10),
                          "k = double(bitsra(ph,%d));" % (w - 10), "k = round(double(ph)/2^%d);" % (w - 10)]),
         "  y(n) = abs(k) + min(k,3) - max(k,-3);", "end", "disp(sum(y)); disp(bin(ph));"]
    return "nco", "\n".join(L) + "\n"


def invalid(r):
    """numerictype arguments the constructor rejects (zero / huge word length, a non-integer, signedness 2)."""
    bad = r.choice(["0,0,0", "1,0,0", "2,16,8", "1,16.5,8", "1,129,0", "1,16,-300", "-1,8,0", "0,12,3.5", "1,8.25,0",
                    "1,16,7.5"])
    form = (r.choice(["  a = fi(0.5,%s);", "  a = fi(u(1),%s);"]) if r.random() < 0.5 else "  a = fi(0.5,%s,F);") % bad
    L = [fimath(r), "u = fi(0.3,1,12,8,F); s = 0;", "for n = 1:80", form, "  s = s + double(a);", "end", "disp(s);"]
    return "invalid", "\n".join(L) + "\n"


def targeted(r):
    """cases the generic FIR rarely reaches: values of numel / length in the body, 1-bit words, arithmetic on a
    fi-sourced constructor result (its fimath decides), the wide unsigned negative literal that yields a signed-zero
    code."""
    kind = r.choice(["count", "onebit", "fisrc_arith", "szero", "rounding", "endempty"])
    L = [fimath(r), "x = 0.6*sin((0:99)'*0.17); u = fi(x,1,14,10,F); b = 1:%d; s = 0;" % r.randint(2, 9)]
    if kind == "count":
        L += ["for n = 1:100", "  s = s + numel(b) + 2*length(u) - length(b);", "end", "disp(s);"]
    elif kind == "onebit":
        sg = r.randint(0, 1)
        L += ["a = fi(0,%d,1,%d,F);" % (sg, r.randint(-1, 2)), "for n = 1:100",
              "  a = fi(%s,%d,1,%d,F);" % (r.choice(["0.5", "1", "-0.5", "2"]), sg, r.randint(-1, 2)),
              "  s = s + double(a);", "end", "disp(s); disp(bin(a));"]
    elif kind == "endempty":
        L += ["E = %s;" % r.choice(["zeros(0,3)", "zeros(1,0)", "[]", "zeros(3,0)"]), "for n = 1:80",
              "  s = s + E(end);", "end", "disp(s);"]
    elif kind == "rounding":
        L += ["for n = 1:100", "  a = fi(u(n),1,14,%d,F);" % r.randint(1, 4),
              "  s = s + round(-double(a)*4 - 0.5) + round(double(a)*2 + 0.5) + floor(-double(a)) + abs(-double(a));",
              "end", "disp(s);"]
    elif kind == "fisrc_arith":
        L += ["for n = 1:100", "  a = fi(u(n),1,%d,%d,F);" % (r.randint(6, 20), r.randint(2, 12)),
              "  c = a*a + a;", "  s = s + double(c);", "end", "disp(s); disp(bin(c));"]
    else:
        L = ["F = fimath('RoundingMethod','%s','OverflowAction','%s');" % (r.choice(["Round", "Zero", "Ceiling",
                                                                                     "Nearest", "Floor"]),
                                                                          r.choice(OM)),
             "s = 0;", "for n = 1:100",
             "  acc = fi(%s,0,%d,%d,F);" % (r.choice(["-0.25", "-0", "-0.75", "-1e-9"]), r.choice([16, 64, 65, 70, 128]), r.randint(0, 3)),
             "  s = s + double(acc);", "end", "disp(s);", "t = 0;", "for n = 1:100",
             "  acc = fi(%s,0,%d,%d);" % (r.choice(["-0.25", "-0", "-0.75", "-1e-9"]), r.choice([16, 64, 65, 70, 128]), r.randint(0, 3)),
             "  t = t + double(acc);", "end", "disp(t);"]
    return "targeted_" + kind, "\n".join(L) + "\n"


SHAPES = ["ones(1,1)", "ones(1,4)", "ones(4,1)", "ones(2,3)", "ones(3,2)", "ones(3,5)", "zeros(0,3)", "zeros(3,0)",
          "zeros(0,0)", "zeros(1,0)", "(1:6)'", "magic(3)"]
SHAPE_EXPRS = ["numel(A)", "length(A)", "size(A,1)", "size(A,2)", "size(A,3)", "ndims(A)", "isempty(A)",
               "numel(A)+length(A)", "length(A)*2", "max(size(A))", "A(end)"]


def shape(r):
    """shape-dependent constructor arguments and body values: numel / length / size / ndims / isempty / end of
    scalars, rows, columns, matrices and empty arrays (MATLAB: length = max(size), 0 if a dimension is 0)."""
    a = r.choice(SHAPES)
    e1, e2 = r.choice(SHAPE_EXPRS), r.choice(SHAPE_EXPRS)
    sg = r.randint(0, 1)
    L = ["A = %s; F = fimath(); s = 0; y = fi(0,%d,8,0,F);" % (a, sg), "for k = 1:%d" % r.choice([64, 70, 100])]
    L += [r.choice(["  y = fi(%s,%d,%s+2,%d,F);" % (r.choice(["3", "-2", "0.5", "1"]), sg, e1, r.randint(-1, 2)),
                    "  y = fi(%s,%d,8,%s,F);" % (r.choice(["3", "-2", "0.5"]), sg, e1),
                    "  y = fi(1,%d,%s+%s+1,0,F);" % (sg, e1, e2)]),
          "  s = s + %s;" % e2, "end", "disp(bin(y)); disp(y.WordLength); disp(y.FractionLength); disp(s);"]
    return "shape", "\n".join(L) + "\n"


NAMES6 = ["numel", "length", "abs", "floor", "round", "bitsra"]
OLD_NAMES = ["min", "max", "mod", "double", "fi", "sqrt"]


def _use(name, r):
    """a loop statement that calls name (the lowering would evaluate it)."""
    return {"numel": "y = fi(3,1,numel(A)+%d,0,F);" % r.randint(1, 4),
            "length": "w = w + length(A);",
            "abs": "w = w + abs(x);",
            "floor": "w = w + floor(x);",
            "round": "w = w + round(x);",
            "bitsra": "y = bitsra(acc,%d);" % r.randint(1, 3),
            "min": "w = min(x,3);", "max": "w = max(x,3);", "mod": "w = mod(k,3);",
            "double": "w = double(acc);", "fi": "y = fi(3,1,8,0,F);", "sqrt": "w = sqrt(4);"}[name]


PRE = "A = %s; x = %s; w = 0; F = fimath(); y = fi(0,1,8,0,F); acc = fi(5,1,16,4,F);"


def shadow_file(r):
    """a user .m file (current folder or an addpath folder) of a name the lowering evaluates."""
    name = r.choice(NAMES6 * 2 + OLD_NAMES)
    files = {"%s.m" % name: "function r = %s(varargin)\nr = %s;\nend\n" % (name, r.choice(["100", "-7", "3"]))}
    where = r.choice(["cwd", "addpath"])
    if where == "addpath":
        files = {"sub/" + k: v for k, v in files.items()}
    L = [("addpath('@DIR@/sub'); " if where == "addpath" else "") + PRE % (r.choice(SHAPES[:6]), r.choice(["-2.5", "2.5", "1.4"])),
         "for k = 1:%d" % r.choice([64, 80]), "  " + _use(name, r), "end", "disp(w); disp(bin(y));"]
    return "shadow_file_" + where, "\n".join(L) + "\n", files


def shadow_private(r):
    """private/<name>.m next to the running script or function file (it shadows even built-ins)."""
    name = r.choice(NAMES6 * 2 + OLD_NAMES)
    files = {"private/%s.m" % name: "function r = %s(a, b, c)\nr = %s;\nend\n" % (name, r.choice(["100", "-7", "3"]))}
    body = "\n".join([PRE % (r.choice(SHAPES[:6]), r.choice(["-2.5", "2.5"])), "for k = 1:70", "  " + _use(name, r),
                      "end"])
    if r.random() < 0.5:
        files["t.m"] = body + "\ndisp(w); disp(bin(y));\n"
        return "shadow_private_script", "run('t.m');\n", files
    files["g.m"] = "function g()\n" + body + "\ndisp(w); disp(bin(y));\nend\n"
    return "shadow_private_function", "g();\n", files


def shadow_local(r):
    """a local function of such a name in a script file (run) or in a function file (called)."""
    name = r.choice(NAMES6 * 2 + OLD_NAMES)
    local = "function r = %s(varargin)\nr = %s;\nend\n" % (name, r.choice(["5", "100", "-3"]))
    body = "\n".join([PRE % (r.choice(SHAPES[:6]), r.choice(["-2.5", "2.5"])), "for k = 1:70", "  " + _use(name, r),
                      "end"])
    if r.random() < 0.5:
        files = {"t.m": body + "\ndisp(w); disp(bin(y));\n" + local}
        return "shadow_local_script", "run('t.m');\n", files
    files = {"g.m": "function g()\n" + body + "\ndisp(w); disp(bin(y));\nend\n" + local}
    return "shadow_local_function", "g();\n", files


def reassigned(r):
    """a builtin name assigned in the loop body after (or before) its call."""
    name = r.choice(NAMES6 * 2 + OLD_NAMES)
    val = r.choice(["9", "[1 2 3]", "fi(2,1,8,0,F)", "x"])
    use = _use(name, r)
    lines = ["  " + use, "  %s = %s;" % (name, val)] if r.random() < 0.7 else ["  %s = %s;" % (name, val), "  " + use]
    L = [PRE % (r.choice(SHAPES[:6]), r.choice(["-2.5", "2.5", "1"])), "for k = 1:%d" % r.choice([3, 64, 70])] + lines + \
        ["end", "disp(w); disp(bin(y));"]
    return "reassigned", "\n".join(L) + "\n"


def handle_rebound(r):
    """a function handle the loop body rebinds (to a number, an array or another handle), before or after the call."""
    h0 = r.choice(["@(x)x", "@(x)x*2", "@(x)mod(x,3)", "@(x)abs(x)"])
    newv = r.choice(["7", "[3 5 9]", "@(x)x+1", "fi(2,1,8,0,F)"])
    use = r.choice(["y = h(1);", "y = h(2);", "y = h(k);", "y = y + h(1);"])
    body = ["  h = %s;" % newv, "  " + use] if r.random() < 0.6 else ["  " + use, "  h = %s;" % newv]
    L = ["F = fimath(); h = %s; y = 0;" % h0, "for k = 1:%d" % r.choice([3, 63, 64, 100])] + body + ["end", "disp(y);"]
    return "handle_rebound", "\n".join(L) + "\n"


def closure_capture(r):
    """a closure whose body uses a builtin name or a captured variable that the caller assigns afterwards."""
    kind = r.choice(["mod", "mod", "abs", "var"])
    if kind == "var":
        f = "a = 2; f = @(x)x + a;"
        later = r.choice(["a = 9;", "a = [1 2 3];"])
    else:
        f = "f = @(x)%s;" % ("mod(x,2)" if kind == "mod" else "abs(x)")
        later = "%s = %s;" % (kind, r.choice(["[4 7]", "9", "[1 2 3 4]"]))
    where = r.choice(["before", "before", "inside", "after"])
    L = [f, "y = 0;"] + ([later] if where == "before" else []) + ["for k = 1:%d" % r.choice([3, 63, 64, 90]),
         "  y = y + %s;" % r.choice(["f(1)", "abs(f(1))", "f(k)", "double(f(3))"])] + \
        (["  " + later] if where == "inside" else []) + ["end"] + ([later] if where == "after" else []) + ["disp(y);"]
    return "closure_capture_" + kind, "\n".join(L) + "\n"


def nargin_param(r):
    """local functions with parameters named nargin / nargout (they are those parameters, not the counts)."""
    p = r.choice(["nargin", "nargout"])
    head = r.choice(["function y = g(%s)" % p, "function y = g(a, %s)" % p, "function y = g(%s, b)" % p])
    nparams = head.count(",") + 1
    body = r.choice(["    y = int8(%s);" % p, "    y = %s * 2;" % p, "    y = double(%s) + 1;" % p])
    call = "g(%s)" % ", ".join(r.choice(["abs(7)", "7", "k", "3"]) for _ in range(nparams))
    files = {"t.m": "y = 0;\nfor k = 1:%d\n    y = %s;\nend\ndisp(y);\n%s\n%s\nend\n" % (r.choice([3, 63, 64, 80]), call, head, body)}
    return "nargin_param_" + p, "run('t.m');\n", files


def negzero(r):
    """signed zeros through floor / round / abs / min / max in a lowered loop, printed with %g and num2str."""
    z = r.choice(["-0", "0", "-0.0*3", "-1e-300*0"])
    op = r.choice(["floor(z*k)", "round(z*k)", "abs(z*k)", "floor(-0.4*z)", "min(z, 0)", "max(z, -0)", "floor(z)+0"])
    L = ["z = %s; y = 1;" % z, "for k = 1:%d" % r.choice([3, 64, 70]), "  y = %s;" % op, "end",
         "fprintf('%g\\n', y); disp(sprintf('%g', y));"]
    return "negzero", "\n".join(L) + "\n"


def varargin_fn(r):
    """local functions with varargin (a 1 x N cell of the remaining arguments)."""
    head = r.choice(["function y = g(varargin)", "function y = g(a, varargin)"])
    body = r.choice(["    y = numel(varargin);", "    y = nargin + numel(varargin);", "    y = numel(varargin) * 2;"])
    nargs = r.randint(1, 3)
    call = "g(%s)" % ", ".join(r.choice(["[3 4 5]", "7", "k", "abs(-2)"]) for _ in range(nargs))
    files = {"t.m": "y = 0;\nfor k = 1:%d\n    y = %s;\nend\ndisp(y);\n%s\n%s\nend\n" % (r.choice([3, 64, 70]), call, head, body)}
    return "varargin_fn", "run('t.m');\n", files


def nan_loop(r):
    """NaN loop values through double min / max (one NaN gives the other operand; two give the first)."""
    v = r.choice(["[1:63,NaN]", "[NaN,1:70]", "[1:30,NaN,31:63,NaN]"])
    op = r.choice(["max(x,7)", "min(x,7)", "max(7,x)", "min(x,NaN)", "max(NaN,x)", "max(x,-x)"])
    L = ["y = 0;", "for x = %s" % v, "  y = %s;" % op, "end", "fprintf('%g\\n', y);"]
    return "nan_loop", "\n".join(L) + "\n"


def refused_kinds(r):
    """loops whose body the interpreter refuses (complex values, unary + on an integer): the lowered path must
    refuse alike at 64 iterations as at 63."""
    kind = r.choice(["complex", "unary_plus"])
    n = r.choice([63, 64, 100])
    if kind == "complex":
        L = ["a = %s; b = %s;" % (r.choice(["1.5", "3"]), r.choice(["2", "0.25"])),
             "for z = complex(a*ones(1,%d), b*ones(1,%d))" % (n, n), "  v = abs(z);", "end", "disp(v);"]
    else:
        L = ["a = int8(%d);" % r.randint(-9, 9), "for k = 1:%d" % n, "  y = double(+a) + k;", "end", "disp(y);"]
    return "refused_" + kind, "\n".join(L) + "\n"


def gen(seed):
    r = random.Random(seed)
    return r.choice([fir] * 5 + [fir4, fir4, sweep, variant, variant, nco, invalid, targeted, targeted, shape, shape,
                                 shape, shadow_file, shadow_local, shadow_private, reassigned, reassigned, handle_rebound,
                                 handle_rebound, closure_capture, closure_capture, nargin_param, negzero, negzero, varargin_fn, nan_loop, nan_loop,
                                 refused_kinds])(r)

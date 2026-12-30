"""check.py FXSIM_FOLDER: asks an installed fxsim all 2,475 designs again, holds every answer against the words and types your own Simulink gave (run record.m first), prints the count and
writes outcomes.csv, design by design. Ends with status 1 if an answer differs."""
import collections, concurrent.futures, csv, glob, gzip, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FX = os.path.join(os.path.abspath(sys.argv[1]), "engine", "fxgraph")

def lines(name):
    with (gzip.open if name.endswith(".gz") else open)(os.path.join(HERE, name), "rt") as f:
        return [json.loads(x) for x in f]

def ask(design):
    return json.loads(subprocess.run([FX], input=json.dumps(design["request"]), capture_output=True, text=True).stdout)

def fixed(ty):
    """(signed, bits, slope, bias) of a fixed-point or integer type in any of its spellings; None for boolean, single and double"""
    ty = ty.replace(" ", "")
    number = lambda x: float(x.replace("p", ".").replace("n", "-"))
    m = re.match(r"(u?)int(\d+)$", ty)
    if m:
        return m[1] == "", int(m[2]), 1.0, 0.0
    m = re.match(r"fixdt\((\d),(\d+),(-?\d+)\)$", ty)
    if m:
        return m[1] == "1", int(m[2]), 2.0 ** -int(m[3]), 0.0
    m = re.match(r"(?:fixdt|numerictype)\((\d),(\d+),([^,]+),([^,]+)\)$", ty)
    if m:
        return m[1] == "1", int(m[2]), float(m[3]), float(m[4])
    m = re.match(r"([su])fix(\d+)(?:_(En|E|S)([0-9pne]+?))?(?:_B([0-9pne]+))?$", ty)
    if m:
        slope = {None: lambda: 1.0, "En": lambda: 2.0 ** -int(m[4]), "E": lambda: 2.0 ** int(m[4]), "S": lambda: number(m[4])}[m[3]]()
        return m[1] == "s", int(m[2]), slope, number(m[5] or "0")
    return None

def same(reply, recorded):
    for o in recorded["outs"]:
        got = reply["outputs"]
        lanes = [got[k] for k in ([o["port"]] if o["port"] in got else ["%s[%d]" % (o["port"], i + 1) for i in range(o["w"])])]
        n = len(o["hex"]) // o["w"]; f = fixed(o["ty"])
        if len(lanes) != o["w"]:
            return "width"
        for i, lane in enumerate(lanes):
            if (fixed(lane["type"]) or lane["type"]) != (f or o["ty"]):
                return "type at %s: %s, Simulink %s" % (o["port"], lane["type"], o["ty"])
            want = [int(x, 16) for x in o["hex"][i * n:(i + 1) * n]]
            if "ints" in lane and f:
                mask = (1 << f[1]) - 1; have = [x & mask for x in lane["ints"]]; want = [x & mask for x in want]
            elif "hex" in lane:
                have = [int(x, 16) for x in lane["hex"]]
            else:
                have = [int(x) for x in lane.get("bool", [])]
            if n == 1:
                want = want * len(have)
            if have != want:
                return "words at " + o["port"]
    return ""

designs = lines("designs.jsonl.gz"); files = sorted(glob.glob(os.path.join(HERE, "simulink_*_of_*.jsonl")))
if not files:
    sys.exit("No values yet: the package holds none. Start MATLAB in this folder and run: record")
simulink = {r["name"]: r for f in files for r in lines(f)}
noted = {r["id"]: r for r in csv.DictReader(open(os.path.join(HERE, "notes.csv")))}
with concurrent.futures.ThreadPoolExecutor(os.cpu_count() or 2) as pool:
    replies = list(pool.map(ask, designs))
count = collections.Counter(); rows = []
for d, a in zip(designs, replies):
    r = simulink.get(d["id"]); note = noted.get(d["id"], {}).get("note", ""); ok = a["status"] == "ok"
    if note == "left out":
        k = "left out: Simulink does not run it" if not ok else "ANSWERED, though Simulink does not run it"
    elif not ok:
        k = "refused"
    elif note == "export passed" or (note == "not compared"):
        k = {"export passed": "answered; its export passed in Simulink (not run again here)", "not compared": "answered, not compared"}[note]
    elif r is None or r["err"]:
        k = "answered, no recording"
    else:
        w = same(a, r); k = "same words as Simulink" if not w else "WRONG"
        if w:
            print("WRONG", d["id"], d["block"], w)
    count[k] += 1; rows.append([d["id"], d["block"], k, "" if ok else "%s: %s" % (a.get("code"), a.get("message"))])
with open(os.path.join(HERE, "outcomes.csv"), "w", newline="") as f:
    csv.writer(f, lineterminator="\n").writerows([["design", "block", "outcome", "reason"]] + rows)
for k, n in count.most_common():
    print("%5d  %s" % (n, k))
sys.exit(any(k.startswith(("WRONG", "ANSWERED")) for k in count))

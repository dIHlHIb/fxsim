"""n-D Lookup table values are read as MATLAB doubles (binary64) before they are quantised to the table type: a decimal
literal whose exact value and binary64 value round to different sides of a tie must take the binary64 side.
Example: '1.49999999999999999' is 1.5 as a double (Nearest on an integer table gives 2); exactly it is just below 1.5
(it would give 1)."""
import os
import sys
from fractions import Fraction

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "ref"))
import fxcore as fc  # noqa: E402

fails = 0
for word in ("1.49999999999999999", "0.1", "-2.50000000000000001", "0.30000000000000004441"):
    table, _ = fc.lutnd_table("reshape([%s 0 0 0 0 0 0 0], [2 2 2])" % word)
    ok = table[(0, 0, 0)] == Fraction(float(word))
    print(("ok  " if ok else "FAIL"), word, "read as", table[(0, 0, 0)])
    fails += not ok
for word in ("inf", "nan"):
    try:
        fc.lutnd_table("reshape([%s 0 0 0 0 0 0 0], [2 2 2])" % word)
        print("FAIL", word, "accepted")
        fails += 1
    except ValueError as e:
        print("ok  ", word, "refused:", str(e)[:60])
print("FAILURES: %d" % fails)
sys.exit(1 if fails else 0)

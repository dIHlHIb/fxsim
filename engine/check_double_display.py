"""Check default and long display at the batch entry point, including exact whitespace.

Empty arrays: MATLAB -batch prints the class name without the help hyperlink (with and without -nodisplay)."""
import subprocess
from pathlib import Path

CASES = [('disp(0.062511);', '    0.0625\n\n'),
 ('disp([0.062511 -0.003371]);', '    0.0625   -0.0034\n\n'),
 ('probe=[1.25 0; -2.5 40]', '\nprobe =\n\n    1.2500         0\n   -2.5000   40.0000\n\n'),
 ('probe=[0.25; -0.5]; probe', '\nprobe =\n\n    0.2500\n   -0.5000\n\n'),
 ('([1e-12 1e12; -2 0])',
  '\nans =\n\n   1.0e+12 *\n\n    0.0000    1.0000\n   -0.0000         0\n\n'),
 ('disp([-1 12 -300]);', '    -1    12  -300\n\n'),
 ('disp([1e6 -Inf 0.375]);', '   1.0e+06 *\n\n    1.0000      -Inf    0.0000\n\n'),
 ('disp(NaN);', '   NaN\n\n'),
 ('disp([]);', ''),
 ('probe=[]', '\nprobe =\n\n     []\n\n'),
 ('probe=zeros(0,3); probe',
  '\n'
  'probe =\n'
  '\n'
  '  0×3 empty double matrix\n'
  '\n'),
 ('disp([0 1e-5]);', '   1.0e-05 *\n\n         0    1.0000\n\n'),
 ('disp(-1e-12);', '  -1.0000e-12\n\n'),
 ('disp([1 1e6]);', '           1     1000000\n\n'),
 ('disp([realmin -realmin]);', '  1.0e-307 *\n\n    0.2225   -0.2225\n\n'),
 ('disp([realmax -realmax]);', '  1.0e+308 *\n\n    1.7977   -1.7977\n\n'),
 ('disp(5e-324);', '  4.9407e-324\n\n'),
 ('probe=[1.25 Inf 0]', '\nprobe =\n\n    1.2500       Inf         0\n\n'),
 ('disp([1+2i -3i]);', '   1.0000 + 2.0000i   0.0000 - 3.0000i\n\n'),
 ('format long; disp([1+2i -3i]);',
  '  Column 1\n'
  '\n'
  '  1.000000000000000 + 2.000000000000000i\n'
  '\n'
  '  Column 2\n'
  '\n'
  '  0.000000000000000 - 3.000000000000000i\n'
  '\n'),
 ('disp(1:24);',
  '  Columns 1 through 13\n'
  '\n'
  '     1     2     3     4     5     6     7     8     9    10    11    12    13\n'
  '\n'
  '  Columns 14 through 24\n'
  '\n'
  '    14    15    16    17    18    19    20    21    22    23    24\n'
  '\n'),
 ('format long; disp(0.062511);', '   0.062511000000000\n\n'),
 ('format long; disp([0.25; -0.5]);', '   0.250000000000000\n  -0.500000000000000\n\n'),
 ('format long; probe=[0 1e-5]',
  '\nprobe =\n\n   1.0e-05 *\n\n                   0   1.000000000000000\n\n'),
 ('format long; format short; disp(0.062511);', '    0.0625\n\n'),
 ("format('long'); format; disp(0.062511);", '    0.0625\n\n'),
 ('disp(num2str([-2 10 -300]));', '-2   10 -300\n'),
 ('disp(999.99994);', '  999.9999\n\n'),
 ('disp(999.99995);', '   1.0000e+03\n\n'),
 ('disp(0.001000000001);', '    0.0010\n\n'),
 ('format long; disp(99.99999);', '  99.999989999999997\n\n'),
 ('format long; disp(999999999);', '   999999999\n\n'),
 ('format long; disp([-1e-320 1e-321]);',
  '  1.0e-320 *\n\n  -1.000000000000000   0.099802371541502\n\n'),
 ('disp([1+22i -300+1i 123+0i]);',
  '   1.0e+02 *\n\n   0.0100 + 0.2200i  -3.0000 + 0.0100i   1.2300 + 0.0000i\n\n'),
 ('disp(1e20+2i);', '   1.0000e+20 + 2.0000e+00i\n\n'),
 ('format long; disp(1e200-1e-200i);', '     1.000000000000000e+200 -1.000000000000000e-200i\n\n'),
 ('disp([1+2i NaN]);', '   1.0000 + 2.0000i      NaN + 0.0000i\n\n'),
 ('q=zeros(1,0)',
  '\n'
  'q =\n'
  '\n'
  '  1×0 empty double row vector\n'
  '\n'),
 ('q=zeros(0,1)',
  '\n'
  'q =\n'
  '\n'
  '  0×1 empty double column vector\n'
  '\n'),
 ('disp([0 9999.9999]);', '   1.0e+03 *\n\n         0   10.0000\n\n'),
 ('disp([0 9999.99994]);', '   1.0e+03 *\n\n         0   10.0000\n\n'),
 ('disp([0 9999.99995]);', '   1.0e+04 *\n\n         0    1.0000\n\n'),
 ('format long; disp([0 999.99994]);',
  '   1.0e+02 *\n\n                   0   9.999999400000000\n\n'),
 ('format long; disp([0 999.99995]);',
  '   1.0e+03 *\n\n                   0   0.999999950000000\n\n'),
 ('format long; disp([0 9999.9999]);',
  '   1.0e+03 *\n\n                   0   9.999999900000001\n\n'),
 ('format long; disp([0 9999.99994]);',
  '   1.0e+03 *\n\n                   0   9.999999940000000\n\n'),
 ('format long; disp([0 9999.99995]);',
  '   1.0e+04 *\n\n                   0   0.999999995000000\n\n'),
 ('disp(2+12i);', '   2.0000 +12.0000i\n\n'),
 ('disp([1+2i 100+2i]);', '   1.0e+02 *\n\n   0.0100 + 0.0200i   1.0000 + 0.0200i\n\n'),
 ('format long; disp([1+2i 2+100i]);',
  '   1.0e+02 *\n'
  '\n'
  '  Column 1\n'
  '\n'
  '  0.010000000000000 + 0.020000000000000i\n'
  '\n'
  '  Column 2\n'
  '\n'
  '  0.020000000000000 + 1.000000000000000i\n'
  '\n'),
 ('format long; disp(complex(1,Inf));', '  1.000000000000000 +               Infi\n\n'),
 ('disp([1 2 3 4 5]+2i);',
  '  Columns 1 through 4\n'
  '\n'
  '   1.0000 + 2.0000i   2.0000 + 2.0000i   3.0000 + 2.0000i   4.0000 + 2.0000i\n'
  '\n'
  '  Column 5\n'
  '\n'
  '   5.0000 + 2.0000i\n'
  '\n')]


CASES.extend([
    ("X=[1/3 -1/7]; display(X);", "\nX =\n\n    0.3333   -0.1429\n\n"),
    ("format long; display(1/3);", "   0.333333333333333\n\n"),
    ("X=[]; display(X,'alt');", "\nalt =\n\n     []\n\n"),
    ("display([]);", "     []\n\n"),
    ("disp([]);", ""),
])


def main():
    cli = Path(__file__).resolve().with_name("fxsim-matlab")
    for code, expected in CASES:
        result = subprocess.run([cli, "-batch", code], capture_output=True, timeout=10)
        if result.returncode or result.stderr or result.stdout != expected.encode():
            raise AssertionError((code, expected.encode(), result.stdout, result.stderr))
    print(f"{len(CASES)} double display checks passed")


if __name__ == "__main__":
    main()

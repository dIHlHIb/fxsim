"""Render two-dimensional double arrays in the batch command window."""
import math
import struct
from ._marray import integer_power


def _field(x, precision, integer, scientific, scale, *, complex_part=False):
    if not math.isfinite(x):
        return "NaN" if math.isnan(x) else "-Inf" if x < 0 else "Inf"
    if x == 0:
        if not complex_part:
            return "0"
        x = 0.0
    if integer:
        return str(int(x))
    if scientific:
        return f"{x:.{precision}e}"
    return f"{x / scale:.{precision}f}"


def double_text(value, style, name=None):
    heading = "" if not name else f"\n{name} =\n\n"
    if not value.data:
        if name is None:
            return ""
        if value.rows == value.cols == 0:
            return heading + "     []\n\n"
        link = "double"   # MATLAB -batch prints the class name without the help hyperlink
        shape = "row vector" if value.rows == 1 else "column vector" if value.cols == 1 else "matrix"
        return f"{heading}  {value.rows}×{value.cols} empty {link} {shape}\n\n"

    is_complex = any(isinstance(x, complex) for x in value.data)
    maximum = 0
    integers = not is_complex
    for x in value.data:
        for component in ((x.real, x.imag) if isinstance(x, complex) else (x,)):
            if math.isfinite(component):
                maximum = max(maximum, abs(component))
                if integers and not float(component).is_integer():
                    integers = False
    long = style == "long"
    precision = 15 if long else 4
    if integers:
        scaled = maximum >= 1e9
    else:
        fixed_limit = 100 if long or is_complex else 1000
        scaled = 0 < maximum <= 0.001 or round(maximum, precision) >= fixed_limit
    scientific = scaled and len(value.data) == 1
    scale = 1
    if scaled and not scientific:
        if maximum >= 1:
            # Both display styles advance the shared scale half a fourth
            # decimal place below the next power of ten.
            half_step = 0.00005
            exponent = int(math.log10(maximum + half_step))
            if maximum < 10 ** exponent - half_step:
                exponent -= 1  # log10 itself can round up at large powers.
        else:
            magnitude = math.log10(maximum)
            exponent = int(struct.unpack("f", struct.pack("f", magnitude))[0])
        scale = integer_power(10.0, exponent)   # correctly rounded, not the host pow
        heading += f"{scale:10.1e} *\n\n"

    if integers and not scaled:
        width = 6 if maximum < 1000 else 12
    elif scientific:
        width = 26 if long else 13
    elif is_complex:
        width = 40 if long else 19
    else:
        width = 20 if long else 10

    def field(x):
        if not is_complex:
            return _field(x, precision, integers and not scaled, scientific, scale).rjust(width)
        real = _field(x.real, precision, False, scientific, scale, complex_part=True)
        imag = _field(abs(x.imag), precision, False, scientific, scale, complex_part=True)
        if scientific:
            real_width, imag_width = (27, 22) if long else (13, 11)
        else:
            real_width, imag_width = (19, 18) if long else (9, 7)
        sign = "-" if x.imag < 0 else "+"
        return f"{real:>{real_width}} {sign}{imag:>{imag_width}}i"

    page_cols = max(1, 79 // width)
    pages = []
    for start in range(0, value.cols, page_cols):
        end = min(start + page_cols, value.cols)
        lines = []
        if value.cols > page_cols:
            label = f"  Column {start+1}"
            if end > start+1:
                label = f"  Columns {start+1} through {end}"
            lines.extend([label, ""])
        for row in range(value.rows):
            lines.append("".join(field(value.at(row, col)) for col in range(start,end)))
        pages.append("\n".join(lines))
    return heading + "\n\n".join(pages) + "\n\n"

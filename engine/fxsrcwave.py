"""Sample values of Simulink source blocks, bit for bit (binary64), at the times k * T of a fixed-step run.

Every rule was fitted to, and then checked on fresh parameters against, outputs of running models (the recordings):
the angle-addition recurrence of a discrete Sine Wave, the counters of the sample-based blocks, the Lehmer generator
(S. K. Park and K. W. Miller, CACM 31(10), 1988) with the polar method (G. Marsaglia and T. A. Bray, SIAM Review 6, 1964)
of the random sources. sin and cos are fdlibm's (netlib): Simulink's results equal them and not the host libm's.

fsin, fcos and their helpers below are a Python rendering of fdlibm 5.3 k_sin.c, k_cos.c, e_rem_pio2.c, k_rem_pio2.c:
  Copyright (C) 1993 by Sun Microsystems, Inc. All rights reserved.
  Developed at SunSoft, a Sun Microsystems, Inc. business. Permission to use, copy, modify, and distribute this
  software is freely granted, provided that this notice is preserved."""
import math
import struct
from fractions import Fraction

PI2 = 2.0 * math.pi


def _hi(x):
    return struct.unpack(">I", struct.pack(">d", x)[:4])[0] & 0x7fffffff


def _ksin(x, y, tail):
    if _hi(x) < 0x3e400000:
        return x
    z = x * x
    v = z * x
    r = 8.33333333332248946124e-03 + z * (-1.98412698298579493134e-04 + z * (2.75573137070700676789e-06 + z * (
        -2.50507602534068634195e-08 + z * 1.58969099521155010221e-10)))
    s1 = -1.66666666666666324348e-01
    return x - ((z * (0.5 * y - v * r) - y) - v * s1) if tail else x + v * (s1 + z * r)


def _kcos(x, y):
    ix = _hi(x)
    if ix < 0x3e400000:
        return 1.0
    z = x * x
    r = z * (4.16666666666666019037e-02 + z * (-1.38888888888741095749e-03 + z * (2.48015872894767294178e-05 + z * (
        -2.75573143513906633035e-07 + z * (2.08757232129817482790e-09 + z * -1.13596475577881948265e-11)))))
    if ix < 0x3fd33333:
        return 1.0 - (0.5 * z - (z * r - x * y))
    q = 0.28125 if ix >= 0x3fe90000 else struct.unpack(">d", struct.pack(">II", ix - 0x00200000, 0))[0]
    # (fdlibm 5.3 has > at this edge; Simulink's words have >=: all 753 recorded angles there, Windows x86-64, and the one of Apple silicon)
    hz = 0.5 * z - q
    return (1.0 - q) - (hz - (z * r - x * y))


def _pi(bits):
    one = 1 << (bits + 20)

    def atan_inv(n):
        s = t = one // n
        k, sign = 3, -1
        while t:
            t //= n * n
            s += sign * (t // k)
            sign, k = -sign, k + 2
        return s
    return Fraction(4 * (4 * atan_inv(5) - atan_inv(239)), one)


HALF_PI = _pi(1300) / 2
_P1, _P1T = 1.57079632673412561417e+00, 6.07710050650619224932e-11
_P2, _P2T = 6.07710050630396597660e-11, 2.02226624879595063154e-21
_P3, _P3T = 2.02226624871116645580e-21, 8.47842766036889956997e-32
_NPIO2 = [_hi(float(n * HALF_PI)) for n in range(33)]


# 2/pi and pi/2 cut into 24-bit pieces, most significant first
_TWO_OVER_PI = [math.floor(2 ** (24 * (k + 1)) / HALF_PI) & 0xffffff for k in range(50)]
_PIO2 = [float(math.floor(HALF_PI * 2 ** (23 + 24 * k)) % (1 << 24)) * 2.0 ** -(23 + 24 * k) for k in range(8)]


def _reduce_large(a):
    """k_rem_pio2.c at 53 bits, for a positive finite argument beyond 2^19 * pi/2"""
    two24, twon24 = 2.0 ** 24, 2.0 ** -24
    e0 = (_hi(a) >> 20) - 1046
    z = math.ldexp(a, -e0)
    x = []
    for _ in range(2):
        x.append(float(int(z)))
        z = (z - x[-1]) * two24
    x.append(z)
    while x[-1] == 0.0:
        x.pop()
    jk = 4
    jx = len(x) - 1
    jv = max((e0 - 3) // 24, 0)
    q0 = e0 - 24 * (jv + 1)

    def term(i):   # q[i], summed from the first piece of x on
        fw = 0.0
        for j in range(jx + 1):
            k = jv + i - j
            fw += x[j] * (float(_TWO_OVER_PI[k]) if k >= 0 else 0.0)
        return fw
    q = [term(i) for i in range(jk + 1)]
    jz = jk
    while True:
        iq = []
        z = q[jz]
        for j in range(jz, 0, -1):
            fw = float(int(twon24 * z))
            iq.append(int(z - two24 * fw))
            z = q[j - 1] + fw
        z = math.ldexp(z, q0)
        z -= 8.0 * math.floor(z * 0.125)
        n = int(z)
        z -= float(n)
        ih = 0
        if q0 > 0:
            i = iq[jz - 1] >> (24 - q0)
            n += i
            iq[jz - 1] -= i << (24 - q0)
            ih = iq[jz - 1] >> (23 - q0)
        elif q0 == 0:
            ih = iq[jz - 1] >> 23
        elif z >= 0.5:
            ih = 2
        if ih > 0:
            n += 1
            carry = False
            for i in range(jz):
                j = iq[i]
                if carry:
                    iq[i] = 0xffffff - j
                elif j:
                    carry = True
                    iq[i] = 0x1000000 - j
            if q0 in (1, 2):
                iq[jz - 1] &= 0x7fffff if q0 == 1 else 0x3fffff
            if ih == 2:
                z = 1.0 - z
                if carry:
                    z -= math.ldexp(1.0, q0)
        if z == 0.0 and not any(iq[jk:jz]):
            k = 1
            while iq[jk - k] == 0:
                k += 1
            q += [term(i) for i in range(jz + 1, jz + k + 1)]
            jz += k
            continue
        break
    if z == 0.0:
        jz -= 1
        q0 -= 24
        while iq[jz] == 0:
            jz -= 1
            q0 -= 24
    else:
        z = math.ldexp(z, -q0)
        if z >= two24:
            fw = float(int(twon24 * z))
            iq.append(int(z - two24 * fw))
            jz += 1
            q0 += 24
            iq.append(int(fw))
        else:
            iq.append(int(z))
    p = [math.ldexp(float(iq[i]), q0 - 24 * (jz - i)) for i in range(jz + 1)]
    fq = []
    for i in range(jz, -1, -1):
        fw = 0.0
        for k in range(min(jk, jz - i) + 1):
            fw += _PIO2[k] * p[i + k]
        fq.append(fw)
    fw = 0.0
    for v in reversed(fq):
        fw += v
    y0 = fw
    fw = fq[0] - fw
    for v in fq[1:]:
        fw += v
    return (n & 7, -y0, -fw) if ih else (n & 7, y0, fw)


def _reduce(x):
    """(n, y0, y1): x = n * pi/2 + y0 + y1 with |y0| <= about pi/4 (e_rem_pio2.c)"""
    ix = _hi(x)
    if ix <= 0x3fe921fb:
        return 0, x, 0.0
    a = abs(x)
    if ix > 0x413921fb:
        n, y0, y1 = _reduce_large(a)
    elif ix < 0x4002d97c:
        n = 1
        z = a - _P1
        t = _P1T
        if ix == 0x3ff921fb:
            z -= _P2
            t = _P2T
        y0 = z - t
        y1 = (z - y0) - t
    else:
        n = int(a * 6.36619772367581382433e-01 + 0.5)
        fn = float(n)
        r = a - fn * _P1
        w = fn * _P1T
        y0 = r - w
        if not (n < 32 and ix != _NPIO2[n]):
            j = ix >> 20
            if j - (_hi(y0) >> 20) > 16:
                t = r
                w = fn * _P2
                r = t - w
                w = fn * _P2T - ((t - r) - w)
                y0 = r - w
                if j - (_hi(y0) >> 20) > 49:
                    t = r
                    w = fn * _P3
                    r = t - w
                    w = fn * _P3T - ((t - r) - w)
                    y0 = r - w
        y1 = (r - y0) - w
    return (-n, -y0, -y1) if x < 0 else (n, y0, y1)


def fsin(x):
    n, a, b = _reduce(x)
    n &= 3
    if n == 0:
        return _ksin(a, b, _hi(x) > 0x3fe921fb)
    return _kcos(a, b) if n == 1 else -_ksin(a, b, True) if n == 2 else -_kcos(a, b)


def fcos(x):
    n, a, b = _reduce(x)
    n &= 3
    return _kcos(a, b) if n == 0 else -_ksin(a, b, True) if n == 1 else -_kcos(a, b) if n == 2 else _ksin(a, b, True)


def step(times, at, before, after):
    return [after if t >= at else before for t in times]


def sine_discrete(n, T, amp, bias, freq, phase, first=0.0):
    """A discrete time-based Sine Wave: sin and cos of the time without the phase advance by the angle-addition formulas;
    each output turns them by phase - freq * T and by freq * T again. first: the time of the first hit."""
    d = freq * T
    hs, hc = fsin(d), fcos(d)
    ps, pc = fsin(phase - d), fcos(phase - d)
    s, c = (fsin(freq * first), fcos(freq * first)) if first else (0.0, 1.0)
    out = []
    for _ in range(n):
        out.append(((s * pc + c * ps) * hc + (c * pc - s * ps) * hs) * amp + bias)
        s, c = s * hc + c * hs, c * hc - s * hs
    return out


def sine_continuous(times, amp, bias, freq, phase):
    return [amp * fsin(freq * t + phase) + bias for t in times]


def sine_samples(n, amp, bias, samples, offset, shift=0.0):
    """shift: a sample time offset as a part of the period"""
    cycle = [amp * fsin(PI2 * (offset + k + shift) / samples) + bias for k in range(min(n, samples))]
    return [cycle[k % samples] for k in range(n)]


def pulse(n, amp, period, width, delay):
    """period, width and delay counted in steps"""
    return [amp if (delay <= 0 or k >= delay) and (k - delay) % period < width else 0.0 for k in range(n)]


def ramp(times, slope, start, initial):
    return [(t - start) * slope + initial if t >= start else initial for t in times]


def generator(times, form, amp, freq, hertz):
    if form == "sine":
        w = freq * PI2 if hertz else freq
        return [amp * fsin(w * t) for t in times]
    f = freq if hertz else freq / PI2
    out = []
    for t in times:
        r = t * f
        r -= math.floor(r)
        out.append((-amp if r < 0.5 else amp) if form == "square" else amp * (1.0 - 2.0 * r))
    return out


def chirp(times, f1, target, f2):
    a, b = PI2 * f1, math.pi * (f2 - f1) / target
    return [fsin((a + b * t) * t) for t in times]


def modulo(t, p):
    """t modulo p > 0 for t >= 0: 0 where the quotient is within rounding of a whole number, unless p is whole"""
    if p != math.floor(p):   # (native records everyday/a_rp*: 4400 samples)
        q = t / p
        if abs(q - math.floor(q + 0.5)) <= 2.220446049250313e-16 * q:
            return 0.0
    return math.fmod(t, p)


def repeating(times, stamps, values):
    """A Repeating Sequence: straight lines through the points, the time taken modulo the length of the table"""
    x = [v - stamps[0] for v in stamps]
    period, out = x[-1], []
    for t in times:
        r, i = modulo(t, period), 0
        while i < len(x) - 2 and r >= x[i + 1]:
            i += 1
        out.append(values[i] + (values[i + 1] - values[i]) * ((r - x[i]) / (x[i + 1] - x[i])))
    return out


def table_sequence(n, T, stamps, values, method):
    """A Repeating Sequence Interpolated: a counter over the whole steps up to the last time, times the sample time, looked
    up in the table; beyond its ends the end values"""
    count = math.floor(stamps[-1] / T) + 1
    cycle = []
    for k in range(min(n, count)):
        t, i = k * T, 0
        if t <= stamps[0] or t >= stamps[-1]:
            cycle.append(values[0] if t <= stamps[0] else values[-1])
            continue
        while i < len(stamps) - 2 and t >= stamps[i + 1]:
            i += 1
        a, b, u, v = stamps[i], stamps[i + 1], values[i], values[i + 1]
        if method == "nearest":
            cycle.append(v if b - t <= t - a else u)
        elif method == "below":
            cycle.append(u)
        elif method == "above":
            cycle.append(u if t == a else v)
        else:
            cycle.append(u + (v - u) * ((t - a) / (b - a)))
    return [cycle[k % count] for k in range(n)]


def workspace(times, stamps, values, interpolate, after, zero=0.0):
    """From Workspace samples. stamps None: one sample per hit. after: what follows the last stamp -- "extrapolate",
    "zero", "hold" or "cycle". Between stamps the value is c * v0 + (1 - c) * v1 with c = (t1 - t) / (t1 - t0); of equal
    stamps the last one counts; without interpolation the output is 0 before the first stamp."""
    n = len(values)
    if stamps is None:
        return [values[k] if k < n else values[k % n] if after == "cycle" else values[-1] if after == "hold" else zero
                for k in range(len(times))]
    out, i = [], -1
    for t in times:
        while i + 1 < n and stamps[i + 1] <= t:
            i += 1
        if interpolate and n == 1:   # one row holds its value at all times, "Setting to zero" too
            out.append(values[0])
        elif t > stamps[-1] and after != "extrapolate":
            out.append(values[-1] if after == "hold" else zero)
        elif not interpolate:
            out.append(zero if i < 0 else values[i])
        else:
            j = min(max(i, 0), n - 2)
            a, b, v0, v1 = stamps[j], stamps[j + 1], values[j], values[j + 1]
            if t == b:
                out.append(v1)
            elif t == a:
                out.append(v0)
            elif a == b:   # (before the first of two equal stamps: the first value)
                out.append(v0 if t < a else v1)
            else:
                c = (b - t) / (b - a)
                out.append(c * v0 + (1 - c) * v1)
    return out


# ---- random sources
_M, _A = 2147483647, 16807
_U = 1.0 / _M
DEFAULT_STATE = 1144108930


def seed_state(seed):
    """The generator's first state from the dialog's Seed, as read off the first outputs of 41 seeds (the recordings)."""
    x = math.floor(seed)
    if x <= 0:
        return DEFAULT_STATE
    x = min(x, 4294967295)
    s = ((x & 0x7fff) << 16) + (x & 0x8000) + (x >> 16)
    return DEFAULT_STATE if s < 1 else min(s, _M - 1)


def uniform(n, seed, lo, hi):
    s, w, out = seed_state(seed), hi - lo, []
    for _ in range(n):
        s = s * _A % _M
        out.append(w * (s * _U) + lo)
    return out


def normal(n, seed, mean, variance, nudge=0):
    """nudge: every logarithm moved by so many units in the last place (see fxsources: hosts whose log may differ)"""
    s, d, out = seed_state(seed), math.sqrt(variance), []
    for _ in range(n):
        while True:
            s = s * _A % _M
            a = 2.0 * (s * _U) - 1.0
            s = s * _A % _M
            b = 2.0 * (s * _U) - 1.0
            r = a * a + b * b
            if r <= 1.0:
                break
        g = math.log(r)
        if nudge:
            m, e = math.frexp(g)
            g += nudge * math.ldexp(1.0, e - 53)
        out.append(math.sqrt(-2.0 * g / r) * a * d + mean)
    return out

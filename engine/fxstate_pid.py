"""Recorded discrete, single-input parallel and ideal PID arithmetic."""

METHODS = ("Forward Euler", "Backward Euler", "Trapezoidal")


def controller(ctx, width):
    ctx.vary("Controller Form IntegratorMethod FilterMethod P I D N UseFilter "
             "InitialConditionForIntegrator InitialConditionForFilter")
    for key in ("InitialConditionForIntegrator", "InitialConditionForFilter"):
        ctx.check(ctx.number(key,wide=True)==0, key, "Use zero initial branch states")
    family = ctx.choice("Controller", ("P", "PI", "PD", "PID"))
    ideal = ctx.choice("Form", ("Parallel", "Ideal")) == "Ideal"
    use_i, use_d = "I" in family, "D" in family
    im = ctx.choice("IntegratorMethod", METHODS)
    fm = ctx.choice("FilterMethod", METHODS)
    filtered = ctx.choice("UseFilter", ("on", "off")) == "on"
    p, i, d, f = (ctx.number(key) for key in ("P", "I", "D", "N"))
    r, step = ctx.round, ctx.step
    ti = r(step/2 if im == "Trapezoidal" else step)
    frequency = r(1.0/step)
    if use_d and filtered:
        ctx.check(f > 0, "N", "Use a finite positive filter coefficient")
        tf = r(step/2 if fm == "Trapezoidal" else step)
        q = r(tf*f)
        v = r(1.0/r(1.0 + q))
        pole = r(r(1.0 - q)*v) if fm == "Trapezoidal" else v

    def run(a, data, hits):
        # All state belongs to this lane. The inner ideal sum has unit P.
        integral = previous = 0.0
        for x in data["x"]:
            total = x if ideal else a.mul(p, x)
            if use_i:
                inc = a.mul(ti, a.mul(i, x))
                out = integral if im == "Forward Euler" else a.add(integral, inc)
                integral = out if im == "Backward Euler" else a.add(out, inc)
                total = a.add(total, out)
            if use_d:
                u = a.mul(d, x)
                if not filtered:
                    # Difference the already-scaled samples.
                    z = a.mul(u, frequency)
                    derivative = a.add(z, previous, True)
                    previous = z
                elif fm == "Forward Euler":
                    derivative = a.mul(f, a.add(u, previous, True))
                    previous = a.add(previous, a.mul(tf, derivative))
                else:
                    z = a.add(u, a.mul(pole, previous))
                    derivative = a.mul(f, a.mul(v, a.add(z, previous, True)))
                    previous = z
                total = a.add(total, derivative)
            yield a.mul(p, total) if ideal else total
    return run

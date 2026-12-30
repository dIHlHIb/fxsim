"""One stored-word program for the Python interpreter and the graph core.

Each lane has distinct delay slots. A feedback edge reads the old value for
the entire hit. Delay writes are simultaneous, including adjacent delays.
"""
import os

import fxgraph_lib as G
from fxstate_defaults import I, IT, II


class Plan:
    def __init__(self):
        self.slots = []
        self.names = self.slots
        self.otype = {}
        self.slot_types = self.otype
        self.acc_types, self.fir_types = {}, {}
        self.inports, self.inputs = [], {}
        self.vm, self.vm_dly, self.vm_ok = {}, {}, True
        self.order = self.slots
        self.ops = []
        self.c_fallback = False

    def slot(self, grid):
        k = len(self.slots)
        self.slots.append(k)
        self.otype[k] = grid
        return k

    def source(self, grid, words):
        k = self.slot(grid)
        self.inports.append(k)
        self.inputs[k] = words
        return k

    def delay(self, old, new):
        assert self.otype[old] == self.otype[new]
        self.vm_dly[old] = [(old, new, 0)]

    def token(self, ar, frac, grid, bits):
        fm = {'rm': 'Floor' if ar.mode == 'Simplest' else ar.mode,
              'om': 'Saturate' if ar.sat else 'Wrap'}
        text, ok, _ = G._ctok(frac, grid, fm, bits)
        self.vm_ok &= ok
        return text

    def scale(self, ar, x, grid, coeff=1, coef_grid=None):
        if coef_grid is None and self.otype[x] == grid:
            return x
        _, bits, frac = self.otype[x]
        if coef_grid is not None:
            # Full product and any left alignment must fit before the cast.
            bits += coef_grid[1]
            frac += coef_grid[2]
        y = self.slot(grid)
        ct = self.token(ar, frac, grid, bits)
        self.vm[y] = ('CAST', [y,x], ct) if coef_grid is None else ('GAIN', [y,x], f'{coeff} {ct}')
        self.ops.append((y, lambda v: ar.convert(v[x]*coeff, frac, grid, 'product')))
        return y

    def add(self, ar, x, z, grid, sign=1):
        a, b = self.scale(ar,x,grid), self.scale(ar,z,grid)
        y = self.slot(grid)
        # An extra bit suffices for a binary sum or a single subtraction.
        ct = self.token(ar, grid[2], grid, grid[1]+1)
        self.vm[y] = ('SUM', [y], (2, 0, ct, ct, [(a,ct,1), (b,ct,sign)]))
        self.acc_types[y] = grid
        self.ops.append((y, lambda v: ar.bound(v[a]+sign*v[b], grid, 'addition')))
        return y

    def clip(self, ar, x, grid, low, high):
        a = self.scale(ar,x,grid)
        y = self.slot(grid)
        self.vm[y] = ('SAT', [y,a], f'{low} {high}')
        self.ops.append((y, lambda v: min(high, max(low, v[a]))))
        return y

    def run(self, inputs, nsteps, record):
        values = [0]*len(self.slots)
        logs = {k: [] for k in record}
        updates = [pairs[0][:2] for pairs in self.vm_dly.values()]
        for i in range(nsteps):
            for k, row in inputs.items():
                values[k] = row[i]
            for k, fn in self.ops:
                values[k] = fn(values)
            for k, row in logs.items():
                row.append(values[k])
            staged = [values[src] for _, src in updates]
            for (k,_), word in zip(updates, staged):
                values[k] = word
        return logs

    def execute(self, engine, nsteps, record):
        self.c_only = engine == 'c'
        if engine != 'python' and self.vm_ok and os.access(G.CORE, os.X_OK):
            logs, _ = G.run_fast(self, self.inputs, nsteps, record)
            if not self.c_fallback:
                return 'c', logs
        elif not self.c_only:
            return 'python', self.run(self.inputs, nsteps, record)
        if self.c_only:
            raise G.GraphError('UNSUPPORTED_WIDTH','engine',
                               'This complete plan cannot run on the installed core. Use engine python.')
        return 'python', logs


def section(p, ar, form, u, d, mult, dst, b, a, x):
    """Emit a second-order section with its two banks or shared state."""
    def product(branch, k, value):
        z = p.scale(ar, value, branch.prod, k, branch.coef)
        return p.scale(ar, z, branch.acc)

    def dot(values):
        terms = [product(u,k,value) for k,value in zip(b,values,strict=True)]
        return p.add(ar, p.add(ar,terms[0],terms[1],u.acc), terms[2], u.acc)

    def pair(grid):
        return p.slot(grid), p.slot(grid)

    def shift(bank, value):
        p.delay(bank[0], value)
        p.delay(bank[1], bank[0])

    def subtract(seed, bank):
        for k, old in zip(a,bank,strict=True):
            seed = p.add(ar, seed, product(d,k,old), d.acc, -1)
        return seed

    if form == I:
        data, past = pair(p.otype[x]), pair(dst)
        y = p.scale(ar, subtract(dot([x,*data]),past), dst)
        shift(data,x)
        shift(past,y)
        return y
    if form == II:
        state = pair(d.mem)
        w = p.scale(ar, subtract(x,state), d.mem)
        shift(state,w)
        return p.scale(ar, dot([w,*state]), dst)
    if form == IT:
        zeros, poles = pair(u.mem), pair(d.mem)
        # Positive pole bank. Fitting a unary minus separately loses the rail.
        v = p.scale(ar, p.add(ar,x,poles[0],d.acc,-1), mult)
        y = p.add(ar,product(u,b[0],v),zeros[0],u.acc)
        for bank,branch,coeff in ((zeros,u,b[1:]), (poles,d,a)):
            head = p.add(ar,product(branch,coeff[0],v),bank[1],branch.acc)
            p.delay(bank[0],p.scale(ar,head,branch.mem))
            p.delay(bank[1],p.scale(ar,product(branch,coeff[1],v),branch.mem))
        return p.scale(ar,y,dst)
    state = pair(u.mem)
    y = p.scale(ar,p.add(ar,product(u,b[0],x),state[0],u.acc),dst)
    for j,old in enumerate(state):
        feed = product(u,b[j+1],x)
        if j == 0:
            feed = p.add(ar,feed,state[1],u.acc)
        z = p.add(ar,feed,product(d,a[j],y),d.acc,-1)
        p.delay(old,p.scale(ar,z,u.mem))
    return y

"""Copy a request for a speculative route, preserving aliases and isolating edits."""
from copy import deepcopy

_ATOMIC = {int, float, str, bool, type(None)}


def request(q):
    # Each list still has its own copy. Python's deepcopy would return these
    # exact scalar objects unchanged, after visiting each in Python.
    memo = {}
    data = q.get("inputs") if type(q) is dict else None
    if type(data) is dict:
        for port in data.values():
            if type(port) is dict:
                for key in ("ints", "vals", "hex"):
                    xs = port.get(key)
                    if type(xs) is list and len(xs) >= 32 and set(map(type, xs)) <= _ATOMIC:
                        memo[id(xs)] = xs.copy()
    return deepcopy(q, memo)

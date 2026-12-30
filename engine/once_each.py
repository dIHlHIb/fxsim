"""What a text or the settings of one block alone decide is worked out once in a process and kept: in a call of many designs the same blocks come again and again.
Only for functions that read nothing but their arguments, and only what they give; an error is raised anew each time, with the place it is found at.
A key is the writing of the value (repr), so 1, 1.0, True and '1' are four keys."""
import functools

MOST = 20000   # entries of one memory; then it starts anew
LONG = 2000    # letters of a key: a long table is not kept


def by_text(f):
    """f(text, *more) of texts, numbers and tuples of them, giving a text, a number, a tuple or None"""
    kept = {}

    @functools.wraps(f)
    def g(*args):
        key = repr(args)
        if len(key) > LONG:
            return f(*args)
        try:
            return kept[key]
        except KeyError:
            pass
        out = f(*args)
        if out is None or isinstance(out, (str, int, float, tuple)):
            if len(kept) >= MOST:
                kept.clear()
            kept[key] = out
        return out
    return g


class Kept(dict):
    """what a function of one block gave"""
    def put(self, k, v):
        if len(k) <= LONG:
            if len(self) >= MOST:
                self.clear()
            self[k] = v


class Fine:
    """the settings of blocks that a check has passed"""
    def __init__(self):
        self.kept = set()

    def key(self, *what):
        k = repr(what)
        return k if len(k) <= LONG else None

    def __contains__(self, k):
        return k in self.kept

    def add(self, k):
        if k is not None:
            if len(self.kept) >= MOST:
                self.kept.clear()
            self.kept.add(k)

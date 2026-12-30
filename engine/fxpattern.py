"""Regular expressions of a module, compiled at their first use. One request is one process and uses few of the patterns that its modules define. A Late stands
where the compiled pattern stood: the first use of an attribute compiles it, and what was asked for then stays on the instance."""
import re


class Late:
    def __init__(self, text, flags=0):
        self._source = text, flags

    def __getattr__(self, name):   # (asked only for a name that is not on the instance yet)
        if name.startswith("__") or name == "_source":
            raise AttributeError(name)
        value = re.compile(*self._source) if name == "_compiled" else getattr(self._compiled, name)
        setattr(self, name, value)
        return value

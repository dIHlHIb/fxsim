"""Access the same S16 entry points from scalar projections and script checks."""
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path
import sys

_here = Path(__file__).with_name("fxgraph")
_graph = sys.modules.get("__main__")
if not hasattr(_graph, "established") or not getattr(_graph, "__file__", None) or Path(_graph.__file__).resolve() != _here.resolve():
    # (only where another program asks: inside fxgraph itself the running program is the module, and is not read a second time)
    _loader = SourceFileLoader("fxgraph_cli", str(_here))
    _graph = module_from_spec(spec_from_loader(_loader.name, _loader))
    _loader.exec_module(_graph)
_inputs = _graph._inputs
MAX_WORK = _graph.MAX_WORK
handle = _graph.handle
established = _graph.established
float_options = _graph._float_options
aside = _graph._aside


def plain_segment(q):
    import fxrequest
    import meeting
    q, _ = fxrequest.model_settings(q)
    result = handle(q)
    meeting.check(q, result)
    return result

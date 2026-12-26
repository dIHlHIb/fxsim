""
import hashlib
import json
import os
import sys


def reject_arguments(tool, errlog=None):
    ""
    if len(sys.argv) <= 1:
        return None
    rec = {"status": "error", "code": "BAD_PARAM", "where": "argv",
           "message": "%s reads its request from standard input only (got the argument %r); use: engine/%s < request.json"
                      % (tool, sys.argv[1][:200], tool),
           "input_sha256": hashlib.sha256(b"").hexdigest(),

           "refusal_kind": "request", "next_step": "give the request on standard input, no command-line arguments"}
    if errlog:
        try:
            os.makedirs(os.path.dirname(errlog), exist_ok=True)
            with open(errlog, "a") as f:
                f.write(json.dumps(rec) + "\n")
        except OSError:
            pass
    sys.stdout.write(json.dumps(rec) + "\n")
    sys.stdout.flush()
    return 2

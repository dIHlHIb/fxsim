#!/bin/sh
# Build the C cores (the system's clang or gcc, chosen by cc.sh; no third-party code). -ffp-contract=off: no fused multiply-add, so the
# double reference rounds step by step as the Python one does (arm64 clang fused the lookup a*b+c)
cd "$(dirname "$0")" && sh ./cc.sh -O2 -std=c99 -ffp-contract=off -Wall -Wextra -o fxchain_core fxchain_core.c -lm \
  && sh ./cc.sh -O2 -std=c99 -ffp-contract=off -Wall -Wextra -Wno-unused-function -o fxgraph_core fxgraph_core.c -lm \
  && echo "build ok: engine/fxchain_core, engine/fxgraph_core" \
  || { echo "build FAILED (needs clang or gcc, C99)" >&2; exit 1; }
# Prepare Python bytecode once for the interpreter that runs the tools (PYTHON, else python3). checked-hash: every
# import compares the source's hash with the one recorded in the cache, so an edited source is compiled afresh and
# the stale cache is not used; a different Python version reads its own cache tag and ignores this one. When the
# cache cannot be written (read-only tree, no permission) the tools run from source as before -- this step never
# fails the build.
PY="${PYTHON:-python3}"
TAG=$("$PY" -c 'import sys, compileall; print(sys.implementation.cache_tag or "")' 2>/dev/null)
case "$TAG" in
  cpython-*|pypy*)
    # -f: compile every file again, so an older cache (a timestamp header that a same-size, same-mtime edit would
    # still match) is always replaced by checked-hash entries
    if "$PY" -m compileall -f -q --invalidation-mode checked-hash ../engine ../ref ../fxsim >/dev/null 2>&1; then
      echo "bytecode ok: checked-hash cache for $TAG"
    else
      echo "bytecode skipped: the cache could not be written; the tools run from source" >&2
    fi ;;
  *) echo "bytecode skipped: $PY is not a usable Python; the tools run from source" >&2 ;;
esac
exit 0

#!/bin/sh
# The one place that chooses the C compiler: clang, else gcc (engine/build.sh and engine/fxprove.py both run this file). It passes its arguments on.
for c in clang gcc; do
  command -v "$c" >/dev/null 2>&1 && exec "$c" "$@"
done
echo "no C compiler: install clang or gcc" >&2
exit 127

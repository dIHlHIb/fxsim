#!/bin/sh
# sh install.sh     makes this folder ready and tests it. By default it changes nothing outside the folder; needs no root, no network, no MATLAB.
cd "$(dirname "$0")" || exit 1; HERE=$(pwd); PY=${PYTHON:-python3}
stop() { echo "NOT INSTALLED: $1" >&2; exit 1; }
case "$(uname -s)" in Linux|Darwin) ;; *) stop "this is $(uname -s). fxsim runs on Linux and macOS; on Windows use WSL2 and start this inside it";; esac
command -v "$PY" >/dev/null 2>&1 || stop "python3 is not there. Install Python 3.12 or newer and put it first on your PATH as python3: the two tools start the python3 they find there"
"$PY" -c 'import sys; sys.exit(sys.version_info < (3, 12))' || stop "$("$PY" -V 2>&1) is older than 3.12, the oldest version fxsim was run on"
command -v clang >/dev/null 2>&1 || { command -v gcc >/dev/null 2>&1 && [ -f engine/cc.sh ]; } || stop "no C compiler. macOS: xcode-select --install. Debian or Ubuntu: sudo apt install clang (or gcc). Fedora: sudo dnf install clang (or gcc)"
[ -w . ] || stop "this folder is read-only: $HERE. Building and exporting write into it"
if command -v sha256sum >/dev/null 2>&1; then S="sha256sum"; else S="shasum -a 256"; fi
$S -c MANIFEST.sha256 >/dev/null 2>&1 || { $S -c MANIFEST.sha256 2>/dev/null | grep -v ': OK$' | head -5; stop "files are missing or changed; unpack the package again"; }
PYTHON="$PY" sh engine/build.sh || stop "the build failed, see above"
"$PY" -B selftest.py || stop "the self-test failed, see above"
echo; echo "INSTALLED. Try: engine/fxgraph < examples/accumulator.json"

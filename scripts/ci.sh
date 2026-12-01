#!/bin/sh
# Platform-neutral CI entry point (R49.10). A hosted CI service only needs to run this script.
set -eu
cd "$(dirname "$0")/.."
PY=${PY:-.venv/bin/python}
"$PY" -m nesbuild setup-tools
"$PY" -m nesbuild versions
# PYTEST_ARGS lets a CI service narrow the run, e.g. PYTEST_ARGS='-m "not emulator"'.
eval "\"$PY\" -m pytest build_tool test_harness/tests -q --cov=nesbuild --cov-report=term-missing ${PYTEST_ARGS:-}"
"$PY" -m nesbuild check-determinism --out build/determinism

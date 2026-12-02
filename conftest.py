# Repository-wide pytest set-up (task 4.4). scripts/ci.sh runs `pytest build_tool test_harness/tests` from this directory.
# The plugin saves failure artifacts (recording, generator seed, RAM dump, failure text) to build/test-artifacts/ for every failed
# test, host or emulator. CI uploads that directory when the job fails.
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "test_harness"))
pytest_plugins = ["harness.pytest_artifacts"]

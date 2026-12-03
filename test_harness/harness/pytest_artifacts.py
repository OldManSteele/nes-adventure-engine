"""pytest plugin (task 4.4): every failed test leaves its failure artifacts (harness/artifacts.py) in build/test-artifacts/<test id>/.
Registered by the repository's conftest.py (`pytest_plugins`), so it covers the host tests of build_tool/ and the harness tests alike.
A test that failed with an emulator run in it also leaves that run's recording and RAM dump; a test that used the generator leaves its
seed; any other failed test leaves failure.txt with the failure text.
At the start of every session the artifact directory is emptied, so it holds the artifacts of the current run only."""
from __future__ import annotations
import pytest
from . import artifacts


def pytest_sessionstart(session):
    """Clear the artifact directory (and only that one) at the start of the session: what is there afterwards is from this run."""
    try:
        artifacts.clear_artifact_root()
    except (OSError, ValueError) as e:
        raise pytest.UsageError(f"harness artifacts: {e}") from e
@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    artifacts.reset()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when not in ("setup", "call") or not report.failed:
        return
    runs = artifacts.CONTEXT.runs
    run = next((r for r in reversed(runs) if r.failed), runs[-1] if runs else None)   # the last run that failed, else the last run
    try:
        where = artifacts.save_artifacts(item.nodeid, failure_text=report.longreprtext, run=run, generated=list(artifacts.CONTEXT.generated))
    except OSError as e:                                  # saving must never hide the failure it describes
        report.sections.append(("harness artifacts", f"could not be saved: {e}"))
        return
    report.sections.append(("harness artifacts", f"artifacts: {where}"))

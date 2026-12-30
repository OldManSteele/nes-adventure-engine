"""Task 13.6 part D (R8.9, decision 10): a Game_Hook that overruns the frame is reported by its function name. A temp copy of games/hook_demo names `hook_slow_frame` (a counted loop of about 50,000
cycles, hooks/hooks.c) for frame_update; the harness helper `hook_overruns` (harness/hook_overrun.py: an exec callback on the label of each registered hook function, entry to return) reports
("hook_slow_frame", cycles) above the 29,780 of a frame (engine/docs/cpu-budget.md), the frame lags, and the normal demo (`hook_frame_update`) reports nothing. Needs cc65 and Mesen.
Long tests: none (each run is about 5 seconds)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
from harness import load_symbols
from harness.hook_overrun import FRAME_LIMIT, hook_overruns, measure_hooks, registered_hooks
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "hook_demo"
NAME = "hook_demo-hooks"
LIMIT = 29780                                                       # cycles of one frame (engine/docs/cpu-budget.md)
emulator = pytest.mark.emulator
def build(project, root):
    out, err = io.StringIO(), io.StringIO()
    assert build_project(project, root / "build", hooks=True, out=out, err=err) == 0, err.getvalue()
    d = root / "build" / NAME
    return d / f"{NAME}.nes", load_symbols(d / f"{NAME}.lbl")
@pytest.fixture(scope="module")
def normal(tmp_path_factory):
    rom, syms = build(PROJECT, tmp_path_factory.mktemp("overrun_normal"))
    return rom, syms, registered_hooks(PROJECT)
@pytest.fixture(scope="module")
def slow(tmp_path_factory):
    root = tmp_path_factory.mktemp("overrun_slow")
    dest = root / "hook_demo"
    shutil.copytree(PROJECT, dest)
    path = dest / "config" / "hooks.yaml"
    path.write_text(path.read_text().replace("function: hook_frame_update", "function: hook_slow_frame"))
    rom, syms = build(dest, root)
    return rom, syms, registered_hooks(dest)
def test_the_frame_limit_is_the_one_of_the_cpu_budget_document():
    text = (REPO_ROOT / "engine" / "docs" / "cpu-budget.md").read_text()
    assert FRAME_LIMIT == LIMIT and "One frame is 29780 CPU cycles" in text
@emulator
def test_an_overrunning_frame_update_hook_is_reported_by_its_function_name(slow):
    rom, syms, names = slow
    assert "hook_slow_frame" in names and "hook_frame_update" not in names
    result, figures = measure_hooks(rom, syms, names)
    calls, worst, _ = figures["hook_slow_frame"]
    assert calls > 10 and worst > LIMIT                                                   # entry to return of the hook alone is above one frame
    assert int(result.info["measure_lag_frames"]) > 5 or int(result.info["measure_over_frames"]) > 5      # (a) the frames lagged (the boot load alone is one)
    print("slow:", result.info["measure_lag_frames"], result.info["measure_over_frames"], figures["hook_slow_frame"])
    report = hook_overruns(rom, syms, names)
    assert [n for n, _ in report] == ["hook_slow_frame"] and report[0][1] == worst > LIMIT   # (b) named in the report
    message = "; ".join(f"{n} took {c} cycles (frame limit {LIMIT})" for n, c in report)
    assert "hook_slow_frame took" in message
@emulator
def test_the_normal_demo_build_does_not_overrun(normal):
    rom, syms, names = normal
    assert "hook_frame_update" in names and "hook_slow_frame" not in names
    result, figures = measure_hooks(rom, syms, names)
    assert figures["hook_frame_update"][0] > 50 and figures["hook_frame_update"][1] < 1000
    assert hook_overruns(rom, syms, names) == []
    assert int(result.info["measure_lag_frames"]) <= 1 and int(result.info["measure_over_frames"]) <= 1      # the boot Room load lags by design (one frame); the hook adds none
    print("normal:", result.info["measure_lag_frames"], result.info["measure_over_frames"], figures["hook_frame_update"])

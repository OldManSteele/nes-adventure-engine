"""R8.9 (task 13.6 part D, decision 10): the Game_Hook overrun report, by hook function name.

`hook_overruns(rom, symbols, names)` runs a `--hooks` ROM in the emulator, times every call of each named hook function from its entry to its return (a Lua exec callback on the function's label,
test_harness/lua/hook_overrun.lua) and returns the list of (function name, worst call in cycles) of the hooks whose worst call is above the frame limit, `FRAME_LIMIT` = 29,780 cycles
(engine/docs/cpu-budget.md). An empty list is a pass. A game author's suite calls it with the names of the functions in config/hooks.yaml (`registered_hooks`), after
`build_project(project, out, hooks=True)`; `measure_hooks` returns the figures of every hook, and the RunResult of the run (its `measure_lag_frames` shows the lag the call caused).
The cycles are not known at build time, so the report belongs to the harness and the Engine keeps no runtime check."""
from __future__ import annotations
from pathlib import Path
from .runner import RunResult, run_rom

FRAME_LIMIT = 29780                       # cycles of one frame (engine/docs/cpu-budget.md)
LUA = Path(__file__).resolve().parents[1] / "lua" / "hook_overrun.lua"


def registered_hooks(project: Path) -> list[str]:
    """The hook function names of `project`'s config/hooks.yaml, in file order."""
    import yaml
    data = yaml.safe_load((Path(project) / "config" / "hooks.yaml").read_text()) or {}
    return [h["function"] for h in data.get("hooks", [])]


def measure_hooks(rom: Path, symbols: dict[str, int], names: list[str], *, frames: int = 150, route: str = "", timeout_s: int = 60) -> tuple[RunResult, dict[str, tuple[int, int, int]]]:
    """Run `rom` for `frames` frames (after the Lua `route`, if the game needs input to reach the hook) and return (result, {name: (calls, worst cycles, total cycles)})."""
    body = f"HOOK_NAMES = {{{', '.join(repr(n) for n in names)}}}\nRUN_FRAMES = {frames}\n{route}\n{LUA.read_text()}"
    result = run_rom(rom, symbols, body, timeout_s=timeout_s, allow_lag=True)           # an overrunning hook lags by design; the report is the check
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    figures = {}
    for item in result.info["hook_cycles"].split(";"):
        name, calls, worst, total = item.split(":")
        figures[name] = (int(calls), int(worst), int(total))
    return result, figures


def hook_overruns(rom: Path, symbols: dict[str, int], names: list[str], *, limit: int = FRAME_LIMIT, **kwargs) -> list[tuple[str, int]]:
    """The R8.9 report: (hook function name, worst call in cycles) for every named hook whose worst call is above `limit` (default: one frame, 29,780 cycles), the dearest first."""
    _, figures = measure_hooks(rom, symbols, names, **kwargs)
    return sorted(((n, worst) for n, (_, worst, _) in figures.items() if worst > limit), key=lambda p: -p[1])

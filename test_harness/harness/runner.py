"""Run one ROM with one Lua test body in headless Mesen and collect the results."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from nesbuild.tools import load_pins, mesen_executable
from . import artifacts
from .limits import HW_STACK_SIZE, check_measurements, stack_sizes

LIB = Path(__file__).resolve().parents[1] / "lua" / "lib.lua"
PREFIX = "HARNESS "


@dataclass
class RunResult:
    exit_code: int
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    info: dict[str, str] = field(default_factory=dict)
    output: str = ""
    recording: list[int] | None = None      # the controller bytes that were fed to the run (failure artifacts)
    # RAM dumps of the run (lib.lua, task 4.4): "cpu_end" (2,048 bytes, end of the run), "prg_end" (PRG-RAM, if the ROM has it),
    # "cpu_fail" / "prg_fail" (at the end of the frame of the first failed check) and "fail_frame" (that frame, an int).
    ram: dict[str, bytes | int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.failed and bool(self.passed)


def _lua_symbols(symbols: dict[str, int]) -> str:
    items = ",".join(f'["{k}"]={v}' for k, v in sorted(symbols.items()))
    return f"SYM = {{{items}}}\n"


def _lua_recording(frames: list[int]) -> str:
    return f"REC = {{{','.join(map(str, frames))}}}\n"


def _lua_save_ram(data: bytes) -> str:
    """Lua that puts `data` into the PRG-RAM (the battery save RAM) before the first frame (task 13A.5 part A): Mesen keeps a .sav file per ROM name between runs, so a test whose ROM reads the
    Save_Slot at power on gives the slot it expects (an erased slot is bytes(8192)) instead of whatever an earlier run left."""
    hexed = data.hex()
    return (f'do local h = "{hexed}"\n  for i = 0, {len(data) - 1} do emu.write(i, tonumber(h:sub(2 * i + 1, 2 * i + 2), 16), emu.memType.nesSaveRam) end\nend\n')
def run_rom(rom: Path, symbols: dict[str, int], body: str, *, recording: list[int] | None = None, save_ram: bytes | None = None,
            timeout_s: int = 60, allow_lag: bool = False, allow_hw_stack: bool = False, allow_soft_stack: bool = False,
            hw_stack_size: int = HW_STACK_SIZE) -> RunResult:
    """Run `body` (a Lua test using lib.lua) against `rom`. A test fails on any FAIL line or non-zero exit.
    Every run measures the main-loop cycles per frame and the peak of both stacks (lib.lua; info keys `measure_*`) and fails when a
    frame lags or exceeds one NMI interval, or a stack comes within 16 bytes of its size (limits.py). A test that causes one of
    these on purpose switches that check off: `allow_lag` (the lag flag and the frame cycles), `allow_hw_stack`, `allow_soft_stack`.
    `hw_stack_size` is the bytes reserved for the hardware stack (64, design 3.2); the software stack size is read from the symbols.

    With `recording` (one controller byte per frame, see recording.py) lib.lua feeds line k to controller 1 during
    frame k, and finish() fails the run if it ends at another frame than the last line of the recording.
    With `save_ram` the PRG-RAM holds these bytes from the first frame (`_lua_save_ram`); without it the run sees the .sav file Mesen kept."""
    script = (_lua_save_ram(save_ram) if save_ram is not None else "") + _lua_symbols(symbols) + (_lua_recording(recording) if recording is not None else "") + LIB.read_text() + "\n" + body
    exe = mesen_executable()
    with tempfile.TemporaryDirectory() as tmp:
        script_path = Path(tmp) / "test.lua"
        script_path.write_text(script)
        try:
            proc = subprocess.run(
                [str(exe), "--testRunner", "--enableStdout", f"--timeout={timeout_s}",
                 "--doNotSaveSettings", str(rom), str(script_path)],
                capture_output=True, text=True, timeout=timeout_s + 30)
        except subprocess.TimeoutExpired as e:
            def text(b):
                return b.decode(errors="replace") if isinstance(b, bytes) else (b or "")
            timed_out = RunResult(124, failed=[f"timeout after {timeout_s}s"], output=text(e.stdout) + text(e.stderr), recording=recording)
            artifacts.note_run(timed_out)
            return timed_out
    result = RunResult(proc.returncode, output=proc.stdout + proc.stderr, recording=recording)
    for line in proc.stdout.splitlines():
        if not line.startswith(PREFIX):
            continue
        kind, _, rest = line[len(PREFIX):].partition(" ")
        if kind == "PASS":
            result.passed.append(rest)
        elif kind == "FAIL":
            result.failed.append(rest)
        elif kind == "INFO":
            key, _, value = rest.partition("=")
            result.info[key] = value
    for key in [k for k in result.info if k.startswith("ram_")]:
        value = result.info.pop(key)
        if key == "ram_fail_frame":
            result.ram["fail_frame"] = int(value)
        else:
            result.ram[key[len("ram_"):]] = bytes.fromhex(value)
    hw_size, soft_size = stack_sizes(symbols, hw_stack_size)
    if "measure_frames" in result.info:
        result.info["hw_stack_size"] = str(hw_size)
        result.info["soft_stack_size"] = str(soft_size) if soft_size is not None else "unknown"
        result.failed.extend(check_measurements(result.info, hw_stack_size=hw_size, soft_stack_size=soft_size, allow_lag=allow_lag,
                                                allow_hw_stack=allow_hw_stack, allow_soft_stack=allow_soft_stack))
    artifacts.note_run(result)
    return result

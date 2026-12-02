"""One command that runs a recording in headless Mesen: `python -m harness run <rom> <recording> [--script <lua>]`.

Exit status: 0 every check passed, 1 a check failed (or the run timed out or crashed), 2 the arguments or files are unusable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from .limits import NMI_INTERVAL_CYCLES
from .recording import RecordingError, parse_recording
from .statehash import StateHashError, record_from_info
from .runner import run_rom
from .symbols import load_symbols

# Used when no --script is given: play the whole recording and stop at its last frame.
DEFAULT_SCRIPT = """
at_frame(#REC, function()
  expect_eq("recording played: " .. #REC .. " frames", frame_number(), #REC)
  finish()
end)
"""


def print_measurements(info: dict[str, str]) -> None:
    """The measurements of task 4.2 (R9.25, R49.8): cycles per frame and both stack peaks, printed for every run that reached finish()."""
    if "measure_frames" not in info:
        return
    soft = (f"software stack peak {info['measure_soft_stack_peak']} of {info['soft_stack_size']} bytes"
            if "measure_soft_stack_peak" in info else "software stack peak not measured")
    print(f"measured: {info['measure_frames']} frames, cycles per frame max {info['measure_frame_cycles_max']} "
          f"(frame {info['measure_frame_cycles_max_frame']}) mean {info['measure_frame_cycles_mean']} of {NMI_INTERVAL_CYCLES}; "
          f"{info['measure_lag_frames']} lag frames; hardware stack peak {info['measure_hw_stack_peak']} of {info['hw_stack_size']} bytes; "
          f"{soft}")


def lua_defines(defines: list[str]) -> str:
    """`--define NAME=VALUE` becomes the Lua global NAME before the script: a whole number stays a number, anything else is a string."""
    out = []
    for item in defines:
        name, sep, value = item.partition("=")
        if not sep or not name:
            raise RecordingError(f"--define needs NAME=VALUE, got '{item}'")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise RecordingError(f"--define name '{name}' is not a Lua identifier")
        out.append(f"{name} = {value}\n" if re.fullmatch(r"-?\d+", value) else f"{name} = {json.dumps(value)}\n")
    return "".join(out)
def print_state_hash(info: dict[str, str]) -> None:
    """Task 4.3: when the script recorded the per-frame state, print the hash of the whole run (equal hashes = identical replays)."""
    if "session_fields" not in info:
        return
    try:
        record = record_from_info(info)
    except StateHashError as e:
        print(f"state hash: not available ({e})")
        return
    print(f"state hash: 0x{record.final_hash:08X} over {len(record.frames)} frames")
def cmd_run(args: argparse.Namespace) -> int:
    rom = Path(args.rom)
    labels = Path(args.labels) if args.labels else rom.with_suffix(".lbl")
    try:
        if not rom.is_file():
            raise RecordingError(f"ROM not found: {rom}")
        if not labels.is_file():
            raise RecordingError(f"label file not found: {labels} (pass --labels)")
        frames = parse_recording(args.recording)
        defines = lua_defines(args.define or [])
        if args.script:
            parts = []
            for name in args.script:
                script_path = Path(name)
                if not script_path.is_file():
                    raise RecordingError(f"script not found: {script_path}")
                parts.append(script_path.read_text())
            body = defines + "\n".join(parts)
        else:
            body = DEFAULT_SCRIPT
    except RecordingError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

    result = run_rom(rom, load_symbols(labels), body, recording=frames, timeout_s=args.timeout)
    for name in result.passed:
        print(f"PASS {name}")
    for failure in result.failed:
        print(f"FAIL {failure}")
    print_measurements(result.info)
    print_state_hash(result.info)
    if result.ok:
        print(f"{len(result.passed)} passed, 0 failed")
        return 0
    if not result.failed:
        # Mesen exited non-zero or the script never reported a check: show what Mesen printed.
        reason = "no check ran" if result.exit_code == 0 else f"Mesen exited with status {result.exit_code}"
        print(f"FAIL run: {reason}")
        print(result.output[-800:], file=sys.stderr)
    print(f"{len(result.passed)} passed, {max(len(result.failed), 1)} failed")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Emulator_Test_Harness (R49)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a recording through a ROM in headless Mesen")
    run.add_argument("rom", help="the ROM (.nes)")
    run.add_argument("recording", help="input recording: one line of controller 1 buttons per frame")
    run.add_argument("--script", action="append",
                    help="Lua test body (uses lib.lua); give it more than once to join scripts in that order (for example scroll_check.lua, then the "
                         "test); default: play the whole recording")
    run.add_argument("--define", action="append", metavar="NAME=VALUE",
                     help="set the Lua global NAME before the script (a whole number or a string); can be repeated")
    run.add_argument("--labels", help="symbol file; default: the ROM name with .lbl")
    run.add_argument("--timeout", type=int, default=60, help="seconds before Mesen is stopped (default 60)")
    run.set_defaults(func=cmd_run)
    args = parser.parse_args(argv)
    return args.func(args)

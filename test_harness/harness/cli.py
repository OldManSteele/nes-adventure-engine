"""One command that runs a recording in headless Mesen: `python -m harness run <rom> <recording> [--script <lua>]`.

Exit status: 0 every check passed, 1 a check failed (or the run timed out or crashed), 2 the arguments or files are unusable.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .recording import RecordingError, parse_recording
from .runner import run_rom
from .symbols import load_symbols

# Used when no --script is given: play the whole recording and stop at its last frame.
DEFAULT_SCRIPT = """
at_frame(#REC, function()
  expect_eq("recording played: " .. #REC .. " frames", frame_number(), #REC)
  finish()
end)
"""


def cmd_run(args: argparse.Namespace) -> int:
    rom = Path(args.rom)
    labels = Path(args.labels) if args.labels else rom.with_suffix(".lbl")
    try:
        if not rom.is_file():
            raise RecordingError(f"ROM not found: {rom}")
        if not labels.is_file():
            raise RecordingError(f"label file not found: {labels} (pass --labels)")
        frames = parse_recording(args.recording)
        if args.script:
            script_path = Path(args.script)
            if not script_path.is_file():
                raise RecordingError(f"script not found: {script_path}")
            body = script_path.read_text()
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
    run.add_argument("--script", help="Lua test body (uses lib.lua); default: play the whole recording")
    run.add_argument("--labels", help="symbol file; default: the ROM name with .lbl")
    run.add_argument("--timeout", type=int, default=60, help="seconds before Mesen is stopped (default 60)")
    run.set_defaults(func=cmd_run)
    args = parser.parse_args(argv)
    return args.func(args)

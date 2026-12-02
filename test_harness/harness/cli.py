"""One command that runs a recording in headless Mesen: `python -m harness run <rom> <recording> [--script <lua>]`.

Exit status: 0 every check passed, 1 a check failed (or the run timed out or crashed), 2 the arguments or files are unusable.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from . import fixtures
from .generator import GeneratorError, PROFILES, format_recording, generate, header_for, parse_header, validate
from .limits import NMI_INTERVAL_CYCLES
from .recording import RecordingError, parse_recording
from .statehash import StateHashError, compare, format_state, parse_state, record_from_info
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
def prepare_run(args: argparse.Namespace):
    """The ROM, label file, recording and Lua body of a `run` or `hash` command. Raises RecordingError."""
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
    except RecordingError:
        raise
    return rom, labels, frames, body


def cmd_run(args: argparse.Namespace) -> int:
    try:
        rom, labels, frames, body = prepare_run(args)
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


def cmd_hash(args: argparse.Namespace) -> int:
    """The shared per-frame state hash tool (task 4.4): run, print the run's hash, write the state file (one hash per frame)."""
    try:
        rom, labels, frames, body = prepare_run(args)
    except RecordingError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    result = run_rom(rom, load_symbols(labels), body, recording=frames, timeout_s=args.timeout)
    for failure in result.failed:
        print(f"FAIL {failure}")
    try:
        record = record_from_info(result.info)
    except StateHashError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    Path(args.out).write_text(format_state(record))
    print(f"state hash: 0x{record.final_hash:08X} over {len(record.frames)} frames")
    print(f"wrote {args.out}")
    return 0 if result.ok else 1


def cmd_compare(args: argparse.Namespace) -> int:
    records = []
    for name in (args.first, args.second):
        try:
            records.append(parse_state(Path(name).read_text(), name))
        except OSError as e:
            print(f"error: {name}: cannot read the state file ({e.strerror or e})", file=sys.stderr)
            return 2
        except StateHashError as e:
            print(f"error: {e}", file=sys.stderr)
            return 2
    difference = compare(*records)
    if difference is None:
        print(f"identical: {len(records[0].frames)} frames, hash 0x{records[0].final_hash:08X}")
        return 0
    print(f"differ: {difference}")
    return 1


def cmd_generate(args: argparse.Namespace) -> int:
    try:
        frames = generate(args.seed, args.frames, args.profile)
    except GeneratorError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = format_recording(frames, header_for(args.seed, args.frames, args.profile))
    if args.out:
        Path(args.out).write_text(text)
        print(f"wrote {args.out} ({len(frames)} frames, seed {args.seed}, profile {args.profile})")
    else:
        sys.stdout.write(text)
    return 0


def cmd_regress(args: argparse.Namespace) -> int:
    """Definition of done, item 4: turn a failing seed (or the recording of a failure artifact) into a permanent regression recording."""
    target_dir = Path(args.dir) if args.dir else fixtures.REGRESSIONS_DIR
    try:
        if not re.fullmatch(r"[A-Za-z0-9_-]+", args.name):
            raise RecordingError(f"--name '{args.name}' may use only letters, digits, '_' and '-'")
        if not args.note.strip():
            raise RecordingError("--note must say what failed")
        header = []
        if args.from_artifacts:
            source = Path(args.from_artifacts) / "recording.txt"
            if not source.is_file():
                raise RecordingError(f"{source}: not found (was this a failure artifact directory?)")
            frames = parse_recording(source)
            known = parse_header(source.read_text())
            if known:
                header = [f"generated: generator={known[0]} seed={known[1]} profile={known[2]} frames={known[3]}"]
        elif args.seed is not None and args.frames is not None:
            validate(args.seed, args.frames, args.profile)
            frames = generate(args.seed, args.frames, args.profile)
            header = header_for(args.seed, args.frames, args.profile)
        else:
            raise RecordingError("give --seed and --frames (and --profile), or --from-artifacts <directory>")
        path = target_dir / f"{args.name}.txt"
        if path.exists():
            raise RecordingError(f"{path} already exists (a stored regression recording is permanent; pick another --name)")
    except (RecordingError, GeneratorError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    target_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(format_recording(frames, [f"what failed: {' '.join(args.note.split())}"] + header))
    print(f"wrote {path} ({len(frames)} frames)")
    return 0


def add_run_arguments(run: argparse.ArgumentParser) -> None:
    run.add_argument("rom", help="the ROM (.nes)")
    run.add_argument("recording", help="input recording: one line of controller 1 buttons per frame")
    run.add_argument("--script", action="append",
                    help="Lua test body (uses lib.lua); give it more than once to join scripts in that order (for example scroll_check.lua, then the "
                         "test); default: play the whole recording")
    run.add_argument("--define", action="append", metavar="NAME=VALUE",
                     help="set the Lua global NAME before the script (a whole number or a string); can be repeated")
    run.add_argument("--labels", help="symbol file; default: the ROM name with .lbl")
    run.add_argument("--timeout", type=int, default=60, help="seconds before Mesen is stopped (default 60)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="harness", description="Emulator_Test_Harness (R49)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run a recording through a ROM in headless Mesen")
    add_run_arguments(run)
    run.set_defaults(func=cmd_run)
    hash_ = sub.add_parser("hash", help="run a recording and write the per-frame state hashes (the script must record the state, e.g. session_check.lua)")
    add_run_arguments(hash_)
    hash_.add_argument("--out", required=True, help="the state file to write")
    hash_.set_defaults(func=cmd_hash)
    cmp_ = sub.add_parser("compare", help="compare two state files; exit 0 if identical, 1 with the first differing frame")
    cmp_.add_argument("first")
    cmp_.add_argument("second")
    cmp_.set_defaults(func=cmd_compare)
    gen = sub.add_parser("generate", help="write a controller recording from a seed (the same seed always gives the same file)")
    gen.add_argument("--seed", type=int, required=True)
    gen.add_argument("--frames", type=int, required=True)
    gen.add_argument("--profile", default="mix", help=f"one of {', '.join(PROFILES)} (default mix)")
    gen.add_argument("--out", help="the file to write (default: standard output)")
    gen.set_defaults(func=cmd_generate)
    reg = sub.add_parser("regress", help="store a failing seed (or a failure artifact's recording) as a permanent regression recording")
    reg.add_argument("--seed", type=int)
    reg.add_argument("--frames", type=int)
    reg.add_argument("--profile", default="mix", help=f"one of {', '.join(PROFILES)} (default mix)")
    reg.add_argument("--from-artifacts", help="a failure artifact directory (build/test-artifacts/<test id>); its recording.txt is stored")
    reg.add_argument("--name", required=True, help="file name (letters, digits, _ and -); written as <dir>/<name>.txt")
    reg.add_argument("--note", required=True, help="what failed (stored in the file's first line)")
    reg.add_argument("--dir", help="default: test_harness/recordings/regressions")
    reg.set_defaults(func=cmd_regress)
    args = parser.parse_args(argv)
    return args.func(args)

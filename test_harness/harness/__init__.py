"""Emulator_Test_Harness runner (R49): runs a ROM headlessly in Mesen with a Lua test script."""

from .recording import RecordingError, parse_recording
from .runner import RunResult, run_rom
from .symbols import load_symbols

__all__ = ["RecordingError", "RunResult", "run_rom", "load_symbols", "parse_recording"]

"""Emulator_Test_Harness runner (R49): runs a ROM headlessly in Mesen with a Lua test script."""

from .runner import RunResult, run_rom
from .symbols import load_symbols

__all__ = ["RunResult", "run_rom", "load_symbols"]

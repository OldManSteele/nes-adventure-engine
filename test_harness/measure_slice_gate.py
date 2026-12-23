"""Task 15 part A, a MEASUREMENT tool (not a test): lag_dust_scroll.py with every Ability bit set at the start of the route (the Dynamite gate of Room `desert` is open), so that the column that holds the open gate is built while a
Player shot is live. The Lua text of lua/dust_scroll_lag.lua is patched in memory (one line added after the Health top-up); no existing file is edited.
Usage from the repository root:  .venv/bin/python test_harness/measure_slice_gate.py [same arguments as lag_dust_scroll.py, e.g. --room desert --x 330 --frames 200 --weapons rapid]"""
import sys
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HARNESS_DIR))
import lag_dust_scroll as lds                          # noqa: E402
needle = "wr8('ph_health', 20)"
assert needle in lds.LUA
lds.LUA = lds.LUA.replace(needle, needle + "; wr8(sym('ability_mask'), 0xFF); wr8(sym('ability_mask') + 1, 0xFF)", 1)
if __name__ == "__main__":
    lds.main()

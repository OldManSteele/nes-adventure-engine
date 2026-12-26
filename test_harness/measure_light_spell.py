"""Task 28.5 part 2A, a MEASUREMENT tool (not a test): the cycles of the Light routines (light_a.s) on the route of lua/light_spell_world.lua (the light spell, a pause, a popup, a death, shots with a Light of radius 2).
Builds a copy of games/light_spell_world (optionally with other `lights` values: --bytes, --max), prepends lua/light_probe.lua and two more probes (lt_proj; light_frame by the number of projectile Lights in the
list at its entry) and prints, for each routine, the calls, the worst and the mean call in cycles (a call that an NMI interrupted is dropped), the lag frames of the route and the free bytes of the banks.
Usage from the repository root:  .venv/bin/python test_harness/measure_light_spell.py [--bytes 1] [--max 3]"""
import argparse
import re
import shutil
import sys
import tempfile
from pathlib import Path
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom               # noqa: E402
from nesbuild.build import build_project                # noqa: E402
EXTRA = """
probe('lt_proj')
probe('light_frame', function()
  local n = 0
  for i = 1, 2 do if rd8(sym('lt_cr') + i) ~= 255 then n = n + 1 end end
  return 'frame_proj' .. n .. ((rd8('lt_r') ~= 255) and '_flight' or '_idle')
end)
"""
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bytes", type=int, default=1)
    ap.add_argument("--max", type=int, default=3)
    a = ap.parse_args()
    root = Path(tempfile.mkdtemp(prefix="light_spell_probe_"))
    dst = root / "light_spell_world"
    shutil.copytree(REPO / "games" / "light_spell_world", dst)
    game = dst / "config" / "game.yaml"
    game.write_text(re.sub(r"^lights:.*$", f"lights: {{max: {a.max}, max_bytes_per_frame: {a.bytes}, player_radius: 1}}", game.read_text(), flags=re.M))
    assert build_project(dst, root / "build", game=True) == 0
    built = root / "build" / "light_spell_world-game"
    script = (HARNESS_DIR / "lua" / "light_probe.lua").read_text().replace("local real_finish = finish", EXTRA + "local real_finish = finish") + (HARNESS_DIR / "lua" / "light_spell_world.lua").read_text()
    result = run_rom(built / "light_spell_world-game.nes", load_symbols(built / "light_spell_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    if result.exit_code:
        print(result.output[-1500:])
    print(f"max_bytes_per_frame {a.bytes}, max {a.max}; exit {result.exit_code}; lag frames of the route: {result.info.get('lag')}")
    for k in sorted(result.info):
        if k.startswith("probe_"):
            print(f"  {k} = {result.info[k]}")
if __name__ == "__main__":
    main()

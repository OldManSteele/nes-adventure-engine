"""Task 28.5, a MEASUREMENT tool (not a test): the cycles of the Light routines (light_a.s) on the route of lua/light_world.lua (the Player's Light standing, walking and scrolling, a Light of slot 1, a respawn, a
sweep past a standing Light). Builds a copy of games/light_world (optionally with other `lights` values: --radius, --bytes), prepends lua/light_probe.lua and prints, for each routine, the calls, the worst and the
mean call in cycles (a call that an NMI interrupted is dropped) and the measure_* figures of the harness (frame cycles). With --vworld (task 28.5 part 2B-1) the project is games/light_vworld and the route
is lua/light_vworld.lua (the Vertical_Scrolling Room climb, up and down with stops, slot 1 standing, the Transition_Scrolls down and east), and light_exit is timed as well.
Usage from the repository root:  .venv/bin/python test_harness/measure_light_frame.py [--radius 1] [--bytes 1] [--vworld]"""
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
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--radius", type=int, default=1)
    ap.add_argument("--bytes", type=int, default=1)
    ap.add_argument("--max", type=int, default=3)
    ap.add_argument("--vworld", action="store_true", help="games/light_vworld and lua/light_vworld.lua (task 28.5 part 2B-1)")
    a = ap.parse_args()
    name = "light_vworld" if a.vworld else "light_world"
    root = Path(tempfile.mkdtemp(prefix="light_probe_"))
    dst = root / name
    shutil.copytree(REPO / "games" / name, dst)
    game = dst / "config" / "game.yaml"
    game.write_text(re.sub(r"^lights:.*$", f"lights: {{max: {a.max}, max_bytes_per_frame: {a.bytes}, player_radius: {a.radius}}}", game.read_text(), flags=re.M))
    assert build_project(dst, root / "build", game=True) == 0
    built = root / "build" / f"{name}-game"
    if a.vworld:
        prelude = ("SETTLE = 30\nSNAP_EVERY = 8\nSTOP = 60\nSTOP_EVERY = 32\nTOP_Y = 40\nBOTTOM_Y = 560\nCLIMB_X = 100\nS1_COL = 10\nS1_ROW = 20\nDROP_X = 114\nDROP_Y = 596\n"
                   "PROBE_EXIT = true\n")
    else:
        prelude = "SETTLE = 30\nSNAP_EVERY = 8\nWALK_FRAMES = 480\nSWEEP_COL = 30\n"
    script = prelude + (HARNESS_DIR / "lua" / "light_probe.lua").read_text() + (HARNESS_DIR / "lua" / f"{name}.lua").read_text()
    result = run_rom(built / f"{name}-game.nes", load_symbols(built / f"{name}-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    print(f"{name}: radius {a.radius}, max_bytes_per_frame {a.bytes}, max {a.max}; exit {result.exit_code}")
    for k in sorted(result.info):
        if k.startswith("probe_") or k.startswith("measure_frame") or k in ("lag", "measure_lag_frames", "measure_over_frames"):
            print(f"  {k} = {result.info[k]}")
if __name__ == "__main__":
    main()

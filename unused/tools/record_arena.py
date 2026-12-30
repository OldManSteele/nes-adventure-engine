"""Makes test_harness/recordings/arena.txt (task 10.7 part G1): builds the arena ROM, runs the driver test_harness/lua/arena_record.lua (a closed loop that plays the route with
controller input only) and writes the controller byte of every frame, with `# mark: name` lines. Run it from the repository root:
    .venv/bin/python test_harness/record_arena.py [--out FILE] [--build-root DIR] [--upto SEGMENT] [--debug]
`--upto` stops the route after that segment (the development loop runs one segment at a time so that no command is long); a partial run writes no recording unless --out is given.
`--build-root` is where the ROM is built (a scratch directory; default: a temporary one). The recording is then fixed; test_arena_session.py replays it open loop. Run this again only when
the arena's Rooms, Enemies, weapons or physics change."""
import argparse
import sys
import tempfile
import time
from pathlib import Path
import yaml
HARNESS_DIR = Path(__file__).resolve().parent
REPO = HARNESS_DIR.parent
sys.path.insert(0, str(HARNESS_DIR))
sys.path.insert(0, str(REPO / "build_tool"))
from harness import load_symbols, run_rom          # noqa: E402
from nesbuild.build import build_project           # noqa: E402
ARENA = REPO / "games" / "arena"
NAMES = [("A", 0x80), ("B", 0x40), ("Select", 0x20), ("Start", 0x10), ("Up", 0x08), ("Down", 0x04), ("Left", 0x02), ("Right", 0x01)]
HEADER = """# Task 10.7 part G1: the recorded session of the arena (build/arena-arena ROM). One line per frame; `# mark: name` lines name the frame count before them, so the state at the
# end of the frame of the line before a mark is the state at the mark. It was made by test_harness/record_arena.py (a driver that plays the route with controller input only; no
# state was ever written to the ROM) and is replayed by test_harness/tests/test_arena_session.py. The route: the yard (the melee Main_Weapon, Patrol), the cellar behind the Door (cap of 4,
# every Archetype), the armory pickups (rapid_fire and buckshot until their rounds run out), the lasso (two grapples, zap_special), the range (dynamite_blast to the Ammo_Warning), the tower (timed_burst until it expires, melee_special), SELECT cycles, a death in the cellar and the respawn with SELECT.
"""
def line(b: int) -> str:
    return "+".join(n for n, bit in sorted(NAMES, key=lambda t: -t[1] if t[0] in ("Up", "Down", "Left", "Right") else 0) if b & bit) or "-"
def constants() -> str:
    """The names of the arena's Enemies (by Enemy definition index: sorted by name), weapons and Archetypes, prepended to the driver."""
    enemies = sorted(yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"], key=lambda e: e["name"])
    weapons = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
    temps = sorted(w["name"] for w in weapons["temporary_weapons"])
    abil = {a["name"]: a["id"] for a in yaml.safe_load((ARENA / "config" / "abilities.yaml").read_text())["abilities"]}
    arch = {"Patrol": "patrol", "Shooter": "shooter", "Sine_Flyer": "flyer"}
    start_main = yaml.safe_load((ARENA / "config" / "starting_state.yaml").read_text())["main_weapon"]       # task 13A.7: the Starting_State's melee Main_Weapon
    special_bit = "{" + ", ".join(f'[{abil[sp["ability"]]}] = "{sp["name"]}"' for sp in weapons["special_items"]) + "}"
    def lua(items):
        return "{" + ", ".join(f'"{i}"' for i in items) + "}"
    return (f"ENEMY_ARCH = {lua(arch[e['archetype']] for e in enemies)}\nENEMY_NAME = {lua(e['name'] for e in enemies)}\nTEMPS = {lua(temps)}\n"
            f"SPECIALS = {lua(s['name'] for s in weapons['special_items'])}\nMAIN = \"{start_main}\"\n"
            f"SPECIAL_BIT = {special_bit}\n"
            f"ROOMS = {lua(r for a in yaml.safe_load((ARENA / 'config' / 'areas.yaml').read_text())['areas'] for r in a['rooms'])}\n")
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None)
    ap.add_argument("--build-root", default=None)
    ap.add_argument("--upto", type=int, default=99)
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()
    out_path = Path(args.out) if args.out else (HARNESS_DIR / "recordings" / "arena.txt" if args.upto == 99 else None)
    t0 = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(args.build_root) if args.build_root else Path(tmp) / "build"
        assert build_project(ARENA, root, arena=True) == 0
        out = root / "arena-arena"
        t1 = time.time()
        body = constants() + f"UPTO = {args.upto}\nDEBUG = {'true' if args.debug else 'false'}\n" + (HARNESS_DIR / "lua" / "arena_record.lua").read_text()
        result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), body, timeout_s=280, allow_lag=True)
    t2 = time.time()
    if args.debug or result.exit_code != 0 or result.failed:
        print("\n".join(l for l in result.output.splitlines() if "DBG" in l or "FAIL" in l or "driver" in l)[-6000:])
    if result.exit_code != 0 or result.failed:
        print("FAILED", result.failed, result.output[-1500:])
        return 1
    n = int(result.info["frames"])
    print(f"build {t1 - t0:.0f} s, driver run {t2 - t1:.0f} s, {n} frames; marks: {result.info['marks']}")
    if out_path is None:
        return 0
    pads = "".join(result.info[f"pads{k}"] for k in range((n - 1) // 200 + 1))
    bytes_ = [int(pads[2 * i:2 * i + 2], 16) for i in range(n)]
    marks = {}
    for item in result.info["marks"].split(";"):
        name, count = item.split(":")
        marks.setdefault(int(count), []).append(name)
    text = [HEADER.rstrip("\n")]
    for i, b in enumerate(bytes_):
        for name in marks.get(i, []):
            text.append(f"# mark: {name}")
        text.append(line(b))
    for name in marks.get(n, []):
        text.append(f"# mark: {name}")
    out_path.write_text("\n".join(text) + "\n")
    print("wrote", out_path, n, "frames")
    return 0
if __name__ == "__main__":
    sys.exit(main())

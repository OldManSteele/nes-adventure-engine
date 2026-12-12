"""Task 10.7 part D2: the weapon field of the arena status line (`nesbuild build games/arena --arena`, engine/src/playtest.c hud_weapon_text; decision 10 of docs/spec-proposals/combat-10-7.md).
One emulator run (test_harness/lua/arena_hud.lua) collects a time-limited, a use-limited and Item_Ammo weapons through the pickup path, fires them down to zero and cycles with SELECT; after each step
it records the weapon state and the 27 Tiles of the status line as the PPU shows them (nametable $2042). The field is a pure function of the weapon state, so the expected text is computed here
from the recorded state and weapons.yaml (names by the Build_Tool rule: one word = first 4 letters, two words = 2 letters of each), and the literal texts of the main steps are also checked.
Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.weapons import hud_name
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
LUA = (HARNESS_DIR / "lua" / "arena_hud.lua").read_text()
emulator = pytest.mark.emulator
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
MAINS = sorted(WEAPONS["main_weapons"], key=lambda w: w["name"])
TEMPS = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])
SPECIALS = WEAPONS["special_items"]
NONE, TIME_BIT = 0xFF, 0x8000
FIELD, FIELD_LEN = 17, 9
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_hud")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=280, allow_lag=True)       # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def step(run, name):
    state, tiles = run.info["s_" + name].split("|")
    sel, typ, val, a0, a1, warn, room = (int(v) for v in state.split(","))
    line = "".join(chr(int(t) + 32) for t in tiles.split(","))
    return {"sel": sel, "type": typ, "val": val, "ammo": [a0, a1], "warn": warn, "room": room, "line": line, "field": line[FIELD:FIELD + FIELD_LEN]}
def model(s):
    """The weapon field from the weapon state alone (R23.2: the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon)."""
    if s["warn"]:
        return "NO AMMO  "
    if s["sel"]:
        w = SPECIALS[s["sel"] - 1]
        return hud_name(w["name"]) + (f" {s['ammo'][s['sel'] - 1]:03d} " if w.get("item_ammo_max") else "  -- ")
    if s["type"] != NONE:
        w = TEMPS[s["type"]]
        if s["val"] & TIME_BIT:
            return hud_name(w["name"]) + f" {-(-(s['val'] & ~TIME_BIT) // 60):03d}S"
        return hud_name(w["name"]) + f" {s['val']:03d} "
    return hud_name(MAINS[0]["name"]) + "  -- "
ALL = ("init rapid rapid_later spear5 spear4 spear3 spear2 spear1 spear0 pistol dyn_held dyn_sel dyn2 dyn1 dyn0 warn warn_over pick_held cycle1 cycle2 cycle0").split()
@emulator
@pytest.mark.parametrize("name", ALL)
def test_the_field_is_the_function_of_the_weapon_state_at_every_step(run, name):
    s = step(run, name)
    assert s["field"] == model(s), (name, s)
@emulator
def test_the_main_weapon_shows_its_name_and_no_count(run):
    assert step(run, "init")["field"] == "PIST  --  "[:FIELD_LEN]
    s = step(run, "pistol")
    assert s["type"] == NONE and s["field"] == "PIST  --  "[:FIELD_LEN] and s["warn"] == 0          # fired the Main_Weapon: nothing counted, no warning
@emulator
def test_the_rest_of_the_status_line_is_unchanged_and_inside_the_hud_safe_area(run):
    s = step(run, "init")
    assert s["line"][:6] == "GROUND"                                                                # the state name is the first field
    assert s["line"][7] == "H" and s["line"][8:11].isdigit() and s["line"][12] == "V" and s["line"][16] == " "
    assert len(s["line"]) == 27 and s["line"][26] == " " and FIELD + FIELD_LEN <= 28               # the HUD_Safe_Area line is 28 Tiles wide
@emulator
def test_a_time_limited_weapon_shows_its_seconds_and_counts_down(run):
    a, b = step(run, "rapid"), step(run, "rapid_later")
    assert a["field"] == "RAFI 020S" and b["field"].startswith("RAFI 0") and b["field"].endswith("S")
    assert int(b["field"][6:8]) <= 18 and int(b["field"][6:8]) < int(a["field"][6:8])
@emulator
def test_a_use_limited_weapon_counts_its_uses_down_to_the_main_weapon(run):
    assert [step(run, f"spear{k}")["field"] for k in (4, 3, 2, 1)] == [f"SPEA 00{k} " for k in (4, 3, 2, 1)]
    assert step(run, "spear5")["field"] == "SPEA 005 "
    last = step(run, "spear0")
    assert last["type"] == NONE and last["field"] == "PIST  --  "[:FIELD_LEN]              # the last use removes the Temporary_Weapon
@emulator
def test_item_ammo_counts_down_and_the_empty_press_flashes_no_ammo(run):
    assert step(run, "dyn_held")["field"] == "PIST  --  "[:FIELD_LEN] and step(run, "dyn_sel")["field"] == "DYBL 003 "
    assert [step(run, f"dyn{k}")["field"] for k in (2, 1, 0)] == ["DYBL 002 ", "DYBL 001 ", "DYBL 000 "]
    w = step(run, "warn")
    assert w["warn"] > 0 and w["sel"] == 0 and w["field"] == "NO AMMO  "                        # Ammo_Warning: the cycle falls back to position 0 and the field flashes
    o = step(run, "warn_over")
    assert o["warn"] == 0 and o["field"] == "PIST  --  "[:FIELD_LEN]
@emulator
def test_select_cycles_through_the_special_items_and_back(run):
    assert step(run, "pick_held")["field"] == "PIST  --  "[:FIELD_LEN]
    assert [step(run, n)["field"] for n in ("cycle1", "cycle2", "cycle0")] == ["DYBL 000 ", "PICK 002 ", "PIST  --  "[:FIELD_LEN]]

"""Task 10.7 part D3: frame lag in the arena ROM (`nesbuild build games/arena --arena`). One emulator run (test_harness/lua/arena_cycles.lua) records, for every main-loop pass, its cycles from
the NMI that released it to frame_end (`t_<tag>`: the NMI with the audio tick, the split IRQ and the pass's logic; the next NMI comes 29,780 cycles after this one, engine/docs/cpu-budget.md, so a
figure above 29,780 is a lag frame) and from frame_begin to frame_end (`c_<tag>`, the logic alone, the figure of parts D1 and E2), in:
 - the cap Room (`cellar`) with 5 live Enemies, idle (60 passes) and with the Player firing rapid_fire while the Enemies shoot (300 passes, the Enemies kept alive);
 - the same Room with the 4 Enemy projectile slots kept full (tag proj8, kept from the 8-slot pool; task 10.8 decision 37; a freed slot gets a new projectile at once);
 - the frame of a weapon change (SELECT), a pickup (armory), a Swing (spear, pickaxe) and a grapple press (Lasso), in the cellar with 4 Enemies (`_cap`) and with an empty pool;
 - every other Room with its natural Enemies (the yard since fix pass H1).
Passes of a Room load or a transition (tag `load`) are outside the limit and only reported. The figures print with -s.
Not under the limit after parts D3's levers (questions 1 to 3 of docs/maintainer-notes/task-10/10.7-plan.md section 16; no limit is asserted for them until the user decides, and they are not
loosened: their tests print the figures and check only that the passes were recorded): the cellar while shooting, the full Enemy projectile pool, a Swing in the cellar. Long tests: none."""
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
ARENA = REPO / "games" / "arena"
emulator = pytest.mark.emulator
LIMIT = 29780                                                             # cycles of one frame (engine/docs/cpu-budget.md)
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
TEMPS = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])
SPECIALS = [s["name"] for s in WEAPONS["special_items"]]
ENEMIES = sorted(e["name"] for e in yaml.safe_load((ARENA / "config" / "enemies.yaml").read_text())["enemies"])
START_HEALTH = int(re.search(r"max_health:\s*(\d+)", (ARENA / "config" / "starting_state.yaml").read_text()).group(1))
LUA = (f"local SPEAR_ROW = {[w['name'] for w in TEMPS].index('spear')}\nlocal RAPID_ROW = {[w['name'] for w in TEMPS].index('rapid_fire')}\n"
       f"local LASSO_SEL = {SPECIALS.index('lasso') + 1}\nlocal GUNNER = {ENEMIES.index('gunner')}\nlocal START_HEALTH = {START_HEALTH}\n"
       + (HARNESS_DIR / "lua" / "arena_cycles.lua").read_text())
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_cycles")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=290, allow_lag=True)       # the Room loads lag by design; the limit is checked per tag here
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def report(run, tag):
    """The frame figures (NMI to frame_end) of `tag`, printed with the logic figures and the routine costs of the dearest pass."""
    t = [int(v) for v in run.info["t_" + tag].split(",")]
    c = [int(v) for v in run.info["c_" + tag].split(",")]
    print(f"CYCLES {tag}: passes {len(t)}; frame min {min(t)} mean {sum(t) // len(t)} max {max(t)}, over {LIMIT}: {sum(1 for v in t if v > LIMIT)}; "
          f"logic min {min(c)} mean {sum(c) // len(c)} max {max(c)} | dearest logic pass: {run.info['b_' + tag]}")
    return t
@emulator
def test_the_cap_room_with_four_enemies_is_inside_one_frame(run):
    t = report(run, "cap")
    assert len(t) >= 60 and run.info["n_cap"] == "4"
    assert max(t) <= LIMIT
@emulator
@pytest.mark.parametrize("tag", ["wchg", "pickup", "swing", "grapple"])
def test_the_weapon_change_pickup_swing_and_grapple_frames_are_inside_one_frame(run, tag):
    assert max(report(run, tag)) <= LIMIT
@emulator
@pytest.mark.parametrize("tag", ["room_yard", "room_armory", "room_range", "room_range_far", "room_tower", "room_tower_floor", "room_lasso"])
def test_every_room_with_its_enemies_is_inside_one_frame(run, tag):
    assert max(report(run, tag)) <= LIMIT
@emulator
@pytest.mark.parametrize("tag, passes, most_over, ceiling", [("shoot", 300, 0, LIMIT), ("proj8", 60, 2, 33000), ("swing_cap", 30, 0, LIMIT)])
def test_the_frames_above_the_limit_are_measured(run, tag, passes, most_over, ceiling):
    """Decision 38 (docs/spec-proposals/combat-10-7.md, user-approved) narrows the lag allowance of the cellar while shooting (shoot), the full Enemy projectile pool (4 slots; proj8) and a Swing in
    the cellar (swing_cap). Task 15 removes it. Measured with Max_Active_Enemies capped at 4 (decision 38): shoot 0 passes over 29,780 (strict), proj8 1 (max 32,252; at most 2 and a maximum
    of 33,000), swing_cap 0 (strict). Task 15 removes the allowance."""
    t = report(run, tag)
    assert len(t) >= passes and run.info["n_" + tag] == "4"
    assert sum(1 for v in t if v > LIMIT) <= most_over and max(t) <= ceiling
@emulator
def test_the_weapon_change_in_the_cap_room_is_inside_one_frame(run):
    """Decision 38: wchg_cap measures 0 passes over 29,780 after task 10.8, so the allowance of decision 29 is gone; task 15 has nothing left to remove here."""
    assert max(report(run, "wchg_cap")) <= LIMIT
@emulator
def test_the_grapple_press_in_the_cap_room_is_inside_one_frame(run):
    """Decision 38: grapple_cap measures 0 passes over 29,780 after task 10.8, so the allowance of decision 34 (a) is gone; task 15 has nothing left to remove here."""
    assert max(report(run, "grapple_cap")) <= LIMIT
@emulator
def test_the_load_frames_are_reported(run):
    assert report(run, "load")                                            # outside the limit (Room loads, Fade_Transitions, scrolls)

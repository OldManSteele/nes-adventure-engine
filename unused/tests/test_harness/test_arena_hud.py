"""Task 10.7 part D2, changed in task 13.1 part H and task 13A.12 part C2 (two digits or blank, no infinity; the flash-phase test): the Weapon_Meter of the arena (`nesbuild build games/arena --arena`; engine/src/hud_a.s, the same code as the --hud ROM; hud.yaml weapon_meter at tile row 2,
columns 19 to 20, at the right end of the status line of playtest.c). Before part H this was the weapon field of the status line (a 4 letter name, three digits, NO AMMO).
One emulator run (test_harness/lua/arena_hud.lua) collects a rounds weapon, a use-limited one, a time-limited one and Item_Ammo weapons through the pickup path, fires them down to zero and cycles with SELECT; after each step
it records the weapon state, the 27 Tiles of the status line as the PPU shows them (nametable $2042) and palette 3 colour 1 ($3F0D); around the empty press it records that colour every frame. The meter
is a pure function of the weapon state, so the expected Tiles come from the shared model of the --hud tests (harness/hud_model.py: shows, meter_tiles) given the arena's own weapons.yaml and hud.yaml.
The Ammo_Warning (R45.15) flashes palette 3 colour 1 between normal_color and highlight_color. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.hud_model import meter_tiles, shows
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
LUA = (HARNESS_DIR / "lua" / "arena_hud.lua").read_text()
emulator = pytest.mark.emulator
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
HUD = yaml.safe_load((ARENA / "config" / "hud.yaml").read_text())
TEMPS = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])
SPECIALS = WEAPONS["special_items"]
METER = HUD["elements"]["weapon_meter"]
NORMAL, HIGHLIGHT = METER["normal_color"], METER["highlight_color"]
INTERVAL = METER.get("flash_interval_frames", 4)
FLASH_FRAMES = METER.get("flash_frames", 30)
NONE = 0xFF
LINE_X = 2                                                      # the status line starts at tile column 2 of row 2 (nametable $2042)
FIELD, FIELD_LEN = METER["x"] - LINE_X, METER["width"]          # the meter's offset in the 27 Tiles of the line
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_hud")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=280, allow_lag=True)       # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def step(run, name):
    state, tiles, colour = run.info["s_" + name].split("|")
    sel, typ, val, a0, a1, warn, room = (int(v) for v in state.split(","))
    line = [int(t) for t in tiles.split(",")]
    return {"sel": sel, "type": typ, "val": val, "ammo": [a0, a1], "warn": warn, "room": room, "line": line, "colour": int(colour), "field": line[FIELD:FIELD + FIELD_LEN]}
def model(s):
    """The meter's Tiles from the weapon state alone (R23.2: the selected Special_Item, else the Temporary_Weapon, else the Main_Weapon; R45.4)."""
    kind, value = shows(s, SPECIALS, TEMPS)
    return meter_tiles(kind, value, HUD)
def digits(*values):
    return [METER["tile"] + v for v in values]
def padded(tiles):
    return (tiles + [0] * FIELD_LEN)[:FIELD_LEN]
BLANK = [0] * FIELD_LEN                                          # the Main_Weapon (melee) and a Special_Item without Item_Ammo: two space Tiles (13A.12; no infinity symbol)
ALL = ("init rapid rapid_later buck10 buck9 buck8 buck7 buck6 buck5 buck4 buck3 buck2 buck1 buck0 main timed timed_later dyn_held dyn_sel dyn2 dyn1 dyn0 warn warn_over pick_held cycle1 cycle2 cycle0").split()
@emulator
@pytest.mark.parametrize("name", ALL)
def test_the_meter_is_the_function_of_the_weapon_state_at_every_step(run, name):
    s = step(run, name)
    assert s["field"] == model(s), (name, s)
@emulator
def test_the_main_weapon_shows_a_blank_meter(run):
    assert step(run, "init")["field"] == BLANK
    s = step(run, "main")
    assert s["type"] == NONE and s["field"] == BLANK and s["warn"] == 0          # fired the Main_Weapon: nothing counted, no warning
@emulator
def test_the_rest_of_the_status_line_is_unchanged_and_inside_the_hud_safe_area(run):
    s = step(run, "init")
    text = "".join(chr(t + 32) for t in s["line"])
    assert text[:6] == "GROUND"                                                        # the state name is the first field
    assert text[7] == "H" and text[8:11].isdigit() and text[12] == "V" and text[16] == " "
    assert len(text) == 27 and FIELD + FIELD_LEN <= 28                                  # the HUD_Safe_Area line is 28 Tiles wide
    assert s["line"][FIELD + FIELD_LEN:] == [0] * (27 - FIELD - FIELD_LEN)              # the Tiles after the meter stay spaces
@emulator
def test_rapid_fire_shows_its_rounds_and_they_do_not_run_with_the_time(run):
    a, b = step(run, "rapid"), step(run, "rapid_later")
    assert a["type"] == [w["name"] for w in TEMPS].index("rapid_fire") and a["val"] == 30 and a["field"] == padded(digits(3, 0))        # task 13A.7: 30 rounds, not seconds
    assert b["field"] == a["field"] and b["val"] == 30
@emulator
def test_a_time_limited_weapon_shows_its_seconds_and_counts_down(run):
    a, b = step(run, "timed"), step(run, "timed_later")
    assert a["field"] == padded(digits(2, 0)) and b["field"][0] == METER["tile"] + 1
    assert b["field"][1] - METER["tile"] <= 8 and b["field"] != a["field"]                # at most 18 seconds (the tens digit is 1) and fewer than at the start
@emulator
def test_a_use_limited_weapon_counts_its_uses_down_to_the_main_weapon(run):
    assert [step(run, f"buck{k}")["field"] for k in range(9, 0, -1)] == [padded(digits(k)) for k in range(9, 0, -1)]
    assert step(run, "buck10")["field"] == padded(digits(1, 0))
    last = step(run, "buck0")
    assert last["type"] == NONE and last["field"] == BLANK                           # the last use removes the Temporary_Weapon
@emulator
def test_item_ammo_counts_down_and_the_empty_press_flashes_the_meter(run):
    assert step(run, "dyn_held")["field"] == BLANK and step(run, "dyn_sel")["field"] == padded(digits(3))
    assert [step(run, f"dyn{k}")["field"] for k in (2, 1, 0)] == [padded(digits(k)) for k in (2, 1, 0)]
    w = step(run, "warn")
    assert w["warn"] > 0 and w["sel"] == 0 and w["field"] == BLANK                   # Ammo_Warning: the cycle falls back to position 0, the meter shows the Main_Weapon and flashes
    o = step(run, "warn_over")
    assert o["warn"] == 0 and o["field"] == BLANK and o["colour"] == NORMAL
@emulator
def test_the_ammo_warning_flashes_palette_3_colour_1_between_the_two_colours_and_ends_normal(run):
    series = [int(v) for v in run.info["f_warn"].split(",")]
    assert set(series) == {NORMAL, HIGHLIGHT} and series[-1] == NORMAL
    first = next(i for i, v in enumerate(series) if v == HIGHLIGHT)
    assert all(v == NORMAL for v in series[:first])
    runs, k = [], first
    while k < len(series):                                                              # the runs of equal colours from the first highlight
        n = 1
        while k + n < len(series) and series[k + n] == series[k]:
            n += 1
        runs.append((series[k], n))
        k += n
    assert runs[0][0] == HIGHLIGHT and runs[-1][0] == NORMAL
    assert all(n == INTERVAL for _, n in runs[:-1][:4]), runs                           # a phase lasts flash_interval_frames frames (the first ones, before the flash ends)
    flashing = sum(n for _, n in runs[:-1])
    assert FLASH_FRAMES - 2 * INTERVAL <= flashing <= FLASH_FRAMES + 2 * INTERVAL, runs        # about flash_frames frames in all
@emulator
def test_select_cycles_through_the_special_items_and_back(run):
    assert step(run, "pick_held")["field"] == BLANK
    assert [step(run, n)["field"] for n in ("cycle1", "cycle2", "cycle0")] == [padded(digits(0)), padded(digits(2)), BLANK]       # dynamite with 0 left, the melee_special with 2, the Main_Weapon

@emulator
@pytest.mark.parametrize("k", range(4))
def test_the_meter_updates_during_an_ammo_warning_flash(run, k):
    """Carried item of 13A.7 (decision 6 of weapon-removals-13a.md): a weapon change during the flash shows within the flash, in every phase of playtest_frames & 3."""
    before, after = step(run, f"fl{k}a"), step(run, f"fl{k}b")
    assert before["warn"] > 0 and after["warn"] > 0, (before, after)                    # both snaps are inside the flash
    assert before["field"] == BLANK and after["type"] != NONE and after["val"] == 30
    assert after["field"] == padded(digits(3, 0)), after                                # the rapid_fire rounds written during the flash are on the screen
@emulator
def test_the_four_flash_rounds_cover_the_four_phases(run):
    assert sorted(int(run.info[f"ph_fl{k}"]) for k in range(4)) == [0, 1, 2, 3]       # the phase of the first flash frame of each round

"""Task 13.1 part D: the Weapon_Meter of the --hud ROM (`nesbuild build games/hud_demo --hud`; engine/src/hud_a.s, hud.c, weapon.s linked in; R45.4, R45.13, R45.15 digits, R23.14).
One emulator run (test_harness/lua/hud_meter.lua, with scroll_check.lua before it) drives the demo with the test controls (START steps the test action, B does it, SELECT is wpn_select) and records
the nametable Tiles of rows 2 and 3 together with the weapon state. The expected Tiles come from a model that does not use the Engine's method: it takes the weapon state that the run read
(wpn_sel, Temporary_Weapon type and value, Item_Ammo), the Weapon kinds of config/weapons.yaml (a Temporary_Weapon with `seconds` is timed, a Special_Item with `item_ammo_max` has Item_Ammo)
and the meter element of config/hud.yaml, decides what the Weapon_Meter shows (blank, uses, seconds rounded up, Item_Ammo), writes the number with Python's own decimal conversion, left
aligned in the element's width (two digits since task 13A.12) with the space Tile after it, and uses the meter's 10 own Tiles (digit d = `tile` + d); a blank meter is two space Tiles (the Main_Weapon, a
Special_Item without Item_Ammo; the infinity Tile is gone). The weapon icon (2 x 2) and the PLAYER label come from the model of harness/hud_model.py. The Health bar and the name are the C2 model
(test_hud_name_health.py). Also: the PPU buffer never holds more than its 125 bytes and the HUD queues at most 40 units on every frame; the cycles of hud_update inside the design 3.4 HUD row (800).
Needs cc65 and Mesen like the other harness tests. Long tests: none (one run of about 3 minutes)."""
from pathlib import Path
import pytest
import yaml
from test_hud_name_health import HARNESS_DIR, HUD, HUD_DEMO, HUD_ROW_CYCLES, HUD_UNITS_CAP, MAX_HEALTH, RING_CAP, build_and_run, expected, icon_extra
from harness.hud_model import meter_tiles, shows, weapon_extra     # noqa: F401  (moved to harness/hud_model.py in part G)
emulator = pytest.mark.emulator
WEAPONS = yaml.safe_load((HUD_DEMO / "config" / "weapons.yaml").read_text())
TEMPORARY = sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"])      # the rows of temp_weapon_table are in name order (weapons.py); the Special_Items stay in file order
METER = HUD["elements"]["weapon_meter"]
TILE0 = METER["tile"]
WIDTH = METER["width"]
INDEX = (METER["y"] - 2) * 32 + METER["x"]              # the first Tile of the meter in rows 2 and 3 (64 Tiles)
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    return build_and_run(tmp_path_factory.mktemp("hud_meter"), HUD_DEMO, (HARNESS_DIR / "lua" / "hud_meter.lua").read_text(), 280)
def state_of(run, key):
    head, tiles = run.info["s_" + key].split("|")
    v = [int(x) for x in head.split(",")]
    return {"sel": v[0], "type": v[1], "val": v[2], "ammo": v[3:9], "mask": v[9] | v[10] << 8}, [int(t) for t in tiles.split(",")]
def check(run, key):
    state, tiles = state_of(run, key)
    kind, value = shows(state)
    want = expected(MAX_HEALTH, MAX_HEALTH, extra={**weapon_extra(state), **icon_extra(state["mask"], state["sel"]), INDEX: meter_tiles(kind, value)})      # the weapon icon of the equipped weapon, the key icons of the Ability_Mask
    assert tiles == want, (key, state, kind, value)
    return state, kind, value
def test_the_model_itself():
    assert meter_tiles("uses", 0) == [TILE0, 0]
    assert meter_tiles("uses", 9) == [TILE0 + 9, 0]
    assert meter_tiles("uses", 25) == [TILE0 + 2, TILE0 + 5]
    assert meter_tiles("blank", None) == [0, 0]
@emulator
def test_new_game_shows_a_blank_meter_and_the_main_weapon_icon_drawn_by_the_room_load(run):
    state, kind, value = check(run, "boot")
    assert state["type"] == 0xFF and state["sel"] == 0 and kind == "blank"
    _s, tiles = state_of(run, "boot")
    assert tiles[INDEX: INDEX + WIDTH] == [0] * WIDTH                       # the infinity symbol is gone: the Main_Weapon has a blank meter
    assert run.info["boot_dirty"] == "0"                                    # drawn by the Room load itself
@emulator
def test_a_use_limited_temporary_weapon_shows_its_uses_and_counts_down_on_shots(run):
    state, kind, value = check(run, "uses10")
    assert (kind, value) == ("uses", 10) and run.info["a_uses10"] == "3"
    assert [check(run, f"shot{i}")[2] for i in (1, 2, 3)] == [9, 8, 7]      # the attack gate spends one use for each B press of the fire action
    assert run.info["a_shot1"] == "6"
@emulator
@pytest.mark.parametrize("value", [0, 9, 10, 99, 7])
def test_uses_of_one_and_two_digits_are_left_aligned_with_the_rest_cleared(run, value):
    state, kind, shown = check(run, f"u{value}")
    assert (kind, shown) == ("uses", value)
    _s, tiles = state_of(run, f"u{value}")
    assert tiles[INDEX: INDEX + WIDTH] == meter_tiles("uses", value)
    assert tiles[INDEX + len(str(value)): INDEX + WIDTH] == [0] * (WIDTH - len(str(value)))
@emulator
def test_a_timed_temporary_weapon_shows_its_seconds_and_counts_down_with_the_frames(run):
    pick, kind, seconds = check(run, "t_pick")
    assert kind == "seconds" and seconds == 20 and pick["val"] & 0x7FFF > 1100
    later, _k, s100 = check(run, "t_100")
    last, _k, s250 = check(run, "t_250")
    frame = {k: int(run.info["n_" + k]) for k in ("t_pick", "t_100", "t_250")}
    assert (pick["val"] & 0x7FFF) - (later["val"] & 0x7FFF) == frame["t_100"] - frame["t_pick"]      # the weapon's frame counter runs once a frame, no frame lost
    assert (pick["val"] & 0x7FFF) - (last["val"] & 0x7FFF) == frame["t_250"] - frame["t_pick"]
    assert seconds > s100 > s250 and s100 in (18, 19) and s250 in (15, 16)
@emulator
@pytest.mark.parametrize("frames,seconds", [(30, 1), (510, 9), (570, 10), (5910, 99), (3030, 51)])
def test_seconds_are_rounded_up_and_have_up_to_two_digits(run, frames, seconds):
    state, kind, shown = check(run, f"f{frames}")
    assert (kind, shown) == ("seconds", seconds), state
@emulator
def test_an_expired_temporary_weapon_goes_back_to_the_blank_meter_of_the_main_weapon(run):
    state, kind, _v = check(run, "expired")
    assert state["type"] == 0xFF and kind == "blank"
@emulator
def test_a_special_item_with_item_ammo_shows_its_ammo_and_counts_down_on_shots(run):
    held, kind, _v = check(run, "ammo_held")
    assert kind == "blank" and held["sel"] == 0 and held["ammo"][0] == 3         # picked up, not yet selected: the Main_Weapon is equipped
    assert [check(run, f"ammo{i}")[2] for i in (3, 2, 1, 0)] == [3, 2, 1, 0]
    assert check(run, "ammo3")[0]["sel"] == 1 and check(run, "ammo3")[1] == "ammo"
@emulator
@pytest.mark.parametrize("value", [9, 10, 99, 0, 5])
def test_item_ammo_values_of_one_and_two_digits(run, value):
    state, kind, shown = check(run, f"m{value}")
    assert (kind, shown) == ("ammo", value) and state["sel"] == 1
@emulator
def test_a_special_item_without_item_ammo_shows_a_blank_meter_and_select_cycles_back(run):
    state, kind, _v = check(run, "noammo_item")
    assert state["sel"] == 2 and kind == "blank"
    _s, tiles = state_of(run, "noammo_item")
    assert tiles[INDEX: INDEX + WIDTH] == [0] * WIDTH                       # no infinity symbol for a Special_Item without Item_Ammo
    state, kind, _v = check(run, "sel_back")
    assert state["sel"] == 0 and kind == "blank"
@emulator
def test_select_cycles_the_meter_through_the_temporary_weapon_and_the_special_items(run):
    kinds = [check(run, f"cyc{i}") for i in range(4)]
    assert [s["sel"] for s, _k, _v in kinds] == [0, 1, 2, 0]
    assert [(k, v) for _s, k, v in kinds] == [("uses", 10), ("ammo", 5), ("blank", None), ("uses", 10)]
@emulator
def test_the_whole_band_is_redrawn_after_a_fade_and_never_changes_during_it(run):
    assert int(run.info["fade_frames"]) > 30
    assert int(run.info["fade_distinct"]) == 1
    fade = [int(t) for t in run.info["fade_rows"].split(",")]
    held, _t = state_of(run, "cellar")
    assert fade == expected(MAX_HEALTH, MAX_HEALTH, extra={**weapon_extra(held), **icon_extra(held["mask"], held["sel"]), INDEX: meter_tiles("uses", 7)})
    assert check(run, "cellar")[2] == 7
    assert check(run, "yard_back")[2] == 7
@emulator
def test_a_meter_entry_that_wraps_the_end_of_the_ring_is_drawn_whole(run):
    assert [check(run, f"wrap{i}")[2] for i in (1, 2, 3)] == [91, 92, 93]
@emulator
def test_a_meter_that_does_not_fit_the_ring_stays_dirty_for_the_next_frame(run):
    assert run.info["squeeze_dirty"] == "8" and run.info["squeeze_units"] == "0"       # the Weapon_Meter bit stays set, no units spent
    assert check(run, "after_squeeze")[2] == 42
@emulator
def test_the_ppu_buffer_and_the_hud_units_stay_inside_their_caps(run):
    assert int(run.info["frames"]) >= 600
    assert int(run.info["max_ring"]) <= RING_CAP
    assert 0 < int(run.info["max_units"]) <= HUD_UNITS_CAP
    assert int(run.info["max_nmi_bytes"]) <= 80 - 6
    frames, checked, intro = (int(run.info[k]) for k in ("frames", "sc_frames", "intro_frames"))
    assert checked + intro >= frames - 31
@emulator
def test_the_meter_redraw_and_the_steady_frame_are_inside_the_design_hud_row(run):
    kinds = ("steady_inf", "steady_uses", "steady_timed", "meter", "meter_timed", "meter_ammo")
    cyc = {k: int(run.info["cyc_" + k]) for k in kinds}
    print("hud_update cycles (jsr and rts included, worst clean sample):", cyc, {k: run.info["n_" + k] for k in kinds})
    for k in kinds:
        assert int(run.info["n_" + k]) >= 3, k                                  # samples without an interrupt inside hud_update
        assert cyc[k] <= HUD_ROW_CYCLES, k                                       # design 3.4 "HUD build": 800 cycles
    assert cyc["steady_inf"] <= 100                                              # as the C2 steady frame (the Main_Weapon: a blank meter)
    assert cyc["steady_inf"] <= cyc["steady_uses"] <= cyc["steady_timed"] < cyc["meter"]

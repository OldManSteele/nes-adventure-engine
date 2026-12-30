"""Task 13A.12 part C1: the redesigned HUD of the --hud ROMs (R45.1 to R45.8, R45.22; docs/maintainer-notes/task-13a/13A.12-plan.md). Three emulator runs, each with its own Lua route:
1. games/hud_demo (test_harness/lua/hud_redesign.lua): the weapon icon (2 x 2 Tiles, first, +1, +16, +17) follows the equipped weapon (the Main_Weapon, a picked up Temporary_Weapon, the selected Special_Item) and returns
   when the Temporary_Weapon is used up or runs out, the Special_Item is deselected (SELECT, Ammo_Warning); the two digit Weapon_Meter follows the rounds (uses, Item_Ammo, seconds), left aligned, blank for the Main_Weapon and
   for a Special_Item without Item_Ammo; the Canteen (Ability 10, a key item) draws its icon at its x, y when a real ability_grant gives it and keeps it through a death and the respawn; the PLAYER label is there on every sample;
   the lag counter goes up only in the frames of the boot's Room load.
2. games/hud_boss (--hud --boss-probe; test_harness/lua/hud_redesign_boss.lua): the BOSS label (row 3, columns 6 to 9, Tiles 112 to 115) and the Boss bar are drawn only while a Boss is active.
3. The two melee knife projects of test_knife_reach.py as --hud fixtures (that test builds a boss ROM without the HUD, so its fixtures cannot show a meter): the weapons.yaml and the Main_Weapon of each overlay in a copy of
   games/hud_demo with a weapon_icons row for every weapon; the Weapon_Meter is blank (two space Tiles) for the melee Main_Weapon, also after swings (test_harness/lua/hud_redesign_melee.lua).
The expected Tiles come from harness/hud_model.py, which does not use the Engine's method. Needs cc65 and Mesen like the other harness tests. Long tests: none (about 1 minute)."""
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from harness.hud_model import GAME_ID, HUD, HUD_DEMO, SPECIAL_ITEMS, TEMPORARY, ABILITY_IDS, boss_extra, expected, icon_extra, label_tiles, meter_index, meter_tiles, shows, weapon_extra, weapon_first, weapon_tiles
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
emulator = pytest.mark.emulator
MAX_HEALTH = yaml.safe_load((HUD_DEMO / "config" / "starting_state.yaml").read_text())["max_health"]
DEAD = 6
NONE = 0xFF
E = HUD["elements"]
CANTEEN = next(i for i in HUD["icons"] if i["ability"] == "Canteen")
CANTEEN_BIT = 1 << ABILITY_IDS["Canteen"]
# ---- helpers
def run_lua(root, project, lua, *, game_id, boss=False, prelude="", timeout_s=250):
    assert build_project(project, root / "build", hud=True, boss=boss) == 0
    out = root / "build" / f"{project.name}-hud"
    result = run_rom(out / f"{game_id}-hud.nes", load_symbols(out / f"{game_id}-hud.lbl"), prelude + (HARNESS_DIR / "lua" / lua).read_text(), timeout_s=timeout_s, allow_lag=True)     # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def lag_frames(run):
    return [int(v) for v in run.info["lag_frames"].split(",") if v]
def state_of(run, key):
    head, tiles = run.info["s_" + key].split("|")
    v = [int(x) for x in head.split(",")]
    return {"health": v[0], "max": v[1], "sel": v[2], "type": v[3], "val": v[4], "ammo": v[5:11], "mask": v[11] | v[12] << 8, "ph_state": v[13]}, [int(t) for t in tiles.split(",")]
def at(tiles, element):
    i = (element["y"] - 2) * 32 + element["x"]
    return tiles[i: i + element["width"]]
def weapon_icon_of(tiles):
    w = E["weapon_icon"]
    i = (w["y"] - 2) * 32 + w["x"]
    return [tiles[i: i + 2], tiles[i + 32: i + 34]]
def digits(tiles):
    return tiles[meter_index(): meter_index() + E["weapon_meter"]["width"]]
def icon(name):
    return [list(row) for row in weapon_tiles(weapon_first(name))]
def check(run, key):
    """The whole rows 2 and 3 equal the model for the state of the ROM at the sample (the weapon icon, the meter, the PLAYER label, the key icons); returns the state, the Tiles and what the meter shows."""
    state, tiles = state_of(run, key)
    kind, value = shows(state)
    want = expected(state["health"], state["max"], extra={**weapon_extra(state), **icon_extra(state["mask"], state["sel"]), meter_index(): meter_tiles(kind, value)})
    assert tiles == want, (key, state, kind, value)
    assert at(tiles, E["player_label"]) == label_tiles(E["player_label"]), key                # PLAYER on every sample
    return state, tiles, kind, value
D0 = E["weapon_meter"]["tile"]
# ---- 1. the HUD demo
@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    return run_lua(tmp_path_factory.mktemp("hud_redesign"), HUD_DEMO, "hud_redesign.lua", game_id=GAME_ID)
def test_the_model_itself():
    assert weapon_tiles(80) == ([80, 81], [96, 97]) and weapon_tiles(88) == ([88, 89], [104, 105])
    assert meter_tiles("uses", 7) == [D0 + 7, 0] and meter_tiles("seconds", 20) == [D0 + 2, D0] and meter_tiles("blank", None) == [0, 0]
    assert label_tiles(E["player_label"]) == [106, 107, 108, 109, 110, 111]
    assert E["weapon_icon"]["width"] == 2 and E["weapon_icon"]["height"] == 2
    assert [weapon_first(n) for n in ("short_blade", "buckshot", "timed_burst", "dynamite_blast", "lasso")] == [80, 82, 84, 86, 88]
@emulator
def test_the_boot_shows_the_main_weapons_icon_a_blank_meter_the_player_label_and_no_key_icon(demo):
    state, tiles, kind, _v = check(demo, "boot")
    assert kind == "blank" and digits(tiles) == [0, 0]
    assert weapon_icon_of(tiles) == icon("short_blade") == [[80, 81], [96, 97]]
    assert state["mask"] & CANTEEN_BIT == 0 and tiles[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == 0           # row 2: the band's own background
@emulator
def test_the_weapon_icon_follows_a_picked_up_temporary_weapon_and_returns_when_it_is_used_up(demo):
    state, tiles, kind, value = check(demo, "uses10")
    assert state["type"] != NONE and (kind, value) == ("uses", 10) and weapon_icon_of(tiles) == icon("buckshot")
    assert digits(tiles) == [D0 + 1, D0 + 0]
    _s, tiles, kind, value = check(demo, "uses1")
    assert (kind, value) == ("uses", 1) and weapon_icon_of(tiles) == icon("buckshot")
    state, tiles, kind, _v = check(demo, "uses_gone")                                                   # the last use removes the Temporary_Weapon
    assert state["type"] == NONE and kind == "blank" and weapon_icon_of(tiles) == icon("short_blade") and digits(tiles) == [0, 0]
@emulator
def test_the_weapon_icon_follows_a_timed_temporary_weapon_and_returns_when_the_time_is_up(demo):
    state, tiles, kind, value = check(demo, "timed")
    assert (kind, value) == ("seconds", 20) and weapon_icon_of(tiles) == icon("timed_burst") and digits(tiles) == [D0 + 2, D0]
    state, tiles, kind, _v = check(demo, "timed_gone")
    assert state["type"] == NONE and kind == "blank" and weapon_icon_of(tiles) == icon("short_blade")
@emulator
def test_the_digits_follow_the_rounds_two_digits_and_one_digit_left_aligned(demo):
    _s, tiles, _k, _v = check(demo, "shot1")
    assert digits(tiles) == [D0 + 9, 0]                                                                 # 10 uses, one shot: 9, one digit left aligned, the second Tile blank
    _s, tiles, _k, _v = check(demo, "uses25")
    assert digits(tiles) == [D0 + 2, D0 + 5]
    _s, tiles, _k, _v = check(demo, "uses1")
    assert digits(tiles) == [D0 + 1, 0]
@emulator
def test_a_picked_up_special_item_is_not_shown_until_selected_then_its_icon_and_item_ammo_show_and_the_ammo_counts_down(demo):
    state, tiles, kind, _v = check(demo, "ammo_held")
    assert state["sel"] == 0 and state["ammo"][0] == 3 and kind == "blank" and weapon_icon_of(tiles) == icon("short_blade")
    state, tiles, kind, value = check(demo, "ammo_sel")
    assert state["sel"] == 1 and (kind, value) == ("ammo", 3) and weapon_icon_of(tiles) == icon("dynamite_blast") and digits(tiles) == [D0 + 3, 0]
    for left in (2, 1, 0):
        state, tiles, kind, value = check(demo, f"ammo{left}")
        assert (kind, value) == ("ammo", left) and digits(tiles) == [D0 + left, 0] and weapon_icon_of(tiles) == icon("dynamite_blast")
@emulator
def test_the_ammo_warning_deselects_the_special_item_and_the_icon_returns_to_the_main_weapon(demo):
    state, tiles, kind, _v = check(demo, "ammo_warn")
    assert state["sel"] == 0 and kind == "blank" and weapon_icon_of(tiles) == icon("short_blade") and digits(tiles) == [0, 0]
@emulator
def test_a_special_item_without_item_ammo_shows_its_icon_and_a_blank_meter_and_select_cycles_back(demo):
    seen = []
    for key in ("sel_a", "sel_b", "sel_c"):
        state, tiles, kind, _v = check(demo, key)
        seen.append((state["sel"], kind, weapon_icon_of(tiles)))
    assert seen[0][0] == 1 and seen[0][1] == "ammo"                                                     # SELECT from the Main_Weapon: the first Special_Item (with Item_Ammo, 0 left)
    assert seen[1] == (2, "blank", icon("lasso"))                                                       # the Special_Item without Item_Ammo
    assert seen[2][0] == 0 and seen[2][1] == "blank" and seen[2][2] == icon("short_blade")
@emulator
def test_the_selected_special_item_wins_over_the_temporary_weapon_and_deselecting_shows_the_temporary_weapon_again(demo):
    state, tiles, kind, value = check(demo, "bag_sel1")
    assert state["type"] != NONE and state["sel"] == 1 and weapon_icon_of(tiles) == icon("dynamite_blast") and kind == "ammo"
    state, tiles, kind, value = check(demo, "bag_sel2")
    assert state["type"] != NONE and state["sel"] == 2 and weapon_icon_of(tiles) == icon("lasso") and kind == "blank"
    state, tiles, kind, value = check(demo, "bag_sel0")
    assert state["type"] != NONE and state["sel"] == 0 and weapon_icon_of(tiles) == icon("buckshot") and kind == "uses" and digits(tiles) == [D0 + 1, D0 + 0]
@emulator
def test_the_key_icon_appears_at_its_position_when_the_canteen_is_granted(demo):
    _s, before, _k, _v = check(demo, "bag_sel0")
    state, tiles, _k, _v = check(demo, "canteen")
    assert state["mask"] & CANTEEN_BIT and before[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == 0
    assert tiles[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == CANTEEN["tile"] == 116
    assert CANTEEN["width"] == 1 and CANTEEN["height"] == 1 and (CANTEEN["x"], CANTEEN["y"]) == (23, 2)
@emulator
def test_the_key_icon_stays_while_dead_and_after_the_respawn_and_the_temporary_weapon_goes(demo):
    dead, tiles, _k, _v = check(demo, "dead")
    assert dead["ph_state"] == DEAD and dead["health"] == 0 and dead["type"] != NONE                    # still held while dead (R23.31 happens at the respawn)
    assert tiles[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == CANTEEN["tile"]
    back, tiles, kind, _v = check(demo, "respawn")
    assert back["ph_state"] != DEAD and back["health"] > 0 and back["mask"] & CANTEEN_BIT
    assert tiles[(CANTEEN["y"] - 2) * 32 + CANTEEN["x"]] == CANTEEN["tile"]                            # the Ability stays through the death
    assert back["type"] == NONE and kind == "blank" and weapon_icon_of(tiles) == icon("short_blade")  # the respawn removed the Temporary_Weapon (wpn_death)
@emulator
def test_no_frame_lags_outside_the_boots_room_load_in_the_demo_session(demo):
    lags = lag_frames(demo)
    print("lag frames of the demo session:", lags, "of", demo.info["frames"])
    assert len(lags) <= 1 and all(f < 30 for f in lags)                                                 # only the boot's Room load; no HUD update, grant, pickup, death or respawn lags
# ---- 2. the Boss label and the Boss bar
BOSS_PROJECT = REPO / "games" / "hud_boss"
BOSS_HUD = yaml.safe_load((BOSS_PROJECT / "config" / "hud.yaml").read_text())
BOSS_MAX = yaml.safe_load((BOSS_PROJECT / "config" / "bosses.yaml").read_text())["bosses"][0]["health"]
YARD = 1                                                                                                   # Room indices of games/hud_boss (areas.yaml order): annex 0 (the Boss Room), yard 1
@pytest.fixture(scope="module")
def boss(tmp_path_factory):
    return run_lua(tmp_path_factory.mktemp("hud_redesign_boss"), BOSS_PROJECT, "hud_redesign_boss.lua", game_id="hud_boss", boss=True, prelude=f"local YARD = {YARD}\n")
def boss_rows(run, key):
    head, tiles = run.info["s_" + key].split("|")
    state, health, php, pmax = (int(v) for v in head.split(","))
    return state, health, php, pmax, [int(t) for t in tiles.split(",")]
BL, BB = BOSS_HUD["elements"]["boss_label"], BOSS_HUD["elements"]["boss_health_bar"]
def boss_cells(tiles):
    return tiles[(BL["y"] - 2) * 32 + BL["x"]: (BL["y"] - 2) * 32 + BL["x"] + BL["width"]], tiles[(BB["y"] - 2) * 32 + BB["x"]: (BB["y"] - 2) * 32 + BB["x"] + BB["width"]]
def stripes(x, n):
    return [0x7E + ((x + i) & 1) for i in range(n)]
@emulator
def test_the_boss_label_is_row_3_columns_6_to_9_with_tiles_112_to_115_and_the_bar_is_drawn_during_the_fight(boss):
    assert (BL["x"], BL["y"], BL["width"], BL["tile"]) == (6, 3, 4, 112)
    state, health, php, pmax, tiles = boss_rows(boss, "fight")
    assert state != 0 and health == BOSS_MAX
    label, bar = boss_cells(tiles)
    assert label == [112, 113, 114, 115] == label_tiles(BL) and bar == [BB["tile"]] * BB["width"]
    assert tiles == expected(php, pmax, hud=BOSS_HUD, boss=(health, BOSS_MAX))
@emulator
@pytest.mark.parametrize("key,value", [("h13", 13), ("h1", 1)])
def test_the_boss_bar_follows_the_boss_health_while_the_label_stays(boss, key, value):
    state, health, php, pmax, tiles = boss_rows(boss, key)
    assert state != 0 and health == value
    label, bar = boss_cells(tiles)
    assert label == label_tiles(BL) and bar == boss_extra(value, BOSS_MAX, BOSS_HUD)[(BB["y"] - 2) * 32 + BB["x"]]
    assert tiles == expected(php, pmax, hud=BOSS_HUD, boss=(value, BOSS_MAX))
@emulator
@pytest.mark.parametrize("key", ["defeated", "yard"])
def test_the_boss_label_and_bar_are_gone_when_there_is_no_boss_and_the_band_shows_the_stripes(boss, key):
    state, health, php, pmax, tiles = boss_rows(boss, key)
    assert state == 0
    label, bar = boss_cells(tiles)
    assert label == stripes(BL["x"], BL["width"]) and bar == stripes(BB["x"], BB["width"])             # row 3, the band's own background
    assert tiles == expected(php, pmax, hud=BOSS_HUD)
@emulator
def test_no_frame_lags_outside_the_boots_room_load_in_the_boss_session(boss):
    lags = lag_frames(boss)
    print("lag frames of the boss session:", lags)
    assert len(lags) <= 1 and all(f < 30 for f in lags)
# ---- 3. the melee Main_Weapon fixtures: a blank Weapon_Meter
KNIFE_OVERLAYS = REPO / "test_harness" / "fixtures" / "knife_projects"
ICON_TILES = [80, 82, 84, 86, 88]
def knife_project(root, name):
    """A copy of games/hud_demo (directory name hud_demo, so that the ROM is hud_demo-hud.nes) with the weapons.yaml and the Main_Weapon of a knife overlay and a weapon_icons row for every weapon of it."""
    game = root / "hud_demo"
    shutil.copytree(HUD_DEMO, game)
    shutil.copyfile(KNIFE_OVERLAYS / name / "weapons.yaml", game / "config" / "weapons.yaml")
    start = yaml.safe_load((KNIFE_OVERLAYS / name / "starting_state.yaml").read_text())["main_weapon"]
    state = yaml.safe_load((game / "config" / "starting_state.yaml").read_text())
    state["main_weapon"] = start
    (game / "config" / "starting_state.yaml").write_text(yaml.safe_dump(state, sort_keys=False))
    weapons = yaml.safe_load((game / "config" / "weapons.yaml").read_text())
    names = [w["name"] for w in weapons["main_weapons"]] + [w["name"] for w in weapons["temporary_weapons"]] + [w["name"] for w in weapons["special_items"]]
    hud = yaml.safe_load((game / "config" / "hud.yaml").read_text())
    hud["weapon_icons"] = [{"weapon": n, "tile": ICON_TILES[i % len(ICON_TILES)]} for i, n in enumerate(names)]
    (game / "config" / "hud.yaml").write_text(yaml.safe_dump(hud, sort_keys=False))
    return game, sorted(w["name"] for w in weapons["main_weapons"]), hud
@pytest.fixture(scope="module", params=["western_knives", "dagger_pair"])
def melee(request, tmp_path_factory):
    root = tmp_path_factory.mktemp(request.param)
    game, mains, hud = knife_project(root, request.param)
    return run_lua(root, game, "hud_redesign_melee.lua", game_id=GAME_ID), mains, hud
@emulator
def test_the_weapon_meter_is_blank_for_a_melee_main_weapon_at_the_boot_and_after_swings(melee):
    run, mains, hud = melee
    tiles_of = lambda key: [int(t) for t in run.info["s_" + key].split("|")[1].split(",")]
    for key in ("boot", "swing1", "swing2", "swing3"):
        head = [int(v) for v in run.info["s_" + key].split("|")[0].split(",")]
        assert head[0] == 0 and head[1] == NONE and head[2] == 0 and head[3] == 0, (key, head)         # wpn_sel 0, no Temporary_Weapon, hud_mk 0 (KIND_BLANK), hud_mv 0
        tiles = tiles_of(key)
        assert tiles[meter_index(hud): meter_index(hud) + 2] == [0, 0], key
        want_icon = weapon_tiles(next(w["tile"] for w in hud["weapon_icons"] if w["weapon"] == mains[0]))      # hud_new_game equips the Main_Weapon row 0 of this ROM
        w = hud["elements"]["weapon_icon"]
        assert [tiles[(w["y"] - 2) * 32 + w["x"]: (w["y"] - 2) * 32 + w["x"] + 2], tiles[(w["y"] - 1) * 32 + w["x"]: (w["y"] - 1) * 32 + w["x"] + 2]] == [list(r) for r in want_icon], key
@emulator
def test_no_frame_lags_outside_the_boots_room_load_in_the_melee_sessions(melee):
    run, _mains, _hud = melee
    lags = lag_frames(run)
    assert len(lags) <= 1 and all(f < 30 for f in lags)

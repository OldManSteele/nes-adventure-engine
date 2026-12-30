"""Task 10.7 part E1: the Rooms of the arena ROM (`nesbuild build games/arena --arena`, games/arena/maps, written by build_tool/scripts/make_arena.py). One emulator run (test_harness/lua/arena_rooms.lua)
puts the Player next to each Doorway and the Door (RAM writes of the position), holds the direction (up for the Door) and records the Room index and the Player position after the load; in the lasso Room
it selects the Lasso (collected in the armory, then SELECT) and presses B twice: the Player is pulled onto the two ledge ends of maps/lasso.json (the landing centred on each Grapple_Point, engine fix list item 7) and then walks over the zap
pickup. Expected values come from areas.yaml, the maps and weapons.yaml. Needs cc65 and Mesen like the other harness tests."""
import json
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
ORDER = [r for a in yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]
SPECIALS = [s["name"] for s in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["special_items"]]
GROUNDED, GRAPPLING = 0, 9
LUA = f"local LASSO_SEL = {SPECIALS.index('lasso') + 1}\nlocal GRAPPLING = {GRAPPLING}\n" + (HARNESS_DIR / "lua" / "arena_rooms.lua").read_text()
def landings():
    """Engine fix list item 7: the landing of a Grapple_Point is computed, the hero's standing hitbox (sprites.yaml) centred on the point and its bottom on the point's y."""
    doc = json.loads((ARENA / "maps" / "lasso.json").read_text())
    pts = {o["name"]: (o["x"], o["y"]) for o in doc["layers"][1]["objects"] if o["class"] == "Grapple_Point"}
    hb = next(s for s in yaml.safe_load((ARENA / "config" / "sprites.yaml").read_text())["sprites"] if s["name"] == "hero")["hitbox"]
    return [(pts[n][0] - hb["offset_x"] - hb["width"] // 2, pts[n][1] - hb["offset_y"] - hb["height"]) for n in ("to_ledge", "to_zap")]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_rooms")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=250, allow_lag=True)      # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def at(run, key):
    return tuple(int(v) for v in run.info[key].split(","))
@emulator
@pytest.mark.parametrize("name, room", [("start", "yard"), ("armory", "armory"), ("lasso", "lasso"), ("lasso_back", "armory"), ("yard_back", "yard"), ("range", "range"), ("range_back", "yard"),
                                        ("tower", "tower"), ("tower_back", "yard"), ("cellar", "cellar"), ("cellar_back", "yard")])
def test_each_doorway_and_the_door_leads_to_the_room_that_connections_yaml_names(run, name, room):
    index, x, y = at(run, "r_" + name)
    assert index == ORDER.index(room), (name, index)
@emulator
def test_the_lasso_pulls_the_player_to_the_two_landing_positions(run):
    ledge, zap = landings()
    assert at(run, "g_before")[0] == GROUNDED
    state, x, y = at(run, "g_press")
    assert state == GRAPPLING
    assert at(run, "g_ledge") == (GROUNDED, *ledge)
    state, x, y = at(run, "g_l1_end")
    assert state == GROUNDED and y == ledge[1]                                # standing on L1, at its right end
    assert at(run, "g_press2")[0] == GRAPPLING
    assert at(run, "g_zap_plank") == (GROUNDED, *zap)
@emulator
def test_the_zap_special_pickup_on_the_second_plank_is_collected_by_walking_right(run):
    assert at(run, "zap") == (1,)                                        # the only pickup of the Room: bit 0 of pk_mask
@emulator
def test_the_lasso_and_zap_special_pickups_grant_their_abilities_and_select_reaches_them(run):
    abil = {a["name"]: a["id"] for a in yaml.safe_load((ARENA / "config" / "abilities.yaml").read_text())["abilities"]}
    special = {s["name"]: s for s in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["special_items"]}
    lasso, zap = abil[special["lasso"]["ability"]], abil[special["zap_special"]["ability"]]
    sel, _pk, mask = at(run, "lasso_sel")
    assert sel == SPECIALS.index("lasso") + 1 and mask == 1 << lasso
    mask, sel = at(run, "zap_sel")
    assert mask == (1 << lasso) | (1 << zap) and sel == SPECIALS.index("zap_special") + 1

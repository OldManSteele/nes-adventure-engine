"""Task 10.7 parts C and E1: pickups in the arena ROM (`nesbuild build games/arena --arena`, engine/src/pickup.c, table from games/arena/pickups.txt). One emulator run
(test_harness/lua/arena_pickups.lua) walks yard, armory, yard, armory, yard, range, yard, tower (the Rooms of part E1, maps in games/arena) and puts the Player on the pickups of each Room one
after the other. Expected values come from weapons.yaml (rows, amounts, ammo start values) and pickups.txt, not from an earlier run. The zap_special pickup (lasso Room) is collected in
test_arena_rooms.py after the two pulls. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
ARENA = REPO / "games" / "arena"
LUA = (HARNESS_DIR / "lua" / "arena_pickups.lua").read_text()
emulator = pytest.mark.emulator
FIELDS = "type val sel mask tiles ammo0 ammo1 room loads".split()                 # tiles: the letter Tiles of the drawn pickups, in OAM order, joined by '/' (task 13.3 part F2: the builder draws them behind the other categories)
ORDER = [r for a in yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"] for r in a["rooms"]]      # Room index: yard 0, range 1, tower 2, armory 3, cellar 4, lasso 5
NONE, HIDDEN_Y, TIME_BIT = 0xFF, 0xFF, 0x8000
WEAPONS = yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())
TEMP_ROW = {w["name"]: i for i, w in enumerate(sorted(WEAPONS["temporary_weapons"], key=lambda w: w["name"]))}
TEMP = {w["name"]: w for w in WEAPONS["temporary_weapons"]}
SPECIAL = {s["name"]: s for s in WEAPONS["special_items"]}
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_pickups")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    rom, sym = out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl")
    result = run_rom(rom, sym, LUA, timeout_s=250, allow_lag=True)      # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def step(run, name):
    d = dict(zip(FIELDS, run.info["step_" + name].split(",")))
    d = {k: (int(v) if k != "tiles" else [int(t) for t in v.split("/") if t]) for k, v in d.items()}
    return d
@emulator
def test_a_rounds_weapon_is_collected_equipped_and_its_sprite_disappears(run):
    s = step(run, "rapid")
    assert s["room"] == ORDER.index("armory") and s["type"] == TEMP_ROW["rapid_fire"] and s["sel"] == 0 and s["mask"] == 0b001
    assert s["val"] == 30 and not s["val"] & TIME_BIT and not TEMP["rapid_fire"].get("seconds")       # task 13A.7: rapid fire counts rounds (30 of the pickup), not seconds
    assert sorted(s["tiles"]) == sorted(ord(LETTERS[n]) for n in room_pickups("armory")[1:])      # the collected one is not drawn, the other two are (buckshot, lasso)
@emulator
@pytest.mark.parametrize("name, weapon, amount, mask", [("buck", "buckshot", 10, 0b011)])
def test_use_limited_weapons_replace_the_temporary_weapon_with_their_uses(run, name, weapon, amount, mask):
    s = step(run, name)
    assert (s["type"], s["val"], s["sel"]) == (TEMP_ROW[weapon], amount, 0) and not TEMP[weapon].get("seconds")
    assert s["mask"] == mask                                                                # the pickups collected so far in the Room, in file order
@emulator
def test_a_time_limited_weapon_is_collected_with_its_seconds(run):
    s = step(run, "timed")
    assert s["room"] == ORDER.index("tower") and s["type"] == TEMP_ROW["timed_burst"] and s["sel"] == 0 and s["mask"] == 0b001 and TEMP["timed_burst"].get("seconds") == 20
    assert s["val"] & TIME_BIT and 20 * 60 - 8 <= (s["val"] & ~TIME_BIT) <= 20 * 60       # 20 seconds in frames, a few frames passed
@emulator
def test_a_collected_pickup_does_nothing_a_second_time(run):
    s = step(run, "again")
    assert s["type"] == TEMP_ROW["buckshot"] and s["val"] == 10 and s["mask"] == 0b111      # standing on rapid_fire again: still buckshot, nothing added
@emulator
def test_a_room_load_clears_the_collected_bits_and_the_pickups_are_drawn_again(run):
    y = step(run, "yard_enter")
    assert y["room"] == ORDER.index("yard") and y["mask"] == 0 and y["tiles"] == []           # the yard has no pickup
    a = step(run, "armory_enter")
    assert a["room"] == ORDER.index("armory") and a["mask"] == 0 and len(a["tiles"]) == 3
    r = step(run, "again_rapid")                                                          # collected again after the re-entry: another type replaces the Temporary_Weapon
    assert r["type"] == TEMP_ROW["rapid_fire"] and r["val"] == 30
    assert r["mask"] == 0b001 and len(r["tiles"]) == 2
    assert step(run, "range_enter")["mask"] == 0 and step(run, "tower_enter")["mask"] == 0
@emulator
def test_special_items_give_their_item_ammo_start_value(run):
    d, p, lasso = step(run, "dyn"), step(run, "melee"), step(run, "lasso")
    assert d["room"] == ORDER.index("range") and d["mask"] == 0b001 and d["ammo0"] == SPECIAL["dynamite_blast"]["item_ammo_start"]
    assert p["room"] == ORDER.index("tower") and p["mask"] == 0b11 and p["ammo1"] == SPECIAL["melee_special"]["item_ammo_start"]
    assert lasso["mask"] == 0b111 and lasso["type"] == TEMP_ROW["buckshot"]                  # a Special_Item leaves the Temporary_Weapon alone

ABILITY = {a["name"]: a["id"] for a in yaml.safe_load((ARENA / "config" / "abilities.yaml").read_text())["abilities"]}
def sel_of(name):
    """wpn_sel of a Special_Item: its 1 based place in weapons.yaml special_items (the cycle visits the held ones in that order)."""
    return [s["name"] for s in WEAPONS["special_items"]].index(name) + 1
@emulator
@pytest.mark.parametrize("name", ["lasso", "dyn", "melee"])
def test_collecting_a_special_item_sets_its_ability_bit_and_select_reaches_it(run, name):
    weapon = {"lasso": "lasso", "dyn": "dynamite_blast", "melee": "melee_special"}[name]
    mask, sel, presses = (int(v) for v in run.info["sel_" + name].split(","))
    assert mask & (1 << ABILITY[SPECIAL[weapon]["ability"]]), (name, mask)
    assert sel == sel_of(weapon) and presses >= 1
@emulator
def test_the_ability_bits_are_only_those_of_the_collected_special_items(run):
    """Collected in order: lasso (armory), dynamite_blast (range), melee_special (tower); zap_special is in test_arena_rooms.py."""
    got = [int(run.info["sel_" + n].split(",")[0]) for n in ("lasso", "dyn", "melee")]
    bit = lambda w: 1 << ABILITY[SPECIAL[w]["ability"]]
    assert got == [bit("lasso"), bit("lasso") | bit("dynamite_blast"), bit("lasso") | bit("dynamite_blast") | bit("melee_special")]
LETTERS = {"rapid_fire": "R", "buckshot": "B", "timed_burst": "T", "dynamite_blast": "D", "melee_special": "M", "lasso": "L", "zap_special": "Z"}      # engine fix list item 5 (the user's list)
def room_pickups(room):
    """The weapon names of the pickups of `room` in pickups.txt order (the OAM entry order, 40 + n)."""
    out = []
    for raw in (ARENA / "pickups.txt").read_text().splitlines():
        f = raw.split("#", 1)[0].split()
        if f and f[0] == room:
            out.append(f[4])
    return out
@emulator
@pytest.mark.parametrize("snap, room", [("armory_first", "armory"), ("range_dyn", "range"), ("tower_mid", "tower")])
def test_every_drawn_pickup_shows_the_letter_of_its_weapon(run, snap, room):
    """Engine fix list item 5: every uncollected pickup of the Room is drawn with the letter Tile of its weapon (the ASCII code of the letter: the arena's stand-in sprite bank holds A to Z there), palette 2, as an
    entry of the drops and Items category (task 13.3 part F2: no fixed entry 40 + n; a Tile that is off the screen takes no entry). The entries are the Room's pickups, each once, in some rotation of the flicker order."""
    names = room_pickups(room)
    assert set(names) <= set(LETTERS), names                                               # every pickup weapon has a letter of the list
    entries = [tuple(int(v) for v in e.split("/")) for e in run.info["tiles_" + snap].split()]
    assert 1 <= len(entries) <= len(names), (room, entries)
    drawn = sorted(tile for _y, tile in entries)
    assert drawn == sorted(set(drawn)) and set(drawn) <= {ord(LETTERS[n]) for n in names}, (room, names, drawn)
    assert len(entries) == len(names) or room != "armory"                                   # the armory's three are all on the screen; a Room that scrolls may have one off it

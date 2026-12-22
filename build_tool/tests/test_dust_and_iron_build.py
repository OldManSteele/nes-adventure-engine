"""Task 14.2 parts B1 and B2: the Reference_Game slice `games/dust_and_iron` (build_tool/scripts/make_dust_and_iron.py). The generator writes the pictures and the Tiled maps (the config
and audio files are written by hand), and the project builds with `--game` with no Config_Error and no warning (the song measurements are in audio/song_limits.json).
Long tests: none."""
from __future__ import annotations
import io
import json
import shutil
import subprocess
import sys
from pathlib import Path
import pytest
import yaml
from nesbuild.build import build_project, hash_tree
REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "games" / "dust_and_iron"
MAKE = REPO / "build_tool" / "scripts" / "make_dust_and_iron.py"
ROOMS = ["street", "store", "stream", "square", "well", "cache", "desert", "mine_entrance", "mine_tunnel", "powder", "lockbox", "boss"]
def config(name: str):
    return yaml.safe_load((PROJECT / "config" / name).read_text())
def test_the_generator_rewrites_the_committed_pictures_and_maps_byte_for_byte(tmp_path):
    """make_dust_and_iron.py over a copy of the project (so the hand-written files are there too) gives the committed tree back, on any machine (make_template.write_png)."""
    out = tmp_path / "dust_and_iron"
    shutil.copytree(PROJECT, out)
    subprocess.run([sys.executable, str(MAKE), "--out", str(out)], check=True, capture_output=True, timeout=60)
    assert hash_tree(out) == hash_tree(PROJECT)
def test_the_generator_writes_into_an_empty_directory_every_file_it_owns(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path)], check=True, capture_output=True, timeout=60)
    written = sorted(str(p.relative_to(tmp_path)) for p in tmp_path.rglob("*") if p.is_file())
    assert written == sorted(str(p.relative_to(PROJECT)) for p in PROJECT.rglob("*")
                             if p.is_file() and (p.parent.name in ("maps", "graphics")))
def test_the_project_builds_with_the_game_command_with_no_error_and_no_warning(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    assert build_project(PROJECT, tmp_path / "build", out=out, err=err, game=True) == 0, err.getvalue()
    assert err.getvalue().strip() == "", err.getvalue()
    assert (tmp_path / "build" / "dust_and_iron-game" / "dust_and_iron-game.nes").stat().st_size > 0
def test_the_area_lists_the_twelve_rooms_in_order_and_the_player_starts_in_the_street():
    area = config("areas.yaml")["areas"][0]
    assert area["name"] == "Frontier Town" and area["rooms"] == ROOMS and area["music"] == "frontier"
    start = config("starting_state.yaml")
    assert (start["room"], start["max_health"], start["main_weapon"]) == ("street", 20, "pocketknife")
def test_the_physics_are_those_of_r48_17_and_the_full_jump_is_at_least_three_metatiles():
    p = config("physics.yaml")
    assert p["walking_speed"] == 2.0 and p["terminal_fall_velocity"] == 4.0
    assert p["initial_jump_velocity"] ** 2 / (2 * p["gravity"]) >= 48
def test_the_belt_drifts_slower_than_the_player_walks_and_the_water_is_animated():
    tiles = {m["name"]: m for m in config("metatiles.yaml")["metatiles"]}
    assert 0 < tiles["belt_right"]["drift"]["speed"] < config("physics.yaml")["walking_speed"]
    assert tiles["belt_left"]["drift"]["direction"] == "left"
    assert tiles["water"]["tiles"] == [128, 129, 130, 131] and len(config("areas.yaml")["areas"][0]["tile_animation"]["frames"]) == 2
def test_the_armored_patrol_needs_the_armor_piercing_ammo_and_the_ammo_has_the_range_of_r23_47():
    enemies = {e["name"]: e for e in config("enemies.yaml")["enemies"]}
    assert enemies["armadillo"]["archetype"] == "Patrol" and enemies["armadillo"]["armor"] == 2
    assert {enemies[n]["archetype"] for n in ("rattlesnake", "outlaw", "vulture")} == {"Patrol", "Shooter", "Sine_Flyer"}
    assert enemies["outlaw"]["params"]["range"] == 8
    weapons = {w["name"]: w for w in config("weapons.yaml")["temporary_weapons"]}
    ap = weapons["armor_piercing_ammo"]
    assert (ap["uses"], ap["max"], ap["damage"], ap["fire_interval"], ap["max_projectiles"], ap["armor_piercing"]) == (10, 20, 3, 15, 2, 2)
    shot = {p["name"]: p for p in config("projectiles.yaml")["projectiles"]}["ap_shot"]
    assert shot["speed"] / 16 * shot["lifetime"] >= 256                         # speed is in 1/16 pixel units: 4 pixels a frame for 64 frames
def test_the_boss_is_a_phase_runner_with_a_second_phase_at_half_health_and_a_two_second_card():
    boss = config("bosses.yaml")["bosses"][0]
    assert boss["name"] == "bandit_chief" and boss["archetype"] == "Phase_Runner" and boss["title_card_frames"] == 120 and boss["reward"]
    assert [ph["health_threshold"] for ph in boss["params"]["phases"]] == [boss["health"], boss["health"] // 2]
def test_every_room_is_connected_in_both_directions():
    links = {(c["room"], c["doorway"]): (c["to_room"], c["to_doorway"]) for c in config("connections.yaml")["connections"]}
    assert links and all(links.get(back) == src for src, back in links.items())
    doors = {(c["room"], c["door"]): (c["to_room"], c["to_door"]) for c in config("connections.yaml")["doors"]}
    assert doors and all(doors.get(back) == src for src, back in doors.items())
    assert {room for room, _d in links} | {room for room, _d in doors} == set(ROOMS)
def load_maps() -> dict:
    out = {}
    for name in ROOMS:
        d = json.loads((PROJECT / "maps" / f"{name}.json").read_text())
        props = {p["name"]: p["value"] for p in d["properties"]}
        things = [o for layer in d["layers"] if layer["type"] == "objectgroup" for o in layer["objects"]]
        out[name] = (props, things)
    return out
def thing_type(o) -> str:
    return o.get("type") or o.get("class")
def test_every_room_is_reachable_from_the_street_given_the_abilities_found_on_the_way():
    """Walk the Doorways, the Doors and the Ability_Gates: a gated Door opens when the Ability of its gate is held; Items of a reached Room grant their Abilities (grant_ability)."""
    maps = load_maps()
    granted = {i["name"]: i["ability"] for i in config("items.yaml")["items"] if i["effect"] == "grant_ability"}
    cfg = config("connections.yaml")
    edges = {}
    for c in cfg["connections"]:
        edges.setdefault(c["room"], []).append((c["to_room"], None))
    for c in cfg["doors"]:
        gate = next((o["properties"] for o in maps[c["room"]][1] if thing_type(o) == "Ability_Gate" and
                     {q["name"]: q["value"] for q in o["properties"]}.get("guards") == c["door"]), None)
        need = {q["name"]: q["value"] for q in gate}["ability"] if gate else None
        edges.setdefault(c["room"], []).append((c["to_room"], need))
    seen, have, grew = {"street"}, set(), True
    while grew:
        grew = False
        for room in list(seen):
            for o in maps[room][1]:
                if thing_type(o) == "Item" and o["name"] in granted and granted[o["name"]] not in have:
                    have.add(granted[o["name"]]); grew = True
            for to, need in edges.get(room, []):
                if to not in seen and (need is None or need in have):
                    seen.add(to); grew = True
    assert seen == set(ROOMS), sorted(set(ROOMS) - seen)
    assert {"Dynamite", "Red_Key"} <= have
    gates = {o["name"]: {q["name"]: q["value"] for q in o["properties"]} for r in ROOMS for o in maps[r][1] if thing_type(o) == "Ability_Gate"}
    assert {g["ability"] for g in gates.values()} == {"Dynamite", "Red_Key"}
def test_the_rooms_have_every_room_type_and_the_environments_and_the_placements_are_where_the_slice_needs_them():
    maps = load_maps()
    types = {n: props["room_type"] for n, (props, _t) in maps.items()}
    assert set(types.values()) == {"Horizontal_Scrolling", "Vertical_Scrolling", "Non_Scrolling"} and types["well"] == "Vertical_Scrolling"
    assert maps["desert"][0]["environment"] == "desert" and maps["mine_entrance"][0]["environment"] == maps["mine_tunnel"][0]["environment"] == "mine"
    kinds = {e["name"]: e["kind"] for e in config("areas.yaml")["environments"]}
    assert kinds == {"desert": "drain", "mine": "dark"}
    placed = [(thing_type(o), o["name"]) for _p, things in maps.values() for o in things]
    items = {n for t, n in placed if t == "Item"}
    assert items == {i["name"] for i in config("items.yaml")["items"]}, items ^ {i["name"] for i in config("items.yaml")["items"]}
    assert {n for t, n in placed if t == "Enemy"} == {e["name"] for e in config("enemies.yaml")["enemies"]}
    assert ("Boss", "bandit_chief") in placed and [r for r, (_p, th) in maps.items() if any(thing_type(o) == "Boss" for o in th)] == ["boss"]
def test_the_canteen_and_the_lantern_are_found_before_the_drain_and_the_dark_rooms():
    maps = load_maps()
    where = {o["name"]: r for r, (_p, things) in maps.items() for o in things if thing_type(o) == "Item"}
    order = {r: i for i, r in enumerate(["street", "store", "stream", "square", "desert", "mine_entrance", "mine_tunnel"])}
    assert order[where["canteen"]] < order["desert"] and where["lantern"] == "desert" and order[where["lantern"]] < order["mine_entrance"]

def test_no_room_holds_more_than_two_items_and_the_rooms_of_a_transition_scroll_hold_at_most_one():
    """Why: the pass in which a Transition_Scroll ends creates every Item of the arrival Room (item_room_load, about 1,800 cycles plus about 3,000 an Item with its Sprites) in the same main-loop pass as the Room's
    Enemy entry wave and Sprites. Measured (task 14.2 part C3, test_dust_arrivals_game.py): a Room of two Items took the arrival pass to about 29,400 cycles and three Items to 34,000, against the 29,780 of a frame
    (a lag frame). Two Items is the most any Room may hold (a Door arrival is a Fade_Transition, a black screen, which has no frame limit); a Room entered by a Doorway holds at most one, and the well shaft,
    whose scroll alone costs 12,000 cycles, none. The Items of a Room are the Item placements of its map, so the count is a property of the content."""
    maps = load_maps()
    entered = {c["to_room"] for c in config("connections.yaml")["connections"]}
    count = {r: sum(1 for o in things if thing_type(o) == "Item") for r, (_p, things) in maps.items()}
    assert all(n <= 2 for n in count.values()), count
    assert all(count[r] <= 1 for r in entered), {r: count[r] for r in entered}
    assert count["well"] == 0 and count["cache"] == 1, count                     # the cache is the dead end and keeps its Item (R48.16)

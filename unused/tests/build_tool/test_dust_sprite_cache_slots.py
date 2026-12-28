"""Task 14.2 part C2a: the OAM builder caches 4 Sprite_Definitions (slot = index in the sprite_table & 3, engine/src/oam_build.s draw_ent) and the sprite_table is sorted by name.
Two definitions that are drawn in the same Room and share a slot reload each other every pass (about 3,500 cycles) and the slice lags. This test is strict: every Room uses at most 4 definitions
(the Player's, the shots' and those of the Enemies and the Boss of the Room) and no two of them share a slot. The slice's names (armadillo, chief, hero, muzzle, outlaw, vulture) give the slots 0, 1, 2, 3, 0, 1.
Long tests: none."""
from __future__ import annotations
import itertools
import json
from pathlib import Path
import yaml
REPO = Path(__file__).resolve().parents[2]
PROJECT = REPO / "games" / "dust_and_iron"
def cfg(name):
    return yaml.safe_load((PROJECT / "config" / name).read_text())
def slice_data():
    names = sorted(s["name"] for s in cfg("sprites.yaml")["sprites"])
    slot = {n: i & 3 for i, n in enumerate(names)}
    enemy_sprite = {e["name"]: e["sprite"] for e in cfg("enemies.yaml")["enemies"]}
    boss_sprite = {b["name"]: b["sprite"] for b in cfg("bosses.yaml")["bosses"]}
    shots = {p["sprite"] for p in cfg("projectiles.yaml")["projectiles"]}
    rooms = {}
    for f in sorted((PROJECT / "maps").glob("*.json")):
        d = json.loads(f.read_text())
        actors = set()
        for layer in d["layers"]:
            for o in layer.get("objects", []) or []:
                kind = o.get("type") or o.get("class")
                if kind == "Enemy":
                    actors.add(enemy_sprite[o["name"]])
                elif kind == "Boss":
                    actors.add(boss_sprite[o["name"]])
        rooms[f.stem] = actors
    return slot, rooms, shots
def test_no_two_sprites_of_one_room_share_a_cache_slot():
    slot, rooms, shots = slice_data()
    assert rooms and "hero" in slot
    bad = []
    for room, actors in rooms.items():
        used = {"hero"} | actors | shots
        if len(used) > 4 or len({slot[n] for n in used}) != len(used):
            bad.append((room, sorted((n, slot[n]) for n in used)))
    assert not bad, f"a Room with more than 4 definitions or two sharing a cache slot (room, (sprite, slot)): {bad}"

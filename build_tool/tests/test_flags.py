"""Task 7.4, step 1: the Flag_Index and Defeated_Flag assignment (R6.14, R6.16 to R6.18, R6.24) and the Room index (R5.8).
Fast; no emulator."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from hypothesis import given, settings, strategies as st

from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import (MAX_DEFEATED_FLAGS, MAX_FLAGGED_ITEMS, assign_flags, format_flag_lines)
from nesbuild.rooms import world_from_models
from nesbuild.schema import load_schemas
from nesbuild.tiledload import Placement, TiledRoom
from nesbuild.validate import config_stem

VALID = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


def place(kind: str, name: str, x: int = 0) -> Placement:
    return Placement(kind, name, x, 0, 16, 16, {}, "things", 1)


def room(name: str, *placements: Placement) -> TiledRoom:
    return TiledRoom(f"maps/{name}.json", name, "Non_Scrolling", 16, 13, 1, (0,) * 208, 8, 8, placements=tuple(placements))


def assign(rooms: list[TiledRoom], order: list[str] | None = None):
    errors = ErrorList()
    by_name = {r.name: r for r in rooms}
    table = assign_flags(by_name, order or [r.name for r in rooms], errors)
    return table, errors


def test_flags_count_from_zero_in_room_order_then_placement_order_and_the_reward_follows_the_items():
    rooms = [room("a", place("Item", "heart"), place("Enemy", "bat"), place("Item", "gem")),
             room("b"),
             room("c", place("Item", "heart"), place("Boss", "giant"), place("Item", "gem")),
             room("d", place("Item", "key"))]
    table, errors = assign(rooms)
    assert not errors.items
    assert [(e.flag_index, e.kind, e.room, e.name) for e in table.flags] == [
        (0, "Item", "a", "heart"), (1, "Item", "a", "gem"),
        (2, "Item", "c", "heart"), (3, "Item", "c", "gem"), (4, "Boss reward", "c", "giant"),
        (5, "Item", "d", "key")]
    assert [(e.defeated_index, e.kind, e.room, e.name) for e in table.defeated] == [(0, "Boss", "c", "giant")]
    assert table.flag_of("c", 1, reward=True) == 4 and table.flag_of("c", 2) == 3 and table.defeated_of("c", 1) == 0


def test_the_room_index_not_the_name_sets_the_order():
    rooms = [room("zed", place("Item", "heart")), room("alpha", place("Item", "gem"))]
    table, _ = assign(rooms, order=["zed", "alpha"])
    assert [(e.room, e.flag_index) for e in table.flags] == [("zed", 0), ("alpha", 1)]
    table, _ = assign(rooms, order=["alpha", "zed"])
    assert [(e.room, e.flag_index) for e in table.flags] == [("alpha", 0), ("zed", 1)]


def test_two_boss_placements_in_one_room_are_a_config_error():
    table, errors = assign([room("a", place("Boss", "giant"), place("Boss", "second"))])
    assert table is None
    assert "maps/a.json:1: placements[second]: expected at most one Boss placement in a Room, found Boss second after Boss giant" in [e.format() for e in errors.errors]


def test_more_than_256_flags_and_more_than_32_defeated_flags_are_config_errors():
    table, errors = assign([room("a", *[place("Item", f"i{n}") for n in range(MAX_FLAGGED_ITEMS + 1)])])
    assert table is None and "257 (257 Placed_Items, 0 Boss rewards)" in errors.errors[0].format()
    many = [room(f"r{n}", place("Boss", f"b{n}")) for n in range(MAX_DEFEATED_FLAGS + 1)]
    table, errors = assign(many)
    assert table is None
    assert "33 Bosses" in errors.errors[0].format()
    table, errors = assign(many[:MAX_DEFEATED_FLAGS])
    assert table is not None and len(table.defeated) == MAX_DEFEATED_FLAGS


@given(st.lists(st.tuples(st.sampled_from(["Item", "Enemy", "Checkpoint"]), st.integers(0, 3)), max_size=6), st.integers(1, 6))
@settings(max_examples=60, deadline=None)
def test_flag_indices_are_unique_and_dense_for_any_project(spec, room_count):
    rooms = [room(f"r{n}", *[place(k, f"p{i}") for i, (k, _w) in enumerate(spec)]) for n in range(room_count)]
    table, errors = assign(rooms)
    assert not errors.items
    assert [e.flag_index for e in table.flags] == list(range(len(table.flags)))
    assert len(table.flags) == room_count * sum(k == "Item" for k, _w in spec)


# ------------------------------------------------------------------------------------------------ a fixture project

def obj(kind: str, name: str, x: int):
    return {"id": 1, "class": kind, "name": name, "x": x, "y": 16, "width": 16, "height": 16}


def tiled_file(objects_by_layer: list[list[dict]]) -> str:
    doc = {"type": "map", "orientation": "orthogonal", "infinite": False, "width": 16, "height": 13, "tilewidth": 16, "tileheight": 16,
           "properties": [{"name": "room_type", "type": "string", "value": "Non_Scrolling"},
                          {"name": "entry_x", "type": "int", "value": 8}, {"name": "entry_y", "type": "int", "value": 8}],
           "tilesets": [{"firstgid": 1, "source": "m.tsx"}],
           "layers": [{"type": "tilelayer", "name": "metatiles", "width": 16, "height": 13, "data": [1] * 208}]
           + [{"type": "objectgroup", "name": f"layer{i}", "objects": objs} for i, objs in enumerate(objects_by_layer)]}
    return json.dumps(doc, indent=1)


def fixture_project(tmp_path: Path, name: str, areas_rooms: str = "[start, hall]") -> Path:
    project = tmp_path / name
    shutil.copytree(VALID, project)
    (project / "maps" / "start.json").write_text(tiled_file([[obj("Item", "heart", 32), obj("Item", "gem", 64), obj("Item", "gem", 128)], [obj("Enemy", "bat", 96)]]))
    (project / "maps" / "hall.json").write_text(tiled_file([[obj("Boss", "stone_giant", 96)]]))      # R32.9: a Room with a Boss holds no Item, Enemy or Checkpoint
    (project / "config" / "areas.yaml").write_text((VALID / "config" / "areas.yaml").read_text().replace("rooms: [start, hall]", f"rooms: {areas_rooms}"))
    (project / "config" / "connections.yaml").write_text("connections: []\n")
    return project


def load(project: Path, reverse: bool = False):
    ctx = BuildContext(project=project.resolve(), out_dir=project.parent / "out")
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    rooms = dict(reversed(list(ctx.rooms.items()))) if reverse else dict(ctx.rooms)      # the order in which the files were read
    world = world_from_models(ctx.models, stems, rooms)
    errors = ErrorList()
    table = assign_flags(world.rooms, world.room_order(), errors)
    assert not errors.items, [e.format() for e in errors.items]
    return table, world.room_order()


def test_fixture_project_values_and_the_listing_order_does_not_change_them(tmp_path):
    table, order = load(fixture_project(tmp_path, "p1"))
    assert order == ["start", "hall"]
    assert [(e.flag_index, e.kind, e.room, e.name) for e in table.flags] == [
        (0, "Item", "start", "heart"), (1, "Item", "start", "gem"), (2, "Item", "start", "gem"), (3, "Boss reward", "hall", "stone_giant")]
    assert [(e.defeated_index, e.room, e.name) for e in table.defeated] == [(0, "hall", "stone_giant")]
    again, _ = load(fixture_project(tmp_path, "p2"), reverse=True)
    assert again == table
    assert format_flag_lines(table)[0] == "flag 0 Item room=start room_index=0 name=heart"
    assert format_flag_lines(table)[-1] == "defeated 0 Boss room=hall room_index=1 name=stone_giant"


def test_declaring_the_rooms_in_the_other_order_in_areas_yaml_renumbers_the_flags(tmp_path):
    table, order = load(fixture_project(tmp_path, "p3", "[hall, start]"))
    assert order == ["hall", "start"]
    assert [(e.flag_index, e.room, e.name) for e in table.flags] == [(0, "hall", "stone_giant"), (1, "start", "heart"), (2, "start", "gem"), (3, "start", "gem")]

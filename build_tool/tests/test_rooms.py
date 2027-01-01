"""Task 7.2: the Door object class and `doors` section, the Metatile_Table, the Metatile_Map checks, the Doorway and Door rules,
the Fade or Scroll assignment and the Room blob emitters. Every test builds its Rooms in memory (no emulator, no files) and is fast."""

from __future__ import annotations

import copy
import json

import pytest

from nesbuild.diagnostics import ErrorList
from nesbuild.jsonload import load_json_text
from nesbuild.metatiles import (COLLISION_TYPES, TABLE_BYTES, Metatile, MetatileTable, check_dimensions, check_indices,
                                decode_metatile_table, emit_metatile_table)
from nesbuild.tiledload import Door, TiledRoom, read_tiled_map

# ------------------------------------------------------------------------------------------------ helpers

TABLE = MetatileTable(tuple([
    Metatile("sky", (0, 0, 0, 0), 0, "empty"),
    Metatile("brick", (1, 2, 3, 4), 1, "solid"),
    Metatile("ledge", (5, 5, 0, 0), 0, "platform"),
    Metatile("rope", (6, 7, 6, 7), 2, "ladder"),
]))


def msgs(errors: ErrorList, severity: str = "error") -> list[str]:
    return [e.format() for e in errors.items if e.severity == severity]


def room(name="r", room_type="Horizontal_Scrolling", width=32, height=12, cells=None, **kw) -> TiledRoom:
    cells = cells if cells is not None else (0,) * (width * height)
    kw.setdefault("entry_x", 16)
    kw.setdefault("entry_y", 16)
    return TiledRoom(f"maps/{name}.json", name, room_type, width, height, 1, tuple(cells), **kw)


def map_json(objects=(), width=4, height=3) -> str:
    doc = {
        "type": "map", "orientation": "orthogonal", "infinite": False, "width": width, "height": height,
        "tilewidth": 16, "tileheight": 16,
        "properties": [{"name": "room_type", "type": "string", "value": "Non_Scrolling"},
                       {"name": "entry_x", "type": "int", "value": 8}, {"name": "entry_y", "type": "int", "value": 8}],
        "tilesets": [{"firstgid": 1, "source": "m.tsx"}],
        "layers": [{"type": "tilelayer", "name": "metatiles", "width": width, "height": height, "data": [1] * (width * height)},
                   {"type": "objectgroup", "name": "things", "objects": list(objects)}],
    }
    return json.dumps(doc, indent=2)


def read_map(text: str):
    errors = ErrorList()
    data = load_json_text(text, "maps/r.json", errors)
    assert data is not None and not errors.items
    return read_tiled_map(data, "maps/r.json", "r", errors), errors


def door_object(name="d1", x=16, y=16, w=16, h=32, ex=8, ey=8, kind="Door"):
    return {"id": 9, "class": kind, "name": name, "x": x, "y": y, "width": w, "height": h,
            "properties": [{"name": "entry_x", "type": "int", "value": ex}, {"name": "entry_y", "type": "int", "value": ey}]}


# ------------------------------------------------------------------------------------------------ step 1: the Door class

def test_door_object_is_read_into_doors():
    r, errors = read_map(map_json([door_object()]))
    assert not errors.items
    assert r.doors == (Door("d1", 16, 16, 16, 32, 8, 8, r.doors[0].line),)
    assert r.doorways == () and r.placements == ()


def test_door_needs_a_name_a_size_and_an_entry_position():
    obj = door_object()
    del obj["properties"]
    del obj["width"]
    _, errors = read_map(map_json([obj]))
    found = msgs(errors)
    assert any("width: expected an integer of 1 or more, found missing" in m for m in found)
    assert any("properties.entry_x" in m for m in found) and any("properties.entry_y" in m for m in found)


def test_door_has_no_direction_field():
    r, errors = read_map(map_json([door_object()]))
    assert not errors.items and not hasattr(r.doors[0], "direction")


def test_door_and_doorway_share_the_identifier_space():
    way = door_object("same", kind="Doorway")
    way["properties"].append({"name": "direction", "type": "string", "value": "left"})
    _, errors = read_map(map_json([way, door_object("same")]))
    [m] = msgs(errors)
    assert "a Door identifier that appears once in the map together with the Doorway identifiers (R11.30)" in m and 'found "same" again' in m


def test_door_with_a_doorway_identifier_twice_in_doors():
    _, errors = read_map(map_json([door_object("a"), door_object("a", x=32)]))
    assert len(msgs(errors)) == 1


# ------------------------------------------------------------------------------------------------ step 1: the `doors` section

def test_connections_schema_has_a_doors_section(tmp_path):
    from nesbuild.diagnostics import ErrorList as EL
    from nesbuild.schema import Collected, Validator, load_schemas
    from nesbuild.yamlload import load_yaml_text
    schemas = load_schemas()
    errors = EL()
    text = "connections: []\ndoors:\n  - {room: a, door: d1, to_room: b, to_door: d2}\n  - {room: b, door: d2, to_room: a, to_door: d1, one_way: true}\n"
    data = load_yaml_text(text, "config/connections.yaml", errors)
    out = Validator(schemas, errors, Collected()).validate_file(schemas.schemas["connections"], "config/connections.yaml", data)
    assert not errors.items
    assert [d["one_way"] for d in out["doors"]] == [False, True]


@pytest.mark.parametrize("text,fragment", [
    ("doors:\n  - {room: a, door: d1, to_room: b}\n", "doors[0].to_door: expected a non-empty string, found missing"),
    ("doors:\n  - {room: a, doorway: d1, to_room: b, to_door: d2}\n", "doors[0].doorway: expected a field that this record declares"),
])
def test_doors_section_errors(text, fragment):
    from nesbuild.schema import Collected, Validator, load_schemas
    from nesbuild.yamlload import load_yaml_text
    schemas = load_schemas()
    errors = ErrorList()
    data = load_yaml_text("connections: []\n" + text, "config/connections.yaml", errors)
    Validator(schemas, errors, Collected()).validate_file(schemas.schemas["connections"], "config/connections.yaml", data)
    assert any(fragment in m for m in msgs(errors))


# ------------------------------------------------------------------------------------------------ step 2: the Metatile_Table

def test_metatile_table_blob_layout():
    blob = emit_metatile_table(TABLE)
    assert len(blob) == TABLE_BYTES == 1280
    assert (blob[1], blob[256 + 1], blob[512 + 1], blob[768 + 1]) == (1, 2, 3, 4)
    assert blob[1024 + 1] == COLLISION_TYPES["solid"] | (1 << 3)       # props: collision in bits 0-2, palette in bits 3-4
    assert blob[1024 + 3] == COLLISION_TYPES["ladder"] | (2 << 3)
    assert blob[4] == 0 and blob[1024 + 4] == 0                        # unused entries are zero


def test_metatile_table_round_trip_and_determinism():
    blob = emit_metatile_table(TABLE)
    assert blob == emit_metatile_table(copy.deepcopy(TABLE))
    decoded = decode_metatile_table(blob)
    for i, m in enumerate(TABLE.entries):
        assert decoded[i] == (m.tiles, COLLISION_TYPES[m.collision], m.palette, False)
    with pytest.raises(ValueError):
        decode_metatile_table(blob[:-1])


def test_metatiles_yaml_is_checked_by_its_schema(tmp_path):
    from nesbuild.schema import Collected, Validator, load_schemas
    from nesbuild.yamlload import load_yaml_text
    schemas = load_schemas()

    def check(text):
        errors = ErrorList()
        data = load_yaml_text(text, "config/metatiles.yaml", errors)
        out = Validator(schemas, errors, Collected()).validate_file(schemas.schemas["metatiles"], "config/metatiles.yaml", data)
        return out, msgs(errors)

    out, errs = check("metatiles:\n  - {name: a, tiles: [1, 2, 3, 4]}\n")
    assert not errs and (out["metatiles"][0]["palette"], out["metatiles"][0]["collision"]) == (0, "empty")
    _, errs = check("metatiles:\n  - {name: a, tiles: [1, 2, 3, 4], collision: slope}\n")
    assert errs == ["config/metatiles.yaml:2: metatiles[a].collision: expected one of empty, solid, platform, hazard, ladder, found \"slope\""]
    _, errs = check("metatiles:\n  - {name: a, tiles: [1, 2, 3, 256]}\n")
    assert "metatiles[a].tiles[3]: expected an integer from 0 to 255, found 256" in errs[0]
    _, errs = check("metatiles:\n  - {name: a, tiles: [1, 2, 3]}\n")
    assert "metatiles[a].tiles: expected a list of 4 entries, found 3 entries" in errs[0]
    _, errs = check("metatiles:\n  - {name: a, tiles: [1, 2, 3, 4], palette: 4}\n")
    assert "metatiles[a].palette: expected an integer from 0 to 3, found 4" in errs[0]
    _, errs = check("metatiles:\n  - {name: a, tiles: [0, 0, 0, 0]}\n  - {name: a, tiles: [0, 0, 0, 0]}\n")
    assert "metatiles[a].name: expected a name that appears once in this list, found \"a\" again (first at line 2)" in errs[0]
    _, errs = check("metatiles: []\n")
    assert "metatiles: expected a list of 1 to 256 entries, found 0 entries" in errs[0]
    _, errs = check("metatiles:\n" + "".join(f"  - {{name: m{i}, tiles: [0, 0, 0, 0]}}\n" for i in range(257)))
    assert "metatiles: expected a list of 1 to 256 entries, found 257 entries" in errs[0]


# ------------------------------------------------------------------------------------------------ step 2: indices and sizes

def test_index_inside_the_table_passes_and_outside_is_reported_with_the_offset():
    good = room(width=32, height=12, cells=[3] * 384)
    errors = ErrorList()
    assert check_indices(good, TABLE, errors) and not errors.items
    cells = [0] * 416
    cells[33] = 4                      # the first index outside a table of four entries: row 1, column 1
    bad = room(cells=cells, cell_lines=tuple(range(100, 516)), layer_path="layers[0]")
    errors = ErrorList()
    assert not check_indices(bad, TABLE, errors)
    assert msgs(errors) == ["maps/r.json:133: layers[0].data[33]: expected a Metatile index from 0 to 3 (Room r; the Metatile_Table in "
                            "config/metatiles.yaml has 4 entries), found 4 (cell value 5) at row 1, column 1"]


def test_index_errors_stop_at_ten_and_count_the_rest():
    errors = ErrorList()
    check_indices(room(cells=[200] * 416), TABLE, errors)
    found = msgs(errors)
    assert len(found) == 11 and "406 more bad cells not listed" in found[-1]


@pytest.mark.parametrize("room_type,width,height,field,want", [
    ("Non_Scrolling", 17, 12, "width", "16 Metatiles"),
    ("Non_Scrolling", 16, 11, "height", "12 Metatiles"),
    ("Horizontal_Scrolling", 31, 12, "width", "32 to 256 Metatiles"),
    ("Horizontal_Scrolling", 257, 12, "width", "32 to 256 Metatiles"),
    ("Horizontal_Scrolling", 32, 11, "height", "12 Metatiles"),
    ("Vertical_Scrolling", 15, 24, "width", "16 Metatiles"),
    ("Vertical_Scrolling", 16, 23, "height", "24 to 240 Metatiles"),
    ("Vertical_Scrolling", 16, 241, "height", "24 to 240 Metatiles"),
])
def test_wrong_room_size_names_room_type_and_range(room_type, width, height, field, want):
    errors = ErrorList()
    r = room(room_type=room_type, width=width, height=height, cells=(), lines={"width": 4, "height": 5})
    assert not check_dimensions(r, errors)
    [m] = msgs(errors)
    assert m.startswith(f"maps/r.json:{4 if field == 'width' else 5}: {field}: expected {want} (Room r, Room_Type {room_type}: ")
    assert m.endswith(f"found {width if field == 'width' else height}")


@pytest.mark.parametrize("room_type,width,height", [
    ("Non_Scrolling", 16, 12), ("Horizontal_Scrolling", 32, 12), ("Horizontal_Scrolling", 256, 12),
    ("Vertical_Scrolling", 16, 24), ("Vertical_Scrolling", 16, 240)])
def test_boundary_sizes_pass(room_type, width, height):
    errors = ErrorList()
    assert check_dimensions(room(room_type=room_type, width=width, height=height, cells=()), errors) and not errors.items


def test_loader_records_cell_lines_and_field_lines():
    r, _ = read_map(map_json())
    assert len(r.cell_lines) == 12 and r.layer_path == "layers[0]"
    assert set(r.lines) == {"width", "height", "room_type", "entry_x", "entry_y", "environment", "palette"}      # task 13A.10: the optional `environment` property; task 29.3: the optional `palette` (R10.32); their line is 1 when the map has none
    assert all(isinstance(v, int) and v > 1 for k, v in r.lines.items() if k not in ("environment", "palette"))
    assert isinstance(r.lines["environment"], int) and isinstance(r.lines["palette"], int)


# ------------------------------------------------------------------------------------------------ step 3: Doorway, Door and mode rules

from dataclasses import replace  # noqa: E402

from nesbuild.rooms import (DIRECTIONS, OPPOSITE, TRANSITION_AXIS, Link, World, build_rooms, check_world, decode_room_blob,  # noqa: E402
                            emit_room_blob)
from nesbuild.tiledload import Doorway  # noqa: E402

SIZES = {"Non_Scrolling": (16, 12), "Horizontal_Scrolling": (32, 12), "Vertical_Scrolling": (16, 24)}
SCROLL = {"Non_Scrolling": None, "Horizontal_Scrolling": "horizontal", "Vertical_Scrolling": "vertical"}


def region_on_edge(room_type, direction, depth=8, gap=0):
    """A Doorway region on the edge of `direction`, in the middle of that edge."""
    pw, ph = SIZES[room_type][0] * 16, SIZES[room_type][1] * 16
    return {"left": (gap, 96, depth, 32), "right": (pw - gap - depth, 96, depth, 32),
            "up": (96, gap, 32, depth), "down": (96, ph - gap - depth, 32, depth)}[direction]


def entry_after(room_type, direction):
    """A free Entry_Position next to the Doorway on the edge of `direction` of a Room of `room_type` (16 by 32 Player)."""
    pw, ph = SIZES[room_type][0] * 16, SIZES[room_type][1] * 16
    return {"left": (16, 96), "right": (pw - 48, 96), "up": (96, 16), "down": (96, ph - 48)}[direction]


def doorway(room_type, name, direction, to_type, to_direction, **kw):
    x, y, w, h = kw.pop("region", None) or region_on_edge(room_type, direction)
    ex, ey = kw.pop("entry", None) or entry_after(to_type, to_direction)
    return Doorway(name, x, y, w, h, direction, ex, ey, 10)


def mk_room(name, room_type="Horizontal_Scrolling", doorways=(), doors=(), cells=None, **kw):
    w, h = SIZES[room_type]
    return room(name, room_type, w, h, cells, doorways=tuple(doorways), doors=tuple(doors), entry_x=16, entry_y=16,
                lines={"width": 2, "height": 3, "entry_x": 4, "entry_y": 5}, **kw)


def link(room_, name, to_room, to_name, kind="doorway", index=0, one_way=False):
    return Link(kind, "config/connections.yaml", index, room_, name, to_room, to_name, one_way, 3 + index, 6 + index)


def pair(type_a="Horizontal_Scrolling", type_b="Horizontal_Scrolling", dir_a="right", same_area=True, **kw):
    """Two Rooms joined by one reciprocal pair of Doorways: a.<dir_a> and b.<opposite>."""
    dir_b = OPPOSITE[dir_a]
    a = mk_room("a", type_a, [doorway(type_a, "out", dir_a, type_b, dir_b)])
    b = mk_room("b", type_b, [doorway(type_b, "back", dir_b, type_a, dir_a)])
    return World({"a": a, "b": b}, TABLE, {"a": "one", "b": "one" if same_area else "two"}, {"one": 0, "two": 1},
                 [link("a", "out", "b", "back", index=0), link("b", "back", "a", "out", index=1)])


def run(world):
    errors = ErrorList()
    checks = check_world(world, errors)
    return checks, msgs(errors), msgs(errors, "warning")


def test_a_valid_pair_has_no_error_and_no_warning():
    checks, errs, warns = run(pair())
    assert errs == [] and warns == [] and checks.ok
    assert checks.modes[("a", "out")].mode == "scroll"


# -- the Fade or Scroll decision for every combination of Room_Type and Area, and the R11.6 / R11.7 error

@pytest.mark.parametrize("same_area", [True, False])
@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("type_b", list(SIZES))
@pytest.mark.parametrize("type_a", list(SIZES))
def test_mode_and_axis_rule_for_every_room_type_direction_and_area(type_a, type_b, direction, same_area):
    checks, errs, warns = run(pair(type_a, type_b, direction, same_area))
    axis = TRANSITION_AXIS[direction]
    wrong = [t for t in (type_a, type_b) if SCROLL[t] is not None and SCROLL[t] != axis]
    if wrong:
        assert any("connect only through a Non_Scrolling Room" in m for m in errs), errs
        # the message names the file, the Doorway, the Scroll_Axis and the Transition_Axis
        m = next(m for m in errs if "connect only through a Non_Scrolling Room" in m)
        assert m.startswith("maps/") and "doorways[" in m and f"Transition_Axis is {SCROLL[wrong[0]]}" in m
        assert not checks.ok
    else:
        assert errs == [] and warns == [] and checks.ok, errs
        mode = checks.modes[("a", "out")]
        assert mode.mode == ("scroll" if same_area else "fade")
        if not same_area:
            assert "Area one" in mode.reason and "Area two" in mode.reason


def test_every_horizontal_to_vertical_connection_without_a_joint_is_the_r11_6_error():
    for direction in DIRECTIONS:
        for a, b in (("Horizontal_Scrolling", "Vertical_Scrolling"), ("Vertical_Scrolling", "Horizontal_Scrolling")):
            _, errs, _ = run(pair(a, b, direction))
            assert any("connect only through a Non_Scrolling Room" in m for m in errs), (a, b, direction)


def test_a_non_scrolling_room_is_the_joint():
    h = mk_room("h", "Horizontal_Scrolling", [doorway("Horizontal_Scrolling", "r", "right", "Non_Scrolling", "left")])
    n = mk_room("n", "Non_Scrolling", [doorway("Non_Scrolling", "l", "left", "Horizontal_Scrolling", "right"),
                                        doorway("Non_Scrolling", "d", "down", "Vertical_Scrolling", "up")])
    v = mk_room("v", "Vertical_Scrolling", [doorway("Vertical_Scrolling", "u", "up", "Non_Scrolling", "down")])
    world = World({"h": h, "n": n, "v": v}, TABLE, {"h": "one", "n": "one", "v": "one"}, {"one": 0},
                  [link("h", "r", "n", "l"), link("n", "l", "h", "r", index=1), link("n", "d", "v", "u", index=2), link("v", "u", "n", "d", index=3)])
    checks, errs, warns = run(world)
    assert errs == [] and warns == []


def test_a_non_scrolling_room_may_stand_between_two_rooms_of_one_kind():
    for kind, (d1, d2) in (("Horizontal_Scrolling", ("right", "left")), ("Vertical_Scrolling", ("down", "up"))):
        _, errs, _ = run(pair(kind, "Non_Scrolling", d1))
        assert errs == []
        _, errs, _ = run(pair("Non_Scrolling", kind, d1))
        assert errs == []


def test_up_and_down_doorways_on_a_horizontal_room_are_the_r11_6_error():
    for direction in ("up", "down"):
        a = mk_room("a", "Horizontal_Scrolling", [doorway("Horizontal_Scrolling", "x", direction, "Non_Scrolling", OPPOSITE[direction])])
        world = World({"a": a}, TABLE, {"a": "one"}, {"one": 0}, [])
        _, errs, _ = run(world)
        assert any("maps/a.json:10: doorways[x]: expected a Doorway whose Transition_Axis is horizontal (the Scroll_Axis of "
                   "Horizontal_Scrolling Room a)" in m and f"direction {direction}, Transition_Axis vertical" in m for m in errs), errs


# -- Doorway rules

def test_missing_reciprocal_names_the_connections_file_and_field():
    world = pair()
    world.links.pop()                                   # b.back no longer connects to a.out
    _, errs, _ = run(world)
    [m] = [m for m in errs if "reciprocal" in m]
    assert m.startswith("config/connections.yaml:6: connections[0].to_doorway: expected a reciprocal Doorway")
    assert "no Doorway back of Room b that connects back to Doorway out of Room a" in m


def test_one_way_needs_no_reciprocal():
    world = pair()
    world.links[:] = [link("a", "out", "b", "back", one_way=True), link("b", "back", "a", "out", index=1, one_way=True)]
    _, errs, _ = run(world)
    assert errs == []


def test_reciprocal_with_the_same_direction_is_an_error():
    world = pair()
    b = world.rooms["b"]
    world.rooms["b"] = replace(b, doorways=(replace(b.doorways[0], direction="right"),))
    _, errs, _ = run(world)
    assert any("has direction right, not left" in m for m in errs)


def test_doorway_without_a_connection_is_an_error():
    world = pair()
    world.links.pop(0)
    world.links.pop(0)
    _, errs, _ = run(world)
    assert "maps/a.json:10: doorways[out]: expected a Doorway that config/connections.yaml connects (R11.2), found no connection from Doorway out" in errs


def test_bad_direction_names_the_field():
    world = pair()
    a = world.rooms["a"]
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], direction="north"),))
    _, errs, _ = run(world)
    assert errs[0] == 'maps/a.json:10: doorways[out].direction: expected one of left, right, up, down, found "north"'


def test_region_not_on_the_matching_edge():
    world = pair()
    a = world.rooms["a"]
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], x=100),))
    _, errs, _ = run(world)
    assert any("doorways[out]: expected a trigger region on the right edge of the Room (direction right), found" in m for m in errs)


def test_region_outside_the_room():
    world = pair()
    a = world.rooms["a"]
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], y=400),))
    _, errs, _ = run(world)
    assert any("expected a trigger region inside the Room (512 by 192 pixels)" in m for m in errs)


@pytest.mark.parametrize("entry", [(16, 400), (-8, 96), (2000, 96)])       # R11.15: below, left of and right of Room b
def test_entry_position_outside_the_destination_room(entry):
    world = pair()
    a = world.rooms["a"]
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], entry_x=entry[0], entry_y=entry[1]),))
    _, errs, _ = run(world)
    [m] = [m for m in errs if "entry_position" in m]
    assert m.startswith("maps/a.json:10: doorways[out].entry_position: expected an Entry_Position inside the destination Room b")


def test_entry_position_in_a_wall_or_on_a_doorway_of_the_destination():
    world = pair()
    b = world.rooms["b"]
    cells = [0] * (32 * 12)
    cells[6 * 32 + 1] = 1                     # a solid Metatile at row 6, column 1: x 16 to 32, y 96 to 112 (inside the hitbox at 16, 96)
    world.rooms["b"] = replace(b, metatiles=tuple(cells))
    a = world.rooms["a"]
    _, errs, _ = run(world)
    assert any("doorways[out].entry_position: expected an Entry_Position where the standing Player_Hitbox overlaps no solid Metatile" in m
               and "overlaps the solid Metatile at row 6, column 1" in m for m in errs), errs
    world = pair()
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], entry_x=4, entry_y=96),))   # hitbox 4 to 20 touches the doorway at 0 to 8
    _, errs, _ = run(world)
    assert any("overlaps no Doorway trigger region" in m and "overlaps Doorway back" in m for m in errs)


def test_scroll_entry_must_lie_in_the_screen_that_adjoins_the_destination_doorway():
    a = mk_room("a", "Horizontal_Scrolling", [doorway("Horizontal_Scrolling", "out", "right", "Horizontal_Scrolling", "left", entry=(300, 96))])
    b = mk_room("b", "Horizontal_Scrolling", [doorway("Horizontal_Scrolling", "back", "left", "Horizontal_Scrolling", "right")])
    world = World({"a": a, "b": b}, TABLE, {"a": "one", "b": "one"}, {"one": 0},
                  [link("a", "out", "b", "back"), link("b", "back", "a", "out", index=1)])
    _, errs, _ = run(world)
    [m] = [m for m in errs if "screen of Room b" in m]
    assert "an Entry_Position across from 0 to 255 (the screen of Room b that adjoins Doorway back), found (300, 96)" in m
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], entry_x=250),))
    assert run(world)[1] == []
    # the same Entry_Position in a Fade_Transition (different Areas) is allowed: only the Transition_Scroll has the rule
    world.rooms["a"] = a
    world.area_of["b"] = "two"
    assert not [m for m in run(world)[1] if "screen of Room" in m]


def test_entry_outside_the_span_of_the_reciprocal_doorway():
    world = pair()
    a = world.rooms["a"]
    world.rooms["a"] = replace(a, doorways=(replace(a.doorways[0], entry_y=160),))   # span of b.back is y 96 to 127
    _, errs, _ = run(world)
    assert any("inside the perpendicular span of the reciprocal Doorway back (96 to 127), found (16, 160)" in m for m in errs)


def shifted(world, name, **kw):
    r = world.rooms[name]
    world.rooms[name] = replace(r, doorways=(replace(r.doorways[0], **kw),))
    return world
def test_reciprocal_spans_of_different_length_are_an_error_naming_both_files_doorways_and_spans():
    _, errs, warns = run(shifted(pair(), "b", height=48))
    assert warns == []
    [e] = [m for m in errs if "exactly the same rows" in m]
    assert ("Doorway out in maps/a.json covers 96 to 127 (y 96, height 32) and Doorway back in maps/b.json covers 96 to 143 (y 96, height 48)") in e
def test_reciprocal_horizontal_pair_shifted_by_16_pixels_is_an_error():
    _, errs, _ = run(shifted(pair(), "b", y=112))
    assert any("exactly the same rows (y and height)" in m and "Doorway out in maps/a.json covers 96 to 127 (y 96, height 32) "
               "and Doorway back in maps/b.json covers 112 to 143 (y 112, height 32)" in m for m in errs)
def test_reciprocal_vertical_pair_shifted_by_16_pixels_is_an_error():
    _, errs, _ = run(shifted(pair("Vertical_Scrolling", "Vertical_Scrolling", "down"), "b", x=112))
    assert any("exactly the same columns (x and width)" in m and "Doorway out in maps/a.json covers 96 to 127 (x 96, width 32) "
               "and Doorway back in maps/b.json covers 112 to 143 (x 112, width 32)" in m for m in errs)
def test_aligned_vertical_pair_passes():
    _, errs, warns = run(pair("Vertical_Scrolling", "Vertical_Scrolling", "down"))
    assert errs == [] and warns == []
def test_a_solid_cell_in_the_arrival_span_is_an_error_naming_room_doorway_and_cell():
    world = pair()
    cells = [0] * (32 * 12)
    cells[7 * 32 + 1] = 1                       # row 7, column 1: brick, in the arrival column of b, inside y 96 to 127
    world.rooms["b"] = replace(world.rooms["b"], metatiles=tuple(cells))
    _, errs, _ = run(world)
    assert ("maps/a.json:10: doorways[out].entry_position: expected no solid Metatile across the arrival span of Doorway back in Room b "
            "at the Entry_Position column (span 96 to 127), found a solid Metatile at row 7, column 1") in errs
def test_a_one_way_doorway_is_skipped_by_the_alignment_and_arrival_checks():
    world = pair()
    world.links[:] = [world.links[0]]
    one = replace(world.links[0], one_way=True)
    world.links[0] = one
    shifted(world, "b", y=112, height=48)
    cells = [0] * (32 * 12)
    cells[7 * 32 + 1] = 1
    world.rooms["b"] = replace(world.rooms["b"], metatiles=tuple(cells))
    _, errs, _ = run(world)
    assert not any("exactly the same" in m or "arrival span" in m for m in errs)
# -- R11.21 depth and flush warning

@pytest.mark.parametrize("direction", DIRECTIONS)
def test_eight_pixel_flush_region_gives_no_warning(direction):
    a = mk_room("a", "Non_Scrolling", [doorway("Non_Scrolling", "x", direction, "Non_Scrolling", OPPOSITE[direction])])
    _, errs, warns = run(World({"a": a}, TABLE, {"a": "one"}, {"one": 0}, []))
    assert warns == []


@pytest.mark.parametrize("direction", DIRECTIONS)
@pytest.mark.parametrize("depth,gap,found", [(16, 0, "depth 16 pixels, 0 pixels from the"), (32, 0, "depth 32 pixels, 0 pixels from the"),
                                             (8, 8, "depth 8 pixels, 8 pixels from the"), (24, 8, "depth 24 pixels, 8 pixels from the")])
def test_shallow_deep_or_inset_region_gives_the_depth_warning(direction, depth, gap, found):
    a = mk_room("a", "Non_Scrolling", [doorway("Non_Scrolling", "x", direction, "Non_Scrolling", OPPOSITE[direction],
                                                  region=region_on_edge("Non_Scrolling", direction, depth, gap))])
    errors = ErrorList()
    check_world(World({"a": a}, TABLE, {"a": "one"}, {"one": 0}, []), errors)
    [w] = msgs(errors, "warning")
    assert w.startswith("warning: maps/a.json:10: doorways[x]: expected a trigger region 8 pixels deep and flush with the " + direction)
    assert w.endswith(f"{found} {direction} edge")
    assert [m for m in msgs(errors) if "trigger region" in m] == []      # a warning, not an error


# -- Door rules

def mk_door(name="d", x=48, y=144, w=16, h=32, ex=0, ey=0, **kw):
    return Door(name, x, y, w, h, ex, ey, 20)


def door_world(door=None, doors_b=None, cells_a=None, cells_b=None, link_back=True, type_a="Non_Scrolling", type_b="Horizontal_Scrolling"):
    """Room a holds Door d; Room b holds Door e. Both open into free space (entry above the floor)."""
    door = door or mk_door(ex=96, ey=64)
    a = mk_room("a", type_a, doors=[door], cells=cells_a)
    b = mk_room("b", type_b, doors=doors_b if doors_b is not None else [mk_door("e", ex=64, ey=64)], cells=cells_b)
    links = [link("a", door.id, "b", "e", kind="door", index=0)]
    if link_back:
        links.append(link("b", "e", "a", door.id, kind="door", index=1))
    return World({"a": a, "b": b}, TABLE, {"a": "one", "b": "two"}, {"one": 0, "two": 1}, links)


def test_a_valid_door_pair_is_clean_and_always_fades():
    checks, errs, warns = run(door_world())
    assert errs == [] and warns == [] and checks.ok
    assert checks.modes[("a", "d")].mode == "fade" and checks.modes[("b", "e")].mode == "fade"
    same = door_world()
    same.area_of["b"] = "one"
    assert run(same)[0].modes[("a", "d")].mode == "fade"          # a Door fades even inside one Area


def test_door_may_join_any_room_types_and_areas():
    for ta in SIZES:
        for tb in SIZES:
            _, errs, _ = run(door_world(type_a=ta, type_b=tb))
            assert errs == [], (ta, tb, errs)


def test_door_missing_partner():
    _, errs, _ = run(door_world(link_back=False))
    [m] = [m for m in errs if "reciprocal" in m]
    assert m.startswith("config/connections.yaml:6: doors[0].to_door: expected a reciprocal Door (the Door e must name Room a and Door d")
    assert "no Door e of Room b that connects back to Door d of Room a" in m


def test_door_without_any_connection():
    world = door_world()
    world.links.clear()
    _, errs, _ = run(world)
    assert "maps/a.json:20: doors[d]: expected a Door that config/connections.yaml connects (R11.2), found no connection from Door d" in errs


def test_one_way_door_needs_no_partner_connection():
    world = door_world(link_back=False)
    world.links[0] = link("a", "d", "b", "e", kind="door", one_way=True)
    world.links.append(link("b", "e", "a", "d", kind="door", index=1, one_way=True))
    assert run(world)[1] == []


@pytest.mark.parametrize("door,fragment", [
    (dict(w=24), "doors[d].width: expected one of 16, 32, 48, 64 pixels, found 24"),
    (dict(h=40), "doors[d].height: expected one of 16, 32, 48, 64 pixels, found 40"),
    (dict(x=50), "doors[d]: expected a trigger region aligned to the Metatile grid (x and y multiples of 16), found x 50"),
    (dict(y=152), "doors[d]: expected a trigger region aligned to the Metatile grid"),
    (dict(x=240, w=32), "doors[d]: expected a trigger region inside the Room (256 by 192 pixels), found x 240"),
    (dict(y=-16), "doors[d]: expected a trigger region inside the Room"),
])
def test_door_size_grid_and_bounds(door, fragment):
    d = mk_door(ex=96, ey=64, **door)
    _, errs, _ = run(door_world(d))
    assert any(f"maps/a.json:20: {fragment}" in m or fragment in m for m in errs), errs
    assert all(m.startswith("maps/a.json:20: doors[d]") for m in errs)


@pytest.mark.parametrize("cell,kind", [(1, "solid"), (3, "ladder")])
def test_door_over_a_solid_or_ladder_metatile(cell, kind):
    cells = [0] * (16 * 12)
    cells[9 * 16 + 3] = cell                 # row 9, column 3: x 48 to 64, y 144 to 160, inside the Door
    _, errs, _ = run(door_world(cells_a=cells))
    [m] = [m for m in errs if kind in m]
    assert m.startswith("maps/a.json:20: doors[d]: expected a trigger region on no solid and no ladder Metatile") and f"a {kind} Metatile at row 9, column 3" in m


def test_door_over_a_platform_metatile_is_allowed():
    cells = [0] * (16 * 12)
    cells[9 * 16 + 3] = 2
    assert run(door_world(cells_a=cells))[1] == []


def test_door_entry_position_in_a_wall():
    cells = [0] * (32 * 12)
    cells[4 * 32 + 6] = 1                    # row 4, column 6 of Room b: x 96 to 112, y 64 to 80, inside the hitbox at (96, 64)
    _, errs, _ = run(door_world(cells_b=cells))
    [m] = [m for m in errs if "entry_position" in m]
    assert m.startswith("maps/a.json:20: doors[d].entry_position: expected an Entry_Position where the standing Player_Hitbox overlaps no solid Metatile (Room b)")
    assert "overlaps the solid Metatile at row 4, column 6" in m


def test_door_entry_position_outside_the_destination_room():
    _, errs, _ = run(door_world(mk_door(ex=999, ey=64)))
    assert any("doors[d].entry_position: expected an Entry_Position inside the destination Room b" in m for m in errs)


def test_door_overlapping_a_doorway_or_another_door():
    a = mk_room("a", "Non_Scrolling", [doorway("Non_Scrolling", "w", "left", "Non_Scrolling", "right")],
                [mk_door("d", x=0, y=96, ex=96, ey=64), mk_door("d2", x=0, y=112, ex=96, ey=64)])
    b = mk_room("b", "Horizontal_Scrolling", doors=[mk_door("e", ex=64, ey=64)])
    world = World({"a": a, "b": b}, TABLE, {"a": "one", "b": "one"}, {"one": 0},
                  [link("a", "d", "b", "e", "door"), link("b", "e", "a", "d", "door", 1), link("a", "d2", "b", "e", "door", 2)])
    _, errs, _ = run(world)
    assert any("doors[d]: expected a trigger region that overlaps no Doorway, found overlaps Doorway w" in m for m in errs)
    assert any("doors[d2]: expected a trigger region that overlaps no other Door, found overlaps Door d" in m for m in errs)


def test_door_in_the_action_safe_margin_is_a_warning():
    d = mk_door(x=0, y=96, ex=96, ey=64)
    checks, errs, warns = run(door_world(d))
    assert errs == [] and checks.ok
    assert warns == ["warning: maps/a.json:20: doors[d]: expected a Door outside the Action_Safe_Margin (R10.22), found a Door inside the left or right 8 pixels"]
    low = mk_door(y=160, ex=96, ey=64)                 # bottom edge at 192: inside the bottom 16 pixels
    assert "the bottom 16 pixels" in run(door_world(low))[2][0]
    side_on_scroll = mk_door(x=0, ex=96, ey=64)        # the side margin applies to a Non_Scrolling Room only
    assert run(door_world(side_on_scroll, type_a="Horizontal_Scrolling"))[2] == []


@pytest.mark.parametrize("room_type,width", [("Non_Scrolling", 16), ("Horizontal_Scrolling", 32)])
def test_a_room_one_row_too_tall_says_to_remove_one_row(room_type, width):
    lo = {"Non_Scrolling": 12, "Horizontal_Scrolling": 12}[room_type]
    errors = ErrorList()
    r = room(room_type=room_type, width=width, height=lo + 1, cells=(), lines={"width": 4, "height": 5})
    assert not check_dimensions(r, errors)
    [m] = msgs(errors)
    assert m.startswith(f"maps/r.json:5: height: expected ") and f"found {lo + 1} (the HUD_Band is 48 pixels tall" in m
    assert "remove one row" in m and "trim_room_row.py" in m
# -- the Room itself

def test_room_without_an_area_header_entry_and_bad_dimensions_are_reported():
    bad = room("bad", "Horizontal_Scrolling", 31, 12, (0,) * (31 * 12), entry_x=9999, entry_y=0,
               lines={"width": 7, "height": 8, "entry_x": 9, "entry_y": 10})
    errors = ErrorList()
    check_world(World({"bad": bad}, TABLE, {}, {}, []), errors)
    found = msgs(errors)
    assert any(m.startswith("maps/bad.json:7: width: expected 32 to 256 Metatiles") for m in found)
    assert any("maps/bad.json:1: area: expected a Room that is listed under rooms of an Area" in m for m in found)
    assert any("maps/bad.json:9: properties.entry_x, entry_y: expected an Entry_Position inside the Room" in m for m in found)


# ------------------------------------------------------------------------------------------------ step 4: the Room blob, end to end

import shutil  # noqa: E402
import struct  # noqa: E402
from pathlib import Path  # noqa: E402

from nesbuild.build import BuildContext, stage_load  # noqa: E402
from nesbuild.rooms import DOOR_SIZE, DOORWAY_SIZE, HEADER_SIZE  # noqa: E402
from nesbuild.schema import load_schemas  # noqa: E402
from nesbuild.build import config_stem  # noqa: E402

VALID = Path(__file__).parent / "fixtures" / "schema" / "valid_game"


def tiled(room_type, width, height, objects, floor=True, entry=(16, 144)):
    cells = [1] * (width * height)                      # cell 1 is Metatile 0 (sky), cell 2 is Metatile 1 (brick)
    if floor:
        for c in range(width):
            cells[(height - 1) * width + c] = 2
    props = [{"name": "room_type", "type": "string", "value": room_type},
             {"name": "entry_x", "type": "int", "value": entry[0]}, {"name": "entry_y", "type": "int", "value": entry[1]}]
    return {"type": "map", "orientation": "orthogonal", "infinite": False, "width": width, "height": height, "tilewidth": 16, "tileheight": 16,
            "properties": props, "tilesets": [{"firstgid": 1, "source": "metatiles.tsx"}],
            "layers": [{"type": "tilelayer", "name": "metatiles", "width": width, "height": height, "data": cells},
                       {"type": "objectgroup", "name": "things", "objects": objects}]}


def obj(kind, name, x, y, w, h, ex, ey, direction=None):
    props = [{"name": "entry_x", "type": "int", "value": ex}, {"name": "entry_y", "type": "int", "value": ey}]
    if direction:
        props.append({"name": "direction", "type": "string", "value": direction})
    return {"id": 1, "class": kind, "name": name, "x": x, "y": y, "width": w, "height": h, "properties": props}


def make_project(tmp_path, swap=False, name=None):
    """The valid_game fixture with two real Rooms: `start` (Horizontal_Scrolling, 32 by 12) and `hall` (Non_Scrolling),
    joined by a Doorway pair and by a Door pair. `swap` lists the objects in the opposite order (the output must not change)."""
    project = tmp_path / (name or ("p2" if swap else "p1"))
    shutil.copytree(VALID, project)
    start_objects = [obj("Doorway", "east", 504, 144, 8, 32, 16, 144, "right"), obj("Door", "in", 96, 144, 16, 32, 128, 144)]
    hall_objects = [obj("Doorway", "west", 0, 144, 8, 32, 464, 144, "left"), obj("Door", "out", 96, 144, 16, 32, 128, 144)]
    if swap:
        start_objects.reverse()
        hall_objects.reverse()
    (project / "maps" / "start.json").write_text(json.dumps(tiled("Horizontal_Scrolling", 32, 12, start_objects), indent=1))
    (project / "maps" / "hall.json").write_text(json.dumps(tiled("Non_Scrolling", 16, 12, hall_objects), indent=1))
    (project / "config" / "connections.yaml").write_text(
        "connections:\n  - {room: start, doorway: east, to_room: hall, to_doorway: west}\n"
        "  - {room: hall, doorway: west, to_room: start, to_doorway: east}\n"
        "doors:\n  - {room: start, door: in, to_room: hall, to_door: out}\n  - {room: hall, door: out, to_room: start, to_door: in}\n")
    return project


def load_and_build(project):
    ctx = BuildContext(project=project.resolve(), out_dir=project.parent / "out")
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    errors = ErrorList()
    return build_rooms(ctx.models, stems, ctx.rooms, errors), errors


def test_a_project_builds_its_room_blobs_and_they_decode(tmp_path):
    data, errors = load_and_build(make_project(tmp_path))
    assert not errors.items, msgs(errors)
    assert data.room_index == {"start": 0, "hall": 1}                    # Room index = order of declaration in areas.yaml (R5.8)
    assert len(data.metatile_table) == 1280 and decode_metatile_table(data.metatile_table)[1][1] == COLLISION_TYPES["solid"]
    start = decode_room_blob(data.blobs["start"])
    h = start["header"]
    assert (h["type"], h["area"], h["width"], h["height"], h["doorways"], h["doors"]) == (1, 0, 32, 12, 1, 1)
    assert (h["entry_x"], h["entry_y"]) == (16, 144)
    assert start["offsets"]["doors"] == HEADER_SIZE
    assert start["offsets"]["doorways"] == HEADER_SIZE + DOOR_SIZE
    assert start["offsets"]["map"] == HEADER_SIZE + DOOR_SIZE + DOORWAY_SIZE
    assert len(data.blobs["start"]) == HEADER_SIZE + DOOR_SIZE + DOORWAY_SIZE + 32 * 12
    assert start["doorways"] == [{"index": 0, "region": (504, 144, 8, 32), "direction": "right", "dest_room": 1, "dest_doorway": 0,
                                  "entry": (16, 144), "mode": "scroll", "flags": 0, "gate": 255}]
    assert start["doors"] == [{"index": 0, "region": (96, 144, 16, 32), "dest_room": 1, "dest_door": 0, "entry": (128, 144), "flags": 0, "gate": 255}]
    assert start["map"] == bytes([0] * (11 * 32) + [1] * 32)             # sky above, a brick floor in the bottom row
    hall = decode_room_blob(data.blobs["hall"])
    assert hall["header"]["type"] == 0
    assert hall["doorways"][0]["direction"] == "left" and hall["doorways"][0]["dest_room"] == 0


def test_room_header_bytes_10_and_11_are_reserved_and_255(tmp_path):
    data, errors = load_and_build(make_project(tmp_path))
    assert not errors.items, msgs(errors)
    for name, blob in data.blobs.items():
        assert blob[10:12] == bytes([255, 255]), name
        head = decode_room_blob(blob)["header"]
        assert (head["reserved_x"], head["reserved_y"]) == (255, 255), name
def test_room_index_follows_the_declaration_order_in_areas_yaml_not_the_name(tmp_path):
    project = make_project(tmp_path)
    areas = project / "config" / "areas.yaml"
    areas.write_text(areas.read_text().replace("rooms: [start, hall]", "rooms: [hall, start]"))
    data, errors = load_and_build(project)
    assert not errors.items, msgs(errors)
    assert data.room_index == {"hall": 0, "start": 1}
    assert decode_room_blob(data.blobs["start"])["doorways"][0]["dest_room"] == 0


def test_the_output_does_not_depend_on_the_order_of_objects_in_the_maps(tmp_path):
    a, ea = load_and_build(make_project(tmp_path))
    b, eb = load_and_build(make_project(tmp_path, swap=True))
    assert not ea.items and not eb.items
    assert a.blobs == b.blobs and a.metatile_table == b.metatile_table
    again, _ = load_and_build(make_project(tmp_path, name="p3"))
    assert again.blobs == a.blobs


def test_blob_round_trip_header_fields_equal_the_room(tmp_path):
    project = make_project(tmp_path)
    data, _ = load_and_build(project)
    for name, blob in data.blobs.items():
        text = json.loads((project / "maps" / f"{name}.json").read_text())
        decoded = decode_room_blob(blob)
        assert (decoded["header"]["width"], decoded["header"]["height"]) == (text["width"], text["height"])
        assert list(decoded["map"]) == [c - 1 for c in text["layers"][0]["data"]]


def test_doorway_to_another_area_is_a_fade_in_the_blob_and_the_list(tmp_path):
    project = make_project(tmp_path)
    two_areas = (VALID / "config" / "areas.yaml").read_text().replace("rooms: [start, hall]", "rooms: [start]")
    one = two_areas.split("areas:\n", 1)[1]
    two_areas += one.replace("Frontier Town", "Desert Canyon").replace("rooms: [start]", "rooms: [hall]")
    (project / "config" / "areas.yaml").write_text(two_areas)
    text = (project / "config" / "text.yaml").read_text()
    (project / "config" / "text.yaml").write_text(text.replace("  Frontier Town:", "  Desert Canyon: DESERT CANYON\n  Frontier Town:", 1))
    ctx = BuildContext(project=project.resolve(), out_dir=project.parent / "out")
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    errors = ErrorList()
    data = build_rooms(ctx.models, stems, ctx.rooms, errors)
    assert not errors.errors, msgs(errors)
    assert decode_room_blob(data.blobs["start"])["doorways"][0]["mode"] == "fade"
    assert decode_room_blob(data.blobs["start"])["header"]["area"] == 0 and decode_room_blob(data.blobs["hall"])["header"]["area"] == 1
    listed = data.fade_doorways()
    assert [(m.room, m.doorway, m.to_room) for m in listed] == [("start", "east", "hall"), ("start", "in", "hall"), ("hall", "out", "start"), ("hall", "west", "start")]
    assert all(m.reason for m in listed)


def test_a_project_without_a_metatile_table_is_a_config_error(tmp_path):
    project = make_project(tmp_path)
    (project / "config" / "metatiles.yaml").unlink()
    data, errors = load_and_build(project)
    assert data is None
    assert msgs(errors) == ["config/metatiles.yaml:1: metatiles: expected a Metatile_Table file (config/metatiles.yaml, R9.11), found no such file"]


def test_build_rooms_returns_nothing_when_a_rule_fails(tmp_path):
    project = make_project(tmp_path)
    doc = json.loads((project / "maps" / "start.json").read_text())
    doc["layers"][0]["data"][5] = 9                       # Metatile 8: the table has four entries
    (project / "maps" / "start.json").write_text(json.dumps(doc))
    data, errors = load_and_build(project)
    assert data is None
    assert msgs(errors)[0].startswith("maps/start.json:") and "layers[0].data[5]: expected a Metatile index from 0 to 3" in msgs(errors)[0]


def test_blob_sections_use_the_documented_sizes():
    assert (HEADER_SIZE, DOOR_SIZE, DOORWAY_SIZE) == (38, 17, 19)
    assert struct.calcsize("<2B4H2B2BH6B8H") == HEADER_SIZE

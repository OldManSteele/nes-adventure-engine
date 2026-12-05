"""Task 7.7: round trips of every ROM_Data_Table the Build_Tool emits today (P3, R5.10) and of Fixed_Point_8_8 (P6, R15.12).
Each Hypothesis test runs 200 examples (`settings(max_examples=200, deadline=None)`) and suppresses no health check.
Tables whose emitters do not exist yet (sprite_table, enemy tables, text, and so on) are covered by the tasks that write them.
Fast; no emulator."""
from __future__ import annotations

import re

from hypothesis import given, settings, strategies as st

from nesbuild.banks import PackResult, Plan, Table, format_map, format_symbols, pack, parse_map
from nesbuild.chrconv import IndexedImage, convert_indices, decode_chr
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags
from nesbuild.metatiles import COLLISION_TYPES, ROOM_TYPE_CODE, TABLE_SIZE, Metatile, MetatileTable, decode_metatile_table, emit_metatile_table
from nesbuild.palettes import AREA_PALETTE_BYTES, AreaPalettes, decode_area_palettes, emit_area_palettes
from nesbuild.physics import FIXED_MAX, FIXED_MIN, fixed_text, from_fixed, to_fixed
from nesbuild.rooms import (DIRECTIONS, DOOR_SIZE, DOORWAY_SIZE, HEADER_SIZE, MODE_FADE, MODE_SCROLL, DoorwayMode, Link, RoomChecks, World,
                            decode_room_blob, emit_room_blob)
from nesbuild.tiledload import Door, Doorway, Placement, TiledRoom

EXAMPLES = settings(max_examples=200, deadline=None)

# ------------------------------------------------------------------------------------------------ Metatile_Table

metatile = st.builds(lambda t, p, c: Metatile("m", t, p, c), st.tuples(*[st.integers(0, 255)] * 4), st.integers(0, 2),
                     st.sampled_from(sorted(COLLISION_TYPES)))


@EXAMPLES
@given(st.lists(metatile, max_size=TABLE_SIZE))
def test_p3_metatile_table_decodes_to_the_records(entries):
    blob = emit_metatile_table(MetatileTable(tuple(entries)))
    decoded = decode_metatile_table(blob)
    assert len(decoded) == TABLE_SIZE
    for i, m in enumerate(entries):
        assert decoded[i] == (m.tiles, COLLISION_TYPES[m.collision], m.palette, False)
    assert all(d == ((0, 0, 0, 0), 0, 0, False) for d in decoded[len(entries):])      # the entries after the table are zero


# ------------------------------------------------------------------------------------------------ Room blobs

ident = st.from_regex(r"[a-z][a-z0-9_]{0,6}", fullmatch=True)
u12 = st.integers(0, 4095)
regions = st.tuples(u12, u12, st.integers(1, 255), st.integers(1, 255))
entries = st.tuples(u12, u12)


@st.composite
def room_pair(draw):
    """Two Rooms with random Doors and Doorways that point at each other, and their World (no rule checks: the blob only encodes)."""
    names = ("ra", "rb")
    count = {}
    for kind in ("doorways", "doors"):
        a, b = draw(st.integers(0, 4)), draw(st.integers(0, 4))
        if (a == 0) != (b == 0):                    # a link needs a target in the other Room
            a, b = max(a, 1), max(b, 1)
        count[kind] = (a, b)
    rooms, expect = {}, {}
    for n, name in enumerate(names):
        way_ids = sorted(draw(st.lists(ident, min_size=count["doorways"][n], max_size=count["doorways"][n], unique=True)))
        door_ids = sorted(draw(st.lists(ident, min_size=count["doors"][n], max_size=count["doors"][n], unique=True)))
        room_type = draw(st.sampled_from(sorted(ROOM_TYPE_CODE)))
        width, height = draw(st.integers(1, 12)), draw(st.integers(1, 9))
        ways = tuple(Doorway(i, *draw(regions), draw(st.sampled_from(DIRECTIONS)), *draw(entries), 1) for i in way_ids)
        doors = tuple(Door(i, *draw(regions), *draw(entries), 1) for i in door_ids)
        cells = tuple(draw(st.lists(st.integers(0, 255), min_size=width * height, max_size=width * height)))
        minimap = draw(st.none() | st.tuples(st.integers(0, 254), st.integers(0, 254)))
        rooms[name] = TiledRoom(f"maps/{name}.json", name, room_type, width, height, 1, cells, *draw(entries), minimap, doorways=ways, doors=doors)
    links, modes, target = [], {}, {}
    for n, name in enumerate(names):
        other = rooms[names[1 - n]]
        for kind, objs, pool in (("doorway", rooms[name].doorways, other.doorways), ("door", rooms[name].doors, other.doors)):
            for k, o in enumerate(objs):
                to = draw(st.integers(0, len(pool) - 1))
                one_way = draw(st.booleans())
                links.append(Link(kind, "config/connections.yaml", k, name, o.id, other.name, pool[to].id, one_way, 1, 1))
                target[(kind, name, o.id)] = (to, one_way)
                if kind == "doorway":
                    modes[(name, o.id)] = DoorwayMode(name, o.id, other.name, draw(st.sampled_from((MODE_SCROLL, MODE_FADE))), "x")
    declared = draw(st.sampled_from([names, names[::-1]]))
    area_index = {"A": 0, "B": 1}
    area_of = {"ra": draw(st.sampled_from("AB")), "rb": draw(st.sampled_from("AB"))}
    world = World(rooms, None, area_of, area_index, links, declared=declared)
    return world, RoomChecks(modes), target


@EXAMPLES
@given(room_pair())
def test_p3_room_blob_decodes_to_the_room(case):
    world, checks, target = case
    order = {n: i for i, n in enumerate(world.room_order())}
    for name, room in world.rooms.items():
        blob = emit_room_blob(world, name, checks)
        d = decode_room_blob(blob)
        h = d["header"]
        assert (h["type"], h["area"], h["width"], h["height"]) == (ROOM_TYPE_CODE[room.room_type], world.area_index[world.area_of[name]],
                                                                  room.width, room.height)
        assert (h["entry_x"], h["entry_y"]) == (room.entry_x, room.entry_y)
        assert h["minimap"] == (room.minimap or (255, 255))
        assert (h["doorways"], h["doors"], h["placements"]) == (len(room.doorways), len(room.doors), 0)
        assert d["offsets"]["doors"] == HEADER_SIZE and d["offsets"]["doorways"] == HEADER_SIZE + DOOR_SIZE * len(room.doors)
        assert d["offsets"]["map"] == d["offsets"]["doorways"] + DOORWAY_SIZE * len(room.doorways)
        assert len(blob) == d["offsets"]["map"] + room.width * room.height
        assert d["map"] == bytes(room.metatiles)
        other = world.rooms["rb" if name == "ra" else "ra"]
        for i, o in enumerate(sorted(room.doors, key=lambda x: x.id)):
            to, one_way = target[("door", name, o.id)]
            assert d["doors"][i] == {"index": i, "region": (o.x, o.y, o.width, o.height), "dest_room": order[other.name], "dest_door": to,
                                     "entry": (o.entry_x, o.entry_y), "flags": int(one_way), "gate": 255}
        for i, o in enumerate(sorted(room.doorways, key=lambda x: x.id)):
            to, one_way = target[("doorway", name, o.id)]
            assert d["doorways"][i] == {"index": i, "region": (o.x, o.y, o.width, o.height), "direction": o.direction,
                                        "dest_room": order[other.name], "dest_doorway": to, "entry": (o.entry_x, o.entry_y),
                                        "mode": checks.modes[(name, o.id)].mode, "flags": int(one_way), "gate": 255}


# ------------------------------------------------------------------------------------------------ Area palettes

color = st.integers(0, 63)
palette = st.tuples(color, color, color)


@EXAMPLES
@given(st.lists(st.tuples(color, st.tuples(palette, palette, palette), st.tuples(palette, palette, palette, palette)), min_size=1, max_size=16))
def test_p3_area_table_decodes_to_the_palettes_of_every_area(areas):
    records = [AreaPalettes(f"a{i}", b, bg, sp) for i, (b, bg, sp) in enumerate(areas)]
    table = b"".join(emit_area_palettes(a) for a in records)               # the `area_table` ROM_Data_Table: one 28-byte block per Area
    assert len(table) == AREA_PALETTE_BYTES * len(records)
    assert [decode_area_palettes(a.name, table[i * 28:(i + 1) * 28]) for i, a in enumerate(records)] == records


# ------------------------------------------------------------------------------------------------ flag tables (in the map file)

def placement(kind: str, name: str) -> Placement:
    return Placement(kind, name, 0, 0, 16, 16, {}, "things", 1)


kind_st = st.sampled_from(["Item", "Enemy", "Save_Point", "Checkpoint", "Boss", "Miniboss"])
room_spec = st.lists(st.tuples(kind_st, st.from_regex(r"[a-z][a-z0-9_]{0,6}", fullmatch=True)), max_size=8)


@EXAMPLES
@given(st.lists(room_spec, min_size=1, max_size=6), st.sets(st.from_regex(r"[a-z][a-z0-9_]{0,6}", fullmatch=True), max_size=4))
def test_p3_flag_tables_decode_from_the_map_file(specs, rewards):
    rooms = {}
    for i, spec in enumerate(specs):
        seen_boss, placements = False, []
        for kind, name in spec:
            if kind in ("Boss", "Miniboss"):             # at most one per Room (R38.4)
                if seen_boss:
                    continue
                seen_boss = True
            placements.append(placement(kind, name))
        rooms[f"r{i}"] = TiledRoom(f"maps/r{i}.json", f"r{i}", "Non_Scrolling", 16, 13, 1, (0,) * 208, 8, 8, None, placements=tuple(placements))
    errors = ErrorList()
    table = assign_flags(rooms, list(rooms), errors, frozenset(rewards))
    assert table is not None and not errors.items
    parsed = parse_map(format_map(PackResult(), table))
    assert parsed["flags"] == [(e.flag_index, e.kind.replace(" ", "_"), {"room": e.room, "room_index": str(e.room_index), "name": e.name})
                               for e in table.flags]
    assert parsed["defeated"] == [(e.defeated_index, e.kind, {"room": e.room, "room_index": str(e.room_index), "name": e.name})
                                  for e in table.defeated]
    for e in table.flags:                                  # the record each Flag_Index names is the placement it was made from
        assert rooms[e.room].placements[e.placement].name == e.name
        assert (e.kind == "Item") == (rooms[e.room].placements[e.placement].kind == "Item")
    assert [e.flag_index for e in table.flags] == list(range(len(table.flags)))


# ------------------------------------------------------------------------------------------------ CHR

@EXAMPLES
@given(st.integers(1, 6), st.integers(1, 4), st.data())
def test_p3_chr_decodes_to_the_picture(cols, rows, data):
    pixels = data.draw(st.binary(min_size=64 * cols * rows, max_size=64 * cols * rows).map(lambda b: bytes(v & 3 for v in b)))
    img = IndexedImage(8 * cols, 8 * rows, pixels)
    errors = ErrorList()
    chr_bytes = convert_indices(img, "t.png", errors)
    assert chr_bytes is not None and not errors.items and len(chr_bytes) == 16 * cols * rows
    assert decode_chr(chr_bytes, cols) == img


# ------------------------------------------------------------------------------------------------ the map file, the symbol file, room_dir

table_st = st.tuples(st.lists(st.integers(1, 3000), max_size=10), st.lists(st.integers(1, 1500), max_size=3),
                     st.lists(st.integers(1, 3000), max_size=3), st.lists(st.integers(1, 40), max_size=4))


@EXAMPLES
@given(table_st)
def test_p3_map_file_symbol_file_and_room_dir_decode_to_the_placements(sizes):
    rooms, fixed, data, chrs = sizes
    tables = [Table(f"room.r{i}", bytes([i]) * s, "room", f"maps/r{i}.json", i) for i, s in enumerate(rooms)]
    tables += [Table(f"fixed_{i}", bytes(s), "fixed", "x") for i, s in enumerate(fixed)]
    tables += [Table(f"data_{i}", bytes(s), "data", "x") for i, s in enumerate(data)]
    tables += [Table(f"area{i}_chr", bytes(16 * s), "chr", "x") for i, s in enumerate(chrs)]
    errors = ErrorList()
    result = pack(tables, Plan(prg_banks=32, reserved_banks=(), fixed_code_bytes=0), errors)
    assert result is not None and not errors.items
    parsed = parse_map(format_map(result))
    assert parsed["tables"] == {p.name: (p.bank_text, p.address, p.size) for p in result.placed}
    assert all(t.name in parsed["tables"] and parsed["tables"][t.name][2] == len(t.data) for t in tables)
    labels = dict((m.group(2), int(m.group(1), 16)) for m in re.finditer(r"(?m)^al ([0-9A-F]{6}) \.(\w+)$", format_symbols(result)))
    for p in result.placed:
        label = re.sub(r"[^A-Za-z0-9_]", "_", p.name)
        assert labels[label] == p.address and labels[label + "_bank"] == p.bank
    for i in range(len(rooms)):                            # room_dir: bank, address low, address high for each Room, in Room-index order
        p = result.find(f"room.r{i}")
        assert result.room_dir[3 * i:3 * i + 3] == bytes([p.bank, p.address & 0xFF, p.address >> 8])
    assert all(p.address + p.size <= 0x10000 for p in result.placed if p.space == "PRG")


# ------------------------------------------------------------------------------------------------ P6: Fixed_Point_8_8

@EXAMPLES
@given(st.integers(FIXED_MIN, FIXED_MAX))
def test_p6_a_decimal_multiple_of_1_256_survives_the_round_trip_over_the_full_range(raw):
    value = raw / 256                                       # a decimal that is a multiple of 1/256
    assert to_fixed(value) == raw
    assert from_fixed(to_fixed(value)) == value
    assert float(fixed_text(raw)) == value                  # and so does the decimal text shown in messages

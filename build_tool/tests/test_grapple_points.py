"""Task 10.6 part B and engine fix list item 7: Grapple_Points in the Room blob (R39.14, R11.22; design 6.2; docs/spec-proposals/combat-10-6.md decisions 2 and 4).
Every test builds its Rooms in memory (no emulator, no files) and is fast. The Metatile_Table is the one of test_rooms.py: 0 sky, 1 brick
(solid), 2 ledge (platform), 3 rope (ladder). The standing Player_Hitbox is 16 by 32 at offset 0. The default Room is Horizontal_Scrolling, 32 by 13 Metatiles (512 by 208 pixels)
with a brick floor in row 12.
Engine fix list item 7: a Grapple_Point is the top corner of the end Metatile of a solid or platform run (x and y multiples of 16; of the two Metatiles under the point, left and right of
x, exactly one is solid or platform). It has no landing property: the landing is computed (rooms.grapple_landing), the hitbox centred on the point's x and its bottom on the point's y,
here (x - 8, y - 32)."""
from __future__ import annotations
import pytest
from nesbuild.diagnostics import ErrorList
from nesbuild.rooms import (GRAPPLE_SIZE, MAX_GRAPPLE_POINTS, World, check_world, decode_grapple_points, decode_room_blob, emit_grapple_points, emit_room_blob,
                            grapple_landing, grapple_points_of)
from nesbuild.tiledload import Door, Doorway, Placement
from test_rooms import SIZES, TABLE, map_json, msgs, read_map, room

ABILITIES = {"Lasso": 4, "Other_Skill": 5}
SKY, BRICK, LEDGE, ROPE = 0, 1, 2, 3
HITBOX = (16, 32, 0, 0)                                          # the World default (rooms.World.hitbox): w, h, ox, oy
def cells(room_type="Horizontal_Scrolling", **at):
    """A Room with a brick floor in the bottom row; `at` maps "rRcC" to a Metatile index."""
    cols, rows = SIZES[room_type]
    out = [SKY] * (cols * rows)
    for c in range(cols):
        out[(rows - 1) * cols + c] = BRICK
    for key, value in at.items():
        r, c = key[1:].split("c")
        out[int(r) * cols + int(c)] = value
    return out
LEDGES = dict(r6c4=LEDGE, r6c5=LEDGE, r6c18=BRICK)              # a platform run at row 6 (y 96), columns 4 and 5 (x 64 to 95), and one brick at column 18 (x 288 to 303)
def props(ability="Lasso", guards=None, **extra):
    p = {}
    if ability is not None:
        p["ability"] = ability
    if guards is not None:
        p["guards"] = guards
    p.update(extra)
    return p
def point(name="g1", x=64, y=96, line=7, **kw):
    return Placement("Grapple_Point", name, x, y, 0, 0, props(**kw), "things", line)
def world(placements=(), room_type="Horizontal_Scrolling", cell_map=None, abilities=ABILITIES, doorways=(), doors=()):
    w, h = SIZES[room_type]
    r = room("r", room_type, w, h, cells=cell_map if cell_map is not None else cells(room_type, **LEDGES), placements=tuple(placements), doorways=tuple(doorways),
             doors=tuple(doors))
    return World({"r": r}, TABLE, {"r": "one"}, {"one": 0}, [], special_abilities=dict(abilities))
def run(w):
    errors = ErrorList()
    checks = check_world(w, errors)
    return checks, msgs(errors), msgs(errors, "warning")
def blob(w):
    errors = ErrorList()
    checks = check_world(w, errors)
    assert checks.ok and not errors.errors, msgs(errors)
    return emit_room_blob(w, "r", checks)
def errors_of(*placements, **kw):
    checks, errs, _warns = run(world(placements, **kw))
    assert not checks.ok
    return errs
def test_the_world_hitbox_is_the_one_this_file_assumes():
    assert world().hitbox == HITBOX
# -- the computed landing (engine fix list item 7)
def test_the_landing_centres_the_hitbox_on_the_point_and_puts_its_bottom_on_the_point_y():
    assert grapple_landing(64, 96, HITBOX) == (56, 64)
    assert grapple_landing(112, 128, (10, 22, 3, 2)) == (104, 104)                # the hero of the games: centre x + 3 + 5, bottom y + 2 + 22
    assert grapple_landing(112, 128, (9, 22, 3, 2)) == (105, 104)                 # an odd width: the centre is ox + w // 2, as grapple.s computes it
# -- the blob
def test_a_room_without_grapple_points_adds_no_bytes_and_the_count_is_zero():
    plain = blob(world())
    d = decode_room_blob(plain)
    assert d["header"]["grapple_points"] == 0 and d["grapple_points"] == []
    assert len(plain) == 38 + 32 * 13 and plain[19] == 0
def test_grapple_points_round_trip_after_the_map_with_no_new_offset():
    w = world([point("a", 64, 96), point("b", 304, 96, ability="Other_Skill")])        # the left end of the platform run, the right end of the brick
    plain, b = blob(world()), blob(w)
    d = decode_room_blob(b)
    assert d["header"]["grapple_points"] == 2 and b[19] == 2
    assert d["grapple_points"] == [(64, 96, 56, 64, 4), (304, 96, 296, 64, 5)]
    assert len(b) == len(plain) + 2 * GRAPPLE_SIZE
    assert b[:19] == plain[:19] and b[20:len(plain)] == plain[20:]            # every other header byte, the offsets and the map are those of the plain Room
    assert d["offsets"] == decode_room_blob(plain)["offsets"] and d["map"] == decode_room_blob(plain)["map"]
    assert b == blob(w)                                                         # deterministic
def test_the_entry_is_little_endian_x_y_landing_x_landing_y_ability():
    cm = cells(r6c17=LEDGE)                                                     # x 272 to 287: the right end at x 288 = 0x0120
    b = blob(world([point("a", 0x0120, 96, ability="Lasso")], cell_map=cm))
    assert b[-GRAPPLE_SIZE:] == bytes([0x20, 0x01, 96, 0x00, 0x18, 0x01, 64, 0x00, 4])       # landing x 0x0118 = 280
def test_an_ability_may_be_given_by_its_id():
    assert decode_room_blob(blob(world([point(ability=5)])))["grapple_points"][0][4] == 5
def test_a_truncated_section_does_not_decode():
    with pytest.raises(ValueError):
        decode_grapple_points(bytes(GRAPPLE_SIZE + 1))
def ledge_cells(room_type, spots):
    """cells() with a one Metatile platform under the left end of each (x, y) spot: the Metatile right of x on the row of y."""
    return cells(room_type, **{f"r{y // 16}c{x // 16}": LEDGE for x, y in spots})
def test_sort_order_by_x_in_a_horizontal_room_and_ties_keep_tiled_order():
    spots = [(304, 64), (48, 48), (48, 64), (128, 80)]
    ps = [point("c", *spots[0]), point("a", *spots[1]), point("b", *spots[2]), point("d", *spots[3])]
    got = decode_room_blob(blob(world(ps, cell_map=ledge_cells("Horizontal_Scrolling", spots))))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(48, 48), (48, 64), (128, 80), (304, 64)]
def test_sort_order_by_y_in_a_vertical_room_and_tiled_order_in_a_non_scrolling_room():
    spots = [(32, 304), (48, 48), (16, 48)]
    ps = [point("c", *spots[0]), point("a", *spots[1]), point("b", *spots[2])]
    got = decode_room_blob(blob(world(ps, "Vertical_Scrolling", cell_map=ledge_cells("Vertical_Scrolling", spots))))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(48, 48), (16, 48), (32, 304)]
    spots = [(192, 64), (48, 64)]
    ns = [point("c", *spots[0]), point("a", *spots[1])]
    got = decode_room_blob(blob(world(ns, "Non_Scrolling", cell_map=ledge_cells("Non_Scrolling", spots))))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(192, 64), (48, 64)]
def test_eight_points_pass_and_the_ninth_is_a_config_error_naming_the_room():
    spots = lambda n: [(32 * i + 16, 96) for i in range(n)]                                 # one platform Metatile at every other column: each point is the left end of one
    mk = lambda n: [point(f"g{i}", x, y, line=10 + i) for i, (x, y) in enumerate(spots(n))]
    assert decode_room_blob(blob(world(mk(MAX_GRAPPLE_POINTS), cell_map=ledge_cells("Horizontal_Scrolling", spots(8)))))["header"]["grapple_points"] == 8
    errs = errors_of(*mk(9), cell_map=ledge_cells("Horizontal_Scrolling", spots(9)))
    assert len(errs) == 1 and "maps/r.json" in errs[0] and "Room r" in errs[0] and "at most 8" in errs[0] and "9 Grapple_Points" in errs[0]
# -- the guards data for the reachability analysis (part D)
def test_guards_are_not_in_the_blob_and_are_kept_as_build_tool_data():
    d = lambda n: Doorway(n, 0, 160, 8, 32, "left", 16, 160, 3)
    ps = [point("g1", 64, 96, guards="east, west"), point("g2", 96, 96, guards=["east"]), point("g3", 288, 96)]
    w = world(ps, doorways=[d("east"), d("west")])
    got = grapple_points_of(w.rooms["r"], w.special_abilities, w.hitbox)
    assert [(g.name, g.ability, g.guards, (g.landing_x, g.landing_y)) for g in got] == [
        ("g1", 4, ("east", "west"), (56, 64)), ("g2", 4, ("east",), (88, 64)), ("g3", 4, (), (280, 64))]
    assert len(emit_grapple_points(w.rooms["r"], w.special_abilities, w.hitbox)) == 3 * GRAPPLE_SIZE          # nine bytes each, whatever `guards` holds
# -- on the edge of a ledge (engine fix list item 7)
def test_both_ends_of_a_platform_run_and_of_a_brick_are_accepted():
    for x in (64, 96, 288, 304):
        checks, errs, _ = run(world([point("g1", x, 96)]))
        assert checks.ok and errs == [], (x, errs)
def test_a_point_off_the_metatile_grid_is_rejected():
    for x, y in ((65, 96), (64, 97), (72, 100)):
        errs = errors_of(point("g1", x, y))
        assert len(errs) == 1 and "placements[g1].position" in errs[0] and "multiples of 16" in errs[0] and "maps/r.json" in errs[0], (x, y, errs)
def test_a_point_inside_a_run_is_rejected():
    errs = errors_of(point("g1", 80, 96))                                            # columns 4 and 5 are both platform
    assert len(errs) == 1 and "placements[g1].position" in errs[0] and "inside a run" in errs[0] and "columns 4 and 5" in errs[0]
    errs = errors_of(point("g1", 64, 192))                                           # the brick floor is one run
    assert len(errs) == 1 and "inside a run" in errs[0]
def test_a_point_with_nothing_under_it_is_rejected():
    errs = errors_of(point("g1", 160, 96))
    assert len(errs) == 1 and "placements[g1].position" in errs[0] and "neither Metatile under it" in errs[0] and "row 6, columns 9 and 10" in errs[0]
def test_a_ladder_under_the_point_does_not_count_as_a_ledge():
    errs = errors_of(point("g1", 160, 96), cell_map=cells(**LEDGES, r6c10=ROPE))
    assert len(errs) == 1 and "neither Metatile under it" in errs[0]
def test_a_metatile_outside_the_room_is_not_a_ledge():
    errs = errors_of(point("g1", 512, 96), cell_map=cells(r6c31=LEDGE))             # the right end of the Room: column 32 is outside the Room
    assert not [e for e in errs if ".position" in e]                                   # column 31 is a ledge, column 32 outside: an edge
    assert [e for e in errs if ".landing" in e and "inside Room r" in e]               # but the hitbox at x 504 to 519 leaves the Room
    checks, errs, _ = run(world([point("g1", 496, 96)], cell_map=cells(r6c31=LEDGE)))  # the left end of the same Metatile: inside
    assert checks.ok and errs == []
# -- the computed landing must be free and inside the Room
def test_a_landing_that_overlaps_a_solid_metatile_is_rejected():
    errs = errors_of(point("g1", 64, 96), cell_map=cells(**LEDGES, r4c3=BRICK))       # the hitbox at x 56 to 71, y 64 to 95 overlaps column 3 of row 4 (y 64 to 79)
    assert len(errs) == 1
    for part in ("maps/r.json", "placements[g1].landing", "(56, 64)", "solid Metatile", "row 4, column 3"):
        assert part in errs[0], (part, errs[0])
    assert run(world([point("g1", 64, 96)], cell_map=cells(**LEDGES, r3c3=BRICK)))[1] == []      # y 48 to 63: just above the hitbox
def test_a_landing_on_a_ladder_metatile_is_rejected():
    errs = errors_of(point("g1", 64, 96), cell_map=cells(**LEDGES, r5c4=ROPE))
    assert len(errs) == 1 and "ladder Metatile" in errs[0] and "row 5, column 4" in errs[0] and "placements[g1].landing" in errs[0]
def test_a_one_way_platform_inside_the_landing_hitbox_is_accepted():
    assert run(world([point("g1", 64, 96)], cell_map=cells(**LEDGES, r5c3=LEDGE)))[1] == []
def test_a_landing_outside_the_room_is_rejected():
    errs = errors_of(point("g1", 64, 16), cell_map=cells(r1c4=LEDGE))                # the hitbox would start at y -16
    assert len(errs) == 1 and "inside Room r" in errs[0] and "maps/r.json" in errs[0] and "placements[g1].landing" in errs[0]
    errs = errors_of(point("g1", 0, 96), cell_map=cells(r6c0=LEDGE))                 # the left end of the Room: the hitbox would start at x -8
    assert [e for e in errs if "inside Room r" in e]
# -- the other errors
@pytest.mark.parametrize("key", ["landing_x", "landing_y"])
def test_a_landing_property_is_refused(key):
    errs = errors_of(point("g1", **{key: 64}))
    assert len(errs) == 1 and f"placements[g1].{key}" in errs[0] and "centred on the point" in errs[0] and "maps/r.json" in errs[0]
def test_a_missing_ability_is_rejected():
    errs = errors_of(point("g1", ability=None))
    assert len(errs) == 1 and "placements[g1].ability" in errs[0] and "missing" in errs[0] and "maps/r.json" in errs[0]
def test_an_ability_that_no_special_item_names_is_rejected():
    errs = errors_of(point("g1", ability="Unknown_Skill"))
    assert len(errs) == 1 and "placements[g1].ability" in errs[0] and "Lasso" in errs[0] and "Unknown_Skill" in errs[0]
    errs = errors_of(point("g1", ability=9))
    assert len(errs) == 1 and "placements[g1].ability" in errs[0]
    errs = errors_of(point("g1"), abilities={})
    assert len(errs) == 1 and "no Special_Item names an Ability" in errs[0]
def test_a_guards_entry_that_names_no_doorway_is_rejected_naming_file_and_point():
    d = Doorway("east", 504, 160, 8, 32, "right", 16, 160, 3)
    assert not [e for e in run(world([point("g1", guards="east")], doorways=[d]))[1] if "guards" in e]      # the Doorway has no connection here, so only the guards messages are looked at
    errs = [e for e in errors_of(point("g1", guards="east, nowhere"), doorways=[d]) if "guards" in e]
    assert len(errs) == 1 and "maps/r.json" in errs[0] and "placements[g1].guards" in errs[0] and '"nowhere"' in errs[0] and "east" in errs[0]
    errs = [e for e in errors_of(point("g1", guards=["east", "ghost"]), doorways=[d]) if "guards" in e]
    assert len(errs) == 1 and '"ghost"' in errs[0]
def test_a_guards_entry_may_name_a_door_of_the_room():
    door = Door("vault", 256, 160, 16, 32, 16, 160, 4)
    assert not [e for e in run(world([point("g1", guards="vault")], doors=[door]))[1] if "guards" in e]
    errs = [e for e in errors_of(point("g1", guards="vault, nowhere"), doors=[door]) if "guards" in e]
    assert len(errs) == 1 and '"nowhere"' in errs[0] and "vault" in errs[0] and "Doorway or Door" in errs[0]
# -- warnings
def test_a_point_on_a_ledge_edge_is_never_inside_the_action_safe_margin():
    """Engine fix list item 7 makes the margin warning of R11.22 unreachable for a Grapple_Point: the lowest edge is the top of the bottom Metatile row (y = height - 16, and the
    margin starts below it), and a point on the left or right edge of the Room has its landing hitbox outside the Room (an error, not a warning)."""
    cm = cells(**LEDGES)
    cm[12 * 32 + 4] = SKY                                                             # a gap in the floor at column 4: x 64, y 192 is the right end of the run of columns 0 to 3
    checks, errs, warns = run(world([point("g1", 64, 192)], cell_map=cm))
    assert checks.ok and errs == [] and not [w for w in warns if "Action_Safe_Margin" in w], (errs, warns)
    for x, cell in ((0, "r6c0"), (256, "r6c15")):                                      # Non_Scrolling, 16 Metatiles wide: the left edge, and the right end of column 15 at the right edge
        errs = errors_of(point("g2", x, 96), room_type="Non_Scrolling", cell_map=cells("Non_Scrolling", **{cell: LEDGE}))
        assert [e for e in errs if ".landing" in e and "inside Room r" in e], (x, errs)
    assert run(world([point("g3", 64, 96)]))[2] == []
# -- the Tiled loader keeps what the checks read
def test_a_tiled_grapple_point_reads_back_with_its_properties():
    objects = [{"id": 3, "class": "Grapple_Point", "name": "hook", "x": 32, "y": 16, "properties": [
        {"name": "ability", "type": "string", "value": "Lasso"}, {"name": "guards", "type": "string", "value": "east, west"}]}]
    r, errors = read_map(map_json(objects))
    assert not errors.items
    g = grapple_points_of(r, ABILITIES, HITBOX)
    assert [(p.name, p.x, p.y, p.landing_x, p.landing_y, p.ability, p.guards) for p in g] == [("hook", 32, 16, 24, -16, 4, ("east", "west"))]

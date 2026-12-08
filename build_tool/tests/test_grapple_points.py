"""Task 10.6 part B: Grapple_Points in the Room blob (R39.14, R11.22; design 6.2; docs/spec-proposals/combat-10-6.md decisions 2 and 4).
Every test builds its Rooms in memory (no emulator, no files) and is fast. The Metatile_Table is the one of test_rooms.py: 0 sky, 1 brick
(solid), 2 ledge (platform), 3 rope (ladder). The standing Player_Hitbox is 16 by 32 at offset 0, so a Player standing on the brick floor
of a 13 row Room (floor row 12, y 192) has y 160. The default Room is Horizontal_Scrolling, 32 by 13 Metatiles (512 by 208 pixels)."""
from __future__ import annotations
import pytest
from nesbuild.diagnostics import ErrorList
from nesbuild.rooms import (GRAPPLE_SIZE, MAX_GRAPPLE_POINTS, World, check_world, decode_grapple_points, decode_room_blob, emit_grapple_points, emit_room_blob,
                            grapple_points_of)
from nesbuild.tiledload import Door, Doorway, Placement
from test_rooms import SIZES, TABLE, map_json, msgs, read_map, room

ABILITIES = {"Lasso": 4, "Pickaxe_Skill": 5}
SKY, BRICK, LEDGE, ROPE = 0, 1, 2, 3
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
def props(landing=(64, 160), ability="Lasso", guards=None, **extra):
    p = {}
    if landing is not None:
        p["landing_x"], p["landing_y"] = landing
    if ability is not None:
        p["ability"] = ability
    if guards is not None:
        p["guards"] = guards
    p.update(extra)
    return p
def point(name="g1", x=64, y=100, line=7, **kw):
    return Placement("Grapple_Point", name, x, y, 0, 0, props(**kw), "things", line)
def world(placements=(), room_type="Horizontal_Scrolling", cell_map=None, abilities=ABILITIES, doorways=(), doors=()):
    w, h = SIZES[room_type]
    r = room("r", room_type, w, h, cells=cell_map if cell_map is not None else cells(room_type), placements=tuple(placements), doorways=tuple(doorways), doors=tuple(doors))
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
# -- the blob
def test_a_room_without_grapple_points_adds_no_bytes_and_the_count_is_zero():
    plain = blob(world())
    d = decode_room_blob(plain)
    assert d["header"]["grapple_points"] == 0 and d["grapple_points"] == []
    assert len(plain) == 38 + 32 * 13 and plain[19] == 0
def test_grapple_points_round_trip_after_the_map_with_no_new_offset():
    w = world([point("a", 64, 100, landing=(80, 160)), point("b", 300, 90, landing=(320, 160), ability="Pickaxe_Skill")])
    plain, b = blob(world()), blob(w)
    d = decode_room_blob(b)
    assert d["header"]["grapple_points"] == 2 and b[19] == 2
    assert d["grapple_points"] == [(64, 100, 80, 160, 4), (300, 90, 320, 160, 5)]
    assert len(b) == len(plain) + 2 * GRAPPLE_SIZE
    assert b[:19] == plain[:19] and b[20:len(plain)] == plain[20:]            # every other header byte, the offsets and the map are those of the plain Room
    assert d["offsets"] == decode_room_blob(plain)["offsets"] and d["map"] == decode_room_blob(plain)["map"]
    assert b == blob(w)                                                         # deterministic
def test_the_entry_is_little_endian_x_y_landing_x_landing_y_ability():
    b = blob(world([point("a", 0x0102, 0x0034, landing=(0x0156, 160), ability="Lasso")]))
    assert b[-GRAPPLE_SIZE:] == bytes([0x02, 0x01, 0x34, 0x00, 0x56, 0x01, 160, 0x00, 4])
def test_an_ability_may_be_given_by_its_id():
    assert decode_room_blob(blob(world([point(ability=5)])))["grapple_points"][0][4] == 5
def test_a_truncated_section_does_not_decode():
    with pytest.raises(ValueError):
        decode_grapple_points(bytes(GRAPPLE_SIZE + 1))
def test_sort_order_by_x_in_a_horizontal_room_and_ties_keep_tiled_order():
    ps = [point("c", 300, 10), point("a", 40, 20), point("b", 40, 30), point("d", 120, 5)]
    got = decode_room_blob(blob(world(ps)))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(40, 20), (40, 30), (120, 5), (300, 10)]
def test_sort_order_by_y_in_a_vertical_room_and_tiled_order_in_a_non_scrolling_room():
    land = (16, 16 * 25 - 32)
    ps = [point("c", 8, 300, landing=land), point("a", 9, 20, landing=land), point("b", 7, 20, landing=land)]
    got = decode_room_blob(blob(world(ps, "Vertical_Scrolling")))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(9, 20), (7, 20), (8, 300)]
    ns = [point("c", 200, 10, landing=(32, 160)), point("a", 40, 20, landing=(32, 160))]
    got = decode_room_blob(blob(world(ns, "Non_Scrolling")))["grapple_points"]
    assert [(x, y) for x, y, *_ in got] == [(200, 10), (40, 20)]
def test_eight_points_pass_and_the_ninth_is_a_config_error_naming_the_room():
    mk = lambda n: [point(f"g{i}", 16 * i, 100, line=10 + i) for i in range(n)]
    assert decode_room_blob(blob(world(mk(MAX_GRAPPLE_POINTS))))["header"]["grapple_points"] == 8
    errs = errors_of(*mk(9))
    assert len(errs) == 1 and "maps/r.json" in errs[0] and "Room r" in errs[0] and "at most 8" in errs[0] and "9 Grapple_Points" in errs[0]
# -- the guards data for the reachability analysis (part D)
def test_guards_are_not_in_the_blob_and_are_kept_as_build_tool_data():
    d = lambda n: Doorway(n, 0, 160, 8, 32, "left", 16, 160, 3)
    ps = [point("g1", 40, 20, guards="east, west"), point("g2", 80, 20, guards=["east"]), point("g3", 120, 20)]
    w = world(ps, doorways=[d("east"), d("west")])
    got = grapple_points_of(w.rooms["r"], w.special_abilities)
    assert [(g.name, g.ability, g.guards, (g.landing_x, g.landing_y)) for g in got] == [
        ("g1", 4, ("east", "west"), (64, 160)), ("g2", 4, ("east",), (64, 160)), ("g3", 4, (), (64, 160))]
    assert len(emit_grapple_points(w.rooms["r"], w.special_abilities)) == 3 * GRAPPLE_SIZE          # nine bytes each, whatever `guards` holds
# -- the landing position
def test_a_landing_position_on_a_solid_metatile_is_rejected():
    errs = errors_of(point("g1", landing=(128, 160)), cell_map=cells(r10c8=BRICK))
    assert len(errs) == 1
    for part in ("maps/r.json", "placements[g1].landing", "(128, 160)", "solid Metatile", "row 10, column 8"):
        assert part in errs[0], (part, errs[0])
def test_a_landing_that_overlaps_a_solid_metatile_by_one_pixel_is_rejected_and_one_pixel_less_is_accepted():
    cm = cells(r10c8=BRICK)                                     # x 128 to 143, y 160 to 175; the Player is 16 wide
    errs = errors_of(point("g1", landing=(113, 160)), cell_map=cm)
    assert "row 10, column 8" in errs[0]
    errs = errors_of(point("g1", landing=(128 - 16 + 1, 160)), cell_map=cm)
    assert "row 10, column 8" in errs[0]
    assert run(world([point("g1", landing=(112, 160))], cell_map=cm))[1] == []
    errs = errors_of(point("g1", landing=(128, 159)), cell_map=cells(r9c8=BRICK))           # the block spans y 144 to 159; the hitbox starts at y 159
    assert len(errs) == 1 and "row 9, column 8" in errs[0]
    assert run(world([point("g1", landing=(128, 160))], cell_map=cells(r9c8=BRICK)))[1] == []
def test_a_landing_whose_hitbox_touches_a_solid_metatile_without_overlap_is_accepted():
    assert run(world([point("g1", landing=(112, 160))], cell_map=cells(r10c8=BRICK)))[1] == []     # right edge at 128, the block starts at 128
    assert run(world([point("g1", landing=(64, 128))], cell_map=cells(r10c4=BRICK)))[1] == []       # bottom at 160, the block starts at 160
def test_a_landing_position_on_a_ladder_metatile_is_rejected():
    errs = errors_of(point("g1", landing=(128, 160)), cell_map=cells(r11c8=ROPE))
    assert len(errs) == 1 and "ladder Metatile" in errs[0] and "row 11, column 8" in errs[0] and "placements[g1].landing" in errs[0]
def test_a_one_way_platform_under_or_inside_the_hitbox_is_accepted():
    assert run(world([point("g1", landing=(128, 160))], cell_map=cells(r11c8=LEDGE)))[1] == []       # the platform is inside the hitbox rows 10 and 11
    assert run(world([point("g1", landing=(128, 160))], cell_map=cells(r12c8=LEDGE)))[1] == []       # and under the feet
def test_a_landing_outside_the_room_is_rejected():
    for landing in ((600, 160), (64, 400), (500, 160), (64, 180)):         # right of the Room, below it, hitbox over the right edge, hitbox below the bottom edge
        errs = errors_of(point("g1", landing=landing))
        assert len(errs) == 1 and "inside Room r" in errs[0] and "maps/r.json" in errs[0] and "placements[g1].landing" in errs[0], (landing, errs)
def test_a_negative_landing_is_rejected_naming_the_field():
    errs = errors_of(point("g1", landing=(-4, 160)))
    assert len(errs) == 1 and "placements[g1].landing_x" in errs[0] and "-4" in errs[0]
# -- the other errors
def test_a_missing_landing_position_is_rejected_per_field():
    errs = errors_of(point("g1", landing=None))
    assert len(errs) == 2 and "placements[g1].landing_x" in errs[0] and "placements[g1].landing_y" in errs[1] and all("maps/r.json" in e and "missing" in e for e in errs)
    p = Placement("Grapple_Point", "g2", 10, 10, 0, 0, {"landing_x": 64, "ability": "Lasso"}, "things", 9)
    errs = errors_of(p)
    assert len(errs) == 1 and "placements[g2].landing_y" in errs[0]
def test_a_missing_ability_is_rejected():
    errs = errors_of(point("g1", ability=None))
    assert len(errs) == 1 and "placements[g1].ability" in errs[0] and "missing" in errs[0] and "maps/r.json" in errs[0]
def test_an_ability_that_no_special_item_names_is_rejected():
    errs = errors_of(point("g1", ability="Torch"))
    assert len(errs) == 1 and "placements[g1].ability" in errs[0] and "Lasso" in errs[0] and "Torch" in errs[0]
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
def test_a_landing_farther_than_128_pixels_from_its_point_is_a_warning_only():
    checks, errs, warns = run(world([point("g1", x=64, y=100, landing=(64 + 128, 160))]))
    assert checks.ok and errs == [] and not [w for w in warns if "128" in w]               # exactly 128 away is fine
    checks, errs, warns = run(world([point("g1", x=64, y=100, landing=(64 + 129, 160))]))
    assert checks.ok and errs == []
    hit = [w for w in warns if "128 pixels" in w]
    assert len(hit) == 1 and "maps/r.json" in hit[0] and "placements[g1].landing" in hit[0] and "129 pixels" in hit[0]
    assert decode_room_blob(blob(world([point("g1", x=64, y=100, landing=(64 + 129, 160))])))["header"]["grapple_points"] == 1
def test_a_point_inside_the_action_safe_margin_is_a_warning():
    near_bottom = point("g1", x=64, y=200)                                                   # bottom 16 pixels of a Horizontal_Scrolling Room
    checks, errs, warns = run(world([near_bottom]))
    assert checks.ok and errs == []
    hit = [w for w in warns if "Action_Safe_Margin" in w]
    assert len(hit) == 1 and "placements[g1]" in hit[0] and "Grapple_Point" in hit[0] and "bottom 16 pixels" in hit[0]
    side = point("g2", x=4, y=100, landing=(64, 160))
    assert [w for w in run(world([side], "Non_Scrolling"))[2] if "left or right 8 pixels" in w]
    assert not [w for w in run(world([side]))[2] if "Action_Safe_Margin" in w]                # sides are free in a scrolling Room
    assert run(world([point("g3", x=64, y=100)]))[2] == []
# -- the Tiled loader keeps what the checks read
def test_a_tiled_grapple_point_reads_back_with_its_properties():
    objects = [{"id": 3, "class": "Grapple_Point", "name": "hook", "x": 32, "y": 16, "properties": [
        {"name": "landing_x", "type": "int", "value": 48}, {"name": "landing_y", "type": "int", "value": 16},
        {"name": "ability", "type": "string", "value": "Lasso"}, {"name": "guards", "type": "string", "value": "east, west"}]}]
    r, errors = read_map(map_json(objects))
    assert not errors.items
    g = grapple_points_of(r, ABILITIES)
    assert [(p.name, p.x, p.y, p.landing_x, p.landing_y, p.ability, p.guards) for p in g] == [("hook", 32, 16, 48, 16, 4, ("east", "west"))]

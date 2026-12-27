"""Task 12.2: Checkpoints in the Room blob and the Config_Errors of R44.31 (design 5.21, 6.2; R44.6, R44.30).
Every test builds its Rooms in memory (no emulator, no files) and is fast. The Metatile_Table is the one of test_rooms.py: 0 sky, 1 brick (solid), 2 ledge (platform), 3 rope (ladder).
The standing Player_Hitbox is 16 by 32 at offset 0; the default Room is Horizontal_Scrolling, 32 by 13 Metatiles (512 by 208 pixels) with a brick floor in row 12 (y 192), so a Checkpoint
at y 160 stands on it and y 161 overlaps it.
Blob layout (rooms.py emit_room_blob): the header byte 21 is the count (0 or 1), the section (x u16, y u16) lies between the Boss section and the Metatile_Map, so the map offset is 4 larger
and the Engine reads the Checkpoint at map offset minus 4. A Room without a Checkpoint has the blob it had before task 12.2."""
from __future__ import annotations
import pytest
from nesbuild.diagnostics import ErrorList
from nesbuild.rooms import CHECKPOINT_SIZE, World, check_world, decode_room_blob, emit_room_blob
from nesbuild.tiledload import Doorway, Placement
from test_rooms import SIZES, TABLE, msgs, room
SKY, BRICK, LEDGE, ROPE = 0, 1, 2, 3
def cells(room_type="Horizontal_Scrolling", **at):
    cols, rows = SIZES[room_type]
    out = [SKY] * (cols * rows)
    for c in range(cols):
        out[(rows - 1) * cols + c] = BRICK
    for key, value in at.items():
        r, c = key[1:].split("c")
        out[int(r) * cols + int(c)] = value
    return out
def checkpoint(name="cp", x=64, y=160, line=9, props=None):
    return Placement("Checkpoint", name, x, y, 0, 0, {"save": True} if props is None else props, "things", line)        # task 15F.4: a Checkpoint is a Save_Point (save: true) unless the test says otherwise; header byte 20 is 0 then, as before
def world(placements=(), room_type="Horizontal_Scrolling", cell_map=None, doorways=()):
    w, h = SIZES[room_type]
    r = room("r", room_type, w, h, cells=cell_map if cell_map is not None else cells(room_type), placements=tuple(placements), doorways=tuple(doorways))
    return World({"r": r}, TABLE, {"r": "one"}, {"one": 0}, [])
def run(w):
    errors = ErrorList()
    checks = check_world(w, errors)
    return checks, msgs(errors)
def checkpoint_errors(w):
    return [m for m in run(w)[1] if "Checkpoint" in m]
def blob(w):
    errors = ErrorList()
    checks = check_world(w, errors)
    assert checks.ok and not errors.errors, msgs(errors)
    return emit_room_blob(w, "r", checks)
# -- the blob
def test_a_room_without_a_checkpoint_has_count_zero_and_the_blob_it_had_before():
    plain = blob(world())
    d = decode_room_blob(plain)
    assert d["header"]["checkpoints"] == 0 and d["checkpoints"] == [] and plain[21] == 0
    assert len(plain) == 38 + 32 * 13
    assert blob(world([Placement("Item", "x", 8, 8, 0, 0, {}, "things", 3)])) == plain      # another placement kind adds nothing
def test_one_checkpoint_adds_four_bytes_before_the_map_and_moves_only_the_map_offset():
    plain, b = blob(world()), blob(world([checkpoint("a", 64, 160)]))
    d, p = decode_room_blob(b), decode_room_blob(plain)
    assert d["header"]["checkpoints"] == 1 and b[21] == 1
    assert d["checkpoints"] == [(64, 160)]
    assert len(b) == len(plain) + CHECKPOINT_SIZE
    assert d["offsets"]["map"] == p["offsets"]["map"] + CHECKPOINT_SIZE
    assert {k: v for k, v in d["offsets"].items() if k != "map"} == {k: v for k, v in p["offsets"].items() if k != "map"}
    assert b[:21] == plain[:21] and b[22:36] == plain[22:36] and d["map"] == p["map"]
    at = d["offsets"]["map"] - CHECKPOINT_SIZE                  # where the Engine reads it (fade.c checkpoint_load)
    assert b[at:at + 4] == bytes([64, 0, 160, 0])
    assert d["boss"] == []
    assert b == blob(world([checkpoint("a", 64, 160)]))          # deterministic
def test_the_position_is_little_endian_sixteen_bit_in_a_wide_room():
    cell_map = cells(r10c31=SKY)
    b = blob(world([checkpoint("far", 480, 160)], cell_map=cell_map))
    assert decode_room_blob(b)["checkpoints"] == [(480, 160)] and b[decode_room_blob(b)["offsets"]["map"] - 4:][:4] == bytes([0xE0, 1, 160, 0])
def test_a_checkpoint_on_a_platform_or_a_ladder_is_accepted():
    for kind in (LEDGE, ROPE):
        w = world([checkpoint("c", 64, 128)], cell_map=cells(r4c4=kind, r5c4=kind, r6c4=kind, r7c4=kind))
        assert checkpoint_errors(w) == [] and decode_room_blob(blob(w))["checkpoints"] == [(64, 128)]
def test_a_checkpoint_standing_exactly_on_the_floor_is_accepted():
    assert checkpoint_errors(world([checkpoint("c", 64, 160)])) == []
# -- R44.31
def test_a_checkpoint_whose_hitbox_overlaps_a_solid_metatile_is_rejected_naming_the_file_and_the_checkpoint():
    w = world([checkpoint("lava_bank", 64, 161, line=12)])
    checks, errs = run(w)
    assert not checks.ok
    found = [m for m in errs if "Checkpoint lava_bank" in m]
    assert len(found) == 1
    assert "maps/r.json" in found[0] and "R44.31" in found[0] and "solid Metatile at row 12, column 4" in found[0] and "(64, 161)" in found[0]
def test_a_checkpoint_inside_a_wall_is_rejected():
    w = world([checkpoint("in_wall", 64, 96)], cell_map=cells(r6c4=BRICK))
    assert any("Checkpoint in_wall" in m and "solid Metatile at row 6, column 4" in m for m in run(w)[1])
def test_the_solid_test_uses_the_whole_hitbox_not_the_point():
    w = world([checkpoint("edge", 72, 96)], cell_map=cells(r7c5=BRICK))       # the hitbox at x 72 spans columns 4 and 5 and rows 6 to 7: the brick at row 7, column 5 is under its bottom right
    assert any("Checkpoint edge" in m and "row 7, column 5" in m for m in run(w)[1])
def test_a_checkpoint_whose_hitbox_overlaps_a_doorway_trigger_region_is_rejected_naming_the_file_and_the_checkpoint():
    door = Doorway("east", 496, 144, 16, 32, "right", 16, 160, 20)
    w = world([checkpoint("gate_side", 490, 160, line=14)], doorways=[door])
    found = [m for m in run(w)[1] if "Checkpoint gate_side" in m]
    assert len(found) == 1 and "maps/r.json" in found[0] and "Doorway east" in found[0] and "R44.31" in found[0]
def test_a_checkpoint_just_clear_of_a_doorway_region_is_accepted():
    door = Doorway("east", 496, 144, 16, 32, "right", 16, 160, 20)
    assert checkpoint_errors(world([checkpoint("clear", 480, 160)], doorways=[door])) == []       # the hitbox ends at x 495, the region starts at 496
def test_an_unnamed_checkpoint_is_named_by_its_position():
    errs = [m for m in run(world([checkpoint("", 64, 161)]))[1] if "Checkpoint" in m]
    assert len(errs) == 1 and "(64, 161)" in errs[0] and "maps/r.json" in errs[0]
def test_a_checkpoint_outside_the_room_is_rejected():
    errs = checkpoint_errors(world([checkpoint("gone", 600, 160)]))
    assert len(errs) == 1 and "Checkpoint gone" in errs[0] and "inside Room r" in errs[0]
def test_a_second_checkpoint_in_a_room_is_rejected():
    errs = checkpoint_errors(world([checkpoint("a", 64, 160), checkpoint("b", 128, 160)]))
    assert len(errs) == 1 and "at most one Checkpoint" in errs[0] and "maps/r.json" in errs[0]
@pytest.mark.parametrize("room_type", ["Non_Scrolling", "Vertical_Scrolling"])
def test_the_blob_holds_the_checkpoint_in_every_room_type(room_type):
    _cols, rows = SIZES[room_type]
    y = (rows - 2) * 16 - 16
    b = blob(world([checkpoint("c", 48, y)], room_type=room_type))
    assert decode_room_blob(b)["checkpoints"] == [(48, y)]

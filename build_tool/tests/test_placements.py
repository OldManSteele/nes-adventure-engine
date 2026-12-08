"""Task 10.4 part A: Enemy placements in the Room blob (R29.21, R29.27; design 5.6, 6.2) and the Sprite count byte of `enemy_param_table`.
Build_Tool only, no emulator. Rooms are the probe Rooms of games/combat_probe (start: 8 placements, Horizontal_Scrolling; hub: 5, Non_Scrolling)."""
from __future__ import annotations
import dataclasses
import struct
from pathlib import Path
import pytest
from nesbuild.diagnostics import ErrorList
from nesbuild.enemies import (MAX_PLACEMENTS_PER_ROOM, PARAM_ROW, PARAM_SPRITES, PLACEMENT_SIZE, check_enemy_placements, decode_enemy_param_table,
                              decode_enemy_placements, emit_enemy_param_table, emit_enemy_placements, enemy_names, sorted_enemy_placements)
from nesbuild.rooms import build_rooms, decode_room_blob
from nesbuild.schema import load_schemas
from nesbuild.build import config_stem
from nesbuild.tiledload import Placement
from test_sprites import BuildContext, stage_load
REPO = Path(__file__).resolve().parents[2]
def _ctx():
    ctx = BuildContext(project=(REPO / "games" / "combat_probe").resolve(), out_dir=REPO / "build" / "placement-test")
    stage_load(ctx)
    return ctx
@pytest.fixture(scope="module")
def ctx():
    return _ctx()
def _build(ctx, rooms=None):
    errors = ErrorList()
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return build_rooms(ctx.models, stems, rooms or ctx.rooms, errors, True), errors
@pytest.fixture(scope="module")
def built(ctx):
    data, errors = _build(ctx)
    assert data is not None, [e.format() for e in errors.errors]
    return data
def _index(ctx):
    return {n: i for i, n in enumerate(enemy_names(ctx.models))}
def test_probe_rooms_hold_five_and_eight_placements(built):
    assert decode_room_blob(built.blobs["hub"])["header"]["placements"] == 5
    assert decode_room_blob(built.blobs["start"])["header"]["placements"] == 8
    assert decode_room_blob(built.blobs["climb"])["header"]["placements"] == 3          # task 10.4 part C2
def test_scrolling_room_is_sorted_by_x_and_hub_keeps_tiled_order(ctx, built):
    idx = _index(ctx)
    start = decode_room_blob(built.blobs["start"])["placements"]
    assert [x for _d, x, _y in start] == [72, 120, 200, 320, 400, 520, 600, 700]
    assert [d for d, _x, _y in start] == [idx[n] for n in ("sentry", "bat", "walker", "wave", "grunt", "plated", "gunner", "ghost")]
    hub = decode_room_blob(built.blobs["hub"])["placements"]
    assert hub == [(idx["grunt"], 64, 160), (idx["bat"], 128, 80), (idx["zapper"], 200, 160), (idx["dazed"], 160, 160), (idx["bruiser"], 32, 160)]
def test_section_offsets_and_map_follow_the_placements(built):
    d = decode_room_blob(built.blobs["start"])
    o = d["offsets"]
    assert o["items"] - o["placements"] == 8 * PLACEMENT_SIZE and o["map"] == o["items"]
    assert len(d["map"]) == 48 * 13
def test_vertical_room_sorts_by_y(ctx):
    room = ctx.rooms["climb"]
    ps = tuple(Placement("Enemy", n, 8, y, 0, 0, {}, "things", i + 1) for i, (n, y) in enumerate((("grunt", 300), ("bat", 20), ("wave", 20))))
    got = sorted_enemy_placements(dataclasses.replace(room, placements=ps))
    assert [p.name for p in got] == ["bat", "wave", "grunt"]            # ties keep the Tiled order
def test_placement_round_trip_and_determinism(ctx, built):
    room = ctx.rooms["start"]
    blob = emit_enemy_placements(room, _index(ctx))
    assert blob == emit_enemy_placements(room, _index(ctx))
    assert decode_enemy_placements(blob) == [struct.unpack("<BHH", blob[i:i + 5]) for i in range(0, len(blob), 5)]
    assert _build(ctx)[0].blobs == built.blobs
    with pytest.raises(ValueError):
        decode_enemy_placements(blob[:-1])
def _with(ctx, name, ps):
    rooms = dict(ctx.rooms)
    rooms[name] = dataclasses.replace(rooms[name], placements=tuple(ps))
    return rooms
def test_255_placements_pass_and_256_is_a_config_error_naming_the_room(ctx):
    mk = lambda n: [Placement("Enemy", "grunt", i, 16, 0, 0, {}, "things", i + 1) for i in range(n)]
    data, errors = _build(ctx, _with(ctx, "hub", mk(MAX_PLACEMENTS_PER_ROOM)))
    assert data is not None and decode_room_blob(data.blobs["hub"])["header"]["placements"] == 255
    data, errors = _build(ctx, _with(ctx, "hub", mk(256)))
    assert data is None
    text = [e.format() for e in errors.errors]
    assert any("hub" in t and "maps/hub.json" in t and "255" in t and "256" in t for t in text), text
def test_unknown_enemy_and_out_of_range_position_are_config_errors(ctx):
    ps = [Placement("Enemy", "nobody", 1, 1, 0, 0, {}, "things", 7), Placement("Enemy", "grunt", -4, 1, 0, 0, {}, "things", 8)]
    errors = ErrorList()
    check_enemy_placements(ctx.models, _with(ctx, "hub", ps), errors)
    text = [e.format() for e in errors.errors]
    assert len(text) == 2 and "nobody" in text[0] and "-4" in text[1]
def test_param_row_byte_7_is_the_sprite_count(ctx):
    blob = emit_enemy_param_table(ctx.models)
    assert PARAM_SPRITES == 7 and PARAM_ROW == 8
    names = enemy_names(ctx.models)
    counts = [blob[1 + i * PARAM_ROW + 7] for i in range(blob[0])]
    assert counts == [4 if n == "titan" else 1 for n in names]          # every probe Enemy uses the 1x1 spark sprite, except titan (giant, 2 by 2 Tiles)
    rows = decode_enemy_param_table(blob, [1] * blob[0])
    assert [r.sprites for r in rows] == counts
def test_other_builds_carry_no_placements(ctx):
    data = build_rooms(ctx.models, {n: config_stem(n, load_schemas()) for n in ctx.models}, ctx.rooms, ErrorList())
    assert all(decode_room_blob(b)["header"]["placements"] == 0 for b in data.blobs.values())

"""Task 11.1 part A: the Boss section of the Room blob, the `boss_table` and the R32.9 Config_Error (R32.1, R32.9, R6.17; design 6.2).
Build_Tool only, no emulator. Rooms are the probe Rooms of games/combat_probe with Boss placements added in memory."""
from __future__ import annotations
import dataclasses
import struct
from pathlib import Path
import pytest
from nesbuild.bosses import ROW, SECTION_SIZE, check_boss_placements, decode_boss_table, emit_boss_table
from nesbuild.build import config_stem
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags
from nesbuild.rooms import build_rooms, decode_room_blob
from nesbuild.schema import load_schemas
from nesbuild.tiledload import Placement
from test_sprites import BuildContext, stage_load
REPO = Path(__file__).resolve().parents[2]
BOSSES = {"bosses": [
    {"name": "warden", "health": 40, "contact_damage": 2, "title_card": "msg.dynamite", "title_card_frames": 90, "music": "theme", "armor": 2},
    {"name": "alpha", "health": 9, "contact_damage": 0, "title_card": "msg.nothere"}]}
@pytest.fixture(scope="module")
def ctx():
    c = BuildContext(project=(REPO / "games" / "combat_probe").resolve(), out_dir=REPO / "build" / "boss-room-test")
    stage_load(c)
    c.models["bosses.yaml"] = BOSSES
    return c
def _boss(name="warden", x=300, y=96, line=40):
    return Placement("Boss", name, x, y, 16, 16, {}, "things", line)
def _room(ctx, room, *extra):
    """The Room `room` with every Enemy placement removed and `extra` added."""
    r = ctx.rooms[room]
    return dataclasses.replace(r, placements=tuple(p for p in r.placements if p.kind not in ("Enemy",)) + tuple(extra))
def _rooms(ctx, **changes):
    return {**ctx.rooms, **changes}
def _build(ctx, rooms):
    errors = ErrorList()
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return build_rooms(ctx.models, stems, rooms, errors, True), errors
def _texts(errors):
    return [e.format() for e in errors.errors]
def test_boss_table_rows_are_sorted_by_name(ctx):
    blob = emit_boss_table(ctx.models)
    assert len(blob) == 1 + 2 * ROW
    alpha, warden = decode_boss_table(blob)
    strings = list(ctx.models["text.yaml"]["strings"])
    tracks = [t["name"] for t in ctx.models["audio.yaml"]["tracks"]]
    assert warden[:7] == (40, 2, strings.index("msg.dynamite"), 90, tracks.index("theme"), 0xFF, 2)
    assert warden[7:9] == (0xFF, 0) and warden[9:13] == (16, 16, 0, 0)       # no Archetype and no sprite in this in-memory record: the 16 x 16 fallback; Hit_Reaction none
    assert alpha[:7] == (9, 0, 0xFF, 120, 0xFF, 0xFF, 0)
def test_no_boss_gives_no_table():
    assert emit_boss_table({}) == b""
def test_boss_section_bytes_and_offsets(ctx):
    rooms = _rooms(ctx, start=_room(ctx, "start", _boss("warden", 300, 96)))
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    blob = data.blobs["start"]
    d = decode_room_blob(blob)
    o = d["offsets"]
    assert o["map"] - o["boss"] == SECTION_SIZE
    assert blob[o["boss"]: o["map"]] == bytes([1]) + struct.pack("<HH", 300, 96) + bytes([0])       # warden is index 1 (sorted), the first Room with a Boss is Defeated_Flag 0
    assert d["boss"] == [(1, 300, 96, 0)]
    assert d["placements"] == [] and len(d["map"]) == d["header"]["width"] * d["header"]["height"]
    assert decode_room_blob(data.blobs["hub"])["boss"] == []
def test_defeated_flag_index_follows_room_order(ctx):
    order = [n for n in ctx.rooms]
    first, second = "hub", "start"
    rooms = _rooms(ctx, **{first: _room(ctx, first, _boss("alpha")), second: _room(ctx, second, _boss("warden"))})
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    flags = assign_flags(rooms, sorted(data.room_index, key=data.room_index.get), ErrorList())
    for name in (first, second):
        assert decode_room_blob(data.blobs[name])["boss"][0][3] == flags.defeated_of(name, len(rooms[name].placements) - 1)
    assert order
@pytest.mark.parametrize("kind", ["Enemy", "Item", "Checkpoint"])
def test_boss_with_other_placement_is_rejected(ctx, kind):
    other = Placement(kind, "grunt" if kind == "Enemy" else "thing", 20, 20, 8, 8, {}, "things", 77)
    rooms = _rooms(ctx, start=_room(ctx, "start", _boss(), other))
    data, errors = _build(ctx, rooms)
    assert data is None
    text = " ".join(_texts(errors))
    assert ctx.rooms["start"].file in text and f"placements[{other.name}]" in text and "R32.9" in text and "Boss warden" in text
def test_hazard_marker_and_reward_marker_are_allowed(ctx):
    extra = (_boss(), Placement("Hazard_Marker", "spikes", 8, 8, 8, 8, {}, "things", 41), Placement("Reward_Marker", "reward", 64, 64, 8, 8, {}, "things", 42))
    rooms = _rooms(ctx, start=_room(ctx, "start", *extra))
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    assert decode_room_blob(data.blobs["start"])["boss"] == [(1, 300, 96, 0)]
def test_unknown_boss_name_is_rejected(ctx):
    rooms = _rooms(ctx, start=_room(ctx, "start", _boss("nobody")))
    data, errors = _build(ctx, rooms)
    assert data is None and "nobody" in " ".join(_texts(errors))
def test_two_bosses_in_one_room_are_still_rejected(ctx):
    room = _room(ctx, "start", _boss("warden", line=40), _boss("alpha", line=41))
    errors = ErrorList()
    flags = assign_flags({**ctx.rooms, "start": room}, ["start"], errors)
    assert flags is None
    assert any("at most one Boss placement in a Room" in t for t in _texts(errors))
def test_room_without_boss_is_unchanged_by_the_boss_code(ctx):
    plain, errors = _build(ctx, ctx.rooms)
    assert plain is not None, _texts(errors)
    for name, blob in plain.blobs.items():
        d = decode_room_blob(blob)
        assert d["boss"] == [] and d["offsets"]["boss"] == d["offsets"]["map"]

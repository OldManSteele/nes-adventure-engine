"""Task 11.4 part A: the Ability table and the Ability_Gate data in the Build_Tool (R39.1, R39.3, R39.12, R1.33, R11.11, R11.25; design 5.3, 5.8). Build_Tool only, no emulator."""
from __future__ import annotations
import copy
import struct
import pytest
from nesbuild.abilities import (GATE_HEAD, GUARD_DOOR, GUARD_DOORWAY, GUARD_ITEM, check_abilities, decode_ability_table, decode_gates, emit_ability_table, emit_gates, read_gates)
from nesbuild.diagnostics import ErrorList
from nesbuild.rooms import NO_GATE, decode_room_blob, emit_room_blob, check_world
from nesbuild.tiledload import Door, Doorway, Placement
from test_grapple_points import ABILITIES, cells
from test_items import _build, _room, _texts, ctx  # noqa: F401
from test_reach import mk
from test_rooms import link
from nesbuild.rooms import World
from test_rooms import TABLE
def gate(ability="Dynamite", guards="east", x=64, y=32, w=16, h=48, line=9, **props):
    p = {"ability": ability, "guards": guards, **props}
    return Placement("Ability_Gate", "g", x, y, w, h, {k: v for k, v in p.items() if v is not None}, "things", line)
def item(name, x=16, y=16, line=7):
    return Placement("Item", name, x, y, 16, 16, {}, "things", line)
def test_ability_table_rows(ctx):
    t = decode_ability_table(emit_ability_table(ctx.models))
    keys = sorted(ctx.models["text.yaml"]["strings"])
    assert t == [(3, 0, keys.index("msg.dynamite")), (4, 0, keys.index("msg.lasso")), (7, 0, keys.index("msg.melee_skill")), (8, 0, keys.index("msg.zap_skill"))]
    assert emit_ability_table({}) == b""
def test_ability_id_range_and_unique(ctx):
    for bad in (16, -1, 99):
        models = copy.deepcopy(dict(ctx.models))
        models["abilities.yaml"]["abilities"][0]["id"] = bad
        errors = ErrorList()
        check_abilities(models, errors)
        assert any("0 to 15" in m and "abilities[Dynamite].id" in m for m in _texts(errors)), _texts(errors)
    models = copy.deepcopy(dict(ctx.models))
    models["abilities.yaml"]["abilities"][1]["id"] = 3
    errors = ErrorList()
    check_abilities(models, errors)
    assert any("used once" in m for m in _texts(errors)), _texts(errors)
    errors = ErrorList()
    check_abilities(ctx.models, errors)
    assert not errors.errors
def test_gate_bytes_and_doorway_gate_byte(ctx):
    rooms = {"start": _room(ctx, "start", item("heart"), gate("Lasso", "east, heart", message="msg.lasso"), gate("Dynamite", "east"))}
    data, errors = _build(ctx, rooms)
    assert data is None and any("two Ability_Gates" in m for m in _texts(errors)), _texts(errors)
    rooms = {"start": _room(ctx, "start", item("heart"), gate("Lasso", "east, heart", message="msg.lasso"), gate(3, "heart", x=128, y=16, w=32, h=16))}
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["header"]["gates"] == 2
    assert d["gates"] == [{"ability": 4, "region": (64, 32, 16, 48), "guards": [(GUARD_DOORWAY, 0), (GUARD_ITEM, 0)]},
                          {"ability": 3, "region": (128, 16, 32, 16), "guards": [(GUARD_ITEM, 0)]}]
    assert [g["gate"] for g in d["doorways"]] == [0]
    assert d["offsets"]["markers"] - d["offsets"]["gates"] == (GATE_HEAD + 4) + (GATE_HEAD + 2)
    raw = data.blobs["start"][d["offsets"]["gates"]: d["offsets"]["markers"]]
    assert raw == struct.pack("<BHHHHB", 4, 64, 32, 16, 48, 2) + bytes([0, 0, 2, 0]) + struct.pack("<BHHHHB", 3, 128, 16, 32, 16, 1) + bytes([2, 0])
    assert raw == emit_gates(read_gates(ctx.models, rooms["start"]))
    assert d["offsets"]["boss"] == d["offsets"]["markers"]


def test_door_gate_byte():
    east = Doorway("east", 504, 160, 8, 32, "right", 16, 160, 3)
    west = Doorway("west", 0, 160, 8, 32, "left", 480, 160, 3)
    vault, back = Door("vault", 256, 160, 16, 32, 16, 160, 4), Door("back", 256, 160, 16, 32, 256, 160, 4)
    models = {"abilities.yaml": {"abilities": [{"name": n, "id": i, "effect": "weapon_unlock", "message": "m"} for n, i in ABILITIES.items()]}, "text.yaml": {"strings": {"m": "M"}}}
    a = mk("A", [gate("Lasso", "vault"), gate("Lasso", "east", x=96, y=0, w=16, h=16)], [east], [vault])
    rooms = {"A": a, "B": mk("B", doorways=[west]), "C": mk("C", doors=[back])}
    links = [link("A", "east", "B", "west"), link("B", "west", "A", "east"), link("A", "vault", "C", "back", kind="door", index=0), link("C", "back", "A", "vault", kind="door", index=1)]
    w = World(rooms, TABLE, {"A": "one", "B": "one", "C": "one"}, {"one": 0}, links, declared=("A", "B", "C"), special_abilities=dict(ABILITIES))
    errors = ErrorList()
    checks = check_world(w, errors)
    assert checks.ok, _texts(errors)
    gates = read_gates(models, a, errors)
    assert not errors.errors and [g.guards for g in gates] == [((GUARD_DOOR, 0),), ((GUARD_DOORWAY, 0),)]
    d = decode_room_blob(emit_room_blob(w, "A", checks, gates=gates))
    assert [x["gate"] for x in d["doors"]] == [0] and [x["gate"] for x in d["doorways"]] == [1]
    plain = decode_room_blob(emit_room_blob(w, "A", checks))
    assert [x["gate"] for x in plain["doors"] + plain["doorways"]] == [NO_GATE, NO_GATE] and plain["gates"] == [] and plain["header"]["gates"] == 0


def test_unknown_guard_is_a_config_error_naming_file_and_field(ctx):
    data, errors = _build(ctx, {"start": _room(ctx, "start", gate(guards="east, nowhere"))})
    assert data is None
    msgs = _texts(errors)
    assert any("placements[g].guards" in m and '"nowhere"' in m and ".json" in m for m in msgs), msgs


def test_empty_guards_is_a_config_error(ctx):
    for guards in ("", None, " , "):
        data, errors = _build(ctx, {"start": _room(ctx, "start", gate(guards=guards))})
        assert data is None
        assert any("placements[g].guards" in m and "at least one" in m for m in _texts(errors)), _texts(errors)


def test_unknown_ability_and_message_are_config_errors(ctx):
    for kw, field in (({"ability": "Nope"}, "ability"), ({"ability": 9}, "ability"), ({"message": "msg.none"}, "message")):
        data, errors = _build(ctx, {"start": _room(ctx, "start", gate(**{"ability": "Lasso", **kw}))})
        assert data is None and any(f"placements[g].{field}" in m for m in _texts(errors)), _texts(errors)


def test_five_gates_in_a_room_is_a_config_error_naming_room_and_count(ctx):
    data, errors = _build(ctx, {"start": _room(ctx, "start", item("heart"), *[gate("Lasso", "heart", x=16 * i, y=0, w=16, h=16) for i in range(4)])})
    assert data is not None, _texts(errors)
    assert decode_room_blob(data.blobs["start"])["header"]["gates"] == 4
    five = [gate("Lasso", "heart", x=16 * i, y=0, w=16, h=16) for i in range(5)]
    data, errors = _build(ctx, {"start": _room(ctx, "start", item("heart"), *five)})
    assert data is None
    assert any("start" in m and "5 override regions in Room start" in m for m in _texts(errors)), _texts(errors)


def test_project_without_gates_is_unchanged(ctx):
    data, errors = _build(ctx, {"start": _room(ctx, "start", item("heart"))})
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["gates"] == [] and d["header"]["gates"] == 0 and [g["gate"] for g in d["doorways"]] == [NO_GATE]
    assert d["offsets"]["gates"] == d["offsets"]["markers"] == d["offsets"]["boss"]


def test_project_without_items_ignores_gates(ctx):
    del ctx.models["items.yaml"]
    data, errors = _build(ctx, {"start": _room(ctx, "start", gate())})
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["gates"] == [] and [g["gate"] for g in d["doorways"]] == [NO_GATE]

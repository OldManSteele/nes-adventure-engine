"""Task 11.3 part A: Items, Drops and Boss rewards in the Build_Tool (R40.9, R41.5, R42.2, R42.7, R42.8, R42.19, R43.12; design 5.8, 5.18, 5.21). Build_Tool only, no emulator.
Rooms are the probe Rooms of games/combat_probe with Boss placements added in memory."""
from __future__ import annotations
import copy
import dataclasses
import struct
from pathlib import Path
import pytest
from nesbuild.build import config_stem
from nesbuild.codegen import config_constants
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags
from nesbuild.items import (EFFECTS, NONE, NO_POSITION, ROW, check_items, check_room_items, decode_enemy_drop_table, decode_item_table, drop_timing, emit_enemy_drop_table,
                            emit_item_table)
from nesbuild.rooms import build_rooms, decode_room_blob, _collision_at
from nesbuild.schema import load_schemas
from nesbuild.sprites import read_sprite_defs
from nesbuild.tiledload import Placement
from test_sprites import BuildContext, stage_load

REPO = Path(__file__).resolve().parents[2]
ITEMS = {"items": [
    {"name": "heart", "effect": "restore_health", "amount": 10, "sprite": "spark"},
    {"name": "clip", "effect": "add_temporary_weapon", "amount": 30, "temporary_weapon": "rapid_fire", "sprite": "spark", "requires_ability": "Lasso"},
    {"name": "shells", "effect": "add_item_ammo", "amount": 3, "special_item": "dynamite_blast", "sprite": "spark"},
    {"name": "tank", "effect": "raise_max_health", "amount": 20, "sprite": "spark"},
    {"name": "dyn", "effect": "grant_ability", "ability": "Dynamite", "sprite": "giant"},
    {"name": "life", "effect": "extra_life", "sprite": "spark"}]}
BOSSES = {"bosses": [{"name": "warden", "health": 40, "contact_damage": 2, "title_card": "msg.dynamite", "sprite": "giant", "reward": {"item": "dyn"}}]}


@pytest.fixture()
def ctx():
    c = BuildContext(project=(REPO / "games" / "combat_probe").resolve(), out_dir=REPO / "build" / "items-test")
    stage_load(c)
    c.models = dict(c.models)
    c.models["items.yaml"] = copy.deepcopy(ITEMS)
    c.models["bosses.yaml"] = copy.deepcopy(BOSSES)
    return c


def _index(ctx):
    return {d.name: i for i, d in enumerate(read_sprite_defs(ctx.models))}


def _room(ctx, room, *extra):
    r = ctx.rooms[room]
    return dataclasses.replace(r, placements=tuple(p for p in r.placements if p.kind != "Enemy") + tuple(extra))


def _boss(x=48, y=96, line=40):
    return Placement("Boss", "warden", x, y, 16, 16, {}, "things", line)


def _marker(x, y, line=41):
    return Placement("Reward_Marker", "reward", x, y, 16, 16, {}, "things", line)


def _build(ctx, rooms):
    errors = ErrorList()
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    return build_rooms(ctx.models, stems, {**ctx.rooms, **rooms}, errors, True), errors


def _texts(errors):
    return [e.format() for e in errors.errors]


def _cell(ctx, room, kind):
    """The pixel position of a Metatile of collision `kind` in `room` (or of one that is not `kind`, with kind prefixed by '!')."""
    r, table = ctx.rooms[room], None
    from nesbuild.metatiles import table_from_models
    table = table_from_models(ctx.models)
    for row in range(r.height):
        for col in range(r.width):
            c = _collision_at(r, table, row, col)
            if (c == kind) if not kind.startswith("!") else (c != kind[1:]):
                return col * 16, row * 16
    raise AssertionError(kind)


# ------------------------------------------------------------------------------------------------ item_table
def test_item_table_bytes_decode(ctx):
    blob = emit_item_table(ctx.models, _index(ctx))
    assert len(blob) == 1 + 6 * ROW
    rows = dict(zip(sorted(i["name"] for i in ITEMS["items"]), decode_item_table(blob)))
    idx = _index(ctx)
    abilities = {a["name"]: a["id"] for a in ctx.models["abilities.yaml"]["abilities"]}
    temps = sorted(w["name"] for w in ctx.models["weapons.yaml"]["temporary_weapons"])
    mains = len(ctx.models["weapons.yaml"]["main_weapons"])
    specials = [s["name"] for s in ctx.models["weapons.yaml"]["special_items"]]
    assert rows["heart"] == (EFFECTS.index("restore_health"), 10, NONE, NONE, idx["spark"], 0)
    assert rows["clip"] == (1, 30, temps.index("rapid_fire"), abilities["Lasso"], idx["spark"], 0)
    assert rows["shells"] == (2, 3, mains + specials.index("dynamite_blast"), NONE, idx["spark"], 0)
    assert rows["tank"] == (3, 20, NONE, NONE, idx["spark"], 1)           # protected by effect
    assert rows["dyn"] == (4, abilities["Dynamite"], NONE, NONE, idx["giant"], 1)
    assert rows["life"] == (5, 1, NONE, NONE, idx["spark"], 0)


def test_item_table_rows_follow_sorted_names(ctx):
    rows = decode_item_table(emit_item_table(ctx.models, _index(ctx)))
    assert [r[0] for r in rows] == [1, 4, 0, 5, 2, 3]       # clip dyn heart life shells tank


def test_no_items_gives_no_tables(ctx):
    del ctx.models["items.yaml"]
    assert emit_item_table(ctx.models, _index(ctx)) == b"" and emit_enemy_drop_table(ctx.models) == b""
    assert decode_item_table(b"") == []


def test_decode_rejects_a_wrong_length():
    with pytest.raises(ValueError):
        decode_item_table(bytes([2]) + bytes(ROW))
    with pytest.raises(ValueError):
        decode_enemy_drop_table(b"\x00")


# ------------------------------------------------------------------------------------------------ the Drop columns
def test_enemy_drop_table_bytes(ctx):
    enemies = ctx.models["enemies.yaml"]["enemies"]
    names = sorted(e["name"] for e in enemies)
    assert emit_enemy_drop_table(ctx.models) == bytes([NONE, 0]) * len(names)     # no Enemy has a drop: every row is none (the table is always emitted with Items: drop_roll links against it)
    for e in enemies:
        if e["name"] == "bat":
            e["drop"] = {"item": "heart", "probability": 25}
        if e["name"] == "grunt":
            e["drop"] = {"item": "tank", "probability": 100}
        if e["name"] == "walker":
            e["drop"] = {"item": "life"}
    rows = decode_enemy_drop_table(emit_enemy_drop_table(ctx.models))
    assert len(rows) == len(names)
    ids = {"heart": 2, "life": 3, "tank": 5}
    assert rows[names.index("bat")] == (ids["heart"], 25) and rows[names.index("grunt")] == (5, 100) and rows[names.index("walker")] == (3, 0)
    assert rows[names.index("plated")] == (NONE, 0)


# ------------------------------------------------------------------------------------------------ the Boss section
def test_boss_section_without_items_stays_six_bytes(ctx):
    del ctx.models["items.yaml"]
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss())})
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["offsets"]["map"] - d["offsets"]["boss"] == 6 and len(d["boss"][0]) == 4


def test_reward_extension_with_a_configured_position(ctx):
    ctx.models["bosses.yaml"]["bosses"][0]["reward"].update(x=_cell(ctx, "start", "!solid")[0], y=_cell(ctx, "start", "!solid")[1])
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss(), _marker(5, 6))})        # the configured position wins over the marker
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["offsets"]["map"] - d["offsets"]["boss"] == 12
    x, y = _cell(ctx, "start", "!solid")
    flags = assign_flags({**ctx.rooms, "start": _room(ctx, "start", _boss(), _marker(5, 6))}, sorted(data.room_index, key=data.room_index.get), ErrorList())
    assert d["boss"] == [(0, 48, 96, 0, 1, flags.flag_of("start", 0, reward=True), x, y)]       # Item "dyn" is id 1; the Boss is placement 0 here


def test_reward_position_from_the_marker_then_none(ctx):
    x, y = _cell(ctx, "start", "!solid")
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss(), _marker(x, y))})
    assert data is not None, _texts(errors)
    assert decode_room_blob(data.blobs["start"])["boss"][0][6:] == (x, y)
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss())})
    boss = decode_room_blob(data.blobs["start"])["boss"][0]
    assert boss[4] == 1 and boss[6:] == (NO_POSITION, NO_POSITION)


def test_reward_flag_is_the_flag_index_of_the_reward(ctx):
    first, second = sorted(ctx.rooms, key=lambda n: n)[:2]
    rooms = {first: _room(ctx, first, Placement("Item", "heart", 16, 16, 16, 16, {}, "things", 7)), second: _room(ctx, second, _boss())}
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    order = sorted(data.room_index, key=data.room_index.get)
    table = assign_flags({**ctx.rooms, **rooms}, order, ErrorList())
    assert decode_room_blob(data.blobs[second])["boss"][0][5] == table.flag_of(second, len(rooms[second].placements) - 1, reward=True)
    assert table.flag_of(second, len(rooms[second].placements) - 1, reward=True) > table.flag_of(first, len(rooms[first].placements) - 1)


# ------------------------------------------------------------------------------------------------ Config_Errors
def test_r43_12_reward_position_outside_the_room(ctx):
    ctx.models["bosses.yaml"]["bosses"][0]["reward"].update(x=60000, y=16)
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss())})
    assert data is None
    text = " ".join(_texts(errors))
    assert "config/bosses.yaml" in text and "bosses[warden].reward.x/y" in text and "R43.12" in text and "Room start" in text


def test_r43_12_reward_position_on_a_solid_metatile(ctx):
    x, y = _cell(ctx, "start", "solid")
    ctx.models["bosses.yaml"]["bosses"][0]["reward"].update(x=x, y=y)
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss())})
    assert data is None and "solid Metatile" in " ".join(_texts(errors)) and "bosses[warden].reward" in " ".join(_texts(errors))


def test_r43_12_marker_on_a_solid_metatile_names_the_room_file(ctx):
    x, y = _cell(ctx, "start", "solid")
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss(), _marker(x, y, 41))})
    assert data is None
    assert any(t.startswith(f"{ctx.rooms['start'].file}:41:") and "placements[Reward_Marker]" in t for t in _texts(errors))


def test_reward_with_only_one_coordinate_is_an_error(ctx):
    ctx.models["bosses.yaml"]["bosses"][0]["reward"]["x"] = 16
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss())})
    assert data is None and "reward.y" in " ".join(_texts(errors))


def test_r42_2_probability_outside_0_to_100(ctx):
    for e in ctx.models["enemies.yaml"]["enemies"]:
        if e["name"] == "bat":
            e["drop"] = {"item": "heart", "probability": 101}
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert [e.field for e in errors.errors] == ["enemies[bat].drop.probability"] and "R42.2" in errors.errors[0].format()


@pytest.mark.parametrize("life,blink", [(0, 1), (65536, 1), (480, 0), (480, 70000)])
def test_r42_7_lifetime_and_blink_ranges(ctx, life, blink):
    ctx.models["physics.yaml"] = {**ctx.models["physics.yaml"], "drop_lifetime": life, "drop_blink_period": blink}
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert errors.errors and all(e.file == "config/physics.yaml" and "R42.7" in e.format() for e in errors.errors)
    assert {e.field for e in errors.errors} <= {"drop_lifetime", "drop_blink_period"}


def test_r42_8_blink_longer_than_lifetime(ctx):
    ctx.models["physics.yaml"] = {**ctx.models["physics.yaml"], "drop_lifetime": 100, "drop_blink_period": 101}
    errors = ErrorList()
    check_items(ctx.models, errors)
    (e,) = errors.errors
    assert e.file == "config/physics.yaml" and e.field == "drop_blink_period" and "101" in e.format() and "100" in e.format() and "R42.8" in e.format()
    ctx.models["physics.yaml"]["drop_blink_period"] = 100
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert not errors.errors


def test_r40_9_raise_items_over_255(ctx):
    ctx.models["starting_state.yaml"] = {**ctx.models["starting_state.yaml"], "max_health": 250}
    errors = ErrorList()
    check_items(ctx.models, errors)
    (e,) = errors.errors
    assert e.file == "config/items.yaml" and e.field == "items[tank].amount" and "250 + 20 = 270" in e.format()
    ctx.models["items.yaml"]["items"][3]["amount"] = 300         # an amount over 255 is an error whatever the Schema says
    errors = ErrorList()
    check_items(ctx.models, errors)
    assert any("R40.9" in t for t in _texts(errors))


def test_r41_5_item_sprite_over_the_drops_items_budget(ctx):
    from nesbuild.sprites import check_sprite_budget
    ctx.models["physics.yaml"] = {**ctx.models["physics.yaml"], "sprite_budget": {**(ctx.models["physics.yaml"].get("sprite_budget") or {}), "drops_items": 2}}
    errors = ErrorList()
    check_sprite_budget(ctx.models, read_sprite_defs(ctx.models), errors)
    assert any("items[dyn].sprite" in t and "R41.5" in t and "sprite_budget.drops_items" in t for t in _texts(errors))


def test_r42_19_warning_for_protected_items_over_the_budget(ctx):
    ctx.models["physics.yaml"] = {**ctx.models["physics.yaml"], "sprite_budget": {**(ctx.models["physics.yaml"].get("sprite_budget") or {}), "drops_items": 4}}
    # the giant Item "dyn" takes 4 Sprites: the reward of the Boss and a second Placed_Item "dyn" in view make 8
    x, y = _cell(ctx, "start", "!solid")
    ctx.models["bosses.yaml"]["bosses"][0]["reward"].update(x=x, y=y)
    room = _room(ctx, "start", _boss(), Placement("Item", "dyn", x, y, 16, 16, {}, "things", 9))
    errors = ErrorList()
    check_room_items(ctx.models, {"start": room}, errors)
    assert not errors.errors
    (w,) = errors.warnings
    assert w.file == room.file and "start" in w.field and "Camera position" in w.format() and "8 Sprites" in w.format() and "R42.19" in w.format()


def test_no_r42_19_warning_within_the_budget(ctx):
    x, y = _cell(ctx, "start", "!solid")
    room = _room(ctx, "start", Placement("Item", "heart", x, y, 16, 16, {}, "things", 9))
    errors = ErrorList()
    check_room_items(ctx.models, {"start": room}, errors)
    assert not errors.items


# ------------------------------------------------------------------------------------------------ the config header
def test_drop_timing_constants_only_with_items(ctx):
    consts, _m = config_constants(ctx.models, ctx.rooms)
    assert {c.name: c.value for c in consts}["DROP_LIFETIME"] == 480
    assert {c.name: c.value for c in consts}["DROP_BLINK"] == 120
    ctx.models["physics.yaml"] = {**ctx.models["physics.yaml"], "drop_lifetime": 300, "drop_blink_period": 60}
    assert drop_timing(ctx.models) == (300, 60)
    consts, _m = config_constants(ctx.models, ctx.rooms)
    assert {c.name: c.value for c in consts}["DROP_LIFETIME"] == 300
    del ctx.models["items.yaml"]
    consts, _m = config_constants(ctx.models, ctx.rooms)
    assert "DROP_LIFETIME" not in {c.name for c in consts}
def test_enemy_drop_table_without_a_drop_is_all_none_and_one_row_an_enemy(ctx):
    """Part F: an ITEMS ROM of a project with no Enemy `drop` still links against enemy_drop_table."""
    names = [e["name"] for e in ctx.models["enemies.yaml"]["enemies"]]
    assert not any(e.get("drop") for e in ctx.models["enemies.yaml"]["enemies"])
    assert decode_enemy_drop_table(emit_enemy_drop_table(ctx.models)) == [(NONE, 0)] * len(names)

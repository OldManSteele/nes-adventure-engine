"""Task 11.3 part B: the items section of the Room blob (design 6.2): 6 bytes per Placed_Item, item u8, x u16, y u16, Collected_Flag u8."""
from __future__ import annotations
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags
from nesbuild.rooms import decode_room_blob
from test_items import _boss, _build, _marker, _room, _texts, ctx  # noqa: F401
from nesbuild.tiledload import Placement
def _item(name, x, y, line=7):
    return Placement("Item", name, x, y, 16, 16, {}, "things", line)
def test_placed_item_bytes_order_and_flags(ctx):
    rooms = {"start": _room(ctx, "start", _item("tank", 32, 48), _item("heart", 64, 80, 8))}
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    table = assign_flags({**ctx.rooms, **rooms}, sorted(data.room_index, key=data.room_index.get), ErrorList())
    d = decode_room_blob(data.blobs["start"])
    from nesbuild.items import item_names
    ids = {n: i for i, n in enumerate(item_names(ctx.models))}
    assert d["items"] == [(ids["tank"], 32, 48, table.flag_of("start", 0)), (ids["heart"], 64, 80, table.flag_of("start", 1))]
    assert d["offsets"]["gates"] - d["offsets"]["items"] == 12
    assert d["header"]["items"] == 2
    assert [f for *_x, f in d["items"]] == sorted(f for *_x, f in d["items"])
def test_reward_marker_is_not_a_placed_item(ctx):
    data, errors = _build(ctx, {"start": _room(ctx, "start", _boss(), _marker(32, 32))})
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["items"] == [] and d["header"]["items"] == 0
def test_flag_numbers_run_across_rooms(ctx):
    a, b = sorted(ctx.rooms)[:2]
    rooms = {a: _room(ctx, a, _item("heart", 16, 16)), b: _room(ctx, b, _item("heart", 16, 16), _item("life", 32, 16))}
    data, errors = _build(ctx, rooms)
    assert data is not None, _texts(errors)
    order = sorted(data.room_index, key=data.room_index.get)
    got = [f for n in order for *_x, f in decode_room_blob(data.blobs[n])["items"]]
    assert got == list(range(len(got))) and len(got) == 3
def test_project_without_items_has_no_section(ctx):
    del ctx.models["items.yaml"]
    data, errors = _build(ctx, {"start": _room(ctx, "start")})
    assert data is not None, _texts(errors)
    d = decode_room_blob(data.blobs["start"])
    assert d["items"] == [] and d["offsets"]["items"] == d["offsets"]["gates"] == d["offsets"]["boss"]

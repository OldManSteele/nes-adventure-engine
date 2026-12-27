"""Optional saves and Save_Points for the Build_Tool (task 15F.4; R52.1, R52.5, R52.11, R52.12, R51.2; docs/spec-proposals/configured-game-flow.md section 4).
`saves` in config/game.yaml (default false). A flow or game ROM of a project with `saves: true` is built as before: the battery bit, the PRG-RAM, the save code (save.c, save_a.s), the title
CONTINUE and a Save_Record at each Save_Point (-D SAVES). With `saves: false` the ROM has no battery bit and no PRG-RAM in its header, links no save code, and its title offers NEW GAME only.
Other ROMs of the project (the view-only, hud, combat and other test ROMs) keep their header.
A Save_Point is a moment of the content that writes a Save_Record (R52.12): a Checkpoint placement with the property `save: true` (a Tiled boolean), a Boss with `save_on_defeat: true`
(bosses.yaml), an Item with `save_on_collect: true` (items.yaml) and an Area with `save_on_enter: true` (areas.yaml, a level start). The data is stored so that a game whose Save_Points are
all on (what every ROM did before this task: a Record at every Checkpoint, Boss defeat and Area entry) has the bytes of that ROM, and the Engine code for a kind that has a Save_Point that is off is
built only when there is one (config_generated.h):
  SAVE_CHECKPOINT_OFF  1   some Room holds a Checkpoint without `save: true`; the Room header byte 20 of such a Room is 1 (Checkpoint is not a Save_Point; the byte was reserved and 0)
  SAVE_BOSS_OFF        u16 bit i set: the Boss with definition index i (sorted names) has no `save_on_defeat`
  SAVE_AREA_OFF        u16 bit i set: the i-th Area of areas.yaml has no `save_on_enter`
  SAVE_ITEM            1   some Item has `save_on_collect: true`; bit 1 of its item_table flags byte (byte 5) is set (items.py)
Config_Errors (the file, the line, the field, the expected and the found value): a Save_Point key that is true in a game whose `saves` is false; a Checkpoint `save` that is not a boolean.
A warning: `saves: true` and no Save_Point (the game would never write a Save_Record)."""
from __future__ import annotations
from typing import Any, Mapping
from .diagnostics import ErrorList
from .sprites import _files
GAME_FILE = "config/game.yaml"
def saves_on(models: Mapping[str, Any]) -> bool:
    """`saves: true` in game.yaml."""
    return bool((models.get("game.yaml") or {}).get("saves"))
def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))
def checkpoint_saves(placement) -> bool:
    """The Checkpoint placement's property `save` (a Tiled boolean; absent is false)."""
    return placement.properties.get("save") is True
def _bosses(models: Mapping[str, Any]) -> list[tuple[str, Any]]:
    return sorted(((f, b) for f, data in _files(models, "bosses") for b in data.get("bosses", ())), key=lambda t: t[1]["name"])
def _areas(models: Mapping[str, Any]) -> list[tuple[str, Any]]:
    return [(f, a) for f, data in _files(models, "areas") for a in data.get("areas", ())]
def _items(models: Mapping[str, Any]) -> list[tuple[str, Any]]:
    return [(f, i) for f, data in _files(models, "items") for i in data.get("items", ())]
def _checkpoints(rooms: Mapping[str, Any]) -> list:
    return [(room, p) for room in rooms.values() for p in room.placements if p.kind == "Checkpoint"]
def save_points(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> dict[str, list]:
    """The Save_Points that the content turns on, by kind: lists of (file, line, field path) of each key that is true."""
    out: dict[str, list] = {"checkpoint": [], "boss": [], "item": [], "area": [], "desk": []}
    for room, p in _checkpoints(rooms):
        if checkpoint_saves(p):
            out["checkpoint"].append((room.file, p.line, f"placements[{p.name or 'Checkpoint'}].properties.save"))
    from .studies import KIND as DESK, desks_of
    for room, p in desks_of(rooms):         # task 28.9 (R59.5): a Desk is a Save_Point
        out["desk"].append((room.file, p.line, f"placements[{p.name or DESK}]"))
    for f, b in _bosses(models):
        if b.get("save_on_defeat"):
            out["boss"].append((f"config/{f}", _line(b, "save_on_defeat"), f"bosses[{b['name']}].save_on_defeat"))
    for f, i in _items(models):
        if i.get("save_on_collect"):
            out["item"].append((f"config/{f}", _line(i, "save_on_collect"), f"items[{i['name']}].save_on_collect"))
    for f, a in _areas(models):
        if a.get("save_on_enter"):
            out["area"].append((f"config/{f}", _line(a, "save_on_enter"), f"areas[{a['name']}].save_on_enter"))
    return out
def check_saves(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """R52.12: a Save_Point in a game whose `saves` is false is a Config_Error; `saves: true` with no Save_Point is a warning."""
    for room, p in _checkpoints(rooms):
        if "save" in p.properties and not isinstance(p.properties["save"], bool):
            errors.add_text(room.file, p.line, f"placements[{p.name or 'Checkpoint'}].properties.save", "a boolean (true marks the Checkpoint as a Save_Point, R52.12)", repr(p.properties["save"]))
    points = save_points(models, rooms)
    if saves_on(models):
        if not any(points.values()):
            errors.add_text(GAME_FILE, _line(models.get("game.yaml"), "saves"), "saves",
                            "at least one Save_Point (a Checkpoint with `save: true`, a Boss with `save_on_defeat`, an Item with `save_on_collect`, an Area with `save_on_enter` or a Desk, R52.12, R59.5)",
                            "saves: true and no Save_Point: the game would never write a Save_Record", severity="warning")
        return
    for kind, rows in points.items():
        if kind == "desk":      # a Desk with `saves: false` is reported by studies.check_studies, naming the Room (R59.1)
            continue
        for file, line, field in rows:
            errors.add_text(file, line, field, f"no Save_Point in a game whose saves is false (set `saves: true` in {GAME_FILE}, R52.12)", "true")
def saves_constants(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> list:
    """The config_generated.h constants of a game with `saves: true` (see the module text); none for a game whose Save_Points are all on, and none without `saves`."""
    from .codegen import Const
    if not saves_on(models):
        return []
    out = []
    if any(not checkpoint_saves(p) for _r, p in _checkpoints(rooms)):
        out.append(Const("SAVE_CHECKPOINT_OFF", 1, "some Checkpoint is not a Save_Point (Room header byte 20 is 1 for its Room, R52.12)"))
    boss_off = sum(1 << i for i, (_f, b) in enumerate(_bosses(models)) if not b.get("save_on_defeat"))
    if boss_off:
        out.append(Const("SAVE_BOSS_OFF", boss_off, "bit i set: the Boss of definition index i writes no Save_Record when defeated (R52.12)"))
    area_off = sum(1 << i for i, (_f, a) in enumerate(_areas(models)) if not a.get("save_on_enter"))
    if area_off:
        out.append(Const("SAVE_AREA_OFF", area_off, "bit i set: the i-th Area writes no Save_Record when it is entered (R52.12)"))
    if any(i.get("save_on_collect") for _f, i in _items(models)):
        out.append(Const("SAVE_ITEM", 1, "some Item writes a Save_Record when it is collected (item_table flags bit 1, R52.12)"))
    return out

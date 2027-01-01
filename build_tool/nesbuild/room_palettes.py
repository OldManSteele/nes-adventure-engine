"""Room palette sets (task 29.3; R10.32): a Room may use a palette set of its own instead of its Area's.
`areas.yaml` may hold `room_palettes`, a list of named sets (a backdrop, three background palettes and, optionally, four Sprite_Palettes); a Room names one with the Tiled_Map property `palette`.
A set without `sprite_palettes` takes the Sprite_Palettes of the Area of the Room that uses it, so one set used in two Areas gives two records.
Only a project with `room_palettes` builds the Engine's code for it (`-D ROOM_PALETTES`: the Room load, the Fade_Transition, the Message_Screen and env.c read the record room_palette_table[rl_index] in place of rl_area; no RAM)
and gets the two table changes below; every other project keeps its bytes.
  area_table            the Areas' records (28 bytes each, palettes.emit_area_palettes), then one record per distinct (set, Area) pair in the order the Rooms first use them;
  room_palette_table    one byte per Room in Room index order (R5.8): the area_table record of the Room (its Area's index when it has no `palette`).
Config_Errors (each naming the file and the field): an unknown set; a Room with a `palette` that a Transition_Scroll Doorway enters or leaves (a Transition_Scroll does not write the palettes);
a Room with a `palette` and a `dark` or `unlit` Environment; a colour out of range; more than MAX_SETS sets."""
from __future__ import annotations
from typing import Any, Mapping
from .diagnostics import ErrorList
from .palettes import AreaPalettes, _check_color, _check_palette_list, areas_from_models
FILE = "config/areas.yaml"
MAX_SETS = 16
TABLE = "room_palette_table"
def _data(models: Mapping[str, Any]) -> Mapping[str, Any]:
    return models.get("areas.yaml") or {}
def in_use(models: Mapping[str, Any]) -> bool:
    """True when areas.yaml has a `room_palettes` list (even an empty list is not a use)."""
    return bool(_data(models).get("room_palettes"))
def _sets(models: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {p["name"]: p for p in _data(models).get("room_palettes") or () if isinstance(p, dict) and isinstance(p.get("name"), str)}
def check_room_palettes(models: Mapping[str, Any], rooms: Mapping[str, Any], modes: Mapping[tuple[str, str], Any], errors: ErrorList) -> None:
    """The rules of R10.32 that the Schema does not check."""
    data = _data(models)
    sets = data.get("room_palettes") or []
    if len(sets) > MAX_SETS:
        errors.add_text(FILE, getattr(sets, "line", 1), "room_palettes", f"at most {MAX_SETS} room palette sets", f"{len(sets)} sets")
    for p in sets:
        if not isinstance(p, dict):
            continue
        name = p.get("name") if isinstance(p.get("name"), str) else "?"
        if "backdrop" in p:
            _check_color(p["backdrop"], p.key_lines.get("backdrop", p.line), f"room_palettes[{name}].backdrop", errors, FILE)
        _check_palette_list(p, "background_palettes", name, 3, errors, FILE)
        _check_palette_list(p, "sprite_palettes", name, 4, errors, FILE)
    names = _sets(models)
    from .environment import read_environments, room_environments, unlit_rooms
    envs = read_environments(models)
    env_of = dict(zip([r for a in data.get("areas") or () for r in a.get("rooms", ())], room_environments(models, rooms)))
    unlit = unlit_rooms(models, rooms)
    with_palette = {n for n, r in rooms.items() if getattr(r, "palette", None) is not None}
    for n in sorted(with_palette):
        room = rooms[n]
        value = room.palette
        line = room.lines.get("palette", 1)
        if value not in names:
            have = ", ".join(sorted(names)) or "none defined"
            errors.add_text(room.file, line, "properties.palette", f"a set of room_palettes in areas.yaml ({have})", f'"{value}"')
        e = env_of.get(n, 0xFF)
        if n in unlit or (e != 0xFF and envs[e].kind == "dark"):
            errors.add_text(room.file, line, "properties.palette", "no `palette` in a Room with a dark or unlit Environment (R10.32)", f'"{value}" with a {"unlit" if n in unlit else "dark"} Environment')
    for (room, doorway), m in sorted(modes.items()):
        if m.mode != "scroll":
            continue
        for end in (m.room, m.to_room):
            if end in with_palette:
                r = rooms[end]
                errors.add_text(r.file, r.lines.get("palette", 1), "properties.palette",
                                f"no Transition_Scroll into or out of a Room with a `palette` (R10.32: a Transition_Scroll does not write the palettes; use a Door, or put the Rooms in different Areas)",
                                f"Doorway {doorway} of Room {room} scrolls between Rooms {m.room} and {m.to_room}")
def tables(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> tuple[list[AreaPalettes], bytes]:
    """The records after the Areas' in area_table, and room_palette_table."""
    areas = areas_from_models(models)
    sets = _sets(models)
    extra: list[AreaPalettes] = []
    index: dict[tuple[str, int], int] = {}
    out = bytearray()
    for ai, a in enumerate(_data(models).get("areas") or ()):
        for r in a.get("rooms", ()):
            value = getattr(rooms.get(r), "palette", None)
            if value is None:
                out.append(ai)
                continue
            key = (value, ai)
            if key not in index:
                p = sets[value]
                sprite = tuple(tuple(c) for c in p["sprite_palettes"]) if p.get("sprite_palettes") else areas[ai].sprite
                index[key] = len(areas) + len(extra)
                extra.append(AreaPalettes(f"{value}@{areas[ai].name}", p["backdrop"], tuple(tuple(c) for c in p["background_palettes"]), sprite))
            out.append(index[key])
    return extra, bytes(out)

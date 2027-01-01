"""Validation of the Game_Config files against their Schemas, and the checks across files (task 6.3; R4.1, R4.2, R4.4, R4.5,
R7.7, R7.8, R3.9 to R3.15; design 2.2 stage 2).

`validate_config` does three things:
1. Each config file is checked against the Schema of its file type (`schema.py`). A valid file comes back with every
   Archetype and Schema default applied.
2. Duplicate identifiers: two definitions of one kind with the same name are a Config_Error that names both files (R4.5).
3. Reference resolution: every name that a record uses must be defined somewhere (R4.4). The error names the referencing
   file, the referencing field and the missing name. A Doorway destination must name a Doorway that the Room's Tiled_Map has.

What is not here (later tasks): the graph checks, Doorway rules, Metatile and Room size rules, limits. The physics ranges are in `physics.py` (task 7.1)."""

from __future__ import annotations

import json
from typing import Any

from .diagnostics import ErrorList, LDict
from .physics import check_physics
from .schema import Collected, SchemaSet, Validator, load_schemas
from .tiledload import TiledRoom
from .bosses import check_boss_phases
from .enemies import check_enemy_archetypes, check_platforms
from .weapons import check_weapons
from .hud import check_hud
from .charmap import check_charmap

# Game_Config files that exist in the spec but have no Schema yet (their tasks come later). They are not reported.
FILES_WITHOUT_SCHEMA = ("archetypes", "hooks")

PLAYER_HITBOX = {"width": (4, 16), "height": (8, 32), "offset_x": (0, 16), "offset_y": (0, 32)}   # R3.9


def config_stem(file_name: str, schemas: SchemaSet) -> str | None:
    """The Schema that applies to `file_name`: `enemies.yaml` and, for a split Schema, `enemies.<anything>.yaml`."""
    base = file_name[: -len(".yaml")] if file_name.endswith(".yaml") else file_name
    if base in schemas.schemas:
        return base
    head = base.split(".", 1)[0]
    if "." in base and head in schemas.schemas and schemas.schemas[head].split:
        return head
    return None


def _label(schemas: SchemaSet, kind: str) -> str:
    return schemas.kind_label.get(kind) or kind.replace("_", " ")


def _plural_article(word: str) -> str:
    return "an" if word[:1].lower() in "aeiou" else "a"


def validate_config(config: dict[str, LDict], rooms: dict[str, TiledRoom], errors: ErrorList, *, resolve: bool = True,
                    schemas: SchemaSet | None = None) -> dict[str, LDict]:
    """Check every config file. `config` is keyed by file name (`enemies.yaml`), in the order the files are to be checked.
    `resolve` is False when a file could not be read at all, because the missing names would then be reported wrongly.
    Returns the normalized data of every valid file, keyed by file name."""
    schemas = schemas or load_schemas()
    collected = Collected()
    validator = Validator(schemas, errors, collected)
    models: dict[str, LDict] = {}
    stems: dict[str, str] = {}
    for name in sorted(config, key=lambda n: (n.split(".", 1)[0], n.count("."), n)):   # the main file of a type before its split files
        shown = f"config/{name}"
        stem = config_stem(name, schemas)
        if stem is None:
            base = name[: -len(".yaml")]
            if base.split(".", 1)[0] not in FILES_WITHOUT_SCHEMA:
                known = ", ".join(f"{s}.yaml" for s in schemas.schemas)
                errors.add_text(shown, 1, "file name", f"one of the Game_Config file names ({known})", f'"{name}", which has no Schema',
                                severity="warning")
            continue
        stems[name] = stem
        result = validator.validate_file(schemas.schemas[stem], shown, config[name])
        if result is not None:
            models[name] = result
    if resolve:
        _resolve(schemas, collected, rooms, errors)
        _check_connections(models, stems, rooms, errors)
        _check_door_connections(models, stems, rooms, errors)
        _check_player_hitbox(models, stems, errors)
        check_weapons(models, errors)
        check_enemy_archetypes(models, errors)
        check_platforms(models, errors)            # R65.6: a Platform deals no contact damage and moves
        check_boss_phases(models, errors)
        check_physics(models, stems, errors)
        check_hud(models, errors)
        check_charmap(models, errors)
        _check_area_names(models, stems, errors)
    return models


def _registry(schemas: SchemaSet, collected: Collected, rooms: dict[str, TiledRoom], errors: ErrorList) -> dict[str, dict[Any, tuple[str, int]]]:
    registry: dict[str, dict[Any, tuple[str, int]]] = {}
    for kind, info in schemas.builtins.items():
        registry[kind] = {name: ("the Engine", 0) for name in info["names"]}
    registry["room"] = {stem: (room.file, 1) for stem, room in rooms.items()}
    for d in collected.defs:
        for kind in d.kinds:
            known = registry.setdefault(kind, {})
            if d.name in known:
                first_file, first_line = known[d.name]
                label = d.label or f"{_label(schemas, kind)} name"
                errors.add_text(d.file, d.line, d.path, f"{_plural_article(label)} {label} that appears once",
                                f"{_found(d.name)}, already defined in {first_file}:{first_line}")
                break
            known[d.name] = (d.file, d.line)
    return registry


def _found(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False) if isinstance(value, str) else str(value)


def _expected_reference(schemas: SchemaSet, kind: str) -> str:
    if kind in schemas.builtins:
        info = schemas.builtins[kind]
        text = f"one of {', '.join(info['names'])}"
        return f"{text}, or {info['custom']}" if info["custom"] else text
    if kind == "room":
        return "the name of a Room (a file in maps/ without .json)"
    label = _label(schemas, kind)
    home = schemas.kind_home.get(kind)
    return f"the name of {_plural_article(label)} {label}" + (f" defined in {home}" if home else " that is defined")


def _resolve(schemas: SchemaSet, collected: Collected, rooms: dict[str, TiledRoom], errors: ErrorList) -> None:
    registry = _registry(schemas, collected, rooms, errors)
    for ref in collected.refs:
        if ref.value not in registry.get(ref.kind, {}):
            errors.add(ref.file, ref.line, ref.path, _expected_reference(schemas, ref.kind), ref.value)


# -------------------------------------------------------------------------------------------- checks across two files

def _records(models: dict[str, LDict], stems: dict[str, str], stem: str, key: str):
    """Yield (file name, index, record) of every record of the list `key` in the files of Schema `stem`."""
    for name in sorted(models):
        if stems.get(name) == stem:
            for i, record in enumerate(models[name].get(key, ())):
                yield name, i, record


def _check_connections(models: dict[str, LDict], stems: dict[str, str], rooms: dict[str, TiledRoom], errors: ErrorList) -> None:
    """A connection names a Doorway of a Room and the Doorway it leads to (R11.2, R4.4)."""
    for name, i, rec in _records(models, stems, "connections", "connections"):
        for room_key, door_key in (("room", "doorway"), ("to_room", "to_doorway")):
            room = rooms.get(rec.get(room_key))
            door = rec.get(door_key)
            if room is None or door is None:
                continue        # an unknown Room is reported as a reference error
            ids = [d.id for d in room.doorways]
            if door not in ids:
                listed = f"one of {', '.join(ids)}" if ids else "a Doorway (the Room has none)"
                errors.add_text(f"config/{name}", rec.key_lines.get(door_key, rec.line), f"connections[{i}].{door_key}",
                                f"{listed} of Room {rec[room_key]} ({room.file})", _found(door))


def _check_door_connections(models: dict[str, LDict], stems: dict[str, str], rooms: dict[str, TiledRoom], errors: ErrorList) -> None:
    """A Door connection names a Door of a Room and the Door it leads to (R11.22, R4.4)."""
    for name, i, rec in _records(models, stems, "connections", "doors"):
        for room_key, door_key in (("room", "door"), ("to_room", "to_door")):
            room = rooms.get(rec.get(room_key))
            door = rec.get(door_key)
            if room is None or door is None:
                continue
            ids = [d.id for d in room.doors]
            if door not in ids:
                listed = f"one of {', '.join(ids)}" if ids else "a Door (the Room has none)"
                errors.add_text(f"config/{name}", rec.key_lines.get(door_key, rec.line), f"doors[{i}].{door_key}",
                                f"{listed} of Room {rec[room_key]} ({room.file})", _found(door))


def _check_player_hitbox(models: dict[str, LDict], stems: dict[str, str], errors: ErrorList) -> None:
    """The hitbox of the Sprite_Definition named by `player_sprite` is the Player_Hitbox and has narrower ranges (R3.9)."""
    player = None
    for name in models:
        if stems.get(name) == "game":
            player = models[name].get("player_sprite")
    if player is None:
        return
    for name, _i, rec in _records(models, stems, "sprites", "sprites"):
        if rec.get("name") != player:
            continue
        box = rec.get("hitbox")
        if not isinstance(box, dict):
            continue
        for key, (lo, hi) in PLAYER_HITBOX.items():
            value = box.get(key)
            if isinstance(value, int) and not lo <= value <= hi:
                errors.add_text(f"config/{name}", box.key_lines.get(key, box.line), f"sprites[{player}].hitbox.{key}",
                                f"an integer from {lo} to {hi} (the Player_Hitbox {key.replace('_', ' ')})", str(value))


def _check_area_names(models: dict[str, LDict], stems: dict[str, str], errors: ErrorList) -> None:
    """Every Area has a name in the text file (R13.9, R47.1). Checked only when a text file exists."""
    text = [m for n, m in models.items() if stems.get(n) == "text"]
    if not text:
        return
    names = text[0].get("areas", {})
    for name, i, rec in _records(models, stems, "areas", "areas"):
        area = rec.get("name")
        if area not in names:
            errors.add_text(f"config/{name}", rec.key_lines.get("name", rec.line), f"areas[{area}].name",
                            "an Area name that has an entry under areas in text.yaml", _found(area))

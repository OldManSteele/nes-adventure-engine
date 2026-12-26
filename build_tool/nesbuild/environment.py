"""Environments of key items for the Build_Tool (task 13A.10; R10.26, R39.15; design 5.3, 5.21; decisions in docs/spec-proposals/key-items-13a10.md).
`areas.yaml` may hold `environments` (name, kind, key, and for `drain` the `amount` and the `interval`, for `dark` the `dark_palette`) and `dark_palettes` (a name and the palettes of an Area).
An Area names its default Environment (`environment`); a Room overrides it with the map property `environment` of its Tiled_Map: an Environment name, or `none` for no Environment.
The key of an Environment is an Ability whose effect is `key` (a key item, R39.15). Only a project with at least one Environment builds the Engine's environment code (`-D ENV`, the --flow ROM only,
engine/src/env.c) and gets `env_generated.h`; every other project keeps its bytes.
`env_generated.h` (included by env.c only, in code bank 7): ENV_COUNT, ENV_DARK_COUNT, and the static tables
    env_room[ROOM_COUNT]   the Environment index of each Room in Room index order (R5.8), 0xFF none;
    env_kind[]             ENV_DRAIN 0 or ENV_DARK 1;  env_key[] the Ability_ID of the key item;  env_amount[], env_interval[] (drain; 0 for dark);
    env_dark[]             the index of the dark palette set of a dark Environment, 0xFF for a drain one;
    env_dark_pal[]         the dark palette sets, 28 bytes each in the layout of an area_table record (palettes.emit_area_palettes)."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
from .diagnostics import ErrorList
from .palettes import AreaPalettes, _check_color, _check_palette_list, emit_area_palettes
FILE = "config/areas.yaml"
ENV_HEADER_NAME = "env_generated.h"
KINDS = ("drain", "dark")          # the kinds of the Engine tables (env_kind); `unlit` (task 28.4, R58.1) has no Engine entry
UNLIT = "unlit"
NO_ENVIRONMENT = "none"             # the value of the Room property that removes the Area's Environment
NONE = 0xFF
MAX_ENVIRONMENTS = 16
MAX_DARK_PALETTES = 8
KEY_EFFECT = "key"
@dataclass(frozen=True)
class Environment:
    name: str
    kind: str
    key: str | None
    amount: int
    interval: int
    dark_palette: str | None
    line: int
def _data(models: Mapping[str, Any]) -> Mapping[str, Any]:
    return models.get("areas.yaml") or {}
def has_environments(models: Mapping[str, Any]) -> bool:
    """True when some Environment is a drain or a dark one: an unlit Environment (task 28.4) is a Build_Tool matter only and does not build env.c."""
    return bool(read_environments(models))
def read_environments(models: Mapping[str, Any], with_unlit: bool = False) -> list[Environment]:
    """The Environments of the Engine tables (drain and dark, in file order); with `with_unlit` the unlit ones too."""
    out = []
    for e in _data(models).get("environments") or ():
        if e["kind"] == UNLIT and not with_unlit:
            continue
        out.append(Environment(e["name"], e["kind"], e.get("key"), e.get("amount", 0), e.get("interval", 0), e.get("dark_palette"), getattr(e, "line", 1)))
    return out
def dark_palettes(models: Mapping[str, Any]) -> list[AreaPalettes]:
    return [AreaPalettes(p["name"], p["backdrop"], tuple(tuple(c) for c in p["background_palettes"]), tuple(tuple(c) for c in p["sprite_palettes"]))
            for p in _data(models).get("dark_palettes") or ()]
def room_order(models: Mapping[str, Any]) -> list[str]:
    """The Room names in Room index order: the `rooms` of the Areas, in the order of areas.yaml (R5.8)."""
    return [r for a in _data(models).get("areas") or () for r in a.get("rooms", ())]
def check_environments(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """Every rule of R10.26 that the Schema does not check (each a Config_Error naming the file and the field): a key that is not a key item, a dark palette colour out of range,
    a Room property that names no Environment, the count limits and the reserved name `none`."""
    data = _data(models)
    envs = data.get("environments") or []
    if len(envs) > MAX_ENVIRONMENTS:
        errors.add_text(FILE, getattr(envs, "line", 1), "environments", f"at most {MAX_ENVIRONMENTS} Environments", f"{len(envs)} Environments")
    darks = data.get("dark_palettes") or []
    if len(darks) > MAX_DARK_PALETTES:
        errors.add_text(FILE, getattr(darks, "line", 1), "dark_palettes", f"at most {MAX_DARK_PALETTES} dark palette sets", f"{len(darks)} dark palette sets")
    effects = {a["name"]: a["effect"] for a in (models.get("abilities.yaml") or {}).get("abilities", ())}
    for e in envs:
        if not isinstance(e, dict):
            continue
        name = e.get("name")
        line = lambda k: getattr(e, "key_lines", {}).get(k, getattr(e, "line", 1))
        if name == NO_ENVIRONMENT:
            errors.add_text(FILE, line("name"), f"environments[{name}].name", f'a name other than "{NO_ENVIRONMENT}" (it is the Room property that removes the Environment)', f'"{name}"')
        key = e.get("key")
        if e.get("kind") == UNLIT:
            continue
        if key in effects and effects[key] != KEY_EFFECT:
            errors.add_text(FILE, line("key"), f"environments[{name}].key", f"an Ability with the effect {KEY_EFFECT} (a key item, R39.15)", f'Ability "{key}" has the effect {effects[key]}')
    for p in darks:
        if not isinstance(p, dict):
            continue
        name = p.get("name") if isinstance(p.get("name"), str) else "?"
        if "backdrop" in p:
            _check_color(p["backdrop"], p.key_lines.get("backdrop", p.line), f"dark_palettes[{name}].backdrop", errors, FILE)
        _check_palette_list(p, "background_palettes", name, 3, errors, FILE)
        _check_palette_list(p, "sprite_palettes", name, 4, errors, FILE)
    names = {e.get("name") for e in envs if isinstance(e, dict)}
    for room in rooms.values():
        value = getattr(room, "environment", None)
        if value is not None and value != NO_ENVIRONMENT and value not in names:
            have = ", ".join(sorted(n for n in names if isinstance(n, str))) or "none defined"
            errors.add_text(room.file, room.lines.get("environment", 1), "properties.environment", f'"{NO_ENVIRONMENT}" or an Environment of areas.yaml ({have})', f'"{value}"')
def room_environments(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> list[int]:
    """The Environment index of every Room in Room index order, 0xFF for none: the Room property when it is there, else the Area's `environment`."""
    index = {e.name: i for i, e in enumerate(read_environments(models))}
    out = []
    for a in _data(models).get("areas") or ():
        for r in a.get("rooms", ()):
            value = getattr(rooms.get(r), "environment", None)
            value = a.get("environment") if value is None else None if value == NO_ENVIRONMENT else value
            out.append(index.get(value, NONE))
    return out
def unlit_rooms(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> set[str]:
    """The names of the Rooms whose Environment (the Room property when it is there, else the Area's `environment`) is an unlit one (task 28.4, R58.1)."""
    unlit = {e.name for e in read_environments(models, True) if e.kind == UNLIT}
    out: set[str] = set()
    if not unlit:
        return out
    for a in _data(models).get("areas") or ():
        for r in a.get("rooms", ()):
            value = getattr(rooms.get(r), "environment", None)
            value = a.get("environment") if value is None else None if value == NO_ENVIRONMENT else value
            if value in unlit:
                out.add(r)
    return out
def _bytes(values: Sequence[int]) -> str:
    return ", ".join(str(v) for v in values) if values else "0"
def env_header(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> str:
    """`env_generated.h`, written for a project with Environments only."""
    envs = read_environments(models)
    darks = dark_palettes(models)
    dark_index = {p.name: i for i, p in enumerate(darks)}
    ids = {a["name"]: a["id"] for a in (models.get("abilities.yaml") or {}).get("abilities", ())}
    table = b"".join(emit_area_palettes(p) for p in darks)
    room_env = room_environments(models, rooms)
    return "\n".join([
        "/* env_generated.h: generated by the Build_Tool (task 13A.10). Do not edit. Included by env.c only. */",
        "#ifndef ENV_GENERATED_H", "#define ENV_GENERATED_H",
        f"#define ENV_COUNT {len(envs)}", f"#define ENV_DARK_COUNT {len(darks)}", f"#define ENV_ROOMS {len(room_env)}",
        f"static const unsigned char env_room[ENV_ROOMS] = {{ {_bytes(room_env)} }};",
        f"static const unsigned char env_kind[ENV_COUNT] = {{ {_bytes([KINDS.index(e.kind) for e in envs])} }};",
        f"static const unsigned char env_key[ENV_COUNT] = {{ {_bytes([ids.get(e.key, NONE) for e in envs])} }};",
        f"static const unsigned char env_amount[ENV_COUNT] = {{ {_bytes([e.amount for e in envs])} }};",
        f"static const unsigned char env_interval[ENV_COUNT] = {{ {_bytes([e.interval for e in envs])} }};",
        f"static const unsigned char env_dark[ENV_COUNT] = {{ {_bytes([dark_index.get(e.dark_palette, NONE) for e in envs])} }};",
        f"static const unsigned char env_dark_pal[{max(len(table), 1)}] = {{ {_bytes(list(table))} }};",
        "#endif", ""])

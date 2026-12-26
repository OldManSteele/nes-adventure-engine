"""Light sources for the Build_Tool (task 28.5; R58; design 5.24; decisions D9 to D11 of docs/spec-proposals/mage-game-engine-features.md).
A `lights` entry in config/game.yaml (`max` 1 to 3, default 3; `max_bytes_per_frame` 1 to 5, default 1; `player_radius` 0 to 2, default 0) configures the Lights; the ranges are the Schema's checks (game.schema.yaml),
so a value outside them is the Schema's Config_Error with the file, the line, the field, the expected range and the found value. The content symbol LIGHTS (-D LIGHTS, build.lights_in_use) is set in the --game ROM of a
project with a `lights` entry or with an unlit Room (Environment kind `unlit`, task 28.4); every other ROM and every project without either keeps its bytes.
config_generated.h and .inc get LIGHTS_MAX, LIGHTS_BYTES and LIGHTS_PLAYER_R; light_generated.h (light.c, the --game ROM only) holds lt_rooms (1 for each Room, by Room index, that is unlit), lt_first (the Metatile_Table
index of the first dim twin) and lt_litpal (for each dim twin, in the order of the sorted source indices, the palette of its source Metatile: the way back from a dim twin to the map palette, decision of task 28.5
part 1: a table of palettes, not of source indices, because the Light builder only needs the palette; lt_litpal[twin - lt_first]).
Part 2A (projectile lights and the light spell): `light_radius` (0 to 2) on a weapon (the Schema) makes the Light of its projectile, `light_frames` (1 to 255) on a utility Special_Item of the archetype `light` is the light spell. Both need
a `lights` entry in game.yaml (a Config_Error otherwise, check_lights). LIGHTS_PROJ (only when a weapon has a light_radius) and the table `lt_wlight` of light_generated.h (one byte for each Weapon id: the radius, 255 = none; only
then) switch the projectile Lights on. The Player's Light of the spell has the radius `player_radius`, at least 1 (light_a.s).
The Ability_Gate Config_Error of an unlit Room (unlit.py) stays: the mage game's design has no gates in dark rooms, and a gate twin overlay would need dim gate twins."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

FILE = "config/game.yaml"
LIGHT_HEADER_NAME = "light_generated.h"
DEFAULT_MAX, DEFAULT_BYTES, DEFAULT_PLAYER_RADIUS = 3, 1, 0
NO_LIGHT = 255


@dataclass(frozen=True)
class Lights:
    max: int
    max_bytes_per_frame: int
    player_radius: int
    fade: bool = False          # experiment: the graded Light (a plus of full centre and half-lit edges; fade.py, LIGHTS_FADE in light_a.s)


def lights_of(models: Mapping[str, Any]) -> Lights | None:
    """The `lights` entry of game.yaml with its defaults, or None without one. A value the Schema refused is read as the default (the build stops at the Schema)."""
    m = (models.get("game.yaml") or {}).get("lights")
    if not isinstance(m, Mapping):
        return None
    def value(key: str, default: int, lo: int, hi: int) -> int:
        v = m.get(key, default)
        return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else default
    return Lights(value("max", DEFAULT_MAX, 1, 3), value("max_bytes_per_frame", DEFAULT_BYTES, 1, 5), value("player_radius", DEFAULT_PLAYER_RADIUS, 0, 2), m.get("fade") is True)


def in_use(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> bool:
    """True for a `lights` entry or an unlit Room (the content symbol LIGHTS)."""
    from .environment import unlit_rooms
    return lights_of(models) is not None or bool(unlit_rooms(models, rooms))


def light_constants(models: Mapping[str, Any], rooms: Mapping[str, Any]) -> list:
    """The config_generated constants (none for a project that has neither a `lights` entry nor an unlit Room)."""
    from .codegen import Const
    if not in_use(models, rooms):
        return []
    lights = lights_of(models) or Lights(DEFAULT_MAX, DEFAULT_BYTES, DEFAULT_PLAYER_RADIUS)
    consts = [Const("LIGHTS_MAX", lights.max, "the most Lights at once (lights.max, R58.1)"),
            Const("LIGHTS_BYTES", lights.max_bytes_per_frame, "the most Attribute bytes a Light update queues in a frame (lights.max_bytes_per_frame, R58.4)"),
            Const("LIGHTS_PLAYER_R", lights.player_radius, "the radius in cells of the Player's Light (lights.player_radius, R58.1)")]
    if any(r != NO_LIGHT for r in weapon_radii(models)):
        consts.append(Const("LIGHTS_PROJ", 1, "a weapon has a light_radius: the Lights of the projectiles are built (R58.3)"))
    if lights.fade:
        from .environment import unlit_rooms
        from .unlit import twin_sources
        consts.append(Const("LIGHTS_FADE", 1, "lights.fade: the graded Light, a plus whose edge cells show a half-lit twin Metatile (fade experiment)"))
        consts.append(Const("LIGHTS_TWINS", max(len(twin_sources(rooms, unlit_rooms(models, rooms))), 1), "the number of dim twins: the half-lit twin of dim twin t is t + LIGHTS_TWINS"))
    return consts
def weapon_radii(models: Mapping[str, Any]) -> list[int]:
    """The `light_radius` of every Weapon id (the weapon_table rows, then the temp_weapon_table rows), NO_LIGHT (255) for a weapon without one."""
    from .weapons import _sections
    mains, specials, temps = _sections(models)
    out = [w.get("light_radius", NO_LIGHT) for _f, w in mains]
    out += [(s.get("weapon") or {}).get("light_radius", NO_LIGHT) if s.get("action", "weapon") == "weapon" else NO_LIGHT for _f, s in specials]
    out += [w.get("light_radius", NO_LIGHT) for _f, w in temps]
    return [r if isinstance(r, int) and not isinstance(r, bool) else NO_LIGHT for r in out]
def fade_on(models: Mapping[str, Any]) -> bool:
    """True when game.yaml has `lights: {fade: true}` (the fade experiment)."""
    lights = lights_of(models)
    return lights is not None and lights.fade


def check_fade(models: Mapping[str, Any], errors: Any) -> None:
    """Fade experiment: the graded Light is the plus of a radius 1 Light, so a weapon's `light_radius` must be 1 and `player_radius` at most 1."""
    if not fade_on(models):
        return
    from .mana import _line
    from .weapons import _sections
    m = models["game.yaml"]["lights"]
    pr = m.get("player_radius", DEFAULT_PLAYER_RADIUS)
    if isinstance(pr, int) and pr > 1:
        errors.add_text("config/game.yaml", _line(m, "player_radius"), "lights.player_radius", "0 or 1 with lights.fade (the graded Light is the plus of a radius 1 Light)", f"player_radius: {pr}")
    mains, specials, temps = _sections(models)
    for file, w in [*mains, *temps, *((f, s.get("weapon") or {}) for f, s in specials)]:
        r = w.get("light_radius")
        if r is not None and r != 1:
            errors.add_text(f"config/{file}", _line(w, "light_radius"), f"{w.get('name', 'weapon')}.light_radius", "1 with lights.fade (the graded Light is the plus of a radius 1 Light)", f"light_radius: {r}")


def check_lights(models: Mapping[str, Any], errors: Any) -> None:
    """Task 28.5 part 2A: a `light_radius` or a `light_frames` needs the `lights` entry of game.yaml (R58.1, R58.3)."""
    check_fade(models, errors)
    if lights_of(models) is not None:
        return
    from .mana import _line
    from .weapons import _sections
    mains, specials, temps = _sections(models)
    need = "a `lights` entry in config/game.yaml (the Lights of R58.1)"
    for file, w in [*mains, *temps]:
        if "light_radius" in w:
            errors.add_text(f"config/{file}", _line(w, "light_radius"), f"{w['name']}.light_radius", need + " for a weapon with a light_radius", f"light_radius: {w['light_radius']} and no lights entry")
    for file, s in specials:
        inner = s.get("weapon") or {}
        if "light_radius" in inner:
            errors.add_text(f"config/{file}", _line(inner, "light_radius"), f"special_items[{s['name']}].weapon.light_radius", need + " for a weapon with a light_radius", f"light_radius: {inner['light_radius']} and no lights entry")
        if "light_frames" in s:
            errors.add_text(f"config/{file}", _line(s, "light_frames"), f"special_items[{s['name']}].light_frames", need + " for a light spell", f"light_frames: {s['light_frames']} and no lights entry")


def twin_tables(table: Any, sources: Sequence[int], first: int) -> tuple[int, bytes]:
    """(the index of the first dim twin, the palette of each twin's source Metatile in twin order). `table` is the Metatile_Table before the unlit twins were added."""
    return first, bytes(table.entries[s].palette for s in sources)


def format_light_header(models: Mapping[str, Any], rooms: Mapping[str, Any], room_order: Sequence[str], tables: tuple[int, bytes] | None) -> str:
    """`light_generated.h` (task 28.5): written for a project that uses Lights only and included by light.c only, which only the --game ROM with -D LIGHTS links."""
    from .environment import unlit_rooms
    unlit = unlit_rooms(models, rooms)
    flags = [1 if n in unlit else 0 for n in room_order]
    first, litpal = tables if tables is not None else (255, b"")
    radii = weapon_radii(models)
    wl = [f"#define LT_WEAPONS {len(radii)}", f"const unsigned char lt_wlight[LT_WEAPONS] = {{ {', '.join(str(r) for r in radii)} }};"] if any(r != NO_LIGHT for r in radii) else []
    def arr(values: Sequence[int]) -> str:
        return ", ".join(str(v) for v in values) if values else "0"
    return "\n".join(["/* light_generated.h: generated by the Build_Tool (task 28.5). Do not edit. Included by light.c only. */",
                      "#ifndef LIGHT_GENERATED_H", "#define LIGHT_GENERATED_H", f"#define LT_ROOMS {max(len(flags), 1)}", f"#define LT_TWINS {max(len(litpal), 1)}",
                      f"const unsigned char lt_rooms[LT_ROOMS] = {{ {arr(flags)} }};", f"const unsigned char lt_first = {first};",
                      f"const unsigned char lt_litpal[LT_TWINS] = {{ {arr(list(litpal))} }};", *wl, "#endif", ""])

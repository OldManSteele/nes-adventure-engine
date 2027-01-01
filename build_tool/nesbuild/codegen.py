"""Generated C (task 7.6; R1.1, R1.2, R5.1, R5.2, R5.7, R8.4, R8.8, R31.20; design 5.6, 6.4).
Three files are written from the checked Game_Project, and the Engine reads every game-specific value from them:
1. `config_generated.h`: sizes, counts, bank numbers, Max_Active_Enemies, the Enemy and Boss state sizes, MAX_PLACEMENTS, the Sprite_Budget
   and the physics constants that C needs at compile time. A value whose input does not exist yet carries the documented default and a
   comment that names the task that supplies it.
2. `archetype_dispatch.c`: `arch_enemy_init`, `arch_enemy_update` and `arch_enemy_on_hit`, each one `switch` on the Archetype index with
   one `case` per Enemy_Archetype: the built-in ones in the order of the Schema table, then the custom ones in declaration order (R28.21).
   The functions are named `<archetype>_init`, `<archetype>_update` and `<archetype>_on_hit` (design 5.6).
3. `hook_table.c`: `hook_call(event, a0, a1, a2)`, one `switch` on the hook event with one `case` per registered Game_Hook (R8.4; task 13.6 gave it the arguments and removed `hook_registered`: the registered mask is HOOK_MASK of hook_table.h).
There is no table of function pointers anywhere (R31.18): dispatch is a `switch` and nothing else. Every file is a pure function of its
input: sorted, LF line endings, no clock and no host path (R2.4, R5.3)."""
from __future__ import annotations
import re
from dataclasses import dataclass
from typing import Any, Mapping, Sequence
from .banks import Plan
from .charmap import DEFAULT_CHARMAP, charmap_of, text_to_tiles, unmapped, words as charmap_words
from .diagnostics import ErrorList
from .limits import (DEFAULT_MAX_ACTIVE_ENEMIES, ENEMY_ARCHETYPE_STATE, ENEMY_ENTRY_SHARED, _records, enemy_entry_size,
                     spawn_flag_bytes)
from .physics import FIELDS, PhysicsParams, resolve_physics, to_fixed
from .enemies import archetype_slots, reserved_archetypes
from .schema import load_schemas
from .tiledload import TiledRoom

BOSS_STATE_BYTES = 32           # design 5.7: Boss_State is up to 32 bytes. Task 11.1 gives each Boss_Archetype its real size.
BOSS_SLOT_BYTES = 64            # design 5.7, ram-budget.md
SPRITE_BUDGET_FIELDS = ("player", "player_projectiles", "bosses", "enemies", "enemy_projectiles", "drops_items", "effects")
HEADER_NAME, DISPATCH_NAME, HOOK_NAME, AREA_NAMES_NAME = "config_generated.h", "archetype_dispatch.c", "hook_table.c", "area_names.c"
HOOK_HEADER_NAME = "hook_table.h"       # task 13.6: written by a --hooks build only (the registered mask and the banked call of hook_call)
FLOW_ROWS_NAME = "flow_rows.s"
FLOW_MENU_NAME = "flow_menu.s"
SPRITE_BUDGET_NAMES = tuple(f"SPRITE_BUDGET_{n.upper()}" for n in SPRITE_BUDGET_FIELDS)     # in the order of R30.6
BOSS_ROTATION_EXEMPT = "CFG_BOSS_ROTATION_EXEMPTION"      # the constant physics_constants() already writes for the physics.yaml field (R30.15)
INCLUDE_CONSTS = ("START_MAIN_WEAPON", *SPRITE_BUDGET_NAMES, "SPRITE_BUDGET_TOTAL", BOSS_ROTATION_EXEMPT, "MANA_MAX", "MANA_START", "MANA_REGEN", "PROJ_VIEW_FREE",
                  "STUDY_COUNT", "STUDY_FLAG_BASE", "STUDY_TEXT_SAVE", "STUDY_TEXT_TELEPORT", "STUDY_TEXT_FIRST", "BOSS_DEF_COUNT", "LEVITATE_FRAMES", "LEVITATE_BAR_PX")      # BOSS_DEF_COUNT: task 29.4, boss_a.s builds boss_touch only in a game with a Boss
INCLUDE_NAME = "config_generated.inc"      # the constants of the assembler sources (task 10.7 part B2: START_MAIN_WEAPON for weapon.s under -D ARENA)
AREA_NAME_CHARS = frozenset(DEFAULT_CHARMAP)      # the characters of the default character map, the HUD font (charmap.py); a game's charmap.yaml replaces it
AREA_NAME_MAX = 28                                                         # fade.h: the Area_Intro shows at most 28 characters, inside the Title_Safe_Area (R45.25)
# The hook events of R8.1, in the order that gives each its number. The Engine defines the events; a game only picks functions for them.
# Task 13.6 documents the arguments of each (R8.2) and may add events at the end.
HOOK_EVENTS = ("game_start", "room_enter", "room_exit", "frame_update", "enemy_defeated", "item_collected", "ability_acquired",
               "player_damaged", "player_death")
_IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_C_KEYWORDS = frozenset("auto break case char const continue default do double else enum extern float for goto if int long register "
                        "return short signed sizeof static struct switch typedef union unsigned void volatile while".split())


def c_name(name: str) -> str:
    """`Sine_Flyer` -> `sine_flyer`, the stem of the Archetype function names."""
    return name.lower()


def c_const(name: str) -> str:
    """`Sine_Flyer` -> `SINE_FLYER`."""
    return name.upper()


# ------------------------------------------------------------------------------------------------ config_generated.h
@dataclass(frozen=True)
class Const:
    """One `#define`. `pending` names the task that will supply the real input; the value is then the documented default."""
    name: str
    value: int
    comment: str
    pending: str = ""


def _schema_fields(stem: str) -> dict[str, dict]:
    return load_schemas().schemas[stem].root["fields"]


def physics_constants(physics: Mapping[str, Any] | None) -> tuple[list[Const], list[str]]:
    """The `PHYS_*` constants (the Player physics) and the `CFG_*` constants (the other integer and bool fields of physics.yaml). Returns them and the names of the required fields that the file does not give (no constant then)."""
    values = dict(physics or {})
    consts: list[Const] = []
    missing = [n for n in ("walking_speed", "terminal_fall_velocity") if values.get(n) is None]
    if not missing:
        full = resolve_physics(values)
        for f in FIELDS:
            if f.kind == "fixed":
                raw = to_fixed(full[f.name])
                consts.append(Const(f"PHYS_{f.name.upper()}", raw, f"Fixed_Point_8_8, {full[f.name]} pixels"))
            else:
                consts.append(Const(f"PHYS_{f.name.upper()}", int(full[f.name]), "integer (frames or points)"))
        consts.append(Const("PHYS_RELEASE_GRAVITY", PhysicsParams.from_values(values).release_gravity,
                            "Fixed_Point_8_8, Gravity times Release_Gravity_Multiplier (design 5.15)"))
    fields = _schema_fields("physics")
    for name in sorted(fields):
        spec = fields[name]
        if name in {f.name for f in FIELDS} or name == "max_active_enemies" or spec.get("type") not in ("int", "bool"):
            continue
        value = values.get(name, spec.get("default"))
        if value is None:
            continue
        consts.append(Const(f"CFG_{name.upper()}", int(value), "bool (0 or 1)" if spec["type"] == "bool" else "integer, from physics.yaml"))
    return consts, missing


def player_constants(models: Mapping[str, Any]) -> list[Const]:
    """`PLAYER_SPRITE` (the index of the Player's Sprite_Definition in `sprite_table`: the definitions are numbered in the order of their names,
    sprites.py) and `START_MAX_HEALTH` (the `max_health` of starting_state.yaml). The Engine reads the Player_Hitbox from the sprite_table entry
    this index names (task 8.7, R3.9). A constant whose input is missing is not written."""
    from .sprites import read_sprite_defs
    out: list[Const] = []
    name = (models.get("game.yaml") or {}).get("player_sprite")
    names = [d.name for d in read_sprite_defs(models)]
    if name in names:
        out.append(Const("PLAYER_SPRITE", names.index(name), "index of the Player's Sprite_Definition in sprite_table (R3.9)"))
    health = (models.get("starting_state.yaml") or {}).get("max_health")
    if isinstance(health, int) and not isinstance(health, bool):
        out.append(Const("START_MAX_HEALTH", health, "starting_state.yaml max_health (R19.1)"))
    lives = (models.get("starting_state.yaml") or {}).get("lives", 3)
    if isinstance(lives, int) and not isinstance(lives, bool):
        out.append(Const("START_LIVES", lives, "starting_state.yaml lives (R51.7, 1 to 9, default 3)"))
    start = models.get("starting_state.yaml") or {}
    order = [r for a in (models.get("areas.yaml") or {}).get("areas") or [] for r in (a.get("rooms") or [])]
    if start.get("room") in order and all(isinstance(start.get(k), int) for k in ("entry_x", "entry_y")):
        out.append(Const("START_ROOM", order.index(start["room"]), "Room index of the Starting_State (task 12.4 part B: the title's START)"))
        out.append(Const("START_X", start["entry_x"], "Entry_Position x of the Starting_State (task 12.4 part B)"))
        out.append(Const("START_Y", start["entry_y"], "Entry_Position y of the Starting_State (task 12.4 part B)"))
    ids = {}
    try:
        from .abilities import ability_ids
        ids = ability_ids(models)
    except Exception:       # a project without a usable abilities.yaml has no Starting_State Abilities to emit
        ids = {}
    given = (models.get("starting_state.yaml") or {}).get("abilities") or []
    out.append(Const("START_ABILITIES", sum(1 << ids[a] for a in given if a in ids), "Ability_Mask of the Starting_State (starting_state.yaml abilities, task 12.4)"))
    row = main_weapon_row(models)
    if row is not None:
        out.append(Const("START_MAIN_WEAPON", row, "weapon_table row of the Starting_State's main_weapon (task 10.7 part B2)"))
    return out
def main_weapon_row(models: Mapping[str, Any]) -> int | None:
    """The `weapon_table` row of the Starting_State's `main_weapon`: the Main_Weapons are the first rows, in sorted name order (weapons.py). None when the name is not
    a Main_Weapon of the weapons files (the schema reports a missing reference)."""
    from .weapons import _sections
    name = (models.get("starting_state.yaml") or {}).get("main_weapon")
    names = [w["name"] for _file, w in _sections(models)[0]]
    return names.index(name) if name in names else None


HUD_DEFAULT_PALETTE = (0x16, 0x2A, 0x30)    # the Engine's documented default HUD palette (R45.28): red, green, white


def hud_constants(models: Mapping[str, Any]) -> list[Const]:
    """`HUD_PALETTE_1` to `_3`: colours 1 to 3 of background palette 3, the HUD's (R45.12), from the `palette` of hud.yaml (R45.28; the Schema
    checks 0 to 63), or the default when the field or the file is missing. Colour 0 is the Area backdrop, which every palette shares."""
    pal = (models.get("hud.yaml") or {}).get("palette") or HUD_DEFAULT_PALETTE
    return [Const(f"HUD_PALETTE_{i + 1}", int(v), f"HUD background palette 3, colour {i + 1} (hud.yaml palette, R45.28)") for i, v in enumerate(pal)]


ROPE_NAME = "SPRITE_BUDGET_ROPE"        # task 13A.3 part C: the most rope Tiles of a grapple pull (Tile positions on the line, drawn from the effects category's allowance); not a category, so not in the total of R30.2
def rope_budget(physics: Mapping[str, Any] | None) -> int:
    spec = _schema_fields("physics")["sprite_budget"]["fields"]["rope"]
    given = (physics or {}).get("sprite_budget") or {}
    return int(given.get("rope", spec["default"]))
def sprite_budget(physics: Mapping[str, Any] | None) -> list[tuple[str, int]]:
    spec = _schema_fields("physics")["sprite_budget"]["fields"]
    given = (physics or {}).get("sprite_budget") or {}
    return [(n, int(given.get(n, spec[n]["default"]))) for n in SPRITE_BUDGET_FIELDS]


def config_constants(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], plan: Plan | None = None, *,
                     custom_enemy_archetypes: int = 0) -> tuple[list[Const], list[str]]:
    """Every constant of `config_generated.h` in print order, and the required physics fields that are missing."""
    plan = plan or Plan()
    physics = models.get("physics.yaml") or {}
    max_active = int(physics.get("max_active_enemies", DEFAULT_MAX_ACTIVE_ENEMIES))
    placements = max((sum(p.kind == "Enemy" for p in r.placements) for r in rooms.values()), default=0)
    count = lambda stem, key: len(_records(models, stem, key))        # noqa: E731
    c: list[Const] = [
        Const("ROOM_COUNT", len(rooms), "Rooms (R5.8)"),
        Const("AREA_COUNT", count("areas", "areas"), "Areas"),
        Const("ABILITY_COUNT", count("abilities", "abilities"), "Abilities"),
        Const("ENEMY_DEF_COUNT", count("enemies", "enemies"), "Enemy definitions"),
        Const("BOSS_DEF_COUNT", count("bosses", "bosses"), "Boss definitions"),
        Const("ARCH_ENEMY_BUILTIN_COUNT", len(builtin_enemy_archetypes()), "Archetype ids of the built-in Enemy_Archetypes, reserved ones included (the Schema table enemy_archetypes)"),
        Const("ARCH_ENEMY_CUSTOM_COUNT", custom_enemy_archetypes, "Custom_Enemy_Archetypes (R28.21)",
              "task 17.7: the Archetypes_File stage" if not custom_enemy_archetypes else ""),
        Const("MAX_ACTIVE_ENEMIES", max_active, "Enemy_Pool entries (R29.1)"),
        Const("ENEMY_ENTRY_SHARED_SIZE", ENEMY_ENTRY_SHARED, "shared bytes of one Enemy_Pool entry (design 5.6)"),
        Const("ENEMY_ENTRY_STATE_SIZE", ENEMY_ARCHETYPE_STATE, "Archetype_State bytes of one entry (R6.20)", "task 10.2: the largest Archetype_State"),
        Const("ENEMY_ENTRY_SIZE", enemy_entry_size(), "shared plus Archetype_State bytes of one entry"),
        Const("BOSS_STATE_SIZE", BOSS_STATE_BYTES, "Boss_State bytes (design 5.7)", "task 11.1: the largest Boss_State"),
        Const("BOSS_SLOT_SIZE", BOSS_SLOT_BYTES, "the whole Boss_Slot in bytes (ram-budget.md)"),
        Const("MAX_PLACEMENTS", placements, "Enemy_Placements in the largest Room (R6.35)"),
        Const("SPAWN_FLAG_BYTES", max(1, spawn_flag_bytes(placements)), "bytes of armed bits, one bit per placement, at least 1 so an array is never empty"),
    ]
    budget = sprite_budget(physics)
    c += [Const(f"SPRITE_BUDGET_{n.upper()}", v, "Sprite_Budget category (R30.1)") for n, v in budget]
    c.append(Const("SPRITE_BUDGET_TOTAL", sum(v for _, v in budget), "sum of the categories (R30.2)"))
    c.append(Const(ROPE_NAME, rope_budget(physics), "most rope Tiles of a grapple pull, taken from the effects allowance (task 13A.3 part C)"))
    if count("items", "items"):         # task 11.3 part A: the Drop timing (R42.6), only with Items so that the header of a project without Items is unchanged
        from .items import drop_timing
        life, blink = drop_timing(models)
        c += [Const("DROP_LIFETIME", life, "Drop_Lifetime in frames (R42.6)"), Const("DROP_BLINK", blink, "Drop_Blink_Period in frames (R42.6)")]
    c += [
        Const("PRG_BANK_COUNT", plan.prg_banks, "8 KB PRG banks in the ROM (R9.5)"),
        Const("BANK_FIXED_FIRST", plan.fixed_bank, "first of the two fixed banks"),
        Const("BANK_FIXED_LAST", plan.fixed_bank + 1, "second of the two fixed banks"),
        Const("DATA_BANK_COUNT", len(plan.data_banks), "switchable banks left for ROM_Data_Tables, after the reserved banks"),
        Const("CHR_BYTES", plan.chr_bytes, "CHR-ROM size in bytes (R9.5)"),
    ]
    c += player_constants(models)
    c += flow_constants(models)
    c += win_constants(models, rooms)
    c += hud_constants(models)
    from .slide import slide_constants
    c += slide_constants(models)        # task 13A.9: nothing without a slide Ability
    from .levitate import levitate_constants
    c += levitate_constants(models)     # task 28.8: nothing without a levitate Ability
    from .mana import mana_constants
    c += mana_constants(models)         # task 28.6: nothing without a `mana` entry in game.yaml
    from .saves import saves_constants
    c += saves_constants(models, rooms)   # task 15F.4: the Save_Points that are off (nothing when every Save_Point is on, or without `saves`)
    from .studies import studies_constants
    c += studies_constants(models, rooms)   # task 28.9: nothing without `studies`
    from .weapons import view_free_constants
    c += view_free_constants(models)    # projectiles.yaml free_outside_view: nothing unless it is true
    phys, missing = physics_constants(physics)
    return c + phys, missing


def format_config_header(consts: Sequence[Const], missing_physics: Sequence[str] = (), archetypes: Sequence["Archetype"] = ()) -> str:
    out = ["/* config_generated.h: generated by the Build_Tool (task 7.6). Do not edit. */",
           "#ifndef CONFIG_GENERATED_H", "#define CONFIG_GENERATED_H", ""]
    for i, name in enumerate(HOOK_EVENTS):
        out.append(f"#define HOOK_EVENT_{name.upper()} {i}")
    out.append(f"#define HOOK_EVENT_COUNT {len(HOOK_EVENTS)}")
    out.append("")
    for i, a in enumerate(archetypes):
        out.append(f"#define {a.const} {i}")
    out += [f"#define ARCH_ENEMY_COUNT {len(archetypes)}", ""]
    width = max((len(k.name) for k in consts), default=0)
    for k in consts:
        note = f"{k.comment}; default until {k.pending} supplies it" if k.pending else k.comment
        out.append(f"#define {k.name.ljust(width)} {k.value}   /* {note} */")
    if missing_physics:
        out += ["", f"/* No PHYS_* constant for the Player physics: config/physics.yaml gives no {', '.join(missing_physics)}. */"]
    out += ["", "#endif", ""]
    return "\n".join(out)


def format_include(consts: Sequence[Const]) -> str:
    """`config_generated.inc`: the constants that assembler sources need, as ca65 symbol assignments (a subset of the header)."""
    out = ["; config_generated.inc: generated by the Build_Tool (task 10.7 part B2). Do not edit."]
    by = {k.name: k for k in consts}
    out += [f"{n} = {by[n].value}" for n in INCLUDE_CONSTS if n in by]       # in the order of INCLUDE_CONSTS: START_MAIN_WEAPON first
    return "\n".join(out + [""])
# ------------------------------------------------------------------------------------------------ archetype_dispatch.c
@dataclass(frozen=True)
class Archetype:
    name: str            # the name that Enemy definitions use
    const: str           # ARCH_<NAME>
    init: str            # the C function names
    update: str
    on_hit: str
    custom: bool = False
    reserved: bool = False   # a removed built-in Archetype: its index is kept, nothing is dispatched


def builtin_enemy_archetypes() -> list[Archetype]:
    """The built-in Enemy_Archetypes, in the order of the Schema table (the order of the file is the index, R5.8)."""
    out = []
    for i, n in enumerate(archetype_slots()):
        if n is None:
            r = reserved_archetypes()[i]
            out.append(Archetype(r, f"ARCH_{c_const(r)}_RESERVED", "", "", "", reserved=True))
        else:
            out.append(Archetype(n, f"ARCH_{c_const(n)}", f"{c_name(n)}_init", f"{c_name(n)}_update", f"{c_name(n)}_on_hit"))
    return out


def custom_enemy_archetype(name: str, init: str, update: str, on_hit: str) -> Archetype:
    return Archetype(name, f"ARCH_{c_const(name)}", init, update, on_hit, custom=True)


ROLES = (("init", "init"), ("update", "update"), ("on_hit", "on_hit"))


def format_archetype_dispatch(archetypes: Sequence[Archetype]) -> str:
    out = ["/* archetype_dispatch.c: generated by the Build_Tool (task 7.6). Do not edit. The ARCH_* indices are in config_generated.h. */",
           "#include <stdint.h>", '#include "config_generated.h"', "", "extern uint8_t enemy_arch[MAX_ACTIVE_ENEMIES];", ""]
    seen: set[str] = set()
    for a in archetypes:
        if a.reserved:
            continue
        for _, role in ROLES:
            fn = getattr(a, role)
            if fn not in seen:
                seen.add(fn)
                out.append(f"void {fn}(uint8_t idx);")
    for _, role in ROLES:
        out += ["", f"void arch_enemy_{role}(uint8_t idx)", "{", "    switch (enemy_arch[idx]) {"]
        for a in archetypes:
            if not a.reserved:
                out.append(f"    case {a.const}: {getattr(a, role)}(idx); break;")
        out += ["    default: break;", "    }", "}"]
    out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ hook_table.c
@dataclass(frozen=True)
class Hook:
    event: str
    function: str
    line: int = 1


def parse_hooks(data: Mapping[str, Any] | None, errors: ErrorList, file: str = "config/hooks.yaml") -> list[Hook]:
    """Read `hooks.yaml`: `hooks:` is a list of `{event, function}` (R8.3). One function per event. Problems are Config_Errors."""
    hooks: list[Hook] = []
    if not data:
        return hooks
    items = data.get("hooks") or []
    lines = getattr(items, "item_lines", [])
    if not isinstance(items, list):
        errors.add(file, getattr(data, "line", 1), "hooks", "a list of {event, function} entries", items)
        return hooks
    seen: dict[str, int] = {}
    for i, item in enumerate(items):
        line = lines[i] if i < len(lines) else getattr(items, "line", 1)
        path = f"hooks[{i}]"
        if not isinstance(item, dict):
            errors.add(file, line, path, "a mapping with event and function", item)
            continue
        event, fn = item.get("event"), item.get("function")
        ok = True
        if event not in HOOK_EVENTS:
            errors.add(file, line, f"{path}.event", f"one of {', '.join(HOOK_EVENTS)}", event)
            ok = False
        elif event in seen:
            errors.add_text(file, line, f"{path}.event", "each hook event once", f'"{event}" again (first on line {seen[event]})')
            ok = False
        if not isinstance(fn, str) or not _IDENT.match(fn) or fn in _C_KEYWORDS:
            errors.add(file, line, f"{path}.function", "a C function name (letters, digits and underscores, not starting with a digit)", fn)
            ok = False
        if ok:
            seen[event] = line
            hooks.append(Hook(event, fn, line))
    return hooks


_COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def defines_function(source: str, name: str) -> bool:
    """The documented pattern of R8.8: after comments are removed, a line that starts with a return type, then the name, a parameter list
    without parentheses inside it, and `{`. A prototype (`;`) or a call is not a definition. A function pointer parameter breaks the
    pattern; write such a hook with a typedef."""
    text = _COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), source)
    pattern = rf"(?m)^[ \t]*(?:[A-Za-z_]\w*[ \t*]+)+{re.escape(name)}[ \t]*\([^;{{}}()]*\)\s*\{{"
    return re.search(pattern, text) is not None


def check_hook_functions(hooks: Sequence[Hook], sources: Mapping[str, str], errors: ErrorList, file: str = "config/hooks.yaml") -> None:
    """R8.8: every registered function must be defined by a hook source file (`sources`: file name -> text)."""
    for h in sorted(hooks, key=lambda h: (h.line, h.event)):
        if not any(defines_function(text, h.function) for _, text in sorted(sources.items())):
            errors.add_text(file, h.line, f"hooks.{h.event}.function", "a function that the hook sources define", f'"{h.function}" (not defined)')


# The number of one-byte arguments of each event (R8.2, design 5.14, engine/include/hooks.h). The events not listed take none. Unused arguments of hook_call are 0.
HOOK_ARGS = {"room_enter": 1, "room_exit": 1, "enemy_defeated": 2, "item_collected": 2, "ability_acquired": 1, "player_damaged": 2}
def hook_mask(hooks: Sequence[Hook]) -> int:
    """Bit n is set when the event with number n has a registered function (HOOK_EVENTS order)."""
    return sum(1 << HOOK_EVENTS.index(h.event) for h in hooks)
def format_hook_table(hooks: Sequence[Hook]) -> str:
    """hook_table.c of a --hooks ROM (task 13.6, decisions 1 and 5): one `hook_call(event, a0, a1, a2)` switch that calls each registered function with the arguments of its event.
    It is compiled into the hook bank (rom.py) and called through call_bank (hook_table.h)."""
    ordered = sorted(hooks, key=lambda h: HOOK_EVENTS.index(h.event))
    out = ["/* hook_table.c: generated by the Build_Tool (task 13.6). Do not edit. */",
           "/* hook_call(event, a0, a1, a2) calls the function registered for the event with the arguments that hooks.h documents for it; an event with no function does nothing. */",
           "#include <stdint.h>", '#include "config_generated.h"', "",
           "/* The registered mask, in the fixed bank (a call site reads it with any bank mapped): bit n is set when the event with number n has a function. */",
           '#pragma rodata-name(push, "RODATA")', f"const uint16_t hook_mask = 0x{hook_mask(hooks):04X};", "#pragma rodata-name(pop)", ""]
    seen: set[str] = set()
    for h in ordered:
        if h.function not in seen:
            seen.add(h.function)
            params = ", ".join(f"uint8_t a{i}" for i in range(HOOK_ARGS.get(h.event, 0))) or "void"
            out.append(f"void __fastcall__ {h.function}({params});")
    out += ["", "void __fastcall__ hook_call(uint8_t event, uint8_t a0, uint8_t a1, uint8_t a2)", "{", "    switch (event) {"]
    for h in ordered:
        args = ", ".join(f"a{i}" for i in range(HOOK_ARGS.get(h.event, 0)))
        out.append(f"    case HOOK_EVENT_{h.event.upper()}: {h.function}({args}); break;")
    out += ["    default: break;", "    }", "    (void)a0; (void)a1; (void)a2;", "}", ""]
    return "\n".join(out)
def format_hook_header(hooks: Sequence[Hook], bank: int) -> str:
    """hook_table.h of a --hooks ROM: HOOK_MASK (the registered mask, also in the ROM as hook_mask: a call site of hooks.h tests one bit of it before it copies any argument) and the banked
    prototype of hook_call (the hook bank `bank`, a $8000 window)."""
    return "\n".join(["/* hook_table.h: generated by the Build_Tool (task 13.6). Do not edit. */", "#ifndef HOOK_TABLE_H", "#define HOOK_TABLE_H", "#include <stdint.h>",
                      f"#define HOOK_MASK 0x{hook_mask(hooks):04X}u      /* bit n: the event with number n has a function; the same value as hook_mask */", f"#define HOOK_BANK {bank}",
                      "extern const uint16_t hook_mask;      /* hook_table.c, fixed bank */",
                      "void call_bank(void);", f"#pragma wrapped-call(push, call_bank, {bank})", "void __fastcall__ hook_call(uint8_t event, uint8_t a0, uint8_t a1, uint8_t a2);",
                      "#pragma wrapped-call(pop)", "#endif", ""])
# ------------------------------------------------------------------------------------------------ area_names.c
def area_names(models: Mapping[str, Any], errors: ErrorList | None = None) -> list[str]:
    """The text shown in the Area_Intro for each Area, in the order of `areas` in areas.yaml (the Area index). The text is the entry of the Area under `areas` in
    text.yaml, written as it is (the Build_Tool does not change the case), or the Area name when text.yaml has no entry. The HUD font has only digits, capital letters
    and the space, so any other character, or more than AREA_NAME_MAX characters, is a Config_Error when `errors` is given (task 9.6)."""
    areas = [a for a in ((models.get("areas.yaml") or {}).get("areas") or [])]
    texts = (models.get("text.yaml") or {}).get("areas") or {}
    out: list[str] = []
    cmap = charmap_of(models)
    for area in areas:
        name = str(area.get("name", ""))
        text = str(texts.get(name, name))
        bad = unmapped(text, cmap)
        if errors is not None and (bad or len(text) > AREA_NAME_MAX):
            errors.add_text("config/text.yaml", getattr(texts, "key_lines", {}).get(name, 1), f"areas[{name}]",
                            f"an Area name of at most {AREA_NAME_MAX} {charmap_words(models)}",
                            f'"{text}" ({len(text)} characters' + (f", not in the font: {' '.join(bad)}" if bad else "") + ")")
        out.append(text)
    return out


def format_area_names(names: Sequence[str]) -> str:
    """`area_name(area)`, the function that fade.c calls for the Area_Intro (fade.h): a 0-terminated string of the HUD font, one `case` per Area (R31.18: a `switch`, no
    table and no initialised array). Code and strings go to code bank 2 (DR5) with fade.c, which calls it with a plain jsr. Only the tour links this file; every other build compiles it to prove that it builds."""
    out = ["/* area_names.c: generated by the Build_Tool (task 9.6). Do not edit. The Area names come from `areas` in config/text.yaml, in the order of the Areas. */",
           '#include "config_generated.h"', "#ifndef GAME          /* task 14.1: the game ROM keeps it in the fixed bank (code bank 2 is full there) */", '#pragma code-name(push, "BANK2")', '#pragma rodata-name(push, "BANK2")', "#endif", ""]
    out += ["const unsigned char *area_name(unsigned char area)", "{", "    switch (area) {"]
    out += [f'    case {i}: return (const unsigned char *)"{name}";' for i, name in enumerate(names)]
    out += ['    default: return (const unsigned char *)"";', "    }"]
    out += ["}", "#ifndef GAME", '#pragma rodata-name(pop)', '#pragma code-name(pop)', "#endif", ""]
    return "\n".join(out)


# ------------------------------------------------------------------------------------------------ flow_rows.s
FLOW_TEXT_WIDTH = 28            # the Title_Safe_Area is 224 pixels wide: 28 Tiles (R45.25)
FLOW_MENU_WIDTH = 24            # a menu label has the cursor and a blank in front of it and stays in the same 28 columns (flow.c)
FLOW_LABEL_WIDTH = 20           # the lives label, a blank and one digit
# (text.yaml field, id in flow.h, screen, the widest text it may have)
FLOW_TEXTS = (("title", "the title screen", FLOW_TEXT_WIDTH), ("ready", "the Ready_Screen", FLOW_TEXT_WIDTH), ("game_over", "the Game Over screen", FLOW_TEXT_WIDTH),
              ("continue", "the Game Over screen", FLOW_MENU_WIDTH), ("end", "the Game Over screen", FLOW_MENU_WIDTH), ("lives", "the Ready_Screen", FLOW_LABEL_WIDTH),
              ("win", "the ending screen", FLOW_TEXT_WIDTH), ("win_line", "the ending screen", FLOW_TEXT_WIDTH))
FLOW_DEFAULTS = {"lives": "LIVES", "win": "YOU WIN", "win_line": "THANKS FOR PLAYING"}
FLOW_CURSOR_TILE = 30           # the font Tile of ">" (ASCII 62 - 32); the cursor stands two columns before the menu labels
FLOW_NEW_GAME = "NEW GAME"      # the title menu's label (task 13A.5 part A); an Engine text like FLOW_PRESS
FLOW_ERASE = "ERASE SAVED GAME"   # the erase confirmation (task 13A.5 part C): the question and the two answers; Engine texts like FLOW_NEW_GAME
FLOW_YES = "YES"
FLOW_NO = "NO"
FLOW_PRESS = "PRESS START"      # the title's second line (task 12.4 part B); an Engine text, not a text.yaml key
FLOW_STORY_MAX = 30             # lines of the story: the ring of the Story_Scroll holds 30 rows besides the 26 rows of the title picture (flow.c)
FLOW_FONT_CHARS = AREA_NAME_CHARS
def flow_texts(models: Mapping[str, Any], errors: ErrorList | None = None) -> dict[str, str]:
    """The texts of the flow screens by text.yaml key: title, ready, game_over, continue, end and the lives label. A text wider than the Title_Safe_Area of its screen (R45.25), or with a character
    that the HUD font does not draw, is a Config_Error naming the text key and the screen when `errors` is given (task 12.4). The story is checked by `flow_story`."""
    text = models.get("text.yaml") or {}
    out: dict[str, str] = {}
    cmap = charmap_of(models)
    for key, screen, width in FLOW_TEXTS:
        value = str(text.get(key, FLOW_DEFAULTS.get(key, "")))
        bad = unmapped(value, cmap)
        if errors is not None and key in text and (bad or len(value) > width):
            errors.add_text("config/text.yaml", getattr(text, "key_lines", {}).get(key, 1), key,
                            f"a text for {screen} of at most {width} {charmap_words(models)}, inside the Title_Safe_Area",
                            f'"{value}" ({len(value)} characters' + (f", not in the font: {' '.join(bad)}" if bad else "") + ")")
        out[key] = value
    return out
def flow_story(models: Mapping[str, Any], errors: ErrorList | None = None) -> list[str]:
    """The lines of the Story_Scroll (text.yaml `story`, optional, R51.3, R51.4): the string split at its line breaks (trailing blank lines dropped). No `story` gives no lines and the Story_Scroll never begins.
    A line wider than the Title_Safe_Area (28 characters, R45.25) or with a character that the HUD font does not draw, or more than FLOW_STORY_MAX lines, is a Config_Error naming the key and the screen."""
    text = models.get("text.yaml") or {}
    raw = text.get("story")
    if not isinstance(raw, str) or not raw.strip():
        return []
    lines = raw.rstrip().split("\n")
    cmap = charmap_of(models)
    line_no = getattr(text, "key_lines", {}).get("story", 1)
    for n, line in enumerate(lines, 1):
        bad = unmapped(line, cmap)
        if errors is not None and (bad or len(line) > FLOW_TEXT_WIDTH):
            errors.add_text("config/text.yaml", line_no, "story",
                            f"line {n} of the story for the Story_Scroll of at most {FLOW_TEXT_WIDTH} {charmap_words(models)}, inside the Title_Safe_Area",
                            f'"{line}" ({len(line)} characters' + (f", not in the font: {' '.join(bad)}" if bad else "") + ")")
    if errors is not None and len(lines) > FLOW_STORY_MAX:
        errors.add_text("config/text.yaml", line_no, "story", f"at most {FLOW_STORY_MAX} lines for the Story_Scroll", f"{len(lines)} lines")
    return lines
def _row_tiles(text: str, charmap: Mapping[str, int] | None) -> list[int]:
    """The Tiles of one flow row through the character map. `flow_texts` and `flow_story` have already reported an unmapped character; here it stays Tile 0 (the blank), as before."""
    return text_to_tiles(text, "flow", "config/text.yaml", charmap, ErrorList())
def flow_rows(texts: Mapping[str, str], charmap: Mapping[str, int] | None = None) -> tuple[list[bytes], int]:
    """The rows of `flow_rows` (FR_* of flow.h) as 32 font Tiles each (the Tile is the ASCII code minus 32), and the column of the lives digit."""
    def row(s: str, col: int | None = None) -> bytearray:
        r = bytearray(32)
        c = (32 - len(s)) // 2 if col is None else col
        for i, tile in enumerate(_row_tiles(s, charmap)):
            if 0 <= c + i < 32:
                r[c + i] = tile
        return r
    lives = f"{texts['lives']} 0"
    menu = (32 - max(len(texts["continue"]), len(texts["end"]))) // 2
    def item(s: str, on: bool) -> bytes:
        r = row(s, menu)
        if on and menu >= 2:
            r[menu - 2] = FLOW_CURSOR_TILE
        return bytes(r)
    rows = [bytes(32), bytes(row(texts["ready"])), bytes(row(texts["game_over"])), bytes(row(lives)), item(texts["continue"], False), item(texts["continue"], True),
            item(texts["end"], False), item(texts["end"], True), bytes(row(texts["title"])), b"\xff" * 8 + bytes(24), bytes(row(FLOW_PRESS))]
    return rows, (32 - len(lives)) // 2 + len(lives) - 1
def flow_menu_rows(texts: Mapping[str, str], charmap: Mapping[str, int] | None = None, win: bool = False) -> list[bytes]:
    """The rows of the title menu (task 13A.5 part A; `flow_menu`, FM_ROW_* of flow.h): NEW GAME without and with the cursor, then the `continue` text without and with it, 32 font Tiles each,
    the labels left aligned at one column so that the two lines stand under each other, the cursor two columns before them (as the Game Over choice of `flow_rows`)."""
    col = (32 - max(len(texts["continue"]), len(FLOW_NEW_GAME))) // 2
    def item(s: str, on: bool) -> bytes:
        r = bytearray(32)
        for i, tile in enumerate(_row_tiles(s, charmap)):
            if 0 <= col + i < 32:
                r[col + i] = tile
        if on and col >= 2:
            r[col - 2] = FLOW_CURSOR_TILE
        return bytes(r)
    ask = (32 - len(FLOW_YES)) // 2
    def answer(s: str, on: bool) -> bytes:
        r = bytearray(32)
        for i, tile in enumerate(_row_tiles(s, charmap)):
            r[ask + i] = tile
        if on:
            r[ask - 2] = FLOW_CURSOR_TILE
        return bytes(r)
    q = bytearray(32)
    for i, tile in enumerate(_row_tiles(FLOW_ERASE, charmap)):
        q[(32 - len(FLOW_ERASE)) // 2 + i] = tile
    rows = [item(FLOW_NEW_GAME, False), item(FLOW_NEW_GAME, True), item(texts["continue"], False), item(texts["continue"], True),
            bytes(q), answer(FLOW_YES, False), answer(FLOW_YES, True), answer(FLOW_NO, False), answer(FLOW_NO, True)]
    if win:             # the ending screen (FM_ROW_WIN, FM_ROW_WIN + 1): the win text and its second line, centred; only a game with a win condition has them, so no other ROM changes
        for key in ("win", "win_line"):
            r = bytearray(32)
            for i, tile in enumerate(_row_tiles(texts[key], charmap)):
                r[(32 - len(texts[key])) // 2 + i] = tile
            rows.append(bytes(r))
    return rows
def format_flow_menu(texts: Mapping[str, str], charmap: Mapping[str, int] | None = None, win: bool = False) -> str:
    """`flow_menu` (flow.h) as an assembler file: the rows of `flow_menu_rows` in data bank 1 (the $A000 window; code bank 2 with `flow_rows` is full). Only the `--flow` ROM assembles and links it."""
    out = ["; flow_menu.s: generated by the Build_Tool (task 13A.5 part A). Do not edit. The title menu rows: NEW GAME, then the continue text of config/text.yaml, each without and with the cursor (FM_ROW_* in flow.h), 32 bytes each.",
           ".export _flow_menu", '.segment "BANK1"', "_flow_menu:"]
    out += ["    .byte " + ", ".join(str(x) for x in r) for r in flow_menu_rows(texts, charmap, win)]
    out.append("")
    return "\n".join(out)
def win_boss(models: Mapping[str, Any]) -> str | None:
    """The Boss whose defeat wins the game (game.yaml `win: {boss: name}`), or None: the game has no end."""
    win = (models.get("game.yaml") or {}).get("win")
    return str(win["boss"]) if isinstance(win, Mapping) and win.get("boss") else None
def win_flag(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> int | None:
    """The Defeated_Flag index of the win Boss: the position of the first Room that places it among the Rooms with a Boss placement, in Room index order (rooms.py, the Boss section); None when no Room places it."""
    name = win_boss(models)
    order = [r for a in (models.get("areas.yaml") or {}).get("areas") or [] for r in (a.get("rooms") or [])]
    order += sorted(n for n in rooms if n not in order)
    holders = [n for n in order if n in rooms and any(p.kind == "Boss" for p in rooms[n].placements)]
    for k, n in enumerate(holders):
        if next(p for p in rooms[n].placements if p.kind == "Boss").name == name:
            return k
    return None
def check_win(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], errors: ErrorList) -> None:
    """A win Boss that no Room places can never be defeated: a Config_Error naming game.yaml and the field."""
    name = win_boss(models)
    if name is not None and win_flag(models, rooms) is None:
        game = models.get("game.yaml") or {}
        errors.add_text("config/game.yaml", getattr(game, "key_lines", {}).get("win", 1), "win.boss", "a Boss that a Room places (the first Boss placement of a Room, as the Boss section holds one)", f"{name} (no Room places it)")
def win_constants(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> list[Const]:
    """`WIN_FLAG`: the Defeated_Flag index of the win Boss (flow.c: its defeat ends the game). Not written without a win condition, so no other ROM changes."""
    k = win_flag(models, rooms) if win_boss(models) is not None else None
    return [] if k is None else [Const("WIN_FLAG", k, "Defeated_Flag index of the game.yaml win Boss: its defeat wins the game (the ending screen)")]
def flow_constants(models: Mapping[str, Any]) -> list[Const]:
    """`FLOW_LIVES_COL`: the tile column of the lives digit on the Ready_Screen (flow_screen.c patches the digit in), and `FLOW_STORY_LINES`: the lines of the story (0: no Story_Scroll, task 12.4 part B). Only when text.yaml gives the texts."""
    if not (models.get("text.yaml") or {}).get("ready"):
        return []
    return [Const("FLOW_LIVES_COL", flow_rows(flow_texts(models), charmap_of(models))[1], "tile column of the lives digit on the Ready_Screen (task 12.4)"),
            Const("FLOW_STORY_LINES", len(flow_story(models)[:FLOW_STORY_MAX]), "lines of the story text of the Story_Scroll, 0 for none (task 12.4 part B)")]
def format_flow_rows(texts: Mapping[str, str], story: Sequence[str] = (), charmap: Mapping[str, int] | None = None) -> str:
    """`flow_rows` (flow.h) as an assembler file, like hud_msgs.s: the rows of 32 bytes of the title, Ready_Screen and Game Over screens (font Tiles, and the attribute bytes of the band), one array in code bank 2 with flow_screen.c
    (the generated C has no initialised array, R31.18), and `flow_story`: the story lines as rows of 32 Tiles in the data bank 1 ($A000 window, read by flow_screen.c with R7 switched). Only the `--flow` ROM assembles and links it."""
    rows, _ = flow_rows(texts, charmap)
    out = ["; flow_rows.s: generated by the Build_Tool (task 12.4). Do not edit. The rows of the blank, ready, game over, lives, CONTINUE, END, title and PRESS START texts of config/text.yaml (FR_* in flow.h), 32 bytes each.",
           ".export _flow_rows, _flow_story", '.segment "BANK1"', "_flow_rows:"]     # 2026-12: data bank 1 ($A000 window), as flow_story: flow_screen.c switches R7 for the copy; code bank 2 of the --flow ROMs was full
    out += ["    .byte " + ", ".join(str(x) for x in r) for r in rows]
    out += ["; flow_story: the 8 attribute bytes of the Story_Scroll (palette 3) in a row of 32, then one row of 32 Tiles for each line of the story (FR_STORY + n), centred as every flow text.", '.segment "BANK1"', "_flow_story:",
            "    .byte " + ", ".join(["255"] * 8 + ["0"] * 24)]
    for line in story[:FLOW_STORY_MAX]:
        r = bytearray(32)
        c = (32 - len(line)) // 2
        for i, tile in enumerate(_row_tiles(line, charmap)):
            if 0 <= c + i < 32:
                r[c + i] = tile
        out.append("    .byte " + ", ".join(str(x) for x in r))
    out.append("")
    return "\n".join(out)
# ------------------------------------------------------------------------------------------------ sprite_budget.s
SPRITE_BUDGET_FILE = "sprite_budget.s"
def format_sprite_budget_table(consts: Sequence[Const]) -> str:
    """`sprite_budget_table` (R30.6, task 13.3 part B): 9 bytes, the seven Sprite_Budget categories in the order of R30.6 (Player, Player projectiles and weapons, Bosses, Enemies, Enemy
    projectiles, drops and Items, effects), then the Boss rotation exemption flag (R30.15) and the rope Tile cap (task 13A.3 part C). The file is generated for every project and assembled only by a ROM that reads the table
    (the OAM builder, task 13.3 part D), so no other ROM changes."""
    by = {k.name: k.value for k in consts}
    values = [by[n] for n in SPRITE_BUDGET_NAMES] + [by[BOSS_ROTATION_EXEMPT], by[ROPE_NAME]]
    return "\n".join(["; sprite_budget.s: generated by the Build_Tool (task 13.3). Do not edit. Bytes: Player, Player projectiles and weapons, Bosses, Enemies, Enemy projectiles, drops and Items, effects, Boss rotation exemption, rope Tile cap.",
                      ".export _sprite_budget_table", '.segment "RODATA"', "_sprite_budget_table:", "    .byte " + ", ".join(str(v) for v in values), ""])
HAZARD_HEADER_NAME = "hazard_generated.h"
def hazard_rooms(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> list[int]:
    """Task 18.2: 1 for each Room (Room index order, as areas.yaml lists them) whose static Metatile_Map holds a hazard Metatile (Collision_Type hazard), else 0. hazard_frame
    (hazard_a.s, the --game ROM) skips its cell scan in a Room with 0. A dynamic twin (R1.34) keeps the collision of its Metatile, and an override turns a cell empty or solid only."""
    from .metatiles import table_from_models
    table = table_from_models(dict(models))
    hazards = {i for i, m in enumerate(table.entries) if m.collision == "hazard"} if table is not None else set()
    out = []
    for a in (models.get("areas.yaml") or {}).get("areas") or ():
        for r in a.get("rooms", ()):
            room = rooms.get(r)
            out.append(1 if room is not None and any(i in hazards for i in (room.metatiles or ())) else 0)
    return out
def format_hazard_header(flags: Sequence[int]) -> str:
    """`hazard_generated.h` (task 18.2): written for every project and included by hazard.c only, which only the --game ROM links, so no other ROM changes."""
    return "\n".join(["/* hazard_generated.h: generated by the Build_Tool (task 18.2). Do not edit. Included by hazard.c only. */",
                      "#ifndef HAZARD_GENERATED_H", "#define HAZARD_GENERATED_H", f"#define HZ_ROOMS {max(len(flags), 1)}",
                      f"const unsigned char hz_rooms[HZ_ROOMS] = {{ {', '.join(str(v) for v in flags) if flags else '0'} }};", "#endif", ""])
SAVE_POINTS_HEADER_NAME = "save_points_generated.h"
def format_save_points_header(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> str:
    """`save_points_generated.h` (task 15F.4, R52.12): `save_rooms`, one byte for each Room in Room index order: 0 the Room has no Checkpoint, 1 its Checkpoint is a Save_Point (`save: true`), 2 it is not.
    Written for every project; flow.c includes it only when a Checkpoint or an Area is not a Save_Point (SAVE_CHECKPOINT_OFF, SAVE_AREA_OFF), so no other ROM changes."""
    from .saves import checkpoint_saves
    out = []
    for a in (models.get("areas.yaml") or {}).get("areas") or ():
        for r in a.get("rooms", ()):
            room = rooms.get(r)
            cps = [p for p in room.placements if p.kind == "Checkpoint"][:1] if room is not None else []
            out.append(0 if not cps else 1 if checkpoint_saves(cps[0]) else 2)
    return "\n".join(["/* save_points_generated.h: generated by the Build_Tool (task 15F.4). Do not edit. Included by flow.c only. */",
                      "#ifndef SAVE_POINTS_GENERATED_H", "#define SAVE_POINTS_GENERATED_H", f"#define SAVE_ROOMS {max(len(out), 1)}",
                      f"const unsigned char save_rooms[SAVE_ROOMS] = {{ {', '.join(str(v) for v in out) if out else '0'} }};", "#endif", ""])
# ------------------------------------------------------------------------------------------------ all four
def generate(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], hooks: Sequence[Hook] = (),
             custom_archetypes: Sequence[Archetype] = (), plan: Plan | None = None, errors: ErrorList | None = None, hook_bank: int | None = None, mana: bool = False) -> dict[str, str]:
    """The generated files, file name -> text. With `hook_bank` (a --hooks ROM, task 13.6) hook_table.h is written too. hook_table.c is compiled by every build but linked
    by the --hooks ROM only, so no other ROM changes."""
    consts, missing = config_constants(models, rooms, plan, custom_enemy_archetypes=len(custom_archetypes))
    archetypes = [*builtin_enemy_archetypes(), *custom_archetypes]
    files = {HEADER_NAME: format_config_header(consts, missing, archetypes),
            INCLUDE_NAME: format_include(consts),
            DISPATCH_NAME: format_archetype_dispatch(archetypes),
            HOOK_NAME: format_hook_table(hooks),
            AREA_NAMES_NAME: format_area_names(area_names(models, errors)),
            SPRITE_BUDGET_FILE: format_sprite_budget_table(consts),
            FLOW_ROWS_NAME: format_flow_rows(flow_texts(models, errors), flow_story(models), charmap_of(models)),
            FLOW_MENU_NAME: format_flow_menu(flow_texts(models), charmap_of(models), win_boss(models) is not None)}           # task 13A.5 part A: the title menu rows (linked by the --flow ROM only)     # the story is checked by a --flow build only (build.py): the other ROMs never draw it
    files[SAVE_POINTS_HEADER_NAME] = format_save_points_header(models, rooms)       # task 15F.4: which Rooms hold a Checkpoint that is a Save_Point (flow.c, only with a Save_Point that is off)
    files[HAZARD_HEADER_NAME] = format_hazard_header(hazard_rooms(models, rooms))       # task 18.2: the Rooms with a hazard Metatile (hazard.c, the --game ROM only)
    from .save import generate as save_generate     # task 13A.4: save_record.h and .inc (the Save_Record layout)
    files.update(save_generate(models, rooms, mana=mana))     # task 28.6: two more bytes with Mana
    from .studies import HEADER_NAME as STUDIES_HEADER_NAME, format_header as studies_header, studies_of
    if studies_of(models):                          # task 28.9: the study tables, for a project with `studies` only
        files[STUDIES_HEADER_NAME] = studies_header(models, rooms)
    from .environment import ENV_HEADER_NAME, env_header, has_environments
    if has_environments(models):                    # task 13A.10: env_generated.h, for a project with Environments only (the --flow ROM compiles env.c with it)
        files[ENV_HEADER_NAME] = env_header(models, rooms)
    if hook_bank is not None:
        files[HOOK_HEADER_NAME] = format_hook_header(hooks, hook_bank)
    return files


def write_generated(directory, files: Mapping[str, str]) -> None:
    """Write the files as UTF-8 with LF line endings."""
    from pathlib import Path
    out = Path(directory)
    out.mkdir(parents=True, exist_ok=True)
    for name in sorted(files):
        (out / name).write_bytes(files[name].encode("utf-8"))

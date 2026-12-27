"""Items, Drops and Boss rewards for the Build_Tool (task 11.3 part A; R40.9, R41.1 to R41.5, R42.1, R42.2, R42.7, R42.8, R42.19, R43.3 to R43.5, R43.12; design 5.8, 5.18, 5.21).
Only a combat build (or the `--hud --boss-probe` ROM) packs these tables, and only when `items.yaml` exists, so every ROM of a project without Items stays byte-identical.
`item_table`: u8 count N, then N rows of 6 bytes, in sorted Item name order (the Item id; at most 255 Items):
    0 effect (restore_health 0, add_temporary_weapon 1, add_item_ammo 2, raise_max_health 3, grant_ability 4, extra_life 5, upgrade_main_weapon 6, mana 7, raise_max_mana 8: task 28.6, the Mana pool of game.yaml),
    1 amount (the Ability id for grant_ability; 1 for extra_life and upgrade_main_weapon; else the Item's amount, 1 to 255),
    2 Weapon row (add_temporary_weapon: the `temp_weapon_table` row; add_item_ammo: the `weapon_table` row of the Special_Item; upgrade_main_weapon: the `weapon_table` row of the replacement Main_Weapon; else 0xFF),
    3 requires Ability (the Ability id, 0xFF none), 4 Sprite_Definition index (the `sprite_table` row), 5 flags (bit 0 Protected_Item by effect: grant_ability, raise_max_health or upgrade_main_weapon, R41.2 and design 04 "Main_Weapon upgrade"; bit 1 `save_on_collect`, task 15F.4).
    A Placed_Item or a Boss reward is protected whatever its effect (R41.2); the Engine adds that from the context.
`enemy_drop_table`: 2 bytes an Enemy in the order of `enemy_table`: Item id (0xFF no drop), probability in percent (0 to 100). Empty when no Enemy has a `drop` or the project has no Items.
Boss section extension (see `bosses.py`, 6 bytes without Items): the Boss section grows to 12 bytes for a Boss whose project has `items.yaml`: byte 6 reward Item id, 7 reward Collected_Flag
(the Flag_Index of `flags.assign_flags`), 8 to 9 Reward_Position x, 10 to 11 y (little endian; 0xFFFF both when the Boss defines none and the Room has no Reward_Marker: the Engine uses the defeat
position, R43.4). The first 6 bytes keep their meaning, so an Engine that reads 6 bytes reads the extended section unchanged.
Generated config header: DROP_LIFETIME and DROP_BLINK (frames, `physics.yaml`, defaults 480 and 120)."""
from __future__ import annotations
import struct
from typing import Any, Mapping
from .diagnostics import ErrorList
from .sprites import METATILE, PLAYFIELD_HEIGHT, PLAYFIELD_WIDTH, _by_name, _files, budget_values, read_sprite_defs

NONE = 0xFF
ROW = 6
EXTENSION_SIZE = 6
EFFECTS = ("restore_health", "add_temporary_weapon", "add_item_ammo", "raise_max_health", "grant_ability", "extra_life", "upgrade_main_weapon", "mana", "raise_max_mana")
PROTECTED_EFFECTS = ("grant_ability", "raise_max_health", "upgrade_main_weapon", "raise_max_mana")      # upgrade_main_weapon: design 04 "Main_Weapon upgrade" (task 13A.3)
DEFAULT_DROP_LIFETIME = 480
DEFAULT_DROP_BLINK = 120
MAX_ITEMS = 255
NO_POSITION = 0xFFFF
MARKER = "Reward_Marker"


def item_names(models: Mapping[str, Any]) -> list[str]:
    return sorted(_by_name(models, "items", "items"))


def has_items(models: Mapping[str, Any]) -> bool:
    return bool(item_names(models))


def drop_timing(models: Mapping[str, Any]) -> tuple[int, int]:
    """(Drop_Lifetime, Drop_Blink_Period) in frames from physics.yaml, with the defaults of R42.6."""
    physics = models.get("physics.yaml") or {}
    return int(physics.get("drop_lifetime", DEFAULT_DROP_LIFETIME)), int(physics.get("drop_blink_period", DEFAULT_DROP_BLINK))


def emit_item_table(models: Mapping[str, Any], sprite_index: Mapping[str, int]) -> bytes:
    items = _by_name(models, "items", "items")
    if not items:
        return b""
    from .weapons import _ability_ids, _sections
    _mains, specials, temps = _sections(models)
    main_row = {w["name"]: i for i, (_f, w) in enumerate(_mains)}
    temp_row = {w["name"]: i for i, (_f, w) in enumerate(temps)}
    special_row = {s["name"]: len(_mains) + i for i, (_f, s) in enumerate(specials)}
    abilities = _ability_ids(models)
    rows = []
    for name in sorted(items):
        it = items[name]
        effect = it["effect"]
        amount = abilities.get(it.get("ability"), NONE) if effect == "grant_ability" else 1 if effect in ("extra_life", "upgrade_main_weapon") else it["amount"]
        weapon = temp_row.get(it.get("temporary_weapon"), NONE) if effect == "add_temporary_weapon" else special_row.get(it.get("special_item"), NONE) if effect == "add_item_ammo" else main_row.get(it.get("main_weapon"), NONE) if effect == "upgrade_main_weapon" else NONE
        row = bytes([EFFECTS.index(effect), amount, weapon, abilities.get(it.get("requires_ability"), NONE), sprite_index[it["sprite"]], int(effect in PROTECTED_EFFECTS) | (2 if it.get("save_on_collect") else 0)])
        assert len(row) == ROW
        rows.append(row)
    return bytes([len(rows)]) + b"".join(rows)


def decode_item_table(blob: bytes) -> list[tuple[int, ...]]:
    if not blob:
        return []
    if len(blob) != 1 + blob[0] * ROW:
        raise ValueError(f"an item table of {blob[0]} rows of {ROW} bytes is {1 + blob[0] * ROW} bytes long, not {len(blob)}")
    return [tuple(blob[1 + i * ROW: 1 + (i + 1) * ROW]) for i in range(blob[0])]


def emit_enemy_drop_table(models: Mapping[str, Any]) -> bytes:
    """Item id and probability of each Enemy, in `enemy_table` order; empty without Items. A project with Items and no Enemy `drop` gets rows of (0xFF, 0): item.c drop_roll links
    against the table in every combat build with Items (task 11.3 part F)."""
    enemies = _by_name(models, "enemies", "enemies")
    ids = {n: i for i, n in enumerate(item_names(models))}
    if not ids:
        return b""
    if not enemies:
        return bytes([NONE, 0])
    out = bytearray()
    for name in sorted(enemies):
        drop = enemies[name].get("drop")
        out += bytes([ids[drop["item"]], drop.get("probability", 0)]) if drop else bytes([NONE, 0])
    return bytes(out)


def decode_enemy_drop_table(blob: bytes) -> list[tuple[int, int]]:
    if len(blob) % 2:
        raise ValueError(f"an enemy drop table of {len(blob)} bytes is not a multiple of 2")
    return [(blob[i], blob[i + 1]) for i in range(0, len(blob), 2)]


def reward_position(boss: Mapping[str, Any], room: Any) -> tuple[int, int] | None:
    """The Reward_Position of the Boss in `room` (R43.3, R43.4): the x and y of its `reward` record, else the Reward_Marker of the Room, else None (the defeat position)."""
    reward = boss.get("reward") or {}
    if "x" in reward and "y" in reward:
        return reward["x"], reward["y"]
    marker = [p for p in room.placements if p.kind == MARKER]
    return (marker[0].x, marker[0].y) if marker else None


def emit_reward_extension(models: Mapping[str, Any], room: Any, boss_name: str, flag: int) -> bytes:
    """The 6 bytes after the 6 of the Boss section: reward Item id, reward Collected_Flag, Reward_Position x and y (0xFFFF: the defeat position). Empty when the Boss has no reward record."""
    boss = _by_name(models, "bosses", "bosses").get(boss_name) or {}
    ids = {n: i for i, n in enumerate(item_names(models))}
    if not ids or not boss.get("reward"):
        return b""
    pos = reward_position(boss, room) or (NO_POSITION, NO_POSITION)
    return struct.pack("<BBHH", ids[boss["reward"]["item"]], flag, *pos)


def _line(rec: Any, key: str) -> int:
    return getattr(rec, "key_lines", {}).get(key, getattr(rec, "line", 1))


def check_items(models: Mapping[str, Any], errors: ErrorList) -> None:
    """Config_Errors that need no Room: R40.9 (an Item amount, or a maximum Health plus its raise Items, above 255), R42.2 (a drop probability outside 0 to 100), R42.7 and R42.8
    (Drop_Lifetime and Drop_Blink_Period). R41.5 is `sprites.check_sprite_budget`; the Schema already rejects a missing field and a wrong Item name."""
    raised = 0
    for file, data in _files(models, "items"):
        for it in data.get("items", ()):
            amount = it.get("amount")
            if isinstance(amount, int) and not 1 <= amount <= 255:
                errors.add_text(f"config/{file}", _line(it, "amount"), f"items[{it['name']}].amount", "an integer from 1 to 255 (an unsigned 8-bit value, R40.9)", str(amount))
            if it.get("effect") == "raise_max_health" and isinstance(amount, int):
                raised += amount
                start = (models.get("starting_state.yaml") or {}).get("max_health")
                if isinstance(start, int) and start + raised > 255:
                    errors.add_text(f"config/{file}", _line(it, "amount"), f"items[{it['name']}].amount",
                                    f"raise Items that keep max_health ({start}) of starting_state.yaml plus every raise_max_health amount at most 255 (R40.9)", f"{start} + {raised} = {start + raised}")
    from .weapons import _sections
    mains = {w["name"]: w for _f, w in _sections(models)[0]}
    melee = {n: w.get("kind") == "melee" for n, w in mains.items()}
    start = (models.get("starting_state.yaml") or {}).get("main_weapon")
    start_width = (mains[start].get("melee_hitbox") or {}).get("width") if melee.get(start) else None
    for file, data in _files(models, "items"):
        for it in data.get("items", ()):
            name = it.get("main_weapon")
            if it.get("effect") != "upgrade_main_weapon" or name not in melee:      # an unknown name or a name that is no Main_Weapon is the Schema's reference error
                continue
            if not melee[name]:
                errors.add_text(f"config/{file}", _line(it, "main_weapon"), f"items[{it['name']}].main_weapon", "a melee Main_Weapon (an upgrade replaces the melee Main_Weapon, task 13A.3)", f"{name}, a ranged Main_Weapon")
                continue
            width = (mains[name].get("melee_hitbox") or {}).get("width")
            if isinstance(start_width, int) and isinstance(width, int) and width <= start_width:      # R23.43; a ranged start Main_Weapon is the R23.22 Config_Error of weapons.check_weapons (task 13A.7)
                errors.add_text("config/weapons.yaml", _line(mains[name], "melee_hitbox"), f"main_weapons[{name}].melee_hitbox.width",
                                f"a Melee_Hitbox width greater than the width of the start Main_Weapon {start} ({start_width}) for the upgrade {name} that items[{it['name']}] names (R23.43)", str(width))
    for file, data in _files(models, "enemies"):
        for e in data.get("enemies", ()):
            p = (e.get("drop") or {}).get("probability")
            if p is not None and not (isinstance(p, int) and 0 <= p <= 100):
                errors.add_text(f"config/{file}", _line(e["drop"], "probability"), f"enemies[{e['name']}].drop.probability", "an integer percent from 0 to 100 (R42.2)", str(p))
    physics = models.get("physics.yaml") or {}
    life, blink = physics.get("drop_lifetime", DEFAULT_DROP_LIFETIME), physics.get("drop_blink_period", DEFAULT_DROP_BLINK)
    bad = False
    for key, value in (("drop_lifetime", life), ("drop_blink_period", blink)):
        if not (isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 65535):
            bad = True
            errors.add_text("config/physics.yaml", _line(physics, key), key, "a positive integer of at most 65535 frames (R42.7)", str(value))
    if not bad and blink > life:
        errors.add_text("config/physics.yaml", _line(physics, "drop_blink_period"), "drop_blink_period",
                        f"at most drop_lifetime ({life} frames) (R42.8)", f"drop_blink_period {blink}, drop_lifetime {life}")


def _protected_sprites(models: Mapping[str, Any], room: Any, by: Mapping[str, Any], items: Mapping[str, Any]) -> list[tuple[int, int, int, int, int]]:
    """(x0, x1, y0, y1, Sprite count) of each Protected_Item of the Room: its Placed_Items and its Boss reward at the Reward_Position (none when the position is the defeat position)."""
    out = []
    def add(item_name: str, x: int, y: int) -> None:
        d = by.get((items.get(item_name) or {}).get("sprite"))
        if d is not None:
            out.append((x - d.origin_x, x - d.origin_x + d.frame_width * 8, y - d.origin_y, y - d.origin_y + d.frame_height * 8, d.sprite_count))
    bosses = _by_name(models, "bosses", "bosses")
    for p in room.placements:
        if p.kind == "Item":
            add(p.name, p.x, p.y)
        elif p.kind == "Boss" and p.name in bosses and (bosses[p.name].get("reward") or {}).get("item"):
            pos = reward_position(bosses[p.name], room)
            if pos is not None:
                add(bosses[p.name]["reward"]["item"], *pos)
    return out


def check_room_items(models: Mapping[str, Any], rooms: Mapping[str, Any], errors: ErrorList) -> None:
    """R43.12 (the Reward_Position of a Boss outside its Room or on a solid Metatile) and the R42.19 warning (the Protected_Items in the Camera_View expanded by the Spawn_Margin
    use more Sprites than `sprite_budget.drops_items`; the Camera is tried where the set in view changes). Both need Items and run for the Rooms with a Boss or an Item."""
    if not has_items(models):
        return
    from .metatiles import table_from_models
    from .rooms import _collision_at, _inside
    table = table_from_models(models)
    bosses = _by_name(models, "bosses", "bosses")
    items = _by_name(models, "items", "items")
    by = {d.name: d for d in read_sprite_defs(models)}
    budget = budget_values(models)["drops_items"]
    margin = int((models.get("physics.yaml") or {}).get("spawn_margin", 2)) * METATILE
    boss_files = {b["name"]: f"config/{f}" for f, data in _files(models, "bosses") for b in data.get("bosses", ())}
    for room in rooms.values():
        for p in room.placements:
            if p.kind != "Boss" or p.name not in bosses:
                continue
            boss = bosses[p.name]
            reward = boss.get("reward") or {}
            if ("x" in reward) != ("y" in reward):
                errors.add_text(boss_files[p.name], _line(reward, "x" if "x" in reward else "y"), f"bosses[{p.name}].reward.{'y' if 'x' in reward else 'x'}",
                                "both x and y of the Reward_Position, or neither (R43.3)", f"only {'x' if 'x' in reward else 'y'} in Room {room.name}")
                continue
            pos = reward_position(boss, room)
            if pos is None:
                continue
            marker = "x" not in reward
            file, line, field = (room.file, next(q.line for q in room.placements if q.kind == MARKER), f"placements[{MARKER}]") if marker \
                else (boss_files[p.name], _line(reward, "x"), f"bosses[{p.name}].reward.x/y")
            if not _inside(room, *pos):
                errors.add_text(file, line, field, f"a Reward_Position inside Room {room.name} for Boss {p.name} (R43.12)", f"x {pos[0]}, y {pos[1]} is outside the Room")
            elif _collision_at(room, table, pos[1] // METATILE, pos[0] // METATILE) == "solid":
                errors.add_text(file, line, field, f"a Reward_Position of Room {room.name} for Boss {p.name} on no solid Metatile (R43.12)", f"x {pos[0]}, y {pos[1]} is on a solid Metatile")
        objs = _protected_sprites(models, room, by, items)
        if not objs:
            continue
        scroll = {"Horizontal_Scrolling": 0, "Vertical_Scrolling": 1}.get(room.room_type)
        view = (PLAYFIELD_WIDTH, PLAYFIELD_HEIGHT)
        size = (room.width * METATILE, room.height * METATILE)
        last = 0 if scroll is None else max(0, size[scroll] - view[scroll])
        cams = {0, last}
        for x0, x1, y0, y1, _n in objs:
            if scroll is not None:
                a0, a1 = (x0, x1) if scroll == 0 else (y0, y1)
                cams.update({a0 - view[scroll] - margin + 1, a1 + margin, a0, a1 - view[scroll]})
        best = (-1, 0)
        for cam in sorted(c for c in cams if 0 <= c <= last):
            lo, hi = cam - margin, cam + (view[scroll] if scroll is not None else 0) + margin
            total = sum(n for x0, x1, y0, y1, n in objs if scroll is None or ((x0 if scroll == 0 else y0) < hi and (x1 if scroll == 0 else y1) > lo))
            if total > best[0]:
                best = (total, cam)
        if best[0] > budget:
            errors.add_text(room.file, 1, f"room {room.name} Protected_Items", f"at most sprite_budget.drops_items ({budget}) Sprites of Protected_Items in the Camera_View expanded by the Spawn_Margin (R42.19)",
                            f"{best[0]} Sprites at Camera position {best[1]}", severity="warning")

PLACED_SIZE = 6
def emit_placed_items(models: Mapping[str, Any], room: Any, table: Any, room_name: str) -> bytes:
    """The items section of a Room (task 11.3 part B): per Placed_Item in Tiled order `item u8, x u16, y u16, Collected_Flag u8`. The Reward_Marker is not a Placed_Item."""
    ids = {n: i for i, n in enumerate(item_names(models))}
    out = b""
    for i, p in enumerate(room.placements):
        if p.kind == "Item":
            out += struct.pack("<BHHB", ids[p.name], p.x, p.y, table.flag_of(room_name, i))
    return out
def decode_placed_items(blob: bytes) -> list[tuple[int, int, int, int]]:
    return [struct.unpack_from("<BHHB", blob, at) for at in range(0, len(blob) - PLACED_SIZE + 1, PLACED_SIZE)]

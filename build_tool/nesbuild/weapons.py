"""`weapon_table`, `temp_weapon_table` and the cross-file Weapon checks (task 10.1 part A; R23.1, R23.10, R23.18, R23.24, R23.35,
R23.36, R23.40; design 5.5).
Checks that need more than one file (the single-file ranges, the melee and ranged field rules, the Temporary_Weapon limit rules and the
fuse against the lifetime are in the Schemas `weapons.schema.yaml` and `projectiles.schema.yaml`):
1. an Item's pickup amount is at most the maximum of its Temporary_Weapon, or at most the Item_Ammo maximum of its Special_Item (R23.18);
2. at most 255 Weapons of a kind, and at most 255 Main_Weapons, Special_Items and Temporary_Weapons together, so that a Weapon id (one byte, task 10.1 part C)
   is the weapon_table row, or the weapon_table row count plus the temp_weapon_table row, and 255 stays free as "none".
Both tables hold fixed-size rows: u8 row count N, then N rows. All fields are u8 (s8 where stated). 0xFF is "none".
Order. `weapon_table`: the Main_Weapons in sorted name order, then the Special_Items in the order of the weapons file (the order of the
SELECT cycle, R23.16; split files follow the main file in sorted file name order). `temp_weapon_table`: the Temporary_Weapons in sorted
name order. A projectile index is the position in `projectile_table` (sorted names), a pattern index the position in the projectile's
shot patterns (sprites.projectile_patterns, 0 = a single shot), an Ability index the Ability's `id` (its bit in the Ability_Mask) and a
sprite index the position in `sprite_table`.
Core, the first 18 bytes of every row:
    0 kind (0 ranged, 1 melee, 2 utility: a Special_Item with an action of utility; its other fields are 0 or none), 1 damage,
    2 Armor_Piercing_Level, 3 Ability index (none for a Main_Weapon and a Temporary_Weapon), 4 projectile index (ranged),
    5 pattern index (ranged), 6 maximum simultaneous projectiles (ranged, else 0), 7 fire interval (ranged, else 0),
    8 melee width, 9 melee height, 10 s8 melee x offset, 11 s8 melee y offset, 12 startup frames, 13 active frames, 14 recovery frames,
    15 swing projectile index, 16 swing pattern index, 17 swing sprite index.
A ranged row uses byte 8 (the melee width, 0 for it) as the `freezes` flag (R60.1, task 29.2 part B): 1 when the Weapon's projectiles freeze a freezable Enemy, else 0.
A ranged row also uses byte 9 (the melee height) as `stuns`, the stun in frames (R64.1, spell 4), and bit 0 of byte 10 (the melee x offset) as `stuns_bosses`; both are 0 in every ROM without a stun Weapon.
A utility row (grapple, task 10.6 part A; combat-10-6 decisions 1 and 6) keeps the 18 core bytes with these four set from the `utility` block:
    1 range / 2 (the range is 16 to 128 pixels, rounded down to an even number of pixels: 8 to 64), 7 pull speed in 1/16 pixel per frame (16 to 128),
    16 miss_sfx (an index into the project's sound effects, default 0; it takes the swing pattern byte, which a utility row never reads because its
    swing projectile index, byte 15, is none). Every other row, and a utility row with the defaults but miss_sfx, is as before.
`weapon_table` row (20 bytes): core, 18 Item_Ammo maximum (0 when the Special_Item has infinite ammo, which is also 0 for a
Main_Weapon), 19 Item_Ammo start. A spell of the Mana pool (`pool: mana`, task 28.6) has 18 = 0 and 19 = its `cost` (1 to 255).
`temp_weapon_table` row (21 bytes): core, 18 limit type (0 uses, 1 seconds), 19 the configured uses or seconds, 20 the maximum."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from .diagnostics import ErrorList
from .sprites import _by_name, _files, _s8, _signed, projectile_patterns, weapon_shots

NONE = 0xFF
def view_free_constants(models: Mapping[str, Any]) -> list:
    """PROJ_VIEW_FREE (projectiles.yaml `free_outside_view: true`, game-wide): a Player projectile whose center is outside the Camera_View is freed (proj.s). Nothing otherwise, so other ROMs keep their bytes."""
    from .codegen import Const
    if any(d.get("free_outside_view") is True for _f, d in _files(models, "projectiles") if isinstance(d, Mapping)):
        return [Const("PROJ_VIEW_FREE", 1, "projectiles.yaml free_outside_view: a Player projectile is freed when its center leaves the Camera_View")]
    return []
KIND_RANGED, KIND_MELEE, KIND_UTILITY = 0, 1, 2
UTIL_RANGE_DEFAULT, UTIL_SPEED_DEFAULT = 64, 4.0
LIMIT_USES, LIMIT_SECONDS = 0, 1
CORE_SIZE = 18
WEAPON_ROW = 20
TEMP_ROW = 21
MAX_ROWS = 255


def _sections(models: Mapping[str, Any]):
    """(main weapons sorted by name, Special_Items in file order, Temporary_Weapons sorted by name), each with its file."""
    mains, temps, specials = [], [], []
    for file, data in _files(models, "weapons"):
        mains += [(file, w) for w in data.get("main_weapons", ())]
        temps += [(file, w) for w in data.get("temporary_weapons", ())]
        specials += [(file, s) for s in data.get("special_items", ())]
    return sorted(mains, key=lambda t: t[1]["name"]), specials, sorted(temps, key=lambda t: t[1]["name"])


def check_weapons(models: Mapping[str, Any], errors: ErrorList) -> None:
    """The cross-file checks of R23.18 (pickup amounts), and the row limit."""
    mains, specials, temps = _sections(models)
    if len(mains) + len(specials) > MAX_ROWS:
        errors.add_text("config/weapons.yaml", 1, "main_weapons", f"at most {MAX_ROWS} Main_Weapons and Special_Items together (a Weapon index is one byte)",
                        f"{len(mains) + len(specials)}")
    if len(temps) > MAX_ROWS:
        errors.add_text("config/weapons.yaml", 1, "temporary_weapons", f"at most {MAX_ROWS} Temporary_Weapons (a Weapon index is one byte)", str(len(temps)))
    if len(mains) + len(specials) + len(temps) > MAX_ROWS and len(mains) + len(specials) <= MAX_ROWS and len(temps) <= MAX_ROWS:
        errors.add_text("config/weapons.yaml", 1, "main_weapons", f"at most {MAX_ROWS} Main_Weapons, Special_Items and Temporary_Weapons together (a Weapon id is one byte: "
                        "a weapon_table row, or the weapon_table row count plus a temp_weapon_table row)", f"{len(mains) + len(specials) + len(temps)}")
    _utility_sfx_check(models, errors, specials)
    _temporary_kind_check(errors, temps)
    _temporary_range_check(models, errors, temps)
    temp_max = {w["name"]: w["max"] for _f, w in temps}
    ammo_max = {s["name"]: s.get("item_ammo_max") for _f, s in specials}
    for file, data in _files(models, "items"):
        for rec in data.get("items", ()):
            amount = rec.get("amount")
            if not isinstance(amount, int):
                continue
            line = getattr(rec, "key_lines", {}).get("amount", getattr(rec, "line", 1))
            if rec.get("effect") == "add_temporary_weapon" and rec.get("temporary_weapon") in temp_max and amount > temp_max[rec["temporary_weapon"]]:
                errors.add_text(f"config/{file}", line, f"items[{rec['name']}].amount",
                                f"an integer from 1 to {temp_max[rec['temporary_weapon']]} (max of the Temporary_Weapon {rec['temporary_weapon']})", str(amount))
            if rec.get("effect") == "add_item_ammo" and ammo_max.get(rec.get("special_item")) is not None and amount > ammo_max[rec["special_item"]]:
                errors.add_text(f"config/{file}", line, f"items[{rec['name']}].amount",
                                f"an integer from 1 to {ammo_max[rec['special_item']]} (item_ammo_max of the Special_Item {rec['special_item']})", str(amount))


def _temporary_kind_check(errors: ErrorList, temps) -> None:
    """R23.1: a Temporary_Weapon is a ranged Weapon (task 13A.7: the melee Temporary_Weapon of the demos was removed)."""
    for file, w in temps:
        if w.get("kind") == "melee":
            line = getattr(w, "key_lines", {}).get("kind", getattr(w, "line", 1))
            errors.add_text(f"config/{file}", line, f"temporary_weapons[{w['name']}].kind", "ranged (a Temporary_Weapon is a ranged Weapon, R23.1)", "melee")
RANGE_MIN = 256   # R23.47: the width of the Camera_View in pixels
def _temporary_range_check(models: Mapping[str, Any], errors: ErrorList, temps) -> None:
    """R23.47 (task 13A.8): the projectile of a Temporary_Weapon has a range (speed in 1/16 px/frame times the lifetime in frames, divided by 16) of at least
    256 pixels, so that a shot ends at a solid Metatile, a target or the Room edge and not by its lifetime. An unknown projectile is the Schema's reference error."""
    projectiles = {p["name"]: p for _f, d in _files(models, "projectiles") for p in d.get("projectiles", ())}
    seen: set[str] = set()
    for _file, w in temps:
        p = projectiles.get(w.get("projectile"))
        if p is None or p["name"] in seen:
            continue
        seen.add(p["name"])
        speed, lifetime = p.get("speed", 32), p.get("lifetime", 120)
        if speed * lifetime < RANGE_MIN * 16:
            line = getattr(p, "key_lines", {}).get("speed", getattr(p, "line", 1))
            errors.add_text("config/projectiles.yaml", line, f"projectiles[{p['name']}]",
                            f"a range (speed times lifetime) of at least {RANGE_MIN} pixels, because the Temporary_Weapon {w['name']} fires it (R23.47)",
                            f"{speed * lifetime / 16:g} pixels (speed {speed}, lifetime {lifetime})")
def _utility_sfx_check(models: Mapping[str, Any], errors: ErrorList, specials) -> None:
    """A `miss_sfx` must name a sound effect of audio.yaml (R23.39, combat-10-6 decision 6) when the project lists any; with none, only 0 (the default) is accepted."""
    sounds = sum(len(d.get("sounds", ())) for _f, d in _files(models, "audio"))
    for file, s in specials:
        util = s.get("utility")
        if s.get("action", "weapon") != "utility" or not isinstance(util, dict) or util.get("miss_sfx", 0) < max(sounds, 1):
            continue
        line = getattr(util, "key_lines", {}).get("miss_sfx", getattr(util, "line", 1))
        errors.add_text(f"config/{file}", line, f"special_items[{s['name']}].utility.miss_sfx",
                        f"an index of a sound effect of audio.yaml (0 to {sounds - 1})" if sounds else "0 (audio.yaml lists no sound effects)", str(util["miss_sfx"]))


def _ability_ids(models: Mapping[str, Any]) -> dict[str, int]:
    return {a["name"]: a["id"] for a in _by_name(models, "abilities", "abilities").values()}


def _pattern_index(patterns: Mapping[str, list], projectile: str, shot: Mapping[str, Any] | None) -> int:
    shot = shot or {}
    count, step = shot.get("count", 1), shot.get("angle_step", 2)
    return 0 if count <= 1 else patterns[projectile].index((count, step))


def _core(w: Mapping[str, Any], ability: int, projectile_ids: Mapping[str, int], patterns: Mapping[str, list],
          sprite_index: Mapping[str, int]) -> bytearray:
    row = bytearray([NONE] * CORE_SIZE)
    for i in (0, 1, 2, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 16):
        row[i] = 0
    row[3] = ability
    row[1], row[2] = w["damage"], w.get("armor_piercing", 0)
    if w["kind"] == "ranged":
        row[0] = KIND_RANGED
        row[4] = projectile_ids[w["projectile"]]
        row[5] = _pattern_index(patterns, w["projectile"], w.get("shot_pattern"))
        row[6], row[7] = w["max_projectiles"], w.get("fire_interval", 15)
        row[8] = int(bool(w.get("freezes", False)))     # task 29.2 part B (R60.1): a ranged row has no melee width, so byte 8 is the `freezes` flag (0 or 1; 0 in every existing ROM)
        row[9] = w.get("stuns", 0)                      # task 29.2 spell 4 (R64.1): a ranged row has no melee height, so byte 9 is the stun in frames (0: the Weapon does not stun)
        row[10] = int(bool(w.get("stuns_bosses", False)))   # and byte 10 (the melee x offset) is the flags: bit 0 = the stun reaches a Boss
    else:
        box = w["melee_hitbox"]
        row[0] = KIND_MELEE
        row[8], row[9], row[10], row[11] = box["width"], box["height"], _s8(box["offset_x"]), _s8(box["offset_y"])
        row[12], row[13], row[14] = w.get("startup_frames", 2), w.get("active_frames", 6), w.get("recovery_frames", 8)
        swing = w.get("swing_projectile")
        if swing:
            row[15] = projectile_ids[swing["projectile"]]
            row[16] = _pattern_index(patterns, swing["projectile"], swing.get("shot_pattern"))
        if w.get("swing_sprite"):
            row[17] = sprite_index[w["swing_sprite"]]
    return row


def emit_weapon_table(models: Mapping[str, Any], sprite_index: Mapping[str, int]) -> bytes:
    mains, specials, _temps = _sections(models)
    projectile_ids = {n: i for i, n in enumerate(sorted(_by_name(models, "projectiles", "projectiles")))}
    patterns, abilities = projectile_patterns(models), _ability_ids(models)
    rows = []
    for _f, w in mains:
        rows.append(_core(w, NONE, projectile_ids, patterns, sprite_index) + bytes([0, 0]))
    for _f, s in specials:
        ability = abilities[s["ability"]]
        if s.get("action", "weapon") == "weapon":
            core = _core(s["weapon"], ability, projectile_ids, patterns, sprite_index)
        else:
            core = bytearray([0] * CORE_SIZE)
            core[0], core[3], core[4], core[15], core[17] = KIND_UTILITY, ability, NONE, NONE, NONE
            util = s["utility"]
            core[1] = util.get("range", UTIL_RANGE_DEFAULT) // 2
            core[7] = round(util.get("pull_speed", UTIL_SPEED_DEFAULT) * 16)
            core[16] = util.get("miss_sfx", 0)
        if s.get("pool") == "mana":        # task 28.6: a spell of the Mana pool has no Item_Ammo of its own: byte 18 is 0 and byte 19 holds the Mana cost (mana.py)
            rows.append(core + bytes([0, s["cost"]]))
            continue
        rows.append(core + bytes([s.get("item_ammo_max", 0), s.get("item_ammo_start", 0) if "item_ammo_max" in s else 0]))
    return bytes([len(rows)]) + b"".join(rows)


def emit_temp_weapon_table(models: Mapping[str, Any], sprite_index: Mapping[str, int]) -> bytes:
    _mains, _specials, temps = _sections(models)
    projectile_ids = {n: i for i, n in enumerate(sorted(_by_name(models, "projectiles", "projectiles")))}
    patterns = projectile_patterns(models)
    rows = []
    for _f, w in temps:
        seconds = "seconds" in w
        rows.append(_core(w, NONE, projectile_ids, patterns, sprite_index)
                    + bytes([LIMIT_SECONDS if seconds else LIMIT_USES, w["seconds"] if seconds else w["uses"], w["max"]]))
    return bytes([len(rows)]) + b"".join(rows)


@dataclass(frozen=True)
class DecodedWeapon:
    kind: int
    damage: int
    armor_piercing: int
    ability: int
    projectile: int
    pattern: int
    max_projectiles: int
    fire_interval: int
    melee_width: int
    melee_height: int
    melee_x: int
    melee_y: int
    startup: int
    active: int
    recovery: int
    swing_projectile: int
    swing_pattern: int
    swing_sprite: int
    # weapon_table: Item_Ammo maximum, start. temp_weapon_table: limit type, configured uses or seconds, maximum.
    extra: tuple[int, ...]

    @property
    def grapple_range(self) -> int:
        """Pixels (a utility row: the damage byte times 2)."""
        return self.damage * 2

    @property
    def pull_speed_16(self) -> int:
        """1/16 pixel per frame (a utility row: the fire interval byte)."""
        return self.fire_interval

    @property
    def miss_sfx(self) -> int:
        """Sound effect index (a utility row: the swing pattern byte)."""
        return self.swing_pattern


def _decode(blob: bytes, size: int) -> list[DecodedWeapon]:
    if len(blob) != 1 + blob[0] * size:
        raise ValueError(f"a weapon table of {blob[0]} rows of {size} bytes is {1 + blob[0] * size} bytes long, not {len(blob)}")
    out = []
    for i in range(blob[0]):
        r = blob[1 + i * size: 1 + (i + 1) * size]
        out.append(DecodedWeapon(*r[:10], _signed(r[10]), _signed(r[11]), *r[12:18], tuple(r[CORE_SIZE:])))
    return out


def decode_weapon_table(blob: bytes) -> list[DecodedWeapon]:
    return _decode(blob, WEAPON_ROW)


def decode_temp_weapon_table(blob: bytes) -> list[DecodedWeapon]:
    return _decode(blob, TEMP_ROW)
def blast_header(models: Mapping[str, Any]) -> str:
    """generated/arena_blast.h (the arena only, engine fix list item 13): the proj_kind (projectile_table index + 1, sorted names) of the first projectile with a detonation of a
    radius in Metatiles, and half the side of its square in pixels (16 x radius). 0 and 0 when there is none: the arena then draws no explosion."""
    kind = half = 0
    projectiles = sorted(_by_name(models, "projectiles", "projectiles").items())
    for k, (name, p) in enumerate(projectiles):
        radius = (p.get("detonation") or {}).get("radius")
        if isinstance(radius, int) and p.get("motion") != "burst":      # spell 4 (R64): a burst draws the strike's own ring (STRIKE_*), not the explosion that follows a flying projectile
            kind, half = k + 1, 16 * radius
            break
    text = ("/* Generated by the Build_Tool (nesbuild/weapons.py blast_header). Do not edit. */\n"
            f"#define BLAST_KIND {kind}\n#define BLAST_HALF {half}\n")
    strike = strike_weapon(models)
    if strike is not None:          # only a project with a stun Weapon of a burst projectile: every other header keeps its bytes
        text += f"#define STRIKE_WEAPON {strike[0]}\n#define STRIKE_HALF {strike[1]}\n"
    return text
def strike_weapon(models: Mapping[str, Any]) -> tuple[int, int] | None:
    """Spell 4 (R64, the strike's ring and flash): (the weapon_table row of the first Weapon with `stuns` whose projectile has the motion burst, half the side of its square in pixels: 16 x radius,
    or 128 for `screen`), or None. A Temporary_Weapon is not looked at (its id is past the weapon_table rows)."""
    projectiles = _by_name(models, "projectiles", "projectiles")
    mains, specials, _temps = _sections(models)
    weapons = [w for _f, w in mains] + [s.get("weapon") if s.get("action", "weapon") == "weapon" else None for _f, s in specials]
    for row, w in enumerate(weapons):
        p = projectiles.get((w or {}).get("projectile"))
        if w and w.get("stuns") and p is not None and p.get("motion") == "burst":
            radius = (p.get("detonation") or {}).get("radius", 2)
            return row, 128 if radius == "screen" else 16 * int(radius)
    return None

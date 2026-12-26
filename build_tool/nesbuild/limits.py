"""The Limit_Report (task 7.5; R2.8, R6.1 to R6.6, R6.9 to R6.12, R6.15, R6.19 to R6.22, R6.25 to R6.28, R6.31, R6.32, R6.35; design 2.6).

`compute_report` turns what the Build_Tool already knows (the checked config files, the Rooms, the Flag_Index table, the packed
ROM tables and an optional file of measured music ticks) into a `LimitReport`: rows with a used amount, a maximum and a percentage,
the RAM table, and the Config_Errors and warnings that the limits give. `format_report` prints it. Nothing here reads a clock, a host
path or the locale (R2.4), so the same input prints the same text.

A figure whose input does not exist yet is a row with `pending` set to the task that supplies it. It prints as `not yet available
(task N)` and is never counted as zero. The Engine's own sizes are the constants in `ENGINE_RAM` and `ENGINE_CONSTANTS` below; each
names its source. Task 12 and later replace the planning values with the sizes of the link map."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .banks import BANK_SIZE, PackResult, Plan
from .diagnostics import ErrorList
from .flags import MAX_DEFEATED_FLAGS, MAX_FLAGGED_ITEMS, FlagTable, assign_flags
from .tiledload import TiledRoom

# ------------------------------------------------------------------------------------------------ the Engine's constants

RAM_TOTAL = 2048                    # the NES CPU RAM (R6.6)
RAM_RESERVE_TARGET = 205            # 10 percent of 2048 (R9.26, R6.32)
SONG_UPDATE_LIMIT = 3700            # cycles of the worst famistudio_update tick (DR9, design 3.4); the harness has the same number
STACK_PAGE_UNUSED = 192             # ram-budget.md: the unused part of the stack page, not counted as reserve
ZERO_PAGE_UNUSABLE = 2              # $00 and $01: 256 bytes of zero page, the budget region is $02 to $FF (254 bytes)
DEFAULT_MAX_ACTIVE_ENEMIES = 4      # R29.1
ENEMY_ENTRY_SHARED = 17             # ram-budget.md, Enemy_Pool row: 16 shared bytes, plus the Spawn_Grace counter of task 10.8a item 15 (R29.32) ...
BLOCK_ARCHETYPE_STATE = {"Patrol": 0, "Shooter": 1, "Sine_Flyer": 4, "Hopper": 2, "Dropper": 2, "Turret": 0}   # design 5.16: Archetype_State bytes of each built-in building block (R33.10); a Boss_Slot holds 8
ENEMY_ARCHETYPE_STATE = 8           # ... plus 8 of Archetype_State. A planning value until task 10.2 gives each Archetype its size (R6.20)
SPAWN_QUEUE_BYTES = 8               # R6.12
SPAWN_FLAG_BITS = 8                 # one spawn-state bit per Enemy_Placement (R6.35; ram-budget.md: 4 bytes for 32, 32 for 256)
EFFECT_STREAMS = 2                  # the Sound_Engine's configured sound-effect streams (ram-budget.md, task 3.1)

# (name, bytes, source). Every row of the "Estimated allocation" table of ram-budget.md that is a fixed size, in the order of
# that table. The rows that depend on the Game_Project are computed in `ram_items`: Enemy_Pool and the spawn-state flags.
ENGINE_RAM: tuple[tuple[str, int, str], ...] = (
    ("Zero page: cc65 runtime", 26, "ram-budget.md"),
    ("Zero page: Engine hot variables", 114, "ram-budget.md"),
    ("Hardware stack", 64, "ram-budget.md"),
    ("OAM_Shadow_Buffer", 256, "ram-budget.md, R6.10"),
    ("cc65 software stack", 128, "ram-budget.md"),
    ("Player physics RAM", 33, "ram-budget.md, R6.28, task 8.5"),
    ("Camera, Room and Doorway state", 65, "ram-budget.md, task 9.4"),
    ("Metatile lookup state", 30, "ram-budget.md, task 8.1, design 5.2, R9.12"),
    ("Player state (Health, Abilities, weapons)", 18, "ram-budget.md, task 10.1, task 10.6 (ph_gp_index); 27 before the player name (9) was removed"),
    ("Flag_Bitfield", 36, "ram-budget.md, R6.15"),
    ("Combat state", 10, "ram-budget.md, task 10.1"),
    ("Player and Enemy projectiles", 80, "ram-budget.md, task 10.1, task 10.8 decision 37"),
    ("Boss_Slot", 64, "ram-budget.md, R6.25 (planning value: 24 shared, 32 Boss_State, 8 building-block state)"),
    ("Boss bar and title card bits", 2, "task 11.1 (boss_bar as drawn, the card-active byte: boss_seen); from the reserve, plan question 5"),
    ("Boss audio hook bytes", 4, "task 11.1 (boss_mu_req, boss_mu_seq, boss_mu_song, boss_victory_seq); from the reserve"),
    ("Per-Boss title card seen bits", 4, "task 11.1 (boss_seen_flags: one bit per Defeated_Flag index, 32 Bosses); from the reserve"),
    ("Spawn_Queue", SPAWN_QUEUE_BYTES, "ram-budget.md, R6.12"),
    ("Spawn scan window", 2, "ram-budget.md, task 10.4 (sp_lo, sp_hi)"),
    ("Room override list", 28, "ram-budget.md, R6.33"),
    ("Drops and Items", 108, "ram-budget.md, R6.12, task 11.3 (44 before; from the reserve)"),
    ("PPU update buffer", 128, "ram-budget.md"),
    ("Palette buffer", 0, "ram-budget.md, task 10.1, DR6 option B"),
    ("HUD shadow state", 24, "ram-budget.md"),
    ("Sound_Engine", 191, "ram-budget.md, task 3.1 (2 effect streams, optional music features)"),
    ("Enemy_Random", 2, "ram-budget.md, R6.21"),
    ("Miscellaneous Engine variables", 5, "ram-budget.md, task 8.5"),
    ("Game_Hook scratch", 11, "ram-budget.md"),
    ("Streaming entry buffer", 74, "ram-budget.md, DR7"),
    ("cc65 library data", 0, "ram-budget.md, DR6"),
)

ENGINE_CONSTANTS = {      # name -> (value, source)
    "Enemy entry shared bytes": (ENEMY_ENTRY_SHARED, "ram-budget.md"),
    "Archetype_State bytes (planning)": (ENEMY_ARCHETYPE_STATE, "ram-budget.md; task 10.2 replaces it"),
}

# Task 15 part B4 (measurements 8): RAM that only some ROMs link. A row is in the RAM table only when the ROM links its source.
# (flag, name, bytes, source)
OPTIONAL_RAM: tuple[tuple[str, str, int, str], ...] = (
    ("env", "Environment (env.c)", 10, "task 15 measurement 8: env.o BSS 10 (env_t, env_loads, env_pal and 7 working bytes); zero page in the --flow ROM, ordinary RAM in the --game ROM"),
    ("hazard", "Hazard (hazard_a.s)", 5, "task 15 measurement 8: hazard_a.o BSS 5 (hz_n, hz_t, hz_c0, hz_row); the --game ROM"),
    ("slide", "Slide (physics.s)", 4, "task 15 measurement 8: ph_slide_ok, ph_slide_t, ph_sby, ph_sbh under SLIDE (a project with a slide Ability)"),
    ("levitate", "Levitate (physics.s)", 3, "task 28.8: ph_lev_ok, ph_lev_t, ph_lev_used under LEVITATE (a project with a levitate Ability)"),
    ("mana", "Mana (weapon.s, hud_a.s)", 7, "task 28.6: wpn_mana, wpn_mana_max, wpn_mana_t (weapon.s) and hud_mn, hud_mm, hud_mnf, hud_mns (hud_a.s) under MANA (the --game ROM of a project with a `mana` entry)"),
    ("lights", "Lights (light_a.s)", 30, "task 28.5 part 1: the Light list, the applied list, the flight and the temporaries of light_a.s under LIGHTS (a --game ROM with a `lights` entry or an unlit Room); part 2B-1: 3 more (lt_v0, lt_sl, lt_lo, the row window and the ring cursor of a Vertical_Scrolling Room); re-set after a link measures it"),
    ("light_fade", "Light fade (light_a.s)", 5, "fade experiment: lt_ax, lt_ay and lt_ar have one more entry (the applied Light of the flight before: 3 bytes) and lt_hm and lt_wm (the half-lit and the rewritten cells of a byte) under LIGHTS_FADE"),
    ("light_proj", "Light projectile ages (light_a.s)", 3, "task 28.5 part 2A: lt_pa (one byte for each Light slot) under LIGHTS_PROJ (a weapon with a light_radius); re-set after a link measures it"),
    ("jingles", "Second sound stream (sound.inc)", 17, "task 15 part B5: -D SOUND_JINGLES in the --game ROM, audio.o BSS 180 to 197: stream 1 request and priorities 3, jingle request and count 3, Area song 1, low-health loop 2 and its cache 2, idle flag 1, multiply 5"),
)
ZP_REGION_BYTES = 0xFE              # $0002 to $00FF (memmap.ZP_REGION)
RAM_REGION_BYTES = 0x480            # $0300 to $077F (memmap.RAM_REGION)
CACHE_SLOTS = 4                     # engine/src/oam_build.s: the OAM builder caches 4 Sprite_Definitions, slot = sprite_table index and 3
CACHE_MISS_CYCLES = 1100            # task 15 measurement 10: about 1,100 cycles a miss (1,117 in the worst pass)
# Limits of R6.2 and R6.13 (design 2.6). A `None` maximum means that the spec names no number.
MAX_ROOMS, MAX_AREAS, MAX_ABILITIES = 256, 16, 16
MAX_ENEMY_DEFS, MAX_BOSS_DEFS = 32, 16
MAX_METATILES = 256
MAX_OVERRIDES_PER_ROOM = 4
OVERRIDE_KINDS = ("Ability_Gate", "Hazard_Marker")


@dataclass(frozen=True)
class RamItem:
    name: str
    bytes: int
    source: str


@dataclass(frozen=True)
class Row:
    """One line of the report. `used` is None while `pending` names the task that will supply it."""
    group: str
    name: str
    used: int | None
    maximum: int | None = None
    note: str = ""
    pending: str = ""


@dataclass
class LimitReport:
    rows: list[Row] = field(default_factory=list)
    ram: list[RamItem] = field(default_factory=list)
    ram_total: int = 0
    ram_reserve: int = 0
    rooms: list[tuple[str, str]] = field(default_factory=list)        # per Room: name, the scanline figure or why there is none
    songs: list[tuple[str, str]] = field(default_factory=list)        # per music track: name, the measured result or why there is none
    tools: list[tuple[str, str]] = field(default_factory=list)
    banks: list[str] = field(default_factory=list)                    # per PRG bank: used and free bytes, from the link map (task 15 part B4)
    errors: ErrorList = field(default_factory=ErrorList)


# ------------------------------------------------------------------------------------------------ RAM (R6.6, R6.10, R6.12, R6.20 to R6.22, R6.25 to R6.28, R6.32, R6.35)

def spawn_flag_bytes(max_enemy_placements: int) -> int:
    """The spawn-state flag array, one bit per Enemy_Placement of the largest Room, rounded up to bytes (R6.35)."""
    return -(-max_enemy_placements // SPAWN_FLAG_BITS)


def enemy_entry_size() -> int:
    return ENEMY_ENTRY_SHARED + ENEMY_ARCHETYPE_STATE


def ram_items(max_active_enemies: int, max_enemy_placements: int, fixed: Sequence[tuple[str, int, str]] = ENGINE_RAM,
              linked: Sequence[str] = ()) -> list[RamItem]:
    """Every contribution to the RAM total, in a fixed order: the fixed Engine rows, then the two that the Game_Project sizes, then the rows of
    the optional parts that the ROM links (`linked`: "env", "hazard", "slide"; task 15 part B4)."""
    items = [RamItem(n, b, s) for n, b, s in fixed]
    items.append(RamItem(f"Enemy_Pool ({max_active_enemies} x {enemy_entry_size()} bytes)", max_active_enemies * enemy_entry_size(),
                         "R6.10, R6.20: Max_Active_Enemies times the per-Enemy entry size"))
    items.append(RamItem(f"Enemy_Placement spawn-state flags ({max_enemy_placements} placements in the largest Room)",
                         spawn_flag_bytes(max_enemy_placements), "R6.35"))
    items += [RamItem(n, b, s) for flag, n, b, s in OPTIONAL_RAM if flag in linked]
    return items


def ram_reserve(total: int) -> int:
    """The unallocated reserve: what is left of 2048 after the allocated bytes, the unused part of the stack page and the two
    zero-page bytes that the budget never uses. For the plan of ram-budget.md this gives 207 bytes (224 before task 10.1), 2 above the target of 205."""
    return RAM_TOTAL - total - STACK_PAGE_UNUSED - ZERO_PAGE_UNUSABLE


def check_ram(items: Sequence[RamItem], errors: ErrorList, file: str = "config/physics.yaml", line: int = 1) -> int:
    """Add the Config_Error of R6.6, R6.22 and R6.27 when the total is over 2048, and the warning of R6.32 when the reserve is
    under 205. Returns the total."""
    total = sum(i.bytes for i in items)
    if total > RAM_TOTAL:
        top = sorted(items, key=lambda i: (-i.bytes, i.name))[:3]
        pool = next((i for i in items if i.name.startswith("Enemy_Pool")), None)
        boss = next((i for i in items if i.name == "Boss_Slot"), None)
        errors.add_text(file, line, "ram", f"a RAM total of at most {RAM_TOTAL} bytes",
                        f"{total} bytes, {total - RAM_TOTAL} over. Largest contributors: "
                        + "; ".join(f"{i.name} {i.bytes}" for i in top)
                        + f". Enemy_Pool RAM {pool.bytes if pool else 0} (the Archetype whose Archetype_State sets the entry size: "
                          f"not yet available, task 10.2; planning value {ENEMY_ARCHETYPE_STATE} bytes)"
                        + f". Boss_Slot RAM {boss.bytes if boss else 0} (Boss_Archetype: not yet available, task 11.1)")
    else:
        reserve = ram_reserve(total)
        if reserve < RAM_RESERVE_TARGET:
            errors.add_text(file, line, "ram", f"an unallocated RAM reserve of at least {RAM_RESERVE_TARGET} bytes (R9.26)",
                            f"{reserve} bytes ({total} of {RAM_TOTAL} allocated)", severity="warning")
    return total


# ------------------------------------------------------------------------------------------------ the figures

def _records(models: Mapping[str, Any], stem: str, key: str) -> list[Any]:
    """Every record under `key` in `<stem>.yaml` and in a split file `<stem>.<name>.yaml` (design 6.2)."""
    out: list[Any] = []
    for file in sorted(models):
        data = models[file]
        if file.split(".", 1)[0] == stem and isinstance(data, dict):
            value = data.get(key)
            if isinstance(value, (list, tuple)):
                out.extend(value)
    return out


def declared_rooms(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> list[str]:
    """Room index order (R5.8): the `rooms` lists of the Areas in declaration order, then any Room no Area lists, sorted."""
    seen: list[str] = []
    for area in _records(models, "areas", "areas"):
        for name in area.get("rooms", ()) or ():
            if name in rooms and name not in seen:
                seen.append(name)
    return seen + sorted(n for n in rooms if n not in seen)


def _count_row(errors: ErrorList, group: str, name: str, used: int, maximum: int | None, label: str, note: str = "") -> Row:
    if maximum is not None and used > maximum:
        errors.add_text("config", 1, name, f"at most {maximum} {label} (R6.5)", f"{used}")
    return Row(group, name, used, maximum, note)


def block_state_rows(models: Mapping[str, Any]) -> list[Row]:
    """R33.10 (task 11.2 part A): one line for the Archetype_State bytes of each building block that a Phase_Runner phase uses, out of the 8 bytes of building-block state of the Boss_Slot."""
    used = sorted({ph["attack"]["archetype"] for b in _records(models, "bosses", "bosses") if b.get("archetype") == "Phase_Runner"
                   for ph in (b.get("params") or {}).get("phases", ()) if ph.get("attack") and ph["attack"].get("archetype") in BLOCK_ARCHETYPE_STATE})
    return [Row("Boss building blocks", f"Archetype_State bytes of {a}", BLOCK_ARCHETYPE_STATE[a], ENEMY_ARCHETYPE_STATE, "Phase_Runner building block (R33.10, design 5.16)") for a in used]
def gate_twin_count(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> int:
    """R1.34 (task 11.4 part B): the twin Metatile_Table entries of the Ability_Gates (the combat build with Items), one per Metatile index inside a gate rectangle."""
    from .abilities import read_gates, twin_sources
    if "items.yaml" not in models or not any(p.kind == "Ability_Gate" for r in rooms.values() for p in r.placements):
        return 0
    return len(twin_sources(rooms, {n: read_gates(models, r) for n, r in rooms.items()}))
def unlit_twin_count(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom]) -> int:
    """Task 28.4 (R58.7): the dim twin entries of the unlit Rooms, one per Metatile index (except 0) that an unlit Room uses."""
    from .environment import unlit_rooms
    from .unlit import twin_sources
    return len(twin_sources(rooms, unlit_rooms(models, rooms)))
def _hud_bank_tiles(hud: Mapping[str, Any]) -> int:
    from .hud import bank_tiles
    return bank_tiles(hud) if hud else 0
def count_rows(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], errors: ErrorList) -> list[Row]:
    g = "Counts"
    bosses = len(_records(models, "bosses", "bosses"))
    hud = models.get("hud.yaml") or {}
    twins = gate_twin_count(models, rooms)
    dim = unlit_twin_count(models, rooms)
    override = max((sum(p.kind in OVERRIDE_KINDS for p in r.placements) for r in rooms.values()), default=0)
    return [
        _count_row(errors, g, "Rooms", len(rooms), MAX_ROOMS, "Rooms"),
        _count_row(errors, g, "Areas", len(_records(models, "areas", "areas")), MAX_AREAS, "Areas"),
        _count_row(errors, g, "Abilities", len(_records(models, "abilities", "abilities")), MAX_ABILITIES, "Abilities"),
        _count_row(errors, g, "Enemy definitions", len(_records(models, "enemies", "enemies")), MAX_ENEMY_DEFS, "Enemy definitions"),
        _count_row(errors, g, "Boss definitions", bosses, MAX_BOSS_DEFS, "Boss definitions"),
        _count_row(errors, g, "Metatile_Table entries", len(_records(models, "metatiles", "metatiles")) + twins + dim, MAX_METATILES, "Metatile_Table entries",
                   f"including {twins} dynamic twins of the Metatiles inside Ability_Gate rectangles" + (f" and {dim} dim twins of the Metatiles of unlit Rooms" if dim else "") + " (R1.34)"),
        Row(g, "HUD elements", len(hud.get("elements", ()) or ()) + len(hud.get("icons", ()) or ()), None,
            "elements plus icons; the spec names no maximum (open decision)"),
        Row(g, "HUD bank Tiles", _hud_bank_tiles(hud), 128, "the highest Tile that hud.yaml names, plus one, out of the 128 Tiles of the HUD bank (R45.22, task 13A.12)"),
        Row(g, "Enemy_Archetypes", None, 24, pending="task 10.3: the Archetype registry, built-in plus custom (R6.23)"),
        Row(g, "Boss_Archetypes", None, 14, pending="task 11.2: the Archetype registry, built-in plus custom (R6.26)"),
        Row(g, "Custom_Enemy_Archetypes", None, 16, pending="task 7.6: the hooks stage"),
        Row(g, "Custom_Boss_Archetypes", None, 8, pending="task 7.6: the hooks stage"),
        _count_row(errors, g, "Override regions in the busiest Room", override, MAX_OVERRIDES_PER_ROOM, "override regions per Room (R6.33)",
                   "counted as Ability_Gate and Hazard_Marker placements"),
    ] + block_state_rows(models)


def rom_rows(result: PackResult | None, plan: Plan, music_bytes: int | None = None) -> list[Row]:
    g = "ROM"
    if result is None:
        return [Row(g, "ROM size and banks", None, pending="the build command's pipeline stage packs the tables and supplies it (task 7.9)")]
    fixed = plan.fixed_bank
    rows = [Row(g, "Total ROM size (bytes)", plan.prg_banks * BANK_SIZE + plan.chr_bytes, 32 * BANK_SIZE + 128 * 1024,
                "the size of the ROM that the build writes: the packer's PRG banks and the CHR units that the Engine's 8 KB plus the tables need (task 7.9)"),
            Row(g, "PRG banks", plan.prg_banks, 32, "8 KB each"),
            Row(g, "CHR banks (1 KB)", plan.chr_bytes // 1024, 128),
            Row(g, "CHR use (bytes)", result.chr_used, plan.chr_bytes)]
    for bank in sorted(result.used):
        extra = plan.fixed_code_bytes if bank == fixed else 0
        label = f"PRG bank {bank}" + (" (fixed, $C000)" if bank == fixed else "")
        rows.append(Row(g, label, result.used[bank] + extra, BANK_SIZE,
                        f"tables {result.used[bank]} bytes plus {extra} bytes of code" if extra else "tables"))
    rows.append(Row(g, "Fixed-bank use", result.used.get(fixed, 0) + plan.fixed_code_bytes, BANK_SIZE, "tables plus the bytes that the link configuration reserves for Engine code (ld65 fails if the code is larger)"))
    rows += music_rows(music_bytes)
    return rows
MUSIC_BANK_BYTES = BANK_SIZE        # the music and effect data sit in PRG bank 5 ($A000, 8 KB)
def sound_engine_ram() -> int:
    return next(b for n, b, _ in ENGINE_RAM if n == "Sound_Engine")
def music_rows(music_bytes: int | None) -> list[Row]:
    """R46.11: the Sound_Engine RAM and the size of the converted music and effect data. A build that does not convert the audio has no size."""
    g = "ROM"
    ram = Row(g, "Sound_Engine RAM (bytes)", sound_engine_ram(), RAM_TOTAL, "the Sound_Engine row of the RAM table (2 effect streams)")
    if music_bytes is None:
        return [ram, Row(g, "Music data size", None, pending="task 7.9: the audio data is converted only in the ROMs that play it (task 13.4)")]
    return [ram, Row(g, "Music data size", music_bytes, MUSIC_BANK_BYTES, "converted music and sound-effect data in PRG bank 5 (task 13.4, R46.11)")]


def flag_rows(flags: FlagTable | None) -> list[Row]:
    """The flag figures (the Flag_Bitfield lives in RAM only: game saves were removed, so there is no Save_Record and no SRAM)."""
    g = "Flags"
    rows = []
    if flags is None:
        rows.append(Row(g, "Placed_Items plus rewards", None, MAX_FLAGGED_ITEMS, pending="fix the Config_Errors of the Flag_Index assignment"))
        rows.append(Row(g, "Bosses placed", None, MAX_DEFEATED_FLAGS, pending="fix the Config_Errors of the Flag_Index assignment"))
    else:
        rows.append(Row(g, "Placed_Items plus Boss rewards (Max_Flagged_Items)", len(flags.flags), MAX_FLAGGED_ITEMS))
        rows.append(Row(g, "Bosses placed (Max_Defeated_Flags)", len(flags.defeated), MAX_DEFEATED_FLAGS))
    rows.append(Row(g, "Flag_Bitfield RAM (bytes)", 36, 36, "32 Collected_Flags plus 4 Defeated_Flags"))
    return rows
SCANLINE_LIMIT = 8                  # R6.8: the hardware draws 8 Sprites per scanline


def check_scanlines(rooms: Mapping[str, TiledRoom], order: Sequence[str], models: Mapping[str, Any] | None = None, sprites: Any = None,
                    errors: ErrorList | None = None) -> list[tuple[str, str]]:
    """R6.8 and R6.11: the worst Sprite count per scanline of each Room, from the Sprite_Definitions of task 7.8 (`sprites`, a
    `SpriteBuild`). Without them each Room is listed with the reason that there is no figure. A figure over 8 is a warning that names
    the Room, the scanline, the Camera position and the count (R6.8, R30.19)."""
    if sprites is None or models is None:
        return [(n, "not yet available (the sprite sheets are not all present, so there is no sprite_table)") for n in order]
    from .sprites import room_scanlines
    by = {d.name: d for d in sprites.defs}
    out = []
    for n in order:
        fig = room_scanlines(rooms[n], models, by)
        if fig is None:
            out.append((n, "not yet available (game.yaml names no Player sprite)"))
            continue
        out.append((n, f"{fig.count} of {SCANLINE_LIMIT} Sprites at scanline {fig.scanline}, Camera position {fig.camera}"))
        if fig.count > SCANLINE_LIMIT and errors is not None:
            errors.add_text(rooms[n].file, 1, "sprites per scanline", f"at most {SCANLINE_LIMIT} Sprites on a scanline (R6.8)",
                            f"{fig.count} Sprites at scanline {fig.scanline}, Camera position {fig.camera}", severity="warning")
    return out


def sprite_rows(sprites: Any, pending: str) -> list[Row]:
    """Sprite and Tile use (task 7.8; R5.13): the Sprite_Definitions, the Shared_Sprite_Bank and each Area's windows."""
    from .sprites import AREA_TILES, MAX_SPRITE_DEFS, SHARED_TILES
    g = "Sprites"
    if sprites is None:
        return [Row(g, "Sprite_Definitions", None, MAX_SPRITE_DEFS, pending=pending),
                Row(g, "Shared_Sprite_Bank Tiles", None, SHARED_TILES, pending=pending),
                Row(g, "Area sprite Tiles (each Area)", None, AREA_TILES, pending=pending)]
    rows = [Row(g, "Sprite_Definitions", len(sprites.defs), MAX_SPRITE_DEFS),
            Row(g, "Shared_Sprite_Bank Tiles", sprites.placement.shared_used, SHARED_TILES)]
    rows += [Row(g, f"Area {name} sprite Tiles", used, AREA_TILES) for name, used in sprites.placement.area_used]
    rows += [Row(g, "sprite_table (bytes)", len(sprites.sprite_table), None), Row(g, "projectile_table (bytes)", len(sprites.projectile_table), None)]
    return rows


def room_sprite_names(room: TiledRoom, models: Mapping[str, Any]) -> list[str]:
    """The Sprite_Definitions that the OAM builder draws with the cache in one Room: the Player's, the projectiles of the Player's Weapons, and
    the Sprite and the projectiles of each Enemy and Boss placed in the Room. Sorted by name."""
    from .sprites import _by_name, _files, _projectile_refs, weapon_shots
    projectiles, enemies, bosses = _by_name(models, "projectiles", "projectiles"), _by_name(models, "enemies", "enemies"), _by_name(models, "bosses", "bosses")
    names: set[str] = set()
    shots: set[str] = {name for *_a, name, _c, _s, _m, _r in weapon_shots(models)}
    for _f, data in _files(models, "game"):
        if data.get("player_sprite"):
            names.add(data["player_sprite"])
    for p in room.placements:
        if p.kind == "Enemy" and p.name in enemies:
            names.add(enemies[p.name]["sprite"])
            if (enemies[p.name].get("weapon") or {}).get("projectile"):
                shots.add(enemies[p.name]["weapon"]["projectile"])
        elif p.kind == "Boss" and p.name in bosses:
            names.add(bosses[p.name]["sprite"])
            _projectile_refs(bosses[p.name], shots, set())
    names |= {projectiles[n]["sprite"] for n in shots if n in projectiles}
    return sorted(names)
def check_cache_slots(rooms: Mapping[str, TiledRoom], order: Sequence[str], models: Mapping[str, Any], sprites: Any, errors: ErrorList) -> None:
    """Task 15 part B4 (measurement 10, option C): the OAM builder caches CACHE_SLOTS Sprite_Definitions, slot = sprite_table index and 3, and the
    table is sorted by name. Two definitions of one Room in the same slot reload each other on every pass. One warning for each such pair."""
    if sprites is None:
        return
    for n in order:
        names = [x for x in room_sprite_names(rooms[n], models) if x in sprites.sprite_index]
        for slot in range(CACHE_SLOTS):
            same = [x for x in names if sprites.sprite_index[x] & (CACHE_SLOTS - 1) == slot]
            for i, a in enumerate(same):
                for b in same[i + 1:]:
                    errors.add_text(rooms[n].file, 1, "sprite cache slots", f"no two Sprite_Definitions of one Room in the same OAM cache slot (slot = sprite_table index and {CACHE_SLOTS - 1}, {CACHE_SLOTS} slots)",
                                    f"Room {n}: Sprites '{a}' (index {sprites.sprite_index[a]}) and '{b}' (index {sprites.sprite_index[b]}) share OAM cache slot {slot}; "
                                    f"each pass that draws both reloads one for the other, about {CACHE_MISS_CYCLES:,} cycles a miss. Rename one so that the sorted indexes differ in the low two bits",
                                    severity="warning")
# ------------------------------------------------------------------------------------------------ the per-song limit (DR9)

def load_measurements(path: Path, errors: ErrorList) -> dict[str, dict]:
    """Read the file that the harness's song_limit tool writes: {"format": 1, "tracks": [{"song", "track", "effect_streams", "cycles",
    "pattern", "row"}]}. Returns song file -> entry. A file that does not parse is a Config_Error."""
    shown = Path(path).name
    try:
        data = json.loads(Path(path).read_text())
        entries = data["tracks"]
        out = {}
        for e in entries:
            out[str(e["song"])] = {"song": str(e["song"]), "track": str(e["track"]), "effect_streams": int(e["effect_streams"]),
                                   "cycles": int(e["cycles"]), "pattern": int(e["pattern"]), "row": int(e["row"])}
        if data.get("format") != 1:
            raise ValueError("format must be 1")
        return out
    except (OSError, ValueError, KeyError, TypeError) as e:
        errors.add_text(shown, 1, "tracks", 'a measurement file {"format": 1, "tracks": [{song, track, effect_streams, cycles, pattern, row}]}',
                        f"{type(e).__name__}: {e}")
        return {}


def check_songs(models: Mapping[str, Any], measured: Mapping[str, dict] | None, errors: ErrorList,
                limit: int = SONG_UPDATE_LIMIT) -> tuple[list[Row], list[tuple[str, str]]]:
    """Check the worst famistudio_update tick of every music track against `limit` cycles with EFFECT_STREAMS busy (DR9). The
    Build_Tool runs no emulator: `measured` is what the harness wrote. A track without a usable measurement is a warning, not an error,
    because the measurement runs on the user's machine (an emulator is needed)."""
    tracks = _records(models, "audio", "tracks")
    lines: list[tuple[str, str]] = []
    worst: tuple[int, str] | None = None
    for t in tracks:
        name, song = t["name"], t["file"]
        m = (measured or {}).get(song)
        if m is None:
            lines.append((name, f"not measured ({song}: no entry in the measurement file)" if measured is not None
                          else f"not measured ({song}: no measurement file)"))
            errors.add_text(song, 1, f"tracks[{name}]", f"a measurement of the worst famistudio_update tick (limit {limit} cycles, DR9)",
                            "not measured; run the harness song_limit tool and pass its file to the build", severity="warning")
            continue
        if m["effect_streams"] < EFFECT_STREAMS:
            lines.append((name, f"not measured with {EFFECT_STREAMS} effect streams (measured with {m['effect_streams']})"))
            errors.add_text(song, 1, f"tracks[{name}]", f"a measurement with {EFFECT_STREAMS} effect streams busy",
                            f"a measurement with {m['effect_streams']}", severity="warning")
            continue
        lines.append((name, f"{m['cycles']} of {limit} cycles at pattern {m['pattern']}, row {m['row']}"))
        if worst is None or m["cycles"] > worst[0]:
            worst = (m["cycles"], name)
        if m["cycles"] > limit:
            errors.add_text(song, 1, f"tracks[{name}]", f"a worst famistudio_update tick of at most {limit} cycles with {EFFECT_STREAMS} "
                            "effect streams busy (DR9)",
                            f"{m['cycles']} cycles, {m['cycles'] - limit} over, in song {song}, track '{m['track']}', pattern {m['pattern']}, "
                            f"row {m['row']} (both counted from 0); thin that pattern")
    rows = [Row("Music", "Worst famistudio_update tick (cycles)", worst[0] if worst else None, limit,
                f"track {worst[1]}" if worst else "", pending="" if worst else "no measurement file: run the harness song_limit tool")]
    rows.append(Row("Music", "Music tracks measured", sum(1 for _, s in lines if " cycles at " in s), len(tracks)))
    return rows, lines


# ------------------------------------------------------------------------------------------------ the report

def compute_report(models: Mapping[str, Any], rooms: Mapping[str, TiledRoom], *, flags: FlagTable | None = None,
                   pack: PackResult | None = None, plan: Plan | None = None, measurements: Mapping[str, dict] | None = None,
                   tools: Sequence[tuple[str, str]] | None = None, sprites: Any = None,
                   sprite_pending: str = "the sprite sheets are not all present",
                   ram_fixed: Sequence[tuple[str, int, str]] = ENGINE_RAM, fade_doorways: Sequence[Any] | None = None,
                   music_bytes: int | None = None, linked: Sequence[str] = ()) -> LimitReport:
    """Every figure of the Limit_Report that the Build_Tool can compute now. Errors and warnings go to `report.errors`."""
    rep = LimitReport()
    errors = rep.errors
    plan = plan or Plan()
    order = declared_rooms(models, rooms)
    if flags is None and rooms:
        flags = assign_flags(dict(rooms), order, errors)
    physics = models.get("physics.yaml") or {}
    max_active = physics.get("max_active_enemies", DEFAULT_MAX_ACTIVE_ENEMIES)
    placements = max((sum(p.kind == "Enemy" for p in r.placements) for r in rooms.values()), default=0)
    line = getattr(physics, "key_lines", {}).get("max_active_enemies", 1)

    rep.rows += count_rows(models, rooms, errors)
    rep.rows += rom_rows(pack, plan, music_bytes)
    if pack is not None:    # task 13A.13 (R10.31): the CHR bytes of each animated Area's frames (only Areas with a tile_animation have a line)
        for area, size in zip(_records(models, "areas", "areas"), pack.area_anim_bytes):
            if size:
                rep.rows.append(Row("ROM", f"Tile_Animation CHR bytes, Area {area.get('name')}", size, None,
                                    f"{size // 2048 + 1} frames: {size // 2048} extra 2 KB CHR banks after the second background bank (R10.31)"))
    rep.rows += flag_rows(flags)

    rep.ram = ram_items(max_active, placements, ram_fixed, linked)
    rep.ram_total = check_ram(rep.ram, errors, "config/physics.yaml", line)
    rep.ram_reserve = ram_reserve(rep.ram_total)
    pool = next(i for i in rep.ram if i.name.startswith("Enemy_Pool"))
    rep.rows += [Row("RAM", "RAM total (bytes)", rep.ram_total, RAM_TOTAL, "the rows of the RAM table below"),
                 Row("RAM", "Per-Enemy entry size (bytes)", enemy_entry_size(), None,
                     f"{ENEMY_ENTRY_SHARED} shared plus {ENEMY_ARCHETYPE_STATE} Archetype_State (planning value; the largest Archetype_State "
                     "comes with task 10.2)"),
                 Row("RAM", "Enemy_Pool (bytes)", pool.bytes, None, f"Max_Active_Enemies {max_active}"),
                 Row("RAM", "Unallocated reserve (bytes)", rep.ram_reserve, RAM_TOTAL,
                     f"target at least {RAM_RESERVE_TARGET}" + ("; BELOW THE TARGET" if rep.ram_reserve < RAM_RESERVE_TARGET else ""))]

    song_rows, rep.songs = check_songs(models, measurements, errors)
    rep.rows += song_rows
    rep.rows += sprite_rows(sprites, sprite_pending)
    rep.rooms = check_scanlines(rooms, order, models, sprites, errors)
    check_cache_slots(rooms, order, models, sprites, errors)
    if fade_doorways is None:
        rep.rows.append(Row("Doorways", "Fade_Transition Doorways", None, pending="the Rooms did not pass the graph checks, design 2.2 stage 3, R11.20"))
    else:       # the Doorways and Doors that run as a Fade_Transition, in Room-index order, with the reason the Build_Tool gave (R11.20)
        listing = "; ".join(f"{m.room}.{m.doorway} to {m.to_room} ({m.reason})" for m in fade_doorways)
        rep.rows.append(Row("Doorways", "Fade_Transition Doorways", len(fade_doorways), note=listing or "none"))
    rep.tools = list(tools) if tools is not None else default_tools()
    return rep


def default_tools() -> list[tuple[str, str]]:
    from .tools import load_pins
    pins = load_pins()
    return [("cc65", pins["cc65"]["release"]), ("FamiStudio", pins["famistudio"]["version"])]


def percent(used: int, maximum: int) -> str:
    """Percent with one decimal, in integer arithmetic (no locale, no float rounding)."""
    tenths = (used * 1000 + maximum // 2) // maximum if maximum else 0
    return f"{tenths // 10}.{tenths % 10}%"


def _row_line(r: Row) -> str:
    head = f"  {r.name:<62}"
    if r.used is None:
        return f"{head}not yet available ({r.pending})"
    if r.maximum is None:
        text = f"{r.used:>8}"
    else:
        text = f"{r.used:>8} / {r.maximum:>8} {percent(r.used, r.maximum):>7}"
    return f"{head}{text}" + (f"  {r.note}" if r.note else "")


def format_report(rep: LimitReport) -> list[str]:
    """The Limit_Report as text lines (R6.9). Groups in the order of design 2.6."""
    out = ["Limit_Report"]
    groups = ["Counts", "ROM", "Sprites", "Flags", "RAM", "Music", "Doorways"]
    for g in groups:
        out.append(f"{g}:")
        out += [_row_line(r) for r in rep.rows if r.group == g]
        if g == "RAM":
            out.append("  RAM table (bytes, percent of 2048):")
            out += [f"    {i.name:<60}{i.bytes:>6} {percent(i.bytes, RAM_TOTAL):>7}  {i.source}" for i in rep.ram]
        if g == "ROM":
            out += [f"    {b}" for b in rep.banks]
        if g == "Music":
            out += [f"  track {n}: {s}" for n, s in rep.songs]
    out.append("Per Room (worst-case Sprite count per scanline, R6.11):")
    out += [f"  {n}: {s}" for n, s in rep.rooms] or ["  no Rooms"]
    out.append("Tool versions:")
    out += [f"  {n} {v}" for n, v in rep.tools]
    return out


def limit_report_for_project(project: Path, measurements_file: Path | None = None) -> tuple[LimitReport, list[str]]:
    """Load a Game_Project (the `load` stage of the build) and build its Limit_Report. Returns the report and its text lines. Raises
    ConfigErrors when the project does not load. The ROM rows wait for task 7.9, which runs the packer."""
    from .build import BuildContext, stage_load
    ctx = BuildContext(project=Path(project).resolve(), out_dir=Path("."))
    stage_load(ctx)
    errors = ErrorList()
    measured = load_measurements(measurements_file, errors) if measurements_file is not None else None
    sprites, sprite_errors, pending = None, ErrorList(), "the sprite sheets are not all present"
    from .sprites import build_sprites, read_sprite_defs, sheets_present
    if read_sprite_defs(ctx.models) and sheets_present(ctx.models, ctx.project):
        sprites = build_sprites(ctx.project, ctx.models, ctx.rooms, sprite_errors)
        pending = "fix the Config_Errors of the sprites"
    fades = None
    if ctx.rooms:
        from .rooms import build_rooms
        from .validate import config_stem
        from .schema import load_schemas
        graph_errors = ErrorList()
        data = build_rooms(ctx.models, {n: config_stem(n, load_schemas()) for n in ctx.models}, ctx.rooms, graph_errors)
        fades = data.fade_doorways() if data is not None else None
    rep = compute_report(ctx.models, ctx.rooms, measurements=measured, sprites=sprites, sprite_pending=pending, fade_doorways=fades)
    errors.items += sprite_errors.items
    rep.errors.items = errors.items + rep.errors.items
    return rep, format_report(rep)

def prg_bank_of(segment: str) -> int | None:
    """The switched PRG bank that a segment name belongs to: BANK0 to BANK9 and GD10 to GD13 (rom.py link_config)."""
    import re
    m = re.fullmatch(r"(?:BANK|GD)(\d+)", segment)
    return int(m.group(1)) if m else None
FIXED_C_SEGMENTS = ("ONCE", "CODE", "RODATA", "TESTCODE", "TESTRODATA", "DATA", "GDFIX", "FIXTBL")     # the $C000 half
FIXED_E_SEGMENTS = ("STARTUP", "LOWCODE", "AUDIO", "VECTORS")                                         # the $E000 half
def with_link_map(rep: LimitReport, map_text: str, prg_banks: int, rom_bytes: int) -> None:
    """Task 15 part B4 (R50.5): after the link, add what the linker measured. Rows next to the planning reserve: the free zero page and the free
    RAM (ZEROPAGE, TESTZP, DATA, BSS and TESTBSS of the map); the line "ROM size and banks" with the size of the file and each bank's used and free bytes."""
    from .memmap import parse_segments
    seg = parse_segments(map_text)
    def size(*names: str) -> int:
        return sum(seg[n].size for n in names if n in seg)
    zp_free = ZP_REGION_BYTES - size("ZEROPAGE", "TESTZP")
    ram_free = RAM_REGION_BYTES - size("DATA", "BSS", "TESTBSS")
    new = [Row("RAM", "Linker free zero page (bytes)", zp_free, ZP_REGION_BYTES, "from the link map: ZEROPAGE plus TESTZP"),
           Row("RAM", "Linker free RAM $0300-$077F (bytes)", ram_free, RAM_REGION_BYTES, "from the link map: DATA, BSS and TESTBSS"),
           Row("RAM", "Linker free zero page plus RAM (bytes)", zp_free + ram_free, ZP_REGION_BYTES + RAM_REGION_BYTES,
               f"the planning figure 'Unallocated reserve' above is {rep.ram_reserve}; the linker's figure is what the ROM has left")]
    at = max((i for i, r in enumerate(rep.rows) if r.group == "RAM"), default=len(rep.rows) - 1)
    rep.rows[at + 1:at + 1] = new
    used: dict[int, int] = {}
    for name, s in seg.items():
        b = prg_bank_of(name)
        if b is not None:
            used[b] = used.get(b, 0) + s.size
    lines = []
    for b in range(max(prg_banks - 2, 0)):
        lines.append(f"PRG bank {b}: {used.get(b, 0)} used, {BANK_SIZE - used.get(b, 0)} free")
    c, e = size(*FIXED_C_SEGMENTS), size(*FIXED_E_SEGMENTS)
    lines.append(f"PRG bank {prg_banks - 2} (fixed, $C000): {c} used, {BANK_SIZE - c} free")
    lines.append(f"PRG bank {prg_banks - 1} (fixed, $E000): {e} used, {BANK_SIZE - e} free")
    rep.rows = [r for r in rep.rows if r.name != "ROM size and banks"]
    at = max((i for i, r in enumerate(rep.rows) if r.group == "ROM"), default=-1)
    rep.rows.insert(at + 1, Row("ROM", "ROM size and banks (file bytes, with the 16-byte header)", rom_bytes, 32 * BANK_SIZE + 128 * 1024 + 16,
                                f"{prg_banks} PRG banks of {BANK_SIZE} bytes; used and free of each bank below"))
    rep.banks = lines
def with_music_size(rep: LimitReport, music_bytes: int) -> None:
    """Replace the `Music data size` row of a report by the real size (the audio is converted after the pipeline stage)."""
    rep.rows = [music_rows(music_bytes)[1] if r.name == "Music data size" else r for r in rep.rows]

"""The ROM stages of the build command (task 7.9, part A; R2.3 to R2.6, R5.3, R9.1; design 2.2, 2.3, 2.4).

`pipeline` packs the tables (the bank packer of task 7.4) and writes everything the later stages read: the generated C, the table
files, `game_data.s` (the tables as assembler segments, one per PRG bank) and `link.cfg` (the ld65 configuration, made for the size of
this ROM). `compile` runs cc65 and ca65 on the Engine sources of the view-only build, the generated C and `game_data.s`. `link` runs ld65.
`rom` checks the linked image against the packer's placements and only then writes the one `.nes` file.

ROM layout (the view-only build, `-D VIEWER`): the first eight PRG banks (0 to 7) keep the places they have in the spike ROM (the code
windows, the music bank 5 and the signature banks); the switchable data banks 8 and up hold the Room blobs and other tables at `$A000`;
the last two banks are the fixed ones. The `$C000` bank holds the Engine's code and constants first (`fixed_code_bytes`, the size that
the packer was told) and the fixed tables after it, at the addresses the packer chose. The `$E000` bank holds the startup code, the NMI,
the Sound_Engine and the vectors, as in the spike ROM. CHR-ROM starts with the Engine's 8 KB (engine/src/chr.s) and the packer's CHR
tables follow it (`Plan.chr_base`). The Engine directory is only read (R1.5)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from . import spike
from .banks import BANK_SIZE, DATA_BASE, FIXED_BASE, SPIKE_FIXED_CODE_BYTES, PackResult, Placed, Plan, Table, symbol_name
from .spike import BuildError, FAMISTUDIO_DIR, LINK_LAST, LINK_ORDER_ASM, ASM_SOURCES, _run, cc65_home
from .tools import check_tools, format_report

VIEWER_PRG_BANKS = (16, 32)                 # the sizes the pipeline tries, in order (a power of two, R9.5)
VIEWER_RESERVED_BANKS = tuple(range(8))     # banks 0 to 7: the spike windows, the music bank and the signature banks
GAME_CODE_BANKS = (8, 9)                    # task 14.1: the game ROM (`--game`) has two more $8000 code banks: 8 (game.c, the HUD code of hud_a.s) and 9 (the OAM builder); its tables start at bank 10
GAME_RESERVED_BANKS = tuple(range(10))
PLATFORM_CODE_BANK = 11                     # R65 (moving platforms): a third $8000 code bank of the game ROM, only in a project with a Platform Enemy: platform_a.s and freeze_a.s (code bank 7 was full)
def game_code_banks(platform: bool = False, hud_fill: bool = False) -> tuple[int, ...]:
    """Task 31.2: code bank 11 is loaded for a Platform Enemy (R65) or a project with a partial-fill bar (-D HUD_FILL: hud_fill_a.s, task 31.4)."""
    return (*GAME_CODE_BANKS, PLATFORM_CODE_BANK) if platform or hud_fill else GAME_CODE_BANKS
VIEWER_FIXED_CODE_BYTES = SPIKE_FIXED_CODE_BYTES   # the part of the $C000 bank that the linker keeps for code and constants (DR5; ld65 fails if the Engine needs more)
VIEWER_CHR_BASE = 0x2000                    # the Engine's own CHR (engine/src/chr.s), before the packer's tables
VIEWER_C_SOURCES = ["banksig", "phys_cfg", "ppu_queue", "oam", "rload", "lookup_probe", "viewer"]     # banksig first: signatures start each window
VIEWER_ASM_ONLY = ["viewer_mt", "collide"]   # assembler sources that only the view-only ROM has (the Metatile_Table arrays for stream.s; the Metatile lookup, task 8.1)
VIEWER_ASM_LATE = ["physics", "physics_probe"]   # code bank 0 (the Physics_Step, task 8.2, and its test probe): linked after banksig, so that the signature byte stays first in the window
# The playable stand-in demo (task 8.7, `-D PLAYTEST` on top of `-D VIEWER`): the same sources, but `playtest.c` replaces `viewer.c` and the two probes are left out
# (they exist for the harness tests only), so the build has no probe buffer and no probe entry. chr.s adds the stand-in Tile for PLAYTEST.
PLAYTEST_C_SOURCES = ["banksig", "phys_cfg", "ppu_queue", "oam", "rload", "playtest"]
PLAYTEST_ASM_LATE = ["physics"]
# The task 9 test ROM (`-D WORLD` on top of `-D VIEWER`, task 9.1): the view-only ROM plus the Camera and the Doorway and Door triggers (world.s, code bank 0 with the Physics_Step, DR5) and
# their test probe (world_probe.c, viewer_probe 3). The view-only and PLAYTEST ROMs do not link either, so their bytes do not change. The tour of task 9.6 reuses world.s.
WORLD_C_SOURCES = ["banksig", "phys_cfg", "ppu_queue", "oam", "rload", "transition", "fade", "rules", "lookup_probe", "world_probe", "viewer"]
WORLD_ASM_LATE = ["physics", "physics_probe", "world"]
# The tour (task 9.6, `-D TOUR`, `nesbuild build games/tour --tour`): the task 9 code of the WORLD build with the main loop of tour.c instead of the probe. playtest.c is compiled again
# with -D TOUR (its loop becomes `tour_run`, built into code bank 4, DR5) and tour.c is the entry point in the fixed bank. area_names.c (generated) supplies area_name for fade.c.
TOUR_C_SOURCES = ["banksig", "phys_cfg", "ppu_queue", "oam", "rload", "transition", "fade", "rules", "playtest", "tour"]
TOUR_ASM_LATE = ["physics", "world"]
TOUR_GENERATED_LINKED = ["area_names"]
# The combat test ROM (task 10.1 part B, `-D COMBAT` on top of `-D VIEWER`, `nesbuild build games/combat_probe --combat-probe`): the view-only ROM plus the weapon runtime (weapon.s, code
# bank 0 with the Physics_Step, DR5) and its probe (combat_probe.c, viewer_probe 4), and the weapon and Temporary_Weapon tables in the fixed bank. No other build links weapon.s or the tables.
COMBAT_C_SOURCES = [*VIEWER_C_SOURCES, "combat_probe", "enemy"]   # enemy.c: the Enemy_Pool in code bank 4 (task 10.2 part B)
# Part C: proj.s (the Player projectiles), and the physics probe is left out of this build: its 271 bytes of test RAM (and the 100 bytes of the projectile pool) do not fit the RAM
# window next to the other probes. No combat test uses it; the harness reads and writes the ph_* variables directly.
COMBAT_ASM_LATE = ["physics", "weapon", "proj", "combat", "enemy_a", "eproj", "spawn", "grapple"]   # enemy_a.s: the contact overlap test in code bank 4 (task 10.2 part F1); eproj.s: the Enemy projectiles, bank 4 (task 10.3 part E)
# The combined test ROM (task 10.5 part C2a, `-D WORLD -D COMBAT`, `nesbuild build <project> --combat-world`): the WORLD code and the combat code in one ROM. combat_probe.c is not linked (it does not fit the
# fixed bank); the probe operations of the tests are in world_probe.c under COMBAT. physics_probe stays out as in COMBAT. spawn.s does not fit code bank 2 next to the task 9 code (over by 56 bytes), so it
# is built into code bank 6 ($8000 window, unused by every other ROM) with -D SPAWN_BANK6 (spawn.s segment, the wrapped-call bank of spawn_frame in enemy.h).
WORLD_COMBAT_C_SOURCES = [*WORLD_C_SOURCES, "enemy"]
WORLD_COMBAT_ASM_LATE = ["physics", "weapon", "proj", "combat", "enemy_a", "eproj", "spawn", "grapple", "world"]   # grapple.s: the grapple, bank 4 (task 10.6 part C2)
ARENA_ASM_LATE = [*WORLD_COMBAT_ASM_LATE, "arena_draw_a", "pickup_a", "explode_a", "hud_a", "oam_build"]   # hud_a.s: the Weapon_Meter and its flash (-D ARENA subset, banks 6 and fixed; task 13.1 part H); arena_draw_a.s, pickup_a.s: enemy_draw and pickup_frame in assembler, code bank 6, the arena only (task 10.7 part D3); explode_a.s: explode_frame, code bank 2
# The Boss test ROM (task 11.1 part B, `-D BOSS` on top of the combat ROM, `nesbuild build games/boss_probe --boss-probe`): the combat probe ROM plus boss.c (code bank 4) and the Boss probe operations 40 and up of
# combat_probe.c. No other build links boss.c, so every other ROM keeps its bytes (compile_all adds boss.c to the combat sources).
GENERATED_C = ["archetype_dispatch", "hook_table", "area_names"]   # compiled to prove they build; the viewer has no Enemies or hooks to link (area_names is linked by the tour only)
HOOK_BANK = 0                           # task 13.6 decision 4: the code bank (a $8000 window) of the hook code of a --hooks ROM: the one with the most room in the --hud --boss-probe base (bank 0, about 4,900 bytes free); a link overflow is the error
CHR_UNIT = 0x2000


@dataclass(frozen=True)
class RomPlan:
    plan: Plan
    chr_units: int                          # CHR-ROM size in 8 KB units (the iNES header)

    @property
    def prg_units(self) -> int:             # PRG-ROM size in 16 KB units
        return self.plan.prg_banks // 2


PLAYTEST_FIXED_CODE_BYTES = VIEWER_FIXED_CODE_BYTES + 3072   # the playable demo's own code (playtest.c, TESTCODE) is larger than the 48 bytes the view-only build has left


WORLD_FIXED_CODE_BYTES = VIEWER_FIXED_CODE_BYTES + 1280      # the test code of the task 9 ROM (rload.c additions, world_probe.c; TESTCODE) is more than the 48 bytes that remain (+256 in task 9.4 for the rules probe)


TOUR_FIXED_CODE_BYTES = WORLD_FIXED_CODE_BYTES               # the tour's own code is in bank 4; only its entry point and the stand-ins (tour.c) and playtest.c's data are in the fixed bank
COMBAT_FIXED_CODE_BYTES = VIEWER_FIXED_CODE_BYTES + 1760     # the test code of the combat ROM (combat_probe.c, TESTCODE) and the lookup probe (+256 in task 10.4 part B: the Enemy_Random probe ops and banked-call stubs; -16 in part C2: the fixed tables of the probe project outgrew the bank, the code had 32 bytes of slack; -16 in task 10.8a item 15: the Spawn_Grace table of the probe project)
WORLD_COMBAT_FIXED_CODE_BYTES = VIEWER_FIXED_CODE_BYTES + 1600   # the VIEWER code plus the world probe code and the combat probe ops of part C2c (about 5,070 of code with the 2,824 of tables fit the 8,192 bytes); +64 in task 10.6 part E (probe operation 21)
ARENA_FIXED_CODE_BYTES = WORLD_FIXED_CODE_BYTES + 192 + 455 + 48     # task 13A.13 part B: +48 for anim_tick (rload.c, 46 bytes; its call is in tour_run, bank 6) and the anim_timer reload in set_area_banks (6 bytes); the arena had 4 bytes spare; task 13A.3 part C: +455 for the grapple rope code (oam_build.s rope_setup, rope_axis, gen_rope; bank 6 is full), from the fixed tables' room; task 13.3 part F1b: +192 for pt_touching_hazard (arena_draw_a.s, TESTCODE; bank 6 is full), taken from the fixed tables' room; task 10.7 part B1: the tour entry point and stand-ins (tour.c), the combat code is in banks 0, 2, 4 and 6; 128 measured (120 too few); re-set after a link measures it
HUD_FIXED_CODE_BYTES = TOUR_FIXED_CODE_BYTES + 1152 + 576      # task 13.1 part E (+ 640: the flash and the item icons in hud_a.s) after part D: the --hud ROM only; weapon.s, the Weapon_Meter and the seconds table (hud_a.s, TESTCODE) took 5,932 bytes of the code area, 84 left (the tour size had room for 76 of the C2 code)
BOSS_FIXED_CODE_BYTES = COMBAT_FIXED_CODE_BYTES + 317           # task 13.8 part C: +1 (set_area_banks in rload.c, the --boss-probe ROM was over by 1 byte; the other ROMs fit their reserve); task 11.1 part B: the Boss probe operations (combat_probe.c under -D BOSS); +48 in part D: the boss_room_load banked-call stub in room_load; +42 in the per-Boss title card bits (banked-call stubs of boss_card_seen and boss_card_mark and probe operations 46 and 47); 128 measured (120 too few); re-set after a link measures it


BOSS_ITEMS_FIXED_EXTRA = 40               # task 11.3 part C: a --boss-probe ROM with -D ITEMS (items.yaml): the Items probe operations 51 to 53 and their banked-call stubs (combat_probe.c); re-set after a link measures it; part F: 40 (the item_room_load call and banked-call stub in room_load); part E: 21 (item_probe_op in item.c runs the six Items operations behind one stub, which freed the fixed bank for the drop table and the @kill call)
BOSS_GATES_FIXED_EXTRA = 8                 # task 11.4 part B: a --boss-probe ROM with -D GATES (an Ability_Gate in a Room): the dynamic-bit test and jump in props_at (8 bytes; col_ov_props is in the $E000 bank, LOWCODE); 7 measured (4 too few); 128 measured (120 too few); re-set after a link measures it
BOSS_WORLD_FIXED_EXTRA = 64                # task 11.1 part F: `--combat-world --boss-probe` (games/boss_world) is the combined ROM plus boss.c (bank 4) and the banked-call stubs of boss.h; 128 measured (120 too few); re-set after a link measures it
BOSS_WORLD_ITEMS_FIXED_EXTRA = 16         # task 11.3 part F: `--combat-world --boss-probe` with -D ITEMS (games/boss_world): the item_room_load banked-call stubs (room_load, the scroll arrival, the fade); 12 measured; 128 measured (120 too few); re-set after a link measures it
BOSS_WORLD_GATES_FIXED_EXTRA = 560        # task 11.4 part D: `--combat-world --boss-probe` with -D GATES (games/gate_world): _gate_redraw and its helpers (stream.s, CODE: the $E000 bank is full), the gate_room_open stubs (rload.c) and the probe's gate operations (world_probe.c); 128 measured (120 too few); re-set after a link measures it
STUN_FIXED_EXTRA = 192                       # task 29.2 spell 4 (R64): the --game ROM with -D STUN: stun_side, stun_try and stun_boss of combat.s are in the CODE segment (code bank 0 is 98 percent full), and ex_r2 (12 bytes, the strike ring, RODATA); 160 measured before ex_r2 (4 too few after it); set after a link measures it; only a ROM with a stun Weapon moves its fixed tables
LADDER_FIXED_EXTRA = 104                     # 2026-12: the --game ROM with -D LADDER: ph_ladder and ph_ladder_top of physics.s are in the CODE segment (code bank 0 is 98 percent full and the $E000 bank of the dust_and_iron game ROM overflowed by 64 bytes with them); 102 measured; only a ROM with a ladder Metatile moves its fixed tables
GAME_FIXED_DELTA = -960                        # task 14.1: the game ROM's fixed code against the --flow ROM's (game.c replaces world_probe.c, viewer.c and lookup_probe.c; set after a link measures it)
SPLASH_FIXED_EXTRA = 228                      # task 29.3 (the studies): the --game ROM with both -D STUDIES and -D SPLASH: sp_hit (splash_a.s) is in the CODE segment instead of code bank 7, which the Desk's code (popup.c, save.c, message_text.c: +490 bytes) filled past 98 percent; 228 = splash_a.o size, re-set after a link measures it; every other ROM keeps sp_hit in bank 7
GAME_SOUNDS_FIXED_EXTRA = 82                     # task 29.2 sounds (R46.13): the --game ROM with -D GAME_SOUNDS: game_sound.s (gs_wfire, gs_det, gs_dmg and the others, in the CODE segment because the $E000 bank of dust_and_iron has no room); 82 measured (game_sound.o CODE), re-set after a link measures it
FLOW_FIXED_EXTRA = 92                      # task 12.4 part A: a --flow ROM: the banked-call stubs of flow.h (flow_*, called from the probe and fade.c) and the probe operations 30 to 32; re-set after a link measures it
BOSS_SPRITES_FIXED_DELTA = -48            # task 13.3 part E2: the boss sprite ROM (`--boss-sprites`, the --hud --boss-probe code base plus the builder): the reserved code area is 48 bytes smaller than the --hud --boss-probe ROM's, which had that much slack; the extra fixed tables (boss_sprite_table, sprite_budget_table) and the builder's fixed code (oam_flicker_reset) take it; re-set after a link measures it
MESSAGE_FIXED_DELTA = -64                  # task 13.5 part D: the message ROM (`--message`): _gate_redraw and its helpers (stream.s) are in code bank 0 under -D MESSAGES, which frees 509 bytes of the code area; the fixed tables (the Torch weapon, the Ability tables) take 64 of them; re-set after a link measures it
HOOKS_FIXED_DELTA = 0                      # task 13.6: the --hooks ROM (`--hooks`, the --hud --boss-probe code base): the fixed bank has no extra code (the call stubs are in the banks of the call sites); re-set after a link measures it
CHECKPOINTS_NO_FLOW_EXTRA = 3        # task 13.8 part C: set_area_banks in rload.c: a checkpoint ROM that is not a --flow ROM (checkpoint_world --combat-world --boss-probe) was over by 3 bytes; the --flow ROM's fixed tables have no room for them (and its code fits)
CHECKPOINTS_FIXED_EXTRA = 12         # task 12.2: a world ROM with -D CHECKPOINTS (a Checkpoint in a Room): the banked-call stub of checkpoint_load (fade.c, code bank 2) in open_room (rload.c); 12 measured with --boss-probe (8 too few); re-set after a link measures it
def viewer_plan(prg_banks: int, playtest: bool = False, world: bool = False, tour: bool = False, combat: bool = False, combat_world: bool = False, arena: bool = False, hud: bool = False, boss: bool = False, items: bool = False, gates: bool = False, checkpoints: bool = False, flow: bool = False, boss_sprites: bool = False, message: bool = False, hooks: bool = False, game: bool = False, stun: bool = False, ladder: bool = False, game_sounds: bool = False, splash_fixed: bool = False, platform: bool = False, hud_fill: bool = False) -> Plan:
    fixed = WORLD_COMBAT_FIXED_CODE_BYTES + BOSS_WORLD_FIXED_EXTRA if boss and combat_world else BOSS_FIXED_CODE_BYTES if boss and not hud else HUD_FIXED_CODE_BYTES if hud else ARENA_FIXED_CODE_BYTES if arena else WORLD_COMBAT_FIXED_CODE_BYTES if combat_world else COMBAT_FIXED_CODE_BYTES if combat else TOUR_FIXED_CODE_BYTES if tour else PLAYTEST_FIXED_CODE_BYTES if playtest else WORLD_FIXED_CODE_BYTES if world else VIEWER_FIXED_CODE_BYTES
    if boss and items and not combat_world and not hud:
        fixed += BOSS_ITEMS_FIXED_EXTRA
    if boss and items and combat_world:
        fixed += BOSS_WORLD_ITEMS_FIXED_EXTRA
    if boss and items and gates:
        fixed += BOSS_GATES_FIXED_EXTRA
    if boss and items and gates and combat_world:
        fixed += BOSS_WORLD_GATES_FIXED_EXTRA
    if checkpoints:
        fixed += CHECKPOINTS_FIXED_EXTRA + (0 if flow else CHECKPOINTS_NO_FLOW_EXTRA)
    if flow:
        fixed += FLOW_FIXED_EXTRA
    if boss_sprites:
        fixed += BOSS_SPRITES_FIXED_DELTA
    if message:
        fixed += MESSAGE_FIXED_DELTA
    if hooks:
        fixed += HOOKS_FIXED_DELTA
    if game:
        fixed += GAME_FIXED_DELTA
    if stun:
        fixed += STUN_FIXED_EXTRA
    if ladder:
        fixed += LADDER_FIXED_EXTRA
    if game_sounds:
        fixed += GAME_SOUNDS_FIXED_EXTRA
    if splash_fixed:
        fixed += SPLASH_FIXED_EXTRA
    reserved = (*GAME_RESERVED_BANKS, PLATFORM_CODE_BANK) if game and (platform or hud_fill) else GAME_RESERVED_BANKS if game else VIEWER_RESERVED_BANKS     # R65: bank 11 holds code, no tables
    return Plan(prg_banks=prg_banks, reserved_banks=reserved, fixed_code_bytes=fixed, chr_base=VIEWER_CHR_BASE)


def rom_plan(plan: Plan, result: PackResult) -> RomPlan:
    chr_bytes = max(result.chr_used, plan.chr_base)
    return RomPlan(plan, -(-chr_bytes // CHR_UNIT))


# ------------------------------------------------------------------------------------------------ game_data.s and link.cfg

def _bin_name(table: str) -> str:
    return symbol_name(table) + ".bin"


def table_bytes(tables: Sequence[Table], result: PackResult) -> dict[str, bytes]:
    """The bytes of every placed table. `room_dir` is made by the packer, so its real bytes are `result.room_dir`."""
    data = {t.name: t.data for t in tables}
    if result.room_dir:
        data["room_dir"] = result.room_dir
    if result.area_chr_table:
        data["area_chr_table"] = result.area_chr_table      # task 13.8: made by the packer from the CHR placement
    return data


HUD_CHR_BYTES = 128 * 16                    # the HUD bank: 128 Tiles of 16 bytes (R45.12, DR2)


FLOW_CURSOR_TILE = 30
FLOW_CURSOR_GLYPH = bytes((0x40, 0x20, 0x10, 0x08, 0x10, 0x20, 0x40, 0x00))     # ">" in the shape of the font: bit plane 0 (bit plane 1 is the font's background, all ones)
def with_flow_cursor(hud_chr: bytes) -> bytes:
    """The HUD font of the `--flow` ROM with the cursor glyph ">" at Tile 30 (ASCII 62 minus 32), the Tile that flow_rows uses for the selection cursor (task 12.4 parts A and B). Only a flow build gets the glyph, so
    every other ROM keeps its bytes. A Tile 30 that the game's own PNG draws (plane 0 not blank) is kept as it is."""
    at = FLOW_CURSOR_TILE * 16
    if any(hud_chr[at:at + 8]):
        return hud_chr
    return hud_chr[:at] + FLOW_CURSOR_GLYPH + b"\xff" * 8 + hud_chr[at + 16:]
def hud_chr_bytes(project: Path, models: dict, errors) -> bytes:
    """The 2,048 bytes of the HUD bank (CHR bank R0), converted from the PNG that `config/hud.yaml` names; a game without a HUD file gets
    blank Tiles (also when the PNG file does not exist). The Engine's chr.s includes them as data/hud_chr.bin, so the font in the ROM is the game's own (task 7.9, part C)."""
    from .chrconv import png_to_chr
    hud = models.get("hud.yaml")
    if hud is None or not (project / hud["graphics"]).is_file():
        return bytes(HUD_CHR_BYTES)         # no HUD file, or its PNG is not there (the HUD task checks the file, task 13): blank Tiles
    data = png_to_chr(project / hud["graphics"], project, errors, max_tiles=HUD_CHR_BYTES // 16)
    return (data or b"").ljust(HUD_CHR_BYTES, b"\0")


def write_table_files(directory: Path, tables: Sequence[Table], result: PackResult) -> None:
    """One `.bin` file per table, named by its symbol, for the `.incbin` lines of game_data.s."""
    directory.mkdir(parents=True, exist_ok=True)
    for name, data in sorted(table_bytes(tables, result).items()):
        (directory / _bin_name(name)).write_bytes(data)


def _segment(placed: Placed, plan: Plan) -> str:
    return "GDFIX" if placed.bank == plan.fixed_bank else f"GD{placed.bank}"


def game_data_source(result: PackResult, plan: Plan) -> str:
    """game_data.s: every PRG table in the segment of its bank, in address order, with its label (`_name`, the name that C uses) and
    its bank number (`_name_bank`). A table that is not where the packer put it would be a bug here, so the cursor of each segment is
    checked against the packer's address. CHR tables go to GAMECHR, padded to their offsets."""
    out = ["; game_data.s: generated by the Build_Tool (task 7.9). Do not edit. One segment per PRG bank; the addresses are the packer's."]
    out += [".export _room_count: absolute", f"_room_count = {len(result.room_dir) // 3}   ; Rooms in room_dir (3 bytes each); C reads it as the address of this symbol"]
    prg = [p for p in result.placed if p.space == "PRG"]
    for seg in sorted({_segment(p, plan) for p in prg}, key=lambda s: (s == "GDFIX", len(s), s)):
        group = sorted((p for p in prg if _segment(p, plan) == seg), key=lambda p: p.address)
        base = FIXED_BASE + plan.fixed_code_bytes if seg == "GDFIX" else DATA_BASE
        cursor = base
        out += ["", f'.segment "{seg}"']
        for p in group:
            if p.address != cursor:
                raise BuildError("pipeline", f"table {p.name} is at ${p.address:04X} in the packer but would start at ${cursor:04X} in {seg}")
            label = "_" + symbol_name(p.name)
            out += [f".export {label}", f".export {label}_bank", f"{label}_bank = {p.bank}", f"{label}:",
                    f'    .incbin "{_bin_name(p.name)}"']
            cursor += p.size
    chr_tables = sorted((p for p in result.placed if p.space == "CHR"), key=lambda p: p.address)
    if chr_tables:
        out += ["", '.segment "GAMECHR"']
        cursor = plan.chr_base
        for p in chr_tables:
            if p.name == "shared_sprite_chr":       # task 13.3 part F1: crt0.s maps this 1 KB CHR bank as R2 in the arena (the Shared_Sprite_Bank); an absolute symbol, no byte of any ROM changes
                out += [".export _shared_sprite_chr_bank", f"_shared_sprite_chr_bank = {p.bank}"]
            if p.address > cursor:
                out.append(f"    .res {p.address - cursor}, $00")
            out.append(f'    .incbin "{_bin_name(p.name)}"')
            cursor = p.address + p.size
    return "\n".join(out) + "\n"


def link_config(rp: RomPlan, result: PackResult, code_bank6: bool = False, code_bank7: bool = False, extra_code_banks: Sequence[int] = ()) -> str:
    """The ld65 configuration for this ROM. The zero page, RAM, OAM, segment and feature parts are those of engine/cfg/mmc3_spike.cfg
    (a test compares them); the PRG memory areas are made for `prg_banks` banks and the CHR area for `chr_units` 8 KB units."""
    plan = rp.plan
    data_banks = sorted({p.bank for p in result.placed if p.space == "PRG" and p.bank != plan.fixed_bank})
    fixed_free = BANK_SIZE - plan.fixed_code_bytes
    lines = ["# ld65 configuration for a view-only ROM, written by the Build_Tool (task 7.9). Do not edit.",
             f"# {plan.prg_banks} PRG banks of 8 KB, {rp.chr_units} CHR units of 8 KB. Banks 0 to 5 as in the spike ROM, banks 8 and up hold tables.",
             "SYMBOLS {", "    __STACKSIZE__: type = weak, value = $0080;   # cc65 software stack, 128 bytes", "}", "MEMORY {",
             "    ZP:     file = \"\",  start = $0002, size = $00FE, type = rw, define = yes;",
             "    OAM:    file = \"\",  start = $0200, size = $0100, type = rw;",
             "    RAM:    file = \"\",  start = $0300, size = $0480, type = rw, define = yes;   # $0300-$077F, stack at $0780-$07FF",
             "    SAVERAM: file = \"\", start = $6000, size = $2000, type = rw;   # the 8 KB PRG-RAM (battery): only the Save_Slot lives here (R52.1)",
             ("    PAGE1:  file = \"\",  start = $0100, size = $0089, type = rw, define = yes;   # task 14.1, the game ROM: the low part of the stack page, the PPU ring, srow_edge and srow_erow (the hardware stack keeps $0189-$01FF, 119 bytes)" if extra_code_banks
              else "    PAGE1:  file = \"\",  start = $0100, size = $0009, type = rw, define = yes;   # 2026-12 (task 30.7): srow_edge and srow_erow of stream.s at the bottom of the stack page (the hardware stack keeps $0109-$01FF)"),
             "    HEADER: file = %O,  start = $0000, size = $0010, fill = yes;"]
    for b in range(plan.fixed_bank):
        start = "$8000" if (b < 6 and b % 2 == 0) or (code_bank6 and b == 6) or (code_bank7 and b == 7) or b in extra_code_banks else "$A000"     # task 13A.4 part B: bank 7 is a code bank of the --flow ROM (save.c)
        lines.append(f"    PRG{b}:{' ' * (3 - len(str(b)))}file = %O,  start = {start}, size = $2000, fill = yes, fillval = $FF;")
    lines += [f"    PRGC:   file = %O,  start = $C000, size = ${plan.fixed_code_bytes:04X}, fill = yes, fillval = $FF;   # the Engine's code in the fixed bank",
              f"    PRGT:   file = %O,  start = ${FIXED_BASE + plan.fixed_code_bytes:04X}, size = ${fixed_free:04X}, fill = yes, fillval = $FF;   # the fixed tables",
              "    PRGE:   file = %O,  start = $E000, size = $1FFA, fill = yes, fillval = $FF;",
              "    PRGV:   file = %O,  start = $FFFA, size = $0006, fill = yes;",
              f"    CHR:    file = %O,  start = $0000, size = ${rp.chr_units * CHR_UNIT:05X}, fill = yes, fillval = $00;", "}", "SEGMENTS {",
              "    ZEROPAGE: load = ZP,             type = zp;",
              "    TESTZP:   load = ZP,             type = zp,  optional = yes;",
              "    OAM:      load = OAM,            type = bss, align = $100;",
              "    SAVE:     load = SAVERAM,        type = bss, optional = yes;   # the Save_Slot, and nothing else (R52.1)",
              *(["    PAGE1:    load = PAGE1,          type = bss, optional = yes;   # the PPU ring (frame.s)"] if extra_code_banks else []),
              "    EDGE:     load = PAGE1,          type = bss, optional = yes;   # 2026-12 (task 30.7): srow_edge (stream.s), after the PPU ring of a game ROM",
              "    HEADER:   load = HEADER,         type = ro;"]
    lines += [f"    BANK{b}:    load = PRG{b},           type = ro,  optional = yes;" for b in range(8 if code_bank7 else 7 if code_bank6 else 6) if b < plan.fixed_bank]
    lines += [f"    BANK{b}:    load = PRG{b},           type = ro,  optional = yes;   # task 14.1: a code bank of the game ROM" for b in extra_code_banks]
    lines += [f"    GD{b}:{' ' * (7 - len(str(b)))}load = PRG{b},{' ' * (10 - len(str(b)))}type = ro,  optional = yes;" for b in data_banks]
    lines += ["    ONCE:     load = PRGC,           type = ro,  optional = yes;",
              "    CODE:     load = PRGC,           type = ro,  define = yes;",
              "    RODATA:   load = PRGC,           type = ro,  define = yes;",
              "    TESTCODE:   load = PRGC,         type = ro,  optional = yes;",
              "    TESTRODATA: load = PRGC,         type = ro,  optional = yes;",
              "    DATA:     load = PRGC, run = RAM, type = rw, define = yes;",
              "    GDFIX:    load = PRGT,           type = ro,  optional = yes;",
              "    FIXTBL:   load = PRGT,           type = ro,  optional = yes;   # the constant lookup tables of the combat code (task 10.2 part G), after the game tables",
              "    STARTUP:  load = PRGE,           type = ro,  define = yes;",
              "    LOWCODE:  load = PRGE,           type = ro,  optional = yes;",
              "    AUDIO:    load = PRGE,           type = ro,  optional = yes;",
              "    VECTORS:  load = PRGV,           type = ro;",
              "    CHARS:    load = CHR,            type = ro,  optional = yes;",
              "    GAMECHR:  load = CHR,            type = ro,  optional = yes;",
              "    BSS:      load = RAM,            type = bss, define = yes;",
              "    TESTBSS:  load = RAM,            type = bss, optional = yes;", "}", "FEATURES {",
              "    CONDES: type = constructor, label = __CONSTRUCTOR_TABLE__, count = __CONSTRUCTOR_COUNT__, segment = ONCE;",
              "    CONDES: type = destructor,  label = __DESTRUCTOR_TABLE__,  count = __DESTRUCTOR_COUNT__,  segment = RODATA;",
              "    CONDES: type = interruptor, label = __INTERRUPTOR_TABLE__, count = __INTERRUPTOR_COUNT__, segment = RODATA, import = __CALLIRQ__;",
              "}", ""]
    return "\n".join(lines)


# ------------------------------------------------------------------------------------------------ compile and link

def compile_all(out_dir: Path, rp: RomPlan, generated_dir: Path, data_dir: Path, playtest_room: int | None = None, world: bool = False, tour: bool = False, audio_dir: Path | None = None, combat: bool = False, combat_world: bool = False, arena: bool = False, hud: bool = False, boss: bool = False, items: bool = False, gates: bool = False, checkpoints: bool = False, flow: bool = False, sprites: bool = False, boss_sprites: bool = False, sound: bool = False, flow_sound: bool = False, message: bool = False, hook_bank: int | None = None, hook_sources: Sequence[Path] = (), slide: bool = False, levitate: bool = False, mana: bool = False, env: bool = False, drift: bool = False, behind: bool = False, hud_bg: bool = False, hud_spells: bool = False, game: bool = False, popup: bool = False, popup_probe: bool = False, saves: bool = True, studies: bool = False, fireball: bool = False, freeze: bool = False, platform: bool = False, splash: bool = False, weak: bool = False, stun: bool = False, ladder: bool = False, game_sounds: bool = False, room_palettes: bool = False, cast_pose: bool = False, nomelee: bool = False, hud_fill: bool = False, levitate_bar: bool = False, patrol_turn: bool = False) -> list[Path]:
    """Compile and assemble the Engine sources of the view-only build, the generated C and game_data.s. Returns the object files to
    link, in link order. A compiler warning is an error (the same options as the spike build). With `playtest_room` (the Room index that the playable
    demo loads) the build is the PLAYTEST ROM of task 8.7: `-D PLAYTEST -D PLAYTEST_ROOM=n`, `playtest.c` instead of `viewer.c`, no probes. With `world` the build is the
    task 9 test ROM: `-D WORLD`, the Camera and trigger code of world.s, transition.c and fade.c in code bank 2 and the probe of world_probe.c. With `tour` the build is the
    tour of task 9.6: `-D TOUR -D WORLD -D PLAYTEST -D PLAYTEST_ROOM=0`, the loop of tour.c and playtest.c (code bank 4) and the generated area_names.c."""
    statuses = check_tools()
    bad = [s for s in statuses if not s.ok]
    if bad:
        raise BuildError("toolchain", "tool version mismatch:\n" + format_report(statuses))
    engine = spike.ENGINE
    obj = out_dir / "obj"
    obj.mkdir(parents=True, exist_ok=True)
    playtest = playtest_room is not None
    c_sources = [*TOUR_C_SOURCES, "enemy", "pickup", "arena_draw", "explode"] if arena else WORLD_COMBAT_C_SOURCES if combat_world else COMBAT_C_SOURCES if combat else TOUR_C_SOURCES if tour else PLAYTEST_C_SOURCES if playtest else WORLD_C_SOURCES if world else VIEWER_C_SOURCES
    if game:        # task 14.1: the game ROM has no probes and no viewer: game.c is the entry point and the loop (code bank 8)
        c_sources = [n for n in c_sources if n not in ("lookup_probe", "world_probe", "viewer")] + ["game"]
    if boss:        # task 11.1 part B: boss.c is linked into the --boss-probe ROM only
        c_sources = [*c_sources, "boss"]
    # task 11.3 part F: the combined ROM (games/boss_world) builds with -D ITEMS too: its physics.yaml sets max_active_enemies 3, which frees the 25 bytes of one Enemy_Pool entry for the Collected_Flags (part B left it out at 9 bytes of RAM)
    if boss and items:      # task 11.3 part B: item.c (the Collected_Flags, bank 6) is linked only into a boss ROM of a project with items.yaml
        c_sources = [*c_sources, "item"]
    if flow:        # task 12.4 part A: flow.c (lives, the death sequence; code bank 6) and flow_screen.c (Ready_Screen, Game Over, Continue; code bank 2) is linked into the --flow ROM only
        c_sources = [*c_sources, "flow", "flow_screen", "flow_title", *(["save"] if saves else []), "flow_menu"]     # task 13A.4 part B: save.c (code bank 7); task 13A.5 part A: flow_menu.c (the title menu, code bank 7); task 15F.4: no save.c with `saves: false`
    if env:         # task 13A.10: env.c (the Environments, code bank 7) is linked into the --flow ROM of a project that defines an Environment only
        c_sources = [*c_sources, "env"]
    if game:        # task 18.2: hazard.c (the hazard damage constant for hazard_a.s; code bank 7) is linked into the --game ROM only
        c_sources = [*c_sources, "hazard", "explode"]      # task 15 part B2: explode.c (ex_r in the fixed bank, the radius table of the OAM builder; the detonation constants) is linked into the --game ROM too
    if hud:         # task 13.1 part C2: the HUD code (hud.c, hud_a.s) is linked into the --hud ROM only
        c_sources = [*c_sources, "hud"]
    if message:     # task 13.5 part F: the Message_Screen (message.c, code bank 6) is linked into the --message ROM only
        c_sources = [*c_sources, "message"]
    if popup:       # task 15A.1: popup.c (the Message_Popup probe, code bank 7) is linked into the --popup ROM only
        c_sources = [*c_sources, "popup"]
    asm_late = ARENA_ASM_LATE if arena else WORLD_COMBAT_ASM_LATE if combat_world else COMBAT_ASM_LATE if combat else TOUR_ASM_LATE if tour else PLAYTEST_ASM_LATE if playtest else WORLD_ASM_LATE if world else VIEWER_ASM_LATE
    asm_late = [*asm_late, *([] if "weapon" in asm_late else ["weapon"]), "hud_a"] if hud else asm_late      # task 13.1 part D: weapon.s (code bank 0, as in the combat ROMs) and its stand-ins in hud_a.s
    asm_late = [*asm_late, "oam_build"] if sprites else asm_late        # task 13.3 part C1: the OAM builder (a stub for now), linked only under --sprites
    asm_late = [*asm_late, "arena_draw_a"] if game else asm_late        # task 14.1 part B: swing_draw (the Swing's Melee_Hitbox for the OAM builder, code bank 9); the status line of that file is arena only
    asm_late = [*asm_late, "explode_a"] if game else asm_late           # task 15 part B2: explode_frame (the detonation of a Player projectile; code bank 7, with explode.c)
    asm_late = [*asm_late, "popup_a"] if popup else asm_late            # task 15A.1: pp_seg (one PPU ring entry in assembler for the popup draw frames; code bank 7, with popup.c)
    asm_late = [*asm_late, "hazard_a"] if game else asm_late            # task 18.2: hazard_frame (hazard contact and the Bottomless_Pit; code bank 7, with hazard.c)
    asm_late = [*asm_late, "ladder_a"] if ladder else asm_late          # task 18.3: ld_step (the grab and the climb of a ladder; code bank 6), only with -D LADDER
    asm_late = [*asm_late, "freeze_a"] if freeze or platform else asm_late
    asm_late = [*asm_late, "platform_a"] if platform else asm_late      # R65: platform_update (the moving platforms; code bank 11 with freeze_a.s), only with -D PLATFORM          # task 29.2 part C: frz_phys (the frozen Enemies as solid boxes of the Player's collision; code bank 7), only with -D FREEZE
    asm_late = [*asm_late, "hud_fill_a"] if hud_fill and game else asm_late    # task 31.4: the partial_fill bars and the Levitate bar (code bank 11, with -D HUD_FILL; hud_a.s calls it)
    asm_late = [*asm_late, "splash_a"] if splash and game else asm_late  # task 30 part B2: sp_hit (the Player's overlap test of a splash detonation; code bank 7), only with -D SPLASH
    asm_late = [*asm_late, "weak_a"] if weak and game else asm_late     # task 29 part C3 (R63): weak_hit (the weak walls that a detonation breaks; code bank 8), only with -D WEAK
    asm_late = [*asm_late, "game_sound"] if game_sounds else asm_late     # task 29.2 sounds (R46.13): gs_* (the sound hooks of combat.s, weapon.s, physics.s; the $C000 code area), only with -D GAME_SOUNDS
    asm_late = [*asm_late, "boss_a"] if boss else asm_late              # task 11.2 part B: the Phase_Runner's phase change and patrol (code bank 4, with boss.c)
    asm_late = [*asm_late, "item_a"] if boss and items else asm_late    # task 11.3 part C: item_frame (code bank 6, with item.c; the Items pool is zero page)
    asm_late = [*asm_late, "save_a"] if flow and saves else asm_late              # task 13A.4 part B: the Save_Record checksum (code bank 7, with save.c)
    cc_flags = ["-t", "nes", "-O", "-W", "error", "-D", "VIEWER", "-I", str(engine / "include"), "-I", str(generated_dir)]
    if playtest:
        cc_flags += ["-D", "PLAYTEST", "-D", f"PLAYTEST_ROOM={playtest_room}"]
    if combat:
        cc_flags += ["-D", "COMBAT"]
    if combat_world or arena:
        cc_flags += ["-D", "SPAWN_BANK6"]
    if world or tour:
        cc_flags += ["-D", "WORLD"]
    if tour:
        cc_flags += ["-D", "TOUR", "-D", "PLAYTEST", "-D", "PLAYTEST_ROOM=0"]
    if arena:
        cc_flags += ["-D", "ARENA"]
    if boss:
        cc_flags += ["-D", "BOSS"]
        if items:
            cc_flags += ["-D", "ITEMS"]
            if gates:
                cc_flags += ["-D", "GATES"]     # task 11.4 part B: the override list (collide.s, item.c); only a ROM whose Rooms hold an Ability_Gate
    if popup:
        cc_flags += ["-D", "POPUP"]             # task 15A.2: message.c calls popup_message, popup.c; the game ROM derives it from its content (build.py popup_in_use)
    if popup_probe:
        cc_flags += ["-D", "POPUP_PROBE"]       # task 15A.1: game.c calls popup_frame on SELECT, popup.c (the probe ROM only)
    if game:
        cc_flags += ["-D", "GAME", "-D", "BOSS_SPRITES"]     # BOSS_SPRITES: item.c leaves the Items Sprites to the OAM builder, as in the boss sprite ROM     # task 14.1: game.c, the banks of the game ROM (hud_a.s, oam_build.s), the sound events
    if flow and saves:
        cc_flags += ["-D", "SAVES"]             # task 15F.4: save.c, the Save_Record writes of flow.c and the title CONTINUE; a flow ROM of a project without `saves: true` has none of them
    if flow:
        cc_flags += ["-D", "FLOW"]              # task 12.4 part A: flow.c, the Ready_Screen call in fade.c, the cap of 9 lives in item.c, the flow probe operations in world_probe.c
    if checkpoints:
        cc_flags += ["-D", "CHECKPOINTS"]       # task 12.2: the Checkpoint of a Room is the Respawn_Location (rload.c, fade.c); only a ROM whose Rooms hold a Checkpoint
    if sprites:
        cc_flags += ["-D", "SPRITES"]   # task 13.3 part C2: tour.c calls oam_build, room_load resets the flicker counter
    if boss_sprites:
        cc_flags += ["-D", "BOSS_SPRITES"]      # task 13.3 part E2: the boss sprite ROM (the --hud --boss-probe code base with the builder's Bosses and Items categories)
    if message:
        cc_flags += ["-D", "MESSAGES"]          # task 13.5 part D: the message demo (the --hud --boss-probe code base); the Engine code of parts E and F is under #ifdef MESSAGES
    if flow_sound:
        cc_flags += ["-D", "FLOW_SOUND"]        # task 13.4 part E: the flow music ROM: flow_demo (world_probe.c) starts the Sound_Engine and turns the flow's music requests into songs
    if sound or boss_sprites or game:
        cc_flags += ["-D", "SOUND_JINGLES"]     # task 13.4 part D1: the jingles, the second stream and the low-health loop (tour.c test controls) only in the --sound ROM; the arena has the event half only (no RAM for more); task 15 part B5: the game ROM too (item.c plays the Item jingle, game.c the low-health loop)
    if sound or arena or boss_sprites or game:      # task 14.1: the game ROM too
        cc_flags += ["-D", "SOUND_EVENTS"]      # task 13.4 parts C and D1 (the arena too): tour.c calls the sound events (sound.h); the sound code itself is assembled into audio.o (audio.s includes sound.inc)
    if hud:
        cc_flags += ["-D", "HUD"]       # task 13.1 part C1: rload.c draws no "ROOM n", tour.c has no diagnostic rows
    if slide:
        cc_flags += ["-D", "SLIDE"]     # task 13A.9: the SLIDING state and its constants (physics.h, phys_cfg.c, playtest.c, tour.c); only a project with an Ability whose effect is `slide`
    if mana:
        cc_flags += ["-D", "MANA"]      # task 28.6: the Mana pool (item.c, save.c, game.c); only the --game ROM of a project with a `mana` entry in game.yaml
    if room_palettes:
        cc_flags += ["-D", "ROOM_PALETTES"]  # task 29.3 (R10.32): rl_pal (rload.c) and its readers (fade.c, message.c, env.c); only a project with `room_palettes` in areas.yaml
    if studies:
        cc_flags += ["-D", "STUDIES"]   # task 28.9: the Desk and the Teleport_Menu (studies_generated.h, the Study texts of the Message_Popup); only the --game ROM of a project with `studies` in game.yaml
    if fireball:
        cc_flags += ["-D", "FIREBALL"]  # task 29.2: the Fireball archetype (enemy.c, enemy_a.s, combat.s, oam_build.s); only a ROM with a world and an Enemy of the Fireball archetype
    if stun:
        cc_flags += ["-D", "STUN"]      # task 29.2 spell 4 (R64): the strike's ring and flash (game.c, explode.c); only the --game ROM of a project with a stun Weapon
    if splash:
        cc_flags += ["-D", "SPLASH"]    # task 30 part B1 (R62): splash damage; only the --game ROM of a project whose detonation sets splash_damage or hurts_player
    if weak:
        cc_flags += ["-D", "WEAK"]      # task 29 part C2 (R63): weak walls; only the --game ROM of a project with at least one weak region (item.c, weapon.s, save.c, combat.s, weak_a.s)
    if hud_fill:
        cc_flags += ["-D", "HUD_FILL"]  # task 31.2: the C code of partial-fill bars (task 31.4)
    if levitate_bar:
        cc_flags += ["-D", "LEVITATE_BAR"]      # task 31.2
    if hud_bg:
        cc_flags += ["-D", "HUD_BG"]    # the parchment HUD (2026-12): rload.c draws the band from the hud_bg table
    if game_sounds:
        cc_flags += ["-D", "GAME_SOUNDS"]       # task 29.2 sounds (R46.13): the sound hooks of the C code (none yet); only the --game ROM of a project that names a new event or a Weapon sound
    if ladder:
        cc_flags += ["-D", "LADDER"]    # task 18.3: phys_cfg.c (the climb speeds in code bank 6); only the --game ROM of a project with a ladder Metatile
    if platform:
        cc_flags += ["-D", "PLATFORM"]  # R65: the moving platforms (no C code reads it yet; the flag keeps the C and the assembler builds alike)
    if freeze:
        cc_flags += ["-D", "FREEZE"]    # task 29.2 part B: freezing (enemy.c); only the --game ROM of a project with a freezing Weapon or an Enemy with a `freeze` entry
    if levitate:
        cc_flags += ["-D", "LEVITATE"]  # task 28.8: the hover constants and the Ability wiring (physics.h, phys_cfg.c, playtest.c, tour.c, game.c); only a project with an Ability whose effect is `levitate`
    if env:
        cc_flags += ["-D", "ENV"]       # task 13A.10: env.c and the call of env_frame in flow.c
    if hook_bank is not None:
        cc_flags += ["-D", "HOOKS"]     # task 13.6: the Engine call sites of hooks.h are real (rules.c) and the game's hooks/*.c are linked
    for name in c_sources:
        _compile_c(out_dir, obj, engine / "src" / f"{name}.c", name, cc_flags)
    in_bank = ["--code-name", f"BANK{hook_bank}", "--rodata-name", f"BANK{hook_bank}"] if hook_bank is not None else []   # the hook code of a --hooks ROM is in one $8000 code bank (decision 4)
    for name in GENERATED_C:
        _compile_c(out_dir, obj, generated_dir / f"{name}.c", name, [*cc_flags, *in_bank] if name == "hook_table" else cc_flags)
    hook_names = [f"game_hook_{src.stem}" for src in hook_sources] if hook_bank is not None else []
    for name, src in zip(hook_names, hook_sources):
        _compile_c(out_dir, obj, src, name, [*cc_flags, *in_bank])
    famistudio = str(engine / FAMISTUDIO_DIR)
    defines = ["-D", "VIEWER", "-D", f"VIEWER_PRG_UNITS={rp.prg_units}", "-D", f"VIEWER_CHR_UNITS={rp.chr_units}"]
    if playtest:
        defines += ["-D", "PLAYTEST"]
    if combat:
        defines += ["-D", "COMBAT"]
    if combat_world or arena:
        defines += ["-D", "SPAWN_BANK6"]
    if world or tour:
        defines += ["-D", "WORLD"]
    if tour:
        defines += ["-D", "TOUR", "-D", "PLAYTEST"]
    if arena:
        defines += ["-D", "ARENA"]
    if boss:
        defines += ["-D", "BOSS"]       # task 11.1 part C: combat.s treats target TGT_BOSS as the Boss_Slot
        if items:
            defines += ["-D", "ITEMS"]  # task 11.3 part E: combat.s @kill calls drop_roll (item.c, bank 6)
            if gates:
                defines += ["-D", "GATES"]      # task 11.4 part B: collide.s and physics.s consult the override list
    if sprites:
        defines += ["-D", "SPRITES"]
    if boss_sprites:
        defines += ["-D", "BOSS_SPRITES"]       # oam_build.s (the Bosses and the drops and Items categories), item_a.s (no OAM writes)
    if sound or boss_sprites or game:
        defines += ["-D", "SOUND_JINGLES"]      # audio.s, sound.inc: the jingles, the second stream and the low-health loop (task 15 part B5: the game ROM too)
    if message:
        defines += ["-D", "MESSAGES"]
    if popup:
        defines += ["-D", "POPUP"]              # task 15A.1: split.s: the IRQ chain of the Message_Popup
    if game:
        defines += ["-D", "GAME", "-D", "BOSS_SPRITES"]     # oam_build.s draws the Bosses and the drops and Items from their pools; item_a.s writes no OAM
        if env:
            defines += ["-D", "ENV"]        # task 18.2: hazard_a.s env_hazard_frame (env_frame then hazard_frame, one banked call from game.c); the --game ROM only
    if flow_sound:
        defines += ["-D", "FLOW_SOUND"]         # audio.s: the FamiTracker tempo and the volume track of the converted tracks, as in the tour (task 13.4 part E)
    if sound or arena or boss_sprites or game:      # task 13.4 part D2: the boss sprite ROM has the events and the jingles too (Item collection, extra life, Ability, Boss defeat, locked Door)
        defines += ["-D", "SOUND_EVENTS"]       # audio.s: the NMI half and sound.inc (task 13.4 part C); the SOUND_EVENT hooks of weapon.s, physics.s and grapple.s (part D1); the arena too
    if hud:
        defines += ["-D", "HUD"]
    if slide:
        defines += ["-D", "SLIDE"]              # task 13A.9: physics.s (the slide), world.s (the Camera on the standing hitbox), weapon.s (no attack in a slide), oam_build.s (the slide Animation)
    if studies:
        defines += ["-D", "STUDIES"]            # task 28.9: for assembler sources of the Desk (none yet)
    if mana:
        defines += ["-D", "MANA"]               # task 28.6: weapon.s (the pool, the spend, the regeneration) and hud_a.s (the mana_bar)
    if flow and not saves:
        defines += ["-D", "NOSAVES"]            # task 15F.4: header.s: no battery bit and no PRG-RAM in the iNES header of a flow or game ROM whose project has no `saves: true`
    if fireball:
        defines += ["-D", "FIREBALL"]           # task 29.2: enemy_a.s (the Fireball update, the hidden flag), combat.s (a hidden Enemy is no target), oam_build.s (it is not drawn)
    if stun:
        defines += ["-D", "STUN"]               # task 29.2 spell 4 (R64): combat.s (the stun of a Weapon with `stuns`, in the CODE segment) and proj.s (the burst start point); only the --game ROM of a project with a stun Weapon
    if splash:
        defines += ["-D", "SPLASH"]             # task 30 part B1 (R62): the Engine does nothing with it yet
        if studies and not platform:    # R65: with -D PLATFORM freeze_a.s leaves code bank 7 for bank 11, so sp_hit fits in bank 7 again and the fixed bank keeps the 228 bytes for the tables
            defines += ["-D", "SPLASH_FIXED"]   # task 29.3: splash_a.s (sp_hit) in the CODE segment and combat.s (sp_player) calls it directly; see SPLASH_FIXED_EXTRA
    if weak:
        defines += ["-D", "WEAK"]               # task 29 part C2/C3 (R63): weapon.s (the Ability_Mask bytes), combat.s (the detonation calls weak_hit), weak_a.s
    if game_sounds:
        defines += ["-D", "GAME_SOUNDS"]        # task 29.2 sounds (R46.13): combat.s (enemy and Boss hits, the Weapon hit sounds), weapon.s (the fire sound), physics.s (levitate), enemy_a.s (thaw, the lava fireball)
    if nomelee:
        defines += ["-D", "NOMELEE"]            # combat.s: no Melee_Hitbox and no swing_step (the --game ROM of a project with a slide and no melee Weapon)
    if patrol_turn:
        defines += ["-D", "PATROL_TURN"]        # enemy_a.s patrol_wall (task 31.7): the turn at a wall keeps the mirrored hitbox flush with the wall (the --game ROM of a project with an asymmetric Patrol hitbox)
    if cast_pose:
        defines += ["-D", "CAST_POSE"]          # oam_build.s: the attack Animation for 8 frames after a ranged Weapon fires (the --game ROM of a project whose Player sprite defines `attack`)
    if ladder:
        defines += ["-D", "LADDER"]             # task 18.3: physics.s (the Ladder_Top, the call of ld_step), ladder_a.s
    if platform:
        defines += ["-D", "PLATFORM"]           # R65: enemy_a.s (the dispatch to platform_update), physics.s (the solid-box hooks), freeze_a.s and platform_a.s in code bank 11
    if freeze:
        defines += ["-D", "FREEZE"]             # task 29.2 part B: enemy_a.s (the frozen tick), combat.s (the freezing hit), oam_build.s (the frozen palette)
    if levitate:
        defines += ["-D", "LEVITATE"]           # task 28.8: physics.s (the hover)
    if hud_bg:
        defines += ["-D", "HUD_BG"]             # the parchment HUD (2026-12): the hud_bg table exists (rload.c draws the band from it, hud_a.s restores from it)
    if hud_fill:
        defines += ["-D", "HUD_FILL"]           # task 31.2: hud_a.s draws partial-fill bars (fill code in code bank 11, hud_fill_a.s, task 31.4)
    if levitate_bar:
        defines += ["-D", "LEVITATE_BAR"]       # task 31.2: hud_a.s draws the Levitate bar from hud_lev_table
    if hud_spells:
        defines += ["-D", "HUD_SPELLS"]         # the spell bar (2026-12): hud_a.s draws every weapon's icon and the equipped one's pulsing aura
    if behind:
        defines += ["-D", "BEHIND"]             # the mage game (2026-12): oam_build.s gives the Player's Sprites the behind-background bit over a `behind` Metatile
    if drift:
        defines += ["-D", "DRIFT"]              # task 13B.6: physics.s (the Player's drift), enemy_a.s (a grounded Enemy's drift), world.s (a drift into a Doorway counts as walking)
    if hook_bank is not None:
        defines += ["-D", "HOOKS"]              # task 13.6: physics.s fires player_damaged and player_death (HOOK_ASM); empty without it
    for name in [*ASM_SOURCES, *VIEWER_ASM_ONLY, *asm_late]:
        src = engine / "src" / f"{name}.s"
        extra: list[str] = []
        if name == "audio_data" and audio_dir is not None:      # the tour: the converted tracks (audio.convert_tracks) instead of the hand-written data
            src, extra = audio_dir / "audio_data.s", ["-I", str(audio_dir), "--bin-include-dir", str(audio_dir)]
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", *defines, "-I", famistudio, "-I", str(engine / "src"), "--bin-include-dir", famistudio,
                                    "--bin-include-dir", str(data_dir), "-I", str(generated_dir), *extra, "-o", str(obj / f"{name}.o"), str(src)], out_dir)
    if flow:        # task 12.4 part A: the generated rows of the Ready_Screen and Game Over screen (codegen.format_flow_rows), assembled into code bank 2
        _run("assemble flow_rows.s", ["ca65", "-t", "nes", "-o", str(obj / "flow_rows.o"), str(generated_dir / "flow_rows.s")], out_dir)
        _run("assemble flow_menu.s", ["ca65", "-t", "nes", "-o", str(obj / "flow_menu_rows.o"), str(generated_dir / "flow_menu.s")], out_dir)     # task 13A.5 part A: the title menu rows (data bank 1)
    if message:     # task 13.5 part D: the generated text table of `strings` (message_text.format_message_text), assembled into MESSAGE_SEGMENT
        _run("assemble message_text.s", ["ca65", "-t", "nes", "-o", str(obj / "message_text.o"), str(generated_dir / "message_text.s")], out_dir)
    if sprites or arena:     # task 13.3 part C1: the generated Sprite_Budget table (codegen.format_sprite_budget_table), assembled for this ROM only (part F1: the arena's builder reads it too)
        _run("assemble sprite_budget.s", ["ca65", "-t", "nes", "-o", str(obj / "sprite_budget.o"), str(generated_dir / "sprite_budget.s")], out_dir)
    _run("assemble game_data.s", ["ca65", "-t", "nes", "--bin-include-dir", str(data_dir), "-o", str(obj / "game_data.o"),
                                  str(out_dir / "game_data.s")], out_dir)
    return ([obj / f"{n}.o" for n in LINK_ORDER_ASM] + [obj / f"{n}.o" for n in VIEWER_ASM_ONLY] + [obj / f"{n}.o" for n in c_sources] + [obj / f"{n}.o" for n in asm_late]
            + ([obj / f"{n}.o" for n in TOUR_GENERATED_LINKED] if tour or game else [])
            + ([obj / "flow_rows.o", obj / "flow_menu_rows.o"] if flow else [])
            + ([obj / "hook_table.o", *[obj / f"{n}.o" for n in hook_names]] if hook_bank is not None else [])
            + ([obj / "message_text.o"] if message else [])
            + ([obj / "sprite_budget.o"] if sprites or arena else [])
            + [obj / "game_data.o"]
            + [obj / f"{n}.o" for n in LINK_LAST])


def _compile_c(out_dir: Path, obj: Path, source: Path, name: str, flags: list[str]) -> None:
    asm = obj / f"{name}.s"
    _run(f"compile {name}.c", ["cc65", *flags, "-o", str(asm), str(source)], out_dir)
    _run(f"assemble {name}.s", ["ca65", "-t", "nes", "-o", str(obj / f"{name}.o"), str(asm)], out_dir)


def link(out_dir: Path, objects: Sequence[Path], config: Path, image: Path, map_file: Path, labels: Path) -> None:
    home = cc65_home()
    _run("link", ["ld65", "-C", str(config), "-o", str(image), "-m", str(map_file), "-Ln", str(labels),
                  *[str(o) for o in objects], str(home / "lib" / "nes.lib")], out_dir)


# ------------------------------------------------------------------------------------------------ the iNES check

def check_image(image: bytes, rp: RomPlan, result: PackResult, tables: Sequence[Table]) -> list[str]:
    """Problems of the linked image, as text: the iNES header and the place of every table the packer placed. [] when it is right."""
    plan = rp.plan
    prg = plan.prg_banks * BANK_SIZE
    problems: list[str] = []
    want_size = 16 + prg + rp.chr_units * CHR_UNIT
    if len(image) != want_size:
        return [f"the image is {len(image)} bytes, the iNES header and the plan need {want_size}"]
    if image[:4] != b"NES\x1a":
        problems.append("the image does not start with the iNES magic bytes")
    if image[4] != rp.prg_units or image[5] != rp.chr_units:
        problems.append(f"the iNES header says {image[4]} PRG units and {image[5]} CHR units, the plan has {rp.prg_units} and {rp.chr_units}")
    if (image[6] >> 4) | (image[7] & 0xF0) != 4:
        problems.append("the iNES header does not say mapper 4 (MMC3)")
    data = table_bytes(tables, result)
    for p in result.placed:
        if p.space == "PRG":
            offset = 16 + p.bank * BANK_SIZE + (p.address & (BANK_SIZE - 1))
        else:
            offset = 16 + prg + p.address
        if image[offset:offset + p.size] != data[p.name]:
            problems.append(f"table {p.name} is not at its place in the image (bank {p.bank_text}, address ${p.address:04X})")
    return problems

"""Task 10.1 part B: the combat test ROM (`nesbuild build games/combat_probe --combat-probe`, `-D COMBAT`).
Checks that the build option writes its own ROM, that the weapon runtime (engine/src/weapon.s) is in code bank 0 with 17 bytes of Engine BSS (the figures of
docs/engineering-notes/task-10/10.1-weapons.md, part B), that the probe (combat_probe.c) uses test segments only, and that the weapon tables in the ROM are the ones the Build_Tool
emitted. The pinned ROMs that must not change are checked by test_playtest_build.py and test_tour_build.py. No emulator."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from nesbuild.banks import BANK_SIZE
from nesbuild.cli import main
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import decode_temp_weapon_table, decode_weapon_table

PROJECT = REPO_ROOT / "games" / "combat_probe"
ENGINE_BSS_BYTES = 17           # Ability_Mask 2, wpn_sel 1, wpn_tmp_type 1, wpn_tmp_val 2, wpn_ammo 6 (Player row); since_shot, swing phase and timer, warn, fire_id 5 (misc row)


@pytest.fixture(scope="module")
def combat(tmp_path_factory):
    root = tmp_path_factory.mktemp("combat")
    assert main(["build", str(PROJECT), "--build-root", str(root), "--combat-probe"]) == 0
    return root / "combat_probe-combat"


def module_segments(map_text: str) -> dict[str, dict[str, int]]:
    """{object file: {segment: size}} from the "Modules list" of an ld65 map."""
    out: dict[str, dict[str, int]] = {}
    current = None
    for line in map_text.split("Segment list:")[0].splitlines():
        m = re.match(r"^(\S+\.o):$", line)
        if m:
            current = out.setdefault(m.group(1), {})
            continue
        m = re.match(r"^\s+(\S+)\s+Offs=\w+\s+Size=(\w+)", line)
        if m and current is not None:
            current[m.group(1)] = int(m.group(2), 16)
    return out


def test_the_combat_build_writes_its_own_rom(combat):
    assert (combat / "combat_probe-combat.nes").is_file()
    assert (combat / "stages.txt").read_text().split() == ["prepare", "load", "pipeline", "compile", "link", "rom"]


def test_the_weapon_runtime_is_in_code_bank_0_with_17_bytes_of_engine_ram(combat):
    mods = module_segments((combat / "combat_probe-combat.map").read_text())
    assert set(mods["weapon.o"]) == {"BSS", "BANK0"}
    assert mods["weapon.o"]["BSS"] == ENGINE_BSS_BYTES
    assert set(mods["combat_probe.o"]) <= {"TESTBSS", "TESTCODE", "TESTRODATA"}


def test_the_rom_holds_the_weapon_tables_that_the_build_tool_emitted(combat):
    rom = (combat / "combat_probe-combat.nes").read_bytes()
    labels = {name: int(addr, 16) for addr, name in re.findall(r"al ([0-9A-F]+) \.(\w+)", (combat / "combat_probe-combat.lbl").read_text())}
    prg_banks = rom[4] * 2
    for name, decode, rows in (("weapon_table", decode_weapon_table, 6), ("temp_weapon_table", decode_temp_weapon_table, 4)):
        data = (combat / "data" / f"{name}.bin").read_bytes()
        assert len(decode(data)) == rows
        address = labels["_" + name]
        assert 0xC000 <= address < 0xE000                 # the fixed bank
        offset = 16 + (prg_banks - 2) * BANK_SIZE + (address - 0xC000)
        assert rom[offset:offset + len(data)] == data
# ------------------------------------------------------------------------------------------------ part C: the Player projectiles
PROJ_ENGINE_BSS = 68        # 8 arrays of 8 slots (4 Player + 4 Enemy, task 10.8 decision 37) and 4 owner bytes; Minibosses and homing removed: was 80, with the 8 homing headings (proj_head) and the 4 homing targets (proj_tgt)
PROJ_ZEROPAGE = 13          # the pj_* pool (the 13 spare bytes of the hot variable row; part E took the last one, pj_n)
def test_the_projectile_code_is_in_code_bank_0_with_68_bytes_of_engine_ram_and_13_of_zero_page(combat):
    mods = module_segments((combat / "combat_probe-combat.map").read_text())
    assert set(mods["proj.o"]) == {"BSS", "BANK0", "ZEROPAGE", "LOWCODE"}
    assert mods["proj.o"]["LOWCODE"] == 132             # task 13.3 part E1: eproj_budget_ok, ep_budget and ep_count, the R27.2 check of eproj_spawn, in the $E000 bank (banks 0 and 4 of the Boss and --flow ROMs are full)
    assert mods["proj.o"]["BSS"] == PROJ_ENGINE_BSS
    assert mods["proj.o"]["ZEROPAGE"] == PROJ_ZEROPAGE
    assert "physics_probe.o" not in mods                # the combat ROM leaves the physics probe out (rom.py): its test RAM does not fit next to the projectile pool
def test_the_rom_holds_the_projectile_box_table_that_the_build_tool_emitted(combat):
    rom = (combat / "combat_probe-combat.rom").read_bytes() if (combat / "combat_probe-combat.rom").exists() else (combat / "combat_probe-combat.nes").read_bytes()
    labels = {name: int(addr, 16) for addr, name in re.findall(r"al ([0-9A-F]+) \.(\w+)", (combat / "combat_probe-combat.lbl").read_text())}
    data = (combat / "data" / "projectile_box_table.bin").read_bytes()
    # ap_shot, bullet, grenade and zap all use the 4 x 4 hitbox of `spark`: before the center 2 pixels, after it 1 (R23.25), x then y, in pixels and then in 1/16 pixel (low bytes: 32, 16, 32, 16);
    # then motion, speed, sprite index (the Sprite_Definitions are in name order: giant, hero, spark), lifetime, gravity, turn rate, fuse, radius (projectiles.yaml; R23.24 defaults: speed 32, lifetime 120,
    # fuse 60, radius 2)
    spark = sorted(s["name"] for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"]).index("spark")
    box = bytes([2, 1, 2, 1, 32, 16, 32, 16])
    ap_shot = box + bytes([0, 64, spark, 64, 0, 0, 0, 0])      # task 13A.8: speed 64, lifetime 64 (a range of 256 pixels, R23.47); sorts before bullet
    bullet = box + bytes([0, 48, spark, 120, 0, 0, 0, 0])
    grenade = box + bytes([1, 24, spark, 120, 4, 0, 60, 2])
    zap = box + bytes([0, 32, spark, 120, 0, 0, 60, 255])      # Minibosses and homing removed: was the seeker, motion 2 and turn rate 3
    assert data == bytes([4]) + ap_shot + bullet + grenade + zap
    prg_banks = rom[4] * 2
    address = labels["_projectile_box_table"]
    assert 0xC000 <= address < 0xE000
    offset = 16 + (prg_banks - 2) * BANK_SIZE + (address - 0xC000)
    assert rom[offset:offset + len(data)] == data

# ------------------------------------------------------------------------------------------------ part D: targets, the damage function and Swings
COMBAT_ENGINE_BSS = 8       # cb_x0 2, cb_y0 2, cb_xs, cb_ys, cb_srcx 2; Minibosses and homing removed: was 10, with cb_mask and cb_view
def test_the_combat_code_is_in_code_bank_0_with_8_bytes_of_engine_ram_and_no_zero_page_of_its_own(combat):
    mods = module_segments((combat / "combat_probe-combat.map").read_text())
    assert set(mods["combat.o"]) == {"BSS", "BANK0", "FIXTBL"}          # FIXTBL: the 64-step heading table and the atan table, 96 bytes in the fixed bank (10.2 part G; the 512 byte square tables went with homing); it borrows the pj_* zero page pool of proj.o
    assert mods["combat.o"]["BSS"] == COMBAT_ENGINE_BSS
    assert mods["proj.o"]["ZEROPAGE"] == PROJ_ZEROPAGE
    assert mods["combat_probe.o"].get("TESTBSS", 0) > 0 and set(mods["combat_probe.o"]) <= {"TESTBSS", "TESTCODE", "TESTRODATA"}   # the stand-in targets are test RAM
# ------------------------------------------------------------------------------------------------ task 10.5 part C3: the pin
COMBAT_PROBE_SHA256_PREFIX = "bc904c21"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: eddf12c0; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was f2db0434; task 13A.8 (the armor_piercing_ammo Temporary_Weapon and the ap_shot projectile of the probe config; temp_weapon_table and projectile_table rows): was c65440c9, now f2db0434; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was 9cbef489, now c65440c9; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was ab13d03d, now 9cbef489; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 3b32a664, now ab13d03d; task 13.8 part C (set_area_banks in rload.c): was 8aa70c63, now 3b32a664; part B (area_chr_table in the fixed bank, nothing else changed): was 06b11e79, now 8aa70c63; task 13.3 part E1 (SPRITE_BUDGET_ENEMIES in spawn.s, the Enemy projectile budget in eproj_spawn): was 2267333b, now 06b11e79; Charger and Chaser removed: was 4eb21d21, now 2267333b; saves removed: no battery, no PRG-RAM: was c9ed4026, now 4eb21d21; Minibosses and homing removed: was ae923786, now c9ed4026; crawl and water removed: was dbe44f22, now ae923786; engine fix list item 15 (task 10.8a, decision 42, R29.1, R29.32: Spawn_Grace, default 25 frames: the `enemy_grace` counter byte, `grace_tick` and the grace table; was a06b0eb0); earlier: engine fix list item 14 follow-up (task 10.8a, decisions 41 and 43, R29.20, R29.24, R29.31: the entry wave spawns in the Room load in one pass, enemy.c room_enter_enemies, sp_entry removed; the Room load clears the Enemy projectiles: an engine change on purpose; was bd37f3d6); earlier: engine fix list item 14 (task 10.8a, decision 41, R29.8, R29.31: spawn.s spawns a placement only outside the Camera_View after the entry wave, sp_entry in enemy.c: an engine change on purpose; was bf5720d3); earlier: decision 40 (R29.1 default Max_Active_Enemies 4, probe has a 4-entry pool; was 2bd1ce15); earlier: task 10.8 wrap-up (Max_Active_Enemies 4 in the arena; combat.s loops over enemy_pool_last, enemy_pool_size: engine changes on purpose; was 3017e571); earlier: task 10.8 (shared spawn.s, enemy_a.s, enemy.c, proj.s, eproj.s changed on purpose; was 5fe593da); earlier: engine fix list items 10 and 12 (the Lasso reaches only points at least 8 px above the feet; a ranged press whose whole shot pattern does not fit the free Player slots is refused, proj.s) changed it on purpose; was 3dd67cc9 ; engine fix list item 7 (the grapple reaches a point only within 16 px in x, GP_REACH_X in grapple.s; Grapple_Points on ledge edges with a computed landing) changed it on purpose; was 208874f3 ; engine fix list item 3 (one-way platforms for Enemies: SOLIDY kinds, scolp, the crossing test in solid_y) changed it on purpose; was ca4116ab ; engine fix list item 2 (the Sine_Flyer flies its own way and turns at the Room ends, enemy_sine_h) changed it on purpose; was fde56398 ; task 10.6 part C2 (grapple.s in bank 4) changed it on purpose; was f1b23b4e ; task 10.6 part C1 (GRAPPLING in physics.s) changed it on purpose; was d9ca63a3 ; first 8 hex digits of the SHA-256 of combat_probe-combat.nes; task 10.6 part A changed it on purpose (was e05b8633): the Lasso row carries range / 2 = 32 (byte 1) and pull speed 64 (byte 7)
def test_the_combat_probe_rom_is_the_bytes_it_was(combat):
    import hashlib
    assert hashlib.sha256((combat / "combat_probe-combat.nes").read_bytes()).hexdigest().startswith(COMBAT_PROBE_SHA256_PREFIX)

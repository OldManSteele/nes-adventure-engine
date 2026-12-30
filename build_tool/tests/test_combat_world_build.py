"""Task 10.5 part C3: the combined ROM (`nesbuild build games/combat_world --combat-world`: the task 9 code and the combat code in one ROM, spawn.s in code bank 6).
Checks: two builds give the same bytes (pinned hash), the map holds the four frame functions, the banks and RAM stay inside their areas, the stand-in `wp_frz` of the world probe is not in
this ROM (but is in the world-probe ROM), and the Limit_Report lists the two Fade_Transition pairs of the project (hub - climb and, since task 10.6 part F, hub - grapple; the other pair is a Transition_Scroll). No emulator."""
from __future__ import annotations
import hashlib
import io
import re
import pytest
from nesbuild.build import build_project
from nesbuild.rom import WORLD_COMBAT_FIXED_CODE_BYTES
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "combat_world"
TEMPLATE = REPO_ROOT / "games" / "template"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the combined ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
COMBAT_WORLD_SHA256_PREFIX = "d17c090b"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: ac56a13e; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 8d4ddd75; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was e1fa4241, now 8d4ddd75; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 97b58fab, now e1fa4241; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 3224f32b, now 97b58fab; task 13A.1 (the Camera follows the Player on the centre, world.s): was 0948e964, now 3224f32b; task 13.8 part C (set_area_banks in rload.c): was e179f569, now 0948e964; part B (area_chr_table in the fixed bank, nothing else changed): was 4ac87047, now e179f569; task 13.3 part E1 (SPRITE_BUDGET_ENEMIES in spawn.s, the Enemy projectile budget in eproj_spawn): was 4d1ef704, now 4ac87047; Charger and Chaser removed: was 27d41135, now 4d1ef704; saves removed: no battery, no PRG-RAM: was e5c6ca53, now 27d41135; Minibosses and homing removed: was 05824a73, now e5c6ca53; crawl and water removed: was cf07fc7e, now 05824a73; engine fix list item 15 (task 10.8a, decision 42, R29.1, R29.32: Spawn_Grace, default 25 frames: the `enemy_grace` counter byte, `grace_tick` and the grace table; was a5a516c6); earlier: engine fix list item 14 follow-up (task 10.8a, decisions 41 and 43, R29.20, R29.24, R29.31: the entry wave spawns in the Room load in one pass, enemy.c room_enter_enemies, sp_entry removed; the Room load clears the Enemy projectiles: an engine change on purpose; was 0964cac0); earlier: engine fix list item 14 (task 10.8a, decision 41, R29.8, R29.31: spawn.s spawns a placement only outside the Camera_View after the entry wave, sp_entry in enemy.c: an engine change on purpose; was 827ac910); earlier: decision 40 (R29.1 default Max_Active_Enemies 4; was 141c1c0d); earlier: task 10.8 wrap-up (Max_Active_Enemies 4 in the arena; combat.s loops over enemy_pool_last, enemy_pool_size: engine changes on purpose; was 7bcbeeb6); earlier: task 10.8 (shared spawn.s, enemy_a.s, enemy.c, proj.s, eproj.s changed on purpose; was 209e36d0); earlier: engine fix list items 10 and 12 (the Lasso reaches only points at least 8 px above the feet; a ranged press whose whole shot pattern does not fit the free Player slots is refused, proj.s) changed it on purpose; was cb4e3ff1 ; engine fix list item 7 (the grapple reaches a point only within 16 px in x, GP_REACH_X in grapple.s; Grapple_Points on ledge edges with a computed landing) and the grapple Room rebuilt around ledge edges changed it on purpose; was 40342fa6 ; engine fix list item 3 (one-way platforms for Enemies: SOLIDY kinds, scolp, the crossing test in solid_y) changed it on purpose; was 0df9d20a ; engine fix list item 2 (the Sine_Flyer flies its own way and turns at the Room ends, enemy_sine_h) changed it on purpose; was 7ce6c0a6 ; task 10.6 part F (the west Doorway of the Room grapple, the east Doorway of hub, two more Grapple_Points) changed it on purpose; was 07a103d8 ; task 10.6 part E (probe operation 21, the Room grapple, the fixed-code cap +64) changed it on purpose; was f90839a8 ; task 10.6 part C2 (grapple.s in bank 4) changed it on purpose; was 7b685cad ; task 10.6 part C1 (GRAPPLING in physics.s) changed it on purpose; was 0eda2c59 ; task 10.6 part A changed it on purpose (was 8b587942): the same two bytes of the Lasso row
WORLD_PROBE_SHA256_PREFIX = "9f141087"      # task 30 (the 48-pixel HUD_Band, 12-row Rooms) and its follow-up Engine fixes of 2026-12 (the Room load turns the NMI on at a vblank, slot 0 of the vertical ring, flow_rows in data bank 1, the shared Attribute byte of a vertical Transition_Scroll, a shorter Physics_Step): the Engine change forces a new pin; before: 6b16b446; the HUD fix (hud.png and hud.yaml of the hud_demo layout): was 97cbfc0c; task 14.1 (the template became the game: the death Animation, the Items, the sound events, the Ability, the Enemy, the animated torch Tiles and max_health 20 in the Game_Project): was 4537c2dd; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 18f191b7; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was ada6b1cd, now 18f191b7; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 0107c630, now ada6b1cd; task 13A.1 (the Camera follows the Player on the centre, world.s): was 22226195, now 0107c630; task 13.8 part C (set_area_banks in rload.c): was bf5327ff, now 22226195; part B (area_chr_table in the fixed bank, nothing else changed): was 3c80855b, now bf5327ff; saves removed: no battery, no PRG-RAM: was e564e737, now 3c80855b; crawl and water removed: was 140272e9, now e564e737; task 10.6 part C1 (GRAPPLING in physics.s) changed it on purpose; was 429c04b3 ; games/template --world-probe (task 9)
def segment_sizes(map_file) -> dict:
    text = map_file.read_text()
    return {m.group(1): int(m.group(4), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+\d+$", text, re.M)}
def labels(lbl_file) -> set:
    return set(re.findall(r"^al [0-9A-F]+ \.(\w+)$", lbl_file.read_text(), re.M))
def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("cw")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, combat_world=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    d = "combat_world-combatworld"
    return root / "a" / d, root / "b" / d, outs[0]
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b, _ = built
    assert sha(a / "combat_world-combatworld.nes") == sha(b / "combat_world-combatworld.nes")
    assert sha(a / "combat_world-combatworld.nes").startswith(COMBAT_WORLD_SHA256_PREFIX)
def test_the_map_holds_the_four_frame_functions_and_no_wp_frz(built):
    a, _, _ = built
    names = labels(a / "combat_world-combatworld.lbl")
    assert {"_spawn_frame", "_transition_frame", "_enemy_frame", "_combat_frame"} <= names
    assert "_wp_frz" not in names
def test_the_banks_the_fixed_bank_and_ram_stay_inside_their_areas(built):
    a, _, _ = built
    s = segment_sizes(a / "combat_world-combatworld.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= WORLD_COMBAT_FIXED_CODE_BYTES
    assert s["GDFIX"] + s["FIXTBL"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= 1152
    assert s["ZEROPAGE"] + s["TESTZP"] <= 256
def test_the_world_probe_rom_keeps_wp_frz_and_its_pin(tmp_path):
    assert build_project(TEMPLATE, tmp_path, world=True, out=io.StringIO(), err=io.StringIO()) == 0
    d = tmp_path / "template-world"
    assert "_wp_frz" in labels(d / "template-world.lbl")
    assert sha(d / "template-world.nes").startswith(WORLD_PROBE_SHA256_PREFIX)
def test_the_limit_report_lists_two_fade_pairs_and_leaves_the_scroll_pair_out(built):
    _, _, text = built
    row = next(line for line in text.splitlines() if "Fade_Transition Doorways" in line)
    assert re.search(r"Doorways\s+4\s", row)                          # hub - climb and (task 10.6 part F) hub - grapple: two pairs, both across Areas
    assert all(name in row for name in ("hub.up to climb", "climb.down to hub", "hub.east to grapple", "grapple.west to hub"))
    assert "start.east" not in row and "hub.west" not in row          # start.east and hub.west are the Transition_Scroll pair (same Area)

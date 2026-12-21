"""Task 13.6 part B: the Game_Hooks demo ROM (`nesbuild build games/hook_demo --hooks`: the --hud --boss-probe code base of games/hud_item with -D HOOKS, config/hooks.yaml registering the nine events,
hooks/hooks.c compiled into code bank 0 and the generated hook_table.c and hook_table.h; rules.c fires room_exit and room_enter through hook_call, the other seven call sites are part C).
Checks: the ROM builds, two builds are byte-identical and match the pin, the hook code is in the hook bank and hook_call is called through the bank wrapper, the generated mask and table follow
config/hooks.yaml, a hook function that no hooks/*.c file defines is a Config_Error with file, event and function (also in a build without --hooks), the overrun hook builds, the banks, the fixed bank,
the RAM and the zero page stay inside their areas, and every other ROM keeps its pin and has none of the hook symbols. No emulator. Long tests: none."""
from __future__ import annotations
import io
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.codegen import HOOK_EVENTS
from nesbuild.rom import HOOK_BANK
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_boss_build import BOSS_PROBE_SHA256_PREFIX, HUD_BOSS_SHA256_PREFIX
from test_boss_sprites_build import BOSS_SPRITES_SHA256_PREFIX
from test_combat_world_build import WORLD_PROBE_SHA256_PREFIX
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
from test_sound_build import TOUR_SHA256_PREFIX
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "hook_demo"
NAME = "hook_demo-hooks"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the hooks ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
HOOKS_SHA256_PREFIX = "0cabfad7"      # task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 7510986f; task 13A.12 part C2 (the redesigned HUD: weapon icon, two digit meter, PLAYER and BOSS labels, key icons; Engine parts B1 to B3, hud_table and hud.yaml of part A): was 600144e6, now 7510986f; task 13A.11 (the HUD message line removed from the Engine and the hud table): was 9f95475c, now 600144e6; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was 49742eb5, now 9f95475c; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was d27d41d7, now 49742eb5; task 13A.3 (the Item effect upgrade_main_weapon: item.c, flow.c): was f7269006, now d27d41d7; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 4ff4a42a, now f7269006; task 13A.1 (the Camera follows the Player on the centre, world.s): was d34b1423, now 4ff4a42a; task 13.8 part C (set_area_banks in rload.c): was db5312a8, now d34b1423; part B (area_chr_table in the fixed bank, nothing else changed): was 73faacde, now db5312a8; task 13.6 part C1: game_start, frame_update, player_damaged and player_death fire too (part B: "2b2abfd6", room_exit and room_enter only)
HOOK_SYMBOLS = {"_hook_call", "_hook_mask", "_hook_n", "_hook_log", "_hook_frames", "_hook_room_enter", "_hook_room_exit", "_hook_slow_frame"}
def build(project, root, **flags):
    out, err = io.StringIO(), io.StringIO()
    return build_project(project, root, out=out, err=err, **flags), out.getvalue(), err.getvalue()
def copy_project(tmp_path, replacements):
    dest = tmp_path / "hook_demo"
    shutil.copytree(PROJECT, dest)
    path = dest / "config" / "hooks.yaml"
    text = path.read_text()
    for old, new in replacements:
        assert old in text
        text = text.replace(old, new)
    path.write_text(text)
    return dest
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("hooks")
    for name in ("a", "b"):
        assert build(PROJECT, root / name, hooks=True)[0] == 0
    return root / "a" / NAME, root / "b" / NAME
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / f"{NAME}.nes") == sha(b / f"{NAME}.nes")
    assert sha(a / f"{NAME}.nes").startswith(HOOKS_SHA256_PREFIX)
def test_the_hook_code_is_in_the_hook_bank_and_the_log_is_in_ram(built):
    sym = symbols(built[0] / f"{NAME}.lbl")
    assert HOOK_SYMBOLS <= set(sym)
    assert HOOK_BANK in (0, 2, 4, 6)
    for name in HOOK_SYMBOLS - {"_hook_mask", "_hook_n", "_hook_log", "_hook_frames"}:
        assert 0x8000 <= sym[name] < 0xA000, name         # hook_call and the game's hook functions: a $8000 window bank, called through call_bank
    assert sym["_hook_mask"] >= 0xC000                  # the registered mask is in the fixed bank
    for name in ("_hook_n", "_hook_log", "_hook_frames"):
        assert 0x0300 <= sym[name] < 0x0780, name         # TESTBSS: the harness reads it by symbol
    assert "_call_bank" in (built[0] / "obj" / "rules.s").read_text()
    assert "_hook_call" in (built[0] / "obj" / "rules.s").read_text()
def test_the_generated_mask_and_table_follow_hooks_yaml(built):
    gen = built[0] / "generated"
    assert "#define HOOK_MASK 0x01FFu" in (gen / "hook_table.h").read_text()
    assert f"#pragma wrapped-call(push, call_bank, {HOOK_BANK})" in (gen / "hook_table.h").read_text()
    table = (gen / "hook_table.c").read_text()
    for event in HOOK_EVENTS:
        assert f"case HOOK_EVENT_{event.upper()}: hook_{event}(" in table
    assert "const uint16_t hook_mask = 0x01FF;" in table
    assert "hook_slow_frame" not in table                  # not registered in the default build
def test_a_project_with_one_registered_event_has_a_one_bit_mask(tmp_path):
    lines = (PROJECT / "config" / "hooks.yaml").read_text().splitlines()
    keep = [l for l in lines if not l.startswith("  -") and not l.startswith("    ")]      # the comments and `hooks:`
    keep += ["  - event: room_exit", "    function: hook_room_exit"]
    project = copy_project(tmp_path, [])
    (project / "config" / "hooks.yaml").write_text("\n".join(keep) + "\n")
    code, _, err = build(project, tmp_path / "out", hooks=True)
    assert code == 0, err
    gen = tmp_path / "out" / "hook_demo-hooks" / "generated"
    assert "#define HOOK_MASK 0x0004u" in (gen / "hook_table.h").read_text()
    assert (gen / "hook_table.c").read_text().count("case HOOK_EVENT_") == 1 and "const uint16_t hook_mask = 0x0004;" in (gen / "hook_table.c").read_text()
    assert 0xC000 <= symbols(tmp_path / "out" / "hook_demo-hooks" / "hook_demo-hooks.lbl")["_hook_mask"]      # the mask is in the fixed bank
def test_a_hook_function_that_no_source_defines_is_a_config_error_naming_file_event_and_function(tmp_path):
    project = copy_project(tmp_path, [("function: hook_player_death", "function: gone_function")])
    for flags in ({"hooks": True}, {}):         # a build without --hooks checks the file too
        code, _, err = build(project, tmp_path / ("out" + str(len(flags))), **flags)
        assert code == 1
        assert 'config/hooks.yaml:20: hooks.player_death.function: expected a function that the hook sources define, found "gone_function" (not defined)' in err
def test_the_overrun_hook_of_part_d_builds_when_frame_update_names_it(tmp_path):
    project = copy_project(tmp_path, [("function: hook_frame_update", "function: hook_slow_frame")])
    code, _, err = build(project, tmp_path / "out", hooks=True)
    assert code == 0, err
    assert "hook_slow_frame(); break;" in (tmp_path / "out" / NAME / "generated" / "hook_table.c").read_text()
def test_the_banks_the_fixed_bank_the_ram_and_the_zero_page_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / f"{NAME}.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["STARTUP"] + s["LOWCODE"] + s["AUDIO"] <= 0x2000 - 6
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT - 11      # the 11 bytes of the Game_Hook scratch (ram-budget.md) still fit
    assert s["ZEROPAGE"] + s["TESTZP"] <= 254
def test_the_other_roms_keep_their_pins_and_have_none_of_the_hook_symbols(tmp_path):
    def check(project, flags, out, prefix):
        assert build(REPO_ROOT / "games" / project, tmp_path, **flags)[0] == 0
        assert sha(tmp_path / out / f"{out}.nes").startswith(prefix)
        assert not HOOK_SYMBOLS & set(symbols(tmp_path / out / f"{out}.lbl")), out
    check("hud_boss", {"hud": True, "boss": True}, "hud_boss-hud", HUD_BOSS_SHA256_PREFIX)
    check("boss_probe", {"boss": True}, "boss_probe-boss", BOSS_PROBE_SHA256_PREFIX)
    check("boss_sprites", {"boss_sprites": True}, "boss_sprites-bosssprites", BOSS_SPRITES_SHA256_PREFIX)
    check("arena", {"arena": True}, "arena-arena", ARENA_SHA256_PREFIX)
    check("tour", {"tour": True}, "tour-tour", TOUR_SHA256_PREFIX)
    check("sprite_demo", {"sprites": True}, "sprite_demo-sprites", SPRITES_SHA256_PREFIX)
    check("template", {"world": True}, "template-world", WORLD_PROBE_SHA256_PREFIX)
def test_the_enemy_site_of_enemy_defeated_in_combat_s_builds_and_links_in_the_combat_world_base(tmp_path):
    """Task 13.6 part C2: `--hooks --combat-world` on games/boss_world (the combat world ROM with the Boss and Items code, -D HOOKS) builds with combat.s's enemy_defeated site (hk_enemy_defeated)
    and a registered function, stays inside its banks and RAM (the 11 bytes of the Game_Hook scratch row still fit; 22 free). The Boss site of boss.c is not built in this base (BANK4 would overflow by 40 bytes)."""
    dest = tmp_path / "boss_world"
    shutil.copytree(REPO_ROOT / "games" / "boss_world", dest)
    (dest / "config" / "hooks.yaml").write_text("hooks:\n  - event: enemy_defeated\n    function: hook_enemy_defeated\n")
    (dest / "hooks").mkdir(exist_ok=True)
    (dest / "hooks" / "hooks.c").write_text('#include <stdint.h>\n#include "hooks.h"\n#pragma bss-name(push, "TESTBSS")\nuint8_t hook_last[2];\n#pragma bss-name(pop)\n'
                                            'void __fastcall__ hook_enemy_defeated(uint8_t slot, uint8_t archetype) { hook_last[0] = slot; hook_last[1] = archetype; }\n')
    code, _, err = build(dest, tmp_path / "out", hooks=True, combat_world=True)
    assert code == 0, err
    d = tmp_path / "out" / "boss_world-hooks"
    syms = symbols(d / "boss_world-hooks.lbl")
    assert {"_hook_call", "_hook_mask", "_hook_enemy_defeated"} <= set(syms)
    s = segment_sizes(d / "boss_world-hooks.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT - 11

"""Task 13.5 part D: the message demo ROM (`nesbuild build games/message_demo --message`: the --hud --boss-probe code base of games/hud_item with one Ability_Gate, a Boss title card and the generated
`message_text`, `-D MESSAGES`; `_gate_redraw` and its helpers of stream.s are in code bank 0 under -D MESSAGES, called from item.c in bank 6 through call_bank, because the code area of the fixed bank is full).
Checks: the ROM builds, two builds are byte-identical and match the pin, the generated text table and the gate and Boss code are linked, `_gate_redraw` is in code bank 0, the banks, the fixed bank, the RAM and the zero page
stay inside their areas, and every other ROM keeps its pin and has none of the new symbols. No emulator. Long tests: none."""
from __future__ import annotations
import io
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_boss_build import BOSS_PROBE_SHA256_PREFIX, BOSS_WORLD_SHA256_PREFIX, HUD_BOSS_SHA256_PREFIX
from test_boss_sprites_build import BOSS_SPRITES_SHA256_PREFIX
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
from test_sound_build import SOUND_SHA256_PREFIX, TOUR_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "message_demo"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the message ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
MESSAGE_SHA256_PREFIX = "0c9cd326"      # task 15 part B1 (stream.s group_rows: the page B ring slots of a Vertical_Scrolling Room pair from 13): was d686a8a0; task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 1a07d255; task 13A.12 part C2 (the redesigned HUD: weapon icon, two digit meter, PLAYER and BOSS labels, key icons; Engine parts B1 to B3, hud_table and hud.yaml of part A): was a6f5240c, now 1a07d255; task 13A.11 (the HUD message line removed from the Engine and the hud table): was 3b5a449b, now a6f5240c; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was 49580d6b, now 3b5a449b; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was caa4a90c, now 49580d6b; task 13A.3 (the Item effect upgrade_main_weapon: item.c, flow.c): was f9800d56, now caa4a90c; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was a332b6e3, now f9800d56; task 13A.1 (the Camera follows the Player on the centre, world.s): was fa6eb564, now a332b6e3; task 13.8 part C (set_area_banks in rload.c): was 845a2256, now fa6eb564; part B (area_chr_table in the fixed bank, nothing else changed): was 8fc213ac, now 845a2256; task 13.5 part F follow-up: was 042281c6 (cellar.json widened to 32 Metatile columns, Horizontal_Scrolling, for the scrolled-Room Message_Screen test). Part F: was 2490a7ac (part E): message.c and the generated message_text.s in code bank 4 (the Message_Screen), item.c and tour.c call it. Part E: was 017768c4 (part D); the locked_door message call (item.c, tour.c), the grant test action's gate_update and the gate wall of yard moved to column 9
NEW = {"msg_text_ptr", "msg_text_count"}
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("message")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, message=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "message_demo-message", root / "b" / "message_demo-message"
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "message_demo-message.nes") == sha(b / "message_demo-message.nes")
    assert sha(a / "message_demo-message.nes").startswith(MESSAGE_SHA256_PREFIX)
def test_the_text_table_the_gate_code_and_the_boss_code_are_linked(built):
    out = built[0]
    sym = symbols(out / "message_demo-message.lbl")
    assert {"msg_text_ptr", "msg_text_count", "_gate_redraw", "_gate_room", "_gate_update", "_boss_frame", "_boss_spawn", "_item_frame", "_hud_update", "_tour_run"} <= set(sym)
    assert 0x8000 <= sym["_gate_redraw"] < 0xA000          # in a switchable code bank (bank 0), not in the fixed bank
    assert (out / "generated" / "message_text.s").exists()
def test_the_banks_the_fixed_bank_the_ram_and_the_zero_page_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "message_demo-message.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["STARTUP"] + s["LOWCODE"] + s["AUDIO"] <= 0x2000 - 6
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert s["ZEROPAGE"] + s["TESTZP"] <= 254
def test_the_other_roms_keep_their_pins_and_have_none_of_the_new_symbols(tmp_path):
    def build(project, **flags):
        assert build_project(REPO_ROOT / "games" / project, tmp_path, out=io.StringIO(), err=io.StringIO(), **flags) == 0
    def check(out, prefix, absent):
        assert sha(tmp_path / out / f"{out}.nes").startswith(prefix)
        assert not absent & set(symbols(tmp_path / out / f"{out}.lbl")), out
    build("hud_boss", hud=True, boss=True)
    check("hud_boss-hud", HUD_BOSS_SHA256_PREFIX, NEW)
    build("boss_probe", boss=True)
    check("boss_probe-boss", BOSS_PROBE_SHA256_PREFIX, NEW)
    build("boss_world", combat_world=True, boss=True)
    check("boss_world-boss", BOSS_WORLD_SHA256_PREFIX, NEW)
    build("boss_sprites", boss_sprites=True)
    check("boss_sprites-bosssprites", BOSS_SPRITES_SHA256_PREFIX, NEW)
    build("arena", arena=True)
    check("arena-arena", ARENA_SHA256_PREFIX, NEW)
    build("sound_demo", sound=True)
    check("sound_demo-sound", SOUND_SHA256_PREFIX, NEW)
    build("tour", tour=True)
    check("tour-tour", TOUR_SHA256_PREFIX, NEW)

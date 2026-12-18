"""Task 13.1 part C1: the HUD demo ROM (`nesbuild build games/hud_demo --hud`, layout 2 since part G2: the tour code base with -D HUD, tour_run and playtest.c in code bank 4, the `hud` table of config/hud.yaml linked in
the fixed bank, decision 2 of docs/spec-proposals/hud-13-1.md). Checks: the ROM builds, two builds are byte-identical and match the pin, the bytes of the `hud_table` in the ROM equal `hud_table`
of hud.py, the banks, the fixed bank and the RAM stay inside their areas, the ROMs that the --hud build must not change keep their pins and have no `hud_table`, and games/hud_demo is what
build_tool/scripts/make_hud_demo.py writes. No emulator (test_harness/tests/test_hud_boot.py has the boot). Long tests: none."""
from __future__ import annotations
import hashlib
import io
import re
import subprocess
import sys
import pytest
from nesbuild.build import build_project, hash_tree
from nesbuild.hud import hud_table
from nesbuild.rom import HUD_FIXED_CODE_BYTES
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_combat_world_build import COMBAT_WORLD_SHA256_PREFIX, WORLD_PROBE_SHA256_PREFIX
from test_tour_build import PLAYTEST_SHA256, TEMPLATE_SHA256
PROJECT = REPO_ROOT / "games" / "hud_demo"
ARENA = REPO_ROOT / "games" / "arena"
COMBAT_WORLD = REPO_ROOT / "games" / "combat_world"
TEMPLATE = REPO_ROOT / "games" / "template"
MAKE_HUD_DEMO = REPO_ROOT / "build_tool" / "scripts" / "make_hud_demo.py"
RAM_LIMIT = 1152            # the bytes of DATA, BSS and TESTBSS that the tour and the arena tests allow
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the HUD demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
HUD_SHA256_PREFIX = "d66b7387"      # task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was cc5c5fa7, now d66b7387; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was dcd936f9, now cc5c5fa7; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was a0c90ecb, now dcd936f9; task 13A.1 (the Camera follows the Player on the centre, world.s): was a90e0471, now a0c90ecb; task 13.8 part C (set_area_banks in rload.c): was ccc56e70, now a90e0471; part B (area_chr_table in the fixed bank, nothing else changed): was cd05412c, now ccc56e70; saves removed: no battery, no PRG-RAM, and the player name drawing removed: was 35bd8cea, now cd05412c; crawl and water removed: was 671ab9d8, now 35bd8cea; task 13.1 part G2 (was eca92516 at part G): games/hud_demo is layout 2 (name and Health bar on row 2, meter and 1 by 1 icons on row 3), and `revive` calls wpn_death (tour.c, -D HUD; decision 31)
def segment_sizes(map_file) -> dict:
    text = map_file.read_text()
    return {m.group(1): int(m.group(4), 16) for m in re.finditer(r"^(\w+)\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+([0-9A-F]{6})\s+\d+$", text, re.M)}
def symbols(lbl_file) -> dict:
    return {m.group(2): int(m.group(1), 16) for m in re.finditer(r"^al ([0-9A-F]+) \.(\w+)$", lbl_file.read_text(), re.M)}
def sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("hud")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, hud=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "hud_demo-hud", root / "b" / "hud_demo-hud"
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "hud_demo-hud.nes") == sha(b / "hud_demo-hud.nes")
    assert sha(a / "hud_demo-hud.nes").startswith(HUD_SHA256_PREFIX)
def test_the_loop_is_the_tour_loop_in_code_bank_4_and_no_combat_code_is_linked(built):
    names = set(symbols(built[0] / "hud_demo-hud.lbl"))
    assert {"_tour_run", "_transition_frame", "_fade_begin", "_hud_table"} <= names
    assert {"_wpn_frame", "_wpn_select", "_wpn_try_fire", "_wpn_new_game", "_weapon_table", "_temp_weapon_table", "_hud_ceil"} <= names     # weapon.s and its tables are linked since part D
    assert {"_combat_frame", "_enemy_frame", "_wp_op", "_proj_update", "_enemy_table"}.isdisjoint(names)      # the combat code is not
    asm = (built[0] / "obj" / "tour.s").read_text()
    assert "_tour_draw_row3" not in asm and "_row3_init" not in asm                       # the diagnostic row 3 is not compiled into the --hud ROM
def test_the_hud_table_in_the_rom_is_the_hud_table_of_the_build_tool(built):
    out = built[0]
    sym = symbols(out / "hud_demo-hud.lbl")
    rom = (out / "hud_demo-hud.nes").read_bytes()
    from nesbuild.build import BuildContext, STAGES, run_stages
    ctx = BuildContext(project=PROJECT, out_dir=out / "front", hud=True, tour=True)
    assert run_stages(STAGES[:2], ctx, io.StringIO(), io.StringIO()) == 0                     # prepare and load: the models of the project
    want = hud_table(ctx.models)
    assert len(want) == 24 + 7 * 3 and want[0] == 0x0E and want[22] == 3                      # three elements (bit 0, the removed player name, is reserved and 0), three icons (Dynamite, Lasso, Boots)
    bank, address = sym["_hud_table_bank"], sym["_hud_table"]
    offset = 16 + bank * 8192 + (address & 0x1FFF)
    assert rom[offset:offset + len(want)] == want
    assert (out / "data" / "hud_table.bin").read_bytes() == want
def test_only_this_rom_has_the_hud_code_and_no_rom_has_the_player_name(built, tmp_path):
    sym = symbols(built[0] / "hud_demo-hud.lbl")
    assert {"_hud_update", "_hud_draw_all", "_hud_queue", "_hud_new_game", "_ph_max_health"} <= set(sym)
    assert {"_hud_name", "_hud_name_init"}.isdisjoint(sym)                                          # naming the Player was removed
    assert build_project(REPO_ROOT / "games" / "tour", tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    other = symbols(tmp_path / "tour-tour" / "tour-tour.lbl")
    assert {"_hud_update", "_hud_draw_all", "_ph_max_health", "_hud_name_init"}.isdisjoint(other)
def test_the_banks_the_fixed_bank_and_ram_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "hud_demo-hud.map")
    for bank in ("BANK0", "BANK2", "BANK4"):
        assert 0 < s[bank] <= 8192, bank
    assert 0 < s["BANK6"] <= 8192                                                               # part E: the item icon code is in code bank 6 (the $8000 window), which only this ROM, the arena and the combat world use
    assert s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= HUD_FIXED_CODE_BYTES
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert s["ZEROPAGE"] + s["TESTZP"] <= 256
def chr_tile(rom: bytes, tile: int) -> bytes:
    chr_start = 16 + rom[4] * 16384
    return rom[chr_start + tile * 16: chr_start + tile * 16 + 16]
def test_the_stripe_tiles_of_the_hud_rom_use_colours_2_and_3_only_and_the_other_roms_keep_colour_1(built, tmp_path):
    """Task 13.1 part E, decision 7: palette 3 colour 1 is the Weapon_Meter's flashing entry, so under -D HUD the red stripe Tile $7E is colour 2 (plane 0 clear, plane 1 set) and the white stripe $7F colour 3."""
    rom = (built[0] / "hud_demo-hud.nes").read_bytes()
    assert chr_tile(rom, 0x7E) == bytes(8) + b"\xff" * 8 and chr_tile(rom, 0x7F) == b"\xff" * 16
    assert build_project(REPO_ROOT / "games" / "tour", tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    tour = (tmp_path / "tour-tour" / "tour-tour.nes").read_bytes()
    assert chr_tile(tour, 0x7E) == b"\xff" * 8 + bytes(8)                                   # the tour keeps colour 1 for its red stripe
def test_the_demos_palette_3_colour_1_is_the_meters_normal_colour_and_the_flash_values_are_in_the_table(built):
    import yaml
    hud = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())
    meter = hud["elements"]["weapon_meter"]
    assert hud["palette"][0] == meter["normal_color"]                       # the Room load writes palette 3 from `palette`; the flash writes normal_color back at its end
    rom = (built[0] / "hud_demo-hud.nes").read_bytes()
    sym = symbols(built[0] / "hud_demo-hud.lbl")
    offset = 16 + sym["_hud_table_bank"] * 8192 + (sym["_hud_table"] & 0x1FFF)
    assert tuple(rom[offset + 12: offset + 17]) == (meter["normal_color"], meter["highlight_color"], 4, 30, 3)         # the defaults of R45.15 and R45.23
def test_the_hud_messages_of_text_yaml_are_in_code_bank_6_as_a_length_byte_and_font_tiles(built):
    """Task 13.1 part F: `hud_msg_count`, the table of addresses `hud_msg_ptr` and each string are read back from the ROM and compared with text.yaml (Tile = ASCII code - 32, a model of its own)."""
    import yaml
    out = built[0]
    sym = symbols(out / "hud_demo-hud.lbl")
    rom = (out / "hud_demo-hud.nes").read_bytes()
    want = list(yaml.safe_load((PROJECT / "config" / "text.yaml").read_text())["hud_messages"].values())
    assert [len(w) for w in want] == [11, 28]

    def at(address):                                                    # code bank 6 is the $8000 window
        assert 0x8000 <= address < 0xA000
        return 16 + 6 * 8192 + (address - 0x8000)
    assert rom[at(sym["hud_msg_count"])] == len(want)
    for i, text in enumerate(want):
        ptr = at(sym["hud_msg_ptr"] + 2 * i)
        address = rom[ptr] | rom[ptr + 1] << 8
        string = rom[at(address): at(address) + 1 + len(text)]
        assert string == bytes([len(text)] + [ord(c) - 32 for c in text])
    assert 0x8000 <= sym["_hud_msg_frame"] < 0xA000 and 0x8000 <= sym["hud_msg_ptr"] < 0xA000      # the code that draws them is in the same bank
    assert 0xC000 <= sym["_hud_message"] < 0xE000                       # the entry point that other code calls is in the fixed bank
def test_only_the_hud_rom_has_the_message_line(built, tmp_path):
    assert {"hud_msg_count", "hud_msg_ptr", "_hud_message", "_hud_msg_frame", "_hud_msgn"} <= set(symbols(built[0] / "hud_demo-hud.lbl"))
    assert build_project(REPO_ROOT / "games" / "tour", tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    other = symbols(tmp_path / "tour-tour" / "tour-tour.lbl")
    assert {"hud_msg_count", "hud_msg_ptr", "_hud_message", "_hud_msg_frame", "_hud_msgn", "_hud_mst"}.isdisjoint(other)
    assert not (tmp_path / "tour-tour" / "generated" / "hud_msgs.s").exists() and (built[0] / "generated" / "hud_msgs.s").is_file()
def test_the_hud_test_action_is_in_code_bank_4_so_that_the_fixed_code_area_has_room(built):
    s = segment_sizes(built[0] / "hud_demo-hud.map")
    used = s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"]
    assert used <= HUD_FIXED_CODE_BYTES - 100                           # 145 bytes free after part F (part E left 11)
def test_the_other_roms_keep_their_pins_and_have_no_hud_table(tmp_path):      # (the arena has one since task 13.1 part H: its own pin, its table and meter only)
    assert build_project(COMBAT_WORLD, tmp_path, combat_world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "combat_world-combatworld" / "combat_world-combatworld.nes").startswith(COMBAT_WORLD_SHA256_PREFIX)
    assert "_hud_table" not in symbols(tmp_path / "combat_world-combatworld" / "combat_world-combatworld.lbl")
    assert build_project(TEMPLATE, tmp_path, world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template-world" / "template-world.nes").startswith(WORLD_PROBE_SHA256_PREFIX)
    assert build_project(TEMPLATE, tmp_path, out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(TEMPLATE, tmp_path, playtest=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template" / "template.nes") == TEMPLATE_SHA256
    assert sha(tmp_path / "template-playtest" / "template-playtest.nes") == PLAYTEST_SHA256
    assert build_project(ARENA, tmp_path, arena=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "arena-arena" / "arena-arena.nes").startswith(ARENA_SHA256_PREFIX)
    arena = symbols(tmp_path / "arena-arena" / "arena-arena.lbl")      # task 13.1 part H: the arena has the `hud` table and the Weapon_Meter only (no name, Health bar, icons or message line)
    assert {"_hud_table", "_hud_update", "_hud_warn_hook"} <= set(arena) and {"_hud_name", "_hud_message", "_hud_msg_frame", "_hud_draw_all", "_hud_name_init"}.isdisjoint(arena)
def test_the_tour_rom_has_no_hud_table_and_its_diagnostic_rows(tmp_path):
    assert build_project(REPO_ROOT / "games" / "tour", tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    names = symbols(tmp_path / "tour-tour" / "tour-tour.lbl")
    assert "_hud_table" not in names and "_tour_draw_row3" in names and "_pt_draw_hud" in names
def test_games_hud_demo_is_what_the_script_writes(tmp_path):
    out = tmp_path / "hud_demo"
    subprocess.run([sys.executable, str(MAKE_HUD_DEMO), "--out", str(out)], check=True, capture_output=True, timeout=60)
    assert hash_tree(out) == hash_tree(PROJECT)
# ---- task 13.1 parts G and G2: layout 2 (the default) and the third Room
def test_layout_1_is_written_by_the_script_option_and_builds(built, tmp_path):
    """Part G2: games/hud_demo is layout 2; `make_hud_demo.py --layout 1` still writes the older layout, which loads, differs from the default in hud.yaml and hud.png only, and builds a ROM."""
    import yaml
    out = tmp_path / "hud_demo"
    subprocess.run([sys.executable, str(MAKE_HUD_DEMO), "--layout", "1", "--out", str(out)], check=True, capture_output=True, timeout=60)
    hud = yaml.safe_load((out / "config" / "hud.yaml").read_text())
    assert "player_name" not in hud["elements"] and (hud["elements"]["health_bar"]["y"], hud["elements"]["weapon_meter"]["y"]) == (3, 2)
    assert not (REPO_ROOT / "games" / "hud_demo_b").exists()
    for name in ("abilities.yaml", "areas.yaml", "connections.yaml", "physics.yaml", "projectiles.yaml", "starting_state.yaml", "weapons.yaml", "audio.yaml", "metatiles.yaml", "sprites.yaml", "text.yaml", "game.yaml"):
        assert (PROJECT / "config" / name).read_text() == (out / "config" / name).read_text(), name
    for name in ("yard", "annex", "cellar"):
        assert (PROJECT / "maps" / f"{name}.json").read_text() == (out / "maps" / f"{name}.json").read_text(), name
    assert (PROJECT / "config" / "hud.yaml").read_text() != (out / "config" / "hud.yaml").read_text()
    assert build_project(out, tmp_path / "build", hud=True, out=io.StringIO(), err=io.StringIO()) == 0
    layout1 = tmp_path / "build" / "hud_demo-hud" / "hud_demo-hud.nes"
    assert layout1.is_file() and sha(layout1) != sha(built[0] / "hud_demo-hud.nes")
def test_the_default_layout_is_layout_2_name_and_health_bar_on_row_2_and_the_meter_on_row_3():
    import yaml
    hud = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())
    assert "player_name" not in hud["elements"] and (hud["elements"]["health_bar"]["y"], hud["elements"]["weapon_meter"]["y"]) == (2, 3)
    assert hud["palette"][0] == hud["elements"]["weapon_meter"]["normal_color"]
def test_the_third_room_is_joined_to_the_yard_by_a_transition_scroll_and_the_door_is_a_fade():
    import yaml
    conn = yaml.safe_load((PROJECT / "config" / "connections.yaml").read_text())
    assert {(c["room"], c["doorway"], c["to_room"], c["to_doorway"]) for c in conn["connections"]} == {("yard", "east", "annex", "west"), ("annex", "west", "yard", "east")}
    assert {(d["room"], d["door"], d["to_room"]) for d in conn["doors"]} == {("yard", "gate", "cellar"), ("cellar", "gate", "yard")}
    areas = yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())["areas"]
    assert [a["rooms"] for a in areas] == [["yard", "annex"], ["cellar"]]               # yard and annex are one Area (a Transition_Scroll), the cellar another (the Door fades with the Area_Intro)

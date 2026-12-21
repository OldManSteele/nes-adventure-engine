"""Task 13.3 part E2: the boss sprite demo ROM (`nesbuild build games/boss_sprites --boss-sprites`: the --hud --boss-probe code base of games/hud_boss plus the OAM builder oam_build.s with its Bosses and drops and Items
categories, `-D BOSS_SPRITES`, and the generated `boss_sprite_table`). Checks: the ROM builds, two builds are byte-identical and match the pin, the builder, the Boss code, the Items code, `boss_sprite_table` and
`sprite_budget_table` are linked, the banks, the fixed bank, the RAM and the zero page stay inside their areas, every other ROM keeps its pin and has none of the new symbols, and games/boss_sprites is games/hud_boss
plus the listed changes. No emulator (test_harness/tests/test_sprites_boss_items.py has the draw tests). Long tests: none."""
from __future__ import annotations
import io
import pytest
import yaml
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_boss_build import BOSS_PROBE_SHA256_PREFIX, BOSS_WORLD_SHA256_PREFIX, HUD_BOSS_SHA256_PREFIX
from test_combat_world_build import COMBAT_WORLD_SHA256_PREFIX
from test_hud_build import HUD_SHA256_PREFIX, RAM_LIMIT, segment_sizes, sha, symbols
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "boss_sprites"
HUD_BOSS = REPO_ROOT / "games" / "hud_boss"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the boss sprite ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
BOSS_SPRITES_SHA256_PREFIX = "dd0b9a8e"      # task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 9226fedd; task 13A.12 part C2 (the redesigned HUD: weapon icon, two digit meter, PLAYER and BOSS labels, key icons; Engine parts B1 to B3, hud_table and hud.yaml of part A): was f214aa0e, now 9226fedd; task 13A.11 (the HUD message line removed from the Engine and the hud table): was 652174d8, now f214aa0e; task 13A.9 follow-up (crt0.s maps the Shared_Sprite_Bank as R2 in the -D SPRITES ROMs, as in the arena: the Player shows its art): was 27776c42, now 652174d8; task 13A.7 (the pickaxe, the flare, the sword and the spear removed, rapid_fire counts rounds, a melee start Main_Weapon; weapon_table, temp_weapon_table, Ability and text rows): was f262cad4, now 27776c42; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 6d875c32, now f262cad4; task 13A.3 part C (the lasso rope: oam_build.s, chr.s Tile $5E, the sprite_budget table): was 272868f0, now 6d875c32; task 13A.3 part A (the Item effect upgrade_main_weapon: item.c, flow.c): was 491d1902, now 272868f0; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was a480667d, now 491d1902; task 13A.1 (the Camera follows the Player on the centre, world.s): was 9cf4a09e, now a480667d; task 13.8 part C (set_area_banks in rload.c): was fe8fb6f4, now 9cf4a09e; part B (area_chr_table in the fixed bank, nothing else changed): was ac9a558c, now fe8fb6f4; Player flip in place after 13.5 (oam_build.s: the Player's left-facing Sprites at x + K - dx, decision 11): now ac9a558c; was e67e77ed. task 13.4 part E (tour.c: the Boss music consumer and sound_intro; the pin was left "PIN" in part D2): now e67e77ed; was ea6ef74a (part D2) and f696ebf8 before; task 13.4 part D2 (-D SOUND_EVENTS -D SOUND_JINGLES: the hooks in item.c and boss.c, the sound code, the audio.yaml events, four tracks, two more Items): was f696ebf8 (task 13.3 part E2, the first pin of the ROM), now ea6ef74a
NEW = {"_oam_build", "_bob_an", "_boss_sprite_table", "_sprite_budget_table"}
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("boss_sprites")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, boss_sprites=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "boss_sprites-bosssprites", root / "b" / "boss_sprites-bosssprites"
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "boss_sprites-bosssprites.nes") == sha(b / "boss_sprites-bosssprites.nes")
    assert sha(a / "boss_sprites-bosssprites.nes").startswith(BOSS_SPRITES_SHA256_PREFIX)
def test_the_builder_the_boss_and_item_code_and_the_tables_are_linked(built):
    out = built[0]
    sym = symbols(out / "boss_sprites-bosssprites.lbl")
    assert NEW | {"_oam_flicker_reset", "_oam_flicker", "_tour_run", "_hud_update", "_boss_frame", "_boss_spawn", "_item_frame", "_item_create", "_item_blink", "_item_table", "_boss_table"} <= set(sym)
    assert 0x8000 <= sym["_oam_build"] < 0xA000 and sym["_oam_flicker_reset"] >= 0xC000 and sym["_item_blink"] >= 0xC000      # the builder is in code bank 4 with tour_run; item_blink is in the fixed bank so that it can read it
    assert not {"_item_probe_op", "_cp_op", "_wp_op", "_os_n", "_os_x"} & set(sym)                            # no probe loop, and no test source of entities: the pools are the source
    rom = (out / "boss_sprites-bosssprites.nes").read_bytes()
    base = 16 + rom[4] * 16384 - 16384 - 0xC000
    assert rom[base + sym["_boss_sprite_table"]:][:2] == bytes([1, 0])          # colossus draws `giant` (Sprite_Definition 1), warden draws `foe` (0): the names sort foe, giant, hero, spark
    assert len(rom[base + sym["_sprite_budget_table"]:][:8]) == 8 and rom[base + sym["_sprite_budget_table"] + 7] == 1      # the defaults of R30.6, the Boss rotation exemption on (R30.15)
def test_the_banks_the_fixed_bank_the_ram_and_the_zero_page_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "boss_sprites-bosssprites.map")
    for bank in ("BANK0", "BANK2", "BANK4", "BANK6"):
        assert 0 < s[bank] <= 8192, bank
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert s["ZEROPAGE"] + s["TESTZP"] <= 254
def test_the_project_is_the_hud_boss_project_with_the_listed_changes():
    changed = {"config/game.yaml", "config/bosses.yaml", "config/items.yaml", "config/sprites.yaml", "config/audio.yaml", "audio/SOURCE.md", "audio/intro.txt", "maps/yard.json", "maps/cellar.json"}
    added_audio = {"item.txt", "extra_life.txt", "ability.txt", "boss_defeat.txt", "blocked.txt", "item_jingle.txt", "ability_jingle.txt", "boss_theme.txt"}      # task 13.4 parts D2 and E: the sound files (original, CC0)
    for sub in ("config", "maps", "graphics", "audio", "hooks"):
        names = sorted(p.name for p in (HUD_BOSS / sub).iterdir())
        assert sorted(set(names) | (added_audio if sub == "audio" else set())) == sorted(p.name for p in (PROJECT / sub).iterdir())
        for name in names:
            if f"{sub}/{name}" not in changed:
                assert (HUD_BOSS / sub / name).read_bytes() == (PROJECT / sub / name).read_bytes(), name
    bosses = yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"]
    assert {b["name"]: (b["archetype"], b["sprite"]) for b in bosses} == {"warden": ("Phase_Runner", "foe"), "colossus": ("Segmented", "giant")}
    assert "sprite_budget" not in (yaml.safe_load((PROJECT / "config" / "physics.yaml").read_text()) or {})      # the defaults of R30.1
def test_the_other_roms_keep_their_pins_and_have_none_of_the_new_symbols(tmp_path):
    def build(project, **flags):
        assert build_project(REPO_ROOT / "games" / project, tmp_path, out=io.StringIO(), err=io.StringIO(), **flags) == 0
    def check(out, prefix, absent):
        assert sha(tmp_path / out / f"{out}.nes").startswith(prefix)
        assert not absent & set(symbols(tmp_path / out / f"{out}.lbl")), out
    build("hud_boss", hud=True, boss=True)
    check("hud_boss-hud", HUD_BOSS_SHA256_PREFIX, NEW)                         # the same code base without the builder: item_a.s, item.c and tour.c are the same bytes
    build("boss_probe", boss=True)
    check("boss_probe-boss", BOSS_PROBE_SHA256_PREFIX, NEW)
    build("boss_world", combat_world=True, boss=True)
    check("boss_world-boss", BOSS_WORLD_SHA256_PREFIX, NEW)
    build("hud_demo", hud=True)
    check("hud_demo-hud", HUD_SHA256_PREFIX, NEW)
    build("combat_world", combat_world=True)
    check("combat_world-combatworld", COMBAT_WORLD_SHA256_PREFIX, NEW)
    build("sprite_demo", sprites=True)
    check("sprite_demo-sprites", SPRITES_SHA256_PREFIX, {"_bob_an", "_boss_sprite_table"})      # the sprite demo keeps its builder, its test source and its pin (oam_build.s is the same bytes without -D BOSS_SPRITES)
    build("arena", arena=True)
    check("arena-arena", ARENA_SHA256_PREFIX, {"_bob_an", "_boss_sprite_table"})

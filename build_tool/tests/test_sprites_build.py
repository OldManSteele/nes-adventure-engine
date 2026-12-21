"""Task 13.3 part C1: the sprite demo ROM (`nesbuild build games/sprite_demo --sprites`: the tour code base plus the generated `sprite_budget.s` and the OAM builder `oam_build.s` (the stub of part C1 until C2), decision 1 of
docs/spec-proposals/sprites-13-3.md). Checks: the ROM builds, two builds are byte-identical and match the pin, `sprite_budget_table` (8 bytes, the defaults) and `oam_build` are linked, the
banks, the fixed bank and the RAM stay inside their areas, the ROMs that the --sprites build must not change keep their pins and have neither symbol, and games/sprite_demo has the Rooms and
config of games/tour. No emulator (test_harness/tests/test_sprites_boot.py has the boot). Long tests: none."""
from __future__ import annotations
import io
import pytest
import yaml
from nesbuild.build import build_project
from nesbuild.codegen import sprite_budget
from nesbuild.rom import TOUR_FIXED_CODE_BYTES
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_combat_world_build import COMBAT_WORLD_SHA256_PREFIX, WORLD_PROBE_SHA256_PREFIX
from test_hud_build import HUD_SHA256_PREFIX, RAM_LIMIT, segment_sizes, sha, symbols
from test_tour_build import PLAYTEST_SHA256, TEMPLATE_SHA256
PROJECT = REPO_ROOT / "games" / "sprite_demo"
TOUR = REPO_ROOT / "games" / "tour"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the sprite demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
SPRITES_SHA256_PREFIX = "7137d6f5"      # task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 1d851c3a; task 13A.9 follow-up (crt0.s maps the Shared_Sprite_Bank as R2 in the -D SPRITES ROMs, as in the arena: the Player shows its art): was aca312eb, now 1d851c3a; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 49050a4c, now aca312eb; task 13A.3 part C (the lasso rope: oam_build.s, chr.s Tile $5E, the sprite_budget table): was eec08097, now 49050a4c; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 42297fd9, now eec08097; task 13A.1 (the Camera follows the Player on the centre, world.s): was 70101d63, now 42297fd9; task 13.8 part C (set_area_banks in rload.c): was 5a4533fb, now 70101d63; part B (area_chr_table in the fixed bank, nothing else changed): was 45a3bef5, now 5a4533fb; Player flip in place after 13.5 (oam_build.s: the Player's left-facing Sprites at x + K - dx, decision 11): now 45a3bef5; was 11324034. no Mars outside games/tour and the arena: both Areas play canyon (the Theme of spike_sample.txt), meadow.txt removed: was 40da2c41; task 13.3 part D: the Player drawn from its sprite_table entry by Player_State (walk, jump, fall, land, climb, hurt, death, attack), the invincibility flicker, six more Animations of the hero (a2598229, C3: the faster OAM builder (C2: 91d10d19), the OAM builder core (oam_build.s), the non-looping `jump` Animation of the hero, tour.c and rload.c under -D SPRITES (C1: ebb0f8e2, the stub))
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sprites")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, sprites=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "sprite_demo-sprites", root / "b" / "sprite_demo-sprites"
def test_the_rom_is_named_like_the_hud_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "sprite_demo-sprites.nes") == sha(b / "sprite_demo-sprites.nes")
    assert sha(a / "sprite_demo-sprites.nes").startswith(SPRITES_SHA256_PREFIX)
def test_the_tour_code_the_budget_table_and_the_builder_are_linked(built):
    out = built[0]
    sym = symbols(out / "sprite_demo-sprites.lbl")
    assert {"_tour_run", "_transition_frame", "_fade_begin", "_oam_build", "_oam_flicker_reset", "_oam_flicker", "_sprite_budget_table"} <= set(sym)
    assert {"_hud_table", "_wpn_frame", "_combat_frame", "_enemy_frame"}.isdisjoint(sym)            # the tour code base, no HUD and no combat code
    stub = (out / "obj" / "oam_build.o").read_bytes()
    assert (out / "generated" / "sprite_budget.s").is_file() and (out / "obj" / "sprite_budget.o").is_file() and stub
    rom = (out / "sprite_demo-sprites.nes").read_bytes()
    base = 16 + rom[4] * 16384 - 16384 - 0xC000                          # the $C000 bank is the second to last 8 KB bank of the PRG
    budget = [v for _, v in sprite_budget(yaml.safe_load((PROJECT / "config" / "physics.yaml").read_text()))]
    assert len(budget) == 7
    assert rom[base + sym["_sprite_budget_table"]:][:7] == bytes(budget)       # the defaults of R30.6 (the project's physics.yaml has no sprite_budget); byte 8 is the Boss rotation exemption
    assert 0x8000 <= sym["_oam_build"] < 0xA000 and sym["_oam_flicker_reset"] >= 0xC000      # the builder is in code bank 4 with tour_run, its counter reset in the fixed bank (room_load)
def test_the_project_has_no_sprite_budget_and_the_tours_rooms_and_config(built):
    assert "sprite_budget" not in (yaml.safe_load((PROJECT / "config" / "physics.yaml").read_text()) or {})
    for sub in ("config", "maps"):
        names = sorted(p.name for p in (TOUR / sub).iterdir())
        assert names == sorted(p.name for p in (PROJECT / sub).iterdir())
        for name in names:
            if name == "sprites.yaml":      # part C2: the hero has one more Animation, `jump`, which does not loop (the builder tests of R3.12); part D adds fall, land, climb, hurt, death and attack after it
                text = (PROJECT / sub / name).read_text()
                start = text.index("      - name: jump")
                assert text[:start] + text[text.index("  - name: spark"):] == (TOUR / sub / name).read_text()
            elif name == "areas.yaml":      # no Mars outside games/tour and the arena (test_third_party_fixtures.py): both Areas play canyon
                assert (TOUR / sub / name).read_text().replace("music: meadow", "music: canyon") == (PROJECT / sub / name).read_text()
            elif name == "audio.yaml":      # the tour's tracks without meadow (Mars); the flow songs are canyon
                tracks = yaml.safe_load((PROJECT / sub / name).read_text())
                assert [t["name"] for t in tracks["tracks"]] == ["canyon", "intro"] and tracks["title_music"] == "canyon"
            elif name != "game.yaml":
                assert (TOUR / sub / name).read_bytes() == (PROJECT / sub / name).read_bytes(), name
    assert not (PROJECT / "audio" / "meadow.txt").exists()
    assert (TOUR / "audio" / "canyon.txt").read_bytes() == (PROJECT / "audio" / "canyon.txt").read_bytes()
def test_the_banks_the_fixed_bank_and_ram_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "sprite_demo-sprites.map")
    for bank in ("BANK0", "BANK2", "BANK4"):
        assert 0 < s[bank] <= 8192, bank
    assert s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= TOUR_FIXED_CODE_BYTES
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert s["ZEROPAGE"] + s["TESTZP"] <= 256
def test_the_other_roms_keep_their_pins_and_have_no_builder(tmp_path):
    other = {"_oam_build", "_sprite_budget_table"}
    assert build_project(TOUR, tmp_path, tour=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert not other & set(symbols(tmp_path / "tour-tour" / "tour-tour.lbl"))
    assert build_project(REPO_ROOT / "games" / "hud_demo", tmp_path, hud=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "hud_demo-hud" / "hud_demo-hud.nes").startswith(HUD_SHA256_PREFIX)
    assert not other & set(symbols(tmp_path / "hud_demo-hud" / "hud_demo-hud.lbl"))
    assert build_project(REPO_ROOT / "games" / "combat_world", tmp_path, combat_world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "combat_world-combatworld" / "combat_world-combatworld.nes").startswith(COMBAT_WORLD_SHA256_PREFIX)
    assert build_project(REPO_ROOT / "games" / "template", tmp_path, world=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template-world" / "template-world.nes").startswith(WORLD_PROBE_SHA256_PREFIX)
    assert build_project(REPO_ROOT / "games" / "template", tmp_path, out=io.StringIO(), err=io.StringIO()) == 0
    assert build_project(REPO_ROOT / "games" / "template", tmp_path, playtest=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "template" / "template.nes") == TEMPLATE_SHA256
    assert sha(tmp_path / "template-playtest" / "template-playtest.nes") == PLAYTEST_SHA256
    assert build_project(REPO_ROOT / "games" / "arena", tmp_path, arena=True, out=io.StringIO(), err=io.StringIO()) == 0
    assert sha(tmp_path / "arena-arena" / "arena-arena.nes").startswith(ARENA_SHA256_PREFIX)

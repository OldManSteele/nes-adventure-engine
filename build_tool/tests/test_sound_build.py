"""Task 13.4 part C: the sound demo ROM (`nesbuild build games/sound_demo --sound`: the tour code base with `-D SOUND_EVENTS`, engine/src/sound.inc included by audio.s, the generated
audio_events.inc, decisions 1 and 4 of docs/spec-proposals/audio-13-4.md). Checks: the ROM builds, two builds are byte-identical and match the pin, the sound code is linked, the banks, the fixed bank
(the $E000 bank holds the sound code), the RAM and the zero page stay inside their areas, the ROMs that the --sound build must not change keep their pins and have none of the new symbols,
and games/sound_demo is games/tour plus the listed changes. No emulator (test_harness/tests/test_sound_events.py has the behaviour). Long tests: none."""
from __future__ import annotations
import io
import pytest
from nesbuild.build import build_project
from nesbuild.rom import TOUR_FIXED_CODE_BYTES
from nesbuild.tools import REPO_ROOT
from test_arena_build import ARENA_SHA256_PREFIX
from test_boss_build import BOSS_PROBE_SHA256_PREFIX
from test_combat_world_build import COMBAT_WORLD_SHA256_PREFIX
from test_hud_build import HUD_SHA256_PREFIX, RAM_LIMIT, segment_sizes, sha, symbols
from test_sprites_build import SPRITES_SHA256_PREFIX
PROJECT = REPO_ROOT / "games" / "sound_demo"
TOUR = REPO_ROOT / "games" / "tour"
# Pinned on purpose: any Engine or Build_Tool change that moves a byte of the sound demo ROM must update this (first 8 hex digits of the SHA-256, like the other pins).
SOUND_SHA256_PREFIX = "d5f5c134"      # task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 7b88a4c5; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was fe2736ce, now 7b88a4c5; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 05b426c4, now fe2736ce; task 13A.1 (the Camera follows the Player on the centre, world.s): was 4fc8df99, now 05b426c4; task 13.8 part C (set_area_banks in rload.c): was 7f0c6ee2, now 4fc8df99; part B (area_chr_table in the fixed bank, nothing else changed): was 7a2f906b, now 7f0c6ee2; task 13.4 part E (tour.c: the Boss music consumer, sound_intro and the SOUND_JINGLES test controls; the pin was not updated in that part): was d2ec76ee; part D1 (the SOUND_EVENT hooks of physics.s: damage and death; the demo has no weapons): was 2f0c1a58 (part C, the first pin of the ROM)
TOUR_SHA256_PREFIX = "52270ee8"      # task 13A.13 (area_chr_table 4 bytes per Area, the Tile_Animation tick): was 1119613c; task 13A.4 (iNES header: battery bit and 8 KB PRG-RAM, nothing else changed): was 43851500, now 1119613c; task 13A.2 (the Player aims forward or up only: weapon.s, proj.s, enemy_a.s, the projectile_table): was 3100dc40, now 43851500; task 13A.1 (the Camera follows the Player on the centre, world.s): was c5d63c5f, now 3100dc40; task 13.8 part C (set_area_banks in rload.c): was 36f12e4a, now c5d63c5f; part B (area_chr_table in the fixed bank, nothing else changed): was 0f7b490a, now 36f12e4a; the tour ROM (games/tour --tour), the same bytes before and after task 13.4 part C (all new code is under -D SOUND_EVENTS)
NEW = {"_sound_event", "_sound_jingle", "_sound_music", "_sound_frame", "_sound_stop", "sound_nmi", "snd_req", "snd_jt", "audio_event_effect", "audio_jingle_frames"}
JINGLES = NEW - {"_sound_event", "sound_nmi", "snd_req", "audio_event_effect", "audio_jingle_frames"}      # what only the --sound ROM (-D SOUND_JINGLES) has (the generated table audio_jingle_frames is in every ROM with events: 2 words per track)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound")
    for name in ("a", "b"):
        assert build_project(PROJECT, root / name, sound=True, out=io.StringIO(), err=io.StringIO()) == 0
    return root / "a" / "sound_demo-sound", root / "b" / "sound_demo-sound"
def test_the_rom_is_the_same_in_two_builds_and_matches_its_pin(built):
    a, b = built
    assert sha(a / "sound_demo-sound.nes") == sha(b / "sound_demo-sound.nes")
    assert sha(a / "sound_demo-sound.nes").startswith(SOUND_SHA256_PREFIX)
    assert (a / "generated" / "audio_events.inc").read_bytes() == (b / "generated" / "audio_events.inc").read_bytes()
def test_the_tour_code_the_sound_code_and_its_tables_are_linked(built):
    out = built[0]
    sym = symbols(out / "sound_demo-sound.lbl")
    assert NEW <= set(sym) and {"_tour_run", "_transition_frame", "_fade_begin", "_audio_init", "famistudio_sfx_ptr_hi"} <= set(sym)
    assert {"_hud_table", "_wpn_frame", "_combat_frame", "_enemy_frame", "_oam_build"}.isdisjoint(sym)       # the tour code base: no HUD, no combat, no OAM builder
    assert all(sym[n] >= 0xE000 for n in ("_sound_event", "_sound_jingle", "_sound_frame", "sound_nmi", "audio_event_effect", "audio_event_priority", "audio_jingle_frames"))   # the fixed $E000 bank, always mapped
    assert 0x8000 <= sym["_tour_run"] < 0xA000                                        # the loop is in code bank 4
    inc = (out / "generated" / "audio_events.inc").read_text()
    assert "AEV_COUNT = 12" in inc and "AUDIO_LOW_HEALTH_PERCENT = 25" in inc and "AUDIO_LOW_HEALTH_LOOP_FRAMES = 24" in inc
    assert (out / "generated" / "audio_events.h").is_file()
def test_the_banks_the_fixed_banks_the_ram_and_the_zero_page_stay_inside_their_areas(built):
    s = segment_sizes(built[0] / "sound_demo-sound.map")
    for bank in ("BANK0", "BANK2", "BANK4"):
        assert 0 < s[bank] <= 8192, bank
    assert s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= TOUR_FIXED_CODE_BYTES
    assert s["GDFIX"] + s["CODE"] + s["RODATA"] + s["TESTCODE"] + s["TESTRODATA"] <= 0x2000
    assert s["STARTUP"] + s["LOWCODE"] + s["AUDIO"] <= 0x1FFA                  # the $E000 bank: startup, bank switching, the Sound_Engine and the sound code
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert s["ZEROPAGE"] + s["TESTZP"] <= 254
def test_the_project_is_the_tour_with_the_listed_changes():
    changed = {"config/game.yaml", "config/areas.yaml", "config/audio.yaml"}
    for sub in ("config", "maps", "graphics", "hooks"):
        names = sorted(p.name for p in (TOUR / sub).iterdir())
        assert names == sorted(p.name for p in (PROJECT / sub).iterdir())
        for name in names:
            if f"{sub}/{name}" not in changed:
                assert (TOUR / sub / name).read_bytes() == (PROJECT / sub / name).read_bytes(), name
    assert (TOUR / "config" / "areas.yaml").read_text().replace("music: meadow", "music: canyon") == (PROJECT / "config" / "areas.yaml").read_text()      # canyon in both Areas: Mars stays in games/tour and the arena
    assert (TOUR / "audio" / "canyon.txt").read_bytes() == (PROJECT / "audio" / "canyon.txt").read_bytes()
    assert not (PROJECT / "audio" / "meadow.txt").exists()
def test_the_other_roms_keep_their_pins_and_have_none_of_the_new_symbols(tmp_path):
    def build(project, **flags):
        assert build_project(REPO_ROOT / "games" / project, tmp_path, out=io.StringIO(), err=io.StringIO(), **flags) == 0
    def check(out, prefix, absent=NEW):
        assert sha(tmp_path / out / f"{out}.nes").startswith(prefix)
        assert not absent & set(symbols(tmp_path / out / f"{out}.lbl")), out
    build("tour", tour=True)
    check("tour-tour", TOUR_SHA256_PREFIX)
    build("sprite_demo", sprites=True)
    check("sprite_demo-sprites", SPRITES_SHA256_PREFIX)
    build("hud_demo", hud=True)
    check("hud_demo-hud", HUD_SHA256_PREFIX)
    build("arena", arena=True)
    check("arena-arena", ARENA_SHA256_PREFIX, absent=JINGLES)      # task 13.4 part D1: the arena has the event half of the sound code (SOUND_EVENTS, no SOUND_JINGLES), not the jingles, the second stream or the low-health loop
    assert {"_sound_event", "sound_nmi", "snd_req", "audio_event_effect"} <= set(symbols(tmp_path / "arena-arena" / "arena-arena.lbl"))
    build("combat_world", combat_world=True)
    check("combat_world-combatworld", COMBAT_WORLD_SHA256_PREFIX)
    build("boss_probe", boss=True)
    check("boss_probe-boss", BOSS_PROBE_SHA256_PREFIX)

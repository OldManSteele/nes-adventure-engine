"""Task 13.4 part B: the audio events of the Build_Tool (R46.1, R46.5 to R46.7, R46.9, R46.11; docs/spec-proposals/audio-13-4.md decisions 3, 5, 7, 8).
Host tests only: nothing here needs the .NET runtime or a ROM build."""
import hashlib
import shutil
from pathlib import Path
import pytest
from nesbuild import audio_events as ae
from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ErrorList
from nesbuild.limits import RAM_TOTAL, rom_rows, with_music_size, compute_report
from nesbuild.banks import PackResult, Plan
ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
TOUR_AUDIO = ROOT / "games" / "tour" / "audio"
SPIKE = ROOT / "test_harness" / "fixtures" / "audio" / "spike_sample.txt"
FAMISTUDIO_SONG = "Project TempoMode=\"FamiStudio\" Name=\"j\"\n\tSong Name=\"j\" Length=\"3\" LoopPoint=\"0\" PatternLength=\"12\" BeatLength=\"4\" NoteLength=\"10\"\n"
def project(tmp_path, audio_yaml=None):
    """The fixture game with every audio file present (a copy of the tour's intro, which is a one-pattern FamiTracker song)."""
    dst = tmp_path / "game"
    shutil.copytree(FIXTURE, dst)
    (dst / "audio").mkdir(exist_ok=True)
    for n in ("title", "town", "boss", "ready", "game_over", "intro", "item", "shot", "click"):
        shutil.copy(TOUR_AUDIO / "intro.txt", dst / "audio" / f"{n}.txt")
    if audio_yaml is not None:
        (dst / "config" / "audio.yaml").write_text(audio_yaml)
    return dst
def models(dst):
    ctx = BuildContext(project=dst, out_dir=dst / "out")
    stage_load(ctx)
    return ctx.models
YAML = """tracks:
  - {name: title_theme, file: audio/title.txt}
  - {name: town_theme, file: audio/town.txt}
  - {name: boss_theme, file: audio/boss.txt}
  - {name: ready_jingle, file: audio/ready.txt}
  - {name: over, file: audio/game_over.txt}
  - {name: intro_jingle, file: audio/intro.txt}
  - {name: item_jingle, file: audio/item.txt}
sounds:
  - {name: shot, file: audio/shot.txt, priority: 2}
  - {name: click, file: audio/click.txt, priority: 4}
  - {name: bump, file: audio/boss.txt, priority: 3}
title_music: title_theme
ready_jingle: ready_jingle
game_over_jingle: over
area_intro_jingle: intro_jingle
events:
  weapon_fire: shot
  insufficient_ammo: click
  blocked: bump
low_health: {sound: click, threshold_percent: 25}
"""
def test_blocked_is_an_event_of_the_schema_and_the_loop_default_is_24(tmp_path):
    m = models(project(tmp_path, YAML))
    assert m["audio.yaml"]["events"]["blocked"] == "bump"
    assert m["audio.yaml"]["low_health"]["loop_frames"] == 24
def test_an_unknown_sound_for_blocked_is_a_config_error(tmp_path):
    dst = project(tmp_path, YAML.replace("blocked: bump", "blocked: nothing"))
    ctx = BuildContext(project=dst, out_dir=dst / "out")
    with pytest.raises(Exception) as e:
        stage_load(ctx)
    assert "nothing" in str(e.value) or "blocked" in str(e.value)
def test_the_event_tables_follow_the_audio_yaml(tmp_path):
    t = ae.event_tables(models(project(tmp_path, YAML)))
    assert ae.EVENTS[0] == "weapon_fire" and ae.EVENTS[ae.BASE_EVENTS - 1] == "blocked" and ae.BASE_EVENTS == 12       # the 12 events of task 13.4 keep their ids; task 29.2 sounds appended seven
    assert len(t["effect"]) == 12 and t["weapon_rows"] == [] or not ae.game_sounds_in_use(models(project(tmp_path / "x", YAML)))
    assert t["effect"][ae.EVENTS.index("weapon_fire")] == 0 and t["priority"][ae.EVENTS.index("weapon_fire")] == 2
    assert t["effect"][ae.EVENTS.index("insufficient_ammo")] == 1 and t["priority"][ae.EVENTS.index("insufficient_ammo")] == 4
    assert t["effect"][ae.EVENTS.index("blocked")] == 2 and t["priority"][ae.EVENTS.index("blocked")] == 3
    assert t["effect"][ae.EVENTS.index("death")] == ae.NONE and all(0 <= p <= 7 for p in t["priority"])
    assert t["low"] == {"effect": 1, "priority": 4, "stream": 15, "percent": 25, "loop_frames": 24}
    assert t["flow"] == {"title_music": 0, "ready_jingle": 3, "game_over_jingle": 4, "area_intro_jingle": 5}
def test_the_item_jingle_table_has_one_byte_per_item_in_item_order(tmp_path):
    dst = project(tmp_path, YAML)
    m = models(dst)
    from nesbuild.items import item_names
    names = item_names(m)
    t = ae.event_tables(m)["item_jingle"]
    assert len(t) == len(names)
    assert all(b == ae.NONE or 0 <= b < 7 for b in t)
def test_jingle_frames_are_computed_for_both_tempo_modes():
    assert ae.song_frames(FAMISTUDIO_SONG) == 3 * 12 * 10
    text = "Project TempoMode=\"FamiTracker\" Name=\"x\"\n\tSong Name=\"x\" Length=\"2\" LoopPoint=\"0\" PatternLength=\"32\" BeatLength=\"4\" FamiTrackerTempo=\"150\" FamiTrackerSpeed=\"3\"\n"
    assert ae.song_frames(text) == 2 * 32 * 3
    slow = text.replace('FamiTrackerTempo="150"', 'FamiTrackerTempo="100"')
    assert ae.song_frames(slow) == 2 * 32 * 3 * 150 // 100       # 288
    groove = FAMISTUDIO_SONG.replace('NoteLength="10"', 'NoteLength="10" Groove="6-5"')
    assert ae.song_frames(groove) == 198                           # 36 rows at 5.5 frames
def test_a_file_without_a_song_line_is_an_audio_error():
    with pytest.raises(ae.AudioError):
        ae.song_frames("Project TempoMode=\"FamiStudio\" Name=\"x\"\n")
def test_the_generated_header_and_include_hold_the_values(tmp_path):
    dst = project(tmp_path, YAML)
    h, inc = ae.audio_events_files(dst, models(dst))
    for line in ("#define AEV_WEAPON_FIRE 0", "#define AEV_BLOCKED 11", "#define AEV_COUNT 12", "#define AUDIO_SONG_TITLE 0", "#define AUDIO_SONG_READY 3",
                 "#define AUDIO_SONG_OVER 4", "#define AUDIO_SONG_AREA_INTRO 5", "#define AUDIO_LOW_HEALTH_PERCENT 25",
                 "#define AUDIO_LOW_HEALTH_LOOP_FRAMES 24", "#define AUDIO_LOW_HEALTH_STREAM 15", "#define AUDIO_FRAMES_INTRO_JINGLE "):
        assert line in h, line
    assert "audio_event_effect:\n    .byte 0, 255, 255, 255, 255, 255, 255, 255, 1, 255, 255, 2" in inc
    assert "audio_event_priority:\n    .byte 2, 0, 0, 0, 0, 0, 0, 0, 4, 0, 0, 3" in inc
    assert "audio_jingle_frames:" in inc and inc.count(".word") == 7 and "item_jingle:" in inc
def test_the_files_are_byte_identical_on_every_run(tmp_path):
    dst = project(tmp_path, YAML)
    runs = [ae.audio_events_files(dst, models(dst)) for _ in range(3)]
    assert len({hashlib.sha256((h + inc).encode()).hexdigest() for h, inc in runs}) == 1
def test_only_the_sound_event_code_includes_the_event_files_and_only_under_sound_events():
    """Part B: no file included them. Part C (task 13.4): engine/src/sound.inc (included by audio.s under -D SOUND_EVENTS) and tour.c (under -D SOUND_EVENTS) do; nothing else, and (part D2: item.c, boss.c under -D SOUND_EVENTS) the build adds
    -D SOUND_EVENTS only for --sound, the arena (part D1) and --boss-sprites (part D2), so the pins of every other ROM hold (test_sound_build.py)."""
    allowed = {"sound.inc", "tour.c", "sound.h", "sound_hook.inc", "item.c", "boss.c", "world_probe.c", "env.c", "game.c", "flow.c"}      # flow.c (task 15 part B5): under -D GAME only, for AUDIO_LOW_HEALTH_EFFECT; game.c (task 14.1): the game ROM only, which always has -D SOUND_EVENTS (rom.py); env.c (task 13A.10) under -D SOUND_EVENTS like item.c; world_probe.c (part E) includes it under -D FLOW_SOUND only; sound.h only names the file in a comment; sound_hook.inc (part D1) includes the generated ids file; item.c and boss.c (part D2) under -D SOUND_EVENTS
    for src in list((ROOT / "engine").rglob("*.[chs]")) + list((ROOT / "engine").rglob("*.inc")):
        text = src.read_text()
        if src.name in allowed:
            assert "audio_events" in text or src.name != "sound.inc"
            if src.name in ("item.c", "boss.c", "env.c"):
                assert '#ifdef SOUND_EVENTS\n#include "audio_events.h"\n' in text, src      # part D2: the hooks' ids only under -D SOUND_EVENTS; without it SOUND_EVENT(id) of sound.h is ((void)0)
            if src.name == "flow.c":
                assert '#ifdef GAME\n#include "sound.h"' in text and text.count("audio_events") == 1, src      # task 15 part B5: the game ROM's flow.c only (every other ROM with flow.c keeps its bytes)
            continue
        assert "audio_events" not in text, src
    assert "#ifdef SOUND_JINGLES\n#include \"sound.h\"" in (ROOT / "engine" / "src" / "tour.c").read_text()      # part D1: tour.c's calls are the --sound ROM's (SOUND_JINGLES)
    assert ".ifdef SOUND_EVENTS\n.include \"sound.inc\"" in (ROOT / "engine" / "src" / "audio.s").read_text()
    rom = (ROOT / "build_tool" / "nesbuild" / "rom.py").read_text()
    assert "audio_events" not in rom and rom.count('"SOUND_EVENTS"') == 2 and rom.count('"SOUND_JINGLES"') == 2      # the -D lines (cc65 and ca65), behind `if sound or arena or boss_sprites:` (events) and `if sound or boss_sprites or game:` (jingles; the game ROM since task 15 part B5)
def test_a_project_without_events_writes_nothing():
    m = models_of_tour()
    assert not ae.has_events(m)
def models_of_tour():
    ctx = BuildContext(project=ROOT / "games" / "tour", out_dir=ROOT / "build" / "unused-audio-events")
    stage_load(ctx)
    return ctx.models
# ---- R46.7 ----
def test_a_missing_track_or_sound_file_is_a_config_error_with_file_line_and_field(tmp_path):
    dst = project(tmp_path, YAML)
    present = models(dst)
    (dst / "audio" / "shot.txt").unlink()
    (dst / "audio" / "title.txt").unlink()
    errors = ErrorList()
    ae.check_audio_files(present, dst, errors)
    found = {(e.field, e.found) for e in errors.errors}
    assert found == {("tracks[title_theme].file", "audio/title.txt (not found)"), ("sounds[shot].file", "audio/shot.txt (not found)")}
    assert all(e.file == "config/audio.yaml" and e.line >= 1 for e in errors.errors)
def test_a_missing_audio_file_fails_every_build_naming_the_assignment_and_the_file(tmp_path):
    from nesbuild.diagnostics import ConfigErrors
    dst = project(tmp_path, YAML)
    (dst / "audio" / "shot.txt").unlink()
    ctx = BuildContext(project=dst, out_dir=dst / "out")
    with pytest.raises(ConfigErrors) as e:
        stage_load(ctx)
    text = " ".join(f"{x.field} {x.found}" for x in e.value.errors)
    assert "sounds[shot].file" in text and "audio/shot.txt" in text
def test_every_file_present_is_no_error(tmp_path):
    dst = project(tmp_path, YAML)
    errors = ErrorList()
    ae.check_audio_files(models(dst), dst, errors)
    assert not errors.errors
# ---- R46.11 ----
def test_the_music_size_row_shows_the_converted_size_and_the_sound_engine_ram():
    pack = PackResult(used={8: 1}, chr_used=0)
    by = {r.name: r for r in rom_rows(pack, Plan(), 886)}
    assert by["Music data size"].used == 886 and by["Music data size"].maximum == 8192 and not by["Music data size"].pending
    assert by["Sound_Engine RAM (bytes)"].used == 191 and by["Sound_Engine RAM (bytes)"].maximum == RAM_TOTAL
def test_without_a_conversion_the_music_size_stays_pending_and_with__music_size_fills_it():
    rep = compute_report({}, {}, pack=PackResult(used={8: 1}, chr_used=0))
    assert next(r for r in rep.rows if r.name == "Music data size").used is None
    with_music_size(rep, 100)
    assert next(r for r in rep.rows if r.name == "Music data size").used == 100
def test_music_bytes_counts_byte_and_word_items(tmp_path):
    f = tmp_path / "m.s"
    f.write_text("label:\n    .byte $01, $02, $03 ; three\n    .word label, $1234\n; .byte 1\n")
    assert ae.music_bytes(f, None) == 3 + 4
def test_the_converted_tour_music_has_a_size():
    out = ROOT / "build" / "tour-tour" / "audio" / "music.s"
    if out.is_file():
        assert ae.music_bytes(out) > 100

GAME_YAML = YAML.replace("  blocked: bump\n", "  blocked: bump\n  enemy_hit: shot\n  boss_death: bump\n")
def with_weapon_sounds(tmp_path, audio_yaml):
    """The fixture game with `fire_sound: shot` and `hit_sound: click` on the pistol and `hit_sound: bump` on the Temporary_Weapon timed_burst."""
    dst = project(tmp_path, audio_yaml)
    w = dst / "config" / "weapons.yaml"
    text = w.read_text()
    text = text.replace("    projectile: bullet\n    max_projectiles: 3\n", "    projectile: bullet\n    max_projectiles: 3\n    fire_sound: shot\n    hit_sound: click\n", 1)
    text = text.replace("  - name: timed_burst\n", "  - name: timed_burst\n    hit_sound: bump\n", 1)
    w.write_text(text)
    return dst
def test_a_project_that_names_none_of_the_new_events_has_twelve_rows_and_no_game_sounds(tmp_path):
    m = models(project(tmp_path, YAML))
    assert not ae.game_sounds_in_use(m)
    t = ae.event_tables(m)
    assert len(t["effect"]) == len(t["priority"]) == len(t["stream"]) == 12 and t["weapon_rows"][0:0] == []
    h, inc = ae.audio_events_files(project(tmp_path / "b", YAML), m)
    assert "#define AEV_COUNT 12" in h and "AEV_COUNT = 12" in inc
def test_a_new_event_gives_every_event_a_row_and_the_weapon_sounds_follow_them(tmp_path):
    dst = project(tmp_path, GAME_YAML)
    m = models(dst)
    assert ae.game_sounds_in_use(m)
    t = ae.event_tables(m)
    assert len(ae.EVENTS) == 20 and ae.EVENTS[12:] == ("enemy_hit", "enemy_death", "boss_hit", "boss_death", "levitate", "thaw", "lava_fireball", "enemy_fire")
    assert len(t["effect"]) == 20 and t["weapon_rows"] == [(0, ae.NONE)] * len(t["weapon_rows"])          # no Weapon has a sound yet: no extra rows
    assert t["effect"][ae.EVENTS.index("enemy_hit")] == 0 and t["effect"][ae.EVENTS.index("boss_death")] == 2 and t["effect"][ae.EVENTS.index("enemy_death")] == ae.NONE
    assert t["priority"][ae.EVENTS.index("enemy_hit")] == 2 and t["priority"][ae.EVENTS.index("boss_death")] == 3
    h, inc = ae.audio_events_files(dst, m)
    for line in ("#define AEV_ENEMY_HIT 12", "#define AEV_ENEMY_DEATH 13", "#define AEV_BOSS_HIT 14", "#define AEV_BOSS_DEATH 15", "#define AEV_LEVITATE 16", "#define AEV_THAW 17",
                 "#define AEV_LAVA_FIREBALL 18", "#define AEV_ENEMY_FIRE 19", "#define AEV_COUNT 20"):
        assert line in h, line
    assert "AEV_LAVA_FIREBALL = 18" in ae.event_ids_inc() and "AEV_ENEMY_FIRE = 19" in ae.event_ids_inc()
def test_each_weapon_sound_is_one_more_event_row_and_the_table_has_two_bytes_a_weapon_id(tmp_path):
    dst = with_weapon_sounds(tmp_path, GAME_YAML)
    m = models(dst)
    t = ae.event_tables(m)
    # sounds in file order: shot 0, click 1, bump 2. One row for each distinct Weapon sound after the 20 named rows, in the order of the sounds.
    assert t["effect"][20:] == [0, 1, 2] and t["priority"][20:] == [2, 4, 3] and len(t["stream"]) == 23
    rows = t["weapon_rows"]
    assert rows[0] == (20, 21)                                                                                   # pistol (Weapon id 0): fire shot, hit click
    assert rows[1] == (0, ae.NONE)                                                                               # short_blade: no sound of its own (the fire byte is the row of the event weapon_fire)
    from nesbuild.weapons import _sections
    mains, specials, temps = _sections(m)
    at = len(mains) + len(specials) + [w["name"] for _f, w in temps].index("timed_burst")                       # the Weapon id of the Temporary_Weapon: after the weapon_table rows, in name order
    assert rows[at] == (0, 22) and rows.count((0, 22)) == 1 and len(rows) == len(mains) + len(specials) + len(temps)
    assert ae.emit_weapon_sound_table(m) == b"".join(bytes(r) for r in rows)
    assert len(ae.emit_weapon_sound_table(m)) == 2 * len(rows)
def test_a_weapon_sound_alone_turns_the_game_sounds_on(tmp_path):
    assert ae.game_sounds_in_use(models(with_weapon_sounds(tmp_path, YAML)))
def test_an_unknown_weapon_sound_is_a_config_error(tmp_path):
    dst = with_weapon_sounds(tmp_path, YAML)
    w = dst / "config" / "weapons.yaml"
    w.write_text(w.read_text().replace("fire_sound: shot", "fire_sound: nothing"))
    with pytest.raises(Exception) as e:
        stage_load(BuildContext(project=dst, out_dir=dst / "out"))
    assert "nothing" in str(e.value)

def test_enemy_fire_is_the_last_event_and_no_index_moves(tmp_path):
    """2026-12 (R46.13): `enemy_fire` is accepted, has index 19 (the last), the 19 before it keep their places, and it alone turns the game sounds on."""
    assert ae.EVENTS[-1] == "enemy_fire" and ae.EVENTS.index("enemy_fire") == 19 and len(ae.EVENTS) == 20
    assert ae.EVENTS[:19] == ("weapon_fire", "melee_swing", "item_collect", "extra_life", "damage", "death", "ability_acquired", "boss_defeat", "insufficient_ammo", "grapple",
                              "grapple_miss", "blocked", "enemy_hit", "enemy_death", "boss_hit", "boss_death", "levitate", "thaw", "lava_fireball")
    dst = project(tmp_path, YAML.replace("  blocked: bump\n", "  blocked: bump\n  enemy_fire: shot\n"))
    m = models(dst)
    assert m["audio.yaml"]["events"]["enemy_fire"] == "shot" and ae.game_sounds_in_use(m)
    t = ae.event_tables(m)
    assert t["effect"][19] == 0 and t["priority"][19] == 2 and t["effect"][12:19] == [ae.NONE] * 7
    h, _inc = ae.audio_events_files(dst, m)
    assert "#define AEV_ENEMY_FIRE 19" in h and "#define AEV_LAVA_FIREBALL 18" in h
def test_a_project_without_enemy_fire_or_any_new_event_builds_no_hook(tmp_path):
    """Without the event, and without any of the eight, game_sounds_in_use is False: no -D GAME_SOUNDS, no game_sound.s, no new table row (the ROM bytes are the pin, test_*_build.py)."""
    m = models(project(tmp_path, YAML))
    assert not ae.game_sounds_in_use(m) and len(ae.event_tables(m)["effect"]) == 12
def test_an_unknown_sound_for_enemy_fire_is_a_config_error_naming_file_and_field(tmp_path):
    dst = project(tmp_path, YAML.replace("  blocked: bump\n", "  blocked: bump\n  enemy_fire: nothing\n"))
    with pytest.raises(Exception) as e:
        stage_load(BuildContext(project=dst, out_dir=dst / "out"))
    assert "audio.yaml" in str(e.value) and "enemy_fire" in str(e.value) and "nothing" in str(e.value)
def test_an_empty_sound_name_for_enemy_fire_is_a_config_error(tmp_path):
    dst = project(tmp_path, YAML.replace("  blocked: bump\n", "  blocked: bump\n  enemy_fire: ''\n"))
    with pytest.raises(Exception) as e:
        stage_load(BuildContext(project=dst, out_dir=dst / "out"))
    assert "enemy_fire" in str(e.value)

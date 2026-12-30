"""Task 13.4 part C: the sound events of the --sound ROM (`nesbuild build games/sound_demo --sound`, -D SOUND_EVENTS; docs/spec-proposals/audio-13-4.md decisions 1, 2, 4, 7, 8).
The harness writes the test hooks of tour.c (snd_test_ev, snd_test_ev2, snd_test_jingle), which make the main loop call the real sound_event and sound_jingle, and reads what the ROM does:
every famistudio_sfx_play and famistudio_music_play call (frame, effect, stream, song), the stream state of FamiStudio (famistudio_sfx_ptr_hi) and the APU writes. Expected values come from
audio.yaml (priorities, thresholds), the generated audio_events.h (event ids, jingle frames) and DR9 (3,700 cycles), not from an earlier run.
  * priority (R46.9): a higher priority wins, an equal or lower one is dropped, against the effect that plays and against a request of the same frame; an idle stream takes anything;
  * the event ids and the tables of the ROM are those of audio.yaml (generated audio_events.h and .inc);
  * a jingle replaces the music and the Area song restarts from its start after exactly the computed frames (decision 2); a new music request or a stop ends the count;
  * AUDIO_STOP_MUSIC stops the music (decision 4);
  * low health (R46.6, decision 7): the loop starts below the threshold percent of the maximum Health, restarts every 24 frames on stream 1, leaves the triangle alone and stops on recovery;
  * the Sound_Engine tick, the sound code of the NMI included, is under 3,700 cycles with the events and the low-health loop busy, with the music and with each jingle.
Long tests: none (each run is under a minute or two)."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "sound_demo"
emulator = pytest.mark.emulator
SONG_LIMIT = 3700                      # DR9, nesbuild.limits.SONG_UPDATE_LIMIT
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
EVENTS = ("weapon_fire", "melee_swing", "item_collect", "extra_life", "damage", "death", "ability_acquired", "boss_defeat", "insufficient_ammo", "grapple", "grapple_miss", "blocked")
SOUNDS = [s["name"] for s in AUDIO["sounds"]]
TRACKS = [t["name"] for t in AUDIO["tracks"]]
def lua(name, prefix=""):
    return prefix + (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_events")
    assert build_project(PROJECT, root / "build", sound=True) == 0
    out = root / "build" / "sound_demo-sound"
    return out, out / "sound_demo-sound.nes", load_symbols(out / "sound_demo-sound.lbl")
def header(out):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}
def constants(out, scene, **extra):
    h = header(out)
    ev = ", ".join(f"{e} = {h['AEV_' + e.upper()]}" for e in EVENTS)
    lines = [f"SCENE = '{scene}'", f"EV = {{ {ev} }}", f"MAX_HEALTH = {yaml.safe_load((PROJECT / 'config' / 'starting_state.yaml').read_text())['max_health']}",
             f"AREA = {h['AUDIO_SONG_CANYON']}"]
    lines += [f"{k} = {v}" for k, v in extra.items()]
    return "\n".join(lines) + "\n"
def run(built, scene, timeout=120, **extra):
    out, rom, sym = built
    result = run_rom(rom, sym, lua("apu_log.lua") + constants(out, scene, **extra) + lua("sound_events.lua"), timeout_s=timeout, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def plays(text):
    return [tuple(int(v) for v in re.split("[@:]", item)) for item in text.split(",") if item]
# ---- the tables
def test_the_event_ids_and_tables_are_those_of_audio_yaml(built):
    out, rom, sym = built
    h = header(out)
    assert [h[f"AEV_{e.upper()}"] for e in EVENTS] == list(range(len(EVENTS))) and h["AEV_COUNT"] == len(EVENTS)
    inc = (out / "generated" / "audio_events.inc").read_text()
    effect = [SOUNDS.index(AUDIO["events"][e]) for e in EVENTS]
    priority = [AUDIO["sounds"][SOUNDS.index(AUDIO["events"][e])]["priority"] for e in EVENTS]
    assert f"audio_event_effect:\n    .byte {', '.join(map(str, effect))}" in inc
    assert f"audio_event_priority:\n    .byte {', '.join(map(str, priority))}" in inc
    assert "AEV_COUNT = 12" in inc
    expected = {"death": 7, "boss_defeat": 6, "damage": 5, "insufficient_ammo": 4, "ability_acquired": 4, "grapple": 3, "item_collect": 3, "extra_life": 3, "weapon_fire": 2, "melee_swing": 2}
    assert {e: p for e, p in zip(EVENTS, priority) if e in expected} == expected                 # decision 8
    low = AUDIO["low_health"]
    assert (low["threshold_percent"], low["loop_frames"], AUDIO["sounds"][SOUNDS.index(low["sound"])]["priority"]) == (25, 24, 0)      # decision 7: the lowest priority
    for t in ("intro", "item_jingle", "ability_jingle"):
        assert f"AUDIO_FRAMES_{t.upper()}" in header(out)
@emulator
def test_the_rom_holds_the_tables_of_the_build_and_each_event_starts_its_effect(built):
    out, rom, sym = built
    data = rom.read_bytes()
    fixed_e = 16 + data[4] * 16384 - 8192                      # file offset of the $E000 bank
    for label, want in (("audio_event_effect", [SOUNDS.index(AUDIO["events"][e]) for e in EVENTS]),
                        ("audio_event_priority", [AUDIO["sounds"][SOUNDS.index(AUDIO["events"][e])]["priority"] for e in EVENTS])):
        assert list(data[fixed_e + sym[label] - 0xE000:][:len(EVENTS)]) == want, label
    h = header(out)
    steps = "\n".join(f"  step({h['AEV_' + e.upper()]})" for e in EVENTS)
    body = ("local started = {}\n" "on_exec('famistudio_sfx_play', function() local st = emu.getState(); started[#started + 1] = st['cpu.a'] .. '@' .. st['cpu.x'] end)\n"
            "local k, at = 0, 40\n"
            "on_frame(function(f)\n"
            "  if f == at then\n"
            "    if k == %d then info('started', table.concat(started, ',')); finish(); return true end\n"
            "    wr8('snd_test_ev', k + 1); k = k + 1; at = f + 50\n"
            "  end\n"
            "end)\n") % len(EVENTS)
    result = run_rom(rom, sym, lua("apu_log.lua") + body, timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    assert result.info["started"] == ",".join(f"{SOUNDS.index(AUDIO['events'][e])}@0" for e in EVENTS)       # every event on stream 0 (offset 0), after 50 idle frames each
# ---- priority
@emulator
def test_a_higher_priority_wins_and_an_equal_or_lower_one_is_dropped(built):
    r = run(built, "priority").info["results"]
    got = dict(item.split("=") for item in r.split(";"))
    fire, swing, item, hurt, death = (SOUNDS.index(AUDIO["events"][e]) for e in ("weapon_fire", "melee_swing", "item_collect", "damage", "death"))
    boss, ammo, ability = (SOUNDS.index(AUDIO["events"][e]) for e in ("boss_defeat", "insufficient_ammo", "ability_acquired"))
    assert got["fire_alone"] == f"{fire}@0/pri2"
    assert got["swing_equal_while_fire_plays"] == "/pri2"                       # equal: nothing starts
    assert got["hurt_over_fire"] == f"{hurt}@0/pri5"                            # higher: the fire effect is replaced
    assert got["fire_under_hurt"] == "/pri5" and got["item_under_hurt"] == "/pri5"      # lower: dropped
    assert got["idle_fire_after_hurt"] == f"{fire}@0/pri2"                      # the stream is idle: the low priority plays
    assert got["same_frame_fire_then_hurt"] == f"{hurt}@0/pri5"                 # one frame, two calls: only the higher one starts
    assert got["same_frame_hurt_then_fire"] == f"{hurt}@0/pri5"
    assert got["same_frame_fire_then_swing"] == f"{fire}@0/pri2"                # equal: the first call stays
    assert got["death_over_boss"] == f"{death}@0/pri7"
    assert got["no_ammo"] == f"{ammo}@0/pri4" and got["ability_equal_no_ammo"] == "/pri4"
    assert swing != fire and item != fire and boss != death and ability != ammo     # the effects are distinct, so a wrong winner shows
# ---- jingle
def jingle_frames(built, name):
    return header(built[0])[f"AUDIO_FRAMES_{name.upper()}"]
@emulator
def test_a_jingle_replaces_the_music_and_the_area_song_restarts_after_the_computed_frames(built):
    out = built[0]
    h = header(out)
    song, frames = h["AUDIO_SONG_ITEM_JINGLE"], h["AUDIO_FRAMES_ITEM_JINGLE"]
    res = run(built, "jingle", JINGLE_SONG=song, JINGLE_FRAMES=frames)
    music = plays(res.info["music"])
    assert len(music) == 3, music                                               # the boot song, the jingle, the Area song
    boot, jingle, area = music
    assert boot[0] == h["AUDIO_SONG_CANYON"] and jingle[0] == song
    assert area[0] == h["AUDIO_SONG_CANYON"]                                    # snd_area was set to the Area song (canyon) before the jingle
    assert area[1] - jingle[1] == frames, (jingle, area, frames)                # in Sound_Engine ticks: exactly the length of the jingle
    assert int(res.info["jt_at_3"]) in range(frames - 4, frames) and int(res.info["jt_end"]) == 0
    assert int(res.info["speed_in_jingle"]) != 0 and int(res.info["speed_end"]) != 0      # a song plays all the time
def test_the_jingle_lengths_are_the_frames_of_the_jingle_files(built):
    h = header(built[0])
    for name, want in (("intro", 60), ("item_jingle", 36), ("ability_jingle", 72)):
        assert h[f"AUDIO_FRAMES_{name.upper()}"] == want
@emulator
def test_the_area_song_that_follows_a_jingle_is_the_remembered_one(built):
    h = header(built[0])
    song, frames = h["AUDIO_SONG_INTRO"], h["AUDIO_FRAMES_INTRO"]
    out, rom, sym = built
    body = lua("apu_log.lua") + constants(out, "jingle", JINGLE_SONG=song, JINGLE_FRAMES=frames) + lua("sound_events.lua").replace("wr8('snd_area', AREA)", "wr8('snd_area', 2)")
    result = run_rom(rom, sym, body, timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed
    music = plays(result.info["music"])
    assert [m[0] for m in music] == [0, song, 2], music                         # the Area song is the one snd_area holds (sound_music(song) sets it)
@emulator
def test_a_new_music_request_ends_the_jingle_count_and_a_stop_ends_it_too(built):
    h = header(built[0])
    song, frames = h["AUDIO_SONG_ITEM_JINGLE"], h["AUDIO_FRAMES_ITEM_JINGLE"]
    cancel = plays(run(built, "jingle_cancel", JINGLE_SONG=song, JINGLE_FRAMES=frames).info["music"])
    assert [m[0] for m in cancel] == [0, song, 0], cancel                      # the request for song 0 replaced the jingle; no restart after `frames`
    assert cancel[2][1] - cancel[1][1] < frames
    res = run(built, "jingle_stop", JINGLE_SONG=song, JINGLE_FRAMES=frames)
    stop = plays(res.info["music"])
    assert [m[0] for m in stop] == [0, song, -1], stop                         # AUDIO_STOP_MUSIC: famistudio_music_stop and nothing after it
    assert int(res.info["speed_end"]) == 0 and int(res.info["jt_end"]) == 0
@emulator
def test_stop_music_stops_the_music_in_the_sound_rom(built):
    out, rom, sym = built
    body = ("local stops = 0\n" "on_exec('famistudio_music_stop', function() if rd8('audio_enabled') ~= 0 then stops = stops + 1 end end)\n"
            "at_frame(40, function() info('speed_before', rd8('famistudio_song_speed')); wr8('audio_music_req', 0xFF) end)\n"
            "at_frame(60, function() info('speed_after', rd8('famistudio_song_speed')); info('stops', stops); finish() end)\n")
    result = run_rom(rom, sym, lua("apu_log.lua") + body, timeout_s=60, allow_lag=True)
    assert result.exit_code == 0 and not result.failed
    assert int(result.info["speed_before"]) != 0 and int(result.info["speed_after"]) == 0 and int(result.info["stops"]) == 1
# ---- low health
@emulator
def test_low_health_starts_below_the_threshold_loops_on_stream_1_leaves_the_triangle_and_stops(built):
    out, rom, sym = built
    low = AUDIO["low_health"]
    effect = SOUNDS.index(low["sound"])
    res = run(built, "low_health", LOW_HEALTH_EFFECT=effect)
    assert int(res.info["plays_at_threshold_plus1"]) == 0                       # 13 of 50: 13 * 100 is not below 25 * 50
    rows = [tuple(int(v) for v in item.split(":")) for item in res.info["loop_plays"].split(",") if item]       # frame, effect, stream offset
    assert rows and all(e == effect and s == 15 for _, e, s in rows)           # only the low-health effect, only on stream 1
    gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
    assert len(rows) >= 4 and all(g == low["loop_frames"] for g in gaps), (rows, gaps)      # restarted every loop_frames frames
    assert rows[0][0] <= 100 + 6                                                # started within a few frames of the Health falling below the threshold
    assert int(res.info["triangle_changes"]) == 0                              # the music is stopped and the triangle registers never leave their silent values: the loop leaves the triangle alone
    assert int(res.info["p2_values"]) >= 2                                      # but pulse 2 changes (the beep and the silence after it)
    assert int(res.info["low_flag"]) == 1
    assert int(res.info["stream1_busy_after_recover"]) == 0 and int(res.info["low_flag_after"]) == 0       # full Health: the stream is silenced
    assert int(res.info["plays_after_recover"]) == int(res.info["plays_before_recover"])
    assert int(res.info["plays_at_300"]) == int(res.info["plays_after_recover"])           # and stays quiet
    assert int(res.info["plays_dead"]) == int(res.info["plays_at_300"])        # Health 0: no loop (the death sound plays instead)
    assert int(res.info["plays_12"]) > int(res.info["plays_dead"])             # 12 of 50: 12 * 100 < 25 * 50, the loop starts
    assert int(res.info["plays_13"]) <= int(res.info["plays_12"]) + 1         # 13 of 50: not low (at most the beep that was already pending)
# ---- the damage and death hooks in the real tour loop (task 13.4 part D1)
@emulator
def test_a_hazard_hit_and_a_fatal_one_in_the_tour_loop_play_the_damage_and_death_effects(tmp_path):
    """The SOUND_EVENT hooks of physics.s (ph_damage, ph_dmg_kill) fire from the real loop of the tour code base: tour.c's pt_hazard_damage calls damage_player when the Player stands on spikes. The
    project is copied with the hub (spikes in column 9) as its starting Room; the Player is put on the spikes: one hit (Health 50 to 40: damage), then, with Health 5 and no invincibility, another (death)."""
    import shutil
    game = tmp_path / "sound_demo"
    shutil.copytree(PROJECT, game)
    state = game / "config" / "starting_state.yaml"
    state.write_text(re.sub(r"room: \w+", "room: hub", state.read_text()))
    areas = game / "config" / "areas.yaml"
    areas.write_text(areas.read_text().replace("rooms: [start, climb, hub]", "rooms: [hub, start, climb]"))      # the tour boots in Room 0
    assert build_project(game, tmp_path / "build", sound=True) == 0
    out = tmp_path / "build" / "sound_demo-sound"
    sym = load_symbols(out / "sound_demo-sound.lbl")
    h = header(out)
    body = lua("apu_log.lua") + (
        "local ev, plays = {}, {}\n"
        "on_exec('_sound_event', function() ev[#ev + 1] = emu.getState()['cpu.a'] .. '@' .. frame_number() end)\n"
        "on_exec('famistudio_sfx_play', function() plays[#plays + 1] = emu.getState()['cpu.a'] .. '@' .. frame_number() end)\n"
        "local function spikes() wr8('ph_x', 0); wr16(sym('ph_x') + 1, 144); wr8('ph_y', 0); wr16(sym('ph_y') + 1, 152); wr16('ph_vx', 0); wr16('ph_vy', 0) end\n"
        "at_frame(30, function() info('room', rd8('rl_index')); info('health0', rd8('ph_health')); spikes() end)\n"
        "at_frame(50, function() info('health1', rd8('ph_health')); info('ev1', table.concat(ev, ',')); wr8('ph_health', 5); wr8('ph_inv', 0); spikes() end)\n"
        "at_frame(80, function() info('health2', rd8('ph_health')); info('state', rd8('ph_state')); info('ev2', table.concat(ev, ',')); info('plays', table.concat(plays, ',')); finish() end)\n")
    result = run_rom(out / "sound_demo-sound.nes", sym, body, timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    i = result.info
    assert int(i["room"]) == 0 and int(i["health0"]) == 50 and int(i["health1"]) == 40 and int(i["health2"]) == 0 and int(i["state"]) == 6, i
    ids = lambda text: [int(v.split("@")[0]) for v in text.split(",") if v]        # noqa: E731
    assert ids(i["ev1"]) == [h["AEV_DAMAGE"]]                                       # the hazard hit: one damage event
    assert ids(i["ev2"]) == [h["AEV_DAMAGE"], h["AEV_DEATH"]]                       # the fatal hit: one death event and no damage event
    low = SOUNDS.index(AUDIO["low_health"]["sound"])                                 # Health 40 of 50 is not low; 5 is (the loop of R46.6 plays on stream 1 at the same time)
    assert [e for e in ids(i["plays"]) if e != low] == [SOUNDS.index(AUDIO["events"]["damage"]), SOUNDS.index(AUDIO["events"]["death"])]      # each plays its configured effect (death over damage if it still plays)
# ---- DR9
@emulator
def test_the_tick_with_the_events_and_the_low_health_loop_is_under_the_dr9_limit(built):
    out = built[0]
    h = header(out)
    rotation = "{" + ", ".join(str(h["AEV_" + e.upper()]) for e in EVENTS) + "}"
    jingles = "{" + ", ".join(f"{{{h['AUDIO_SONG_' + t.upper()]}, {h['AUDIO_FRAMES_' + t.upper()]}}}" for t in ("intro", "item_jingle", "ability_jingle")) + "}"
    res = run(built, "dr9", timeout=400, ROTATION=rotation, JINGLES=jingles)
    worst = {item.split(":")[0]: tuple(int(v) for v in item.split(":")[1:]) for item in res.info["worst"].split(";")}
    print(f"DR9 sound demo (sound code + update, update alone): {worst} (limit {SONG_LIMIT})")
    assert set(worst) == {"song", "jingle1", "jingle2", "jingle3"}
    for name, (cycles, ticks, update) in worst.items():
        assert ticks >= 20, (name, ticks)
        assert 0 < update <= cycles < SONG_LIMIT, (name, cycles, update)          # DR9 holds for the whole of the sound code of the NMI, not only the update

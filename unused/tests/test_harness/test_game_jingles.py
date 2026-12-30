"""Task 15 part B5: the second sound stream (-D SOUND_JINGLES) in the game ROM of games/dust_and_iron (`nesbuild build games/dust_and_iron --game`): the low-health loop of audio.yaml `low_health` (R46.6) and
the Item jingles of items.yaml `jingle` (R46.5). Project copies start the Player in a chosen Room (starting_state.yaml, as test_dust_items_game.py); lua/game_jingles.lua plays each run and logs every
famistudio_sfx_play and famistudio_music_play call of the ROM. The expected figures come from the generated audio_events.h of the build (song numbers, jingle frames, the low-health effect, its period).
1. Room `store` (no Enemy): Health at the threshold does not start the loop; below it the low-health effect starts on stream 1 every loop_frames; full Health stops it; a death (Health 0, PH_ST_DEAD) stops it
   before the death sound, and it stays off through the death sequence and after the respawn.
2. Room `powder`: walking over `bowie_upgrade` (jingle item_jingle) plays the jingle and the Area song again from its start exactly AUDIO_FRAMES_ITEM_JINGLE ticks later; the item effect plays on stream 0.
3. Room `powder`: `lasso_item` (an Ability Item, jingle ability_jingle) plays its jingle during the Ability message and the Area song after AUDIO_FRAMES_ABILITY_JINGLE ticks.
4. Room `boss`: a jingle during the Boss fight returns to the Boss song, not the Area song (game.c starts the Boss song with sound_music).
No lag frame in any of the runs (the death sequence and the respawn fade of run 1 excepted).
Long tests: none (about 40 seconds: three builds, four runs)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
LUA = (HARNESS_DIR / "lua" / "game_jingles.lua").read_text()
pytestmark = pytest.mark.emulator
SETTLE = 20
STREAM1 = 15                                            # FAMISTUDIO_SFX_CH1: the offset of effect stream 1
SOUNDS = [x["name"] for x in yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())["sounds"]]     # effect k = sound k
STARTS = {"store": (40, 144), "powder": (112, 144), "boss": (24, 144)}
@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    root = tmp_path_factory.mktemp("game_jingles")
    out = {}
    for room, (x, y) in STARTS.items():
        dst = root / room / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        assert build_project(dst, root / room / "build", game=True) == 0
        out[room] = root / room / "build" / "dust_and_iron-game"
    return out
def defines(built) -> dict[str, int]:
    return {m[1]: int(m[2]) for m in re.finditer(r"#define (\w+) (\d+)", (built / "generated" / "audio_events.h").read_text())}
def go(builds, room, mode, **extra):
    built = builds[room]
    h = defines(built)
    prelude = {"MODE": f"'{mode}'", "SETTLE": SETTLE, "MAX": 20, "LOW_OK": 5, "LOW": 4, "TX": 0, "TY": 0, "JINGLE": 0, "ITEM_SONG": h["AUDIO_SONG_ITEM_JINGLE"]}
    prelude.update(extra)
    script = "".join(f"{k} = {v}\n" for k, v in prelude.items()) + LUA
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    assert info["lag"] == "0", info                                                # no lag frame in the gameplay frames
    return h, info
def rows(text):
    return [tuple(int(v) for v in r.split(":")) for r in text.split(",")] if text else []
def test_the_project_has_the_low_health_loop_and_the_item_jingles_the_tests_assume():
    audio = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
    items = {i["name"]: i for i in yaml.safe_load((PROJECT / "config" / "items.yaml").read_text())["items"]}
    assert audio["low_health"] == {"sound": "low_health", "threshold_percent": 25, "loop_frames": 24}            # 25 percent of 20: Health 5 is not low, 4 is
    assert items["bowie_upgrade"]["jingle"] == "item_jingle" and items["lasso_item"]["jingle"] == "ability_jingle" and "jingle" not in items["heart"]
# ------------------------------------------------------------------------------------------------ 1. the low-health loop
@pytest.fixture(scope="module")
def low(builds):
    return go(builds, "store", "low")
def test_health_at_the_threshold_does_not_start_the_loop(low):
    h, info = low
    starts = [p[0] for p in rows(info["plays"]) if p[1] == h["AUDIO_LOW_HEALTH_EFFECT"]]
    assert not [s for s in starts if 1 <= s <= 61], starts                         # Health 5 of 20: 500 is not below 25 * 20
    assert info["low_at"].split(",")[0] == "0", info
def test_below_the_threshold_the_effect_starts_on_stream_1_every_loop_frames(low):
    h, info = low
    effect, period = h["AUDIO_LOW_HEALTH_EFFECT"], h["AUDIO_LOW_HEALTH_LOOP_FRAMES"]
    plays = [p for p in rows(info["plays"]) if 61 <= p[0] <= 181]
    starts = [p[0] for p in plays if p[1] == effect]
    assert all(p[2] == STREAM1 for p in plays if p[1] == effect), plays            # stream 1, never stream 0
    assert starts and starts[0] <= 63, starts                                      # within two frames of the drop
    assert [b - a for a, b in zip(starts, starts[1:])] == [period] * (len(starts) - 1) and len(starts) == 5, starts      # every 24 frames over the 120 low frames
    assert info["low_at"].split(",")[1] == "1", info
    assert all(p[0] < 0 or p[2] != 0 or p[1] != effect for p in rows(info["plays"])), info              # the events keep stream 0 to themselves
def test_full_health_stops_the_loop(low):
    h, info = low
    starts = [p[0] for p in rows(info["plays"]) if p[1] == h["AUDIO_LOW_HEALTH_EFFECT"]]
    assert not [s for s in starts if 183 <= s <= 301], starts
    assert info["low_at"].split(",")[2] == "0" and info["busy1"].split(",")[0] == "0", info
def test_a_death_stops_the_loop_and_it_stays_off_after_the_respawn(low):
    h, info = low
    effect = h["AUDIO_LOW_HEALTH_EFFECT"]
    starts = [p[0] for p in rows(info["plays"]) if p[1] == effect]
    assert [s for s in starts if 301 <= s <= 361], starts                          # low again before the death
    death = int(info["death_n"])
    assert 361 <= death <= 364, info
    assert not [s for s in starts if s > 362], starts                              # nothing after the death: not in the death sequence, the Ready_Screen or after the respawn
    assert info["low_at"].split(",")[3:] == ["1", "0"] and info["busy1"].split(",")[1] == "0", info
    death_sfx = [p for p in rows(info["plays"]) if p[0] >= 361 and p[1] == SOUNDS.index("death")]
    assert death_sfx and death_sfx[0][2] == 0, info                                # the death sound on stream 0
    assert int(info["back_n"]) > death and info["health_back"] == "20", info
# ------------------------------------------------------------------------------------------------ 2. and 3. the Item jingles
def jingle_then_area(h, info, song, frames):
    music = [m for m in rows(info["music"]) if m[0] >= 1]
    assert int(info["area0"]) == h["AUDIO_SONG_FRONTIER"], info                   # the Area song of the powder Room
    assert [m[2] for m in music] == [song, h["AUDIO_SONG_FRONTIER"]], music        # the jingle, then the Area song from its start; no stop, no other song
    assert music[1][1] - music[0][1] == frames, music                              # in Sound_Engine ticks: exactly the jingle's length
    return music
def test_an_item_with_a_jingle_plays_it_and_the_area_music_resumes(builds):
    h, info = go(builds, "powder", "item")
    music = jingle_then_area(h, info, h["AUDIO_SONG_ITEM_JINGLE"], h["AUDIO_FRAMES_ITEM_JINGLE"])
    item_sfx = [p for p in rows(info["plays"]) if p[0] >= music[0][0] - 2 and p[1] == SOUNDS.index("item")]     # events.item_collect
    assert item_sfx and item_sfx[0][2] == 0, info
def test_an_ability_item_plays_its_jingle_during_the_message_and_the_area_music_resumes(builds):
    h, info = go(builds, "powder", "ability", TX=164, TY=96)
    jingle_then_area(h, info, h["AUDIO_SONG_ABILITY_JINGLE"], h["AUDIO_FRAMES_ABILITY_JINGLE"])
    assert int(info["mask"]) != 0, info                                            # the Lasso was granted
# ------------------------------------------------------------------------------------------------ 4. a jingle in the Boss fight
def test_a_jingle_in_the_boss_fight_returns_to_the_boss_song(builds):
    h0 = defines(builds["boss"])
    h, info = go(builds, "boss", "boss", JINGLE=h0["AUDIO_SONG_ITEM_JINGLE"] + 1)
    assert int(info["area0"]) == h["AUDIO_SONG_BOSS"], info                       # game.c started the Boss song with sound_music
    music = [m for m in rows(info["music"]) if m[0] >= 1]
    assert [m[2] for m in music] == [h["AUDIO_SONG_ITEM_JINGLE"], h["AUDIO_SONG_BOSS"]], music
    assert music[1][1] - music[0][1] == h["AUDIO_FRAMES_ITEM_JINGLE"], music

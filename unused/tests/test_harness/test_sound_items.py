"""Task 13.4 part D2: the sound hooks of the boss sprite ROM (`nesbuild build games/boss_sprites --boss-sprites`, now with -D SOUND_EVENTS -D SOUND_JINGLES; docs/spec-proposals/audio-13-4.md
decisions 3, 5, 8; R46.1, R46.5, R46.9, R11.25). The Items are collected by the ROM's own item_frame (an Item placed on the Player), the Boss ends through boss_frame and boss_defeat; the harness
logs the calls the ROM makes (sound_event, famistudio_sfx_play, famistudio_music_play). Expected values come from audio.yaml (effect order, priorities), items.yaml and the generated
audio_events.h (event ids, jingle frames), not from an earlier run.
  * each event plays its effect of the generated table: Item collection (gem), extra life (life), Ability acquisition (relic), Boss defeat;
  * an Item with a jingle (heart, relic) suspends the music: the jingle song starts and the Area song restarts after exactly the jingle's frames (sound_jingle);
  * priority: Boss defeat (6) wins over Item collection (3) in one frame and over a playing Item effect; an Item effect requested while the Boss effect plays, or at an equal priority, is dropped;
  * DR9: the whole Sound_Engine tick, the sound code of the NMI included, is under 3,700 cycles with these effects and the three jingles.
The locked Door sound (AEV_BLOCKED in blocked_sound, item.c) needs -D GATES, which does not fit this ROM (build_tool/tests/test_sound_items_build.py compiles item.c with it). Long tests: none."""
from __future__ import annotations
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "boss_sprites"
emulator = pytest.mark.emulator
SONG_LIMIT = 3700                      # DR9, nesbuild.limits.SONG_UPDATE_LIMIT
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
ITEMS = sorted(i["name"] for i in yaml.safe_load((PROJECT / "config" / "items.yaml").read_text())["items"])
SOUNDS = [s["name"] for s in AUDIO["sounds"]]
PRI = {s["name"]: s["priority"] for s in AUDIO["sounds"]}
EFFECT = {e: SOUNDS.index(n) for e, n in AUDIO["events"].items()}
LC_DYING_STATE, BF_DEFEAT_ANIM = 5 << 5, 0x02


def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_items")
    assert build_project(PROJECT, root / "build", boss_sprites=True) == 0
    out = root / "build" / "boss_sprites-bosssprites"
    return out, out / "boss_sprites-bosssprites.nes", load_symbols(out / "boss_sprites-bosssprites.lbl")


def header(out):
    return {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}


def run(built, body, timeout=240):
    out, rom, sym = built
    result = run_rom(rom, sym, body, timeout_s=timeout, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result


def scene(built, steps):
    h = header(built[0])
    consts = (f"GEM, HEART, LIFE, RELIC = {ITEMS.index('gem')}, {ITEMS.index('heart')}, {ITEMS.index('life')}, {ITEMS.index('relic')}\n" f"AREA = {h['AUDIO_SONG_THEME']}\n"
              f"LC_DYING_STATE, BF_DEFEAT_ANIM = {LC_DYING_STATE}, {BF_DEFEAT_ANIM}\n" "STEPS = {" + ", ".join(f"'{s}'" for s in steps) + "}\n")
    res = run(built, consts + lua("sound_items.lua"))
    got = {}
    for item in res.info["results"].split(";"):
        name, rest = item.split("=")
        ev, pl, mu, left = rest.split("/")
        got[name] = (ev, pl, mu, left)
    return got


def test_the_items_and_the_events_of_the_project_are_what_the_tests_assume():
    assert ITEMS == ["gem", "heart", "life", "relic"]
    items = {i["name"]: i for i in yaml.safe_load((PROJECT / "config" / "items.yaml").read_text())["items"]}
    assert items["heart"]["jingle"] == "item_jingle" and items["relic"]["jingle"] == "ability_jingle" and "jingle" not in items["gem"] and "jingle" not in items["life"]
    assert items["relic"]["effect"] == "grant_ability" and items["life"]["effect"] == "extra_life"
    assert PRI["boss_defeat"] == 6 and PRI["item"] == 3 and PRI["extra_life"] == 3 and PRI["ability"] == 4        # decision 8


def test_the_event_table_of_the_build_is_the_one_of_audio_yaml(built):
    out = built[0]
    h = header(out)
    inc = (out / "generated" / "audio_events.inc").read_text()
    names = ["weapon_fire", "melee_swing", "item_collect", "extra_life", "damage", "death", "ability_acquired", "boss_defeat", "insufficient_ammo", "grapple", "grapple_miss", "blocked"]
    effect = [EFFECT.get(e, 255) for e in names]
    assert f"audio_event_effect:\n    .byte {', '.join(map(str, effect))}" in inc
    jingles = [str(h["AUDIO_SONG_" + j.upper()]) if j else "255" for j in (None, "item_jingle", None, "ability_jingle")]      # gem, heart, life, relic
    assert f"item_jingle:\n    .byte {', '.join(jingles)}" in inc
    assert (h["AUDIO_FRAMES_ITEM_JINGLE"], h["AUDIO_FRAMES_ABILITY_JINGLE"]) == (36, 72)


@emulator
def test_each_event_plays_its_effect_from_the_generated_table(built):
    h = header(built[0])
    got = scene(built, ["gem", "life", "boss"])
    assert got["gem"][:2] == (str(h["AEV_ITEM_COLLECT"]), f"{EFFECT['item_collect']}@0") and got["gem"][2] == "" and got["gem"][3] == "left0"      # no jingle: the music goes on
    assert got["life"][:2] == (str(h["AEV_EXTRA_LIFE"]), f"{EFFECT['extra_life']}@0") and got["life"][2] == ""
    assert got["boss"][0].split(",")[0] == str(h["AEV_BOSS_DEFEAT"]) and got["boss"][1].split(",")[0] == f"{EFFECT['boss_defeat']}@0"


@emulator
def test_an_item_with_a_jingle_suspends_the_music_and_the_area_song_restarts_after_the_jingle(built):
    h = header(built[0])
    got = scene(built, ["heart", "relic"])
    for name, event, jingle in (("heart", "item_collect", "item_jingle"), ("relic", "ability_acquired", "ability_jingle")):
        ev, pl, mu, left = got[name]
        assert ev == str(h["AEV_" + event.upper()]) and pl == f"{EFFECT[event]}@0", (name, got[name])        # the Ability case has the Ability event only, not an Item collection as well
        music = [tuple(int(v) for v in m.split("@")) for m in mu.split(",")]
        assert [m[0] for m in music] == [h["AUDIO_SONG_" + jingle.upper()], h["AUDIO_SONG_THEME"]], (name, music)       # the jingle, then the Area song from its start
        assert music[1][1] - music[0][1] == h["AUDIO_FRAMES_" + jingle.upper()], (name, music)          # in Sound_Engine ticks: exactly the jingle's length


@emulator
def test_boss_defeat_wins_over_an_item_and_an_equal_priority_is_dropped(built):
    h = header(built[0])
    got = scene(built, ["item_then_boss", "boss_then_item", "boss_and_item_same_frame", "item_then_life"])
    item, boss = EFFECT["item_collect"], EFFECT["boss_defeat"]
    assert got["item_then_boss"][1] == f"{item}@0,{boss}@0"                    # 6 over a playing 3: the Boss effect replaces it
    assert got["boss_then_item"][1] == f"{boss}@0" and got["boss_then_item"][3] == "left0"      # 3 under the playing 6: dropped (the Item is still collected)
    assert got["boss_and_item_same_frame"][1] == f"{boss}@0"                   # one frame, two requests: the higher one is started
    assert got["item_then_life"][1] == f"{item}@0"                              # 3 against 3: dropped
    both = got["boss_and_item_same_frame"][0].split(",")
    assert str(h["AEV_BOSS_DEFEAT"]) in both and str(h["AEV_ITEM_COLLECT"]) in both      # both calls were made
    assert PRI["boss_defeat"] > PRI["item"] and PRI["item"] == PRI["extra_life"]


@emulator
def test_the_tick_with_these_effects_and_the_jingles_is_under_the_dr9_limit(built):
    h = header(built[0])
    rotation = "{" + ", ".join(str(h["AEV_" + e.upper()]) for e in ("item_collect", "extra_life", "ability_acquired", "boss_defeat", "blocked")) + "}"
    jingles = "{" + ", ".join(f"{{{h['AUDIO_SONG_' + t.upper()]}, {h['AUDIO_FRAMES_' + t.upper()]}}}" for t in ("intro", "item_jingle", "ability_jingle")) + "}"
    consts = f"SCENE = 'dr9'\nROTATION = {rotation}\nJINGLES = {jingles}\nAREA = {h['AUDIO_SONG_THEME']}\nMAX_HEALTH = 50\n"
    res = run(built, lua("apu_log.lua") + consts + lua("sound_events.lua"), timeout=400)
    worst = {item.split(":")[0]: tuple(int(v) for v in item.split(":")[1:]) for item in res.info["worst"].split(";")}
    print(f"DR9 boss sprite ROM (sound code + update, update alone): {worst} (limit {SONG_LIMIT})")
    assert set(worst) == {"song", "jingle1", "jingle2", "jingle3"}
    for name, (cycles, ticks, update) in worst.items():
        assert ticks >= 20, (name, ticks)
        assert 0 < update <= cycles < SONG_LIMIT, (name, cycles, update)

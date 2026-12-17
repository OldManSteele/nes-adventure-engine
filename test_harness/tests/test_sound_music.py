"""Task 13.4 part E: the music switching of the boss sprite ROM (`nesbuild build games/boss_sprites --boss-sprites`, -D SOUND_EVENTS -D SOUND_JINGLES; docs/spec-proposals/audio-13-4.md decision 2;
R13.7, R14.14, R46.3, R46.5). One emulator run (test_harness/lua/sound_music.lua) of the ROM's own code: the Boss spawns by the Room load and ends in boss_defeat, the Door `gate` makes a Fade_Transition
with the Area_Intro. Expected songs and frame counts come from audio.yaml, bosses.yaml and the generated audio_events.h, not from an earlier run.
  * the Boss music (song `boss_theme`) starts within one frame of the Boss starting (the Room load), at boot and after a re-entry, and plays once;
  * the Boss defeat makes one request (boss_mu_seq +1, the Area music restore) and the Area song starts within one frame of boss_defeat; the Boss song is not played again;
  * the Area_Intro jingle plays once, for exactly its length in Sound_Engine ticks (AUDIO_FRAMES_INTRO), then the music stops (no loop, no Area song during the intro), and the Area song of the
    destination starts at the first frame of the fade-in.
  * DR9: the whole tick (the sound code of the NMI and famistudio_update) with the Boss song, the intro and the Item jingles, and the event rotation, is under 3,700 cycles (sound_events.lua dr9 scene).
Long tests: none."""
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
BF_DEFEAT_ANIM, LC_DYING_STATE = 0x02, 5 << 5
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
AREAS = yaml.safe_load((PROJECT / "config" / "areas.yaml").read_text())
BOSSES = yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"]
TRACKS = [t["name"] for t in AUDIO["tracks"]]
ROOMS = [r for a in AREAS["areas"] for r in a["rooms"]]
def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_music")
    assert build_project(PROJECT, root / "build", boss_sprites=True) == 0
    out = root / "build" / "boss_sprites-bosssprites"
    sym = load_symbols(out / "boss_sprites-bosssprites.lbl")
    consts = (f"ANNEX, YARD, CELLAR = {ROOMS.index('annex')}, {ROOMS.index('yard')}, {ROOMS.index('cellar')}\n" f"LC_DYING_STATE, BF_DEFEAT_ANIM = {LC_DYING_STATE}, {BF_DEFEAT_ANIM}\n")
    result = run_rom(out / "boss_sprites-bosssprites.nes", sym, consts + lua("sound_music.lua"), timeout_s=400, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    header = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}
    return result, header
def events(run, key):
    out = []
    for item in run[0].info[key].split(";"):
        if item:
            kind, *vals = item.split(":")
            out.append((kind, *[int(v) for v in vals]))
    return out
def of(ev, kind):
    return [e for e in ev if e[0] == kind]
def lone_stops(ev):
    """famistudio_music_stop calls that are not the one inside famistudio_music_play (same frame and tick): the stop requests (MU_STOP) and the end of a jingle that is followed by silence."""
    plays = of(ev, "play")
    return [s for s in of(ev, "stop") if not any(p[2] == s[1] and p[3] == s[2] for p in plays)]
def test_the_songs_of_the_project_are_what_the_tests_assume():
    assert BOSSES[0]["name"] == "warden" and BOSSES[0]["music"] == "boss_theme" and TRACKS.index("boss_theme") == 4
    assert all(a["music"] == "theme" for a in AREAS["areas"]) and TRACKS.index("theme") == 0 and AUDIO["area_intro_jingle"] == "intro"
    assert ROOMS == ["annex", "yard", "cellar"]
@emulator
def test_the_boss_music_starts_within_one_frame_of_the_boss_starting_and_plays_once(run):
    boss = run[1]["AUDIO_SONG_BOSS_THEME"]
    for key in ("boot", "reenter"):
        ev = events(run, key)
        loads, plays = of(ev, "load"), [e for e in of(ev, "play") if e[1] == boss]
        assert len(loads) == 1 and len(plays) == 1, (key, ev)                      # the Boss song starts once
        if key == "reenter":
            assert 0 <= plays[0][2] - loads[0][1] <= 1, (key, ev)                  # R46.3: within one frame of the Room load that spawns the Boss
        mu = of(ev, "mu")
        assert len(mu) == 1 and 0 <= plays[0][2] - mu[0][1] <= 1, (key, ev)        # at boot the load runs before audio_init and the first loop frame (it lags): the request is carried out by the next NMI
        assert not [e for e in of(ev, "play") if e[1] != boss] or key == "boot", (key, ev)
    assert not of(events(run, "leave"), "play")                                    # a Transition_Scroll makes no music request
@emulator
def test_the_boss_defeat_makes_one_request_and_the_area_music_returns_within_one_frame(run):
    h = run[1]
    for key in ("defeat", "defeat2"):
        ev = events(run, key)
        defeat, mu, plays = of(ev, "defeat"), of(ev, "mu"), of(ev, "play")
        assert len(defeat) == 1 and len(mu) == 1, (key, ev)                        # one boss_mu_seq step: no BM_STOP then BM_AREA in one frame
        assert [p[1] for p in plays] == [h["AUDIO_SONG_THEME"]], (key, ev)         # the Area song, from its start, and no Boss song
        assert 0 <= plays[0][2] - defeat[0][1] <= 1, (key, ev)
        assert not lone_stops(ev), (key, ev)                                       # a song start replaces the Boss song: no stop is needed
@emulator
def test_the_area_intro_jingle_plays_once_and_the_area_music_starts_with_the_fade_in(run):
    h = run[1]
    ev = events(run, "door")
    plays = of(ev, "play")
    songs = [p[1] for p in plays]
    assert songs == [h["AUDIO_SONG_INTRO"], h["AUDIO_SONG_THEME"]], ev           # the jingle once, then the Area song of the Canyon, nothing else
    assert h["AUDIO_FRAMES_INTRO"] == 60                                           # intro.txt of games/sound_demo, as the Build_Tool measures it (audio_events.song_frames)
    stops = lone_stops(ev)
    assert len(stops) == 2, ev                                                     # the stop of the black screen (MU_STOP) and the end of the jingle
    jingle, end = plays[0], stops[1]
    assert end[2] - jingle[3] == h["AUDIO_FRAMES_INTRO"], ev                       # exactly the jingle's length in Sound_Engine ticks
    fade_in = of(ev, "in")
    assert len(fade_in) == 1, ev
    assert 0 <= plays[1][2] - fade_in[0][1] <= 1, ev                               # R13.7, R14.14: the Area music starts at the start of the fade-in
    assert jingle[2] < end[1] < plays[1][2], ev                                    # jingle, its end, then the Area music
@emulator
def test_the_tick_with_the_boss_song_is_under_the_dr9_limit(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_music_dr9")
    assert build_project(PROJECT, root / "build", boss_sprites=True) == 0
    out = root / "build" / "boss_sprites-bosssprites"
    h = {m.group(1): int(m.group(2)) for m in re.finditer(r"#define (\w+) (\d+)", (out / "generated" / "audio_events.h").read_text())}
    rotation = "{" + ", ".join(str(h["AEV_" + e.upper()]) for e in ("item_collect", "extra_life", "ability_acquired", "boss_defeat", "blocked")) + "}"
    jingles = "{" + ", ".join(f"{{{h['AUDIO_SONG_' + t.upper()]}, {h['AUDIO_FRAMES_' + t.upper()]}}}" for t in ("boss_theme", "intro")) + "}"
    consts = f"SCENE = 'dr9'\nROTATION = {rotation}\nJINGLES = {jingles}\nAREA = {h['AUDIO_SONG_THEME']}\nMAX_HEALTH = 50\n"
    res = run_rom(out / "boss_sprites-bosssprites.nes", load_symbols(out / "boss_sprites-bosssprites.lbl"), lua("apu_log.lua") + consts + lua("sound_events.lua"), timeout_s=400, allow_lag=True)
    assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
    worst = {item.split(":")[0]: tuple(int(v) for v in item.split(":")[1:]) for item in res.info["worst"].split(";")}
    print(f"DR9 boss sprite ROM, the Boss song and the intro (sound code + update, update alone): {worst} (limit 3700)")
    assert set(worst) == {"song", "jingle1", "jingle2"}
    for name, (cycles, ticks, update) in worst.items():
        assert ticks >= 20, (name, ticks)
        assert 0 < update <= cycles < 3700, (name, cycles, update)

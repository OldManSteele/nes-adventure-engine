"""Task 13.4 part E: the music of the game flow (R51.1 to R51.3, R51.16, R13.7; docs/spec-proposals/audio-13-4.md). The ROM is `nesbuild build games/flow_sound --flow-sound` (build/<project>-flowsound/): the --flow ROM (the
combined combat world ROM with the Boss and Items code and the game flow of task 12.4) with the Sound_Engine and the converted tracks of audio.yaml; flow_demo (engine/src/world_probe.c) turns the music requests of
fade.c and flow.c (MU_*, fade.h) into songs once a frame. The sound events with priorities (-D SOUND_EVENTS) do not fit this ROM (banks 0 and 4 have 31 and 13 bytes free): MU_DEATH is the plain death effect.
One emulator run (test_harness/lua/sound_flow.lua), the player's route through the free-running ROM. Expected songs come from audio.yaml and the generated audio_events.h, not from an earlier run:
  * the title song starts once (MU_TITLE) and is not played again across the Story_Scroll or when START leaves it (R51.1);
  * the New Game: the Ready_Screen plays the ready song (MU_READY) and the Area song starts at the first fade-in frame (MU_AREA);
  * a death plays the death effect within one frame (MU_DEATH), then the respawn plays the ready song again and then the Area song; a death with the last life plays the game over song (MU_OVER).
  * DR9: the whole Sound_Engine tick (the requests and famistudio_update, a split IRQ inside it taken off) of every frame of the run is under 3,700 cycles, apart from the tick that starts a song
    (famistudio_music_play plus the first update; printed, not checked, as the existing DR9 tests leave the first ticks of a song out).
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
PROJECT = REPO / "games" / "flow_sound"
emulator = pytest.mark.emulator
AUDIO = yaml.safe_load((PROJECT / "config" / "audio.yaml").read_text())
MU = {"stop": 1, "jingle": 2, "area": 3, "ready": 4, "over": 5, "death": 6, "title": 7}          # fade.h
FM_TITLE, FM_STORY, FM_CHOICE = 3, 4, 2                                                              # flow.h
def lua(name):
    return (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("sound_flow")
    assert build_project(PROJECT, root / "build", flow_sound=True) == 0
    out = root / "build" / "flow_sound-flowsound"
    sym = load_symbols(out / "flow_sound-flowsound.lbl")
    result = run_rom(out / "flow_sound-flowsound.nes", sym, f"FM_TITLE, FM_STORY, FM_CHOICE = {FM_TITLE}, {FM_STORY}, {FM_CHOICE}\n" + lua("sound_flow.lua"), save_ram=bytes(8192), timeout_s=600, allow_lag=True)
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
def songs(ev):
    return [p[1] for p in of(ev, "play")]
def test_the_songs_of_the_project_are_distinct_so_that_the_tests_can_tell_the_requests_apart():
    names = [t["name"] for t in AUDIO["tracks"]]
    flow = [AUDIO[k] for k in ("title_music", "ready_jingle", "game_over_jingle", "area_intro_jingle")]
    assert len(set(flow + ["theme"])) == 5 and all(n in names for n in flow) and AUDIO["events"]["death"] == "death"
@emulator
def test_the_title_song_starts_once_and_plays_on_through_the_story_scroll_and_back(run):
    h = run[1]
    title = h["AUDIO_SONG_TITLE"]
    t = events(run, "title")
    assert songs(t).count(title) == 1, t                                              # MU_TITLE: the title song
    assert (MU["title"] in [e[2] for e in of(t, "mu")]), t
    mu = [e for e in of(t, "mu") if e[2] == MU["title"]][0]
    play = [e for e in of(t, "play") if e[1] == title][0]
    assert 0 <= play[2] - mu[1] <= 1, t                                               # within one frame of the request
    story = events(run, "story")
    assert ("mode", ) == ("mode", ) and any(e[0] == "mode" and e[2] == FM_STORY for e in story), story      # the Story_Scroll began (after the idle time)
    assert not of(story, "play") and not of(story, "stop"), story                     # and the song went on: no restart, no stop
    back = events(run, "back")
    assert not of(back, "play") and not [e for e in of(back, "mu") if e[2] == MU["title"]], back      # back on the title: not requested again
@emulator
def test_the_new_game_plays_the_ready_song_and_the_area_song_starts_with_the_fade_in(run):
    h = run[1]
    ev = events(run, "newgame")
    assert songs(ev) == [h["AUDIO_SONG_READY"], h["AUDIO_SONG_THEME"]], ev           # the Ready_Screen, then the Area song of the first Room
    mus = [e[2] for e in of(ev, "mu")]
    assert MU["ready"] in mus and mus[-1] == MU["area"], ev
    for song, req in ((h["AUDIO_SONG_READY"], MU["ready"]), (h["AUDIO_SONG_THEME"], MU["area"])):
        mu = [e for e in of(ev, "mu") if e[2] == req][0]
        play = [e for e in of(ev, "play") if e[1] == song][0]
        assert 0 <= play[2] - mu[1] <= 1, ev
@emulator
def test_a_death_plays_the_death_effect_then_the_respawn_plays_the_ready_song_and_the_area_song(run):
    h = run[1]
    ev = events(run, "death1")
    mu = [e for e in of(ev, "mu") if e[2] == MU["death"]]
    sfx = of(ev, "sfx")
    assert len(mu) == 1 and len(sfx) == 1 and sfx[0][1] == 0, ev                      # `death` is the first sound of audio.yaml
    assert 0 <= sfx[0][2] - mu[0][1] <= 1, ev
    assert songs(ev) == [h["AUDIO_SONG_READY"], h["AUDIO_SONG_THEME"]], ev           # the respawn: the Ready_Screen (lives are left), then the Area song
@emulator
def test_a_death_with_the_last_life_plays_the_game_over_song(run):
    h = run[1]
    ev = events(run, "over")
    assert songs(ev) == [h["AUDIO_SONG_OVER"]], ev
    mu = [e for e in of(ev, "mu") if e[2] == MU["over"]]
    play = of(ev, "play")
    assert len(mu) == 1 and 0 <= play[0][2] - mu[0][1] <= 1, ev
@emulator
def test_the_whole_sound_engine_tick_of_the_run_is_under_the_dr9_limit(run):
    worst, ticks, start, update = (int(v) for v in run[0].info["dr9"].split(":"))
    print(f"DR9 flow music ROM (requests + update, split IRQ excluded): worst {worst} cycles, update alone {update}, over {ticks} ticks; a tick that starts a song: {start} (limit 3700)")
    assert ticks > 1000 and 0 < update <= worst < 3700

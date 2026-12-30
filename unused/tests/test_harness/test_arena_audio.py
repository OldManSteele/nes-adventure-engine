"""Task 10.7 part F: the music of the arena ROM (`nesbuild build games/arena --arena`; decision 3 of docs/spec-proposals/combat-10-7.md). Model: test_tour_audio.py. Expected values come from
audio.yaml and areas.yaml (song 0 = Mars for every Area, song 1 = the Area_Intro jingle cut from it) and from DR9 (at most 3,700 cycles per update tick with both effect streams busy), not from an earlier run.
  * the Area music (song 0) starts at boot and the APU is written on the ticks of the Meadow;
  * a Transition_Scroll (yard to armory) makes no request; the Fade_Transition into the Canyon (another Area) stops the music, plays the jingle (song 1), and after the Area_Intro time (180 frames)
    plays the Area music (song 0) of the Canyon, which is Mars too;
  * the worst famistudio_update tick of Mars and of the jingle is under 3,700 cycles with both effect streams busy (the build prints the DR9 lines as "not measured": the Build_Tool runs no emulator)."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
SONG_LIMIT = 3700                      # DR9, nesbuild.limits.SONG_UPDATE_LIMIT
AREA_INTRO_FRAMES = 180                # R13.1
MARS_FRAMES = 2900                     # one pass of Mars is 8 x 64 x 5 x 150 / 137 = 2,803 frames
INTRO_FRAMES = 500                     # the jingle is 32 x 5 x 150 / 137 = 175 frames and loops: two and a half passes
def lua(name, prefix=""):
    return prefix + (HARNESS_DIR / "lua" / name).read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_audio")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    return out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl")
@pytest.fixture(scope="module")
def scene(built):
    rom, sym = built
    result = run_rom(rom, sym, lua("apu_log.lua") + lua("arena_audio.lua"), timeout_s=250, allow_lag=True)      # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
SOUNDS = yaml.safe_load((ARENA / "config" / "audio.yaml").read_text()).get("sounds", [])
@pytest.fixture(scope="module", params=range(max(len(SOUNDS), 1)), ids=lambda k: SOUNDS[k]["name"] if SOUNDS else "none")
def dr9(built, request):
    """Engine fix list item 11: the arena has real sound effects, so the busy streams play each of them in turn (effect index k, request k + 1), not only effect 0."""
    rom, sym = built
    result = run_rom(rom, sym, lua("arena_dr9.lua", f"MARS_FRAMES = {MARS_FRAMES}\nINTRO_FRAMES = {INTRO_FRAMES}\nSFX_REQ = {request.param + 1}\n"), timeout_s=900, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def events(scene):
    out = []
    for item in scene.info["events"].split(";"):
        parts = item.split(":")
        out.append((int(parts[0]), parts[1], int(parts[2]) if len(parts) > 2 else None))
    return out
def test_the_audio_project_is_mars_and_the_jingle_cut_from_it_and_every_area_uses_mars():
    cfg = yaml.safe_load((ARENA / "config" / "audio.yaml").read_text())
    assert [t["name"] for t in cfg["tracks"]] == ["meadow", "intro"] and cfg["area_intro_jingle"] == "intro" and cfg["title_music"] == "meadow"
    areas = yaml.safe_load((ARENA / "config" / "areas.yaml").read_text())["areas"]
    assert [a["music"] for a in areas] == ["meadow", "meadow"]
@emulator
def test_the_area_music_starts_in_the_meadow_and_the_apu_is_written(scene):
    ev = events(scene)
    assert ev[0][1:] == ("play", 0), ev                                    # the Meadow's music (Mars) at boot
    assert ev[0][0] <= 10, ev
    assert int(scene.info["room_at_150"]) == 0 and int(scene.info["ticks_at_150"]) >= 120      # one update per NMI since the boot
    assert int(scene.info["speed"]) != 0                                    # the Sound_Engine is playing a song
    assert int(scene.info["apu_ticks_with_writes"]) >= 100, scene.info["apu_ticks_with_writes"]      # 120 frames, the APU is written on (nearly) every one
@emulator
def test_the_scroll_makes_no_request_and_the_area_change_stops_plays_the_jingle_then_the_area_music(scene):
    ev = events(scene)
    assert int(scene.info["scroll_events"]) == 1, ev                       # the boot play only: yard to armory (Transition_Scroll) asked for nothing
    assert int(scene.info["room_at_end"]) == 5
    rest = ev[1:]
    assert [e[1:] for e in rest] == [("stop", None), ("play", 1), ("play", 0)], ev      # R13.6: stop, jingle (song 1), then the Area music (song 0, Mars again)
    assert rest[2][0] - rest[1][0] >= AREA_INTRO_FRAMES, rest             # the jingle plays for the whole Area_Intro
    assert int(scene.info["speed_end"]) != 0
@emulator
def test_every_track_is_under_the_dr9_update_limit_with_both_effect_streams_busy(dr9):
    mars, intro = int(dr9.info["mars_max"]), int(dr9.info["intro_max"])
    print(f"DR9 arena: Mars worst tick {mars} cycles over {dr9.info['mars_ticks']} ticks; jingle {intro} cycles over {dr9.info['intro_ticks']} ticks (limit {SONG_LIMIT})")
    assert int(dr9.info["mars_ticks"]) >= MARS_FRAMES - 100 and int(dr9.info["intro_ticks"]) >= INTRO_FRAMES - 50
    assert 0 < mars < SONG_LIMIT, mars
    assert 0 < intro < SONG_LIMIT, intro

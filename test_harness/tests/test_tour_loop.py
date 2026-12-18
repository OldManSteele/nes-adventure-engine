"""Task 9.6, part 2: the tour's main loop (engine/src/tour.c) runs every kind of transition once. One emulator run drives the ROM with scripted input
(test_harness/lua/tour_loop.lua): a scroll each way (start - hub sideways, hub - climb vertically), the Area change both ways (climb up into the Canyon, arrival down into the
Meadow), the Door both ways, and a death with SELECT: after the spikes, and after an Area change in each direction. After each transition it checks the Room, the Area, the
Player position and state, the Camera, the transition length, the Area_Intro, the music request count, the Respawn_Location and the diagnostic row 3 of the HUD_Band.
Expected values come from the geometry and the connection table of games/tour (docs/engineering-notes/task-09/9.6-tour.md), not from an earlier run.
Part 3 (audio): the same run has the Sound_Engine playing (Mars, Theme, Blip: the songs of games/tour/audio) and checks that every music request becomes a real song change at the right frame
and that the APU is written on every sound update while music plays. The full recorded session (both mirroring switches, all marks, P21) is part 4. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import re
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
TOUR = REPO / "games" / "tour"
LUA = (HARNESS_DIR / "lua" / "apu_log.lua").read_text() + (HARNESS_DIR / "lua" / "tour_loop.lua").read_text()
emulator = pytest.mark.emulator
GROUNDED, AIRBORNE, CLIMBING, DEAD = 0, 1, 3, 6
FADE = 16                       # the default fade length (R13.1)
INTRO = 180                     # the default Area_Intro time (R13.1)
AREA_NAMES = {0: "MEADOW", 1: "CANYON"}
VERTICAL_ROOMS = {1}
FIELDS = "room area state x y vx vy cam hp tf music rs_room rs_x rs_y len intro maxcam mode song speed text".split()
FRAME_PERIOD = 29780            # CPU cycles between two NMIs (NTSC)
FP_OUT, FP_INTRO, FP_IN = 1, 2, 5                              # fd_phase (fade.h)
AUDIO = yaml.safe_load((TOUR / "config" / "audio.yaml").read_text())
SONG = {t["name"]: k for k, t in enumerate(AUDIO["tracks"])}   # song k is track k of audio.yaml
AREA_SONG = {k: SONG[a["music"]] for k, a in enumerate(yaml.safe_load((TOUR / "config" / "areas.yaml").read_text())["areas"])}
JINGLE = SONG[AUDIO["area_intro_jingle"]]
SPEED = {SONG[t["name"]]: int(re.search(r'FamiTrackerSpeed="(\d+)"', (TOUR / t["file"]).read_text()).group(1)) for t in AUDIO["tracks"]}    # the engine's song speed of each song (5, 10, 2: all different)
FRAME_LIMIT = 23980             # 29,780 less the NMI (1,900), the Sound_Engine (3,700) and the IRQs (200) of design 3.4 (the measured frame includes the interrupts inside it)
RESPAWN_EXTRA = 1               # the frame in which SELECT calls transition_respawn is a gameplay frame; the script counts from it, the fade runs from the next frame


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("tour_loop")
    assert build_project(TOUR, root / "build", tour=True) == 0
    out = root / "build" / "tour-tour"
    rom, sym = out / "tour-tour.nes", load_symbols(out / "tour-tour.lbl")
    result = run_rom(rom, sym, LUA, timeout_s=270, allow_lag=True)       # the Room loads lag by design; the cycle figures are checked below
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result


def step(run, name):
    """The results of one step: the values at the frame the step ended (`now`), the same after 8 idle frames (`later`) and the HUD row 3 and row 2 text at that time."""
    now, later, row3, row2 = run.info["step_" + name].split("|")
    parse = lambda s: dict(zip(FIELDS, (int(v) if v.lstrip("-").isdigit() else v for v in s.split(","))))
    n, l = parse(now), parse(later)
    n["row3"], n["row2"], n["later"] = row3, row2, l
    return n


def expect_row3(s):
    cam = s["later"]["cam"]
    room = s["later"]["room"]
    cx, cy = (0, cam) if room in VERTICAL_ROOMS else (cam, 0)
    assert s["row3"] == f"ROOM {room} CX {cx:03d} CY {cy:03d} {AREA_NAMES[s['later']['area']]:<6}"


def expect_row2(s):
    """The tour's status line: 28 characters, the Health as H nnn, X and Y with 4 digits (a standing Player: V and two zero digits, no sign)."""
    l = s["later"]
    assert (l["state"], l["vx"], l["vy"]) == (GROUNDED, 0, 0), s
    assert s["row2"] == f"GROUND H{l['hp']:03d} X{l['x']:04d} Y{l['y']:04d} V 00" and len(s["row2"]) == 28, s["row2"]
def arrived(s, room, x, y, kept=None):
    """After any transition: the Room, its Area and the position. After a fade or a Direct_Load the Entry_Position, standing with zero velocity (R14.16, R14.23). After a
    Transition_Scroll `kept` is the (state, vx, vy) that the Player had when it crossed the Doorway, and that it keeps (R14.23); the Entry_Position gives the position on the
    Transition_Axis, the other coordinate is the start value (R12.10: here it equals the entry's, because the tour walks along the Room's floor or ladder column)."""
    assert (s["room"], s["x"], s["y"]) == (room, x, y), s
    assert (s["state"], s["vx"], s["vy"]) == (kept or (GROUNDED, 0, 0)), s
    assert s["tf"] == 0
    expect_row3(s)
    expect_row2(s)


@emulator
def test_boot_in_room_0_with_the_starting_state_as_the_respawn_location(run):
    s = step(run, "boot")
    assert (s["room"], s["area"], s["x"], s["y"], s["cam"]) == (0, 0, 24, 152, 0)
    assert (s["rs_room"], s["rs_x"], s["rs_y"]) == (0, 24, 152)
    assert s["hp"] > 0 and s["len"] == 0
    expect_row3(s)
    expect_row2(s)


@emulator
def test_walking_right_scrolls_start_into_the_hub_and_left_scrolls_back_64_frames_each(run):
    a, b = step(run, "start_to_hub"), step(run, "hub_to_start")
    arrived(a, 2, 16, 152, (GROUNDED, 384, 0))
    assert a["maxcam"] == 768 - 256 and a["len"] == 64 and a["mode"] == 1 and a["intro"] == 0      # the Camera reached its bound in the 768 pixel Room
    arrived(b, 0, 736, 152, (GROUNDED, -384, 0))
    assert b["len"] == 64 and b["mode"] == 1 and b["cam"] == 512                                   # hub.west enters Room 0 at its last screen
    assert (a["music"], b["music"]) == (0, 0) and (a["rs_room"], b["rs_room"]) == (0, 0)           # a Transition_Scroll asks for no music and records no Respawn_Location


@emulator
def test_the_spikes_kill_and_select_respawns_at_the_starting_state_with_full_health_and_no_area_intro(run):
    boot, dead, s = step(run, "boot"), step(run, "spikes_kill"), step(run, "respawn_start")
    assert dead["state"] == DEAD and dead["hp"] == 0 and dead["later"]["state"] == DEAD and dead["tf"] == 0     # nothing moves a dead Player to another Room by itself
    arrived(s, 0, 24, 152)
    assert s["hp"] == boot["hp"] and s["intro"] == 0 and s["mode"] == 2
    assert s["len"] == 2 * FADE + 17 + RESPAWN_EXTRA                  # fade out, 17 load frames (a 48 Metatile Room), fade in
    assert (s["rs_room"], s["rs_x"], s["rs_y"]) == (0, 24, 152) and s["area"] == 0


@emulator
def test_the_hub_and_the_climb_scroll_vertically_52_frames_and_a_drop_through_enters_the_hub_standing_not_climbing(run):
    up, down, again = step(run, "hub_up"), step(run, "climb_down"), step(run, "hub_up_again")
    arrived(up, 1, 112, 440, (AIRBORNE, 0, -384))      # the jump through the up Doorway goes on in the climb
    assert up["len"] == 52 and up["mode"] == 1 and up["cam"] == 496 - 208 and up["intro"] == 0 and up["music"] == 0
    arrived(down, 2, 112, 24, (AIRBORNE, 0, 896))           # the hub's ladder column: R14.23 keeps CLIMBING only for a Player that left in CLIMBING, and no state requests it before task 18.3
    assert down["state"] != CLIMBING and down["len"] == 52 and down["mode"] == 1
    arrived(again, 1, 112, 440, (AIRBORNE, 0, -384))


@emulator
def test_the_climb_top_is_a_fade_into_the_canyon_with_the_area_intro_and_records_the_respawn_location(run):
    s = step(run, "area_up")
    arrived(s, 3, 112, 152)
    assert s["area"] == 1 and s["mode"] == 2 and s["intro"] == 1 and s["text"] == "CANYON"           # the name on the black Playfield, from the generated Area name table
    assert s["len"] == 2 * FADE + 16 + INTRO                            # fade out, Area_Intro, 16 load frames (one screen), fade in
    assert s["music"] == 3                                              # stop, jingle, Area music
    assert (s["rs_room"], s["rs_x"], s["rs_y"]) == (3, 112, 152)        # the entry of the last Fade_Transition into another Area (R13.8)


@emulator
def test_death_in_the_canyon_respawns_at_the_arrival_entry_with_no_area_intro(run):
    s = step(run, "death_canyon")
    arrived(s, 3, 112, 152)
    assert s["area"] == 1 and s["intro"] == 0 and s["mode"] == 2 and s["len"] == 2 * FADE + 16 + RESPAWN_EXTRA
    assert s["hp"] == step(run, "boot")["hp"] and (s["rs_room"], s["rs_x"], s["rs_y"]) == (3, 112, 152)


@emulator
def test_the_door_opens_with_up_in_both_directions_with_no_area_intro_and_no_music_change_and_records_nothing(run):
    walk, door_in, door_out = step(run, "arrival_to_corridor"), step(run, "door_in"), step(run, "door_out")
    arrived(walk, 4, 16, 152, (GROUNDED, 384, 0))
    assert walk["len"] == 64 and walk["mode"] == 1 and walk["cam"] == 0
    arrived(door_in, 5, 112, 152)
    assert door_in["mode"] == 2 and door_in["intro"] == 0 and door_in["len"] == 2 * FADE + 16 and door_in["area"] == 1 and door_in["music"] == 0
    arrived(door_out, 4, 928, 152)
    assert door_out["mode"] == 2 and door_out["intro"] == 0 and door_out["len"] == 2 * FADE + 16 and door_out["music"] == 0
    assert door_in["maxcam"] == 768                                     # the Camera follows the hitbox centre (936) on the screen centre (R2.13): 936 - 128 = 808, clamped to the bound 768 (it was 766 with the right edge of the central third)
    assert door_out["cam"] == 768                                       # the Direct_Load centres the Player and clamps to the bound (R14.17)
    for s in (walk, door_in, door_out):
        assert (s["rs_room"], s["rs_x"], s["rs_y"]) == (3, 112, 152)    # a Door and a Transition_Scroll record no Respawn_Location


@emulator
def test_walking_back_down_is_an_area_intro_into_the_meadow_and_a_death_there_respawns_in_the_climb(run):
    back, down, dead = step(run, "corridor_to_arrival"), step(run, "area_down"), step(run, "death_meadow")
    arrived(back, 3, 224, 152, (GROUNDED, -384, 0))
    assert back["len"] == 64 and back["mode"] == 1 and back["intro"] == 0
    arrived(down, 1, 112, 24)
    assert down["area"] == 0 and down["intro"] == 1 and down["text"] == "MEADOW" and down["mode"] == 2 and down["music"] == 3
    assert down["len"] == 2 * FADE + 14 + INTRO                         # 14 load rows of a Vertical_Scrolling Room
    assert (down["rs_room"], down["rs_x"], down["rs_y"]) == (1, 112, 24)
    arrived(dead, 1, 112, 24)
    assert dead["area"] == 0 and dead["intro"] == 0 and dead["len"] == 2 * FADE + 14 + RESPAWN_EXTRA and dead["hp"] == step(run, "boot")["hp"]


@emulator
def test_frame_cycles_of_the_loop_stay_inside_the_budget_with_the_sound_engine_and_no_frame_lags_after_the_loads(run):
    g, cam, scroll, fade, respawn, trigger, lags = (int(v) for v in run.info["cycles"].split(","))
    print("cycles: gameplay", g, "camera", cam, "scroll", scroll, "fade", fade, "respawn", respawn, "trigger", trigger, "lag frames", lags)
    print("worst frames:", run.info["cycles_at"])
    assert max(g, cam, scroll, fade, respawn, trigger) <= FRAME_LIMIT
    assert lags == 0


def events(run, name):
    """The Sound_Engine calls of one step, in order: (frame in the step, play or stop, song, fd_phase, fd_t, the Playfield is black). The NMI makes them at the end of the frame whose main loop
    asked, after the PPU work, so fd_t and the palettes are those of that frame (fd_t is one more than the frame's own: fade_step counts it at the end)."""
    out = []
    for e in filter(None, run.info["events_" + name].split(";")):
        n, kind, song, phase, t, black = e.split(":")
        out.append(dict(n=int(n), kind=kind, song=int(song), phase=int(phase), t=int(t), black=black == "1"))
    return out


def stop_at_black(e):
    assert (e["kind"], e["phase"], e["black"]) == ("stop", FP_OUT, True) and e["t"] == 3 * (FADE // 4) + 1     # the frame of the fade-out that writes level 4 (black)


@emulator
def test_the_tracks_are_in_the_order_of_audio_yaml_and_the_tour_starts_the_music_of_its_first_area(run):
    assert SONG == {"meadow": 0, "canyon": 1, "intro": 2} and AREA_SONG == {0: 0, 1: 1} and JINGLE == 2
    assert len(set(SPEED.values())) == 3                                # the song speed tells the songs apart in the checks below
    init_song = int(run.info["audio"].split(",")[4])
    assert init_song == AREA_SONG[0]                                    # audio_init starts song 0, the Meadow's
    boot = step(run, "boot")
    assert boot["song"] == AREA_SONG[0] and boot["speed"] == SPEED[AREA_SONG[0]]
    assert [(e["kind"], e["song"]) for e in events(run, "boot")] == [("play", AREA_SONG[0])]


@emulator
def test_a_scroll_a_door_and_a_death_in_the_same_area_never_change_the_song(run):
    for name, song in (("start_to_hub", 0), ("hub_to_start", 0), ("start_to_hub_again", 0), ("spikes_kill", 0), ("hub_up", 0), ("climb_down", 0), ("hub_up_again", 0),
                       ("arrival_to_corridor", 1), ("door_in", 1), ("door_out", 1), ("corridor_to_arrival", 1)):
        assert events(run, name) == [], name
        assert step(run, name)["song"] == song and step(run, name)["speed"] == SPEED[song], name


@emulator
def test_an_area_change_stops_the_music_when_black_plays_the_jingle_in_the_intro_and_starts_the_new_song_at_the_first_fade_in_frame(run):
    for name, incoming in (("area_up", 1), ("area_down", 0)):
        stop, jingle, area = events(run, name)
        stop_at_black(stop)
        assert (jingle["kind"], jingle["song"], jingle["phase"], jingle["t"], jingle["black"]) == ("play", JINGLE, FP_INTRO, 1, True), name       # the first frame of the Area_Intro
        assert (area["kind"], area["song"], area["phase"], area["t"]) == ("play", incoming, FP_IN, 1), name                                         # the first frame of the fade-in
        assert jingle["n"] - stop["n"] == FADE // 4 and area["n"] - jingle["n"] == step(run, name)["len"] - 2 * FADE, name                  # the intro and the load frames
        assert step(run, name)["song"] == incoming and step(run, name)["speed"] == SPEED[incoming]
    assert step(run, "area_up")["later"]["song"] == AREA_SONG[1] and step(run, "area_down")["later"]["song"] == AREA_SONG[0]


@emulator
def test_a_respawn_stops_the_music_when_black_and_starts_the_area_music_at_the_first_fade_in_frame_with_no_jingle(run):
    for name, song in (("respawn_start", 0), ("death_canyon", 1), ("death_meadow", 0)):
        stop, area = events(run, name)
        stop_at_black(stop)
        assert (area["kind"], area["song"], area["phase"], area["t"]) == ("play", song, FP_IN, 1), name
        assert step(run, name)["song"] == song and step(run, name)["speed"] == SPEED[song]
        assert area["n"] - stop["n"] == (FADE // 4) + step(run, name)["len"] - 2 * FADE - RESPAWN_EXTRA + 0, name        # the rest of the fade-out, the load frames, then the fade-in


@emulator
def test_the_apu_is_written_on_every_sound_update_while_music_plays_and_the_nmi_and_main_loop_fit_the_frame(run):
    playing, fewest, silent, stopped, _ = (int(v) for v in run.info["audio"].split(","))
    nmi_max = int(run.info["nmi_max"])
    g, cam, scroll, fade, respawn, trigger = (int(v) for v in run.info["combined"].split(","))
    print("sound updates with music playing", playing, "fewest APU writes in one", fewest, "updates with none", silent, "updates with the music stopped", stopped)
    print("whole NMI worst", nmi_max, "NMI + main loop: gameplay", g, "camera", cam, "scroll", scroll, "fade", fade, "respawn", respawn, "trigger", trigger)
    assert playing > 2000 and silent == 0 and fewest >= 1
    assert stopped > 0                                                  # the black frames of the fades have no music
    assert max(g, cam, scroll, fade, respawn, trigger) <= FRAME_PERIOD

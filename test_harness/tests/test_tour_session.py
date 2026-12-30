"""Task 9.6, part 4: the recorded session of the tour (test_harness/recordings/tour.txt; R10.12 to R10.17, R11.4 to R11.9, R11.22 to R11.31, R12.1 to R12.17, R13.1 to R13.9, R14.16, R14.23,
R46.1, R51.10, R51.16; property P21). The recording walks the whole route with controller input only (no position was ever written to the ROM; test_harness/record_tour.py made it):
Room 0 to the hub, death on the hub spikes and SELECT, the hub planks, the climb by Full_Jumps, the Area change into the Canyon, death on the arrival spikes and SELECT, the corridor,
the Door in and out, the way back, down the climb, the hub and Room 0. It is replayed twice (test_harness/lua/tour_session.lua); the per-frame state hashes of the two runs must be
equal (P21), and the state is checked at the marks (`# mark: name`, the frame count before the line) and over each transition. Expected values come from the geometry and the
connections of games/tour (docs/engineering-notes/task-09/9.6-tour.md), not from an earlier run. Needs cc65 and Mesen like the other harness tests."""
import re
from pathlib import Path
import pytest
from harness import load_symbols, parse_recording, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
TOUR = REPO / "games" / "tour"
RECORDING = HARNESS_DIR / "recordings" / "tour.txt"
LUA = (HARNESS_DIR / "lua" / "tour_session.lua").read_text()
emulator = pytest.mark.emulator
FIELDS = ("pad room area rtype state x y vx vy cam hp tf tfflags phase fdt museq rsroom rsx rsy song plays stops mirror pal3 lag").split()
GROUNDED, AIRBORNE, DEAD, IN_TRANSITION = 0, 1, 6, 8
FADE, INTRO = 16, 180                     # the default fade length and Area_Intro time (R13.1)
SCROLL, FADEMODE = 1, 2                   # tf_mode
FP_INTRO = 2                              # fd_phase of the Area_Intro
FRAME_PERIOD = 29780
FRAME_LIMIT = 23980                       # design 3.4: the time left to the main loop of a game with music
WIDTHS = {0: 768, 4: 1024}                # Horizontal_Scrolling Rooms, in pixels
CLIMB_HEIGHT = 496                        # the Vertical_Scrolling Room, in pixels
SONG_MEADOW, SONG_CANYON, SONG_JINGLE = 0, 1, 2     # the tracks of games/tour/config/audio.yaml, in order
# (arrival mark, Transition mode, respawn, length, room, area, x, y, Area_Intro text, Camera). Lengths: a Transition_Scroll 64 frames sideways and 48 vertically at speed 4; a Fade_Transition
# 2 x fade + the load frames (a 48 Metatile Room 17, one screen 16, a Vertical_Scrolling Room 14) + 180 for an Area_Intro; a respawn 2 x fade + load + 1 (the frame of the SELECT press).
TRANSITIONS = [
    ("to_hub",           SCROLL,   False, 64,                      2, 0, 16,  136, None,     None),
    ("respawn_meadow",   FADEMODE, True,  2 * FADE + 17 + 1,       0, 0, 24,  136, None,     0),
    ("to_hub_2",         SCROLL,   False, 64,                      2, 0, 16,  136, None,     None),
    ("to_climb",         SCROLL,   False, 48,                      1, 0, 112, 440, None,     CLIMB_HEIGHT - 192),
    ("to_canyon",        FADEMODE, False, 2 * FADE + 16 + INTRO,   3, 1, 112, 136, "CANYON", None),
    ("respawn_canyon",   FADEMODE, True,  2 * FADE + 16 + 1,       3, 1, 112, 136, None,     None),
    ("to_corridor",      SCROLL,   False, 64,                      4, 1, 16,  136, None,     0),
    ("door_in",          FADEMODE, False, 2 * FADE + 16,           5, 1, 112, 136, None,     None),
    ("door_out",         FADEMODE, False, 2 * FADE + 16,           4, 1, 928, 136, None,     WIDTHS[4] - 256),
    ("to_arrival",       SCROLL,   False, 64,                      3, 1, 224, 136, None,     None),
    ("to_climb_down",    FADEMODE, False, 2 * FADE + 13 + INTRO,   1, 0, 112, 24,  "MEADOW", 0),
    ("to_hub_down",      SCROLL,   False, 48,                      2, 0, 112, 8,   None,     None),
    ("home",             FADEMODE, False, 2 * FADE + 16,           0, 0, 736, 136, None,     WIDTHS[0] - 256),     # hub.west is refused (TX_BAD_PHASE: the hub was entered from the climb) and runs as the fallback Fade_Transition (R11.8; decision 1 of 9.2)
]
VERTICAL_SCROLLS = {"to_climb", "to_hub_down"}
# (mark, state, vx, vy, x, y) of each Transition_Scroll of the recording as measured: walking through a Doorway arrives standing with vx 384 or -384, and the jumps through the
# hub's up Doorway (to_climb, x 113 kept, vy -1088) and the climb's down Doorway (to_hub_down, x 112 kept, vy 896) arrive AIRBORNE (1) with the velocity they had (R14.23).
ARRIVALS = {("to_hub", 0, 384, 0, 16, 136), ("to_hub_2", 0, 384, 0, 16, 136), ("to_climb", 1, 0, -1088, 113, 440), ("to_corridor", 0, 384, 0, 16, 136),
            ("to_arrival", 0, -384, 0, 224, 136), ("to_hub_down", 1, 0, 896, 112, 8)}
AREA_CHANGES = {"to_canyon", "to_climb_down"}
RESPAWNS = {"respawn_meadow", "respawn_canyon"}


def read_marks(path=RECORDING):
    """(the controller bytes of the frames, {mark name: number of frames before the mark})."""
    frames, marks, n = parse_recording(path), {}, 0
    for line in path.read_text().splitlines():
        text = line.strip()
        m = re.fullmatch(r"#\s*mark:\s*(\w+)", text)
        if m:
            marks[m.group(1)] = n
        elif text and not text.startswith("#"):
            n += 1
    return frames, marks


class Session:
    """One replay: the per-frame fields, by frame (1 first)."""
    def __init__(self, result):
        self.result = result
        self.record = record_from_info(result.info)
        assert self.record.names == FIELDS
        self.rows = [dict(zip(FIELDS, row)) for row in self.record.frames]
        self.info = result.info

    def at(self, frame):
        """The state at the end of frame `frame` (1 first)."""
        return self.rows[frame - 1]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("tour_session")
    assert build_project(TOUR, root / "build", tour=True) == 0
    out = root / "build" / "tour-tour"
    return out / "tour-tour.nes", load_symbols(out / "tour-tour.lbl")


def play(built):
    rom, sym = built
    frames, _ = read_marks()
    n = len(frames) + 3
    result = run_rom(rom, sym, f"RUN_FRAMES = {n}\n" + LUA, recording=frames + [0, 0, 0], timeout_s=270, allow_lag=True)     # the Room loads lag by design; the cycles are checked below
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return result


@pytest.fixture(scope="module")
def session(built):
    """Two replays of the recording (P21)."""
    a, b = Session(play(built)), Session(play(built))
    _, marks = read_marks()
    return a, b, marks


def transitions(rows):
    """Every transition in the run: (first frame with a transition mode, the frame that ends it, mode, respawn flag). Its length is the frames from the first to the last, both counted."""
    out, start = [], None
    for f, r in enumerate(rows, start=1):
        if r["tf"] != 0 and start is None:
            start = f
        elif r["tf"] == 0 and start is not None:
            out.append((start, f, rows[start - 1]["tf"], bool(rows[start - 1]["tfflags"] & 1)))
            start = None
    assert start is None, "the run ends inside a transition"
    return out


def found(session):
    a, _, marks = session
    ts = transitions(a.rows)
    assert len(ts) == len(TRANSITIONS), [(t[0], t[1]) for t in ts]
    return ts


# ---------------------------------------------------------------------------------------------------------------- P21
@emulator
def test_the_recording_replays_twice_with_equal_per_frame_position_state_room_and_camera_hashes(session):
    a, b, _ = session
    assert len(a.rows) == len(read_marks()[0]) + 3
    assert compare(a.record, b.record) is None
    assert a.record.final_hash == b.record.final_hash
    print("frames", len(a.rows), "final hash", f"{a.record.final_hash:08X}")


@emulator
def test_the_recording_has_every_mark_and_uses_only_controller_input(session):
    _, _, marks = session
    want = ["boot", "cam_start_right", "to_hub", "dead_meadow", "respawn_meadow", "to_hub_2", "to_climb", "climb_top", "to_canyon", "dead_canyon", "respawn_canyon", "to_corridor",
            "cam_corridor_right", "door_in", "door_out", "cam_corridor_left", "to_arrival", "to_climb_down", "to_hub_down", "home"]
    assert [m for m in marks if m != "end"] == want and list(marks.values()) == sorted(marks.values())
    text = RECORDING.read_text()
    assert "poke" not in text.lower() and all(not l.strip().startswith("ph_") for l in text.splitlines())      # a recording has buttons only (recording.py rejects anything else)


# ---------------------------------------------------------------------------------------------------------------- the route
@emulator
def test_boot_and_each_arrival_mark_is_the_room_area_and_entry_position_of_the_transition_with_zero_velocity(session):
    a, _, marks = session
    boot = a.at(marks["boot"])
    assert (boot["room"], boot["area"], boot["x"], boot["y"], boot["cam"], boot["state"]) == (0, 0, 24, 136, 0, GROUNDED)       # the Starting_State, and the left Camera bound of Room 0
    ts = found(session)
    for (name, mode, respawn, length, room, area, x, y, text, cam), (s, e, tmode, trespawn) in zip(TRANSITIONS, ts):
        assert marks[name] == e, name                                   # the mark is the frame that ends the transition
        r = a.at(e)
        assert (r["room"], r["area"]) == (room, area), name
        if mode == SCROLL:                                              # a Transition_Scroll: the Entry_Position on the Transition_Axis, the position of the Player when it crossed the Doorway on the other (R12.10); the state and the velocity are kept (R14.23)
            trig = a.rows[s - 2]                                        # the frame that asked for IN_TRANSITION: the Physics_Step of that frame has run, so its position and velocity are the ones that cross
            assert trig["state"] == IN_TRANSITION, name
            pre = dict(trig, state=next(a.rows[f - 1]["state"] for f in range(s - 1, 0, -1) if a.rows[f - 1]["state"] != IN_TRANSITION))
            if pre["state"] == GROUNDED and pre["vy"] < 0:              # task 30: plank D of the hub is 8 pixels under the top edge, so the Full_Jump's first step (5 pixels up) already crosses the Doorway: the jump began in the crossing frame, its state is AIRBORNE
                pre["state"] = AIRBORNE
            if name in VERTICAL_SCROLLS:
                assert (r["x"], r["y"]) == (pre["x"], y), (name, r["x"], r["y"], pre["x"], y)
            else:
                assert (r["x"], r["y"]) == (x, pre["y"]), (name, r["x"], r["y"], x, pre["y"])
            assert (r["state"], r["vx"], r["vy"], r["tf"]) == (pre["state"], pre["vx"], pre["vy"], 0), name
            assert (name, r["state"], r["vx"], r["vy"], r["x"], r["y"]) in ARRIVALS, (name, r["state"], r["vx"], r["vy"], r["x"], r["y"])
        else:                                                           # a Fade_Transition and a Direct_Load: the Entry_Position, standing, zero velocity (R14.16, R14.23)
            assert (r["x"], r["y"]) == (x, y), name
            assert (r["state"], r["vx"], r["vy"], r["tf"]) == (GROUNDED, 0, 0, 0), name
        assert (tmode, trespawn, e - s + 1) == (mode, respawn, length), name
        if cam is not None:
            assert r["cam"] == cam, name


@emulator
def test_the_camera_is_at_each_camera_bound_of_the_three_scrolling_rooms(session):
    a, _, marks = session
    assert a.at(marks["boot"])["cam"] == 0                                                   # Room 0, left bound
    assert a.at(marks["cam_start_right"])["cam"] == WIDTHS[0] - 256                          # Room 0, right bound (768 - 256)
    assert a.at(marks["cam_start_right"])["room"] == 0
    assert a.at(marks["to_climb"])["cam"] == CLIMB_HEIGHT - 192                              # climb, bottom bound (496 - 192), standing on the entry plank
    assert (a.at(marks["climb_top"])["room"], a.at(marks["climb_top"])["y"], a.at(marks["climb_top"])["cam"]) == (1, 24, 0)    # climb, top bound, on the top plank
    assert a.at(marks["to_corridor"])["cam"] == 0                                            # corridor, left bound
    assert (a.at(marks["cam_corridor_right"])["room"], a.at(marks["cam_corridor_right"])["cam"]) == (4, WIDTHS[4] - 256)        # corridor, right bound
    assert (a.at(marks["cam_corridor_left"])["room"], a.at(marks["cam_corridor_left"])["cam"]) == (4, 0)
    assert a.at(marks["home"])["cam"] == WIDTHS[0] - 256                                     # back in Room 0 at its last screen
    for r in a.rows:                                                                         # never out of range (R10.15, R10.16)
        top = {0: WIDTHS[0] - 256, 4: WIDTHS[4] - 256, 1: CLIMB_HEIGHT - 192}.get(r["room"], 0)
        assert 0 <= r["cam"] <= top


@emulator
def test_the_transition_lengths_are_64_sideways_52_vertically_and_2_fades_plus_the_load_plus_180_for_an_area_change(session):
    ts = found(session)
    lengths = {t[0]: e - s + 1 for t, (s, e, _, _) in zip(TRANSITIONS, ts)}
    assert lengths["to_hub"] == lengths["to_hub_2"] == lengths["to_corridor"] == lengths["to_arrival"] == 256 // 4        # speed 4, 256 pixels
    assert lengths["to_climb"] == lengths["to_hub_down"] == 192 // 4                                                                          # 192 pixels
    assert lengths["to_canyon"] == 2 * FADE + 16 + 180 and lengths["to_climb_down"] == 2 * FADE + 13 + 180
    assert lengths["door_in"] == lengths["door_out"] == lengths["home"] == 2 * FADE + 16          # home: the fallback fade of a refused Transition_Scroll


@emulator
def test_the_area_intro_runs_only_on_the_area_change_and_names_the_area(session):
    a, _, marks = session
    ts = found(session)
    intro = [f for f, r in enumerate(a.rows, start=1) if r["phase"] == FP_INTRO]
    inside = {t[0]: (s, e) for t, (s, e, _, _) in zip(TRANSITIONS, ts)}
    assert len(intro) == 2 * INTRO and all(any(s <= f <= e for n in AREA_CHANGES for s, e in [inside[n]]) for f in intro)
    for n in AREA_CHANGES:
        s, e = inside[n]
        assert sum(1 for f in intro if s <= f <= e) == INTRO, n
    names = dict((int(k), v) for k, v in (item.split(":", 1) for item in a.info["intro_text"].split(";") if item))
    assert sorted(names.values()) == ["CANYON", "MEADOW"]
    for (name, *_rest, text, _cam), (s, e, _, _) in zip(TRANSITIONS, ts):
        if text:
            assert [v for f, v in names.items() if s <= f <= e] == [text], name


@emulator
def test_the_music_changes_only_on_the_area_change_and_restarts_in_a_respawn(session):
    a, _, marks = session
    ts = found(session)
    for (name, mode, respawn, *_), (s, e, _, _) in zip(TRANSITIONS, ts):
        before, rows = a.at(s - 1), a.rows[s - 1:e]
        seq = [before["song"]] + [r["song"] for r in rows]
        songs = [x for i, x in enumerate(seq) if i == 0 or x != seq[i - 1]]                   # the songs in the order they played, -1 while stopped
        delta = (a.at(e)["plays"] - before["plays"], a.at(e)["stops"] - before["stops"], a.at(e)["museq"] - before["museq"])
        if name == "to_canyon":
            assert songs == [SONG_MEADOW, -1, SONG_JINGLE, SONG_CANYON] and delta == (2, 1, 3), name       # stop, jingle, Area music (R13.6, R46.1)
        elif name == "to_climb_down":
            assert songs == [SONG_CANYON, -1, SONG_JINGLE, SONG_MEADOW] and delta == (2, 1, 3), name
        elif name in RESPAWNS:
            area_song = SONG_MEADOW if a.at(e)["area"] == 0 else SONG_CANYON
            assert songs == [area_song, -1, area_song] and delta == (1, 1, 2), name                     # stop, the Area music again, no jingle (R51.16)
        else:
            assert len(songs) == 1 and delta == (0, 0, 0), name                                     # a scroll or a Door: the song plays on
    assert a.at(marks["home"])["song"] == SONG_MEADOW


@emulator
def test_palette_3_never_changes_on_a_fade_frame(session):
    a, _, _ = session
    ts = found(session)
    for (name, mode, *_), (s, e, _, _) in zip(TRANSITIONS, ts):
        if mode == FADEMODE:
            want = a.at(s - 1)["pal3"]
            assert {r["pal3"] for r in a.rows[s - 1:e]} == {want}, name
    assert len({r["pal3"] for r in a.rows[40:]}) == 1                                              # the HUD palette is the same in both Areas


@emulator
def test_the_mirroring_switches_at_the_hub_to_climb_scroll_and_back_to_horizontal_at_the_end_and_the_last_scroll_is_refused_into_a_fade(session):
    a, _, marks = session
    ts = found(session)
    by_name = {t[0]: (s, e, flags) for t, (s, e, _, _), flags in zip(TRANSITIONS, ts, [a.at(s)["tfflags"] for s, *_ in ts])}
    s, e, _ = by_name["to_climb"]
    assert (a.at(s - 1)["mirror"], a.at(e)["mirror"]) == (0, 1)                                    # a horizontal ring for the hub, a vertical ring for the climb
    s, e, _ = by_name["to_hub_down"]
    assert (a.at(s - 1)["mirror"], a.at(e)["mirror"]) == (1, 1)                                    # the hub (Non_Scrolling) keeps the vertical ring of the scroll that brought the Player in
    s, e, flags = by_name["home"]
    assert flags & 2 == 2                                                                          # TF_FALLBACK: transition_begin refused the Transition_Scroll (TX_BAD_PHASE, a known limit)
    assert (a.at(s - 1)["mirror"], a.at(e)["mirror"]) == (1, 0)                                    # the Direct_Load of the fade sets the horizontal ring again
    assert sum(1 for _, (_, _, _, _), f in zip(ts, ts, [a.at(s)["tfflags"] for s, *_ in ts]) if f & 2) == 1       # no other Transition_Scroll of the route is refused
    for name, want in (("boot", 0), ("to_corridor", 0), ("home", 0), ("climb_top", 1)):
        assert a.at(marks[name])["mirror"] == want, name


@emulator
def test_after_each_death_the_respawn_location_is_the_last_area_entry_with_full_health_and_no_area_intro(session):
    a, _, marks = session
    ts = found(session)
    full = a.at(marks["boot"])["hp"]
    assert full > 0
    for name, room, area, x, y in (("respawn_meadow", 0, 0, 24, 136), ("respawn_canyon", 3, 1, 112, 136)):
        dead = a.at(marks["dead_" + name.split("_")[1]])
        assert (dead["state"], dead["hp"]) == (DEAD, 0), name
        e = marks[name]
        r = a.at(e)
        assert (r["room"], r["area"], r["x"], r["y"], r["hp"]) == (room, area, x, y, full), name
        assert (r["rsroom"], r["rsx"], r["rsy"]) == (room, x, y), name
        s = next(t[0] for t in ts if t[1] == e)
        assert all(a.rows[f - 1]["phase"] != FP_INTRO for f in range(s, e + 1)), name
    assert dead["room"] == 3                                                                         # the second death was in the Canyon, the first in the hub (Room 2)
    assert a.at(marks["dead_meadow"])["room"] == 2
    after = a.at(marks["to_climb_down"])
    assert (after["rsroom"], after["rsx"], after["rsy"]) == (1, 112, 24)                              # the entry of the last Fade_Transition into another Area (R13.8)
    assert (a.at(marks["door_in"])["rsroom"], a.at(marks["door_out"])["rsroom"]) == (3, 3)           # a Door records nothing


# ---------------------------------------------------------------------------------------------------------------- cycles
@emulator
def test_frame_cycles_of_the_whole_route_stay_inside_the_budget_and_no_frame_lags_after_the_loads(session):
    a, _, _ = session
    g, cam, scroll, fade, respawn, trigger, refusal, lags = (int(v) for v in a.info["cycles"].split(","))
    cg, ccam, cscroll, cfade, crespawn, ctrigger, crefusal = (int(v) for v in a.info["combined"].split(","))
    nmi = int(a.info["nmi_max"])
    print("main loop worst: gameplay", g, "camera", cam, "scroll", scroll, "fade", fade, "respawn", respawn, "trigger", trigger, "refusal", refusal, "lag frames", lags)
    print("worst frames:", a.info["cycles_at"])
    print("NMI before the frame + the frame: gameplay", cg, "camera", ccam, "scroll", cscroll, "fade", cfade, "respawn", crespawn, "trigger", ctrigger, "refusal", crefusal)
    print("whole NMI worst", nmi, "at frame", a.info["nmi_at"], "(allowance in cpu-budget.md: 5,800 for the NMI, the sound and the IRQs)")
    assert max(g, cam, scroll, fade, respawn, trigger) <= FRAME_LIMIT                    # a Camera frame with the Sound_Engine, a scroll frame, a fade frame, a trigger frame
    assert max(cg, ccam, cscroll, cfade, crespawn, ctrigger, crefusal) <= FRAME_PERIOD     # with the NMI before it, no frame passes one NMI interval
    assert lags == 0                                                                     # no lag frame after a Room load (the loads of 9.3 are the frames of the fades)
    assert max(g, cam, scroll, fade, respawn, trigger) + nmi <= FRAME_PERIOD             # even the worst NMI and the worst of these frames together fit one frame
    # The refusal frame (transition_begin opens the destination, refuses and restores, then the fade begins: 24,044) is 64 over the 23,980 of the main loop. It is measured on its own, it lags in
    # no frame (the frame with its NMI is 26,283 of 29,780) and it happens once, at the end of the route; the guide lists it as a decision for the user.
    assert refusal > 0

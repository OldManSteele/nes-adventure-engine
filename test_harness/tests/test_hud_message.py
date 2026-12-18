"""Task 13.1 part F: the HUD_Message_Line of the --hud ROM (`nesbuild build games/hud_demo --hud`; engine/src/hud_a.s, hud.c, tour.c action 9; R45.27, R47, design 5.10 and 5.13, decision 12 of docs/spec-proposals/hud-13-1.md).
One emulator run (test_harness/lua/hud_message.lua, with scroll_check.lua before it) drives the demo with the test controls (START steps the test action, B does it; action 9 "send message" sends message 0, 1, 0, 1
of text.yaml `hud_messages`; the run sets which one) and records the Tiles of rows 2 and 3 with the message state and the state of the other elements, and, for each frame of some stretches, the Tiles of the line.
The expected Tiles come from a model that does not use the Engine's method: the C2 to E model of test_hud_name_health.py and test_hud_meter.py (name, bar, meter, icons from the state that the run read), and over it
the message string from text.yaml as font Tiles (ASCII code - 32, one Tile a character) starting at the line's x; a newer message that is shorter than the one it replaces leaves the band's background (the stripe
Tiles of the column in rows 0, 1 and 3, the space Tile in row 2) up to the end of the older one. A message shows for `message_frames` frames after it is drawn, then the line is cleared and every element that it
covered is drawn again. Two runs: the demo (the line is row 3, over the Health bar and the lower row of the icons) and a copy with the line in row 2 (over the name, the Weapon_Meter and the upper row of the icons).
Also: a message while a Fade_Transition runs and across a Room load, the Player moves while a message shows, a ring with too few free bytes leaves the message pending, the PPU buffer never holds more than its 125
bytes, the HUD queues at most 40 units a frame, the cycles of hud_update (draw, replace, clear, redraw, steady) against the 800 of the design 3.4 HUD row. Needs cc65 and Mesen like the other harness tests.
Long tests: none (two runs of about 3 minutes each; run them one at a time: `-k row3`, `-k row2`)."""
import shutil
import pytest
import yaml
from harness.hud_model import background, screen     # noqa: F401  (the model moved to harness/hud_model.py in part G)
from test_hud_meter import INDEX as METER_INDEX, meter_tiles, shows     # noqa: F401
from test_hud_name_health import HARNESS_DIR, HUD, HUD_DEMO, HUD_ROW_CYCLES, HUD_UNITS_CAP, MAX_HEALTH, RING_CAP, STRIPE, build_and_run, expected, font, icon_extra

emulator = pytest.mark.emulator
TEXT = yaml.safe_load((HUD_DEMO / "config" / "text.yaml").read_text())
MESSAGES = list(TEXT["hud_messages"].values())
LINE = HUD["elements"]["message_line"]
FRAMES = LINE["message_frames"]
WIDTH = LINE["width"]
SEGMENT = 10                # the Tiles of an entry of the message job (hud_a.s MSG_SEG)
NAMES = ("steady", "msg_new", "msg_replace", "msg_clear", "msg_redraw")


def line_y_hud(y):
    hud = yaml.safe_load(yaml.safe_dump(HUD))
    hud["elements"]["message_line"]["y"] = y
    return hud


def parse_state(text):
    head, tiles = text.split("|")
    v = [int(x) for x in head.split(",")]
    keys = ("mon", "msid", "mst", "mtm", "health", "max", "sel", "type", "val", "mask0", "mask1", "x", "ph_state")
    state = dict(zip(keys, v))
    state["mask"] = state["mask0"] | state["mask1"] << 8
    return state, [int(t) for t in tiles.split(",")]


def test_the_model_itself():
    assert [len(m) for m in MESSAGES] == [11, 28] and WIDTH == 28 and FRAMES == 120
    state = {"mon": 11, "msid": 0, "health": 50, "max": 50, "sel": 0, "type": 0xFF, "val": 0, "mask": 0}
    at = (LINE["y"] - 2) * 32 + LINE["x"]
    row = screen(state, HUD)
    assert row[at: at + 11] == font("DOOR LOCKED") and row[at + 11] == background(LINE["y"], LINE["x"] + 11, 1)[0]        # the string, then the band's own Tile of the next column (the line covers 11 Tiles)
    state["mon"] = 0
    row = screen(state, HUD)
    bar = HUD["elements"]["health_bar"]
    i = (bar["y"] - 2) * 32 + bar["x"]
    assert row[i: i + bar["width"]] == [bar["tile"]] * bar["width"] and row[i + bar["width"]: i + bar["width"] + 2] == background(bar["y"], bar["x"] + bar["width"], 2)       # a full bar, then the band
    assert background(3, 2, 3) == [STRIPE, STRIPE + 1, STRIPE] and background(2, 2, 3) == [0, 0, 0]
def make_run(tmp_path_factory, hud):
    root = tmp_path_factory.mktemp("hud_msg")
    project = HUD_DEMO
    if hud is not HUD:
        project = root / "hud_demo"
        shutil.copytree(HUD_DEMO, project)
        (project / "config" / "hud.yaml").write_text(
            (HUD_DEMO / "config" / "hud.yaml").read_text().replace("message_line: {x: 2, y: 3,", f"message_line: {{x: 2, y: {hud['elements']['message_line']['y']},"))
        assert yaml.safe_load((project / "config" / "hud.yaml").read_text()) == hud
    msg = hud["elements"]["message_line"]
    prelude = f"local LINE_ADDR, LINE_W = {0x2000 + msg['y'] * 32 + msg['x']}, {msg.get('width', 28)}\n"
    return build_and_run(root, project, prelude + (HARNESS_DIR / "lua" / "hud_message.lua").read_text(), 330)


HUD_ROW2 = line_y_hud(2)


@pytest.fixture(scope="module", params=[("row3", HUD), ("row2", HUD_ROW2)], ids=["row3", "row2"])
def case(request, tmp_path_factory):
    name, hud = request.param
    return make_run(tmp_path_factory, hud), hud


def snap(run, key):
    return parse_state(run.info["s_" + key])


def series(run, name):
    out = []
    for item in run.info["r_" + name].split(";"):
        mon, mst, mtm, units, pal, tiles = item.split(":")
        out.append({"mon": int(mon), "mst": int(mst), "mtm": int(mtm), "units": int(units), "pal": int(pal), "line": [int(t) for t in tiles.split(",")]})
    return out


def check(case, key):
    run, hud = case
    state, tiles = snap(run, key)
    assert tiles == screen(state, hud), (key, state)
    return state


# ---- what the line shows
@emulator
def test_no_message_leaves_the_band_as_the_elements_draw_it(case):
    state = check(case, "boot")
    assert state["mon"] == 0 and state["mst"] == 0
    check(case, "steady_end")


@emulator
def test_the_state_under_the_line_is_not_trivial(case):
    state = check(case, "base")
    assert state["health"] == MAX_HEALTH - 5 and state["mask"] & (1 << 3 | 1 << 4 | 1 << 9) and shows(state) == ("uses", 10)     # a part of the bar, three icons, a number in the meter


@emulator
@pytest.mark.parametrize("key,mid", [("m0", 0), ("m1", 1)])
def test_a_message_is_drawn_left_aligned_in_the_line_over_what_is_there(case, key, mid):
    run, hud = case
    state = check(case, key)
    assert state["mon"] == len(MESSAGES[mid]) and state["msid"] == mid and state["mst"] == 0
    _s, tiles = snap(run, key)
    msg = hud["elements"]["message_line"]
    at = (msg["y"] - 2) * 32 + msg["x"]
    assert tiles[at: at + state["mon"]] == font(MESSAGES[mid])


@emulator
@pytest.mark.parametrize("key", ["m0_cleared", "m1_cleared"])
def test_after_the_message_time_the_line_is_cleared_and_everything_it_covered_is_drawn_again(case, key):
    state = check(case, key)
    assert state["mon"] == 0 and state["mst"] == 0 and state["mtm"] == 0
    assert shows(state) == ("uses", 10)


@emulator
@pytest.mark.parametrize("name,mid", [("m0", 0), ("m1", 1)])
def test_a_message_shows_for_exactly_message_frames_frames(case, name, mid):
    run, hud = case
    s = series(run, name)
    msg = font(MESSAGES[mid])
    on = [i for i, f in enumerate(s) if f["line"][: len(msg)] == msg]
    shown = on[0]
    gone = next(i for i, f in enumerate(s) if i > shown and f["line"][: len(msg)] != msg)
    assert gone - shown == FRAMES                                       # the line holds the whole string for message_frames frames (the same flush delay at both ends)
    assert on == list(range(shown, gone))
    drawn = next(i for i, f in enumerate(s) if f["mon"])
    assert drawn <= shown <= drawn + 3 + -(-len(msg) // SEGMENT)         # the job is set up in a frame, then one entry a frame, then the flush
    entries = [f["units"] for f in s[drawn - 1: shown + 2] if f["units"]]
    assert sum(u - 6 for u in entries) == len(msg) and all(u <= SEGMENT + 6 for u in entries)      # the string alone, in entries of at most 10 Tiles (one a frame), nothing else queued around it
    assert len(entries) == -(-len(msg) // SEGMENT)


@emulator
def test_a_newer_message_replaces_the_current_one_and_restarts_the_time(case):
    run, hud = case
    state = check(case, "r1")
    assert state["msid"] == 1 and state["mon"] == WIDTH
    state = check(case, "replaced")                                      # the shorter message leaves the background where the longer one was
    assert state["msid"] == 0 and state["mon"] == WIDTH                  # the line covers what the longer one covered
    s = series(run, "replaced")
    long, short = font(MESSAGES[1]), font(MESSAGES[0])
    line = hud["elements"]["message_line"]
    final = short + background(line["y"], line["x"] + len(short), WIDTH - len(short))        # the string, then the background where the longer message was
    first = next(i for i, f in enumerate(s) if f["line"] == long)
    second = next(i for i, f in enumerate(s) if i > first and f["line"] == final)
    gone = next(i for i, f in enumerate(s) if i > second and f["line"][: len(short)] != short)
    assert 20 <= second - first <= 40 and gone - second == FRAMES         # the time of the second message runs from its own draw
    check(case, "replaced_cleared")


@emulator
def test_a_message_sent_while_the_line_is_clearing_is_drawn_over_the_elements_that_come_back(case):
    run, hud = case
    state, _tiles = snap(run, "clearing")
    assert state["mon"] == 0                                              # the frame of the clear: the elements are being drawn again, the message that follows is sent now
    state = check(case, "clr_sent")
    assert state["mon"] == WIDTH and state["msid"] == 1                   # all elements are drawn again, and the message is on top of them
    check(case, "clr_cleared")


@emulator
def test_gameplay_goes_on_while_a_message_shows(case):
    run, hud = case
    x0, x1 = int(run.info["x_before"]), int(run.info["x_after"])
    assert x1 > x0 + 20                                                    # right held for 40 frames while the message shows: the Player moved
    state = check(case, "moving")
    assert state["mon"] == WIDTH and 0 < state["mtm"] < FRAMES - 30 and state["ph_state"] != 0xFF
    assert int(run.info["mtm_moving"]) == state["mtm"]
    check(case, "move_cleared")


@emulator
def test_a_message_that_does_not_fit_the_ring_stays_pending_for_the_next_frame(case):
    run, hud = case
    assert int(run.info["squeeze_mst"]) & 0x10 and run.info["squeeze_mps"] == "0"                       # the job (its bit) is still running and has not moved on
    assert run.info["squeeze_units"] == "0" and run.info["squeeze_tail_moved"] == "0"                   # nothing was queued
    state, _tiles = snap(run, "squeezed")
    assert state["mon"] == WIDTH                                           # the job began (the line covers its Tiles); the entries follow when the ring has room
    state = check(case, "squeezed_drawn")
    assert state["mon"] == WIDTH and state["msid"] == 1


@emulator
def test_an_element_that_draws_while_a_message_shows_does_not_leave_it_damaged(case):
    run, hud = case
    state = check(case, "over")
    assert state["mon"] == WIDTH and state["health"] == MAX_HEALTH - 5 - 5     # the Health bar was drawn again while the message showed, and the message was drawn again over it
    state = check(case, "over_cleared")
    assert state["mon"] == 0


@emulator
def test_a_flash_that_runs_while_a_message_shows_keeps_its_phases_and_does_not_make_the_message_redraw(case):
    run, hud = case
    s = series(run, "flash_msg")
    shown = [i for i, f in enumerate(s) if f["mon"]]
    window = s[shown[0]: shown[-1] + 1]
    assert len(window) >= FRAMES
    colours = [f["pal"] for f in window]
    assert len(set(colours)) == 2                                         # normal and highlight colour of the meter
    runs, length = [], 1
    for a, b in zip(colours, colours[1:]):
        if a == b:
            length += 1
        else:
            runs.append(length)
            length = 1
    interior = runs[1:]                                                   # (the first run began before the window)
    assert len(interior) >= 20 and set(interior) <= {4, 5, 6, 7, 8}       # a phase is 4 frames; a frame of the message's own job may delay the next event (the count goes on, the event waits a frame or more)
    assert interior.count(4) >= len(interior) - 2
    assert not any(f["mst"] & 4 for f in s)                               # no redraw request for the palette writes
    msg = font(MESSAGES[1])
    assert window[len(window) // 2]["line"][: len(msg)] == msg
    state = check(case, "flash_msg_mid")
    assert state["mon"] == WIDTH and state["val"] == 3                    # the message shows over the elements, the weapon is at the threshold
    check(case, "flash_msg_end")                                           # cleared, and the covered elements are back (the meter flashes under it)
    state = check(case, "flash_gone")
    assert state["type"] == 0xFF and state["mon"] == 0


# ---- a Fade_Transition
@emulator
def test_a_message_sent_during_a_fade_shows_after_the_room_load_and_is_cleared_in_time(case):
    run, hud = case
    state = check(case, "cellar_a")
    assert state["mon"] == WIDTH and int(run.info["fade_mon"]) == WIDTH      # the Room load wrote the band, the message was drawn again over it
    assert 0 < state["mtm"] <= FRAMES
    check(case, "cellar_cleared")
    s = series(run, "fade")
    assert len(s) > 30 and any(f["mon"] for f in s)


@emulator
def test_a_message_that_shows_when_a_fade_starts_is_drawn_again_by_the_room_load(case):
    run, hud = case
    state = check(case, "yard_a")
    assert state["mon"] == len(MESSAGES[0]) and int(run.info["yard_mon"]) == len(MESSAGES[0])
    check(case, "yard_cleared")


# ---- caps and cycles
@emulator
def test_the_ppu_buffer_and_the_hud_units_stay_inside_their_caps(case):
    run, _hud = case
    assert int(run.info["frames"]) >= 1200
    assert int(run.info["max_ring"]) <= RING_CAP
    assert 0 < int(run.info["max_units"]) <= HUD_UNITS_CAP
    assert int(run.info["max_nmi_bytes"]) <= 80 - 6
    assert int(run.info["max_units"]) == SEGMENT + 6                    # a full entry of the job is the dearest message step


@emulator
def test_the_message_steps_and_the_steady_frame_are_inside_the_design_hud_row(case):
    run, _hud = case
    names = ("steady_inf", "steady_uses", "showing", "msg_setup", "msg_draw", "msg_clear", "msg_cover", "msg_redraw")
    cyc = {k: int(run.info.get("cyc_" + k, 0)) for k in names}
    part = {k: int(run.info.get("cyc_part_" + k, 0)) for k in names if k.startswith("msg_")}
    count = {k: int(run.info.get("n_" + k, 0)) for k in names}
    print("hud_update cycles (jsr and rts included, worst clean sample):", cyc, "the message's share:", part, count)
    for k in names:
        assert count[k] >= 1, k                                           # samples without an interrupt inside hud_update
        assert cyc[k] <= HUD_ROW_CYCLES, (k, cyc[k])                      # design 3.4 "HUD build": 800 cycles
    assert cyc["steady_inf"] <= 110                                       # part E: 76; the message line's two tests add 7 and 11 cycles
    assert cyc["steady_inf"] <= cyc["showing"] < cyc["msg_setup"] < cyc["msg_draw"]

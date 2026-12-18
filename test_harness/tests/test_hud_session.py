"""Task 13.1 part G: the recorded session of the --hud ROM (test_harness/recordings/hud.txt; R45.2, R45.3, R45.4, R45.14, R45.15, R45.22, R45.27, R23.31, R11.8, R12.1; property P21), on both layouts
(layout 2 = games/hud_demo and layout 1 = the older layout that make_hud_demo.py --layout 1 writes to a temporary directory; the Rooms and the physics are the same, so one recording serves both). The recording was made by test_harness/record_hud.py (a driver that
plays with controller input only, no value was written to the ROM): damage and heal, the timed and the use-limited Temporary_Weapon, the three Abilities (icons), a Special_Item with Item_Ammo and one
without, SELECT through them, fires to the Ammo_Warning and to the flash threshold, both messages (one while walking), the Door (Fade_Transition with the Area_Intro) in and out, the east Doorway
(Transition_Scroll) to the annex and back, a death at 0 Health with a Temporary_Weapon (the meter keeps showing it while the Player is dead, decision 31), and the respawn (the meter returns to infinity). Replayed twice per layout (test_harness/lua/hud_session.lua); the per-frame hashes of the two
runs must be equal (P21).
On EVERY frame from the end of the boot's Room load (frame 15; the band is blank or half drawn before it): the nametable rows 0 to 3 equal the Python reference model (harness/hud_model.py) for the state of the ROM that the frame shows. The ROM draws a change over a few frames (an
icon row, a message entry, a Health bar a frame after the hit), so a frame in which the model's inputs (Health, weapon state, Ability_Mask, message) are the same from 24 frames before to 6 frames after must equal the
model exactly, and any other frame must hold, in every Tile, a value that the model had for one of the frames from 24 before to 6 after (or, in the message line, the band's own background while a cleared message's elements are drawn again). Also on every frame: the HUD_Band scroll is zero and the Playfield scroll is the Camera's
(R45.14: scroll_check.lua at the split, and the Camera of the Non_Scrolling Rooms is 0), the PPU buffer never holds more than its 125 bytes, the HUD queues at most 40 units a frame, palette 3 colours 2 and 3 never
change and colour 1 is the Weapon_Meter's normal or highlight colour, and no frame lags outside the load frames (the figures are printed). Needs cc65 and Mesen like the other harness tests.
Long tests: none (two replays of 2,900 frames per layout, about 1 minute each; `-k layout1`, `-k layout2`)."""
import re
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, parse_recording, run_rom
from harness.hud_model import ABILITY_IDS, layout_project, STRIPE, band, font, icon_extra, meter_index, meter_tiles, shows, MESSAGES
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
RECORDING = HARNESS_DIR / "recordings" / "hud.txt"
LUA = (HARNESS_DIR / "lua" / "hud_session.lua").read_text()
SCROLL_CHECK = (HARNESS_DIR / "lua" / "scroll_check.lua").read_text()
emulator = pytest.mark.emulator
AREA_R0, AREA_R1 = 8, 10
FIELDS = ("pad room area state x y cam camx camy tf fdphase health maxhp sel ttype tval ammo0 ammo1 ammo2 ammo3 ammo4 ammo5 mask0 mask1 mon msid mst mtm dirty fl act ring units nmibytes "
          "pal1 pal2 pal3 lag cycles nmicycles").split()
LAYOUTS = {"layout1": 1, "layout2": 2}
WINDOW = 24                               # frames before a frame that the model may still show (the ROM draws a change over a few frames)
AHEAD = 6                                 # frames after: the Tiles of a message that is cleared go one frame before `hud_mon` is reset
RING_CAP, UNITS_CAP = 125, 40
FRAME_PERIOD = 29780
GROUNDED, DEAD, IN_TRANSITION = 0, 6, 8
HUD_PIXELS = 32                           # the HUD_Band is 4 Tile rows: the Playfield's vertical scroll starts below it
SCROLL, FADEMODE = 1, 2
YARD, ANNEX, CELLAR = 0, 1, 2
NONE = 0xFF
MARKS = ("boot damage heal pick_timed pick_uses grant pick_ammo pick_noammo sel_noammo sel_dynamite ammo_warning uses_low message_1 message_2 at_door door_in door_out to_annex to_yard dead respawn end").split()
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
    """One replay: the per-frame fields and the Tiles of the HUD_Band by frame (1 first)."""
    def __init__(self, result):
        self.result = result
        self.info = result.info
        self.record = record_from_info(result.info)
        assert self.record.names == FIELDS
        self.rows = [dict(zip(FIELDS, row)) for row in self.record.frames]
        self.tiles, current = [], None
        for f in range(1, len(self.rows) + 1):
            if f"ht{f}" in self.info:
                current = [int(self.info[f"ht{f}"][i:i + 2], 16) for i in range(0, 256, 2)]
            self.tiles.append(current)
    def at(self, frame):
        """The state at the end of frame `frame` (1 first)."""
        return self.rows[frame - 1]
    def rows23(self, frame):
        """The 64 Tiles of tile rows 2 and 3 at the end of frame `frame` (the part of the band that the model's element indexes are in)."""
        return self.tiles[frame - 1][64:]
    def state(self, frame):
        r = self.at(frame)
        return {"health": r["health"], "max": r["maxhp"], "sel": r["sel"], "type": r["ttype"], "val": r["tval"], "ammo": [r[f"ammo{i}"] for i in range(6)],
                "mask": r["mask0"] | r["mask1"] << 8, "mon": r["mon"], "msid": r["msid"]}
def lag_frames(a):
    return [f for f in range(2, len(a.rows) + 1) if a.at(f)["lag"] != a.at(f - 1)["lag"]]
def first_checked(a):
    """The frame in which the boot's Room load is done (the only frame that lags): the nametable is blank or half drawn before it."""
    frame = lag_frames(a)[0]
    assert 10 < frame < 20
    return frame
def key(state):
    return (state["health"], state["max"], state["sel"], state["type"], state["val"], tuple(state["ammo"]), state["mask"], state["mon"], state["msid"])
def play(rom, sym):
    frames, _ = read_marks()
    n = len(frames) + 3
    body = f"RUN_FRAMES = {n}\nAREA_R0, AREA_R1 = {AREA_R0}, {AREA_R1}\n" + SCROLL_CHECK + "\n" + LUA
    result = run_rom(rom, sym, body, recording=frames + [0, 0, 0], timeout_s=270, allow_lag=True)     # the Room loads lag by design; the frames are checked below
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return Session(result)
@pytest.fixture(scope="module", params=sorted(LAYOUTS))
def case(request, tmp_path_factory):
    project = layout_project(LAYOUTS[request.param])
    root = tmp_path_factory.mktemp("hud_session")
    assert build_project(project, root / "build", hud=True) == 0
    out = root / "build" / f"{project.name}-hud"
    rom, sym = out / f"{project.name}-hud.nes", load_symbols(out / f"{project.name}-hud.lbl")
    a, b = play(rom, sym), play(rom, sym)
    hud = yaml.safe_load((project / "config" / "hud.yaml").read_text())
    return a, b, hud, read_marks()[1]
# ---------------------------------------------------------------------------------------------------------------- P21 and the recording
@emulator
def test_the_recording_replays_twice_with_equal_per_frame_hashes_and_equal_band_tiles(case):
    a, b, _hud, _marks = case
    assert len(a.rows) == len(read_marks()[0]) + 3 and len(a.rows) > 2500
    assert compare(a.record, b.record) is None
    assert a.record.final_hash == b.record.final_hash
    assert a.tiles == b.tiles
    print("frames", len(a.rows), "final hash", f"{a.record.final_hash:08X}")
def test_the_recording_has_every_mark_and_uses_only_controller_input():
    frames, marks = read_marks()
    assert set(marks) == set(MARKS)
    assert [marks[m] for m in MARKS] == sorted(marks.values())            # in the order of the session
    assert len(frames) == marks["end"] and all(0 <= b <= 255 for b in frames)
# ---------------------------------------------------------------------------------------------------------------- every frame
def background_tile(cell):
    """The band's own Tile in a cell of the 128 (rows 0 to 3): the stripe Tile of the column's parity, the space Tile in row 2."""
    return 0 if cell // 32 == 2 else STRIPE + (cell & 1)
def models(session, hud):
    cache = {}
    def model(state):
        k = key(state)
        if k not in cache:
            cache[k] = band(state, hud)
        return cache[k]
    return model
@emulator
def test_the_hud_band_equals_the_reference_model_on_every_frame(case):
    a, _b, hud, _marks = case
    model = models(a, hud)
    states = [a.state(f) for f in range(1, len(a.rows) + 1)]
    keys = [key(s) for s in states]
    msg = hud["elements"]["message_line"]
    line = {(msg["y"] * 32 + msg["x"] + k) for k in range(msg["width"])}          # the cells of the message line: while a message is cleared, the covered elements come back a few frames later and show the band's background meanwhile
    exact = 0
    for f in range(first_checked(a), len(a.rows) + 1):
        tiles = a.tiles[f - 1]
        lo, hi = f - 1 - WINDOW, f - 1 + AHEAD                              # indexes into `states`: the frames f - WINDOW to f + AHEAD
        near = {keys[g]: states[g] for g in range(max(lo, 0), min(hi, len(states) - 1) + 1)}
        if lo >= 0 and hi < len(states) and len(near) == 1:
            assert tiles == model(states[f - 1]), (f, states[f - 1], [(i, t, m) for i, (t, m) in enumerate(zip(tiles, model(states[f - 1]))) if t != m])
            exact += 1
        else:
            allowed = [model(s) for s in near.values()]
            for c in range(128):
                ok = {m[c] for m in allowed} | ({background_tile(c)} if c in line else set())
                assert tiles[c] in ok, (f, c, tiles[c], sorted(ok), states[f - 1])
    assert exact > 0.4 * (len(a.rows) - first_checked(a))                      # the exact check covers most of the session
    print("frames", len(a.rows) - first_checked(a) + 1, "checked, of which exact:", exact)
@emulator
def test_the_hud_band_scroll_is_zero_and_the_playfield_scroll_is_the_camera_on_every_frame(case):
    a, _b, _hud, _marks = case
    frames = len(a.rows)
    assert int(a.info["sc_frames"]) >= frames - 30 - 2 * 180 - 2 * 20        # scroll_check.lua ran on every frame from the 30th except the two Area_Intros (the Playfield shows the HUD bank on purpose; SC.report fails the run on any error)
    scrolling = [f for f in range(1, frames + 1) if a.at(f)["tf"] == SCROLL]
    assert len(scrolling) >= 120                                             # two Transition_Scrolls of 64 frames
    for f in range(first_checked(a), frames + 1):
        r = a.at(f)
        assert r["cam"] == 0 and r["camy"] == HUD_PIXELS, (f, r)             # three Non_Scrolling Rooms: the Camera is 0, the Playfield starts below the 32 pixel band ...
        if not any(g in scrolling for g in range(f - 3, f + 1)):
            assert r["camx"] == r["cam"], (f, r)                              # ... and the Playfield's scroll is the Camera (a Transition_Scroll moves the view by its own offset, up to 3 frames after its last frame)
@emulator
def test_the_ppu_buffer_and_the_hud_units_stay_inside_their_caps_and_palette_3_holds_the_hud_colours(case):
    a, _b, hud, _marks = case
    meter = hud["elements"]["weapon_meter"]
    assert max(r["ring"] for r in a.rows) <= RING_CAP
    assert 0 < max(r["units"] for r in a.rows) <= UNITS_CAP
    assert max(r["nmibytes"] for r in a.rows) <= 80 - 6
    for f in range(first_checked(a), len(a.rows) + 1):
        r = a.at(f)
        assert (r["pal2"], r["pal3"]) == tuple(hud["palette"][1:]), f
        assert r["pal1"] in (meter["normal_color"], meter["highlight_color"]), (f, r["pal1"])
@emulator
def test_no_frame_lags_outside_the_load_frames_and_the_frame_figures(case):
    a, _b, _hud, marks = case
    lags = lag_frames(a)
    first = first_checked(a)
    after = range(first + 1, len(a.rows) + 1)
    worst = {tf: max((a.at(f)["cycles"] + a.at(f)["nmicycles"], f) for f in after if a.at(f)["tf"] == tf) for tf in (0, SCROLL, FADEMODE)}
    loop = {tf: max((a.at(f)["cycles"], f) for f in after if a.at(f)["tf"] == tf) for tf in (0, SCROLL, FADEMODE)}
    print("lag frames:", lags, "(the boot's Room load, frame", first, "); worst loop plus NMI by transition mode (0 none, 1 scroll, 2 fade):", worst, "worst main loop:", loop, "of", FRAME_PERIOD)
    assert lags == [first]                                    # the only lag is the boot's Room load: no Fade_Transition load, no Transition_Scroll, no HUD update ever lags
    assert max(w[0] for w in worst.values()) <= FRAME_PERIOD
# ---------------------------------------------------------------------------------------------------------------- the events of the session
def first(a, pred, start=1):
    return next(f for f in range(start, len(a.rows) + 1) if pred(a.at(f)))
@emulator
def test_damage_and_heal_change_the_bar_and_the_marks_have_the_expected_state(case):
    a, _b, hud, marks = case
    at = lambda m: a.at(marks[m])          # noqa: E731  (the state at the end of the frame of the line before the mark)
    assert at("boot")["health"] == at("boot")["maxhp"] == 50 and at("boot")["room"] == YARD
    assert at("damage")["health"] == 40 and at("heal")["health"] == 45
    bar = hud["elements"]["health_bar"]
    i = (bar["y"] - 2) * 32 + bar["x"]
    tiles = a.rows23(marks["damage"])
    assert tiles[i: i + bar["width"]] == [bar["tile"]] * 8 + [bar["tile"] + 1] * 2        # 40 Health, segment size 5: eight full segments
    tiles = a.rows23(marks["heal"])
    assert tiles[i: i + bar["width"]] == [bar["tile"]] * 9 + [bar["tile"] + 1]            # 45: nine
@emulator
def test_each_pickup_changes_what_the_meter_and_the_icons_show(case):
    a, _b, hud, marks = case
    at = lambda m: a.at(marks[m])          # noqa: E731
    mi = meter_index(hud)
    m = hud["elements"]["weapon_meter"]
    timed, uses = at("pick_timed"), at("pick_uses")
    assert timed["ttype"] != NONE and timed["tval"] & 0x8000                              # the timed Temporary_Weapon (20 seconds)
    assert a.rows23(marks["pick_timed"])[mi: mi + 3] == [m["tile"] + 2, m["tile"], 0]       # "20"
    assert uses["ttype"] != NONE and uses["tval"] == 10                                    # the use-limited one replaces it: 10 uses
    assert a.rows23(marks["pick_uses"])[mi: mi + 3] == [m["tile"] + 1, m["tile"], 0]
    assert at("grant")["mask0"] == 1 << 3 | 1 << 4 and at("grant")["mask1"] == 1 << 1       # Dynamite 3, Lasso 4, Boots 9
    ammo = at("pick_ammo")
    assert ammo["ammo0"] == 3
    for name in ("grant", "pick_ammo", "pick_noammo", "sel_noammo", "sel_dynamite"):
        s = a.state(marks[name])
        tiles = a.rows23(marks[name])
        for index, want in icon_extra(s["mask"], s["sel"], hud).items():
            assert tiles[index: index + len(want)] == want, (name, index)
    noammo, dyn = a.state(marks["sel_noammo"]), a.state(marks["sel_dynamite"])
    assert noammo["sel"] == 2 and dyn["sel"] == 1
    assert icon_extra(dyn["mask"], 1, hud) != icon_extra(dyn["mask"], 2, hud) != icon_extra(dyn["mask"], 0, hud)       # a highlight differs from the normal icons
    hi = [t for index, want in icon_extra(dyn["mask"], 1, hud).items() for t in want]
    assert hi != [t for index, want in icon_extra(dyn["mask"], 0, hud).items() for t in want]
@emulator
def test_a_fire_to_the_ammo_warning_flashes_the_meter_and_deselects_the_special_item(case):
    a, _b, hud, marks = case
    m = hud["elements"]["weapon_meter"]
    start = marks["sel_dynamite"]
    warned = first(a, lambda r: r["sel"] == 0, start)
    assert a.at(warned)["ammo0"] == 0 and warned < marks["ammo_warning"]
    colours = [a.at(f)["pal1"] for f in range(warned, warned + 40)]
    assert m["highlight_color"] in colours and m["normal_color"] in colours               # the flash alternates the meter's colour
    assert a.at(warned + 90)["pal1"] == m["normal_color"] and a.at(marks["ammo_warning"])["fl"] == 0       # and ends
    threshold = [a.at(f)["pal1"] for f in range(marks["ammo_warning"], marks["uses_low"])]
    assert m["highlight_color"] in threshold                                               # the use-limited weapon at the flash threshold flashes too
    assert a.at(marks["uses_low"])["ttype"] != NONE and a.at(marks["uses_low"])["tval"] <= 3
@emulator
def test_the_messages_show_and_the_line_is_clear_again_and_the_player_moves_while_one_shows(case):
    a, _b, hud, marks = case
    line = hud["elements"]["message_line"]
    at = (line["y"] - 2) * 32 + line["x"]
    m1 = first(a, lambda r: r["mon"] > 0, marks["uses_low"])
    assert a.at(m1 + 12)["mon"] == len(MESSAGES[0]) and a.rows23(m1 + 12)[at: at + 11] == font(MESSAGES[0])
    assert a.at(m1 + 150)["mon"] == 0                                                     # the short message was cleared before the second was sent
    m2 = first(a, lambda r: r["mon"] == 28, marks["message_1"])
    assert a.rows23(m2 + 12)[at: at + 28] == font(MESSAGES[1])
    x0 = a.at(marks["message_2"])["x"]
    assert a.at(marks["at_door"])["x"] > x0 + 20 and a.at(marks["at_door"])["mon"] in (0, 28)      # the Player walked while the message was on (message_frames 120)
    moving = [f for f in range(marks["message_2"], marks["at_door"]) if a.at(f)["mon"] == 28 and a.at(f)["pad"] & 1]
    assert len(moving) > 10
@emulator
def test_a_fade_transition_with_an_area_intro_and_a_transition_scroll_keep_the_hud(case):
    a, _b, hud, marks = case
    rows = a.rows
    door_in = first(a, lambda r: r["tf"] == FADEMODE, marks["at_door"])
    assert a.at(marks["door_in"])["room"] == CELLAR and a.at(marks["door_in"])["area"] == 1
    assert any(r["fdphase"] == 2 for r in rows[door_in: marks["door_in"]])                 # the Area_Intro ran (the Areas differ, R11.8)
    held = lambda r: (r["health"], r["mask0"], r["mask1"], r["ttype"], r["ammo0"])        # noqa: E731  (what the elements show must not change in a transition)
    assert {held(r) for r in rows[door_in - 1: marks["door_in"]]} == {held(rows[door_in - 2])}
    assert a.at(marks["door_out"])["room"] == YARD and a.at(marks["door_out"])["area"] == 0
    scroll = first(a, lambda r: r["tf"] == SCROLL, marks["door_out"])
    assert a.at(marks["to_annex"])["room"] == ANNEX and a.at(marks["to_annex"])["area"] == 0
    assert not any(r["fdphase"] == 2 for r in rows[scroll: marks["to_annex"]])             # no Area_Intro: the same Area
    assert sum(1 for r in rows[scroll: marks["to_annex"]] if r["tf"] == SCROLL) >= 50       # a Transition_Scroll of 64 frames
    assert a.at(marks["to_yard"])["room"] == YARD
    assert {held(r) for r in rows[scroll - 1: marks["to_annex"]]} <= {held(rows[scroll - 2]), held(rows[marks["to_annex"] - 1])}      # the Transition_Scrolls keep the state too (Health is equal; the Door press cost 5 in the cellar)
@emulator
def test_while_dead_the_meter_still_shows_the_temporary_weapon_and_the_respawn_returns_it_to_infinity_and_keeps_the_icons_and_ammo(case):
    """Decision 31 (part G2): `revive` calls `wpn_death`, so the Temporary_Weapon is removed at the respawn and not on the death frame (R23.31). While the Player is dead the Weapon_Meter shows the Temporary_Weapon
    (the weapon timers do not run); after the respawn it is the infinity symbol; the Abilities (icons) and the Item_Ammo stay throughout."""
    a, _b, hud, marks = case
    died = first(a, lambda r: r["state"] == DEAD, marks["to_yard"])
    before = a.at(died - 1)
    assert before["ttype"] != NONE                                                          # a Temporary_Weapon was held
    dead = a.at(marks["dead"])
    assert dead["state"] == DEAD and dead["health"] == 0
    assert dead["ttype"] == before["ttype"] and dead["tval"] == before["tval"]              # still held while dead (R23.31 happens at the respawn)
    assert dead["mask0"] == before["mask0"] and dead["mask1"] == before["mask1"]            # the Abilities stay
    assert [dead[f"ammo{i}"] for i in range(6)] == [before[f"ammo{i}"] for i in range(6)]   # the Item_Ammo stays
    assert dead["ammo0"] == 0
    s = a.state(marks["dead"])
    m = hud["elements"]["weapon_meter"]
    mi = meter_index(hud)
    kind, value = shows(s)
    assert kind in ("uses", "seconds")                                                       # the meter shows a number, not infinity
    tiles = a.rows23(marks["dead"])
    assert tiles[mi: mi + m["width"]] == meter_tiles(kind, value, hud) != meter_tiles("inf", None, hud)
    for index, want in icon_extra(s["mask"], s["sel"], hud).items():
        assert tiles[index: index + len(want)] == want                                      # the icons are drawn
    assert all(ABILITY_IDS[i["ability"]] < 16 and s["mask"] >> ABILITY_IDS[i["ability"]] & 1 for i in hud["icons"])
    assert all(a.at(f)["ttype"] == before["ttype"] for f in range(died, marks["dead"] + 1))   # from the death frame to the mark the weapon is still there
    r = a.at(marks["respawn"])
    assert r["room"] == YARD and r["health"] == r["maxhp"] and r["state"] == GROUNDED
    assert r["ttype"] == NONE                                                                # removed by the respawn
    assert r["mask0"] == before["mask0"] and r["mask1"] == before["mask1"] and r["ammo0"] == 0
    tiles = a.rows23(marks["respawn"])
    assert tiles[mi: mi + m["width"]] == meter_tiles("inf", None, hud) == [m["tile"] + 10] + [0] * (m["width"] - 1)       # the Weapon_Meter is the infinity symbol again
    for index, want in icon_extra(r["mask0"] | r["mask1"] << 8, r["sel"], hud).items():
        assert tiles[index: index + len(want)] == want                                      # and the icons are still drawn
    assert a.at(marks["end"])["ttype"] == NONE

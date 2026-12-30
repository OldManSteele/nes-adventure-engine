"""Task 8.7: the playable stand-in demo (engine/src/playtest.c; R16, R17, R18.1, R19.1 to R19.4, R22.1 to R22.13, R9.21, R45.24; design 5.2, 5.4, 5.15; property P21).
The ROM is `nesbuild build games/template --playtest`: the Room loader loads the hub Room (Room 2, Non_Scrolling) and the main loop reads the controller, tests the
hazard Metatiles, calls damage_player and physics_step once a frame, draws the stand-in box into the OAM shadow buffer and writes the status line into the HUD_Band.
The recorded session test/harness/recordings/playtest_hub.txt walks to a wall, jumps onto each platform, drops through, bumps the ceiling block, lands on the corner
of the gap, touches the spikes, dies and resets, and pauses. It is replayed twice; the per-frame state hashes of the two runs must be equal (P21), and the Player is
checked at the marks of the recording (a `# mark: name` line names the frame of the line after it) against positions that come from the geometry of the Room
(a floor at y = 160 puts a Player of the template's 24 pixel hero at y = 136, a plank top at 128 at y = 104, and so on), not from an earlier run.
Needs cc65 and Mesen like the other harness tests."""
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, parse_recording, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
TEMPLATE = REPO / "games" / "template"
RECORDING = HARNESS_DIR / "recordings" / "playtest_hub.txt"
LUA = (HARNESS_DIR / "lua" / "playtest_check.lua").read_text()
emulator = pytest.mark.emulator
PAD_RIGHT, PAD_LEFT, PAD_START, PAD_SELECT, PAD_A = 0x01, 0x02, 0x10, 0x20, 0x80
GROUNDED, AIRBORNE, KNOCKED_BACK, DEAD = 0, 1, 5, 6
STANDING, FACING_LEFT, INVINCIBLE = 0x01, 0x02, 0x08
FLOOR_STAND_Y = 136            # floor top 160 (task 30: 16 pixels higher than before) minus the 24 pixel hero
STATE_NAMES = ["GROUND", "AIR   ", "RSVD2 ", "CLIMB ", "RSVD4 ", "HURT  ", "DEAD  ", "FROZEN", "TRANS ", "PAUSE "]
FRAME_LIMIT = 23980            # 29,780 less the NMI (1,900), the Sound_Engine (3,700) and the IRQs (200) of design 3.4: the time left to the main loop of a game with music
VBLANK_CYCLES = 2273
INPUT_ROW, PHYSICS_ROW = 460, 3240        # design 3.4: Input, Player physics, state and collision
FIELDS = "pf,pad,x,y,vx,vy,state,flags,hp,inv,drop,coyote,buffer,land,ev,kb,paused,hazard,oam_y0,oam_x0,oam_tile0,lag_count".split(",")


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


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("playtest")
    assert build_project(TEMPLATE, root / "build", playtest=True) == 0
    out = root / "build" / "template-playtest"
    return out / "template-playtest.nes", load_symbols(out / "template-playtest.lbl"), out


def play(built, hud_frames=()):
    rom, sym, _ = built
    frames, _ = read_marks()
    n = len(frames) + 3
    body = f"RUN_FRAMES = {n}\nHUD_FRAMES = {{{','.join(str(f) for f in hud_frames)}}}\n" + LUA
    result = run_rom(rom, sym, body, recording=frames + [0, 0, 0], timeout_s=240, allow_lag=True)     # the Room load lags by design; the Lua check counts later lag frames
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    return result


class Session:
    """One replay: the per-frame fields, by frame (1 first)."""
    def __init__(self, result):
        self.result = result
        self.record = record_from_info(result.info)
        assert self.record.names == FIELDS
        self.rows = [dict(zip(FIELDS, row)) for row in self.record.frames]
        self.info = result.info

    def at(self, frame):
        return self.rows[frame - 1]


@pytest.fixture(scope="module")
def session(built):
    """Two replays of the recording (P21). The HUD line is read at the frames after each mark."""
    _, marks = read_marks()
    hud = sorted({m + d for m in marks.values() for d in (0, 1)})
    return Session(play(built, hud)), Session(play(built, hud)), marks


def obs(marks, name):
    """The frame whose state is the effect of the last line before the mark: line k is read by the main loop in frame k, and the state at the end of frame k includes its step."""
    return marks[name]


# ---------------------------------------------------------------------------------------------------------------- the hitbox bytes
@emulator
def test_the_four_hitbox_bytes_in_ram_are_the_hitbox_of_the_players_sprite_definition_in_the_sprite_table(built):
    rom, sym, out = built
    player = yaml.safe_load((TEMPLATE / "config" / "game.yaml").read_text())["player_sprite"]
    defs = yaml.safe_load((TEMPLATE / "config" / "sprites.yaml").read_text())["sprites"]
    hb = next(d for d in defs if d["name"] == player)["hitbox"]
    table = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())
    index = sorted(d["name"] for d in defs).index(player)
    assert (table[index].hitbox.offset_x, table[index].hitbox.offset_y, table[index].hitbox.width, table[index].hitbox.height) == (
        hb["offset_x"], hb["offset_y"], hb["width"], hb["height"])
    body = ("at_frame(30, function()\n  info('hitbox', table.concat({rd8('ph_hbx'), rd8('ph_hby'), rd8('ph_hbw'), rd8('ph_hbh')}, ','))\n  finish()\nend)\n")
    result = run_rom(rom, sym, body, timeout_s=60, allow_lag=True)
    got = tuple(int(v) for v in result.info["hitbox"].split(","))
    assert got == (hb["offset_x"], hb["offset_y"], hb["width"], hb["height"]) == (3, 2, 10, 22)


# ---------------------------------------------------------------------------------------------------------------- the recorded session
@emulator
def test_the_session_replays_twice_with_equal_per_frame_state_hashes(session):
    a, b, _ = session
    assert len(a.rows) == len(b.rows) > 1200
    assert compare(a.record, b.record) is None, compare(a.record, b.record)
    assert a.record.final_hash == b.record.final_hash


@emulator
def test_the_main_loop_runs_once_a_frame_reads_the_recorded_bytes_and_lags_in_no_frame_after_the_boot(session):
    a, _, _ = session
    frames, _ = read_marks()
    first = next(f for f in range(1, len(a.rows) + 1) if a.at(f)["pad"] != 0 or a.at(f)["x"] != 0)       # the first frame of the main loop: the Room is loaded
    assert first <= 16
    assert all(a.at(f)["pf"] - a.at(f - 1)["pf"] == 1 for f in range(first + 3, len(a.rows) + 1))      # one main loop pass in every frame
    assert all(a.at(f)["pad"] == frames[f - 1] for f in range(first, len(frames) + 1))                  # the byte of line k is the one the main loop reads in frame k
    assert a.at(len(a.rows))["lag_count"] == a.at(first + 2)["lag_count"] == 0                          # task 30: the first pass of the loop, which loads the Room, no longer lags (before it was the one lag frame)


@emulator
def test_the_player_stands_at_the_entry_position_with_full_health_before_the_first_input(session):
    a, _, _ = session
    row = a.at(17)
    rooms = yaml.safe_load((TEMPLATE / "config" / "starting_state.yaml").read_text())
    assert (row["x"], row["y"], row["hp"], row["state"], row["flags"] & STANDING) == (96, FLOOR_STAND_Y, rooms["max_health"], GROUNDED, STANDING)


@emulator
def test_walking_right_stops_flush_at_the_wall_and_the_spikes_are_jumped_over(session):
    a, _, marks = session
    row = a.at(obs(marks, "wall"))
    assert (row["x"], row["y"], row["state"], row["hp"]) == (240 - 3 - 10, FLOOR_STAND_Y, GROUNDED, 20)         # hitbox right edge flush at x = 239
    held = range(obs(marks, "wall") - 9, obs(marks, "wall") + 1)                        # Right is held for the first five of these frames and then released
    assert [a.at(f)["x"] for f in held] == [227] * 10 and all(a.at(f)["vx"] == 0 for f in held)
    # the jump over the spikes: the hitbox is above the spikes (bottom above y = 144) while it is over column 9 (x 144 to 159), and no damage is taken
    assert min(r["hp"] for r in a.rows[16:obs(marks, "wall")]) == 20
    over = [r for r in a.rows[16:obs(marks, "wall")] if r["x"] + 3 + 9 >= 144 and r["x"] + 3 <= 159]
    assert over and all(r["y"] + 24 <= 160 for r in over)


@emulator
def test_the_head_stops_flush_under_the_ceiling_block_and_the_velocity_is_zero_on_that_step(session):
    a, _, marks = session
    rows = a.rows[obs(marks, "bump_begin") - 1:obs(marks, "bump_end")]
    low = min(r["y"] for r in rows)
    assert low == 128 - 2                                                       # the block's bottom edge is y = 128; the top of the hitbox is y + 2
    at_low = next(r for r in rows if r["y"] == low)
    assert at_low["vy"] >= 0 and at_low["state"] == AIRBORNE
    assert rows[-1]["y"] == FLOOR_STAND_Y and rows[-1]["state"] == GROUNDED


@emulator
def test_a_full_jump_reaches_plank_a_and_stands_flush_on_it(session):
    a, _, marks = session
    row = a.at(obs(marks, "on_a"))
    assert (row["y"], row["state"], row["flags"] & STANDING) == (128 - 24, GROUNDED, STANDING)
    assert 48 <= row["x"] + 3 and row["x"] + 12 <= 95                                   # over plank A (columns 3 to 5)
    # a one-frame tap (Tap_Jump, 20.25 pixels) cannot reach it: the jump of the first segment was a tap in the exploration of the guide; here the Full_Jump apex is above it
    rows = a.rows[obs(marks, "before_a"):obs(marks, "on_a")]
    assert min(r["y"] for r in rows) < 128 - 24


@emulator
def test_down_plus_jump_drops_through_a_plank_to_the_floor_and_does_not_land_on_it_again(session):
    a, _, marks = session
    rows = a.rows[obs(marks, "on_a") - 1:obs(marks, "dropped")]
    press = next(i for i, r in enumerate(rows) if r["pad"] & PAD_A and r["pad"] & 0x04)
    after = rows[press:]
    assert after[0]["drop"] > 0 or after[1]["drop"] > 0
    ys = [r["y"] for r in after]
    assert ys == sorted(ys) and ys[-1] == FLOOR_STAND_Y and max(r["vy"] for r in after) > 0         # it only falls, never up again, and ends on the floor
    assert a.at(obs(marks, "dropped"))["y"] == FLOOR_STAND_Y and a.at(obs(marks, "dropped"))["state"] == GROUNDED


@emulator
def test_plank_b_needs_plank_a_and_plank_c_needs_plank_b_and_the_gap_is_crossed(session):
    a, _, marks = session
    on = lambda name: a.at(obs(marks, name))                          # noqa: E731
    assert (on("on_a_again")["y"], on("on_a_again")["state"]) == (104, GROUNDED)
    assert (on("on_b")["y"], on("on_b")["state"]) == (96 - 24, GROUNDED)
    assert 128 <= on("on_b")["x"] + 12 and on("on_b")["x"] + 3 <= 175           # over plank B (columns 8 to 10)
    assert (on("on_c_left")["y"], on("on_c_left")["state"]) == (64 - 24, GROUNDED)
    assert 160 <= on("on_c_left")["x"] + 12 and on("on_c_left")["x"] + 3 <= 191   # over the left part of C (columns 10 and 11)
    assert (on("on_c_right")["y"], on("on_c_right")["x"], on("on_c_right")["state"]) == (64 - 24, 227, GROUNDED)     # the right part of C, against the wall
    # plank B is 64 pixels above the floor and a Full_Jump is 38.25: no frame before plank A was reached had the Player above plank A's top by more than a jump
    first_b = next(i for i, r in enumerate(a.rows, 1) if r["y"] == 72 and r["state"] == GROUNDED)
    assert first_b > obs(marks, "on_a_again")
    assert all(r["y"] > 72 for r in a.rows[14:obs(marks, "on_a")] if r["state"] == GROUNDED)


@emulator
def test_the_corner_of_the_gap_is_landed_on_with_one_or_two_pixels_over_it_and_the_next_step_falls_through_the_gap(session):
    a, _, marks = session
    before = a.at(obs(marks, "corner_begin"))
    assert before["y"] == 40 and before["state"] == GROUNDED
    overlap = before["x"] + 12 - 208 + 1                                         # pixels of the hitbox over the right part of C (it starts at x = 208)
    assert 1 <= overlap <= 2
    rows = a.rows[obs(marks, "corner_begin"):obs(marks, "corner_end")]
    assert min(r["y"] for r in rows) < 40 and rows[-1]["y"] == 40 and rows[-1]["state"] == GROUNDED and rows[-1]["x"] == before["x"]
    block = a.at(obs(marks, "on_block"))
    assert (block["y"], block["state"]) == (112 - 24, GROUNDED) and 176 <= block["x"] + 12 and block["x"] + 3 <= 207          # on the ceiling block, through the gap


@emulator
def test_the_spikes_hurt_with_knockback_and_invincibility_and_a_hit_every_60_frames_ends_in_death(session):
    a, _, marks = session
    rows = a.rows[obs(marks, "on_block"):obs(marks, "dead")]
    hits = [i for i in range(1, len(rows)) if rows[i]["hp"] < rows[i - 1]["hp"]]
    assert [rows[i]["hp"] for i in hits] == [10, 0]                   # 10 damage each (hazard_damage), two hits (task 14.1: max_health 20, it was 50 and five hits)
    assert [hits[k + 1] - hits[k] for k in range(1)] == [60] * 1                  # invincibility_frames = 60 (R19.2, R19.4)
    first = rows[hits[0]]
    assert first["state"] == KNOCKED_BACK and first["flags"] & INVINCIBLE and first["inv"] == 59 and first["vy"] < 0           # Knockback upward
    after = rows[hits[0]:hits[0] + 12]
    assert [r["x"] for r in after] == sorted((r["x"] for r in after), reverse=True) and after[-1]["x"] < after[0]["x"] - 10      # away from the spikes (to the left)
    knocked = [r for r in rows[hits[0]:hits[0] + 40] if r["state"] == KNOCKED_BACK]
    assert len(knocked) == 11 and rows[hits[0] + 11]["state"] != KNOCKED_BACK and rows[hits[0] + 11]["ev"] & 0x20     # knockback_frames = 12 steps: the 12th step ends the state (PH_EV_KBEND)
    last = a.at(obs(marks, "dead"))
    assert (last["hp"], last["state"]) == (0, DEAD)
    died = rows[hits[-1]]
    assert (died["state"], died["vx"], died["vy"], died["inv"], died["kb"]) == (DEAD, 0, 0, 0, 0)         # no Knockback and no invincibility on the lethal hit (R19.8)
    tail = a.rows[obs(marks, "dead") - 8:obs(marks, "dead")]
    assert len({(r["x"], r["y"], r["vx"], r["vy"], r["state"]) for r in tail}) == 1                  # nothing moves once the Player is dead


@emulator
def test_the_invincibility_flicker_hides_the_box_in_two_frames_of_four_and_only_while_invincible(session):
    a, _, marks = session
    rows = a.rows[obs(marks, "on_block"):obs(marks, "dead")]
    inv = [r for r in rows if r["inv"] > 0 and r["state"] != DEAD]
    hidden = [r for r in inv if r["oam_y0"] == 0xFF]
    assert inv and len(hidden) * 2 >= len(inv) - 4 and len(hidden) * 2 <= len(inv) + 4        # about half of the invincible frames
    assert all((r["pf"] & 2) != 0 for r in hidden)
    assert all(r["oam_y0"] != 0xFF for r in rows if r["inv"] == 0 and r["state"] != DEAD)


@emulator
def test_select_resets_the_dead_player_to_the_entry_position_with_full_health(session):
    a, _, marks = session
    row = a.at(obs(marks, "reset"))
    assert (row["x"], row["y"], row["hp"], row["state"], row["inv"], row["vx"], row["vy"]) == (96, FLOOR_STAND_Y, 20, GROUNDED, 0, 0, 0)
    dead_frames = [i for i, r in enumerate(a.rows, 1) if r["state"] == DEAD]
    assert dead_frames and all(a.at(f)["state"] == DEAD for f in range(dead_frames[0], dead_frames[-1] + 1))
    frames, _ = read_marks()
    select = next(i for i, p in enumerate(frames, 1) if p & PAD_SELECT)
    assert dead_frames[-1] <= select + 2                                         # the state is dead until SELECT is pressed, and not before


@emulator
def test_start_pauses_and_resumes_and_nothing_moves_while_paused(session):
    a, _, marks = session
    held = a.rows[obs(marks, "pause_begin"):obs(marks, "paused")]
    assert len({(r["x"], r["y"]) for r in held[2:]}) == 1                         # Right is held for 10 frames and the Player does not move
    assert a.at(obs(marks, "paused"))["paused"] == 1
    assert a.at(obs(marks, "resumed"))["paused"] == 0
    assert a.at(obs(marks, "resumed"))["x"] > a.at(obs(marks, "paused"))["x"]


@emulator
def test_the_status_line_shows_the_state_health_position_and_velocity_of_the_frame(session):
    a, _, marks = session
    checked = 0
    for name in ("wall", "on_a", "on_b", "on_c_right", "corner_begin", "on_block", "dead", "reset", "paused"):
        f = obs(marks, name)
        row = a.at(f)
        got = bytes.fromhex(a.info[f"hud{f + 0}"]) if f"hud{f}" in a.info else None
        if got is None:
            f += 1
            got = bytes.fromhex(a.info[f"hud{f}"])
        assert got == expected_hud(a.at(f)), (name, f, a.at(f), list(got))
        checked += 1
    assert checked == 9


def tile(ch):
    return ord(ch) - 32


def expected_hud(row):
    """The 27 Tiles of the status line for a row of the session (the format is in the header of engine/src/playtest.c)."""
    state = STATE_NAMES[9 if row["paused"] else row["state"]]
    x, y = min(max(row["x"], 0), 255), min(max(row["y"], 0), 255)
    tenths = min(abs(row["vy"]) * 10 >> 8, 99)
    sign = "U" if row["vy"] < 0 else "D" if row["vy"] > 0 else " "
    text = f"{state} HP{row['hp']:03d} X{x:03d} Y{y:03d} V{sign}{tenths:02d}"
    assert len(text) == 27
    return bytes(tile(c) for c in text)


# ---------------------------------------------------------------------------------------------------------------- cycles
@emulator
def test_the_frame_cycles_stay_inside_the_budget(session):
    a, _, _ = session
    info = {k: int(a.info[k]) for k in ("cyc_total", "cyc_input", "cyc_hazard", "cyc_physics", "cyc_box", "cyc_hud", "logic_frames")}
    print("PLAYTEST frame cycles (max):", info)
    assert info["logic_frames"] > 1200
    assert info["cyc_total"] <= FRAME_LIMIT
    assert info["cyc_input"] <= INPUT_ROW                   # the controller read (301 clean, 457 with its banked call) and the edge logic
    assert info["cyc_physics"] <= PHYSICS_ROW
    vblank = int(a.info["vblank_max"])
    print("PLAYTEST NMI PPU work (max):", vblank)
    assert 0 < vblank <= VBLANK_CYCLES

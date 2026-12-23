"""Hazards and the Bottomless_Pit in the game ROM (task 18.2; R19.5 to R19.9; hazard_a.s and hazard.c, code bank 7; `nesbuild build games/dust_and_iron --game`).
Project copies of games/dust_and_iron start the Player in the street (starting_state.yaml); the spikes are the Metatile 7 at column 24, row 10 (x 384 to 399, y 160 to 175), centre 392.
test_harness/lua/dust_hazard.lua records every frame from the first active one. The pit scenario removes the floor under the start (a copy of street.json, rows 11 and 12, columns 0 to 8);
the two-spike scenarios put a second spike at column 25, row 10 (x 400 to 415, centre 408), so the mean centre of R19.6 is 400.
Long tests: none (about a minute)."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
HAZARD_DAMAGE = 10                  # physics.yaml hazard_damage
KNOCKBACK_FRAMES = 12               # physics.yaml knockback_frames
INVINCIBILITY = 120                 # physics.yaml invincibility_frames
ST_DEAD = 6
ST_KNOCKED_BACK = 5
CELL_CENTER = 392
SPIKE_GID = 7                       # street.json: the Tiled id of the spikes
GROUND_GID = 2                      # the Tiled id of the ground (solid)
ST_IN_TRANSITION = 8
FACING_LEFT = 0x02                  # physics.h PH_FACING_LEFT


def _signed(v: int) -> int:
    return v - 65536 if v >= 32768 else v


def run_scenario(tmp_path_factory, name: str, state: str, frames: int, inv: int = 0, pit: bool = False, spike25: bool = False, well_spike: bool = False) -> dict[str, list[int]]:
    root = tmp_path_factory.mktemp(name)
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text(state)
    path = dst / "maps" / "street.json"
    m = json.loads(path.read_text())
    data = m["layers"][0]["data"]
    assert data[10 * m["width"] + 24] == SPIKE_GID and data[11 * m["width"] + 25] != 1
    if pit:
        for row in (11, 12):
            for col in range(0, 9):
                data[row * m["width"] + col] = 1
    if spike25:
        data[10 * m["width"] + 25] = SPIKE_GID                                  # on the floor of column 25 (solid below, R10.24)
    path.write_text(json.dumps(m))
    if well_spike:
        path = dst / "maps" / "well.json"
        m = json.loads(path.read_text())
        data = m["layers"][0]["data"]
        assert data[27 * m["width"] + 10] == 1 and data[28 * m["width"] + 10] == GROUND_GID
        data[27 * m["width"] + 10] = SPIKE_GID                                  # row 27 of the 16-wide well (x 160 to 175, y 432 to 447, centre 168), on the ground of row 28
        path.write_text(json.dumps(m))
    assert build_project(dst, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    script = f"SCEN = {{ inv = {inv}, frames = {frames} }}\n" + (HARNESS_DIR / "lua" / "dust_hazard.lua").read_text()
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    rec = {k: [int(v) for v in info[k].split(",")] for k in ("hp", "state", "vx", "vy", "x", "y", "inv", "kb", "fl")}
    rec["vx"] = [_signed(v) for v in rec["vx"]]
    rec["vy"] = [_signed(v) for v in rec["vy"]]
    rec["x"] = [_signed(v) for v in rec["x"]]
    rec["y"] = [_signed(v) for v in rec["y"]]
    rec["hb"] = [int(info[k]) for k in ("hbx", "hby", "hbw", "hbh")]
    rec["dead"] = [int(info["dead"])]
    return rec


def first_hit(rec: dict[str, list[int]]) -> int:
    hp = rec["hp"]
    return next(i for i in range(1, len(hp)) if hp[i] < hp[i - 1])


def state_text(x: int, health: int = 20, y: int = 144, room: str = "street") -> str:
    return f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: {health}\nmain_weapon: pocketknife\n"


def first_drop(rec: dict[str, list[int]], start: int) -> int:
    return next(i for i, v in enumerate(rec["hp"]) if v < start)


@pytest.fixture(scope="module")
def left_of_center(tmp_path_factory):
    return run_scenario(tmp_path_factory, "left", state_text(374), 40)         # hitbox x 377 to 386, centre 382: one pixel column of the hitbox... the cell at x 384 to 399 is overlapped


@pytest.fixture(scope="module")
def right_of_center(tmp_path_factory):
    return run_scenario(tmp_path_factory, "right", state_text(388), 40)        # hitbox x 391 to 400, centre 396


@pytest.fixture(scope="module")
def two_spikes(tmp_path_factory):
    return run_scenario(tmp_path_factory, "two", state_text(388), 40, spike25=True)   # hitbox x 391 to 400 (both spikes), centre 396: left of the mean 400 (right of the one spike's 392)
@pytest.fixture(scope="module")
def two_spikes_tie(tmp_path_factory):
    return run_scenario(tmp_path_factory, "tie", state_text(392), 40, spike25=True)   # hitbox x 395 to 404, centre 400: the mean centre
@pytest.fixture(scope="module")
def well_spike(tmp_path_factory):
    return run_scenario(tmp_path_factory, "well", state_text(150, y=416, room="well"), 40, well_spike=True)   # the width-16 map (col_mode 1), row 27: hitbox x 153 to 162, centre 158
@pytest.fixture(scope="module")
def well_doorway(tmp_path_factory):
    return run_scenario(tmp_path_factory, "well_door", state_text(110, y=446, room="well"), 60)     # hitbox x 113 to 122, y 454 to 477: in the down Doorway region (x 112 to 127, y 472 to 479)
@pytest.fixture(scope="module")
def invincible(tmp_path_factory):
    return run_scenario(tmp_path_factory, "invincible", state_text(380), 60, inv=200)


@pytest.fixture(scope="module")
def lethal(tmp_path_factory):
    return run_scenario(tmp_path_factory, "lethal", state_text(380, health=HAZARD_DAMAGE), 40)


@pytest.fixture(scope="module")
def pit(tmp_path_factory):
    return run_scenario(tmp_path_factory, "pit", state_text(24), 400, pit=True)


@pytest.fixture(scope="module")
def pit_invincible(tmp_path_factory):
    return run_scenario(tmp_path_factory, "pit_inv", state_text(24), 400, inv=255, pit=True)


def test_the_hitbox_is_the_one_the_scenarios_assume(left_of_center):
    assert left_of_center["hb"] == [3, 8, 10, 24]


def test_a_hazard_takes_the_hazard_damage_and_knocks_the_player_away_to_the_left(left_of_center):
    r = left_of_center
    i = first_drop(r, 20)
    assert r["hp"][i] == 20 - HAZARD_DAMAGE, r["hp"][:i + 3]                     # R19.5
    assert r["state"][i] == ST_KNOCKED_BACK                                      # R19.1 through damage_player
    assert r["vx"][i] < 0 and r["vy"][i] < 0, (r["vx"][i], r["vy"][i])          # R19.6: away from the cell centre 392 (the Player's centre is 382), upward
    assert r["inv"][i] + i + 1 == INVINCIBILITY, (r["inv"][i], i)                # R19.2: the hit was the frame before the first record (the first gameplay frame)
    assert r["x"][i + 10] < 374                                                  # it moved left


def test_a_hazard_knocks_the_player_away_to_the_right(right_of_center):
    r = right_of_center
    i = first_drop(r, 20)
    assert r["hp"][i] == 20 - HAZARD_DAMAGE
    assert r["vx"][i] > 0 and r["vy"][i] < 0, (r["vx"][i], r["vy"][i])          # the centre 396 is right of 392
    assert r["x"][i + 10] > 388


def test_two_hazard_cells_knock_the_player_away_from_their_mean_center(two_spikes, right_of_center):
    r = two_spikes
    i = first_drop(r, 20)
    assert r["hp"][i] == 20 - HAZARD_DAMAGE                                      # one hit for both cells
    assert r["vx"][i] < 0 and r["vy"][i] < 0, (r["vx"][i], r["vy"][i])          # R19.6: the centre 396 is left of the mean 400 ...
    assert right_of_center["vx"][first_drop(right_of_center, 20)] > 0           # ... where the same place with one spike (centre 392) knocks it right
def test_a_player_at_the_mean_center_is_knocked_against_its_facing(two_spikes_tie):
    r = two_spikes_tie
    i = first_drop(r, 20)
    assert r["hp"][i] == 20 - HAZARD_DAMAGE
    facing_left = bool(r["fl"][i] & FACING_LEFT)
    assert (r["vx"][i] > 0) == facing_left and r["vx"][i] != 0, (r["vx"][i], r["fl"][i])     # R19.6 with the tie-break of R19.1: right when facing left, left otherwise
def test_a_hazard_in_a_width_16_room_below_row_15_hits_and_knocks_back(well_spike):
    r = well_spike
    i = first_drop(r, 20)
    assert r["hp"][i] == 20 - HAZARD_DAMAGE and r["state"][i] == ST_KNOCKED_BACK
    assert r["vx"][i] < 0 and r["vy"][i] < 0, (r["vx"][i], r["vy"][i])          # the centre 158 is left of the spike's 168
def test_falling_into_a_down_doorway_is_a_transition_and_not_a_pit_death(well_doorway):
    r = well_doorway
    assert r["dead"][0] == -1 and set(r["hp"]) == {20}, (r["dead"], r["hp"][:10])      # R19.9: the hitbox overlaps a down Doorway region
    assert ST_IN_TRANSITION in r["state"], r["state"][:20]
def test_the_hazard_hits_once_while_the_invincibility_runs(left_of_center):
    r = left_of_center
    assert min(r["hp"]) == 20 - HAZARD_DAMAGE, r["hp"]                           # one hit in 40 frames (the invincibility lasts 120)


def test_an_invincible_player_takes_no_hazard_damage_and_no_knockback(invincible):
    r = invincible
    assert set(r["hp"]) == {20}, r["hp"]                                         # R19.7
    assert ST_KNOCKED_BACK not in r["state"] and ST_DEAD not in r["state"]
    assert set(r["vx"]) == {0}, r["vx"]
    assert r["x"][-1] == 380, r["x"][-1]                                         # still standing in the spike cell column


def test_a_fatal_hazard_is_a_normal_death_with_no_knockback(lethal):
    r = lethal
    i = first_drop(r, HAZARD_DAMAGE)
    assert r["hp"][i] == 0 and r["state"][i] == ST_DEAD                          # R19.8
    assert r["vx"][i] == 0 and r["kb"][i] == 0 and r["inv"][i] == 0              # no Knockback, no invincibility
    assert r["x"][i] == r["x"][0]


def test_falling_out_of_the_bottom_of_a_room_with_no_floor_is_death(pit):
    r = pit
    assert r["dead"][0] > 0, "the Player never died"
    assert r["dead"][0] < 120, r["dead"]                                         # a few frames after the top of the hitbox passes y 208, far below 2,000 steps
    i = r["dead"][0] - 1
    assert r["hp"][i] == 0 and r["vx"][i] == 0 and r["kb"][i] == 0               # the normal death path, no Knockback
    assert r["y"][i] + 8 >= 208, r["y"][i]                                       # the hitbox top is at or below the bottom edge of the Room (13 rows of 16)
    assert r["y"][i] + 8 < 208 + 16 + 8, r["y"][i]                               # and it did not fall on for long


def test_the_pit_kills_regardless_of_invincibility(pit_invincible):
    r = pit_invincible
    assert r["inv"][0] > 0
    assert 0 < r["dead"][0] < 120, r["dead"]
    assert r["hp"][r["dead"][0] - 1] == 0

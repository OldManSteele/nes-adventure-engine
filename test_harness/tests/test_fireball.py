"""Task 29.2 (R61): the Fireball archetype in games/fireball_world (`nesbuild build games/fireball_world --game`; lua/fireball.lua).
The Fireball (rise_height 48, wait 2 seconds = 120 frames, gravity 4/16 px/frame squared) sits at the lava surface (y 160), hidden. The tests check the recorded frames: hidden and harmless while it waits, the wait
length, the apex within 1 pixel of the rise height, the fall back to the placement y, the repeated cycle, and that a Player projectile does no damage. The expected y of every flight frame is the integer model of
the Build_Tool (physics.hopper_velocity) stepped as enemy_a.s does: v += gravity, y += v.
Long tests: none (about 60 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.physics import hopper_velocity
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "fireball_world"
pytestmark = pytest.mark.emulator
PLACE_Y, RISE, WAIT_FRAMES, GRAVITY = 160, 48, 120, 4
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("fireball")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "fireball_world-game"
    script = (HARNESS_DIR / "lua" / "fireball.lua").read_text()
    result = run_rom(built / "fireball_world-game.nes", load_symbols(built / "fireball_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
@pytest.fixture(scope="module")
def frames(info):
    rows = [tuple(int(v) for v in r.split(":")) for r in info["rec"].split()]      # (hidden, y, phase, oam)
    return rows
def runs(frames, hidden):
    """The (start, length) of every run of consecutive frames with the given hidden flag."""
    out, start = [], None
    for i, f in enumerate(frames + [(1 - hidden, 0, 0, 0)]):
        if f[0] == hidden and start is None:
            start = i
        elif f[0] != hidden and start is not None:
            out.append((start, i - start))
            start = None
    return out
def model_flight(velocity: int, gravity: int, place_y: int) -> list[int]:
    """The integer y of every frame of one flight, from the launch frame to the landing frame (the y of the landing frame is the placement y)."""
    v, pos, out = -velocity, place_y * 256, []
    while True:
        v += gravity * 16
        pos += v
        if v >= 0 and pos >= place_y * 256:
            return out + [place_y]
        out.append(pos >> 8)
def test_the_fireball_starts_hidden_at_the_placement_and_is_active(info, frames):
    assert info["place_y"] == str(PLACE_Y) and info["place_x"] == "112", info
    assert int(info["state0"]) >> 5 == 2, info                 # LC_ACTIVE
    assert frames[0][0] == 1 and frames[0][1] == PLACE_Y and frames[0][2] == 0, frames[:3]
def test_a_waiting_fireball_is_not_drawn(frames):
    waiting = [f for f in frames if f[0] == 1]
    flying = [f for f in frames if f[0] == 0]
    assert waiting and flying
    assert {f[3] for f in waiting} == {0}, {f[3] for f in waiting}      # no Sprite but the Player's
    assert all(f[3] > 0 for f in flying), flying[:5]
def test_a_waiting_fireball_does_no_contact_damage_and_a_flying_one_does(info):
    assert info["c_hidden_flag"] == "64", info
    assert info["c_hp_hidden_before"] == info["c_hp_hidden_after"] == "50", info          # 120 frames on top of the Player
    assert info["c_hidden_after_launch"] == "0" and info["c_phase"] == "1", info
    assert int(info["c_hp_hit"]) == 50 - 2, info                                         # contact_damage 2 once it starts
def test_the_wait_is_the_wait_parameter_in_frames(frames):
    hidden = runs(frames, 1)
    inner = [n for s, n in hidden if s > 0 and s + n < len(frames)]                    # complete runs between two flights
    assert len(inner) >= 2 and set(inner) == {WAIT_FRAMES}, hidden
def test_the_apex_is_within_one_pixel_of_the_rise_height(frames):
    flights = runs(frames, 0)
    complete = [(s, n) for s, n in flights if s > 0 and s + n < len(frames)]
    assert len(complete) >= 2
    for s, n in complete:
        top = min(f[1] for f in frames[s:s + n])
        assert RISE - 1 <= PLACE_Y - top <= RISE + 1, (PLACE_Y - top)
def test_every_flight_frame_follows_the_model_and_the_fireball_falls_back_to_the_placement_y(frames):
    velocity, _apex = hopper_velocity(RISE, GRAVITY * 16)
    expected = model_flight(velocity, GRAVITY, PLACE_Y)
    complete = [(s, n) for s, n in runs(frames, 0) if s > 0 and s + n < len(frames)]
    for s, n in complete:
        assert [f[1] for f in frames[s:s + n]] == expected[:-1], (n, len(expected))      # the landing frame is hidden again
    assert all(f[1] == PLACE_Y for f in frames if f[0] == 1 and f[2] == 0)             # every waiting frame is at the placement y
def test_the_cycle_repeats(frames):
    complete = [(s, n) for s, n in runs(frames, 0) if s > 0 and s + n < len(frames)]
    assert len(complete) >= 2 and len({n for _s, n in complete}) == 1
    starts = [s for s, _n in complete]
    assert starts[1] - starts[0] == complete[0][1] + WAIT_FRAMES, starts
def test_the_player_is_not_touched_far_from_the_lava(info):
    assert {int(v) for v in info["hp_rec"].split()} == {50}, info["hp_rec"][:200]
def test_a_player_projectile_does_no_damage_and_passes_a_waiting_fireball(info):
    assert info["health_fb"] == "1" and int(info["state_fb"]) >> 5 == 2, info
    assert info["b1_found"] == "1" and info["b2_found"] == "1", info
    assert int(info["b1_alive"]) >= 20, info                                               # the bullet flew on through the waiting Fireball (no hit)
    assert info["b1_health"] == "1" and int(info["b1_state"]) >> 5 == 2, info
    assert int(info["b2_alive"]) < 20, info                                                # the bullet hit the flying Fireball (and was deflected)
    assert info["b2_health"] == "1" and info["b2_damaged_frames"] == "0" and int(info["b2_state"]) >> 5 == 2, info

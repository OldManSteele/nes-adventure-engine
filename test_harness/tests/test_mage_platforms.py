"""Moving platforms (R65; design 5.28): Room lava_lifts (Room 9) of games/mage. `nesbuild build <copy of games/mage> --game`; lua/mage_platforms.lua.
The copy starts in Room lava_lifts at x 40. The test checks:
  - the across lift (wooden_lift_across: right 128 pixels at 1 pixel a frame, 45 frames at each end) moves from x 112 to x 240 exactly, never more than 1 pixel a frame, and stops 45 frames at the far
    end (46 frames at x 240: the arrival frame and the stop) (R65.2, R65.3);
  - the mage dropped on it lands on its top and rides it for 400 frames: his x moves by the lift's x every frame and he stays GROUNDED on its top over the pit (R65.4, R65.5);
  - he rides the up lift (wooden_lift_up: 80 pixels down from y 64 and back) through a whole loop, his feet on its top every frame (R65.4);
  - from the floor under it he jumps up through it and lands on its top; he walks through its side (solid from above only, R65.5);
  - a frost bolt does not hurt it (R65.6);
  - a carry stops at a wall: the lift moves left into the west wall and the mage's hitbox stops at the wall's edge (x 16) while the lift goes on (R65.4);
  - no lag frame.
Long tests: none (about 30 seconds)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_platforms")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "lava_lifts", 40, 136)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_platforms.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info)
def num(info, key):
    return int(info[key])
def test_the_across_lift_moves_its_distance_exactly_and_stops_at_the_end(info):
    assert num(info, "room") == 9
    assert (num(info, "across_min"), num(info, "across_max")) == (112, 240), info
    assert num(info, "across_step_ok") == 1, info
    assert num(info, "across_stop") == 46, info
def test_the_mage_rides_the_across_lift_over_the_pit(info):
    assert num(info, "ride_landed_feet") == num(info, "ride_lift_top") == 144, info
    assert num(info, "ride_same") == 1 and num(info, "ride_grounded") == 1, info
    assert info["ride_range"] == "112,240" and num(info, "ride_room") == 9, info
def test_the_mage_rides_the_up_lift_down_and_up(info):
    assert info["up_range"] == "64,144" and num(info, "up_on") == 1, info
def test_the_lift_is_solid_from_above_only(info):
    assert num(info, "below_feet") == 160, info                  # on the floor under the lift
    assert num(info, "jump_feet") == 128 and num(info, "jump_state") == 0, info     # up through it, then standing on its top (y 128)
    assert num(info, "side_x") > 352, info                       # walked through its side (x 320 to 351)
def test_a_spell_does_not_hurt_the_lift(info):
    assert info["shot_health"] == "1,1" and num(info, "shot_state") == 2, info
def test_a_carry_stops_at_a_wall(info):
    assert num(info, "wall_on") == 1, info
    assert num(info, "wall_left_edge") == 16, info              # the west wall is x 0 to 15
    assert num(info, "wall_lift_x") < 16, info                  # the lift went on without him
def test_no_lag_frame(info):
    assert num(info, "measure_lag_frames") == 0, info

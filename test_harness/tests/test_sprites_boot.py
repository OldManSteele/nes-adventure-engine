"""Task 13.3 part C1: the sprite demo ROM boots and loads Room 0 like the tour (`nesbuild build games/sprite_demo --sprites`). tour.c sets the Transition_Speed of physics.yaml, then calls the loop of playtest.c in code bank 4
through the banked call. The loop loads Room 0 (`start`, Horizontal_Scrolling) and runs the Physics_Step of task 8.7; the Player stands at the Entry_Position of the Room.
Part 2 writes the real loop and its recorded session. Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project

REPO = Path(__file__).resolve().parents[2]
TOUR = REPO / "games" / "sprite_demo"
emulator = pytest.mark.emulator


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("sprites_boot")
    assert build_project(TOUR, root / "build", sprites=True) == 0
    out = root / "build" / "sprite_demo-sprites"
    return out / "sprite_demo-sprites.nes", load_symbols(out / "sprite_demo-sprites.lbl")


@emulator
def test_the_sprite_demo_rom_boots_loads_room_0_and_runs_the_loop_from_code_bank_4(built):
    rom, sym = built
    body = ("at_frame(120, function()\n"
            "  info('boot', table.concat({rd8('playtest_state'), rd16('playtest_frames'), rd8('rl_index'), rd8('tf_speed'), rd8('ph_state'), rd8('bank_r6'),\n"
            "                              s16(sym('ph_x') + 1), s16(sym('ph_y') + 1)}, ','))\n"
            "  finish()\nend)\n")
    body = ("local function s16(a) local v = rd16(a) if v >= 32768 then v = v - 65536 end return v end\n" + body)
    result = run_rom(rom, sym, body, timeout_s=60, allow_lag=True)
    state, frames, room, speed, ph_state, _bank, x, y = (int(v) for v in result.info["boot"].split(","))
    assert state == 1 and frames > 60            # the picture came on and the loop of task 8.7 runs
    assert room == 0 and speed == 4              # Room 0 is loaded; CFG_TRANSITION_SPEED of physics.yaml is in tf_speed
    assert ph_state == 0                         # GROUNDED
    assert (x, y) == (24, 152)                   # the Entry_Position of `start`: standing on the floor (top at 176) as a 24 pixel hero

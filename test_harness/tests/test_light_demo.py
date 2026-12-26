"""Task 28.5 part 2B-2: the playable demo games/light_demo (generator build_tool/scripts/make_light_demo.py; the ROM for Mesen is `nesbuild build games/light_demo --game`, build/light_demo-game/
light_demo-game.nes). lua/light_demo.lua plays it with the buttons only: the Player starts at the top of the Vertical_Scrolling Room `climb`, walks off the bricks down to the floor (the Camera streams the
rows of the whole Room), casts the torch (the Player's Light), fires a fireball (a projectile Light) and drops through the gap of the Doorway down: the vertical Transition_Scroll to `hub`. No lag frame.
The screenshots are written to the test's artifact folder (torch.png, fire.png, hub.png) for a look. The pictures are not compared; the Light's cells are checked cell for cell by test_light_vworld.py.
Long tests: none (about 20 seconds)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "light_demo"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("light_demo")
    dst = root / "light_demo"
    shutil.copytree(PROJECT, dst)
    assert build_project(dst, root / "build", game=True) == 0
    built = root / "build" / "light_demo-game"
    script = (HARNESS_DIR / "lua" / "light_demo.lua").read_text()
    result = run_rom(built / "light_demo-game.nes", load_symbols(built / "light_demo-game.lbl"), script, save_ram=bytes(8192), timeout_s=200, allow_lag=True)      # the boot Room load (rendering off) runs over one frame by design; the lag of the play is counted by the script
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info, root
def test_the_player_falls_down_the_whole_vertical_room(run):
    i, _ = run
    assert int(i["top_y"]) < 40 and int(i["floor_y"]) >= 560, (i["top_y"], i["floor_y"])
    assert int(i["rows_streamed"]) >= 20, i["rows_streamed"]
def test_the_torch_and_a_fireball_light(run):
    i, _ = run
    assert int(i["torch_pt"]) > 0 and int(i["torch_r0"]) == 1
    assert int(i["fire_lit"]) >= 10
def test_the_doorway_down_is_a_transition_scroll_to_hub_and_no_frame_lags(run, tmp_path):
    i, root = run
    assert i["scrolled"] == "1" and i["room_end"] == "1"
    assert int(i["lag"]) == 0
    for name in ("torch", "fire", "hub"):
        (root / f"{name}.png").write_bytes(bytes.fromhex(i[f"png_{name}"]))

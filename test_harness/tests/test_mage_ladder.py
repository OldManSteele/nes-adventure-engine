"""Task 18.3 and 18.4: ladders in games/mage (R20.1 to R20.10; design 5.15, P10). `nesbuild build games/mage --game` (a copy that starts in Room hub); lua/mage_ladder.lua.
Ladder B (column 13, the floor to a Ladder_Top in row 4; the Player is put at its foot, past the hub's pit): up grabs it with the hitbox centered on the column (R20.3, R20.10: center 216 on every climbing step), 1 pixel a step up (climb_up_speed 1.0),
the facing alternates while climbing (the one climbing frame mirrored), no move with no button (R20.4); at the top the feet go flush on the Ladder_Top and the Player stands (R20.5: bottom pixel 63),
up held on top does not grab again; down on the Ladder_Top climbs down at once (R20.2); A on the ladder: airborne with vy 0 (R20.7), then he lands on the floor.
Up again from the floor at its foot and down: the feet land flush on the floor and the Player stands (R20.6).
Ladder A (column 7, up through the ceiling): climbing into the up Doorway takes the Player into Room climb (the open item of 18.3, decided: a climb up counts as moving up at a top Doorway).
Long tests: none (about 15 seconds: one build, one run)."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
ST_GROUNDED, ST_AIRBORNE, ST_CLIMBING = 0, 1, 3
HUB, CLIMB = 2, 1


def start_in_hub(dest: Path) -> Path:
    out = dest / "mage"
    shutil.copytree(PROJECT, out)
    props = {p["name"]: p["value"] for p in json.loads((out / "maps" / "hub.json").read_text())["properties"]}
    state = out / "config" / "starting_state.yaml"
    lines = []
    for line in state.read_text().splitlines():
        if line.startswith("room:"):
            line = "room: hub"
        elif line.startswith("entry_x:"):
            line = f"entry_x: {props['entry_x']}"
        elif line.startswith("entry_y:"):
            line = f"entry_y: {props['entry_y']}"
        lines.append(line)
    state.write_text("\n".join(lines) + "\n")
    return out


@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_ladder")
    assert build_project(start_in_hub(root), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), (HARNESS_DIR / "lua" / "mage_ladder.lua").read_text(), save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items() if not k.startswith("measure")}


def test_up_grabs_the_ladder_centered_on_its_column(info):
    assert info["b_grab_state"] == ST_CLIMBING and info["b_grab_center"] == 216, info


def test_the_hitbox_center_stays_on_the_column_while_climbing(info):
    assert info["b_off_center"] == 0 and info["b_climb_frames"] == 30, info


def test_the_climb_up_is_1_pixel_a_step_and_stops_with_no_button(info):
    assert info["b_climbed_30"] == 30, info
    assert info["b_still_moved"] == 0 and info["b_still_state"] == ST_CLIMBING, info


def test_the_climbing_frame_alternates_its_facing(info):
    assert info["b_facings"] == 2, info


def test_the_player_stands_flush_on_the_ladder_top(info):
    assert info["b_top_state"] == ST_GROUNDED and info["b_top_bottom"] == 63, info
    assert info["b_top_state_held"] == ST_GROUNDED and info["b_top_y_held"] == info["b_top_y"], info


def test_down_on_the_ladder_top_climbs_down_at_once(info):
    assert info["b_down_state"] == ST_CLIMBING and info["b_down_moved"] == 1, info


def test_jump_leaves_the_ladder_with_no_impulse(info):
    assert info["b_jump_state"] == ST_AIRBORNE and info["b_jump_vy"] == 0, info
    assert info["b_landed_state"] == ST_GROUNDED and info["b_landed_y"] == info["b_ground_y"], info


def test_climbing_into_the_up_doorway_changes_the_room(info):
    assert info["a_room"] == CLIMB, {k: v for k, v in info.items() if k.startswith(("a_", "b_landed"))}


def test_climbing_down_onto_the_floor_stands_on_it(info):
    assert info["b_regrab_state"] == ST_CLIMBING and info["b_regrab_y"] < info["b_ground_y"], info
    assert info["b_floor_state"] == ST_GROUNDED and info["b_floor_y"] == info["b_ground_y"], info

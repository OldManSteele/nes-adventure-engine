"""Task 14.2 part B1: the smoke test of the Reference_Game slice, `nesbuild build games/dust_and_iron --game` (build/<project>-game/). The harness boots the ROM, starts a New Game from the title and
the Player walks right and jumps for 300 gameplay frames (test_harness/lua/dust_and_iron.lua, the shape of game_play.lua of test_game_rom.py). The ROM has no lag frame after the boot Room load (frame 4, rendering off, the only frame over one NMI interval). Long tests: none (about 20 seconds)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.sprites import decode_sprite_table
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def play300(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_and_iron")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    sprites = decode_sprite_table((out / "data" / "sprite_table.bin").read_bytes())                  # the table is in name order
    hero = next(d for d in sprites if (d.hitbox.width, d.hitbox.height, d.hitbox.offset_x, d.hitbox.offset_y) == (10, 24, 3, 8))      # R48.43: the Player_Hitbox
    script = (HARNESS_DIR / "lua" / "dust_and_iron.lua").read_text()
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    n, x0, xmax, air, land, dead, first = (int(v) for v in result.info["play"].split(":"))
    return result, {"frames": n, "x0": x0, "xmax": xmax, "air": air, "land": land, "dead": dead, "first": first}, hero
def test_the_slice_boots_starts_a_new_game_and_walks_and_jumps_for_300_gameplay_frames(play300):
    _result, rec, hero = play300
    assert rec["frames"] == 300 and rec["dead"] == 0, rec
    assert rec["x0"] == 24, rec                                                  # starting_state.yaml entry_x: the Player starts in the street
    assert rec["xmax"] >= rec["x0"] + 100, rec                                   # walking at 2 pixels a frame
    assert rec["air"] >= 20 and rec["land"] >= 3, rec                            # the Player leaves the ground and lands, again and again
    assert hero.sprite_count == 8                                                # the hero is 2 by 4 Tiles
def test_the_slice_has_no_lag_frame_after_the_boot_room_load(play300):
    result, rec, _hero = play300
    info = result.info
    # As test_game_rom.py: the boot Room load (frame 4, rendering off, not a gameplay frame) is the only frame over one NMI interval. With -D GATES it is also the only frame allowed to end with
    # lag_flag set (about 304,000 cycles; the NMI phase at its end decides the flag). No other frame lags: no gameplay frame, fade or transition (the New Game Room load in the fade included).
    lag = int(info["measure_lag_frames"])
    assert lag <= 1, (lag, info.get("measure_lag_first_frame"), info.get("measure_lag_last_frame"))
    if lag:
        assert int(info["measure_lag_first_frame"]) <= 5 and int(info["measure_lag_last_frame"]) <= 5 < rec["first"], (info, rec)
    over = int(info["measure_over_frames"])
    assert over <= 1 and (over == 0 or int(info["measure_over_first_frame"]) <= 5), (over, info.get("measure_over_first_frame"))

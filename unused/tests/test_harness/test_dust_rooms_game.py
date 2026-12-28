"""Task 14.2 part B2: the new Rooms of games/dust_and_iron in the game ROM. Three copies of the project start in `well` (the Vertical_Scrolling Room, Room index 4), `desert` (the drain Environment: 1 Health every
240 frames, protected by the Canteen, index 6) and `mine_entrance` (the dark Environment, protected by the Lantern, index 7); the Player is put there by starting_state.yaml (as test_dust_gate_game.py). Each run
has no lag frame in its gameplay frames. The drain loses Health with no Canteen and none with it; the dark palette set is on the PPU (env_pal 1) with no Lantern and off with it.
Long tests: none (about 2 minutes: three builds, five runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
LUA = (HARNESS_DIR / "lua" / "dust_rooms.lua").read_text()
pytestmark = pytest.mark.emulator
CANTEEN, LANTERN = 0x04, 0x08                          # byte 1 of ability_mask: Ability ids 10 and 11
START = {"well": (112, 416), "desert": (24, 144), "mine_entrance": (24, 144)}
@pytest.fixture(scope="module")
def builds(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_rooms")
    out = {}
    for room, (x, y) in START.items():
        dst = root / room / "dust_and_iron"
        shutil.copytree(PROJECT, dst)
        (dst / "config" / "starting_state.yaml").write_text(f"room: {room}\nentry_x: {x}\nentry_y: {y}\nmax_health: 20\nmain_weapon: pocketknife\n")
        assert build_project(dst, root / room / "build", game=True) == 0
        out[room] = root / room / "build" / "dust_and_iron-game"
    return out
def go(builds, room, mask, mode, frames):
    built = builds[room]
    script = f"MASK = {mask}\nMODE = '{mode}'\nFRAMES = {frames}\n" + LUA
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    assert info["lag"] == "0", info                                              # no lag frame in the gameplay frames
    lag = int(info["measure_lag_frames"])
    assert lag <= 1 and (lag == 0 or int(info["measure_lag_last_frame"]) <= 5), (lag, info.get("measure_lag_first_frame"), info.get("measure_lag_last_frame"))      # only the boot Room load (frame 4)
    assert info["dead"] == "0", info
    return info
def test_the_vertical_well_loads_and_the_player_jumps_and_scrolls_with_no_lag_frame(builds):
    info = go(builds, "well", 0, "climb", 600)
    assert info["room"] == "4", info
    assert int(info["ymin"]) < int(info["y0"]) - 16, info                         # the Player left the floor and moved up the shaft
def test_the_desert_drain_takes_health_with_no_canteen(builds):
    info = go(builds, "desert", 0, "stand", 600)
    assert info["room"] == "6" and int(info["h0"]) == 20, info
    assert int(info["h0"]) - int(info["h1"]) == 2, info                           # 1 Health every 240 frames: two losses in 600 frames
def test_the_desert_drain_takes_nothing_with_the_canteen(builds):
    info = go(builds, "desert", CANTEEN, "stand", 600)
    assert info["room"] == "6" and info["h0"] == info["h1"] == "20", info
def test_the_dark_mine_entrance_dims_the_palettes_with_no_lantern(builds):
    info = go(builds, "mine_entrance", 0, "stand", 120)
    assert info["room"] == "7" and info["pal"] == "1", info
def test_the_dark_mine_entrance_stays_bright_with_the_lantern(builds):
    info = go(builds, "mine_entrance", LANTERN, "stand", 120)
    assert info["room"] == "7" and info["pal"] == "0", info

"""Task 14.2 part B2: an Ability_Gate in the game ROM. `_gate_redraw` (stream.s) lives in code bank 8 under `-D GAME` (code bank 0 of the game ROM has no room for it) and item.c calls it with
`call_bank` 8. A copy of games/dust_and_iron starts in `desert` next to its Dynamite gate (Room column 30, rows 9 and 10; the Player stands still). With the Dynamite bit written to ability_mask the
gate opens: tr_gates bit 0 clears, the entry state becomes 1 and the 2 x 2 Tiles of each of the 2 cells change in the nametables (8 bytes, all inside the gate). Without it nothing changes. Neither
run has a lag frame after the boot Room load. Long tests: none (about 30 seconds)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_gate")
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    (dst / "config" / "starting_state.yaml").write_text("room: desert\nentry_x: 400\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\n")
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "dust_and_iron-game"
def go(built, grant):
    script = f"GRANT = {grant}\n" + (HARNESS_DIR / "lua" / "dust_gate.lua").read_text()
    result = run_rom(built / "dust_and_iron-game.nes", load_symbols(built / "dust_and_iron-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    info = result.info
    assert info["lag_after"] == "0", info                                         # no lag frame while the gate is drawn (the boot Room load, frame 4, runs over one NMI interval)
    lag = int(info["measure_lag_frames"])
    assert lag <= 1 and (lag == 0 or int(info["measure_lag_last_frame"]) <= 5), (lag, info.get("measure_lag_first_frame"), info.get("measure_lag_last_frame"))      # only the boot Room load (frame 4, rendering off): none in the New Game fade into the desert or after it
    return info
def test_the_dynamite_gate_opens_in_the_game_rom_when_the_ability_is_granted(built):
    info = go(built, 1)
    assert info["tr_gates"] == "1:0" and info["ov_state"] == "0:1", info
    assert int(info["changed"]) > 0 and info["changed"] == info["in_gate"], info
def test_the_dynamite_gate_stays_shut_without_the_ability(built):
    info = go(built, 0)
    assert info["tr_gates"] == "1:1" and info["ov_state"] == "0:0" and info["changed"] == "0", info

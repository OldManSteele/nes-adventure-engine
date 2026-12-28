"""Task 29 (spell 1): the arcane missile of games/mage, the Main_Weapon the mage starts with (R23.22 was changed so that it may be ranged). `nesbuild build games/mage --game`; lua/mage_missile.lua.
The missile is a Main_Weapon and spends no Mana (the pool is 30 from task 29.2); at most 2 fly at once, it is on screen for 16 frames at 4 pixels a frame (64 pixels, a quarter of the screen; the user's tuning, first built at half); 1 damage is checked in test_mage_build.py.
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_30_mana
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_missile")
    assert build_project(mage_with_30_mana(root), root / "build", game=True) == 0
    return root / "build" / "mage-game"
@pytest.fixture(scope="module")
def info(built):
    script = (HARNESS_DIR / "lua" / "mage_missile.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_mage_starts_with_the_arcane_missile_equipped(info):
    assert info["sel"] == 0
def test_a_missile_flies_a_quarter_of_the_screen_and_ends(info):
    assert info["first_x"] > 0
    assert info["frames_alive"] == 16, info                                # on screen for 16 frames at 4 pixels a frame: 64 pixels, a quarter of the screen
    assert info["last_x"] - info["first_x"] == 15 * 4, info                # 15 steps between the first and the last frame it is drawn
def test_the_fire_presses_give_no_ammo_warning(info):
    assert info["warn"] == 0
def test_a_missile_spends_no_mana(info):
    assert info["mana_before"] == 30 and info["mana_after"] == 30, info
def test_two_missiles_at_most_are_on_screen(info):
    assert info["most_alive"] == 2, info

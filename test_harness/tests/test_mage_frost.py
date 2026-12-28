"""Task 29.2 (spell 2): the frost bolt of games/mage. `nesbuild build games/mage --game`; lua/mage_frost.lua.
The Item frost_tome in Room start gives the Ability Frost (id 3, effect weapon_unlock); SELECT then equips the frost bolt; one cast flies 4 pixels a frame for 64 frames on screen (256 pixels, the whole
screen) and SELECT goes back to the arcane missile. The 2 damage and the larger sprite are checked in test_mage_build.py; the first cast also crosses the whole screen. The freeze of fireballs is not built (it needs an Engine feature).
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
FROST_ID = 3
FROST_KIND = 3                    # projectile_table index + 1 (names sorted: arcane_missile, fireball, frost_bolt)
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_frost")
    assert build_project(mage_with_30_mana(root), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_frost.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: (v if k.startswith("health") else int(v)) for k, v in result.info.items()}
def test_the_mage_starts_without_the_frost_bolt_and_select_stays_on_the_arcane_missile(info):
    assert info["mask_before"] & (1 << FROST_ID) == 0, info
    assert info["sel_without"] == 0, info
def test_the_frost_tome_gives_the_frost_bolt_and_select_equips_it(info):
    assert info["mask_after"] & (1 << FROST_ID), info
    assert info["sel_with"] != 0, info
    assert info["sel_back"] == 0, info
def test_a_frost_bolt_crosses_the_whole_screen(info):
    assert info["kind"] == FROST_KIND, info
    assert info["frames_alive"] == 64, info                            # 64 frames at 4 pixels a frame: 256 pixels
    assert info["last_x"] - info["first_x"] == 63 * 4, info
def test_the_first_cast_also_crosses_the_whole_screen(info):
    """Task 29.2 part D moved the template's walker to x 640 for the lava pit, so nothing is in the bolt's path from x 330 (the Enemies do not spawn when the test writes ph_x)."""
    assert info["hit_kind"] == FROST_KIND and info["hit_frames_alive"] == 64, info
    assert info["health_before"] == "" and info["health_after"] == "", info
def test_the_mana_starts_at_30_and_a_frost_bolt_costs_2(info):
    assert info["hit_mana_before"] == 30 and info["hit_mana_after"] == 28, info
    assert info["mana_before"] == 28 and info["mana_after"] == 26, info

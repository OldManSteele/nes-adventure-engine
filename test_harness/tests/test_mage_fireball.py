"""Task 29.2 part D: the lava fireball of games/mage (R60, R61). `nesbuild build games/mage --game`; lua/mage_fireball.lua.
With the frost bolt the mage freezes the fireball of the lava pit in Room start (no damage, 2 Mana a cast); it stays in place for 10 seconds (600 frames) and he can stand on it; when it thaws he falls.
The behavior itself is tested in detail on games/freeze_world (test_freeze.py, test_freeze_platform.py); this test checks the mage game's content. Long tests: none (about 40 seconds)."""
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
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_fireball")
    assert build_project(mage_with_30_mana(root), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_fireball.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_frost_bolt_freezes_the_fireball_without_damage(info):
    assert info["entry"] >= 0, info
    assert info["health"] == 1, info                                        # health 1 in enemies.yaml: untouched
    assert info["mana"] == 30 - 2 * info["casts"], info
def test_the_frozen_fireball_stays_in_place_for_10_seconds(info):
    assert info["still_frozen"] == 1 and (info["x_after"], info["y_after"]) == (info["freeze_x"], info["freeze_y"]), info
    assert 600 <= info["frozen_frames"] <= 602, info                       # 10 seconds; the hit frame is found within a frame or two of the script's sampling
def test_the_mage_stands_on_the_frozen_fireball(info):
    assert info["land_frames"] < 60 and info["frames_on_box"] == 60 and info["feet"] == info["freeze_y"], info
def test_the_mage_falls_when_it_thaws(info):
    assert info["fell_after_thaw"] == 1, info

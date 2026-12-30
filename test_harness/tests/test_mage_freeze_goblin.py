"""The frost bolt on the goblin of games/mage (2026-12, the user's rules): the first hit on an Enemy that is not frozen only freezes it (no damage), a frozen Enemy holds the frame of its Animation it was
frozen on and does not move, and a freezing hit on a frozen Enemy deals its damage. `nesbuild build games/mage --game` (a copy with the walker at x 200, mage_copy.py); lua/mage_freeze_goblin.lua.
Long tests: none (about 30 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_walker_at
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_freeze_goblin")
    assert build_project(mage_with_walker_at(root, 200), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_freeze_goblin.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_first_frost_hit_freezes_the_goblin_and_deals_no_damage(info):
    assert info["sel"] == 1 and info["walker_found"] == 1, info
    assert info["frozen_1"] == 1 and info["health_before"] == 2 and info["health_after_1"] == 2, info
def test_a_frozen_goblin_holds_its_frame_and_does_not_move(info):
    assert info["still_frozen"] == 1 and info["frozen_steps"] == 1 and info["frozen_xs"] == 1, info
def test_a_frost_hit_on_the_frozen_goblin_deals_the_damage(info):
    assert info["health_after_2"] == 0, info                                              # damage 2, health 2

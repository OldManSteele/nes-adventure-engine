"""Spell 3, part C (R63): the cracked wall of Room start in games/mage. `nesbuild build games/mage --game`; lua/mage_wall.lua.
The arcane missile and the frost bolt leave the wall standing and the mage cannot walk past it; one fireball breaks it (its explosion square touches the wall) and the mage walks through.
The Engine rules (save, Continue, Room change, death, New Game) are tested on games/weak_world (test_weak.py). Long tests: none (about 30 seconds)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_30_mana
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
WALL_X = 656                      # column 41 of Room start
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_wall")
    assert build_project(mage_with_30_mana(root), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_wall.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_wall_stands_at_the_start_of_a_new_game(info):
    assert info["bit_start"] == 0 and info["mask"] & 24 == 24, info
def test_the_arcane_missile_and_the_frost_bolt_do_not_break_it(info):
    assert info["sel_missile"] == 0 and info["sel_frost"] == 1, info
    assert info["bit_missile"] == 0 and info["bit_frost"] == 0, info
    assert info["x_blocked"] < WALL_X, info
def test_a_fireball_breaks_it_and_the_mage_walks_through(info):
    assert info["sel_fire"] == 2 and info["bit_fire"] == 1, info
    assert info["x_open"] > WALL_X, info

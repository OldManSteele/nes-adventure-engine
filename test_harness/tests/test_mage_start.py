"""The mage starts with every spell and Levitate (play-testing, 2026-12): `nesbuild build games/mage --game`; lua/mage_start.lua. Built from games/mage itself, not a copy.
The Ability_Mask holds Frost (3), Fire (4), Levitate (5) and Lightning (6) from the first frame; SELECT cycles the arcane missile, the frost bolt, the fireball, the lightning strike and back; the second press of A in the air, held,
hovers for exactly the 120 frames of the Ability with ph_y unchanged. The mage game has no extra jump.
Long tests: none (about 40 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
FROST_ID, FIRE_ID, LEVITATE_ID, LIGHTNING_ID, FRAMES = 3, 4, 5, 6, 120
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_start")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_start.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_mage_starts_with_frost_fire_lightning_and_levitate(info):
    for ability in (FROST_ID, FIRE_ID, LEVITATE_ID, LIGHTNING_ID):
        assert info["mask"] & (1 << ability), info
def test_select_cycles_the_four_spells(info):
    assert (info["sel0"], info["sel1"], info["sel2"], info["sel3"], info["sel4"]) == (0, 1, 2, 3, 0), info
def test_a_respawn_gives_a_full_charge(info):
    assert info["respawned"] == 1 and info["charge_respawn"] == FRAMES, info                  # task 31.3 (R57.9): the charge was set to 5 before the death
def test_the_hover_runs_120_frames_with_the_height_unchanged(info):
    assert info["charge_new_game"] == FRAMES, info                       # task 31.3 (R57.9): a new game starts with a full charge
    assert info["hover_max_t"] == FRAMES - 1 and info["hover_frames"] >= FRAMES - 1, info
    assert info["hover_y_start"] == info["hover_y_end"] and info["hover_y_start"] < info["ground_y"], info

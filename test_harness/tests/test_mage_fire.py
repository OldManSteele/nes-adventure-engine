"""Spell 3, part A: the fireball of games/mage. `nesbuild build games/mage --game`; lua/mage_fire.lua.
The Item fire_tome in Room start gives the Ability Fire (id 4); SELECT then equips the fireball (the third spell); a cast spends 4 Mana and flies in an arc of about 30 degrees up, rising and then falling,
about half the screen on level ground, in the facing direction (right and left). The 3 damage, the Mana cost and the detonation are checked in test_mage_build.py. Splash and weak walls are parts B and C.
Long tests: none (about 40 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_30_mana
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
FIRE_ID = 4
FIREBALL_KIND = 2                 # projectile_table index + 1 (names sorted: arcane_missile, fireball, frost_bolt)
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_fire")
    assert build_project(mage_with_30_mana(root), root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_fire.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_fire_tome_gives_the_fireball_and_select_equips_the_third_spell(info):
    assert info["mask_before"] & (1 << FIRE_ID) == 0, info
    assert info["mask_after"] & (1 << FIRE_ID), info
    assert info["sel"] == 2, info
def test_a_cast_spends_4_mana(info):
    assert info["r_mana_before"] - info["r_mana_after"] == 4, info
    assert info["l_mana_before"] - info["l_mana_after"] == 4, info
def test_the_fireball_rises_then_falls_in_an_arc(info):
    assert info["r_kind"] == FIREBALL_KIND, info
    assert info["r_top_y"] < info["r_first_y"] - 8, info                  # it rises at least 8 pixels above its start
    assert info["r_last_y"] > info["r_top_y"] + 8, info                   # and then falls
def test_the_launch_angle_is_about_30_degrees_up(info):
    """Over the first 6 frames the shot climbs about 2.2 px a frame less the gravity (0.125 a frame squared) and moves 3.75 px sideways: tan(30) = 0.577 at launch, a little less after 6 frames. 25 to 32 degrees at launch, so about 0.47 over the first 6 frames; the positions are whole pixels (a floor of 12.4), which moves the ratio by 0.05 either way: 0.35 to 0.58."""
    dx, dy = abs(info["r_six_dx"]), info["r_six_dy"]
    assert dx > 0 and 0.35 <= dy / dx <= 0.58, info
    assert info["r_frames_alive"] >= 26, info

def test_the_range_keeps_the_shot_on_screen_for_a_mage_in_the_middle_of_the_screen(info):
    """84 pixels on level ground, a little more because the hitbox starts at mid-height and lands on the floor: 70 to 110 pixels. The mage stands about 128 pixels from either screen edge (sprite 8 wide), so under 110 lands on screen both ways (2026-12, the user's order; before: 131 pixels)."""
    assert 70 <= info["r_last_x"] - info["r_first_x"] <= 110, info
def test_a_left_cast_flies_to_the_left_in_the_same_arc(info):
    assert info["l_kind"] == FIREBALL_KIND, info
    assert 70 <= info["l_first_x"] - info["l_last_x"] <= 110, info
    assert info["l_top_y"] < info["l_first_y"] - 8, info

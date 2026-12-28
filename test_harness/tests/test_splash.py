"""Task 30 part B2 (R62): splash damage in games/splash_world (`nesbuild build games/splash_world --game`, -D SPLASH; lua/splash.lua).
The `launcher` (damage 3) shoots `boom` (straight, detonation radius 1 = a square of 32 pixels, splash_damage 2, hurts_player true) at three Enemies of Health 9 (8 pixel wide posts, 10 pixels apart for a and b,
c 48 pixels from a). Scenes: S1 a direct hit on a (3), b in the radius (2), c outside (0), the Player 90 pixels away (nothing); S2 an impact on the wall with no direct target (2 to the two in the radius,
0 to the third; the Player away); S3 the Player in the radius of a wall impact (Health 50 to 48, Invulnerability_Frames); S4 a second explosion at once, during them (no damage).
Long tests: none (about 20 seconds: one build, one run of about 500 frames)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "splash_world"
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("splash")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "splash_world-game"
    assert "sp_dir" in (built / "splash_world-game.lbl").read_text()                 # the splash code is linked
    script = (HARNESS_DIR / "lua" / "splash.lua").read_text()
    result = run_rom(built / "splash_world-game.nes", load_symbols(built / "splash_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result.info
def test_the_three_enemies_and_the_launcher_are_in_play(info):
    assert info["entries"] == "3" and info["start_x"] == "120 130 168" and info["hp_start"] == "9 9 9" and info["main_weapon"] == "0", info
def test_a_direct_hit_deals_the_weapon_damage_the_neighbour_in_the_radius_the_splash_damage_and_the_far_one_nothing(info):
    assert info["s1"] == "6 7 9", info                                               # 9 - 3 (direct), 9 - 2 (10 pixels behind), 9 (48 pixels behind)
def test_a_player_outside_the_radius_loses_nothing(info):
    assert info["s1_player"] == "50" and info["s1_inv"] == "0" and info["s2_player"] == "50", info
def test_a_wall_impact_deals_the_splash_damage_to_every_enemy_in_the_radius(info):
    assert info["s2"] == "7 7 9", info                                               # no direct target: 2 to each of the two in the square, 0 to the one 40 pixels away
def test_the_player_inside_the_radius_loses_the_splash_damage_and_gets_the_invulnerability_frames(info):
    assert info["s3_player"] == "48" and int(info["s3_inv"]) > 0, info
    assert info["s3"] == "9 9 9", info                                               # the Enemies were away
def test_a_second_explosion_during_the_invulnerability_frames_does_not_hurt(info):
    assert int(info["s4_inv_before"]) > 0 and info["s4_player_before"] == "48" and info["s4_player"] == "48", info
    assert int(info["s4_inv_after"]) > 0 and info["s4_frames"] == info["s3_frames"], info          # the shot did explode, in the same place

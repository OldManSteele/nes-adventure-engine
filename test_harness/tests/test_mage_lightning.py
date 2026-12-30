"""Spell 4: the lightning strike of games/mage (R64). `nesbuild build games/mage --game`; lua/mage_lightning.lua.
The mage starts with it (Ability Lightning, id 6). A cast spends 5 Mana, deals no damage, and stuns every Enemy whose hitbox overlaps the square of radius 3 Metatiles centered on the mage, for exactly the 90 frames
of the Weapon, whichever way he faces; an Enemy outside the square is not stunned. The Hit_Reaction rules, the restart of a stun, Bosses and the build checks are in test_stun_world.py and test_mage_build.py.
The test builds a copy that starts in Room cave (the fire area, with the lava fireball) with its goblin placement as the walker at x 200 (mage_copy.py), so that it is in play.
Long tests: none (about 40 seconds: one build, one run)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from mage_copy import mage_with_walker_at
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
HIT_STOP_FRAMES = 3                 # combat.s: the hit-stop of a damaging hit on an Enemy (2026-12)
def run_copy(tmp_path_factory, name, edits=()):
    root = tmp_path_factory.mktemp(name)
    project = mage_with_walker_at(root, 200, "cave")         # 2026-12: the lava fireball is in Room cave (the fire area)
    for file, old, new in edits:
        path = project / "config" / file
        text = path.read_text()
        assert old in text, (file, old)
        path.write_text(text.replace(old, new, 1))
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_lightning.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    return run_copy(tmp_path_factory, "mage_lightning")
@pytest.fixture(scope="module")
def no_reaction(tmp_path_factory):
    return run_copy(tmp_path_factory, "mage_lightning_none", [("enemies.yaml", "name: walker, archetype: Patrol,", "name: walker, archetype: Patrol, hit_reaction: none,")])
@pytest.fixture(scope="module")
def with_damage(tmp_path_factory):
    return run_copy(tmp_path_factory, "mage_lightning_damage", [("weapons.yaml", "damage: 0, projectile: lightning", "damage: 1, projectile: lightning"), ("enemies.yaml", "health: 2,", "health: 9,")])      # health 9: the four strikes of the route do not kill it
def test_the_strike_is_the_fourth_spell_and_the_walker_is_in_play(info):
    assert info["sel"] == 3 and info["walker_found"] == 1, info
def test_an_enemy_outside_the_square_is_not_stunned(info):
    assert info["far_stunned_frames"] == 0, info
def test_an_enemy_inside_the_square_is_stunned_for_exactly_90_frames(info):
    """The stun is set in the frame of the strike (the burst detonates in the frame of the cast) and the Enemy's tick counts it down once in that frame, as for any Hit_Reaction: the test counts the frames after the cast frame, 89, so 90 with it."""
    assert info["near_first"] == 1 and info["near_stunned_frames"] == 89 and info["near_hit_max"] == 89, info
def test_the_area_is_centered_on_the_mage_not_in_front_of_him(info):
    assert info["behind_first"] == 1 and info["behind_stunned_frames"] == 89, info
def test_a_cast_costs_5_mana_and_deals_no_damage(info):
    for tag in ("far_", "near_", "behind_"):
        assert info[tag + "mana_spent"] == 5 and info[tag + "health_change"] == 0, (tag, info)
def test_a_second_strike_restarts_the_stun_and_does_not_extend_it(info):
    assert info["restart1_first_hit"] == 89 and info["restart1_stunned_frames"] == 40, info       # 40 frames later about 49 are left
    assert info["restart2_first_hit"] == 89 and info["restart2_stunned_frames"] == 89, info
def test_an_enemy_with_the_hit_reaction_none_is_not_stunned(no_reaction):
    assert no_reaction["near_stunned_frames"] == 0 and no_reaction["near_health_change"] == 0, no_reaction
    assert no_reaction["near_mana_spent"] == 5, no_reaction
def test_a_stun_weapon_with_damage_deals_it_and_still_stuns(with_damage):
    assert with_damage["far_health_change"] == 0 and with_damage["far_stunned_frames"] == 0, with_damage
    # 2026-12: a damaging hit holds the game for HIT_STOP_FRAMES (combat.s): the stun still lasts 89 gameplay frames, and the script counts the frames of the hit-stop as well
    assert with_damage["near_health_change"] == 1 and with_damage["near_stunned_frames"] == 89 + HIT_STOP_FRAMES, with_damage
def test_a_stunned_enemy_stays_in_place(info):
    """The user's report (2026-12): the walker slid left during the stun (its Hit_Reaction is knockback, and the stun ran the Knockback motion). A spell stun now has no motion: the x is the same in every stunned frame."""
    for tag in ("near_", "behind_", "restart2_"):
        assert info[tag + "x_moved"] == 0, (tag, info)
def test_the_lava_fireball_is_not_stunned(info):
    """The user's report: the strike affected the lava fireball. An invulnerable Enemy (the Fireball, R61.4) is part of the Room and is not stunned: it keeps rising and falling."""
    assert info["fb_found"] == 1, info
    assert abs(info["fb_dx"]) < 48 and abs(info["fb_dy"]) < 48, info                     # its origin is inside the square of the strike (48 pixels each way): the strike reached it
    assert info["fb_stunned"] == 0 and info["fb_marked"] == 0, info
    assert info["fb_y_values"] > 5, info

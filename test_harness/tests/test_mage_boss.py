"""The first mage Boss (task 29.4): the pyromancer of Room boss_fire and the tome room behind it, in games/mage. `nesbuild build <copy of games/mage> --game`; lua/mage_boss.lua.
The copy starts in Room cave (Room 5) at x 700 with the frost bolt and the slide, without the fireball. The test checks, through the real Doorways:
  - the cave's east Doorway leads to Room boss_fire (Room 7); the Boss spawns at full Health (20) with its title card and the exits are sealed; the sealed west Doorway does not let the mage out;
  - touching it costs the mage 2 health (the Boss's contact damage, R33.1);
  - a frost bolt hurts it (2 damage); the Phase_Runner changes phase at Health 12 and 6 and walks faster;
  - the defeat sets the Defeated_Flag and unseals the exits; the east Doorway leads to the tome room (Room 8), where the pedestal's fire_tome gives the Ability Fire (bit 4);
  - back in the boss room no Boss is created and the exits stay open (R32.4, R32.5).
Long tests: none (about 1 minute)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import mage_copy
HARNESS_DIR = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_boss")
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    mage_copy.start_in(project, "cave", 700, 136)
    state = project / "config" / "starting_state.yaml"
    text, n = re.subn(r"^abilities: \[.*\]", "abilities: [Frost, Slide]", state.read_text(), flags=re.M)
    assert n == 1
    state.write_text(text)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_boss.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
def test_the_cave_leads_to_the_boss_room_where_the_boss_spawns_and_the_exits_seal(info):
    assert info["start_room"] == 5 and info["boss_room"] == 7, info
    assert info["boss_flag_before"] == 0 and info["boss_health_in"] == 20, info
    assert info["boss_x_in"] >= 170, info                       # the right half of the arena
    assert info["sealed_in"] == 1 and info["sealed_fight"] == 1, info
    assert info["boss_lifecycle_fight"] == 2, info              # active after the title card
    assert 20 <= info["card_frames"] <= 120, info
def test_the_sealed_doorway_keeps_the_mage_in(info):
    assert info["room_after_west"] == 7 and (info["x_after_west"] < 64 or info["x_after_west"] > 65000), info   # the sealed edge: the mage stands at the wall (x wraps to -3)
def test_touching_the_boss_costs_the_mage_its_contact_damage(info):
    assert info["player_health_before"] == 20 and info["player_health_after"] == 18, info      # contact damage 2 (bosses.yaml), once (the invincibility frames stop repeats)
def test_a_frost_bolt_hurts_and_the_phases_speed_the_boss_up(info):
    assert info["health_before_hit"] - info["health_after_hit"] == 2, info
    assert info["phase_a"] == 0, info
    assert info["phase_b"] == 1 and info["speed_b"] == 22, info
    assert info["phase_c"] == 2 and info["speed_c"] == 32, info
def test_the_defeat_sets_the_flag_and_opens_the_exits(info):
    assert info["flag_after"] == 1 and info["sealed_after"] == 0, info
def test_the_pedestal_gives_the_fireball_ability(info):
    assert info["fire_bit_start"] == 0, info
    assert info["tome_room"] == 8 and info["fire_bit_after"] == 1, info
def test_a_defeated_boss_is_not_created_again(info):
    assert info["back_room"] == 7 and info["back_flag"] == 1, info
    assert info["back_lifecycle"] == 0 and info["back_sealed"] == 0, info

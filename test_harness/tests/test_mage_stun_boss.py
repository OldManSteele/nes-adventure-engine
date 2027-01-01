"""Spell 4 in the mage game (R64.4): a stun Weapon reaches a Boss only when its `stuns_bosses` is true. The ROM is `nesbuild build <copy of games/mage> --game`; the copy starts in Room boss_fire
(the pyromancer) with the Ability Lightning and Mana 30 (no regeneration), and lua/mage_stun_boss.lua casts the lightning strike (`stuns: 90`, damage 0, 5 Mana) next to the Boss.
  - `stuns_bosses: true`: the Boss is stunned (lifecycle state 3) and takes no damage;
  - `stuns_bosses: false` (the default, the demo's setting): the Boss is not stunned and takes no damage; the Mana is spent in both.
Long tests: none (two builds, two runs)."""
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
def run_copy(tmp_path_factory, name, stuns_bosses):
    root = tmp_path_factory.mktemp(name)
    project = root / "mage"
    shutil.copytree(mage_copy.MAGE, project)
    cfg = project / "config"
    mage_copy.start_in(project, "boss_fire", 40, 136)
    game = cfg / "game.yaml"
    text, n = re.subn(r"^mana: \{.*\}.*$", "mana: {max: 30}", game.read_text(), flags=re.M)
    assert n == 1
    game.write_text(text)
    state = cfg / "starting_state.yaml"
    text, n = re.subn(r"^abilities: \[.*\]", "abilities: [Lightning]", state.read_text(), flags=re.M)
    assert n == 1
    state.write_text(text)
    weapons = cfg / "weapons.yaml"
    text, n = re.subn(r"stuns: 90, stuns_bosses: (true|false)", f"stuns: 90, stuns_bosses: {str(stuns_bosses).lower()}", weapons.read_text())
    assert n == 1
    weapons.write_text(text)
    assert build_project(project, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    script = (HARNESS_DIR / "lua" / "mage_stun_boss.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
@pytest.fixture(scope="module")
def stunning(tmp_path_factory):
    return run_copy(tmp_path_factory, "mage_stun_boss_true", True)
@pytest.fixture(scope="module")
def default(tmp_path_factory):
    return run_copy(tmp_path_factory, "mage_stun_boss_false", False)
def test_with_stuns_bosses_the_pyromancer_is_stunned_and_takes_no_damage(stunning):
    assert stunning["boss_active"] == 1 and stunning["sel"] == 3, stunning
    assert stunning["stunned_frames"] == 30, stunning       # stunned for the whole 30 frames watched
    assert stunning["first_hit"] in (88, 89), stunning       # the 90 frames of the Weapon, less the frames that the Boss's own tick took in the frame of the strike
    assert stunning["health_after"] == stunning["health_before"], stunning
    assert stunning["mana_after"] == stunning["mana_before"] - 5, stunning
def test_without_stuns_bosses_the_pyromancer_is_not_stunned_and_takes_no_damage(default):
    assert default["boss_active"] == 1 and default["sel"] == 3, default
    assert default["stunned_frames"] == 0, default
    assert default["health_after"] == default["health_before"], default
    assert default["mana_after"] == default["mana_before"] - 5, default

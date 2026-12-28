"""Spell 4 (R64.4): a stun Weapon reaches a Boss only when its `stuns_bosses` is true. The ROM is `nesbuild build <copy of games/dust_and_iron> --game`; the copy starts in the Boss Room with the Ability Strike
(a Special_Item with a burst projectile, `stuns: 90`, damage 0, 9 Item_Ammo) and lua/stun_boss.lua casts it next to the Bandit Chief.
  - `stuns_bosses: true`: the Boss is stunned (lifecycle state 3) and takes no damage;
  - `stuns_bosses: false` (the default): the Boss is not stunned and takes no damage; the Item_Ammo is spent in both.
Long tests: none (about 40 seconds: two builds, two runs)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
def run_copy(tmp_path_factory, name, stuns_bosses):
    root = tmp_path_factory.mktemp(name)
    dst = root / "dust_and_iron"
    shutil.copytree(PROJECT, dst)
    cfg = dst / "config"
    (cfg / "starting_state.yaml").write_text("room: boss\nentry_x: 24\nentry_y: 144\nmax_health: 20\nmain_weapon: pocketknife\nabilities: [Strike]\n")
    with (cfg / "abilities.yaml").open("a") as f:
        f.write("  - {name: Strike, id: 6, effect: weapon_unlock, message: msg.strike}\n")
    with (cfg / "projectiles.yaml").open("a") as f:
        f.write("  - {name: strike, motion: burst, speed: 1, lifetime: 2, sprite: muzzle, detonation: {fuse: 1, radius: 3}}\n")
    with (cfg / "weapons.yaml").open("a") as f:
        f.write(f"  - name: strike\n    ability: Strike\n    action: weapon\n    weapon: {{kind: ranged, damage: 0, projectile: strike, max_projectiles: 1, stuns: 90, stuns_bosses: {str(stuns_bosses).lower()}}}\n    item_ammo_max: 9\n    item_ammo_start: 9\n")
    hud = cfg / "hud.yaml"
    hud.write_text(hud.read_text().replace("  - {weapon: lasso, tile: 88}\n", "  - {weapon: lasso, tile: 88}\n  - {weapon: strike, tile: 86}\n", 1))
    text = cfg / "text.yaml"
    body = text.read_text()
    assert "  msg.lasso:" in body, body
    text.write_text(body.replace("  msg.lasso:", "  msg.strike: STRIKE\n  msg.lasso:", 1))
    assert build_project(dst, root / "build", game=True, out=io.StringIO(), err=io.StringIO()) == 0
    out = root / "build" / "dust_and_iron-game"
    result = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), (HARNESS_DIR / "lua" / "stun_boss.lua").read_text(), save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return {k: int(v) for k, v in result.info.items()}
@pytest.fixture(scope="module")
def stunning(tmp_path_factory):
    return run_copy(tmp_path_factory, "stun_boss_true", True)
@pytest.fixture(scope="module")
def default(tmp_path_factory):
    return run_copy(tmp_path_factory, "stun_boss_false", False)
def test_with_stuns_bosses_the_boss_is_stunned_and_takes_no_damage(stunning):
    assert stunning["boss_active"] == 1 and stunning["sel"] == 3, stunning
    assert stunning["stunned_frames"] == 30, stunning       # stunned for the whole 30 frames watched
    assert stunning["first_hit"] in (88, 89), stunning       # the 90 frames of the Weapon, less the frames that the Boss's own tick took in the frame of the strike
    assert stunning["health_after"] == stunning["health_before"], stunning
    assert stunning["ammo_after"] == stunning["ammo_before"] - 1, stunning
def test_without_stuns_bosses_the_boss_is_not_stunned_and_takes_no_damage(default):
    assert default["boss_active"] == 1 and default["sel"] == 3, default
    assert default["stunned_frames"] == 0, default
    assert default["health_after"] == default["health_before"], default
    assert default["ammo_after"] == default["ammo_before"] - 1, default

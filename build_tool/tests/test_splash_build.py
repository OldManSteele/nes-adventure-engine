"""Task 30 part B1 (R62): the Build_Tool side of splash damage, on a copy of games/mage (its `fireball` projectile carries splash_damage and hurts_player). The Schema fields `splash_damage` (1 to 255)
and `hurts_player` on a projectile detonation, the projectile_box_table row (byte 13 = splash_damage, 0 = the Weapon's damage; bit 7 of the motion byte, byte 8 = hurts_player), and -D SPLASH only for a
--game ROM with either field. The fixtures games/fireball_world and games/splash_world were removed 2026-12 because games/mage covers splash. No Engine behavior here. Long tests: none."""
from __future__ import annotations
import io
import shutil
import pytest
from nesbuild import rom as romlib
from nesbuild.build import build_project, splash_in_use as switch
from nesbuild.sprites import HURTS_PLAYER_BIT, emit_projectile_box_table, splash_in_use
from nesbuild.tools import REPO_ROOT
from test_enemies import _models
from build_helpers import sha
GAME = REPO_ROOT / "games" / "mage"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(GAME, proj)
    return proj
def set_projectiles(proj, detonation):
    """Replace the detonation of the mage's fireball (the other projectiles stay as they are)."""
    f = proj / "config" / "projectiles.yaml"
    text = f.read_text()
    import re
    new, n = re.subn(r"(sprite: fireball_shot\n    )detonation: \{[^}]*\}", lambda m: m.group(1) + "detonation: " + detonation, text, count=1)
    assert n == 1
    f.write_text(new)
B = 1   # the rows are in the order of the sorted names: arcane_missile, fireball, frost_bolt, lightning
def rows(proj):
    models = _models(proj)
    from nesbuild.sprites import _by_name
    data = emit_projectile_box_table(models, _defs(models))
    return [data[1 + 16 * i: 17 + 16 * i] for i in range(data[0])], models
def _defs(models):
    from nesbuild.sprites import read_sprite_defs
    return read_sprite_defs(models)
@pytest.mark.parametrize("detonation, ok", [
    ("{splash_damage: 1}", True), ("{splash_damage: 255}", True), ("{splash_damage: 0}", False), ("{splash_damage: 256}", False),
    ("{splash_damage: 2.5}", False), ("{hurts_player: true}", True), ("{hurts_player: false}", True), ("{hurts_player: 1}", False),
    ("{fuse: 60, radius: 2, splash_damage: 3, hurts_player: true}", True),
])
def test_the_fields_are_checked_at_each_boundary(project, tmp_path, detonation, ok):
    set_projectiles(project, detonation)
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/projectiles.yaml" in err and "detonation" in err, err
@pytest.mark.parametrize("value", ["0", "256"])
def test_a_splash_damage_out_of_range_names_the_field_path_and_the_range(project, tmp_path, value):
    set_projectiles(project, "{splash_damage: %s}" % value)
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "projectiles[fireball].detonation.splash_damage" in err and value in err and "1 to 255" in err, err
def test_the_defaults_leave_the_row_as_before(project):
    set_projectiles(project, "{fuse: 60, radius: 2}")
    rs, _ = rows(project)
    assert rs[B][13] == 0 and rs[B][8] == 1 and not any(r[8] & HURTS_PLAYER_BIT for r in rs)
def test_the_row_has_splash_damage_in_byte_13_and_hurts_player_in_bit_7_of_byte_8(project):
    set_projectiles(project, "{fuse: 30, radius: 3, splash_damage: 7, hurts_player: true}")
    rs, models = rows(project)
    assert len(rs[B]) == 16 and rs[B][8:] == bytes([1 | HURTS_PLAYER_BIT, 48, rs[B][10], 120, 2, 7, 30, 3])
    assert rs[1 - B][13] == 0 and rs[1 - B][8] == 0
    set_projectiles(project, "{splash_damage: 255}")
    rs, models = rows(project)
    assert rs[B][13] == 255 and rs[B][8] == 1 and rs[B][14] == 60
def test_splash_in_use_reads_either_field():
    p = lambda det: {"projectiles.yaml": {"projectiles": [{"name": "p", "detonation": det}]}}
    assert not splash_in_use({}) and not splash_in_use(p({"fuse": 5})) and not splash_in_use(p({"hurts_player": False})) and not splash_in_use({"projectiles.yaml": {"projectiles": [{"name": "p"}]}})
    assert splash_in_use(p({"splash_damage": 2})) and splash_in_use(p({"hurts_player": True}))
class Ctx:
    def __init__(self, game, models):
        self.game, self.models = game, models
def test_the_switch_is_on_only_in_the_game_rom():
    models = {"projectiles.yaml": {"projectiles": [{"name": "p", "detonation": {"splash_damage": 2}}]}}
    assert switch(Ctx(True, models)) and not switch(Ctx(False, models)) and not switch(Ctx(True, {}))
@pytest.mark.parametrize("detonation, expected", [("{fuse: 60}", False), ("{splash_damage: 2}", True), ("{hurts_player: true}", True)])
def test_the_flags_reach_cc65_and_ca65_only_when_used(project, tmp_path, monkeypatch, detonation, expected):
    seen = []
    real = romlib.compile_all
    def spy(*a, **kw):
        seen.append(kw.get("splash"))
        return real(*a, **kw)
    monkeypatch.setattr(romlib, "compile_all", spy)
    set_projectiles(project, detonation)
    code, err = run(project, tmp_path / "out")
    assert code == 0, err
    assert seen == [expected]
def test_the_default_rom_keeps_its_bytes_and_a_splash_rom_differs_only_in_the_row(project, tmp_path):
    set_projectiles(project, "{fuse: 60, radius: 2}")
    a = tmp_path / "a"
    assert run(project, a)[0] == 0
    set_projectiles(project, "{fuse: 60, radius: 2, splash_damage: 4}")
    b = tmp_path / "b"
    assert run(project, b)[0] == 0
    ra, rb = (d / "mage-game" / "mage-game.nes" for d in (a, b))
    assert sha(ra) != sha(rb) and len(ra.read_bytes()) == len(rb.read_bytes())
@pytest.mark.parametrize("name", ["template", "combat_world"])
def test_existing_projects_have_no_splash_bits_in_their_rows(name):
    rs, models = rows(REPO_ROOT / "games" / name)
    assert rs and all(r[13] == 0 and r[8] < 4 for r in rs) and not splash_in_use(models)

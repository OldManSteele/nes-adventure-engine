"""Task 28.5 part 2A: `light_radius` on a weapon and the light spell (`light_frames` on a utility Special_Item of the archetype `light`) in the Build_Tool (R58.3; build_tool/nesbuild/lights.py, weapons.py,
mana.py, schema.py, engine/schema/weapons.schema.yaml). Covers the exact Config_Errors (range, a field on the wrong kind of item, a spell or a radius without a `lights` entry, the pool rules for a utility
item), the weapon_table row of the spell, light_generated.h (lt_wlight, one byte for each Weapon id), the constants (LIGHTS_PROJ only with a light_radius), the fixture games/light_spell_world (the generator
writes its files byte for byte) and the isolation (no light_radius: no table, no constant, and a game without Lights builds no light code). No emulator (test_harness/tests/test_light_spell.py runs the ROM).
Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
from nesbuild.weapons import decode_weapon_table
PROJECT = REPO_ROOT / "games" / "light_spell_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_light_spell_world.py"
LIGHTS = "lights: {max: 3, max_bytes_per_frame: 1, player_radius: 1}\n"
TORCH_POOL = "    pool: mana\n    cost: 10\n"
def run(project, root, **kw):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, **kw)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "light_spell_world"
    shutil.copytree(PROJECT, proj)
    return proj
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out", game=True)
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]
def built(project, tmp_path):
    code, lines = run(project, tmp_path / "out", game=True)
    assert code == 0, lines
    return tmp_path / "out" / "light_spell_world-game"
# ------------------------------------------------------------------------------------------------ the exact Config_Errors (R58.3)
@pytest.mark.parametrize("old, new, line", [
    ("light_frames: 90", "light_frames: 0", "config/weapons.yaml:10: special_items[torch].light_frames: expected an integer from 1 to 255, found 0"),
    ("light_frames: 90", "light_frames: 256", "config/weapons.yaml:10: special_items[torch].light_frames: expected an integer from 1 to 255, found 256"),
    ("light_radius: 2", "light_radius: 3", "config/weapons.yaml:16: special_items[fireball].weapon.light_radius: expected an integer from 0 to 2, found 3"),
    ("light_radius: 2", "light_radius: -1", "config/weapons.yaml:16: special_items[fireball].weapon.light_radius: expected an integer from 0 to 2, found -1"),
    ("    pool: mana\n    cost: 5\n", "    light_frames: 5\n    pool: mana\n    cost: 5\n",
     "config/weapons.yaml:17: special_items[fireball].light_frames: expected no field 'light_frames' (it applies only when action is utility), found 5"),
    ("    light_frames: 90\n", "", "config/weapons.yaml:9: special_items[torch].light_frames: expected a light_frames from 1 to 255 (the utility archetype light turns the Player's Light on for that many frames), found missing"),
    ("archetype: light", "archetype: grapple", "config/weapons.yaml:10: special_items[torch].light_frames: expected no light_frames (it applies only to the utility archetype light), found 90"),
])
def test_the_exact_config_errors_of_the_light_fields(project, tmp_path, old, new, line):
    edit(project, "weapons.yaml", old, new)
    assert errors(project, tmp_path) == [line]
def test_a_spell_with_the_pool_and_no_mana_entry_is_still_the_mana_error(project, tmp_path):
    edit(project, "game.yaml", "mana: {max: 50, start: 30}\n", "")
    assert "config/weapons.yaml:11: special_items[torch].pool: expected a `mana` entry in config/game.yaml (the pool that the spell torch spends from, R56.3), found pool: mana and no mana entry" in errors(project, tmp_path)
def test_a_light_spell_and_a_light_radius_need_a_lights_entry(project, tmp_path):
    edit(project, "game.yaml", LIGHTS, "")
    assert errors(project, tmp_path) == [
        "config/weapons.yaml:10: special_items[torch].light_frames: expected a `lights` entry in config/game.yaml (the Lights of R58.1) for a light spell, found light_frames: 90 and no lights entry",
        "config/weapons.yaml:16: special_items[fireball].weapon.light_radius: expected a `lights` entry in config/game.yaml (the Lights of R58.1) for a weapon with a light_radius, found light_radius: 2 and no lights entry"]
def test_a_main_weapon_and_a_temporary_weapon_with_a_light_radius_need_the_entry_too(project, tmp_path):
    edit(project, "game.yaml", LIGHTS, "")
    edit(project, "weapons.yaml", "startup_frames: 2,", "light_radius: 1, startup_frames: 2,")
    lines = errors(project, tmp_path)
    assert any("short_blade.light_radius: expected a `lights` entry" in ln and ln.endswith("found light_radius: 1 and no lights entry") for ln in lines), lines
def test_the_light_spell_may_spend_mana_but_the_grapple_may_not(project, tmp_path):
    edit(project, "weapons.yaml", "archetype: light}\n    light_frames: 90\n", "archetype: grapple}\n")
    assert errors(project, tmp_path) == [
        "config/weapons.yaml:10: special_items[torch].pool: expected no pool on a utility Special_Item that is not a light spell (only the light spell, with light_frames, spends Mana), found pool: mana"]
def test_the_pool_rules_hold_for_the_light_spell(project, tmp_path):
    edit(project, "weapons.yaml", "    cost: 10\n", "")
    assert errors(project, tmp_path) == ["config/weapons.yaml:11: special_items[torch].cost: expected a cost from 1 to 255 (a spell that spends from the Mana needs its cost, R56.3), found missing"]
def test_a_light_spell_without_a_pool_is_free(project, tmp_path):
    edit(project, "weapons.yaml", TORCH_POOL, "")
    built(project, tmp_path)
# ------------------------------------------------------------------------------------------------ the tables and constants
def test_the_weapon_table_row_of_the_light_spell_and_the_projectile_radii(project, tmp_path):
    root = built(project, tmp_path)
    rows = decode_weapon_table((root / "data" / "weapon_table.bin").read_bytes())
    mains = 1
    torch, fireball = rows[mains], rows[mains + 1]
    assert (torch.kind, torch.armor_piercing, torch.damage, torch.fire_interval, torch.swing_pattern, torch.projectile) == (2, 90, 0, 0, 0, 255)
    assert torch.extra == (0, 10), "no Item_Ammo of its own; the cost in byte 19"
    assert (fireball.kind, fireball.armor_piercing, fireball.extra) == (0, 0, (0, 5))
    header = (root / "generated" / "light_generated.h").read_text()
    assert "#define LT_WEAPONS 3" in header and "const unsigned char lt_wlight[LT_WEAPONS] = { 255, 255, 2 };" in header
    assert re.search(r"#define LIGHTS_PROJ\s+1\b", (root / "generated" / "config_generated.h").read_text())
    assert "LIGHTS_PROJ = 1\n" in (root / "generated" / "config_generated.inc").read_text()
def test_without_a_light_radius_there_is_no_projectile_table_and_no_constant(project, tmp_path):
    edit(project, "weapons.yaml", ", light_radius: 2", "")
    root = built(project, tmp_path)
    assert "lt_wlight" not in (root / "generated" / "light_generated.h").read_text()
    assert "LIGHTS_PROJ" not in (root / "generated" / "config_generated.h").read_text()
    assert "LIGHTS_PROJ" not in (root / "generated" / "config_generated.inc").read_text()
def test_a_light_radius_of_zero_is_a_light_of_one_cell(project, tmp_path):
    edit(project, "weapons.yaml", "light_radius: 2", "light_radius: 0")
    root = built(project, tmp_path)
    assert "{ 255, 255, 0 }" in (root / "generated" / "light_generated.h").read_text()
def test_the_projectile_ages_row_is_in_the_report_only_with_a_light_radius(project, tmp_path):
    out = io.StringIO()
    build_project(project, tmp_path / "a2", out=out, err=io.StringIO(), game=True)
    assert "Light projectile ages (light_a.s)" in out.getvalue()
    edit(project, "weapons.yaml", ", light_radius: 2", "")
    out = io.StringIO()
    build_project(project, tmp_path / "b", out=out, err=io.StringIO(), game=True)
    assert "Light projectile ages" not in out.getvalue() and "Lights (light_a.s)" in out.getvalue()
# ------------------------------------------------------------------------------------------------ isolation (R58.7)
def test_a_project_without_lights_builds_no_light_code(tmp_path):
    """games/mana_world has no `lights` entry and no unlit Room: no light symbols in the ROM, no light constants, the weapon rows have byte 2 = 0."""
    proj = tmp_path / "mana_world"
    shutil.copytree(REPO_ROOT / "games" / "mana_world", proj)
    code, lines = run(proj, tmp_path / "out", game=True)
    assert code == 0, lines
    root = tmp_path / "out" / "mana_world-game"
    assert not (root / "generated" / "light_generated.h").exists()
    assert "LIGHTS" not in (root / "generated" / "config_generated.h").read_text()
    labels = (root / "mana_world-game.lbl").read_text()
    assert "lt_" not in labels and "light_" not in labels
    assert all(r.armor_piercing == 0 for r in decode_weapon_table((root / "data" / "weapon_table.bin").read_bytes()))
def test_a_light_radius_in_a_game_without_lights_is_a_config_error_not_light_code(tmp_path):
    proj = tmp_path / "mana_world"
    shutil.copytree(REPO_ROOT / "games" / "mana_world", proj)
    edit(proj, "weapons.yaml", "projectile: bullet, max_projectiles: 2, fire_interval: 20}", "projectile: bullet, max_projectiles: 2, fire_interval: 20, light_radius: 1}")
    lines = errors(proj, tmp_path)
    assert lines and all("expected a `lights` entry in config/game.yaml" in ln for ln in lines), lines
# ------------------------------------------------------------------------------------------------ the fixture
def test_the_generator_writes_the_fixture_byte_for_byte(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    for n in ("config/game.yaml", "config/weapons.yaml", "config/abilities.yaml", "config/projectiles.yaml", "config/starting_state.yaml", "config/text.yaml", "maps/dark.json"):
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n
def test_the_fixture_builds_twice_to_the_same_bytes(tmp_path):
    shas = []
    for name in ("a", "b"):
        proj = tmp_path / name / "light_spell_world"
        shutil.copytree(PROJECT, proj)
        assert run(proj, tmp_path / name / "out", game=True)[0] == 0
        shas.append((tmp_path / name / "out" / "light_spell_world-game" / "light_spell_world-game.nes").read_bytes())
    assert shas[0] == shas[1]

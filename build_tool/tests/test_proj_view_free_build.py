"""projectiles.yaml `free_outside_view` (build_tool/nesbuild/weapons.py view_free_constants, engine/schema/projectiles.schema.yaml, engine/src/proj.s PROJ_VIEW_FREE): a game-wide opt-in rule that frees a Player
projectile whose center is outside the Camera_View. Covers the schema (a boolean, default false), the symbol (PROJ_VIEW_FREE in config_generated.inc only when true) and the isolation (absent and false
build the same ROM; a project without the key keeps its bytes). games/light_demo is the fixture (make_light_demo.py turns the rule on). No emulator (test_harness/tests/test_light_view_free.py runs the ROM).
Long tests: none."""
from __future__ import annotations
import io
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.schema import load_schemas
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "light_demo"
def built(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    assert code == 0, err.getvalue()
    return root / "light_demo-game"
def set_rule(project, value):
    p = project / "config" / "projectiles.yaml"
    lines = [ln for ln in p.read_text().splitlines(keepends=True) if not ln.startswith("free_outside_view")]
    p.write_text(("" if value is None else f"free_outside_view: {value}\n") + "".join(lines))
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "light_demo"
    shutil.copytree(PROJECT, proj)
    return proj
def test_the_schema_has_a_boolean_that_defaults_to_false():
    root = load_schemas().schemas["projectiles"].root
    f = root["fields"]["free_outside_view"]
    assert f["type"] == "bool" and f["default"] is False
def test_the_fixture_has_the_rule_on_and_the_fireball_lives_255_frames():
    text = (PROJECT / "config" / "projectiles.yaml").read_text()
    assert text.startswith("free_outside_view: true\n") and "lifetime: 255" in text
def test_the_symbol_is_built_only_when_the_rule_is_on(project, tmp_path):
    on = built(project, tmp_path / "on")
    assert "PROJ_VIEW_FREE = 1" in (on / "generated" / "config_generated.inc").read_text()
    set_rule(project, "false")
    off = built(project, tmp_path / "off")
    assert "PROJ_VIEW_FREE" not in (off / "generated" / "config_generated.inc").read_text()
    assert (on / "light_demo-game.nes").read_bytes() != (off / "light_demo-game.nes").read_bytes()
def test_false_is_the_same_rom_as_no_key(project, tmp_path):
    set_rule(project, "false")
    a = built(project, tmp_path / "a")
    set_rule(project, None)
    b = built(project, tmp_path / "b")
    assert (a / "light_demo-game.nes").read_bytes() == (b / "light_demo-game.nes").read_bytes()
def test_the_key_must_be_a_boolean(project, tmp_path):
    set_rule(project, "3")
    err = io.StringIO()
    assert build_project(project, tmp_path / "out", out=io.StringIO(), err=err, game=True) != 0
    assert "free_outside_view" in err.getvalue()

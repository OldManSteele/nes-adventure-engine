"""Task 29.2 part A: the Fireball Enemy_Archetype in the Build_Tool (R61, design 5.26): the Schema ranges (rise_height 8 to 128, wait 1 to 30, gravity 1 to 16) and the Config_Errors, the initial velocity the
Build_Tool computes (the Hopper's search, R25.36, in 1/256 pixel), the rows of enemy_table (Archetype index 9, Invulnerable_Flag forced) and enemy_param_table, the -D FIREBALL switch (only the --game ROM of a
project with a Fireball Enemy links the Fireball code; a copy of the fixture with a Patrol has no `fireball_update` symbol and a different ROM), two equal builds with a pin of the fixture ROM, the RAM, and the
generator of games/fireball_world. No emulator (test_harness/tests/test_fireball.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import shutil
import subprocess
import sys
import pytest
from nesbuild.build import build_project
from nesbuild.enemies import ARCH_FIREBALL, FRAMES_PER_SECOND, decode_enemy_param_table, decode_enemy_table, emit_enemy_param_table, emit_enemy_table
from nesbuild.physics import hopper_apex, hopper_velocity
from nesbuild.tools import REPO_ROOT
from test_enemies import _models
from test_hud_build import RAM_LIMIT, segment_sizes, sha, symbols
PROJECT = REPO_ROOT / "games" / "fireball_world"
MAKE = REPO_ROOT / "build_tool" / "scripts" / "make_fireball_world.py"
FIREBALL_WORLD_GAME_SHA256_PREFIX = "4dec3870"       # task 29.2 part A: the game ROM of games/fireball_world
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "fireball_world"
    shutil.copytree(PROJECT, proj)
    return proj
def set_enemy(proj, params="{rise_height: 48, wait: 2, gravity: 4}", archetype="Fireball"):
    text = "enemies:\n  - name: fireball\n    archetype: %s\n" % archetype
    if params:
        text += f"    params: {params}\n"
    text += "    health: 1\n    contact_damage: 2\n    sprite: spark\n"
    (proj / "config" / "enemies.yaml").write_text(text)
# ------------------------------------------------------------------------------------------------ the Schema (R61.1)
@pytest.mark.parametrize("params, ok", [
    ("{rise_height: 8}", True), ("{rise_height: 128}", True), ("{rise_height: 7}", False), ("{rise_height: 129}", False), ("{rise_height: 0}", False),
    ("{wait: 1}", True), ("{wait: 30}", True), ("{wait: 0}", False), ("{wait: 31}", False),
    ("{gravity: 1}", True), ("{gravity: 16}", True), ("{gravity: 0}", False), ("{gravity: 17}", False),
    ("{rise_height: 8.5}", False), ("{jump_height: 32}", False),
    ("{rise_height: 128, wait: 30, gravity: 1}", True), ("{rise_height: 8, wait: 1, gravity: 16}", True),
])
def test_the_parameters_are_checked_at_each_boundary(project, tmp_path, params, ok):
    set_enemy(project, params)
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/enemies.yaml" in err and "params" in err, err
def test_a_parameter_out_of_range_names_the_field_and_the_range(project, tmp_path):
    set_enemy(project, "{wait: 31}")
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "enemies[fireball].params.wait" in err and "31" in err and "1 to 30" in err, err
def test_the_defaults_are_64_pixels_3_seconds_and_gravity_4(project):
    set_enemy(project, "")
    models = _models(project)
    row = decode_enemy_param_table(emit_enemy_param_table(models), [ARCH_FIREBALL])[0]
    assert row.gravity == 4 and row.wait == 3 * FRAMES_PER_SECOND and row.velocity == hopper_velocity(64, 64)[0]
def test_a_fireball_may_not_be_grounded_nor_have_a_ranged_weapon(project, tmp_path):
    set_enemy(project)
    p = project / "config" / "enemies.yaml"
    p.write_text(p.read_text() + "    movement_class: grounded\n")
    code, err = run(project, tmp_path / "grounded")
    assert code != 0 and "flying" in err, err
    p.write_text(p.read_text().replace("    movement_class: grounded\n", "") + "    weapon: {kind: ranged, damage: 1, projectile: bullet}\n")
    code, err = run(project, tmp_path / "ranged")
    assert code != 0 and "Fireball" in err, err
# ------------------------------------------------------------------------------------------------ the velocity (R61.2)
@pytest.mark.parametrize("height, gravity", [(8, 1), (8, 16), (64, 4), (128, 1), (128, 16), (48, 4), (33, 7), (100, 13)])
def test_the_velocity_is_the_smallest_whose_apex_reaches_the_height_within_one_pixel(height, gravity):
    v, apex = hopper_velocity(height, gravity * 16)
    assert height * 256 <= apex < (height + 1) * 256
    assert hopper_apex(v - 1, gravity * 16) < height * 256                    # the smallest
    assert v < 0x8000                                                         # a signed Fixed_Point_8_8 velocity
def test_the_rows_of_the_tables_hold_the_velocity_the_gravity_and_the_wait(project):
    models = _models(PROJECT)
    table = decode_enemy_table(emit_enemy_table(models))
    assert len(table) == 1 and table[0].archetype == ARCH_FIREBALL and table[0].movement_class == 1 and table[0].invulnerable == 1 and table[0].contact_damage == 2
    row = decode_enemy_param_table(emit_enemy_param_table(models), [table[0].archetype])[0]
    assert (row.velocity, row.gravity, row.wait) == (hopper_velocity(48, 64)[0], 4, 2 * FRAMES_PER_SECOND)
    assert row.weapon == 0xFF and row.sprites == 1
def test_a_fireball_that_does_not_declare_invulnerable_is_still_invulnerable(project):
    models = _models(PROJECT)
    assert models["enemies.yaml"]["enemies"][0]["invulnerable"] is False         # the YAML default; the table row says 1
    assert decode_enemy_table(emit_enemy_table(models))[0].invulnerable == 1          # R61.4: no Weapon damages it
# ------------------------------------------------------------------------------------------------ the fixture, the pin and the -D FIREBALL switch
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("fireball_world_build")
    outs = []
    for name in ("a", "b"):
        out = io.StringIO()
        assert build_project(PROJECT, root / name, game=True, out=out, err=io.StringIO()) == 0
        outs.append(out.getvalue())
    return root / "a" / "fireball_world-game", root / "b" / "fireball_world-game", outs[0]
def test_the_rom_is_the_same_in_two_builds_and_pinned(built):
    a, b, _ = built
    assert sha(a / "fireball_world-game.nes") == sha(b / "fireball_world-game.nes")
    assert sha(a / "fireball_world-game.nes").startswith(FIREBALL_WORLD_GAME_SHA256_PREFIX)
def test_the_ram_fits_and_the_fireball_code_is_linked(built):
    s = segment_sizes(built[0] / "fireball_world-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
    assert "fireball_update" in symbols(built[0] / "fireball_world-game.lbl")
def test_a_project_without_a_fireball_builds_no_fireball_code_and_the_other_roms_keep_their_bytes(project, tmp_path, built):
    set_enemy(project, "", archetype="Patrol")
    code, err = run(project, tmp_path / "patrol")
    assert code == 0, err
    d = tmp_path / "patrol" / "fireball_world-game"
    assert "fireball_update" not in symbols(d / "fireball_world-game.lbl")
    assert (d / "fireball_world-game.nes").read_bytes() != (built[0] / "fireball_world-game.nes").read_bytes()
    code, err = run(REPO_ROOT / "games" / "game_env", tmp_path / "env")
    assert code == 0, err
    assert "fireball_update" not in symbols(tmp_path / "env" / "game_env-game" / "game_env-game.lbl")
def test_only_the_game_rom_links_the_fireball_code(tmp_path):
    from nesbuild.build import fireball_in_use
    class Ctx:                                                                      # the switch of build.py reads the models and the --game flag only
        def __init__(self, game, models):
            self.game, self.models = game, models
    models = {"enemies.yaml": {"enemies": [{"name": "f", "archetype": "Fireball"}]}}
    assert fireball_in_use(Ctx(True, models)) and not fireball_in_use(Ctx(False, models))
    assert not fireball_in_use(Ctx(True, {"enemies.yaml": {"enemies": [{"name": "f", "archetype": "Patrol"}]}}))
    assert not fireball_in_use(Ctx(True, {}))
# ------------------------------------------------------------------------------------------------ the generator
def test_make_fireball_world_writes_the_files_of_the_game_project(tmp_path):
    subprocess.run([sys.executable, str(MAKE), "--out", str(tmp_path / "g")], check=True, capture_output=True)
    names = sorted(p.relative_to(PROJECT) for p in PROJECT.rglob("*") if p.is_file())
    assert names == sorted(p.relative_to(tmp_path / "g") for p in (tmp_path / "g").rglob("*") if p.is_file())
    for n in names:
        assert (PROJECT / n).read_bytes() == (tmp_path / "g" / n).read_bytes(), n

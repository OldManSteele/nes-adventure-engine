"""Moving platforms in the Build_Tool (R65; design 5.28): the Schema of the Platform Enemy_Archetype (direction, distance 8 to 240, pause 0 to 255), the rows of enemy_table (Archetype index 10, the
Invulnerable_Flag forced, Hit_Reaction none) and enemy_param_table (the flags, the distance in 1/256 pixel, the pause), the Config_Errors (contact damage, speed 0, a path out of the Room or across a solid
Metatile), and the -D PLATFORM switch: only the --game ROM of a project with a Platform Enemy links platform_a.s, with freeze_a.s, in code bank 11 ($8000), and reserves that bank for code.
Every project test works on a copy of games/mage (its two lifts are placed in maps/lava_lifts.json). No emulator (test_harness/tests/test_mage_platforms.py runs the ROM). Long tests: none."""
from __future__ import annotations
import io
import json
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.enemies import ARCH_PLATFORM, decode_enemy_param_table, decode_enemy_table, emit_enemy_param_table, emit_enemy_table, enemy_names
from nesbuild.tools import REPO_ROOT
from test_enemies import _models
from build_helpers import RAM_LIMIT, segment_sizes, symbols
PROJECT = REPO_ROOT / "games" / "mage"
LIFT = "wooden_lift_across"
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, err.getvalue()
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "mage"
    shutil.copytree(PROJECT, proj)
    return proj
def set_lift(proj, params=None, extra=""):
    """Replace the params line of wooden_lift_across (and add `extra` lines to its record)."""
    p = proj / "config" / "enemies.yaml"
    text = p.read_text()
    block = re.search(r"  - name: wooden_lift_across.*?(?=\n  - |\Z)", text, re.S).group(0)
    new = block
    if params is not None:
        new = re.sub(r"\n    params: \{[^}]*\}", "" if params == "" else f"\n    params: {params}", new, count=1)
    new = new.rstrip("\n") + "\n" + extra
    p.write_text(text.replace(block, new.rstrip("\n")))
def place(proj, x, y, name=LIFT):
    path = proj / "maps" / "lava_lifts.json"
    d = json.loads(path.read_text())
    for o in d["layers"][1]["objects"]:
        if o["name"] == name:
            o["x"], o["y"] = x, y
    path.write_text(json.dumps(d))
def rows(proj):
    models = _models(proj)
    table = decode_enemy_table(emit_enemy_table(models))
    params = decode_enemy_param_table(emit_enemy_param_table(models), [t.archetype for t in table])
    names = enemy_names(models)
    return {n: (table[i], params[i]) for i, n in enumerate(names)}
# ------------------------------------------------------------------------------------------------ the Schema (R65.1)
@pytest.mark.parametrize("params, ok", [
    ("{distance: 8}", True), ("{distance: 240}", True), ("{distance: 7}", False), ("{distance: 241}", False),
    ("{pause: 0}", True), ("{pause: 255}", True), ("{pause: 256}", False), ("{pause: -1}", False),
    ("{direction: left}", True), ("{direction: right}", True), ("{direction: diagonal}", False),
    ("{distance: 64.5}", False), ("{rise_height: 32}", False),
])
def test_the_parameters_are_checked_at_each_boundary(project, tmp_path, params, ok):
    set_lift(project, params)
    if "left" in params:
        place(project, 240, 144)                                    # the path goes left from the placement: start at the far end
    code, err = run(project, tmp_path / "out")
    assert (code == 0) == ok, err
    if not ok:
        assert "config/enemies.yaml" in err and "params" in err, err
def test_the_defaults_are_right_64_pixels_and_30_frames(project):
    set_lift(project, "")
    table, row = rows(project)[LIFT]
    assert (row.platform_flags, row.distance, row.pause) == (0, 64 * 256, 30)
@pytest.mark.parametrize("direction, flags", [("right", 0), ("left", 2), ("down", 1), ("up", 3)])
def test_the_flags_hold_the_axis_and_the_first_direction(project, direction, flags):
    set_lift(project, f"{{direction: {direction}, distance: 16, pause: 5}}")
    _table, row = rows(project)[LIFT]
    assert (row.platform_flags, row.distance, row.pause) == (flags, 16 * 256, 5)
def test_the_rows_of_the_mage_lifts(project):
    r = rows(project)
    across, up = r["wooden_lift_across"], r["wooden_lift_up"]
    for t, _p in (across, up):
        assert t.archetype == ARCH_PLATFORM and t.movement_class == 1 and t.invulnerable == 1 and t.hit_reaction == 0 and t.contact_damage == 0
    assert (across[1].platform_flags, across[1].distance, across[1].pause, across[0].speed) == (0, 128 * 256, 45, 16 * 16)
    assert (up[1].platform_flags, up[1].distance, up[1].pause, up[0].speed) == (1, 80 * 256, 60, 12 * 16)
    assert across[1].weapon == 0xFF and across[1].sprites == 4
# ------------------------------------------------------------------------------------------------ the Config_Errors (R65.6, R65.7)
def test_a_platform_with_contact_damage_is_a_config_error(project, tmp_path):
    p = project / "config" / "enemies.yaml"
    text = p.read_text()
    i = text.index("  - name: wooden_lift_across")
    p.write_text(text[:i] + text[i:].replace("contact_damage: 0", "contact_damage: 2", 1))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "enemies[wooden_lift_across].contact_damage" in err and "R65.6" in err, err
def test_a_platform_that_does_not_move_is_a_config_error(project, tmp_path):
    p = project / "config" / "enemies.yaml"
    text = p.read_text()
    i = text.index("  - name: wooden_lift_across")
    p.write_text(text[:i] + text[i:].replace("speed: 16", "speed: 0", 1))
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "enemies[wooden_lift_across].speed" in err, err
def test_a_path_across_a_solid_metatile_names_the_map_the_placement_and_the_cell(project, tmp_path):
    set_lift(project, "{direction: right, distance: 160, pause: 45}")
    place(project, 112, 156)                                        # the box y 156 to 163 reaches row 10; the pit (columns 7 to 16) has no floor, the ground starts at column 17 (x 272)
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "maps/lava_lifts.json" in err and "placements[wooden_lift_across]" in err and "column 17, row 10" in err, err
def test_a_path_out_of_the_room_is_a_config_error(project, tmp_path):
    set_lift(project, "{direction: left, distance: 128, pause: 45}")       # from x 112 left by 128: x -16
    code, err = run(project, tmp_path / "out")
    assert code != 0 and "placements[wooden_lift_across]" in err and "inside the Room" in err, err
def test_a_platform_may_not_be_grounded_nor_have_a_ranged_weapon(project, tmp_path):
    set_lift(project, None, "    movement_class: grounded\n")
    code, err = run(project, tmp_path / "grounded")
    assert code != 0 and "flying" in err, err
# ------------------------------------------------------------------------------------------------ the build and the -D PLATFORM switch (R65.8)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("platform_build")
    out = io.StringIO()
    assert build_project(PROJECT, root / "a", game=True, out=out, err=io.StringIO()) == 0
    return root / "a" / "mage-game", out.getvalue()
def test_the_platform_code_is_in_code_bank_11_and_the_ram_fits(built):
    d, report = built
    assert "platform_update" in symbols(d / "mage-game.lbl") and "frz_phys" in symbols(d / "mage-game.lbl")
    cfg = (d / "link.cfg").read_text()
    assert re.search(r"PRG11: +file = %O, +start = \$8000", cfg) and re.search(r"BANK11: +load = PRG11", cfg)
    assert "GD11" not in cfg                                         # no table is packed into the code bank
    s = segment_sizes(d / "mage-game.map")
    assert s["DATA"] + s["BSS"] + s["TESTBSS"] <= RAM_LIMIT
def test_a_project_without_a_platform_builds_no_platform_code_and_no_bank_11(project, tmp_path):
    p = project / "config" / "enemies.yaml"
    text = p.read_text()
    p.write_text(text[:text.index("# Moving platforms (R65")])
    path = project / "maps" / "lava_lifts.json"
    d = json.loads(path.read_text())
    d["layers"][1]["objects"] = [o for o in d["layers"][1]["objects"] if o["class"] != "Enemy"]
    path.write_text(json.dumps(d))
    hud = project / "config" / "hud.yaml"                                           # since task 31.4 code bank 11 also holds hud_fill_a.s (-D HUD_FILL) for a partial_fill bar or a levitate_bar: take those out so that the Platform is the only reason left for bank 11
    lines = [l for l in hud.read_text().splitlines() if not l.strip().startswith("levitate_bar:")]
    text = "\n".join(lines) + "\n"
    text = text.replace("health_bar: {x: 5, y: 3, width: 10, height: 1, partial_fill: true,", "health_bar: {x: 5, y: 3, width: 10, height: 1, segment_size: 26,")
    text = text.replace("mana_bar: {x: 5, y: 4, width: 10, height: 1, partial_fill: true,", "mana_bar: {x: 5, y: 4, width: 10, height: 1, segment_size: 26,")
    assert "partial_fill: true" not in text
    hud.write_text(text)
    code, err = run(project, tmp_path / "none")
    assert code == 0, err
    out = tmp_path / "none" / "mage-game"
    assert "platform_update" not in symbols(out / "mage-game.lbl")
    assert "BANK11" not in (out / "link.cfg").read_text()
def test_only_the_game_rom_links_the_platform_code():
    from nesbuild.build import platform_in_use
    class Ctx:                                                                      # the switch of build.py reads the models and the --game flag only
        def __init__(self, game, models):
            self.game, self.models = game, models
    models = {"enemies.yaml": {"enemies": [{"name": "p", "archetype": "Platform"}]}}
    assert platform_in_use(Ctx(True, models)) and not platform_in_use(Ctx(False, models))
    assert not platform_in_use(Ctx(True, {"enemies.yaml": {"enemies": [{"name": "p", "archetype": "Patrol"}]}}))

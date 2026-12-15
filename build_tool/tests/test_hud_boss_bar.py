"""Task 11.1 part F: the Boss bar element of hud.yaml (R45.8) in the Build_Tool. `boss_bar_table` is the 4 byte `hud_boss_table` of the `--hud --boss-probe` ROM (x, y, width, tile); no `boss_health_bar` gives 4 zero
bytes (the Engine draws no bar). `hud_table` does not change, so a --hud ROM built without BOSS keeps its bytes. Nothing here builds a ROM."""
from nesbuild import hud as hud_module
from nesbuild.hud import boss_bar_table, hud_table
from nesbuild.build import BuildContext, stage_load
from nesbuild.tools import REPO_ROOT
def models(project):
    ctx = BuildContext(project=REPO_ROOT / "games" / project, out_dir=REPO_ROOT / "build" / "unused")
    stage_load(ctx)
    return ctx.models
def test_the_boss_bar_table_is_x_y_width_and_tile_of_the_element():
    assert boss_bar_table(models("hud_boss")) == bytes((21, 2, 10, 60))
def test_no_boss_health_bar_element_means_four_zero_bytes_and_no_bar():
    assert boss_bar_table(models("hud_demo")) == bytes(4)
    assert boss_bar_table({}) == bytes(4)
def test_the_hud_table_ignores_the_boss_bar_element():
    m = models("hud_boss")
    with_bar = hud_table(m)
    del m["hud.yaml"]["elements"]["boss_health_bar"]
    assert hud_table(m) == with_bar
def test_the_boss_bar_element_passes_the_hud_checks():
    m = models("hud_boss")
    errors = hud_module.ErrorList()
    hud_module.check_hud(m, errors)
    assert not errors.errors

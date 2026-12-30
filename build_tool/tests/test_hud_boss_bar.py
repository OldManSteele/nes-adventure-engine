"""Task 11.1 part F: the Boss bar element of hud.yaml (R45.8) in the Build_Tool. `boss_bar_table` is the 8 byte `hud_boss_table` of the `--hud --boss-probe` ROM (bar x, y, width, tile; BOSS label x, y, length, first Tile; task 13A.12); no `boss_health_bar` gives 4 zero
bytes for the bar and no `boss_label` 4 zero bytes for the label (the Engine draws nothing). `hud_table` does not change, so a --hud ROM built without BOSS keeps its bytes. Nothing here builds a ROM."""
from nesbuild import hud as hud_module
from nesbuild.hud import boss_bar_table, hud_table
from nesbuild.build import BuildContext, stage_load
from nesbuild.tools import REPO_ROOT
def models(project):
    ctx = BuildContext(project=REPO_ROOT / "games" / project, out_dir=REPO_ROOT / "build" / "unused")
    stage_load(ctx)
    return ctx.models
def test_the_boss_bar_table_is_the_bar_then_the_label():
    assert boss_bar_table(models("hud_boss")) == bytes((12, 3, 10, 60, 6, 3, 4, 112))
def test_no_boss_elements_mean_zero_bytes_and_nothing_drawn():
    assert boss_bar_table(models("template")) == bytes(8)          # a game without the Boss elements (hud_demo was retired in the trim of 2026-12)
    assert boss_bar_table({}) == bytes(8)
def test_the_bar_and_the_label_are_independent_halves():
    m = models("hud_boss")
    del m["hud.yaml"]["elements"]["boss_label"]
    assert boss_bar_table(m) == bytes((12, 3, 10, 60, 0, 0, 0, 0))
    m = models("hud_boss")
    del m["hud.yaml"]["elements"]["boss_health_bar"]
    assert boss_bar_table(m) == bytes((0, 0, 0, 0, 6, 3, 4, 112))
def test_the_hud_table_ignores_the_boss_bar_element():
    m = models("hud_boss")
    with_bar = hud_table(m)
    del m["hud.yaml"]["elements"]["boss_health_bar"]
    del m["hud.yaml"]["elements"]["boss_label"]
    assert hud_table(m) == with_bar
def test_the_boss_bar_element_passes_the_hud_checks():
    m = models("hud_boss")
    errors = hud_module.ErrorList()
    hud_module.check_hud(m, errors)
    assert not errors.errors

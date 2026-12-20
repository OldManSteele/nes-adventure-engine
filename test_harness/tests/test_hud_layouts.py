"""Task 13.1 parts G and G2, changed in 13A.12 part C1: layout 1 of the HUD is gone. The generator (build_tool/scripts/make_hud_demo.py) writes one layout since 13A.12 part A (no --layout option), so the child
pytest run with HUD_LAYOUT=1 that this file made has nothing to run. The per-part tests (test_hud_boot.py, test_hud_name_health.py, test_hud_meter.py, test_hud_flash_icons.py) read games/hud_demo through harness/hud_model.py.
What stays covered here, without an emulator: the model reads one layout, the Boss demos' HUD files are copies of the HUD demo's layout with the BOSS label and bar (row 3) and no key item, and every element of every
demo lies inside the HUD_Safe_Area (rows 2 and 3, columns 1 to 30)."""
from pathlib import Path
import pytest
import yaml
from harness import hud_model
REPO = Path(__file__).resolve().parents[2]
BOSS_DEMOS = ("hud_boss", "hud_item", "message_demo", "hook_demo", "boss_sprites")
def hud_of(name):
    return yaml.safe_load((REPO / "games" / name / "config" / "hud.yaml").read_text())
def test_layout_1_of_the_hud_is_gone():
    assert hud_model.layout_project(2) == hud_model.HUD_DEMO
    with pytest.raises(ValueError):
        hud_model.layout_project(1)
    assert not hasattr(hud_model, "LAYOUT")
@pytest.mark.parametrize("name", ["hud_demo", *BOSS_DEMOS])
def test_every_element_and_icon_of_a_demo_is_inside_the_safe_area(name):
    hud = hud_of(name)
    cells = [*hud["elements"].values(), *hud.get("icons", [])]
    for e in cells:
        assert 1 <= e["x"] and e["x"] + e.get("width", 1) - 1 <= 30 and 2 <= e["y"] and e["y"] + e.get("height", 1) - 1 <= 3, (name, e)
@pytest.mark.parametrize("name", BOSS_DEMOS)
def test_the_boss_demos_share_the_layout_of_the_hud_demo_and_add_the_boss_label_and_bar_in_row_3(name):
    demo, boss = hud_of("hud_demo")["elements"], hud_of(name)["elements"]
    for key, element in demo.items():
        assert boss[key] == element, (name, key)
    assert boss["boss_label"]["y"] == 3 and boss["boss_label"]["tile"] == 112 and boss["boss_label"]["width"] == 4
    assert boss["boss_health_bar"]["y"] == 3 and boss["boss_health_bar"]["x"] == 12 and boss["boss_health_bar"]["width"] == 10
    assert "icons" not in hud_of(name)

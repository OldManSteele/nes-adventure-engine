"""Task 11.4 part D (carried bullet of 13.1): the HUD icon of an Ability appears when an Ability Item is collected through the real pickup, and a direct write to ability_mask is not seen.
The ROM is `nesbuild build games/hud_item --hud --boss-probe`: games/hud_boss plus the Item `dynamite_item` (row 0, grants Dynamite, Ability 3, whose icon is in hud.yaml). It is a separate project so that the
hud_boss pin (test_boss_build.py) does not move. One emulator run (test_harness/lua/hud_item.lua): item_collect(0) is called from the main loop (the entry of wait_frame) with the Item in pool entry 0, the
function that item_frame calls on the first overlapping frame: it sets the Collected_Flag, then item_apply runs ability_grant, which sets HUD_D_ICONS (weapon.s, -D HUD). The icon Tile in the nametable is read.
The rule that the test documents: the HUD redraws the icons when ability_grant (or hud_new_game) marks them dirty, not by polling the mask, so code that writes ability_mask directly shows no icon.
Long tests: none (one run of about 10 seconds)."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "hud_item"
emulator = pytest.mark.emulator
HUD = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())
ICON = next(i for i in HUD["icons"] if i["ability"] == "Dynamite")
CF = 9
DYNAMITE = 3
HUD_D_ICONS = 0x10          # hud_a.s
def read(run, key):
    tile, mask, flag, dirty = (int(v) for v in run.info[key].split(","))
    return dict(tile=tile, mask=mask, flag=flag, dirty=dirty)
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("hud_item")
    assert build_project(PROJECT, root / "build", hud=True, boss=True) == 0
    out = root / "build" / "hud_item-hud"
    addr = 0x2000 + ICON["y"] * 32 + ICON["x"]
    body = f"ICON_ADDR, NORMAL, HIGHLIGHT, CF = {addr}, {ICON['tile']}, {ICON['highlight_tile']}, {CF}\n" + (HARNESS_DIR / "lua" / "hud_item.lua").read_text()
    result = run_rom(out / "hud_item-hud.nes", load_symbols(out / "hud_item-hud.lbl"), body, timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
@emulator
def test_no_icon_before_the_pickup(run):
    boot = read(run, "boot")
    assert boot["mask"] == 0 and boot["tile"] not in (ICON["tile"], ICON["highlight_tile"])
@emulator
def test_a_direct_write_to_the_ability_mask_draws_no_icon(run):
    direct = read(run, "direct")
    assert direct["mask"] == 1 << DYNAMITE and direct["tile"] == read(run, "boot")["tile"] and direct["flag"] == 0 and not direct["dirty"] & HUD_D_ICONS
@emulator
def test_the_pickup_sets_the_flag_and_the_ability_at_once_and_the_icon_appears(run):
    assert read(run, "cleared")["mask"] == 0 and read(run, "cleared")["flag"] == 0
    got = read(run, "collected")
    assert got["mask"] == 1 << DYNAMITE and got["flag"] == 1           # R43.8: the flag and the Ability in the frame of the pickup
    assert got["dirty"] & HUD_D_ICONS                                   # ability_grant marked the icons for the redraw
    drawn = read(run, "drawn")
    assert drawn["tile"] in (ICON["tile"], ICON["highlight_tile"]) and drawn["tile"] == ICON["tile"]     # normal graphic: Dynamite is not the equipped Special_Item

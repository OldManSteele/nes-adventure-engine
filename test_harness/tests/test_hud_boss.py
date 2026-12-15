"""Task 11.1 part F: the Boss bar (R45.8; design 5.10) of the --hud --boss-probe ROM (`nesbuild build games/hud_boss --hud --boss-probe`; engine/src/hud_a.s hud_boss_mark, hud_hook_boss, hud_boss_ring).
One emulator run (test_harness/lua/hud_boss.lua): the ROM starts in the annex, the Boss Room (the Room load spawns the Boss), Boss Health pokes (boss_health and boss_bar_value, which combat.s writes together
on a hit: the combat ROM has no HUD), the defeat (boss_state 0) and the Doorway to the yard (no Boss). The expected Tiles come from config/hud.yaml and bosses.yaml by a model that tests every Tile against `i * max < value * width`.
Needs cc65 and Mesen like the other harness tests."""
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "hud_boss"
emulator = pytest.mark.emulator
HUD = yaml.safe_load((PROJECT / "config" / "hud.yaml").read_text())
BAR = HUD["elements"]["boss_health_bar"]
MAX = yaml.safe_load((PROJECT / "config" / "bosses.yaml").read_text())["bosses"][0]["health"]
YARD, ANNEX = 1, 0          # Room indices (the order of `rooms` in areas.yaml): annex 0 (the Boss Room, the ROM starts in Room 0), yard 1, cellar 2
STRIPE = 0x7E
HUD_UNITS_CAP = 40
RING_CAP = 125
def model(value):
    """The bar of a Boss with Health `value`: Tile i is full when i * MAX < value * width."""
    return [BAR["tile"] if i * MAX < value * BAR["width"] else BAR["tile"] + 1 for i in range(BAR["width"])]
def blank():
    return [0] * BAR["width"] if BAR["y"] == 2 else [STRIPE + ((BAR["x"] + i) & 1) for i in range(BAR["width"])]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("hud_boss")
    assert build_project(PROJECT, root / "build", hud=True, boss=True) == 0
    out = root / "build" / "hud_boss-hud"
    body = f"BAR_X, BAR_Y, BAR_W, YARD, ANNEX = {BAR['x']}, {BAR['y']}, {BAR['width']}, {YARD}, {ANNEX}\n" + (HARNESS_DIR / "lua" / "hud_boss.lua").read_text()
    result = run_rom(out / "hud_boss-hud.nes", load_symbols(out / "hud_boss-hud.lbl"), body, timeout_s=250, allow_lag=True)     # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def snap(run, key):
    head, tiles, outside = run.info[key].split("|")
    state, health, value, drawn, sealed = (int(v) for v in head.split(","))
    return dict(state=state, health=health, value=value, drawn=drawn, sealed=sealed, tiles=[int(t) for t in tiles.split(",")], outside=int(outside))
@emulator
def test_no_bar_when_there_is_no_boss(run):
    assert run.info["boot_room"] == str(ANNEX)
    s = snap(run, "yard_again")
    assert s["state"] == 0 and s["tiles"] == blank() and s["outside"] == 0
@emulator
def test_the_bar_is_drawn_full_after_the_boss_starts(run):
    s = snap(run, "start")
    assert s["state"] != 0 and s["sealed"] == 1 and s["health"] == MAX and s["value"] == MAX and s["drawn"] == MAX
    assert s["tiles"] == model(MAX) == [BAR["tile"]] * BAR["width"] and s["outside"] == 0
@emulator
@pytest.mark.parametrize("key,value", [("h13", 13), ("h1", 1), ("h0", 0), ("h20", 20)])
def test_the_bar_length_follows_the_boss_health(run, key, value):
    s = snap(run, key)
    assert s["health"] == value and s["drawn"] == value
    assert s["tiles"] == model(value)
    assert s["tiles"].count(BAR["tile"]) == -(-value * BAR["width"] // MAX)          # ceil(value * width / max) full Tiles: Health 1 is one, Health 0 is none
    assert s["outside"] == 0
@emulator
def test_the_bar_is_cleared_on_defeat(run):
    s = snap(run, "defeated")
    assert s["state"] == 0 and s["drawn"] == 0 and s["tiles"] == blank() and s["outside"] == 0
@emulator
def test_the_boss_bar_stays_inside_the_ring_and_the_unit_budget(run):
    assert int(run.info["units"]) <= HUD_UNITS_CAP and int(run.info["ring"]) <= RING_CAP

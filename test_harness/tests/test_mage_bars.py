"""The three bars of the Mage game (task 31.5): `nesbuild build games/mage --game`; lua/mage_bars.lua. Built from games/mage itself, not a copy.
The Health, Mana and Levitate bars (10 cells each, 80 pixels) start full; a hover from a jump drains the Levitate bar to 0 in 120 frames and the Player falls; the ground refills it in 120 frames;
a Health value that is not a multiple of 2 points shows a partial Tile (4 pixels a point; Tile tile + k has k pixels lit).
Long tests: none (about 40 seconds: one build, one run)."""
from __future__ import annotations
import re
from PIL import Image
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "mage"
pytestmark = pytest.mark.emulator
FRAMES, W = 120, 10
def bar(hud, name):
    m = re.search(rf"^  {name}: \{{x: (\d+), y: (\d+), width: (\d+).*tile: (\d+)\}}", hud, re.M)
    assert m, name
    return [int(v) for v in m.groups()]
@pytest.fixture(scope="module")
def info(tmp_path_factory):
    root = tmp_path_factory.mktemp("mage_bars")
    assert build_project(PROJECT, root / "build", game=True) == 0
    built = root / "build" / "mage-game"
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    (hx, hy, hw, ht), (mx, my, mw, mt), (lx, ly, lw, lt) = (bar(hud, n) for n in ("health_bar", "mana_bar", "levitate_bar"))
    assert hw == mw == lw == W
    prelude = f"H_X, H_Y, H_TILE, M_X, M_Y, M_TILE, L_X, L_Y, L_TILE, W, FRAMES = {hx}, {hy}, {ht}, {mx}, {my}, {mt}, {lx}, {ly}, {lt}, {W}, {FRAMES}\n"
    script = prelude + (HARNESS_DIR / "lua" / "mage_bars.lua").read_text()
    result = run_rom(built / "mage-game.nes", load_symbols(built / "mage-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info), {"h": ht, "m": mt, "l": lt}
def lit(charge):
    return -(-charge * 80 // FRAMES)
def px(text):
    return int(text.split(";")[0].split(",")[-1])
def test_the_three_bars_start_full(info):
    i, _ = info
    assert (int(i["start_h"]), int(i["start_m"]), int(i["start_l"])) == (80, 80, 80) and int(i["start_charge"]) == FRAMES, i
def test_the_hover_drains_the_bar_to_0_in_120_frames_and_the_player_falls(info):
    i, _ = info
    assert FRAMES - 2 <= int(i["hov_frames"]) <= FRAMES + 1, i                                  # the charge, one step a frame
    c60, p60 = (int(v) for v in i["hov_c60"].split(","))
    assert 58 <= c60 <= 62 and p60 in {lit(c60), lit(c60 + 1), lit(c60 + 2)}, i               # halfway: ceil(charge * 80 / 120) pixels (the HUD shows the charge of a frame or two ago)
    assert int(i["hov_end_c"]) == 0 and int(i["hov_end_p"]) == 0, i                              # the bar Tiles are all Tile 0
    assert int(i["y_fall"]) > int(i["y0"]) + 4, i                                                # the vertical speed is no longer held at 0: the Player drops
def test_landing_refills_the_bar_in_120_frames(info):
    i, tiles = info
    assert int(i["landed"]) < 300 and int(i["landed_charge"]) < 10, i
    assert FRAMES - 3 <= int(i["ref_frames"]) <= FRAMES + 3, i
    c30, p30 = (int(v) for v in i["ref_30"].split(","))
    assert 0 < p30 < 80 and p30 in {lit(c30 - 2), lit(c30 - 1), lit(c30)}, i                                     # partway: a partial bar
    assert int(i["ref_p"]) == 80 and i["ref_tiles"] == ",".join([str(tiles["l"] + 8)] * W), i
def test_a_health_value_between_two_hearts_shows_a_partial_tile(info):
    i, tiles = info
    assert px(i["hp_13"]) == 52 and i["hp_13"].split(";")[1].split(",") == [str(tiles["h"] + 8)] * 6 + [str(tiles["h"] + 4)] + [str(tiles["h"])] * 3, i      # 13 of 20: 52 pixels
    assert px(i["hp_19"]) == 76 and i["hp_19"].split(";")[1].split(",")[-1] == str(tiles["h"] + 4), i         # 19 of 20: one point short of full
    assert px(i["hp_1"]) == 4, i
    assert int(i["hp_20"]) == 80, i                                                              # 20 of 20: every Tile full
def test_the_mana_bar_shows_a_partial_value(info):
    i, tiles = info
    p = px(i["mp_100"])
    assert 30 <= p <= 36 and 0 < p % 8 < 8, i["mp_100"]                                                    # 100 to 106 of 255 (regen 1 a frame): about 32 to 34 pixels
GLYPHS = {"H": ["x.x", "x.x", "xxx", "x.x", "x.x"], "P": ["xxx", "x.x", "xxx", "x..", "x.."], "M": ["x.x", "xxx", "xxx", "x.x", "x.x"],
          "L": ["x..", "x..", "x..", "x..", "xxx"], "E": ["xxx", "x..", "xxx", "x..", "xxx"], "V": ["x.x", "x.x", "x.x", "x.x", ".x."]}
def label_pixels(text):
    """The expected 8 x 8 Tile of up to two letters: ink (2) letters 3 x 5 at x 0 to 2 and 4 to 6, rows 0 to 4, on parchment (1)."""
    t = [[1] * 8 for _ in range(8)]
    for n, ch in enumerate(text):
        for y, line in enumerate(GLYPHS[ch]):
            for x, c in enumerate(line):
                if c == "x":
                    t[y][n * 4 + x] = 2
    return [v for row in t for v in row]
def test_the_bars_are_labelled_hp_mp_lev_with_parchment_label_tiles_and_column_15_is_plain_parchment(info):
    i, _ = info
    hud = (PROJECT / "config" / "hud.yaml").read_text()
    assert [bar(hud, n)[:2] for n in ("health_bar", "mana_bar", "levitate_bar")] == [[5, 3], [5, 4], [5, 5]]
    im = Image.open(PROJECT / "graphics" / "hud.png")
    def tile(t):
        return [im.getpixel(((t % 16) * 8 + x, (t // 16) * 8 + y)) for y in range(8) for x in range(8)]
    plain = [1] * 64
    font = set(range(33, 59))                                                                    # the font Tiles A to Z: no plaque uses one
    for row, (c3, c4) in ((3, ("HP", "")), (4, ("MP", "")), (5, ("LE", "V"))):
        got = [int(v) for v in i[f"label_{row}"].split(",")]                                    # columns 2 to 4
        assert not font & set(got), (row, got)
        assert tile(got[0]) == plain, (row, got)                                                 # column 2: plain parchment
        assert tile(got[1]) == label_pixels(c3), (row, got)                                      # column 3: the letters ink (2) on parchment (1)
        assert tile(got[2]) == (label_pixels(c4) if c4 else plain), (row, got)
    im = Image.open(PROJECT / "graphics" / "hud.png")
    def pixels(t):
        return {im.getpixel(((t % 16) * 8 + x, (t // 16) * 8 + y)) for y in range(8) for x in range(8)}
    tiles = {int(i[f"col15_{r}"]) for r in (3, 4, 5)}
    assert len(tiles) == 1 and pixels(tiles.pop()) == {1}, i                                     # one Tile, all parchment (index 1): no divider, no rule

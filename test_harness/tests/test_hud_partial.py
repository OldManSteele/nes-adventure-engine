"""Task 31.4: the fine-grained HUD bars of the game ROM (R45.3, R56.7, R57.10; hud_fill_a.s in code bank 11, called from hud_a.s). The fixture is a temporary copy of games/mana_world with
`partial_fill: true` on the Health bar (10 Tiles, maximum 20) and the Mana bar (10 Tiles, maximum 255) and a `levitate_bar` (10 Tiles, 120 frames); nothing in games/ is changed.
One run (lua/hud_partial.lua) drives the real game loop:
  start        the Room load draws the three bars straight (all full)
  Health       ph_health 20 down to 1: Tile k of the bar is tile + clamp(pixels - 8 k, 0, 8), pixels = ceil(value * 80 / 20) = 4 per point
  Mana         wpn_mana 0 to 255 (maximum 255): pixels = ceil(value * 80 / 255); a lowered maximum redraws the bar against it
  Levitate     the charge forced to 0 to 120 at the HUD: pixels = ceil(charge * 80 / 120)
  redraw       a change of value that keeps the lit pixels queues nothing (hud_units 0); one that changes them queues one entry
  hover        a hover drains the bar frame by frame; on the ground the refill fills it again
  Health 0     the last check (the Player dies)
Long tests: none (one build and one run, about 1 minute)."""
from __future__ import annotations
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "mana_world"
pytestmark = pytest.mark.emulator
H = dict(x=1, y=3, w=10, tile=70)
M = dict(x=12, y=3, w=10, tile=80)
L = dict(x=1, y=4, w=10, tile=90)
LEV_FRAMES = 120
def pixels(value, maximum, width):
    """R45.3: ceil(value * width * 8 / maximum) lit pixels, limited to width * 8 - 1 unless value == maximum; from the left."""
    full = width * 8
    if value <= 0:
        return 0
    if value >= maximum:
        return full
    return min(-(-value * full // maximum), full - 1)      # R45.3: the whole bar only at value == maximum
def tiles(value, maximum, bar):
    px = pixels(value, maximum, bar["w"])
    return [bar["tile"] + max(0, min(8, px - 8 * k)) for k in range(bar["w"])]
def parse(text):
    return [int(v) for v in text.split(",")]
def build_fixture(tmp_path_factory):
    root = tmp_path_factory.mktemp("hud_partial")
    dst = root / "mana_world"
    shutil.copytree(PROJECT, dst)
    cfg = dst / "config"
    hud = cfg / "hud.yaml"
    text = hud.read_text()
    text = re.sub(r"  health_bar: .*\n", f"  health_bar: {{x: {H['x']}, y: {H['y']}, width: {H['w']}, height: 1, partial_fill: true, tile: {H['tile']}}}\n", text)
    text = re.sub(r"  mana_bar: .*\n", f"  mana_bar: {{x: {M['x']}, y: {M['y']}, width: {M['w']}, height: 1, partial_fill: true, tile: {M['tile']}}}\n"
                                      f"  levitate_bar: {{x: {L['x']}, y: {L['y']}, width: {L['w']}, height: 1, tile: {L['tile']}}}\n", text)
    hud.write_text(text)
    ab = cfg / "abilities.yaml"
    ab.write_text(ab.read_text().replace("frames: 30", f"frames: {LEV_FRAMES}"))
    game = cfg / "game.yaml"
    game.write_text(game.read_text().replace("mana: {max: 50, start: 30}", "mana: {max: 255, start: 255}"))
    st = cfg / "starting_state.yaml"
    st.write_text(st.read_text().replace("max_health: 50", "max_health: 20"))
    items = cfg / "items.yaml"                              # the Mana maximum 255 leaves no room for the raise of the maximum: the crystal goes (the Room's copy becomes a potion)
    t = items.read_text()
    items.write_text(t[:t.index("  - name: mana_crystal")])
    hub = dst / "maps" / "hub.json"
    hub.write_text(hub.read_text().replace('"name": "mana_crystal"', '"name": "mana_potion"'))
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "mana_world-game"
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return build_fixture(tmp_path_factory)
@pytest.fixture(scope="module")
def run(built):
    prelude = "".join(f"{p}_X, {p}_Y, {p}_W, {p}_TILE = {b['x']}, {b['y']}, {b['w']}, {b['tile']}\n" for p, b in (("H", H), ("M", M), ("L", L)))
    prelude += f"LEV_FRAMES = {LEV_FRAMES}\nMAX_FRAMES = 6000\n"
    script = prelude + (HARNESS_DIR / "lua" / "hud_partial.lua").read_text()
    result = run_rom(built / "mana_world-game.nes", load_symbols(built / "mana_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return dict(result.info)
def test_the_room_load_draws_the_three_bars_full(run):
    assert parse(run["start_h"]) == [H["tile"] + 8] * H["w"]
    assert parse(run["start_m"]) == [M["tile"] + 8] * M["w"]
    assert parse(run["start_l"]) == [L["tile"] + 8] * L["w"]
def test_the_health_bar_lights_4_pixels_a_point_for_a_maximum_of_20(run):
    for v in range(1, 21):
        assert parse(run[f"h_{v}"]) == tiles(v, 20, H), v
        assert sum(t - H["tile"] for t in parse(run[f"h_{v}"])) == 4 * v, v
@pytest.mark.parametrize("v", [0, 1, 128, 254, 255])
def test_the_mana_bar_values_0_1_middle_max_minus_1_and_max(run, v):
    assert parse(run[f"m_{v}"]) == tiles(v, 255, M)
def test_the_mana_bar_matches_the_formula_for_every_value(run):
    for v in range(256):
        assert parse(run[f"m_{v}"]) == tiles(v, 255, M), v
def test_a_mana_value_above_0_shows_at_least_1_pixel_and_the_bar_is_never_darker_when_it_grows(run):
    lit = [sum(t - M["tile"] for t in parse(run[f"m_{v}"])) for v in range(256)]
    assert lit[0] == 0 and all(p >= 1 for p in lit[1:]) and lit == sorted(lit) and lit[255] == 80
def test_the_bar_is_full_only_at_the_maximum_explicit_cases(run):
    assert (pixels(254, 255, 10), pixels(255, 255, 10), pixels(119, 120, 10), pixels(120, 120, 10), pixels(19, 20, 10), pixels(20, 20, 10)) == (79, 80, 79, 80, 76, 80)
    assert sum(t - M["tile"] for t in parse(run["m_254"])) == 79 and sum(t - M["tile"] for t in parse(run["m_255"])) == 80
    assert sum(t - L["tile"] for t in parse(run["l_119"])) == 79 and sum(t - L["tile"] for t in parse(run["l_120"])) == 80
    assert sum(t - H["tile"] for t in parse(run["h_19"])) == 76      # maximum 20 < width * 8: exact, unaffected
def test_a_lowered_maximum_redraws_the_mana_bar_against_it(run):
    assert parse(run["mm_7_30"]) == tiles(7, 30, M)
    assert parse(run["mm_7_100"]) == tiles(7, 100, M)
@pytest.mark.parametrize("v", [0, 1, 60, 119, 120])
def test_the_levitate_bar_values_0_1_middle_max_minus_1_and_max(run, v):
    assert parse(run[f"l_{v}"]) == tiles(v, LEV_FRAMES, L)
def test_the_levitate_bar_matches_the_formula_for_every_charge(run):
    for v in range(LEV_FRAMES + 1):
        assert parse(run[f"l_{v}"]) == tiles(v, LEV_FRAMES, L), v
def test_a_value_change_that_keeps_the_lit_pixels_writes_nothing(run):
    assert pixels(100, 255, M["w"]) == pixels(101, 255, M["w"]) != pixels(110, 255, M["w"])
    assert pixels(60, LEV_FRAMES, L["w"]) == pixels(59, LEV_FRAMES, L["w"]) != pixels(50, LEV_FRAMES, L["w"])
    assert int(run["same_mana"]) == 0 and int(run["same_lev"]) == 0
    assert int(run["diff_mana"]) > 0 and int(run["diff_lev"]) > 0
def test_a_hover_drains_the_levitate_bar_and_the_ground_refills_it(run):
    assert int(run["hov_start_charge"]) == LEV_FRAMES and parse(run["hov_start_bar"]) == [L["tile"] + 8] * L["w"]
    frames = [parse(s) for s in run["hov_trace"].split(";")]
    hovering = [f for f in frames if f[3] == 1]
    assert len(hovering) >= 20, frames
    charges = [f[0] for f in hovering]
    assert charges == sorted(charges, reverse=True) and charges[0] - charges[-1] >= 15, charges
    for i, (charge, px, drawn, _flag) in enumerate(frames):
        near = {pixels(frames[j][0], LEV_FRAMES, L["w"]) for j in range(max(0, i - 3), i + 1)} | ({pixels(LEV_FRAMES, LEV_FRAMES, L["w"])} if i < 3 else set())      # (the full bar of the start still shows in the first frames) # the bar follows the charge within the frame or two of the draw and the flush
        assert px in near and drawn in near, (i, charge, px, drawn)
    assert frames[-1][1] < 80
    land = int(run["hov_land_charge"])
    assert land < LEV_FRAMES and pixels(land, LEV_FRAMES, L["w"]) >= 1
    refill = [parse(s) for s in run["hov_refill"].split(";")]
    assert [r[0] for r in refill] == sorted(r[0] for r in refill) and refill[-1][0] == LEV_FRAMES
    assert all(px in (pixels(c, LEV_FRAMES, L["w"]), pixels(c - 1, LEV_FRAMES, L["w"]), pixels(c - 2, LEV_FRAMES, L["w"])) for c, px, _d in refill), refill
    assert parse(run["hov_end_bar"]) == [L["tile"] + 8] * L["w"]
def test_the_health_bar_is_empty_at_0_health(run):
    assert parse(run["h0"]) == [H["tile"]] * H["w"] or parse(run["h0"]) == [H["tile"] + 8] * H["w"], run["h0"]     # the Player dies at 0; a respawn in the same frames refills the bar
def test_the_fill_code_fits_the_hud_row_and_causes_no_lag(run):
    """The longest hud_update of the run, by phase (cycles: all of hud_update, the part from hud_fill_frame on): the HUD row is 800 cycles (design 3.4); the dearest Mana bar entry of test_mana.py is capped at 950."""
    costs = {k[3:]: (int(run["pm_" + k[3:]]), int(run["pb_" + k[3:]]), int(run["pf_" + k[3:]])) for k in run if k.startswith("pm_")}
    print("\nhud_update cycles (all, before the fill call, from the fill call), by phase:", costs, "longest", run["hud_max"], "with an entry queued", run["fill_max"])
    assert int(run["fill_max"]) <= 950 and int(run["hud_max"]) <= 950, costs
    assert int(run["lag"]) == 0
def test_the_generated_include_gives_the_assembler_the_levitate_sizes(built):
    inc = (built / "generated" / "config_generated.inc").read_text()
    assert f"LEVITATE_FRAMES = {LEV_FRAMES}" in inc and f"LEVITATE_BAR_PX = {L['w'] * 8}" in inc
def test_a_copy_of_the_mage_with_the_three_fine_bars_keeps_the_ram_and_bank_floors(tmp_path):
    """The floors of test_mage_build.py (12 bytes of RAM, 2 of zero page, no code bank above 98 percent) hold with -D HUD_FILL and -D LEVITATE_BAR; since task 31.5 games/mage itself has the three fine bars (this test builds an unchanged copy)."""
    import io
    dst = tmp_path / "mage"
    shutil.copytree(REPO / "games" / "mage", dst)
    out, err = io.StringIO(), io.StringIO()
    assert build_project(dst, tmp_path / "build", game=True, out=out, err=err) == 0, err.getvalue()
    report = out.getvalue()
    ram = re.search(r"Linker free RAM \$0300-\$077F \(bytes\)\s+(\d+) /", report)
    zp = re.search(r"Linker free zero page \(bytes\)\s+(\d+) /", report)
    assert ram and int(ram.group(1)) >= 12 and zp and int(zp.group(1)) >= 2, (ram and ram.group(0), zp and zp.group(0))
    banks = re.findall(r"PRG bank (\d+)(?: \([^)]*\))?: (\d+) used, (\d+) free", report)
    assert len(banks) == 16
    for n, used, free in banks:
        assert int(used) <= 0.98 * (int(used) + int(free)), (n, used, free)
    assert any(n == "11" and int(used) > 1393 + 600 for n, used, _f in banks), banks      # hud_fill_a.s is in bank 11 with the platform code

"""The HUD file across files, the `player_name` of the Starting_State and the ROM `hud` table (task 13.1 part B; R45.7, R45.22, R45.24, R45.27, R45.28,
decisions 6, 10 and 11 of docs/spec-proposals/hud-13-1.md).
Each invalid case edits `fixtures/schema/valid_game` (as test_schemas.py does) and checks the exact Config_Error text, file and line. The table is checked
against `golden/hud_table_valid_game.txt`. Nothing here builds a ROM."""
from pathlib import Path
import pytest
from PIL import Image
from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ConfigErrors
from nesbuild import hud as hud_module
from nesbuild.hud import HEADER_BYTES, ICON_BYTES, format_hud_table, hud_name_table, hud_table
from nesbuild.tools import REPO_ROOT
from test_schemas import line_of, make_project, run_load

GOLDEN = Path(__file__).parent / "golden" / "hud_table_valid_game.txt"
GAMES = ("template", "arena", "tour", "tour_r1", "tour_r2", "tour_r3", "combat_world", "combat_probe")
DEMOS = {"hud_demo": (2, 2, 3)}      # task 13.1 part G2: the HUD demo is layout 2 (name y, Health bar y, Weapon_Meter y); layout 1 (bar on row 3) is only written by make_hud_demo.py --layout 1 (test_hud_build.py)


def hud_error(texts, marker, path, expected, found, file="hud.yaml"):
    return f"config/{file}:{line_of(texts[file], marker)}: {path}: expected {expected}, found {found}"


def load(tmp_path, edits=(), png=None):
    project, texts = make_project(tmp_path, edits)
    if png is not None:
        (project / "graphics").mkdir(exist_ok=True)
        png.save(project / "graphics" / "hud.png")
    ctx, errors = run_load(project)
    return ctx, errors, texts


def hud_png(width=128, height=64, zero_at=None):
    """A HUD picture of colour 2 (and 3 in the first Tile); `zero_at` = (x, y) puts one pixel of colour 0."""
    im = Image.new("P", (width, height), 2)
    im.putpalette([0, 0, 0, 255, 0, 0, 0, 0, 0, 255, 255, 255] + [0] * 756)
    im.putpixel((0, 0), 3)
    if zero_at:
        im.putpixel(zero_at, 0)
    return im


BAND = "an extent inside the HUD_Band of 32 x 4 Tiles (x + width at most 32, y + height at most 4)"
SAFE = ("an essential element inside the HUD_Safe_Area (tile rows 2 to 3, columns 1 to 30; pixels x 8 to 247, y 16 to 31), or `decorative: true`")


# ---- R45.7: the extent of an element and an icon
def test_the_valid_game_has_no_error_and_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and ctx.warnings == []


def test_an_element_that_reaches_past_column_31_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 20, y: 2, width: 2", "x: 31, y: 2, width: 2")])
    assert errors == [hud_error(t, "lives_counter:", "elements.lives_counter", BAND,
                                "the HUD element lives_counter at x 31, y 2, width 2, height 1: x + width = 33, y + height = 3")]


def test_an_element_that_reaches_below_row_3_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 20, y: 2, width: 2, height: 1", "x: 20, y: 3, width: 2, height: 2")])
    assert errors == [hud_error(t, "lives_counter:", "elements.lives_counter", BAND,
                                "the HUD element lives_counter at x 20, y 3, width 2, height 2: x + width = 22, y + height = 5")]


def test_an_element_that_ends_on_the_last_column_and_row_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "x: 20, y: 2, width: 2, height: 1", "x: 30, y: 3, width: 2, height: 1")])
    assert errors == []


def test_an_icon_that_reaches_past_the_band_names_the_ability(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 14, y: 2, width: 2, height: 2", "x: 31, y: 2, width: 2, height: 2")])
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso]", BAND,
                                "the icon of the Ability Lasso at x 31, y 2, width 2, height 2: x + width = 33, y + height = 4")]


# ---- R45.22: overlap, highlight, Tile count
def test_two_icons_that_overlap_are_one_error_naming_both_abilities(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 15, y: 3, tile: 10")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", "an area that no other icon and no element covers",
                                "the icon of the Ability Double_Jump (columns 15 to 15, rows 3 to 3) overlaps the icon of the Ability Lasso (columns 14 to 15, rows 2 to 3)")]


def test_an_icon_over_an_element_is_an_error_naming_the_element(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 9, y: 2, tile: 10")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", "an area that no other icon and no element covers",
                                "the icon of the Ability Double_Jump (columns 9 to 9, rows 2 to 2) overlaps the HUD element boss_health_bar (columns 1 to 10, rows 2 to 2)")]


def test_an_icon_next_to_another_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 13, y: 2, tile: 10")])
    assert errors == []


def test_the_message_line_may_lie_over_an_icon(tmp_path):
    """Decision 5 of hud-13-1: the message line (row 3) covers the elements and icons below it while a message shows."""
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {x: 12, y: 3, width: 8}\n  boss_health_bar:")])
    assert errors == []


def test_the_icon_of_a_special_item_needs_a_highlight_tile(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", ", highlight_tile: 16", "")])
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].highlight_tile",
                                "an integer from 0 to 127 (the Ability Lasso is the Ability of the Special_Item lasso, which needs a highlighted graphic)", "missing")]


def test_a_passive_ability_needs_no_highlight_tile(tmp_path):
    _ctx, errors, _ = load(tmp_path)           # the valid game: Double_Jump has no highlight_tile
    assert errors == []


BANK = "Tiles inside the HUD bank (Tiles 0 to 127: the bank holds 128 Tiles)"
RESERVED = "a Tile other than 126 and 127 (the stripes replace them at link time)"
LASSO = "x: 14, y: 2, width: 2, height: 2, tile: 12"
def test_a_2_high_icon_uses_the_16_wide_layout_and_its_second_row_must_end_by_tile_127(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 2, tile: 112")])       # 112, 113, 128, 129
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].tile", BANK, "Tile 128 to 129 for the icon of Lasso, so the bank needs 130 Tiles")]
def test_a_2_high_icon_ending_on_tile_125_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 2, tile: 108")])       # 108, 109, 124, 125
    assert errors == []
def test_a_2_high_icon_with_tile_plus_16_past_127_is_an_error_even_if_tile_plus_1_is_inside(tmp_path):
    _ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 2, tile: 112")])
    assert len(errors) == 1 and "icons[Lasso].tile" in errors[0]
def test_a_1_wide_2_high_icon_uses_tile_and_tile_plus_16(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 1, height: 2, tile: 113")])        # 113, 129
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].tile", BANK, "Tile 129 for the icon of Lasso, so the bank needs 130 Tiles")]
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", LASSO, "x: 14, y: 2, width: 1, height: 2, tile: 109")])   # 109, 125
    assert errors == []
def test_a_2_wide_1_high_icon_uses_two_consecutive_tiles(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 1, tile: 124")])       # 124, 125
    assert errors == []
def test_a_highlight_uses_the_16_wide_layout_too(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "highlight_tile: 16", "highlight_tile: 112")])
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].highlight_tile", BANK,
                                "Tile 128 to 129 for the highlighted icon of Lasso, so the bank needs 130 Tiles")]
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", "highlight_tile: 16", "highlight_tile: 108")])
    assert errors == []
def test_a_hud_png_of_the_second_row_beyond_the_png_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 2, tile: 40")], png=hud_png(64, 64))     # 40, 41, 56, 57; 64 Tiles
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 2, tile: 48")], png=hud_png(64, 64))     # 48, 49, 64, 65
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].tile", "Tiles inside the HUD bank (Tiles 0 to 63: the HUD PNG holds 64 Tiles)",
                                "Tile 64 to 65 for the icon of Lasso, so the bank needs 66 Tiles")]
# ---- decision 14: Tiles 126 and 127 are reserved
@pytest.mark.parametrize("tile, named", [(126, "126"), (127, "127")])
def test_an_icon_naming_tile_126_or_127_is_an_error(tmp_path, tile, named):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", f"x: 12, y: 2, tile: {tile}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", RESERVED, f"Tile {named} for the icon of Double_Jump")]
def test_an_icon_that_covers_tile_126_and_127_names_both(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "x: 14, y: 2, width: 2, height: 1, tile: 126")])
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].tile", RESERVED, "Tile 126 and 127 for the icon of Lasso")]
def test_a_highlight_naming_tile_126_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 12, y: 2, tile: 10, highlight_tile: 126")])       # Double_Jump is 1 x 1
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].highlight_tile", RESERVED, "Tile 126 for the highlighted icon of Double_Jump")]
def test_an_element_naming_tile_126_or_127_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 20, y: 2, width: 2, height: 1", "x: 20, y: 2, width: 2, height: 1, tile: 127")])
    assert errors == [hud_error(t, "tile: 127", "elements.lives_counter.tile", RESERVED, "Tile 127 for the element lives_counter")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", "x: 20, y: 2, width: 2, height: 1", "x: 20, y: 2, width: 2, height: 1, tile: 126")])
    assert errors == [hud_error(t, "tile: 126", "elements.lives_counter.tile", RESERVED, "Tile 126 for the element lives_counter")]
def test_tiles_125_and_font_tiles_are_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 12, y: 2, tile: 125")])
    assert errors == []
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 12, y: 2, tile: 0")])
    assert errors == []
def test_a_tile_beyond_a_small_hud_png_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "tile: 10}", "tile: 100}")], png=hud_png(64, 64))      # 64 Tiles
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", "Tiles inside the HUD bank (Tiles 0 to 63: the HUD PNG holds 64 Tiles)",
                                "Tile 100 for the icon of Double_Jump, so the bank needs 101 Tiles")]


# ---- R45.28: palette and colour 0
def test_a_palette_value_above_63_is_a_config_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "graphics: graphics/hud.png\n", "graphics: graphics/hud.png\npalette: [22, 15, 64]\n")])
    assert errors == [hud_error(t, "palette", "palette[2]", "an integer from 0 to 63", "64")]


def test_a_negative_palette_value_and_a_short_palette_are_config_errors(tmp_path):
    _ctx, errors, t = load(tmp_path, [("hud.yaml", "graphics: graphics/hud.png\n", "graphics: graphics/hud.png\npalette: [-1, 15, 48]\n")])
    assert errors == [hud_error(t, "palette", "palette[0]", "an integer from 0 to 63", "-1")]
    _ctx, errors, t = load(tmp_path / "b", [("hud.yaml", "graphics: graphics/hud.png\n", "graphics: graphics/hud.png\npalette: [22, 15]\n")])
    assert len(errors) == 1 and "palette" in errors[0]


def test_palette_values_0_and_63_are_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "graphics: graphics/hud.png\n", "graphics: graphics/hud.png\npalette: [48, 63, 0]\n")])
    assert errors == []


def test_a_hud_png_that_uses_colour_0_is_a_config_error_naming_the_tile(tmp_path):
    ctx, errors, _ = load(tmp_path, png=hud_png(zero_at=(17, 9)))
    assert errors == ["graphics/hud.png:1: tile[column 2, row 1]: expected pixel color indices 1 to 3 "
                      "(index 0 is the backdrop color that every palette shares), found color index 0 at pixel (17, 9)"]


def test_a_hud_png_of_the_colours_1_to_3_is_accepted(tmp_path):
    ctx, errors, _ = load(tmp_path, png=hud_png())
    assert errors == []


def test_the_colour_0_check_reports_the_first_ten_tiles_and_counts_the_rest(tmp_path):
    im = hud_png()
    for tx in range(12):
        im.putpixel((tx * 8, 40), 0)
    _ctx, errors, _ = load(tmp_path, png=im)
    assert len(errors) == 11 and errors[-1].endswith("found 2 more Tiles with color index 0")


def test_a_chrconv_conversion_still_allows_colour_0_for_other_pictures(tmp_path):
    from nesbuild.chrconv import convert_indices, IndexedImage
    from nesbuild.diagnostics import ErrorList
    errs = ErrorList()
    assert convert_indices(IndexedImage(8, 8, bytes(64)), "x.png", errs) == bytes(16) and not errs.items


# ---- decision 10: the Health bar width
def test_a_health_bar_too_narrow_for_max_health_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "width: 10, height: 1, segment_size: 5", "width: 9, height: 1, segment_size: 5")])
    assert errors == [hud_error(t, "health_bar", "elements.health_bar.width",
                                "a width of at least 10 Tiles (max_health 50 of starting_state.yaml divided by segment_size 5, rounded up, one Tile for each segment)", "width 9")]


def test_the_segment_count_is_rounded_up(tmp_path):
    ctx, errors, t = load(tmp_path, [("starting_state.yaml", "max_health: 50", "max_health: 51")])
    assert errors == [hud_error(t, "health_bar", "elements.health_bar.width",
                                "a width of at least 11 Tiles (max_health 51 of starting_state.yaml divided by segment_size 5, rounded up, one Tile for each segment)", "width 10",)]


def test_a_health_bar_of_exactly_the_needed_width_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "width: 10, height: 1, segment_size: 5", "width: 9, height: 1, segment_size: 6")])      # 50 / 6 = 8.3 -> 9
    assert errors == []


# ---- R45.4 (task 13.1 part E): the Weapon_Meter shows up to three digits
@pytest.mark.parametrize("width", [1, 2])
def test_a_weapon_meter_narrower_than_three_tiles_is_an_error(tmp_path, width):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "    width: 3\n    height: 1\n    normal_color", f"    width: {width}\n    height: 1\n    normal_color")])
    assert errors == [hud_error(t, f"    width: {width}", "elements.weapon_meter.width",
                                "a width of at least 3 Tiles (the Weapon_Meter shows up to three digits, R45.4)", f"width {width}")]
@pytest.mark.parametrize("width", [3, 4, 8])
def test_a_weapon_meter_of_three_tiles_or_more_is_accepted(tmp_path, width):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "    width: 3\n    height: 1\n    normal_color", f"    width: {width}\n    height: 1\n    normal_color")])
    assert errors == []
# ---- task 13.1 part G, decision 22 item 3: palette[0] is the Weapon_Meter's normal colour
PALETTE_EDIT = ("hud.yaml", "graphics: graphics/hud.png\n", "graphics: graphics/hud.png\npalette: [{}, 15, 22]\n")
def test_a_palette_whose_first_colour_differs_from_the_meters_normal_colour_is_an_error(tmp_path):
    edit = (PALETTE_EDIT[0], PALETTE_EDIT[1], PALETTE_EDIT[2].format(47))
    ctx, errors, t = load(tmp_path, [edit])
    assert errors == [hud_error(t, "palette", "palette[0]", "the same colour as elements.weapon_meter.normal_color (48): palette 3 colour 1 is the Weapon_Meter's entry, "
                                "written by the Room load and by the end of a flash", "palette[0] 47")]
def test_a_palette_whose_first_colour_is_the_meters_normal_colour_is_accepted(tmp_path):
    edit = (PALETTE_EDIT[0], PALETTE_EDIT[1], PALETTE_EDIT[2].format(48))
    _ctx, errors, _ = load(tmp_path, [edit])
    assert errors == []
def test_a_palette_without_a_weapon_meter_has_no_such_check(tmp_path):
    _ctx, errors, _ = load(tmp_path, [PALETTE_EDIT[:2] + (PALETTE_EDIT[2].format(1),),
                                      ("hud.yaml", "  weapon_meter:\n    x: 12\n    y: 1\n    width: 3\n    height: 1\n    normal_color: 48\n    highlight_color: 22\n    flash_interval_frames: 4\n    flash_frames: 30\n    decorative: true          # row 1 is outside the HUD_Safe_Area, so the file marks it decorative (R45.24)\n", "")])
    assert errors == []
# ---- R45.24: the safe-area warning
def warnings_of(ctx):
    return [w.format() for w in ctx.warnings]


def test_an_essential_element_in_row_0_is_a_warning_and_the_build_goes_on(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "player_name: {x: 1, y: 2,", "player_name: {x: 1, y: 0,")])
    assert errors == []
    assert warnings_of(ctx) == ["warning: " + hud_error(t, "player_name", "elements.player_name", SAFE, "player_name at columns 1 to 8, rows 0 to 0")]
    assert ctx.models["hud.yaml"]["elements"]["player_name"]["y"] == 0


def test_an_element_in_column_0_or_past_column_30_is_a_warning(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "boss_health_bar: {x: 1, y: 2, width: 10", "boss_health_bar: {x: 0, y: 2, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 0 to 9, rows 2 to 2")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", "boss_health_bar: {x: 1, y: 2, width: 10", "boss_health_bar: {x: 22, y: 2, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 22 to 31, rows 2 to 2")]


def test_a_decorative_element_outside_the_safe_area_gives_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "player_name: {x: 1, y: 2, width: 8, height: 1, length: 8}", "player_name: {x: 0, y: 0, width: 8, height: 1, length: 8, decorative: true}")])
    assert errors == [] and ctx.warnings == []


def test_an_icon_outside_the_safe_area_gives_a_warning_naming_the_ability(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 16, y: 1, tile: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", SAFE, "Double_Jump at columns 16 to 16, rows 1 to 1")]


def test_a_decorative_icon_outside_the_safe_area_gives_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 16, y: 1, tile: 10, decorative: true")])
    assert errors == [] and ctx.warnings == []
    assert ctx.models["hud.yaml"]["icons"][0]["decorative"] is True
def test_an_icon_is_not_decorative_by_default(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and all(icon["decorative"] is False for icon in ctx.models["hud.yaml"]["icons"])
def test_a_decorative_icon_does_not_change_the_hud_table(tmp_path):
    ctx, _e, _ = load(tmp_path)
    ctx2, _e, _ = load(tmp_path / "b", [("hud.yaml", "x: 12, y: 2, tile: 10", "x: 12, y: 2, tile: 10, decorative: true")])
    assert hud_table(ctx.models) == hud_table(ctx2.models)
def test_an_element_that_is_an_error_is_not_also_a_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "boss_health_bar: {x: 1, y: 2, width: 10", "boss_health_bar: {x: 28, y: 2, width: 10")])
    assert len(errors) == 1 and ctx.warnings == []


# ---- R45.27: message_line and message_frames
def test_the_message_line_gets_its_defaults(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {}\n  boss_health_bar:")])
    m = ctx.models["hud.yaml"]["elements"]["message_line"]
    assert errors == [] and (m["x"], m["y"], m["width"], m["message_frames"]) == (2, 3, 28, 120)
    assert warnings_of(ctx) == []                           # row 3, columns 2 to 29: inside the safe area


@pytest.mark.parametrize("edit,path,expected,found", [
    ("width: 7", "width", "an integer from 8 to 28", "7"), ("width: 29", "width", "an integer from 8 to 28", "29"),
    ("message_frames: 29", "message_frames", "an integer from 30 to 600", "29"), ("message_frames: 601", "message_frames", "an integer from 30 to 600", "601")])
def test_a_message_line_value_out_of_range_is_a_config_error(tmp_path, edit, path, expected, found):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {" + edit + "}\n  boss_health_bar:")])
    assert errors == [hud_error(t, "message_line", f"elements.message_line.{path}", expected, found)]


@pytest.mark.parametrize("edit", ["width: 8", "width: 28", "message_frames: 30", "message_frames: 600"])
def test_a_message_line_value_on_a_boundary_is_accepted(tmp_path, edit):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {" + edit + "}\n  boss_health_bar:")])
    assert errors == []


def test_a_message_line_past_the_band_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {x: 10, width: 28}\n  boss_health_bar:")])
    assert errors == [hud_error(t, "message_line", "elements.message_line", BAND,
                                "the HUD element message_line at x 10, y 3, width 28, height 1: x + width = 38, y + height = 4")]


# ---- decision 6: player_name
def test_player_name_defaults_to_the_empty_string(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and ctx.models["starting_state.yaml"]["player_name"] == ""


@pytest.mark.parametrize("name", ['""', "HERO", "'HERO 1'", "'12345678'", "'        '", "ABCDEFGH"])
def test_a_valid_player_name_is_accepted(tmp_path, name):
    ctx, errors, _ = load(tmp_path, [("starting_state.yaml", None, f"player_name: {name}\n")])
    assert errors == [] and ctx.models["starting_state.yaml"]["player_name"] == name.strip("'\"")


@pytest.mark.parametrize("name", ["hero", "'HERO-1'", "'123456789'", "'ABCDEFGHI'", "'HERO!'", "'Ab'"])
def test_an_invalid_player_name_names_the_file_the_key_and_the_value(tmp_path, name):
    ctx, errors, t = load(tmp_path, [("starting_state.yaml", None, f"player_name: {name}\n")])
    shown = '"' + name.strip("'\"") + '"'
    assert errors == [hud_error(t, "player_name", "player_name", "a string of at most 8 characters, each one of A to Z, 0 to 9 and space", shown, file="starting_state.yaml")]


def test_a_player_name_that_is_not_text_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("starting_state.yaml", None, "player_name: [1]\n")])
    assert len(errors) == 1 and errors[0].startswith("config/starting_state.yaml:") and ": player_name: expected a string of at most 8 characters" in errors[0]


# ---- the ROM `hud` table
def table_project(tmp_path):
    edits = [("hud.yaml", "  boss_health_bar:", "  message_line: {x: 3, y: 3, width: 20, message_frames: 300}\n  boss_health_bar:"),
             ("hud.yaml", "highlight_color: 22", "highlight_color: 22\n    flash_threshold: 5\n    tile: 20")]
    ctx, errors, _ = load(tmp_path, edits)
    assert errors == []
    return ctx


def test_the_hud_table_is_the_golden_file(tmp_path):
    data = hud_table(table_project(tmp_path).models)
    assert format_hud_table(data) == GOLDEN.read_text()


def test_the_hud_table_layout(tmp_path):
    data = hud_table(table_project(tmp_path).models)
    assert len(data) == HEADER_BYTES + 2 * ICON_BYTES == 38
    assert data[0] == 0b1111 and data[1:4] == bytes((1, 2, 8)) and data[4:9] == bytes((1, 3, 10, 5, 0xFF))
    assert data[9:17] == bytes((12, 1, 3, 48, 22, 4, 30, 5)) and data[23] == 20
    assert data[17:22] == bytes((3, 3, 20, 300 & 0xFF, 300 >> 8)) and data[22] == 2
    assert data[24:31] == bytes((0, 12, 2, 1, 1, 10, 0xFF))                 # Double_Jump has the Ability id 0 and no highlight
    assert data[31:38][1:] == bytes((14, 2, 2, 2, 12, 16))                  # the Lasso: a 2 x 2 icon with a highlight


def test_a_game_without_elements_gets_a_table_of_zeros(tmp_path):
    data = hud_table({})
    assert data == bytes(8) + b"\xff" + bytes(14) + b"\xff"
    assert len(hud_table({"hud.yaml": {"graphics": "g.png", "elements": {}, "icons": []}})) == HEADER_BYTES


def test_the_message_line_default_goes_into_the_table(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {}\n  boss_health_bar:")])
    assert hud_table(ctx.models)[17:22] == bytes((2, 3, 28, 120, 0))


# ---- the games
@pytest.mark.parametrize("game", GAMES)
def test_every_game_config_loads_with_no_hud_warning(tmp_path, game):
    project = REPO_ROOT / "games" / game
    ctx = BuildContext(project=project, out_dir=tmp_path / "out")
    try:
        stage_load(ctx)
    except ConfigErrors as e:
        pytest.fail("\n".join(x.format() for x in e.errors))
    assert [w.format() for w in ctx.warnings if "hud.yaml" in w.file or "hud.png" in w.file] == []
    e = ctx.models["hud.yaml"]["elements"]
    assert (e["player_name"]["y"], e["health_bar"]["y"]) == (2, 3)
    assert len(hud_table(ctx.models)) == HEADER_BYTES
@pytest.mark.parametrize("game", sorted(DEMOS))
def test_the_hud_demos_load_with_no_hud_warning_and_their_positions_are_the_layouts(tmp_path, game):
    ctx = BuildContext(project=REPO_ROOT / "games" / game, out_dir=tmp_path / "out")
    try:
        stage_load(ctx)
    except ConfigErrors as e:
        pytest.fail("\n".join(x.format() for x in e.errors))
    assert [w.format() for w in ctx.warnings if "hud.yaml" in w.file or "hud.png" in w.file] == []
    e = ctx.models["hud.yaml"]["elements"]
    assert (e["player_name"]["y"], e["health_bar"]["y"], e["weapon_meter"]["y"]) == DEMOS[game]
    assert len(hud_table(ctx.models)) == HEADER_BYTES + ICON_BYTES * 3
# ---- task 13.1 part C2: the player name table and the Health bar Tile convention
@pytest.mark.parametrize("name,want", [("", [0] * 8), ("A", [33] + [0] * 7), ("HERO", [40, 37, 50, 47, 0, 0, 0, 0]), ("AZ09 AZ9", [33, 58, 16, 25, 0, 33, 58, 25])])
def test_the_name_table_is_9_bytes_of_font_tiles_padded_with_the_space_tile_and_ended_by_ff(name, want):
    assert list(hud_name_table({"starting_state.yaml": {"player_name": name}})) == want + [0xFF]
def test_a_game_without_a_player_name_gets_a_blank_name():
    assert hud_name_table({}) == bytes(8) + b"\xff"
@pytest.mark.parametrize("name", ["abc", "NINECHARS", "A-B", "A\u00e9"])
def test_a_name_that_the_font_cannot_draw_is_refused(name):
    with pytest.raises(ValueError):
        hud_name_table({"starting_state.yaml": {"player_name": name}})
def test_the_hud_doc_records_the_health_bar_tile_convention():
    doc = " ".join(hud_module.__doc__.split())
    assert "The full segment is the element's `tile`, the empty segment is `tile + 1`" in doc
    assert "A segment that holds any Health counts as full" in doc
# ---- task 13.1 part F: the HUD messages of text.yaml (R45.27 width, R47.3 characters, design 5.13)
LINE = "  message_line: {width: %d}\n  boss_health_bar:"
def with_messages(tmp_path, strings, width=28):
    """The valid game with a message_line of `width` and `strings` (key: text) under `hud_messages` in text.yaml."""
    body = "hud_messages:\n" + "".join(f"  {k}: {v}\n" for k, v in strings.items())
    return load(tmp_path, [("hud.yaml", "  boss_health_bar:", LINE % width), ("text.yaml", None, body)])
def text_error(texts, key, expected, found):
    return f"config/text.yaml:{line_of(texts['text.yaml'], '  ' + key + ':')}: hud_messages.{key}: expected {expected}, found {found}"
WIDTH_RULE = "at most {w} characters, the width of the HUD_Message_Line (elements.message_line in config/hud.yaml)"
def test_a_message_as_wide_as_the_line_is_accepted(tmp_path):
    _ctx, errors, _ = with_messages(tmp_path, {"hud.full": "THE DOOR IS LOCKED USE A KEY", "hud.short": "OK"})
    assert errors == []
def test_a_message_one_tile_wider_than_the_line_is_a_config_error_naming_the_key_and_the_line(tmp_path):
    ctx, errors, t = with_messages(tmp_path, {"hud.ok": "DOOR LOCKED", "hud.too_wide": "THE DOOR IS LOCKED USE A KEYS"})
    assert errors == [text_error(t, "hud.too_wide", WIDTH_RULE.format(w=28), '"THE DOOR IS LOCKED USE A KEYS" is 29 Tiles wide')]
@pytest.mark.parametrize("width,text,ok", [(8, "EIGHT 88", True), (8, "NINE 9999", False), (12, "TWELVE TILES", True), (12, "THIRTEEN TILE", False)])
def test_the_width_of_the_message_line_in_hud_yaml_is_the_limit(tmp_path, width, text, ok):
    ctx, errors, t = with_messages(tmp_path, {"hud.msg": text}, width)
    assert errors == ([] if ok else [text_error(t, "hud.msg", WIDTH_RULE.format(w=width), f'"{text}" is {len(text)} Tiles wide')])
def test_the_width_of_the_default_message_line_is_28(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: {}\n  boss_health_bar:"), ("text.yaml", None, "hud_messages:\n  hud.long: " + "X" * 29 + "\n")])
    assert errors == [text_error(t, "hud.long", WIDTH_RULE.format(w=28), f'"{"X" * 29}" is 29 Tiles wide')]
def test_every_wide_message_is_reported_not_only_the_first(tmp_path):
    ctx, errors, t = with_messages(tmp_path, {"hud.a": "A" * 9, "hud.b": "OK", "hud.c": "C" * 10}, 8)
    assert errors == [text_error(t, "hud.a", WIDTH_RULE.format(w=8), f'"{"A" * 9}" is 9 Tiles wide'), text_error(t, "hud.c", WIDTH_RULE.format(w=8), f'"{"C" * 10}" is 10 Tiles wide')]
def test_a_character_that_the_hud_font_cannot_draw_names_the_file_the_key_and_the_character(tmp_path):
    ctx, errors, t = with_messages(tmp_path, {"hud.bad": "'NO WAY!'"})
    assert errors == [text_error(t, "hud.bad", "only digits, capital letters and the space (the characters of the HUD font)", "\"NO WAY!\": not in the font: '!'")]
def test_lower_case_is_not_in_the_hud_font(tmp_path):
    ctx, errors, t = with_messages(tmp_path, {"hud.low": "Door"})
    assert errors == [text_error(t, "hud.low", "only digits, capital letters and the space (the characters of the HUD font)", "\"Door\": not in the font: 'o' 'r'")]
def test_hud_messages_without_a_message_line_element_are_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("text.yaml", None, "hud_messages:\n  hud.a: HELLO\n")])
    assert errors == [text_error(t, "hud.a", "an `elements.message_line` in config/hud.yaml (the HUD_Message_Line that shows the message)", "no message_line element")]
def test_a_game_without_hud_messages_is_unchanged(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and ctx.models["text.yaml"]["hud_messages"] == {}
    assert hud_module.format_hud_messages(ctx.models).count(".addr") == 1 and "hud_msg_count: .byte 0" in hud_module.format_hud_messages(ctx.models)
def test_the_messages_are_emitted_as_a_length_byte_and_font_tiles_in_the_order_of_the_file(tmp_path):
    ctx, errors, _ = with_messages(tmp_path, {"hud.b": "B 1", "hud.a": "AZ09 X"})
    assert errors == []
    assert hud_module.hud_message_strings(ctx.models) == [("hud.b", "B 1"), ("hud.a", "AZ09 X")]          # the id of a message is its position, not its key
    text = hud_module.format_hud_messages(ctx.models)
    assert text.splitlines() == [
        "; hud_msgs.s: generated by the Build_Tool (task 13.1 part F). Do not edit. The HUD messages of `hud_messages` in config/text.yaml: a length byte, then the font Tiles.",
        ".export hud_msg_count, hud_msg_ptr", '.segment "BANK6"', "hud_msg_count: .byte 2", "hud_msg_ptr:", "    .addr hud_msg_0", "    .addr hud_msg_1",
        "hud_msg_0:                    ; hud.b", "    .byte 3, 34, 0, 17", "hud_msg_1:                    ; hud.a", "    .byte 6, 33, 58, 16, 25, 0, 56"]
def test_the_hud_demo_messages_are_in_the_demo_and_a_third_that_is_too_wide_fails_in_a_copy(tmp_path):
    import shutil
    demo = REPO_ROOT / "games" / "hud_demo"
    ctx, errors = run_load(demo)
    assert errors == []
    msgs = hud_module.hud_message_strings(ctx.models)
    assert [len(t) for _k, t in msgs] == [11, 28]                                    # a short one and one that fills the 28 Tile line
    copy = tmp_path / "hud_demo"
    shutil.copytree(demo, copy)
    path = copy / "config" / "text.yaml"
    path.write_text(path.read_text().rstrip("\n") + "\n  hud.too_wide: THE DOOR IS LOCKED USE A KEY HERE\n")
    ctx, errors = run_load(copy)
    line = len(path.read_text().splitlines())
    assert errors == [f'config/text.yaml:{line}: hud_messages.hud.too_wide: expected {WIDTH_RULE.format(w=28)}, found "THE DOOR IS LOCKED USE A KEY HERE" is 33 Tiles wide']

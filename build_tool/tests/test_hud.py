"""The HUD file across files and the ROM `hud` table (task 13.1 part B; R45.7, R45.22, R45.24, R45.27, R45.28,
decisions 6, 10 and 11 of docs/spec-proposals/hud-13-1.md).
Each invalid case edits `fixtures/schema/valid_game` (as test_schemas.py does) and checks the exact Config_Error text, file and line. The table is checked
against `golden/hud_table_valid_game.txt`. Nothing here builds a ROM."""
from pathlib import Path
import pytest
from PIL import Image
from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ConfigErrors
from nesbuild import hud as hud_module
from nesbuild.hud import HEADER_BYTES, ICON_BYTES, format_hud_table, hud_table
from nesbuild.tools import REPO_ROOT
from test_schemas import line_of, make_project, run_load

GOLDEN = Path(__file__).parent / "golden" / "hud_table_valid_game.txt"
GAMES = ("template", "arena", "tour", "tour_r1", "tour_r2", "tour_r3", "combat_world", "combat_probe")
DEMOS = {"hud_demo": (2, 3)}      # task 13.1 part G2: the HUD demo is layout 2 (Health bar y, Weapon_Meter y); layout 1 (bar on row 3) is only written by make_hud_demo.py --layout 1 (test_hud_build.py)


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
    ctx, errors, t = load(tmp_path, [("hud.yaml", "health_bar: {x: 1, y: 3,", "health_bar: {x: 1, y: 0,")])
    assert errors == []
    assert warnings_of(ctx) == ["warning: " + hud_error(t, "health_bar", "elements.health_bar", SAFE, "health_bar at columns 1 to 10, rows 0 to 0")]
    assert ctx.models["hud.yaml"]["elements"]["health_bar"]["y"] == 0


def test_an_element_in_column_0_or_past_column_30_is_a_warning(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "boss_health_bar: {x: 1, y: 2, width: 10", "boss_health_bar: {x: 0, y: 2, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 0 to 9, rows 2 to 2")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", "boss_health_bar: {x: 1, y: 2, width: 10", "boss_health_bar: {x: 22, y: 2, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 22 to 31, rows 2 to 2")]


def test_a_decorative_element_outside_the_safe_area_gives_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "health_bar: {x: 1, y: 3, width: 10, height: 1, segment_size: 5}", "health_bar: {x: 0, y: 0, width: 10, height: 1, segment_size: 5, decorative: true}")])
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


# ---- task 13A.11: the HUD_Message_Line is removed; a hud.yaml with it is a Config_Error naming the file and the key
ELEMENTS = "health_bar, weapon_meter, boss_health_bar, lives_counter, temporary_weapon_icon"
@pytest.mark.parametrize("value", ["{}", "{x: 2, y: 3, width: 28, message_frames: 120}", "{width: 8}"])
def test_a_message_line_element_in_hud_yaml_is_a_config_error_naming_the_file_and_the_key(tmp_path, value):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "  boss_health_bar:", "  message_line: " + value + "\n  boss_health_bar:")])
    assert errors == [hud_error(t, "message_line", "elements.message_line", f"a field that this record declares ({ELEMENTS})", 'the key "message_line"')]
def test_a_text_yaml_with_hud_messages_is_a_config_error_naming_the_file_and_the_key(tmp_path):
    ctx, errors, t = load(tmp_path, [("text.yaml", None, "hud_messages:\n  hud.a: HELLO\n")])
    assert len(errors) == 1 and errors[0].startswith(f"config/text.yaml:{line_of(t['text.yaml'], 'hud_messages:')}: hud_messages: expected ") and errors[0].endswith('found the key "hud_messages"')
# ---- the ROM `hud` table
def table_project(tmp_path):
    edits = [("hud.yaml", "highlight_color: 22", "highlight_color: 22\n    flash_threshold: 5\n    tile: 20")]
    ctx, errors, _ = load(tmp_path, edits)
    assert errors == []
    return ctx


def test_the_hud_table_is_the_golden_file(tmp_path):
    data = hud_table(table_project(tmp_path).models)
    assert format_hud_table(data) == GOLDEN.read_text()


def test_the_hud_table_layout(tmp_path):
    data = hud_table(table_project(tmp_path).models)
    assert len(data) == HEADER_BYTES + 2 * ICON_BYTES == 38
    assert data[0] == 0b0110 and data[1:4] == bytes(3)              # bit 0, bit 3 and bytes 1 to 3 reserved (0): the player name and the message line were removed
    assert data[4:9] == bytes((1, 3, 10, 5, 0xFF))
    assert data[9:17] == bytes((12, 1, 3, 48, 22, 4, 30, 5)) and data[23] == 20
    assert data[17:22] == bytes(5) and data[22] == 2                  # bytes 17 to 21 reserved (0): the message line was removed
    assert data[24:31] == bytes((0, 12, 2, 1, 1, 10, 0xFF))                 # Double_Jump has the Ability id 0 and no highlight
    assert data[31:38][1:] == bytes((14, 2, 2, 2, 12, 16))                  # the Lasso: a 2 x 2 icon with a highlight


def test_a_game_without_elements_gets_a_table_of_zeros(tmp_path):
    data = hud_table({})
    assert data == bytes(8) + b"\xff" + bytes(14) + b"\xff"
    assert len(hud_table({"hud.yaml": {"graphics": "g.png", "elements": {}, "icons": []}})) == HEADER_BYTES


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
    assert "player_name" not in e and e["health_bar"]["y"] == 3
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
    assert "player_name" not in e and (e["health_bar"]["y"], e["weapon_meter"]["y"]) == DEMOS[game]
    assert len(hud_table(ctx.models)) == HEADER_BYTES + ICON_BYTES * 3
# ---- task 13.1 part C2: the Health bar Tile convention
def test_the_hud_doc_records_the_health_bar_tile_convention():
    doc = " ".join(hud_module.__doc__.split())
    assert "The full segment is the element's `tile`, the empty segment is `tile + 1`" in doc
    assert "A segment that holds any Health counts as full" in doc

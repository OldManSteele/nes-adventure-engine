"""The HUD file across files and the ROM `hud` tables (task 13.1 part B, redesigned in task 13A.12 part A; R45.7, R45.22, R45.24, R45.27, R45.28,
decisions 6, 10 and 11 of docs/spec-proposals/hud-13-1.md, decisions 1 to 6 of docs/maintainer-notes/task-13a/13A.12-plan.md).
Each invalid case edits `fixtures/schema/valid_game` (as test_schemas.py does) and checks the exact Config_Error text, file and line. The table is checked
against `golden/hud_table_valid_game.txt`. Nothing here builds a ROM."""
from pathlib import Path
import pytest
from PIL import Image
from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ConfigErrors
from nesbuild import hud as hud_module
from nesbuild.hud import HEADER_BYTES, ICON_BYTES, format_hud_table, hud_table, weapon_icon_table
from nesbuild.tools import REPO_ROOT
from test_schemas import line_of, make_project, run_load

GOLDEN = Path(__file__).parent / "golden" / "hud_table_valid_game.txt"
GAMES = ("template", "tour", "tour_r1", "tour_r2", "tour_r3", "combat_world", "combat_probe")
DEMOS = {"hud_boss": (2, 3)}      # the trim of 2026-12 retired games/hud_demo; games/hud_boss carries the same layout (make_hud_demo.py writes it). task 13A.12: the redesigned HUD (Health bar on row 2 beside the PLAYER label, Weapon_Meter on row 3)


def hud_error(texts, marker, path, expected, found, file="hud.yaml"):
    return f"config/{file}:{line_of(texts[file], marker)}: {path}: expected {expected}, found {found}"


ICON = "weapon_icon: {x: 1, y: 2, width: 2, height: 2}"
def load(tmp_path, edits=(), png=None):
    """The valid game plus the `weapon_icon` element (the shared fixture has none, so that the tests of other files may add weapons without a `weapon_icons` row), then `edits`."""
    project, texts = make_project(tmp_path, [("hud.yaml", "elements:\n", "elements:\n  " + ICON + "\n")] + list(edits))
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


BAND = "an extent inside the HUD_Band of 32 x 6 Tiles (x + width at most 32, y + height at most 6)"
SAFE = ("an essential element inside the HUD_Safe_Area (tile rows 2 to 5, columns 1 to 30; pixels x 8 to 247, y 16 to 47), or `decorative: true`")


# ---- R45.7: the extent of an element and an icon
BOSS_BAR = "boss_health_bar: {x: 12, y: 3, width: 10, height: 1}"
DJ = "{ability: Double_Jump, x: 23, y: 2, tile: 10}"          # the one icon of the valid game (a passive Ability, 1 x 1)
LASSO = "{weapon: lasso, tile: 30}"                            # a weapon icon (2 x 2 Tiles: 30, 31, 46, 47)
def test_the_valid_game_has_no_error_and_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and ctx.warnings == []
def test_an_element_that_reaches_past_column_31_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 31, y: 3, width: 2, height: 1}")])
    assert errors == [hud_error(t, "boss_health_bar:", "elements.boss_health_bar", BAND,
                                "the HUD element boss_health_bar at x 31, y 3, width 2, height 1: x + width = 33, y + height = 4")]
def test_an_element_that_reaches_below_row_5_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 20, y: 5, width: 2, height: 2}")])
    assert errors == [hud_error(t, "boss_health_bar:", "elements.boss_health_bar", BAND,
                                "the HUD element boss_health_bar at x 20, y 5, width 2, height 2: x + width = 22, y + height = 7")]
def test_an_element_that_ends_on_the_last_column_and_row_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 30, y: 3, width: 2, height: 1}")])
    assert errors == []
def test_an_icon_that_reaches_past_the_band_names_the_ability(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 31, y: 5, width: 2, height: 2, tile: 10}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", BAND,
                                "the icon of the Ability Double_Jump at x 31, y 5, width 2, height 2: x + width = 33, y + height = 7")]
# ---- R45.22: overlap, the icon of a Special_Item, key icons, Tile count
def test_two_icons_that_overlap_are_one_error_naming_both_abilities(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 2, height: 2, tile: 10}\n  - {ability: Extra_Skill, x: 24, y: 3, tile: 14}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", "an area that no other icon and no element covers",
                                "the icon of the Ability Double_Jump (columns 23 to 24, rows 2 to 3) overlaps the icon of the Ability Extra_Skill (columns 24 to 24, rows 3 to 3)")]
def test_an_icon_over_an_element_is_an_error_naming_the_element(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 21, y: 2, tile: 10}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", "an area that no other icon and no element covers",
                                "the icon of the Ability Double_Jump (columns 21 to 21, rows 2 to 2) overlaps the HUD element health_bar (columns 12 to 21, rows 2 to 2)")]
def test_an_icon_over_the_weapon_icon_is_an_error_naming_the_element(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 2, y: 3, tile: 10}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", "an area that no other icon and no element covers",
                                "the icon of the Ability Double_Jump (columns 2 to 2, rows 3 to 3) overlaps the HUD element weapon_icon (columns 1 to 2, rows 2 to 3)")]
def test_an_icon_next_to_an_element_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 22, y: 2, tile: 10}")])
    assert errors == []
def test_the_icon_of_a_special_item_is_an_error_naming_the_file_and_the_key(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Lasso, x: 23, y: 2, tile: 10}")])
    assert errors == [hud_error(t, "ability: Lasso", "icons[Lasso].ability",
                                "the name of an Ability that is not the Ability of a Special_Item (the graphic of the Special_Item lasso is its row in weapon_icons)", '"Lasso"')]
def test_a_passive_ability_has_an_icon_and_a_key_item_has_an_icon_of_1_x_1(tmp_path):
    _ctx, errors, _ = load(tmp_path)           # the valid game: Double_Jump is a passive Ability
    assert errors == []
    key = ("abilities.yaml", "    effect: extra_jump\n    params: {count: 1}\n", "    effect: key\n")
    _ctx, errors, _ = load(tmp_path / "b", [key])
    assert errors == []
@pytest.mark.parametrize("size, key", [("width: 2, height: 1", "width"), ("width: 1, height: 2", "height"), ("width: 2, height: 2", "width")])
def test_the_icon_of_a_key_item_that_is_not_1_x_1_is_an_error(tmp_path, size, key):
    edits = [("abilities.yaml", "    effect: extra_jump\n    params: {count: 1}\n", "    effect: key\n"), ("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, " + size + ", tile: 10}")]
    ctx, errors, t = load(tmp_path, edits)
    w, h = (int(x.split(": ")[1]) for x in size.split(", "))
    assert errors == [hud_error(t, "ability: Double_Jump", f"icons[Double_Jump].{key}", "1 (the icon of a key item is 1 x 1 Tile)", f"{w} x {h} Tiles")]
BANK = "Tiles inside the HUD bank (Tiles 0 to 127: the bank holds 128 Tiles)"
RESERVED = "a Tile other than 126 and 127 (the stripes replace them at link time)"
POPUP = "a Tile other than 120 to 125 (the Message_Popup frame Tiles, drawn by the Build_Tool)"      # task 15A.2: Tiles 120 to 125 are drawn by the Build_Tool, 126 and 127 are the stripes: the 8 Tiles are reserved in every game
def test_a_2_high_weapon_icon_uses_the_16_wide_layout_and_its_second_row_must_end_by_tile_127(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 112}")])       # 112, 113, 128, 129
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", BANK, "Tile 128 to 129 for the weapon icon of lasso, so the bank needs 130 Tiles")]
def test_a_weapon_icon_ending_on_tile_119_is_accepted_and_one_ending_on_tile_125_is_refused(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 102}")])       # 102, 103, 118, 119 (task 15A.2: the last Tile below the popup frame)
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", LASSO, "{weapon: lasso, tile: 103}")])       # 103, 104, 119, 120
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", POPUP, "Tile 120 for the weapon icon of lasso")]
    ctx, errors, t = load(tmp_path / "c", [("hud.yaml", LASSO, "{weapon: lasso, tile: 108}")])       # 108, 109, 124, 125 (before task 15A.2 this was accepted)
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", POPUP, "Tile 124 to 125 for the weapon icon of lasso")]
def test_a_weapon_icon_of_tile_126_or_127_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 110}")])      # 110, 111, 126, 127
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", RESERVED, "Tile 126 and 127 for the weapon icon of lasso")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", LASSO, "{weapon: lasso, tile: 111}")])      # 111, 112, 127, 128
    assert [e.split(": expected")[0] for e in errors] == [f"config/hud.yaml:{line_of(t['hud.yaml'], 'weapon: lasso')}: weapon_icons[lasso].tile"] * 2
    assert "Tile 127 for the weapon icon of lasso" in errors[0] and "Tile 127 to 128 for the weapon icon of lasso, so the bank needs 129 Tiles" in errors[1]
def test_a_1_wide_2_high_icon_uses_tile_and_tile_plus_16(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 1, height: 2, tile: 113}")])        # 113, 129
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", BANK, "Tile 129 for the icon of Double_Jump, so the bank needs 130 Tiles")]
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 1, height: 2, tile: 103}")])   # 103, 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "c", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 1, height: 2, tile: 109}")])   # 109, 125 (accepted before task 15A.2)
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", POPUP, "Tile 125 for the icon of Double_Jump")]
def test_a_2_wide_1_high_icon_uses_two_consecutive_tiles(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 2, height: 1, tile: 118}")])       # 118, 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 2, height: 1, tile: 124}")])       # 124, 125 (accepted before task 15A.2)
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", POPUP, "Tile 124 to 125 for the icon of Double_Jump")]
def test_an_icon_naming_tile_126_or_127_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, tile: 126}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", RESERVED, "Tile 126 for the icon of Double_Jump")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, width: 2, height: 1, tile: 126}")])
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", RESERVED, "Tile 126 and 127 for the icon of Double_Jump")]
PLAYER = "player_label: {x: 6, y: 2, width: 6, height: 1, tile: 48}"
def test_a_label_naming_tile_126_or_127_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", PLAYER, "player_label: {x: 6, y: 2, width: 1, height: 1, tile: 127}")])
    assert errors == [hud_error(t, "tile: 127", "elements.player_label.tile", RESERVED, "Tile 127 for the element player_label")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", PLAYER, "player_label: {x: 6, y: 2, width: 1, height: 1, tile: 126}")])
    assert errors == [hud_error(t, "tile: 126", "elements.player_label.tile", RESERVED, "Tile 126 for the element player_label")]
def test_a_label_covers_one_tile_for_each_letter(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", PLAYER, "player_label: {x: 6, y: 2, width: 6, height: 1, tile: 114}")])        # 114 to 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "c", [("hud.yaml", PLAYER, "player_label: {x: 6, y: 2, width: 6, height: 1, tile: 120}")])        # 120 to 125 (accepted before task 15A.2)
    assert errors == [hud_error(t, "tile: 120", "elements.player_label.tile", POPUP, "Tile 120 to 125 for the element player_label")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", PLAYER, "player_label: {x: 6, y: 2, width: 6, height: 1, tile: 123}")])      # 123 to 128
    assert len(errors) == 3 and "Tile 126 and 127 for the element player_label" in errors[0] and "Tile 123 to 125 for the element player_label" in errors[1] and "so the bank needs 129 Tiles" in errors[2]
def test_the_weapon_meter_owns_10_tiles_and_the_bars_2(tmp_path):
    meter = "    flash_frames: 30\n"
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", meter, meter + "    tile: 110\n")])           # 110 to 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "e", [("hud.yaml", meter, meter + "    tile: 116\n")])    # 116 to 125 (accepted before task 15A.2)
    assert errors == [hud_error(t, "tile: 116", "elements.weapon_meter.tile", POPUP, "Tile 120 to 125 for the element weapon_meter")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", meter, meter + "    tile: 120\n")])    # 120 to 129
    assert len(errors) == 3 and "Tile 126 and 127 for the element weapon_meter" in errors[0] and "Tile 120 to 125 for the element weapon_meter" in errors[1] and "Tile 120 to 129 for the element weapon_meter, so the bank needs 130 Tiles" in errors[2]
    ctx, errors, t = load(tmp_path / "c", [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 12, y: 3, width: 10, height: 1, tile: 118}")])       # 118, 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "f", [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 12, y: 3, width: 10, height: 1, tile: 124}")])       # 124, 125 (accepted before task 15A.2)
    assert errors == [hud_error(t, "tile: 124", "elements.boss_health_bar.tile", POPUP, "Tile 124 to 125 for the element boss_health_bar")]
    ctx, errors, t = load(tmp_path / "d", [("hud.yaml", BOSS_BAR, "boss_health_bar: {x: 12, y: 3, width: 10, height: 1, tile: 125}")])       # 125, 126
    assert errors == [hud_error(t, "tile: 125", "elements.boss_health_bar.tile", RESERVED, "Tile 126 for the element boss_health_bar"),
                      hud_error(t, "tile: 125", "elements.boss_health_bar.tile", POPUP, "Tile 125 for the element boss_health_bar")]
def test_tiles_119_and_font_tiles_are_accepted_and_tiles_120_to_125_are_refused(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, tile: 119}")])
    assert errors == []
    for n, tile in enumerate((120, 123, 125)):
        ctx, errors, t = load(tmp_path / f"p{n}", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, tile: " + str(tile) + "}")])        # 125 was accepted before task 15A.2
        assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", POPUP, f"Tile {tile} for the icon of Double_Jump")]
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, tile: 0}")])
    assert errors == []
def test_a_weapon_icon_beyond_a_small_hud_png_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 40}")], png=hud_png(64, 64))     # 40, 41, 56, 57; 64 Tiles
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", LASSO, "{weapon: lasso, tile: 48}")], png=hud_png(64, 64))     # 48, 49, 64, 65
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", "Tiles inside the HUD bank (Tiles 0 to 63: the HUD PNG holds 64 Tiles)",
                                "Tile 64 to 65 for the weapon icon of lasso, so the bank needs 66 Tiles")]
def test_a_tile_beyond_a_small_hud_png_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "tile: 10}", "tile: 100}")], png=hud_png(64, 64))      # 64 Tiles
    assert errors == [hud_error(t, "ability: Double_Jump", "icons[Double_Jump].tile", "Tiles inside the HUD bank (Tiles 0 to 63: the HUD PNG holds 64 Tiles)",
                                "Tile 100 for the icon of Double_Jump, so the bank needs 101 Tiles")]
# ---- task 13A.12 decision 1: the weapon icon and its `weapon_icons` rows
@pytest.mark.parametrize("size, key, found", [("width: 1, height: 2", "width", "width 1"), ("width: 3, height: 2", "width", "width 3"), ("width: 2, height: 1", "height", "height 1"), ("width: 2, height: 3", "height", "height 3")])
def test_the_weapon_icon_element_must_be_2_x_2(tmp_path, size, key, found):
    ctx, errors, t = load(tmp_path, [("hud.yaml", ICON, "weapon_icon: {x: 1, y: 1, " + size + "}")])
    assert errors == [hud_error(t, "weapon_icon:", f"elements.weapon_icon.{key}", "2 (the weapon icon is 2 x 2 Tiles)", found)]
@pytest.mark.parametrize("weapon, kind", [("pistol", "Main_Weapon"), ("short_blade", "Main_Weapon"), ("rapid_fire", "Temporary_Weapon"), ("timed_burst", "Temporary_Weapon"),
                                          ("buckshot", "Temporary_Weapon"), ("dynamite_blast", "Special_Item"), ("melee_item", "Special_Item"), ("lasso", "Special_Item")])
def test_a_weapon_without_a_weapon_icons_row_is_an_error_naming_the_weapon(tmp_path, weapon, kind):
    rows = {r.split("weapon: ")[1].split(",")[0]: r for r in open(Path(__file__).parent / "fixtures" / "schema" / "valid_game" / "config" / "hud.yaml").read().splitlines() if "weapon: " in r and "weapon_icon:" not in r}
    ctx, errors, t = load(tmp_path, [("hud.yaml", rows[weapon].rstrip() + "\n", "")])
    assert errors == [hud_error(t, "weapon_icons:", "weapon_icons", f"a row for every Main_Weapon, Temporary_Weapon and Special_Item (the element weapon_icon is defined, so the {kind} {weapon} needs a graphic)", f"no row for {weapon}")]
def test_an_unknown_weapon_in_weapon_icons_is_a_config_error_naming_the_file_and_the_key(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: sling, tile: 30}")])
    assert len(errors) == 2 and errors[0].startswith(f"config/hud.yaml:{line_of(t['hud.yaml'], 'weapon: sling')}: weapon_icons[sling].weapon: expected ") and errors[0].endswith('found "sling"')
    assert "no row for lasso" in errors[1]
def test_a_weapon_icon_row_twice_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: pistol, tile: 30}")])
    assert any("weapon_icons[pistol].weapon" in e for e in errors)
def test_no_weapon_icon_element_means_no_weapon_icons_rows_are_needed(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", "  " + ICON + "\n", ""), ("hud.yaml", "  - " + LASSO + "\n", "")])
    assert errors == []
def test_weapon_icon_tiles_are_min_0_and_max_127(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 128}")])
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", "an integer from 0 to 127", "128")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", LASSO, "{weapon: lasso, tile: -1}")])
    assert errors == [hud_error(t, "weapon: lasso", "weapon_icons[lasso].tile", "an integer from 0 to 127", "-1")]
    _ctx, errors, _ = load(tmp_path / "c", [("hud.yaml", LASSO, "{weapon: lasso, tile: 0}")])
    assert errors == []
# ---- task 13A.12 decision 2: the removed keys are Config_Errors naming the file and the key
def test_the_removed_element_keys_are_config_errors_naming_the_file_and_the_key(tmp_path):
    for name in ("lives_counter", "temporary_weapon_icon"):
        ctx, errors, t = load(tmp_path / name, [("hud.yaml", "  boss_health_bar:", f"  {name}: {{x: 20, y: 2, width: 2, height: 1}}\n  boss_health_bar:")])
        assert errors == [hud_error(t, name, f"elements.{name}", f"a field that this record declares ({ELEMENTS})", f'the key "{name}"')]
def test_the_removed_highlight_tile_is_a_config_error_naming_the_file_and_the_key(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", DJ, "{ability: Double_Jump, x: 23, y: 2, tile: 10, highlight_tile: 11}")])
    assert errors == [hud_error(t, "highlight_tile", "icons[Double_Jump].highlight_tile",
                                "a field that this record declares (ability, x, y, width, height, tile, decorative)", 'the key "highlight_tile"')]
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


# ---- R45.4 (task 13A.12): the Weapon_Meter is exactly two Tiles (two digits)
METER_WIDTH = "    width: 2\n    height: 1\n    normal_color"
@pytest.mark.parametrize("width", [1, 3, 4, 0])
def test_a_weapon_meter_that_is_not_2_tiles_wide_is_an_error(tmp_path, width):
    ctx, errors, t = load(tmp_path, [("hud.yaml", METER_WIDTH, f"    width: {width}\n    height: 1\n    normal_color")])
    if width == 0:
        assert errors == [hud_error(t, "    width: 0", "elements.weapon_meter.width", "an integer from 1 to 32", "0")]
    else:
        assert errors == [hud_error(t, f"    width: {width}", "elements.weapon_meter.width",
                                    "a width of exactly 2 Tiles (the Weapon_Meter shows two digits, 0 to 99, R45.4)", f"width {width}")]
def test_a_weapon_meter_of_2_tiles_is_accepted(tmp_path):
    _ctx, errors, _ = load(tmp_path)
    assert errors == []
# ---- task 13A.12 decision 3: a value above 99 does not fit the two digits of the Weapon_Meter
def weapon_error(file_marker, path, found, tmp, edits):
    ctx, errors, t = load(tmp, edits)
    return errors, [f"config/weapons.yaml:{line_of(t['weapons.yaml'], file_marker)}: {path}: expected an integer from 1 to 99 (the Weapon_Meter shows two digits, at most 99), found {found}"]
@pytest.mark.parametrize("value, ok", [(9, True), (99, True), (100, False)])
def test_the_item_ammo_maximum_is_at_most_99(tmp_path, value, ok):
    errors, expected = weapon_error(f"item_ammo_max: {value}", "special_items[dynamite_blast].item_ammo_max", str(value), tmp_path, [("weapons.yaml", "item_ammo_max: 9\n", f"item_ammo_max: {value}\n")])
    assert errors == ([] if ok else expected)
def test_the_temporary_weapon_uses_is_at_most_99(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("weapons.yaml", "uses: 30\n    max: 60", "uses: 99\n    max: 99")])
    assert errors == []
    errors, expected = weapon_error("uses: 100", "temporary_weapons[rapid_fire].uses", "100", tmp_path / "b", [("weapons.yaml", "uses: 30\n    max: 60", "uses: 100\n    max: 100")])
    # `uses` may not exceed `max` (weapons.yaml), so the maximum of 100 is reported as well
    assert errors == [expected[0], expected[0].replace("uses: 100", "max: 100").replace("rapid_fire].uses", "rapid_fire].max").replace(":18:", ":19:")]
@pytest.mark.parametrize("value, ok", [(1, True), (99, True), (100, False)])
def test_the_temporary_weapon_maximum_is_at_most_99(tmp_path, value, ok):
    errors, expected = weapon_error(f"max: {value}", "temporary_weapons[buckshot].max", str(value), tmp_path, [("weapons.yaml", "uses: 10\n    max: 30", f"uses: 1\n    max: {value}")])
    assert errors == ([] if ok else expected)
def test_the_seconds_of_a_temporary_weapon_are_at_most_99_by_the_schema_and_accepted_at_99(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("weapons.yaml", "seconds: 20\n    max: 60", "seconds: 99\n    max: 99")])
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("weapons.yaml", "seconds: 20\n    max: 60", "seconds: 100\n    max: 99")])
    assert errors == [f"config/weapons.yaml:{line_of(t['weapons.yaml'], 'seconds: 100')}: temporary_weapons[timed_burst].seconds: expected an integer from 1 to 99, found 100"]
def test_a_value_above_99_is_no_error_without_a_weapon_meter(tmp_path):
    meter = "  weapon_meter:\n    x: 3\n    y: 3\n    width: 2\n    height: 1\n    normal_color: 48\n    highlight_color: 22\n    flash_interval_frames: 4\n    flash_frames: 30\n"
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", meter, ""), ("weapons.yaml", "item_ammo_max: 9\n", "item_ammo_max: 200\n"), ("weapons.yaml", "uses: 30\n    max: 60", "uses: 120\n    max: 250")])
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
                                      ("hud.yaml", "  weapon_meter:\n    x: 3\n    y: 3\n    width: 2\n    height: 1\n    normal_color: 48\n    highlight_color: 22\n    flash_interval_frames: 4\n    flash_frames: 30\n", "")])
    assert errors == []
# ---- R45.24: the safe-area warning
def warnings_of(ctx):
    return [w.format() for w in ctx.warnings]


def test_an_essential_element_in_row_0_is_a_warning_and_the_build_goes_on(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "health_bar: {x: 12, y: 2,", "health_bar: {x: 12, y: 0,")])
    assert errors == []
    assert warnings_of(ctx) == ["warning: " + hud_error(t, "health_bar", "elements.health_bar", SAFE, "health_bar at columns 12 to 21, rows 0 to 0")]
    assert ctx.models["hud.yaml"]["elements"]["health_bar"]["y"] == 0


def test_an_element_in_column_0_or_past_column_30_is_a_warning(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "boss_health_bar: {x: 12, y: 3, width: 10", "boss_health_bar: {x: 0, y: 3, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 0 to 9, rows 3 to 3")]
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", "boss_health_bar: {x: 12, y: 3, width: 10", "boss_health_bar: {x: 22, y: 3, width: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "boss_health_bar", "elements.boss_health_bar", SAFE, "boss_health_bar at columns 22 to 31, rows 3 to 3")]


def test_a_decorative_element_outside_the_safe_area_gives_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "health_bar: {x: 12, y: 2, width: 10, height: 1, segment_size: 5}", "health_bar: {x: 0, y: 0, width: 10, height: 1, segment_size: 5, decorative: true}")])
    assert errors == [] and ctx.warnings == []


def test_an_icon_outside_the_safe_area_gives_a_warning_naming_the_ability(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 1, tile: 10")])
    assert errors == [] and warnings_of(ctx) == ["warning: " + hud_error(t, "ability: Double_Jump", "icons[Double_Jump]", SAFE, "Double_Jump at columns 23 to 23, rows 1 to 1")]


def test_a_decorative_icon_outside_the_safe_area_gives_no_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 1, tile: 10, decorative: true")])
    assert errors == [] and ctx.warnings == []
    assert ctx.models["hud.yaml"]["icons"][0]["decorative"] is True
def test_an_icon_is_not_decorative_by_default(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and all(icon["decorative"] is False for icon in ctx.models["hud.yaml"]["icons"])
def test_a_decorative_icon_does_not_change_the_hud_table(tmp_path):
    ctx, _e, _ = load(tmp_path)
    ctx2, _e, _ = load(tmp_path / "b", [("hud.yaml", "x: 23, y: 2, tile: 10", "x: 23, y: 2, tile: 10, decorative: true")])
    assert hud_table(ctx.models) == hud_table(ctx2.models)
def test_an_element_that_is_an_error_is_not_also_a_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "boss_health_bar: {x: 12, y: 3, width: 10", "boss_health_bar: {x: 28, y: 3, width: 10")])
    assert len(errors) == 1 and ctx.warnings == []


# ---- task 13A.11: the HUD_Message_Line is removed; a hud.yaml with it is a Config_Error naming the file and the key
ELEMENTS = "health_bar, weapon_meter, boss_health_bar, mana_bar, weapon_icon, player_label, boss_label, levitate_bar"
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
    assert len(data) == HEADER_BYTES + ICON_BYTES == 31
    assert data[0] == 0b1111                                                    # player_label, health_bar, weapon_meter, weapon_icon
    assert data[1:4] == bytes((6, 2, 6)) and data[17] == 48                     # player_label x, y, length, first Tile (bytes of the removed player name)
    assert data[4:9] == bytes((12, 2, 10, 5, 0xFF))                             # health_bar x, y, width, segment_size, tile (none)
    assert data[9:17] == bytes((3, 3, 2, 48, 22, 4, 30, 5)) and data[23] == 20  # weapon_meter: width 2
    assert data[18:20] == bytes((1, 2)) and data[20:22] == bytes(2)             # weapon_icon x, y; reserved
    assert data[22] == 1                                                        # one icon
    assert data[24:31] == bytes((0, 23, 2, 1, 1, 10, 0xFF))                     # Double_Jump has the Ability id 0; the old highlight byte is 0xFF
def test_the_table_size_and_the_offsets_of_the_old_fields_did_not_move(tmp_path):
    data = hud_table(table_project(tmp_path).models)
    assert HEADER_BYTES == 24 and ICON_BYTES == 7 and len(hud_table({})) == 24
def test_a_game_without_elements_gets_a_table_of_zeros(tmp_path):
    data = hud_table({})
    assert data == bytes(8) + b"\xff" + bytes(8) + b"\xff" + bytes(5) + b"\xff"
    assert len(hud_table({"hud.yaml": {"graphics": "g.png", "elements": {}, "icons": []}})) == HEADER_BYTES
def test_the_hud_wicons_table_is_one_tile_byte_for_each_weapon_table_row_then_each_temp_weapon_table_row(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == []
    # weapon_table: the Main_Weapons by name (pistol, short_blade), then the Special_Items in file order (dynamite_blast, melee_item, lasso); temp_weapon_table: buckshot, rapid_fire, timed_burst
    assert weapon_icon_table(ctx.models) == bytes((16, 18, 26, 28, 30, 24, 20, 22))
def test_a_weapon_without_a_row_is_0xff_in_the_hud_wicons_table(tmp_path):
    ctx, errors, _ = load(tmp_path, [("hud.yaml", "  " + ICON + "\n", ""), ("hud.yaml", "  - {weapon: lasso, tile: 30}\n", ""), ("hud.yaml", "  - {weapon: pistol, tile: 16}\n", "")])
    assert errors == []
    assert weapon_icon_table(ctx.models) == bytes((0xFF, 18, 26, 28, 0xFF, 24, 20, 22))
    assert weapon_icon_table({}) == b""
def test_the_hud_wicons_table_is_the_size_of_the_weapon_tables(tmp_path):
    from nesbuild.weapons import _sections
    ctx, _e, _ = load(tmp_path)
    assert len(weapon_icon_table(ctx.models)) == sum(len(x) for x in _sections(ctx.models))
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
    assert "player_name" not in e and e["health_bar"]["y"] == (2 if game == "template" else 3)     # the template's layout of the task 14.2 HUD fix (PLAYER label and bar in row 2, test_game_hud.py); the others keep row 3
    assert len(hud_table(ctx.models)) == HEADER_BYTES + (7 if game == "template" else 0)     # the template has one key item icon (the Canteen, 7 bytes; task 14.2 HUD fix), the others none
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
    assert (e["weapon_icon"]["x"], e["weapon_icon"]["y"], e["weapon_meter"]["x"], e["weapon_meter"]["width"]) == (1, 2, 3, 2)
    assert (e["player_label"]["x"], e["player_label"]["y"], e["health_bar"]["x"], e["health_bar"]["width"]) == (6, 2, 12, 10)
    assert len(hud_table(ctx.models)) == HEADER_BYTES                          # hud_boss has no key item icon (the retired hud_demo had the Canteen's)
# ---- task 13.1 part C2: the Health bar Tile convention
def test_the_hud_doc_records_the_health_bar_tile_convention():
    doc = " ".join(hud_module.__doc__.split())
    assert "The full segment is the element's `tile`, the empty segment is `tile + 1`" in doc
    assert "A segment that holds any Health counts as full" in doc
# ---- task 13A.12 decision 5: the Limit_Report gives the HUD bank's Tile count against 128
def report_line(project):
    from nesbuild.limits import limit_report_for_project
    _rep, text = limit_report_for_project(project)
    return next(ln for ln in text if ln.strip().startswith("HUD bank Tiles"))
def test_the_limit_report_has_a_line_for_the_hud_bank_tiles_against_128(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == []
    line = report_line(tmp_path / "game")
    assert " 60 /      128   46.9%" in line         # the highest named Tile: the BOSS label 56 to 59, so 60 Tiles
    assert report_line(REPO_ROOT / "games" / "hud_boss").split()[3:6] == ["116", "/", "128"]       # hud_boss names Tiles up to 115 (the retired hud_demo had the key item icon at 116)
def test_the_hud_bank_tile_count_is_the_highest_named_tile_plus_one_and_0_without_names(tmp_path):
    assert hud_module.bank_tiles({}) == 0 and hud_module.bank_tiles({"elements": {"health_bar": {"x": 1, "y": 2, "width": 10, "height": 1, "segment_size": 5}}}) == 0
    assert hud_module.bank_tiles({"elements": {"health_bar": {"x": 1, "y": 2, "width": 10, "height": 1, "segment_size": 5, "tile": 125}}}) == 127
    assert hud_module.bank_tiles({"elements": {}, "weapon_icons": [{"weapon": "w", "tile": 111}]}) == 129          # 111, 112, 127, 128: over the bank (the check reports it)
def test_a_bank_of_more_than_128_tiles_is_a_config_error_and_the_count_is_over_128(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", LASSO, "{weapon: lasso, tile: 112}")])
    assert len(errors) == 1 and "the bank needs 130 Tiles" in errors[0]          # no report is written for a project that does not load; bank_tiles is what the report line shows
    assert hud_module.bank_tiles({"weapon_icons": [{"weapon": "lasso", "tile": 112}]}) == 130
# ---- task 31.2: partial_fill and the levitate_bar (docs/spec-proposals/levitate-bar.md)
LEV_ABILITY = ("abilities.yaml", None, "  - {name: Levitate, id: 5, effect: levitate, message: msg.lasso}\n")
LEV_BAR = "  levitate_bar: {x: 3, y: 4, width: 8, height: 1, tile: 70}\n"
HEALTH = "health_bar: {x: 12, y: 2, width: 10, height: 1, segment_size: 5}"
MANA = ("game.yaml", None, "mana: {max: 50}\n")
def lev_edits(bar=LEV_BAR, ability=True):
    return ([LEV_ABILITY] if ability else []) + [("hud.yaml", "  boss_label:", bar + "  boss_label:")]
def test_a_partial_health_bar_needs_no_segment_size_and_no_width_rule(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 4, height: 1, partial_fill: true, tile: 70}")])      # max_health 50 over 4 Tiles: the old rule would refuse it
    assert errors == []
def test_a_partial_health_bar_with_a_segment_size_is_accepted_and_partial_false_needs_it(tmp_path):
    _ctx, errors, _ = load(tmp_path, [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, segment_size: 5, partial_fill: true, tile: 70}")])
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, partial_fill: false}")])
    assert errors == [hud_error(t, "health_bar", "elements.health_bar.segment_size", "an integer from 1 to 255 (the Health or Mana for each segment), or `partial_fill: true`", "neither segment_size nor partial_fill")]
def test_a_health_bar_without_partial_fill_keeps_the_width_rule(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", "width: 10, height: 1, segment_size: 5", "width: 9, height: 1, segment_size: 5")])
    assert len(errors) == 1 and "a width of at least 10 Tiles" in errors[0]
def test_a_partial_health_bar_needs_a_tile_and_owns_nine(tmp_path):
    ctx, errors, t = load(tmp_path, [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, partial_fill: true}")])
    assert errors == [hud_error(t, "health_bar", "elements.health_bar.tile", "the first of 9 Tiles of the HUD bank (the bar with 0 to 8 pixels lit)", "no tile")]
    _ctx, errors, _ = load(tmp_path / "b", [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, partial_fill: true, tile: 111}")])        # 111 to 119
    assert errors == []
    ctx, errors, t = load(tmp_path / "c", [("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, partial_fill: true, tile: 112}")])      # 112 to 120
    assert errors == [hud_error(t, "tile: 112", "elements.health_bar.tile", POPUP, "Tile 120 for the element health_bar")]
@pytest.mark.parametrize("width, ok", [(1, True), (31, True), (32, False)])
def test_a_partial_bar_is_1_to_31_tiles_wide(tmp_path, width, ok):
    ctx, errors, t = load(tmp_path, [("hud.yaml", HEALTH, f"health_bar: {{x: 0, y: 2, width: {width}, height: 1, partial_fill: true, tile: 70}}"),
                                     ("hud.yaml", "  player_label: {x: 6, y: 2, width: 6, height: 1, tile: 48}\n", ""), ("hud.yaml", "  boss_label: {x: 6, y: 3, width: 4, height: 1, tile: 56}\n", ""),
                                     ("hud.yaml", "  boss_health_bar: {x: 12, y: 3, width: 10, height: 1}\n", "")])
    assert [e for e in errors if "width" in e] == ([] if ok else [hud_error(t, "health_bar", "elements.health_bar.width", "a width of 1 to 31 Tiles (a partial-fill bar has 8 pixels of fill a Tile, at most 248)", f"width {width}")])
def test_a_partial_mana_bar_needs_no_segment_size(tmp_path):
    bar = "  mana_bar: {x: 3, y: 4, width: 4, height: 1, partial_fill: true, tile: 70}\n"
    _ctx, errors, _ = load(tmp_path, [MANA, ("hud.yaml", "  boss_label:", bar + "  boss_label:")])
    assert errors == []
    ctx, errors, t = load(tmp_path / "b", [MANA, ("hud.yaml", "  boss_label:", "  mana_bar: {x: 3, y: 4, width: 4, height: 1, tile: 70}\n  boss_label:")])
    assert errors == [hud_error(t, "mana_bar", "elements.mana_bar.segment_size", "an integer from 1 to 255 (the Health or Mana for each segment), or `partial_fill: true`", "neither segment_size nor partial_fill")]
def test_the_levitate_bar_is_accepted_with_a_levitate_ability(tmp_path):
    _ctx, errors, _ = load(tmp_path, lev_edits())
    assert errors == []
    _ctx, errors, _ = load(tmp_path / "b", lev_edits("  levitate_bar: {x: 3, y: 4, width: 8, height: 1, tile: 70, partial_fill: true}\n"))
    assert errors == []
def test_the_levitate_bar_without_a_levitate_ability_is_an_error(tmp_path):
    ctx, errors, t = load(tmp_path, lev_edits(ability=False))
    assert errors == [hud_error(t, "levitate_bar", "elements.levitate_bar", "an Ability with the effect levitate in config/abilities.yaml (the element levitate_bar draws its charge)", "levitate_bar and no levitate Ability")]
def test_the_levitate_bar_needs_a_tile_and_height_1(tmp_path):
    ctx, errors, t = load(tmp_path, lev_edits("  levitate_bar: {x: 3, y: 4, width: 8, height: 1}\n"))
    assert errors == [hud_error(t, "levitate_bar", "elements.levitate_bar.tile", "an integer from 0 to 127", "missing")]
    ctx, errors, t = load(tmp_path / "b", lev_edits("  levitate_bar: {x: 3, y: 4, width: 8, height: 2, tile: 70}\n"))
    assert errors == [hud_error(t, "levitate_bar", "elements.levitate_bar.height", "1 (the Levitate bar is one Tile high)", "height 2")]
def test_the_levitate_bar_owns_nine_tiles(tmp_path):
    ctx, errors, t = load(tmp_path, lev_edits("  levitate_bar: {x: 3, y: 4, width: 8, height: 1, tile: 112}\n"))
    assert errors == [hud_error(t, "tile: 112", "elements.levitate_bar.tile", POPUP, "Tile 120 for the element levitate_bar")]
def test_the_levitate_bar_must_lie_in_the_band(tmp_path):
    ctx, errors, t = load(tmp_path, lev_edits("  levitate_bar: {x: 28, y: 4, width: 8, height: 1, tile: 70}\n"))
    assert errors == [hud_error(t, "levitate_bar", "elements.levitate_bar", BAND, "the HUD element levitate_bar at x 28, y 4, width 8, height 1: x + width = 36, y + height = 5")]
def test_the_levitate_bar_over_an_element_or_an_icon_is_an_error_naming_it(tmp_path):
    ctx, errors, t = load(tmp_path, lev_edits("  levitate_bar: {x: 8, y: 3, width: 8, height: 1, tile: 70}\n"))
    want = {hud_error(t, "levitate_bar", "elements.levitate_bar", "an area that no other icon and no element covers", f"the Levitate bar (columns 8 to 15, rows 3 to 3) overlaps the HUD element {name} ({cols}, rows 3 to 3)")
            for name, cols in (("boss_label", "columns 6 to 9"), ("boss_health_bar", "columns 12 to 21"))}
    assert set(errors) == want and len(errors) == 2
    ctx, errors, t = load(tmp_path / "b", lev_edits("  levitate_bar: {x: 20, y: 2, width: 6, height: 1, tile: 70}\n"))
    assert len(errors) == 2 and any("the Levitate bar (columns 20 to 25, rows 2 to 2) overlaps the HUD element health_bar" in e for e in errors) and any("icons[Double_Jump]" in e and "overlaps the HUD element levitate_bar" in e for e in errors), errors
def test_the_levitate_bar_outside_the_safe_area_is_a_warning(tmp_path):
    ctx, errors, _ = load(tmp_path, lev_edits("  levitate_bar: {x: 3, y: 1, width: 8, height: 1, tile: 70}\n"))
    assert errors == [] and any("levitate_bar" in str(w) and "HUD_Safe_Area" in str(w) for w in ctx.warnings), ctx.warnings
def test_the_table_bytes_of_partial_bars(tmp_path):
    ctx, errors, _ = load(tmp_path, [MANA, LEV_ABILITY, ("hud.yaml", HEALTH, "health_bar: {x: 12, y: 2, width: 10, height: 1, partial_fill: true, tile: 70}"),
                                     ("hud.yaml", "  boss_label:", "  mana_bar: {x: 3, y: 4, width: 6, height: 1, partial_fill: true, tile: 80}\n" + "  levitate_bar: {x: 10, y: 4, width: 8, height: 1, tile: 90}\n  boss_label:")])
    assert errors == []
    from nesbuild import mana as mana_module
    assert list(hud_table(ctx.models)[4:9]) == [12, 2, 10, 0, 70]          # segment_size byte 0 = partial
    assert mana_module.hud_table(ctx.models) == bytes((3, 4, 6, 0, 80))
    assert hud_module.levitate_bar_table(ctx.models) == bytes((10, 4, 8, 90))
    assert hud_module.partial_in_use(ctx.models)
def test_a_hud_without_the_new_keys_has_the_same_table_and_no_partial_fill(tmp_path):
    ctx, errors, _ = load(tmp_path)
    assert errors == [] and not hud_module.partial_in_use(ctx.models) and hud_module.levitate_bar(ctx.models) is None
    assert hud_table(ctx.models)[7] == 5 and hud_module.levitate_bar_table(ctx.models) == bytes(4)

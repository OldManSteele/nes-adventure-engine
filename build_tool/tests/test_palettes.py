"""Task 7.3: the Area palette checks, the palette bytes and the HUD reservation (R3.14, R5.5, R45.12). Fast; no emulator."""
from __future__ import annotations

from pathlib import Path

from hypothesis import given, strategies as st
from PIL import Image

from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ErrorList
from nesbuild.palettes import (AREA_BANK_TILES, AREA_PALETTE_BYTES, AreaPalettes, areas_from_models, area_tileset_chr, check_areas,
                               check_hud_reservation, decode_area_palettes, emit_area_palettes)
from nesbuild.yamlload import load_yaml_text

VALID = Path(__file__).parent / "fixtures" / "schema" / "valid_game"
AREAS = (VALID / "config" / "areas.yaml").read_text()


def check(text: str) -> list[str]:
    errors = ErrorList()
    data = load_yaml_text(text, "config/areas.yaml", errors)
    check_areas(data, errors)
    return [e.format() for e in errors.errors]


def test_the_valid_fixture_has_no_palette_error():
    assert check(AREAS) == []


def test_a_background_color_of_64_names_the_file_the_area_the_palette_and_the_value():
    assert check(AREAS.replace("- [1, 17, 33]", "- [1, 17, 64]")) == [
        "config/areas.yaml:6: areas[Frontier Town].background_palettes[0][2]: expected a NES color from 0 to 63, found 64"]


def test_a_sprite_palette_color_of_minus_1_is_rejected():
    assert check(AREAS.replace("- [12, 28, 44]", "- [12, -1, 44]")) == [
        "config/areas.yaml:13: areas[Frontier Town].sprite_palettes[3][1]: expected a NES color from 0 to 63, found -1"]


def test_a_backdrop_of_64_is_rejected():
    assert check(AREAS.replace("backdrop: 15", "backdrop: 64")) == [
        "config/areas.yaml:4: areas[Frontier Town].backdrop: expected a NES color from 0 to 63, found 64"]


def test_a_text_color_and_a_bool_are_rejected():
    out = check(AREAS.replace("- [1, 17, 33]", "- [1, '17', true]"))
    assert [m.rsplit("found ", 1)[1] for m in out] == ['"17"', "true"]


def test_every_bad_value_is_reported_not_only_the_first():
    assert len(check(AREAS.replace("- [1, 17, 33]", "- [99, 17, 64]").replace("backdrop: 15", "backdrop: 70"))) == 3


def test_the_second_area_is_named():
    two = AREAS + AREAS.split("areas:\n", 1)[1].replace("Frontier Town", "Mine").replace("- [9, 25, 41]", "- [9, 25, 64]")
    out = check(two)
    assert len(out) == 1 and "areas[Mine].background_palettes[2][2]" in out[0]


def test_a_fourth_background_palette_is_the_hud_palette_and_is_refused():
    out = check(AREAS.replace("      - [9, 25, 41]\n", "      - [9, 25, 41]\n      - [1, 2, 3]\n"))
    assert out == ["config/areas.yaml:9: areas[Frontier Town].background_palettes[3]: expected no entry "
                   "(background palette 3 is reserved for the HUD_Band, R45.12), found a fourth background palette"]


def test_a_fourth_palette_that_also_has_a_bad_color_gives_no_extra_error():
    out = check(AREAS.replace("      - [9, 25, 41]\n", "      - [9, 25, 41]\n      - [1, 2, 64]\n"))
    assert len(out) == 1 and "reserved for the HUD_Band" in out[0]


def test_a_metatile_that_uses_palette_3_is_refused():
    errors = ErrorList()
    text = "metatiles:\n  - {name: sky, tiles: [0, 0, 0, 0]}\n  - {name: sign, tiles: [1, 2, 3, 4], palette: 3}\n"
    data = load_yaml_text(text, "config/metatiles.yaml", errors)
    check_hud_reservation({"metatiles.yaml": data}, errors)
    assert [e.format() for e in errors.errors] == [
        "config/metatiles.yaml:3: metatiles[sign].palette: expected an integer from 0 to 2 "
        "(background palette 3 is reserved for the HUD_Band, R45.12), found 3"]


def test_the_valid_fixture_metatiles_do_not_use_the_hud_palette():
    errors = ErrorList()
    check_hud_reservation({"metatiles.yaml": load_yaml_text((VALID / "config" / "metatiles.yaml").read_text(), "m", errors)}, errors)
    assert not errors.items


def test_the_palette_bytes_of_the_fixture_area(tmp_path):
    project = tmp_path / "p"
    (project).mkdir()
    for d in ("config", "maps", "graphics", "audio", "hooks"):
        (project / d).mkdir()
    for f in (VALID / "config").glob("*.yaml"):
        (project / "config" / f.name).write_text(f.read_text())
    for f in (VALID / "maps").glob("*"):
        (project / "maps" / f.name).write_bytes(f.read_bytes())
    for f in (VALID / "audio").glob("*"):      # the audio files of config/audio.yaml (R46.7 checks they exist, task 13.4 part B)
        (project / "audio" / f.name).write_bytes(f.read_bytes())
    ctx = BuildContext(project=project.resolve(), out_dir=tmp_path / "out")
    stage_load(ctx)
    area, = areas_from_models(ctx.models)
    assert area.name == "Frontier Town" and area.backdrop == 15
    assert emit_area_palettes(area) == bytes([15, 1, 17, 33, 15, 7, 23, 39, 15, 9, 25, 41,
                                              15, 6, 22, 38, 15, 8, 24, 40, 15, 10, 26, 42, 15, 12, 28, 44])


color = st.integers(0, 63)
palette = st.tuples(color, color, color)


@given(color, st.tuples(palette, palette, palette), st.tuples(palette, palette, palette, palette))
def test_the_palette_bytes_decode_back_to_the_area(backdrop, bg, spr):
    area = AreaPalettes("a", backdrop, bg, spr)
    blob = emit_area_palettes(area)
    assert len(blob) == AREA_PALETTE_BYTES == 28
    assert all(b < 64 for b in blob)
    assert blob[0::4] == bytes([backdrop] * 7)
    assert decode_area_palettes("a", blob) == area


def test_an_area_tileset_has_at_most_256_tiles(tmp_path):
    for tiles, ok in ((256, True), (257, False)):
        im = Image.new("P", (8 * tiles, 8))
        im.save(tmp_path / "t.png")
        errors = ErrorList()
        out = area_tileset_chr(tmp_path / "t.png", tmp_path, errors)
        assert (out is not None) == ok
        if not ok:
            assert [e.format() for e in errors.errors] == [f"t.png:1: size: expected at most {AREA_BANK_TILES} Tiles, found 257 Tiles (257 x 1)"]

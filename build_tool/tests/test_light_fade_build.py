"""Fade experiment (docs/maintainer-notes/task-28/28.5-fade-experiment.md): `lights: {fade: true}` in the Build_Tool (build_tool/nesbuild/fade.py, lights.py, unlit.py, rooms.py, build.py).
Covers the Config_Errors (a weapon `light_radius` other than 1, a `player_radius` above 1, an Area with an unlit Room and a tile_animation), the schema (`fade` is a boolean), the constants (LIGHTS_FADE and
LIGHTS_TWINS only with fade true), the darker Tiles (every colour index of a Tile, and the Tiles that the build adds to the CHR of the Area: the picture of each is its source's with 3 -> 2 and 2 -> 1), the
half-lit twin Metatiles (the dim twin's collision and palette, own Tiles, index = dim twin + LIGHTS_TWINS) and the isolation (fade false or absent: no twin, no constant, the bytes of the build unchanged by
the option). games/light_demo is the fixture (its generator, make_light_demo.py, turns fade on). No emulator (test_harness/tests/test_light_fade.py runs the ROM).
Long tests: none."""
from __future__ import annotations
import io
import re
import shutil
import pytest
from nesbuild.build import build_project
from nesbuild.fade import darken_tile
from nesbuild.tools import REPO_ROOT
PROJECT = REPO_ROOT / "games" / "light_demo"
DARKER = {0: 0, 1: 1, 2: 1, 3: 2}
def run(project, root):
    err = io.StringIO()
    code = build_project(project, root, out=io.StringIO(), err=err, game=True)
    return code, [ln for ln in err.getvalue().splitlines() if "theme.txt" not in ln]
@pytest.fixture
def project(tmp_path):
    proj = tmp_path / "light_demo"
    shutil.copytree(PROJECT, proj)
    return proj
def edit(proj, name, old, new):
    p = proj / "config" / name
    text = p.read_text()
    assert old in text, old
    p.write_text(text.replace(old, new, 1))
def errors(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code != 0, lines
    return [ln for ln in lines if re.match(r"config/\S+:\d+: ", ln)]
def built(project, tmp_path):
    code, lines = run(project, tmp_path / "out")
    assert code == 0, lines
    return tmp_path / "out" / "light_demo-game"
def pixels(tile):
    return [((tile[r] >> (7 - c)) & 1) | (((tile[r + 8] >> (7 - c)) & 1) << 1) for r in range(8) for c in range(8)]
def test_the_fixture_has_fade_on():
    assert "fade: true" in (PROJECT / "config" / "game.yaml").read_text()
def test_darken_tile_steps_every_colour_index_down():
    """A Tile with every colour index in every place: 3 -> 2, 2 -> 1, 1 -> 1, 0 -> 0."""
    plane0 = bytes([0b01010101, 0b00110011, 0b11110000, 0b00001111, 0b10101010, 0b11001100, 0b11111111, 0b00000000])
    plane1 = bytes([0b00110011, 0b01010101, 0b00001111, 0b11110000, 0b11111111, 0b00000000, 0b10101010, 0b11001100])
    tile = plane0 + plane1
    out = darken_tile(tile)
    assert len(out) == 16
    assert pixels(out) == [DARKER[c] for c in pixels(tile)]
    assert {c for c in pixels(tile)} == {0, 1, 2, 3}
    for c in range(4):
        one = bytes([0xFF if c & 1 else 0] * 8 + [0xFF if c & 2 else 0] * 8)
        assert set(pixels(darken_tile(one))) == {DARKER[c]}
def test_the_build_adds_one_darker_tile_for_each_source_tile_of_an_unlit_room(project, tmp_path):
    out = built(project, tmp_path)
    chr_bytes = (out / "data" / "area0_chr.bin").read_bytes()
    n_tiles = len(chr_bytes) // 16
    src = (project / "graphics" / "tiles.png")
    from nesbuild.chrconv import png_to_chr
    from nesbuild.diagnostics import ErrorList
    tileset = png_to_chr(src, project, ErrorList(), max_tiles=256)
    base = len(tileset) // 16
    assert chr_bytes[:len(tileset)] == tileset
    table = (out / "data" / "metatile_table.bin").read_bytes()
    tiles_at = lambda i: tuple(table[c * 256 + i] for c in range(4))
    added = n_tiles - base
    assert added == 9, added                                    # the sources of the 5 unlit Metatiles use Tiles 0, 1, 2, 3, 4, 8, 9, 10 and 11
    for k in range(base, n_tiles):
        assert any(pixels(chr_bytes[k * 16:k * 16 + 16]) == [DARKER[c] for c in pixels(tileset[s * 16:s * 16 + 16])] for s in range(base)), k
    # the twin entries: dim twins then half-lit twins, 5 each, after the 9 Metatiles of the table
    twins = 5
    first_dim, first_half = 9, 14
    for k in range(twins):
        dim, half = first_dim + k, first_half + k
        assert table[1024 + dim] & 0x07 == table[1024 + half] & 0x07                      # the same collision
        assert (table[1024 + half] >> 3) & 3 != 2                                         # the lit palette of the source Metatile (the dim twin has palette 2)
        assert (table[1024 + dim] >> 3) & 3 == 2
        assert all(t >= base for t in tiles_at(half)), tiles_at(half)                       # its own Tiles
        for t_dim, t_half in zip(tiles_at(dim), tiles_at(half)):
            assert pixels(chr_bytes[t_half * 16:t_half * 16 + 16]) == [DARKER[c] for c in pixels(chr_bytes[t_dim * 16:t_dim * 16 + 16])]
    inc = (out / "generated" / "config_generated.inc").read_text()
    assert re.search(r"^LIGHTS_FADE = 1", inc, re.M) and re.search(r"^LIGHTS_TWINS = 5", inc, re.M)
def test_a_weapon_light_radius_other_than_1_is_a_config_error(project, tmp_path):
    edit(project, "weapons.yaml", "light_radius: 1}", "light_radius: 2}")
    lines = errors(project, tmp_path)
    assert len(lines) == 1 and lines[0].startswith("config/weapons.yaml:20: ") and "light_radius: 2" in lines[0] and "1 with lights.fade" in lines[0], lines
def test_a_weapon_light_radius_of_0_is_a_config_error_too(project, tmp_path):
    edit(project, "weapons.yaml", "light_radius: 1}", "light_radius: 0}")
    lines = errors(project, tmp_path)
    assert len(lines) == 1 and "light_radius: 0" in lines[0], lines
def test_a_player_radius_above_1_is_a_config_error(project, tmp_path):
    edit(project, "game.yaml", "player_radius: 1,", "player_radius: 2,")
    lines = errors(project, tmp_path)
    assert lines == ["config/game.yaml:6: lights.player_radius: expected 0 or 1 with lights.fade (the graded Light is the plus of a radius 1 Light), found player_radius: 2"], lines
def test_fade_must_be_a_boolean(project, tmp_path):
    edit(project, "game.yaml", "fade: true", "fade: 3")
    lines = errors(project, tmp_path)
    assert len(lines) == 1 and lines[0].startswith("config/game.yaml:6: ") and "fade" in lines[0], lines
def test_fade_off_builds_no_twin_no_constant_and_no_half_tile(project, tmp_path):
    edit(project, "game.yaml", ", fade: true", "")
    out = built(project, tmp_path)
    inc = (out / "generated" / "config_generated.inc").read_text()
    assert "LIGHTS_FADE" not in inc and "LIGHTS_TWINS" not in inc
    table = (out / "data" / "metatile_table.bin").read_bytes()
    assert table[1024 + 14] == 0 and table[14] == 0         # no half-lit twin: the entries after the 9 + 5 are empty
    assert len((out / "data" / "area0_chr.bin").read_bytes()) == 16 * 16
    assert not (out / "obj" / "light_b.o").exists()
def test_fade_false_is_the_same_rom_as_no_fade(project, tmp_path):
    edit(project, "game.yaml", ", fade: true", "")
    a = built(project, tmp_path / "a")
    project2 = tmp_path / "other" / "light_demo"
    shutil.copytree(project, project2)
    edit(project2, "game.yaml", "player_radius: 1}", "player_radius: 1, fade: false}")
    b = built(project2, tmp_path / "b")
    assert (a / "light_demo-game.nes").read_bytes() == (b / "light_demo-game.nes").read_bytes()
def test_an_area_with_an_unlit_room_may_not_animate_its_tiles(project, tmp_path):
    text = (project / "config" / "areas.yaml").read_text()
    assert "tile_animation" not in text
    edit(project, "areas.yaml", "    music: theme\n", "    music: theme\n    tile_animation: {frames: [graphics/tiles.png], frame_time: 8}\n")
    code, lines = run(project, tmp_path / "out")
    assert code != 0
    assert any("tile_animation" in ln for ln in lines), lines

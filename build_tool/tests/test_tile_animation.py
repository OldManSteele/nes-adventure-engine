"""Task 13A.13 part A (R10.27 to R10.31): the optional `tile_animation` of an Area in areas.yaml, its Config_Errors at their boundaries, the CHR placement of the
frames (consecutive 2 KB banks directly after the second background bank), the 4 byte `area_chr_table` rows and the Build_Report line. Host only."""
from __future__ import annotations
import hashlib
import io
import re
import yaml
import pytest
from nesbuild.build import build_project
from nesbuild.chrconv import png_to_chr
from nesbuild.diagnostics import ErrorList
from test_area_chr import two_area_project
from test_chrconv import write_png


def frame_png(game, name, seed, width=128, height=64, bad=None):
    idx = [(seed + x // 8 + y // 8 + x + y) % 4 for y in range(height) for x in range(width)]
    if bad is not None:
        idx[bad] = 4
    return write_png(game / "graphics" / name, width, height, idx)


def set_animation(game, area, anim):
    path = game / "config" / "areas.yaml"
    data = yaml.safe_load(path.read_text())
    if anim is None:
        data["areas"][area].pop("tile_animation", None)
    else:
        data["areas"][area]["tile_animation"] = anim
    path.write_text(yaml.safe_dump(data))


def project(tmp_path, frames=2, frame_time=8, area=0, tiles=200, anim_area_tiles=None):
    game = two_area_project(tmp_path, tiles, anim_area_tiles or tiles)
    names = []
    for i in range(frames):
        names.append(f"graphics/anim{i}.png")
        frame_png(game, f"anim{i}.png", i + 1)
    set_animation(game, area, {"frames": names, "frame_time": frame_time})
    return game


def run(game, out):
    o, e = io.StringIO(), io.StringIO()
    code = build_project(game, out, world=True, out=o, err=e)
    return code, o.getvalue() + e.getvalue()


def build(game, out):
    code, text = run(game, out)
    assert code == 0, text
    return next(out.iterdir())


def chr_rows(d):
    return {m.group(1): (int(m.group(2), 16), int(m.group(3))) for m in re.finditer(r"^table (\S+) CHR\d+ \$([0-9A-F]+) (\d+)$", (d / "tables.map").read_text(), re.M)}


def assert_error(text, area, field):
    line = next((l for l in text.splitlines() if "areas.yaml" in l and f"areas[{area}].{field}" in l), None)
    assert line is not None, text


# ---------------------------------------------------------------------------------------------------------- the Config_Errors of R10.30
@pytest.mark.parametrize("frames", [1, 7])
def test_one_and_seven_files_are_accepted(tmp_path, frames):
    d = build(project(tmp_path, frames=frames), tmp_path / "o")
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    assert table[2] == 1 + frames


@pytest.mark.parametrize("frame_time", [1, 255])
def test_frame_time_1_and_255_are_accepted(tmp_path, frame_time):
    d = build(project(tmp_path, frame_time=frame_time), tmp_path / "o")
    assert (d / "data" / "area_chr_table.bin").read_bytes()[3] == frame_time


def test_zero_files_is_a_config_error(tmp_path):
    game = project(tmp_path)
    set_animation(game, 0, {"frames": [], "frame_time": 8})
    code, text = run(game, tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frames")


def test_eight_files_is_a_config_error(tmp_path):
    game = project(tmp_path, frames=8)
    code, text = run(game, tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frames")


@pytest.mark.parametrize("frame_time", [0, 256])
def test_frame_time_0_and_256_are_config_errors(tmp_path, frame_time):
    code, text = run(project(tmp_path, frame_time=frame_time), tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frame_time")


def test_a_missing_file_is_a_config_error(tmp_path):
    game = project(tmp_path)
    set_animation(game, 0, {"frames": ["graphics/anim0.png", "graphics/nope.png"], "frame_time": 8})
    code, text = run(game, tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frames[1]")
    assert "nope.png" in text


def test_a_128_by_72_png_is_a_config_error(tmp_path):
    game = project(tmp_path)
    frame_png(game, "anim1.png", 3, height=72)
    code, text = run(game, tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frames[1]")
    assert "128 x 72" in text


def test_a_64_by_64_png_is_a_config_error(tmp_path):
    game = project(tmp_path)
    frame_png(game, "anim0.png", 3, width=64)
    code, text = run(game, tmp_path / "o")
    assert code != 0 and "64 x 64" in text


def test_a_bad_color_index_is_a_config_error(tmp_path):
    game = project(tmp_path)
    frame_png(game, "anim0.png", 1, bad=70)
    code, text = run(game, tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tile_animation.frames[0]")
    assert "color index 4" in text


def test_a_tileset_of_128_tiles_is_a_config_error_and_129_is_accepted(tmp_path):
    code, text = run(project(tmp_path, tiles=128), tmp_path / "o")
    assert code != 0
    assert_error(text, "Meadow", "tileset")
    d = build(project(tmp_path / "ok", tiles=129), tmp_path / "ok" / "o")
    assert (d / "data" / "area_chr_table.bin").read_bytes()[2] == 3


# ---------------------------------------------------------------------------------------------------------- placement and table bytes
def test_the_frames_follow_the_second_bank_consecutively_and_the_next_area_after_them(tmp_path):
    game = project(tmp_path, frames=3, frame_time=6, tiles=200)
    d = build(game, tmp_path / "o")
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    rows = chr_rows(d)
    r0 = table[0]
    offset, size = rows["area0_chr"]
    assert r0 % 2 == 0 and offset % 2048 == 0 and offset // 1024 == r0          # even, a 2 KB boundary
    assert size == 4096 + 3 * 2048                                              # R0 bank, R1 bank (frame 0, padded), then the 3 listed frames
    assert table[2:4] == bytes([4, 6])
    sprite_offset = rows["area0_sprite_chr"][0]
    assert sprite_offset == offset + size                                       # nothing between the last frame and the Area's next table
    assert table[4] % 2 == 0 and table[4] >= r0 + 2 + 2 * 3                     # the next Area starts after the last frame bank
    assert table[4:8] == bytes([table[4], table[5], 1, 0])
    rom = (d / "template-world.nes").read_bytes()
    chr_start = 16 + rom[4] * 16384
    for f in range(3):
        bank_offset = (r0 + 2 + 2 * (f + 1)) * 1024                              # the Engine reads frame f at R0 + 2 + 2 x f, frame 0 is R1
        expect = png_to_chr(game / f"graphics/anim{f}.png", game, ErrorList())
        assert rom[chr_start + bank_offset:chr_start + bank_offset + 2048] == expect
    tileset = png_to_chr(game / "graphics" / "tiles.png", game, ErrorList())
    assert rom[chr_start + r0 * 1024:chr_start + r0 * 1024 + len(tileset)] == tileset
    assert rom[chr_start + (r0 + 2) * 1024:chr_start + (r0 + 2) * 1024 + len(tileset) - 2048] == tileset[2048:]    # frame 0 is the tileset's R1 half


def test_a_second_area_with_its_own_animation_gets_its_own_row(tmp_path):
    game = project(tmp_path, frames=2, frame_time=4, area=1)
    set_animation(game, 0, None)
    d = build(game, tmp_path / "o")
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    assert table[2:4] == bytes([1, 0]) and table[6:8] == bytes([3, 4])
    assert table[4] % 2 == 0


def test_a_project_without_animation_has_one_frame_and_time_zero_in_every_row(tmp_path):
    d = build(two_area_project(tmp_path, 200, 200), tmp_path / "o")
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    assert len(table) == 8 and table[2:4] == bytes([1, 0]) and table[6:8] == bytes([1, 0])


def test_two_identical_builds_are_byte_equal(tmp_path):
    game = project(tmp_path, frames=4, frame_time=9)
    a, b = build(game, tmp_path / "a"), build(game, tmp_path / "b")
    assert hashlib.sha256((a / "template-world.nes").read_bytes()).digest() == hashlib.sha256((b / "template-world.nes").read_bytes()).digest()
    assert (a / "tables.map").read_text() == (b / "tables.map").read_text()


# ---------------------------------------------------------------------------------------------------------- the Build_Report (R10.31)
def test_the_limit_report_gives_the_animation_bytes_of_an_animated_area_only(tmp_path):
    code, text = run(project(tmp_path, frames=3), tmp_path / "o")
    assert code == 0, text
    lines = [l for l in text.splitlines() if "Tile_Animation CHR bytes" in l]
    assert len(lines) == 1 and "Area Meadow" in lines[0]
    assert re.search(r"\b6144\b", lines[0]) and "3 extra 2 KB CHR banks" in lines[0]
    code, text = run(two_area_project(tmp_path / "plain", 200, 200), tmp_path / "p")
    assert code == 0 and "Tile_Animation" not in text

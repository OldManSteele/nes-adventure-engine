"""Task 7.3: the PNG to CHR converter (R3.5, R5.5, R5.11). The PNG files are written into a temporary directory; no emulator."""
from __future__ import annotations

from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st
from PIL import Image

from nesbuild.chrconv import IndexedImage, convert_indices, decode_chr, png_to_chr, read_indexed_png
from nesbuild.diagnostics import ErrorList


def write_png(path: Path, width: int, height: int, indices, rgb=None, bits: int | None = None) -> Path:
    """An indexed-color PNG. `rgb` is a list of (r, g, b) colors for the palette entries; by default they are grays."""
    im = Image.new("P", (width, height))
    im.putdata(list(indices))
    colors = rgb if rgb is not None else [((i * 16) % 256,) * 3 for i in range(256)]
    flat = [c for rgbt in colors for c in rgbt]
    im.putpalette(flat + [0] * (768 - len(flat)))
    im.save(path, **({"bits": bits} if bits else {}))
    return path


def msgs(errors: ErrorList) -> list[str]:
    return [e.format() for e in errors.errors]


def test_one_tile_bytes_are_plane0_then_plane1(tmp_path):
    # row 0 is 0,1,2,3,0,1,2,3 ; every other row is all 3
    idx = [0, 1, 2, 3, 0, 1, 2, 3] + [3] * 56
    p = write_png(tmp_path / "t.png", 8, 8, idx)
    errs = ErrorList()
    out = png_to_chr(p, tmp_path, errs)
    assert not errs.items
    assert out == bytes([0b01010101] + [0xFF] * 7 + [0b00110011] + [0xFF] * 7)
    assert len(out) == 16


def test_tiles_are_in_row_major_order(tmp_path):
    # a 16x16 picture: Tile (0,0) all 0, (1,0) all 1, (0,1) all 2, (1,1) all 3
    idx = [0] * 8 + [1] * 8
    idx = idx * 8 + ([2] * 8 + [3] * 8) * 8
    p = write_png(tmp_path / "t.png", 16, 16, idx)
    out = png_to_chr(p, tmp_path, ErrorList())
    assert [out[i * 16] for i in range(4)] == [0x00, 0xFF, 0x00, 0xFF]            # plane 0
    assert [out[i * 16 + 8] for i in range(4)] == [0x00, 0x00, 0xFF, 0xFF]        # plane 1


@settings(max_examples=40, deadline=None)
@given(st.integers(1, 4), st.integers(1, 3), st.data())
def test_chr_decodes_pixel_for_pixel_to_the_source(tmp_path_factory, cols, rows, data):
    idx = data.draw(st.lists(st.integers(0, 3), min_size=cols * rows * 64, max_size=cols * rows * 64))
    d = tmp_path_factory.mktemp("png")
    p = write_png(d / "t.png", cols * 8, rows * 8, idx)
    out = png_to_chr(p, d, ErrorList())
    back = decode_chr(out, cols)
    assert (back.width, back.height) == (cols * 8, rows * 8)
    assert list(back.indices) == idx


def test_rgb_change_leaves_the_chr_bytes_unchanged(tmp_path):
    idx = [(x * 3 + y) % 4 for y in range(16) for x in range(16)]
    a = write_png(tmp_path / "a.png", 16, 16, idx)
    inverted = [((255 - i * 40) % 256, (i * 7) % 256, (200 - i) % 256) for i in range(256)]
    b = write_png(tmp_path / "b.png", 16, 16, idx, rgb=inverted)
    assert a.read_bytes() != b.read_bytes()                  # the files differ (the palette inside differs)
    assert png_to_chr(a, tmp_path, ErrorList()) == png_to_chr(b, tmp_path, ErrorList())


def test_a_two_bit_png_reads_by_index(tmp_path):
    idx = [(x + y) % 4 for y in range(8) for x in range(8)]
    p = write_png(tmp_path / "t.png", 8, 8, idx, bits=2)
    img = read_indexed_png(p, tmp_path, ErrorList())
    assert list(img.indices) == idx


def test_the_output_is_the_same_on_a_second_run(tmp_path):
    p = write_png(tmp_path / "t.png", 16, 8, [(x * y) % 4 for y in range(8) for x in range(16)])
    assert png_to_chr(p, tmp_path, ErrorList()) == png_to_chr(p, tmp_path, ErrorList())


def test_too_many_colors_in_a_tile_is_rejected_with_the_tile_position(tmp_path):
    idx = [0] * (16 * 16)
    idx[9 * 16 + 12] = 4                       # pixel (12, 9) lies in Tile column 1, row 1
    p = write_png(tmp_path / "graphics.png", 16, 16, idx)
    errs = ErrorList()
    assert png_to_chr(p, tmp_path, errs) is None
    assert msgs(errs) == ["graphics.png:1: tile[column 1, row 1]: expected pixel color indices 0 to 3, found color index 4 at pixel (12, 9)"]


def test_many_bad_tiles_are_cut_off_after_ten(tmp_path):
    p = write_png(tmp_path / "t.png", 8 * 12, 8, [7] * (96 * 8))
    errs = ErrorList()
    assert png_to_chr(p, tmp_path, errs) is None
    assert len(errs.errors) == 11 and "2 more Tiles" in msgs(errs)[-1]


def test_a_size_that_is_not_a_multiple_of_8_is_rejected(tmp_path):
    p = write_png(tmp_path / "t.png", 12, 8, [0] * 96)
    errs = ErrorList()
    assert png_to_chr(p, tmp_path, errs) is None
    assert msgs(errs) == ["t.png:1: size: expected a width and height that are multiples of 8 pixels, found 12 x 8 pixels"]


def test_more_tiles_than_the_limit_is_rejected(tmp_path):
    p = write_png(tmp_path / "t.png", 24, 8, [0] * 192)
    errs = ErrorList()
    assert png_to_chr(p, tmp_path, errs, max_tiles=2) is None
    assert msgs(errs) == ["t.png:1: size: expected at most 2 Tiles, found 3 Tiles (3 x 1)"]


def test_an_rgb_png_is_rejected(tmp_path):
    Image.new("RGB", (8, 8)).save(tmp_path / "t.png")
    errs = ErrorList()
    assert png_to_chr(tmp_path / "t.png", tmp_path, errs) is None
    assert msgs(errs) == ["t.png:1: color_type: expected an indexed-color PNG (palette type), found mode RGB"]


def test_other_files_are_rejected(tmp_path):
    (tmp_path / "text.png").write_text("not a picture")
    Image.new("P", (8, 8)).save(tmp_path / "pic.gif")
    (tmp_path / "gif.png").write_bytes((tmp_path / "pic.gif").read_bytes())
    for name, found in (("text.png", "data that is not a picture"), ("gif.png", "a GIF file"), ("missing.png", "No such file or directory")):
        errs = ErrorList()
        assert png_to_chr(tmp_path / name, tmp_path, errs) is None
        assert msgs(errs) == [f"{name}:1: file: expected a {'readable ' if name == 'missing.png' else ''}PNG file, found {found}"]


def test_a_cut_off_png_is_rejected(tmp_path):
    p = write_png(tmp_path / "t.png", 64, 64, [1] * 4096)
    p.write_bytes(p.read_bytes()[:-40])
    errs = ErrorList()
    assert png_to_chr(p, tmp_path, errs) is None
    assert len(errs.errors) == 1 and errs.errors[0].file == "t.png"


def test_decode_refuses_a_partial_tile():
    with pytest.raises(ValueError):
        decode_chr(bytes(15), 1)


def test_convert_indices_works_on_an_in_memory_picture():
    out = convert_indices(IndexedImage(8, 8, bytes([3] * 64)), "x.png", ErrorList())
    assert out == bytes([0xFF] * 16)

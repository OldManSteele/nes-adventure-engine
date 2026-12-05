"""PNG to CHR (task 7.3; R3.5, R5.5, R5.11; design 6.6). Task 7.8 reuses `convert_indices` for sprite sheets.

Only the PNG color *index* of a pixel is used. The RGB values of the palette inside the PNG are never read, so changing them
changes nothing in the output (R5.11). A pixel index must be 0 to 3, because a Tile pixel has two bits. The output is the NES
CHR format: 16 bytes per 8x8 Tile, the 8 bytes of bit plane 0 (the low bit of each pixel, one byte per row, leftmost pixel in
bit 7) and then the 8 bytes of bit plane 1 (the high bit). Tiles are written in row-major order of the picture.

A bad PNG is a Config_Error. A PNG file has no lines, so the line is 1, as it is for an unreadable text file (diagnostics.read_text)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .diagnostics import ErrorList, display_path

TILE = 8
BYTES_PER_TILE = 16
MAX_COLOR_INDEX = 3
MAX_TILE_ERRORS = 10        # a wrong picture is reported with its first Tiles, not thousands of lines


@dataclass(frozen=True)
class IndexedImage:
    width: int
    height: int
    indices: bytes          # row-major, one color index per pixel


def read_indexed_png(path: Path, project: Path, errors: ErrorList) -> IndexedImage | None:
    """Read the color index of every pixel of an indexed-color PNG. Any other file or color type is a Config_Error."""
    shown = display_path(path, project)
    try:
        with Image.open(path) as im:
            if im.format != "PNG":
                errors.add_text(shown, 1, "file", "a PNG file", f"a {im.format or 'unknown'} file")
                return None
            if im.mode != "P":
                errors.add_text(shown, 1, "color_type", "an indexed-color PNG (palette type)", f"mode {im.mode}")
                return None
            im.load()
            return IndexedImage(im.width, im.height, im.tobytes())
    except OSError as e:
        if isinstance(e, UnidentifiedImageError):
            errors.add_text(shown, 1, "file", "a PNG file", "data that is not a picture")
        else:
            errors.add_text(shown, 1, "file", "a readable PNG file", e.strerror or str(e) or type(e).__name__)
    except (SyntaxError, ValueError, Image.DecompressionBombError) as e:      # Pillow reports a damaged PNG this way
        errors.add_text(shown, 1, "file", "a valid PNG file", str(e) or type(e).__name__)
    return None


def first_bad_pixel(img: IndexedImage, tile_x: int, tile_y: int) -> tuple[int, int, int] | None:
    """(x, y, index) of the first pixel of the Tile at (tile_x, tile_y) whose index is above 3, row by row, or None."""
    for y in range(tile_y * TILE, tile_y * TILE + TILE):
        row = y * img.width
        for x in range(tile_x * TILE, tile_x * TILE + TILE):
            if img.indices[row + x] > MAX_COLOR_INDEX:
                return x, y, img.indices[row + x]
    return None


def convert_indices(img: IndexedImage, shown: str, errors: ErrorList, *, max_tiles: int | None = None) -> bytes | None:
    """The CHR bytes of a picture (16 per Tile, Tiles in row-major order), or None after one or more Config_Errors.

    Errors: a size that is not a multiple of 8 in both directions, more Tiles than `max_tiles`, and every Tile (the first 10)
    that holds a color index above 3, each named by its Tile column and row and the first pixel found."""
    if img.width == 0 or img.height == 0 or img.width % TILE or img.height % TILE:
        errors.add_text(shown, 1, "size", "a width and height that are multiples of 8 pixels", f"{img.width} x {img.height} pixels")
        return None
    cols, rows = img.width // TILE, img.height // TILE
    if max_tiles is not None and cols * rows > max_tiles:
        errors.add_text(shown, 1, "size", f"at most {max_tiles} Tiles", f"{cols * rows} Tiles ({cols} x {rows})")
        return None
    bad = 0
    for ty in range(rows):
        for tx in range(cols):
            hit = first_bad_pixel(img, tx, ty)
            if hit is None:
                continue
            bad += 1
            if bad <= MAX_TILE_ERRORS:
                x, y, index = hit
                errors.add_text(shown, 1, f"tile[column {tx}, row {ty}]", "pixel color indices 0 to 3",
                                f"color index {index} at pixel ({x}, {y})")
    if bad:
        if bad > MAX_TILE_ERRORS:
            errors.add_text(shown, 1, "tiles", "pixel color indices 0 to 3", f"{bad - MAX_TILE_ERRORS} more Tiles with a color index above 3")
        return None
    out = bytearray()
    for ty in range(rows):
        for tx in range(cols):
            plane0 = bytearray(TILE)
            plane1 = bytearray(TILE)
            for r in range(TILE):
                base = (ty * TILE + r) * img.width + tx * TILE
                for c in range(TILE):
                    v = img.indices[base + c]
                    plane0[r] |= (v & 1) << (7 - c)
                    plane1[r] |= (v >> 1) << (7 - c)
            out += plane0 + plane1
    return bytes(out)


def png_to_chr(path: Path, project: Path, errors: ErrorList, *, max_tiles: int | None = None) -> bytes | None:
    """Read a Tile graphics PNG and convert it. Returns the CHR bytes, or None after Config_Errors."""
    img = read_indexed_png(path, project, errors)
    if img is None:
        return None
    return convert_indices(img, display_path(path, project), errors, max_tiles=max_tiles)


def decode_chr(chr_bytes: bytes, tiles_wide: int) -> IndexedImage:
    """The inverse of `convert_indices`: the picture of the Tiles, `tiles_wide` Tiles per row (used by the tests)."""
    if len(chr_bytes) % BYTES_PER_TILE or tiles_wide < 1:
        raise ValueError("CHR data is a whole number of 16-byte Tiles")
    n = len(chr_bytes) // BYTES_PER_TILE
    rows = -(-n // tiles_wide)
    width, height = tiles_wide * TILE, rows * TILE
    pix = bytearray(width * height)
    for t in range(n):
        tx, ty = t % tiles_wide, t // tiles_wide
        tile = chr_bytes[t * BYTES_PER_TILE:(t + 1) * BYTES_PER_TILE]
        for r in range(TILE):
            for c in range(TILE):
                bit = 7 - c
                pix[(ty * TILE + r) * width + tx * TILE + c] = ((tile[r] >> bit) & 1) | (((tile[r + TILE] >> bit) & 1) << 1)
    return IndexedImage(width, height, bytes(pix))

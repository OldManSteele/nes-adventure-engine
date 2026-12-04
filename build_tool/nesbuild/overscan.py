"""Overscan test ROM (task 13.7 preview; R49.19, R49.20; docs/spec-proposals/overscan-safe-area.md).
A static full-screen ruler for measuring how many pixel rows and columns a television hides. The picture is generated here:
a 256 x 240 bitmap of 2-bit pixels is cut into 8 x 8 Tiles, de-duplicated (Tile 0 is blank), and written as a CHR image and a
nametable. engine/src/overscan.s only copies them to the PPU and turns the background on. The ROM shares nothing with the spike
and demo ROMs except header.s and the linker configuration, so those two stay byte-identical.
Pixel colours: 0 backdrop (black), 1 white (the ruler frames and most labels), 2 yellow (the 'bad case' margins), 3 cyan (Nintendo's title-safe area).
"""
from __future__ import annotations
import re
from pathlib import Path
from .spike import BuildError, ENGINE, SpikeOutput, _run, cc65_home   # noqa: F401  (cc65_home: kept for symmetry with build_spike)
from .tools import check_tools, format_report

WIDTH, HEIGHT = 256, 240
FRAME_INSETS = list(range(0, 33, 2))            # 17 frames, one pixel wide, 0 to 32 pixels from the edge
LABEL_INSETS = list(range(0, 33, 4))            # a label every 4 pixels, on each of the four sides
BAD_CASE = {"L": 8, "R": 8, "T": 16, "B": 11}   # pixels some televisions hide (nesdev 'Overscan'): left 8, right 8, top 16, bottom 11
TITLE_SAFE = {"L": 16, "R": 16, "T": 24, "B": 24}   # Nintendo's title-safe area, 224 x 192
WHITE, YELLOW, CYAN = 1, 2, 3
PALETTE = [0x0F, 0x30, 0x28, 0x2C]              # black, white, yellow, cyan (NES colours); the same four entries in every background palette
GLYPH_W, PITCH, GLYPH_H = 5, 6, 7
TEXT_LINES = [                                  # (text, colour); at most 18 characters of 8 pixels, one Tile each, so the block stays between the side labels
    ("READ THE FIRST", WHITE), ("FULL FRAME ON", WHITE), ("EACH SIDE", WHITE), ("", WHITE),
    ("LABEL N MEANS", WHITE), ("N PIXELS HIDDEN", WHITE), ("", WHITE),
    ("T TOP  B BOTTOM", WHITE), ("L LEFT  R RIGHT", WHITE), ("", WHITE),
    ("YELLOW BAD CASE", YELLOW), ("L8 R8 T16 B11", YELLOW), ("", WHITE),
    ("CYAN TITLE SAFE", CYAN), ("L16 R16 T24 B24", CYAN),
]
SIDE_LETTERS = {"T": (120, 48), "B": (120, 184), "L": (48, 116), "R": (200, 116)}   # one letter per side at its middle, on the Tile grid, inside the labels
TEXT_TOP, TEXT_PITCH_Y, TEXT_PITCH_X = 56, 8, 8   # on the Tile grid: every character is one Tile
Bitmap = list[bytearray]


def font_glyphs() -> dict[str, list[int]]:
    """Digits and capital letters of the demo font (engine/src/demo_font.inc): each glyph is seven rows of five bits."""
    text = (ENGINE / "src" / "demo_font.inc").read_text()
    body = text.split("demo_font_tiles:", 1)[1]
    tiles: list[list[int] | None] = []
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("GLYPH"):
            rows = [int(r, 2) for r in re.findall(r"%([01]{5})", line)]
            tiles.append(rows)
        elif line.startswith("BLANK_GLYPH"):
            tiles.append(None)
    digit = int(re.search(r"DEMO_TILE_DIGIT\s*=\s*\$([0-9A-Fa-f]+)", text).group(1), 16)
    letter = int(re.search(r"DEMO_TILE_LETTER\s*=\s*\$([0-9A-Fa-f]+)", text).group(1), 16)
    base = 0x10                                  # the first Tile of demo_font_tiles
    out: dict[str, list[int]] = {}
    for i, ch in enumerate("0123456789"):
        out[ch] = tiles[digit - base + i]
    for i in range(26):
        out[chr(ord("A") + i)] = tiles[letter - base + i]
    return out


def _new_bitmap() -> Bitmap:
    return [bytearray(WIDTH) for _ in range(HEIGHT)]


def _rect(bm: Bitmap, x0: int, y0: int, x1: int, y1: int, colour: int) -> None:
    for x in range(x0, x1 + 1):
        bm[y0][x] = colour
        bm[y1][x] = colour
    for y in range(y0, y1 + 1):
        bm[y][x0] = colour
        bm[y][x1] = colour


def _text(bm: Bitmap, glyphs: dict[str, list[int]], text: str, x: int, y: int, colour: int, pitch: int = PITCH) -> None:
    for i, ch in enumerate(text):
        rows = glyphs.get(ch)
        if rows is None:
            continue                             # a space
        for r, bits in enumerate(rows):
            for c in range(GLYPH_W):
                if bits >> (GLYPH_W - 1 - c) & 1:
                    bm[y + r][x + i * pitch + c] = colour


def text_width(text: str) -> int:
    return len(text) * PITCH - 1


def label_colour(side: str, inset: int) -> int:
    if BAD_CASE[side] == inset:
        return YELLOW
    if TITLE_SAFE[side] == inset:
        return CYAN
    return WHITE


def label_slots() -> list[tuple[str, int, int, int, int]]:
    """(side, inset, x, y, colour) of every label. A label sits just inside its frame line, near the middle of the side; the labels of
    one side are staggered along it (20 pixels apart across the top and bottom, 18 down the sides) so that none overlaps another."""
    slots = []
    for i, n in enumerate(LABEL_INSETS):
        for side in "TBLR":
            w = text_width(str(n))
            if side == "T":
                x, y = 36 + 20 * i, n + 2
            elif side == "B":
                x, y = 36 + 20 * i, HEIGHT - 1 - n - 2 - (GLYPH_H - 1)
            elif side == "L":
                x, y = n + 2, 44 + 18 * i
            else:
                x, y = WIDTH - 1 - n - 2 - (w - 1), 44 + 18 * i
            slots.append((side, n, x, y, label_colour(side, n)))
    # the bad-case bottom margin (11) is not a multiple of 4: one extra label, in the slot after the last bottom label
    n = BAD_CASE["B"]
    slots.append(("B", n, 36 + 20 * len(LABEL_INSETS), HEIGHT - 1 - n - 2 - (GLYPH_H - 1), YELLOW))
    return slots


def make_bitmap() -> Bitmap:
    """The intended picture, 240 rows of 256 pixels with values 0 to 3."""
    glyphs = font_glyphs()
    bm = _new_bitmap()
    for n in FRAME_INSETS:
        _rect(bm, n, n, WIDTH - 1 - n, HEIGHT - 1 - n, WHITE)
    # the reference rectangles replace the white frame line where they coincide
    _rect(bm, BAD_CASE["L"], BAD_CASE["T"], WIDTH - 1 - BAD_CASE["R"], HEIGHT - 1 - BAD_CASE["B"], YELLOW)
    _rect(bm, TITLE_SAFE["L"], TITLE_SAFE["T"], WIDTH - 1 - TITLE_SAFE["R"], HEIGHT - 1 - TITLE_SAFE["B"], CYAN)
    slots = label_slots()
    for side, n, x, y, _ in slots:               # clear a one-pixel margin round every label first, so the glyphs are readable
        w = text_width(str(n))
        for yy in range(y - 1, y + GLYPH_H + 1):
            for xx in range(x - 1, x + w + 1):
                bm[yy][xx] = 0
    for side, n, x, y, colour in slots:
        _text(bm, glyphs, str(n), x, y, colour)
    for ch, (x, y) in SIDE_LETTERS.items():
        _text(bm, glyphs, ch, x, y, WHITE)
    for k, (line, colour) in enumerate(TEXT_LINES):
        if line:
            _text(bm, glyphs, line, (WIDTH // 8 - len(line)) // 2 * 8, TEXT_TOP + k * TEXT_PITCH_Y, colour, TEXT_PITCH_X)
    return bm


def bitmap_to_tiles(bm: Bitmap) -> tuple[list[bytes], bytes]:
    """Cut the bitmap into 8 x 8 Tiles. Returns (unique Tiles of 16 bytes each, Tile 0 blank; the 960 nametable bytes)."""
    tiles: list[bytes] = [bytes(16)]
    index = {tiles[0]: 0}
    names = bytearray()
    for ty in range(HEIGHT // 8):
        for tx in range(WIDTH // 8):
            plane0, plane1 = bytearray(), bytearray()
            for r in range(8):
                p0 = p1 = 0
                for c in range(8):
                    v = bm[ty * 8 + r][tx * 8 + c]
                    p0 = p0 << 1 | (v & 1)
                    p1 = p1 << 1 | (v >> 1)
                plane0.append(p0)
                plane1.append(p1)
            tile = bytes(plane0 + plane1)
            if tile not in index:
                index[tile] = len(tiles)
                tiles.append(tile)
            names.append(index[tile])
    if len(tiles) > 256:
        raise BuildError("overscan", f"{len(tiles)} unique Tiles do not fit one pattern table (256); simplify the labels")
    return tiles, bytes(names)


def tiles_to_bitmap(chr_data: bytes, names: bytes) -> Bitmap:
    """Decode a pattern table and a nametable (960 bytes) back to a bitmap, as the PPU draws them."""
    bm = _new_bitmap()
    for pos, t in enumerate(names[:960]):
        ty, tx = divmod(pos, 32)
        base = t * 16
        for r in range(8):
            p0, p1 = chr_data[base + r], chr_data[base + 8 + r]
            for c in range(8):
                bm[ty * 8 + r][tx * 8 + c] = (p0 >> (7 - c) & 1) | (p1 >> (7 - c) & 1) << 1
    return bm


def overscan_assets(out_dir: Path) -> tuple[Path, Path]:
    """Write chr.bin (256 Tiles, 4,096 bytes), nametable.bin (1,024 bytes: 960 names, 64 attribute bytes = palette 0) and palette.bin."""
    tiles, names = bitmap_to_tiles(make_bitmap())
    chr_data = b"".join(tiles).ljust(4096, b"\x00")
    chr_path, nt_path = out_dir / "overscan_chr.bin", out_dir / "overscan_nt.bin"
    chr_path.write_bytes(chr_data)
    nt_path.write_bytes(names + bytes(64))
    (out_dir / "overscan_pal.bin").write_bytes(bytes(PALETTE * 8))
    return chr_path, nt_path


def build_overscan(out_dir: Path) -> SpikeOutput:
    """Build overscan.nes, overscan.map and overscan.lbl in `out_dir`: header.s and overscan.s with the spike linker configuration."""
    statuses = check_tools()
    bad = [s for s in statuses if not s.ok]
    if bad:
        raise BuildError("toolchain", "tool version mismatch:\n" + format_report(statuses))
    out_dir = Path(out_dir).resolve()
    obj_dir = out_dir / "obj"
    obj_dir.mkdir(parents=True, exist_ok=True)
    overscan_assets(obj_dir)
    for name in ("header", "overscan"):
        _run(f"assemble {name}.s", ["ca65", "-t", "nes", "-I", str(ENGINE / "src"), "--bin-include-dir", str(obj_dir),
                                    "-o", str(obj_dir / f"{name}.o"), str(ENGINE / "src" / f"{name}.s")], out_dir)
    rom, map_file, labels = out_dir / "overscan.nes", out_dir / "overscan.map", out_dir / "overscan.lbl"
    _run("link", ["ld65", "-C", str(ENGINE / "cfg" / "mmc3_spike.cfg"), "-o", str(rom), "-m", str(map_file), "-Ln", str(labels),
                  str(obj_dir / "header.o"), str(obj_dir / "overscan.o")], out_dir)
    return SpikeOutput(rom, map_file, labels)

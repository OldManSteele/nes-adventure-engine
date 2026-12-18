"""Overscan test ROM (R49.19): host checks, no emulator. The ROM is built by `nesbuild build-overscan`; the picture is generated
in build_tool/nesbuild/overscan.py. Checked here: the build is deterministic, the header equals the demo's, the frames are at the
intended insets, the Tiles in the ROM decode back to the intended bitmap, and the spike and demo ROM sources are untouched by it."""
import hashlib
import re
import pytest
from nesbuild import overscan as ov
from nesbuild.cli import main
from nesbuild.spike import ENGINE, build_spike

PRG_BYTES, CHR_BYTES = 4 * 16384, 8192


@pytest.fixture(scope="module")
def rom_dirs(tmp_path_factory):
    a, b = tmp_path_factory.mktemp("os1"), tmp_path_factory.mktemp("os2")
    assert main(["build-overscan", "--out", str(a)]) == 0
    assert main(["build-overscan", "--out", str(b)]) == 0
    return a, b


def test_build_writes_rom_map_and_labels_and_is_deterministic(rom_dirs):
    a, b = rom_dirs
    for name in ("overscan.nes", "overscan.map", "overscan.lbl"):
        assert (a / name).is_file(), name
    assert hashlib.sha256((a / "overscan.nes").read_bytes()).hexdigest() == hashlib.sha256((b / "overscan.nes").read_bytes()).hexdigest()


def test_header_is_the_demos_header(rom_dirs, tmp_path):
    rom = (rom_dirs[0] / "overscan.nes").read_bytes()
    demo = build_spike(tmp_path, demo=True).rom.read_bytes()
    assert rom[:16] == demo[:16]
    assert rom[:4] == b"NES\x1a" and rom[4] == 4 and rom[5] == 1                  # 64 KB PRG, 8 KB CHR
    assert (rom[6] >> 4) | (rom[7] & 0xF0) == 4 and rom[6] & 2 and rom[8] == 1   # mapper 4, battery bit and 8 KB PRG-RAM (task 13A.4)
    assert len(rom) == len(demo) == 16 + PRG_BYTES + CHR_BYTES


def test_rom_tiles_and_nametable_decode_to_the_intended_bitmap(rom_dirs):
    rom = (rom_dirs[0] / "overscan.nes").read_bytes()
    chr_data = rom[16 + PRG_BYTES:]
    labels = dict((m.group(2), int(m.group(1), 16)) for m in re.finditer(r"al ([0-9A-F]+) \.(\S+)", (rom_dirs[0] / "overscan.lbl").read_text()))
    off = 16 + 7 * 8192 + labels["nametable"] - 0xE000                              # the nametable is in the fixed bank at $E000
    names = rom[off:off + 960]
    assert rom[off + 960:off + 1024] == bytes(64)                                   # attribute table: palette 0 everywhere
    pal = labels["palette"] - 0xE000 + 16 + 7 * 8192
    assert list(rom[pal:pal + 4]) == ov.PALETTE and list(rom[pal + 16:pal + 20]) == ov.PALETTE
    assert ov.tiles_to_bitmap(chr_data, names) == ov.make_bitmap()


def test_unique_tiles_fit_one_pattern_table():
    tiles, names = ov.bitmap_to_tiles(ov.make_bitmap())
    assert len(tiles) <= 256 and tiles[0] == bytes(16) and len(names) == 960


def test_frames_are_at_the_intended_insets():
    bm = ov.make_bitmap()
    # Column 110 and row 108 cross no label and no text: each frame line shows once on each side.
    n_set = set(ov.FRAME_INSETS)
    assert len(ov.FRAME_INSETS) == 17 and ov.FRAME_INSETS[0] == 0 and ov.FRAME_INSETS[-1] == 32
    assert {y for y in range(0, 40) if bm[y][110]} == n_set                                    # top: y = n
    assert {239 - y for y in range(200, 240) if bm[y][110]} == n_set | {ov.BAD_CASE["B"]}      # bottom: y = 239 - n, plus the bad-case line
    assert {x for x in range(0, 40) if bm[108][x]} == n_set                                    # left: x = n
    assert {255 - x for x in range(216, 256) if bm[108][x]} == n_set                           # right: x = 255 - n
    assert bm[0][100] == ov.WHITE and bm[2][100] == ov.WHITE and bm[4][100] == ov.WHITE and bm[3][100] == 0


def test_bad_case_and_title_safe_lines():
    bm = ov.make_bitmap()
    assert bm[108][8] == ov.YELLOW and bm[108][247] == ov.YELLOW       # left 8, right 8
    assert bm[108][16] == ov.CYAN and bm[108][239] == ov.CYAN          # title-safe 16 (left, right)
    assert bm[16][110] == ov.YELLOW and bm[239 - 11][110] == ov.YELLOW  # top 16, bottom 11
    assert bm[24][110] == ov.CYAN and bm[239 - 24][110] == ov.CYAN      # title-safe 24 (top, bottom)
    assert bm[8][110] == ov.WHITE and bm[239 - 8][110] == ov.WHITE      # an ordinary frame stays white


def test_every_label_slot_is_inside_the_picture_and_free_of_the_others():
    slots = ov.label_slots()
    assert len(slots) == 4 * len(ov.LABEL_INSETS) + 1
    boxes = []
    for side, n, x, y, _ in slots:
        w = ov.text_width(str(n))
        box = (x - 1, y - 1, x + w, y + ov.GLYPH_H)
        assert box[0] >= 0 and box[1] >= 0 and box[2] < 256 and box[3] < 240, (side, n)
        for o in boxes:
            assert box[2] < o[0] or o[2] < box[0] or box[3] < o[1] or o[3] < box[1], (side, n)
        boxes.append(box)


def test_text_is_inside_the_title_safe_area():
    assert ov.TEXT_TOP >= 24 and ov.TEXT_TOP + len(ov.TEXT_LINES) * ov.TEXT_PITCH_Y <= 216
    for line, _ in ov.TEXT_LINES:
        assert (256 - len(line) * 8) // 2 >= 16 and len(line) <= 18


def test_spike_and_demo_sources_do_not_mention_the_overscan_rom():
    for name in ("main.c", "demo.c", "crt0.s", "chr.s", "header.s"):
        assert "overscan" not in (ENGINE / "src" / name).read_text().lower(), name

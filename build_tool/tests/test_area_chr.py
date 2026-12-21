"""Task 13.8 part B: each Area's CHR tables start on a 2 KB boundary and `area_chr_table` (4 bytes per Area since task 13A.13: the background R0 bank, the sprite window base, the frame count and `frame_time`) is made from the placement. Host only."""
from __future__ import annotations
import hashlib
import io
import re
import shutil
import pytest
import yaml
from nesbuild.banks import Plan, Table, pack
from nesbuild.build import build_project
from nesbuild.diagnostics import ErrorList
from nesbuild.tools import REPO_ROOT
from test_chrconv import write_png
TEMPLATE = REPO_ROOT / "games" / "template"
PLAN = Plan(prg_banks=8, reserved_banks=(0,), fixed_code_bytes=4096, chr_base=0x2000)
AREA1 = {"name": "Canyon", "tileset": "graphics/tiles2.png", "backdrop": 23,
         "background_palettes": [[38, 55, 7], [6, 22, 40], [48, 16, 1]], "sprite_palettes": [[22, 39, 48], [39, 55, 48], [26, 42, 48], [18, 33, 48]],
         "music": "theme", "rooms": ["hub"]}
def tables(sizes, sprites=True):
    out = []
    for i, n in enumerate(sizes):
        out.append(Table(f"area{i}_chr", bytes([i + 1]) * (16 * n), "chr", "config/areas.yaml"))
        if sprites:
            out.append(Table(f"area{i}_sprite_chr", bytes(3072), "chr", "config/areas.yaml"))
    out.append(Table("area_chr_table", bytes([0, 0, 1, 0] * len(sizes)), "fixed", "config/areas.yaml"))
    return out
def expected(sizes, sprites=True):
    """An independent computation: walk the 1 KB units by hand."""
    unit, row = 8, []
    for n in sizes:
        if unit % 2:
            unit += 1
        bg = unit
        unit += -(-(16 * n) // 1024)
        sp = 0
        if sprites:
            sp = unit
            unit += 3
        row += [bg, sp, 1, 0]
    return bytes(row)
@pytest.mark.parametrize("n", [1, 64, 65, 128, 129, 256])
@pytest.mark.parametrize("sprites", [True, False])
def test_the_table_matches_an_independent_placement_for_every_boundary_size(n, sprites):
    for sizes in ([n], [n, 1], [1, n], [n, n], [n, 64, n]):
        errors = ErrorList()
        result = pack(tables(sizes, sprites), PLAN, errors)
        assert not errors.items
        assert result.area_chr_table == expected(sizes, sprites)
        for i in range(len(sizes)):
            p = result.find(f"area{i}_chr")
            assert p.address % 2048 == 0 and p.bank % 2 == 0
def test_area_zero_is_bank_8_so_r1_is_10_and_a_small_tileset_keeps_the_old_stride():
    result = pack(tables([6, 6, 6]), PLAN, ErrorList())
    assert result.area_chr_table == bytes([8, 9, 1, 0, 12, 13, 1, 0, 16, 17, 1, 0])
    assert [result.find(f"area{i}_chr").address for i in range(3)] == [0x2000, 0x3000, 0x4000]
def test_the_table_is_placed_in_the_fixed_bank_and_has_four_bytes_per_area():
    result = pack(tables([3, 3]), PLAN, ErrorList())
    p = result.find("area_chr_table")
    assert p.size == 8 and p.bank == PLAN.fixed_bank
def test_a_project_without_area_chr_tables_has_no_table():
    result = pack([Table("metatile_table", bytes(8), "fixed", "x")], PLAN, ErrorList())
    assert result.area_chr_table == b""
def two_area_project(tmp_path, tiles1, tiles0=1):
    game = tmp_path / "game"
    shutil.copytree(TEMPLATE, game)
    areas = yaml.safe_load((game / "config" / "areas.yaml").read_text())
    first = areas["areas"][0]
    first.pop("tile_animation", None)                  # task 14.1: the template's Meadow animates Tiles 128 to 255 and needs a tileset of more than 128 Tiles; these tests choose the tileset size
    first["rooms"] = [r for r in first["rooms"] if r != "hub"]
    second = dict(AREA1)
    second["rooms"] = ["hub"]
    areas["areas"] = [first, second]
    (game / "config" / "areas.yaml").write_text(yaml.safe_dump(areas))
    text = (game / "config" / "text.yaml").read_text()
    (game / "config" / "text.yaml").write_text(text.replace("  Meadow: MEADOW", "  Meadow: MEADOW\n  Canyon: CANYON"))
    for name, n in (("tiles2.png", tiles1), ("tiles.png", tiles0)):
        cols = min(n, 16)
        rows = -(-n // cols)
        idx = []
        for y in range(rows * 8):
            for x in range(cols * 8):
                t = (y // 8) * cols + x // 8
                idx.append((t + x + y) % 4 if t < n else 0)
        write_png(game / "graphics" / name, cols * 8, rows * 8, idx)
    return game
def build(game, out):
    assert build_project(game, out, world=True, out=io.StringIO(), err=io.StringIO()) == 0
    return next(out.iterdir())
def chr_map(d):
    return {m.group(1): int(m.group(2), 16) // 1024 for m in re.finditer(r"^table (\S+) CHR\d+ \$([0-9A-F]+) \d+$", (d / "tables.map").read_text(), re.M)}
@pytest.mark.parametrize("tiles", [1, 64, 65, 128, 129])
def test_a_two_area_project_builds_and_the_table_follows_the_map(tmp_path, tiles):
    game = two_area_project(tmp_path, 1, tiles)        # a big first tileset pushes Area 1 to an odd 1 KB unit without the alignment
    d = build(game, tmp_path / "o")
    banks = chr_map(d)
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    assert table == bytes([banks["area0_chr"], banks.get("area0_sprite_chr", 0), 1, 0, banks["area1_chr"], banks.get("area1_sprite_chr", 0), 1, 0])
    assert table[0] == 8 and table[4] % 2 == 0
    assert (d / "template-world.nes").stat().st_size > 0
def test_a_tileset_over_1_kb_with_two_areas_gives_the_second_area_an_even_bank(tmp_path):
    d = build(two_area_project(tmp_path, 1, 65), tmp_path / "o")
    table = (d / "data" / "area_chr_table.bin").read_bytes()
    assert table[4] == 14 and table[4] % 2 == 0          # area0_chr 1,040 bytes at unit 8, its sprite table at 10 to 13, area1_chr would be 13 (odd) without the alignment
def test_two_builds_are_byte_identical(tmp_path):
    game = two_area_project(tmp_path, 70, 65)
    a, b = build(game, tmp_path / "a"), build(game, tmp_path / "b")
    assert hashlib.sha256((a / "template-world.nes").read_bytes()).digest() == hashlib.sha256((b / "template-world.nes").read_bytes()).digest()
    assert (a / "data" / "area_chr_table.bin").read_bytes() == (b / "data" / "area_chr_table.bin").read_bytes()

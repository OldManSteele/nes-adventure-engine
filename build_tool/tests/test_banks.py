"""Task 7.4, steps 2 and 3: the bank packer, its overflow errors, the map file and the symbol file (R5.8, R5.9, R6.7, R6.18, R6.24).
Fast; no emulator."""
from __future__ import annotations

import random
import re
from pathlib import Path

import pytest
from hypothesis import given, settings, strategies as st

from nesbuild.banks import (BANK_SIZE, CHR_ALIGN, DATA_BASE, FIXED_BASE, Plan, Table, format_map, format_symbols, pack, parse_map,
                            symbol_name, tables_from_pipeline, write_map, write_symbols)
from nesbuild.build import BuildContext, stage_load
from nesbuild.diagnostics import ErrorList
from nesbuild.flags import assign_flags, minibosses_with_reward
from nesbuild.palettes import areas_from_models
from nesbuild.rooms import build_rooms
from nesbuild.schema import load_schemas
from nesbuild.validate import config_stem
from test_flags import fixture_project
from test_rooms import make_project

SMALL = Plan(prg_banks=8, reserved_banks=(0,), fixed_code_bytes=4096)          # data banks 1 to 5, fixed bank 6


def room(i: int, size: int) -> Table:
    return Table(f"room.r{i}", bytes([i]) * size, "room", f"maps/r{i}.json", i)


def run(tables, plan=SMALL):
    errors = ErrorList()
    result = pack(tables, plan, errors)
    return result, errors


def test_rooms_go_first_fit_in_room_index_order_and_a_small_room_fills_an_earlier_bank():
    result, errors = run([room(0, 5000), room(1, 5000), room(2, 3000), room(3, 3192), room(4, 300)])
    assert not errors.items
    got = {p.name: (p.bank, p.address) for p in result.placed if p.name.startswith("room.")}
    assert got == {"room.r0": (1, DATA_BASE), "room.r1": (2, DATA_BASE),
                   "room.r2": (1, DATA_BASE + 5000),         # fits behind r0 in bank 1
                   "room.r3": (2, DATA_BASE + 5000),         # exactly fills bank 2
                   "room.r4": (3, DATA_BASE)}                # banks 1 and 2 are full
    assert result.used[1] == 8000 and result.used[2] == BANK_SIZE


def test_room_dir_holds_bank_and_address_of_each_room_in_room_index_order():
    result, _ = run([room(1, 10), room(0, 20)])
    assert result.room_dir == bytes([1, 0x00, 0xA0, 1, 20, 0xA0])
    p = result.find("room_dir")
    assert (p.bank, p.address, p.size) == (6, FIXED_BASE + 4096, 6)


def test_fixed_tables_follow_the_code_and_chr_tables_start_on_a_1k_boundary():
    result, errors = run([Table("metatile_table", bytes(1280), "fixed", "config/metatiles.yaml"), Table("area_table", bytes(56), "fixed", "config/areas.yaml"),
                          Table("b_chr", bytes(5000), "chr", "x"), Table("a_chr", bytes(100), "chr", "x")])
    assert not errors.items
    assert (result.find("area_table").address, result.find("metatile_table").address) == (FIXED_BASE + 4096, FIXED_BASE + 4096 + 56)
    assert (result.find("a_chr").bank, result.find("a_chr").address) == (0, 0)
    assert (result.find("b_chr").bank, result.find("b_chr").address) == (1, CHR_ALIGN)
    assert result.chr_used == CHR_ALIGN + 5000


def test_a_room_too_large_for_a_bank_is_a_config_error_with_the_sizes():
    result, errors = run([room(0, BANK_SIZE + 10)])
    assert result is None
    assert errors.errors[0].format() == ("maps/r0.json:1: table room.r0: expected at most 8192 bytes (one PRG bank, a table never spans two banks), "
                                         "found 8202 bytes, 10 bytes over capacity")


def test_running_out_of_data_banks_names_the_table_the_bank_and_the_bytes_over():
    tables = [room(i, 8000) for i in range(5)] + [room(5, 190)]                  # five banks of 8,000, 192 free each
    _, errors = run(tables)
    assert errors.errors == []
    result, errors = run(tables + [room(6, 193)])
    assert result is None and len(errors.errors) == 1
    text = errors.errors[0].format()
    assert "table room.r6: expected 193 bytes to fit in one of the 5 data banks (PRG 1, 2, 3, 4, 5)" in text
    assert "PRG2 (the data bank with the most room) has 192 bytes free, 1 bytes over capacity" in text


def test_every_table_that_does_not_fit_is_reported_and_no_table_is_dropped_silently():
    tables = [Table("metatile_table", bytes(5000), "fixed", "config/metatiles.yaml"), Table("area_table", bytes(10), "fixed", "config/areas.yaml"),
              Table("big_chr", bytes(200 * 1024), "chr", "graphics/t.png")]
    result, errors = run(tables, Plan(prg_banks=8, reserved_banks=(0,), fixed_code_bytes=4096, chr_bytes=128 * 1024))
    assert result is None
    texts = [e.format() for e in errors.errors]
    assert any("table metatile_table" in t and "PRG6 (the $C000 bank after 4096 bytes of code) has 4086 bytes free, 914 bytes over capacity" in t for t in texts)
    assert any("table big_chr" in t and "CHR-ROM has 131072 bytes free, 73728 bytes over capacity" in t for t in texts)
    assert len(texts) == 2


def test_the_output_does_not_depend_on_the_order_of_the_input_list():
    tables = [room(i, 1000 + 700 * i) for i in range(6)] + [Table("z", bytes(300), "data", "x"), Table("a", bytes(200), "data", "x"),
                                                           Table("m", bytes(50), "fixed", "x"), Table("c1", bytes(10), "chr", "x")]
    first, _ = run(tables)
    shuffled = list(tables)
    random.Random(7).shuffle(shuffled)
    again, _ = run(shuffled)
    assert first == again and format_map(first) == format_map(again)
    assert first.find("a").address < first.find("z").address or first.find("a").bank < first.find("z").bank      # data tables by name, after the Rooms


@given(st.lists(st.integers(1, BANK_SIZE), min_size=1, max_size=12), st.integers(0, 2**16))
@settings(max_examples=60, deadline=None)
def test_placements_stay_inside_their_bank_and_never_overlap(sizes, seed):
    tables = [room(i, s) for i, s in enumerate(sizes)]
    shuffled = list(tables)
    random.Random(seed).shuffle(shuffled)
    result, errors = run(shuffled, Plan(prg_banks=32, reserved_banks=(), fixed_code_bytes=0))
    assert result is not None and not errors.items
    spans = sorted((p.bank, p.address, p.address + p.size) for p in result.placed if p.name.startswith("room."))
    for (b1, a1, e1), (b2, a2, e2) in zip(spans, spans[1:]):
        assert b1 != b2 or e1 <= a2
    assert all(a >= DATA_BASE and e <= DATA_BASE + BANK_SIZE for _b, a, e in spans)
    first_fit_banks = [p.bank for p in sorted((p for p in result.placed if p.name.startswith("room.")), key=lambda p: int(p.name[6:]))]
    free: dict[int, int] = {}
    for size, bank in zip(sizes, first_fit_banks):                      # re-check first-fit against a plain model
        expected = next(b for b in range(30) if free.get(b, BANK_SIZE) >= size)
        assert bank == expected
        free[bank] = free.get(bank, BANK_SIZE) - size


def test_plan_rejects_a_bank_count_that_is_not_an_mmc3_size():
    with pytest.raises(ValueError):
        Plan(prg_banks=6)
    with pytest.raises(ValueError):
        Plan(prg_banks=64)


# ------------------------------------------------------------------------------------------------ map and symbol files

def test_map_file_lists_each_table_with_bank_address_and_size_and_the_flags():
    result, _ = run([room(0, 100), Table("metatile_table", bytes(1280), "fixed", "x"), Table("a_chr", bytes(16), "chr", "x")])
    text = format_map(result)
    parsed = parse_map(text)
    assert parsed["tables"]["room.r0"] == ("PRG1", 0xA000, 100)
    assert parsed["tables"]["metatile_table"] == ("PRG6", FIXED_BASE + 4096 + 3, 1280)
    assert parsed["tables"]["room_dir"] == ("PRG6", FIXED_BASE + 4096, 3)
    assert parsed["tables"]["a_chr"] == ("CHR0", 0, 16)
    assert parsed["banks"]["PRG1"] == 100 and parsed["banks"]["CHR"] == 16
    assert text.endswith("\n") and "/Users" not in text


def test_symbol_file_uses_the_ld65_label_format_and_the_harness_reader_reads_it(tmp_path):
    result, _ = run([room(0, 100), Table("metatile_table", bytes(1280), "fixed", "x")])
    errors = ErrorList()
    path = tmp_path / "game.lbl"
    assert write_symbols(path, result, errors) and not errors.items
    assert path.read_text() == ("al 00D003 .metatile_table\nal 000006 .metatile_table_bank\nal 00D000 .room_dir\nal 000006 .room_dir_bank\n"
                                "al 00A000 .room_r0\nal 000001 .room_r0_bank\n")
    lines = path.read_text().splitlines()
    assert lines == sorted(lines, key=lambda l: l.split(".", 1)[1])
    assert all(re.fullmatch(r"al [0-9A-F]{6} \.[A-Za-z0-9_]+", l) for l in lines)
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "test_harness"))
    from harness.symbols import load_symbols
    symbols = load_symbols(path)
    assert symbols["room_r0"] == 0xA000 and symbols["room_r0_bank"] == 1 and symbols["metatile_table"] == FIXED_BASE + 4096 + 3


def test_two_tables_with_one_label_are_a_config_error():
    result, _ = run([Table("room.a-b", b"x", "data", "maps/a-b.json"), Table("room.a_b", b"y", "data", "maps/a_b.json")])
    errors = ErrorList()
    assert format_symbols(result, errors) is None
    assert "label room_a_b is used once" in errors.errors[0].format()
    assert symbol_name("room.a-b") == "room_a_b"


# ------------------------------------------------------------------------------------------------ the whole chain on a project

def build_everything(project: Path, tmp: Path, reverse: bool = False):
    ctx = BuildContext(project=project.resolve(), out_dir=tmp / "out")
    stage_load(ctx)
    stems = {n: config_stem(n, load_schemas()) for n in ctx.models}
    rooms = dict(reversed(list(ctx.rooms.items()))) if reverse else dict(ctx.rooms)
    errors = ErrorList()
    data = build_rooms(ctx.models, stems, rooms, errors)
    assert data is not None, [e.format() for e in errors.items]
    order = sorted(data.room_index, key=data.room_index.get)
    flags = assign_flags(rooms, order, errors, minibosses_with_reward(ctx.config))
    tables = tables_from_pipeline(data, areas_from_models(ctx.models))
    if reverse:
        tables.reverse()
    result = pack(tables, Plan(), errors)
    assert result is not None and flags is not None, [e.format() for e in errors.items]
    return format_map(result, flags), format_symbols(result), result


def test_fixture_project_packs_and_the_map_does_not_depend_on_the_order_of_files(tmp_path):
    map_a, sym_a, result = build_everything(make_project(tmp_path, name="a"), tmp_path)
    map_b, sym_b, _ = build_everything(make_project(tmp_path, swap=True, name="b"), tmp_path, reverse=True)
    assert map_a == map_b and sym_a == sym_b
    parsed = parse_map(map_a)
    assert parsed["tables"]["room.start"][0] == "PRG8" and parsed["tables"]["room.hall"][0] == "PRG8"      # banks 0 to 7 are reserved
    assert parsed["tables"]["room.hall"][1] == parsed["tables"]["room.start"][1] + parsed["tables"]["room.start"][2]
    assert parsed["tables"]["metatile_table"][2] == 1280 and parsed["tables"]["area_table"][2] == 28 * 1      # the fixture has one Area
    assert result.room_dir[:3] == bytes([8, 0x00, 0xA0])


def test_map_of_a_project_with_items_and_a_boss_carries_the_flag_and_defeated_lines(tmp_path):
    map_text, _, _ = build_everything(fixture_project(tmp_path, "f1"), tmp_path)
    parsed = parse_map(map_text)
    assert [(i, kind, f["name"]) for i, kind, f in parsed["flags"]] == [(0, "Item", "heart"), (1, "Item", "gem"), (2, "Item", "gem"), (3, "Boss_reward", "stone_giant")]
    assert [(i, kind, f["room"]) for i, kind, f in parsed["defeated"]] == [(0, "Boss", "hall")]


def test_write_map_writes_the_same_text(tmp_path):
    result, _ = run([room(0, 10)])
    write_map(tmp_path / "game.map", result)
    assert (tmp_path / "game.map").read_text() == format_map(result)

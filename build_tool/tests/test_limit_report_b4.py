"""Task 15 part B4: the Limit_Report rows that the measurements of task 15 found missing, and the OAM cache slot warning (measurement 10, option C).
Host only (no emulator, no ROM build). Long tests: none."""
from __future__ import annotations
import re
import shutil
import sys
from pathlib import Path
import pytest
from hypothesis import given, settings, strategies as st
from nesbuild.limits import (BANK_SIZE, ENGINE_RAM, OPTIONAL_RAM, RAM_TOTAL, LimitReport, Row, compute_report, format_report, limit_report_for_project,
                             prg_bank_of, ram_items, ram_reserve, with_link_map)
sys.path.insert(0, str(Path(__file__).parent))
from test_sprites import FIXTURE, add_placements, edit, make_sheets      # noqa: E402
REPO = Path(__file__).resolve().parents[2]
EXACT = ("warning: maps/start.json:1: sprite cache slots: expected no two Sprite_Definitions of one Room in the same OAM cache slot "
         "(slot = sprite_table index and 3, 4 slots), found Room start: Sprites 'aaa' (index 0) and 'spark' (index 4) share OAM cache slot 0; "
         "each pass that draws both reloads one for the other, about 1,100 cycles a miss. Rename one so that the sorted indexes differ in the low two bits")
def project_of(tmp_path, rename_snake: str | None):
    proj = tmp_path / "game"
    shutil.copytree(FIXTURE, proj)
    edit(proj, "sprites.yaml", "frame_width: 4\n    frame_height: 4", "frame_width: 3\n    frame_height: 3")
    add_placements(proj, "start", [("Enemy", "rattlesnake", 64, 16), ("Enemy", "outlaw", 100, 16)])
    add_placements(proj, "hall", [("Boss", "stone_giant", 64, 16), ("Item", "heart", 20, 20)])
    if rename_snake:
        edit(proj, "sprites.yaml", "- name: snake", f"- name: {rename_snake}")
        for _ in range(3):
            edit(proj, "enemies.yaml", "sprite: snake", f"sprite: {rename_snake}")
    make_sheets(proj)
    return proj
def cache_warnings(rep):
    return [w.format() for w in rep.errors.warnings if w.field == "sprite cache slots"]
# ------------------------------------------------------------------------------------------------ the OAM cache slot warning
def test_two_sprites_of_one_room_in_one_cache_slot_give_the_exact_warning(tmp_path):
    rep, _ = limit_report_for_project(project_of(tmp_path, "aaa"))      # sorted: aaa 0, coin 1, giant 2, hero 3, spark 4: aaa and spark share slot 0 in Room start
    assert cache_warnings(rep) == [EXACT]
    assert not rep.errors.errors
def test_a_project_with_no_shared_slot_gives_no_cache_warning(tmp_path):
    rep, _ = limit_report_for_project(project_of(tmp_path, None))      # coin 0, giant 1, hero 2, snake 3, spark 4: start uses hero 2, snake 3, spark 0
    assert cache_warnings(rep) == []
def test_the_warning_does_not_depend_on_the_room_order_or_a_second_run(tmp_path):
    proj = project_of(tmp_path, "aaa")
    assert cache_warnings(limit_report_for_project(proj)[0]) == cache_warnings(limit_report_for_project(proj)[0])
def test_a_sprite_used_in_no_room_never_warns(tmp_path):
    # Room hall uses giant (index 2), hero 3 and spark 4 (slot 0): no pair. The unused coin (index 1) shares no slot with anything it is drawn with.
    rep, _ = limit_report_for_project(project_of(tmp_path, "aaa"))
    assert not any("hall" in w for w in cache_warnings(rep))
@given(st.lists(st.integers(0, 40), min_size=0, max_size=12, unique=True))
@settings(max_examples=200, deadline=None)
def test_the_warning_count_is_the_number_of_pairs_in_a_slot(indexes):
    from nesbuild.limits import check_cache_slots
    from nesbuild.diagnostics import ErrorList
    names = [f"s{i:02d}" for i in indexes]
    sb = type("SB", (), {"sprite_index": {n: i for n, i in zip(names, indexes)}})()
    room = type("R", (), {"file": "maps/r.json", "placements": []})()
    import nesbuild.limits as lim
    old = lim.room_sprite_names
    lim.room_sprite_names = lambda r, m: sorted(names)
    try:
        errors = ErrorList()
        check_cache_slots({"r": room}, ["r"], {}, sb, errors)
    finally:
        lim.room_sprite_names = old
    per_slot = [sum(1 for i in indexes if i & 3 == s) for s in range(4)]
    assert len(errors.warnings) == sum(n * (n - 1) // 2 for n in per_slot)
    assert all(re.search(r"share OAM cache slot [0-3];", w.found) for w in errors.warnings)
def test_no_sprites_means_no_cache_check():
    from nesbuild.limits import check_cache_slots
    from nesbuild.diagnostics import ErrorList
    errors = ErrorList()
    check_cache_slots({}, [], {}, None, errors)
    assert not errors.items
# ------------------------------------------------------------------------------------------------ the RAM rows: env, hazard, slide
def row(items, start):
    return [i for i in items if i.name.startswith(start)]
def test_the_env_hazard_and_slide_rows_are_in_the_ram_table_only_when_linked():
    base = ram_items(4, 0)
    assert not row(base, "Environment") and not row(base, "Hazard") and not row(base, "Slide")
    both = ram_items(4, 0, linked=("env", "hazard", "slide"))
    assert [(i.name, i.bytes) for i in both[len(base):]] == [("Environment (env.c)", 10), ("Hazard (hazard_a.s)", 5), ("Slide (physics.s)", 4)]
    assert [i.bytes for i in ram_items(4, 0, linked=("env", "hazard"))[len(base):]] == [10, 5]       # env 10 plus hazard 5 are the 15 bytes of measurement 8
    assert sum(i.bytes for i in both) - sum(i.bytes for i in base) == 19
def test_the_optional_rows_name_their_source():
    assert {f for f, *_ in OPTIONAL_RAM} == {"env", "hazard", "slide", "levitate", "mana", "lights", "light_proj", "light_fade", "jingles"}        # task 15 part B5 added the second sound stream of the game ROM; task 28.8 the hover; task 28.6 the Mana pool; task 28.5 the Lights and (part 2A) the projectile ages
    assert all("task 15 measurement 8" in s for f, *_x, s in OPTIONAL_RAM if f not in ("jingles", "levitate", "mana", "lights", "light_proj", "light_fade")) and "task 15 part B5" in OPTIONAL_RAM[-1][3]
def test_compute_report_adds_the_rows_to_the_total_and_lowers_the_reserve():
    plain, linked = compute_report({}, {}), compute_report({}, {}, linked=("env", "hazard", "slide"))
    assert linked.ram_total == plain.ram_total + 19 and linked.ram_reserve == plain.ram_reserve - 19
    text = "\n".join(format_report(linked))
    assert re.search(r"^    Environment \(env\.c\) +10 ", text, re.M) and re.search(r"^    Hazard \(hazard_a\.s\) +5 ", text, re.M)
    assert re.search(r"^    Slide \(physics\.s\) +4 ", text, re.M)
    assert "Environment (env.c)" not in "\n".join(format_report(plain))
def test_the_other_reports_stay_the_same_without_linked_parts():
    assert compute_report({}, {}).ram_total == compute_report({}, {}, linked=()).ram_total == sum(i.bytes for i in ram_items(4, 0))
# ------------------------------------------------------------------------------------------------ the linker's free bytes and the ROM size and banks line
MAP = """Modules list:
-------------
Segment list:
-------------
Name                   Start     End    Size  Align
----------------------------------------------------
ZEROPAGE              000002  0000F7  0000F6  00001
TESTZP                0000F8  0000FD  000006  00001
DATA                  000300  000304  000005  00001
BSS                   000305  000722  00041E  00001
TESTBSS               000723  000757  000035  00001
BANK0                 008000  009E6B  001E6C  00001
BANK1                 00A000  00A180  000181  00001
GD10                  00A000  00B98D  00198E  00001
CODE                  00C000  00C860  000861  00001
RODATA                00C861  00C8B3  000053  00001
GDFIX                 00D330  00DC58  000929  00001
STARTUP               00E000  00E09B  00009C  00001
LOWCODE               00E09C  00F610  001575  00001
AUDIO                 00F611  00FF60  000950  00001
VECTORS               00FFFA  00FFFF  000006  00001
Exports list by name:
"""
def linked_report(banks=16):
    rep = compute_report({}, {}, pack=__import__("nesbuild.banks", fromlist=["PackResult"]).PackResult(used={8: 1}, chr_used=0))
    with_link_map(rep, MAP, banks, 155664)
    return rep
def test_the_linker_free_zero_page_and_ram_come_from_the_map_next_to_the_planning_figure():
    rep = linked_report()
    rows = {r.name: r for r in rep.rows if r.group == "RAM"}
    assert rows["Linker free zero page (bytes)"].used == 2 and rows["Linker free RAM $0300-$077F (bytes)"].used == 40
    assert rows["Linker free zero page plus RAM (bytes)"].used == 42
    assert f"is {rep.ram_reserve}" in rows["Linker free zero page plus RAM (bytes)"].note
    text = format_report(rep)
    at = next(i for i, t in enumerate(text) if t.startswith("  Unallocated reserve"))
    assert text[at + 1].startswith("  Linker free zero page (bytes)") and text[at + 3].startswith("  Linker free zero page plus RAM")
def test_the_rom_size_and_banks_line_lists_each_bank_used_and_free():
    text = format_report(linked_report())
    line = next(t for t in text if t.startswith("  ROM size and banks"))
    assert "155664" in line and "16 PRG banks" in line
    i = text.index(line)
    assert text[i + 1:i + 3] == ["    PRG bank 0: 7788 used, 404 free", "    PRG bank 1: 385 used, 7807 free"]
    assert "    PRG bank 10: 6542 used, 1650 free" in text and "    PRG bank 13: 0 used, 8192 free" in text
    assert "    PRG bank 14 (fixed, $C000): 4578 used, 3614 free" in text
    assert "    PRG bank 15 (fixed, $E000): 8039 used, 153 free" in text
def test_a_report_without_a_link_map_has_no_bank_lines():
    text = format_report(compute_report({}, {}, pack=__import__("nesbuild.banks", fromlist=["PackResult"]).PackResult(used={8: 1}, chr_used=0)))
    assert not any(t.startswith("    PRG bank") for t in text) and not any("Linker free" in t for t in text)
@given(st.dictionaries(st.integers(0, 13), st.integers(0, BANK_SIZE), max_size=14), st.integers(0, 254), st.integers(0, 1152))
@settings(max_examples=200, deadline=None)
def test_the_free_bytes_are_the_regions_minus_the_segments(banks, zp, ram):
    segs = [f"{'BANK' if b < 10 else 'GD'}{b} 008000 008000 {n:06X} 00001" for b, n in banks.items()]
    segs += [f"ZEROPAGE 000002 000002 {zp:06X} 00001", f"BSS 000300 000300 {ram:06X} 00001"]
    rep = LimitReport(rows=[Row("RAM", "x", 1), Row("ROM", "y", 1)])
    with_link_map(rep, "Segment list:\n-------------\nName Start End Size Align\n" + "\n".join(segs) + "\nExports list by name:\n", 16, 1)
    got = {r.name: r.used for r in rep.rows}
    assert got["Linker free zero page (bytes)"] == 254 - zp and got["Linker free RAM $0300-$077F (bytes)"] == 1152 - ram
    assert rep.banks[:14] == [f"PRG bank {b}: {banks.get(b, 0)} used, {BANK_SIZE - banks.get(b, 0)} free" for b in range(14)]
def test_prg_bank_of():
    assert [prg_bank_of(n) for n in ("BANK0", "BANK9", "GD10", "GD13", "CODE", "BANK", "TESTBSS")] == [0, 9, 10, 13, None, None, None]

"""Task 2.2: zero-page layout, structure-of-arrays pools and the OAM_Shadow_Buffer, checked against the RAM budget."""
import re
import subprocess

import pytest

from nesbuild.memmap import (BudgetError, check_limits, fixed_banks, load_limits, measure, module_segments, parse_segments)
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

BUDGET_FILE = REPO_ROOT / ".kiro" / "specs" / "nes-adventure-engine" / "ram-budget.md"
INCLUDE = REPO_ROOT / "engine" / "include"


@pytest.fixture(scope="module")
def spike(tmp_path_factory):
    return build_spike(tmp_path_factory.mktemp("mem"))


def _labels(path):
    result = {}
    for line in path.read_text().splitlines():
        m = re.match(r"al ([0-9A-Fa-f]+) \.(\S+)", line)
        if m:
            result[m.group(2).lstrip("_")] = int(m.group(1), 16)
    return result


# ---- link-map checks against the budget table ----

def test_budget_table_has_every_limit():
    limits = load_limits(BUDGET_FILE)
    assert set(limits) >= {"zeropage_max", "ram_max", "oam_size", "reserve_min"}
    assert limits["oam_size"] == 256 and limits["reserve_min"] == 205


def test_build_is_within_the_budget_table(spike):
    report = measure(parse_segments(spike.map_file.read_text()))
    assert check_limits(report, load_limits(BUDGET_FILE)) == []


def test_oam_shadow_buffer_is_page_two(spike):
    segs = parse_segments(spike.map_file.read_text())
    assert segs["OAM"].start == 0x0200 and segs["OAM"].size == 0x100
    assert _labels(spike.label_file)["oam_buf"] == 0x0200


def test_zero_page_variables_live_in_zero_page(spike):
    labels = _labels(spike.label_file)
    assert 0x02 <= labels["zp_tmp"] < 0x100
    segs = parse_segments(spike.map_file.read_text())
    assert segs["ZEROPAGE"].start == 0x02 and segs["ZEROPAGE"].end < 0x100


def test_pool_arrays_are_in_general_ram(spike):
    labels = _labels(spike.label_file)
    for name in ("probe_x", "probe_y", "probe_state"):
        assert 0x0300 <= labels[name] < 0x0780, name


def test_measured_figures_in_the_budget_file_match_the_build(spike):
    """ram-budget.md carries the measured figures, split into the Engine and the test segments (task 5); the build and the file must agree (R9.26)."""
    report = measure(parse_segments(spike.map_file.read_text()))
    recorded = load_limits(BUDGET_FILE, section="Measured")
    assert recorded == {"engine_zeropage_used": report.engine_zeropage, "engine_ram_used": report.engine_ram,
                        "engine_reserve": report.engine_reserve,
                        "test_zeropage_used": report.test_zeropage, "test_ram_used": report.test_ram,
                        "zeropage_used": report.zeropage_used, "ram_used": report.ram_used,
                        "oam_size": report.oam_size, "reserve": report.reserve}


def test_the_engine_alone_is_within_the_budget_table_and_the_split_adds_up(spike):
    """The limits apply to the total, the DR6 estimate to the Engine; the Engine figures can only be smaller (R9.26)."""
    report = measure(parse_segments(spike.map_file.read_text()))
    limits = load_limits(BUDGET_FILE)
    assert report.engine_zeropage + report.test_zeropage == report.zeropage_used
    assert report.engine_ram + report.test_ram == report.ram_used
    assert report.engine_reserve >= report.reserve >= limits["reserve_min"]
    assert report.test_zeropage > 0 and report.test_ram > 0       # the test variables are in the test segments, not in the Engine


def test_sound_engine_figures_in_the_budget_file_match_the_build(spike):
    """Task 3.1 (R46.11): the Sound_Engine RAM, zero page and ROM size, and the fixed-bank use, are recorded in ram-budget.md."""
    map_text = spike.map_file.read_text()
    audio = module_segments(map_text, "audio.o")
    segs = parse_segments(map_text)
    recorded = load_limits(BUDGET_FILE, section="Sound_Engine")
    labels = _labels(spike.label_file)
    assert recorded == {
        "sound_engine_zeropage": audio["ZEROPAGE"],
        "sound_engine_ram": audio["BSS"],
        "sound_engine_rom": audio["AUDIO"],
        "sound_engine_glue_rom": labels["audio_code_end"] - labels["audio_init"],
        "music_bank_used": segs["BANK5"].size,
        "fixed_bank_e_used": segs["STARTUP"].size + segs["LOWCODE"].size + segs["AUDIO"].size,
        "fixed_bank_c_used": fixed_banks(segs)["c_used"],
        "fixed_bank_c_engine_used": fixed_banks(segs)["c_engine_used"],
        "fixed_bank_c_test_used": fixed_banks(segs)["c_test_used"],
    }


def test_zero_page_headroom_after_the_sound_engine(spike):
    report = measure(parse_segments(spike.map_file.read_text()))
    limits = load_limits(BUDGET_FILE)
    assert limits["zeropage_max"] - report.zeropage_used >= 20, "less than 20 zero-page bytes left for the rest of the Engine"
    assert limits["zeropage_max"] - report.engine_zeropage >= 20


def test_module_segments_reads_one_object(spike):
    sizes = module_segments(spike.map_file.read_text(), "audio.o")
    assert set(sizes) == {"AUDIO", "BSS", "ZEROPAGE"} and sizes["ZEROPAGE"] == 8
    assert module_segments(spike.map_file.read_text(), "nothing.o") == {}


# ---- negative cases for the checker, with exact messages ----

MAP = """Segment list:
-------------
Name                   Start     End    Size  Align
----------------------------------------------------
ZEROPAGE              000002  {zpend:06X}  {zp:06X}  00001
OAM                   000200  0002FF  {oam:06X}  00100
DATA                  000300  000324  000025  00001
BSS                   000325  {bssend:06X}  {bss:06X}  00001
"""
LIMITS = {"zeropage_max": 136, "ram_max": 936, "oam_size": 256, "reserve_min": 205}


def _report(zp=47, oam=256, bss=0x99):
    text = MAP.format(zpend=1 + zp, zp=zp, oam=oam, bssend=0x324 + bss, bss=bss)
    return measure(parse_segments(text))


def test_limits_pass_at_each_boundary():
    assert check_limits(_report(zp=136), LIMITS) == []
    assert check_limits(_report(bss=936 - 0x25), LIMITS) == []


def test_zero_page_over_budget_reports_exact_text():
    assert check_limits(_report(zp=137), LIMITS) == ["zero page use 137 bytes exceeds the budget of 136 bytes"]


def test_ram_over_budget_reports_exact_text():
    errors = check_limits(_report(bss=936 - 0x25 + 1), LIMITS)
    assert "RAM use 937 bytes exceeds the budget of 936 bytes" in errors


def test_wrong_oam_size_reports_exact_text():
    assert check_limits(_report(oam=255), LIMITS) == ["OAM_Shadow_Buffer is 255 bytes, the budget requires 256 bytes"]


def test_reserve_below_target_reports_exact_text():
    limits = dict(LIMITS, reserve_min=2000)
    errors = check_limits(_report(), limits)
    assert errors == [f"unallocated reserve {_report().reserve} bytes is below the required 2000 bytes"]


def test_missing_limit_row_is_an_error(tmp_path):
    f = tmp_path / "b.md"
    f.write_text("# Budget\n\n## Link-map limits\n\n| Limit | Bytes |\n|---|---|\n| zeropage_max | 1 |\n")
    with pytest.raises(BudgetError, match="ram-budget limit 'ram_max' is missing"):
        load_limits(f)


def test_missing_section_is_an_error(tmp_path):
    f = tmp_path / "b.md"
    f.write_text("# Budget\n")
    with pytest.raises(BudgetError, match="no 'Link-map limits' section"):
        load_limits(f)


# ---- the static assert for pools ----

POOL_SRC = """#include "pool.h"
#define P_COUNT {count}
#define P_BUDGET {budget}
POOL_U8(p, P_COUNT, a);
POOL_U8(p, P_COUNT, b);
POOL_U16(p, P_COUNT, c);
POOL_ASSERT(p, P_COUNT, P_BUDGET, sizeof(p_a) + sizeof(p_b) + sizeof(p_c_lo) + sizeof(p_c_hi));
"""


def _compile(tmp_path, count, budget):
    src = tmp_path / "pool_case.c"
    src.write_text(POOL_SRC.format(count=count, budget=budget))
    return subprocess.run(["cc65", "-t", "nes", "-W", "error", "-I", str(INCLUDE), "-o", str(tmp_path / "o.s"), str(src)],
                          capture_output=True, text=True)


def test_pool_exactly_at_its_declared_size_compiles(tmp_path):
    result = _compile(tmp_path, count=4, budget=16)       # 4 entries x 4 bytes
    assert result.returncode == 0, result.stderr


def test_pool_one_byte_over_its_declared_size_fails_the_build(tmp_path):
    result = _compile(tmp_path, count=4, budget=15)
    assert result.returncode != 0
    assert "Size of array 'static_assert_p_size' is invalid" in result.stderr


def test_pool_with_zero_or_too_many_entries_fails_the_build(tmp_path):
    assert _compile(tmp_path, count=0, budget=0).returncode != 0
    assert _compile(tmp_path, count=256, budget=1024).returncode != 0   # an 8-bit index cannot reach entry 256
    assert _compile(tmp_path, count=255, budget=1020).returncode == 0


def test_the_engine_pool_header_is_independent_of_games():
    assert "games/" not in (INCLUDE / "pool.h").read_text()

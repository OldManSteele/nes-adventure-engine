"""Task 5, part 1: test and demo variables stay out of the Engine figures (engine/cfg/mmc3_spike.cfg, ram-budget.md).

Harness test variables (`t_...`), demo variables and code (`demo_...`) and the other test-only items are in the linker segments
TESTZP, TESTBSS, TESTCODE and TESTRODATA. These tests fail when the split drifts: a test or demo symbol in an Engine segment,
or an Engine item in a test segment. The link-map limits apply to the total of both kinds; the budget uses the Engine figures.
"""
import re

import pytest

from nesbuild.memmap import (TEST_SEGMENTS, fixed_banks, label_addresses, measure, module_segments, parse_segments, segment_of)
from nesbuild.spike import build_spike

ENGINE_SEGMENTS = ("ZEROPAGE", "OAM", "DATA", "BSS", "ONCE", "CODE", "RODATA", "STARTUP", "LOWCODE", "AUDIO",
                   "BANK0", "BANK1", "BANK2", "BANK3", "BANK4", "BANK5")


TEST_PREFIXES = ("t_", "demo_")

# Test-only items whose names do not start with t_ or demo_, with the reason. Adding to this table is a decision: say why the item is test-only.


ALLOWED_TEST_SYMBOLS = {
    "main": "the harness main (bank stress loop and frame loop) or the demo main: test or demo code",
    "bank0_which_r6": "records the bank mapped while bank0_add ran: the bank test fixture",
    "bank2_which_r6": "records the bank mapped while bank2_mix ran: the bank test fixture",
    "probe_x": "the probe pool of task 2.2 exercises the POOL macros and the budget check",
    "probe_y": "same",
    "probe_state": "same",
    "nmi_flag": "set by every NMI, read only by the tests",
    "irq_count": "first IRQs done: read only by the tests",
    "irq2_count": "second splits done: read only by the tests",
    "spl_d": "distance to the wrap point: read only by the tests",
    "stream_queued": "entries published: read only by the tests",
    "stream_flushed": "entries written by the NMI: read only by the tests",
}
# Object files that may put anything into a test segment, and for the others the one segment they may use.


TEST_MODULES = {
    "main.o": set(TEST_SEGMENTS),
    "demo.o": set(TEST_SEGMENTS),
    "bank0.o": {"TESTBSS"},
    "bank2.o": {"TESTBSS"},
    "ram.o": {"TESTBSS"},
    "crt0.o": {"TESTZP"},
    "split.o": {"TESTZP"},
    "stream.o": {"TESTZP"},
}


def _bare(name):
    return name[1:] if name.startswith("_") else name


def _code_labels(label_text):
    """The labels of the label file that name code or data. Linker symbols (`__BSS_RUN__`) and equates (upper case, constants) are left out."""
    return {n: a for n, a in label_addresses(label_text).items() if not n.startswith("__") and _bare(n)[:1].islower()}


def engine_symbols_that_are_test_symbols(map_text, label_text):
    """Symbols named t_... or demo_... (`_t_...` as the linker sees them) that the build places in an Engine segment."""
    segs = parse_segments(map_text)
    bad = {}
    for name, addr in _code_labels(label_text).items():
        if _bare(name).startswith(TEST_PREFIXES):
            where = segment_of(addr, segs, ENGINE_SEGMENTS)
            if where is not None:
                bad[name] = where
    return bad


def problems_in_test_segments(map_text, label_text):
    """What is in a test segment that should not be: a list of messages."""
    segs = parse_segments(map_text)
    problems = []
    for name, addr in _code_labels(label_text).items():
        where = segment_of(addr, segs, TEST_SEGMENTS)
        if where is not None and not (_bare(name).startswith(TEST_PREFIXES) or _bare(name) in ALLOWED_TEST_SYMBOLS):
            problems.append(f"{name} is in {where} but is not a t_ or demo_ symbol and is not in ALLOWED_TEST_SYMBOLS")
    modules = re.findall(r"^(\S+\.o):\n((?:[ \t]+\w+\s+Offs=[0-9A-F]+\s+Size=[0-9A-F]+.*\n)+)",
                         map_text.split("Modules list:", 1)[-1].split("Segment list:", 1)[0], re.M)
    for module, body in modules:
        used = {n for n, size in re.findall(r"^\s+(\w+)\s+Offs=[0-9A-F]+\s+Size=([0-9A-F]+)", body, re.M) if n in TEST_SEGMENTS and int(size, 16)}
        extra = used - TEST_MODULES.get(module, set())
        if extra:
            problems.append(f"{module} puts data in {sorted(extra)}, which is not allowed for it (TEST_MODULES)")
    return problems


@pytest.fixture(scope="module", params=["harness", "demo"])


def built(request, tmp_path_factory):
    demo = request.param == "demo"
    out = build_spike(tmp_path_factory.mktemp(request.param), demo=demo)
    return request.param, out.map_file.read_text(), out.label_file.read_text()


# ---- the two drift tests ----

def test_no_t_or_demo_symbol_is_in_an_engine_segment(built):
    kind, text, lbl = built
    assert engine_symbols_that_are_test_symbols(text, lbl) == {}, kind


def test_a_test_segment_holds_only_test_items(built):
    kind, text, lbl = built
    assert problems_in_test_segments(text, lbl) == [], kind


def test_every_t_and_demo_symbol_is_in_a_test_segment(built):
    """The first test says none is in an Engine segment; this one says each is in a test segment (it also catches a symbol in no segment)."""
    kind, text, lbl = built
    segs = parse_segments(text)
    labels = _code_labels(lbl)
    names = [n for n in labels if _bare(n).startswith(TEST_PREFIXES)]
    assert names, kind
    for name in names:
        assert segment_of(labels[name], segs, TEST_SEGMENTS) is not None, (kind, name)


def test_main_and_demo_modules_have_nothing_in_an_engine_segment(built):
    """Statics are not exported, so the symbol tests cannot see them: the module list can. main.o and demo.o are entirely test or demo code."""
    kind, text, lbl = built
    for module in ("main.o", "demo.o", "bank0.o", "bank2.o"):
        sizes = module_segments(text, module)
        outside = {n: s for n, s in sizes.items() if n not in TEST_SEGMENTS and not n.startswith("BANK") and s}
        assert outside == {}, (kind, module, outside)


def test_engine_variables_stay_in_the_engine(built):
    """Nothing that the real Engine needs was moved: sound engine, PPU queue, stream buffer, split and frame state, OAM, Camera and Room state."""
    kind, text, lbl = built
    segs = parse_segments(text)
    labels = _code_labels(lbl)
    engine = ["_audio_music_req", "_audio_sfx_req", "_audio_ticks", "_ppu_buf", "_ppu_head", "_ppu_tail", "_ppu_ctrl", "_ppu_mask", "_stream_buf",
              "_stream_pending", "_stream_active", "_split_enable", "_camera_x", "_camera_y", "_irq_phase", "_split_vertical", "_frame_ready",
              "_lag_flag", "_lag_count", "_nmi_frames", "_nmi_errors", "_oam_buf", "_player_x", "_cam_x", "_room_ready", "_vplayer_y",
              "_vcam_y", "_zp_tmp", "_bank_r6", "_bank_r7", "_mmc3_select"]
    for name in engine:
        assert name in labels, name
        assert segment_of(labels[name], segs, ENGINE_SEGMENTS) is not None, (kind, name)
        assert segment_of(labels[name], segs, TEST_SEGMENTS) is None, (kind, name)


def test_the_test_part_is_what_the_report_subtracts(built):
    kind, text, lbl = built
    segs = parse_segments(text)
    report = measure(segs)
    assert report.test_zeropage == segs["TESTZP"].size > 0
    assert report.test_ram == segs["TESTBSS"].size > 0
    assert report.zeropage_used == segs["ZEROPAGE"].size + report.test_zeropage
    assert report.engine_zeropage == segs["ZEROPAGE"].size
    data = segs["DATA"].size if "DATA" in segs else 0       # the spike has no initialised variable since task 8.1 removed the cc65 library data (DR6)
    assert report.engine_ram == data + segs["BSS"].size
    assert report.engine_reserve - report.reserve == report.test_zeropage + report.test_ram
    banks = fixed_banks(segs)
    assert banks["c_used"] == banks["c_engine_used"] + banks["c_test_used"] and banks["c_test_used"] > 0


# ---- the checkers themselves, on small maps ----

MAP = """Modules list:
-------------
crt0.o:
    STARTUP           Offs=000000  Size=00008D  Align=00001  Fill=0000
main.o:
    TESTBSS           Offs=000000  Size=000002  Align=00001  Fill=0000
Segment list:
-------------
Name                   Start     End    Size  Align
----------------------------------------------------
ZEROPAGE              000002  000010  00000F  00001
TESTZP                000011  000012  000002  00001
BSS                   000300  00030F  000010  00001
TESTBSS               000310  000311  000002  00001
CODE                  00C000  00C0FF  000100  00001
"""


def _labels(**names):
    return "\n".join(f"al {a:06X} .{n}" for n, a in names.items()) + "\n"


def test_a_t_variable_in_an_engine_segment_is_reported():
    lbl = _labels(_t_frame_mode=0x300, _t_other=0x310, _demo_mode=0x00C010, _audio_ticks=0x302, FAMISTUDIO_X=0x305)
    assert engine_symbols_that_are_test_symbols(MAP, lbl) == {"_t_frame_mode": "BSS", "_demo_mode": "CODE"}


def test_an_engine_item_in_a_test_segment_is_reported():
    lbl = _labels(_t_frame_mode=0x310, _ppu_buf=0x311, _lag_count=0x011, FAMISTUDIO_CONSTANT=0x011, __BSS_RUN__=0x310)
    problems = problems_in_test_segments(MAP, lbl)
    assert [p.split(" ")[0] for p in problems] == ["_ppu_buf", "_lag_count"]


def test_a_module_that_is_not_a_test_module_may_not_use_a_test_segment():
    text = MAP.replace("crt0.o:\n    STARTUP           Offs=000000  Size=00008D",
                                             "crt0.o:\n    TESTBSS           Offs=000000  Size=000001")
    assert any("crt0.o puts data in ['TESTBSS']" in p for p in problems_in_test_segments(text, _labels(_t_frame_mode=0x310)))


def test_the_checks_pass_on_a_clean_small_map():
    lbl = _labels(_t_frame_mode=0x310, _irq_count=0x011, _audio_ticks=0x302)
    assert engine_symbols_that_are_test_symbols(MAP, lbl) == {} and problems_in_test_segments(MAP, lbl) == []

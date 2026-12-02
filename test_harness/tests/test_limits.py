"""Task 4.2: cycles per frame, peak hardware stack and peak software stack are measured in every run (R9.25, R49.8, R49.9).
A run fails when a frame's logic exceeds one NMI interval or when either stack comes within 16 bytes of its allocated size.
The host tests check the messages and the boundary; the emulator tests run real ROMs (a deliberate overrun, a deep call stack).
"""
import shutil
import sys
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from harness.cli import main as harness_main
from harness.limits import (HW_STACK_SIZE, NMI_INTERVAL_CYCLES, STACK_MARGIN, check_measurements, stack_sizes)
from nesbuild import spike as spike_mod
from nesbuild.spike import build_spike

REPO_ROOT = Path(__file__).resolve().parents[2]


def info(**kw):
    """A set of measurement info keys as lib.lua prints them (frame cycles fine, stacks small), with overrides."""
    base = {"measure_frames": "100", "measure_frame_cycles_max": "3000", "measure_frame_cycles_max_frame": "12",
            "measure_frame_cycles_mean": "1800", "measure_lag_frames": "0", "measure_over_frames": "0",
            "measure_hw_stack_peak": "14", "measure_hw_stack_peak_frame": "11",
            "measure_soft_stack_peak": "0", "measure_soft_stack_peak_frame": "0"}
    base.update({k: str(v) for k, v in kw.items()})
    return base


CHECK = dict(hw_stack_size=64, soft_stack_size=128)


# ---------------------------------------------------------------- host tests: the limits and their exact messages
def test_the_limits_are_the_ones_of_the_requirements():
    assert (NMI_INTERVAL_CYCLES, STACK_MARGIN, HW_STACK_SIZE) == (29780, 16, 64)


def test_a_run_inside_every_limit_has_no_failure():
    assert check_measurements(info(), **CHECK) == []


def test_a_run_without_measurements_has_no_failure():
    # a script that never reached finish() has nothing to measure; the run fails for its own reason
    assert check_measurements({}, **CHECK) == []


def test_a_lag_frame_fails_with_the_frame_and_the_cycles():
    got = check_measurements(info(measure_lag_frames=60, measure_lag_first_frame=31, measure_lag_first_cycles=123456), **CHECK)
    assert got == ["frame lag: frame 31 did not finish before the next NMI (123456 cycles of main-loop logic, one NMI interval is "
                   "29780 cycles; lag flag set); 60 of 100 measured frames lagged, the first is shown"]


def test_one_lag_frame_is_reported_in_the_singular():
    got = check_measurements(info(measure_lag_frames=1, measure_lag_first_frame=7, measure_lag_first_cycles=27000), **CHECK)
    assert got == ["frame lag: frame 7 did not finish before the next NMI (27000 cycles of main-loop logic, one NMI interval is "
                   "29780 cycles; lag flag set); 1 of 100 measured frames lagged, the first is shown"]


def test_a_frame_over_one_nmi_interval_fails_with_the_frame_and_the_cycles():
    got = check_measurements(info(measure_over_frames=2, measure_over_first_frame=40, measure_over_first_cycles=29781), **CHECK)
    assert got == ["frame cycles: frame 40 used 29781 cycles, over the limit of 29780 (one NMI interval); "
                   "2 of 100 measured frames were over, the first is shown"]


def test_lag_and_cycles_are_two_separate_failures():
    got = check_measurements(info(measure_lag_frames=3, measure_lag_first_frame=5, measure_lag_first_cycles=40000,
                                  measure_over_frames=3, measure_over_first_frame=5, measure_over_first_cycles=40000), **CHECK)
    assert [m.split(":")[0] for m in got] == ["frame lag", "frame cycles"]


@pytest.mark.parametrize("kind,key,size", [("hardware", "hw", 64), ("software", "soft", 128)])
def test_a_stack_exactly_16_bytes_from_its_limit_fails_and_17_bytes_passes(kind, key, size):
    sizes = dict(hw_stack_size=64, soft_stack_size=128)
    ok = check_measurements(info(**{f"measure_{key}_stack_peak": size - 17, f"measure_{key}_stack_peak_frame": 9}), **sizes)
    assert ok == []
    bad = check_measurements(info(**{f"measure_{key}_stack_peak": size - 16, f"measure_{key}_stack_peak_frame": 9}), **sizes)
    assert bad == [f"{kind} stack: peak use {size - 16} of {size} bytes leaves a margin of 16 bytes; "
                   f"at least 17 bytes are required (first reached in frame 9)"]


def test_a_stack_beyond_its_size_reports_a_negative_margin():
    got = check_measurements(info(measure_hw_stack_peak=70, measure_hw_stack_peak_frame=3), **CHECK)
    assert got == ["hardware stack: peak use 70 of 64 bytes leaves a margin of -6 bytes; "
                   "at least 17 bytes are required (first reached in frame 3)"]


def test_both_stacks_can_fail_in_one_run():
    got = check_measurements(info(measure_hw_stack_peak=60, measure_soft_stack_peak=120), **CHECK)
    assert [m.split(":")[0] for m in got] == ["hardware stack", "software stack"]


def test_each_check_has_its_own_opt_out():
    bad = info(measure_lag_frames=3, measure_lag_first_frame=5, measure_lag_first_cycles=40000, measure_over_frames=3,
               measure_over_first_frame=5, measure_over_first_cycles=40000, measure_hw_stack_peak=60, measure_soft_stack_peak=120)
    assert len(check_measurements(bad, **CHECK)) == 4
    assert [m.split(":")[0] for m in check_measurements(bad, allow_lag=True, **CHECK)] == ["hardware stack", "software stack"]
    assert [m.split(":")[0] for m in check_measurements(bad, allow_hw_stack=True, **CHECK)] == ["frame lag", "frame cycles", "software stack"]
    assert [m.split(":")[0] for m in check_measurements(bad, allow_soft_stack=True, **CHECK)] == ["frame lag", "frame cycles", "hardware stack"]


def test_the_software_stack_size_comes_from_the_link_symbols():
    sym = {"__STACKSIZE__": 0x80, "__RAM_START__": 0x300, "__RAM_SIZE__": 0x480}
    assert stack_sizes(sym) == (64, 128)
    assert stack_sizes({"__STACKSIZE__": 0x60}, hw_stack_size=48) == (48, 96)
    assert stack_sizes({}) == (64, None)       # no stack size in the label file: the software stack is not checked


def test_a_run_whose_label_file_has_no_software_stack_size_skips_that_check():
    assert check_measurements(info(measure_soft_stack_peak=500), hw_stack_size=64, soft_stack_size=None) == []


# ---------------------------------------------------------------- emulator tests
pytestmark_emulator = pytest.mark.emulator

SHORT = """
at_frame(10, function() wr8("t_frame_mode", 1) end)
@SETUP@
at_frame(@END@, function() expect_eq("run reached its last frame", frame_number(), @END@); finish() end)
"""


def script(setup="", end=60):
    return SHORT.replace("@SETUP@", setup).replace("@END@", str(end))


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("limits"))
    return out.rom, load_symbols(out.label_file)


@pytest.mark.emulator
def test_every_run_reports_cycles_and_both_stack_peaks(built):
    rom, sym = built
    result = run_rom(rom, sym, script())
    assert result.ok, (result.failed, result.output[-800:])
    for key in ("measure_frames", "measure_frame_cycles_max", "measure_frame_cycles_max_frame", "measure_frame_cycles_mean",
                "measure_lag_frames", "measure_over_frames", "measure_hw_stack_peak", "measure_hw_stack_peak_frame",
                "measure_soft_stack_peak", "measure_soft_stack_peak_frame", "hw_stack_size", "soft_stack_size"):
        assert key in result.info, key
    assert int(result.info["measure_frames"]) >= 48               # frames 11 to 60 run the frame loop
    assert (result.info["hw_stack_size"], result.info["soft_stack_size"]) == ("64", "128")
    assert int(result.info["measure_lag_frames"]) == 0 and int(result.info["measure_over_frames"]) == 0
    assert 0 < int(result.info["measure_hw_stack_peak"]) <= 64 - 17
    assert 0 < int(result.info["measure_soft_stack_peak"]) <= 8   # only main's start-up code (a 2-byte local) uses the software stack


@pytest.mark.emulator
def test_the_measurements_are_the_same_in_two_runs(built):
    rom, sym = built
    a, b = run_rom(rom, sym, script()), run_rom(rom, sym, script())
    keys = [k for k in a.info if k.startswith("measure_")]
    assert keys and {k: a.info[k] for k in keys} == {k: b.info[k] for k in keys}


# The deliberate overrun: the main loop spins 3000 iterations in every frame from the end of frame 30 (test_frame_loop.py does the same).
OVERRUN = script('at_frame(30, function() wr16("t_delay", 3000) end)', end=90)


@pytest.mark.emulator
def test_a_deliberate_overrun_fails_with_the_frame_number_and_the_cycles(built):
    rom, sym = built
    result = run_rom(rom, sym, OVERRUN)
    assert not result.ok
    assert result.failed == [EXPECTED_LAG, EXPECTED_OVER], result.failed
    assert result.info["measure_lag_first_frame"] == "31"


@pytest.mark.emulator
def test_a_deliberate_overrun_passes_when_lag_is_allowed_and_is_still_measured(built):
    rom, sym = built
    result = run_rom(rom, sym, OVERRUN, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["measure_lag_frames"]) > 0 and int(result.info["measure_over_frames"]) > 0
    assert int(result.info["measure_frame_cycles_max"]) > 29780


EXPECTED_LAG = ("frame lag: frame 31 did not finish before the next NMI (328437 cycles of main-loop logic, one NMI interval is "
                "29780 cycles; lag flag set); 5 of 24 measured frames lagged, the first is shown")
EXPECTED_OVER = ("frame cycles: frame 31 used 328437 cycles, over the limit of 29780 (one NMI interval); "
                 "5 of 24 measured frames were over, the first is shown")


# ---- a deep call stack. A copy of the Engine whose frame loop can push bytes on the hardware stack and reserve bytes on the
# software stack (cc65's own subysp and addysp, which update the stack pointer in two instructions) on request. ----
DEEP_DECLS = """volatile unsigned char t_hw_push;    /* test fault: bytes pushed on the hardware stack in every frame */
volatile unsigned char t_soft_push;  /* test fault: bytes reserved on the software stack in every frame */
void t_hw_burn(void);
void t_soft_burn(void);
void main(void)
{"""
DEEP_CODE = """        if (t_hw_push) {
            t_hw_burn();
        }
        if (t_soft_push) {
            t_soft_burn();
        }
        if (t_delay) {"""
# cc65's own subysp and addysp, which update the stack pointer in two instructions (low byte, then the high byte on a borrow or carry)
DEEP_ASM = """
.import subysp, addysp
.importzp sp
.import _t_hw_push, _t_soft_push
.export _t_hw_burn, _t_soft_burn
.segment "LOWCODE"
_t_hw_burn:
    ldx _t_hw_push
@push:
    pha
    dex
    bne @push
    ldx _t_hw_push
@pop:
    pla
    dex
    bne @pop
    rts
_t_soft_burn:
    ldy _t_soft_push
    jsr subysp
    ldy _t_soft_push
    jmp addysp
"""


@pytest.fixture(scope="module")
def deep(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("deep")
    engine_copy = tmp / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine_copy)
    path = engine_copy / "src" / "main.c"
    text = path.read_text()
    assert "void main(void)\n{" in text and "        if (t_delay) {" in text
    path.write_text(text.replace("void main(void)\n{", DEEP_DECLS, 1).replace("        if (t_delay) {", DEEP_CODE, 1))
    with (engine_copy / "src" / "frame.s").open("a") as f:
        f.write(DEEP_ASM)
    mp = pytest.MonkeyPatch()
    try:
        mp.setattr(spike_mod, "ENGINE", engine_copy)
        out = build_spike(tmp / "out")
    finally:
        mp.undo()
    return out.rom, load_symbols(out.label_file)


def deep_run(deep, hw=0, soft=0, **kw):
    rom, sym = deep
    setup = f'at_frame(20, function() wr8("t_hw_push", {hw}); wr8("t_soft_push", {soft}) end)'
    return run_rom(rom, sym, script(setup, end=80), **kw)


def smallest_push_for_peak(deep, target):
    """The smallest number of bytes the frame loop must push for the hardware stack peak to reach `target`. The peak is the push count
    plus the depth of the calls and of the interrupt that happens to land in the push loop, so the count is searched, not computed."""
    low, high = 0, 60                                  # the peak is at least `target` for `high`, and below it for `low`
    assert int(deep_run(deep, hw=high).info["measure_hw_stack_peak"]) >= target
    while high - low > 1:
        mid = (low + high) // 2
        if int(deep_run(deep, hw=mid, allow_hw_stack=True).info["measure_hw_stack_peak"]) >= target:
            high = mid
        else:
            low = mid
    return high


@pytest.mark.emulator
def test_a_hardware_stack_exactly_16_bytes_from_its_limit_fails_and_17_bytes_passes(deep):
    push = smallest_push_for_peak(deep, 48)                # a peak of 48 of 64 bytes leaves a margin of 16
    near = deep_run(deep, hw=push)
    assert near.info["measure_hw_stack_peak"] == "48", near.info
    assert near.failed == [f"hardware stack: peak use 48 of 64 bytes leaves a margin of 16 bytes; "
                           f"at least 17 bytes are required (first reached in frame {near.info['measure_hw_stack_peak_frame']})"]
    assert int(near.info["measure_hw_stack_peak_frame"]) >= 21      # the pushes start in frame 21
    ok = deep_run(deep, hw=push - 1)
    assert ok.info["measure_hw_stack_peak"] == "47"
    assert ok.ok, (ok.failed, ok.output[-800:])


@pytest.mark.emulator
def test_a_software_stack_exactly_16_bytes_from_its_limit_fails_and_17_bytes_passes(deep):
    near = deep_run(deep, soft=112)
    assert near.info["measure_soft_stack_peak"] == "112", near.info
    assert near.failed == [f"software stack: peak use 112 of 128 bytes leaves a margin of 16 bytes; "
                           f"at least 17 bytes are required (first reached in frame {near.info['measure_soft_stack_peak_frame']})"]
    ok = deep_run(deep, soft=111)
    assert ok.info["measure_soft_stack_peak"] == "111"
    assert ok.ok, (ok.failed, ok.output[-800:])


@pytest.mark.emulator
def test_a_software_stack_beyond_its_size_fails_with_a_negative_margin(deep):
    over = deep_run(deep, soft=140)
    assert over.info["measure_soft_stack_peak"] == "140"
    assert over.failed[0].startswith("software stack: peak use 140 of 128 bytes leaves a margin of -12 bytes;")


@pytest.mark.emulator
def test_the_two_instruction_stack_pointer_update_is_not_read_as_256_bytes(deep):
    """Giving back n bytes with cc65's addysp carries from the low byte of sp into the high byte. Between the two writes sp reads
    256 bytes too deep. The peak must stay n (a sample taken at the wrong moment, or a write callback that reads at once, says 256+)."""
    result = deep_run(deep, soft=20)
    assert result.ok, (result.failed, result.output[-800:])
    assert result.info["measure_soft_stack_peak"] == "20"


@pytest.mark.emulator
def test_the_stack_opt_outs_let_a_deep_run_pass_and_still_report(deep):
    result = deep_run(deep, hw=44, soft=112, allow_hw_stack=True, allow_soft_stack=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert result.info["measure_soft_stack_peak"] == "112"


@pytest.mark.emulator
def test_the_hardware_stack_peak_is_the_true_low_water_mark_not_a_sample(deep):
    """The pushes happen in the middle of the main loop, far from any interrupt entry or function label: a sampled peak would miss them."""
    shallow = int(deep_run(deep).info["measure_hw_stack_peak"])
    pushed = int(deep_run(deep, hw=30).info["measure_hw_stack_peak"])
    assert pushed >= 30 + 2 and pushed > shallow + 5


# ---- the command prints the measurements ----
@pytest.mark.emulator
def test_the_harness_run_command_prints_the_measurements(built, capsys, tmp_path):
    rom, _ = built
    rec = tmp_path / "rec.txt"
    rec.write_text("-\n" * 30)
    assert harness_main(["run", str(rom), str(rec), "--labels", str(rom.with_suffix(".lbl"))]) == 0
    out = capsys.readouterr().out
    assert "measured: " in out and "hardware stack peak " in out and "software stack peak " in out and "of 64 bytes" in out

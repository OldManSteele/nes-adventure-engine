"""Tasks 1.2 and 4.1: runtime checks of the MMC3 bank layout in headless Mesen."""

import shutil

import pytest

# Every test here runs ROMs in headless Mesen. CI on Linux skips them for now (see tasks.md, task 1.3).
pytestmark = pytest.mark.emulator

from harness import load_symbols, run_rom
from nesbuild import spike as spike_mod
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("rt"))
    return out.rom, load_symbols(out.label_file)


def test_banked_calls_and_bank_restore(built):
    rom, sym = built
    result = run_rom(rom, sym, """
at_frame(30, function()
  expect_eq("startup finished", rd8("t_done"), 1)
  expect_eq("call into bank 0 returns", rd8("t_ret0"), 42)
  expect_eq("bank 0 was mapped inside the call", rd8("t_r6_in0"), 0)
  expect_eq("call into bank 2 returns a 16-bit value", rd16("t_ret2"), 0x486E)
  expect_eq("bank 2 was mapped inside the call", rd8("t_r6_in2"), 2)
  expect_eq("R6 restored after the calls", rd8("t_r6_after"), rd8("t_r6_before"))
  expect_eq("previous bank 2 restored after a call into bank 0", rd8("t_r6_after2"), 2)
  expect_eq("data window reads bank 3", rd8("t_data3"), 0xA3)
  expect_eq("no wrong bank in the NMI", rd8("nmi_errors"), 0)
  finish()
end)
""")
    assert result.ok, (result.failed, result.output[-800:])


def test_nmi_switching_does_not_disturb_bank_switching(built):
    """10 seconds of continuous switching while the NMI also switches R7 on every frame."""
    rom, sym = built
    result = run_rom(rom, sym, """
at_frame(600, function()
  expect_true("loop kept running", rd16("t_iters") > 1000, "iterations " .. rd16("t_iters"))
  expect_eq("main loop saw only correct banks", rd8("t_errors"), 0)
  expect_eq("NMI saw only correct banks", rd8("nmi_errors"), 0)
  expect_true("NMI ran on every frame", (frame_number() - rd8("nmi_frames")) % 256 <= 5,
              "frame " .. frame_number() .. ", NMI count " .. rd8("nmi_frames"))
  info("iterations", rd16("t_iters"))
  finish()
end)
""", timeout_s=90)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["iterations"]) > 1000


def test_stress_test_detects_a_missing_select_restore(built, tmp_path, monkeypatch):
    """Negative control: without the select restore in the NMI the same test must report errors."""
    engine_copy = tmp_path / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine_copy)
    # the restore of the select value is in the Sound_Engine part of the NMI since task 3.1 (audio.s)
    audio = engine_copy / "src" / "audio.s"
    text = audio.read_text()
    broken = text.replace("    pla\n    sta _mmc3_select        ; restore the select value\n    sta $8000\n", "    pla\n")
    assert broken != text
    audio.write_text(broken)
    monkeypatch.setattr(spike_mod, "ENGINE", engine_copy)
    out = build_spike(tmp_path / "broken")
    result = run_rom(out.rom, load_symbols(out.label_file), """
at_frame(600, function()
  expect_eq("main loop saw only correct banks", rd8("t_errors"), 0)
  finish()
end)
""", timeout_s=90)
    assert any("main loop saw only correct banks" in f for f in result.failed), result.failed

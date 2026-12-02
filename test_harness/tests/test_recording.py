"""Task 4.1: input recordings (R49.3), RAM access by symbol (R49.4) and the one-command runner (R49.1)."""

import subprocess
import sys
from pathlib import Path

import pytest

from harness import RecordingError, load_symbols, parse_recording, run_rom
from harness.recording import BUTTONS

HARNESS_DIR = Path(__file__).resolve().parents[1]
PAD_BUTTONS = HARNESS_DIR / "recordings" / "pad_buttons.txt"
PAD_CHECK = HARNESS_DIR / "lua" / "pad_check.lua"


# ---- host tests: the recording reader (no emulator) ----

def write(tmp_path, text, name="rec.txt"):
    p = tmp_path / name
    p.write_text(text)
    return p


def test_reader_gives_one_mask_per_frame_and_skips_comments_and_blank_lines(tmp_path):
    p = write(tmp_path, "# header\n\n-\nA\nRight+A  # jump right\n  up + b \nNONE\nstart+select\n")
    assert parse_recording(p) == [0, 0x80, 0x81, 0x48, 0, 0x30]


def test_every_button_has_its_own_bit(tmp_path):
    names = ["A", "B", "Select", "Start", "Up", "Down", "Left", "Right"]
    masks = parse_recording(write(tmp_path, "\n".join(names)))
    assert masks == [0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01]
    assert sorted(BUTTONS) == sorted(n.lower() for n in names)


@pytest.mark.parametrize("text, line, reason", [
    ("A\nJump\n", 2, "unknown button 'Jump' (buttons: A, B, Select, Start, Up, Down, Left, Right; '-' for none)"),
    ("A\nA++B\n", 2, "empty button name (write buttons as A+B)"),
    ("A\nA B\n", 2, "buttons are joined with '+', not spaces: 'A B'"),
    ("A\n-+A\n", 2, "'-' (no buttons) cannot be combined with other buttons"),
    ("Up+Up\n", 1, "button 'Up' is listed twice"),
    ("A\n+\n", 2, "empty button name (write buttons as A+B)"),
])
def test_malformed_lines_give_file_line_and_reason(tmp_path, text, line, reason):
    p = write(tmp_path, text)
    with pytest.raises(RecordingError) as e:
        parse_recording(p)
    assert str(e.value) == f"{p}:{line}: {reason}"


def test_a_recording_without_frames_is_an_error(tmp_path):
    p = write(tmp_path, "# only a comment\n\n")
    with pytest.raises(RecordingError) as e:
        parse_recording(p)
    assert str(e.value) == f"{p}: the recording has no frames"


def test_missing_file_is_an_error(tmp_path):
    p = tmp_path / "nope.txt"
    with pytest.raises(RecordingError) as e:
        parse_recording(p)
    assert str(e.value) == f"{p}: cannot read the recording (file not found)"


# ---- emulator tests ----

emulator = pytest.mark.emulator


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from nesbuild.spike import build_spike
    out = build_spike(tmp_path_factory.mktemp("rec"))
    return out.rom, out.label_file, load_symbols(out.label_file)


def cli(*args, cwd=HARNESS_DIR):
    return subprocess.run([sys.executable, "-m", "harness", *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, timeout=240)


@emulator
def test_rom_reads_the_recorded_controller_state_on_every_frame(built):
    rom, _, sym = built
    result = run_rom(rom, sym, PAD_CHECK.read_text(), recording=parse_recording(PAD_BUTTONS), timeout_s=60)
    assert result.ok, (result.failed, result.output[-800:])
    assert any("ROM read the recorded controller state" in p for p in result.passed)
    assert result.info["frames"] == "80"


@emulator
def test_same_recording_twice_gives_the_same_state_hash(built):
    rom, _, sym = built
    rec = parse_recording(PAD_BUTTONS)
    a = run_rom(rom, sym, PAD_CHECK.read_text(), recording=rec)
    b = run_rom(rom, sym, PAD_CHECK.read_text(), recording=rec)
    assert a.ok and b.ok
    assert a.info["state_hash"] == b.info["state_hash"] != "0"


@emulator
def test_a_different_recording_gives_a_different_hash(built, tmp_path):
    rom, _, sym = built
    other = parse_recording(write(tmp_path, "-\n" * 10 + "A\n" * 70))
    a = run_rom(rom, sym, PAD_CHECK.read_text(), recording=parse_recording(PAD_BUTTONS))
    b = run_rom(rom, sym, PAD_CHECK.read_text(), recording=other)
    assert a.info["state_hash"] != b.info["state_hash"]


@emulator
def test_ram_write_by_symbol_then_read_back(built):
    rom, _, sym = built
    result = run_rom(rom, sym, """
at_frame(5, function()
  wr8("t_errors", 0x5A)
  expect_eq("byte written by symbol reads back", rd8("t_errors"), 0x5A)
  expect_eq("byte written by symbol reads back at the address", rd8(sym("t_errors")), 0x5A)
  wr16("t_iters", 0x1234)
  expect_eq("word written by symbol reads back", rd16("t_iters"), 0x1234)
  expect_eq("low byte of the word", rd8("t_iters"), 0x34)
  finish()
end)
""")
    assert result.ok, (result.failed, result.output[-800:])


@emulator
def test_cli_passes_with_exit_zero(built):
    rom, _, _ = built
    r = cli("run", rom, PAD_BUTTONS, "--script", PAD_CHECK)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS" in r.stdout and "FAIL" not in r.stdout


@emulator
def test_cli_default_script_plays_the_whole_recording(built):
    rom, _, _ = built
    r = cli("run", rom, PAD_BUTTONS)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS recording played: 80 frames" in r.stdout


@emulator
def test_cli_failing_assertion_exits_nonzero_and_prints_name_and_reason(built, tmp_path):
    rom, _, _ = built
    script = write(tmp_path, 'at_frame(80, function() expect_eq("nmi count is seven", rd8("nmi_frames"), 7); finish() end)',
                   "fail.lua")
    r = cli("run", rom, PAD_BUTTONS, "--script", script)
    assert r.returncode == 1
    lines = [l for l in r.stdout.splitlines() if l.startswith("FAIL ")]
    assert len(lines) == 1 and lines[0].startswith("FAIL nmi count is seven: got ") and lines[0].endswith(", want 7"), r.stdout


@emulator
def test_cli_recording_shorter_than_the_run_fails(built, tmp_path):
    rom, _, _ = built
    script = write(tmp_path, "at_frame(100, function() finish() end)", "s.lua")
    r = cli("run", rom, PAD_BUTTONS, "--script", script)
    assert r.returncode == 1
    assert "FAIL recording length: the run ended at frame 100 but the recording has 80 frames (20 frames past its end)" in r.stdout


@emulator
def test_cli_recording_longer_than_the_run_fails(built, tmp_path):
    rom, _, _ = built
    script = write(tmp_path, "at_frame(60, function() finish() end)", "s.lua")
    r = cli("run", rom, PAD_BUTTONS, "--script", script)
    assert r.returncode == 1
    assert "FAIL recording length: the run ended at frame 60 but the recording has 80 frames (20 lines unused)" in r.stdout


@emulator
def test_cli_unknown_symbol_fails_with_its_name(built, tmp_path):
    rom, _, _ = built
    script = write(tmp_path, 'at_frame(80, function() expect_eq("x", rd8("no_such_symbol"), 0); finish() end)', "s.lua")
    r = cli("run", rom, PAD_BUTTONS, "--script", script)
    assert r.returncode == 1
    assert "FAIL unknown symbol: no_such_symbol" in r.stdout


@emulator
def test_cli_unknown_button_exits_2_with_file_and_line(built, tmp_path):
    rom, _, _ = built
    rec = write(tmp_path, "A\nJump\n")
    r = cli("run", rom, rec)
    assert r.returncode == 2
    assert f"error: {rec}:2: unknown button 'Jump'" in r.stderr


@emulator
def test_cli_missing_label_file_exits_2(built, tmp_path):
    rom, _, _ = built
    lone = tmp_path / "lone.nes"
    lone.write_bytes(rom.read_bytes())
    r = cli("run", lone, PAD_BUTTONS)
    assert r.returncode == 2
    assert f"error: label file not found: {tmp_path / 'lone.lbl'} (pass --labels)" in r.stderr

"""Task 4.3: one recorded session through the spike ROM (R50.2).
The spike maps controller 1 to the scripted Player (engine/src/main.c, `pad_step`) when t_pad_mode is set. The recording
test_harness/recordings/session_spike.txt plays both Room types; each Room is replayed twice and the per-frame state hashes
(harness/statehash.py, fields in lua/session_check.lua) must be equal. Every run also passes the 4.2 limits and the shared PPU
scroll check."""
import subprocess
import sys
from pathlib import Path
import pytest
from harness import load_symbols, parse_recording, run_rom
from harness.statehash import compare, record_from_info
HARNESS_DIR = Path(__file__).resolve().parents[1]
SESSION = HARNESS_DIR / "recordings" / "session_spike.txt"
SESSION_LUA = HARNESS_DIR / "lua" / "session_check.lua"
SCROLL_LUA = HARNESS_DIR / "lua" / "scroll_check.lua"
SESSION_FRAMES = 897            # length of the stored session; see the 4.3 guide for why
ROOMS = ["horizontal", "vertical"]
pytestmark = pytest.mark.emulator
def session_body(room: str) -> str:
    return f'SESSION_ROOM = "{room}"\n' + SCROLL_LUA.read_text() + "\n" + SESSION_LUA.read_text()
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    from nesbuild.spike import build_spike
    out = build_spike(tmp_path_factory.mktemp("session"))
    return out.rom, out.label_file, load_symbols(out.label_file)
def play(built, room, recording=None, timeout_s=120):
    rom, _, sym = built
    return run_rom(rom, sym, session_body(room), recording=recording or parse_recording(SESSION), timeout_s=timeout_s)
def write(tmp_path, text, name="rec.txt"):
    p = tmp_path / name
    p.write_text(text)
    return p
# ---- the controller mapping (not the session): one hold per case, the Player position after it ----
MAPPING = r"""
local ROOM = @ROOM@
at_frame(10, function()
  wr16("t_room_start", @START@); wr8("t_room_mode", ROOM); wr8("t_pad_mode", @PADMODE@); wr8("t_frame_mode", 1)
  if @PADMODE@ == 0 then wr8("t_player_dx", 5) end
end)
at_frame(#REC, function()
  info("pos", ROOM == 1 and rd16("player_x") or rd16("vplayer_y"))
  info("dx", rd8("t_player_dx"))
  expect_true("mapping run completed", true)
  finish()
end)
"""
def hold(buttons: str, frames: int) -> str:
    return "-\n" * 30 + (buttons + "\n") * frames + "-\n" * 6
def run_mapping(built, text, tmp_path, *, room, start=0, pad_mode=1):
    rom, _, sym = built
    body = MAPPING.replace("@ROOM@", "1" if room == "horizontal" else "2").replace("@START@", str(start)).replace("@PADMODE@", str(pad_mode))
    result = run_rom(rom, sym, body, recording=parse_recording(write(tmp_path, text)), timeout_s=60)
    assert result.ok, (result.failed, result.output[-600:])
    return int(result.info["pos"])
@pytest.mark.parametrize("room,buttons,frames,start,want", [
    ("horizontal", "Right", 10, 0, 20),            # walking: 2 pixels a frame
    ("horizontal", "Right+B", 3, 0, 48),           # running (B): 16 pixels a frame
    ("horizontal", "Left", 10, 100, 80),
    ("horizontal", "Left+B", 3, 100, 52),
    ("horizontal", "Left", 10, 0, 0),              # stops at the left end of the Room
    ("horizontal", "Right+B", 100, 0, 1295),       # stops at the right end (81 Metatiles of 16 pixels, minus 1)
    ("horizontal", "Left+Right", 10, 100, 100),    # both directions: no move
    ("horizontal", "Up+Down+A+Start+Select", 10, 100, 100),   # other buttons do nothing in a Horizontal Room
    ("vertical", "Down", 10, 0, 20),
    ("vertical", "Down+B", 3, 0, 48),
    ("vertical", "Up", 10, 100, 80),
    ("vertical", "Up+B", 3, 100, 52),
    ("vertical", "Down+B", 100, 0, 719),           # bottom end (45 rows of 16 pixels, minus 1)
    ("vertical", "Up+Down", 10, 100, 100),
    ("vertical", "Left+Right+A", 10, 100, 100),     # other buttons do nothing in a Vertical Room
])
def test_controller_moves_the_player(built, tmp_path, room, buttons, frames, start, want):
    assert run_mapping(built, hold(buttons, frames), tmp_path, room=room, start=start) == want
def test_with_pad_mode_off_the_buttons_do_nothing_and_the_harness_still_sets_the_step(built, tmp_path):
    # t_pad_mode = 0 is the default of every earlier test: the controller is not read, t_player_dx is the harness's (5 a frame)
    pos = run_mapping(built, hold("Left", 10), tmp_path, room="horizontal", start=100, pad_mode=0)
    assert pos > 100 and (pos - 100) % 5 == 0       # moved right by the harness's step in every logic frame; Left did nothing
# ---- the recording ----
def test_the_session_recording_has_the_documented_length():
    assert len(parse_recording(SESSION)) == SESSION_FRAMES
@pytest.mark.parametrize("room", ROOMS)
def test_session_passes_every_check(built, room):
    result = play(built, room)
    assert result.ok, (result.failed, result.output[-800:])
    assert result.info["frames"] == str(SESSION_FRAMES)
    assert result.info["measure_lag_frames"] == "0"                 # the 4.2 checks ran (and passed: result.ok)
    assert "measure_hw_stack_peak" in result.info
    assert any("PPU scroll check" in p for p in result.passed)       # the shared scroll check ran on the session
    assert any("both ends of the Room" in p for p in result.passed)
    assert any("Camera speeds" in p for p in result.passed)
@pytest.mark.parametrize("room", ROOMS)
def test_session_replays_twice_with_identical_per_frame_hashes(built, room):
    a, b = play(built, room), play(built, room)
    assert a.ok and b.ok, (a.failed, b.failed)
    ra, rb = record_from_info(a.info), record_from_info(b.info)
    assert len(ra.hashes) == len(rb.hashes) == SESSION_FRAMES
    assert compare(ra, rb) is None
    assert ra.hashes == rb.hashes and ra.final_hash == rb.final_hash
def test_the_two_rooms_do_not_give_the_same_hashes(built):
    h = record_from_info(play(built, "horizontal").info)
    v = record_from_info(play(built, "vertical").info)
    assert h.final_hash != v.final_hash
@pytest.mark.parametrize("room", ROOMS)
def test_one_changed_recording_line_is_reported_at_its_exact_frame(built, tmp_path, room):
    rec = parse_recording(SESSION)
    base = play(built, room)
    # change the first running frame (Right+B or Down+B) of the Room's axis to plain walking: the byte read in that frame differs
    run_bit = 0x01 if room == "horizontal" else 0x04
    k = next(i for i, b in enumerate(rec, start=1) if b == (0x40 | run_bit))
    changed = list(rec)
    changed[k - 1] = run_bit
    other = play(built, room, recording=changed)
    assert other.ok                                                # the changed session is still a valid run
    msg = compare(record_from_info(base.info), record_from_info(other.info))
    assert msg is not None
    assert msg.startswith(f"state hashes differ at frame {k} (first of "), msg
    assert f"pad {0x40 | run_bit} vs {run_bit}" in msg and "dx 16 vs 2" in msg, msg
# ---- the command ----
def cli(*args):
    return subprocess.run([sys.executable, "-m", "harness", *map(str, args)], cwd=HARNESS_DIR, capture_output=True, text=True, timeout=240)
def test_cli_replays_the_session_with_one_command(built):
    rom, labels, _ = built
    p = cli("run", rom, SESSION, "--script", SCROLL_LUA, "--script", SESSION_LUA, "--define", "SESSION_ROOM=vertical", "--timeout", "120")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "measured: " in p.stdout and "0 lag frames" in p.stdout
    assert f"state hash: 0x" in p.stdout and f"over {SESSION_FRAMES} frames" in p.stdout
    assert " failed" in p.stdout and ", 0 failed" in p.stdout
def test_cli_session_without_a_room_fails_with_a_clear_text(built):
    rom, _, _ = built
    p = cli("run", rom, SESSION, "--script", SCROLL_LUA, "--script", SESSION_LUA)
    assert p.returncode == 1
    assert "FAIL session room: SESSION_ROOM must be defined as horizontal or vertical (--define SESSION_ROOM=horizontal), got nil" in p.stdout
def test_cli_define_needs_name_and_value(built):
    rom, _, _ = built
    p = cli("run", rom, SESSION, "--define", "nonsense")
    assert p.returncode == 2
    assert "error: --define needs NAME=VALUE, got 'nonsense'" in p.stderr
def test_cli_define_name_must_be_an_identifier(built):
    rom, _, _ = built
    p = cli("run", rom, SESSION, "--define", "1x=3")
    assert p.returncode == 2
    assert "error: --define name '1x' is not a Lua identifier" in p.stderr

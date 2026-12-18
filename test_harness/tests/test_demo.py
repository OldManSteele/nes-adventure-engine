"""Task 4.5: the hardware test kit (R49.11, R49.12, R49.13, R49.16, R50.2; design 9.3, 4.2, 4.3).

The demo ROM is a build option of the spike sources (`build_spike(out, demo=True)`). It runs with no harness: nobody writes its
RAM, so it starts the Rooms itself, turns rendering on and cycles split test -> Horizontal Room -> Vertical Room -> split test.
These tests boot it and write NOTHING to its RAM (lua/demo_check.lua replaces wr8, wr16 and emu.write with a failure, and a test
proves that guard works). Controller input comes only from a recording.

Checked in the emulator, on the real PPU, APU and mapper state that Mesen reports:
  * every mode is reached in order, with rendering on and a picture that is not one flat colour;
  * the shared PPU scroll check (scroll_check.lua) passes in every mode;
  * tile row 2 of the HUD_Band (inside tile columns 1 to 30, the HUD_Safe_Area of R45.24) shows the mode, its state (AUTO, PAUSED, MANUAL), the
    cycle counter and the frame counter; tile row 3 is the stripe row; tile rows 0 and 1 and tile columns 0 and 31 carry no text;
  * the screen is blank, not half drawn, while a Room loads; lag frames happen only around a switch;
  * the sound update runs once per NMI and once per frame across a switch, the APU is written every frame, the music repeats
    every 240 updates (no stutter, no restart) and a sound effect plays on pulse 2 for each switch;
  * the vertical Room passes every distance to the wrap point, 1 to 207 scanlines;
  * pause, next mode, manual control and Start work through the controller;
  * the Player keeps out of the outer margin of a Room (R10.23): 16 pixels at the left and right ends, 16 lines at the bottom, in the timed sweep and
    in manual control with B held, and the Camera still reaches both ends of each Room;
  * the player marker (one 8x8 Sprite in the OAM_Shadow_Buffer) sits at the Player's screen position on every frame of both Rooms, is
    hidden in the split test and during a switch, never lies in the HUD_Band, reaches the PPU's OAM, and moves on the first frame of a press.
Host checks: the demo ROM builds byte-identical twice, the harness build does not contain the demo, the checklist and the
results template exist and name every spike item.
"""
import hashlib
import re
import shutil
from pathlib import Path

import pytest

from harness import load_symbols, parse_recording, run_rom
from nesbuild import spike as spike_mod
from nesbuild.spike import build_spike
from nesbuild.tools import REPO_ROOT

HARNESS_DIR = Path(__file__).resolve().parents[1]
LUA = HARNESS_DIR / "lua"
SCROLL_CHECK = (LUA / "scroll_check.lua").read_text()
APU_LOG = (LUA / "apu_log.lua").read_text()
DEMO_CHECK = (LUA / "demo_check.lua").read_text()
HARDWARE = HARNESS_DIR / "hardware"

# Frames of the demo's timer (engine/src/demo.c). The split test lasts DEMO_SPLIT_FRAMES, a Room sweep lasts as long as the Player
# needs to walk to the far end and run back, then DEMO_DWELL_FRAMES of rest. A full cycle of the three modes is a little over 31 s.
DEMO_SPLIT_FRAMES = 300
DEMO_DWELL_FRAMES = 60
SWITCH_MAX_FRAMES = 14               # the longest mode switch the test accepts; measured: 3 (split test), 11 (horizontal), 12 (vertical) frames
# R10.23: the Player stays out of the outer 16 pixels of a Room (the marker is 8x8 and the Player is its top left corner), so the Player's limits are
# 16 to 1272 in the 1296 pixel horizontal Room and 0 to 696 in the 720 pixel vertical Room (engine/src/demo.c: H_PLAYER_MIN and so on).
H_PLAYER_MIN, H_PLAYER_MAX = 16, 81 * 16 - 16 - 8
V_PLAYER_MIN, V_PLAYER_MAX = 0, 45 * 16 - 16 - 8
H_CAMERA_MAX, V_CAMERA_MAX = 81 * 16 - 256, 45 * 16 - 208
H_FORWARD = (H_PLAYER_MAX - H_PLAYER_MIN) // 2   # frames at 2 pixels a frame
H_BACK = (H_PLAYER_MAX - H_PLAYER_MIN + 15) // 16
V_FORWARD = V_PLAYER_MAX - V_PLAYER_MIN          # 1 pixel a frame, so that every distance to the wrap point occurs
V_BACK = (V_PLAYER_MAX - V_PLAYER_MIN + 15) // 16
# One full cycle plus a second stay in the split test: split, switch, horizontal sweep, switch, vertical sweep, switch, 150 frames.
SWEEP_FRAMES = 2100

emulator = pytest.mark.emulator


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    out = build_spike(tmp_path_factory.mktemp("demo"), demo=True)
    return out.rom, load_symbols(out.label_file), out


def font_tiles():
    """First Tile of '0' and of 'A' in the HUD pattern table: the one place that says it is engine/src/demo_font.inc."""
    text = (REPO_ROOT / "engine" / "src" / "demo_font.inc").read_text()
    digit = int(re.search(r"DEMO_TILE_DIGIT\s*=\s*\$([0-9A-Fa-f]+)", text).group(1), 16)
    letter = int(re.search(r"DEMO_TILE_LETTER\s*=\s*\$([0-9A-Fa-f]+)", text).group(1), 16)
    return digit, letter


def body(frames, *, modes="0,1,2,0", sfx=3, sweep=True, extra="", steady_from=480, press=False):
    digit, letter = font_tiles()
    head = (f"DEMO_FRAMES = {frames}\nDEMO_WANT_MODES = \"{modes}\"\nDEMO_WANT_SFX = {sfx}\nDEMO_SWEEP = {'true' if sweep else 'false'}\n"
            f"DEMO_PRESS = {'true' if press else 'false'}\nDEMO_SWITCH_MAX = {SWITCH_MAX_FRAMES}\nDEMO_STEADY_FROM = {steady_from}\nTILE_DIGIT = {digit}\nTILE_LETTER = {letter}\n")
    return SCROLL_CHECK + "\n" + APU_LOG + "\n" + head + DEMO_CHECK + "\n" + extra


def run_demo(rom, sym, text, *, recording=None, timeout=280):
    # allow_lag: the runner's lag and frame-cycle checks are whole-run switches. The demo's Room load takes several frames and runs with
    # the NMI doing only the sound update, so they stay off here and demo_check.lua restricts lag to the frames of a mode switch.
    return run_rom(rom, sym, text, recording=recording, timeout_s=timeout, allow_lag=True)


def failed_names(result):
    return [f.split(":")[0] for f in result.failed]


def build_with(tmp_path, monkeypatch, *edits):
    """Build the demo from a copy of the Engine with edits (file in engine/src, old text, new text): a fault for a negative control."""
    engine_copy = tmp_path / "engine"
    shutil.copytree(REPO_ROOT / "engine", engine_copy)
    for file, old, new in edits:
        path = engine_copy / "src" / file
        text = path.read_text()
        assert old in text, f"{file} has no {old!r}"
        path.write_text(text.replace(old, new, 1))
    monkeypatch.setattr(spike_mod, "ENGINE", engine_copy)
    out = build_spike(tmp_path / "broken", demo=True)
    return out.rom, load_symbols(out.label_file)


# ---- host checks ---------------------------------------------------------------------------------------------------------------------
def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_demo_rom_builds_byte_identical_twice(tmp_path):
    a = build_spike(tmp_path / "a", demo=True)
    b = build_spike(tmp_path / "b", demo=True)
    assert _digest(a.rom) == _digest(b.rom)
    assert a.rom.name == "demo.nes" and a.label_file.name == "demo.lbl" and a.map_file.name == "demo.map"


def test_the_demo_is_a_build_option_the_harness_build_has_none_of_it(tmp_path):
    harness = build_spike(tmp_path / "h")
    demo_out = build_spike(tmp_path / "d", demo=True)
    h, d = load_symbols(harness.label_file), load_symbols(demo_out.label_file)
    assert harness.rom.name == "spike.nes"
    assert "demo_mode" not in h and "demo_run" not in h and "t_frame_mode" in h
    assert "demo_mode" in d and "demo_run" in d and "t_frame_mode" not in d       # the demo has no harness controls
    assert _digest(harness.rom) != _digest(demo_out.rom)
    again = build_spike(tmp_path / "h2")
    assert _digest(harness.rom) == _digest(again.rom)


def test_the_demo_has_no_bank_stress_loop_and_is_a_clean_build(demo):
    rom, sym, out = demo
    assert "t_iters" not in sym                     # the stress loop's counter is not in the demo build
    assert out.rom.stat().st_size == 16 + 8 * 0x2000 + 0x2000


ITEMS = {                     # id -> words that must appear in the item's heading
    "H1": "boot", "H2": "stripes", "H3": "boundary", "H4": "wrap point", "H5": "smooth", "H6": "tempo",
    "H7": "sound effect", "H8": "manual", "H9": "pause",
}


def test_checklist_exists_and_names_every_spike_item():
    text = (HARDWARE / "checklist.md").read_text()
    for item, word in ITEMS.items():
        m = re.search(rf"^### {item}\b(.*)$", text, re.M)
        assert m, f"checklist.md has no '### {item}' heading"
        assert word in m.group(1).lower(), f"item {item} heading does not name '{word}': {m.group(1)!r}"
        section = text[m.end():].split("\n### ")[0].split("\n## ")[0]
        assert "**Look at:**" in section, f"item {item} has no 'Look at:'"
        assert "**Failure:**" in section, f"item {item} has no 'Failure:' (what counts as a failure)"
    first_two = text.index("## 1.")
    assert text.index("Mesen") < text.index("FCEUX") < text.index("Hardware for this gate"), "the order must be Mesen, FCEUX, then hardware"
    assert "more forgiving" in text
    assert "phone" in text.lower() and "video" in text.lower()
    assert "not on both" in text.lower() or "both real mmc3" in text.lower()
    assert first_two > 0


def test_results_template_has_the_r49_16_and_r49_12_fields():
    text = (HARDWARE / "results-template.md").read_text()
    for field in ["Date", "ROM build identifier", "Tester", "Hardware used", "Console model", "Cartridge",
                  "Firmware", "Mapper core version", "MMC3 chip revision", "ROM SHA-256"]:
        assert re.search(rf"^\| {re.escape(field)}\b", text, re.M), f"results-template.md has no field '{field}'"
    for item in ITEMS:
        assert re.search(rf"^\| {item}\b.*\| (pass|fail|PASS/FAIL)", text, re.M | re.I) or re.search(rf"^\| {item}\b", text, re.M), item
    assert "Pass or fail" in text or "PASS/FAIL" in text


def test_font_tile_numbers_agree_between_the_c_code_and_the_font_file():
    header = (REPO_ROOT / "engine" / "include" / "demo.h").read_text()
    c_digit = int(re.search(r"#define DEMO_TILE_DIGIT\s+(0x[0-9A-Fa-f]+)", header).group(1), 16)
    c_letter = int(re.search(r"#define DEMO_TILE_LETTER\s+(0x[0-9A-Fa-f]+)", header).group(1), 16)
    assert (c_digit, c_letter) == font_tiles()


def test_demo_figures_in_the_budget_file_match_the_demo_build(demo):
    """The demo build's RAM, zero page and bank use are recorded in ram-budget.md, apart from the spike figures (task 4.5)."""
    from nesbuild.memmap import fixed_banks, load_limits, measure, parse_segments
    _, _, out = demo
    segs = parse_segments(out.map_file.read_text())
    report = measure(segs)
    recorded = load_limits(REPO_ROOT / ".kiro" / "specs" / "nes-adventure-engine" / "ram-budget.md", section="Demo build")
    banks = fixed_banks(segs)
    assert recorded == {
        "demo_engine_zeropage_used": report.engine_zeropage,
        "demo_engine_ram_used": report.engine_ram,
        "demo_engine_reserve": report.engine_reserve,
        "demo_test_zeropage_used": report.test_zeropage,
        "demo_test_ram_used": report.test_ram,
        "demo_zeropage_used": report.zeropage_used,
        "demo_ram_used": report.ram_used,
        "demo_reserve": report.reserve,
        "demo_fixed_bank_e_used": banks["e_used"],
        "demo_fixed_bank_c_engine_used": banks["c_engine_used"],
        "demo_fixed_bank_c_test_used": banks["c_test_used"],
        "demo_fixed_bank_c_used": banks["c_used"],
        "demo_music_bank_used": segs["BANK5"].size,
    }
    limits = load_limits(REPO_ROOT / ".kiro" / "specs" / "nes-adventure-engine" / "ram-budget.md")
    assert report.zeropage_used <= limits["zeropage_max"] and report.ram_used <= limits["ram_max"] and report.reserve >= limits["reserve_min"]


# ---- the demo in the emulator ---------------------------------------------------------------------------------------------------------
@emulator
def test_the_guard_stops_a_script_that_writes_ram(demo):
    rom, sym, _ = demo
    result = run_demo(rom, sym, body(30, extra='at_frame(10, function() wr8("demo_mode", 1) end)'), timeout=60)
    assert any("the demo test must not write RAM: wr8 was called" in f for f in result.failed), result.failed
    assert result.exit_code != 0


@emulator
def test_full_cycle_no_ram_writes_every_mode_in_order(demo):
    rom, sym, _ = demo
    result = run_demo(rom, sym, body(SWEEP_FRAMES))
    print("demo run:", {k: v for k, v in result.info.items() if k.startswith("demo_")})
    assert result.ok, (result.failed, result.output[-800:])
    assert result.info["demo_modes"] == "0,1,2,0"
    assert result.info["demo_distances_seen"] == "207"
    assert result.info["demo_ppu_deferred"] == "0"


@emulator
def test_no_text_tile_outside_the_hud_safe_area_in_any_mode(demo):
    """R45.24: a text Tile may only lie in tile rows 2 and 3, columns 1 to 30, in the split test and both Rooms (demo_check.lua scans tile rows 0 to 3)."""
    rom, sym, _ = demo
    result = run_demo(rom, sym, body(SWEEP_FRAMES))
    assert result.info["demo_modes"] == "0,1,2,0"
    assert any(p.startswith("no text Tile outside the HUD_Safe_Area in any mode") for p in result.passed), (result.passed, result.failed)
    assert result.ok, [f[:300] for f in result.failed]
@emulator
def test_catches_text_in_a_hidden_tile_row(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("demo.c", "#define HUD_TEXT_ROW        0x2040", "#define HUD_TEXT_ROW        0x2020"))
    result = run_demo(rom, sym, body(420, modes="0,1", sfx=1, sweep=False, steady_from=240), timeout=120)
    assert any(f.startswith("no text Tile outside the HUD_Safe_Area in any mode") for f in result.failed), result.failed
@emulator
def test_run_twice_gives_the_same_figures(demo):
    rom, sym, _ = demo
    keys = ["demo_modes", "demo_mode_first_frames", "demo_sfx_ticks", "demo_scroll_frames", "demo_audio_ticks", "demo_logic_cycles_max"]
    a = run_demo(rom, sym, body(900, modes="0,1", sfx=1, sweep=False))
    b = run_demo(rom, sym, body(900, modes="0,1", sfx=1, sweep=False))
    assert a.ok and b.ok, (a.failed, b.failed)
    assert [a.info[k] for k in keys] == [b.info[k] for k in keys]


def controls_recording():
    """Frame-by-frame buttons: pause, resume, manual walk and run, A and B effects, Start, Select through all three modes."""
    lines = []

    def hold(buttons, n):
        lines.extend([buttons] * n)

    hold("-", 40)
    hold("A", 1); hold("-", 28)                 # f41 pause (A in the timed sweep), 28 frames paused
    hold("A", 1); hold("-", 29)                 # f70 resume
    hold("Right", 20); hold("Right+B", 5); hold("-", 15)       # f100 manual in the split test: walk 2, run 16, then still
    hold("A", 1); hold("-", 39)                 # f140 effect (A in manual control); the effect lasts 28 frames
    hold("B", 1); hold("-", 9)                  # f180 effect (B alone in manual control)
    hold("Start", 1); hold("-", 39)             # f190 back to the timed sweep
    hold("Select", 1); hold("-", 49)            # f230 next mode: horizontal Room
    hold("Right", 30); hold("Right+B", 10); hold("Left+B", 10); hold("-", 10)
    hold("Start", 1); hold("-", 20)
    hold("Select", 1); hold("-", 49)            # vertical Room
    hold("Down", 30); hold("Down+B", 10); hold("Up+B", 10); hold("-", 10)
    hold("Start", 1); hold("-", 20)
    hold("Select", 1); hold("-", 60)            # back to the split test
    return "\n".join(lines) + "\n"


@emulator
def test_controls_pause_manual_start_and_next_mode(demo, tmp_path):
    rom, sym, _ = demo
    rec = tmp_path / "controls.txt"
    rec.write_text(controls_recording())
    frames = len(parse_recording(rec))
    result = run_demo(rom, sym, body(frames, modes="0,1,2,0", sfx=5, sweep=False, steady_from=260), recording=parse_recording(rec))
    print("controls run:", {k: v for k, v in result.info.items() if k.startswith("demo_")})
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["demo_paused_frames"]) >= 25
    assert int(result.info["demo_manual_frames"]) >= 150
    assert int(result.info["demo_logic_cycles_max"]) < 29780
    assert {"2", "16"} <= set(result.info["demo_manual_speeds"].split(","))
    assert int(result.info["demo_auto_after_manual"]) == 3          # three Start presses returned to the timed sweep


# ---- negative controls: a demo that is wrong must be caught --------------------------------------------------------------------------
@emulator
def test_catches_a_demo_that_leaves_rendering_off(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("split.s", "    lda #$1E                ; background and sprites on", "    lda #$00                ; background and sprites on"))
    result = run_demo(rom, sym, body(120, modes="0", sfx=0, sweep=False), timeout=90)
    assert any(f.startswith("rendering is on outside a mode switch: frame") and "background rendering is off" in f for f in result.failed), result.failed
    assert any(f.startswith("the screen is not one flat colour: frame") and "1 colours on the screen" in f for f in result.failed), result.failed


@emulator
def test_catches_a_demo_that_skips_a_mode(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("demo.c", "(unsigned char)((demo_mode + 1) % DEMO_MODES)", "(unsigned char)((demo_mode + 2) % DEMO_MODES)"))
    result = run_demo(rom, sym, body(420, modes="0,1,2,0", sfx=3, sweep=False), timeout=120)
    assert any(f.startswith("the ROM reaches every mode in order: mode order: reached 0,2, want 0,1,2,0") for f in result.failed), result.failed


@emulator
def test_catches_a_switch_that_stops_the_sound_update(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("room.c", "#ifndef DEMO\n    PPU_CTRL = 0;", "#if 1\n    PPU_CTRL = 0;"))
    result = run_demo(rom, sym, body(380, modes="0,1", sfx=1, sweep=False), timeout=120)
    assert any(f.startswith("the sound-update count advances by exactly one per frame, across mode switches: frame") for f in result.failed), result.failed


# ---- the player marker (follow-up to 4.5: the Player has no Sprite, so manual control looked delayed) ------------------------------------
def marker_recording():
    """Select to the horizontal Room, pause, press Right once from the pause (manual), walk; the same in the vertical Room with Down."""
    lines = []

    def hold(buttons, n):
        lines.extend([buttons] * n)

    hold("-", 60)                               # a second of the split test
    hold("Select", 1); hold("-", 49)            # horizontal Room, timed sweep
    hold("A", 1); hold("-", 20)                 # pause: the marker must stand still
    hold("Right", 1); hold("-", 10)             # one press from the pause: the marker moves on the first frame
    hold("Right", 30); hold("-", 10)            # manual walk
    hold("Start", 1); hold("-", 20)
    hold("Select", 1); hold("-", 49)            # vertical Room
    hold("A", 1); hold("-", 20)
    hold("Down", 1); hold("-", 10)
    hold("Down", 30); hold("-", 120)
    return "\n".join(lines) + "\n"


@pytest.fixture(scope="module")
def sweep_run(demo):
    rom, sym, _ = demo
    return run_demo(rom, sym, body(SWEEP_FRAMES))


@emulator
def test_marker_is_at_the_players_screen_position_in_both_rooms_on_every_frame(sweep_run):
    result = sweep_run
    assert result.ok, ([f[:300] for f in result.failed], result.output[-400:])
    h, v = (int(n) for n in result.info["demo_marker_frames"].split(","))
    assert h >= 700 and v >= 750                       # the whole timed sweep of each Room, frame by frame
    assert int(result.info["demo_marker_ppu_checked"]) >= 1400     # and the PPU's OAM after the DMA


@emulator
def test_marker_is_hidden_in_the_split_test_and_during_switches(sweep_run):
    split_hidden, switch_hidden = (int(n) for n in sweep_run.info["demo_marker_hidden_frames"].split(","))
    assert split_hidden >= 400 and switch_hidden >= 20      # 450 frames of split test; three switches of 3, 11 and 12 frames


@emulator
def test_marker_moves_on_the_first_frame_of_a_press_and_stands_still_in_a_pause(demo, tmp_path):
    rom, sym, _ = demo
    rec = tmp_path / "marker.txt"
    rec.write_text(marker_recording())
    frames = len(parse_recording(rec))
    result = run_demo(rom, sym, body(frames, modes="0,1,2", sfx=2, sweep=False, steady_from=240, press=True), recording=parse_recording(rec))
    print("marker run:", {k: v for k, v in result.info.items() if k.startswith("demo_marker")})
    assert result.ok, ([f[:300] for f in result.failed], result.output[-400:])
    presses, paused = (int(n) for n in result.info["demo_marker_presses"].split(","))
    assert presses == 2 and paused >= 30


def run_to_both_ends_recording(direction_to_end, direction_back, frames_each):
    """Select to the Room (one Select per mode after the split test), then manual control: run (B held) to the far end and back, 16 pixels a frame."""
    lines = ["-"] * 60 + ["Select"] + ["-"] * 49
    if direction_to_end == "Down":
        lines += ["Select"] + ["-"] * 49
    lines += [f"{direction_to_end}+B"] * frames_each + ["-"] * 30 + [f"{direction_back}+B"] * frames_each + ["-"] * 130
    return "\n".join(lines) + "\n"
def room_ranges(result, room):
    """(Player min, Player max, Camera min, Camera max) of the Room (0 horizontal, 1 vertical) from the demo_room_ranges figure."""
    part = result.info["demo_room_ranges"].split(",")[room]
    p, c = part.split("/")
    return tuple(int(n) for n in p.split("-") + c.split("-"))
@emulator
def test_horizontal_player_keeps_16_pixels_from_both_ends_when_running_and_the_camera_reaches_both(demo, tmp_path):
    """R10.23, manual control with B held: 16 pixels a frame must not push the Player past 16 or 1272, and the Camera still reaches 0 and 1040."""
    rom, sym, _ = demo
    rec = tmp_path / "h_ends.txt"
    rec.write_text(run_to_both_ends_recording("Right", "Left", 100))
    frames = len(parse_recording(rec))
    result = run_demo(rom, sym, body(frames, modes="0,1", sfx=1, sweep=False, steady_from=240), recording=parse_recording(rec))
    assert result.ok, ([f[:300] for f in result.failed], result.output[-400:])
    assert room_ranges(result, 0) == (H_PLAYER_MIN, H_PLAYER_MAX, 0, H_CAMERA_MAX)
@emulator
def test_vertical_player_stands_16_lines_above_the_bottom_when_running_and_the_camera_reaches_both_ends(demo, tmp_path):
    """R10.23, manual control with B held: the Player stops at 696 (its bottom edge 16 above the Room bottom), the Camera still reaches 0 and 512."""
    rom, sym, _ = demo
    rec = tmp_path / "v_ends.txt"
    rec.write_text(run_to_both_ends_recording("Down", "Up", 60))
    frames = len(parse_recording(rec))
    result = run_demo(rom, sym, body(frames, modes="0,1,2", sfx=2, sweep=False, steady_from=240), recording=parse_recording(rec))
    assert result.ok, ([f[:300] for f in result.failed], result.output[-400:])
    assert room_ranges(result, 1) == (V_PLAYER_MIN, V_PLAYER_MAX, 0, V_CAMERA_MAX)
@emulator
def test_timed_sweep_ranges_follow_the_player_limits(sweep_run):
    """The timed sweep walks to the Player limits and the Camera reaches both Room ends in each Room."""
    assert room_ranges(sweep_run, 0) == (H_PLAYER_MIN, H_PLAYER_MAX, 0, H_CAMERA_MAX)
    assert room_ranges(sweep_run, 1) == (V_PLAYER_MIN, V_PLAYER_MAX, 0, V_CAMERA_MAX)
@emulator
def test_catches_a_player_limit_that_lets_the_marker_into_the_margin(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("demo.c", "#define H_PLAYER_MAX        ((room_width << 4) - METATILE - MARKER_SIZE)", "#define H_PLAYER_MAX        ((room_width << 4) - MARKER_SIZE)"))
    rec = tmp_path / "h_ends.txt"
    rec.write_text(run_to_both_ends_recording("Right", "Left", 100))
    frames = len(parse_recording(rec))
    result = run_demo(rom, sym, body(frames, modes="0,1", sfx=1, sweep=False, steady_from=240), recording=parse_recording(rec))
    assert any(f.startswith("the Player keeps out of the outer margin of both Rooms (R10.23)") for f in result.failed), result.failed
@emulator
def test_catches_a_marker_left_at_a_stale_position(tmp_path, monkeypatch):
    rom, sym = build_with(tmp_path, monkeypatch, ("demo.c", "marker_update();   /* every frame */", "/* stale marker */"))
    result = run_demo(rom, sym, body(420, modes="0,1", sfx=1, sweep=False, steady_from=240), timeout=120)
    assert any(f.startswith("the marker is at the Player's screen position on every frame of both Rooms: frame") for f in result.failed), result.failed

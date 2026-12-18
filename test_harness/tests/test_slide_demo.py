"""Task 13A.9: the slide in a playable ROM, games/slide_demo (`nesbuild build games/slide_demo --sprites`: the tour loop with the OAM builder, a copy of games/sprite_demo whose
Starting_State holds the slide Ability, whose hero has a `slide` Animation and whose Room start has low passages). The tests play controller input; the Lua script logs the Player
every frame (state, position, the hitbox height, the Animation id of the Player's record, the Room, the lag flag at the end of the frame's logic). Where a test needs the Player
elsewhere in the Room it writes the Player_Position once while the Player stands (marked in the test).
Room start (48 x 13 Metatiles, floor at row 11): a left wall (column 0) with a low ceiling over columns 1 and 2 (a dead-end alcove), a one-column low passage at column 8,
a two-column one at columns 14 and 15, a ledge (rows 9 and 10, columns 20 to 25) with a low ceiling over its last two columns, and the east Doorway (a Transition_Scroll to hub).
Long tests: none (each run is a few seconds)."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "games" / "slide_demo"
emulator = pytest.mark.emulator
RIGHT, LEFT, DOWN, UP, START, SELECT, B, A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
G, AIR, SL, T = 0, 1, 10, 8
SLIDE_ANIM = 11                         # the Animation id of `slide` (sprites.py BUILT_IN_ANIMATIONS)
HB_X, HB_W, STAND_H, LOW_H = 3, 10, 22, 12
BOOT = 40                               # frames before the first input (the Room is loaded and drawn)
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("slide_demo")
    assert build_project(DEMO, root / "build", sprites=True) == 0
    out = root / "build" / "slide_demo-sprites"
    return out / "slide_demo-sprites.nes", load_symbols(out / "slide_demo-sprites.lbl")
LUA = r"""
local log = {}
local lag = {}
emu.addMemoryCallback(function() lag[#lag + 1] = (emu.read(sym("lag_flag"), CPU) ~= 0) and "1" or "0" end, emu.callbackType.exec, sym("frame_end"))
on_frame(function(f)
  local w = TELEPORT[f]
  if w then wr16(sym("ph_x") + 1, w) end
  log[#log + 1] = string.format("%02x%04x%04x%02x%02x%02x", rd8("ph_state"), rd16(sym("ph_x") + 1), rd16(sym("ph_y") + 1), rd8("ph_hbh"), rd8("_pan"), rd8("rl_index"))
  if f == RUN_FRAMES then
    info("log", table.concat(log, ","))
    info("lag", table.concat(lag))
    finish()
    return true
  end
end)
"""
@dataclass
class Frame:
    state: int
    x: int
    y: int
    hbh: int
    anim: int
    room: int
def play(built, pads, teleport=None):
    rom, sym = built
    n = len(pads)
    tp = "TELEPORT = {" + ", ".join(f"[{f}] = {x}" for f, x in (teleport or {}).items()) + "}\n"
    result = run_rom(rom, sym, f"RUN_FRAMES = {n}\n" + tp + LUA, recording=pads, timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    frames = []
    for item in result.info["log"].split(","):
        b = bytes.fromhex(item)
        frames.append(Frame(b[0], b[1] << 8 | b[2], b[3] << 8 | b[4], b[5], b[6], b[7]))
    return frames, result.info["lag"]
def slide(direction):
    return [DOWN | direction | B] + [0] * 2
@emulator
def test_the_alcove_holds_the_player_low_until_a_slide_back_and_no_frame_lags(built):
    """Down + Left + B slides into the alcove at the left wall: the slide goes on under the low ceiling to the wall and stays low (SLIDING, the hitbox 12 tall,
    the slide Animation) while the Player cannot stand; Down + Right + B slides back out and the Player stands again. No frame of the run lags after the boot."""
    pads = [0] * BOOT + slide(LEFT) + [0] * 60 + slide(RIGHT) + [0] * 60
    frames, lag = play(built, pads)
    start = frames[BOOT - 1]
    assert start.state == G and start.hbh == STAND_H, start
    stuck = frames[BOOT + 50]
    assert stuck.state == SL and stuck.hbh == LOW_H and stuck.x + HB_X == 16 and stuck.anim == SLIDE_ANIM, stuck     # flush with the wall (column 0), under the ceiling
    assert all(f.state == SL and f.x == stuck.x for f in frames[BOOT + 40:BOOT + 63])
    out = frames[-1]
    assert out.state == G and out.hbh == STAND_H and out.x + HB_X >= 48 and out.anim != SLIDE_ANIM, out          # clear of the ceiling (columns 1 and 2)
    assert "1" not in lag[BOOT:], lag.index("1", BOOT)
@emulator
def test_a_wall_with_a_one_metatile_gap_stops_walking_and_a_slide_goes_through(built):
    """Column 8 (x 128 to 143) is solid down to row 9: walking right stops flush at it; a slide passes the gap under it and the Player stands on the far side."""
    pads = [0] * BOOT + [RIGHT] * 70 + slide(RIGHT) + [0] * 40
    frames, lag = play(built, pads)
    walk = frames[BOOT + 69]
    assert walk.state == G and walk.x + HB_X + HB_W == 128, walk
    end = frames[-1]
    assert end.state == G and end.hbh == STAND_H and end.x + HB_X >= 144, end
    assert any(f.state == SL and f.anim == SLIDE_ANIM for f in frames[BOOT + 70:])
    assert "1" not in lag[BOOT:]
@emulator
def test_a_slide_into_the_east_doorway_makes_the_transition_scroll_as_before(built):
    """The Player, put at x 725 in Room start while standing, slides right into the east Doorway (x 760): the Room_Transition starts during the slide as for a walk
    (IN_TRANSITION, with the standing hitbox given back) and the Player arrives in hub standing with the standing hitbox."""
    pads = [0] * BOOT + [0] * 5 + slide(RIGHT) + [0] * 160
    frames, _lag = play(built, pads, teleport={BOOT: 725})
    states = [f.state for f in frames]
    assert SL in states[BOOT:] and T in states[BOOT:]
    t = states.index(T, BOOT)
    assert frames[t].hbh == STAND_H and states[t - 1] == SL, frames[t - 1]
    end = frames[-1]
    assert end.room != frames[BOOT].room and end.state == G and end.hbh == STAND_H, end
# ------------------------------------------------------------------------------------------------ the Player shows its art (task 13A.9 follow-up)
CHR_LUA = r"""
RUN_FRAMES = 40
on_frame(function(f)
  if f == 38 then
    local t = {}
    for i = 0x1000, 0x13FF do t[#t + 1] = string.format('%02x', ppu_read(i)) end
    info('chr', table.concat(t))
  end
  if f == RUN_FRAMES then finish(); return true end
end)
"""
@emulator
@pytest.mark.parametrize("name", ["slide_demo", "sprite_demo"])
def test_the_sprite_tiles_0_to_63_are_the_shared_sprite_bank_so_the_player_shows_its_art(tmp_path, name):
    """crt0.s maps the Shared_Sprite_Bank (the 1 KB CHR bank of the `shared` Sprite Tiles, data/shared_sprite_chr.bin) as R2 in the -D SPRITES ROMs, as in the
    arena: the PPU sprite pattern table at $1000 to $13FF holds exactly those Tiles, so the Player's Sprites (Tiles 0 to 5 of the hero) show its sheet, not the
    stand-in bank's solid Tiles."""
    assert build_project(REPO / "games" / name, tmp_path / "build", sprites=True) == 0
    out = tmp_path / "build" / f"{name}-sprites"
    result = run_rom(out / f"{name}-sprites.nes", load_symbols(out / f"{name}-sprites.lbl"), CHR_LUA, recording=[0] * 40, timeout_s=60, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, result.failed
    assert bytes.fromhex(result.info["chr"]) == (out / "data" / "shared_sprite_chr.bin").read_bytes()

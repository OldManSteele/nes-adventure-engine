"""Task 9.7: a hazard Metatile hurts the Player in every Room type and size (R19.2, R10.24). The first version of the hazard test in playtest.c stopped at x 255 and y 207 (the
size of the 8.7 demo Room), so the spikes of games/tour_r3, which are in 48 and 64 Metatile wide Rooms past x 255, did nothing. The tests boot a tour ROM, put the Player on
a hazard cell and require that Health drops by the hazard damage (10) within 4 frames:
  - games/tour_r3, Room h0 (64 wide, Horizontal_Scrolling): the spikes at columns 18 and 23 (x 288 and 368);
  - a copy of games/tour_r3 that starts in its Vertical_Scrolling Room v9 (31 Metatiles tall, 496 pixels) with a spike on row 28 (y 448, past y 207);
The Non_Scrolling demo Room case is covered by test_playtest.py (five hazard hits)."""
import json
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
LUA = (HARNESS_DIR / "lua" / "tour_hazard.lua").read_text()
emulator = pytest.mark.emulator
HAZARD_DAMAGE = 10
HIT_BOX = dict(width=10, height=22, offset_x=3, offset_y=2)     # the hero of the tour projects (sprites.yaml)


def play(project: Path, tmp_path, x, y):
    assert build_project(project, tmp_path / "build", tour=True) == 0
    out = tmp_path / "build" / f"{project.name}-tour"
    rom, sym = out / f"{project.name}-tour.nes", load_symbols(out / f"{project.name}-tour.lbl")
    result = run_rom(rom, sym, f"HX = {x}\nHY = {y}\n" + LUA, timeout_s=200, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-800:])
    room, before, after, state = (int(v) for v in result.info["hazard"].split(","))
    return room, before, after, state


def first_room(game: Path, name: str, state_room: str) -> None:
    """Make `name` Room 0 (the tour boots in Room 0; the order of `rooms` in areas.yaml is the Room index) and the starting Room."""
    import re
    path = game / "config" / "areas.yaml"
    text = re.sub(r"(rooms: \[[^\]]*?)\b%s, ?|, ?%s\b" % (name, name), lambda m: m.group(1) if m.group(1) else "", path.read_text(), count=1)
    text = text.replace("rooms: [", f"rooms: [{name}, ", 1)
    path.write_text(text)
    state = game / "config" / "starting_state.yaml"
    state.write_text(re.sub(r"room: \w+", f"room: {state_room}", state.read_text()))


def on_cell(col, row_top_of_floor):
    """The Player Sprite position that stands on the floor whose top is at y `row_top_of_floor`, with the hitbox centered on Metatile column `col`."""
    return col * 16 + 8 - HIT_BOX["offset_x"] - HIT_BOX["width"] // 2, row_top_of_floor - HIT_BOX["height"] - HIT_BOX["offset_y"]


@emulator
@pytest.mark.parametrize("col", [18, 23])
def test_spikes_in_a_wide_horizontal_room_past_x_255_hurt(tmp_path, col):
    x, y = on_cell(col, 176)                                    # the floor of the generated Rooms: ground rows 11 and 12, top y 176
    room, before, after, _ = play(REPO / "games" / "tour_r3", tmp_path, x, y)
    assert room == 0 and before == 50 and after == before - HAZARD_DAMAGE, (room, before, after)


@emulator
def test_spikes_in_a_tall_vertical_room_past_y_207_hurt(tmp_path):
    game = tmp_path / "tour_r3"
    shutil.copytree(REPO / "games" / "tour_r3", game)
    path = game / "maps" / "v9.json"
    data = json.loads(path.read_text())
    layer = next(l for l in data["layers"] if l["type"] == "tilelayer")
    layer["data"][28 * data["width"] + 8] = 7                   # a spike on row 28, on the ground row 29
    path.write_text(json.dumps(data))
    first_room(game, "v9", "v9")
    x, y = on_cell(8, 464)
    room, before, after, _ = play(game, tmp_path, x, y)
    assert before == 50 and after == before - HAZARD_DAMAGE, (room, before, after)

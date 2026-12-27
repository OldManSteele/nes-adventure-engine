"""projectiles.yaml `free_outside_view` (proj.s PROJ_VIEW_FREE, game-wide): a Player projectile is freed when it hits a surface or when its center leaves the Camera_View, not by its lifetime.
games/mana_world is copied with the rule on, the `bullet` projectile living 255 frames, the Player in the Horizontal_Scrolling Room `start` and the brick step of that Room removed; lua/proj_view_free.lua walks to the middle of the Room,
fires the firebolt (wpn_sel 1) and logs every frame of the flight.
Checks: (a) a shot fired left into the wall of the Room is freed on the wall: its center is inside the view and its age is far below the lifetime; (b) a shot sent right with vx 127 (written into the
new slot after the spawn, so the open space is crossed in a few frames) is freed in the frame in which its center's screen x passes 255: the last live frame has the center inside the view, the next position
(x + vx) is outside, and the age is far below 255.
Long tests: none (about 1 minute)."""
from __future__ import annotations
import json
import re
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
pytestmark = pytest.mark.emulator
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("proj_view_free")
    dst = root / "mana_world"
    shutil.copytree(REPO / "games" / "mana_world", dst)
    p = dst / "config" / "projectiles.yaml"
    text = p.read_text().replace("lifetime: 24", "lifetime: 255")
    assert "lifetime: 255" in text
    p.write_text("free_outside_view: true\n" + text)
    m = dst / "maps" / "start.json"         # the brick step at columns 19 and 20 (rows 9 and 10) becomes sky, so the Player walks to the middle of the Room
    room = json.loads(m.read_text())
    layer = next(x for x in room["layers"] if x.get("type") == "tilelayer")
    for c, r in ((19, 9), (19, 10), (20, 10)):
        assert layer["data"][r * room["width"] + c] == 3
        layer["data"][r * room["width"] + c] = 1
    m.write_text(json.dumps(room))
    st = dst / "config" / "starting_state.yaml"
    text = st.read_text()
    text = re.sub(r"^room: .*$", "room: start", text, flags=re.M)
    text = re.sub(r"^entry_x: .*$", "entry_x: 24", text, flags=re.M)
    text = re.sub(r"^entry_y: .*$", "entry_y: 152", text, flags=re.M)
    st.write_text(text)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "mana_world-game"
def fire(built, face, sety, vx=0, vy=0):
    script = f"FACE = '{face}'\nSETY = {sety}\nVX = {vx}\nVY = {vy}\nSEL = 1\n" + (HARNESS_DIR / "lua" / "proj_view_free.lua").read_text()
    result = run_rom(built / "mana_world-game.nes", load_symbols(built / "mana_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return [[int(v) for v in result.info[f"f{i}"].split(",")] for i in range(1, int(result.info["n"]) + 1)]      # kind, xlo, xhi, ylo, yhi, age, cam, vcam
def screen_x(r):
    return ((r[2] << 4) | (r[1] >> 4)) - r[6]
def screen_y(r):
    return ((r[4] << 4) | (r[3] >> 4)) - r[7]
def live_and_end(rows):
    live = [r for r in rows if r[0] != 0]
    assert live, rows[:5]
    end = rows.index(live[-1]) + 1
    assert end < len(rows) and rows[end][0] == 0, "the shot was still live at the end of the log"
    return live, end
def test_a_shot_fired_at_a_wall_is_freed_on_the_wall(built):
    rows = fire(built, "left", 0)
    live, _ = live_and_end(rows)
    last = live[-1]
    assert 0 <= screen_x(last) <= 255 and 0 <= screen_y(last) < 208, (screen_x(last), screen_y(last))
    assert last[5] < 100, last
def test_a_shot_in_open_space_is_freed_when_its_center_leaves_the_view(built):
    vx = 127
    rows = fire(built, "right", 40, vx, 0)
    live, end = live_and_end(rows)
    last = live[-1]
    assert 0 <= screen_x(last) <= 255, screen_x(last)                       # not freed before the center left the view
    nxt = (((last[2] << 4) | (last[1] >> 4)) * 16 + (last[1] & 15) + vx) // 16 - last[6]   # the center one update later
    assert nxt > 255, (nxt, last)                                           # freed in the frame in which it left
    assert 0 <= screen_y(last) < 208 and last[5] < 100, last                # by the view, not by the Room's floor or the lifetime

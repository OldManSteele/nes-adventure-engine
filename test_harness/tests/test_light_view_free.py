"""The fireball of games/light_demo is freed when it hits a surface or when its center leaves the Camera_View, not by its lifetime (projectiles.yaml `free_outside_view: true` and `lifetime: 255` of
`bolt`, make_light_demo.py; proj.s PROJ_VIEW_FREE, game-wide: the pistol bullet is freed at the view edge too; a projectile above the top of the view is freed as well). games/light_demo is copied with the
Player in the Horizontal_Scrolling Room `start` (as test_light_run_lag.py); lua/light_demo_view.lua walks to the middle of the Room, fires and logs every frame of the flight.
Checks: (a) a fireball fired left into the wall of the Room is freed on the wall: its center is inside the view and its age is far below the lifetime; (b) a fireball sent right with vx 127 (written into the
new slot after the spawn, so the open space is crossed in a few frames) is freed in the frame in which its center's screen x passes 255: the last live frame has the center inside the view, the next position
(x + vx) is outside, and the age is far below 255; (c) the Light of the freed fireball goes dim (both projectile Light slots 255) a few frames later.
Long tests: none (about 1 minute)."""
from __future__ import annotations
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
    root = tmp_path_factory.mktemp("light_view_free")
    dst = root / "light_demo"
    shutil.copytree(REPO / "games" / "light_demo", dst)
    st = dst / "config" / "starting_state.yaml"
    text = st.read_text()
    text = re.sub(r"^room: .*$", "room: start", text, flags=re.M)
    text = re.sub(r"^entry_x: .*$", "entry_x: 24", text, flags=re.M)
    text = re.sub(r"^entry_y: .*$", "entry_y: 152", text, flags=re.M)
    st.write_text(text)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "light_demo-game"
def fire(built, face, sety, vx=0, vy=0):
    script = f"FACE = '{face}'\nSETY = {sety}\nVX = {vx}\nVY = {vy}\n" + (HARNESS_DIR / "lua" / "light_demo_view.lua").read_text()
    result = run_rom(built / "light_demo-game.nes", load_symbols(built / "light_demo-game.lbl"), script, save_ram=bytes(8192), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return [[int(v) for v in result.info[f"f{i}"].split(",")] for i in range(1, int(result.info["n"]) + 1)]      # kind, xlo, xhi, ylo, yhi, age, cam, vcam, lt1, lt2, lt_pt
def screen_x(r):
    return ((r[2] << 4) | (r[1] >> 4)) - r[6]
def screen_y(r):
    return ((r[4] << 4) | (r[3] >> 4)) - r[7]
def live_and_end(rows):
    live = [r for r in rows if r[0] != 0]
    assert live, rows[:5]
    end = rows.index(live[-1]) + 1
    assert end < len(rows) and rows[end][0] == 0, "the fireball was still live at the end of the log"
    return live, end
def test_a_fireball_fired_at_a_wall_is_freed_on_the_wall(built):
    rows = fire(built, "left", 0)
    live, _ = live_and_end(rows)
    last = live[-1]
    assert 0 <= screen_x(last) <= 255 and 0 <= screen_y(last) < 208, (screen_x(last), screen_y(last))
    assert last[5] < 100, last
def test_a_fireball_in_open_space_is_freed_when_its_center_leaves_the_view(built):
    vx = 127
    rows = fire(built, "right", 40, vx, 0)
    live, end = live_and_end(rows)
    last = live[-1]
    assert 0 <= screen_x(last) <= 255, screen_x(last)                       # not freed before the center left the view
    nxt = (((last[2] << 4) | (last[1] >> 4)) * 16 + (last[1] & 15) + vx) // 16 - last[6]   # the center one update later
    assert nxt > 255, (nxt, last)                                           # freed in the frame in which it left
    assert 0 <= screen_y(last) < 208 and last[5] < 100, last                # by the view, not by the Room's floor or the lifetime
def test_the_light_of_a_freed_fireball_goes_dim(built):
    rows = fire(built, "right", 40, 127, 0)
    _, end = live_and_end(rows)
    assert any(r[8] != 255 or r[9] != 255 for r in rows[:end]), "the fireball never had a Light"
    assert all(r[8] == 255 and r[9] == 255 for r in rows[end + 6:end + 12]), rows[end:end + 12]

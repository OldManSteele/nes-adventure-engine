"""Task 28.5, fix after 28.5: the trailing Light while running. games/light_demo (copied; the Player starts in the Horizontal_Scrolling Room `start` instead of `climb`) with the Player's Light
(torch) on: the Player fires the fireball (max_projectiles 1, light_radius 1, lights.max_bytes_per_frame 2) standing, running right and running left. lua/light_run_lag.lua logs every frame of the
flight: the cell of the projectile (proj_xhi), the applied cell of its Light slot (lt_ax) and the radius that was applied (lt_ar). Four phases of the shot (PRE = 0, 4, 8, 12 frames later) per mode.
Before the fix lt_start served the slot 0 first: the Player's Light, which moves a cell every ~10 frames while the Player runs, took the one-flight-at-a-time cursor and the fireball's Light was first lit
up to 10 frames after the shot and trailed up to 4 or 5 cells (standing: first lit within 2 frames, at most 2 cells behind). Now the highest dirty slot goes first; the only wait left is the flight that was
already running at the shot (measured 2 to 6 frames running, at most 2 cells behind). light_frame also keeps a frame with a Streaming entry pending quiet while an Enemy is live (test_light_worst.py: no lag).
Checks: (a) in every phase the first frame with the fireball's Light applied is no later than 7 frames after the shot (standing 2); (b) the most cells that the applied Light is behind the projectile
(frames with the Light applied) while running is no more than while standing (2); (c) no lag frame. The cell-for-cell checks of the pictures are test_light_world.py, test_light_spell.py and test_light_vworld.py.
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
PHASES = (0, 4, 8, 12)
FRAMES = 30
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("light_run_lag")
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
def shoot(built, mode, pre):
    script = f"MODE = '{mode}'\nTORCH = 1\nEXTRA = {FRAMES}\nPRE = {pre}\n" + (HARNESS_DIR / "lua" / "light_run_lag.lua").read_text()
    result = run_rom(built / "light_demo-game.nes", load_symbols(built / "light_demo-game.lbl"), script, save_ram=bytes(8192), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    rows = [[int(v) for v in result.info[f"f{i}"].split(",")] for i in range(1, int(result.info["n"]) + 1)]      # slot, projectile cell, current cx, applied ax, current r, applied r, ...
    assert int(result.info["lag"]) == 0
    first = next(i for i, r in enumerate(rows, 1) if r[5] != 255 and r[1] >= 0)
    behind = max(abs(r[1] - r[3]) for r in rows if r[5] != 255 and r[1] >= 0)
    return first, behind
@pytest.fixture(scope="module")
def figures(built):
    return {(m, p): shoot(built, m, p) for m in ("stand", "right", "left") for p in PHASES}
def test_standing_figures(figures):
    for p in PHASES:
        first, behind = figures[("stand", p)]
        assert first <= 2 and behind <= 2, (p, first, behind)
@pytest.mark.parametrize("mode", ["right", "left"])
def test_running_lights_the_fireball_as_soon_as_standing_does(figures, mode):
    stand_behind = max(figures[("stand", p)][1] for p in PHASES)
    for p in PHASES:
        first, behind = figures[(mode, p)]
        assert first <= 7, (mode, p, first)                  # before the fix: up to 10
        assert behind <= stand_behind, (mode, p, behind, stand_behind)      # before the fix: up to 5

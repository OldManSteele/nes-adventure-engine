"""Task 28.8: the hover in the game ROM (R57; games/levitate_world, `nesbuild build games/levitate_world --game`). The Room `field` (48 x 13 Metatiles) has a pit of 7 Metatiles (112 pixels)
with a ledge beyond it, two Metatiles higher than the floor, and the Starting_State holds the Ability Levitate (90 frames). lua/levitate_world.lua walks to the pit edge, jumps, releases, and
presses A again and holds it (RIGHT held throughout). The tests check, in the real game loop (the Ability_Mask wiring of game.c, the title and the Room load included):
  - with the Ability the Player crosses the pit and stands on the ledge, the hover runs exactly 90 frames (ph_lev_t counts 89 down to 0 with ph_y unchanged), gravity resumes after it, and the
    route has no lag frame;
  - the same project built without the Ability (and without the Starting_State entry) does not cross: the Player ends in the pit;
  - two runs of the same route give the same records (determinism).
Long tests: none (about 1 minute: two builds, three runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "levitate_world"
pytestmark = pytest.mark.emulator
SETTLE, EDGE_X, HOLD1, GAP, ROUTE_FRAMES = 30, 150, 12, 2, 400
LEDGE_X, FRAMES = 19 * 16, 90
def build(tmp_path_factory, name, with_ability):
    root = tmp_path_factory.mktemp(name)
    dst = root / "levitate_world"
    shutil.copytree(PROJECT, dst)
    if not with_ability:
        (dst / "config" / "abilities.yaml").write_text("abilities:\n  - {name: Canteen, id: 10, effect: key, message: msg.canteen}\n")
        st = dst / "config" / "starting_state.yaml"
        st.write_text(st.read_text().replace("abilities: [Levitate]\n", ""))
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "levitate_world-game"
@pytest.fixture(scope="module")
def with_rom(tmp_path_factory):
    return build(tmp_path_factory, "levitate_with", True)
@pytest.fixture(scope="module")
def without_rom(tmp_path_factory):
    return build(tmp_path_factory, "levitate_without", False)
def go(built, has_hover):
    prelude = f"SETTLE, EDGE_X, HOLD1, GAP, ROUTE_FRAMES, LEDGE_X = {SETTLE}, {EDGE_X}, {HOLD1}, {GAP}, {ROUTE_FRAMES}, {LEDGE_X}\nHAS_HOVER = {'true' if has_hover else 'false'}\n"
    script = prelude + (HARNESS_DIR / "lua" / "levitate_world.lua").read_text()
    result = run_rom(built / "levitate_world-game.nes", load_symbols(built / "levitate_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=250, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    route = [tuple(int(v) for v in p.split(",")) for p in result.info["route"].split(";")]
    return {"route": route, "lag": int(result.info["lag"])}
@pytest.fixture(scope="module")
def runs(with_rom):
    return go(with_rom, True), go(with_rom, True)
def test_with_the_ability_the_player_crosses_the_pit_and_stands_on_the_ledge(runs):
    x, y, state, *_ = runs[0]["route"][-1]
    assert state == 0 and x > LEDGE_X and y == 9 * 16 - 2 - 22, runs[0]["route"][-5:]      # on the ledge: the hitbox bottom on the top of row 9
def test_the_hover_lasts_exactly_the_configured_frames_and_gravity_resumes(runs):
    route = runs[0]["route"]
    timer = [r[3] for r in route]
    start = next(i for i, t in enumerate(timer) if t)
    assert timer[start] == FRAMES - 1 and timer[start:start + FRAMES] == list(range(FRAMES - 1, -1, -1)), timer[start:start + FRAMES + 2]
    hover = route[start:start + FRAMES]
    assert len({r[1] for r in hover}) == 1 and all(r[5] == 1 and r[4] == 1 for r in hover)       # y constant, the Ability is held, the hover is used
    after = route[start + FRAMES:start + FRAMES + 12]
    assert after[-1][1] > hover[0][1] or after[-1][2] == 0                                       # gravity pulls the Player down (or it already stands)
    assert all(r[3] == 0 for r in route[start + FRAMES:])                                        # no second hover while A stays held
def test_the_route_has_no_lag_frame(runs):
    assert runs[0]["lag"] == 0
def test_without_the_ability_the_player_does_not_cross(without_rom):
    r = go(without_rom, False)
    x, y, state, *_ = r["route"][-1]
    assert x < LEDGE_X and y > 9 * 16, r["route"][-5:]
def test_two_runs_of_the_same_route_are_equal(runs):
    assert runs[0] == runs[1]

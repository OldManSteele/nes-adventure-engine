"""Task 13A.3 part C: the lasso rope (engine/src/oam_build.s, the effects category; Tile $5E of engine/src/chr.s). Built on a copy of games/arena (`nesbuild build <copy> --arena`) whose Starting_State names the melee
Main_Weapon `sword` and whose lasso has range 120 (so a pull can need more than 8 Tiles; the stock arena's range is 64). One emulator run (test_harness/lua/arena_rope.lua) records, at frame_end of every pass, the
Player state, the Swing phase, the lag flag and the OAM entries of the rope Tile and of the ring Tile, in four cases in the lasso Room:
 - `atk`: the attack press (B with the Main_Weapon selected) under the first Grapple_Point swings the sword, never grapples (R23.39 unchanged) and draws no rope;
 - `pull`: SELECT chooses the lasso, B pulls; during the pull the rope has a Tile every 8 pixels on the line from the hitbox centre to the point, none before or after;
 - `miss`: SELECT then B where no point is in reach: no pull, no rope;
 - `far`: a pull of 85 pixels (10 positions on the line): at most 8 rope Tiles in every pass.
No pass of a pull is a lag frame. The Build_Tool checks (the effects allowance) are in build_tool/tests/test_sprite_budget_rope.py. Long tests: none."""
import json
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
GRAPPLING, ROPE_MAX = 9, 8
SPECIALS = [s["name"] for s in yaml.safe_load((ARENA / "config" / "weapons.yaml").read_text())["special_items"]]
POINTS = [(o["x"], o["y"]) for layer in json.loads((ARENA / "maps" / "lasso.json").read_text())["layers"] if layer["type"] == "objectgroup"
          for o in layer["objects"] if o.get("class") == "Grapple_Point"]
L1, L2 = POINTS
LUA = (f"local LASSO_SEL = {SPECIALS.index('lasso') + 1}\nlocal POINTS_L1_X = {L1[0]}\nlocal FAR_X = {L2[0] - 8}\n" + (HARNESS_DIR / "lua" / "arena_rope.lua").read_text())
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_rope")
    game = root / "arena"
    shutil.copytree(ARENA, game)
    start = game / "config" / "starting_state.yaml"
    start.write_text(start.read_text().replace("main_weapon: pistol", "main_weapon: sword"))
    weapons = game / "config" / "weapons.yaml"
    text = weapons.read_text()
    assert "range: 64" in text
    weapons.write_text(text.replace("range: 64", "range: 120"))
    assert build_project(game, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), LUA, timeout_s=290, allow_lag=True)       # the Room loads lag by design; the pull's passes are checked here
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def records(run, name):
    """[(state, swing phase, lag, centre x, centre y, camera, [rope Tiles (y, x)], [rings (y, x)])] of the passes of a case."""
    out = []
    for rec in run.info[name].split(";"):
        f = rec.split(",")
        v = [int(a) for a in f[:10]]
        rope = [tuple(int(c) for c in a.split("/")) for a in f[10:] if not a.startswith("R:")]
        rings = [tuple(int(c) for c in a[2:].split("/")) for a in f[10:] if a.startswith("R:")]
        out.append((v[0], v[1], v[2], v[3] + v[5] + v[7] // 2, v[4] + v[6] + v[8] // 2, v[9], rope, rings))
    return out
def expected(point, cx, cy, cam):
    """The OAM (y, x) of each rope Tile on the line from the centre to the point: a Tile every 8 pixels along the longer axis, top left 4 pixels from its centre, OAM Y one above the Playfield row plus 32."""
    dx, dy = point[0] - cx, point[1] - cy
    d = max(abs(dx), abs(dy))
    return [(round(cy + dy * 8 * k / d) - 4 + 31, round(cx + dx * 8 * k / d) - 4 - cam) for k in range(1, min(d // 8, 16) + 1)]
def near(got, want, tol=2):
    return abs(got[0] - want[0]) <= tol and abs(got[1] - want[1]) <= tol
@emulator
def test_the_lasso_is_chosen_with_select_and_B_pulls_the_player_along_a_rope_of_tiles_on_the_line(run):
    assert int(run.info["sel_pull"]) == SPECIALS.index("lasso") + 1
    rs = records(run, "pull")
    pull = [r for r in rs if r[0] == GRAPPLING]
    assert len(pull) >= 5, [r[0] for r in rs]
    assert max(len(expected(L1, r[3], r[4], r[5])) for r in pull) >= 4                  # the pull starts 37 pixels below the point
    for st, _sw, _lag, cx, cy, cam, rope, _rings in pull:
        want = expected(L1, cx, cy, cam)
        assert len(rope) == len(want), (rope, want)
        for tile in rope:
            assert any(near(tile, w) for w in want), (tile, want)
        for w in want:
            assert any(near(tile, w) for tile in rope), (w, rope)
@emulator
def test_there_is_no_rope_before_the_press_or_after_the_pull_ends(run):
    rs = records(run, "pull")
    first = next(i for i, r in enumerate(rs) if r[0] == GRAPPLING)
    last = max(i for i, r in enumerate(rs) if r[0] == GRAPPLING)
    assert last + 5 < len(rs)
    for r in rs[:first] + rs[last + 1:]:
        assert r[6] == [], r
    assert all(r[7] for r in rs)                                            # the rings stay at the points, during the pull too
@emulator
def test_a_miss_draws_no_rope_and_starts_no_pull(run):
    rs = records(run, "miss")
    assert len(rs) >= 30
    assert all(r[0] != GRAPPLING and r[6] == [] for r in rs)
@emulator
def test_a_pull_that_needs_more_than_8_positions_draws_at_most_8_rope_tiles(run):
    rs = records(run, "far")
    pull = [r for r in rs if r[0] == GRAPPLING]
    assert len(pull) >= 10
    assert len(expected(L2, pull[0][3], pull[0][4], pull[0][5])) > ROPE_MAX
    counts = [len(r[6]) for r in pull]
    assert max(counts) == ROPE_MAX and all(c <= ROPE_MAX for c in counts), counts
    for _st, _sw, _lag, cx, cy, cam, rope, _rings in pull:
        want = expected(L2, cx, cy, cam)
        assert all(any(near(t, w) for w in want) for t in rope), (rope, want)
    assert all(r[6] == [] for r in rs if r[0] != GRAPPLING)
@emulator
def test_no_pass_of_a_pull_is_a_lag_frame(run):
    for name in ("pull", "far"):
        pull = [r for r in records(run, name) if r[0] == GRAPPLING]
        assert pull and all(r[2] == 0 for r in pull), name
@emulator
def test_the_attack_press_near_a_grapple_point_swings_the_main_weapon_and_does_not_grapple(run):
    rs = records(run, "atk")
    assert len(rs) >= 30
    assert any(r[1] != 0 for r in rs), "no Swing"
    assert all(r[0] != GRAPPLING and r[6] == [] for r in rs)

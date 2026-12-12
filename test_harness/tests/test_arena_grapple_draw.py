"""Engine fix list item 6: the Grapple_Points of the arena ROM (`nesbuild build games/arena --arena`) are drawn. grapple_draw (engine/src/arena_draw_a.s) draws the n-th Grapple_Point of the
loaded Room in OAM entry 48 + n as the ring Tile $07 (engine/src/chr.s, sprite palette 1), its 8 by 8 box centred on the point; points off the screen and the entries past the Room's points
are hidden. One emulator run (test_harness/lua/arena_grapple_draw.lua): the armory (no point), the lasso Room with the Camera at 0, and with the Camera scrolled right. Expected values come
from the Grapple_Point objects of games/arena/maps/*.json, not from an earlier run. Needs cc65 and Mesen like the other harness tests. Long tests: none."""
import json
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, TOP, RING_TILE, RING_ATTR, FIRST, COUNT = 0xFF, 31, 0x07, 1, 48, 8
def points(room):
    doc = json.loads((ARENA / "maps" / f"{room}.json").read_text())
    return [(o["x"], o["y"]) for layer in doc["layers"] if layer["type"] == "objectgroup" for o in layer["objects"] if o.get("class") == "Grapple_Point"]
@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("arena_grapple_draw")
    assert build_project(ARENA, root / "build", arena=True) == 0
    out = root / "build" / "arena-arena"
    result = run_rom(out / "arena-arena.nes", load_symbols(out / "arena-arena.lbl"), (HARNESS_DIR / "lua" / "arena_grapple_draw.lua").read_text(), timeout_s=120, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return result
def snap(run, name):
    cam, entries = run.info["g_" + name].split(";")
    return int(cam), [tuple(int(v) for v in e.split("/")) for e in entries.split()]
def expected(pts, cam):
    """OAM (y, tile, attr, x) of entries 48 to 55 for the points of a Horizontal_Scrolling or Non_Scrolling Room with the Camera at x cam (the y Camera is 0)."""
    out = []
    for n in range(COUNT):
        if n < len(pts):
            sx, sy = pts[n][0] - 4 - cam, pts[n][1] - 4
            if 0 <= sx <= 248 and 0 <= sy <= 200:
                out.append((sy + TOP, RING_TILE, RING_ATTR, sx))
                continue
        out.append(None)
    return out
def check(entries, want):
    for n, (e, w) in enumerate(zip(entries, want)):
        if w is None:
            assert e[0] == HIDDEN, (n, e)
        else:
            assert e == w, (n, e, w)
@emulator
def test_a_room_without_grapple_points_draws_no_ring(run):
    assert points("armory") == []
    _, entries = snap(run, "armory")
    assert all(e[0] == HIDDEN for e in entries), entries
@emulator
def test_every_grapple_point_of_the_lasso_room_is_drawn_as_a_ring_centred_on_it(run):
    pts = points("lasso")
    assert len(pts) == 2
    cam, entries = snap(run, "lasso_0")
    want = expected(pts, cam)
    assert sum(w is not None for w in want) == 2, (cam, want)                                  # both on the screen near the left end
    check(entries, want)
@emulator
def test_a_ring_follows_the_camera_and_is_hidden_off_the_screen(run):
    pts = points("lasso")
    cam0, _ = snap(run, "lasso_0")
    cam, entries = snap(run, "lasso_far")
    assert cam > cam0
    want = expected(pts, cam)
    check(entries, want)
    assert any(w is None for w in want[:2]), (cam, want)                                       # at least one point left the screen

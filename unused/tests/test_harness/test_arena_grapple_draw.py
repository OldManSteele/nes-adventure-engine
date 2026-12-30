"""Engine fix list item 6: the Grapple_Points of the arena ROM (`nesbuild build games/arena --arena`) are drawn. Task 13.3 part F2: the OAM builder (engine/src/oam_build.s, effects category) draws the Grapple_Points of the
loaded Room from the Room blob, each as the ring Tile $5D (engine/src/chr.s, sprite palette 1), its 8 by 8 box centred on the point, compact behind the other categories (no fixed entry 48 + n) and in the order of the flicker start;
a point off the screen takes no entry. One emulator run (test_harness/lua/arena_grapple_draw.lua): the armory (no point), the lasso Room with the Camera at 0, and with the Camera scrolled right. Expected values come
from the Grapple_Point objects of games/arena/maps/*.json, not from an earlier run. Needs cc65 and Mesen like the other harness tests. Long tests: none."""
import json
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
ARENA = HARNESS_DIR.parent / "games" / "arena"
emulator = pytest.mark.emulator
HIDDEN, TOP, RING_TILE, RING_ATTR = 0xFF, 31, 0x5D, 1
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
    """The OAM entries (y, tile, attr, x) of the rings for the points of a Horizontal_Scrolling or Non_Scrolling Room with the Camera at x cam (the y Camera is 0); the points off the screen have none."""
    out = []
    for px, py in pts:
        sx, sy = px - 4 - cam, py - 4
        if 0 <= sx <= 248 and 0 <= sy <= 200:
            out.append((sy + TOP, RING_TILE, RING_ATTR, sx))
    return out
def check(entries, want):
    assert sorted(entries) == sorted(want), (entries, want)                                  # each ring once; the order is the flicker start's
@emulator
def test_a_room_without_grapple_points_draws_no_ring(run):
    assert points("armory") == []
    _, entries = snap(run, "armory")
    assert entries == [], entries
@emulator
def test_every_grapple_point_of_the_lasso_room_is_drawn_as_a_ring_centred_on_it(run):
    pts = points("lasso")
    assert len(pts) == 2
    cam, entries = snap(run, "lasso_0")
    want = expected(pts, cam)
    assert len(want) == 2, (cam, want)                                                         # both on the screen near the left end
    check(entries, want)
@emulator
def test_a_ring_follows_the_camera_and_is_hidden_off_the_screen(run):
    pts = points("lasso")
    cam0, _ = snap(run, "lasso_0")
    cam, entries = snap(run, "lasso_far")
    assert cam > cam0
    want = expected(pts, cam)
    check(entries, want)
    assert len(want) < 2, (cam, want)                                                          # at least one point left the screen

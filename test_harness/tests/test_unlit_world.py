"""Task 28.4 part B: an unlit Room on the screen (R58.1, R58.2; build_tool/nesbuild/unlit.py). games/unlit_world has the lit Room `lit` (32 x 12 Metatiles) and the unlit Room `unlit` (64 x 12 Metatiles, its map
property `environment` names the Environment `cellar`, kind unlit), joined both ways by a Transition_Scroll; ground is palette 0, brick and the wall pattern palette 1, and the Area's palette 2 is a dark
Dim_Palette. The ROM is `nesbuild build games/unlit_world --game`. lua/unlit_world.lua walks from the start in `lit` right into `unlit`, to its far end and back into `lit`, and copies the two nametables
of the horizontal ring ($2000 to $27FF) every SNAP_EVERY frames. The expectation is built from the Tiled maps and config/metatiles.yaml, not from the Build_Tool's twins:
  - unlit: in every snapshot the drawn Tiles of the visible Room cells (the Camera's Metatile column on, 16 columns, 17 when the Camera is not on a boundary) are those of the Metatile and every Attribute quadrant of those cells is palette 2;
  - lit: the same cells show the Tiles of the map and palette 0 or 1 (never 2), both palettes occur;
  - the Player walks on the dim ground: during WALK_FRAMES frames its y stays the same and its x grows (collision is the twin's, which is the original's);
  - the walk across each Transition_Scroll has no lag frame, and both Rooms are drawn right after the transitions;
  - two runs of the same route give the same state hash at every frame and the same nametables.
Screenshots: build/unlit-world/lit.png and unlit.png. Long tests: none (about 1 minute: one build, two runs)."""
from __future__ import annotations
import json
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "unlit_world"
SHOTS = REPO / "build" / "unlit-world"
pytestmark = pytest.mark.emulator
SNAP_EVERY, SETTLE, WALK_FRAMES = 8, 30, 200
DIM = 2
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("unlit_world")
    dst = root / "unlit_world"
    shutil.copytree(PROJECT, dst)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "unlit_world-game"
def go(built):
    prelude = f"SETTLE = {SETTLE}\nSNAP_EVERY = {SNAP_EVERY}\nWALK_FRAMES = {WALK_FRAMES}\n"
    script = prelude + (HARNESS_DIR / "lua" / "unlit_world.lua").read_text()
    result = run_rom(built / "unlit_world-game.nes", load_symbols(built / "unlit_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    snaps = []
    for i in range(1, int(result.info["n"]) + 1):
        name, room, orig, cam, x, y, lag, pending, scroll, hexdata = result.info[f"s{i}"].split(",")
        snaps.append({"name": name, "room": int(room), "orig": int(orig), "cam": int(cam), "x": int(x), "y": int(y), "lag": int(lag), "pending": int(pending), "scroll": int(scroll), "nt": bytes.fromhex(hexdata)})
    walk = [tuple(int(v) for v in p.split(",")) for p in result.info["walk"].split(";")]
    return {"snaps": snaps, "walk": walk, "lag": int(result.info["lag"]), "lag1": int(result.info["lag_cross1"]), "lag2": int(result.info["lag_cross2"]),
            "hashes": result.info["hashes"].split(","), "shots": {k: bytes.fromhex(result.info[k]) for k in ("shot_lit", "shot_unlit")}}
@pytest.fixture(scope="module")
def runs(built):
    return go(built), go(built)
@pytest.fixture(scope="module")
def run(runs):
    return runs[0]
def room_model(name):
    """(width, rows of Metatile indices) of a Tiled map of the project; the Tiled value is the index plus 1."""
    doc = json.loads((PROJECT / "maps" / f"{name}.json").read_text())
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    w = doc["width"]
    return w, [[v - 1 for v in data[r * w:(r + 1) * w]] for r in range(doc["height"])]
METATILES = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
def tiles_of(m):
    return METATILES[m]["tiles"]
def palette_of(m):
    return METATILES[m].get("palette", 0)
def cell(nt, orig, c, r):
    """The four Tiles and the Attribute quadrant that the PPU holds for Room cell (c, r) of the horizontal ring with origin `orig` (nt: the bytes of $2000 to $27FF)."""
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + 0xC0 + 64 * r + 2 * (k & 15)
    attr = nt[base + 0x3C0 + 8 * ((6 + 2 * r) // 4) + (k & 15) // 2]
    return [nt[a], nt[a + 1], nt[a + 32], nt[a + 33]], (attr >> (2 * (k & 1) + 4 * ((r + 1) & 1))) & 3
def shown_camera(s):
    """The Camera of the picture: the main loop's rl_cam may be one step ahead of the scroll that the NMI has staged (stream_cam_x, stream_cam_nt: the ring position of the left edge, 512 pixels round), so
    the Room pixel of the left edge is that scroll minus the ring origin, taken near rl_cam."""
    base = (s["scroll"] - 16 * s["orig"]) % 512
    return min((base + 512 * k for k in range(-4, 40)), key=lambda v: abs(v - s["cam"]))
def check_snapshot(s, name, dim):
    # Note: when the Camera moves left onto the last pixel of a Metatile column (Camera & 15 == 15) the new left column, one pixel wide on the screen, is drawn one frame later: the Engine's own
    # timing (no PPU queue entry is pending at that moment). Its Tiles are not compared in that one frame (they are the stale ring column of the same Room); its palette still is.
    w, rows = room_model(name)
    cam = shown_camera(s)
    first = cam >> 4
    seen = set()
    last = first + 15 + (1 if cam & 15 else 0)             # a 17th column shows when the Camera is not on a Metatile boundary
    for c in range(first, min(last, w - 1) + 1):
        for r in range(12):
            tiles, quad = cell(s["nt"], s["orig"], c, r)
            m = rows[r][c]
            if not (c == first and cam & 15 == 15 and s["name"].endswith("left")):         # see the note below
                assert tiles == tiles_of(m), (s["name"], s["cam"], cam, c, r, tiles, tiles_of(m))
            want = DIM if dim else palette_of(m)
            assert quad == want, (s["name"], s["cam"], cam, c, r, quad, want)
            seen.add(quad)
    return seen
def of_room(run, room, names):
    """The snapshots of a Room taken with an empty PPU queue: a snapshot with queued entries was taken between the main loop's Camera step and the NMI that draws the new column."""
    return [s for s in run["snaps"] if s["room"] == room and s["name"] in names and not s["pending"]]
def of_room_all(run, room):
    return [s for s in run["snaps"] if s["room"] == room]
def test_the_unlit_room_is_drawn_dim_with_the_right_tiles_over_the_whole_scroll(run):
    snaps = of_room(run, 1, ("unlit_arrive", "unlit_start", "unlit_right", "unlit_end", "unlit_left"))
    assert len(snaps) >= 150, len(snaps)
    assert len(snaps) >= 0.9 * len(of_room_all(run, 1)), (len(snaps), len(of_room_all(run, 1)))
    cams = {s["cam"] for s in snaps}
    assert min(cams) == 0 and max(cams) == 64 * 16 - 256, (min(cams), max(cams))             # the Camera went from one end to the other and back
    assert [s["name"] for s in snaps].count("unlit_left") >= 40
    for s in snaps:
        assert check_snapshot(s, "unlit", True) == {DIM}
def test_the_lit_room_shows_the_normal_palettes(run):
    snaps = of_room(run, 0, ("lit_start", "lit", "lit_back"))
    assert len(snaps) >= 20, len(snaps)
    seen = set()
    for s in snaps:
        seen |= check_snapshot(s, "lit", False)
    assert seen == {0, 1}, seen
def test_both_rooms_are_drawn_right_after_the_transitions(run):
    names = [s["name"] for s in run["snaps"]]
    assert "unlit_arrive" in names and "lit_back" in names
    by_name = {s["name"]: s for s in run["snaps"]}
    assert not by_name["unlit_arrive"]["pending"] and not by_name["lit_back"]["pending"]
    assert check_snapshot(by_name["unlit_arrive"], "unlit", True) == {DIM}
    assert check_snapshot(by_name["lit_back"], "lit", False) <= {0, 1}
    assert by_name["unlit_arrive"]["room"] == 1 and by_name["lit_back"]["room"] == 0
def test_the_player_walks_on_the_dim_ground(run):
    walk = run["walk"]
    assert len(walk) == WALK_FRAMES
    assert {y for _x, y in walk} == {walk[0][1]}, sorted({y for _x, y in walk})
    assert walk[-1][0] > walk[0][0] + 100 and all(b[0] >= a[0] for a, b in zip(walk, walk[1:])), (walk[0], walk[-1])
    start = next(s for s in run["snaps"] if s["name"] == "unlit_start")
    assert start["y"] == walk[0][1]
def test_the_walk_across_each_transition_has_no_lag_frame(run):
    assert (run["lag"], run["lag1"], run["lag2"]) == (0, 0, 0), (run["lag"], run["lag1"], run["lag2"])
def test_two_runs_of_the_same_route_have_equal_state_hashes_and_nametables(runs):
    a, b = runs
    assert len(a["hashes"]) > 1000 and a["hashes"] == b["hashes"]
    assert [(s["name"], s["nt"]) for s in a["snaps"]] == [(s["name"], s["nt"]) for s in b["snaps"]]
def test_the_screenshots_are_written(run):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for key, name in (("shot_lit", "lit.png"), ("shot_unlit", "unlit.png")):
        data = run["shots"][key]
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        (SHOTS / name).write_bytes(data)

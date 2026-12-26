"""Task 28.5 part 1: the Lights on the screen (R58.1 to R58.6; engine/src/light_a.s, build_tool/nesbuild/lights.py). games/light_world has one unlit Room `dark` (Horizontal_Scrolling, 64 x 13 Metatiles, map
property `environment` = the Environment `cellar` of kind unlit) and a `lights` entry (max 3, max_bytes_per_frame 1, player_radius 1); ground is palette 0, bricks and the wall pattern palette 1, the Dim_Palette is
palette 2. The ROM is `nesbuild build games/light_world --game`. lua/light_world.lua writes lt_pt (the frames the Player's Light has left) each frame to switch the Light on, and writes slot 1 of the Light list
itself (what a projectile will do in part 2); it copies the two nametables of the horizontal ring ($2000 to $27FF) at the key points and every SNAP_EVERY frames while the Player walks. The expectation is built
from the Tiled map and config/metatiles.yaml, not from the Build_Tool's twins or tables:
  - `off`: no Light, every visible cell has palette 2 (the dim twins, no Engine work);
  - `stand`: the Player's Light is its 3 x 3 cells (radius 1 around the cell of the centre of the hitbox): those cells show the palette of the map (0 or 1), every other cell palette 2;
  - `walk`: the same in every snapshot where the flights have finished (lt_fs idle, the PPU buffer empty, applied = current), while the Player walks right and the Camera scrolls 200 pixels or more; in every
    snapshot a lit cell lies inside a Light of this snapshot or of the 8 snapshots before it (no cell is lit outside every Light);
  - the Light off (restore): every cell is palette 2 again; slot 1 on (radius 2, 5 x 5 cells) and off again likewise;
  - a respawn: with the Player's Light on the Player dies and the Room is opened again: no cell is lit outside every Light in the first picture of the play and the Light is back and exact a moment later;
  - the Tiles are the map's in every snapshot; no lag frame; two runs give equal snapshots.
Long tests: none (about 1 minute: one build, two runs)."""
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
PROJECT = REPO / "games" / "light_world"
pytestmark = pytest.mark.emulator
SNAP_EVERY, SETTLE, WALK_FRAMES, SWEEP_COL = 8, 30, 480, 30
DIM, OFF = 2, 255
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("light_world")
    dst = root / "light_world"
    shutil.copytree(PROJECT, dst)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "light_world-game"
def go(built):
    prelude = f"SETTLE = {SETTLE}\nSNAP_EVERY = {SNAP_EVERY}\nWALK_FRAMES = {WALK_FRAMES}\nSWEEP_COL = {SWEEP_COL}\n"
    script = prelude + (HARNESS_DIR / "lua" / "light_world.lua").read_text()
    result = run_rom(built / "light_world-game.nes", load_symbols(built / "light_world-game.lbl"), script, save_ram=bytes(8192), timeout_s=280, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    snaps = []
    for i in range(1, int(result.info["n"]) + 1):
        f = result.info[f"s{i}"].split(",")
        name, room, orig, cam, x, y, lag, pending, scroll, fs, force, w0 = f[0], *(int(v) for v in f[1:12])
        vals = [int(v) for v in f[12:12 + 18]]
        snaps.append({"name": name, "room": room, "orig": orig, "cam": cam, "x": x, "y": y, "lag": lag, "pending": pending, "scroll": scroll, "fs": fs, "force": force, "w0": w0,
                      "cur": list(zip(vals[0:3], vals[3:6], vals[6:9])), "app": list(zip(vals[9:12], vals[12:15], vals[15:18])), "pt": int(f[30]), "nt": bytes.fromhex(f[31])})
    return {"snaps": snaps, "lag": int(result.info["lag"]), "hit": [int(v) for v in result.info["hit"].split(",")]}
@pytest.fixture(scope="module")
def runs(built):
    return go(built), go(built)
@pytest.fixture(scope="module")
def run(runs):
    return runs[0]
def room_model():
    doc = json.loads((PROJECT / "maps" / "dark.json").read_text())
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    w = doc["width"]
    return w, [[v - 1 for v in data[r * w:(r + 1) * w]] for r in range(doc["height"])]
METATILES = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
W, ROWS = room_model()
def palette_of(m):
    return METATILES[m].get("palette", 0)
def cell(nt, orig, c, r):
    """The four Tiles and the Attribute quadrant that the PPU holds for Room cell (c, r) of the horizontal ring with origin `orig`."""
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + 0x80 + 64 * r + 2 * (k & 15)
    attr = nt[base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2]
    return [nt[a], nt[a + 1], nt[a + 32], nt[a + 33]], (attr >> (2 * (k & 1) + 4 * (r & 1))) & 3
def shown_camera(s):
    """The Camera of the picture: rl_cam may be one step ahead of the scroll that the NMI has staged (stream_cam_x, stream_cam_nt), so the Room pixel of the left edge is that scroll minus the ring origin, taken near rl_cam."""
    base = (s["scroll"] - 16 * s["orig"]) % 512
    return min((base + 512 * k for k in range(-4, 40)), key=lambda v: abs(v - s["cam"]))
def rects(lights):
    return [(cx - r, cy - r, cx + r, cy + r) for cx, cy, r in lights if r != OFF]
def inside(rs, c, r):
    return any(x0 <= c <= x1 and y0 <= r <= y1 for x0, y0, x1, y1 in rs)
def settled(s):
    """The flights have finished: idle, nothing queued, and every Light applied (a slot that is off in both lists does not count its cell)."""
    same = all(a[2] == c[2] and (a[2] == OFF or (a[0], a[1]) == (c[0], c[1])) for a, c in zip(s["app"], s["cur"]))
    return s["fs"] == 255 and s["pending"] == 0 and s["force"] == 0 and same
def visible(s):
    cam = shown_camera(s)
    first = cam >> 4
    return range(first, min(W, first + (17 if cam & 15 else 16)))
def check(s, history, exact):
    """Every visible cell: the Tiles of the map, the palette 2 outside the Lights and the map palette inside (exact), or at least no lit cell outside every Light of the history."""
    allowed = rects(s["cur"]) + rects(s["app"]) + [r for h in history[-8:] for r in rects(h["cur"]) + rects(h["app"])]
    now = rects(s["app"])
    lit = 0
    for c in visible(s):
        for r in range(13):
            tiles, pal = cell(s["nt"], s["orig"], c, r)
            m = ROWS[r][c]
            want_pal = palette_of(m)
            if exact:
                want = want_pal if inside(now, c, r) else DIM
                assert pal == want, (s["name"], c, r, pal, want, "cam", s["cam"])
            else:
                assert pal == DIM or (pal == want_pal and inside(allowed, c, r)), (s["name"], c, r, pal, want_pal, "lit outside every Light")
            lit += pal != DIM
    return lit
def snapshot(run, name):
    return next(s for s in run["snaps"] if s["name"] == name)
def test_off_every_cell_is_dim(run):
    s = snapshot(run, "off")
    assert all(a[2] == OFF for a in s["cur"]) and s["pt"] == 0
    assert check(s, [], exact=True) == 0
def test_standing_light_is_the_three_by_three_cells_of_the_player(run):
    hbx, hbw, hby, hbh = run["hit"]
    for name in ("stand", "stand2"):
        s = snapshot(run, name)
        assert settled(s) and s["pt"] > 0
        cx, cy = (s["x"] + hbx + hbw // 2) >> 4, (s["y"] + hby + hbh // 2) >> 4
        assert s["cur"][0] == (cx, cy, 1), (s["cur"][0], cx, cy)
        assert check(s, [], exact=True) == 9
def test_walking_and_scrolling_light(run):
    hbx, hbw, hby, hbh = run["hit"]
    walk = [s for s in run["snaps"] if s["name"] in ("walk", "walk_end")]
    assert len(walk) > 30
    assert walk[-1]["cam"] - walk[0]["cam"] >= 200, "the Camera must scroll"
    assert len({s["cur"][0][:2] for s in walk}) > 8, "the Light must move cells"
    history, exact_n = [], 0
    for s in run["snaps"]:
        if s["name"] in ("stand", "stand2", "walk", "walk_end"):
            if s["pt"] > 0:
                cx, cy = (s["x"] + hbx + hbw // 2) >> 4, (s["y"] + hby + hbh // 2) >> 4
                assert s["cur"][0] == (cx, cy, 1), (s["name"], s["cur"][0], cx, cy)
            ok = settled(s)
            exact_n += ok
            check(s, history, exact=ok)
        history.append(s)
    assert exact_n >= 20, exact_n
    assert settled(snapshot(run, "walk_end"))
def test_the_light_off_restores_the_dim_palette(run):
    for name in ("off2", "slot1_off"):
        s = snapshot(run, name)
        assert settled(s) and all(a[2] == OFF for a in s["cur"]), name
        assert check(s, [], exact=True) == 0, name
def test_a_light_of_slot_one_lights_five_by_five_cells(run):
    s = snapshot(run, "slot1_on")
    assert settled(s) and s["cur"][1][2] == 2
    cx, cy, _ = s["cur"][1]
    assert check(s, [], exact=True) == len([1 for c in range(cx - 2, cx + 3) for r in range(cy - 2, cy + 3) if 0 <= r < 13 and c in visible(s)])
def test_a_respawn_load_leaves_no_cell_lit_outside_a_light_and_the_light_comes_back(run):
    """The Room is opened again (open_room clears the Light list and the picture is the dim twins); the first picture of the play shows no stale Light, and the Light of the Player returns."""
    i = [s["name"] for s in run["snaps"]].index("play_again")
    s = run["snaps"][i]
    check(s, run["snaps"][:i], exact=False)
    later = snapshot(run, "reloaded_later")
    assert settled(later) and later["cur"][0][2] == 1 and check(later, [], exact=True) == 9
def test_a_standing_light_that_the_camera_scrolls_past_is_lit_when_it_comes_in(run):
    """Slot 1 stays at Room column 30 (radius 2) while the Camera scrolls right and back: the columns that Streaming draws dim and the Lights lit again by the next flight, at both edges."""
    sweep = [s for s in run["snaps"] if s["name"] in ("sweep_r", "sweep_l", "sweep_end")]
    assert sweep[0]["cam"] < 100 and max(s["cam"] for s in sweep) >= 500, "the Camera must scroll right"
    history, lit_snaps, exact_n = [], 0, 0
    for s in run["snaps"]:
        if s["name"] in ("sweep_r", "sweep_l", "sweep_end"):
            ok = settled(s)
            lit = check(s, history, exact=ok)
            exact_n += ok
            lit_snaps += ok and lit > 0
        history.append(s)
    assert exact_n >= 30 and lit_snaps >= 15, (exact_n, lit_snaps)
    assert sweep[-1]["cam"] < max(s["cam"] for s in sweep) - 300, "the Camera must scroll back left"
def test_no_lag_frame_and_equal_runs(runs):
    a, b = runs
    assert a["lag"] == 0, a["lag"]
    assert [(s["name"], s["nt"], s["cur"], s["app"]) for s in a["snaps"]] == [(s["name"], s["nt"], s["cur"], s["app"]) for s in b["snaps"]]

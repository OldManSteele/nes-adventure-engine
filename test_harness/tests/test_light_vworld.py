"""Task 28.5 part 2B-1: the Lights in a Vertical_Scrolling Room and across a Transition_Scroll (R58.4 to R58.6; engine/src/light_a.s, the row path, and light_exit before a Transition_Scroll, rules.c).
games/light_vworld (generator build_tool/scripts/make_light_vworld.py) has three unlit Rooms: `start` (Room 0, Horizontal_Scrolling, 48 x 13), `hub` (Room 1, Non_Scrolling, 16 x 13) and `climb` (Room 2,
Vertical_Scrolling, 16 x 40), joined start east to hub west and hub up to climb down, and lights {max 3, max_bytes_per_frame 1, player_radius 1}. The ROM is `nesbuild build games/light_vworld --game`.
lua/light_vworld.lua writes lt_pt each frame to switch the Player's Light on and writes slot 1 of the Light list itself; it copies the nametables ($2000 to $2FFF) at the key points, while the Player is moved up
and down climb and in every frame of the two Transition_Scrolls. The expectation is built from the Tiled maps and config/metatiles.yaml, not from the Build_Tool's twins or tables. A cell of a Room in the
vertical ring (stream_mirror 1: climb, and hub after the scroll down) is read at its ring slot ((row mod 28 + rl_orig) mod 28: page A $2000 slots 0 to 12, page B $2800 slots 13 to 27, the Attribute byte of
a slot pair; slots 12 and 27 alone), a cell of the horizontal ring at its ring column, so both nametables are compared cell for cell, as in test_gate_vworld.py:
  - climb: off (every visible cell palette 2), standing (the 3 x 3 cells of the Player), the Player moved up the whole Room and back with a stop every 2 rows (exact at each stop, the Light through every
    ring slot, slots 0, 12, 13 and 27 included, both pages, the ring wrapping), slot 1 standing at row 20 while the Camera scrolls past it (the rows that Streaming builds dim are lit again), no cell lit
    outside the Lights of the last snapshots while moving; the Light off and slot 1 leaving the Room restore palette 2;
  - the Transition_Scroll down to hub and the one from start east to hub: in every frame of the slide the Light list is empty and every visible Attribute quadrant is palette 2 (the outgoing screen was
    made dim before the scroll began, light_exit); before it, no cell is lit outside the Lights; after it the Player's Light is off (lt_pt 0) and hub is dim, and a Light switched on there is exact
    (hub in the vertical ring with origin 12, and in the horizontal ring with origin 16);
  - hub west to start is a Fade_Transition (hub rests in the vertical ring at an origin the mirroring switch cannot keep): start is dim on arrival; no lag frame; two runs give equal snapshots.
Long tests: none (about 2 minutes: one build, two runs)."""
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
PROJECT = REPO / "games" / "light_vworld"
pytestmark = pytest.mark.emulator
SETTLE, SNAP_EVERY, STOP, STOP_EVERY, TOP_Y, BOTTOM_Y, CLIMB_X = 30, 8, 60, 32, 40, 560, 100
S1_COL, S1_ROW, DROP_X, DROP_Y = 10, 20, 114, 596
DIM, OFF, RING = 2, 255, 28
ROOMS = ("start", "hub", "climb")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("light_vworld")
    dst = root / "light_vworld"
    shutil.copytree(PROJECT, dst)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "light_vworld-game"
def go(built):
    prelude = "".join(f"{k} = {v}\n" for k, v in dict(SETTLE=SETTLE, SNAP_EVERY=SNAP_EVERY, STOP=STOP, STOP_EVERY=STOP_EVERY, TOP_Y=TOP_Y, BOTTOM_Y=BOTTOM_Y, CLIMB_X=CLIMB_X,
                                                         S1_COL=S1_COL, S1_ROW=S1_ROW, DROP_X=DROP_X, DROP_Y=DROP_Y).items())
    script = prelude + (HARNESS_DIR / "lua" / "light_vworld.lua").read_text()
    result = run_rom(built / "light_vworld-game.nes", load_symbols(built / "light_vworld-game.lbl"), script, save_ram=bytes(8192), timeout_s=290, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    snaps = []
    for i in range(1, int(result.info["n"]) + 1):
        f = result.info[f"s{i}"].split(",")
        keys = ("room", "orig", "cam", "x", "y", "lag", "pending", "scx", "scnt", "scy", "mirror", "fs", "force", "w0", "v0", "tf", "txs", "cx", "cnt", "cy")
        s = {"name": f[0], **{k: int(v) for k, v in zip(keys, f[1:21])}}
        vals = [int(v) for v in f[21:39]]
        s.update(cur=list(zip(vals[0:3], vals[3:6], vals[6:9])), app=list(zip(vals[9:12], vals[12:15], vals[15:18])), pt=int(f[39]), nt=bytes.fromhex(f[40]))
        snaps.append(s)
    return {"snaps": snaps, "lag": int(result.info["lag"]), "hit": [int(v) for v in result.info["hit"].split(",")]}
@pytest.fixture(scope="module")
def runs(built):
    return go(built), go(built)
@pytest.fixture(scope="module")
def run(runs):
    return runs[0]
METATILES = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
def room_model(name):
    doc = json.loads((PROJECT / "maps" / f"{name}.json").read_text())
    data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
    w = doc["width"]
    return {"w": w, "h": doc["height"], "rows": [[v - 1 for v in data[r * w:(r + 1) * w]] for r in range(doc["height"])]}
MODELS = [room_model(n) for n in ROOMS]
def h_cell(nt, orig, c, r):
    """The four Tiles and the Attribute quadrant of Room cell (c, r) in the horizontal ring (vertical mirroring: $2000 and $2400)."""
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + 0x80 + 64 * r + 2 * (k & 15)
    attr = nt[base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2]
    return (nt[a], nt[a + 1], nt[a + 32], nt[a + 33]), (attr >> (2 * (k & 1) + 4 * (r & 1))) & 3
def slot_tile_addr(s, col):
    return 0x80 + 64 * s + 2 * col if s < 13 else 0x800 + 64 * (s - 13) + 2 * col
def slot_attr(nt, s, col):
    """The Attribute quadrant of ring slot s, column col of the vertical ring (horizontal mirroring: page A $2000, page B $2800); stream.s attr_addr."""
    base, trow = (0x3C0, 4 + 2 * s) if s < 13 else (0xBC0, 2 * (s - 13))
    return (nt[base + (trow >> 2) * 8 + (col >> 1)] >> (2 * ((col & 1) + 2 * ((trow >> 1) & 1)))) & 3
def v_cell(nt, orig, c, r):
    s = (r % RING + orig) % RING
    a = slot_tile_addr(s, c)
    return (nt[a], nt[a + 1], nt[a + 32], nt[a + 33]), slot_attr(nt, s, c)
def cell(s, c, r):
    return (v_cell if s["mirror"] else h_cell)(s["nt"], s["orig"], c, r)
def shown_camera(s):
    """The Camera of the picture, from the scroll that the NMI has staged (near rl_cam): the Room pixel of the left edge (horizontal ring) or of the first Playfield line (vertical ring)."""
    if s["mirror"]:
        base = ((s["scy"] - 32) if s["scnt"] == 0 else (s["scy"] + 208)) - 16 * s["orig"]
        base %= 448
        return min((base + 448 * k for k in range(-2, 4)), key=lambda v: abs(v - s["cam"]))
    base = (s["scx"] + 256 * (s["scnt"] & 1) - 16 * s["orig"]) % 512
    return min((base + 512 * k for k in range(-4, 40)), key=lambda v: abs(v - s["cam"]))
def visible(s):
    """The visible cells (c, r) of the loaded Room."""
    m = MODELS[s["room"]]
    cam = shown_camera(s)
    first = cam >> 4
    if s["mirror"]:
        rows = range(first, min(m["h"], first + (14 if cam & 15 else 13)))
        return [(c, r) for r in rows for c in range(m["w"])]
    cols = range(first, min(m["w"], first + (17 if cam & 15 else 16)))
    return [(c, r) for r in range(m["h"]) for c in cols]
def rects(lights):
    return [(cx - r, cy - r, cx + r, cy + r) for cx, cy, r in lights if r != OFF]
def inside(rs, c, r):
    return any(x0 <= c <= x1 and y0 <= r <= y1 for x0, y0, x1, y1 in rs)
def settled(s):
    same = all(a[2] == c[2] and (a[2] == OFF or (a[0], a[1]) == (c[0], c[1])) for a, c in zip(s["app"], s["cur"]))
    return s["fs"] == 255 and s["pending"] == 0 and s["force"] == 0 and same
def palette_of(m):
    return METATILES[m].get("palette", 0)
def tiles_of(m):
    return tuple(METATILES[m]["tiles"])
def check(s, history, exact):
    """Every visible cell: the Tiles of the map; the map palette inside an applied Light and palette 2 outside (exact), or at least no lit cell outside every Light of this snapshot and the 8 before.
    Returns the lit cells."""
    m = MODELS[s["room"]]
    allowed = rects(s["cur"]) + rects(s["app"]) + [r for h in history[-8:] if h["room"] == s["room"] for r in rects(h["cur"]) + rects(h["app"])]
    now = rects(s["app"])
    lit = []
    for c, r in visible(s):
        tiles, pal = cell(s, c, r)
        mt = m["rows"][r][c]
        assert tiles == tiles_of(mt), (s["name"], s["room"], c, r, tiles, tiles_of(mt))
        want_pal = palette_of(mt)
        if exact:
            want = want_pal if inside(now, c, r) else DIM
            assert pal == want, (s["name"], c, r, pal, want, "cam", s["cam"], "orig", s["orig"])
        else:
            assert pal == DIM or (pal == want_pal and inside(allowed, c, r)), (s["name"], c, r, pal, want_pal, "lit outside every Light")
        if pal != DIM:
            lit.append((c, r))
    return lit
def screen_quadrants(s):
    """Every Attribute quadrant of the Playfield on the screen (no Room model: a Transition_Scroll shows two Rooms). The scroll is the one the NMI has applied (camera_x, camera_nt, camera_y): the
    staged one may name a unit whose entry the next NMI writes, and the hidden part of the ring may still hold an older Room's bytes there."""
    out = []
    if s["mirror"]:
        ring = (s["cy"] - 32) if s["cnt"] == 0 else (s["cy"] + 208)
        for i in range(14 if ring & 15 else 13):
            slot = ((ring >> 4) + i) % RING
            out += [((slot, col), slot_attr(s["nt"], slot, col)) for col in range(16)]
    else:
        x = s["cx"] + 256 * (s["cnt"] & 1)
        for i in range(17 if x & 15 else 16):
            k = ((x >> 4) + i) & 31
            base = 0x400 if k & 16 else 0
            for r in range(13):
                out.append(((k, r), (s["nt"][base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2] >> (2 * (k & 1) + 4 * (r & 1))) & 3))
    return out
def snapshot(run, name):
    return next(s for s in run["snaps"] if s["name"] == name)
def player_cell(run, s):
    hbx, hbw, hby, hbh = run["hit"]
    return (s["x"] + hbx + hbw // 2) >> 4, (s["y"] + hby + hbh // 2) >> 4
def test_climb_is_in_the_vertical_ring_and_off_is_dim(run):
    s = snapshot(run, "v_off")
    assert s["room"] == 2 and s["mirror"] == 1 and all(a[2] == OFF for a in s["cur"]) and s["pt"] == 0
    assert check(s, [], exact=True) == []
def test_standing_light_in_the_vertical_room(run):
    s = snapshot(run, "v_stand")
    assert settled(s) and s["pt"] > 0
    cx, cy = player_cell(run, s)
    assert s["cur"][0] == (cx, cy, 1), (s["cur"][0], cx, cy)
    assert len(check(s, [], exact=True)) == 9
def test_a_light_moving_and_scrolling_through_the_whole_ring(run):
    moving = [s for s in run["snaps"] if s["name"] in ("v_up", "v_down", "v_stop")]
    assert len(moving) > 60
    assert max(s["cam"] for s in moving) - min(s["cam"] for s in moving) >= 400, "the Camera must scroll"
    history, exact_n, slots, s1_lit = [], 0, set(), 0
    for s in run["snaps"]:
        if s["name"] in ("v_up", "v_down", "v_stop"):
            cx, cy = player_cell(run, s)
            assert s["cur"][0] == (cx, cy, 1), (s["name"], s["cur"][0], cx, cy)
            ok = settled(s)
            if s["name"] == "v_stop":
                assert ok, ("a stop of 60 frames finishes the flights", s["y"], s["fs"], s["force"])
            lit = check(s, history, exact=ok)
            if ok:
                exact_n += 1
                slots |= {(r % RING + s["orig"]) % RING for c, r in lit}
                s1_lit += any(abs(c - S1_COL) <= 2 and abs(r - S1_ROW) <= 2 for c, r in lit)
        history.append(s)
    assert exact_n >= 30, exact_n
    assert slots == set(range(RING)), sorted(set(range(RING)) - slots)          # every slot of the ring, both pages, the slots alone (12, 27) and the wrap (27 to 0)
    assert s1_lit >= 8, s1_lit
def test_a_standing_light_lit_again_when_its_rows_scroll_in(run):
    """Slot 1 at row 20 (radius 2): its rows leave the window and come in again at the top and the bottom edge; at every stop where a row of it is visible it is exact (checked above), and here at least
    one stop on each side of the Light shows only part of its rows."""
    tops, bottoms = 0, 0
    for s in run["snaps"]:
        if s["name"] != "v_stop" or not settled(s):
            continue
        rows = {r for c, r in visible(s)}
        part = rows & set(range(S1_ROW - 2, S1_ROW + 3))
        if part and part != set(range(S1_ROW - 2, S1_ROW + 3)):
            tops += min(rows) > S1_ROW - 2
            bottoms += max(rows) < S1_ROW + 2
    assert tops >= 1 and bottoms >= 1, (tops, bottoms)
def test_the_light_off_and_a_light_leaving_the_room_restore_the_dim_palette(run):
    for name in ("v_off2", "v_s1_out"):
        s = snapshot(run, name)
        assert settled(s), name
        assert check(s, [], exact=True) == [], name
    s = snapshot(run, "v_s1_on")
    assert settled(s) and s["cur"][1] == (S1_COL, 36, 2)
    assert len(check(s, [], exact=True)) == len([1 for c, r in visible(s) if abs(c - S1_COL) <= 2 and abs(r - 36) <= 2]) == 25     # the Camera at the bottom shows rows 27 to 39
def slide_checks(run, prefix, before, dest_room, dest_mirror):
    i0 = next(i for i, s in enumerate(run["snaps"]) if s["name"] == prefix)
    slide = [s for s in run["snaps"] if s["name"] == prefix]
    assert len(slide) >= (52 if dest_mirror else 64), len(slide)
    running = [s for s in slide if s["tf"] != 0]
    assert len(running) >= (52 if dest_mirror else 64) - 1
    history = run["snaps"][:i0]
    out_room = before["room"]
    lit_wait = 0
    for s in slide:
        if s["tf"] == 0 and s["room"] == out_room:                      # the trigger frame and the frames of light_exit: the outgoing Room, no cell lit outside a Light
            lit_wait += len(check(s, history, exact=False))
        else:
            assert all(c[2] == OFF for c in s["cur"]) and all(a[2] == OFF for a in s["app"]) and s["pt"] == 0, (prefix, s["txs"], s["cur"], s["app"])
            bad = [(k, p) for k, p in screen_quadrants(s) if p != DIM]
            assert not bad, (prefix, "lit in the slide", s["txs"], bad[:6])
        history.append(s)
    assert slide[-1]["room"] == dest_room and slide[-1]["mirror"] == dest_mirror
    waits = sum(1 for s in slide if s["tf"] == 0 and s["room"] == out_room)
    assert 1 <= waits <= 3, waits                                      # the hit frame and at most two frames of light_exit (one for the radius 1 Light) before the scroll
    return lit_wait
def test_the_transition_scroll_down_ends_the_light_and_no_cell_is_lit_in_the_slide(run):
    before = snapshot(run, "v_drop")
    assert settled(before) and len(check(before, [], exact=True)) >= 6       # the Player's Light is on at the floor
    slide_checks(run, "vslide", before, 1, 1)
    s = snapshot(run, "hub_v_arrive")
    assert s["room"] == 1 and s["pt"] == 0 and all(c[2] == OFF for c in s["cur"])
    s = snapshot(run, "hub_v_dim")
    assert settled(s) and s["mirror"] == 1 and s["orig"] == 12 and check(s, [], exact=True) == []
    s = snapshot(run, "hub_v_lit")
    assert settled(s) and len(check(s, [], exact=True)) == 9
def test_the_transition_scroll_east_ends_the_light_and_no_cell_is_lit_in_the_slide(run):
    s = snapshot(run, "start_arrive")
    assert s["room"] == 0 and s["mirror"] == 0 and s["pt"] == 0 and all(c[2] == OFF for c in s["cur"])
    check(s, run["snaps"], exact=settled(s))
    before = snapshot(run, "start_lit")
    assert settled(before) and len(check(before, [], exact=True)) >= 6
    slide_checks(run, "hslide", before, 1, 0)
    s = snapshot(run, "hub_h_arrive")
    assert s["room"] == 1 and s["pt"] == 0 and all(c[2] == OFF for c in s["cur"])
    s = snapshot(run, "hub_h_dim")
    assert settled(s) and s["mirror"] == 0 and s["orig"] == 16 and check(s, [], exact=True) == []
    s = snapshot(run, "hub_h_lit")
    assert settled(s) and len(check(s, [], exact=True)) == 9
def test_no_lag_frame_and_equal_runs(runs):
    a, b = runs
    assert a["lag"] == 0, a["lag"]
    assert [(s["name"], s["nt"], s["cur"], s["app"]) for s in a["snaps"]] == [(s["name"], s["nt"], s["cur"], s["app"]) for s in b["snaps"]]

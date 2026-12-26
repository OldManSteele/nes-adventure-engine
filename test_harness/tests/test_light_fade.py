"""Fade experiment (docs/maintainer-notes/task-28/28.5-fade-experiment.md): the graded Light, `lights: {fade: true}` (engine/src/light_a.s under LIGHTS_FADE, build_tool/nesbuild/fade.py).
A Light of radius 1 is a plus: the centre cell shows the map's Metatile and palette, the 4 edge cells the map's palette and the half-lit twin Metatile (Tiles whose colour indices are one step darker:
3 -> 2, 2 -> 1, 1 and 0 stay), the 4 corner cells stay dim (palette 2, the source Tiles). A cell inside two Lights shows the brighter step (the centre beats an edge).
Two projects, both built here with fade on, both nametables read cell for cell (the tiles and the palette of every visible cell, at its ring position, as in test_light_vworld.py):
  - a copy of games/light_vworld with `fade: true` (lua/light_fade.lua, the route of light_vworld.lua with radius 1 Lights): the Vertical_Scrolling Room `climb` off, standing, the Player moved up and down the
    whole Room with stops (exact at every stop, every ring slot shows a half-lit edge at some stop), slot 1 standing, switched on and moved out of the Room; the two Transition_Scrolls (no half-lit Tile on the
    outgoing screen from the first frame of the slide on); the Lights switched on in `hub` (vertical and horizontal ring);
  - a copy of games/light_demo (fade on; the Player starts in the Horizontal_Scrolling Room `start`; lua/light_fade_h.lua): off, standing, running right and left across the scrolling Room, a fireball
    standing and while running (a Light of the shot): exact at every stop, and while moving no cell shows more light than the Lights of this and the 8 snapshots before allow.
The expectation is built from the Tiled maps, config/metatiles.yaml and the CHR picture of the built Area, not from the Build_Tool's twin tables: a half-lit cell shows, in every one of its 4 Tiles, the picture of
the source Tile with the colour indices stepped down. No lag frame in either run; two runs give equal snapshots.
Long tests: none (about 3 minutes: two builds, three runs)."""
from __future__ import annotations
import json
import re
import shutil
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
pytestmark = pytest.mark.emulator
SETTLE, SNAP_EVERY, STOP, STOP_EVERY, TOP_Y, BOTTOM_Y, CLIMB_X = 30, 8, 60, 32, 40, 560, 100
S1_COL, S1_ROW, DROP_X, DROP_Y = 10, 20, 114, 596
DIM, OFF, RING = 2, 255, 28
ROOMS = ("start", "hub", "climb")
DARKER = {0: 0, 1: 1, 2: 1, 3: 2}
PLUS = ((0, 0, 2), (1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1))        # dc, dr, step: 2 the centre cell, 1 an edge cell
class Project:
    """A built fade project: the Tiled maps, the Metatiles, the CHR pictures of the Tiles."""
    def __init__(self, src: Path, root: Path, name: str, game_name: str, edit):
        self.name = name
        self.dst = root / name
        shutil.copytree(src, self.dst)
        edit(self.dst)
        assert build_project(self.dst, root / "build", game=True) == 0
        self.built = root / "build" / game_name
        self.rom = self.built / f"{game_name}.nes"
        self.metatiles = yaml.safe_load((self.dst / "config" / "metatiles.yaml").read_text())["metatiles"]
        self.models = [self.room_model(n) for n in ROOMS]
        chr_bytes = (self.built / "data" / "area0_chr.bin").read_bytes()
        self.pics = [picture(chr_bytes[i:i + 16]) for i in range(0, len(chr_bytes), 16)]
    def room_model(self, name):
        doc = json.loads((self.dst / "maps" / f"{name}.json").read_text())
        data = next(layer for layer in doc["layers"] if layer["type"] == "tilelayer")["data"]
        w = doc["width"]
        return {"w": w, "h": doc["height"], "rows": [[v - 1 for v in data[r * w:(r + 1) * w]] for r in range(doc["height"])]}
    def palette_of(self, m):
        return self.metatiles[m].get("palette", 0)
    def tiles_of(self, m):
        return tuple(self.metatiles[m]["tiles"])
    def half_row_ok(self, tiles, m, j):
        """True when Tiles j and j + 1 of a cell (j = 0 the upper Tile row, 2 the lower) are the darker pictures of the source Tiles of Metatile m."""
        src = self.tiles_of(m)
        return all(t < len(self.pics) and self.pics[t] == [DARKER[c] for c in self.pics[s]] for t, s in zip(tiles[j:j + 2], src[j:j + 2]))
    def half_ok(self, tiles, m):
        """True when the 4 Tiles of a cell are the darker pictures of the Tiles of Metatile m (and so not the source Tiles unless the picture does not change)."""
        src = self.tiles_of(m)
        return all(t < len(self.pics) and self.pics[t] == [DARKER[c] for c in self.pics[s]] for t, s in zip(tiles, src))
def picture(tile: bytes):
    return [((tile[r] >> (7 - c)) & 1) | (((tile[r + 8] >> (7 - c)) & 1) << 1) for r in range(8) for c in range(8)]
def edit_vworld(dst: Path):
    g = dst / "config" / "game.yaml"
    text = g.read_text()
    assert "player_radius: 1}" in text
    g.write_text(text.replace("player_radius: 1}", "player_radius: 1, fade: true}"))
def edit_demo(dst: Path):
    st = dst / "config" / "starting_state.yaml"
    text = st.read_text()
    text = re.sub(r"^room: .*$", "room: start", text, flags=re.M)
    text = re.sub(r"^entry_x: .*$", "entry_x: 24", text, flags=re.M)
    text = re.sub(r"^entry_y: .*$", "entry_y: 152", text, flags=re.M)
    st.write_text(text)
    assert "fade: true" in (dst / "config" / "game.yaml").read_text()
def parse(result):
    snaps = []
    for i in range(1, int(result.info["n"]) + 1):
        f = result.info[f"s{i}"].split(",")
        keys = ("room", "orig", "cam", "x", "y", "lag", "pending", "scx", "scnt", "scy", "mirror", "fs", "force", "w0", "v0", "tf", "txs", "cx", "cnt", "cy")
        s = {"name": f[0], **{k: int(v) for k, v in zip(keys, f[1:21])}}
        vals = [int(v) for v in f[21:39]]
        s.update(cur=list(zip(vals[0:3], vals[3:6], vals[6:9])), app=list(zip(vals[9:12], vals[12:15], vals[15:18])), pt=int(f[39]), nt=bytes.fromhex(f[40]))
        snaps.append(s)
    return {"snaps": snaps, "lag": int(result.info["lag"]), "hit": [int(v) for v in result.info["hit"].split(",")]}
def go(proj: Project, lua: str, prelude: str, timeout):
    script = prelude + (HARNESS_DIR / "lua" / lua).read_text()
    result = run_rom(proj.rom, load_symbols(proj.built / f"{proj.rom.stem}.lbl"), script, save_ram=bytes(8192), timeout_s=timeout, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return parse(result)
@pytest.fixture(scope="module")
def vproj(tmp_path_factory):
    return Project(REPO / "games" / "light_vworld", tmp_path_factory.mktemp("light_fade_v"), "light_vworld", "light_vworld-game", edit_vworld)
@pytest.fixture(scope="module")
def hproj(tmp_path_factory):
    return Project(REPO / "games" / "light_demo", tmp_path_factory.mktemp("light_fade_h"), "light_demo", "light_demo-game", edit_demo)
@pytest.fixture(scope="module")
def vruns(vproj):
    prelude = "".join(f"{k} = {v}\n" for k, v in dict(SETTLE=SETTLE, SNAP_EVERY=SNAP_EVERY, STOP=STOP, STOP_EVERY=STOP_EVERY, TOP_Y=TOP_Y, BOTTOM_Y=BOTTOM_Y, CLIMB_X=CLIMB_X,
                                                         S1_COL=S1_COL, S1_ROW=S1_ROW, DROP_X=DROP_X, DROP_Y=DROP_Y).items())
    return go(vproj, "light_fade.lua", prelude, 290), go(vproj, "light_fade.lua", prelude, 290)
@pytest.fixture(scope="module")
def hrun(hproj):
    return go(hproj, "light_fade_h.lua", "", 290)
def h_cell(nt, orig, c, r):
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + 0x80 + 64 * r + 2 * (k & 15)
    attr = nt[base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2]
    return (nt[a], nt[a + 1], nt[a + 32], nt[a + 33]), (attr >> (2 * (k & 1) + 4 * (r & 1))) & 3
def slot_tile_addr(s, col):
    return 0x80 + 64 * s + 2 * col if s < 13 else 0x800 + 64 * (s - 13) + 2 * col
def slot_attr(nt, s, col):
    base, trow = (0x3C0, 4 + 2 * s) if s < 13 else (0xBC0, 2 * (s - 13))
    return (nt[base + (trow >> 2) * 8 + (col >> 1)] >> (2 * ((col & 1) + 2 * ((trow >> 1) & 1)))) & 3
def v_cell(nt, orig, c, r):
    s = (r % RING + orig) % RING
    a = slot_tile_addr(s, c)
    return (nt[a], nt[a + 1], nt[a + 32], nt[a + 33]), slot_attr(nt, s, c)
def cell(s, c, r):
    return (v_cell if s["mirror"] else h_cell)(s["nt"], s["orig"], c, r)
def shown_camera(s):
    if s["mirror"]:
        base = ((s["scy"] - 32) if s["scnt"] == 0 else (s["scy"] + 208)) - 16 * s["orig"]
        base %= 448
        return min((base + 448 * k for k in range(-2, 4)), key=lambda v: abs(v - s["cam"]))
    base = (s["scx"] + 256 * (s["scnt"] & 1) - 16 * s["orig"]) % 512
    return min((base + 512 * k for k in range(-4, 40)), key=lambda v: abs(v - s["cam"]))
def visible(proj, s):
    m = proj.models[s["room"]]
    cam = shown_camera(s)
    first = cam >> 4
    if s["mirror"]:
        rows = range(first, min(m["h"], first + (14 if cam & 15 else 13)))
        return [(c, r) for r in rows for c in range(m["w"])]
    cols = range(first, min(m["w"], first + (17 if cam & 15 else 16)))
    return [(c, r) for r in range(m["h"]) for c in cols]
def steps(lights):
    """The step of every cell that the Light list lights: 2 the centre of a Light, 1 an edge cell; the brighter step wins."""
    out = {}
    for cx, cy, r in lights:
        if r == OFF:
            continue
        assert r == 1, "fade allows radius 1 only"
        for dc, dr, step in PLUS:
            out[(cx + dc, cy + dr)] = max(out.get((cx + dc, cy + dr), 0), step)
    return out
def settled(s):
    same = all(a[2] == c[2] and (a[2] == OFF or (a[0], a[1]) == (c[0], c[1])) for a, c in zip(s["app"], s["cur"]))
    return s["fs"] == 255 and s["pending"] == 0 and s["force"] == 0 and same
def check(proj, s, history, exact):
    """Every visible cell. Exact: the step of the applied list gives the cell (step 0: the source Tiles and palette 2; step 2: the source Tiles and the map palette; step 1: the half-lit Tiles and the map
    palette). Not exact (a Light that is moving): no cell shows a step that the Lights of this snapshot and the 8 before do not allow. Returns {cell: step shown}."""
    m = proj.models[s["room"]]
    want = steps(s["app"])
    allowed = [steps(s["cur"]), steps(s["app"])] + [steps(h["cur"]) for h in history[-8:] if h["room"] == s["room"]] + [steps(h["app"]) for h in history[-8:] if h["room"] == s["room"]]
    shown = {}
    seen = visible(proj, s)
    cols = sorted({c for c, r in seen})
    for c, r in seen:
        tiles, pal = cell(s, c, r)
        mt = m["rows"][r][c]
        src = proj.tiles_of(mt)
        if exact:
            if tiles == src and pal == DIM:
                step = 0
            elif tiles == src and pal == proj.palette_of(mt):
                step = 2
            else:
                assert pal == proj.palette_of(mt) and proj.half_ok(tiles, mt), (s["name"], s["room"], c, r, tiles, src, pal, "neither dim, centre nor half-lit", "cam", s["cam"], "orig", s["orig"])
                step = 1
            assert step == want.get((c, r), 0), (s["name"], c, r, "shows", step, "want", want.get((c, r), 0), "cam", s["cam"], "orig", s["orig"])
        else:
            # A Light that is moving. Between two NMIs a cell can be mid-change: the Attribute entry and the 2 Tile entries of a cell are separate entries of the PPU buffer, and the NMI budget defers a whole
            # entry (so a cell can show half-lit Tiles in one Tile row and source Tiles in the other, or half-lit Tiles under palette 2, or source Tiles under the lit palette); Streaming of the partner row of
            # an Attribute byte rewrites it dim until the force flight. Every such cell must lie in a Light of this snapshot or the 8 before.
            rows = [("src" if tiles[j:j + 2] == src[j:j + 2] else "half" if proj.half_row_ok(tiles, mt, j) else None) for j in (0, 2)]
            if None in rows or pal not in (DIM, proj.palette_of(mt)):
                if c in (cols[0], cols[-1]) and not s["mirror"]:
                    continue                # the column at the edge of the picture that Streaming has not built yet: the ring still holds the Tiles of the column that left
                assert False, (s["name"], s["room"], c, r, tiles, src, pal, "neither a source nor a half-lit Tile row", "cam", s["cam"], "orig", s["orig"])
            lit = pal != DIM or "half" in rows
            assert not lit or any(a.get((c, r), 0) >= 1 for a in allowed), (s["name"], c, r, tiles, pal, "lit outside every Light")
            step = 0 if not lit else 2 if rows == ["src", "src"] else 1
        if step:
            shown[(c, r)] = step
    return shown
def screen_cells(s):
    """Every visible Playfield cell of a Transition_Scroll frame, with no Room model: (tiles, palette) at the scroll that the NMI has applied."""
    out = []
    if s["mirror"]:
        ring = (s["cy"] - 32) if s["cnt"] == 0 else (s["cy"] + 208)
        for i in range(14 if ring & 15 else 13):
            slot = ((ring >> 4) + i) % RING
            for col in range(16):
                a = slot_tile_addr(slot, col)
                out.append(((s["nt"][a], s["nt"][a + 1], s["nt"][a + 32], s["nt"][a + 33]), slot_attr(s["nt"], slot, col)))
    else:
        x = s["cx"] + 256 * (s["cnt"] & 1)
        for i in range(17 if x & 15 else 16):
            k = ((x >> 4) + i) & 31
            base = 0x400 if k & 16 else 0
            for r in range(13):
                a = base + 0x80 + 64 * r + 2 * (k & 15)
                out.append(((s["nt"][a], s["nt"][a + 1], s["nt"][a + 32], s["nt"][a + 33]), (s["nt"][base + 0x3C0 + 8 * (1 + r // 2) + (k & 15) // 2] >> (2 * (k & 1) + 4 * (r & 1))) & 3))
    return out
def snapshot(run, name):
    return next(s for s in run["snaps"] if s["name"] == name)
def player_cell(run, s):
    hbx, hbw, hby, hbh = run["hit"]
    return (s["x"] + hbx + hbw // 2) >> 4, (s["y"] + hby + hbh // 2) >> 4
def in_room(proj, s, cells):
    m = proj.models[s["room"]]
    return {k: v for k, v in cells.items() if 0 <= k[0] < m["w"] and 0 <= k[1] < m["h"]}
def test_the_half_lit_tiles_are_darker_pictures_of_source_tiles(vproj):
    """The built CHR of the Area: the tileset Tiles first, then one new Tile for each source Tile that a Metatile of an unlit Room uses, each the darker picture of one source Tile (3 -> 2, 2 -> 1)."""
    tileset = len(vproj.pics) - sum(1 for t in range(len(vproj.pics)) if t >= 16)        # the tileset PNG has 16 Tiles
    assert len(vproj.pics) > 16
    for t in range(16, len(vproj.pics)):
        assert any(vproj.pics[t] == [DARKER[c] for c in vproj.pics[src]] for src in range(16)), t
    assert tileset == 16

def test_off_is_dim_and_a_standing_light_is_a_plus(vproj, vruns):
    run = vruns[0]
    s = snapshot(run, "v_off")
    assert s["room"] == 2 and s["mirror"] == 1 and all(a[2] == OFF for a in s["cur"]) and s["pt"] == 0
    assert check(vproj, s, [], exact=True) == {}
    s = snapshot(run, "v_stand")
    assert settled(s) and s["pt"] > 0
    cx, cy = player_cell(run, s)
    assert s["cur"][0] == (cx, cy, 1)
    shown = check(vproj, s, [], exact=True)
    assert sorted(shown.values()) == [1, 1, 1, 1, 2], shown
    assert shown[(cx, cy)] == 2
    assert not any(shown.get((cx + dc, cy + dr)) for dc, dr in ((1, 1), (-1, 1), (1, -1), (-1, -1)))          # the corners stay dim
def test_horizontal_off_and_standing(hproj, hrun):
    s = snapshot(hrun, "h_off")
    assert s["room"] == 0 and s["mirror"] == 0 and s["pt"] == 0
    assert check(hproj, s, [], exact=True) == {}
    s = snapshot(hrun, "h_stand")
    assert settled(s) and s["pt"] > 0
    shown = check(hproj, s, [], exact=True)
    assert sorted(shown.values()) == [1, 1, 1, 1, 2], shown
def test_a_light_moving_and_scrolling_through_the_whole_vertical_ring(vproj, vruns):
    run = vruns[0]
    moving = [s for s in run["snaps"] if s["name"] in ("v_up", "v_down", "v_stop")]
    assert len(moving) > 60
    assert max(s["cam"] for s in moving) - min(s["cam"] for s in moving) >= 400
    history, exact_n, half_slots, s1 = [], 0, set(), 0
    for s in run["snaps"]:
        if s["name"] in ("v_up", "v_down", "v_stop"):
            ok = settled(s)
            if s["name"] == "v_stop":
                assert ok, ("a stop of 60 frames finishes the flights", s["y"], s["fs"], s["force"])
            shown = check(vproj, s, history, exact=ok)
            if ok:
                exact_n += 1
                half_slots |= {(r % RING + s["orig"]) % RING for (c, r), v in shown.items() if v == 1}
                s1 += any(abs(c - S1_COL) <= 1 and abs(r - S1_ROW) <= 1 for c, r in shown)
        history.append(s)
    assert exact_n >= 30, exact_n
    assert half_slots == set(range(RING)), sorted(set(range(RING)) - half_slots)
    assert s1 >= 5, s1
def test_a_light_standing_while_its_rows_scroll_in_and_a_light_leaving_the_room(vproj, vruns):
    run = vruns[0]
    for name in ("v_off2", "v_s1_out"):
        s = snapshot(run, name)
        assert settled(s), name
        assert check(vproj, s, [], exact=True) == {}, name
    s = snapshot(run, "v_s1_on")
    assert settled(s) and s["cur"][1] == (S1_COL, 36, 1)
    shown = check(vproj, s, [], exact=True)
    assert len(shown) == len({k for k in steps(s["app"]) if k in set(visible(vproj, s))}) == 5 and sorted(shown.values()) == [1, 1, 1, 1, 2]
def test_horizontal_running_scrolling_and_two_fireballs(hproj, hrun):
    snaps = hrun["snaps"]
    run_snaps = [s for s in snaps if s["name"] == "h_run"]
    assert len(run_snaps) >= 30
    assert max(s["cam"] for s in snaps) - min(s["cam"] for s in snaps) >= 400, "the Camera must scroll"
    history, exact_n, half_seen, fire_half = [], 0, 0, 0
    for s in snaps:
        ok = settled(s)
        if s["name"] == "h_stop":
            assert ok, ("a stop of 60 frames finishes the flights", s["x"], s["fs"], s["force"])
        shown = check(hproj, s, history, exact=ok)
        if ok:
            exact_n += 1
        half_seen += any(v == 1 for v in shown.values())
        if s["name"] == "h_fire":
            fire_half += any(v == 1 for v in shown.values())
        history.append(s)
    assert exact_n >= 5, exact_n
    assert half_seen >= 30, half_seen
    assert fire_half >= 5, fire_half
    stops = [s for s in snaps if s["name"] == "h_stop"]
    assert len(stops) >= 4
    for s in stops:
        assert sorted(check(hproj, s, [], exact=True).values())[-1:] == [2]            # the Player's Light (torch on) shows its centre at every stop
def test_the_light_switched_on_in_hub_in_both_rings(vproj, vruns):
    run = vruns[0]
    for name, mirror, orig in (("hub_v_dim", 1, 12), ("hub_h_dim", 0, 16)):
        s = snapshot(run, name)
        assert settled(s) and s["mirror"] == mirror and s["orig"] == orig
        assert check(vproj, s, [], exact=True) == {}
    for name in ("hub_v_lit", "hub_h_lit"):
        s = snapshot(run, name)
        assert settled(s)
        shown = check(vproj, s, [], exact=True)
        assert sorted(shown.values()) == [1, 1, 1, 1, 2], (name, shown)
def slide_checks(vproj, run, prefix, dest_room, dest_mirror):
    slide = [s for s in run["snaps"] if s["name"] == prefix]
    assert len(slide) >= (52 if dest_mirror else 64), len(slide)
    for s in slide:
        if s["tf"] != 0:                                                # the slide itself: nothing lit, no half-lit Tile, whichever Room a cell belongs to
            assert all(c[2] == OFF for c in s["cur"]) and all(a[2] == OFF for a in s["app"]) and s["pt"] == 0
            for tiles, pal in screen_cells(s):
                assert pal == DIM and all(t < 16 for t in tiles), (prefix, s["txs"], tiles, pal)
    assert slide[-1]["room"] == dest_room and slide[-1]["mirror"] == dest_mirror
def test_the_transition_scrolls_leave_no_half_lit_tile_on_the_screen(vproj, vruns):
    run = vruns[0]
    before = snapshot(run, "v_drop")
    assert settled(before) and len(check(vproj, before, [], exact=True)) >= 4
    slide_checks(vproj, run, "vslide", 1, 1)
    before = snapshot(run, "start_lit")
    assert settled(before) and len(check(vproj, before, [], exact=True)) >= 4
    slide_checks(vproj, run, "hslide", 1, 0)
def test_no_lag_frame_and_equal_runs(vruns, hrun):
    a, b = vruns
    assert a["lag"] == 0 and hrun["lag"] == 0, (a["lag"], hrun["lag"])
    assert [(s["name"], s["nt"], s["cur"], s["app"]) for s in a["snaps"]] == [(s["name"], s["nt"], s["cur"], s["app"]) for s in b["snaps"]]

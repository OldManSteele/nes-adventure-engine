"""Task 15 part B1: the picture of an Ability_Gate in a Vertical_Scrolling Room of the game ROM (R39.5, R39.6; the row path of stream.s gate_patch had no test before).
games/gate_vworld is a copy of the template with one Ability_Gate (`v_gate`, Ability Canteen, Room `climb`, 16 x 40 Metatiles, Room columns 12 and 13, rows 26 and 27; the map holds brick, palette 1,
and an open gate shows Metatile 0, sky, palette 0). The ROM is `nesbuild build games/gate_vworld --game`. lua/gate_vworld.lua climbs the ladder to the top of the Room and back down and copies the
nametables ($2000 to $2FFF) every SNAP_EVERY frames. Three runs of the same route (the Player's moves do not depend on the Ability):
  GRANT 0  the Canteen is never held: the gate is drawn closed in every snapshot where its rows are in the ring.
  GRANT 1  the Ability is held before the gate comes on screen: the row builders (gate_patch) draw it open when its rows scroll in, going up and going down again.
  GRANT 2  the Ability is written while the gate is on screen: gate_redraw draws it open through the PPU queue.
Asserted: every byte that differs between the GRANT 0 and GRANT 1 snapshots of the same frame is a Tile or an Attribute byte of the gate cells; when the closed run shows the gate rows (4 cells of 2 x 2 Tiles
at the address of their ring slots) the open run shows 0,0,0,0 in each cell and the Attribute bits of each cell are 0 instead of 1; the GRANT 2 run shows the
GRANT 1 picture, byte for byte, in every snapshot after the grant; no lag frame in any run after the first snapshot. Long tests: none (about 30 seconds: one build, three runs)."""
from __future__ import annotations
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "gate_vworld"
pytestmark = pytest.mark.emulator
BRICK, SKY = (1, 2, 3, 4), (0, 0, 0, 0)         # config/metatiles.yaml: brick (palette 1), sky (palette 0)
GATE_COLS, GATE_ROWS, RING = (12, 13), (26, 27), 27
SNAP_EVERY, SETTLE, TOP_Y, BOTTOM_Y, GRANT_Y = 16, 30, 60, 560, 470
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    root = tmp_path_factory.mktemp("gate_vworld")
    dst = root / "gate_vworld"
    shutil.copytree(PROJECT, dst)
    assert build_project(dst, root / "build", game=True) == 0
    return root / "build" / "gate_vworld-game"
def go(built, grant):
    prelude = f"GRANT = {grant}\nSETTLE = {SETTLE}\nSNAP_EVERY = {SNAP_EVERY}\nTOP_Y = {TOP_Y}\nBOTTOM_Y = {BOTTOM_Y}\nGRANT_Y = {GRANT_Y}\n"
    script = prelude + (HARNESS_DIR / "lua" / "gate_vworld.lua").read_text()
    result = run_rom(built / "gate_vworld-game.nes", load_symbols(built / "gate_vworld-game.lbl"), script, save_ram=bytes(8192), timeout_s=300, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    snaps = []
    for i in range(1, int(result.info["n"]) + 1):
        name, orig, y, mask, lag, cam, hexdata = result.info[f"s{i}"].split(",")
        snaps.append({"name": name, "orig": int(orig), "y": int(y), "mask": int(mask), "lag": int(lag), "cam": int(cam), "nt": bytes.fromhex(hexdata)})
    return {"snaps": snaps, "lag": int(result.info["lag"])}
@pytest.fixture(scope="module")
def runs(built):
    return {g: go(built, g) for g in (0, 1, 2)}
def aligned(a, b):
    """The snapshots of two runs that belong to the same frame of the route (the extra 'granted' and 'grant' snapshots left out)."""
    sa = [s for s in a["snaps"] if s["name"] not in ("granted", "grant")]
    sb = [s for s in b["snaps"] if s["name"] not in ("granted", "grant")]
    assert [(s["name"], s["orig"], s["y"]) for s in sa] == [(s["name"], s["orig"], s["y"]) for s in sb]       # the same route in both runs
    return list(zip(sa, sb))
def slot_of(row, orig):
    return (row % RING + orig) % RING
def tile_addr(col, row, orig):
    """The PPU address of the upper left Tile of cell (col, row) of a Vertical_Scrolling Room (stream.s tile_addr)."""
    s = slot_of(row, orig)
    return 0x20C0 + 64 * s + 2 * col if s < 12 else 0x2800 + 64 * (s - 12) + 2 * col
def attr_pos(col, row, orig):
    """The address of the Attribute byte of the cell and the bit shift of its quadrant."""
    s = slot_of(row, orig)
    base, trow = (0x23C0, 6 + 2 * s) if s < 12 else (0x2BC0, 2 * (s - 12))
    return base + (trow >> 2) * 8 + (col >> 1), 2 * ((col & 1) + 2 * ((trow >> 1) & 1))
def tiles_at(nt, addr):
    o = addr - 0x2000
    return (nt[o], nt[o + 1], nt[o + 32], nt[o + 33])
CELLS = [(c, r) for r in GATE_ROWS for c in GATE_COLS]
def gate_bytes(orig):
    """Every nametable offset that may differ between a closed and an open gate: the 4 Tiles of each cell and the Attribute byte of each cell."""
    out = set()
    for c, r in CELLS:
        a = tile_addr(c, r, orig) - 0x2000
        out.update((a, a + 1, a + 32, a + 33))
        out.add(attr_pos(c, r, orig)[0] - 0x2000)
    return out | {o ^ 0x400 for o in out}                  # the mirroring of a Vertical_Scrolling Room is horizontal: $2400 shows $2000 and $2C00 shows $2800
def shows_gate(nt, orig, tiles):
    return all(tiles_at(nt, tile_addr(c, r, orig)) == tiles for c, r in CELLS)
def test_the_route_runs_without_a_lag_frame(runs):
    for g, run in runs.items():
        assert len(run["snaps"]) >= 30, (g, len(run["snaps"]))
        assert run["lag"] == 0, (g, run["lag"])
def test_the_gate_is_drawn_closed_then_open_while_scrolling_up_and_down(runs):
    full = 0
    for closed, opened in aligned(runs[0], runs[1]):
        if opened["mask"] == 0:                              # the 'start' snapshot is taken before the grant
            assert opened["nt"] == closed["nt"]
            continue
        orig = closed["orig"]
        diff = {i for i in range(4096) if closed["nt"][i] != opened["nt"][i]}
        assert diff <= gate_bytes(orig), (closed["name"], closed["y"], sorted(diff - gate_bytes(orig))[:10])      # nothing outside the gate cells changes
        for c, r in CELLS:
            ct, ot = tiles_at(closed["nt"], tile_addr(c, r, orig)), tiles_at(opened["nt"], tile_addr(c, r, orig))
            first = closed["cam"] // 16
            if ct != BRICK or (r >= RING and first < r - 11 and ot == ct):    # the row is not built yet (a blank nametable), or it is outside the window and its ring slot (27 slots, the Room has 40 rows) still holds row r - 27: the same in both runs
                assert ot == ct, (closed["name"], closed["y"], c, r, ct, ot)
                continue
            a, sh = attr_pos(c, r, orig)
            cb, ob = closed["nt"][a - 0x2000], opened["nt"][a - 0x2000]
            assert ot == SKY, (opened["name"], opened["y"], c, r, ot)
            assert (cb >> sh) & 3 == 1 and (ob >> sh) & 3 == 0, (closed["name"], closed["y"], c, r, hex(cb), hex(ob))
        full += shows_gate(closed["nt"], orig, BRICK)
    assert full >= 20, full                                  # the gate rows were in the ring on the way up and down
def test_the_other_quadrants_of_the_attribute_bytes_are_untouched(runs):
    for closed, opened in aligned(runs[0], runs[1]):
        orig = closed["orig"]
        if not shows_gate(closed["nt"], orig, BRICK):
            continue
        masks = {}
        for c, r in CELLS:
            a, sh = attr_pos(c, r, orig)
            masks[a] = masks.get(a, 0) | (3 << sh)
        for a, m in masks.items():
            assert closed["nt"][a - 0x2000] & ~m & 0xFF == opened["nt"][a - 0x2000] & ~m & 0xFF, (closed["name"], closed["y"], hex(a))
def test_the_gate_is_closed_in_every_snapshot_without_the_ability(runs):
    for s in runs[0]["snaps"]:
        assert s["mask"] == 0
        if abs(s["y"] - 432) <= 80:                                  # the Player is level with the gate: its rows are on screen and drawn closed
            assert shows_gate(s["nt"], s["orig"], BRICK), (s["name"], s["y"])
def test_a_gate_opened_while_on_screen_shows_the_same_picture_as_one_opened_before(runs):
    names = [s["name"] for s in runs[2]["snaps"]]
    assert "grant" in names
    after = False
    compared = 0
    for early, late in aligned(runs[1], runs[2]):
        after = after or late["mask"] != 0
        if after and late["mask"] != 0:
            assert early["nt"] == late["nt"], (late["name"], late["y"], sorted(i for i in range(4096) if early["nt"][i] != late["nt"][i])[:10])
            compared += 1
    assert compared >= 20, compared

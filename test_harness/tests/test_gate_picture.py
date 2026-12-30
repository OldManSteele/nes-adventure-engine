"""Task 11.4 part D: the picture of an Ability_Gate (R39.5, R39.6). The ROM is the one of test_gate_world.py (`nesbuild build games/gate_world --combat-world --boss-probe`). The gate rectangles of
hub (lasso_gate at Room column 6, dynamite_gate at column 12, rows 9 and 10) cover brick cells, so the map holds the twin of brick (Tiles 1 to 4, palette 1) and an open gate shows Metatile 0 (sky, Tiles 0,
palette 0). The nametables are read from the PPU (the snapshot of test_world.py's step player):
  - a Direct_Load without the Abilities draws both gates locked; the grant (the harness writes the Ability_Mask, probe op 22 runs gate_update, the call item_apply makes) queues the cells of the Lasso
    gate through the PPU queue: unchanged before the next NMI, open after it, the Dynamite gate still locked;
  - a Direct_Load with the Lasso draws the Lasso gate open straight away (the builders of stream.s consult ov_list) and queues nothing;
  - a Transition_Scroll from start into hub streams hub in column by column: with no Ability both gates arrive locked, with both they arrive open.
The Attribute_Table bytes of the gate cells are checked against the map with the open gates replaced. Long tests: none (about 500 steps)."""
from __future__ import annotations
import pytest
from test_combat_world_probe import emulator
from test_gate_world import Built, HUB, LASSO, DYNAMITE
from test_transition_enemies import Seq, RIGHT
from test_world import Step, play
START = 0
GATES = {LASSO: 6, DYNAMITE: 12}                # Ability id -> the gate's Room column (rows 8 and 9, Room width 16)
ROWS = (8, 9)
READS = [("rl_index", 0, 1), ("rl_orig", 0, 1), ("ph_state", 0, 1), ("ppu_head", 0, 1), ("ppu_tail", 0, 1), ("ability_mask", 0, 2)]
IN_TRANSITION = 7
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("gpicture"))
class Tables:
    def __init__(self, built):
        from nesbuild.rooms import decode_room_blob
        data = built.rom.parent / "data"
        self.mt = (data / "metatile_table.bin").read_bytes()
        self.map = decode_room_blob((data / "room_hub.bin").read_bytes())["map"]
    def tiles(self, m):
        return [self.mt[k * 256 + m] for k in range(4)]          # top left, top right, bottom left, bottom right
    def shown(self, c, r, open_cols):
        return 0 if c in open_cols and r in ROWS else self.map[r * 16 + c]
    def pal(self, c, r, open_cols):
        if c > 15 or r > 11:
            return 0
        return (self.mt[1024 + self.shown(c, r, open_cols)] >> 3) & 3
    def attr(self, c, r, open_cols):
        c0, r0 = c & ~1, (r - 1 & ~1) + 1
        return self.pal(c0, r0, open_cols) | self.pal(c0 + 1, r0, open_cols) << 2 | self.pal(c0, r0 + 1, open_cols) << 4 | self.pal(c0 + 1, r0 + 1, open_cols) << 6
def cell(nt, orig, c, r):
    """The four Tiles and the Attribute byte that the PPU holds for Room cell (c, r) of a Room of the horizontal ring with origin `orig` (nt: the bytes of $2000 to $2FFF)."""
    k = (c + orig) & 31
    base = 0x400 if k & 16 else 0
    a = base + 0xC0 + 64 * r + 2 * (k & 15)
    return [nt[a], nt[a + 1], nt[a + 32], nt[a + 33]], nt[base + 0x3C0 + 8 * ((6 + 2 * r) // 4) + (k & 15) // 2]
@pytest.fixture(scope="module")
def run(built):
    s = Seq(built, HUB, 120, 136)
    keys = {}
    def snap(k, i):
        s.steps[i].snap = True
        keys[k] = i
    s.add(Step(0, [("ability_mask", 0, 0, 2)]))
    s.load(HUB, 120, 136)
    snap("locked", len(s.steps) - 1)
    snap("granted", s.add(Step(22, [("ability_mask", 0, 1 << LASSO, 2)])))
    snap("flushed", s.add(Step(8)))
    s.add(Step(3, [("ph_x", 1, 120, 2), ("ph_y", 1, 136, 2)], room=HUB))
    snap("loaded_open", len(s.steps) - 1)
    for name, mask in (("scroll_locked", 0), ("scroll_open", (1 << LASSO) | (1 << DYNAMITE))):
        s.add(Step(0, [("ability_mask", 0, mask, 2), ("defeated_flags", 0, 3, 1), ("tr_sealed", 0, 0, 1)]))    # start is the Boss Room of warden: defeated, so its seal does not refuse the Doorway
        s.load(START, 756, 152)
        s.frames(8)
        s.trigger(756, 152, RIGHT)
        snap(name, s.frames(220)[-1] + 1)
    recs, result = play(built, s.steps, READS, timeout_s=400)
    order = sorted(keys.values())
    snaps = {}
    for k, i in keys.items():
        cam, nt = result.info[f"snap{order.index(i) + 1}"].split(":")
        snaps[k] = bytes.fromhex(nt)
    return keys, recs, snaps, Tables(built)
def gate_cells(run, key, open_cols):
    keys, recs, snaps, t = run
    rec = recs[keys[key]]
    for c in GATES.values():
        for r in ROWS:
            got_tiles, got_attr = cell(snaps[key], rec["rl_orig"], c, r)
            want = t.shown(c, r, open_cols)
            assert got_tiles == t.tiles(want), (key, c, r, got_tiles, t.tiles(want))
            assert got_attr == t.attr(c, r, open_cols), (key, c, r, hex(got_attr), hex(t.attr(c, r, open_cols)))
@emulator
def test_the_twin_and_the_replacement_look_different(run):
    _, _, _, t = run
    assert t.tiles(t.map[8 * 16 + 6]) != t.tiles(0) and t.pal(6, 8, ()) != t.pal(6, 8, (6,))
@emulator
def test_a_direct_load_without_the_ability_draws_both_gates_locked(run):
    gate_cells(run, "locked", ())
@emulator
def test_the_grant_redraws_the_gate_through_the_queue_on_the_next_frame(run):
    keys, recs, _, _ = run
    gate_cells(run, "granted", ())                          # queued, the NMI has not written it yet
    assert recs[keys["granted"]]["ppu_tail"] != recs[keys["granted"]]["ppu_head"]
    gate_cells(run, "flushed", (GATES[LASSO],))             # the next NMI wrote it; the Dynamite gate is still locked
    assert recs[keys["flushed"]]["ppu_tail"] == recs[keys["flushed"]]["ppu_head"]
@emulator
def test_a_direct_load_with_the_ability_draws_the_gate_open_and_queues_nothing(run):
    keys, recs, _, _ = run
    gate_cells(run, "loaded_open", (GATES[LASSO],))
    assert recs[keys["loaded_open"]]["ppu_tail"] == recs[keys["loaded_open"]]["ppu_head"]
@emulator
def test_a_scrolled_in_room_draws_its_gates_as_the_ability_mask_says(run):
    keys, recs, _, _ = run
    for key in ("scroll_locked", "scroll_open"):
        r = recs[keys[key]]
        assert r["rl_index"] == HUB and r["ph_state"] != IN_TRANSITION, (key, r)
    gate_cells(run, "scroll_locked", ())
    gate_cells(run, "scroll_open", tuple(GATES.values()))

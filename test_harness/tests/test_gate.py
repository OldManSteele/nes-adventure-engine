"""Task 11.4 part B: the dynamic twin Metatiles of the Ability_Gates and the override list (R1.33, R1.34, R39.5, R39.6; design 5.3; plan Q2 to Q4).
Build_Tool (abilities.py `with_twins`, `twin_map`; rooms.py; limits.py): every Metatile inside a gate rectangle gets a twin Metatile_Table entry with the `dynamic` bit (props bit 5) and the
Room map holds the twin there; the Limit_Report counts the twins. Engine (-D GATES, the boss probe ROM of games/boss_probe, which has the gate `lasso_gate` over the west passage of Room 2, hub,
column 2, rows 9 and 10, Ability Lasso = 4): item_room_load fills `ov_list` (collide.s; 4 entries of x, y, w, h in Metatiles, replacement Metatile, Ability id ($FF unused), state) from the
gates section; props_at and the Physics_Step's cell lookup consult it only for a dynamic Metatile: locked (Ability missing) gives the Collision_Type solid, open gives the replacement (Metatile 0).
Probe ops (combat_probe.c, item.c item_probe_op): 38 room_load(cp_a) (cp_b = 1), 9 ability_grant(cp_a), 40 boss_new_game, 54 cp_r = props_at(cp_x, cp_y), 55 cp_a frames of physics_step(cp_b).
Parts C and D (item.c gate_update, item_apply IE_ABILITY): tr_gates bit 0 after each Room load and on the frame the Lasso Item (lasso_item, row 3) is collected by the real item_frame overlap (op 51
item_create, op 53 item_frame); the Collected_Flag, the Ability bit and the gate state change in that frame (R43.8); an Item created with the Ability already held is created and sets its flag (R43.11);
boss_new_game clears the Ability_Mask (Q7) and the next load locks the gate. The locked Doorway and Door of world.s are in test_gate_world.py, the HUD icon in test_hud_item.py.
Long tests: none (about 60 steps, under a minute)."""
from __future__ import annotations
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.metatiles import decode_metatile_table
from nesbuild.rooms import decode_room_blob
import test_combat as tc
from test_combat import Step
PROJECT = tc.REPO / "games" / "boss_probe"
OP_GRANT, OP_LOAD, OP_NEW, OP_PROPS, OP_STEPS = 9, 38, 40, 54, 55
START, HUB = 0, 2
LASSO = 4
BRICK, SKY = 2, 0                    # Metatile indices of metatiles.yaml
DYNAMIC = 0x20
SOLID, EMPTY = 1, 0
PAD_LEFT = 0x02
STANDING = 0x01
GATE_CELLS = [(2, 9), (2, 10)]       # (column, row) of the gate rectangle (32, 144, 16, 32)
SLOT = [("ov_list", 28), ("cp_r", 1), ("ph_x", 3), ("ability_mask", 2)]
UNUSED = [0, 0, 0, 0, 0, 0xFF, 0]
class Built:
    def __init__(self, root):
        import io
        out = io.StringIO()
        assert build_project(PROJECT, root / "build", boss=True, out=out, err=io.StringIO()) == 0
        self.report = out.getvalue()
        self.out = root / "build" / "boss_probe-boss"
        self.rom = self.out / "boss_probe-boss.nes"
        self.sym = load_symbols(self.out / "boss_probe-boss.lbl")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("gate"))
# ---------------------------------------------------------------------------------------------------- Build_Tool: the twins (R1.34)
def test_the_gate_cells_hold_a_dynamic_twin_with_the_graphics_and_collision_of_the_original(built):
    table = decode_metatile_table((built.out / "data" / "metatile_table.bin").read_bytes())
    blob = decode_room_blob((built.out / "data" / "room_hub.bin").read_bytes())
    twins = {blob["map"][r * 16 + c] for c, r in GATE_CELLS}
    assert len(twins) == 1
    twin = twins.pop()
    assert twin == 7                                             # after the 7 entries of metatiles.yaml
    assert table[twin] == (table[BRICK][0], table[BRICK][1], table[BRICK][2], True)
    assert not any(t[3] for i, t in enumerate(table) if i != twin)   # no other entry has the dynamic bit
    raw = (built.out / "data" / "metatile_table.bin").read_bytes()
    assert raw[4 * 256 + twin] == raw[4 * 256 + BRICK] | DYNAMIC
def test_cells_outside_the_rectangle_keep_their_metatiles(built):
    blob = decode_room_blob((built.out / "data" / "room_hub.bin").read_bytes())
    m = blob["map"]
    assert all(v < 7 for i, v in enumerate(m) if (i % 16, i // 16) not in GATE_CELLS)
    assert m[0] == BRICK and m[9 * 16 + 1] == SKY and m[10 * 16 + 3] == SKY
    for room in ("start", "climb", "wide"):                      # Rooms without a gate: no twin
        assert all(v < 7 for v in decode_room_blob((built.out / "data" / f"room_{room}.bin").read_bytes())["map"])
def test_the_limit_report_counts_the_twins(built):
    line = next(l for l in built.report.splitlines() if "Metatile_Table entries" in l)
    assert " 8 /" in line and "including 1 dynamic twins" in line, line          # 7 entries of metatiles.yaml plus the twin
# ---------------------------------------------------------------------------------------------------- Engine: the override list and the lookup
def lua_steps(steps):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",0,{c}}}' for n, c in SLOT) + "}"
    return "ENEMY_TABLE_PRG = 0\nSTEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + reads + '\nENTRIES = {"_props_at"}\n' + tc.LUA
def parse(text):
    size = sum(c for _, c in SLOT)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        out.append({"ov": [list(data[7 * i:7 * i + 7]) for i in range(4)], "r": data[28], "x": data[30] | data[31] << 8,
                    "mask": data[32] | data[33] << 8, "cycles": int(rec[2 * size:], 16)})
    return out
class Seq:
    def __init__(self):
        self.steps, self.r = [], {}
    def add(self, key, op, a=0, b=0, w=()):
        if key:
            self.r[key] = len(self.steps)
        self.steps.append(Step(op, a, b, list(w)))
    def props(self, key, x, y):
        self.add(key, OP_PROPS, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])
    def walk_left(self, key, x, frames=40):
        """The Player standing on the ground of hub (row 11, y 176) at x, hitbox 8 by 16, walking left for `frames` Physics_Steps."""
        put = [("ph_x", 0, x << 8, 3), ("ph_y", 0, 160 << 8, 3), ("ph_hbx", 0, 0, 1), ("ph_hby", 0, 0, 1), ("ph_hbw", 0, 8, 1), ("ph_hbh", 0, 16, 1),
               ("ph_vx", 0, 0, 2), ("ph_vy", 0, 0, 2), ("ph_prev", 0, PAD_LEFT, 1), ("ph_kb", 0, 0, 1), ("ph_inv", 0, 0, 1), ("ph_health", 0, 20, 1), ("ph_coyote", 0, 0, 1),
               ("ph_buffer", 0, 0, 1), ("ph_ev", 0, 0, 1), ("ph_state", 0, 0, 1), ("ph_flags", 0, STANDING, 1), ("ph_paused", 0, 0, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)]
        self.add(key, OP_STEPS, frames, PAD_LEFT, w=put)
@pytest.fixture(scope="module")
def run(built):
    s = Seq()
    s.add("new", OP_NEW, w=[("ph_x", 0, 1000 << 8, 3), ("ph_paused", 0, 0, 1)])
    s.add("load_start", OP_LOAD, START, 1, w=[("ability_mask", 0, 0, 2)])
    s.add("load_hub", OP_LOAD, HUB, 1)
    for c, r in GATE_CELLS:
        s.props(f"locked_{c}_{r}", 16 * c, 16 * r)
    s.props("locked_corner", 47, 175)                               # the last pixel of the rectangle
    s.props("out_left", 31, 150)
    s.props("out_right", 48, 165)
    s.props("out_above", 40, 143)
    s.props("out_below", 40, 176)                                    # the ground
    s.props("brick", 0, 0)
    s.walk_left("walk_locked", 64)
    s.add("grant", OP_GRANT, LASSO)
    for c, r in GATE_CELLS:
        s.props(f"open_{c}_{r}", 16 * c + 8, 16 * r + 8)
    s.props("open_out_right", 48, 165)
    s.props("open_brick", 0, 0)
    s.walk_left("walk_open", 64)
    s.add("load_hub2", OP_LOAD, HUB, 1)
    s.props("reloaded_open", 32, 144)
    s.add("load_start2", OP_LOAD, START, 1, w=[("ability_mask", 0, 0, 2)])
    s.add("load_hub3", OP_LOAD, HUB, 1)
    s.props("relocked", 32, 144)
    res = run_rom(built.rom, built.sym, lua_steps(s.steps), timeout_s=200, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse(res.info["records"])
    assert len(rec) == len(s.steps)
    return s.r, rec
def coll(p):
    return p & 7
def test_the_override_list_after_room_load(run):
    r, rec = run
    assert rec[r["load_start"]]["ov"] == [UNUSED] * 4                # a Room without a gate: every entry unused
    assert rec[r["load_hub"]]["ov"] == [[2, 9, 1, 2, SKY, LASSO, 0]] + [UNUSED] * 3
    assert rec[r["load_hub2"]]["ov"] == [[2, 9, 1, 2, SKY, LASSO, 1]] + [UNUSED] * 3      # a reload with the Lasso held: the same entry, state 1 (open, task 11.4 part C)
    assert rec[r["load_start2"]]["ov"] == [UNUSED] * 4                # the Room change cleared it (R35.7)
def test_props_at_is_solid_inside_the_gate_without_the_ability(run):
    r, rec = run
    for key in ("locked_2_9", "locked_2_10", "locked_corner", "relocked"):
        assert coll(rec[r[key]]["r"]) == SOLID, key
        assert rec[r[key]]["r"] & DYNAMIC, key                       # the twin's own bits are kept
def test_props_at_is_the_empty_replacement_with_the_ability(run):
    r, rec = run
    assert rec[r["grant"]]["mask"] == 1 << LASSO
    for key in ("open_2_9", "open_2_10", "reloaded_open"):
        assert rec[r[key]]["r"] == 0, key                            # the props of Metatile 0 (sky): empty, palette 0, no dynamic bit
def test_cells_outside_the_rectangle_are_unaffected(run):
    r, rec = run
    for key in ("out_left", "out_right", "out_above", "open_out_right"):
        assert rec[r[key]]["r"] == 0, key
    assert coll(rec[r["out_below"]]["r"]) == SOLID and not rec[r["out_below"]]["r"] & DYNAMIC
    assert rec[r["brick"]]["r"] == rec[r["open_brick"]]["r"] == SOLID | 1 << 3        # brick: solid, palette 1, with or without the Ability
def test_the_player_collides_with_the_gate_without_the_ability_and_walks_through_with_it(run):
    r, rec = run
    assert rec[r["walk_locked"]]["x"] == 48                          # stopped at the right edge of the gate column (pixel 48)
    assert rec[r["walk_open"]]["x"] < 32                             # through the gate column
def test_the_dynamic_lookup_cost(run):
    """props_at timed from its entry to cp_after (the banked return included): the dynamic lookup adds the scan of the list; a plain Metatile pays only the bit test (6 cycles)."""
    r, rec = run
    plain = rec[r["brick"]]["cycles"]
    locked = rec[r["locked_2_9"]]["cycles"]
    assert plain and locked
    assert 0 < locked - plain < 200, (plain, locked)


# ---------------------------------------------------------------------------------------------------- Parts C and D: gate_update, the pickup rules (R39.5, R39.6, R43.8, R43.11, Q7)
OP_CREATE, OP_FRAME = 51, 53
LASSO_ITEM, HEART = 3, 1                     # item_table rows of games/boss_probe/config/items.yaml (name order)
IF_PROTECTED, IF_FLAGGED = 2, 4
CF = 9                                       # the Collected_Flag index used by the test Items
SLOT2 = SLOT + [("tr_gates", 1), ("collected_flags", 32)]
FAR = 1000
def parse2(text):
    size = sum(c for _, c in SLOT2)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        out.append({"ov": [list(data[7 * i:7 * i + 7]) for i in range(4)], "x": data[30] | data[31] << 8, "mask": data[32] | data[33] << 8, "gates": data[34],
                    "flag": (data[35 + CF // 8] >> (CF & 7)) & 1, "r": data[28]})
    return out
def player_at(px):
    return [("ph_x", 0, px << 8, 3), ("ph_y", 0, 160 << 8, 3), ("ph_hbx", 0, 0, 1), ("ph_hby", 0, 0, 1), ("ph_hbw", 0, 8, 1), ("ph_hbh", 0, 16, 1), ("ph_state", 0, 0, 1),
            ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)]
@pytest.fixture(scope="module")
def run2(built):
    global SLOT
    s = Seq()
    s.add("new", OP_NEW, w=player_at(FAR) + [("ph_paused", 0, 0, 1)])
    s.add("load_start", OP_LOAD, START, 1)
    s.add("load_hub", OP_LOAD, HUB, 1)
    s.walk_left("walk_locked", 64)
    s.add("create", OP_CREATE, LASSO_ITEM, IF_PROTECTED | IF_FLAGGED, w=[("cp_x", 0, 60, 2), ("cp_y", 0, 160, 2)])
    s.add("far", OP_FRAME, w=[("item_cf", 0, CF, 1)] + player_at(FAR))              # an Item that nobody touches: nothing changes
    s.add("collect", OP_FRAME, w=player_at(60))                                      # the first overlapping frame
    s.add("after", OP_FRAME)
    s.walk_left("walk_open", 64)
    s.add("load_hub2", OP_LOAD, HUB, 1)                                              # a reload with the Ability held: the gate is open at once
    s.add("create_held", OP_CREATE, LASSO_ITEM, IF_PROTECTED | IF_FLAGGED, w=[("cp_x", 0, 60, 2), ("cp_y", 0, 160, 2)] + [("collected_flags", 1, 0, 1)])   # R43.11: the flag is clear, the mask holds the Ability
    s.add("held_far", OP_FRAME, w=[("item_cf", 0, CF, 1)] + player_at(FAR))
    s.add("held_collect", OP_FRAME, w=player_at(60))
    s.add("held_after", OP_FRAME)
    s.add("new_game", OP_NEW, w=player_at(FAR))                                      # Q7: the mask and the gates are cleared by a new game
    s.add("load_hub3", OP_LOAD, HUB, 1)
    s.walk_left("walk_relocked", 64)
    s.add("load_start2", OP_LOAD, START, 1)                                          # a Room without a gate: tr_gates clear
    old = SLOT
    SLOT = SLOT2
    try:
        res = run_rom(built.rom, built.sym, lua_steps(s.steps), timeout_s=200, allow_lag=True)
    finally:
        SLOT = old
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse2(res.info["records"])
    assert len(rec) == len(s.steps)
    return s.r, rec
def test_tr_gates_bit_g_is_set_while_gate_g_is_locked_and_follows_the_grant(run2):
    r, rec = run2
    assert rec[r["load_start"]]["gates"] == 0                                        # no gate in start
    assert rec[r["load_hub"]]["gates"] == 1                                          # gate 0 (lasso_gate) locked: bit 0
    assert rec[r["load_hub"]]["ov"][0][6] == 0
    assert rec[r["load_hub2"]]["gates"] == 0 and rec[r["load_hub2"]]["ov"][0][6] == 1   # the Ability held: bit clear and open at the Room load
    assert rec[r["load_start2"]]["gates"] == 0
def test_collecting_the_ability_item_changes_flag_mask_and_gate_in_the_same_frame(run2):
    r, rec = run2
    far, hit = rec[r["far"]], rec[r["collect"]]
    assert (far["flag"], far["mask"], far["gates"], far["ov"][0][6]) == (0, 0, 1, 0)
    assert (hit["flag"], hit["mask"], hit["gates"], hit["ov"][0][6]) == (1, 1 << LASSO, 0, 1)     # R43.8: the first overlapping frame
    assert rec[r["after"]]["gates"] == 0
def test_the_player_is_blocked_before_and_walks_through_after_the_pickup(run2):
    r, rec = run2
    assert rec[r["walk_locked"]]["x"] == 48
    assert rec[r["walk_open"]]["x"] < 32
def test_an_item_created_with_the_ability_held_is_created_and_sets_its_flag(run2):
    r, rec = run2
    assert rec[r["create_held"]]["r"] != 0xFF                                        # R43.11: the Item exists
    assert rec[r["held_far"]]["flag"] == 0 and rec[r["held_far"]]["mask"] == 1 << LASSO
    assert rec[r["held_collect"]]["flag"] == 1 and rec[r["held_collect"]]["mask"] == 1 << LASSO and rec[r["held_collect"]]["gates"] == 0
def test_a_new_game_locks_the_gate_again(run2):
    r, rec = run2
    assert rec[r["new_game"]]["mask"] == 0 and rec[r["new_game"]]["flag"] == 0
    assert rec[r["load_hub3"]]["gates"] == 1 and rec[r["load_hub3"]]["ov"][0][6] == 0
    assert rec[r["walk_relocked"]]["x"] == 48

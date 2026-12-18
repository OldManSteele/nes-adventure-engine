"""Task 11.3 parts B and C: the Collected_Flags and the Items pool (engine/src/item.c, engine/src/item_a.s, engine/include/item.h; R6.13, R6.16, R40.3 to R40.5, R41.2 to R41.4, R41.7, R42.3 to R42.6,
R42.16, R43.8; design 5.8, 5.19, plan Q1, Q4, Q6).
The ROM is the Boss test ROM of games/boss_probe (items.yaml present, so -D ITEMS): probe ops 48 cp_r = cflag_get(cp_a), 49 cflag_set(cp_a), 50 cflag_clear_all, 51 cp_r = item_create(cp_a, cp_x, cp_y, cp_b),
52 item_apply(cp_a), 53 item_frame, and the Boss ops 40 boss_new_game (which calls item_new_game), 43 flag_get, 44 flag_set. The pool, the Player_Hitbox and OAM entries 48 to 53 are read after each step.
Part E (Enemy Drops, drop_roll in item.c, combat.s @kill; R42.1, R42.9, R42.10, R42.18, R42.21) follows; part F (item_room_load, boss_reward_hook, item_retry; R43.2, R43.4 to R43.8, R43.10,
R43.13 to R43.16, P29, P30) is at the end of the file (the scroll and fade arrivals are in test_transition_boss.py).
Long tests: none (about 30 steps for part B, about 620 for part C, about 700 for part E, about 90 for part F, under a minute each)."""
from __future__ import annotations
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import test_combat as tc
from test_combat import Step
PROJECT = tc.REPO / "games" / "boss_probe"
OP_NEW, OP_GET, OP_SET, OP_CGET, OP_CSET, OP_CCLEAR = 40, 43, 44, 48, 49, 50
SLOT = [("collected_flags", 32), ("defeated_flags", 4), ("cp_r", 1)]
class Built:
    def __init__(self, root):
        assert build_project(PROJECT, root / "build", boss=True) == 0
        out = root / "build" / "boss_probe-boss"
        self.rom = out / "boss_probe-boss.nes"
        self.sym = load_symbols(out / "boss_probe-boss.lbl")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("item"))
def lua_steps(steps, slot=SLOT, entries="{}"):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",0,{c}}}' for n, c in slot) + "}"
    return "ENEMY_TABLE_PRG = 0\nSTEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + reads + "\nENTRIES = " + entries + "\n" + tc.LUA
def parse(text):
    size = sum(c for _, c in SLOT)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        out.append({"collected": list(data[:32]), "defeated": list(data[32:36]), "r": data[36]})
    return out
@pytest.fixture(scope="module")
def run(built):
    steps, r = [], {}
    def add(key, op, a=0):
        r[key] = len(steps)
        steps.append(Step(op, a))
    add("new", OP_NEW)
    add("get0_clear", OP_CGET, 0)
    for i in (0, 7, 8, 255):
        add(f"set{i}", OP_CSET, i)
        add(f"get{i}", OP_CGET, i)
    for i in (1, 6, 9, 254, 247):
        add(f"neighbour{i}", OP_CGET, i)
    add("dset3", OP_SET, 3)
    add("dget3", OP_GET, 3)
    add("cget3", OP_CGET, 3)
    add("cset20", OP_CSET, 20)
    add("dget20", OP_GET, 20)
    add("dstill3", OP_GET, 3)
    add("clear", OP_CCLEAR)                  # clears the Collected_Flags only
    add("clear_get0", OP_CGET, 0)
    add("clear_dget3", OP_GET, 3)
    add("cset5", OP_CSET, 5)
    add("newgame", OP_NEW)                   # boss_new_game clears both arrays
    add("new_cget5", OP_CGET, 5)
    add("new_dget3", OP_GET, 3)
    res = run_rom(built.rom, built.sym, lua_steps(steps), timeout_s=120, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    return r, parse(res.info["records"])
def test_set_get_at_the_edges_of_the_array(run):
    r, rec = run
    assert rec[r["get0_clear"]]["r"] == 0
    for i in (0, 7, 8, 255):
        assert rec[r[f"set{i}"]]["collected"][i >> 3] & (1 << (i & 7))
        assert rec[r[f"get{i}"]]["r"] == 1
    last = rec[r["get255"]]["collected"]
    assert last[0] == 0x81 and last[1] == 0x01 and last[31] == 0x80 and not any(last[2:31])      # only bits 0, 7, 8 and 255
def test_neighbouring_bits_stay_clear(run):
    r, rec = run
    assert [rec[r[f"neighbour{i}"]]["r"] for i in (1, 6, 9, 254, 247)] == [0] * 5
def test_defeated_flags_and_collected_flags_are_separate(run):
    r, rec = run
    assert rec[r["dget3"]]["r"] == 1 and rec[r["cget3"]]["r"] == 0
    assert rec[r["dget20"]]["r"] == 0 and rec[r["cset20"]]["defeated"] == [0x08, 0, 0, 0]
    assert rec[r["dstill3"]]["r"] == 1
def test_clear_all_leaves_the_defeated_flags(run):
    r, rec = run
    assert rec[r["clear"]]["collected"] == [0] * 32
    assert rec[r["clear_get0"]]["r"] == 0 and rec[r["clear_dget3"]]["r"] == 1
def test_boss_new_game_clears_both_arrays(run):
    r, rec = run
    assert rec[r["cset5"]]["collected"][0] == 0x20
    after = rec[r["newgame"]]
    assert after["collected"] == [0] * 32 and after["defeated"] == [0] * 4
    assert rec[r["new_cget5"]]["r"] == 0 and rec[r["new_dget3"]]["r"] == 0


# ---------------------------------------------------------------------------------------------------- part C: the Items pool
OP_CREATE, OP_APPLY, OP_FRAME = 51, 52, 53
AMMO_BOX, HEART, CONTAINER, LASSO, ONE_UP, RAPID = range(6)      # item_table rows: the Items of games/boss_probe/config/items.yaml in name order
IF_DROP, IF_PROTECTED, IF_FLAGGED, IF_EXPIRE = 1, 2, 4, 8
NONE = 0xFF
LIFETIME, BLINK = 480, 120          # physics.yaml defaults (R42.6), DROP_LIFETIME and DROP_BLINK of the generated header
START_HEALTH = 50                   # starting_state.yaml max_health
LASSO_ID = 4                        # abilities.yaml
RAPID_ROW = 1                       # temp_weapon_table row of rapid_fire (rows sorted by name: buckshot 0)
POOL = [("item_id", 6), ("item_fl", 6), ("item_cf", 6), ("item_xlo", 6), ("item_xhi", 6), ("item_ylo", 6), ("item_yhi", 6), ("item_ord", 6), ("item_seq", 1), ("pend_id", 4), ("pend_xlo", 4), ("item_tlo", 6), ("item_thi", 6),
        ("collected_flags", 32), ("ph_health", 1), ("player_health_max", 1), ("lives", 1), ("ability_mask", 2), ("wpn_ammo", 6), ("wpn_tmp_type", 1), ("wpn_tmp_val", 2), ("enemy_rand_state", 2), ("enemy_state", 1), ("cp_r", 1)]
OAM_FIRST = 48
def parse_pool(text, pool=None):
    pool = pool or POOL
    out = []
    size = sum(c for _, c in pool)
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * (size + 24)])
        row, at = {}, 0
        for name, c in pool:
            row[name] = list(data[at:at + c])
            at += c
        row["timer"] = [row["item_tlo"][i] | row["item_thi"][i] << 8 for i in range(6)]
        row["x"] = [row["item_xlo"][i] | row["item_xhi"][i] << 8 for i in range(6)]
        row["y"] = [row["item_ylo"][i] | row["item_yhi"][i] << 8 for i in range(6)]
        row["oam"] = list(data[at:at + 24])
        row["cycles"] = int(rec[2 * (size + 24):], 16)
        out.append(row)
    return out
class Seq:
    def __init__(self):
        self.steps, self.r = [], {}
    def add(self, key, op, a=0, b=0, w=()):
        if key:
            self.r[key] = len(self.steps)
        self.steps.append(Step(op, a, b, list(w)))
    def create(self, key, item, x, y, flags):
        self.add(key, OP_CREATE, item, flags, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])
def player(px, py=100, state=0):
    """The Player_Hitbox (8 by 16 at the position) and the Camera at 0."""
    return [("ph_x", 0, px << 8, 3), ("ph_y", 0, py << 8, 3), ("ph_hbx", 0, 0, 1), ("ph_hby", 0, 0, 1), ("ph_hbw", 0, 8, 1), ("ph_hbh", 0, 16, 1), ("ph_state", 0, state, 1),
            ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)]
FAR = 1000                  # a Player position that overlaps no Item
def pool_steps():
    s = Seq()
    s.add("new", OP_NEW, w=player(FAR) + [("ph_paused", 0, 0, 1)])
    # the effects (R40.3 to R40.5, R23.28)
    s.add("heal", OP_APPLY, HEART, w=[("ph_health", 0, 30, 1)])
    s.add("heal_cap", OP_APPLY, HEART, w=[("ph_health", 0, 45, 1)])
    s.add("raise", OP_APPLY, CONTAINER)
    s.add("heal_raised", OP_APPLY, HEART)
    s.add("life", OP_APPLY, ONE_UP)
    s.add("ability", OP_APPLY, LASSO, w=[("ability_mask", 0, 0, 2)])
    s.add("ammo", OP_APPLY, AMMO_BOX, w=[("wpn_ammo", 0, 3, 1)])
    s.add("ammo_cap", OP_APPLY, AMMO_BOX)
    s.add("temp", OP_APPLY, RAPID, w=[("wpn_tmp_type", 0, NONE, 1), ("wpn_tmp_val", 0, 0, 2)])
    s.add("temp_direct", 3, RAPID_ROW, 30, w=[("wpn_tmp_type", 0, NONE, 1), ("wpn_tmp_val", 0, 0, 2)])     # op 3 wpn_pickup_temp(row, 30): the same result
    s.add("bad_apply", OP_APPLY, 6, w=[("ph_health", 0, 1, 1)])
    # Drop_Eviction (part D): the earliest spawn order goes first (R42.11)
    s.add("new2", OP_NEW)
    for i in range(6):
        s.create(f"fill{i}", HEART, 16 * i, 40, IF_DROP)
    s.create("full", HEART, 200, 40, IF_DROP)
    s.create("full2", HEART, 210, 40, IF_DROP)
    s.add("new3", OP_NEW)
    s.create("bad_id", 6, 0, 0, 0)
    # expiry and blink (R42.3, R42.4), a Placed_Item and a protected Drop that never expire (R41.4)
    s.create("drop", HEART, 40, 60, IF_DROP)
    s.create("placed", HEART, 80, 60, IF_PROTECTED | IF_FLAGGED)
    s.create("pdrop", CONTAINER, 120, 60, IF_DROP)
    s.add("cf", OP_FRAME, w=[("item_cf", 1, 9, 1)])
    for f in range(2, LIFETIME + 21):
        s.add(f"f{f}", OP_FRAME)
    # collection on the first overlapping frame (R41.7), the Collected_Flag and the effect on that frame (R43.8)
    s.add("new4", OP_NEW, w=player(FAR) + [("ph_health", 0, 20, 1)])
    s.create("c_placed", HEART, 110, 100, IF_PROTECTED | IF_FLAGGED)       # hitbox 112 to 116 by 102 to 106
    s.create("c_drop", ONE_UP, 110, 140, IF_DROP)                          # hitbox 112 to 116 by 142 to 146, below the Player
    s.add("c_cf", OP_FRAME, w=[("item_cf", 0, 37, 1)] + player(104))       # right edge 112: touching, no overlap
    s.add("c_dead", OP_FRAME, w=player(105, state=6))                     # overlaps, but a dead Player collects nothing
    s.add("c_hit", OP_FRAME, w=player(105))                                # right edge 113: the first overlapping frame
    s.add("c_after", OP_FRAME)
    s.add("c_ytouch", OP_FRAME, w=player(105, py=126))                     # bottom 142: touching the drop's top
    s.add("c_yhit", OP_FRAME, w=player(105, py=127))
    s.add("c_left", OP_FRAME)
    # the OAM entry of a live Item (entries 48 to 53)
    s.add("new5", OP_NEW, w=player(FAR))
    s.create("o_a", HEART, 72, 50, 0)
    s.create("o_b", HEART, 300, 50, 0)                                      # off the screen
    s.add("o_draw", OP_FRAME)
    s.add("o_cam", OP_FRAME, w=[("cam_x", 0, 8, 2)])
    # a pool of Protected_Items refuses a Drop and evicts nothing (R42.13, R42.14); the refused Drop takes no entry
    s.add("p_new", OP_NEW, w=player(FAR))
    for i in range(6):
        s.create(f"p{i}", HEART, 16 * i, 40, IF_PROTECTED | IF_FLAGGED)
    s.create("p_drop", HEART, 200, 40, IF_DROP)
    s.add("p_frame", OP_FRAME)
    # a Protected_Item that cannot be created stays pending (R42.15) and is created on the frame after an entry is free
    s.create("q_make", CONTAINER, 220, 50, IF_PROTECTED)
    s.add("q_frame", OP_FRAME)
    s.add("q_frame2", OP_FRAME, w=[("item_id", 2, NONE, 1)])                  # entry 2 is free before this frame's item_frame
    s.add("q_after", OP_FRAME)
    # protected entries between the Drops are never evicted; the Drops go earliest first
    s.add("m_new", OP_NEW, w=player(FAR))
    for i in range(6):
        s.create(f"m{i}", HEART, 16 * i, 40, IF_DROP if i % 2 == 0 else IF_PROTECTED | IF_FLAGGED)
    s.create("m_a", HEART, 100, 80, IF_DROP)
    s.create("m_b", HEART, 110, 80, IF_DROP)
    s.create("m_c", HEART, 120, 80, IF_DROP)
    s.create("m_d", HEART, 130, 80, IF_DROP)
    # a Protected_Item with Evictable_Drops in the pool evicts the earliest at once (R42.14)
    s.add("e_new", OP_NEW, w=player(FAR))
    for i in range(6):
        s.create(f"e{i}", HEART, 16 * i, 40, IF_DROP)
    s.create("e_prot", HEART, 150, 80, IF_PROTECTED)
    # expiry comes before eviction in a frame (R42.16): entry 2 expires on the frame, so the pending Protected_Item takes it and the older Drop in entry 1 stays
    s.add("x_new", OP_NEW, w=player(FAR))
    for i in range(6):
        s.create(f"x{i}", HEART, 16 * i, 40, IF_PROTECTED | IF_FLAGGED)
    s.create("x_pend", CONTAINER, 220, 50, IF_PROTECTED)
    s.add("x_frame", OP_FRAME, w=[("item_fl", 1, IF_DROP | IF_EXPIRE, 1), ("item_tlo", 1, 200, 1), ("item_thi", 1, 1, 1),
                                   ("item_fl", 2, IF_DROP | IF_EXPIRE, 1), ("item_tlo", 2, 1, 1), ("item_thi", 2, 0, 1)])
    s.add("x_after", OP_FRAME)
    return s
@pytest.fixture(scope="module")
def pool(built):
    s = pool_steps()
    script = lua_steps(s.steps, slot=POOL, entries='{"_item_frame"}')
    plain = "READS = {" + ",".join(f'{{"{n}",0,{c}}}' for n, c in POOL) + "}"
    assert plain in script
    script = script.replace(plain, plain[:-1] + f',{{"oam_buf",{OAM_FIRST * 4},24}}' + "}", 1)      # OAM entries 48 to 53
    res = run_rom(built.rom, built.sym, script, timeout_s=300, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse_pool(res.info["records"])
    assert len(rec) == len(s.steps)
    return s.r, rec
def test_restore_health_is_capped_at_the_maximum(pool):
    r, rec = pool
    assert rec[r["new"]]["player_health_max"] == [START_HEALTH] and rec[r["new"]]["lives"] == [3]
    assert rec[r["heal"]]["ph_health"] == [40]
    assert rec[r["heal_cap"]]["ph_health"] == [START_HEALTH]
def test_raise_max_health(pool):
    r, rec = pool
    assert rec[r["raise"]]["player_health_max"] == [START_HEALTH + 5] and rec[r["raise"]]["ph_health"] == [START_HEALTH]
    assert rec[r["heal_raised"]]["ph_health"] == [START_HEALTH + 5]
def test_extra_life(pool):
    r, rec = pool
    assert rec[r["life"]]["lives"] == [4]
def test_grant_ability(pool):
    r, rec = pool
    assert rec[r["ability"]]["ability_mask"] == [1 << LASSO_ID, 0]
def test_item_ammo_added_and_capped(pool):
    r, rec = pool
    assert rec[r["ammo"]]["wpn_ammo"][0] == 7               # 3 + 4
    assert rec[r["ammo_cap"]]["wpn_ammo"][0] == 9           # item_ammo_max of dynamite_blast
def test_temporary_weapon_through_wpn_pickup_temp(pool):
    r, rec = pool
    a, b = rec[r["temp"]], rec[r["temp_direct"]]
    assert a["wpn_tmp_type"] == [RAPID_ROW] and a["wpn_tmp_val"] == b["wpn_tmp_val"] and a["wpn_tmp_val"] != [0, 0]
def test_an_item_id_outside_the_table_does_nothing(pool):
    r, rec = pool
    assert rec[r["bad_apply"]]["ph_health"] == [1]
    assert rec[r["bad_id"]]["cp_r"] == [NONE] and rec[r["bad_id"]]["item_id"] == [NONE] * 6
def test_the_earliest_spawn_order_is_evicted_first(pool):
    r, rec = pool
    assert [rec[r[f"fill{i}"]]["cp_r"][0] for i in range(6)] == list(range(6))
    assert [rec[r[f"fill{i}"]]["item_ord"][i] for i in range(6)] == list(range(6))     # the spawn order
    full = rec[r["full"]]
    assert full["cp_r"] == [0] and full["item_ord"] == [6, 1, 2, 3, 4, 5] and full["x"][:2] == [200, 16]
    full2 = rec[r["full2"]]
    assert full2["cp_r"] == [1] and full2["item_ord"] == [6, 7, 2, 3, 4, 5] and full2["x"][:3] == [200, 210, 32]
    assert rec[r["new3"]]["item_id"] == [NONE] * 6


def test_a_pool_of_protected_items_refuses_a_drop_and_evicts_nothing(pool):
    r, rec = pool
    full = rec[r["p5"]]
    assert full["item_id"] == [HEART] * 6 and full["item_seq"] == [6]
    d = rec[r["p_drop"]]
    assert d["cp_r"] == [NONE] and d["item_id"] == [HEART] * 6 and d["x"] == [16 * i for i in range(6)]
    assert d["item_seq"] == [6] and d["pend_id"] == [NONE] * 4        # no entry taken, no spawn order used, a Drop is not kept pending
    f = rec[r["p_frame"]]
    assert f["item_id"] == [HEART] * 6 and f["item_ord"] == list(range(6))


def test_a_pending_protected_item_is_created_when_room_appears(pool):
    r, rec = pool
    m = rec[r["q_make"]]
    assert m["cp_r"] == [NONE] and m["item_id"] == [HEART] * 6 and m["pend_id"][0] == CONTAINER and m["pend_xlo"][0] == 220
    assert rec[r["q_frame"]]["pend_id"][0] == CONTAINER and rec[r["q_frame"]]["item_id"] == [HEART] * 6     # retried, no room, nothing lost
    c = rec[r["q_frame2"]]
    assert c["pend_id"] == [NONE] * 4 and c["item_id"][2] == CONTAINER and c["x"][2] == 220 and c["item_ord"][2] == 6
    assert c["item_id"][:2] + c["item_id"][3:] == [HEART] * 5 and c["oam"][8] != 0xFF
    assert rec[r["q_after"]]["item_id"][2] == CONTAINER


def test_protected_entries_are_never_evicted_and_drops_go_earliest_first(pool):
    r, rec = pool
    assert [rec[r[k]]["cp_r"][0] for k in ("m_a", "m_b", "m_c", "m_d")] == [0, 2, 4, 0]
    d = rec[r["m_c"]]
    assert d["item_ord"] == [6, 1, 7, 3, 8, 5] and d["item_fl"][1] == IF_PROTECTED | IF_FLAGGED     # entries 1, 3, 5 (Protected_Items) kept
    last = rec[r["m_d"]]
    assert last["item_ord"] == [9, 1, 7, 3, 8, 5] and last["item_seq"] == [10]      # the new Drops are Evictable_Drops too: the earliest of them goes
    e = rec[r["e_prot"]]
    assert e["cp_r"] == [0] and e["item_ord"][0] == 6 and e["item_fl"][0] == IF_PROTECTED and e["item_ord"][1:] == [1, 2, 3, 4, 5]


def test_expiry_comes_before_eviction_in_the_same_frame(pool):
    r, rec = pool
    p = rec[r["x_pend"]]
    assert p["pend_id"][0] == CONTAINER and p["item_id"] == [HEART] * 6
    f = rec[r["x_frame"]]
    assert f["pend_id"] == [NONE] * 4 and f["item_id"][2] == CONTAINER and f["item_id"][1] == HEART and f["item_fl"][1] == IF_DROP | IF_EXPIRE
    assert f["timer"][1] == 455                                           # the older Drop kept its place and was counted down
    assert rec[r["x_after"]]["item_id"][1] == HEART


def test_create_sets_the_entry(pool):
    r, rec = pool
    e = rec[r["pdrop"]]
    assert e["item_id"][:3] == [HEART, HEART, CONTAINER] and e["x"][:3] == [40, 80, 120] and e["y"][:3] == [60, 60, 60]
    assert e["item_fl"][:3] == [IF_DROP | IF_EXPIRE, IF_PROTECTED | IF_FLAGGED, IF_DROP]     # a raise_max_health Drop is protected by its effect (R41.2)
    assert e["timer"][:3] == [LIFETIME, 0, 0]
def frame_rows(r, rec):
    """rec of the n-th item_frame after the creation of the Drop (n = 1, 2, ...)."""
    return {1: rec[r["cf"]], **{f: rec[r[f"f{f}"]] for f in range(2, LIFETIME + 21)}}
def test_drop_expires_after_exactly_drop_lifetime_frames(pool):
    r, rec = pool
    rows = frame_rows(r, rec)
    assert [rows[f]["timer"][0] for f in (1, 2, LIFETIME - 1)] == [LIFETIME - 1, LIFETIME - 2, 1]
    assert all(rows[f]["item_id"][0] == HEART for f in range(1, LIFETIME))
    assert rows[LIFETIME]["item_id"][0] == NONE
    assert rows[LIFETIME]["oam"][0] == 0xFF and rows[LIFETIME + 20]["oam"][0] == 0xFF
def test_drop_blinks_in_the_last_drop_blink_frames(pool):
    r, rec = pool
    rows = frame_rows(r, rec)
    for f in range(1, LIFETIME):
        left = LIFETIME - f
        hidden = rows[f]["oam"][0] == 0xFF
        assert hidden == (left <= BLINK and left % 2 == 1), (f, left)
def test_placed_items_and_protected_drops_never_expire(pool):
    r, rec = pool
    last = rec[r[f"f{LIFETIME + 20}"]]
    assert last["item_id"][1:3] == [HEART, CONTAINER] and last["timer"][1:3] == [0, 0]
    assert last["oam"][4] != 0xFF and last["oam"][8] != 0xFF
    assert last["collected_flags"] == [0] * 32 and last["item_cf"][1] == 9
def test_collect_on_the_first_overlapping_frame(pool):
    r, rec = pool
    assert rec[r["c_cf"]]["item_id"][:2] == [HEART, ONE_UP]                   # edges touching: no overlap
    assert rec[r["c_dead"]]["item_id"][:2] == [HEART, ONE_UP]
    hit = rec[r["c_hit"]]
    assert hit["item_id"][:2] == [NONE, ONE_UP] and hit["oam"][0] == 0xFF
    assert hit["ph_health"] == [30]                                           # the effect on the same frame
    assert rec[r["c_ytouch"]]["item_id"][1] == ONE_UP and rec[r["c_ytouch"]]["lives"] == [3]
    assert rec[r["c_yhit"]]["item_id"][1] == NONE and rec[r["c_yhit"]]["lives"] == [4]
    assert rec[r["c_left"]]["lives"] == [4]                                   # collected once
def test_collected_flag_set_on_the_frame_of_collection(pool):
    r, rec = pool
    assert rec[r["c_dead"]]["collected_flags"] == [0] * 32
    flags = rec[r["c_hit"]]["collected_flags"]
    assert flags[37 >> 3] == 1 << (37 & 7) and sum(flags) == flags[37 >> 3]
    assert rec[r["c_yhit"]]["collected_flags"] == flags                       # a Drop has no Collected_Flag (R42.10)
def test_oam_entry_of_a_live_item(pool):
    r, rec = pool
    d = rec[r["o_draw"]]["oam"]
    assert d[0] == 50 + 31 and d[2] == 1 and d[3] == 72                      # y, palette 1 of spark, x
    assert d[4] == 0xFF and all(d[4 * i] == 0xFF for i in range(2, 6))
    c = rec[r["o_cam"]]["oam"]
    assert c[3] == 64 and c[1] == d[1]
def test_item_frame_cycles(pool):
    r, rec = pool
    two = [rec[r[k]]["cycles"] for k in ("c_cf", "c_dead") if rec[r[k]]["cycles"]]       # two live entries; a frame with an NMI inside is not timed (0), so two such frames are offered
    assert two and all(c < 2000 for c in two), two
    print("item_frame cycles: two live", two, "three live", rec[r["f2"]]["cycles"])

# ---------------------------------------------------------------------------------------------------- part E: Enemy Drops
# The Enemies of games/boss_probe/config/enemies.yaml with a drop (definitions in name order): zeta100 13 (heart, 100 percent), zeta50 14 (heart, 50), zetagated 15 (heart_container,
# 100 percent, requires the Lasso). bat 0 has no drop. A kill is op 20 (the short_blade, damage 3, on an active Enemy of Health 3 in pool entry 0); the Enemy's origin is the Drop's.
OP_DAMAGE, OP_LOAD = 20, 38
ZETA100, ZETA50, ZETAGATED, BAT = 13, 14, 15, 0
BLADE = tc.BLADE
ACTIVE = 0x40                       # Lifecycle_State active << 5
def rand_next(state):
    """Enemy_Random (enemy_a.s): x ^= x << 7; x ^= x >> 9; x ^= x << 8 on 16 bits; returns (the new state, the high byte)."""
    state ^= (state << 7) & 0xFFFF
    state ^= state >> 9
    state ^= (state << 8) & 0xFFFF
    return state, state >> 8
def succeeds(seed, probability):
    state, roll = rand_next(seed)
    return state, (roll * 100) >> 8 < probability
def kill(s, key, d, seed, x=150, y=70, mask=0):
    s.add(key, OP_DAMAGE, 0, BLADE, w=[("enemy_def", 0, d, 1), ("enemy_state", 0, ACTIVE, 1), ("enemy_health", 0, 3, 1), ("enemy_flags", 0, 0, 1), ("enemy_xl", 0, x & 255, 1),
                                         ("enemy_xyhi", 0, (x >> 8) | (y >> 8) << 4, 1), ("enemy_yl", 0, y & 255, 1), ("enemy_rand_state", 0, seed, 2), ("ability_mask", 0, mask, 2),
                                         ("cp_src", 0, x, 2)])
SEEDS = [0x0001, 0x1234, 0x2BAD, 0x4000, 0x5A5A, 0x7777, 0x9ABC, 0xBEEF, 0xC0DE, 0xDEAD, 0xF00D, 0xFFFF, 0x0F0F, 0x3C3C, 0x6001, 0xA5A5]
HEART_CONT_FL = IF_DROP                      # a protected effect Drop has no IF_EXPIRE and no IF_FLAGGED
def drop_steps():
    s = Seq()
    new = lambda key: s.add(key, OP_NEW, w=player(FAR) + [("ph_paused", 0, 0, 1)])
    new("new")
    kill(s, "d100", ZETA100, 0x1234)
    for f in range(1, LIFETIME + 2):
        s.add(f"x{f}", OP_FRAME)
    new("n1")
    kill(s, "none", BAT, 0x1234)
    for i, seed in enumerate(SEEDS):
        new(f"n50_{i}")
        kill(s, f"d50_{i}", ZETA50, seed)
    new("n2")
    kill(s, "gate_clear", ZETAGATED, 0x1234, mask=0)
    new("n3")
    kill(s, "gate_set", ZETAGATED, 0x1234, mask=1 << LASSO_ID)
    s.add("gate_frames", OP_FRAME, w=player(FAR))
    for f in range(1, LIFETIME + 21):
        s.add(f"g{f}", OP_FRAME)
    new("n4")
    for i in range(6):
        s.create(f"p{i}", HEART, 16 * i, 40, IF_PROTECTED | IF_FLAGGED)
    kill(s, "refused", ZETA100, 0x1234)
    kill(s, "refused_gate", ZETAGATED, 0x4000, mask=1 << LASSO_ID)
    new("n5")
    kill(s, "reload_drop", ZETA100, 0x1234)
    s.create("reload_placed", HEART, 80, 60, IF_PROTECTED | IF_FLAGGED)
    s.create("reload_prot", CONTAINER, 120, 60, IF_PROTECTED)
    for i in range(3):
        s.create(f"reload_fill{i}", HEART, 20 * i, 90, IF_PROTECTED | IF_FLAGGED)
    s.create("reload_pending", HEART, 100, 90, IF_PROTECTED)
    s.create("reload_pending2", HEART, 110, 90, IF_PROTECTED)          # the pool is full: the Protected_Item is pending (R42.15)
    s.add("reload_cset", 49, 7)                                       # a Collected_Flag, which an unload leaves alone
    s.add("reload", OP_LOAD, 2, 1)
    s.add("reload_frame", OP_FRAME)
    return s
@pytest.fixture(scope="module")
def drops(built):
    s = drop_steps()
    script = lua_steps(s.steps, slot=POOL, entries='{"_item_frame"}')
    plain = "READS = {" + ",".join(f'{{"{n}",0,{c}}}' for n, c in POOL) + "}"
    script = script.replace(plain, plain[:-1] + f',{{"oam_buf",{OAM_FIRST * 4},24}}' + "}", 1)
    res = run_rom(built.rom, built.sym, script, timeout_s=300, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse_pool(res.info["records"])
    assert len(rec) == len(s.steps)
    return s.r, rec
def state(row):
    return row["enemy_rand_state"][0] | row["enemy_rand_state"][1] << 8
def test_a_drop_at_100_percent_is_created_at_the_enemys_origin(drops):
    r, rec = drops
    d = rec[r["d100"]]
    assert d["item_id"][0] == HEART and d["item_id"][1:] == [NONE] * 5 and d["item_fl"][0] == IF_DROP | IF_EXPIRE
    assert d["x"][0] == 150 and d["y"][0] == 70 and d["item_cf"][0] == NONE and d["timer"][0] == LIFETIME
    assert state(d) == rand_next(0x1234)[0]
def test_no_drop_without_a_drop_setting_and_the_roll_is_not_drawn(drops):
    r, rec = drops           # probability 0 (the table row of an Enemy without a drop is 0xFF, 0) draws no number either: drop_roll returns before the draw; the fixed bank has no room for a probe Enemy at 0 percent
    assert rec[r["none"]]["item_id"] == [NONE] * 6 and state(rec[r["none"]]) == 0x1234
def test_a_drop_at_50_percent_follows_the_enemy_random_roll(drops):
    r, rec = drops
    results = []
    for i, seed in enumerate(SEEDS):
        row = rec[r[f"d50_{i}"]]
        new_state, ok = succeeds(seed, 50)
        assert state(row) == new_state                                   # one draw, whether the Drop was made or not (R42.1)
        assert (row["item_id"][0] == HEART) == ok and (row["item_id"][1:] == [NONE] * 5)
        results.append(ok)
    assert True in results and False in results
def test_the_drop_expires_after_exactly_the_drop_lifetime(drops):
    r, rec = drops
    assert rec[r["x1"]]["timer"][0] == LIFETIME - 1
    assert all(rec[r[f"x{f}"]]["item_id"][0] == HEART for f in range(1, LIFETIME))
    assert rec[r[f"x{LIFETIME}"]]["item_id"][0] == NONE and rec[r[f"x{LIFETIME + 1}"]]["item_id"][0] == NONE
def test_requires_ability_missing_makes_no_drop_but_the_roll_is_drawn(drops):
    r, rec = drops
    row = rec[r["gate_clear"]]
    assert row["item_id"] == [NONE] * 6 and state(row) == rand_next(0x1234)[0]
def test_requires_ability_held_makes_a_protected_drop_without_a_flag(drops):
    r, rec = drops
    row = rec[r["gate_set"]]
    assert state(row) == rand_next(0x1234)[0]
    assert row["item_id"][0] == CONTAINER and row["item_fl"][0] == HEART_CONT_FL and row["item_cf"][0] == NONE and row["timer"][0] == 0
    assert row["x"][0] == 150 and row["y"][0] == 70
    assert row["collected_flags"] == [0] * 32                            # R42.10: no Collected_Flag
def test_a_protected_drop_never_expires(drops):
    r, rec = drops
    assert all(rec[r[f"g{f}"]]["item_id"][0] == CONTAINER for f in range(1, LIFETIME + 21))
def test_a_refused_drop_has_consumed_its_roll(drops):
    r, rec = drops
    row = rec[r["refused"]]
    assert row["item_id"] == [HEART] * 6 and row["item_fl"] == [IF_PROTECTED | IF_FLAGGED] * 6 and row["item_seq"] == [6]
    assert state(row) == rand_next(0x1234)[0] and row["pend_id"] == [NONE] * 4        # drawn, no entry, no re-roll, a Drop is not kept pending (R42.13)
    row = rec[r["refused_gate"]]                                            # a protected effect Drop is refused too while the pool is full of Protected_Items: kept pending (R42.15)
    assert row["item_id"] == [HEART] * 6 and state(row) == rand_next(0x4000)[0]
def test_a_room_unload_removes_the_drops_and_placed_items_and_keeps_the_flags(drops):
    r, rec = drops
    before = rec[r["reload_cset"]]
    assert before["item_id"].count(NONE) == 0 and before["pend_id"][0] != NONE and before["collected_flags"][0] == 0x80
    after = rec[r["reload"]]
    assert after["item_id"] == [NONE] * 6 and after["pend_id"] == [NONE] * 4        # the pending Protected_Item goes too (R42.18)
    assert after["collected_flags"][0] == 0x80
    assert rec[r["reload_frame"]]["item_id"] == [NONE] * 6
# ---------------------------------------------------------------------------------------------------- part F: Placed_Items and the Boss reward
# Room 1 (climb) of games/boss_probe has two Placed_Items: heart at (96, 400), Collected_Flag 1, and one_up at (144, 400), Collected_Flag 2. The Boss warden of Room 0 (start, at 400, 160,
# Defeated_Flag 0) has the reward heart, Collected_Flag 0, no Reward_Position and no Reward_Marker: the defeat position, or after a new game with the flag set the Boss position of the blob.
# Ops: 38 room_load (cp_b = 1), 41 boss_spawn, 44 flag_set, 45 boss_defeat, 53 item_frame. The Player collects an Item at (x, y) with player(x - 5, py=y) (the spark hitbox is 4 by 4 at +2, +2).
import random
OP_SPAWN, OP_DEFEAT = 41, 45
CLIMB, START, HUB = 1, 0, 2
FLAGGED = IF_PROTECTED | IF_FLAGGED
PF = [("boss_state", 1), ("defeated_flags", 1), ("item_retry", 1)]
def live(row):
    """The live pool entries as (item, x, y, Collected_Flag, flags), sorted."""
    return sorted((row["item_id"][i], row["x"][i], row["y"][i], row["item_cf"][i], row["item_fl"][i]) for i in range(6) if row["item_id"][i] != NONE)
def rewards_of(row):
    return [e for e in live(row) if e[3] == 0]
DEFEAT_X, DEFEAT_Y = 333, 99
def reward_steps():
    s = Seq()
    new = lambda key, w=(): s.add(key, OP_NEW, w=player(FAR) + [("ph_paused", 0, 0, 1), ("ph_health", 0, 20, 1)] + list(w))
    load = lambda key, room: s.add(key, OP_LOAD, room, 1)
    def defeat(key, x=DEFEAT_X, y=DEFEAT_Y):
        s.add(None, OP_SPAWN, 0, 0, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])     # boss_spawn(0, x, y, flag 0), refused when the Room's Boss is live
        s.add(key, OP_DEFEAT, w=[("boss_x", 0, x, 2), ("boss_y", 0, y, 2)])      # the Boss at the position of its defeat
    new("new")
    for n in range(3):                                                  # R43.2, R43.15
        load(f"pl{n}", CLIMB)
    s.add("pl_collect", OP_FRAME, w=player(91, py=400))                 # heart (flag 1): collected, flag and effect on the frame (R43.8)
    load("pl_reload", CLIMB)                                            # R43.16: zero instances of the collected one
    load("pl_away", HUB)                                                # R43.10: the unload keeps the flags
    load("pl_back", CLIMB)
    # the reward (R43.4, R43.5, R43.7, P29, P30)
    load("b_load", START)
    s.add("b_defeat", OP_DEFEAT, w=[("boss_x", 0, DEFEAT_X, 2), ("boss_y", 0, DEFEAT_Y, 2)])
    defeat("b_defeat2", 200, 120)                                       # a second defeat while the reward exists: still one (R43.7)
    load("b_reload", START)
    load("b_reload2", START)
    load("b_away", HUB)
    load("b_back", START)
    s.add("b_far", OP_FRAME, w=player(FAR))
    s.add("b_collect", OP_FRAME, w=player(195, py=120))
    load("b_after", START)
    defeat("b_defeat3")                                                 # the flag is set: no reward ever again (R43.6, P30)
    s.add("b_frame3", OP_FRAME, w=player(195, py=120))
    # the Boss position of the blob after a new game with the Defeated_Flag set (no defeat this session)
    new("n_blob")
    s.add(None, 44, 0)
    load("blob", START)
    # a full pool and a full pending list at the defeat: the reward is retried (item_retry), not lost (part F)
    new("n_full")
    load("f_load", START)
    for i in range(10):                                                 # six entries and four pending Protected_Items, none flagged
        s.create(f"f{i}", HEART, 16 * i, 40, IF_PROTECTED)
    s.add("f_defeat", OP_DEFEAT)
    s.add("f_frame1", OP_FRAME, w=player(0, py=40))                    # the retry finds no room, then entry 0 is collected
    s.add("f_frame2", OP_FRAME, w=player(FAR))                          # the retry creates the reward in the free entry
    # P29, P30 with a bounded random sequence: at most one reward, and collected at most once
    new("p_new")
    rng, model = random.Random(29), []
    room, defeated, collected, pos = None, False, False, None
    for k in range(30):
        act = rng.choice(["load", "load", "away", "defeat", "collect"])
        if act == "load":
            load(f"p{k}", START)
            room = START
        elif act == "away":
            load(f"p{k}", HUB)
            room = HUB
        elif act == "defeat" and room == START:
            x = rng.randrange(40, 600)
            defeat(f"p{k}", x, 120)
            if not collected:
                pos = (x, 120)
            defeated = True
        elif act == "collect" and room == START:
            s.add(f"p{k}", OP_FRAME, w=player(pos[0] - 5, py=120) if pos and defeated and not collected else player(FAR))
            if pos and defeated and not collected:
                collected = True
        else:
            continue
        model.append((f"p{k}", act, room == START and defeated and not collected, pos, collected))
    return s, model
@pytest.fixture(scope="module")
def rewards(built):
    s, model = reward_steps()
    pool_reads = POOL[:-1] + PF + POOL[-1:]
    script = lua_steps(s.steps, slot=pool_reads, entries='{"_item_frame"}')
    plain = "READS = {" + ",".join(f'{{"{n}",0,{c}}}' for n, c in pool_reads) + "}"
    script = script.replace(plain, plain[:-1] + f',{{"oam_buf",{OAM_FIRST * 4},24}}' + "}", 1)
    res = run_rom(built.rom, built.sym, script, timeout_s=300, allow_lag=True)
    assert res.ok, (res.failed, res.output[-800:])
    rec = parse_pool(res.info["records"], pool_reads)
    assert len(rec) == len(s.steps)
    return s.r, rec, model
PLACED = [(HEART, 96, 400, 1, FLAGGED), (ONE_UP, 144, 400, 2, FLAGGED)]
def test_a_placed_item_loaded_n_times_gives_one_instance(rewards):
    r, rec, _ = rewards
    for n in range(3):
        assert live(rec[r[f"pl{n}"]]) == PLACED and rec[r[f"pl{n}"]]["pend_id"] == [NONE] * 4
def test_a_collected_placed_item_sets_its_flag_and_applies_its_effect_on_the_same_frame(rewards):
    r, rec, _ = rewards
    row = rec[r["pl_collect"]]
    assert live(row) == PLACED[1:] and row["collected_flags"][0] == 0x02 and row["ph_health"] == [30]
def test_a_collected_placed_item_gives_zero_instances_after_a_reload_and_the_unload_keeps_the_flags(rewards):
    r, rec, _ = rewards
    assert live(rec[r["pl_reload"]]) == PLACED[1:]
    assert live(rec[r["pl_away"]]) == [] and rec[r["pl_away"]]["collected_flags"][0] == 0x02
    assert live(rec[r["pl_back"]]) == PLACED[1:] and rec[r["pl_back"]]["collected_flags"][0] == 0x02
def test_the_reward_is_created_once_at_the_defeat_position(rewards):
    r, rec, _ = rewards
    assert rewards_of(rec[r["b_load"]]) == [] and rec[r["b_load"]]["boss_state"] != [0]
    row = rec[r["b_defeat"]]
    assert row["defeated_flags"] == [1] and row["boss_state"] == [0]
    assert rewards_of(row) == [(HEART, DEFEAT_X, DEFEAT_Y, 0, FLAGGED)] and row["collected_flags"][0] & 1 == 0
    assert len(rewards_of(rec[r["b_defeat2"]])) == 1                    # R43.7: no second instance
def test_the_reward_appears_again_on_reload_until_collected(rewards):
    r, rec, _ = rewards
    pos = rewards_of(rec[r["b_defeat2"]])
    for k in ("b_reload", "b_reload2", "b_back", "b_far"):
        assert rewards_of(rec[r[k]]) == pos and rec[r[k]]["boss_state"] == [0], k
    assert rewards_of(rec[r["b_away"]]) == []
def test_the_reward_collect_sets_the_flag_on_the_frame_and_it_never_comes_back(rewards):
    r, rec, _ = rewards
    row = rec[r["b_collect"]]
    assert rewards_of(row) == [] and row["collected_flags"][0] & 1 and row["ph_health"] == [40]
    for k in ("b_after", "b_defeat3", "b_frame3"):
        assert rewards_of(rec[r[k]]) == [] and rec[r[k]]["ph_health"] == [40], k
def test_the_reward_falls_back_to_the_boss_position_of_the_blob(rewards):
    r, rec, _ = rewards
    row = rec[r["blob"]]
    assert row["boss_state"] == [0] and live(row) == [(HEART, 400, 160, 0, FLAGGED)]
def test_a_reward_refused_by_a_full_pool_and_pending_list_is_retried_not_lost(rewards):
    r, rec, _ = rewards
    row = rec[r["f_defeat"]]
    assert row["item_id"] == [HEART] * 6 and row["pend_id"] == [HEART] * 4 and rewards_of(row) == [] and row["item_retry"] == [1]
    row = rec[r["f_frame1"]]
    assert row["item_id"][0] == NONE and row["item_retry"] == [1]
    row = rec[r["f_frame2"]]
    assert rewards_of(row) == [(HEART, 400, 160, 0, FLAGGED)] and row["item_retry"] == [0] and row["pend_id"] == [HEART] * 4      # the Boss of the load, defeated where it spawned
def test_p29_p30_at_most_one_reward_and_collected_at_most_once(rewards):
    r, rec, model = rewards
    acts = {a for _, a, *_ in model}
    assert {"defeat", "collect", "load"} <= acts
    assert any(m[2] for m in model) and model[-1][4] and not all(m[2] for m in model)     # the sequence has a live reward, a collection and frames without one
    for key, act, exists, pos, collected in model:
        row = rec[r[key]]
        got = rewards_of(row)
        assert len(got) <= 1, key
        assert (len(got) == 1) == exists, (key, act, got)
        if exists:
            assert got[0][1:3] == pos
        assert bool(row["collected_flags"][0] & 1) == collected, key

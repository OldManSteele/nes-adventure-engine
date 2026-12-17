"""Task 10.3 part E: the Enemy projectiles (engine/src/eproj.s, eproj_spawn and eproj_hit in engine/src/enemy.c, proj_draw_enemy in proj.s; R23.24, R23.25, R27.1, R19.1, R19.2, R24.13).
The ROM is the combat test ROM of games/combat_probe. The probe's ops: 26 enemy_pool_init, 27 enemy_spawn, 28 enemy_frame (which updates the Enemy projectiles once, after the Enemy loop),
16 proj_update (the Player projectiles only), 33 eproj_spawn(Enemy cp_a, Aim_Direction cp_b), 34 proj_draw_enemy. The Room is the probe's 16 x 6 map (256 x 96 pixels). Expected values
come from the requirements, the configuration of games/combat_probe and the arithmetic of rectangles; the Player stands where the script puts it (no Physics_Step runs in the probe).
Long tests: none (every script is a few hundred probe steps)."""
from __future__ import annotations
import math
import pytest
import yaml
from harness import run_rom
import test_combat as tc
from test_combat import Step, emulator, KIND, SPARK, HERO, PX, PY, SOLID_MT, ROOM_W, ROOM_H, ROOM_ROWS
from test_enemy import DEF, ENEMIES, row as enemy_row
OP_ROOM, OP_POOL_INIT, OP_ESPAWN, OP_EFRAME, OP_PUPDATE, OP_ESHOT, OP_EDRAW = 18, 26, 27, 28, 16, 33, 34
FIRST, SLOTS = 4, 8
GUN = DEF["gunner"]                                              # a Shooter with the Enemy_Weapon bullet, damage 2
WALKER = DEF["walker"]                                           # no Enemy_Weapon
GUN_DAMAGE = ENEMIES["gunner"]["weapon"]["damage"]
BULLET = KIND["bullet"]
GRENADE = KIND["grenade"]
BULLET_SPEED = tc.BULLET_SPEED                                   # 48 sixteenths a frame
BULLET_LIFE = tc.BULLET_LIFE
PHYS = yaml.safe_load((tc.PROJECT / "config" / "physics.yaml").read_text())
HEALTH0 = 20
W, H = SPARK["width"], SPARK["height"]
BEFORE_X, AFTER_X = W >> 1, W - 1 - (W >> 1)                      # the hitbox in pixels before and after the center (R23.25)
BEFORE_Y, AFTER_Y = H >> 1, H - 1 - (H >> 1)
ARRAYS = ["proj_kind", "proj_age", "proj_xlo", "proj_xhi", "proj_ylo", "proj_yhi", "proj_vx", "proj_vy"]
READS = [(a, 0, SLOTS) for a in ARRAYS] + [("cp_r", 0, 1), ("ph_health", 0, 1), ("ph_inv", 0, 1), ("ph_vx", 0, 2), ("ph_kb", 0, 1), ("enemy_state", 0, 5), ("enemy_flags", 0, 5), ("enemy_atimer", 0, 5), ("oam_buf", 0, 256)]
def lua_steps(steps, table_prg):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",{o},{c}}}' for n, o, c in READS) + "}"
    ents = "{" + ",".join(f'"{e}"' for e in tc.ENTRIES) + "}"
    return f"ENEMY_TABLE_PRG = {table_prg}\nSTEPS = {{\n" + ",\n".join(items) + "\n}\nREADS = " + reads + "\nENTRIES = " + ents + "\n" + tc.LUA
def parse(text):
    size = sum(c for _, _, c in READS)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row, at = {}, 0
        for name, _o, count in READS:
            row[name] = list(data[at:at + count])
            at += count
        row["cycles"] = int(rec[2 * size:], 16)
        row["cp_r"] = row["cp_r"][0]
        row["ph_health"] = row["ph_health"][0]
        row["ph_inv"] = row["ph_inv"][0]
        row["ph_kb"] = row["ph_kb"][0]
        row["ph_vx"] = row["ph_vx"][0] | row["ph_vx"][1] << 8
        row["slots"] = [{"kind": row["proj_kind"][i], "age": row["proj_age"][i], "x": row["proj_xlo"][i] | row["proj_xhi"][i] << 8, "y": row["proj_ylo"][i] | row["proj_yhi"][i] << 8,
                         "vx": row["proj_vx"][i] - 256 * (row["proj_vx"][i] >> 7), "vy": row["proj_vy"][i] - 256 * (row["proj_vy"][i] >> 7)} for i in range(SLOTS)]
        out.append(row)
    return out
def play(b, steps, timeout_s=200):
    result = run_rom(b.rom, b.sym, lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])
class S(tc.DScript):
    """Probe script with the Enemy projectile operations."""
    def pool_init(self):
        return self.add(OP_POOL_INIT)
    def enemy(self, d, x, y, left=False):
        """Enemy definition d at the origin (x, y) in entry 0 (the pool is empty before)."""
        k = self.add(OP_ESPAWN, d, 0, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])
        self.add(0, w=[("enemy_flags", 0, 1 if left else 0, 1)])         # a patrolling Shooter spawns facing left (R25.2, R25.7): the test says which way
        return k
    def shot(self, i, aim=0):
        return self.add(OP_ESHOT, i, aim)
    def eframe(self, n=1):
        return [self.add(OP_EFRAME) for _ in range(n)]
    def eslot(self, i, kind, cx, cy, vx=0, vy=0, age=0, fx=0, fy=0):
        """Enemy projectile slot i (4 to 7) live with its center at the pixel (cx, cy) plus fx, fy sixteenths."""
        x16, y16 = cx * 16 + fx, cy * 16 + fy
        return self.add(0, w=[("proj_kind", i, kind, 1), ("proj_age", i, age, 1), ("proj_xlo", i, x16 & 255, 1), ("proj_xhi", i, x16 >> 8, 1), ("proj_ylo", i, y16 & 255, 1),
                              ("proj_yhi", i, y16 >> 8, 1), ("proj_vx", i, vx & 255, 1), ("proj_vy", i, vy & 255, 1)])
    def start(self, built, cells=None, px=200, py=16, health=HEALTH0):
        """A new game with the Player at (px, py), the Room `cells`, an empty pool and no projectile; the Player has `health` and no invincibility."""
        self.room(built, cells)
        tc.new_game(self, px=px, py=py)
        self.proj_init()
        self.pool_init()
        return self.add(0, w=[("ph_health", 0, health, 1), ("ph_inv", 0, 0, 1)])
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    b = tc.built_with_pool(tmp_path_factory.mktemp("eproj"), 5)      # Max_Active_Enemies 5 explicitly (the default is 4 since decision 40): the Shooter tests use 5 Enemies
    tc.Script.sym = b.sym
    return b
def slot_gone(sl):
    return sl["kind"] == 0
# ------------------------------------------------------------------------------------------------ spawn (R27.1, R24.13, R23.24)
def gunner_center(x, y, left):
    r = enemy_row("gunner")
    x0 = x - r["ox"] - r["w"] if left else x + r["ox"]
    return x0 + (r["w"] >> 1), y + r["oy"] + (r["h"] >> 1)
@emulator
@pytest.mark.parametrize("left", [False, True])
def test_a_shot_starts_at_the_center_of_the_enemy_hitbox_with_the_velocity_of_the_projectile_table_facing_either_way(built, left):
    """R27.1: the projectile is created at the Enemy's position (the center of its hitbox, mirrored when it faces left) with the motion of the projectile: the speed 48 along the Aim_Direction
    (within 1/16 px/frame, R23.24); the first free slot of 4 to 7 is used and the Player slots stay free."""
    s = S()
    s.start(built)
    s.enemy(GUN, 100, 60, left=left)
    shots = [(aim, s.shot(0, aim)) for aim in (tc.FORWARD, tc.UP_FORWARD, tc.UP_AIM, tc.DOWN_FORWARD)]
    r = play(built, s.steps)
    cx, cy = gunner_center(100, 60, left)
    for n, (aim, k) in enumerate(shots):
        rec = r[k]
        assert rec["cp_r"] == 1
        sl = rec["slots"][FIRST + n]
        assert (sl["kind"], sl["age"], sl["x"], sl["y"]) == (BULLET, 0, cx * 16, cy * 16), aim
        want_x, want_y = tc.ideal(BULLET_SPEED, tc.AIM_DEGREES[aim])
        want_x = -want_x if left else want_x
        assert abs(sl["vx"] - want_x) <= 1 and abs(sl["vy"] - want_y) <= 1, (aim, sl["vx"], sl["vy"], want_x, want_y)
        assert all(slot_gone(rec["slots"][i]) for i in range(FIRST)), aim
def prg_offset(b, name):
    """The PRG offset of a table of the fixed bank ($C000 to $DFFF is the second last 8 KB bank): the same arithmetic as Built.table_prg."""
    return b.table_prg - (b.sym["enemy_table"] - 0xC000) + (b.sym[name] - 0xC000)
def lua_patched(b, steps):
    """lua_steps with the writes to ("projectile_table", offset, ...) and ("enemy_param_table", offset, ...) going to the ROM image, as the writes to enemy_table do (test_combat.py)."""
    lua = lua_steps(steps, b.table_prg)
    patch = "".join('  if s[1] == "%s" then\n    for i = 0, n - 1 do emu.write(%d + s[2] + i, v %% 256, emu.memType.nesPrgRom); v = v // 256 end\n    return\n  end\n' % (n, prg_offset(b, n))
                    for n in ("projectile_table", "enemy_param_table"))
    out = lua.replace('  if s[1] == "enemy_table" then', patch + '  if s[1] == "enemy_table" then', 1)
    assert out != lua
    return out
def s8(v):
    return ((v + 128) & 255) - 128
def model_shot(x, y, left, box, motion, lift, vels, aim):
    """The result of eproj_spawn (task 10.8 part 3b, enemy_a.s; the C function it replaced had the same steps): the center of the Enemy hitbox (x origin, mirrored when facing left), negative values 0, in 1/16 pixel
    (the low 16 bits), vx negated when facing left, an arc entry (motion 1) subtracts the lift from vy, at least -128."""
    ox, oy, w, h = box
    cx = (x - ox - w if left else x + ox) + (w >> 1)
    cy = y + oy + (h >> 1)
    cx, cy = max(cx, 0), max(cy, 0)
    vx, vy = vels[2 * aim], vels[2 * aim + 1]
    if left:
        vx = s8(-vx)
    if motion == 1:
        v = vy - lift
        vy = -128 if v < -128 else s8(v)
    return (cx * 16) & 0xFFFF, (cy * 16) & 0xFFFF, vx, vy
@emulator
def test_a_shot_matches_the_model_for_patched_hitboxes_lifts_and_velocities_facing_either_way(built):
    """The arc branch (the lift), the clamp of a negative center to 0, the 16 bit shift of a large center, vx = -128 mirrored and every aim, with the Enemy row and the bullet's projectile_table entry
    patched in the ROM image by the script (the probe's Enemies fire only the bullet, a straight projectile, so these branches have no other test)."""
    import random
    rng = random.Random(1083)
    rom = built.rom.read_bytes()
    ptab = prg_offset(built, "projectile_table")
    off = rom[16 + ptab + 1 + 2 * (BULLET - 1)] | rom[16 + ptab + 2 + 2 * (BULLET - 1)] << 8
    s = S()
    s.start(built)
    cases = []
    for n in range(48):
        box = (rng.choice([-120, -30, -1, 0, 3, 9, 100, 127]), rng.choice([-128, -40, -3, 0, 5, 33, 127]), rng.choice([0, 1, 2, 15, 16, 33, 255]), rng.choice([0, 1, 7, 16, 41, 255]))
        x, y = rng.choice([0, 1, 5, 100, 255, 700, 4095]), rng.choice([0, 2, 60, 200, 1000, 4000])
        left = bool(n & 1)
        motion = rng.choice([0, 1, 1])
        lift = rng.choice([0, 1, 20, 100, 128, 200, 255])
        vels = [rng.choice([-128, -127, -48, -1, 0, 1, 48, 126, 127]) for _ in range(8)]
        aim = rng.randrange(4)
        w = [("projectile_table", off + 0, motion, 1), ("projectile_table", off + 5, lift, 1)]
        w += [("projectile_table", off + 11 + k, vels[k], 1) for k in range(8)]
        w += [("enemy_table", 1 + 24 * GUN + 4, box[2], 1), ("enemy_table", 1 + 24 * GUN + 5, box[3], 1), ("enemy_table", 1 + 24 * GUN + 6, box[0], 1), ("enemy_table", 1 + 24 * GUN + 7, box[1], 1)]
        s.proj_init()
        s.pool_init()
        s.add(0, w=w)
        s.enemy(GUN, x, y, left=left)
        cases.append((s.add(OP_ESHOT, 0, aim), x, y, left, box, motion, lift, vels, aim))
    lua = lua_patched(built, s.steps)
    result = run_rom(built.rom, built.sym, lua, timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    r = parse(result.info["records"])
    for k, x, y, left, box, motion, lift, vels, aim in cases:
        want = model_shot(x, y, left, box, motion, lift, vels, aim)
        sl = r[k]["slots"][FIRST]
        assert r[k]["cp_r"] == 1
        assert (sl["kind"], sl["age"], sl["x"], sl["y"], sl["vx"], sl["vy"]) == (BULLET, 0, *want), (x, y, left, box, motion, lift, vels, aim)
@emulator
def test_a_standing_shooters_decision_matches_the_model_for_patched_hitboxes_ranges_and_players(built):
    """enemy_arch_update and shooter_update in assembler (task 10.8 part 3b; they were C functions with the same steps): the standing Shooter (zapper) faces the Player (the center x of the
    Player_Hitbox against the center x of the Enemy hitbox, mirrored when it faces left), the timer counts down, and the shot is made when the timer is 0, the distance is at most range * 16 and the
    Player_Hitbox overlaps the Enemy hitbox's rows. The Enemy row (box), the range (enemy_param_table) and the Player (position, hitbox) are random; the model is the text of the C function."""
    import random
    rng = random.Random(2077)
    Z = DEF["zapper"]
    s = S()
    s.start(built)
    cases = []
    for n in range(60):
        box = (rng.choice([-20, -8, -1, 0, 2, 6, 15]), rng.choice([-16, -8, -2, 0, 3, 10]), rng.choice([0, 1, 7, 8, 16, 21]), rng.choice([0, 1, 8, 16, 24, 33]))
        ex, ey = rng.randrange(20, 200), rng.randrange(20, 70)
        left0 = rng.random() < 0.5
        tiles = rng.choice([0, 1, 3, 6, 10, 15, 16, 17, 30])
        a0 = rng.choice([0, 0, 0, 1, 2])
        pbox = (rng.randrange(0, 9), rng.randrange(0, 9), rng.randrange(1, 25), rng.randrange(1, 33))
        px, py = ex + rng.randrange(-60, 61) + rng.choice([0, 0, 100, -100]), ey + rng.randrange(-45, 46)
        px, py = max(px, 0), max(py, 0)
        g0 = rng.choice([0, 0, 1, 2, 5])                                  # the Spawn_Grace counter left after the spawn (task 10.8a item 15, R29.32): the spawning frame counts 1 (the Enemy is on screen), so the shot needs g0 <= 1
        w = [("enemy_table", 1 + 24 * Z + 4, box[2], 1), ("enemy_table", 1 + 24 * Z + 5, box[3], 1), ("enemy_table", 1 + 24 * Z + 6, box[0], 1), ("enemy_table", 1 + 24 * Z + 7, box[1], 1),
             ("enemy_param_table", 1 + 8 * Z, tiles, 1)]
        s.proj_init()
        s.pool_init()
        s.add(0, w=w)
        s.enemy(Z, ex, ey, left=left0)
        s.add(0, w=[("enemy_atimer", 0, a0, 1), ("enemy_grace", 0, g0, 1), ("ph_x", 1, px, 2), ("ph_y", 1, py, 2), ("ph_hbx", 0, pbox[0], 1), ("ph_hby", 0, pbox[1], 1), ("ph_hbw", 0, pbox[2], 1), ("ph_hbh", 0, pbox[3], 1)])
        k = s.eframe(2)[-1]
        cases.append((k, box, ex, ey, left0, tiles, a0, pbox, px, py, g0))
    result = run_rom(built.rom, built.sym, lua_patched(built, s.steps), timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    r = parse(result.info["records"])
    fired = 0
    for k, box, ex, ey, left0, tiles, a0, pbox, px, py, g0 in cases:
        ox, oy, w, h = box
        x0 = ex - ox - w if left0 else ex + ox
        d = px + pbox[0] + (pbox[2] >> 1) - (x0 + (w >> 1))
        left = d < 0
        a = max(a0 - 1, 0)
        y0, pt = ey + oy, py + pbox[1]
        fire = a == 0 and max(g0 - 1, 0) == 0 and abs(d) <= tiles * 16 and y0 < pt + pbox[3] and pt < y0 + h
        fired += fire
        assert (r[k]["slots"][FIRST]["kind"] != 0) == fire, (box, ex, ey, left0, tiles, a0, pbox, px, py, d, g0)
        assert r[k]["enemy_flags"][0] & 1 == left, (box, ex, ey, left0, pbox, px, d)
        assert r[k]["enemy_atimer"][0] == (30 if fire else a), (box, ex, ey, left0, tiles, a0, pbox, px, py)
    assert 5 <= fired <= 55                                       # the random cases exercise both outcomes
@emulator
def test_an_enemy_without_a_ranged_weapon_makes_no_projectile_and_a_bad_aim_makes_none(built):
    s = S()
    s.start(built)
    s.enemy(WALKER, 100, 60)
    a = s.shot(0, 0)
    s.pool_init()
    s.enemy(GUN, 100, 60)
    b = s.shot(0, 4)
    r = play(built, s.steps)
    assert r[a]["cp_r"] == 0 and r[b]["cp_r"] == 0
    assert all(slot_gone(sl) for sl in r[b]["slots"])
@emulator
def test_free_slots_are_reused_in_order_and_4_live_projectiles_refuse_a_fifth(built):
    """The 4 slots 4 to 7 (task 10.8 decision 37; 8 before) are the whole Enemy share (R27.2: a full share skips the shot, no queue)."""
    s = S()
    s.start(built)
    s.enemy(GUN, 100, 60)
    ks = [s.shot(0) for _ in range(3)]
    s.eslot(5, 0, 0, 0)                                          # slot 5 becomes free
    again = s.shot(0)
    fill = [s.shot(0)]                                            # slot 5 (taken just now) is live again: 4, 5, 6 live, then 7 is made
    full = s.shot(0)
    s.eslot(6, 0, 0, 0)
    last = s.shot(0)
    r = play(built, s.steps)
    assert [r[k]["cp_r"] for k in ks] == [1, 1, 1]
    assert [slot_gone(sl) for sl in r[ks[-1]]["slots"][FIRST:FIRST + 4]] == [False, False, False, True]
    assert r[again]["cp_r"] == 1 and r[again]["slots"][5]["kind"] == BULLET and r[again]["slots"][5]["age"] == 0
    assert [r[k]["cp_r"] for k in fill] == [1]
    assert all(r[fill[-1]]["slots"][i]["kind"] == BULLET for i in range(FIRST, SLOTS))
    assert r[full]["cp_r"] == 0 and r[full]["slots"] == r[fill[-1]]["slots"]            # nothing changes
    assert r[last]["cp_r"] == 1 and r[last]["slots"][6]["age"] == 0 and r[last]["slots"][6]["kind"] == BULLET
def budget_lua(b, steps, budget):
    """lua_steps with the operand of `cmp #SPRITE_BUDGET_ENEMY_PROJECTILES+1` in eproj_budget_ok (proj.s, label ep_budget) set to budget + 1 in the ROM image (R27.2: a valid configuration has Sprite count x 4 slots at most
    the budget, so the skip is out of reach of the generated constant, 8 here)."""
    rom = b.rom.read_bytes()
    at = (rom[4] * 2 - 1) * 8192 + (b.sym["ep_budget"] - 0xE000) + 1        # proj.s puts eproj_budget_ok and ep_budget in the $E000 bank, the last 8 KB of PRG
    assert rom[16 + at] == 8 + 1
    return lua_steps(steps, b.table_prg) + f"\nemu.write({at}, {budget + 1}, emu.memType.nesPrgRom)\n"
@emulator
def test_a_shot_is_skipped_when_the_live_enemy_projectile_sprites_plus_the_new_one_exceed_the_budget_and_fires_below_it(built):
    """R27.2 (task 13.3 part E1): the bullet has 1 Sprite and the operand of the budget compare is patched to 2 (the generated constant is 8). Two shots fire (1, then 2 Sprites); the third would make 3, so it returns 0 and changes no slot although slots 6 and 7
    are free; a slot that frees lets the next shot fire (the sum is 1 again), and the next after it is skipped again."""
    s = S()
    s.start(built)
    s.enemy(GUN, 100, 60)
    one, two, three, four = (s.shot(0) for _ in range(4))
    s.eslot(4, 0, 0, 0)                                          # slot 4 frees: 1 Sprite live
    again = s.shot(0)
    over = s.shot(0)
    result = run_rom(built.rom, built.sym, budget_lua(built, s.steps, 2), timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    r = parse(result.info["records"])
    live = lambda k: [sl["kind"] != 0 for sl in r[k]["slots"][FIRST:]]
    assert [r[k]["cp_r"] for k in (one, two, three, four)] == [1, 1, 0, 0]
    assert live(one) == [True, False, False, False] and live(two) == [True, True, False, False]
    assert r[three]["slots"] == r[two]["slots"] and r[four]["slots"] == r[two]["slots"]
    assert r[again]["cp_r"] == 1 and live(again) == [True, True, False, False] and r[again]["slots"][0]["age"] == 0
    assert r[over]["cp_r"] == 0 and r[over]["slots"] == r[again]["slots"]
# ------------------------------------------------------------------------------------------------ motion, lifetime, Room edge
@emulator
def test_a_straight_projectile_moves_by_its_velocity_each_frame_and_ages(built):
    s = S()
    s.start(built)
    s.eslot(4, BULLET, 20, 80, vx=BULLET_SPEED, vy=0)
    s.eslot(5, BULLET, 200, 80, vx=-24, vy=8)
    ks = s.eframe(20)
    r = play(built, s.steps)
    for n, k in enumerate(ks, 1):
        a, b = r[k]["slots"][4], r[k]["slots"][5]
        assert (a["x"], a["y"], a["age"]) == (20 * 16 + BULLET_SPEED * n, 80 * 16, n)
        assert (b["x"], b["y"], b["age"], b["vx"], b["vy"]) == (200 * 16 - 24 * n, 80 * 16 + 8 * n, n, -24, 8)
@emulator
def test_an_arc_projectile_adds_its_gravity_to_vy_each_frame_with_the_limit_of_127(built):
    g = tc.GRENADE["gravity"]
    s = S()
    s.start(built)
    s.eslot(4, GRENADE, 20, 60, vx=24, vy=-20)
    s.eslot(5, GRENADE, 100, 10, vx=0, vy=120)
    ks = s.eframe(12)
    r = play(built, s.steps)
    x, y, vy = 20 * 16, 60 * 16, -20
    y2, vy2 = 10 * 16, 120
    for n, k in enumerate(ks, 1):
        x, y, vy = x + 24, y + vy, min(vy + g, 127)
        a = r[k]["slots"][4]
        assert (a["x"], a["y"], a["vy"]) == (x, y, vy), n
        if r[k]["slots"][5]["kind"]:
            y2, vy2 = y2 + vy2, min(vy2 + g, 127)
            assert (r[k]["slots"][5]["y"], r[k]["slots"][5]["vy"]) == (y2, vy2), n
    assert r[ks[0]]["slots"][5]["vy"] == 124 and r[ks[2]]["slots"][5]["vy"] == 127 and r[ks[-1]]["slots"][5]["kind"] == 0      # past the Room's bottom edge by then
@emulator
def test_a_projectile_is_gone_in_the_update_in_which_its_age_reaches_the_lifetime(built):
    """R23.25: lifetime 120 frames. Velocity 1/16 px/frame keeps it inside the Room."""
    s = S()
    s.start(built)
    s.eslot(4, BULLET, 100, 80, vx=1, vy=0)
    ks = s.eframe(BULLET_LIFE + 2)
    r = play(built, s.steps)
    assert r[ks[BULLET_LIFE - 2]]["slots"][4]["age"] == BULLET_LIFE - 1 and r[ks[BULLET_LIFE - 2]]["slots"][4]["kind"] == BULLET
    assert slot_gone(r[ks[BULLET_LIFE - 1]]["slots"][4]) and slot_gone(r[ks[BULLET_LIFE]]["slots"][4])
@emulator
def test_a_projectile_whose_center_leaves_the_room_is_freed_on_every_side(built):
    s = S()
    s.start(built)
    cases = {"right": (250, 40, BULLET_SPEED, 0), "left": (6, 40, -BULLET_SPEED, 0), "down": (150, 90, 0, BULLET_SPEED), "up": (150, 6, 0, -BULLET_SPEED)}
    idx = {}
    for name, (cx, cy, vx, vy) in cases.items():
        s.eslot(4, BULLET, cx, cy, vx=vx, vy=vy)
        idx[name] = s.eframe(4)
    r = play(built, s.steps)
    for name, (cx, cy, vx, vy) in cases.items():
        live = [not slot_gone(r[k]["slots"][4]) for k in idx[name]]
        pos = lambda n: ((cx * 16 + vx * n) >> 4, (cy * 16 + vy * n) >> 4)     # noqa: E731
        inside = [0 <= pos(n)[0] < ROOM_W and 0 <= pos(n)[1] < ROOM_H for n in range(1, 5)]
        assert live == inside, (name, live, inside)
        assert not live[-1], name
# ------------------------------------------------------------------------------------------------ the solid Metatile (R23.25)
WALL_COL, FLOOR_ROW = 8, 4
def solid_wall():
    return {(WALL_COL, r): SOLID_MT[0] for r in range(ROOM_ROWS)}
def solid_floor(row=FLOOR_ROW):
    return {(c, row): SOLID_MT[0] for c in range(16)}
@emulator
@pytest.mark.parametrize("direction", ["right", "left", "down", "up"])
def test_a_solid_metatile_destroys_the_projectile_at_one_pixel_of_overlap_and_not_at_zero(built, direction):
    """The hitbox (W x H pixels around the center, R23.25) overlaps the wall by exactly 1 pixel at the end of the first update (age 1 tests every cell): destroyed; by 0 pixels: alive.
    The same flight started further away is destroyed in the first frame in which the box shares a pixel with the wall."""
    v = BULLET_SPEED
    wall_x0, wall_x1 = WALL_COL * 16, WALL_COL * 16 + 15
    frow = FLOOR_ROW if direction == "down" else 1                  # a ceiling at row 1 for the upward flight: the flight starts inside the Room
    floor_y0, floor_y1 = frow * 16, frow * 16 + 15
    s = S()
    marks = []
    for overlap in (1, 0):
        for far in (False, True):
            if direction in ("right", "left"):
                s.start(built, solid_wall())
                cy = 40
                if direction == "right":
                    last_end = wall_x0 - 1 + overlap                         # the box's last pixel after the first update
                    cx_end = last_end - AFTER_X
                    cx0 = cx_end - v // 16 * (6 if far else 1)
                    s.eslot(4, BULLET, cx0, cy, vx=v)
                else:
                    first_end = wall_x1 + 1 - overlap
                    cx_end = first_end + BEFORE_X
                    cx0 = cx_end + v // 16 * (6 if far else 1)
                    s.eslot(4, BULLET, cx0, cy, vx=-v)
            else:
                s.start(built, solid_floor(frow))
                cx = 60
                if direction == "down":
                    last_end = floor_y0 - 1 + overlap
                    cy_end = last_end - AFTER_Y
                    cy0 = cy_end - v // 16 * (6 if far else 1)
                    s.eslot(4, BULLET, cx, cy0, vy=v)
                else:
                    first_end = floor_y1 + 1 - overlap
                    cy_end = first_end + BEFORE_Y
                    cy0 = cy_end + v // 16 * (6 if far else 1)
                    s.eslot(4, BULLET, cx, cy0, vy=-v)
            frames = s.eframe(6 if far else 1)
            marks.append((overlap, far, frames))
    r = play(built, s.steps)
    for overlap, far, frames in marks:
        alive = [not slot_gone(r[k]["slots"][4]) for k in frames]
        if overlap and far:
            assert alive == [True] * (len(frames) - 1) + [False], (direction, alive)            # destroyed in the frame in which the box reaches the wall
        elif overlap:
            assert alive == [False], (direction, alive)
        else:                                                                                  # 0 pixels: the box ends next to the wall; the far flight ends the same way
            assert alive == [True] * len(frames), (direction, overlap, far, alive)
@emulator
def test_a_projectile_passes_a_non_solid_metatile_and_a_player_slot_is_not_touched_by_the_enemy_update(built):
    s = S()
    s.start(built, {(8, r): tc.NOT_SOLID_MT[0] for r in range(ROOM_ROWS)})
    s.eslot(4, BULLET, 100, 40, vx=BULLET_SPEED)
    s.slot(0, BULLET, 150 * 16, 80 * 16, vx=0, vy=0, owner=tc.PISTOL, age=7)
    s.slot(3, tc.KIND["grenade"], 30 * 16 + 5, 70 * 16 + 9, vx=-3, vy=4, owner=tc.PISTOL, age=2)
    before = s.add(0)
    ks = s.eframe(10)
    r = play(built, s.steps)
    assert r[ks[-1]]["slots"][4]["kind"] == BULLET and r[ks[-1]]["slots"][4]["x"] == 100 * 16 + 10 * BULLET_SPEED        # through the Metatile at x 128 to 143, no effect
    for k in ks:
        assert r[k]["slots"][0] == r[before]["slots"][0] and r[k]["slots"][3] == r[before]["slots"][3] and r[k]["slots"][0]["age"] == 7
@emulator
def test_a_fifth_shot_with_4_live_enemy_projectiles_is_skipped_creates_none_and_succeeds_the_frame_after_a_slot_frees(built):
    """R27.2, task 10.8 decision 37: at most 4 Enemy projectiles are live. The fifth shot returns 0 and changes no slot, and nothing is queued (the shot after the skipped one makes
    exactly one projectile, in the freed slot, not two)."""
    s = S()
    s.start(built)
    s.enemy(GUN, 100, 60)
    fill = [s.shot(0) for _ in range(4)]
    fifth = s.shot(0)
    sixth = s.shot(0)                                             # still full, still skipped
    s.eslot(6, 0, 0, 0)                                           # one slot frees
    next_frame = s.shot(0)
    after = s.shot(0)                                             # full again: skipped, so no queued shot appeared
    r = play(built, s.steps)
    assert [r[k]["cp_r"] for k in fill] == [1, 1, 1, 1]
    assert all(r[fill[-1]]["slots"][i]["kind"] == BULLET for i in range(FIRST, SLOTS))
    assert r[fifth]["cp_r"] == 0 and r[fifth]["slots"] == r[fill[-1]]["slots"]
    assert r[sixth]["cp_r"] == 0 and r[sixth]["slots"] == r[fill[-1]]["slots"]
    assert r[next_frame]["cp_r"] == 1 and r[next_frame]["slots"][6]["kind"] == BULLET and r[next_frame]["slots"][6]["age"] == 0
    assert sum(sl["kind"] != 0 for sl in r[next_frame]["slots"][FIRST:]) == 4
    assert r[after]["cp_r"] == 0 and sum(sl["kind"] != 0 for sl in r[after]["slots"][FIRST:]) == 4
@emulator
def test_the_player_projectile_update_does_not_touch_the_enemy_slots(built):
    s = S()
    s.start(built)
    s.eslot(4, BULLET, 100, 40, vx=BULLET_SPEED, age=3)
    s.eslot(7, GRENADE, 100, 40, vx=2, vy=-5, age=9)
    before = s.add(0)
    after = [s.add(OP_PUPDATE) for _ in range(5)]
    r = play(built, s.steps)
    for k in after:
        assert r[k]["slots"][FIRST:] == r[before]["slots"][FIRST:]
# ------------------------------------------------------------------------------------------------ the hit on the Player (R19.1, R19.2, R25.7)
def pbox(px=PX, py=PY):
    return px + HERO["offset_x"], py + HERO["offset_y"], px + HERO["offset_x"] + HERO["width"] - 1, py + HERO["offset_y"] + HERO["height"] - 1
INV = PHYS.get("invincibility_frames", 60)
def hit_case(s, built, side, overlap, vx_extra=0):
    """One projectile (speed 48) that ends its first update `overlap` pixels (1: shares one pixel, 0: the next pixel) inside the Player_Hitbox side; returns the frame step."""
    x0, y0, x1, y1 = pbox()
    v = BULLET_SPEED
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    s.start(built, px=PX, py=PY)
    if side == "left":                                   # coming from the left: its last pixel ends on x0 (hit) or x0 - 1
        e = x0 - 1 + overlap - AFTER_X
        s.eslot(4, BULLET, e - 3, cy, vx=v)
    elif side == "right":
        e = x1 + 1 - overlap + BEFORE_X
        s.eslot(4, BULLET, e + 3, cy, vx=-v)
    elif side == "above":
        e = y0 - 1 + overlap - AFTER_Y
        s.eslot(4, BULLET, cx, e - 3, vy=v)
    else:
        e = y1 + 1 - overlap + BEFORE_Y
        s.eslot(4, BULLET, cx, e + 3, vy=-v)
    return s.eframe()[0]
@emulator
def test_one_pixel_of_overlap_with_the_player_hitbox_hurts_and_zero_pixels_does_not_on_all_four_sides(built):
    s = S()
    cases = []
    for side in ("left", "right", "above", "below"):
        for overlap in (1, 0):
            cases.append((side, overlap, hit_case(s, built, side, overlap)))
    r = play(built, s.steps)
    for side, overlap, k in cases:
        rec = r[k]
        if overlap:
            assert rec["ph_health"] == HEALTH0 - GUN_DAMAGE and slot_gone(rec["slots"][4]), side
            assert rec["ph_inv"] == INV and rec["ph_kb"] > 0, side
            if side in ("left", "right"):
                assert (0 < rec["ph_vx"] < 0x8000) == (side == "left"), side           # away from the projectile (R19.1)
        else:
            assert rec["ph_health"] == HEALTH0 and rec["slots"][4]["kind"] == BULLET and rec["ph_inv"] == 0, side
@emulator
def test_the_player_is_hurt_once_with_the_weapons_damage_and_the_projectile_is_destroyed(built):
    s = S()
    k = hit_case(s, built, "left", 1)
    more = s.eframe(5)
    r = play(built, s.steps)
    assert r[k]["ph_health"] == HEALTH0 - GUN_DAMAGE
    assert all(r[m]["ph_health"] == HEALTH0 - GUN_DAMAGE and slot_gone(r[m]["slots"][4]) for m in more)
@emulator
def test_a_projectile_does_not_hit_and_is_not_destroyed_while_the_player_is_invincible_and_hits_when_it_ends(built):
    """R19.2: subsequent damage is ignored during the invincibility frames. The requirements name no other effect on the projectile, so it flies on (the Enemy contact does the same)."""
    s = S()
    k = hit_case(s, built, "left", 1)
    x0, y0, x1, y1 = pbox()
    cy = (y0 + y1) // 2
    s.eslot(5, BULLET, x0 + 2, cy, vx=16)                  # inside the Player_Hitbox already, slow
    during = s.eframe()[0]
    still = s.eframe()[0]
    s.add(0, w=[("ph_inv", 0, 0, 1)])
    after = s.eframe()[0]
    r = play(built, s.steps)
    assert r[k]["ph_health"] == HEALTH0 - GUN_DAMAGE
    assert r[during]["slots"][5]["kind"] == BULLET and r[during]["ph_health"] == HEALTH0 - GUN_DAMAGE
    assert r[still]["slots"][5]["kind"] == BULLET and r[still]["ph_health"] == HEALTH0 - GUN_DAMAGE
    assert slot_gone(r[after]["slots"][5]) and r[after]["ph_health"] == HEALTH0 - 2 * GUN_DAMAGE
@emulator
def test_a_projectile_kills_the_player_at_zero_health_without_knockback(built):
    s = S()
    s.start(built, px=PX, py=PY, health=GUN_DAMAGE)
    x0, y0, x1, y1 = pbox()
    s.eslot(4, BULLET, (x0 + x1) // 2, (y0 + y1) // 2, vx=0, vy=0)
    f = s.eframe()[0]
    r = play(built, s.steps)
    assert r[f]["ph_health"] == 0 and slot_gone(r[f]["slots"][4]) and r[f]["ph_kb"] == 0
# ------------------------------------------------------------------------------------------------ the draw hook
@emulator
def test_the_draw_hook_writes_the_enemy_projectiles_into_the_8_oam_entries_16_to_23_and_hides_the_rest(built):
    from nesbuild.sprites import decode_sprite_table
    sprites = decode_sprite_table((built.out / "data" / "sprite_table.bin").read_bytes())
    names = [s_["name"] for s_ in yaml.safe_load((tc.PROJECT / "config" / "sprites.yaml").read_text())["sprites"]]
    spark = sprites[sorted(names).index("spark")]      # the sprite_table is in name order (task 10.4 part C2 added giant before hero)
    (tile, dx, dy), = spark.frames[0]
    s = S()
    s.start(built)
    s.add(0, w=[("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2), ("bank_r7", 0, 3, 1)])
    s.slot(1, BULLET, 30 * 16, 30 * 16, owner=tc.PISTOL)
    centers = [(80, 50), (120, 60), (90, 70)]
    for i, (cx, cy) in zip((4, 6, 7), centers):
        s.eslot(i, BULLET, cx, cy)
    d = s.add(OP_EDRAW)
    r = play(built, s.steps)
    oam = r[d]["oam_buf"]
    hx, hy = SPARK["offset_x"] + SPARK["width"] // 2, SPARK["offset_y"] + SPARK["height"] // 2
    for k, (cx, cy) in enumerate(centers):
        want = (cy - hy + dy + 32 - 1, tile, spark.palette & 3, cx - hx + dx)
        assert tuple(oam[64 + 4 * k:64 + 4 * k + 4]) == want, k
    for k in range(3, 8):
        assert oam[64 + 4 * k] == 0xFF, k
# ------------------------------------------------------------------------------------------------ cycles
@emulator
def test_cycles_of_enemy_frame_with_0_1_and_4_enemy_projectiles_are_measured(built):
    """Largest of 12 timed calls (an NMI inside a call is not timed: 0), including the probe's banked call to enemy_frame. No Enemy is in the pool, so the figures are the cost of the
    projectile update alone on top of the call (the loop of an empty pool). The numbers go to docs/maintainer-notes/task-10/10.2-tables.md, "10.3 cycles"."""
    s = S()
    s.start(built, solid_floor() | {(15, r): SOLID_MT[0] for r in range(ROOM_ROWS)})
    groups = {}
    groups["0 live"] = [s.eframe()[0] for _ in range(12)]
    one = []
    for rep in range(12):
        s.eslot(4, BULLET, 20, 30, vx=BULLET_SPEED, age=0 if rep % 2 == 0 else 5)
        one.append(s.eframe()[0])
    groups["1 live, a new one every frame (age 0: tests the Metatiles)"] = one
    four = []
    for rep in range(12):
        for i in range(FIRST, SLOTS):
            s.eslot(i, BULLET, 20 + 10 * i, 20 + 4 * (i - FIRST), vx=BULLET_SPEED if i % 2 else -BULLET_SPEED, vy=0, age=0)
        four.append(s.eframe()[0])
    groups["4 live, all new (age 0: every one tests the Metatiles)"] = four
    steady = []
    for rep in range(12):
        for i in range(FIRST, SLOTS):
            s.eslot(i, BULLET, 20 + 10 * i, 20 + 4 * (i - FIRST), vx=BULLET_SPEED if i % 2 else -BULLET_SPEED, vy=0, age=9)
        steady.append(s.eframe()[0])
    groups["4 live, aged (the Metatile test only when an edge enters another one)"] = steady
    hit = []
    x0, y0, x1, y1 = pbox()
    for rep in range(12):
        s.add(0, w=[("ph_inv", 0, 0, 1), ("ph_health", 0, HEALTH0, 1), ("ph_x", 0, PX << 8, 3), ("ph_y", 0, PY << 8, 3)])
        s.eslot(4, BULLET, (x0 + x1) // 2, (y0 + y1) // 2, age=9)
        hit.append(s.eframe()[0])
    groups["1 live that hits the Player (banked damage_player)"] = hit
    r = play(built, s.steps)
    best = {k: max([r[i]["cycles"] for i in v] + [0]) for k, v in groups.items()}
    print("enemy_frame + Enemy projectiles cycles (largest timed call):", best)
    assert all(v > 0 for v in best.values())
    assert r[hit[0]]["ph_health"] == HEALTH0 - GUN_DAMAGE
# ------------------------------------------------------------------------------------------------ the RAM and the bank
@emulator
def test_the_enemy_projectile_code_is_in_bank_4_and_the_pool_has_8_slots_in_the_68_byte_row(built):
    from test_enemy import map_segments
    mods = map_segments(built.out / "combat_probe-combat.map")
    assert set(mods["eproj.o"]) == {"BANK4"}
    assert mods["proj.o"]["BSS"] == 68                                      # 8 slots x 8 bytes + owner 4 (task 10.8 decision 37: 4 Enemy slots); Minibosses and homing removed: was 80 with head 8 + target 4
    from test_enemy import enemy_bss
    assert mods["enemy.o"]["BSS"] == enemy_bss(built, 5) and mods["enemy.o"]["BANK4"] + mods["eproj.o"]["BANK4"] + mods["enemy_a.o"]["BANK4"] <= 8192      # the spawn state of task 10.4 part C1
    assert set(mods["spawn.o"]) == {"BANK2"} and mods["spawn.o"]["BANK2"] <= 8192      # spawn.s is in code bank 2 (part C2)
OP_LOAD = 38                                                     # the probe's room_load (cp_b = 1): the real load path, which calls spawn_room_enter
@emulator
def test_an_enemy_shot_in_flight_when_the_room_loads_is_gone_after_the_load_and_cannot_hit_the_player(built):
    """Task 10.8a item 14, decision 43 (R29.31): the Room load clears the Enemy projectiles (slots 4 to 7); the Player's own projectile stays. The shot is one frame from the Player (the geometry of
    hit_case, side left): without the load the next Enemy frame hurts the Player (test_one_pixel_of_overlap_with_the_player_hitbox...)."""
    x0, y0, x1, y1 = pbox()
    cy = (y0 + y1) // 2
    s = S()
    s.start(built, px=PX, py=PY)
    s.eslot(4, BULLET, x0 - 1 + 1 - AFTER_X - 3, cy, vx=BULLET_SPEED)           # one pixel short of the hit: the next update touches the Player
    s.eslot(6, GRENADE, 40, 20)                                                 # a second Enemy shot, far from the Player
    s.add(0, w=[("proj_kind", 0, BULLET, 1)])                                   # a Player projectile in slot 0 (not an Enemy shot)
    before = s.add(0)
    load = s.add(OP_LOAD, 0, 1)
    after = s.eframe(3)
    r = play(built, s.steps)
    assert r[before]["slots"][4]["kind"] == BULLET and r[before]["slots"][6]["kind"] == GRENADE
    assert all(r[load]["slots"][i]["kind"] == 0 for i in range(4, 8)), "the Enemy shots are gone after the Room load"
    assert r[load]["slots"][0]["kind"] == BULLET, "a Player projectile is not an Enemy shot"
    assert all(r[k]["ph_health"] == HEALTH0 and r[k]["ph_inv"] == 0 and r[k]["ph_kb"] == 0 for k in [before, load] + after), "no hit on the Player"
    assert all(all(r[k]["slots"][i]["kind"] == 0 for i in range(4, 8)) for k in after)

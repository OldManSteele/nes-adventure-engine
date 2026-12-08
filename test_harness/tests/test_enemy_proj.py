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
FIRST, SLOTS = 4, 12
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
READS = [(a, 0, SLOTS) for a in ARRAYS] + [("cp_r", 0, 1), ("ph_health", 0, 1), ("ph_inv", 0, 1), ("ph_vx", 0, 2), ("ph_kb", 0, 1), ("enemy_state", 0, 5), ("oam_buf", 0, 256)]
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
        """Enemy projectile slot i (4 to 11) live with its center at the pixel (cx, cy) plus fx, fy sixteenths."""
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
    b = tc.Built(tmp_path_factory.mktemp("eproj"))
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
    (within 1/16 px/frame, R23.24); the first free slot of 4 to 11 is used and the Player slots stay free."""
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
def test_free_slots_are_reused_in_order_and_8_live_projectiles_refuse_a_ninth(built):
    """The 8 slots 4 to 11 are the whole Enemy share (R27.2: a full share skips the shot, no queue)."""
    s = S()
    s.start(built)
    s.enemy(GUN, 100, 60)
    ks = [s.shot(0) for _ in range(3)]
    s.eslot(5, 0, 0, 0)                                          # slot 5 becomes free
    again = s.shot(0)
    fill = [s.shot(0) for _ in range(5)]                          # slots 5 (taken just now) is live again: 4, 5, 6 live, then 7 to 11 are made
    full = s.shot(0)
    s.eslot(9, 0, 0, 0)
    last = s.shot(0)
    r = play(built, s.steps)
    assert [r[k]["cp_r"] for k in ks] == [1, 1, 1]
    assert [slot_gone(sl) for sl in r[ks[-1]]["slots"][FIRST:FIRST + 4]] == [False, False, False, True]
    assert r[again]["cp_r"] == 1 and r[again]["slots"][5]["kind"] == BULLET and r[again]["slots"][5]["age"] == 0
    assert [r[k]["cp_r"] for k in fill] == [1, 1, 1, 1, 1]
    assert all(r[fill[-1]]["slots"][i]["kind"] == BULLET for i in range(FIRST, SLOTS))
    assert r[full]["cp_r"] == 0 and r[full]["slots"] == r[fill[-1]]["slots"]            # nothing changes
    assert r[last]["cp_r"] == 1 and r[last]["slots"][9]["age"] == 0 and r[last]["slots"][9]["kind"] == BULLET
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
def test_the_player_projectile_update_does_not_touch_the_enemy_slots(built):
    s = S()
    s.start(built)
    s.eslot(4, BULLET, 100, 40, vx=BULLET_SPEED, age=3)
    s.eslot(11, GRENADE, 100, 40, vx=2, vy=-5, age=9)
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
    for i, (cx, cy) in zip((4, 7, 11), centers):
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
def test_cycles_of_enemy_frame_with_0_1_and_8_enemy_projectiles_are_measured(built):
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
    eight = []
    for rep in range(12):
        for i in range(FIRST, SLOTS):
            s.eslot(i, BULLET, 20 + 10 * i, 20 + 4 * (i - FIRST), vx=BULLET_SPEED if i % 2 else -BULLET_SPEED, vy=0 if i < 8 else 16, age=0)
        eight.append(s.eframe()[0])
    groups["8 live, all new (age 0: every one tests the Metatiles)"] = eight
    steady = []
    for rep in range(12):
        for i in range(FIRST, SLOTS):
            s.eslot(i, BULLET, 20 + 10 * i, 20 + 4 * (i - FIRST), vx=BULLET_SPEED if i % 2 else -BULLET_SPEED, vy=0, age=9)
        steady.append(s.eframe()[0])
    groups["8 live, aged (the Metatile test only when an edge enters another one)"] = steady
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
def test_the_enemy_projectile_code_is_in_bank_4_and_the_pool_has_12_slots_in_the_112_byte_row(built):
    from test_enemy import map_segments
    mods = map_segments(built.out / "combat_probe-combat.map")
    assert set(mods["eproj.o"]) == {"BANK4"}
    assert mods["proj.o"]["BSS"] == 112                                     # 12 slots x 8 bytes + owner 4 + head 8 + target 4: the 8 Enemy slots are inside the row of ram-budget.md
    from test_enemy import enemy_bss
    assert mods["enemy.o"]["BSS"] == enemy_bss(built) and mods["enemy.o"]["BANK4"] + mods["eproj.o"]["BANK4"] + mods["enemy_a.o"]["BANK4"] <= 8192      # the spawn state of task 10.4 part C1
    assert set(mods["spawn.o"]) == {"BANK2"} and mods["spawn.o"]["BANK2"] <= 8192      # spawn.s is in code bank 2 (part C2)

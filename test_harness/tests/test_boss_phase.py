"""Task 11.2 parts B, C and D: the Phase_Runner core (engine/src/boss.c boss_init and boss_on_hit, engine/src/boss_a.s boss_phase_update and boss_walk; R33.7, R34.1 to R34.4) and the Boss hitbox and
Hit_Reaction of the table row (engine/src/combat.s bov_x, bov_y, apply_boss_t; R26.3 to R26.10, R33.1 to R33.4).
The ROM is the Boss test ROM of games/boss_probe (`nesbuild build games/boss_probe --boss-probe`). Its Boss `warden` has three phases (config/bosses.yaml): thresholds 20, 12 and 5 at the speeds 16, 32
and 0 (1/16 px per frame), and the hitbox of sprite `giant`, 10 x 22 from the origin. No new probe operation: the scripts write Health, the Lifecycle_State and the table bytes directly, and read the
phase index, the speed and the direction from boss_reserve (boss.h BRS_*), the position from boss_x and the Hit_Reaction timer from boss_hit. Room 0 `start` (op 38 with cp_b = 1, room_load) is the
Room of the patrol: floor row 11 (y 176), a solid brick at column 20 rows 10 (x 320 to 335, y 160 to 175) and nothing past the right side of the Room (x 768).
Part C (the end of the file; R33.8, R33.11): the building-block attacks of boss_a.s boss_block on the scratch pool entry Max_Active_Enemies: a Shooter block against the pool Enemy `zealot` with
the same parameters, weapon and box (ops 26, 27, 28 and 35), a phase with no attack, the block state at a phase change. The Turret has no Engine update before task 17.1, so it has no test here.
Expected values come from the config files and the map, not from the ROM. Long tests: none (each script is at most about 170 probe steps)."""
from __future__ import annotations
import pytest
import yaml
import test_boss as tb
import test_combat as tc
from test_boss import Script, OP_NEW, OP_FRAME, BOSS, LC_ACTIVE, BF_VULNERABLE
PHASES = BOSS["params"]["phases"]
THRESHOLDS = [p["health_threshold"] for p in PHASES]          # 20, 12, 5
SPEEDS = [p["speed"] for p in PHASES]                         # 16, 32, 0
BRS_PHASE, BRS_DIR, BRS_FRAC, BRS_SPEED = 1, 2, 3, 4
OP_LOAD, OP_PINIT, OP_APPLY, OP_HITS = 38, 14, 20, 22
TGT_BOSS = tb.TGT_BOSS
HIT_NONE, HIT_DAMAGE, HIT_KILL = tb.HIT_NONE, tb.HIT_DAMAGE, tb.HIT_KILL
LC_STUNNED, LC_KNOCKED_BACK, LC_DYING = 3, 4, 5
PISTOL, BUCKSHOT, DYNAMITE = tc.PISTOL, tc.N + tb._TEMPS.index("buckshot"), tc.DYNAMITE   # damage 2, 3 (piercing 1), 8 (piercing 1)
BR_HIT_MODE, BR_HIT_FRAMES = 11, 12
HB_W, HB_H = tb.HB_W, tb.HB_H
FLOOR_Y = 176
STAND_Y = FLOOR_Y - HB_H                                      # the hitbox rests on the floor row
WALL_RIGHT = 336                                              # the first pixel right of the brick at column 20: a Boss walking left stops with its origin here
ROOM_RIGHT = 768


def active(s, health=None, x=None, y=STAND_Y, phase=None, direction=None, armor=0):
    """Puts the Boss in active with the flag set and Armor_Level 0; the optional fields as given."""
    w = [("boss_state", 0, LC_ACTIVE << 5, 1), ("boss_flags", 0, BF_VULNERABLE, 1), ("boss_armor", 0, armor, 1), ("boss_hit", 0, 0, 1)]
    if health is not None:
        w.append(("boss_health", 0, health, 1))
    if x is not None:
        w += [("boss_x", 0, x, 2), ("boss_y", 0, y, 2), ("boss_reserve", BRS_FRAC, 0, 1)]
    if phase is not None:
        w += [("boss_reserve", BRS_PHASE, phase, 1), ("boss_reserve", BRS_SPEED, SPEEDS[phase], 1)]
    if direction is not None:
        w.append(("boss_reserve", BRS_DIR, direction, 1))
    return s.add(0, w=w)


def apply(s, weapon):
    return s.add(OP_APPLY, TGT_BOSS, weapon, w=[("cp_src", 0, 300, 2)])


def start(s):
    s.add(OP_NEW, w=[("ph_state", 0, 0, 1), ("ph_paused", 0, 0, 1), ("cp_n", 0, 0, 1)])
    s.add(OP_PINIT)
    return s.add(OP_LOAD, 0, 1)                                # room_load(0): the Boss Room, the collision map, a new Boss (boss_init: phase 0)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return tb.Built(tmp_path_factory.mktemp("boss_phase"))


# ---------------------------------------------------------------------------------------------------------------------------- part B: the phases
@pytest.fixture(scope="module")
def ph(built):
    s = Script()
    r = {}
    r["load"] = start(s)
    # far from walls and edges, standing still (phase 2's speed) while the phases are checked
    active(s, health=THRESHOLDS[0], x=500, phase=0, direction=0)
    r["p0"] = s.add(OP_FRAME)
    r["above1"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[1] + 1, 1)])    # one above the threshold of phase 1: still phase 0
    r["at1"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[1], 1)])            # Health equal to the threshold: phase 1 on this frame
    r["above2"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[2] + 1, 1)])
    r["at2"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[2], 1)])
    r["up"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[0], 1)])             # Health forced back up: the phase holds (R34.4)
    r["up_more"] = s.frames(3)[-1]
    # a drop across two thresholds in one frame lands on the last crossed phase
    active(s, health=THRESHOLDS[0], phase=0)
    r["drop2"] = s.add(OP_FRAME, w=[("boss_health", 0, THRESHOLDS[2] - 1, 1)])
    # a hit (the on-hit function) changes the phase on the frame of the hit, before any boss_frame
    active(s, health=THRESHOLDS[1] + 1, phase=0)
    r["hit1"] = apply(s, PISTOL)                                                    # 13 - 2 = 11: phase 1
    active(s, health=THRESHOLDS[1] + 1, phase=0)
    r["hit2"] = apply(s, DYNAMITE)                                                  # 13 - 8 = 5: phases 1 and 2 crossed, lands on 2
    active(s, health=THRESHOLDS[0], phase=0)
    r["hit0"] = apply(s, PISTOL)                                                    # 18: no threshold crossed
    # stunned: no boss_frame phase check (active only), but a hit still re-checks it
    s.add(0, w=[("boss_state", 0, LC_STUNNED << 5, 1), ("boss_hit", 0, 50, 1), ("boss_health", 0, THRESHOLDS[1], 1)])
    r["stun_frame"] = s.add(OP_FRAME)
    r["stun_hit"] = apply(s, PISTOL)
    return r, tb.play(built, s.steps)


def phase(row):
    return row["boss_reserve"][BRS_PHASE]


def test_a_new_boss_starts_in_phase_0_with_the_speed_of_phase_0(ph):
    r, rec = ph
    assert phase(rec[r["load"]]) == 0 and rec[r["load"]]["boss_reserve"][BRS_SPEED] == SPEEDS[0]


def test_the_phase_changes_on_the_frame_the_health_reaches_each_threshold(ph):
    r, rec = ph
    assert [phase(rec[r[k]]) for k in ("p0", "above1", "at1", "above2", "at2")] == [0, 0, 1, 1, 2]
    assert [rec[r[k]]["boss_reserve"][BRS_SPEED] for k in ("above1", "at1", "at2")] == [SPEEDS[0], SPEEDS[1], SPEEDS[2]]


def test_the_phase_index_never_decreases_when_health_is_forced_up(ph):
    r, rec = ph
    assert phase(rec[r["up"]]) == 2 and phase(rec[r["up_more"]]) == 2 and rec[r["up_more"]]["boss_reserve"][BRS_SPEED] == SPEEDS[2]


def test_a_drop_across_two_thresholds_lands_on_the_last_crossed_phase(ph):
    r, rec = ph
    assert phase(rec[r["drop2"]]) == 2 and rec[r["drop2"]]["boss_reserve"][BRS_SPEED] == SPEEDS[2]


def test_a_hit_changes_the_phase_at_once_and_a_hit_across_two_thresholds_lands_on_the_last(ph):
    r, rec = ph
    one, two, none = rec[r["hit1"]], rec[r["hit2"]], rec[r["hit0"]]
    assert one["cp_r"] == HIT_DAMAGE and one["boss_health"] == THRESHOLDS[1] + 1 - tc.wcfg("pistol")["damage"] and phase(one) == 1 and one["boss_reserve"][BRS_SPEED] == SPEEDS[1]
    assert two["cp_r"] == HIT_DAMAGE and two["boss_health"] == THRESHOLDS[1] + 1 - tc.wcfg("dynamite_blast")["damage"] and phase(two) == 2
    assert none["cp_r"] == HIT_DAMAGE and phase(none) == 0


def test_a_stunned_boss_keeps_its_phase_until_a_hit_rechecks_it(ph):
    r, rec = ph
    assert phase(rec[r["stun_frame"]]) == 0                                   # no Archetype update outside active (R31.7)
    assert phase(rec[r["stun_hit"]]) == 1


def test_a_phase_change_starts_no_invulnerability_and_no_reaction(ph):
    r, rec = ph
    for k in ("at1", "at2", "hit1", "hit2"):
        row = rec[r[k]]
        assert row["boss_flags"] & BF_VULNERABLE and row["boss_state"] >> 5 == LC_ACTIVE and row["boss_hit"] == 0


# ---------------------------------------------------------------------------------------------------------------------------- part B: the movement
@pytest.fixture(scope="module")
def mv(built):
    s = Script()
    r = {}
    start(s)
    active(s, health=THRESHOLDS[0], x=500, phase=0, direction=0)
    r["p0"] = s.frames(8)                                                     # 16/16 px a frame to the right
    active(s, health=THRESHOLDS[1], x=500, phase=1, direction=0)
    r["p1"] = s.frames(8)                                                     # 32/16 px a frame
    active(s, health=THRESHOLDS[2], x=500, phase=2, direction=0)
    r["p2"] = s.frames(8)                                                     # speed 0: stands
    active(s, health=THRESHOLDS[0], x=WALL_RIGHT + 4, phase=0, direction=1)  # walking left towards the brick at column 20
    r["wall"] = s.frames(10)
    active(s, health=THRESHOLDS[0], x=ROOM_RIGHT - HB_W - 3, phase=0, direction=0)    # walking right towards the side of the Room
    r["side"] = s.frames(8)
    active(s, health=THRESHOLDS[0], x=500, phase=0, direction=0)
    r["half"] = s.add(OP_FRAME, w=[("boss_reserve", BRS_SPEED, 8, 1)])        # 8/16 px a frame: one pixel every second frame
    r["half2"] = s.frames(3)
    return r, tb.play(built, s.steps)


def xs(rec, idx):
    return [rec[i]["boss_x"] for i in idx]


def test_each_phase_moves_at_its_speed_and_speed_0_stands_still(mv):
    r, rec = mv
    assert xs(rec, r["p0"]) == [500 + i * SPEEDS[0] // 16 for i in range(1, 9)]
    assert xs(rec, r["p1"]) == [500 + i * SPEEDS[1] // 16 for i in range(1, 9)]
    assert xs(rec, r["p2"]) == [500] * 8 and all(rec[i]["boss_y"] == STAND_Y for i in r["p2"])


def test_the_patrol_turns_at_a_wall_and_walks_back(mv):
    r, rec = mv
    x = xs(rec, r["wall"])
    dirs = [rec[i]["boss_reserve"][BRS_DIR] for i in r["wall"]]
    # 340 -> 336 in four frames, then the leading column x - 1 = 335 is the brick: the fifth frame turns without a step, then it walks right
    assert x == [339, 338, 337, 336, 336, 337, 338, 339, 340, 341]
    assert dirs == [1, 1, 1, 1, 0, 0, 0, 0, 0, 0]
    assert min(x) == WALL_RIGHT


def test_the_patrol_turns_at_the_side_of_the_room(mv):
    r, rec = mv
    x = xs(rec, r["side"])
    start_x = ROOM_RIGHT - HB_W - 3
    assert x == [start_x + 1, start_x + 2, start_x + 3, start_x + 3, start_x + 2, start_x + 1, start_x, start_x - 1]
    assert max(x) + HB_W == ROOM_RIGHT


def test_the_fraction_of_a_pixel_carries_over_frames(mv):
    r, rec = mv
    assert [rec[r["half"]]["boss_x"]] + xs(rec, r["half2"]) == [500, 501, 501, 502]


# ---------------------------------------------------------------------------------------------------------------------------- part D: the hitbox and the Hit_Reaction of the table row
def patch(mode, frames):
    """Table row bytes BR_HIT_MODE and BR_HIT_FRAMES of Boss 0 (the script patches the PRG image, as the deflect sound of test_boss.py)."""
    return [("boss_table", 1 + BR_HIT_MODE, mode, 1), ("boss_table", 1 + BR_HIT_FRAMES, frames, 1)]


STUN, KNOCK = 30, 6


@pytest.fixture(scope="module")
def hr(built):
    s = Script()
    r = {}
    start(s)
    bx, by = 100, 60
    # the hitbox: a bullet inside the 32 x 32 box of 11.1 but outside 16 x 16 and the 10 x 22 table box misses, one inside the table box hits
    active(s, health=THRESHOLDS[0], x=bx, y=by, phase=2)
    tb.bullet(s, bx + 20, by + 20)
    r["miss"] = s.add(OP_HITS)
    s.add(0, w=[("proj_kind", 0, 0, 1)])
    tb.bullet(s, bx + HB_W + 2, by + 4)                                       # right of the table box, inside 16 x 16
    r["miss_w"] = s.add(OP_HITS)
    s.add(0, w=[("proj_kind", 0, 0, 1)])
    tb.bullet(s, bx + 3, by + HB_H - 3)                                       # inside the table box, below 16 x 16
    r["hit"] = s.add(OP_HITS)
    s.add(0, w=[("proj_kind", 0, 0, 1)])
    # Hit_Reaction none (the config default)
    active(s, health=THRESHOLDS[0], phase=2)
    r["none"] = apply(s, PISTOL)
    # stun: stunned for the frames, a second hit does not extend it, active again at the end
    s.add(0, w=patch(2, STUN))
    active(s, health=THRESHOLDS[0], phase=2)
    r["stun"] = apply(s, PISTOL)
    r["stun_f"] = s.frames(5)[-1]
    r["stun_again"] = apply(s, PISTOL)
    r["stun_end"] = s.frames(STUN - 5)
    # knockback: knocked_back for the frames
    s.add(0, w=patch(1, KNOCK))
    active(s, health=THRESHOLDS[0], phase=2)
    r["knock"] = apply(s, PISTOL)
    r["knock_again"] = apply(s, PISTOL)
    r["knock_end"] = s.frames(KNOCK)
    # both: stunned for the whole time
    s.add(0, w=patch(3, KNOCK + STUN))
    active(s, health=THRESHOLDS[0], phase=2)
    r["both"] = apply(s, PISTOL)
    # a killing hit starts none
    s.add(0, w=patch(2, STUN))
    active(s, health=2, phase=2)
    r["kill"] = apply(s, PISTOL)
    return r, tb.play(built, s.steps)


def test_the_boss_hitbox_is_the_table_box(hr):
    r, rec = hr
    assert rec[r["miss"]]["boss_health"] == THRESHOLDS[0] and rec[r["miss"]]["proj_kind"][0] != 0
    assert rec[r["miss_w"]]["boss_health"] == THRESHOLDS[0] and rec[r["miss_w"]]["proj_kind"][0] != 0
    assert rec[r["hit"]]["boss_health"] == THRESHOLDS[0] - tc.wcfg("pistol")["damage"] and rec[r["hit"]]["proj_kind"][0] == 0


def test_hit_reaction_none_keeps_the_boss_active(hr):
    r, rec = hr
    n = rec[r["none"]]
    assert n["cp_r"] == HIT_DAMAGE and n["boss_state"] >> 5 == LC_ACTIVE and n["boss_hit"] == 0


def test_hit_reaction_stun_runs_its_frames_and_a_second_hit_does_not_extend_it(hr):
    r, rec = hr
    a, f, again = rec[r["stun"]], rec[r["stun_f"]], rec[r["stun_again"]]
    assert a["boss_state"] >> 5 == LC_STUNNED and a["boss_hit"] == STUN
    assert f["boss_hit"] == STUN - 5
    assert again["cp_r"] == HIT_DAMAGE and again["boss_hit"] == STUN - 5 and again["boss_state"] >> 5 == LC_STUNNED and again["boss_health"] == f["boss_health"] - 2
    end = [rec[i] for i in r["stun_end"]]
    assert all(e["boss_state"] >> 5 == LC_STUNNED for e in end[:-1]) and end[-1]["boss_state"] >> 5 == LC_ACTIVE and end[-1]["boss_hit"] == 0


def test_hit_reaction_knockback_is_knocked_back_for_its_frames(hr):
    r, rec = hr
    a, again = rec[r["knock"]], rec[r["knock_again"]]
    assert a["boss_state"] >> 5 == LC_KNOCKED_BACK and a["boss_hit"] == KNOCK
    assert again["boss_hit"] == KNOCK and again["boss_state"] >> 5 == LC_KNOCKED_BACK          # no restart
    end = [rec[i] for i in r["knock_end"]]
    assert end[-2]["boss_state"] >> 5 == LC_KNOCKED_BACK and end[-1]["boss_state"] >> 5 == LC_ACTIVE


def test_hit_reaction_both_is_stunned_for_the_whole_time(hr):
    r, rec = hr
    assert rec[r["both"]]["boss_state"] >> 5 == LC_STUNNED and rec[r["both"]]["boss_hit"] == KNOCK + STUN


def test_a_killing_hit_starts_no_hit_reaction(hr):
    r, rec = hr
    k = rec[r["kill"]]
    assert k["cp_r"] == HIT_KILL and k["boss_state"] >> 5 == LC_DYING and k["boss_hit"] == 0


def test_the_bar_value_tracks_health_after_every_hit(hr, ph):
    # the scripts write Health directly between hits; after each hit boss_bar_value is the new Health (apply_boss_t)
    for (r, rec), keys in ((hr, ("hit", "none", "stun", "stun_again", "knock", "knock_again", "both", "kill")), (ph, ("hit1", "hit2", "hit0", "stun_hit"))):
        for k in keys:
            assert rec[r[k]]["boss_bar_value"] == rec[r[k]]["boss_health"], k
# ---------------------------------------------------------------------------------------------------------------------------- Knockback motion of the Boss
KB_PX = 2                                                     # the Enemy default knockback_speed 32 (1/16 px per frame) = 2 px per frame
@pytest.fixture(scope="module")
def kb(built):
    s = Script()
    r = {}
    start(s)
    s.add(0, w=patch(1, KNOCK))
    for key, x, src in (("left", 500, 600), ("right", 500, 300), ("wall", WALL_RIGHT + 3, 600), ("stun", 500, 600)):
        if key == "stun":
            s.add(0, w=patch(2, KNOCK))
        active(s, health=THRESHOLDS[0], x=x, y=STAND_Y, phase=2)
        r[key] = s.add(OP_APPLY, TGT_BOSS, PISTOL, w=[("cp_src", 0, src, 2)])
        r[key + "_f"] = s.frames(KNOCK + 2)
    return r, tb.play(built, s.steps)
def test_a_knocked_back_boss_moves_away_from_the_hit_at_the_enemy_speed(kb):
    r, rec = kb
    assert rec[r["left"]]["boss_state"] >> 5 == LC_KNOCKED_BACK
    assert [rec[i]["boss_x"] for i in r["left_f"]] == [500 - KB_PX * min(n + 1, KNOCK) for n in range(KNOCK + 2)]     # hit from the right: moves left, then stands
    assert [rec[i]["boss_x"] for i in r["right_f"]] == [500 + KB_PX * min(n + 1, KNOCK) for n in range(KNOCK + 2)]    # hit from the left: moves right
    assert rec[r["left_f"][-1]]["boss_state"] >> 5 == LC_ACTIVE
def test_a_knocked_back_boss_stops_at_a_wall(kb):
    r, rec = kb
    assert [rec[i]["boss_x"] for i in r["wall_f"]] == [WALL_RIGHT + 1, WALL_RIGHT] + [WALL_RIGHT] * KNOCK
def test_a_stunned_boss_does_not_move(kb):
    r, rec = kb
    assert rec[r["stun"]]["boss_state"] >> 5 == LC_STUNNED
    assert [rec[i]["boss_x"] for i in r["stun_f"]] == [500] * (KNOCK + 2)
# ---------------------------------------------------------------------------------------------------------------------------- part C: the building-block attacks
# The phase attack runs the Enemy Archetype update (enemy_a.s) on the scratch pool entry EC = Max_Active_Enemies (boss_a.s boss_block). Phase 0 has no attack, phase 1 a patrolling Shooter
# (the gunner's parameters), phase 2 a standing Shooter with the parameters, weapon and sprite of the pool Enemy `zealot` (config/enemies.yaml). Each frame of a script is op 42 (boss_frame) then
# op 28 (enemy_frame: the pool, then eproj_update moves the Enemy projectiles), so a Boss run and an Enemy run move their shots the same way.
PHYSICS = yaml.safe_load((tb.PROJECT / "config" / "physics.yaml").read_text()) or {}
EC = PHYSICS.get("max_active_enemies", 4)                     # the scratch entry's index (enemy.h ENEMY_SLOTS)
ENEMIES = yaml.safe_load((tb.PROJECT / "config" / "enemies.yaml").read_text())["enemies"]
N_ENEMIES = len(ENEMIES)
ZEALOT = sorted(e["name"] for e in ENEMIES).index("zealot")
ZEALOT_CFG = next(e for e in ENEMIES if e["name"] == "zealot")
ZBOX = yaml.safe_load((tb.PROJECT / "config" / "sprites.yaml").read_text())
ZBOX = next(sp for sp in ZBOX["sprites"] if sp["name"] == ZEALOT_CFG["sprite"])["hitbox"]
BRS_BDEF, BRS_BINIT = 15, 16
OP_EPINIT, OP_ESPAWN, OP_EFRAME, OP_RANDOM = 26, 27, 28, 35
SEED = 0x1234
BX, BY = 500, STAND_Y
EXTRA = [("enemy_atimer", EC + 1), ("enemy_astate", (EC + 1) * 8), ("enemy_def", EC + 1), ("enemy_flags", EC + 1),
         ("proj_kind", 8), ("proj_xlo", 8), ("proj_xhi", 8), ("proj_ylo", 8), ("proj_yhi", 8), ("proj_vx", 8), ("proj_vy", 8)]
def play_c(b, steps):
    """tb.play with the scratch entry and the 4 Enemy projectile slots (4 to 7) in each record."""
    saved = tb.SLOT
    tb.SLOT = saved + EXTRA
    try:
        rec = tb.play(b, steps)
    finally:
        tb.SLOT = saved
    for row in rec:
        for name, count in EXTRA:
            if not isinstance(row[name], list):         # proj_kind is a list already (tb.parse); the later read of 8 slots is the one kept
                row[name] = list(row[name].to_bytes(count, "little"))
    return rec
def shots(row):
    """The Enemy projectile slots 4 to 7: (kind, x, y, vx, vy) of each live one."""
    return [(row["proj_kind"][k], row["proj_xlo"][k] | row["proj_xhi"][k] << 8, row["proj_ylo"][k] | row["proj_yhi"][k] << 8, row["proj_vx"][k], row["proj_vy"][k])
            for k in range(4, 8) if row["proj_kind"][k]]
def boss_frames(s, n):
    out = []
    for _ in range(n):
        s.add(OP_FRAME)
        out.append(s.add(OP_EFRAME))
    return out
def player(px):
    return tc.pl_writes(px=px, py=BY)
SIDES = {"left": BX - 50, "right": BX + 50}                   # the Player's x: both within the range of 6 Tiles of the Boss's center, on the Boss's rows
FRAMES_C = 2 * ZEALOT_CFG["params"]["fire_interval"] + 12
@pytest.fixture(scope="module")
def eq(built):
    """For each side: a Boss run (Health at phase 2's threshold from phase 1: the phase changes, the block starts) and a pool Enemy run (zealot, spawned with its box on the Boss's box)."""
    out = {}
    for side, px in SIDES.items():
        s = Script()
        start(s)
        s.add(OP_RANDOM, w=[("cp_x", 0, SEED, 2)])
        s.add(0, w=player(px))
        active(s, health=THRESHOLDS[2], x=BX, y=BY, phase=1, direction=0)
        boss = boss_frames(s, FRAMES_C)
        brec = play_c(built, s.steps)
        # the Enemy's box (mirrored about its origin when it faces left, R3.15) on the Boss's box (origin x to x + width - 1, y to y + height - 1, no offset)
        ex = BX + ZBOX["offset_x"] + ZBOX["width"] if side == "left" else BX - ZBOX["offset_x"]
        ey = BY - ZBOX["offset_y"]
        s = Script()
        start(s)
        s.add(0, w=[("boss_state", 0, 0, 1)])
        s.add(OP_EPINIT)
        s.add(OP_RANDOM, w=[("cp_x", 0, SEED, 2)])
        s.add(0, w=player(px))
        s.add(OP_ESPAWN, ZEALOT, w=[("cp_x", 0, ex, 2), ("cp_y", 0, ey, 2)])
        enemy = [s.add(OP_EFRAME) for _ in range(FRAMES_C + 1)]
        erec = play_c(built, s.steps)
        out[side] = ([brec[i] for i in boss], [erec[i] for i in enemy[1:]])    # enemy frame 1 ends spawning; its first Archetype update is frame 2
    return out
@pytest.mark.parametrize("side", list(SIDES))
def test_a_shooter_block_fires_on_the_same_frames_from_the_same_point_as_a_pool_enemy_with_its_parameters(eq, side):
    """R33.11: the Boss's Shooter block and the pool Enemy zealot (same parameters, weapon and box, same Player position and Enemy_Random state) make the same shots on the same frames."""
    b, e = eq[side]
    assert [shots(r) for r in b] == [shots(r) for r in e]
    assert [r["enemy_atimer"][EC] for r in b] == [r["enemy_atimer"][0] for r in e]
    fired = [i for i in range(1, len(b)) if len(shots(b[i])) > len(shots(b[i - 1])) or (shots(b[i]) and not shots(b[i - 1]))]
    assert len(fired) >= 2 and fired[0] == ZEALOT_CFG["params"]["fire_interval"] - 1     # the timer starts at the fire interval and the first update counts it down
    vx = shots(b[fired[0]])[-1][3]
    assert (vx >= 128) == (side == "left")                                              # toward the Player
@pytest.fixture(scope="module")
def blk(built):
    s = Script()
    r = {}
    start(s)
    s.add(0, w=player(BX - 50))
    active(s, health=THRESHOLDS[0], x=BX, y=BY, phase=0, direction=0)
    r["none"] = boss_frames(s, 70)                                                  # phase 0: no attack, the Player in range
    s.add(0, w=[("boss_health", 0, THRESHOLDS[1], 1)])
    r["p1"] = boss_frames(s, 10)                                                    # phase 1: the patrolling Shooter block starts
    s.add(0, w=[("enemy_astate", EC * 8 + i, 0xA5, 1) for i in range(8)] + [("enemy_atimer", EC, 3, 1)])
    s.add(0, w=[("boss_health", 0, THRESHOLDS[2], 1)])
    r["p2"] = boss_frames(s, 1)[0]                                                  # phase 2 on this frame
    return r, play_c(built, s.steps)
def test_a_phase_with_no_attack_fires_nothing(blk):
    r, rec = blk
    assert all(rec[i]["boss_reserve"][BRS_BDEF] == 0xFF and not shots(rec[i]) for i in r["none"])
    assert all(rec[i]["boss_reserve"][BRS_PHASE] == 0 for i in r["none"])
def test_each_attack_phase_runs_its_own_block_row(blk):
    r, rec = blk
    assert rec[r["p1"][0]]["boss_reserve"][BRS_BDEF] == N_ENEMIES and rec[r["p2"]]["boss_reserve"][BRS_BDEF] == N_ENEMIES + 1    # the block rows follow the Enemies' (bosses.py emit_boss_blocks)
    assert rec[r["p2"]]["enemy_def"][EC] == N_ENEMIES + 1
    p1 = BOSS["params"]["phases"][1]["attack"]["params"]["fire_interval"]
    assert [rec[i]["enemy_atimer"][EC] for i in r["p1"]] == [p1 - 1 - n for n in range(10)]
def test_a_phase_change_clears_the_block_state_and_runs_the_block_init(blk):
    r, rec = blk
    p = rec[r["p2"]]
    assert p["boss_reserve"][BRS_PHASE] == 2 and p["boss_reserve"][BRS_BINIT] == 1
    assert p["enemy_astate"][EC * 8:EC * 8 + 8] == [0] * 8                           # the Archetype_State written to 0xA5 in phase 1 is cleared
    assert p["enemy_atimer"][EC] == ZEALOT_CFG["params"]["fire_interval"] - 1        # the init's fire interval, then this frame's update
def test_the_patrolling_shooter_block_keeps_the_walking_direction_and_the_phase_speed_moves_the_boss(blk):
    r, rec = blk
    x0 = rec[r["none"][-1]]["boss_x"]
    assert x0 == BX + SPEEDS[0] // 16 * len(r["none"])                               # phase 0 walked right at its speed with no block
    xs = [rec[i]["boss_x"] for i in r["p1"]]
    assert xs == [x0 + SPEEDS[1] // 16 * (n + 1) for n in range(10)]                 # 2 px a frame to the right: the Player on the left does not turn a patrolling Shooter

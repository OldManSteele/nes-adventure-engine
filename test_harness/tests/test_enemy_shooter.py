"""Task 10.3 part F: the Shooter Archetype (engine/src/enemy.c `shooter_update`; R25.5 to R25.9, R27.1, R27.2, R31.7, R31.12; plan docs/maintainer-notes/task-10/10.3-plan.md part F).
The ROM is the combat test ROM of games/combat_probe. Two Shooters of its enemies.yaml: `zapper` (range 6 Tiles, fire interval 30, patrol false) and `gunner` (range 10, interval 45, patrol true,
speed 8/16 px a frame); both fire the probe's bullet for damage 2. Scripted Player positions; the Room is the probe's 16 x 6 map with a floor on Metatile row 4. Expected values come from the
requirements. A shot is seen as the reload of enemy_atimer to the fire interval and as a new slot of the Enemy projectiles (4 to 7). Long tests: none (a few hundred probe steps each)."""
from __future__ import annotations
import pytest
import test_combat as tc
import test_enemy_proj as tp
from harness import run_rom
from test_combat import emulator
from test_enemy import ENEMIES, DEF, row as enemy_row, GROUND, FLOOR_ROW, ls
from test_enemy_proj import S, built, FIRST, SLOTS, BULLET, HEALTH0, GUN_DAMAGE   # noqa: F401  (built is the module fixture)

# test_enemy_proj reads the projectile arrays; these tests also read pool bytes of the five entries (name, offset, count)
EXTRA = [("enemy_atimer", 0, 5), ("enemy_flags", 0, 5), ("enemy_xl", 0, 5), ("enemy_xf", 0, 5), ("enemy_xyhi", 0, 5)]


def play(b, steps, timeout_s=200):
    keep = tp.READS
    tp.READS = keep + EXTRA                                          # restored below: test_enemy_proj keeps its own list
    try:
        result = run_rom(b.rom, b.sym, tp.lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
        assert result.ok, (result.failed, result.output[-800:])
        return tp.parse(result.info["records"])
    finally:
        tp.READS = keep


STAND, GUN = DEF["zapper"], DEF["gunner"]
SPEC = {STAND: ENEMIES["zapper"]["params"], GUN: ENEMIES["gunner"]["params"]}
FLOOR = {(c, FLOOR_ROW): GROUND for c in range(16)}
R = enemy_row("gunner")                                              # the same spark hitbox for both
GY = FLOOR_ROW * 16 - R["h"] - R["oy"]                               # origin y of a Shooter standing on the floor row
HERO = tc.HERO
PLY = FLOOR_ROW * 16 - HERO["height"] - HERO["offset_y"]             # Player origin y standing on the floor row
GX = 128
GRACE = 25                                                          # physics.yaml spawn_grace of the probe project (the default, R29.1)


def setup(built, d, px, py=None, cells=None, x=GX):
    s = S()
    s.start(built, FLOOR if cells is None else cells, px=px, py=PLY if py is None else py)
    s.enemy(d, x, GY, left=d == GUN)                                  # the patrolling Shooter starts toward the left (R25.2, R25.7)
    return s


def px_at(dx):
    """Player origin x so that the hitbox center is dx pixels right of the hitbox center of a Shooter at GX facing right."""
    return GX + R["ox"] + (R["w"] >> 1) + dx - HERO["offset_x"] - (HERO["width"] >> 1)


def frames(s, n, inv=True):
    """n Enemy frames; with inv the Player is made invincible before each (a hit would otherwise knock it or change its health)."""
    out = []
    for _ in range(n):
        if inv:
            s.add(0, w=[("ph_inv", 0, 99, 1)])
        out.append(s.eframe()[0])
    return out


def shots(r, ks, interval):
    return [n for n, k in enumerate(ks) if r[k]["enemy_atimer"][0] == interval]


def live(rec):
    return [sl for sl in rec["slots"][FIRST:] if sl["kind"]]


@emulator
@pytest.mark.parametrize("d", [STAND, GUN])
def test_shots_are_spaced_exactly_the_fire_interval_apart_and_the_first_one_a_fire_interval_after_the_spawn(built, d):
    """R25.8, R25.9: 600 frames with the Player always in range and level; each reload coincides with a new projectile."""
    interval = SPEC[d]["fire_interval"]
    walls = {**FLOOR, **{(c, r): GROUND for c in (3, 12) for r in range(4)}}      # the patrolling Shooter paces between walls, always within range of the Player
    s = setup(built, d, px_at(40), cells=walls)
    s.eframe()                                                       # the spawning frame
    ks = frames(s, 600)
    r = play(built, s.steps)
    t = shots(r, ks, interval)
    assert len(t) >= 600 // interval - 1, t
    assert [b - a for a, b in zip(t, t[1:])] == [interval] * (len(t) - 1)
    assert t[0] == interval - 1                                      # the interval counts from the spawn: the first active frame is frame 1
    born = [n for n in range(1, len(ks)) if sum(sl["age"] <= 1 for sl in live(r[ks[n]])) > sum(sl["age"] <= 1 for sl in live(r[ks[n - 1]]))]
    assert born == t[1:] or born == t


@emulator
@pytest.mark.parametrize("d", [STAND, GUN])
def test_no_shot_out_of_range_or_on_another_level_and_the_shot_follows_on_entering(built, d):
    """R25.8: more than range Tiles away, or a Player box that does not overlap the Shooter's rows, gives no shot and the timer stays 0; on entering, the shot is the next frame."""
    rng, interval = SPEC[d]["range"], SPEC[d]["fire_interval"]
    s = setup(built, d, px_at(rng * 16 + 1))
    frames(s, interval + 5)
    a = frames(s, 100)
    s.add(0, w=[("ph_y", 0, 0, 3), ("ph_x", 0, px_at(40) << 8, 3)])               # in range horizontally, high above
    b = frames(s, 100)
    s.add(0, w=[("ph_y", 0, PLY << 8, 3)])
    c = frames(s, 3)
    r = play(built, s.steps)
    assert all(r[k]["enemy_atimer"][0] == 0 and not live(r[k]) for k in a + b)
    assert r[c[0]]["enemy_atimer"][0] == interval and len(live(r[c[0]])) == 1


@emulator
@pytest.mark.parametrize("d", [STAND, GUN])
def test_a_player_exactly_range_tiles_away_is_in_range_and_one_pixel_further_is_not(built, d):
    rng, interval = SPEC[d]["range"], SPEC[d]["fire_interval"]
    s = setup(built, d, px_at(rng * 16))
    in_ = frames(s, interval + 3)
    s2 = setup(built, d, px_at(rng * 16 + 1))
    out = frames(s2, interval + 3)
    r, r2 = play(built, s.steps), play(built, s2.steps)
    assert any(r[k]["enemy_atimer"][0] == interval for k in in_)
    assert all(r2[k]["enemy_atimer"][0] == 0 and not live(r2[k]) for k in out[interval:])


@emulator
def test_a_full_pool_of_4_enemy_projectiles_refuses_the_shot_leaves_the_timer_at_0_and_the_shot_follows_when_a_slot_frees(built):
    """R27.2 (task 10.8 decision 37): with 4 live Enemy projectiles the shot is skipped, none is created, there is no queue; the next frame tries again while the interval stays elapsed."""
    interval = SPEC[STAND]["fire_interval"]
    s = setup(built, STAND, px_at(40))
    for i in range(FIRST, SLOTS):
        s.eslot(i, BULLET, 8 + 4 * i, 8)
    wait = frames(s, interval + 20)
    s.add(0, w=[("proj_kind", FIRST + 3, 0, 1)])
    after = frames(s, 2)
    r = play(built, s.steps)
    assert all(r[k]["enemy_atimer"][0] == 0 for k in wait[interval:])
    assert all(sum(sl["kind"] != 0 for sl in r[k]["slots"][FIRST:]) == 4 and r[k]["slots"][FIRST + 3]["kind"] == BULLET for k in wait)
    assert r[after[0]]["enemy_atimer"][0] == interval and r[after[0]]["slots"][FIRST + 3]["age"] <= 1


@emulator
@pytest.mark.parametrize("d", [STAND, GUN])
@pytest.mark.parametrize("side", [-1, 1])
def test_the_projectile_flies_toward_the_players_side_and_a_standing_shooter_faces_the_player(built, d, side):
    """R25.6, R25.8, R27.1: the Player on either side; a standing Shooter faces it, a patrolling one keeps its walking direction (left from the spawn)."""
    interval = SPEC[d]["fire_interval"]
    s = setup(built, d, px_at(50 * side))
    s.eframe()                                                       # the spawning frame
    ks = frames(s, interval + 2)
    r = play(built, s.steps)
    k = ks[shots(r, ks, interval)[0]]
    new = live(r[k])
    assert len(new) == 1 and (new[0]["vx"] > 0) == (side > 0) and new[0]["vx"] != 0
    if d == STAND:
        assert r[k]["enemy_flags"][0] & 1 == (side < 0)
    else:
        assert r[k]["enemy_flags"][0] & 1 == 1                        # still walking left


@emulator
def test_a_standing_shooter_does_not_move_and_turns_with_the_player(built):
    s = setup(built, STAND, px_at(-30))
    ks = frames(s, 4)
    s.add(0, w=[("ph_x", 0, px_at(30) << 8, 3)])
    ls_ = frames(s, 4)
    r = play(built, s.steps)
    assert all(r[k]["enemy_xl"][0] == GX and r[k]["enemy_xf"][0] == 0 for k in ks + ls_)
    assert all(r[k]["enemy_flags"][0] & 1 == 1 for k in ks[1:]) and all(r[k]["enemy_flags"][0] & 1 == 0 for k in ls_)


def box_x(rec):
    x = rec["enemy_xl"][0] | (rec["enemy_xyhi"][0] & 15) << 8
    return x - R["ox"] - R["w"] if rec["enemy_flags"][0] & 1 else x + R["ox"]


@emulator
def test_a_patrolling_shooter_reverses_at_walls_and_at_a_ledge_like_a_patrol_enemy(built):
    """R25.7: the Player is high above, so nothing is fired and the Shooter only walks."""
    cells = {**FLOOR, **{(c, r): GROUND for c in (3, 12) for r in range(4)}}
    s = setup(built, GUN, 20, py=0, cells=cells)
    ks = frames(s, 1000)
    ledge = setup(built, GUN, 20, py=0, cells={(c, FLOOR_ROW): GROUND for c in range(8, 16)}, x=160)
    ks2 = frames(ledge, 400)
    r, r2 = play(built, s.steps), play(built, ledge.steps)
    turns = [n for n in range(1, len(ks)) if (r[ks[n]]["enemy_flags"][0] ^ r[ks[n - 1]]["enemy_flags"][0]) & 1]
    assert len(turns) >= 3, turns
    boxes = [box_x(r[k]) for k in ks]
    assert min(boxes) == 64 and max(boxes) + R["w"] - 1 == 191, (min(boxes), max(boxes))      # flush with both walls
    assert not any(live(r[k]) for k in ks)
    assert any((r2[ks2[n]]["enemy_flags"][0] ^ r2[ks2[n - 1]]["enemy_flags"][0]) & 1 for n in range(1, len(ks2)))
    assert min(box_x(r2[k]) for k in ks2) >= 128 and max(box_x(r2[k]) + R["w"] for k in ks2) <= 256


@emulator
def test_a_stunned_shooter_does_not_fire_and_its_timer_is_frozen_so_no_burst_follows_the_stun(built):
    """R31.7: no Archetype update while stunned; the timer holds, so the spacing stays at least the fire interval and no shot comes the moment the stun ends."""
    interval = SPEC[STAND]["fire_interval"]
    s = setup(built, STAND, px_at(60))
    s.eframe()
    frames(s, interval + 9)                                          # a shot at active frame 30; 9 frames later the timer is 21
    s.add(0, w=[("enemy_state", 0, ls.STUNNED << 5, 1), ("enemy_hit", 0, 200, 1)])
    stun = frames(s, 199)
    mark = len(s.steps)
    after = frames(s, 4 * interval)
    r = play(built, s.steps)
    assert all(r[k]["enemy_atimer"][0] == 21 and not any(sl["age"] <= 1 for sl in live(r[k])) for k in stun)
    t = shots(r, after, interval)
    assert len(t) >= 3 and t[0] >= 20 and all(b - a == interval for a, b in zip(t, t[1:])), t


@emulator
@pytest.mark.parametrize("lc", [ls.SPAWNING, ls.DYING, ls.KNOCKED_BACK])
def test_no_shot_while_spawning_dying_or_knocked_back(built, lc):
    s = setup(built, STAND, px_at(60))
    s.add(0, w=[("enemy_state", 0, lc << 5, 1), ("enemy_timer", 0, 100, 1), ("enemy_hit", 0, 100, 1), ("enemy_atimer", 0, 0, 1)])
    ks = frames(s, 40)
    r = play(built, s.steps)
    assert all(not live(r[k]) for k in ks)


@emulator
def test_the_projectile_hurts_the_player_with_the_weapon_damage_of_the_row(built):
    s = setup(built, STAND, px_at(60))
    ks = s.eframe(120)
    r = play(built, s.steps)
    hp = [r[k]["ph_health"] for k in ks]
    assert hp[0] == HEALTH0 and min(hp) == HEALTH0 - GUN_DAMAGE == HEALTH0 - ENEMIES["zapper"]["weapon"]["damage"], hp


@emulator
def test_cycles_of_enemy_frame_with_5_shooters_are_measured(built):
    """Figures in docs/maintainer-notes/task-10/10.2-tables.md, "10.3 cycles". The largest of 40 timed calls (an NMI inside one is not timed: 0), with the probe's banked call. Five standing Shooters (zapper) in range of the
    Player with the timer running, with n of them firing (timer 0; each new Enemy projectile is also updated), and out of range."""
    res = {}
    cases = [("5 in range, timer running", px_at(40), 0), ("5 out of range, timer 0", px_at(6 * 16 + 40), 5)] + [(f"5 in range, {n} firing", px_at(40), n) for n in range(1, 6)]
    for name, px, firing in cases:
        s = setup(built, STAND, px)
        for _ in range(4):
            s.add(27, STAND, 0, w=[("cp_x", 0, GX, 2), ("cp_y", 0, GY, 2)])
        s.eframe()
        ks = []
        for n in range(GRACE + 40):                                  # the Spawn_Grace of the default (25 frames, R29.1, R29.32) runs out first: the timed frames are the ones in which a Shooter can fire
            s.add(0, w=[("enemy_atimer", i, 0 if i < firing else 200, 1) for i in range(5)] + [("proj_kind", j, 0, 1) for j in range(FIRST, SLOTS)] + [("ph_inv", 0, 99, 1)])
            k = s.eframe()[0]
            if n >= GRACE:
                ks.append(k)
        r = play(built, s.steps)
        res[name] = (max(r[k]["cycles"] for k in ks), sum(bool(live(r[k])) for k in ks))
    print("Shooter enemy_frame cycles (largest, frames with a live projectile):", res)
    assert all(v[0] > 0 for k, v in res.items() if "4 firing" not in k and "5 firing" not in k)    # 4 or 5 shots in one frame take more than a frame: no timed call
    assert res["5 in range, 1 firing"][1] > 30
@emulator
def test_five_shooters_spawned_together_fire_staggered_by_pool_index_and_the_worst_frame_is_measured(built):
    """The first timer is the fire interval plus 7 frames a pool index: no two of the 5 fire on one frame, each fires its first shot at interval + 7 * index frames after the spawn, and the spacing of
    any one Shooter's shots stays the fire interval. The largest timed frame over 3 intervals is printed (docs/maintainer-notes/task-10/10.2-tables.md, "10.3 cycles")."""
    interval = SPEC[STAND]["fire_interval"]
    s = setup(built, STAND, px_at(40))
    for _ in range(4):
        s.add(27, STAND, 0, w=[("cp_x", 0, GX, 2), ("cp_y", 0, GY, 2)])
    s.eframe()
    n = 3 * interval + 40
    ks = []
    for _ in range(n):                                               # the Enemy slots are freed before each frame: the cap of 4 (R27.2) would skip the fifth Shooter's shot while 4 are flying
        s.add(0, w=[("ph_inv", 0, 99, 1)] + [("proj_kind", j, 0, 1) for j in range(FIRST, SLOTS)])
        ks.append(s.eframe()[0])
    r = play(built, s.steps)
    fired = [[f for f, k in enumerate(ks) if f and r[k]["enemy_atimer"][i] == interval and r[ks[f - 1]]["enemy_atimer"][i] != interval + 1] for i in range(5)]   # a reload, not the countdown passing the interval
    per_frame = [sum(f in t for t in fired) for f in range(n)]
    assert max(per_frame) <= 1, per_frame
    for i, t in enumerate(fired):
        assert t and t[0] <= interval + 7 * i, (i, t)
        assert t[0] >= interval + 7 * i - 2, (i, t)
        assert all(b - a >= interval for a, b in zip(t, t[1:])), (i, t)
    print("5 staggered Shooters, worst timed enemy_frame over", n, "frames:", max(r[k]["cycles"] for k in ks), "first shots", [t[0] for t in fired])

"""Task 10.8a engine fix list item 15: Spawn_Grace (R29.1, R29.3, R29.32, R25.8; decision 42 of docs/spec-proposals/combat-10-7.md; design 5.6 Spawning item 5).
The ROM is the combat test ROM of games/combat_probe (probe ops: 26 enemy_pool_init, 27 enemy_spawn, 28 enemy_frame, 38 open Room cp_a, 39 spawn_frame(margin cp_a, max cp_b); the view is rl_type, cam_x and
vcam_y, written by the script). Variants of the probe project are built from copies of it: `g100` (physics.yaml spawn_grace 100), `g0` (spawn_grace 0, the behavior before item 15) and `override` (the Enemy
`zapper` has spawn_grace 40 and the Enemy `gunner` has 0). The default is 25 frames (the probe's physics.yaml names none).
Frame numbers: the entry of the pool is spawned by the probe, then enemy_frame number 1 is the spawning frame (no Archetype update) and number k above 1 is the (k - 1)th active frame. The counter
goes down by 1 on every frame of the Enemy from the first frame inside the Camera_View (spawning frame included); an attack is allowed on the frame whose Archetype update sees the counter at 0, so with a
grace of G frames the first attack is on enemy_frame G + 1. A Shooter's own fire timer starts at the fire interval at the spawn and counts in the active frames, so its first shot is on enemy_frame
max(G, interval) + 1 (the later of the two). Long tests: none (every script is a few hundred probe steps).
Not covered: melee (R24.16) and the Turret (R25.31) have no code until tasks 17.2 and 17.1; custom Archetypes (`enemy_grace_over`) until task 17.7."""
from __future__ import annotations
import shutil
import pytest
import test_combat as tc
import test_enemy_proj as tp
from harness import run_rom
from test_combat import emulator
from test_enemy import DEF
from test_enemy_proj import built, FIRST   # noqa: F401  (built: the default probe, 5 Enemies, no spawn_grace in its physics.yaml)
from test_enemy_shooter import GUN, STAND, SPEC, FLOOR, GX, GY, PLY, HERO, setup, px_at, frames, shots, live
DEFAULT = 25
EF_GRACE = 0x20
EXTRA = [("enemy_grace", 0, 5), ("enemy_xl", 0, 5), ("enemy_xf", 0, 5), ("enemy_xyhi", 0, 5), ("enemy_yl", 0, 5), ("enemy_health", 0, 5), ("enemy_def", 0, 5)]
OP_ROOM_OPEN, OP_SPAWN = 38, 39
HORIZ, VERT, NONSCROLL = 1, 2, 0
def play(b, steps, timeout_s=200):
    keep = tp.READS
    tp.READS = keep + EXTRA                                          # restored below: test_enemy_proj keeps its own list
    try:
        tc.Script.sym = b.sym
        result = run_rom(b.rom, b.sym, tp.lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
        assert result.ok, (result.failed, result.output[-800:])
        return tp.parse(result.info["records"])
    finally:
        tp.READS = keep
def variant(tmp_path_factory, name, physics="", zapper="", gunner=""):
    """The probe project with 5 Enemies and the given extra physics.yaml text and extra fields on the Enemies zapper and gunner, built as a combat ROM."""
    root = tmp_path_factory.mktemp(name)
    project = root / "combat_probe"
    shutil.copytree(tc.PROJECT, project)
    with (project / "config" / "physics.yaml").open("a") as f:
        f.write(f"\nmax_active_enemies: 5\n{physics}\n")
    path = project / "config" / "enemies.yaml"
    text = path.read_text()
    for enemy, extra in (("zapper", zapper), ("gunner", gunner)):
        if extra:
            assert f"name: {enemy}," in text
            text = text.replace(f"name: {enemy},", f"name: {enemy}, {extra},", 1)
    path.write_text(text)
    b = tc.Built(root, project)
    tc.Script.sym = b.sym
    return b
@pytest.fixture(scope="module")
def g100(tmp_path_factory):
    return variant(tmp_path_factory, "g100", "spawn_grace: 100")
@pytest.fixture(scope="module")
def g0(tmp_path_factory):
    return variant(tmp_path_factory, "g0", "spawn_grace: 0")
@pytest.fixture(scope="module")
def override(tmp_path_factory):
    return variant(tmp_path_factory, "override", zapper="spawn_grace: 40", gunner="spawn_grace: 0")
def table_prg(b, name):
    return b.table_prg - (b.sym["enemy_table"] - 0xC000) + (b.sym[name] - 0xC000)
def grace_table(b):
    rom = b.rom.read_bytes()
    at = 16 + table_prg(b, "enemy_grace_table")
    return list(rom[at:at + len(tp.ENEMIES)])
def view(s, rtype, cx=0, cy=0):
    return s.add(0, w=[("rl_type", 0, rtype, 1), ("cam_x", 0, cx, 2), ("vcam_y", 0, cy, 2)])
def run_shooter(b, d, forced_zero, n, rtype=NONSCROLL):
    """A Shooter in range of the Player, view rtype at the origin, optionally with its fire timer forced to 0 after the spawn; the spawning frame, then n frames. Returns the records and the frame list."""
    s = setup(b, d, px_at(40))
    view(s, rtype)
    if forced_zero:
        s.add(0, w=[("enemy_atimer", 0, 0, 1)])
    s.eframe()
    ks = frames(s, n)
    return play(b, s.steps), ks
# ------------------------------------------------------------------------------------------------ the table and the counter at the spawn (R29.1, R29.32)
@emulator
def test_the_grace_table_of_the_rom_is_25_for_every_enemy_by_default_and_follows_physics_yaml_and_the_enemys_own_value(built, g100, g0, override):
    n = len(tp.ENEMIES)
    assert grace_table(built) == [DEFAULT] * n and grace_table(g100) == [100] * n and grace_table(g0) == [0] * n
    want = [DEFAULT] * n
    want[DEF["zapper"]], want[DEF["gunner"]] = 40, 0
    assert grace_table(override) == want
@emulator
@pytest.mark.parametrize("name,d,want", [("built", STAND, DEFAULT), ("g100", STAND, 100), ("g0", STAND, 0), ("override", STAND, 40), ("override", GUN, 0), ("override", DEF["walker"], DEFAULT)])
def test_a_spawned_enemy_gets_its_grace_counter_and_nothing_counts_before_the_first_frame(request, name, d, want):
    b = request.getfixturevalue(name)
    s = setup(b, d, px_at(40))
    k = s.add(0)                                                     # the record after the spawn, before any enemy_frame
    r = play(b, s.steps)
    assert r[k]["enemy_grace"][0] == want and r[k]["enemy_flags"][0] & EF_GRACE == 0
# ------------------------------------------------------------------------------------------------ the counter starts on the first frame inside the Camera_View (R29.32)
@emulator
@pytest.mark.parametrize("rtype,hidden,shown", [(HORIZ, dict(cx=400), dict(cx=0)), (VERT, dict(cy=400), dict(cy=0))], ids=["horizontal", "vertical"])
def test_the_grace_counts_only_from_the_first_frame_inside_the_view_and_the_first_shot_is_26_visible_frames_later(built, rtype, hidden, shown):
    """The Shooter (zapper, interval 30) stands outside the view for 60 frames: its fire timer runs out, its grace stays 25 and the counter has not started. When the view reaches it (a view that scrolls to
    an Enemy is the same as an Enemy that walks into the view) the counter goes 24, 23 ... 0 on the next 25 frames and the shot comes on the 26th visible frame, then every 30 frames."""
    interval = SPEC[STAND]["fire_interval"]
    s = setup(built, STAND, px_at(40))
    view(s, rtype, **hidden)
    s.eframe()
    away = frames(s, 60)
    view(s, rtype, **shown)
    seen = frames(s, 70)
    r = play(built, s.steps)
    assert all(r[k]["enemy_grace"][0] == DEFAULT and r[k]["enemy_flags"][0] & EF_GRACE == 0 and not live(r[k]) for k in away)
    assert r[away[-1]]["enemy_atimer"][0] == 0                       # the fire interval is long over: only the grace holds the shot back
    assert [r[k]["enemy_grace"][0] for k in seen[:27]] == [DEFAULT - j for j in range(1, DEFAULT + 1)] + [0, 0]
    assert all(r[k]["enemy_flags"][0] & EF_GRACE for k in seen[:DEFAULT])
    t = shots(r, seen, interval)
    assert t == [DEFAULT, DEFAULT + interval], t                     # index 25 is the 26th visible frame: no shot on the 25 frames before it
@emulator
def test_an_enemy_that_flies_into_the_view_starts_its_grace_on_the_first_frame_inside(built):
    """A Sine_Flyer (bat, 1.5 px a frame, toward the Player's side) is placed left of the view (the view is cam_x 100 to 355) and flies right into it: the counter stays 25 while its origin is at x below
    100 and goes down by 1 on each frame from the first frame with the origin at x 100 or more. (A walker cannot come in from beyond x 256: the probe's Room is 16 Metatiles wide and the end of the
    world stops an Enemy, so the view is the one that is moved.)"""
    s = tp.S()
    s.start(built, FLOOR, px=200, py=PLY)
    s.enemy(DEF["bat"], 40, 40)
    view(s, HORIZ, 100)
    s.eframe()
    ks = frames(s, 90)
    r = play(built, s.steps)
    xs = [r[k]["enemy_xl"][0] | (r[k]["enemy_xyhi"][0] & 15) << 8 for k in ks]
    gs = [r[k]["enemy_grace"][0] for k in ks]
    inside = [n for n, x in enumerate(xs) if x >= 100]
    assert inside and inside[0] > 10 and xs[0] < 100                  # it started outside and came in
    n0 = inside[0]
    assert all(g == DEFAULT for g in gs[:n0]) and all(not r[k]["enemy_flags"][0] & EF_GRACE for k in ks[:n0])
    assert n0 + DEFAULT <= len(xs) and all(x >= 100 for x in xs[n0:])
    assert gs[n0:n0 + DEFAULT] == [DEFAULT - j for j in range(1, DEFAULT + 1)]
@emulator
def test_in_a_non_scrolling_room_the_counter_starts_on_the_first_frame_with_the_enemy_on_screen(built):
    r, ks = run_shooter(built, STAND, False, 3)
    assert [r[k]["enemy_grace"][0] for k in ks] == [DEFAULT - 1 - j for j in range(1, 4)] and r[ks[0]]["enemy_flags"][0] & EF_GRACE
# ------------------------------------------------------------------------------------------------ the Shooter fires at the later of the grace and the fire interval (R25.8, R29.32)
CASES = [("built", STAND, False, 29), ("built", STAND, True, DEFAULT - 1), ("built", GUN, False, 44), ("built", GUN, True, DEFAULT - 1),
         ("g100", STAND, False, 99), ("g100", STAND, True, 99), ("g100", GUN, False, 99), ("g100", GUN, True, 99),
         ("g0", STAND, False, 29), ("g0", STAND, True, 0), ("g0", GUN, False, 44), ("g0", GUN, True, 0),
         ("override", STAND, False, 39), ("override", STAND, True, 39), ("override", GUN, False, 44), ("override", GUN, True, 0)]
@emulator
@pytest.mark.parametrize("name,d,forced_zero,first", CASES, ids=[f"{n}-{'zapper' if d == STAND else 'gunner'}-{'timer0' if z else 'natural'}" for n, d, z, f in CASES])
def test_a_shooter_fires_no_shot_before_the_later_of_the_grace_and_the_fire_interval_and_fires_after(request, name, d, forced_zero, first):
    """`first` is the index (0 = enemy_frame 2) of the frame of the first shot: max(G, interval) - 1 with the fire timer at the interval from the spawn, G - 1 (0 for G = 0) with the timer forced to 0 right
    after the spawn. The shots after it are `interval` frames apart (R25.8: the timer is reloaded by each shot)."""
    b = request.getfixturevalue(name)
    interval = SPEC[d]["fire_interval"]
    r, ks = run_shooter(b, d, forced_zero, 220)
    t = shots(r, ks, interval)
    assert t[:1] == [first], (t, first)
    assert all(not live(r[k]) for k in ks[:first])                   # no projectile at all before it
    assert len(t) >= 2 and t[1] == first + interval and t[1] > first, t
@emulator
def test_a_patrolling_shooter_waits_for_its_grace_too_and_walks_meanwhile(built):
    """The gunner walks (patrol) during its grace; with its timer forced to 0 it fires on the frame after the grace and not before."""
    r, ks = run_shooter(built, GUN, True, 60)
    xs = [r[k]["enemy_xl"][0] for k in ks]
    assert xs[0] != xs[DEFAULT - 1] and shots(r, ks, SPEC[GUN]["fire_interval"])[0] == DEFAULT - 1
# ------------------------------------------------------------------------------------------------ movement, damage taken and contact damage are unchanged (R29.32)
def script_walker(b, with_hit=False, contact=False):
    """A grunt (Patrol, contact damage 2) for 30 frames; optionally hit by a Pistol shot's damage on frame 5, optionally with the Player's hitbox over the Enemy's hitbox (the Enemy faces left: its box is x - 6 to x - 3). Returns (records, frames)."""
    s = tp.S()
    s.start(b, FLOOR, px=GX - 14 if contact else 200, py=PLY)
    s.enemy(DEF["grunt"], GX, GY, left=True)
    view(s, NONSCROLL)
    ks = []
    for n in range(30):
        if not contact:
            s.add(0, w=[("ph_inv", 0, 99, 1)])
        if with_hit and n == 5:
            s.apply(0, tc.PISTOL, 0)
        ks.append(s.eframe()[0])
    return play(b, s.steps), ks
@emulator
def test_movement_during_the_grace_is_the_same_as_with_no_grace(built, g0):
    a, ka = script_walker(built)
    z, kz = script_walker(g0)
    pos = lambda r, ks: [(r[k]["enemy_xl"][0], r[k]["enemy_xf"][0], r[k]["enemy_yl"][0]) for k in ks]       # noqa: E731
    assert pos(a, ka) == pos(z, kz)
    assert pos(a, ka)[0][0] - pos(a, ka)[20][0] >= 15                  # it walks 1 px a frame during the 25 frames of grace
    assert a[ka[20]]["enemy_grace"][0] > 0 and z[kz[20]]["enemy_grace"][0] == 0
@emulator
def test_damage_taken_during_the_grace_is_the_same_as_with_no_grace(built, g0):
    a, ka = script_walker(built, with_hit=True)
    z, kz = script_walker(g0, with_hit=True)
    health = lambda r, ks: [(r[k]["enemy_health"][0], r[k]["enemy_state"][0] >> 5) for k in ks]            # noqa: E731
    assert health(a, ka) == health(z, kz)
    assert a[ka[6]]["enemy_health"][0] < tp.ENEMIES["grunt"]["health"] and a[ka[6]]["enemy_grace"][0] > 0          # hit on frame 5, inside the grace
@emulator
def test_contact_damage_during_the_grace_is_the_same_as_with_no_grace(built, g0):
    a, ka = script_walker(built, contact=True)
    z, kz = script_walker(g0, contact=True)
    hp = lambda r, ks: [r[k]["ph_health"] for k in ks]                                                    # noqa: E731
    assert hp(a, ka) == hp(z, kz)
    assert min(hp(a, ka)) == tp.HEALTH0 - tp.ENEMIES["grunt"]["contact_damage"]
    assert a[ka[1]]["enemy_grace"][0] > 0                              # the contact damage was taken inside the grace
# ------------------------------------------------------------------------------------------------ the entry wave counts from the first gameplay frame (R29.32, R29.31)
def wave_script(b, room, rtype, cx, cy, frames_n):
    s = tp.S()
    s.add(26)
    s.add(OP_ROOM_OPEN, room, w=[("rl_type", 0, rtype, 1), ("cam_x", 0, cx, 2), ("vcam_y", 0, cy, 2)])
    calls = [s.add(OP_SPAWN, 2, 255) for _ in range(3)]               # the entry wave: spawn_frame with 255 until a call spawns none (rload.c room_enter_enemies)
    s.add(0, w=[("ph_inv", 0, 99, 1)])
    ks = [s.eframe()[0] for _ in range(frames_n)]
    return s, calls, ks
def in_view(rtype, cx, cy, x, y):
    if rtype == HORIZ:
        return 0 <= x - cx <= 255
    if rtype == VERT:
        return 0 <= y - cy <= 207
    return x <= 255 and y <= 207
@emulator
@pytest.mark.parametrize("room,rtype,cx,cy,hidden_expected", [(0, HORIZ, 0, 0, False), (0, HORIZ, 64, 0, True), (1, VERT, 0, 0, False), (2, NONSCROLL, 0, 0, False)],
                         ids=["start-cam0", "start-cam64-one-spawned-just-outside", "climb", "hub"])
def test_entry_wave_enemies_on_screen_count_from_the_first_gameplay_frame_and_the_others_when_they_come_into_view(built, room, rtype, cx, cy, hidden_expected):
    s, calls, ks = wave_script(built, room, rtype, cx, cy, 40)
    r = play(built, s.steps)
    assert r[calls[-1]]["cp_r"] == 0                                  # the wave is over
    pool = [e for e in range(5) if r[ks[0]]["enemy_state"][e]]
    assert pool
    visible_first = False
    outside_first = False
    for e in pool:
        g, latched = DEFAULT, False
        for n, k in enumerate(ks):
            x = r[k]["enemy_xl"][e] | (r[k]["enemy_xyhi"][e] & 15) << 8
            y = r[k]["enemy_yl"][e] | (r[k]["enemy_xyhi"][e] >> 4) << 8
            latched = latched or in_view(rtype, cx, cy, x, y)
            if latched and g:
                g -= 1
            assert r[k]["enemy_grace"][e] == g, (e, n, x, y, g)
            assert bool(r[k]["enemy_flags"][e] & EF_GRACE) == latched, (e, n)
            if n == 0:
                visible_first |= latched
                outside_first |= not latched
    assert visible_first                                              # an Enemy on screen had counted by the end of the first gameplay frame
    assert outside_first == hidden_expected
@emulator
def test_the_entry_wave_enemy_on_screen_has_24_left_after_the_first_gameplay_frame(built):
    s, calls, ks = wave_script(built, 2, NONSCROLL, 0, 0, 2)          # the hub: every placement is on screen
    r = play(built, s.steps)
    assert all(r[calls[0]]["enemy_grace"][e] == DEFAULT for e in range(5))      # spawned in the Room load: nothing has counted yet
    assert [r[ks[0]]["enemy_grace"][e] for e in range(5)] == [DEFAULT - 1] * 5
    assert [r[ks[1]]["enemy_grace"][e] for e in range(5)] == [DEFAULT - 2] * 5

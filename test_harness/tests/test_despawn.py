"""Task 10.4 part D: the despawn test, the defeat memory and the re-arm (engine/src/spawn.s `spawn_despawn`; R29.9 to R29.12, R29.19, R29.30, R36.16; design 5.6 step 6).
The ROM is the combat test ROM of games/combat_probe. The probe reaches spawn_despawn through op 39 with Max_Spawns_Per_Frame 0 (spawn_frame jumps to it; a game never passes 0): cp_a is the
Despawn_Margin in Metatiles. The model (class DModel) is the requirements in Python: an Enemy farther from the view than the margin despawns (a Minion, placement 0xFF, never); a queued placement
farther than the margin leaves the queue and is armed; a disarmed placement farther than the margin is armed unless it is queued or a live Enemy owns it. The Enemy's own position is its
placement's unless the script moves it (the probe has no movement). After every step the armed bytes, the queue and the pool of the ROM equal the model.
Long tests: none."""
from __future__ import annotations
import shutil
import pytest
import test_combat as tc
from test_combat import Step
from nesbuild.rooms import decode_room_blob
from test_spawn import (HORIZ, NONE, NONSCROLL, OP_ESPAWN, OP_POOL_INIT, OP_ROOM_OPEN, OP_SPAWN, POOL, START, HUB, Model, Run, built, distance, emulator, play)  # noqa: F401
from test_enemy import DEF
OP_FRAME = 23                                                                   # probe op 23: one frame of the main loop (wpn_frame, the press when bit 0 of b is set, swing_step, proj_update, proj_hit_targets)
SPAWN_M, DESPAWN_M = 2, 4                                                       # the defaults, in Metatiles
class DModel(Model):
    def __init__(self, *a):
        super().__init__(*a)
        self.pos = {}                                                           # entry -> (x, y) of an Enemy that is not at its placement
    def dist(self, x, y):
        return distance((0, x, y), self.rtype, self.camx, self.camy)
    def dframe(self, dm):
        lim, n = dm * 16, 0
        for e, v in enumerate(self.pool):
            if isinstance(v, int) and v != 99:
                x, y = self.pos.get(e) or self.pl[v][1:]
                if self.dist(x, y) > lim:
                    self.pool[e] = None
                    self.pos.pop(e, None)
                    n += 1
        for i, q in enumerate(self.queue):
            if q != NONE and self.dist(*self.pl[q][1:]) > lim:
                self.queue[i] = NONE
                self.armed[q] = True
        owned = {v for v in self.pool if isinstance(v, int) and v != 99}
        for k, p in enumerate(self.pl):
            if not self.armed[k] and k not in self.queue and k not in owned and self.dist(p[1], p[2]) > lim:
                self.armed[k] = True
        return n
class DRun(Run):
    def __init__(self, built, room, name, rtype, margin=SPAWN_M, maxsp=1):
        super().__init__(built, room, name, rtype, margin, maxsp)                    # task 10.8a: the entry wave is s.wave(), as the Room load runs it; the frames are the later frames
        self.model = DModel(self.pl, rtype, margin, maxsp)
        self.snap = {}                                                          # step -> the moved Enemies at that step
    def dframe(self, dm=DESPAWN_M):
        i = self.add(OP_SPAWN, dm, 0)
        n = self.model.dframe(dm)
        self.snap[i] = dict(self.model.pos)
        self.expect.append((i, n, list(self.model.queue), self.model.armed_byte(), list(self.model.pool)))
        return i
    def free(self, entry):
        self.model.pos.pop(entry, None)
        return super().free(entry)
    def wave(self):
        steps = super().wave()
        for i in steps:
            self.snap[i] = dict(self.model.pos)
        return steps
    def frame(self):
        i = super().frame()
        self.snap[i] = dict(self.model.pos)
        return i
    def move(self, entry, x, y=160):
        """Put the Enemy of `entry` at (x, y) (below 4096)."""
        self.model.pos[entry] = (x, y)
        return self.add(0, w=[("enemy_xl", entry, x & 255, 1), ("enemy_xyhi", entry, (x >> 8) | ((y >> 8) << 4), 1), ("enemy_yl", entry, y & 255, 1)])
    def run(self):
        r = play(self.b, self.steps)
        for i, n, queue, armed, pool in self.expect:
            assert r[i]["n"] == n, f"step {i}: count"
            assert r[i]["queue"] == queue, f"step {i}: queue"
            assert r[i]["armed"] == armed, f"step {i}: armed bits"
            owners = []
            for e in range(POOL):
                state, d, x, y, place, flags = r[i]["pool"][e]
                v = pool[e]
                if v is None:
                    assert state == 0, f"step {i}: entry {e} is free"
                elif v == 99:
                    assert state in (1, 2), f"step {i}: entry {e} (a Minion) is live"
                else:
                    moved = self.snap[i].get(e)
                    px, py = moved or self.pl[v][1:]
                    assert state in (1, 2) and (d, place) == (self.pl[v][0], v) and flags & 8, f"step {i}: entry {e} is placement {v}"
                    if not moved:
                        assert (x, y) == (px, py), f"step {i}: entry {e} is at the position of its placement"
                    owners.append(place)
            assert len(owners) == len(set(owners)), f"step {i}: a placement has two Enemies"
        return r
def settle(s, n=8):
    return [s.frame() for _ in range(n)]
@emulator
def test_defeat_and_stay_does_not_respawn_and_defeat_leave_return_gives_one_enemy_at_the_original_position(built):
    """P19 / R29.30. Camera 0: placements 0 to 2 (x 72, 120, 200) are on screen and spawn in the entry wave. Entry 0 holds placement 0 (x 72), which is defeated. It does not spawn again on screen;
    after the Player leaves (camera 1000, all armed again) and returns to camera 100 it is 28 pixels outside the view and inside the margin, so it spawns once at its original position, while 1 and 2
    (on screen) stay armed and do not spawn (task 10.8a)."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    s.wave()
    assert s.model.pool[:3] == [0, 1, 2]
    s.free(0)                                           # defeated
    stay = [s.frame() for _ in range(3)]
    for _ in range(3):
        s.dframe()
        stay.append(s.frame())
    s.cam(1000)                                         # leave: all of 0 to 2 are beyond 64 pixels
    s.dframe()
    assert s.model.armed[:3] == [True] * 3 and s.model.pool == [None] * POOL
    s.cam(100)                                          # return
    back = settle(s, 4)
    r = s.run()
    assert all(r[f]["n"] == 0 for f in stay), "defeat and stay: nothing spawned"
    assert [e[4] for e in r[stay[-1]]["pool"] if e[0]] == [1, 2]
    final = r[back[-1]]["pool"]
    assert sorted(e[4] for e in final if e[0]) == [0]
    assert {e[4]: (e[2], e[3]) for e in final if e[0]} == {0: (72, 160)}
@emulator
def test_an_enemy_beyond_the_despawn_margin_despawns_and_the_margins_have_hysteresis(built):
    """Placement 2 at x 200 is left of the view when the camera is at 200 + gap. Gap 48 is between the Spawn_Margin (32) and the Despawn_Margin (64): the Enemy stays and a free entry
    does not respawn; gap 64 stays (the test is above the margin); gap 65 despawns it and arms the placement; gap 48 does not respawn it (the Spawn_Margin is 32); gap 32 does."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    s.wave()
    for gap in (48, 60, 64, 48, 64, 65, 48, 60, 40, 33, 32):
        s.cam(200 + gap)
        s.dframe()
        s.frame()
    for _ in range(6):                                  # flicker: oscillate inside the band
        for gap in (40, 60):
            s.cam(200 + gap)
            s.dframe()
            s.frame()
    r = s.run()
    live = [sum(1 for e in r[i]["pool"] if e[0] and e[4] == 2) for i, *_ in s.expect]
    assert live[-24:] == [1] * 24, "inside the band the Enemy stays live: no spawn or despawn flicker"
    assert 0 in live and 1 in live, "it did despawn at gap 65 and spawn again at gap 32"
@emulator
def test_an_enemy_that_wanders_beyond_the_margin_despawns_but_its_placement_stays_disarmed(built):
    """R29.11: the placement is inside the Despawn_Margin, so it is not armed again and the entry stays free until the Player leaves and returns."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    s.wave()
    s.move(0, 2000)
    d = s.dframe()
    after = settle(s, 3)
    s.cam(1000)
    s.dframe()
    s.cam(100)                                          # back, with the placement 0 (x 72) 28 pixels outside the view; 1 and 2 are on screen and wait armed (task 10.8a)
    back = settle(s, 4)
    r = s.run()
    assert r[d]["n"] == 1 and r[d]["armed"][0] & 1 == 0
    assert all(r[f]["n"] == 0 for f in after)
    assert r[back[-1]]["armed"][0] & 7 == 6 and sorted(e[4] for e in r[back[-1]]["pool"] if e[0]) == [0]
@emulator
def test_a_queued_entry_that_leaves_the_despawn_margin_is_dropped_and_armed(built):
    """Camera 200, margin 8, the entry wave already run: three probe Enemies (placement 0xFF, exempt from despawn) leave two free entries for the three placements outside the view and inside the
    margin (5, 1, 0). Two spawn and one waits in the queue. At camera 3000 the despawn test drops the queued placement (R29.19), despawns the two and arms every bit."""
    s = DRun(built, START, "start", HORIZ, 8, 1)
    s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 3000, 2), ("cp_y", 0, 160, 2)])
    s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 3000, 2), ("cp_y", 0, 160, 2)])
    s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 3000, 2), ("cp_y", 0, 160, 2)])
    s.add(0, w=[("enemy_place", 0, 0xFF, 1), ("enemy_place", 1, 0xFF, 1), ("enemy_place", 2, 0xFF, 1)])
    s.model.pool[:3] = [99, 99, 99]
    s.cam(200)
    f = settle(s, 7)
    assert s.model.queue.count(NONE) == 7
    s.dframe(16)                                        # a margin of 256 pixels: nothing changes
    s.cam(3000)
    d = s.dframe()
    r = s.run()
    assert r[f[-1]]["queue"] != [NONE] * 8
    assert r[d]["n"] == 2 and r[d]["queue"] == [NONE] * 8 and r[d]["armed"][0] == 0xFF
@emulator
def test_a_minion_with_placement_ff_is_exempt_from_despawn_and_from_placement_memory(built):
    s = DRun(built, START, "start", HORIZ)
    s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 3000, 2), ("cp_y", 0, 160, 2)])
    s.add(0, w=[("enemy_place", 0, 0xFF, 1)])
    s.model.pool[0] = 99
    s.cam(0)
    a = s.dframe()
    s.cam(1000)
    b = s.dframe()
    r = s.run()
    for i in (a, b):
        assert r[i]["n"] == 0 and r[i]["pool"][0][0] in (1, 2) and r[i]["armed"][0] == 0xFF
@emulator
def test_a_placement_is_never_owned_by_two_enemies(built):
    """Placement 0's Enemy is far from its placement (at x 2000) and the camera is there: the placement is beyond the Despawn_Margin but the live Enemy owns it, so it stays disarmed and nothing
    spawns a second one. After the defeat the next despawn test arms it."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    s.wave()
    s.move(0, 2000)
    s.model.pool[1] = s.model.pool[2] = None
    s.add(0, w=[("enemy_state", 1, 0, 1), ("enemy_state", 2, 0, 1)])
    s.cam(1900)
    a = [s.dframe() for _ in range(2)]
    run = settle(s, 3)
    s.free(0)
    b = s.dframe()
    r = s.run()
    assert all(r[i]["armed"][0] & 1 == 0 for i in a) and all(r[i]["n"] == 0 for i in run)
    assert r[b]["armed"][0] & 1 == 1
@emulator
def test_a_non_scrolling_room_despawns_on_both_axes(built):
    s = DRun(built, HUB, "hub", NONSCROLL, 2, 4)
    s.wave()
    s.move(0, 60, 400)                                  # 193 below the Room: beyond 64
    d = s.dframe()
    r = s.run()
    assert r[d]["n"] == 1 and r[d]["pool"][0][0] == 0
@emulator
def test_cycles_of_the_despawn_check_with_5_enemies_are_measured(built):
    """Largest of 6 timed calls (the banked call of the probe included). Room start, 5 Enemies live, Despawn_Margin 4."""
    best = {}
    s = DRun(built, START, "start", HORIZ, 8, 1)
    s.cam(200)
    settle(s, 6)
    steady = [s.dframe() for _ in range(6)]
    s.cam(3000)
    gone = s.dframe()
    after = [s.dframe() for _ in range(2)]
    r = s.run()
    best["5 Enemies live, nothing to do, steady"] = max(r[i]["cycles"] for i in steady)
    best["5 despawn at once and 6 placements are armed again"] = r[gone]["cycles"]
    best["nothing live, all armed (the scan skips full bytes), steady"] = max(r[i]["cycles"] for i in after)
    print("DESPAWN CYCLES", best)
    assert best["5 Enemies live, nothing to do, steady"] > 0
@emulator
@pytest.mark.parametrize("rtype, room, name, cams", [(HORIZ, START, "start", (0, 40, 130, 200, 260, 330, 1000, 3000, 150, 0))])
def test_despawn_and_rearm_equal_the_model_over_enemies_near_and_far_and_defeated_placements(built, rtype, room, name, cams):
    """A mix: Enemies live near the view and (moved) far from it, defeated placements (freed entries), a Despawn_Margin of 1, 2, 4 and 8 Metatiles, and a camera that goes out and back. After every
    despawn step the count, the queue, the armed bytes and the pool of the ROM equal the model (DRun.run)."""
    s = DRun(built, room, name, rtype, 8, 1)
    s.cam(200)
    settle(s, 6)
    s.free(1)                                           # a defeated placement: the entry is free, the placement stays disarmed
    s.move(0, 2000)                                     # a live Enemy far from its placement
    for k, cam in enumerate(cams):
        s.cam(cam)
        s.dframe((1, 2, 4, 8)[k % 4])
        s.frame()
        s.dframe()
    s.cam(3000)
    s.dframe(1)
    r = s.run()
    assert sum(r[i]["n"] for i, *_ in s.expect) >= 2, "Enemies despawned in the run"
# ------------------------------------------------------------------------------------------------ task 10.8: every Max_Active_Enemies, not only 5
@pytest.fixture(scope="module", params=[3, 4, 5], ids=lambda n: f"pool{n}")
def sized(request, tmp_path_factory):
    """The combat probe built with Max_Active_Enemies = request.param (a copy of games/combat_probe whose physics.yaml sets it)."""
    n = request.param
    root = tmp_path_factory.mktemp(f"pool{n}")
    project = root / "combat_probe"
    shutil.copytree(tc.PROJECT, project)
    with (project / "config" / "physics.yaml").open("a") as f:
        f.write(f"\nmax_active_enemies: {n}\n")
    b = tc.Built(root, project)
    b.pool = n
    b.placements = {"start": decode_room_blob((b.out / "data" / "room_start.bin").read_bytes())["placements"]}
    return b
@emulator
def test_no_placement_is_owned_twice_and_a_swing_leaves_the_pool_arrays_alone_for_pool_sizes_3_4_5(sized):
    """The combat loops once ran over the 5 entries of the Reference_Game whatever the pool size (combat.s TGT_COUNT = 5): with Max_Active_Enemies 3 or 4 a Swing cleared EF_SWUNG of the entries
    past the pool, which are the first bytes of the next array (enemy_flags[n] is enemy_place[0]), and a live Enemy lost bits of its placement index, so that two Enemies owned one placement
    (the arena fight, task 10.8). Room start (8 placements, Horizontal_Scrolling) is spawned by the entry wave into a pool of n entries (the rest is disarmed), the Player swings the short_blade for 14 frames,
    the camera leaves (the Enemies despawn, the placements arm again) and returns (they spawn again). After every step: the live entries own distinct placements below the placement count,
    no queued placement is owned, and during the swing the placement and EF_PLACED bytes of the entries do not change (they are set to values with bit 2 set, the bit that EF_SWUNG clears)."""
    n, pl = sized.pool, sized.placements["start"]
    steps = [Step(OP_POOL_INIT), Step(OP_ROOM_OPEN, START, w=[("rl_type", 0, HORIZ, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)])]
    steps += [Step(OP_SPAWN, 8, 255) for _ in range(2)]                                  # the entry wave of the Room load (task 10.8a): one pass, a second call that spawns none
    steps += [Step(OP_SPAWN, 8, 1) for _ in range(8)]
    canary = len(steps)
    steps.append(Step(0, w=[("enemy_place", i, 0x14 + i, 1) for i in range(n)]))        # bit 2 set in every entry: the bit EF_SWUNG (4) clears
    steps.append(Step(tc.OP_NEW, tc.BLADE, w=[("ph_state", 0, tc.GROUNDED, 1), ("ph_flags", 0, 0, 1), ("ability_mask", 0, 0, 2)]))
    swing = [len(steps) + k for k in range(14)]
    steps += [Step(OP_FRAME, 0, 1 if k == 0 else 0) for k in range(14)]
    steps.append(Step(0, w=[("cam_x", 0, 3000, 2)]))
    steps += [Step(OP_SPAWN, 4, 0) for _ in range(2)]                                    # spawn_despawn
    back = len(steps)
    steps.append(Step(0, w=[("cam_x", 0, 0, 2)]))
    steps += [Step(OP_SPAWN, 8, 1) for _ in range(12)]
    r = play(sized, steps)
    live_seen = 0
    for i, row in enumerate(r):
        live = [(e, row["pool"][e]) for e in range(n) if row["pool"][e][0] != 0]
        live_seen += len(live)
        if canary <= i < back:
            continue                                                                     # the canary values are not placements
        owners = [p[4] for _, p in live]
        assert len(owners) == len(set(owners)), f"step {i}: a placement has two Enemies {owners}"
        assert all(o < len(pl) for o in owners), f"step {i}: placement index out of range {owners}"
        assert all(p[5] & 8 for _, p in live), f"step {i}: EF_PLACED"
        assert not set(owners) & {q for q in row["queue"] if q != NONE}, f"step {i}: a queued placement is owned"
    assert live_seen > 0 and max(sum(1 for e in range(n) if r[k]["pool"][e][0]) for k in range(len(r))) >= min(n, 4)
    for k in swing:
        for e in range(n):
            if r[k]["pool"][e][0]:
                assert r[k]["pool"][e][4] == 0x14 + e, f"step {k}: the placement of entry {e} changed to {r[k]['pool'][e][4]:#x}"

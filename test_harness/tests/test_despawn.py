"""Task 10.4 part D: the despawn test, the defeat memory and the re-arm (engine/src/spawn.s `spawn_despawn`; R29.9 to R29.12, R29.19, R29.30, R36.16; design 5.6 step 6).
The ROM is the combat test ROM of games/combat_probe. The probe reaches spawn_despawn through op 39 with Max_Spawns_Per_Frame 0 (spawn_frame jumps to it; a game never passes 0): cp_a is the
Despawn_Margin in Metatiles. The model (class DModel) is the requirements in Python: an Enemy farther from the view than the margin despawns (a Minion, placement 0xFF, never); a queued placement
farther than the margin leaves the queue and is armed; a disarmed placement farther than the margin is armed unless it is queued or a live Enemy owns it. The Enemy's own position is its
placement's unless the script moves it (the probe has no movement). After every step the armed bytes, the queue and the pool of the ROM equal the model.
Long tests: none."""
from __future__ import annotations
import pytest
from test_spawn import (HORIZ, NONE, NONSCROLL, OP_ESPAWN, OP_POOL_INIT, OP_ROOM_OPEN, OP_SPAWN, POOL, START, HUB, Model, Run, built, distance, emulator, play)  # noqa: F401
from test_enemy import DEF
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
        super().__init__(built, room, name, rtype, margin, maxsp)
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
    """P19 / R29.30. Camera 0: placements 0 to 2 (x 72, 120, 200) are inside the Spawn_Margin. Entry 1 holds placement 1."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    settle(s, 4)
    assert s.model.pool[:3] == [0, 1, 2]
    s.free(1)                                           # defeated
    stay = [s.frame() for _ in range(3)]
    for _ in range(3):
        s.dframe()
        stay.append(s.frame())
    s.cam(1000)                                         # leave: all of 0 to 2 are beyond 64 pixels
    s.dframe()
    assert s.model.armed[:3] == [True] * 3 and s.model.pool == [None] * POOL
    s.cam(0)                                            # return
    back = settle(s, 4)
    r = s.run()
    assert all(r[f]["n"] == 0 for f in stay), "defeat and stay: nothing spawned"
    assert [e[4] for e in r[stay[-1]]["pool"] if e[0]] == [0, 2]
    final = r[back[-1]]["pool"]
    assert sorted(e[4] for e in final if e[0]) == [0, 1, 2]
    assert {e[4]: (e[2], e[3]) for e in final if e[0]} == {0: (72, 160), 1: (120, 96), 2: (200, 160)}
@emulator
def test_an_enemy_beyond_the_despawn_margin_despawns_and_the_margins_have_hysteresis(built):
    """Placement 2 at x 200 is left of the view when the camera is at 200 + gap. Gap 48 is between the Spawn_Margin (32) and the Despawn_Margin (64): the Enemy stays and a free entry
    does not respawn; gap 64 stays (the test is above the margin); gap 65 despawns it and arms the placement; gap 48 does not respawn it (the Spawn_Margin is 32); gap 32 does."""
    s = DRun(built, START, "start", HORIZ)
    s.cam(0)
    settle(s, 4)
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
    settle(s, 3)
    s.move(0, 2000)
    d = s.dframe()
    after = settle(s, 3)
    s.cam(1000)
    s.dframe()
    s.cam(0)
    back = settle(s, 4)
    r = s.run()
    assert r[d]["n"] == 1 and r[d]["armed"][0] & 1 == 0
    assert all(r[f]["n"] == 0 for f in after)
    assert r[back[-1]]["armed"][0] & 7 == 0 and sorted(e[4] for e in r[back[-1]]["pool"] if e[0]) == [0, 1, 2]
@emulator
def test_a_queued_entry_that_leaves_the_despawn_margin_is_dropped_and_armed(built):
    """Camera 200, margin 8: six placements are eligible, five spawn and the sixth waits (pool of 5). At camera 3000 the five despawn, the queued one is dropped (R29.19) and every bit is armed."""
    s = DRun(built, START, "start", HORIZ, 8, 1)
    s.cam(200)
    f = settle(s, 7)
    assert s.model.queue.count(NONE) == 7
    s.dframe(16)                                        # a margin of 256 pixels: nothing changes
    s.cam(3000)
    d = s.dframe()
    r = s.run()
    assert r[f[-1]]["queue"] != [NONE] * 8
    assert r[d]["n"] == 5 and r[d]["queue"] == [NONE] * 8 and r[d]["armed"][0] == 0xFF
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
    settle(s, 3)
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
    s.frame()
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

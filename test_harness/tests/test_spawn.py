"""Task 10.4 part C1: the spawn scan and the Spawn_Queue (engine/src/spawn.s, spawn_room_load in enemy.c; R29.8, R29.17, R29.20 to R29.22).
The ROM is the combat test ROM of games/combat_probe. Probe ops: 26 enemy_pool_init, 27 enemy_spawn, 29 enemy_set_state, 38 map the Room blob of Room cp_a and arm every placement,
39 cp_r = spawn_frame(margin cp_a, max spawns cp_b, blob). The view is rl_type, cam_x and vcam_y, written by the script. Rooms: start (0, Horizontal_Scrolling, 8 placements) and hub
(2, Non_Scrolling, 5 placements). The expected values come from a Python model of the requirements (distance = 0 inside the view, else the gap to the nearest edge on the Scroll_Axis;
nearest first, ties by placement index; at most Max_Spawns_Per_Frame; a full pool leaves the entry queued) and from the placements that the Build_Tool wrote into the ROM.
Part C2 adds the Enemies sprite budget (a stub, ENEMY_SPRITE_BUDGET_STUB in spawn.s, read from there by the test), the Room "wide" (Room 3, Horizontal_Scrolling, 40 placements, more than 32, so that the
armed bits take 5 bytes: the Build_Tool sizes them from the largest Room and the test derives the byte count from the maps), the Vertical_Scrolling Room "climb" (Room 1, 3 placements) and a full queue of 8.
The code is in code bank 2 (spawn.s); enemy_spawn is reached through the trampoline. Not covered here: the drop at the Despawn_Margin (part D).
Long tests: none."""
from __future__ import annotations
import json
import re
from pathlib import Path
import pytest
from harness import run_rom
import test_combat as tc
from test_combat import Step, emulator
from test_enemy import DEF
from nesbuild.rooms import decode_room_blob
OP_POOL_INIT, OP_ESPAWN, OP_SETSTATE, OP_ROOM_OPEN, OP_SPAWN, OP_LOAD, OP_RANDOM_NEXT = 26, 27, 29, 38, 39, 38, 36
START, CLIMB, HUB, WIDE = 0, 1, 2, 3
POOL = 5                                                         # Max_Active_Enemies default
HORIZ, NONSCROLL, VERT = 1, 0, 2
PROBE = tc.PROJECT
BUDGET = int(re.search(r"ENEMY_SPRITE_BUDGET_STUB = (\d+)", (tc.REPO / "engine" / "src" / "spawn.s").read_text()).group(1))      # the stub of the Enemies Sprite_Budget
SPRITES = {"T": 4}                                               # live Enemies with other than 1 Sprite: titan (the giant sprite, 2 by 2 Tiles)
MOST = max(sum(1 for o in layer["objects"] if o["class"] == "Enemy") for p in (PROBE / "maps").glob("*.json") for layer in json.loads(p.read_text())["layers"] if layer["type"] == "objectgroup")
ARMED_BYTES = max(1, -(-MOST // 8))                              # one bit a placement of the Room with the most placements (R29.29)
VIEW_W, VIEW_H = 256, 208
NONE = 0xFF
READS = [("sp_queue", 0, 8), ("sp_armed", 0, ARMED_BYTES), ("sp_win", 0, 2), ("cp_r", 0, 1), ("enemy_state", 0, POOL), ("enemy_def", 0, POOL), ("enemy_xl", 0, POOL), ("enemy_xyhi", 0, POOL),
         ("enemy_yl", 0, POOL), ("enemy_place", 0, POOL), ("enemy_flags", 0, POOL), ("enemy_rand_state", 0, 2)]
ENTRIES = [*tc.ENTRIES, "_spawn_frame"]
def lua_steps(steps, table_prg):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",{o},{c}}}' for n, o, c in READS) + "}"
    ents = "{" + ",".join(f'"{e}"' for e in ENTRIES) + "}"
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
        row["queue"] = row["sp_queue"]
        row["armed"] = row["sp_armed"]
        row["win"] = tuple(row["sp_win"])
        row["n"] = row["cp_r"][0]
        row["rand"] = row["enemy_rand_state"][0] | row["enemy_rand_state"][1] << 8
        row["pool"] = [(row["enemy_state"][i] >> 5, row["enemy_def"][i], row["enemy_xl"][i] | (row["enemy_xyhi"][i] & 15) << 8, row["enemy_yl"][i] | (row["enemy_xyhi"][i] >> 4) << 8,
                        row["enemy_place"][i], row["enemy_flags"][i]) for i in range(POOL)]
        out.append(row)
    return out
def play(b, steps, timeout_s=200):
    result = run_rom(b.rom, b.sym, lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    b = tc.Built(tmp_path_factory.mktemp("spawn"))
    tc.Script.sym = b.sym
    b.placements = {n: decode_room_blob((b.out / "data" / f"room_{n}.bin").read_bytes())["placements"] for n in ("start", "hub", "wide", "climb")}
    return b
# ------------------------------------------------------------------------------------------------ the model
def sprites(entry):
    return SPRITES.get(entry, 1)
def distance(p, rtype, camx, camy=0):
    def axis(c, lo, size):
        return lo - c if c < lo else c - (lo + size - 1) if c >= lo + size else 0
    _d, x, y = p
    if rtype == HORIZ:
        return axis(x, camx, VIEW_W)
    if rtype == VERT:
        return axis(y, camy, VIEW_H)
    return max(axis(x, 0, VIEW_W), axis(y, 0, VIEW_H))
class Model:
    """Armed bits, the queue of 8 slots and a pool of POOL entries (the placement index in each, None when free)."""
    def __init__(self, placements, rtype, margin, maxsp):
        self.pl, self.rtype, self.margin, self.maxsp = placements, rtype, margin, maxsp
        self.armed = [True] * len(placements)
        self.queue = [NONE] * 8
        self.pool = [None] * POOL
        self.camx = self.camy = 0
        self.spawned = []
    def frame(self):
        for i, p in enumerate(self.pl):
            if self.armed[i] and distance(p, self.rtype, self.camx, self.camy) <= self.margin * 16 and NONE in self.queue:
                self.queue[self.queue.index(NONE)] = i
                self.armed[i] = False
        done = 0
        while done < self.maxsp:
            queued = [k for k in self.queue if k != NONE]
            if not queued:
                break
            k = min(queued, key=lambda q: (distance(self.pl[q], self.rtype, self.camx, self.camy), q))
            if None not in self.pool:
                break
            if sum(sprites(v) for v in self.pool if v is not None) + 1 > BUDGET:        # every placement of the probe Rooms has 1 Sprite
                break
            self.pool[self.pool.index(None)] = k
            self.queue[self.queue.index(k)] = NONE
            self.spawned.append(k)
            done += 1
        return done
    def armed_byte(self):
        """The armed bytes: a bit a placement, 1 = armed; the bits above the count stay 1 (spawn_room_load sets every bit)."""
        bits = [self.armed[i] if i < len(self.pl) else True for i in range(8 * ARMED_BYTES)]
        return [sum(1 << j for j in range(8) if bits[8 * k + j]) for k in range(ARMED_BYTES)]
class Run:
    """A script: open a Room, set the view, then frames; check() compares the ROM's state after each frame with the model."""
    def __init__(self, built, room, name, rtype, margin, maxsp):
        self.b, self.name = built, name
        self.pl = built.placements[name]
        self.model = Model(self.pl, rtype, margin, maxsp)
        self.steps = []
        self.pls = {}                                                            # the placements of the Room that a frame step ran in (load changes them)
        self.rtype, self.margin, self.maxsp = rtype, margin, maxsp
        self.add(OP_POOL_INIT)
        self.add(OP_ROOM_OPEN, room, w=[("rl_type", 0, rtype, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)])
        self.expect = []
    def add(self, op, a=0, b=0, w=()):
        self.steps.append(Step(op, a, b, list(w)))
        return len(self.steps) - 1
    def cam(self, x):
        self.model.camx = x
        return self.add(0, w=[("cam_x", 0, x, 2)])
    def vcam(self, y):
        self.model.camy = y
        return self.add(0, w=[("vcam_y", 0, y, 2)])
    def frame(self):
        i = self.add(OP_SPAWN, self.margin, self.maxsp)
        n = self.model.frame()
        self.expect.append((i, n, list(self.model.queue), self.model.armed_byte(), list(self.model.pool)))
        self.pls[i] = self.pl
        return i
    def load(self, room, name, rtype):
        """Go to Room `room` through room_load (probe op 40): the pool and the queue are cleared, every placement armed, the view at the start."""
        self.pl, self.rtype = self.b.placements[name], rtype
        self.model = Model(self.pl, rtype, self.margin, self.maxsp)
        return self.add(OP_LOAD, room, 1, w=[("rl_type", 0, rtype, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)])
    def free(self, entry):
        """Free pool entry `entry` (the Enemy is despawned, as an Enemy's defeat does)."""
        self.model.pool[entry] = None
        return self.add(OP_SETSTATE, entry, 0)
    def run(self):
        r = play(self.b, self.steps)
        for i, n, queue, armed, pool in self.expect:
            pl = self.pls[i]
            assert r[i]["n"] == n, f"step {i}: spawned"
            assert r[i]["queue"] == queue, f"step {i}: queue"
            assert r[i]["armed"] == armed, f"step {i}: armed bits"
            for e in range(POOL):
                state, d, x, y, place, flags = r[i]["pool"][e]
                if pool[e] is None:
                    assert state == 0, f"step {i}: entry {e} is free"
                    continue
                if pool[e] == "T":
                    assert state in (1, 2) and d == DEF["titan"], f"step {i}: entry {e} is a titan"
                    continue
                if pool[e] == 99:                                                   # placed by the probe (fill_pool): no placement
                    assert state in (1, 2), f"step {i}: entry {e} is live"
                    continue
                pd, px, py = pl[pool[e]]
                assert state in (1, 2) and (d, x, y, place) == (pd, px, py, pool[e]), f"step {i}: entry {e} is placement {pool[e]} at its position"
                assert flags & 8, "EF_PLACED"
        return r
# ------------------------------------------------------------------------------------------------ the placements in the ROM
@emulator
def test_the_probe_rooms_carry_the_placements_in_scroll_order(built):
    start, hub = built.placements["start"], built.placements["hub"]
    assert [p[1] for p in start] == sorted(p[1] for p in start) and len(start) == 8
    assert len(hub) == 5
    assert start[0][0] == DEF["sentry"]
    wide, climb = built.placements["wide"], built.placements["climb"]
    assert len(wide) == 40 > 32 and [p[1] for p in wide] == sorted(p[1] for p in wide)
    assert len(climb) == 3 and [p[2] for p in climb] == sorted(p[2] for p in climb)
    assert ARMED_BYTES == 5
# ------------------------------------------------------------------------------------------------ order, ties, limits
@emulator
@pytest.mark.parametrize("camx,margin,maxsp", [(0, 2, 1), (0, 8, 1), (200, 8, 1), (300, 4, 1), (300, 4, 2), (200, 8, 4), (3000, 8, 1)])
def test_the_spawn_order_is_nearest_first_ties_by_index_and_nothing_spawns_out_of_range(built, camx, margin, maxsp):
    """Each frame equals the model: armed bits, queue, spawns (placement, position, EF_PLACED). The pool has 5 entries, so the last frames hit a full pool."""
    s = Run(built, START, "start", HORIZ, margin, maxsp)
    s.cam(camx)
    for _ in range(6):
        s.frame()
    r = s.run()
    if camx == 3000:
        assert s.model.spawned == [] and all(q == NONE for q in r[s.expect[-1][0]]["queue"])
    if (camx, margin, maxsp) == (200, 8, 1):
        assert s.model.spawned[:5] == [2, 3, 4, 5, 1]            # walker, wave, grunt (distance 0, index order), plated (65), bat (80); sentry (128) waits
@emulator
def test_at_most_max_spawns_per_frame_spawn_in_one_frame(built):
    for maxsp in (1, 2, 3, 4):
        s = Run(built, HUB, "hub", NONSCROLL, 2, maxsp)
        f = s.frame()
        r = s.run()
        assert r[f]["n"] == maxsp
        assert sum(1 for e in r[f]["pool"] if e[0]) == maxsp
@emulator
def test_a_non_scrolling_room_queues_every_placement_inside_the_room(built):
    s = Run(built, HUB, "hub", NONSCROLL, 0, 1)
    f = s.frame()
    r = s.run()
    assert r[f]["queue"][:5] == [NONE, 1, 2, 3, 4] and r[f]["n"] == 1 and r[f]["pool"][0][4] == 0
# ------------------------------------------------------------------------------------------------ the full pool
def fill_pool(s):
    """Five Enemies placed by the probe (no placement owns them): the pool is full."""
    for k in range(POOL):
        s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 8 * k, 2), ("cp_y", 0, 8, 2)])
    s.model.pool = [99] * POOL
@emulator
def test_a_full_pool_defers_the_spawn_and_the_entry_spawns_after_a_free(built):
    """Start room, camera 200, margin 8: six placements are eligible. Five spawn (nearest first), the sixth waits in the queue with the pool full; freeing entry 2 spawns it there."""
    s = Run(built, START, "start", HORIZ, 8, 1)
    s.cam(200)
    frames = [s.frame() for _ in range(7)]
    s.free(2)
    after = [s.frame(), s.frame()]
    r = s.run()
    assert [r[f]["n"] for f in frames] == [1, 1, 1, 1, 1, 0, 0]
    assert s.model.spawned == [2, 3, 4, 5, 1, 0]
    assert r[frames[-1]]["queue"].count(NONE) == 7 and 0 in r[frames[-1]]["queue"]       # the sentry waits
    assert [r[f]["n"] for f in after] == [1, 0]
    assert r[after[0]]["pool"][2][4] == 0                                              # the freed entry took placement 0 (the sentry), at its position
@emulator
def test_all_placements_of_a_non_scrolling_room_spawn_one_a_frame_at_their_positions(built):
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    frames = [s.frame() for _ in range(7)]
    r = s.run()
    assert [r[f]["n"] for f in frames] == [1, 1, 1, 1, 1, 0, 0]
    assert [e[4] for e in r[frames[4]]["pool"]] == [0, 1, 2, 3, 4]
# ------------------------------------------------------------------------------------------------ the queue and the window
@emulator
def test_a_full_queue_leaves_the_rest_armed_and_the_window_follows_the_camera(built):
    """Pool full, margin 8, so nothing leaves the queue. Camera 350: the placements inside the margin queue in index order; the window is the first placement at or above
    (view - margin) up to the first above (view + margin). Camera 0 and 3000 move the window back and out."""
    s = Run(built, START, "start", HORIZ, 8, 1)
    fill_pool(s)
    xs = [p[1] for p in built.placements["start"]]
    frames = {}
    for cam in (350, 0, 3000):
        s.cam(cam)
        frames[cam] = s.frame()
    r = play(built, s.steps)
    def window(cam, margin=8):
        lo, hi = cam - margin * 16, cam + 255 + margin * 16
        return (sum(1 for x in xs if x < lo), sum(1 for x in xs if x <= hi))
    for cam in (350, 0, 3000):
        assert r[frames[cam]]["win"] == window(cam), cam
        assert r[frames[cam]]["queue"] == s.expect[list(frames).index(cam)][2]
        assert r[frames[cam]]["armed"] == s.expect[list(frames).index(cam)][3]
# ------------------------------------------------------------------------------------------------ part C2: the Enemies sprite budget, 40 placements, a full queue of 8, a vertical Room
def titans(s, entries):
    """Put a titan (4 Sprites) in each pool entry of `entries` (the first free entries, in order), as the probe's enemy_spawn."""
    for k in entries:
        s.add(OP_ESPAWN, DEF["titan"], 0, w=[("cp_x", 0, 8 * k, 2), ("cp_y", 0, 8, 2)])
        s.model.pool[k] = "T"
@emulator
def test_the_enemies_sprite_budget_defers_a_spawn_and_keeps_it_queued(built):
    """Two live titans use 8 of the stub budget of 8 Sprites, so a 1 Sprite Enemy would make 9: the three free entries stay free and the placements wait in the queue (armed bits cleared, as
    queued). Freeing one titan (4 Sprites) lets Enemies spawn while the sum stays at most 8 (the titan 4 plus 4)."""
    assert BUDGET == 8
    s = Run(built, START, "start", HORIZ, 8, 1)
    s.cam(200)
    titans(s, [0, 1])
    held = [s.frame() for _ in range(3)]
    s.free(0)
    after = [s.frame() for _ in range(5)]
    r = s.run()
    assert [r[f]["n"] for f in held] == [0, 0, 0] and r[held[-1]]["queue"].count(NONE) < 8
    assert all(e[0] == 0 for e in r[held[-1]]["pool"][2:])                                # the free entries stay free: deferral, not a full pool
    assert [r[f]["n"] for f in after] == [1, 1, 1, 1, 0]                                  # one titan (4) plus 4 Enemies of 1 Sprite = 8: the budget and the pool (5 entries) are both full, so a 5th would pass both
    assert s.model.spawned == [2, 3, 4, 5]
@emulator
def test_a_room_with_40_placements_uses_5_armed_bytes_and_a_window_that_follows_the_camera(built):
    """Room 3 has 40 placements, 18 pixels apart. Camera 0, margin 8: 21 are inside the margin, 8 queue (R29.22 leaves the rest armed), 1 spawns a frame; the armed bytes and the queue
    equal the model for 12 frames and for the cameras after, and sp_win (sp_lo, sp_hi) equals the counts below (view - margin) and up to (view + margin)."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    xs = [p[1] for p in built.placements["wide"]]
    frames = {}
    for cam in (0, 0, 0, 300, 512, 3000):
        s.cam(cam)
        for _ in range(4):
            frames.setdefault(cam, []).append(s.frame())
    r = s.run()
    def window(cam, margin=8):
        lo, hi = cam - margin * 16, cam + 255 + margin * 16
        return (sum(1 for x in xs if x < lo), sum(1 for x in xs if x <= hi))
    assert len(r[frames[0][0]]["armed"]) == 5
    for cam, fs in frames.items():
        for f in fs:
            assert r[f]["win"] == window(cam), cam
    assert r[frames[0][0]]["queue"].count(NONE) == 1                                          # 8 queued, 1 spawned in the same frame: 7 queued and 1 free slot
    assert r[frames[0][0]]["armed"][2] == 0xFF and r[frames[0][0]]["armed"][0] == 0           # the placements 0 to 7 are queued or spawned, 16 to 39 stay armed
@emulator
def test_a_full_queue_of_8_leaves_the_rest_armed_and_refills_one_slot_a_spawn(built):
    """Room 3 with a full pool (probe-placed Enemies): 21 placements are eligible, the queue takes the first 8 in index order and the rest stay armed (R29.22). Freeing an entry spawns the
    nearest queued placement (the lowest index at equal distance), the next frame queues the next armed one into the free slot."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    fill_pool(s)
    held = [s.frame() for _ in range(3)]
    s.free(0)
    after = [s.frame() for _ in range(3)]
    r = s.run()
    assert r[held[0]]["queue"] == list(range(8)) and r[held[0]]["armed"][0] == 0 and r[held[0]]["armed"][1] == 0xFF
    assert r[held[-1]]["queue"] == list(range(8)) and [r[f]["n"] for f in held] == [0, 0, 0]
    assert [r[f]["n"] for f in after] == [1, 0, 0] and r[after[0]]["pool"][0][4] == 0          # the free entry took placement 0
    assert r[after[0]]["queue"] == [NONE, 1, 2, 3, 4, 5, 6, 7] and r[after[1]]["queue"] == [8, 1, 2, 3, 4, 5, 6, 7]
@emulator
@pytest.mark.parametrize("cam,margin,maxsp", [(0, 8, 1), (400, 8, 1), (400, 8, 3), (3000, 8, 1)])
def test_a_vertical_scrolling_room_scans_the_y_axis(built, cam, margin, maxsp):
    """Room 1 (Vertical_Scrolling, 3 placements by y): the distance is the gap on y to the 208 pixel view, the window counts the y coordinates. Camera 400: the placement at y 560 is inside, 330 is
    70 away, 100 is 300 away and outside the margin of 128."""
    s = Run(built, CLIMB, "climb", VERT, margin, maxsp)
    s.add(0, w=[("rl_type", 0, VERT, 1)])
    s.vcam(cam)
    fs = [s.frame() for _ in range(3)]
    r = s.run()
    ys = [p[2] for p in built.placements["climb"]]
    lo, hi = cam - margin * 16, cam + 207 + margin * 16
    for f in fs:
        assert r[f]["win"] == (sum(1 for y in ys if y < lo), sum(1 for y in ys if y <= hi))
    if cam == 400:
        assert s.model.spawned[:2] == [2, 1] and 0 not in s.model.spawned
    if cam == 3000:
        assert s.model.spawned == []
# ------------------------------------------------------------------------------------------------ cycles
@emulator
def test_cycles_of_spawn_frame_with_nothing_8_placements_and_one_spawn_are_measured(built):
    """Largest of 6 timed calls each (an NMI inside a call is not timed: 0), with the probe's banked call. Goes to docs/maintainer-notes/task-10/10.2-tables.md, "10.4 cycles"."""
    best = {}
    s = Run(built, START, "start", HORIZ, 8, 1)             # empty: no placement in the window, queue empty
    s.cam(3000)
    f = [s.frame() for _ in range(6)]
    r = s.run()
    best["empty, first frame (the window moves from 0,0 to 8,8)"] = r[f[0]]["cycles"]
    best["empty, steady (window empty, queue empty)"] = max(r[i]["cycles"] for i in f[1:])
    s = Run(built, START, "start", HORIZ, 8, 1)             # 8 in the window, pool full
    fill_pool(s)
    s.cam(300)
    first = s.frame()
    steady = [s.frame() for _ in range(6)]
    r = play(built, s.steps)
    best["8 placements in the window, first frame (scan queues them, pick of 8, spawn refused)"] = r[first]["cycles"]
    best["8 queued, pool full, steady (scan of 8 disarmed, pick of 8, spawn refused)"] = max(r[i]["cycles"] for i in steady)
    s = Run(built, START, "start", HORIZ, 2, 1)             # one spawn: a fresh Room open each time
    one = []
    for _ in range(6):
        s.add(OP_POOL_INIT)
        s.add(OP_ROOM_OPEN, START)
        one.append(s.add(OP_SPAWN, 0, 1))
    r = play(built, s.steps)
    best["one spawn (3 placements join the queue, one spawns)"] = max(r[i]["cycles"] for i in one)
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)               # the Room of 40 placements, pool full: the window holds 21, the queue 8
    fill_pool(s)
    first = s.frame()
    steady = [s.frame() for _ in range(6)]
    r = play(built, s.steps)
    best["wide Room (40 placements), first frame (21 in the window, queue of 8, pool full)"] = r[first]["cycles"]
    best["wide Room, 8 queued, pool full, steady"] = max(r[i]["cycles"] for i in steady)
    s = Run(built, START, "start", HORIZ, 8, 1)             # the sprite budget: 2 titans live, 6 placements queued, every spawn deferred
    s.cam(200)
    titans(s, [0, 1])
    steady = [s.frame() for _ in range(7)]
    r = play(built, s.steps)
    best["sprite budget deferral, steady (6 queued, 2 titans live: the sum of the pool, then refused)"] = max(r[i]["cycles"] for i in steady)
    print("spawn_frame cycles (largest timed call):", best)
    assert all(v > 0 for v in best.values())

# ------------------------------------------------------------------------------------------------ part E: room_load and the arrival
SEED = int(re.search(r"#define ENEMY_SEED_STUB (\d+)", (tc.REPO / "engine" / "src" / "enemy.c").read_text()).group(1))      # the stub of the Random_Seed
def room_seed(seed, room):
    return ((seed + room * 257) % 65535) + 1
@emulator
def test_room_load_clears_the_old_pool_and_queue_and_arms_the_new_rooms_placements(built):
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    for _ in range(2):
        s.frame()
    mid = s.add(0)
    after = s.load(START, "start", HORIZ)
    r = s.run()
    assert any(e[0] for e in r[mid]["pool"]) and any(q != NONE for q in r[mid]["queue"]), "the first Room has Enemies and a queue before the load"
    assert all(e[0] == 0 for e in r[after]["pool"])
    assert r[after]["queue"] == [NONE] * 8
    assert r[after]["armed"] == s.model.armed_byte()
    assert r[after]["win"] == (0, 0)
@emulator
def test_room_load_reseeds_enemy_random_from_the_room_index_same_room_same_sequence_different_rooms_differ(built):
    """P18 through room_load (R27.9): the state after a load of Room n is the formula with the game seed; a second load of the same Room gives the same 8 draws."""
    s = Run(built, START, "start", HORIZ, 2, 1)
    seq = {}
    for name, room, rtype in (("start", START, HORIZ), ("hub", HUB, NONSCROLL), ("start", START, HORIZ)):
        loaded = s.load(room, name, rtype)
        seq.setdefault(room, []).append((loaded, [s.add(OP_RANDOM_NEXT) for _ in range(8)]))
    r = s.run()
    for room, runs in seq.items():
        assert all(r[i]["rand"] == room_seed(SEED, room) for i, _ in runs)
    a, b = ([r[i]["cp_r"][0] for i in idx] for _, idx in seq[START])
    assert a == b
    c = [r[i]["cp_r"][0] for i in seq[HUB][0][1]]
    assert a != c
@emulator
def test_after_a_room_load_the_enemies_spawn_one_a_frame_nearest_first(built):
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    s.load(START, "start", HORIZ)
    frames = [s.frame() for _ in range(4)]
    s.load(HUB, "hub", NONSCROLL)
    frames2 = [s.frame() for _ in range(7)]
    r = s.run()
    assert [r[f]["n"] for f in frames] == [s.expect[k][1] for k in range(4)]
    assert all(n <= 1 for n in (r[f]["n"] for f in frames + frames2))
    assert [r[f]["n"] for f in frames2] == [1, 1, 1, 1, 1, 0, 0]
    assert [e[4] for e in r[frames2[4]]["pool"]] == [0, 1, 2, 3, 4]
@emulator
def test_defeat_in_room_a_go_to_room_b_and_back_gives_one_enemy_at_the_original_position(built):
    """P19 end to end through room_load (R29.30: the armed bits are not kept across a Room change, the load arms every placement)."""
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    s.load(HUB, "hub", NONSCROLL)
    for _ in range(5):
        s.frame()
    s.free(0)                                                            # the Enemy of placement 0 is defeated
    s.frame()
    s.load(START, "start", HORIZ)
    s.frame()
    s.load(HUB, "hub", NONSCROLL)
    back = [s.frame() for _ in range(7)]
    r = s.run()
    pool = r[back[4]]["pool"]
    assert [e[4] for e in pool] == [0, 1, 2, 3, 4]
    assert sum(1 for e in pool if e[4] == 0) == 1
    assert r[back[-1]]["n"] == 0

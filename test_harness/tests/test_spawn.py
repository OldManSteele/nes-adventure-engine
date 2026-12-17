"""Task 10.4 part C1: the spawn scan and the Spawn_Queue (engine/src/spawn.s, spawn_room_load in enemy.c; R29.8, R29.17, R29.20 to R29.22).
The ROM is the combat test ROM of games/combat_probe. Probe ops: 26 enemy_pool_init, 27 enemy_spawn, 29 enemy_set_state, 38 map the Room blob of Room cp_a and arm every placement,
39 cp_r = spawn_frame(margin cp_a, max spawns cp_b, blob). The view is rl_type, cam_x and vcam_y, written by the script. Rooms: start (0, Horizontal_Scrolling, 8 placements) and hub
(2, Non_Scrolling, 5 placements). The expected values come from a Python model of the requirements (distance = 0 inside the view, else the gap to the nearest edge on the Scroll_Axis;
nearest first, ties by placement index; at most Max_Spawns_Per_Frame; a full pool leaves the entry queued) and from the placements that the Build_Tool wrote into the ROM.
Part C2 adds the Enemies sprite budget (SPRITE_BUDGET_ENEMIES of config_generated.inc since task 13.3 part E1, read from there by the test), the Room "wide" (Room 3, Horizontal_Scrolling, 40 placements, more than 32, so that the
armed bits take 5 bytes: the Build_Tool sizes them from the largest Room and the test derives the byte count from the maps), the Vertical_Scrolling Room "climb" (Room 1, 3 placements) and a full queue of 8.
The code is in code bank 2 (spawn.s); enemy_spawn is reached through the trampoline. Not covered here: the drop at the Despawn_Margin (part D).
Task 10.8a item 14 (decision 41; R29.8, R29.14, R29.30, R29.31): outside the entry wave a placement spawns only outside the Camera_View; the entry wave is spawn_frame with maxsp 255,
called again while it spawns (the Room load does it, rload.c/enemy.c room_enter_enemies; Run.wave() here), takes on-screen placements too, ignores Max_Spawns_Per_Frame and disarms what got no
pool entry. The plain frames of the scripts are the later frames (Run.frame()); the entry wave is only in the tests that call Run.wave().
Long tests: none."""
from __future__ import annotations
import json
import re
import shutil
from pathlib import Path
import pytest
from harness import run_rom
import test_combat as tc
from test_combat import Step, emulator
from test_enemy import DEF
from nesbuild.rooms import decode_room_blob
OP_POOL_INIT, OP_ESPAWN, OP_SETSTATE, OP_ROOM_OPEN, OP_SPAWN, OP_LOAD, OP_RANDOM_NEXT = 26, 27, 29, 38, 39, 38, 36
START, CLIMB, HUB, WIDE = 0, 1, 2, 3
POOL = 5                                                         # Max_Active_Enemies of the probe in this file and test_despawn.py: set to 5 explicitly (the default is 4 since decision 40, R29.1); the expected lists name 5 entries
HORIZ, NONSCROLL, VERT = 1, 0, 2
PROBE = tc.PROJECT
BUDGET = 8                                                       # the Enemies budget the tests run with: the ROM image is patched to it (`patched_lua`), because R30.5 (Sprite count x Max_Active_Enemies <= sprite_budget.enemies) keeps a valid configuration with the 4 Sprite titan and 5 entries from ever reaching a budget below 20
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
SPAWN_BANK = 2                                                   # spawn.s is in code bank 2 of the probe ROM (the segment BANK2, PRG bank 2 of 8 KB)
def patched_lua(b, steps, budget=None):
    """lua_steps with the operand of `cmp #SPRITE_BUDGET_ENEMIES+1` in spawn_frame (label sp_budget) set to budget + 1 in the ROM image before the first step. The default is BUDGET."""
    budget = BUDGET if budget is None else budget
    at = SPAWN_BANK * 8192 + (b.sym["sp_budget"] - 0x8000) + 1
    generated = int(re.search(r"^SPRITE_BUDGET_ENEMIES = (\d+)$", (b.out / "generated" / "config_generated.inc").read_text(), re.M).group(1))      # task 13.3 part E1: the generated constant (20, the default)
    assert b.rom.read_bytes()[16 + at] == generated + 1                           # the operand is the generated constant plus 1
    return lua_steps(steps, b.table_prg) + f"\nemu.write({at}, {budget + 1}, emu.memType.nesPrgRom)\n"
def play(b, steps, timeout_s=200, budget=None):
    result = run_rom(b.rom, b.sym, patched_lua(b, steps, budget), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    b = tc.built_with_pool(tmp_path_factory.mktemp("spawn"), POOL)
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
    def frame(self, entry=False):
        """One spawn_frame call. Task 10.8a (R29.8, R29.31): outside the entry wave a placement spawns only while it lies outside the view, and an on-screen placement is not queued. The entry
        wave (entry=True, maxsp 255) counts on-screen placements and has no per-call limit; a call that spawns none or leaves no pool entry free ends it, and what got no pool entry is disarmed."""
        limit = self.margin * 16
        maxsp = 255 if entry else self.maxsp
        for i, p in enumerate(self.pl):
            d = distance(p, self.rtype, self.camx, self.camy)
            if self.armed[i] and d <= limit and (entry or d > 0) and NONE in self.queue:
                self.queue[self.queue.index(NONE)] = i
                self.armed[i] = False
        done = 0
        while done < maxsp:
            queued = [k for k in self.queue if k != NONE and (entry or distance(self.pl[k], self.rtype, self.camx, self.camy) > 0)]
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
        if entry and (done == 0 or None not in self.pool):
            self.queue = [NONE] * 8
            for i, p in enumerate(self.pl):
                if self.armed[i] and distance(p, self.rtype, self.camx, self.camy) <= limit:
                    self.armed[i] = False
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
    def wave(self):
        """The entry wave of the Room as the Room load runs it: spawn_frame(margin, 255) until a call spawns none. Returns the step indices of the calls."""
        steps = []
        for n, queue, armed, pool in self.model_wave():
            i = self.add(OP_SPAWN, self.margin, 255)
            self.expect.append((i, n, queue, armed, pool))
            self.pls[i] = self.pl
            steps.append(i)
        return steps
    def model_wave(self):
        out = []
        for _ in range(64):
            n = self.model.frame(True)
            out.append((n, list(self.model.queue), self.model.armed_byte(), list(self.model.pool)))
            if n == 0:
                break
        return out
    def load(self, room, name, rtype):
        """Go to Room `room` through room_load (probe op 40): the pool and the queue are cleared, every placement armed, the view at the start."""
        self.pl, self.rtype = self.b.placements[name], rtype
        self.model = Model(self.pl, rtype, self.margin, self.maxsp)
        return self.add(OP_LOAD, room, 1, w=[("rl_type", 0, rtype, 1), ("cam_x", 0, 0, 2), ("vcam_y", 0, 0, 2)])
    def free(self, entry):
        """Free pool entry `entry` (the Enemy is despawned, as an Enemy's defeat does)."""
        self.model.pool[entry] = None
        return self.add(OP_SETSTATE, entry, 0)
    def run(self, budget=None):
        r = play(self.b, self.steps, budget=budget)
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
        assert s.model.spawned == [5, 1, 0]                       # task 10.8a: plated (65), bat (80), sentry (128); the walker, wave and grunt (indices 2 to 4) lie inside the view and never spawn
        assert not {2, 3, 4} & set(s.model.spawned)
@emulator
def test_at_most_max_spawns_per_frame_spawn_in_one_frame(built):
    for maxsp in (1, 2, 3, 4):
        s = Run(built, WIDE, "wide", HORIZ, 8, maxsp)           # camera 0: the 7 placements 14 to 20 lie outside the view and inside the margin
        f = s.frame()
        r = s.run()
        assert r[f]["n"] == maxsp
        assert sum(1 for e in r[f]["pool"] if e[0]) == maxsp
@emulator
def test_the_entry_wave_ignores_max_spawns_per_frame_and_runs_until_the_pool_is_full(built):
    """Task 10.8a (R29.20, R29.31): the entry wave spawns on-screen placements too, in one pass: whatever Max_Spawns_Per_Frame is, the first call spawns all five placements of the hub (the pool
    of 5 is full), the next call spawns none, and the frames after it spawn nothing."""
    for maxsp in (1, 2, 4):
        s = Run(built, HUB, "hub", NONSCROLL, 2, maxsp)
        calls = s.wave()
        later = [s.frame() for _ in range(3)]
        r = s.run()
        assert [r[f]["n"] for f in calls] == [5, 0], maxsp
        assert [e[4] for e in r[calls[-1]]["pool"]] == [0, 1, 2, 3, 4]
        assert [r[f]["n"] for f in later] == [0, 0, 0]
@emulator
def test_a_non_scrolling_room_takes_every_placement_inside_the_room_in_the_entry_wave_and_empties_the_queue(built):
    s = Run(built, HUB, "hub", NONSCROLL, 0, 1)
    calls = s.wave()
    r = s.run()
    assert r[calls[0]]["n"] == 5 and r[calls[0]]["queue"] == [NONE] * 8 and [e[4] for e in r[calls[0]]["pool"]] == [0, 1, 2, 3, 4]          # margin 0: every placement of the Room is in the view, all queue and spawn
    assert r[calls[-1]]["n"] == 0 and r[calls[-1]]["armed"][0] & 0x1F == 0
# ------------------------------------------------------------------------------------------------ the full pool
def fill_pool(s):
    """Five Enemies placed by the probe (no placement owns them): the pool is full."""
    for k in range(POOL):
        s.add(OP_ESPAWN, DEF["grunt"], 0, w=[("cp_x", 0, 8 * k, 2), ("cp_y", 0, 8, 2)])
    s.model.pool = [99] * POOL
@emulator
def test_a_full_pool_defers_the_spawn_and_the_entry_spawns_after_a_free(built):
    """Start room, camera 200, margin 8: the placements 5, 1 and 0 lie outside the view and inside the margin (the walker, wave and grunt are on screen and never queue). The pool is full of
    probe-placed Enemies, so the three wait in the queue (nearest first: 5, 1, 0); freeing entry 2 spawns placement 5 there, the next frame nothing (the pool is full again)."""
    s = Run(built, START, "start", HORIZ, 8, 1)
    fill_pool(s)
    s.cam(200)
    frames = [s.frame() for _ in range(4)]
    s.free(2)
    after = [s.frame(), s.frame()]
    r = s.run()
    assert [r[f]["n"] for f in frames] == [0, 0, 0, 0]
    assert sorted(q for q in r[frames[-1]]["queue"] if q != NONE) == [0, 1, 5]
    assert [r[f]["n"] for f in after] == [1, 0]
    assert r[after[0]]["pool"][2][4] == 5                                              # the freed entry took placement 5 (the plated, nearest), at its position
@emulator
def test_all_placements_of_a_non_scrolling_room_spawn_in_the_entry_wave_at_their_positions_and_nothing_follows(built):
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    calls = s.wave()
    frames = [s.frame() for _ in range(3)]
    r = s.run()
    assert [r[f]["n"] for f in calls] == [5, 0] and [r[f]["n"] for f in frames] == [0, 0, 0]
    assert [e[4] for e in r[calls[0]]["pool"]] == [0, 1, 2, 3, 4]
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
@emulator
def test_a_spawn_is_skipped_by_sprite_count_at_the_budget_of_the_compare_operand_5(built, monkeypatch):
    """R27.2, R30.1 (task 13.3 part E1): the operand of the budget compare is patched to 5 (the generated constant is 20; a valid configuration cannot reach 5 with a titan, R30.5). A live titan (4 Sprites) plus one Enemy of 1 Sprite makes 5 and spawns; the next would make 6, so the placements wait in the
    queue although the pool has free entries. The model (BUDGET 5) gives the same states frame by frame."""
    monkeypatch.setitem(globals(), "BUDGET", 5)
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    titans(s, [0])
    fs = [s.frame() for _ in range(4)]
    r = s.run(budget=5)
    assert [r[f]["n"] for f in fs] == [1, 0, 0, 0]
    live = [e for e in r[fs[-1]]["pool"] if e[0]]
    assert len(live) == 2 and r[fs[-1]]["queue"].count(NONE) < 8
# ------------------------------------------------------------------------------------------------ part C2: the Enemies sprite budget, 40 placements, a full queue of 8, a vertical Room
def titans(s, entries):
    """Put a titan (4 Sprites) in each pool entry of `entries` (the first free entries, in order), as the probe's enemy_spawn."""
    for k in entries:
        s.add(OP_ESPAWN, DEF["titan"], 0, w=[("cp_x", 0, 8 * k, 2), ("cp_y", 0, 8, 2)])
        s.model.pool[k] = "T"
@emulator
def test_the_enemies_sprite_budget_defers_a_spawn_and_keeps_it_queued(built):
    """Two live titans use 8 of the budget of 8 Sprites, so a 1 Sprite Enemy would make 9: the three free entries stay free and the placements wait in the queue (armed bits cleared, as
    queued). Freeing one titan (4 Sprites) lets Enemies spawn while the sum stays at most 8 (the titan 4 plus 4)."""
    assert BUDGET == 8
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)                  # camera 0: the placements 14 to 20 lie outside the view and inside the margin
    titans(s, [0, 1])
    held = [s.frame() for _ in range(3)]
    s.free(0)
    after = [s.frame() for _ in range(5)]
    r = s.run()
    assert [r[f]["n"] for f in held] == [0, 0, 0] and r[held[-1]]["queue"].count(NONE) < 8
    assert all(e[0] == 0 for e in r[held[-1]]["pool"][2:])                                # the free entries stay free: deferral, not a full pool
    assert [r[f]["n"] for f in after] == [1, 1, 1, 1, 0]                                  # one titan (4) plus 4 Enemies of 1 Sprite = 8: the budget and the pool (5 entries) are both full, so a 5th would pass both
    assert s.model.spawned == [14, 15, 16, 17]
@emulator
def test_a_room_with_40_placements_uses_5_armed_bytes_and_a_window_that_follows_the_camera(built):
    """Room 3 has 40 placements, 18 pixels apart. Camera 100, margin 8: 12 lie outside the view and inside the margin (0 to 4 and 19 to 25), 8 queue (R29.22 leaves the rest armed), 1 spawns a frame;
    the armed bytes and the queue equal the model for 12 frames and for the cameras after, and sp_win (sp_lo, sp_hi) equals the counts below (view - margin) and up to (view + margin)."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    xs = [p[1] for p in built.placements["wide"]]
    frames = {}
    for cam in (100, 100, 100, 300, 512, 3000):
        s.cam(cam)
        for _ in range(4):
            frames.setdefault(cam, []).append(s.frame())
    r = s.run()
    def window(cam, margin=8):
        lo, hi = cam - margin * 16, cam + 255 + margin * 16
        return (sum(1 for x in xs if x < lo), sum(1 for x in xs if x <= hi))
    assert len(r[frames[100][0]]["armed"]) == 5
    for cam, fs in frames.items():
        for f in fs:
            assert r[f]["win"] == window(cam), cam
    assert r[frames[100][0]]["queue"].count(NONE) == 1                                        # 8 queued (0 to 4, 19 to 21), 1 spawned in the same frame: 7 queued and 1 free slot
    assert r[frames[100][0]]["armed"][0] == 0xE0 and r[frames[100][0]]["armed"][2] == 0xC7    # 0 to 4 are queued, 5 to 7 are on screen and stay armed; 16 to 18 on screen, 22 and 23 over the full queue stay armed
@emulator
def test_a_full_queue_of_8_leaves_the_rest_armed_and_refills_one_slot_a_spawn(built):
    """Room 3, camera 100, with a full pool (probe-placed Enemies): 12 placements lie outside the view and inside the margin, the queue takes the first 8 in index order (0 to 4, 19 to 21) and the
    rest stay armed (R29.22). Freeing an entry spawns the nearest queued placement (19, 3 pixels from the view), the next frame queues the next armed one (22) into the free slot."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    fill_pool(s)
    s.cam(100)
    held = [s.frame() for _ in range(3)]
    s.free(0)
    after = [s.frame() for _ in range(3)]
    r = s.run()
    assert r[held[0]]["queue"] == [0, 1, 2, 3, 4, 19, 20, 21] and r[held[0]]["armed"][0] == 0xE0 and r[held[0]]["armed"][1] == 0xFF
    assert r[held[-1]]["queue"] == [0, 1, 2, 3, 4, 19, 20, 21] and [r[f]["n"] for f in held] == [0, 0, 0]
    assert [r[f]["n"] for f in after] == [1, 0, 0] and r[after[0]]["pool"][0][4] == 19         # the free entry took placement 19
    assert r[after[0]]["queue"] == [0, 1, 2, 3, 4, NONE, 20, 21] and r[after[1]]["queue"] == [0, 1, 2, 3, 4, 22, 20, 21]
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
        assert s.model.spawned == [1]                            # task 10.8a: the placement at y 560 is inside the view and never spawns; 330 is outside it, inside the margin; 100 is outside the margin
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
    for pad in range(40):                                   # 8 in the window, pool full (the first frame is one call: pad until no NMI falls inside it, as for the wide Room below)
        s = Run(built, START, "start", HORIZ, 8, 1)
        fill_pool(s)
        s.cam(300)
        for _ in range(pad):
            s.add(0)
        first = s.frame()
        steady = [s.frame() for _ in range(6)]
        r = play(built, s.steps)
        if r[first]["cycles"] > 0:
            break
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
    for pad in range(40):                                   # the Room of 40 placements, pool full: the window holds 21, the queue 8
        s = Run(built, WIDE, "wide", HORIZ, 8, 1)           # the first frame is one call, so an NMI inside it reads 0: run the same script again with `pad` idle steps ahead of it
        fill_pool(s)                                        # (they move the call against the NMI) until a call has no NMI inside; the timed call and its inputs are the same
        s.cam(100)                                          # 12 placements outside the view and inside the margin (task 10.8a: on-screen placements do not queue)
        for _ in range(pad):
            s.add(0)
        first = s.frame()
        steady = [s.frame() for _ in range(6)]
        r = play(built, s.steps)
        if r[first]["cycles"] > 0:
            break
    assert r[first]["cycles"] > 0, "every one of 40 paddings had an NMI inside the first frame"
    best["wide Room (40 placements), first frame (12 off screen in the margin, queue of 8, pool full)"] = r[first]["cycles"]
    best["wide Room, 8 queued, pool full, steady"] = max(r[i]["cycles"] for i in steady)
    s = Run(built, START, "start", HORIZ, 8, 1)             # the sprite budget: 2 titans live, 6 placements queued, every spawn deferred
    s.cam(200)
    titans(s, [0, 1])
    steady = [s.frame() for _ in range(7)]
    r = play(built, s.steps)
    best["sprite budget deferral, first frame (the scan queues 6, then refused)"] = r[steady[0]]["cycles"]            # 0 when an NMI falls inside it
    best["sprite budget deferral, steady (6 queued, 2 titans live: the sum of the pool, then refused)"] = max(r[i]["cycles"] for i in steady[1:])
    print("spawn_frame cycles (largest timed call):", best)
    assert all(v > 0 for k, v in best.items() if k != "sprite budget deferral, first frame (the scan queues 6, then refused)")

SP_WIDE_STEADY_MAX = 2000
@emulator
def test_the_wide_room_steady_frame_with_a_full_queue_and_a_full_pool_costs_at_most_2000_cycles(built):
    """Task 10.8 part 1: the scan stops at a full queue and the pick is skipped for a full pool (design 3.4 row 800; the probe's banked call is included). Was 9,759."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    fill_pool(s)
    s.cam(100)                                                  # 12 placements outside the view and inside the margin: the queue is full, so the scan does nothing
    s.frame()
    steady = [s.frame() for _ in range(6)]
    r = s.run()
    worst = max(r[i]["cycles"] for i in steady)
    print("wide Room, 8 queued, pool full, steady:", worst)
    assert worst <= SP_WIDE_STEADY_MAX
@emulator
def test_a_full_queue_and_a_full_pool_keep_the_model_order_queue_and_armed_bits_through_frees(built):
    """Task 10.8 part 1: Room 3, margin 8, 2 spawns a frame. Frames with a full queue and a full pool, then entries freed one at a time and in pairs: every frame equals the model (spawn order,
    queue slots, armed bits, pool)."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 2)
    fill_pool(s)
    s.cam(100)
    for _ in range(3):
        s.frame()
    s.free(3)
    s.frame()
    s.frame()
    s.free(0)
    s.free(4)
    for _ in range(4):
        s.frame()
    s.cam(300)
    for _ in range(3):
        s.frame()
    r = s.run()
    assert len(s.model.spawned) == 3
    assert r[s.expect[0][0]]["queue"] == [0, 1, 2, 3, 4, 19, 20, 21]
# ------------------------------------------------------------------------------------------------ part E: room_load and the arrival
SEED = int(re.search(r"#define ENEMY_SEED_STUB (\d+)", (tc.REPO / "engine" / "src" / "enemy.c").read_text()).group(1))      # the stub of the Random_Seed
def room_seed(seed, room):
    return ((seed + room * 257) % 65535) + 1
@emulator
def test_room_load_clears_the_old_pool_and_queue_and_arms_the_new_rooms_placements(built):
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)                    # a full pool and a full queue before the load
    fill_pool(s)
    s.cam(100)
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
def test_after_a_room_load_the_entry_wave_spawns_every_enemy_in_one_pass_nearest_first(built):
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    s.load(START, "start", HORIZ)
    calls = s.wave()
    frames = [s.frame() for _ in range(2)]
    s.load(HUB, "hub", NONSCROLL)
    calls2 = s.wave()
    frames2 = [s.frame() for _ in range(2)]
    r = s.run()
    assert [r[f]["n"] for f in calls] == [3, 0]                   # start Room, camera 0, margin 2: the placements 0 to 2 are on screen, 3 (65 pixels away) is outside the margin
    assert sorted(e[4] for e in r[calls[0]]["pool"] if e[0]) == [0, 1, 2]
    assert [r[f]["n"] for f in calls2] == [5, 0] and [e[4] for e in r[calls2[0]]["pool"]] == [0, 1, 2, 3, 4]
    assert all(r[f]["n"] == 0 for f in frames + frames2)
@emulator
def test_defeat_in_room_a_go_to_room_b_and_back_gives_one_enemy_at_the_original_position(built):
    """P19 end to end through room_load (R29.30: the armed bits are not kept across a Room change, the load arms every placement)."""
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    s.load(HUB, "hub", NONSCROLL)
    s.wave()
    s.free(0)                                                            # the Enemy of placement 0 is defeated
    stay = s.frame()                                                     # the placement is on screen and disarmed: no refill (task 10.8a)
    s.load(START, "start", HORIZ)
    s.wave()
    s.load(HUB, "hub", NONSCROLL)
    back = s.wave()
    r = s.run()
    assert r[stay]["n"] == 0 and r[stay]["pool"][0][0] == 0
    pool = r[back[0]]["pool"]
    assert [e[4] for e in pool] == [0, 1, 2, 3, 4]
    assert sum(1 for e in pool if e[4] == 0) == 1
    assert r[back[-1]]["n"] == 0
# ------------------------------------------------------------------------------------------------ task 10.8a: spawn only off screen (R29.8, R29.14, R29.17, R29.30, R29.31; decision 41)
@emulator
def test_a_queued_placement_that_is_on_screen_waits_and_never_spawns_until_it_has_been_outside_the_view(built):
    """Start room (placements by x: 0 at 72, 1 at 120, 2 at 200, 3 at 320, 4 at 400, 5 at 520, 6 at 600, 7 at 700), margin 8, pool full. Camera 0: placement 3 is 65 pixels outside the view and
    queues. Camera 250 puts it on screen (and queues 2, 5 and 6, which lie outside the view): a free pool entry takes the nearest of those, 5, and not the queued 3, which stays in the queue.
    Back at camera 0 placement 3 is outside the view again and takes the next free entry; the queued 2 is now on screen and waits."""
    s = Run(built, START, "start", HORIZ, 8, 1)
    fill_pool(s)
    s.cam(0)
    queued = s.frame()
    s.cam(250)
    s.free(0)
    on = [s.frame() for _ in range(3)]
    s.cam(0)
    s.free(1)
    off = [s.frame(), s.frame()]
    r = s.run()
    assert 3 in r[queued]["queue"] and r[queued]["n"] == 0
    assert [r[f]["n"] for f in on] == [1, 0, 0] and r[on[0]]["pool"][0][4] == 5
    assert all(3 in r[f]["queue"] for f in on)                                      # on screen: it waits in the Spawn_Queue
    assert [r[f]["n"] for f in off] == [1, 0] and r[off[0]]["pool"][1][4] == 3
    assert s.model.spawned == [5, 3] and 2 in r[off[-1]]["queue"]
@emulator
@pytest.mark.parametrize("cam,spawns", [(200, True), (201, False), (72, False), (73, True)])
def test_a_placement_spawns_when_it_is_outside_the_view_and_inside_the_margin_and_not_before(built, cam, spawns):
    """Placement 0 sits at x 72. Camera 200: it is exactly 128 pixels (the margin of 8 Metatiles) left of the view: it spawns. Camera 201: 129, outside the margin. Camera 72: it is the first pixel
    inside the view, no spawn. Camera 73: one pixel outside the view, it spawns."""
    s = Run(built, START, "start", HORIZ, 8, 4)
    s.cam(cam)
    fs = [s.frame() for _ in range(3)]
    r = s.run()
    assert (0 in s.model.spawned) == spawns
    assert any(e[4] == 0 and e[0] for f in fs for e in r[f]["pool"]) == spawns
@emulator
def test_the_entry_wave_spawns_on_screen_placements_and_those_just_outside_the_view(built):
    """Start room, camera 0, margin 8: the entry wave spawns the on-screen placements 0, 1, 2 (distance 0, index order) and the one outside the view and inside the margin (3, 65 pixels)
    in one call whatever Max_Spawns_Per_Frame is (1 here); the second call spawns nothing and ends the wave. The placements 4 to 7 lie outside the margin and stay armed."""
    s = Run(built, START, "start", HORIZ, 8, 1)
    calls = s.wave()
    r = s.run()
    assert [r[f]["n"] for f in calls] == [4, 0] and s.model.spawned == [0, 1, 2, 3]
    assert sorted(e[4] for e in r[calls[-1]]["pool"] if e[0]) == [0, 1, 2, 3]
    assert r[calls[-1]]["armed"][0] == 0xF0
@emulator
def test_entry_wave_placements_without_a_pool_entry_are_disarmed_and_rearm_after_leaving_and_returning(built):
    """Wide room, camera 0, margin 8: 21 placements lie in the view expanded by the margin (0 to 20). The entry wave fills the pool of 5 in its first call, which ends the wave, and
    the other 16 are disarmed (none stays queued or armed); a free entry does not take any of them. The Player goes beyond the Despawn_Margin (camera 3000, spawn_despawn): the placements arm again (R29.12) and the live Enemies despawn. Back at camera 0 the placements
    outside the view (14 to 20) spawn, the on-screen ones (0 to 13) stay armed and do not."""
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    calls = s.wave()
    first = calls[0]
    s.free(0)
    waits = [s.frame() for _ in range(3)]
    s.cam(3000)
    gone = s.add(OP_SPAWN, 4, 0)
    s.cam(0)
    back = [s.frame() for _ in range(9)]
    r = play(built, s.steps)                                                           # the despawn step is not in the model, so the script is played without the model check
    assert r[first]["n"] == 5 and [r[f]["n"] for f in calls] == [5, 0] and sorted(s.model.spawned) == [0, 1, 2, 3, 4]
    assert r[first]["queue"] == [NONE] * 8
    assert r[first]["armed"][0] == 0 and r[first]["armed"][1] == 0 and r[first]["armed"][2] & 0x1F == 0 and r[first]["armed"][2] >> 5 == 0b111
    assert [r[f]["n"] for f in waits] == [0, 0, 0] and all(r[f]["queue"] == [NONE] * 8 for f in waits)
    assert r[gone]["armed"] == [0xFF] * ARMED_BYTES and all(e[0] == 0 for e in r[gone]["pool"])
    assert r[back[-1]]["n"] == 0
    places = sorted(e[4] for e in r[back[-1]]["pool"] if e[0])
    assert places == [14, 15, 16, 17, 18]                                              # five entries, nearest first (14 is 13 pixels outside the view)
@emulator
def test_the_entry_wave_stops_at_the_sprite_budget_and_disarms_the_rest(built):
    """Task 10.8a (R29.18, R29.31, decision 41): two live titans use the 8 Sprites of the budget and leave three pool entries free; the wide room at camera 0, margin 8 (placements 0 to 20
    within the margin). The entry wave spawns nothing (a 1 Sprite Enemy would make 9), so its first call ends it: the 21 placements are disarmed and the queue is empty. Freeing a titan later
    spawns nothing: an entry-wave placement that got no pool entry stays disarmed while the Player stays."""
    assert BUDGET == 8
    s = Run(built, WIDE, "wide", HORIZ, 8, 1)
    titans(s, [0, 1])
    calls = s.wave()
    s.free(0)
    later = [s.frame() for _ in range(3)]
    r = s.run()
    assert [r[f]["n"] for f in calls] == [0]
    assert sum(1 for e in r[calls[0]]["pool"] if e[0]) == 2
    assert r[calls[0]]["queue"] == [NONE] * 8 and r[calls[0]]["armed"][:2] == [0, 0] and r[calls[0]]["armed"][2] & 0x1F == 0
    assert [r[f]["n"] for f in later] == [0, 0, 0] and s.model.spawned == []
@emulator
def test_a_defeat_in_a_single_screen_room_causes_no_refill_on_screen_and_the_respawn_property_holds(built):
    """R29.30 and decision 41. Hub (single screen): the entry wave spawns the five Enemies. One is defeated (entry freed): no spawn on any later frame. Room-load again (the Player leaves and
    returns) gives one Enemy at the original position of each placement. In the start Room the property holds with the placement outside the view: defeat, move beyond the Despawn_Margin, come back
    to the margin outside the view: one active Enemy at the original position."""
    s = Run(built, HUB, "hub", NONSCROLL, 2, 1)
    wave = s.wave()
    s.free(2)
    later = [s.frame() for _ in range(5)]
    r = s.run()
    assert [r[g]["n"] for g in wave] == [5, 0] and [r[g]["n"] for g in later] == [0] * 5 and r[later[-1]]["pool"][2][0] == 0
    t = Run(built, START, "start", HORIZ, 8, 1)
    t.cam(0)
    spawn = t.frame()                                                                  # placement 3 (x 320) spawns: outside the view, inside the margin
    ent = t.model.pool.index(3)
    t.free(ent)                                                                        # defeated
    t.cam(3000)
    gone = t.add(OP_SPAWN, 4, 0)                                                       # beyond the Despawn_Margin: re-armed
    t.cam(0)
    back = t.frame()
    r = play(built, t.steps)
    assert r[spawn]["n"] == 1 and r[gone]["armed"][0] & 0x08 and r[back]["n"] == 1
    again = [e for e in r[back]["pool"] if e[0] and e[4] == 3]
    assert len(again) == 1 and again[0][2:4] == tuple(built.placements["start"][3][1:])

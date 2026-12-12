"""Task 10.5 part D2: Enemy loads across Transition_Scroll, Fade_Transition and Direct_Load on the combined ROM (`nesbuild build games/combat_world --combat-world`).
The Room change takes effect in `arrive` (engine/src/rules.c), after the last transition frame (part D1, docs/maintainer-notes/task-10/10.5-plan.md section 12): Enemy_Random is reseeded from
the Room index (R27.9; Random_Seed stub 1), the pool is cleared and the placements are armed (R29.13). Task 10.8a (decision 41, R29.24, R29.31): the entry wave then spawns in the same
call, in one pass: in a Fade_Transition and a Direct_Load (rload.c, fade.c) while the playfield is black, in a Transition_Scroll (no Room load) in `arrive` itself; so the first visible
gameplay frame already has every Enemy of the entry wave. The probe operations of engine/src/world_probe.c: 2 triggers_test, 3 room_load, 12 one
frame of transition_frame (plus enemy_frame, spawn_frame and combat_frame on a gameplay frame), 13 transition_respawn, 8 wait_frame.
Checks: after the arrival Enemy_Random is the model's state for the destination Room, the pool holds the entry wave of the destination, nearest first, and nothing of the old Room, the placements
within the margin are disarmed and the others armed (R27.9, R29.13, R29.31); the pool is frozen on every transition frame until the Room load (a fade: the load frames, while the playfield is black;
a scroll: the arrival frame) and has the entry wave on the first gameplay frame (R14.3, R29.24); defeat in start, scroll to hub
and back gives one Enemy at the original position (R29.30, P19); the same Room entered twice starts with the same Enemy_Random state (P18); a refused Transition_Scroll that falls back to a fade
keeps the old Room's Enemies until the fade completes. Long tests: none."""
from __future__ import annotations
import pytest
import yaml
from test_combat_world_probe import PROJECT, built, emulator, hitbox   # noqa: F401  (built is the module fixture)
from test_world import Step, play
START, HUB, CLIMB = 0, 1, 2
NAMES = {START: "start", HUB: "hub", CLIMB: "climb"}
POOL = 4                                                         # Max_Active_Enemies default (4 since decision 40, R29.1)
RIGHT, LEFT, UP = 0x01, 0x02, 0x08
TF_GAMEPLAY, TF_RUNNING, TF_COMPLETED, TF_STARTED = 0, 1, 2, 1
TF_FALLBACK = 2
HORIZ, VERT = 1, 2
FP_LOAD = 4                                                      # fade.h fd_phase
MARGIN, MAXSP = 8, 1
SEED_STUB = 1                                                    # ENEMY_SEED_STUB of enemy.c
FIELDS = ("enemy_state", "enemy_def", "enemy_xl", "enemy_xyhi", "enemy_yl", "enemy_place")
READS = ([("wp_result", 0, 1), ("ph_state", 0, 1), ("tr_kind", 0, 1), ("ph_y", 1, 2), ("tf_mode", 0, 1), ("tf_flags", 0, 1), ("wp_gameplay", 0, 1), ("rl_index", 0, 1), ("rl_type", 0, 1), ("rl_cam", 0, 2), ("enemy_rand_state", 0, 2), ("sp_armed", 0, 1), ("fd_phase", 0, 1)]
         + [("sp_queue", i, 1) for i in range(8)] + [(n, 0, POOL) for n in FIELDS])
def room_seed(seed, room):
    """R27.9 as in test_enemy_random.py: the state that enemy_random_room(seed, room) sets (the xorshift of that file starts there)."""
    return ((seed + room * 257) % 65535) + 1
def distance(p, rtype, cam):
    def axis(c, lo, size):
        return lo - c if c < lo else c - (lo + size - 1) if c >= lo + size else 0
    _d, x, y = p
    if rtype == HORIZ:
        return axis(x, cam, 256)
    if rtype == VERT:
        return axis(y, cam, 208)
    return max(axis(x, 0, 256), axis(y, 0, 208))
def pool(r):
    """The pool bytes of a record: one tuple a field, one byte an entry."""
    return tuple(tuple(r[n].to_bytes(POOL, "little")) for n in FIELDS)
def live(r):
    return [i for i, s in enumerate(r["enemy_state"].to_bytes(POOL, "little")) if s >> 5]
def places(r):
    pl = r["enemy_place"].to_bytes(POOL, "little")
    return [pl[i] for i in live(r)]
def position(r, e):
    xl, hi, yl = (r[n].to_bytes(POOL, "little")[e] for n in ("enemy_xl", "enemy_xyhi", "enemy_yl"))
    return xl | (hi & 15) << 8, yl | (hi >> 4) << 8
def wave_places(s, r, dest):
    """The entry wave of the destination Room at the camera of record r (Spawn_Margin 8): the placements within the margin, nearest first, ties by index, at most POOL."""
    pl = s.placements(dest)
    cam, rtype = r["rl_cam"], r["rl_type"]
    return [k for _d, k in sorted((distance(p, rtype, cam), k) for k, p in enumerate(pl) if distance(p, rtype, cam) <= MARGIN * 16)][:POOL]
def armed_after_wave(s, r, dest):
    """sp_armed (one byte, at most 8 placements): the placements within the margin are disarmed, the others and the bits above the count stay armed."""
    pl = s.placements(dest)
    cam, rtype = r["rl_cam"], r["rl_type"]
    return sum(1 << k for k in range(8) if k >= len(pl) or distance(pl[k], rtype, cam) > MARGIN * 16)
class Seq:
    """Steps of one scenario and the indices that the checks use."""
    def __init__(self, b, room, x, y, speed=0):
        ox, oy, w, h = hitbox()
        cfg = [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("tf_speed", 0, speed, 1), ("tf_mode", 0, 0, 1), ("ph_paused", 0, 0, 1),
               ("ph_state", 0, 0, 1), ("wp_margin", 0, MARGIN, 1), ("wp_max", 0, MAXSP, 1), ("wp_gameplay", 0, 0, 1)]
        self.b, self.steps = b, [Step(0, cfg)]
        self.load(room, x, y)
    def add(self, step):
        self.steps.append(step)
        return len(self.steps) - 1
    def load(self, room, x, y):
        self.add(Step(3, [("ph_x", 1, x, 2), ("ph_y", 1, y, 2)], room=room))
        return self.add(Step(8))
    def frames(self, n, pad=0):
        """n op 12 steps, each followed by a wait_frame; returns the indices of the op 12 steps."""
        out = []
        for _ in range(n):
            out.append(self.add(Step(12, pad=pad)))
            self.add(Step(8))
        return out
    def trigger(self, x, y, pad, vy=0):
        """The Player at a Doorway: triggers_test asks for IN_TRANSITION (as in test_combat_world_probe.py)."""
        self.add(Step(0, [("ph_x", 1, x, 2), ("ph_y", 1, y, 2), ("ph_vy", 0, vy, 2)]))
        self.add(Step(8))
        self.add(Step(4))
        return self.add(Step(2, [("tr_prev", 0, 0, 1), ("ph_state", 0, 0, 1)], pad=pad))
    def respawn(self, room, x, y):
        self.add(Step(0, [("rs_room", 0, room, 1), ("rs_x", 0, x, 2), ("rs_y", 0, y, 2), ("ph_state", 0, 6, 1), ("ph_health", 0, 0, 1)]))
        return self.add(Step(13))
    def play(self):
        self.recs, _ = play(self.b, self.steps, READS)
        return self
    def placements(self, room):
        from nesbuild.rooms import decode_room_blob
        return decode_room_blob((self.b.rom.parent / "data" / f"room_{NAMES[room]}.bin").read_bytes())["placements"]
class Crossing:
    """The frames of one Room change: `calls` are the op 12 steps from the first one after the trigger to the TF_COMPLETED one, `after` the gameplay frames after it."""
    def __init__(self, seq, first, n_after):
        self.seq = seq
        self.ops = [i for i, s in enumerate(seq.steps) if s.op == 12 and i >= first]
        res = [seq.recs[i]["wp_result"] for i in self.ops]
        assert TF_COMPLETED in res, (res[:3], [(seq.recs[i]["ph_state"], seq.recs[i]["tr_kind"], seq.recs[i][("ph_y", 1)]) for i in self.ops[:2]])
        self.done_k = res.index(TF_COMPLETED)
        assert all(r == TF_RUNNING for r in res[:self.done_k]), res
        self.run, self.done = self.ops[:self.done_k], self.ops[self.done_k]
        self.after = self.ops[self.done_k + 1:self.done_k + 1 + n_after]
        assert len(self.after) == n_after and all(res[self.done_k + 1:self.done_k + 1 + n_after][j] == TF_GAMEPLAY for j in range(n_after)), res
        self.before = first - 1                                  # the last step before the first transition frame
def scenario(b, kind):
    """kind: scroll (start.east to hub), fade (hub.up to climb), direct (op 3 room_load of hub), respawn (op 13 to hub). Returns (Seq, Crossing, dest, old Room)."""
    if kind == "fade":
        s, old, dest = Seq(b, HUB, 120, 100), HUB, CLIMB
        s.frames(8)
        s.trigger(116, 0, UP, vy=0xFF00)
    elif kind == "respawn":
        s, old, dest = Seq(b, START, 756, 152), START, HUB
        s.frames(8)
        s.respawn(HUB, 96, 152)
    else:
        s, old, dest = Seq(b, START, 756, 152), START, HUB
        s.frames(8)
        if kind == "scroll":
            s.trigger(756, 152, RIGHT)
        else:
            s.load(HUB, 96, 152)
            s.frames(14)
            return s.play(), None, dest, old
    first = len(s.steps)
    s.frames(600 if kind == "fade" else 220)
    s.play()
    return s, Crossing(s, first, 14), dest, old
@pytest.fixture(scope="module")
def runs(built):
    cache = {}
    def get(kind):
        if kind not in cache:
            cache[kind] = scenario(built, kind)
        return cache[kind]
    return get
KINDS = ["scroll", "fade", "direct", "respawn"]
@emulator
@pytest.mark.parametrize("kind", KINDS)
def test_the_arrival_reseeds_clears_the_pool_and_arms_the_placements(runs, kind):
    """R27.9, R29.13, R29.31: after the Room change Enemy_Random is the state for the destination Room, the pool holds the entry wave of the destination and no entry of the old Room, the placements
    within the margin are disarmed, the others armed, and the queue is empty."""
    s, cr, dest, old = runs(kind)
    if kind == "direct":
        i = next(j for j, st in enumerate(s.steps) if st.op == 3 and j > 1)       # the second room_load, Direct_Load into hub
        at, before = s.recs[i + 1], s.recs[i - 1]                                  # i + 1 is the wait_frame after it
    else:
        at, before = s.recs[cr.done], s.recs[cr.before]
    assert before["rl_index"] == old and len(live(before)) >= 3, "the old Room has Enemies in the pool"
    assert at["rl_index"] == dest
    assert at["enemy_rand_state"] == room_seed(SEED_STUB, dest)
    want = wave_places(s, at, dest)
    assert len(want) >= 2 and places(at) == want, "the pool holds the entry wave of the destination, nearest first, and nothing of the old Room"
    pl = s.placements(dest)
    assert all(position(at, e) == tuple(pl[places(at)[n]][1:]) for n, e in enumerate(live(at))), "every Enemy is at its placement"
    assert at["sp_armed"] == armed_after_wave(s, at, dest), "the placements within the margin are disarmed, the rest is armed (bits above the count stay 1)"
    assert [at[("sp_queue", k) if k else "sp_queue"] for k in range(8)] == [0xFF] * 8
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade", "respawn"])
def test_the_pool_is_frozen_until_the_room_load_and_has_the_whole_entry_wave_on_the_first_gameplay_frame_nearest_first(runs, kind):
    """R14.3, R29.24, R29.31: the pool bytes stay equal to those before the trigger on every running frame until the Room load: in a Fade_Transition and a respawn the load frames (fd_phase is FP_LOAD
    on the frame that fills the pool, the playfield is black), in a Transition_Scroll the arrival frame (the Room has no load). From then on the pool holds every Enemy of the entry wave, nearest
    first, and the first gameplay frame has all of them at once (not one a frame)."""
    s, cr, dest, old = runs(kind)
    frozen = pool(s.recs[cr.before])
    assert any(frozen[0])
    frames = cr.run + [cr.done]
    assert [s.recs[i]["wp_gameplay"] for i in frames] == [s.recs[cr.before]["wp_gameplay"]] * len(frames), "no gameplay frame ran in the transition"
    switch = next(k for k, i in enumerate(frames) if pool(s.recs[i]) != frozen)
    assert all(pool(s.recs[i]) == frozen for i in frames[:switch]), "the pool changed in a transition frame before the Room load"
    if kind == "scroll":
        assert frames[switch] == cr.done, "a Transition_Scroll has no Room load: the entry wave spawns on the arrival frame"
    else:
        assert s.recs[frames[switch]]["fd_phase"] == FP_LOAD and frames[switch] != cr.done, "the entry wave spawns in the load, while the playfield is black"
    new = pool(s.recs[frames[switch]])
    assert all(pool(s.recs[i]) == new for i in frames[switch:]), "the pool does not change after the load until a gameplay frame"
    first = s.recs[cr.after[0]]
    want = wave_places(s, first, dest)
    assert len(want) >= 2, "the destination has several placements in range"
    assert places(s.recs[frames[switch]]) == want and s.recs[cr.done]["wp_result"] == TF_COMPLETED
    pl = s.placements(dest)
    for n, i in enumerate(cr.after[:len(want) + 2]):
        r = s.recs[i]
        assert places(r) == want, f"gameplay frame {n}: every Enemy of the entry wave exists on the first frame and nothing more spawns"
        assert [r["enemy_def"].to_bytes(POOL, "little")[e] for e in live(r)] == [pl[k][0] for k in want]
@emulator
def test_a_refused_transition_scroll_that_falls_back_to_a_fade_keeps_the_old_enemies_until_the_fade_completes(built):
    """tf_speed 3 is not a Transition_Speed: transition_begin refuses and the frame loop runs a Fade_Transition (TF_FALLBACK). The old Room's pool is frozen to the last fade frame, then cleared and reseeded."""
    s = Seq(built, START, 756, 152, speed=3)
    s.frames(8)
    s.trigger(756, 152, RIGHT)
    first = len(s.steps)
    s.frames(220)
    s.play()
    cr = Crossing(s, first, 6)
    frozen = pool(s.recs[cr.before])
    assert any(frozen[0]) and s.recs[cr.run[0]]["tf_flags"] & TF_FALLBACK, "the Transition_Scroll was refused: a fade"
    load = next(i for i in cr.run if pool(s.recs[i]) != frozen)                  # the load frame: the pool is replaced while the playfield is black
    assert s.recs[load]["fd_phase"] == FP_LOAD and all(pool(s.recs[i]) == frozen for i in cr.run if i < load), "the old Room's Enemies stay while the fade runs, until the load"
    at = s.recs[cr.done]
    want = wave_places(s, s.recs[cr.after[0]], HUB)
    assert at["rl_index"] == HUB and places(at) == want and at["enemy_rand_state"] == room_seed(SEED_STUB, HUB) and at["sp_armed"] == armed_after_wave(s, at, HUB)
    assert [len(live(s.recs[i])) for i in cr.after[:3]] == [len(want)] * 3
@emulator
def test_defeat_in_start_scroll_to_hub_and_back_gives_one_enemy_at_the_original_position(built):
    """R29.30, P19 through two Transition_Scrolls. The Player enters start at its east end: grunt, plated, gunner and ghost spawn. The gunner is defeated (its entry freed); in range it does not
    respawn; hub and back; the gunner's placement has exactly one Enemy, at its original position on the frame it spawns."""
    s = Seq(built, START, 756, 152)
    pl = s.placements(START)
    gunner = next(k for k, p in enumerate(pl) if (p[1], p[2]) == (600, 160))
    spawn = s.frames(8)
    s.play()
    last = s.recs[spawn[-1]]
    assert len(live(last)) == 4
    entry = next(j for j in live(last) if last["enemy_place"].to_bytes(POOL, "little")[j] == gunner)
    # the second run: the same steps (the emulation is deterministic, so the same entry holds the gunner), then the defeat
    s = Seq(built, START, 756, 152)
    s.frames(8)
    s.add(Step(0, [("enemy_state", entry, 0, 1)]))
    stay = s.frames(6)
    s.trigger(756, 152, RIGHT)
    first = len(s.steps)
    s.frames(220)
    there = s.frames(6)
    s.trigger(0, 152, LEFT)
    back_first = len(s.steps)
    s.frames(220)
    s.play()
    assert all(gunner not in places(s.recs[i]) and len(live(s.recs[i])) == 3 for i in stay), "defeated, in range: no respawn"
    out = Crossing(s, first, 0)
    assert s.recs[out.done]["rl_index"] == HUB
    assert all(s.recs[i]["rl_index"] == HUB for i in there)
    back = Crossing(s, back_first, 12)
    assert s.recs[back.done]["rl_index"] == START and places(s.recs[back.done]).count(gunner) == 1 and s.recs[back.done]["sp_armed"] == armed_after_wave(s, s.recs[back.done], START)
    count = [places(s.recs[i]).count(gunner) for i in back.after]
    assert max(count) == 1 and count[-1] == 1, count
    first_seen = next(i for i in back.after if gunner in places(s.recs[i]))
    r = s.recs[first_seen]
    e = [j for j in live(r) if r["enemy_place"].to_bytes(POOL, "little")[j] == gunner][0]
    assert position(r, e) == (pl[gunner][1], pl[gunner][2]), "at the original position of the placement"
    # and while the Player stays in range, a gunner that is defeated again does not come back
    assert all(len([p for p in places(s.recs[i]) if p == gunner]) <= 1 for i in back.after)
@emulator
def test_the_same_room_entered_twice_starts_with_the_same_enemy_random_state_and_replays_it(built):
    """P18 through transitions: hub is entered by a Transition_Scroll from start twice (start, hub, start, hub). Both arrivals have the state of R27.9 for hub, and the same gameplay frames
    after them give the same states, equal to the model's xorshift."""
    s = Seq(built, START, 756, 152)
    s.frames(6)
    s.trigger(756, 152, RIGHT)
    f1 = len(s.steps)
    s.frames(220)
    s.trigger(0, 152, LEFT)
    f2 = len(s.steps)
    s.frames(220)
    s.trigger(756, 152, RIGHT)
    f3 = len(s.steps)
    s.frames(220)
    s.play()
    a = Crossing(s, f1, 10)
    b = Crossing(s, f3, 10)
    mid = Crossing(s, f2, 2)
    assert s.recs[a.done]["rl_index"] == s.recs[b.done]["rl_index"] == HUB and s.recs[mid.done]["rl_index"] == START
    assert s.recs[mid.done]["enemy_rand_state"] == room_seed(SEED_STUB, START)
    want = room_seed(SEED_STUB, HUB)
    assert s.recs[a.done]["enemy_rand_state"] == s.recs[b.done]["enemy_rand_state"] == want
    ga = [s.recs[i]["enemy_rand_state"] for i in a.after]
    gb = [s.recs[i]["enemy_rand_state"] for i in b.after]
    assert ga == gb, "the same Room load gives the same sequence"

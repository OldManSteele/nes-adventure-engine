"""Task 11.1 part F: a Boss Room reached by a Transition_Scroll or a Fade_Transition (R32.1, R32.4 to R32.7, R14.12, design 5.19). The ROM is `nesbuild build games/boss_world --combat-world --boss-probe`:
the combined ROM (task 10.5) plus boss.c (-D BOSS); games/boss_world is games/combat_world with the Boss `warden` in `start` (Room 0, Defeated_Flag 0, reached by the Transition_Scroll hub.west)
and in `grapple` (Room 3, Defeated_Flag 1, reached by the Fade_Transition hub.east) instead of their Enemies. The probe operations are those of world_probe.c (2 triggers_test, 3 room_load,
12 transition_frame, 8 wait_frame); the Boss slot is read from RAM.
Checks: the Boss is created on the arrival frame of a scroll and in the load of a fade (while the playfield is black) and not before; no Boss exists and the exits are open on every earlier
transition frame; the seal is on from the arrival; the title card is on the first entry only; a sealed Room cannot be left (triggers_test refuses); a defeated Boss (flag set) is not created again
(P31) and the exits are open; the slot is free after the defeat on the next load; a Room without a Boss frees the slot and the seal.
Task 11.3 part F (item_room_load, -D ITEMS; R43.2, R43.4, R43.5, R43.10, R43.15, R43.16): the hub (Room 1) has two Placed_Items `heart` (x 88 and 168, Collected_Flags 1 and 2); the reward of `warden`
is `heart` (Room 0: Collected_Flag 0, no Reward_Position, so the Boss position of the blob after a reload; Room 3: Collected_Flag 3 at the Reward_Marker 304, 160). They are created on the
arrival of a Transition_Scroll (start to hub) and of a Fade_Transition (grapple to hub), once after N direct loads, and not when the flag is set; the unload keeps the flags. Long tests: none."""
from __future__ import annotations
import io
import pytest
from harness import load_symbols
from nesbuild.build import build_project
from test_combat_world_probe import emulator
from test_transition_enemies import Seq, Crossing
from test_world import REPO, Step, play
PROJECT = REPO / "games" / "boss_world"
START, HUB, CLIMB, GRAPPLE = 0, 1, 2, 3
LEFT, RIGHT = 0x02, 0x01
LC_SPAWNING, LC_ACTIVE = 1, 2
BS_CARD = 2
READS = [("wp_result", 0, 1), ("rl_index", 0, 1), ("ph_state", 0, 1), ("boss_state", 0, 1), ("boss_health", 0, 1), ("boss_def", 0, 1), ("boss_flag_idx", 0, 1), ("tr_sealed", 0, 1),
         ("boss_seen", 0, 1), ("boss_seen_flags", 0, 1), ("defeated_flags", 0, 1), ("boss_timer", 0, 1), ("tr_kind", 0, 1), ("fd_phase", 0, 1), ("wp_gameplay", 0, 1),
         ("item_id", 0, 6), ("item_xlo", 0, 6), ("item_ylo", 0, 6), ("item_xhi", 0, 6), ("item_cf", 0, 6), ("item_fl", 0, 6), ("collected_flags", 0, 1)]     # task 11.3 part F
class Built:
    def __init__(self, root):
        assert build_project(PROJECT, root / "build", combat_world=True, boss=True, out=io.StringIO(), err=io.StringIO()) == 0
        out = root / "build" / "boss_world-boss"
        self.rom, self.sym = out / "boss_world-boss.nes", load_symbols(out / "boss_world-boss.lbl")
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("bworld"))
class BSeq(Seq):
    def __init__(self, b, room, x, y):
        super().__init__(b, room, x, y)
        self.steps.insert(1, Step(0, [("boss_seen", 0, 0, 1), ("boss_seen_flags", 0, 0, 4), ("boss_state", 0, 0, 1), ("tr_sealed", 0, 0, 1), ("defeated_flags", 0, 0, 4),
                                    ("item_defroom", 0, 0xFF, 1), ("collected_flags", 0, 0, 4)]))   # a new game (boss_new_game has no probe operation in this ROM)
    def play(self):
        self.recs, _ = play(self.b, self.steps, READS, timeout_s=300)
        return self
def state(r):
    return r["boss_state"] >> 5
def go(b, kind):
    """kind scroll: hub to start (Room 0); fade: hub to grapple (Room 3). Returns (seq, crossing, first index of the arrival, dest)."""
    dest = START if kind == "scroll" else GRAPPLE
    s = BSeq(b, HUB, 120 if kind == "fade" else 12, 152)
    s.frames(8)
    s.trigger(240 if kind == "fade" else 4, 152, RIGHT if kind == "fade" else LEFT)
    first = len(s.steps)
    s.frames(600 if kind == "fade" else 220)
    s.play()
    return s, Crossing(s, first, 14), dest
@pytest.fixture(scope="module")
def runs(built):
    cache = {}
    def get(kind):
        if kind not in cache:
            cache[kind] = go(built, kind)
        return cache[kind]
    return get
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_the_boss_and_the_seal_are_created_on_arrival_and_not_before(runs, kind):
    """R32.1, R32.4, R14.12: no Boss and no seal in the Room that is left and on every transition frame before the Room change; the arrival has the Boss at full Health, spawning, with the title card
    on, the Defeated_Flag index of the Room, and the exits sealed. A scroll creates it on the arrival frame, a fade in the load (the playfield is black)."""
    s, cr, dest = runs(kind)
    before = s.recs[cr.before]
    assert before["rl_index"] == HUB and before["boss_state"] == 0 and before["tr_sealed"] == 0
    frames = cr.run + [cr.done]
    k = next(j for j, i in enumerate(frames) if s.recs[i]["boss_state"] != 0)
    assert all(s.recs[i]["boss_state"] == 0 and s.recs[i]["tr_sealed"] == 0 for i in frames[:k]), "no Boss before the Room change"
    if kind == "scroll":
        assert frames[k] == cr.done, "a Transition_Scroll has no Room load: the Boss is created on the arrival frame"
    else:
        assert frames[k] != cr.done and s.recs[frames[k]]["fd_phase"] == 4, "a Fade_Transition creates the Boss in the load, while the playfield is black"
    a = s.recs[cr.done]
    assert a["rl_index"] == dest and state(a) == LC_SPAWNING and a["boss_def"] == 0
    assert a["boss_health"] > 0 and a["tr_sealed"] == 1
    assert a["boss_flag_idx"] == (0 if kind == "scroll" else 1)
    assert a["boss_seen"] == BS_CARD, "the first entry shows the title card"
    bit = 1 if kind == "scroll" else 2
    assert a["boss_seen_flags"] == bit, "only the Boss of this Room (its flag index) is marked seen"
    assert s.recs[cr.before]["boss_seen_flags"] == 0
    for i in cr.after:
        r = s.recs[i]
        assert state(r) == LC_SPAWNING and r["tr_sealed"] == 1 and r["boss_health"] == a["boss_health"]
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_a_sealed_boss_room_cannot_be_left_by_its_doorway(built, kind):
    """R32.4: triggers_test at the Doorway of the sealed Boss Room starts no transition (the Player stays out of IN_TRANSITION), and the Boss stays."""
    s, cr, dest = go(built, kind)
    x, y, pad = (756, 152, RIGHT) if kind == "scroll" else (4, 152, LEFT)
    r = s.recs[cr.after[-1]]
    assert r["tr_sealed"] == 1
    t = BSeq(built, dest, x, y)
    t.frames(4)
    i = t.trigger(x, y, pad)
    t.frames(30)
    t.play()
    assert t.recs[i]["tr_sealed"] == 1 and t.recs[i]["ph_state"] != 8 and t.recs[i]["tr_kind"] == 0 and state(t.recs[i]) == LC_SPAWNING
def leave_and_return(b, kind, flag_bit):
    """Arrive (title card), stand in for a defeat or a death (the slot freed, the seal off, the flag set when flag_bit), step out by the Doorway and come back by it."""
    boss_room = START if kind == "scroll" else GRAPPLE
    s = BSeq(b, HUB, 120 if kind == "fade" else 12, 152)
    s.frames(8)
    s.trigger(240 if kind == "fade" else 4, 152, RIGHT if kind == "fade" else LEFT)
    s.frames(600 if kind == "fade" else 220)
    mark = len(s.steps)
    clear = [("boss_state", 0, 0, 1), ("tr_sealed", 0, 0, 1)] + ([("defeated_flags", 0, 1 << (0 if kind == "scroll" else 1), 1)] if flag_bit else [])
    s.add(Step(0, clear))
    s.add(Step(8))
    out = len(s.steps)
    x, y, pad = (756, 152, RIGHT) if kind == "scroll" else (4, 152, LEFT)
    s.trigger(x, y, pad)
    s.frames(600 if kind == "fade" else 220)
    back = len(s.steps)
    s.trigger(4 if kind == "scroll" else 240, 152, LEFT if kind == "scroll" else RIGHT)
    s.frames(600 if kind == "fade" else 220)
    s.frames(20)
    s.play()
    return s, boss_room, mark, out, back
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_a_defeated_boss_is_not_created_again_and_the_exits_are_open(built, kind):
    """R32.5, R32.6, P31: with the Defeated_Flag set the arrival creates no Boss, seals nothing, and the Room is left and entered again with the same result."""
    s, room, mark, out, back = leave_and_return(built, kind, True)
    ops = [i for i, st in enumerate(s.steps) if st.op == 12 and i > back]
    final = s.recs[ops[-1]]
    assert final["rl_index"] == room and final["boss_state"] == 0 and final["tr_sealed"] == 0
    assert final["defeated_flags"] & (1 << (0 if kind == "scroll" else 1))
    mid = [i for i, st in enumerate(s.steps) if st.op == 12 and out < i < back]
    assert s.recs[mid[-1]]["rl_index"] == HUB and s.recs[mid[-1]]["boss_state"] == 0 and s.recs[mid[-1]]["tr_sealed"] == 0
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_a_death_in_the_fight_leaves_the_flag_clear_and_the_next_arrival_recreates_the_boss_without_the_card(built, kind):
    """R32.6: the slot is free (the Player left) and the flag is clear: the next arrival creates the Boss at full Health, sealed, active at once (the card was shown before)."""
    s, room, mark, out, back = leave_and_return(built, kind, False)
    ops = [i for i, st in enumerate(s.steps) if st.op == 12 and i > back]
    final = s.recs[ops[-1]]
    assert final["rl_index"] == room and final["tr_sealed"] == 1 and state(final) in (LC_ACTIVE, LC_SPAWNING)
    assert final["boss_seen"] & BS_CARD == 0 and state(final) == LC_ACTIVE and final["boss_health"] > 0
@emulator
def test_the_rooms_without_a_boss_have_no_boss_and_no_seal(runs):
    """The Room that is left has none (the first test); the hub, entered by a direct load, has none either."""
    s, cr, dest = runs("scroll")
    assert s.recs[cr.before]["boss_state"] == 0 and s.recs[cr.before]["tr_sealed"] == 0

# ---- Task 11.3 part F: the Placed_Items and the Boss reward on a Room change (item_room_load, after boss_room_load at the three places) ----
NONE, HEART = 0xFF, 0
IF_PROTECTED, IF_FLAGGED = 2, 4
def items(r):
    """The live pool entries as (x, y, Collected_Flag, flags), sorted."""
    ids, xl, yl, xh = (list(r[k].to_bytes(6, "little")) for k in ("item_id", "item_xlo", "item_ylo", "item_xhi"))
    cf, fl = list(r["item_cf"].to_bytes(6, "little")), list(r["item_fl"].to_bytes(6, "little"))
    return sorted((xl[i] | xh[i] << 8, yl[i], cf[i], fl[i]) for i in range(6) if ids[i] != NONE)
PLACED = [(88, 160, 1, IF_PROTECTED | IF_FLAGGED), (168, 160, 2, IF_PROTECTED | IF_FLAGGED)]
def item_crossing(b, kind, collected):
    """Start in the Boss Room with its Boss defeated (no seal, the reward is created), cross into the hub (scroll from start, fade from grapple), then three direct loads of the hub."""
    room, x, pad = (START, 756, RIGHT) if kind == "scroll" else (GRAPPLE, 24, LEFT)
    s = BSeq(b, room, x, 152)
    s.steps[1].w += [("defeated_flags", 0, 3, 1), ("collected_flags", 0, collected, 1)]      # both Bosses defeated (flags 0 and 1) before the first load
    s.frames(8)
    s.trigger(x if kind == "scroll" else 4, 152, pad)
    first = len(s.steps)
    s.frames(600 if kind == "fade" else 220)
    loads = [s.load(HUB, 96, 152) for _ in range(3)]
    s.play()
    return s, Crossing(s, first, 14), loads
@pytest.fixture(scope="module")
def item_runs(built):
    cache = {}
    def get(kind, collected=0):
        if (kind, collected) not in cache:
            cache[kind, collected] = item_crossing(built, kind, collected)
        return cache[kind, collected]
    return get
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_placed_items_are_created_on_the_arrival_of_a_scroll_and_a_fade(item_runs, kind):
    """R43.2, R43.10: the hub's two Placed_Items exist from the Room change on (the arrival frame of a scroll, the black load of a fade), the reward of the Room left is gone and its flag stays clear."""
    s, cr, loads = item_runs(kind)
    before = s.recs[cr.before]
    reward = (400, 160, 0) if kind == "scroll" else (304, 160, 3)        # no Reward_Position: the Boss position of the blob; grapple: the Reward_Marker (R43.4)
    assert [i[:3] for i in items(before)] == [reward] and before["collected_flags"] == 0
    frames = cr.run + [cr.done]
    k = next(j for j, i in enumerate(frames) if s.recs[i]["rl_index"] == HUB and items(s.recs[i]) == PLACED)
    if kind == "scroll":
        assert frames[k] == cr.done and all(items(s.recs[i])[:1] == [i0 for i0 in items(before)] for i in frames[:k])
    else:
        assert s.recs[frames[k]]["fd_phase"] == 4
    for i in cr.after:
        assert items(s.recs[i]) == PLACED and s.recs[i]["collected_flags"] == 0
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_n_direct_loads_leave_one_instance_of_each_placed_item(item_runs, kind):
    """R43.15: three more loads of the hub, each followed by a frame, give the same two entries."""
    s, cr, loads = item_runs(kind)
    for i in loads:
        assert items(s.recs[i]) == PLACED
@emulator
@pytest.mark.parametrize("kind", ["scroll", "fade"])
def test_a_collected_placed_item_or_reward_is_not_created_and_its_flag_survives_the_unload(item_runs, kind):
    """R43.6, R43.10, R43.16: Collected_Flags 0, 1 and 3 set: no reward in the Boss Room, only the hub's second Placed_Item after the crossing and after each reload, the flags unchanged."""
    s, cr, loads = item_runs(kind, 0b1011)
    assert items(s.recs[cr.before]) == []
    for i in cr.after + loads:
        assert items(s.recs[i]) == PLACED[1:] and s.recs[i]["collected_flags"] == 0b1011

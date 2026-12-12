"""Task 10.4 part B: Enemy_Random (engine/src/enemy_a.s enemy_random_set / enemy_random_next, enemy.c enemy_random_room; R27.6 to R27.14, P18).
The ROM is the combat test ROM of games/combat_probe. Probe ops: 18 col_set_room, 28 enemy_frame, 35 enemy_random_set(cp_x), 36 cp_r = enemy_random_next(), 37 enemy_random_room(cp_x, cp_a).
The expected values come from a Python model of the same 16 bit xorshift (shifts 7, 9, 8; the returned byte is the high byte after the step) and of the formula of R27.9. Long tests: none."""
from __future__ import annotations
import pytest
import test_combat as tc
import test_enemy_proj as tp
from test_combat import emulator
from test_enemy_proj import S, built   # noqa: F401  (built is the module fixture)
OP_SET, OP_NEXT, OP_ROOM, OP_EFRAME = 35, 36, 37, 28
class Model:
    """The algorithm: x ^= x << 7; x ^= x >> 9; x ^= x << 8 (16 bit); the byte is x >> 8."""
    def __init__(self, state):
        self.x = state & 0xFFFF
    def next(self):
        x = self.x
        x ^= (x << 7) & 0xFFFF
        x ^= x >> 9
        x ^= (x << 8) & 0xFFFF
        self.x = x
        return x >> 8
def room_seed(seed, room):
    return ((seed + room * 257) % 65535) + 1
# ------------------------------------------------------------------------------------------------ the model itself (no emulator)
def test_the_model_has_period_65535_over_the_nonzero_states_and_never_reaches_0():
    m, seen = Model(1), 0
    while True:
        m.next()
        seen += 1
        assert m.x != 0
        if m.x == 1:
            break
    assert seen == 65535
@pytest.mark.parametrize("seed,room", [(1, 0), (44257, 0), (44257, 255), (65535, 0), (65535, 255), (65534, 1), (0, 0)])
def test_the_room_seed_is_nonzero_and_in_range(seed, room):
    assert 1 <= room_seed(seed, room) <= 65535
# ------------------------------------------------------------------------------------------------ the ROM
def draws(s, n):
    return [s.add(OP_NEXT) for _ in range(n)]
def seed(s, v):
    return s.add(OP_SET, w=[("cp_x", 0, v, 2)])
def run(b, s):
    return tp.play(b, s.steps)
@emulator
def test_the_same_seed_gives_the_model_sequence_on_every_run_and_different_seeds_differ(built):
    """P18, R27.13: seed, 40 draws, seed again, 40 draws: both runs equal the model; another seed gives another sequence."""
    s = S()
    s.start(built)
    seed(s, 44257)
    a = draws(s, 40)
    seed(s, 44257)
    b = draws(s, 40)
    seed(s, 1)
    c = draws(s, 40)
    seed(s, 0xFFFF)
    d = draws(s, 40)
    r = run(built, s)
    ga, gb, gc, gd = ([r[i]["cp_r"] for i in k] for k in (a, b, c, d))
    m = Model(44257)
    want = [m.next() for _ in range(40)]
    assert ga == want and gb == want
    assert gc == (lambda m: [m.next() for _ in range(40)])(Model(1))
    assert gd == (lambda m: [m.next() for _ in range(40)])(Model(0xFFFF))
    assert len({tuple(ga), tuple(gc), tuple(gd)}) == 3
@emulator
def test_reseeding_restarts_the_sequence_and_the_state_bytes_follow_the_model(built):
    """R27.6, R27.11: after 10 draws a reseed with the same value repeats the first 10; the draws equal the model."""
    s = S()
    s.start(built)
    seed(s, 12345)
    first = draws(s, 10)
    seed(s, 12345)
    again = draws(s, 10)
    r = run(built, s)
    assert [r[i]["cp_r"] for i in first] == [r[i]["cp_r"] for i in again]
    m = Model(12345)
    assert [r[i]["cp_r"] for i in first] == [m.next() for _ in range(10)]

@emulator
def test_no_draw_happens_without_a_call_frames_and_player_input_do_not_matter(built):
    """R27.10: the state moves only in enemy_random_next. 30 Enemy frames (an empty pool), Player moves and attack presses between the draws change nothing."""
    s = S()
    s.start(built)
    seed(s, 777)
    a = draws(s, 5)
    for k in range(30):
        s.add(OP_EFRAME)
        s.add(0, w=[("ph_x", 0, (k * 700) & 0xFFFFF, 3), ("ph_y", 0, 5000 + k, 3), ("ph_health", 0, 20, 1)])
    b = draws(s, 5)
    r = run(built, s)
    m = Model(777)
    want = [m.next() for _ in range(10)]
    assert [r[i]["cp_r"] for i in a + b] == want
@emulator
def test_a_room_load_seed_follows_r27_9_and_replays_the_same_sequence(built):
    """R27.9, R27.14: enemy_random_room(seed, room) gives the model sequence of ((seed + room * 257) mod 65535) + 1; the same Room twice gives the same values."""
    s = S()
    s.start(built)
    cases = [(44257, 0), (44257, 1), (44257, 255), (65535, 0), (65535, 255), (1, 7)]
    groups = []
    for sd, room in cases + [(44257, 1)]:
        s.add(OP_ROOM, room, 0, w=[("cp_x", 0, sd, 2)])
        groups.append(draws(s, 12))
    r = run(built, s)
    seqs = []
    for (sd, room), g in zip(cases + [(44257, 1)], groups):
        m = Model(room_seed(sd, room))
        want = [m.next() for _ in range(12)]
        got = [r[i]["cp_r"] for i in g]
        assert got == want, (sd, room)
        seqs.append(got)
    assert seqs[-1] == seqs[1]
    assert seqs[0] != seqs[1]
@emulator
def test_256_draws_cover_a_spread_and_equal_the_model(built):
    s = S()
    s.start(built)
    seed(s, 44257)
    g = draws(s, 256)
    r = run(built, s)
    got = [r[i]["cp_r"] for i in g]
    m = Model(44257)
    assert got == [m.next() for _ in range(256)]
    assert len(set(got)) >= 100
    assert 96 <= sum(1 for v in got if v & 0x80) <= 160
@emulator
def test_cycles_of_the_reseed_and_one_draw_are_measured(built, monkeypatch):
    """Largest of 12 timed probe operations each (an NMI inside a call is not timed: 0), with the probe's banked call. Goes to docs/maintainer-notes/task-10/10.2-tables.md, "10.4 cycles"."""
    monkeypatch.setattr(tc, "ENTRIES", [*tc.ENTRIES, "_enemy_random_set", "_enemy_random_next", "_enemy_random_room"])
    s = S()
    s.start(built)
    sets, nexts, rooms = [], [], []
    for k in range(12):
        sets.append(s.add(OP_SET, w=[("cp_x", 0, 1000 + k, 2)]))
        nexts.append(s.add(OP_NEXT))
        rooms.append(s.add(OP_ROOM, k, 0, w=[("cp_x", 0, 44257, 2)]))
    r = run(built, s)
    best = {n: max(r[i]["cycles"] for i in g) for n, g in (("enemy_random_set", sets), ("enemy_random_next", nexts), ("enemy_random_room", rooms))}
    print("Enemy_Random cycles (largest timed call):", best)
    assert all(v > 0 for v in best.values())
@emulator
def test_the_state_is_two_bytes_in_the_bss_and_the_code_is_in_bank_4(built):
    from test_enemy import map_segments
    mods = map_segments(built.out / "combat_probe-combat.map")
    assert mods["enemy_a.o"]["BSS"] == 2
    from test_enemy import enemy_bss
    assert mods["enemy.o"]["BSS"] == enemy_bss(built, 5)    # + the spawn state of task 10.4 part C1: queue 8, armed bits, window 2
    assert mods["enemy.o"]["BANK4"] + mods["eproj.o"]["BANK4"] + mods["enemy_a.o"]["BANK4"] <= 8192

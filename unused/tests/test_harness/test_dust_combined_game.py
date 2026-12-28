"""Task 15 part C1 (carried from 11.6, 11.3 and 11.4): one scenario of the slice game ROM (`nesbuild build games/dust_and_iron --game`) that combines boss_frame, item_frame and gate_update with real transitions.
One emulator run (test_harness/lua/dust_combined.lua) with the pad only: from the street through store, stream and square (three Transition_Scrolls), the town_gate Door to the desert, where the Dynamite is
picked up on the way and the blast_gate opens (the Player passes it only afterwards), the mine_road Door to the mine entrance (the Red_Key), the mine_door Door to the mine tunnel (the Red_Key gate is
open on arrival; the dynamite_box on the way), the boss_door Door to the Boss Room, and the fight with the Bandit Chief up to his defeat (the Defeated_Flag, the reward Item). The Lua writes only Health (back to
the maximum) and puts the Player at x 960 once in the street and once in the stream (the long walks of those two Rooms are test_dust_arrivals_game.py's). Checked after each step: the Room, the Ability_Mask,
the Collected_Flags, the Defeated_Flags and the gate state; no lag frame after the start (lag_flag, lag_count, and no frame over 29,780 cycles); the run is replayed twice and the per-frame state hashes are equal
(Definition of done 5). The Room load of the boot lags by design (as in test_group_presentation.py), so the run uses allow_lag=True and the test asserts the rest. Long tests: none (about 30 seconds: the build and
two runs of 4,155 frames)."""
from __future__ import annotations
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from harness.statehash import compare, record_from_info
from nesbuild.build import build_project
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = HARNESS_DIR.parent / "games" / "dust_and_iron"
pytestmark = pytest.mark.emulator
FRAME_PERIOD = 29780
ROOMS = ["street", "store", "stream", "square", "well", "cache", "desert", "mine_entrance", "mine_tunnel", "powder", "lockbox", "boss"]     # config/areas.yaml order: the Room index
IX = {name: i for i, name in enumerate(ROOMS)}
# the Doors to take: Room -> the x range in front of the Door (the Door's x, 16 wide, plus or minus 6): town_gate 208, mine_road 976, mine_door 464, boss_door 720
DOORS = {IX["square"]: (202, 214), IX["desert"]: (970, 982), IX["mine_entrance"]: (458, 470), IX["mine_tunnel"]: (714, 726)}
ROUTE = ["street", "store", "stream", "square", "desert", "mine_entrance", "mine_tunnel", "boss"]
DYNAMITE, CANTEEN, LANTERN, RED_KEY = 3, 10, 11, 12          # Ability ids (abilities.yaml): bit id of the 16 bit Ability_Mask
@pytest.fixture(scope="module")
def runs(tmp_path_factory):
    root = tmp_path_factory.mktemp("dust_combined")
    assert build_project(PROJECT, root / "build", game=True) == 0
    out = root / "build" / "dust_and_iron-game"
    doors = ", ".join(f"[{r}] = {{{lo}, {hi}}}" for r, (lo, hi) in DOORS.items())
    pre = (f"STREET, STORE, STREAM, SQUARE, DESERT, MINE_ENTRANCE, MINE_TUNNEL, BOSS = {IX['street']}, {IX['store']}, {IX['stream']}, {IX['square']}, {IX['desert']}, {IX['mine_entrance']}, {IX['mine_tunnel']}, {IX['boss']}\n"
           f"RUN_FRAMES_MAX = 9000\nDOORS = {{{doors}}}\n")
    results = []
    for _ in range(2):
        res = run_rom(out / "dust_and_iron-game.nes", load_symbols(out / "dust_and_iron-game.lbl"), pre + (HARNESS_DIR / "lua" / "dust_combined.lua").read_text(), save_ram=bytes(8192), timeout_s=290, allow_lag=True)
        assert res.exit_code == 0 and not res.failed, (res.failed, res.output[-1500:])
        results.append(res)
    return results
class Step:
    def __init__(self, text):
        name, rest = text.split("@")
        f, room, m0, m1, coll, dfl, gate, lag = rest.split(":")
        self.name, self.frame, self.room, self.mask = name, int(f), int(room), int(m0) | int(m1) << 8
        self.coll, self.defeated, self.gate, self.lag = bytes.fromhex(coll), bytes.fromhex(dfl), int(gate), int(lag)
    def has(self, ability):
        return bool(self.mask >> ability & 1)
    def flags(self):
        return sum(bin(b).count("1") for b in self.coll)
def steps_of(res):
    return [Step(s) for s in res.info["steps"].split(" ")]
def rows_of(res):
    rec = record_from_info(res.info)
    return rec, [dict(zip(rec.names, r)) for r in rec.frames]
def test_the_route_changes_rooms_by_real_transitions_in_order(runs):
    for res in runs:
        steps = steps_of(res)
        assert steps[0].name == "start" and steps[0].room == IX["street"] and steps[0].mask == 0 and steps[0].flags() == 0 and steps[0].defeated == bytes(4), vars(steps[0])
        assert [s.room for s in steps if s.name == "room"] == [IX[r] for r in ROUTE[1:]], [(s.name, s.room, s.frame) for s in steps]
        _rec, rows = rows_of(res)
        runs_tf, prev = 0, 0
        for r in rows[steps[0].frame:]:
            runs_tf += r["tf"] != 0 and prev == 0
            prev = r["tf"]
        assert runs_tf >= len(ROUTE) - 1, runs_tf                  # three Transition_Scrolls and four Door fades, each with frames of tf_mode not 0
def test_the_items_abilities_and_flags_change_at_each_step(runs):
    for res in runs:
        steps = steps_of(res)
        by_room = {}
        for s in steps:
            by_room.setdefault(s.room, []).append(s)
        arrive = {r: [s for s in v if s.name == "room"][0] for r, v in by_room.items() if r != IX["street"]}
        assert arrive[IX["store"]].flags() == 0 and arrive[IX["store"]].mask == 0              # nothing was collected in the street (the Player was put past its Items)
        assert arrive[IX["square"]].flags() >= 1 and arrive[IX["square"]].mask == 0           # the stream's Item (a Temporary_Weapon pack) is collected: a Collected_Flag, no Ability
        canteen = [s for s in by_room[IX["square"]] if s.name == "ability"][0]
        assert canteen.has(CANTEEN) and not canteen.has(DYNAMITE)                              # square: the canteen on the way
        assert not arrive[IX["desert"]].has(DYNAMITE) and arrive[IX["desert"]].has(CANTEEN)
        dyn = [s for s in by_room[IX["desert"]] if s.name == "ability" and s.has(DYNAMITE)][0]  # desert: the Dynamite
        assert dyn.flags() > arrive[IX["desert"]].flags() and dyn.coll != arrive[IX["desert"]].coll
        assert [s for s in by_room[IX["desert"]] if s.name == "ability" and s.has(LANTERN)], "the lantern is also on the way"
        assert not arrive[IX["mine_entrance"]].has(RED_KEY) and arrive[IX["mine_entrance"]].has(DYNAMITE)
        key = [s for s in by_room[IX["mine_entrance"]] if s.name == "ability" and s.has(RED_KEY)][0]   # mine entrance: the Red_Key
        assert key.flags() > arrive[IX["mine_entrance"]].flags()
        assert arrive[IX["mine_tunnel"]].has(RED_KEY) and arrive[IX["mine_tunnel"]].flags() == key.flags()
        box = [s for s in by_room[IX["mine_tunnel"]] if s.name == "collect"][0]               # mine tunnel: the dynamite_box (Item_Ammo, no Ability)
        assert box.flags() == key.flags() + 1 and box.mask == arrive[IX["mine_tunnel"]].mask
        assert arrive[IX["boss"]].defeated == bytes(4) and arrive[IX["boss"]].flags() == box.flags()
        end = steps[-1]
        defeated = [s for s in steps if s.name == "defeated"][0]
        assert end.name == "end" and end.room == IX["boss"] and defeated.defeated[0] == 1       # the Defeated_Flag of the Bandit Chief
        assert defeated.flags() == box.flags() + 1                                              # the reward Item (health_upgrade) is a Collected_Flag
        assert res.info["done"] == "1"
def test_the_gates_open_when_the_ability_is_collected_and_hold_until_then(runs):
    for res in runs:
        steps = steps_of(res)
        _rec, rows = rows_of(res)
        desert_in = [s for s in steps if s.name == "room" and s.room == IX["desert"]][0]
        dyn = [s for s in steps if s.name == "ability" and s.room == IX["desert"] and s.has(DYNAMITE)][0]
        assert desert_in.gate == 0 and dyn.gate == 1                                           # gate_update opens the blast_gate in the pass of the pickup
        before = [r["px"] for r in rows[desert_in.frame:dyn.frame] if r["room"] == IX["desert"] and r["tf"] == 0]
        assert max(before) < 480, max(before)                                                  # the gate (x 480, 2 Metatiles high) was in the way until then
        after = [r["px"] for r in rows[dyn.frame:] if r["room"] == IX["desert"]]
        assert max(after) > 970, max(after)                                                    # and the Player walked through it to the mine_road Door
        tunnel_in = [s for s in steps if s.name == "room" and s.room == IX["mine_tunnel"]][0]
        assert tunnel_in.gate == 1                                                             # the Red_Key gate of the tunnel is open when the Room is opened
def test_no_lag_frame_after_the_start_and_no_frame_over_the_period(runs):
    for res in runs:
        steps = steps_of(res)
        _rec, rows = rows_of(res)
        assert res.info["lag_frames"] == "", res.info["lag_frames"]                          # lag_flag was never set after the start
        start = steps[0].frame
        assert len({r["lag"] for r in rows[start:]}) == 1, "lag_count changed"
        worst = max((r["cycles"], i + 1) for i, r in enumerate(rows) if i + 1 >= start)
        print("worst frame (main loop plus NMI):", worst, "frames", len(rows), "defeat frame", res.info["defeat_frame"])
        assert worst[0] <= FRAME_PERIOD, worst
def test_two_replays_have_equal_per_frame_state_hashes(runs):
    a, b = (record_from_info(r.info) for r in runs)
    assert len(a.frames) == len(b.frames) > 3000
    assert compare(a, b) is None
    assert a.final_hash == b.final_hash
    print("frames", len(a.frames), "final hash", f"{a.final_hash:08X}")

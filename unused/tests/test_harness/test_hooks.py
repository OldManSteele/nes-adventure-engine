"""Task 13.6 part C1: the call sites of game_start, frame_update, player_damaged and player_death (engine/src/tour.c, flow.c, physics.s; hooks.h; decisions 1, 5 and 8 of
docs/spec-proposals/hooks-13-6.md). The ROM is the hook demo (`nesbuild build games/hook_demo --hooks`, the --hud --boss-probe code base). One emulator run (test_harness/lua/hooks_events.lua) records
every call of the hook functions by exec callbacks (event, arguments, frame) while the route boots, walks through the west Doorway, takes a hit, takes a second hit that the invincibility refuses, and
dies. Checks: game_start is the first call and fires once, with no arguments; frame_update fires once on every frame of a steady stretch and after the logic of the frame (a hit's player_damaged comes before
the frame_update of its frame); player_damaged carries the damage (5, HUD_TEST_STEP) and the Health left; a hit refused by the invincibility fires nothing; a fatal hit fires player_damaged (amount, 0) and
then player_death, once, and nothing more follows from the dead Player; a second ROM whose hooks.yaml leaves these four events out runs the same route with no record of them and every other record equal.
Needs cc65 and Mesen like the other harness tests. Long tests: none (each run is about 10 seconds)."""
from __future__ import annotations
import io
import shutil
from pathlib import Path
import pytest
from harness import load_symbols, run_rom
from nesbuild.build import build_project
from nesbuild.tools import REPO_ROOT
HARNESS_DIR = Path(__file__).resolve().parents[1]
PROJECT = REPO_ROOT / "games" / "hook_demo"
NAME = "hook_demo-hooks"
LUA = (HARNESS_DIR / "lua" / "hooks_events.lua").read_text()
emulator = pytest.mark.emulator
GAME_START, ROOM_ENTER, ROOM_EXIT, FRAME_UPDATE, PLAYER_DAMAGED, PLAYER_DEATH = 0, 1, 2, 3, 7, 8
ANNEX, YARD, DEAD = 0, 1, 6
HIT = 5                                   # HUD_TEST_STEP: the damage of the B test action
REMOVED = ("game_start", "frame_update", "player_damaged", "player_death")
def run_demo(project, root):
    out, err = io.StringIO(), io.StringIO()
    assert build_project(project, root / "build", hooks=True, out=out, err=err) == 0, err.getvalue()
    d = root / "build" / NAME
    result = run_rom(d / f"{NAME}.nes", load_symbols(d / f"{NAME}.lbl"), LUA, timeout_s=50, allow_lag=True)     # Room loads lag by design
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return Route(result.info)
class Route:
    def __init__(self, info):
        self.seq = [tuple(int(v) for v in r.split(":")) for r in info["seq"].split(";") if r]       # (event, a0, a1, frame)
        self.marks = {}
        for m in info["marks"].split(";"):
            name, n, frame, health, state, inv, room = m.split(":")
            self.marks[name] = dict(n=int(n), frame=int(frame), health=int(health), state=int(state), inv=int(inv), room=int(room))
        self.fu = [int(v) for v in info["fu_frames"].split(",") if v]
        self.hook_frames, self.hook_n = int(info["hook_frames"]), int(info["hook_n"])
    def between(self, a, b):
        return self.seq[self.marks[a]["n"]:self.marks[b]["n"]]
    def events(self, a, b):
        return [r[0] for r in self.between(a, b)]
@pytest.fixture(scope="module")
def full(tmp_path_factory):
    return run_demo(PROJECT, tmp_path_factory.mktemp("hooks_full"))
@pytest.fixture(scope="module")
def reduced(tmp_path_factory):
    root = tmp_path_factory.mktemp("hooks_reduced")
    dest = root / "hook_demo"
    shutil.copytree(PROJECT, dest)
    path = dest / "config" / "hooks.yaml"
    lines, kept, skip = path.read_text().splitlines(), [], False
    for line in lines:
        if line.strip().startswith("- event:"):
            skip = line.split(":")[1].strip() in REMOVED
        if not skip:
            kept.append(line)
    path.write_text("\n".join(kept) + "\n")
    return run_demo(dest, root)
@emulator
def test_game_start_is_the_first_call_and_fires_once_with_no_arguments(full):
    assert full.seq[0][:3] == (GAME_START, 0, 0)
    assert [r[0] for r in full.seq].count(GAME_START) == 1
    first_enter = next(i for i, r in enumerate(full.seq) if r[0] == ROOM_ENTER)
    assert first_enter > 0
@emulator
def test_frame_update_fires_once_on_every_frame_of_a_steady_stretch(full):
    a, b = full.marks["boot"]["frame"], full.marks["steady"]["frame"]
    in_stretch = [f for f in full.fu if a < f <= b]
    assert in_stretch == list(range(a + 1, b + 1)), in_stretch
    assert full.hook_frames == len(full.fu) % 256
@emulator
def test_room_enter_and_room_exit_still_fire_in_order_between_game_start_and_frame_updates(full):
    ev = [r for r in full.between("steady", "yard") if r[0] in (ROOM_EXIT, ROOM_ENTER)]
    assert [r[0] for r in ev] == [ROOM_EXIT, ROOM_ENTER]
    assert ev[1][1] == YARD
@emulator
def test_a_hit_fires_player_damaged_with_the_damage_and_the_health_left_before_that_frames_frame_update(full):
    hit = [r for r in full.between("yard", "hit") if r[0] == PLAYER_DAMAGED]
    assert len(hit) == 1
    before = full.marks["yard"]["health"]
    assert hit[0][1:3] == (HIT, before - HIT)
    assert full.marks["hit"]["health"] == before - HIT
    frame = hit[0][3]
    in_frame = [r[0] for r in full.between("yard", "hit") if r[3] == frame and r[0] in (PLAYER_DAMAGED, FRAME_UPDATE)]
    assert in_frame == [PLAYER_DAMAGED, FRAME_UPDATE]
    assert PLAYER_DEATH not in full.events("yard", "hit")
@emulator
def test_a_hit_refused_by_the_invincibility_fires_no_damage_and_no_death(full):
    assert full.marks["hit"]["inv"] > 0
    assert full.marks["refused"]["health"] == full.marks["hit"]["health"]
    ev = full.events("hit", "refused")
    assert PLAYER_DAMAGED not in ev and PLAYER_DEATH not in ev
@emulator
def test_a_fatal_hit_fires_player_damaged_then_player_death_once_and_nothing_after(full):
    assert full.marks["before_fatal"]["health"] == 3
    fatal = [r for r in full.between("before_fatal", "fatal") if r[0] in (PLAYER_DAMAGED, PLAYER_DEATH)]
    assert [r[0] for r in fatal] == [PLAYER_DAMAGED, PLAYER_DEATH]
    assert fatal[0][1:3] == (HIT, 0)
    assert fatal[0][3] == fatal[1][3]
    assert full.marks["fatal"]["state"] == DEAD and full.marks["fatal"]["health"] == 0
    later = full.events("fatal", "dead_later")
    assert PLAYER_DAMAGED not in later and PLAYER_DEATH not in later
    assert [r[0] for r in full.seq].count(PLAYER_DEATH) == 1
@emulator
def test_events_that_hooks_yaml_leaves_out_leave_no_record_and_the_rest_is_unchanged(full, reduced):
    gone = {GAME_START, FRAME_UPDATE, PLAYER_DAMAGED, PLAYER_DEATH}
    assert not gone & {r[0] for r in reduced.seq}
    assert reduced.fu == [] and reduced.hook_frames == 0
    assert [r[:3] for r in reduced.seq] == [r[:3] for r in full.seq if r[0] not in gone]
    for name in full.marks:
        for key in ("health", "state", "room"):
            assert reduced.marks[name][key] == full.marks[name][key], (name, key)


# ---- Task 13.6 part C2: item_collected, ability_acquired and enemy_defeated (a Boss) -----------------------------------------------------------------------------------------------------
LUA_ITEMS = (HARNESS_DIR / "lua" / "hooks_items.lua").read_text()
ENEMY_DEFEATED, ITEM_COLLECTED, ABILITY_ACQUIRED = 4, 5, 6
IE_ABILITY, DYNAMITE = 4, 3                   # the effect kind of the Ability Item (item.c) and the Ability id it grants (items.yaml: dynamite_item, row 0)
BOSS_BIT = 0x80
BOSS_SLOT = 4                                 # MAX_ACTIVE_ENEMIES: the Boss_Slot is the index after the Enemy pool
ITEM_REMOVED = ("enemy_defeated", "item_collected", "ability_acquired")


def run_items(project, root):
    out, err = io.StringIO(), io.StringIO()
    assert build_project(project, root / "build", hooks=True, out=out, err=err) == 0, err.getvalue()
    d = root / "build" / NAME
    result = run_rom(d / f"{NAME}.nes", load_symbols(d / f"{NAME}.lbl"), LUA_ITEMS, timeout_s=50, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return Items(result.info)


class Items:
    def __init__(self, info):
        self.seq = [tuple(int(v) for v in r.split(":")) for r in info["seq"].split(";") if r]       # (event, a0, a1, frame)
        self.marks = {}
        for m in info["marks"].split(";"):
            name, n, frame, boss, mask = m.split(":")
            self.marks[name] = dict(n=int(n), frame=int(frame), boss=int(boss), mask=int(mask))
        self.reward = int(info["reward"])

    def between(self, a, b):
        return self.seq[self.marks[a]["n"]:self.marks[b]["n"]]


@pytest.fixture(scope="module")
def items_full(tmp_path_factory):
    return run_items(PROJECT, tmp_path_factory.mktemp("hooks_items_full"))


@pytest.fixture(scope="module")
def items_reduced(tmp_path_factory):
    root = tmp_path_factory.mktemp("hooks_items_reduced")
    dest = root / "hook_demo"
    shutil.copytree(PROJECT, dest)
    path = dest / "config" / "hooks.yaml"
    kept, skip = [], False
    for line in path.read_text().splitlines():
        if line.strip().startswith("- event:"):
            skip = line.split(":")[1].strip() in ITEM_REMOVED
        if not skip:
            kept.append(line)
    path.write_text("\n".join(kept) + "\n")
    return run_items(dest, root)


@emulator
def test_an_ability_item_fires_item_collected_with_item_and_kind_then_ability_acquired_with_the_ability(items_full):
    got = items_full.between("boot", "item")
    assert [r[:3] for r in got] == [(ITEM_COLLECTED, 0, IE_ABILITY), (ABILITY_ACQUIRED, DYNAMITE, 0)]
    assert got[0][3] == got[1][3]
    assert items_full.marks["item"]["mask"] & (1 << DYNAMITE)             # the hooks see the state after the event


@emulator
def test_a_boss_defeat_fires_enemy_defeated_once_with_the_boss_slot_and_the_boss_id_with_bit_7(items_full):
    got = [r for r in items_full.between("item", "defeated") if r[0] == ENEMY_DEFEATED]
    assert len(got) == 1
    assert got[0][1] == BOSS_SLOT and got[0][2] == BOSS_BIT | 0           # Boss 0
    assert items_full.marks["defeated"]["boss"] == 0


@emulator
def test_enemy_defeated_comes_before_the_item_collected_of_the_boss_reward(items_full):
    assert items_full.reward != 255
    got = [r[:3] for r in items_full.between("item", "reward")]
    assert got == [(ENEMY_DEFEATED, BOSS_SLOT, BOSS_BIT), (ITEM_COLLECTED, 0, IE_ABILITY), (ABILITY_ACQUIRED, DYNAMITE, 0)]


@emulator
def test_events_that_hooks_yaml_leaves_out_fire_nothing_and_the_engine_state_is_the_same(items_full, items_reduced):
    assert items_reduced.seq == []
    for name in items_full.marks:
        for key in ("boss", "mask"):
            assert items_reduced.marks[name][key] == items_full.marks[name][key], (name, key)
# ---- Task 13.6 part D: the order of all nine events in one run, and the respawn ----------------------------------------------------------------------------------------------------------
LUA_ORDER = (HARNESS_DIR / "lua" / "hooks_order.lua").read_text()
class Order:
    def __init__(self, info):
        self.seq = [tuple(int(v) for v in r.split(":")) for r in info["seq"].split(";") if r]       # (event, a0, a1, frame, ph_state, rl_index)
        self.marks = {}
        for m in info["marks"].split(";"):
            name, n, frame = m.split(":")
            self.marks[name] = dict(n=int(n), frame=int(frame))
        self.fu = [int(v) for v in info["fu_frames"].split(",") if v]
        self.tf = [int(v) for v in info["tf"].split(",") if v]
        self.reward, self.rs_room = int(info["reward"]), int(info["rs_room"])
    def between(self, a, b):
        return self.seq[self.marks[a]["n"]:self.marks[b]["n"]]
    def events(self, a, b):
        return [r[0] for r in self.between(a, b)]
@pytest.fixture(scope="module")
def order(tmp_path_factory):
    root = tmp_path_factory.mktemp("hooks_order")
    out, err = io.StringIO(), io.StringIO()
    assert build_project(PROJECT, root / "build", hooks=True, out=out, err=err) == 0, err.getvalue()
    d = root / "build" / NAME
    result = run_rom(d / f"{NAME}.nes", load_symbols(d / f"{NAME}.lbl"), LUA_ORDER, timeout_s=50, allow_lag=True)
    assert result.exit_code == 0 and not result.failed, (result.failed, result.output[-1500:])
    return Order(result.info)
@emulator
def test_all_events_of_one_run_come_in_the_documented_order_with_their_arguments(order):
    """decision 8 of docs/spec-proposals/hooks-13-6.md over one run (the Ability Item, the Boss kill and its reward, the west Doorway, a hit, a fatal hit, the respawn). Eight events fire here;
    enemy_defeated fires only from the Boss: the Enemy site (combat.s) is not in this ROM (no Enemy pool in the --hud base; part C2 builds it in the combat base only), so every enemy_defeated of the run is
    a Boss one (bit 7 of the archetype) and none is an Enemy one."""
    seq = order.seq
    assert seq[0][:3] == (GAME_START, 0, 0) and [r[0] for r in seq].count(GAME_START) == 1               # game_start first, once
    ev = [r[0] for r in seq if r[0] != FRAME_UPDATE]
    assert set(ev) == {GAME_START, ROOM_ENTER, ROOM_EXIT, ENEMY_DEFEATED, ITEM_COLLECTED, ABILITY_ACQUIRED, PLAYER_DAMAGED, PLAYER_DEATH}
    # the Ability Item: item_collected(item, kind) then ability_acquired(ability), same frame
    got = [r for r in order.between("boot", "item")if r[0] != FRAME_UPDATE]
    assert [r[:3] for r in got] == [(ITEM_COLLECTED, 0, IE_ABILITY), (ABILITY_ACQUIRED, DYNAMITE, 0)] and got[0][3] == got[1][3]
    # the Boss kill: enemy_defeated before the reward's item_collected, then its ability_acquired
    kill = [r[:3] for r in order.between("item", "reward") if r[0] != FRAME_UPDATE]
    assert kill == [(ENEMY_DEFEATED, BOSS_SLOT, BOSS_BIT), (ITEM_COLLECTED, 0, IE_ABILITY), (ABILITY_ACQUIRED, DYNAMITE, 0)]
    assert order.reward != 255
    assert all(r[2] & BOSS_BIT for r in seq if r[0] == ENEMY_DEFEATED) and not [r for r in seq if r[0] == ENEMY_DEFEATED and not r[2] & BOSS_BIT]
    # the Doorway: room_exit(old Room) before room_enter(new Room), in the same transition, after game_start
    door = [r for r in order.between("reward", "yard") if r[0] in (ROOM_EXIT, ROOM_ENTER)]
    assert [(r[0], r[1]) for r in door] == [(ROOM_EXIT, ANNEX), (ROOM_ENTER, YARD)]
    # the hit: player_damaged(5, health left); the fatal hit: player_damaged(5, 0) before player_death, one death
    hit = [r for r in order.between("yard", "hit") if r[0] in (PLAYER_DAMAGED, PLAYER_DEATH)]
    assert [(r[0], r[1]) for r in hit] == [(PLAYER_DAMAGED, HIT)] and hit[0][2] == 50 - HIT
    fatal = [r for r in order.between("before_fatal", "fatal") if r[0] in (PLAYER_DAMAGED, PLAYER_DEATH)]
    assert [r[0] for r in fatal] == [PLAYER_DAMAGED, PLAYER_DEATH] and fatal[0][1:3] == (HIT, 0) and fatal[0][3] == fatal[1][3]
    assert [r[0] for r in seq].count(PLAYER_DEATH) == 1
    # the groups follow each other in the order of the route
    first = {e: next(i for i, r in enumerate(seq) if r[0] == e) for e in (GAME_START, ITEM_COLLECTED, ENEMY_DEFEATED, ROOM_EXIT, PLAYER_DAMAGED, PLAYER_DEATH)}
    assert first[GAME_START] < first[ITEM_COLLECTED] < first[ENEMY_DEFEATED] < first[ROOM_EXIT] < first[PLAYER_DAMAGED] < first[PLAYER_DEATH]
@emulator
def test_frame_update_fires_once_per_frame_throughout_the_run(order):
    """Every frame of the run has exactly one frame_update call, the Doorway, the death and the respawn included, except in the stretch 'boot' to 'reward': there the route itself calls item_collect and
    boss_frame through call_bank from wait_frame, which makes the loop pass without waiting, so a frame can hold two passes (the route's doing, not the Engine's)."""
    fu = order.fu
    a, b = order.marks["reward"]["frame"] + 1, fu[-1]
    clean = [f for f in fu if f <= order.marks["boot"]["frame"] or f >= a]
    assert len(clean) == len(set(clean)), "a frame with two frame_update calls"
    assert fu[0] <= 20 and fu == sorted(fu)
    have = set(fu)
    missing = [f for f in list(range(fu[0], order.marks["boot"]["frame"] + 1)) + list(range(a, b + 1)) if f not in have]
    print("frame_update: calls", len(fu), "missing frames outside the injected stretch:", len(missing), missing[:8])
    assert missing == []                                                      # also through the Doorway, the death and the respawn
@emulator
def test_a_respawn_fires_room_enter_after_arrive_and_no_room_exit(order):
    """TF_RESPAWN in the HOOKS build (the stand-in check is test_rules.py::test_a_door_fades_a_respawn_has_no_exit_hook_...): SELECT in the DEAD state starts transition_respawn; the one hook of it is
    room_enter(rs_room) and the Player is on its feet (arrive has run) when the hook reads the state."""
    after = order.between("fatal", "respawned")
    hooks = [r for r in after if r[0] != FRAME_UPDATE]
    assert [(r[0], r[1]) for r in hooks] == [(ROOM_ENTER, order.rs_room)]
    assert ROOM_EXIT not in [r[0] for r in after]
    assert hooks[0][4] != DEAD                                                # ph_state at the call: arrive has stood the Player up

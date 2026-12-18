"""Task 11.6 group check: Boss, items and flags. A scripted Boss fight, a death and respawn, the defeat, the reward and a new game, with the flags checked after each step against a table
written in this file (EXPECTED_A and EXPECTED_B; each row is one step name and its expected values).
No ROM has both a frame loop with the Boss and real Room transitions: the world probe (op 12) calls transition_frame, enemy_frame, spawn_frame and combat_frame but not boss_frame or item_frame, and
the combat probe has boss_frame, item_frame, combat_frame and room_load but no Transition_Scroll or Fade_Transition. So the scenario runs twice on the real ROMs, with the same table columns:
  Run A, the Boss test ROM of games/boss_probe (`nesbuild build games/boss_probe --boss-probe`, probe ops of combat_probe.c): the whole fight. Each game frame is boss_frame (42), combat_frame (24, the real
  Weapon path: wpn_try_fire, proj_spawn, proj_update, proj_hit_targets, boss_on_hit and the Phase_Runner phase check) and item_frame (53). The death is a Room reload (op 38 with cp_b = 1, room_load) without
  boss_new_game, as the 12.2 respawn will do. The harness pins the Boss origin and the Camera each frame so that the shots land (the patrol has its own tests, task 11.2); everything else is the engine.
  Run B, games/boss_world (`nesbuild build games/boss_world --combat-world --boss-probe`, world probe ops): the real Transition_Scroll (hub to start) and Fade_Transition (hub to grapple) into a Boss Room,
  the respawn (op 13, transition_respawn, a fade with boss_room_load and item_room_load) after a death, the defeated Room entered again by scroll and by fade, the Reward_Marker of Room 3 and a new game.
  The defeat, the collect and the new game are written by the harness there (boss_defeat and item_frame are not callable in that ROM; run A covers them with the real code).
Expected values come from games/boss_probe/config (Health 20, three phases at 20, 12 and 5, the heart reward with Collected_Flag 0, the Placed_Items heart 1 and one_up 2 in `climb`), from
games/boss_world and from requirements R32.1 to R32.7, R43.2 to R43.16, R6.13 and R6.16, not from a run. Long tests: none."""
from __future__ import annotations
import io
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project
import test_combat as tc
import test_boss as tb
import test_item as ti
from test_combat import Step, emulator
from test_boss import BOSS, FRAMES

PROJECT = tb.PROJECT
LC_NONE, LC_SPAWNING, LC_ACTIVE, LC_DYING = 0, 1, 2, 5
BS_CARD = 2
START, CLIMB, HUB = 0, 1, 2                      # the Room indices of games/boss_probe
OP_WNEW, OP_TEMP, OP_PINIT, OP_CFRAME, OP_LOAD = 1, 3, 14, 24, 38
OP_EFRAME, OP_NEW, OP_BFRAME, OP_CREATE, OP_IFRAME = 28, 40, 42, 51, 53
LASSO_ITEM, LASSO_BIT = 3, 1 << 4                                 # item_table row of lasso_item (name order), Ability id 4 of the Lasso
PHASES = BOSS["params"]["phases"]
THRESHOLDS = [p["health_threshold"] for p in PHASES]             # 20, 12, 5
BX, BY = 500, 154                                                # the pinned Boss origin (the floor row of `start` is y 176; the hitbox is 10 x 22)
PLX, PLY = 560, 160                                              # the Player: standing right of the Boss, facing left
CAM = 400
HEART, ONE_UP = 1, 4
HEART_FLAG, ONE_UP_FLAG, REWARD_FLAG = 1, 2, 0
NONE = 0xFF
SLOT = [("boss_state", 1), ("boss_def", 1), ("boss_health", 1), ("boss_x", 2), ("boss_y", 2), ("boss_timer", 1), ("boss_flag_idx", 1), ("boss_reserve", 8), ("defeated_flags", 4),
        ("boss_seen", 1), ("boss_seen_flags", 4), ("tr_sealed", 1), ("collected_flags", 32), ("ability_mask", 2), ("ph_health", 1), ("item_id", 6), ("item_cf", 6), ("item_fl", 6),
        ("item_xlo", 6), ("item_xhi", 6), ("item_ylo", 6), ("item_yhi", 6), ("proj_kind", 8), ("proj_xlo", 8), ("proj_xhi", 8), ("proj_ylo", 8), ("proj_yhi", 8), ("proj_vx", 8), ("boss_armor", 1), ("boss_flags", 1), ("cp_r", 1), ("cp_n", 1), ("item_retry", 1)]
ENTRIES = '{"_enemy_frame","_boss_frame","_combat_frame","_item_frame"}'


class Built:
    def __init__(self, root):
        self.report = io.StringIO()
        assert build_project(PROJECT, root / "build", boss=True, out=self.report, err=io.StringIO()) == 0
        out = root / "build" / "boss_probe-boss"
        self.rom = out / "boss_probe-boss.nes"
        self.sym = load_symbols(out / "boss_probe-boss.lbl")
        self.bytes = self.rom.stat().st_size
        self.map = (out / "boss_probe-boss.map").read_text()


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("boss_group"))


def parse(text):
    size = sum(c for _, c in SLOT)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row, at = {}, 0
        for name, c in SLOT:
            row[name] = list(data[at:at + c])
            at += c
        row["cycles"] = int(rec[2 * size:], 16)
        out.append(row)
    return out


def play(b, steps, timeout_s=300):
    result = run_rom(b.rom, b.sym, ti.lua_steps(steps, slot=SLOT, entries=ENTRIES), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    rec = parse(result.info["records"])
    assert len(rec) == len(steps)
    return rec


def u16(row, lo, hi=None):
    return row[lo][0] | row[lo][1] << 8


def phase_of(health):
    """The Phase_Runner phase of a Health value (R33.7): the number of phases after the first whose health_threshold is at or above it."""
    return sum(1 for th in THRESHOLDS[1:] if health <= th)


class Seq:
    """The steps of run A and the index of each named step."""
    def __init__(self):
        self.steps, self.at, self.pad_left = [], {}, tc.pl_writes(PLX, PLY, left=True)

    def add(self, key, op, a=0, b=0, w=()):
        if key:
            assert key not in self.at, key
            self.at[key] = len(self.steps)
        self.steps.append(Step(op, a, b, list(w)))
        return len(self.steps) - 1

    def new_game(self, key):
        """A new game: wpn_new_game(pistol), proj_init, boss_new_game (flags, Items pool, Health)."""
        self.add(None, OP_WNEW, tc.PISTOL, w=[("ph_paused", 0, 0, 1), ("ph_state", 0, 0, 1), ("ability_mask", 0, 0, 2)])
        self.add(None, OP_PINIT)
        k = self.add(key, OP_NEW, w=[("cp_n", 0, 0, 1), ("ph_health", 0, 30, 1), ("enemy_rand_state", 0, 0x1234, 2)])
        self.arm()
        return k

    def arm(self):
        """The Temporary_Weapon buckshot (damage 3, Armor_Piercing_Level 1: the Boss has Armor_Level 1, the pistol is deflected), 30 uses."""
        return self.add(None, OP_TEMP, tb._TEMPS.index("buckshot"), 30)

    def load(self, key, room):
        return self.add(key, OP_LOAD, room, 1, w=tc.pl_writes(PLX, PLY, left=True) + [("cam_x", 0, CAM, 2), ("vcam_y", 0, 0, 2)])

    def frame(self, key=None, fire=False, pin=True, px=None, py=None):
        """One game frame: enemy_frame (28; the Enemy projectiles), boss_frame (Boss origin pinned), combat_frame (pad 0, the attack press when fire) and item_frame. Returns the index of the last step."""
        w = [("boss_x", 0, BX, 2), ("boss_y", 0, BY, 2)] if pin else []
        self.add(None, OP_EFRAME)
        self.add(None, OP_BFRAME, w=w)
        pl = (tc.pl_writes(PLX if px is None else px, PLY, left=True) if py is None else ti.player(px, py)) + [("cam_x", 0, CAM, 2), ("vcam_y", 0, 0, 2)]
        self.add(None, OP_CFRAME, 0, 1 if fire else 0, w=pl)
        return self.add(key, OP_IFRAME)

    def frames(self, n, **kw):
        return [self.frame(**kw) for _ in range(n)]


VOLLEY_GAP = 60          # frames between two presses: each Shooter phase (fire_interval 45 and 30) fires between two volleys


def volleys(s, tag, n, first_key=None):
    """n presses of the buckshot (3 pellets), each followed by VOLLEY_GAP - 1 frames; the step after each gap is named `{tag}_v{k}`."""
    for k in range(1, n + 1):
        s.frame(fire=True)
        s.frames(VOLLEY_GAP - 2)
        s.frame(f"{tag}_v{k}")


def script_a():
    s = Seq()
    s.new_game("new")
    s.load("load_climb", CLIMB)
    s.frame("climb_idle", px=1000)                                    # nobody near an Item
    s.frame("collect_placed", px=91, py=400)                                  # the Player overlaps the heart (Collected_Flag 1) at x 96: collected on this frame
    s.load("enter", START)                                            # room_load of the Boss Room: Boss spawning, sealed, title card
    s.frames(FRAMES - 2)
    s.frame("card_last")
    s.frame("title_over")
    volleys(s, "f1", 3)                                               # health 20 to 14 (phase 0), 8 (phase 1), 2 (phase 2)
    s.add("death1", 0, w=[("ph_health", 0, 0, 1)])                    # the Player is dead: the next step is the respawn, a Room reload without boss_new_game
    s.add("respawn1", OP_LOAD, START, 1, w=tc.pl_writes(PLX, PLY, left=True) + [("cam_x", 0, CAM, 2), ("vcam_y", 0, 0, 2), ("ph_health", 0, 30, 1)])
    s.arm()                                                           # the Weapons come back at the respawn (12.2): the harness hands the buckshot out again
    s.frames(2)
    s.frame("active2")
    volleys(s, "f2", 3)                                               # health 14, 8, 2
    s.frame(fire=True)                                                # the killing volley
    s.frames(30)
    s.frame("dying")
    s.frames(BOSS_DEFEAT_FRAMES + 2)
    s.frame("defeated")
    s.frame("reward_waits", px=1000)                                  # the reward lies there; nobody collects it
    s.frame("collect", px=500, py=BY)                                        # the Player overlaps it: Collected_Flag 0 set on this frame
    s.frame("after_collect", px=1000)
    s.add("death2", 0, w=[("ph_health", 0, 0, 1)])
    s.add("respawn2", OP_LOAD, START, 1, w=tc.pl_writes(PLX, PLY, left=True) + [("cam_x", 0, CAM, 2), ("vcam_y", 0, 0, 2), ("ph_health", 0, 30, 1)])
    s.frames(3)
    s.frame("respawn2_later")
    s.load("away", HUB)                                               # a Direct_Load out and back
    s.load("back", START)
    s.frame("back_frame")
    s.load("climb_again", CLIMB)                                      # the placed heart stays collected, the one_up is still there
    s.new_game("new_game")
    s.load("enter_again", START)
    s.load("hub_gate", HUB)                                           # the hub has the Ability_Gate lasso_gate: an Ability pickup changes the mask, the gate and the flags on one frame
    s.add("lasso_made", OP_CREATE, LASSO_ITEM, 0, w=[("cp_x", 0, 100, 2), ("cp_y", 0, 100, 2)])
    s.frame("lasso_far", px=1000)
    s.frame("lasso_taken", px=100, py=100)
    s.new_game("new_game2")
    return s


BOSS_DEFEAT_FRAMES = 60                                               # boss.h BOSS_DEFEAT_FRAMES (the placeholder defeat animation)


def observe(r):
    """One table row of a record: (defeated, collected, sealed, seen_flags, card, lifecycle, health, phase, live Items as (id, Collected_Flag), ability mask)."""
    live = sorted((r["item_id"][i], r["item_cf"][i]) for i in range(6) if r["item_id"][i] != NONE)
    assert not any(r["defeated_flags"][1:]) and not any(r["collected_flags"][1:]) and not any(r["boss_seen_flags"][1:])
    return (r["defeated_flags"][0], r["collected_flags"][0], r["tr_sealed"][0], r["boss_seen_flags"][0], (r["boss_seen"][0] & BS_CARD) >> 1, r["boss_state"][0] >> 5,
            r["boss_health"][0], r["boss_reserve"][1], tuple(live), u16(r, "ability_mask"))


def match(got, want):
    return all(w is None or g == w for g, w in zip(got, want))


# The expected table of run A. Columns: (defeated_flags, collected_flags, tr_sealed, boss_seen_flags, title card, Boss lifecycle, Boss Health, Phase_Runner phase, live Items (id, Collected_Flag), Ability_Mask).
# The respawn creates the Boss active at once: the title card was shown before (R31.5). None: not checked (no Boss in the slot). Lifecycle 0 none, 1 spawning, 2 active, 5 dying. Health: the buckshot has damage 3 and 3 pellets, two of them land on the Boss a volley (20, 14, 8, 2);
# the phase is that of the Health (thresholds 20, 12, 5). Items: heart id 1 and one_up id 4 are the Placed_Items of `climb` (Collected_Flags 1 and 2), the heart (1, 0) is the Boss reward.
EXPECTED_A = [
    # step name           def coll   seal seen card  lc          health phase  items                 ability
    ("new",              (0, 0b000, 0, 0, 0, LC_NONE,     None, None, (),                  0)),
    ("load_climb",       (0, 0b000, 0, 0, 0, LC_NONE,     None, None, ((1, 1), (4, 2)),    0)),
    ("climb_idle",       (0, 0b000, 0, 0, 0, LC_NONE,     None, None, ((1, 1), (4, 2)),    0)),
    ("collect_placed",   (0, 0b010, 0, 0, 0, LC_NONE,     None, None, ((4, 2),),           0)),
    ("enter",            (0, 0b010, 1, 1, 1, LC_SPAWNING, 20,   0,    (),                  0)),
    ("card_last",        (0, 0b010, 1, 1, 1, LC_SPAWNING, 20,   0,    (),                  0)),
    ("title_over",       (0, 0b010, 1, 1, 0, LC_ACTIVE,   20,   0,    (),                  0)),
    ("f1_v1",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   14,   0,    (),                  0)),
    ("f1_v2",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   8,    1,    (),                  0)),
    ("f1_v3",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   2,    2,    (),                  0)),
    ("death1",           (0, 0b010, 1, 1, 0, LC_ACTIVE,   2,    2,    (),                  0)),
    ("respawn1",         (0, 0b010, 1, 1, 0, LC_ACTIVE  , 20,   0,    (),                  0)),
    ("active2",          (0, 0b010, 1, 1, 0, LC_ACTIVE,   20,   0,    (),                  0)),
    ("f2_v1",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   14,   0,    (),                  0)),
    ("f2_v2",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   8,    1,    (),                  0)),
    ("f2_v3",            (0, 0b010, 1, 1, 0, LC_ACTIVE,   2,    2,    (),                  0)),
    ("dying",            (0, 0b010, 1, 1, 0, LC_DYING,    0,    2,    (),                  0)),
    ("defeated",         (1, 0b010, 0, 1, 0, LC_NONE,     None, None, ((1, 0),),           0)),
    ("reward_waits",     (1, 0b010, 0, 1, 0, LC_NONE,     None, None, ((1, 0),),           0)),
    ("collect",          (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("after_collect",    (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("death2",           (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("respawn2",         (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("respawn2_later",   (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("away",             (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("back",             (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("back_frame",       (1, 0b011, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("climb_again",      (1, 0b011, 0, 1, 0, LC_NONE,     None, None, ((4, 2),),           0)),
    ("new_game",         (0, 0b000, 0, 0, 0, LC_NONE,     None, None, (),                  0)),
    ("enter_again",      (0, 0b000, 1, 1, 1, LC_SPAWNING, 20,   0,    (),                  0)),
    ("hub_gate",         (0, 0b000, 0, 1, 0, LC_NONE,     None, None, (),                  0)),
    ("lasso_made",       (0, 0b000, 0, 1, 0, LC_NONE,     None, None, None,                0)),
    ("lasso_far",        (0, 0b000, 0, 1, 0, LC_NONE,     None, None, None,                0)),
    ("lasso_taken",      (0, 0b000, 0, 1, 0, LC_NONE,     None, None, (),                  LASSO_BIT)),
    ("new_game2",        (0, 0b000, 0, 0, 0, LC_NONE,     None, None, (),                  0)),
]


@pytest.fixture(scope="module")
def run_a(built):
    s = script_a()
    rec = play(built, s.steps)
    return s, rec


@emulator
def test_run_a_the_flags_after_each_step_match_the_table(run_a):
    s, rec = run_a
    assert [k for k, _ in EXPECTED_A] == [k for k in s.at if k in dict(EXPECTED_A)], "the table lists the named steps in order"
    for key, want in EXPECTED_A:
        got = observe(rec[s.at[key]])
        assert match(got, want), (key, got, want)


def life(s, rec, first, last):
    """The records of the game frames (the item_frame step of each) from the step named `first` to the step named `last`."""
    return [rec[i] for i in range(s.at[first], s.at[last] + 1) if s.steps[i].op == OP_IFRAME]


@emulator
def test_run_a_the_phase_follows_the_health_and_never_goes_backward(run_a):
    """R33.7: in each Boss life the Health only falls, the phase is that of the Health on every active frame and never decreases; the fight passes through phases 0, 1 and 2."""
    s, rec = run_a
    for first, last in (("title_over", "death1"), ("respawn1", "dying")):
        rows = [r for r in life(s, rec, first, last) if r["boss_state"][0] >> 5 == LC_ACTIVE]
        healths = [r["boss_health"][0] for r in rows]
        phases = [r["boss_reserve"][1] for r in rows]
        assert healths == sorted(healths, reverse=True) and phases == sorted(phases)
        assert all(p == phase_of(h) for h, p in zip(healths, phases)), (first, set(zip(healths, phases)))
        assert set(phases) == {0, 1, 2}, first
    assert phase_of(20) == 0 and phase_of(12) == 1 and phase_of(5) == 2 and phase_of(13) == 0


@emulator
def test_run_a_the_shooter_attack_fires_and_the_player_takes_a_hit(run_a):
    """R33.8: a Shooter phase creates Enemy projectiles (slots 4 to 7 of proj_kind) and one of them reaches the Player, whose Health falls by the weapon's damage (2) while the flags stay."""
    s, rec = run_a
    fight = life(s, rec, "title_over", "death1")
    fired = [i for i, r in enumerate(fight) if any(r["proj_kind"][4:8])]
    assert fired and all(fight[i]["boss_reserve"][1] >= 1 for i in fired), "no shot in phase 0, the first phase has no attack"
    health = [r["ph_health"][0] for r in fight]
    assert health[0] == 40 and health[-1] == 40 - 2 and health == sorted(health, reverse=True)
    assert all(r["defeated_flags"][0] == 0 and r["collected_flags"][0] == 0b10 for r in fight)


@emulator
def test_run_a_a_death_and_the_reload_leave_the_flags_alone_and_recreate_the_boss_without_the_card(run_a):
    """R32.6: the Room reload without boss_new_game: the flags of the step before are those after, the Boss is back at full Health in phase 0, sealed, active, and no frame shows the card."""
    s, rec = run_a
    before, after = observe(rec[s.at["death1"]]), observe(rec[s.at["respawn1"]])
    assert before[:4] == after[:4] and before[9] == after[9]
    assert after[5:8] == (LC_ACTIVE, BOSS["health"], 0) and after[2] == 1
    assert all((r["boss_seen"][0] & BS_CARD) == 0 for r in life(s, rec, "respawn1", "defeated"))
    assert rec[s.at["respawn1"]]["ph_health"] == [30]
    before, after = observe(rec[s.at["death2"]]), observe(rec[s.at["respawn2"]])
    assert before == after and rec[s.at["respawn2"]]["boss_state"] == [0]


@emulator
def test_run_a_the_reward_is_created_once_at_the_defeat_and_collected_on_the_frame_of_the_overlap(run_a):
    """R32.3, R43.4 to R43.8: Defeated_Flag, unseal and the reward appear on the same frame; exactly one reward until it is collected; its Collected_Flag sets on the frame of the overlap and the heart
    restores 10 Health; the Placed_Item collected earlier stays collected; no reward again."""
    s, rec = run_a
    rows = life(s, rec, "dying", "after_collect")
    def rewards(r):
        return [i for i in range(6) if r["item_id"][i] != NONE and r["item_cf"][i] == 0]
    first = next(k for k, r in enumerate(rows) if r["defeated_flags"][0])
    assert all(not rewards(r) and r["tr_sealed"][0] == 1 for r in rows[:first]), "no reward and the seal on while the Boss lives or dies"
    assert not rows[first]["tr_sealed"][0] and rows[first]["boss_state"][0] == 0 and len(rewards(rows[first])) == 1
    collect = next(k for k, r in enumerate(rows) if r["collected_flags"][0] & 1)
    assert all(len(rewards(r)) == 1 for r in rows[first:collect]), "exactly one reward from the defeat to the collect"
    got = rewards(rows[first])[0]
    x = rows[first]["item_xlo"][got] | rows[first]["item_xhi"][got] << 8
    y = rows[first]["item_ylo"][got] | rows[first]["item_yhi"][got] << 8
    assert (x, y) == (rows[0]["boss_x"][0] | rows[0]["boss_x"][1] << 8, rows[0]["boss_y"][0]), "the Reward_Position is the Boss position of the defeat (the Boss has no Reward_Position)"
    assert not rewards(rows[collect]) and all(not rewards(r) for r in rows[collect:])
    assert rows[collect]["ph_health"][0] == rows[collect - 1]["ph_health"][0] + 10, "the effect applies on the frame of the flag"
    assert all(r["collected_flags"][0] == 0b011 for r in rows[collect:])
    assert rec[s.at["collect"]] is rows[collect] or observe(rec[s.at["collect"]])[1] == 0b011


@emulator
def test_run_a_flags_only_grow_between_a_new_game_and_the_next(run_a):
    """R6.13, R6.16, R32.3: from the first step to the step before the second new game no bit of defeated_flags or collected_flags clears; the second new game clears both and the title card bit."""
    s, rec = run_a
    end = s.at["new_game"]
    for i in range(s.at["new"] + 1, end):
        a, b = rec[i - 1], rec[i]
        for name in ("defeated_flags", "collected_flags", "boss_seen_flags"):
            assert all(x & y == x for x, y in zip(a[name], b[name])), (i, name)
    r = rec[end]
    assert not any(r["defeated_flags"]) and not any(r["collected_flags"]) and not any(r["boss_seen_flags"]) and r["boss_state"] == [0] and r["boss_seen"] == [0]
    assert rec[s.at["enter_again"]]["boss_seen"][0] & BS_CARD, "the card shows again after a new game"


@emulator
def test_run_a_the_frame_cycles_of_a_slice_with_a_boss_fight_fit_the_frame(run_a):
    """The cost of one game frame of the fight (enemy_frame, boss_frame, combat_frame and item_frame, each timed from its first instruction to its return) stays under the NTSC frame, 29,780 cycles
    (R6.1); the slice has no draw and no HUD (the boss bar's budget is test_hud_boss.py); the Lasso pickup frame, with ability_grant and gate_update inside item_frame, is added to the worst of the other three."""
    s, rec = run_a
    fight = [i for i in range(s.at["title_over"], s.at["death1"]) if s.steps[i].op in (OP_EFRAME, OP_BFRAME, OP_CFRAME, OP_IFRAME)]
    per = {}
    for i in fight:
        if rec[i]["cycles"]:                                          # a call with an NMI inside is not timed (cycles 0)
            per.setdefault(s.steps[i].op, []).append(rec[i]["cycles"])
    assert set(per) == {OP_EFRAME, OP_BFRAME, OP_CFRAME, OP_IFRAME} and all(len(v) > 100 for v in per.values())
    worst = {op: max(v) for op, v in per.items()}
    assert sum(worst.values()) < 29780, worst
    take = rec[s.at["lasso_taken"]]["cycles"]
    assert 0 < take and take + sum(v for op, v in worst.items() if op != OP_IFRAME) < 29780, take
    print("LASSO item_frame", take, "plain", worst[OP_IFRAME])
    print("CYCLES", {op: (max(v), sum(v) // len(v), len(v)) for op, v in per.items()}, "sum of the worst", sum(worst.values()))


# ================================================================================================ run B: real Transition_Scroll, Fade_Transition and respawn on games/boss_world
import test_transition_boss as ttb
from test_transition_boss import BSeq, items as live_items, state as lifecycle
from test_world import Step as WStep, play as wplay

WSTART, WHUB, WGRAPPLE = 0, 1, 3
LEFT, RIGHT = 0x02, 0x01
READS_B = ttb.READS + [("ability_mask", 0, 2)]
PLACED_B = [(88, 160, 1), (168, 160, 2)]                          # the two Placed_Items of the hub: heart, Collected_Flags 1 and 2
REWARD_START, REWARD_MARKER = (400, 160, 0), (304, 160, 3)        # the Boss position of the blob (no Reward_Position) and the Reward_Marker of Room 3
NEW_GAME_WRITES = [("boss_seen", 0, 0, 1), ("boss_seen_flags", 0, 0, 4), ("boss_state", 0, 0, 1), ("tr_sealed", 0, 0, 1), ("defeated_flags", 0, 0, 4), ("item_defroom", 0, 0xFF, 1),
                   ("collected_flags", 0, 0, 4), ("ability_mask", 0, 0, 2)]
DIE = [("ph_health", 0, 0, 1)]


class SeqB(BSeq):
    """BSeq (a new game before the first load) with named marks on the op 12 frame that ends each stretch."""
    def __init__(self, *a):
        super().__init__(*a)
        self.at = {"new": 1}

    def stretch(self, key, n):
        self.frames(n)
        self.at[key] = len(self.steps) - 2                         # the last op 12 step (op 8, wait_frame, follows it)

    def crossing(self, key, x, y, pad, frames):
        self.trigger(x, y, pad)
        self.stretch(key, frames)

    def respawn_in(self, key, room, x=24, y=152, frames=220):
        self.add(WStep(0, list(DIE)))
        self.respawn(room, x, y)
        self.stretch(key, frames)

    def write(self, *w):
        self.add(WStep(0, list(w)))
        self.add(WStep(8))


def script_b(b):
    s = SeqB(b, WHUB, 12, 152)
    s.stretch("hub", 8)
    s.crossing("scroll_in", 4, 152, LEFT, 220)                     # hub.west: the Transition_Scroll into the Boss Room `start`
    s.respawn_in("respawn1", WSTART)                               # the Player dies in the fight: transition_respawn reloads the Room (a fade), the flags stay
    s.write(("boss_state", 0, 0, 1), ("tr_sealed", 0, 0, 1), ("defeated_flags", 0, 1, 1))     # boss_defeat: the slot free, unsealed, Defeated_Flag 0 (the reward comes with the next load)
    s.stretch("defeated", 2)
    s.respawn_in("respawn2", WSTART)                               # the reward is created in the load at the Boss position of the blob
    s.write(("collected_flags", 0, 1, 1))                          # the collect of the reward (item_frame, run A): Collected_Flag 0
    s.respawn_in("respawn3", WSTART)                               # no Boss, no reward
    s.crossing("scroll_out", 756, 152, RIGHT, 220)                 # the Transition_Scroll to the hub and back
    s.crossing("scroll_back", 4, 152, LEFT, 220)
    s.crossing("hub_again", 756, 152, RIGHT, 220)
    s.crossing("fade_in", 240, 152, RIGHT, 600)                    # hub.east: the Fade_Transition into the Boss Room `grapple` (Defeated_Flag 1)
    s.respawn_in("respawn_g1", WGRAPPLE, 24, 152)
    s.write(("boss_state", 0, 0, 1), ("tr_sealed", 0, 0, 1), ("defeated_flags", 0, 3, 1))
    s.stretch("defeated_g", 2)
    s.respawn_in("respawn_g2", WGRAPPLE, 24, 152)                  # the reward at the Reward_Marker, Collected_Flag 3
    s.write(("collected_flags", 0, 0b1001, 1))
    s.respawn_in("respawn_g3", WGRAPPLE, 24, 152)
    s.crossing("fade_out", 4, 152, LEFT, 600)                      # the Fade_Transition to the hub and back
    s.crossing("fade_back", 240, 152, RIGHT, 600)
    s.write(*NEW_GAME_WRITES)                                      # a new game: boss_new_game and item_new_game cleared by the harness (no probe operation for it in this ROM)
    s.stretch("new_game", 2)
    s.add(WStep(3, [("ph_x", 1, 24, 2), ("ph_y", 1, 152, 2)], room=WSTART))   # Direct_Load of the Boss Room
    s.add(WStep(8))
    s.stretch("enter_again", 3)
    return s


# The expected table of run B. Columns: (defeated_flags, collected_flags, tr_sealed, boss_seen_flags, title card, Boss lifecycle (1 spawning, 2 active), live Items (x, y, Collected_Flag), Ability_Mask).
# In this ROM no boss_frame runs, so a Boss created while the card is on stays spawning; a Boss created after the card was shown is active at once.
EXPECTED_B = [
    ("new",          (0, 0b0000, 0, 0b00, 0, LC_NONE,     [],                0)),
    ("hub",          (0, 0b0000, 0, 0b00, 0, LC_NONE,     PLACED_B,          0)),
    ("scroll_in",    (0, 0b0000, 1, 0b01, 1, LC_SPAWNING, [],                0)),
    ("respawn1",     (0, 0b0000, 1, 0b01, 0, LC_ACTIVE,   [],                0)),
    ("defeated",     (1, 0b0000, 0, 0b01, 0, LC_NONE,     [],                0)),
    ("respawn2",     (1, 0b0000, 0, 0b01, 0, LC_NONE,     [REWARD_START],    0)),
    ("respawn3",     (1, 0b0001, 0, 0b01, 0, LC_NONE,     [],                0)),
    ("scroll_out",   (1, 0b0001, 0, 0b01, 0, LC_NONE,     PLACED_B,          0)),
    ("scroll_back",  (1, 0b0001, 0, 0b01, 0, LC_NONE,     [],                0)),
    ("hub_again",    (1, 0b0001, 0, 0b01, 0, LC_NONE,     PLACED_B,          0)),
    ("fade_in",      (1, 0b0001, 1, 0b11, 1, LC_SPAWNING, [],                0)),
    ("respawn_g1",   (1, 0b0001, 1, 0b11, 0, LC_ACTIVE,   [],                0)),
    ("defeated_g",   (3, 0b0001, 0, 0b11, 0, LC_NONE,     [],                0)),
    ("respawn_g2",   (3, 0b0001, 0, 0b11, 0, LC_NONE,     [REWARD_MARKER],   0)),
    ("respawn_g3",   (3, 0b1001, 0, 0b11, 0, LC_NONE,     [],                0)),
    ("fade_out",     (3, 0b1001, 0, 0b11, 0, LC_NONE,     PLACED_B,          0)),
    ("fade_back",    (3, 0b1001, 0, 0b11, 0, LC_NONE,     [],                0)),
    ("new_game",     (0, 0b0000, 0, 0b00, 0, LC_NONE,     [],                0)),
    ("enter_again",  (0, 0b0000, 1, 0b01, 1, LC_SPAWNING, [],                0)),
]


def observe_b(r):
    return (r["defeated_flags"], r["collected_flags"], r["tr_sealed"], r["boss_seen_flags"], (r["boss_seen"] & BS_CARD) >> 1, lifecycle(r), [i[:3] for i in live_items(r)], r["ability_mask"])


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return ttb.Built(tmp_path_factory.mktemp("bgroup_world"))


@pytest.fixture(scope="module")
def run_b(world):
    s = script_b(world)
    recs, _ = wplay(world, s.steps, READS_B, timeout_s=900)
    return s, recs


@emulator
def test_run_b_the_flags_after_each_step_match_the_table(run_b):
    s, rec = run_b
    assert [k for k, _ in EXPECTED_B] == list(s.at), "the table lists the marks in order"
    for key, want in EXPECTED_B:
        got = observe_b(rec[s.at[key]])
        assert got == want, (key, got, want)


@emulator
def test_run_b_a_death_recreates_the_boss_at_full_health_and_changes_no_flag(run_b):
    """R32.6: the respawn into the Boss Room (op 13) after the fight leaves every flag as it was and makes a Boss at full Health, sealed, with no title card; after the defeat it makes none."""
    s, rec = run_b
    full = yaml.safe_load((ttb.PROJECT / "config" / "bosses.yaml").read_text())["bosses"][0]["health"]
    for before, after in (("scroll_in", "respawn1"), ("fade_in", "respawn_g1")):
        b, a = observe_b(rec[s.at[before]]), observe_b(rec[s.at[after]])
        assert b[:4] == a[:4] and b[7] == a[7] and a[2] == 1 and a[4] == 0
        assert rec[s.at[after]]["boss_health"] == full > 0
    for before, after in (("respawn2", "respawn3"), ("respawn_g2", "respawn_g3")):
        assert rec[s.at[after]]["boss_state"] == 0 and rec[s.at[after]]["tr_sealed"] == 0


@emulator
def test_run_b_the_defeated_flags_and_collected_flags_survive_every_room_change_and_a_new_game_clears_them(run_b):
    """R32.5, R43.10, R43.16: no bit of the flags clears from the first load to the step before the new game, whatever the Room change (scroll, fade, respawn); the new game clears all."""
    s, rec = run_b
    marks = [s.at[k] for k, _ in EXPECTED_B if k not in ("new_game", "enter_again")]
    for a, b in zip(marks, marks[1:]):
        for name in ("defeated_flags", "collected_flags", "boss_seen_flags"):
            assert rec[b][name] & rec[a][name] == rec[a][name], (a, b, name)
    r = rec[s.at["new_game"]]
    assert r["defeated_flags"] == r["collected_flags"] == r["boss_seen_flags"] == r["boss_seen"] == r["boss_state"] == r["ability_mask"] == 0

"""Task 8.6: the movement and collision properties P7, P8, P9 and P12 together (R15.13, R16.17 to R16.20, R17.16, R17.17, R22.11; design 8).

Tasks 8.2 to 8.5 each have tests that check their own properties alone (the guide docs/engineering-notes/task-08/8.6-movement-and-collision-properties.md maps every
criterion to the test that proves it). This file adds what no single task's tests do:
  1. P7 for several physics files and several hold lengths of the jump button (the test of 8.3 uses the template's one physics file);
  2. mixed play: 50 random sequences of 3,600 steps that combine ground jumps, Coyote_Time jumps, buffered jumps, extra airborne jumps, damage with
     Knockback and invincibility, Drop_Through, pause (Start) and state requests, with P7 to P9 and P12 checked together on every step.
The ROM is the view-only ROM of games/template (or a copy with another physics file); the probe and the Lua script are those of test_player_damage.py."""
import shutil
import random

import pytest
import yaml
from harness import player_states as ps
from nesbuild.physics import PhysicsParams, physics_report, simulate_jump
from test_physics_step import (EV_JUMP, EV_LANDED, EV_LOST, EV_PRESS, PAD_A, PAD_B, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_SELECT, PAD_START, PAD_UP,  # noqa: F401
                               REPO, STANDING, Run, build, check_p9, constants, hero_hitbox, normal, play as play_plain, random_pads, random_room,  # noqa: F401
                               random_start, rows13, stand_y)

emulator = pytest.mark.emulator

# ------------------------------------------------------------------------------------------------ P7 over several physics files

# (gravity, initial jump velocity, release multiplier, walking speed, terminal velocity): each full jump lies in the 16 to 96 pixels that R15.10 allows and
# every value is a multiple of 1/256. The first column of the comment is the Full_Jump height the Build_Tool reports.
P7_FILES = [
    (0.0625, 3.0, 2.0, 1.0, 8.0),       # about 72 px: the lowest Gravity, a long jump
    (1.0, 6.5, 4.0, 2.0, 16.0),         # about 19 px: the highest Gravity, a short jump, the largest fall speed
    (0.125, 2.5, 1.0, 1.5, 4.0),        # about 25 px: release multiplier 1.0 (a Tap_Jump rises as far as a Full_Jump)
    (0.5, 8.0, 8.0, 4.0, 12.0),         # about 64 px: the largest jump velocity and the largest release multiplier
    (0.1875, 5.0, 3.0, 0.5, 6.0),       # about 66 px: a Gravity that is not a power of two
    (0.3125, 4.0, 1.5, 3.0, 5.0),       # about 25 px: a release Gravity with a fraction (0.46875)
]
HOLDS = [1, 2, 3, 4, 6, 9, 15, None]    # frames that the jump button is held, counting the frame of the press; None: held for the whole jump


def physics_text(values):
    g, v, mult, walk, term = values
    return (f"walking_speed: {walk}\nterminal_fall_velocity: {term}\nlanding_frames: 4\ngravity: {g}\ninitial_jump_velocity: {v}\n"
            f"release_gravity_multiplier: {mult}\n")


@pytest.fixture(scope="module")
def p7_roms(tmp_path_factory):
    """One ROM for each physics file of P7_FILES, built once."""
    out = []
    for i, values in enumerate(P7_FILES):
        root = tmp_path_factory.mktemp(f"p7_{i}")
        project = root / "template"
        shutil.copytree(REPO / "games" / "template", project)
        (project / "config" / "physics.yaml").write_text(physics_text(values))
        out.append((values, build(root, project)))
    return out


@emulator
def test_p7_full_and_tap_jump_heights_match_the_model_for_several_physics_files_and_hold_lengths(p7_roms):
    """R15.13 and R16.20 (P7), for all of 6 valid physics files (the Gravity, jump velocity and release multiplier extremes among them) and 8 hold lengths of the
    jump button each: the height that the Engine's jump from a standing start reaches equals the height of the Build_Tool model (`simulate_jump`) exactly,
    so it is within the 1 pixel of R15.13 of the Physics_Report for the Full_Jump (hold of None) and the Tap_Jump (hold of 1); the height never falls as the
    button is held longer, and a Tap_Jump is never higher than a Full_Jump (R16.20)."""
    hb = hero_hitbox()
    room = rows13()
    ground = stand_y(12, hb)
    total = 0
    for values, built in p7_roms:
        text = physics_text(values)
        report = physics_report(yaml.safe_load(text))
        params = PhysicsParams.from_values(yaml.safe_load(text))
        assert 16 <= report.full_jump_px <= 96, values
        frames = simulate_jump(params).frames + 8
        runs = [Run(room, x=64, y=ground, flags=STANDING, pads=[PAD_A] * (frames if h is None else h) + [0] * (frames - (frames if h is None else h)))
                for h in HOLDS]
        play_plain(built, runs)
        rises = []
        for h, run in zip(HOLDS, runs):
            rise = ground * 256 - min(s.y * 256 + s.yf for s in run.steps)
            assert rise == simulate_jump(params, held_frames=h).apex, (values, h, rise)
            rises.append(rise)
            total += 1
        assert abs(rises[HOLDS.index(None)] / 256 - report.full_jump_px) < 1, values
        assert abs(rises[0] / 256 - report.tap_jump_px) < 1, values
        assert rises == sorted(rises) and rises[0] <= rises[-1], (values, rises)
        if values[2] == 1.0:
            assert rises[0] == rises[-1], (values, rises)                      # release multiplier 1.0: the release changes nothing
        else:
            assert rises[0] < rises[-1], (values, rises)
    print(f"P7: {total} jumps in {len(P7_FILES)} physics files agree with the model")


# ------------------------------------------------------------------------------------------------ mixed play: P7, P8, P9 and P12 together

from test_player_damage import (DRun, EV_KBEND, EV_XJUMP, HIT, INV_FRAMES, KB_FRAMES, KB_X, KB_Y, KILLED, NONE, REQUESTABLE, damage_rom,  # noqa: E402,F401
                                play as play_damage)
from test_player_state import A, C, D, F, G, K, L, S, T  # noqa: E402,F401

MIXED_PARTS = 5                 # 5 parts of 10 sequences: 50 sequences of 3,600 steps, each part short enough to run alone
MIXED_PER_PART = 10
MIXED_STEPS = 3600
MIXED_SEED = 86
JUMP_BUFFER = 4                 # the template's values, which the damage ROM keeps (Coyote_Time 4, Jump_Buffer 4)
COYOTE = 4


def mixed_pads(rng, steps):
    """Random buttons as in the movement tests, plus Start presses: now and then a press that pauses and, 2 to 40 steps later, one that resumes."""
    pads = random_pads(rng, steps)
    i = 0
    while i < steps:
        if rng.random() < 0.004:
            pads[i] |= PAD_START
            j = i + rng.randint(2, 40)
            if j < steps:
                pads[j] |= PAD_START
            i = j + 2
        else:
            i += 1
    return pads


def mixed_runs(rng, count, steps, xvels=(0, 0, 1024, 2048), pits=True):
    hb = hero_hitbox()
    runs = []
    for _ in range(count):
        room = random_room(rng, pits=pits)
        x, y = random_start(rng, room, hb)
        reqs = [None if rng.random() > 0.015 else rng.choices([s for s, _ in REQUESTABLE], [w for _, w in REQUESTABLE])[0] for _ in range(steps)]
        dmg = [None if rng.random() > 0.012 else (rng.choice([0, 1, 1, 2, 3, 5, 9]), rng.choice([0, 0, 1, 2]), rng.randrange(-20, room.width * 16 + 20))
               for _ in range(steps)]
        xmax = rng.randrange(0, 5)
        runs.append(DRun(room, x=x, y=y, xf=rng.randrange(256), yf=rng.randrange(256), pads=mixed_pads(rng, steps), prev=rng.choice([0, PAD_A]),
                         state=rng.choice([G, A]), reqs=reqs, dmg=dmg,
                         poke={"ph_health": rng.choice([40, 100, 255]), "ph_xmax": xmax, "ph_xleft": xmax}, poke16={"ph_xvel": rng.choice(xvels)}))
    return runs


def ok_move(a, b):
    """P12: staying in a state is no change; a change must be a move of the State_Transition_Table."""
    return a == b or b in ps.ALLOWED[a]


def check_mixed(run, cfg, full_apex, label, seen):
    """P7, P8 and P12 over every step of a mixed run (P9 is checked beside it by `check_p9`).
    P12 (R22.11): the Player_State after the request, after the damage call and after the step are each one move from the one before, and the step derives
      only GROUNDED <-> AIRBORNE and the end of KNOCKED_BACK; the Engine's own count of applied transitions equals the number of changes.
    A step runs only when the Player is not held (DEAD, FROZEN, IN_TRANSITION), the game is not paused and Start was not pressed in it (R22.13); in any
      other iteration the physics values and the position stay as they were and the timers do not run.
    P8 (R16.17, R16.18), from the Engine's flags and an independent list of the presses seen in the pad stream: a jump through Coyote_Time finds the counter
      above zero and zeroes it, at most one for each loss of ground and each landing; every jump (ground, Coyote_Time, buffered, extra) uses a press made in
      the step or at most Jump_Buffer steps before, and a press is used at most once; a jump zeroes the Jump_Buffer.
    P7 (R15.13, R16.20): a ground or Coyote_Time jump that nothing interrupts rises at most as far as the Full_Jump of the model (plus the 1 pixel of R15.13)."""
    state, paused, prev_pad = run.state, run.paused, run.prev
    px, py = run.x, run.y * 256 + run.yf
    prev_coyote, prev_standing = run.coyote, bool(run.flags & STANDING)
    drop_frames = cfg["PHYS_DROP_THROUGH_FRAMES"]
    prev_drop = run.drop
    real = 0                                            # steps run so far
    unused = []                                         # real-step numbers of the presses that no jump has used
    since_loss = 0                                      # jumps through Coyote_Time since the last loss of ground or landing
    tracking = None                                     # (y at the start of a jump) while a plain jump is followed to its apex
    for i, s in enumerate(run.steps):
        where = f"{label} step {i} {s}"
        pad = run.pads[i]
        t, d = run.reqs[i], run.dmg[i]
        # ---- P12: every change of state is a move of the table
        assert s.pre_state < ps.COUNT and s.state < ps.COUNT, where
        if t is None:
            after_request = state
        else:
            allowed = t in ps.ALLOWED[state]
            assert s.res == int(allowed), where
            after_request = t if allowed else state
        assert ok_move(state, after_request) and ok_move(after_request, s.pre_state) and ok_move(s.pre_state, s.state), where
        if d is None:
            assert s.pre_state == after_request, where
        elif s.dres == KILLED:
            assert s.pre_state == D, where
        elif s.dres == HIT:
            assert s.pre_state in (K, after_request), where
        else:
            assert s.pre_state == after_request, where
        changes = (state != after_request) + (after_request != s.pre_state) + (s.pre_state != s.state)
        assert s.applied == changes, where
        # ---- does the step run? (R22.9, R22.13)
        press_start = bool(pad & PAD_START) and not prev_pad & PAD_START
        held = s.pre_state in ps.HELD
        stepped = not press_start and not paused and not held
        paused_after = (0 if paused else int(not held)) if press_start else paused
        assert s.paused == paused_after, where
        if stepped:
            real += 1
            if s.pre_state != s.state:
                assert (s.pre_state, s.state) in {(G, A), (A, G), (K, G), (K, A)}, where
        else:
            assert s.state == s.pre_state, where
            assert (s.vx, s.vy, s.flags, s.land, s.inv, s.kb) == (s.pre_vx, s.pre_vy, s.pre_flags, s.pre_land, s.pre_inv, s.pre_kb), where
            last = run.steps[i - 1] if i else run
            assert (s.x, s.xf, s.y, s.yf, s.coyote, s.buffer) == (last.x, last.xf, last.y, last.yf, last.coyote, last.buffer), where
        # ---- P8 and P7 on the steps that ran
        press = bool(pad & PAD_A) and not prev_pad & PAD_A
        if stepped:
            if press and ps.MASK[s.pre_state] & PAD_A:
                unused.append(real)
            jump = bool(s.ev & EV_JUMP)
            drop_start = prev_drop == 0 and s.drop == drop_frames - 1
            if s.ev & (EV_LOST | EV_LANDED):
                since_loss = 0
            if jump:
                seen["jumps"] = seen.get("jumps", 0) + 1
                usable = [p for p in unused if real - p <= JUMP_BUFFER]
                assert usable, where                                                                  # R16.18: a jump is made by a press
                seen["buffered"] = seen.get("buffered", 0) + (max(usable) < real)
                unused.clear()                                                                        # and the press is used up
                assert s.buffer == 0 and s.coyote == 0, where
                if s.ev & EV_XJUMP:
                    seen["xjump"] = seen.get("xjump", 0) + 1
                    tracking = None
                else:
                    if not s.pre_flags & STANDING:                                                    # a jump in the air that is no extra jump: Coyote_Time
                        assert 1 <= prev_coyote <= COYOTE, where                                      # R16.11, R16.12
                        since_loss += 1
                        assert since_loss <= 1, where                                                 # R16.17
                        seen["coyote_jump"] = seen.get("coyote_jump", 0) + 1
                    tracking = py
            if drop_start:
                unused.clear()
                seen["drop"] = seen.get("drop", 0) + 1
            if tracking is not None and not jump:
                if (t is not None or d is not None or s.ev & (EV_XJUMP | EV_LANDED | EV_KBEND) or s.pre_state not in (G, A) or s.state not in (G, A)
                        or s.vy >= 0):
                    tracking = None
            if tracking is not None:
                rise = tracking - (s.y * 256 + s.yf)
                assert rise <= full_apex + 256, (rise, full_apex, where)                              # R15.13, R16.20
                seen["rise_checks"] = seen.get("rise_checks", 0) + 1
                if s.vy >= 0:
                    tracking = None
        else:
            seen["idle"] = seen.get("idle", 0) + 1
            if tracking is not None:
                tracking = None
        if d is not None:
            seen[s.dres] = seen.get(s.dres, 0) + 1
        seen["changes"] = seen.get("changes", 0) + changes
        if paused_after and not paused:
            seen["pause"] = seen.get("pause", 0) + 1
        state, paused, prev_pad = s.state, s.paused, pad
        px, py = s.x, s.y * 256 + s.yf
        prev_coyote, prev_drop = s.coyote, s.drop


def play_mixed(built, physics_yaml_text, seed, count, label, xvels=(0, 0, 1024, 2048), pits=True):
    """Play `count` mixed sequences on `built` and check P7 to P9 and P12 on every step; returns the counts of what happened."""
    cfg = constants(built)
    full_apex = simulate_jump(PhysicsParams.from_values(yaml.safe_load(physics_yaml_text))).apex
    runs = mixed_runs(random.Random(seed), count, MIXED_STEPS, xvels, pits)
    play_damage(built, runs, timeout_s=290)
    seen = {}
    for i, r in enumerate(runs):
        check_p9(r, cfg["PHYS_TERMINAL_FALL_VELOCITY"], f"{label} sequence {i}")
        check_mixed(r, cfg, full_apex, f"{label} sequence {i}", seen)
    print(f"mixed play {label}: {seen}")
    return seen


def assert_mixed_coverage(seen):
    assert seen.get(HIT, 0) > 20 and seen.get(KILLED, 0) >= 1 and seen.get(NONE, 0) > 20, seen
    assert seen.get("jumps", 0) > 100 and seen.get("coyote_jump", 0) > 3 and seen.get("buffered", 0) > 3 and seen.get("xjump", 0) > 20, seen
    assert seen.get("drop", 0) > 3 and seen.get("pause", 0) > 20 and seen.get("idle", 0) > 500 and seen.get("rise_checks", 0) > 500, seen


@pytest.mark.parametrize("part", range(MIXED_PARTS))
@emulator
def test_p7_p8_p9_and_p12_hold_together_over_mixed_play(damage_rom, part):
    """P7 to P9 and P12 together on every step of random mixed play: 5 parts of 10 sequences, 50 sequences of 3,600 steps in all (R15.13, R16.17 to R16.20,
    R17.16, R17.17, R22.11). Each sequence has random Rooms (platforms, pits, ceilings), random buttons, Start presses (pause and resume), state requests, damage
    calls (Knockback, invincibility, death), 0 to 4 extra airborne jumps, Coyote_Time jumps, buffered jumps and Drop_Through. The Engine's values are those of
    the template with a Knockback of 7 steps and an invincibility of 15."""
    built = damage_rom(KB_FRAMES, INV_FRAMES, KB_X, KB_Y)
    text = (REPO / "games" / "template" / "config" / "physics.yaml").read_text()
    assert_mixed_coverage(play_mixed(built, text, MIXED_SEED + part, MIXED_PER_PART, f"part {part}"))


FAST_TEXT = "walking_speed: 8.0\nterminal_fall_velocity: 16.0\nlanding_frames: 4\ngravity: 1.0\ninitial_jump_velocity: 8.0\n"


@emulator
def test_p7_p8_p9_and_p12_hold_together_at_the_largest_speeds(damage_rom):
    """The same mixed play at the largest values the Build_Tool accepts (R15.5, R15.9): 8 pixels a frame sideways, a fall of 16, a jump velocity of 8, a Knockback
    of 16 pixels a frame in both directions and extra airborne jumps of 16 pixels a frame, where one step moves the Player by the whole 16 pixels that R17.17
    allows and a skipped Metatile would show. 12 sequences of 3,600 steps. The Rooms have no pits, as in the fast tests of 8.2: a Player that falls out of the bottom of a Room for
    2,048 steps at 16 pixels a frame wraps the 16 bit Y position (8.6 guide, finding 1), which this test does not cover and does not accept."""
    built = damage_rom(5, 12, 16.0, 16.0, fast=True)
    assert_mixed_coverage(play_mixed(built, FAST_TEXT, MIXED_SEED + 100, 12, "largest speeds", xvels=(0, 2048, 4096, 4096), pits=False))


@emulator
def test_the_same_mixed_sequences_replayed_twice_give_equal_state_on_every_step(damage_rom):
    """P21 for the movement tests (task 8.8): the random sequences of the movement tests are made from a seed and are not stored as recordings, so this test
    plays 4 mixed sequences of 1,200 steps (jumps, damage, Knockback, pause, requests, extra jumps) in the Engine, then builds the same sequences again from the
    same seed and plays them a second time. Every Step (position, velocity, State_Byte, flags, counters, Health) of every step must be equal."""
    built = damage_rom(KB_FRAMES, INV_FRAMES, KB_X, KB_Y)
    first = mixed_runs(random.Random(MIXED_SEED + 200), 4, 1200)
    second = mixed_runs(random.Random(MIXED_SEED + 200), 4, 1200)
    play_damage(built, first, timeout_s=290)
    play_damage(built, second, timeout_s=290)
    for i, (a, b) in enumerate(zip(first, second)):
        assert len(a.steps) == len(b.steps) == 1200
        assert a.steps == b.steps, f"sequence {i}: first difference at step {next(k for k, (p, q) in enumerate(zip(a.steps, b.steps)) if p != q)}"

"""Task 9.4 part B: the common transition rules and the frame-loop driver (engine/src/rules.c, engine/include/rules.h; R14.1 to R14.16, R14.20 to R14.23; design 5.19).
The ROM is the task 9 test ROM of games/template (`nesbuild build games/template --world-probe`). The steps of test_world.py drive the probe of engine/src/world_probe.c:
operation 12 is transition_frame(pad) followed, on a gameplay frame only, by the stand-in gameplay frame (wp_gameplay counts it and every byte of the stand-in RAM region
wp_frz gets +1), 13 is transition_respawn(), 14 is damage_player(1, 0, 0), 8 is a wait_frame. The Python side checks:
  - the driver: TF_GAMEPLAY before the trigger, TF_RUNNING from the frame after the trigger for 64 (horizontal) or 52 (vertical) calls at 4 pixels a frame, TF_COMPLETED on
    the last one, TF_GAMEPLAY again on the next (R14.10, R14.16);
  - the freeze (R14.3, R14.4): the stand-in RAM region of 16 bytes (the Enemy, projectile and timer RAM does not exist yet) is read back byte for byte on every frame of
    the transition and is unchanged, while it changes on every gameplay frame; the Player's Health, invincibility, Knockback and (in a scroll) velocity, timers and position stay;
  - the input (R14.2, R14.7): START, A, Up and Right held through the whole transition do not pause and are "not new" afterwards (ph_prev and tr_prev follow the pad);
  - the damage (R14.5): damage_player during a transition changes neither Health nor invincibility and returns PH_DAMAGE_NONE;
  - the hooks (R14.1, R14.13, R14.20): exit with the outgoing Room, once, before the first frame; enter with the destination Room, once, after the Player has arrived; the
    respawn fires only the enter hook;
  - the fallback: a Transition_Scroll Doorway that transition_begin refuses runs as a Fade_Transition of the same length as a Fade_Transition Doorway, with no Area music request;
  - the arrival (R14.16, R14.23): velocity 0, the timers 0, standing, or CLIMBING when the Player left climbing and the Entry_Position overlaps a ladder Metatile (a model over
    the destination's Metatile_Map decides), through request_state."""
import pytest
from test_fade import door_record
from test_transition import IN_TRANSITION, Room, record_bytes
from test_world import Built, Step, TEMPLATE, hero_hitbox, play
emulator = pytest.mark.emulator
RIGHT, UP = 1, 2
DOORWAY_RIGHT, DOORWAY_UP = 1, 2                  # the direction codes of record_bytes (LEFT, RIGHT, UP, DOWN = 0 to 3)
GROUNDED, AIRBORNE, CRAWLING, CLIMBING, DEAD = 0, 1, 2, 3, 6
TF_GAMEPLAY, TF_RUNNING, TF_COMPLETED = 0, 1, 2
TF_RESPAWN, TF_FALLBACK, TF_ABORTED = 1, 2, 4
HK_ENTER, HK_EXIT = 1, 2
TR_DOORWAY, TR_DOOR = 1, 2
PAD = 0x10 | 0x80 | 0x08 | 0x01                   # START, A, Up and Right all held
LADDER = 4
FRZ = 16
READS = ([("wp_result", 0, 1), ("tf_mode", 0, 1), ("tf_flags", 0, 1), ("wp_gameplay", 0, 1), ("wp_hook_n", 0, 1), ("ph_state", 0, 1), ("ph_x", 1, 2), ("ph_y", 1, 2),
          ("ph_vx", 0, 2), ("ph_vy", 0, 2), ("ph_prev", 0, 1), ("tr_prev", 0, 1), ("ph_coyote", 0, 1), ("ph_buffer", 0, 1), ("ph_drop", 0, 1), ("ph_land", 0, 1),
          ("ph_paused", 0, 1), ("ph_health", 0, 1), ("ph_inv", 0, 1), ("ph_kb", 0, 1), ("mu_seq", 0, 1), ("rl_index", 0, 1)]
         + [("wp_frz", i, 1) for i in range(FRZ)] + [("wp_hook_ev", i, 1) for i in range(4)] + [("wp_hook_room", i, 1) for i in range(4)])
OFFSET = {"ph_x": 1, "ph_y": 1}


def get(r, name):
    return r[(name, OFFSET[name])] if name in OFFSET else r[name]


SCROLL_KEEP = ("ph_vx", "ph_vy", "ph_coyote", "ph_buffer", "ph_drop", "ph_land", "ph_health", "ph_inv", "ph_kb", "ph_x", "ph_y")
FADE_KEEP = ("ph_health", "ph_inv", "ph_kb")
LIVE = dict(ph_vx=0x0123, ph_vy=-0x0200, ph_coyote=3, ph_buffer=2, ph_drop=4, ph_land=2, ph_health=5, ph_inv=0, ph_kb=0)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(TEMPLATE, tmp_path_factory.mktemp("rules"))


def frz(r):
    return [r[("wp_frz", i) if i else "wp_frz"] for i in range(FRZ)]


def hooks(r):
    n = r["wp_hook_n"]
    return [(r[("wp_hook_ev", i) if i else "wp_hook_ev"], r[("wp_hook_room", i) if i else "wp_hook_room"]) for i in range(min(n, 4))]


class Run:
    """The steps of one scenario and the index of each step that the checks need."""

    def __init__(self, b, room, pos, rec, kind, tr_from, speed=0, calls=70, state=IN_TRANSITION, respawn=None, pad=PAD, damage_at=(0, 5, 30)):
        self.b, self.calls, self.at = b, calls, {}
        ox, oy, w, h = hero_hitbox()
        z = [("wp_hook_n", 0, 0, 1)] + [("wp_frz", i, 0, 1) for i in range(FRZ)] + [("wp_gameplay", 0, 0, 1), ("tf_flags", 0, 0, 1), ("mu_seq", 0, 0, 1)]
        st = [Step(0, [("ph_hbx", 0, ox, 1), ("ph_hby", 0, oy, 1), ("ph_hbw", 0, w, 1), ("ph_hbh", 0, h, 1), ("tf_speed", 0, speed, 1), ("tf_mode", 0, 0, 1), ("ph_paused", 0, 0, 1),
                      ("ph_state", 0, GROUNDED, 1)] + z),
              Step(3, [("ph_x", 1, pos[0], 2), ("ph_y", 1, pos[1], 2)], room=room), Step(8)]
        self.at["room_loaded"] = len(st) - 1
        live = [(k, 0, v, 2 if k in ("ph_vx", "ph_vy") else 1) for k, v in LIVE.items()]
        st.append(Step(12, live + [("ph_state", 0, GROUNDED, 1)], pad=pad))          # a gameplay frame: the stand-in RAM changes
        self.at["gameplay"] = len(st) - 1
        st.append(Step(8))
        put = [("pp_map", i, v, 1) for i, v in enumerate(rec)] + [("tr_rec", 0, b.sym["pp_map"], 2), ("tr_kind", 0, kind, 1), ("tr_from", 0, tr_from, 1)]
        if respawn is None:
            st.append(Step(0, put + [("ph_state", 0, state, 1)]))                     # the trigger frame: triggers_test has asked for IN_TRANSITION
            self.at["trigger"] = len(st) - 1
        else:
            st.append(Step(0, [("rs_room", 0, respawn[0], 1), ("rs_x", 0, respawn[1], 2), ("rs_y", 0, respawn[2], 2), ("ph_state", 0, DEAD, 1), ("ph_health", 0, 0, 1)]))
            st.append(Step(13))
            self.at["trigger"] = len(st) - 1
        self.at["first"] = len(st)
        for i in range(calls):
            if i in damage_at:
                st.append(Step(14))
            st += [Step(12, pad=pad), Step(8)]
        self.steps = st

    def run(self):
        self.recs, _ = play(self.b, self.steps, READS)
        calls = [i for i, s in enumerate(self.steps) if s.op == 12 and i >= self.at["first"]]
        self.calls_idx = calls
        self.res = [self.recs[i]["wp_result"] for i in calls]
        self.done = self.res.index(TF_COMPLETED) if TF_COMPLETED in self.res else None
        return self


def check_common(run, keep, n_expected=None):
    recs, calls, res = run.recs, run.calls_idx, run.res
    pre = recs[run.at["gameplay"]]
    assert pre["wp_result"] == TF_GAMEPLAY and pre["wp_gameplay"] == 1 and frz(pre) == [1] * FRZ
    assert run.done is not None, res
    if n_expected is not None:
        assert run.done + 1 == n_expected, (run.done + 1, n_expected)
    assert res[:run.done] == [TF_RUNNING] * run.done
    assert all(r == TF_GAMEPLAY for r in res[run.done + 1:]) and run.done + 1 < len(res)
    # the freeze, the input and the hooks, call by call
    before = recs[run.at["trigger"]]
    for k, i in enumerate(calls[:run.done + 1]):
        r = recs[i]
        assert r["wp_gameplay"] == 1 and frz(r) == [1] * FRZ, (k, frz(r))
        assert r["ph_paused"] == 0 and r["ph_prev"] == PAD and r["tr_prev"] == PAD, k
        if k < run.done:
            assert r["ph_state"] == IN_TRANSITION and r["tf_mode"] != 0, k
            assert all(get(r, x) == get(before, x) for x in keep), (k, [x for x in keep if get(r, x) != get(before, x)])
    first = recs[calls[0]]
    assert hooks(first) == [(HK_EXIT, recs[run.at["room_loaded"]]["rl_index"])], hooks(first)       # exit hook, once, before the first frame
    assert recs[calls[run.done - 1]]["wp_hook_n"] == 1
    last = recs[calls[run.done]]
    assert last["wp_hook_n"] == 2 and last["tf_mode"] == 0
    after = recs[calls[run.done + 1]]
    assert after["wp_gameplay"] == 2 and frz(after) == [2] * FRZ and after["ph_state"] in (GROUNDED, CLIMBING, AIRBORNE) and after["ph_prev"] == PAD
    return last


def check_damage(run):
    """damage_player while IN_TRANSITION (before the first call, in the middle) returns PH_DAMAGE_NONE and changes nothing."""
    seen = 0
    for i, s in enumerate(run.steps):
        if s.op == 14 and i > run.at["trigger"]:
            r, p = run.recs[i], run.recs[i - 1]
            if p["ph_state"] == IN_TRANSITION:
                assert r["wp_result"] == 0 and r["ph_health"] == 5 and r["ph_inv"] == 0 and r["ph_kb"] == 0 and r["ph_state"] == IN_TRANSITION, (i, r["wp_result"])
                seen += 1
    assert seen >= 2, seen


def standing(r):
    assert r["ph_vx"] == 0 and r["ph_vy"] == 0 and (r["ph_coyote"], r["ph_buffer"], r["ph_drop"], r["ph_land"]) == (0, 0, 0, 0), r


def kept_velocity(r, vx, vy):
    """The arrival after a Transition_Scroll (R14.23): the velocity as it was (vx, vy), the timers of the jump code and the landing animation 0 (R14.16)."""
    assert (r["ph_vx"], r["ph_vy"]) == (vx & 0xFFFF, vy & 0xFFFF) and (r["ph_coyote"], r["ph_buffer"], r["ph_drop"], r["ph_land"]) == (0, 0, 0, 0), r
def ladder_at(b, room, entry):
    """The model of R14.23: a ladder Metatile under the Player_Hitbox at the Entry_Position of the destination Room."""
    ox, oy, w, h = hero_hitbox()
    rm = Room(b, room)
    x0, y0 = entry[0] + ox, entry[1] + oy
    for y in range(y0, y0 + h, 1):
        for x in range(x0, x0 + w, 1):
            if (b.props[rm.cell(x // 16, y // 16)] & 7) == LADDER:
                return True
    return False


@emulator
def test_a_scroll_freezes_the_gameplay_ignores_input_and_damage_fires_the_hooks_in_order_and_hands_back_a_standing_player(built):
    entry = (32, 168)
    run = Run(built, 0, (740, 168), record_bytes(DOORWAY_RIGHT, 2, entry), TR_DOORWAY, GROUNDED).run()
    last = check_common(run, SCROLL_KEEP, n_expected=64)
    check_damage(run)
    assert [run.recs[i]["tf_mode"] for i in run.calls_idx[:3]] == [1, 1, 1] and last["tf_flags"] == 0
    assert hooks(last) == [(HK_EXIT, 0), (HK_ENTER, 2)]                 # exit before enter, each with its own Room
    assert (get(last, "ph_x"), get(last, "ph_y")) == entry and last["ph_state"] == GROUNDED and last["rl_index"] == 2
    kept_velocity(last, LIVE["ph_vx"], LIVE["ph_vy"])                    # a walk through the Doorway: standing, the velocity of the last gameplay frame (kept, R14.23)
    assert last["mu_seq"] == 0                                           # a Transition_Scroll never changes the Area music (R11.9)


@emulator
def test_a_player_that_left_climbing_arrives_climbing_with_zero_velocity_only_on_a_ladder(built):
    """R14.23 on the vertical Doorway of the hub into the climb Room, whose ladder is at its middle: climbing in, climbing out; standing in, standing out;
    climbing in at a place with no ladder, standing out."""
    on_ladder, off_ladder = (112, 592), (32, 592)
    assert ladder_at(built, 1, on_ladder) and not ladder_at(built, 1, off_ladder)
    cases = [(on_ladder, CLIMBING, CLIMBING), (on_ladder, GROUNDED, GROUNDED), (off_ladder, CLIMBING, GROUNDED)]
    for entry, tr_from, expect in cases:
        run = Run(built, 2, (entry[0], 40), record_bytes(DOORWAY_UP, 1, entry), TR_DOORWAY, tr_from, calls=56, damage_at=()).run()      # the Player's x is kept, so it starts at the entry's x
        last = check_common(run, SCROLL_KEEP, n_expected=52)
        assert last["ph_state"] == expect, (entry, tr_from, last["ph_state"])
        if tr_from == CLIMBING:
            standing(last)                                                 # climbing in: zero velocity out, climbing or standing
        else:
            kept_velocity(last, LIVE["ph_vx"], LIVE["ph_vy"])              # standing in: standing out with the velocity kept
        assert (get(last, "ph_x"), get(last, "ph_y")) == entry


@emulator
def test_a_scroll_keeps_the_other_coordinate_and_an_airborne_player_arrives_airborne_with_the_same_velocity(built):
    """R12.10, R14.23: a jump through a right Doorway at y 150 with the Entry_Position (32, 168): the Player arrives at x 32 and y 150, AIRBORNE, with the velocity of the
    last gameplay frame and the timers 0, so the jump arc goes on. A Player that left in the crawling state stands with zero velocity (R14.23 names only the three states,
    the others stand). A vertical scroll keeps x: the up Doorway into the climb at x 60 with the Entry_Position x 112 arrives at x 60 and y 592."""
    for tr_from, state, vel in ((AIRBORNE, AIRBORNE, (LIVE["ph_vx"], LIVE["ph_vy"])), (GROUNDED, GROUNDED, (LIVE["ph_vx"], LIVE["ph_vy"])), (CRAWLING, GROUNDED, (0, 0))):
        run = Run(built, 0, (740, 150), record_bytes(DOORWAY_RIGHT, 2, (32, 168)), TR_DOORWAY, tr_from, damage_at=()).run()
        last = check_common(run, SCROLL_KEEP, n_expected=64)
        assert (get(last, "ph_x"), get(last, "ph_y"), last["ph_state"]) == (32, 150, state), (tr_from, get(last, "ph_x"), get(last, "ph_y"), last["ph_state"])
        kept_velocity(last, *vel)
    run = Run(built, 2, (60, 40), record_bytes(DOORWAY_UP, 1, (112, 592)), TR_DOORWAY, AIRBORNE, calls=56, damage_at=()).run()
    last = check_common(run, SCROLL_KEEP, n_expected=52)
    assert (get(last, "ph_x"), get(last, "ph_y"), last["ph_state"]) == (60, 592, AIRBORNE)
    kept_velocity(last, LIVE["ph_vx"], LIVE["ph_vy"])
@emulator
def test_a_refused_scroll_falls_back_to_a_fade_of_the_same_length_with_no_area_music(built):
    entry = (32, 168)
    rec = record_bytes(DOORWAY_RIGHT, 2, entry)
    fall = Run(built, 0, (740, 168), rec, TR_DOORWAY, GROUNDED, speed=3, calls=100).run()           # a Transition_Speed of 3 is refused (R12.2)
    plain = bytearray(rec)
    plain[16] = 1                                                      # a Fade_Transition Doorway
    fade = Run(built, 0, (740, 168), bytes(plain), TR_DOORWAY, GROUNDED, calls=100).run()
    for run in (fall, fade):
        last = check_common(run, FADE_KEEP)
        check_damage(run)
        assert hooks(last) == [(HK_EXIT, 0), (HK_ENTER, 2)] and last["mu_seq"] == 0 and last["ph_state"] == GROUNDED
        assert (get(last, "ph_x"), get(last, "ph_y")) == entry
        standing(last)
    f = fall.recs[fall.calls_idx[0]]
    assert f["tf_flags"] == TF_FALLBACK and f["tf_mode"] == 2 and fall.done == fade.done
    assert fade.recs[fade.calls_idx[0]]["tf_flags"] == 0


@emulator
def test_a_door_fades_a_respawn_has_no_exit_hook_and_a_transition_with_nothing_to_go_through_ends_at_once(built):
    entry = (112, 592)
    door = Run(built, 2, (112, 40), door_record(1, entry), TR_DOOR, GROUNDED, calls=100).run()
    last = check_common(door, FADE_KEEP)
    assert hooks(last) == [(HK_EXIT, 2), (HK_ENTER, 1)] and last["rl_index"] == 1 and last["mu_seq"] == 0
    respawn = Run(built, 0, (740, 168), b"", 0, GROUNDED, respawn=(2, 100, 168), calls=100, damage_at=()).run()
    pre = respawn.recs[respawn.at["gameplay"]]
    assert pre["wp_gameplay"] == 1
    assert respawn.recs[respawn.at["trigger"]]["wp_result"] == 0 and respawn.done is not None
    r = respawn.recs[respawn.calls_idx[respawn.done]]
    assert hooks(r) == [(HK_ENTER, 2)] and r["tf_mode"] == 0 and r["rl_index"] == 2 and (get(r, "ph_x"), get(r, "ph_y")) == (100, 168) and r["ph_state"] == GROUNDED
    standing(r)
    assert all(respawn.recs[i]["wp_gameplay"] == 1 for i in respawn.calls_idx[:respawn.done + 1])
    assert respawn.recs[respawn.calls_idx[0]]["tf_flags"] == TF_RESPAWN
    for kind, rec in ((0, b""), (TR_DOORWAY, record_bytes(DOORWAY_RIGHT, 77, entry))):          # no Doorway to go through; a Room that does not exist
        run = Run(built, 2, (112, 40), rec, kind, GROUNDED, calls=2, damage_at=()).run()
        r = run.recs[run.calls_idx[0]]
        assert r["wp_result"] == TF_GAMEPLAY and r["tf_flags"] == TF_ABORTED and r["tf_mode"] == 0 and r["ph_state"] == GROUNDED and r["wp_hook_n"] == 0, r
    bad = Run(built, 2, (112, 40), b"", 0, GROUNDED, respawn=(99, 0, 0), calls=1, damage_at=()).run()
    assert bad.recs[bad.at["trigger"]]["wp_result"] == 1 and bad.recs[bad.calls_idx[0]]["tf_mode"] == 0


# Limits in cycles of one call of transition_frame (the banked call, the begin and the arrival included), set from the measured worst case plus a margin of about 10 percent.
LIMITS = {"idle": 1250, "begin_scroll": 12000, "begin_fade": 11400, "scroll": 4300, "fade": 9200, "arrive": 4400}


@emulator
def test_the_transition_frame_driver_stays_inside_the_cycle_budget(built):
    worst = {}
    runs = [(Run(built, 0, (740, 168), record_bytes(DOORWAY_RIGHT, 2, (32, 168)), TR_DOORWAY, GROUNDED, calls=70, damage_at=()).run(), "scroll"),
            (Run(built, 2, (112, 40), record_bytes(DOORWAY_UP, 1, (112, 592)), TR_DOORWAY, CLIMBING, calls=56, damage_at=()).run(), "scroll"),
            (Run(built, 2, (112, 40), door_record(1, (112, 592)), TR_DOOR, GROUNDED, calls=100, damage_at=()).run(), "fade")]
    for run, kind in runs:
        for k, i in enumerate(run.calls_idx):
            c = run.recs[i]["cycles"]
            if not c:
                continue
            key = "idle" if k > run.done else "arrive" if k == run.done else ("begin_" + kind) if k == 0 else kind
            worst[key] = max(worst.get(key, 0), c)
    print("worst cycles of transition_frame:", worst)
    for key, limit in LIMITS.items():
        assert worst.get(key, 0) <= limit, (key, worst.get(key), limit)

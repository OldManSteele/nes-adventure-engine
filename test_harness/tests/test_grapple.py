"""Task 10.6 part F: the grapple (R23.39, R39.14; decisions 5, 7 and 8 of docs/spec-proposals/combat-10-6.md) on the combined ROM (`nesbuild build games/combat_world --combat-world`).
The ROM runs probe operation 21 (physics_step, then combat_frame with the B press) in the Room `grapple` (index 3; maps/grapple.json), with the Lasso selected (range 64, pull speed 4.0,
miss_sfx 0). Grapple_Points of the Room, in blob order: doorway, in_range, behind, out_of_range, dynamite_point, tie_a, tie_b (test_combat_world_probe.GP). The Player stands at y 152 on the
floor; the hitbox centre is (x + 8, y + 13). Engine fix list item 7: a point is the top corner of a ledge end, it is reached only when the hitbox centre is within 16 px of it in x
(REACH_X) and within the range (64) in y, and the Player lands centred on it, standing on the ledge half over the drop. Part E's smoke test stays in test_combat_world_probe.py; this file has the Verify items and the rules around them. The eligibility rule, entry only from
GROUNDED and AIRBORNE and the Doorway skip are tested here; damage while grappling is in test_player_damage.py; the freeze check of the Grapple_Point index byte is in
test_transition_freeze.py. Long tests: none."""
from __future__ import annotations
import math
import pytest
import yaml
from harness import load_symbols
from test_combat_world_probe import (FLOOR_Y, GP, GP_READS, GRAPPLE_ROOM, GRAPPLING, LASSO, LASSO_SEL, OP_GRAPPLE, PAD_B, PROJECT, AIRBORNE, GROUNDED, STANDING, FACING_LEFT, built,  # noqa: F401
                                     REACH_X, emulator, fx, grapple_steps, px, vel)
from test_transition_freeze import region, regions
from test_world import Step, play, TR_DOORWAY, TR_NONE

CLIMBING, KNOCKED_BACK, FROZEN, IN_TRANSITION = 3, 5, 7, 8
PAD_UP, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_A, PAD_START, PAD_SELECT = 8, 4, 2, 1, 0x80, 0x10, 0x20
UTILITY = 4                                                       # WF_UTILITY: what combat_frame returns on a press with a utility Special_Item (hit or miss)
_lasso = next(s for s in yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())["special_items"] if s["name"] == "lasso")["utility"]
RANGE, SPEED16 = _lasso["range"], round(_lasso["pull_speed"] * 16)
MISS_SFX = _lasso.get("miss_sfx", 0)
AMMO = ("wpn_ammo", 0, 6)
GP_READS_NAMES = [n if not o else (n, o) for n, o, _ in GP_READS]
GPV = GP
SENTINEL = 0xEE


def reads(built):
    """GP_READS and the combat region (the 219 bytes the freeze check uses with the default pool of 4; 244 with 5; 233 and 258 before Minibosses and homing were removed with proj_head, proj_tgt, cb_mask and cb_view), plus the Ammo array."""
    return GP_READS + [AMMO] + regions(built)


def run_cases(built, cases, extra_reads=()):
    """cases: a list of (x, y, frames, kwargs of grapple_steps). One play for all of them. Returns [(records of the case, index of its first operation 21 step)]."""
    steps, firsts = [], []
    for x, y, frames, kw in cases:
        s, first = grapple_steps(x, y, frames, **kw)
        firsts.append(len(steps) + first)
        steps += s
    recs, _ = play(built, steps, reads(built) + list(extra_reads), timeout_s=280)
    return [(recs, f) for f in firsts]


def travel(dx, dy):
    """The frames of the pull the Engine promises: ceil(D / speed) with D the larger whole-pixel distance and speed in 1/16 pixel."""
    return math.ceil(max(abs(dx), abs(dy)) * 16 / SPEED16)


# ------------------------------------------------------------------------------------------------ a point in reach
IN_RANGE = GPV["in_range"]
CX = IN_RANGE["x"] - 8                                          # the Player x at which the hitbox centre is level with the point in x
RANGE_CASES = {                                                  # name: (x, y, airborne, left); from the floor the point is 37 px above the hitbox centre and above the hitbox top
    "centred_under_the_point": (CX, FLOOR_Y, False, False),
    "16_px_left_of_the_point": (CX - REACH_X, FLOOR_Y, False, False),
    "16_px_right_of_the_point_facing_left": (CX + REACH_X, FLOOR_Y, False, True),
    "16_px_right_of_the_point_facing_right": (CX + REACH_X, FLOOR_Y, False, False),
    "airborne_below_the_ledge": (CX, 140, True, False),
    "airborne_feet_8_px_below_the_point": (CX - REACH_X, IN_RANGE["y"] + 8 - 24, True, False),       # the feet (y + 24) are exactly 8 px below the point, the nearest height that counts; 16 px left of it, clear of the ledge
}
@emulator
def test_a_grapple_point_in_range_pulls_the_player_to_the_landing_and_leaves_it_standing(built):
    names = list(RANGE_CASES)
    out = run_cases(built, [(x, y, 70, dict(airborne=air, left=left)) for x, y, air, left in RANGE_CASES.values()])
    lx, ly = IN_RANGE["landing"]
    for name, (recs, first) in zip(names, out):
        press = recs[first]
        assert press["wp_result"] == UTILITY and press["ph_state"] == GRAPPLING and press["ph_gp_index"] == IN_RANGE["index"], name
        assert press["audio_sfx_req"] == 0, name
        n = travel(lx - px(press), ly - px(press, "ph_y"))                  # the distance from where the Player is after the physics step of the press frame
        assert press["ph_kb"] == n, (name, press["ph_kb"], n)
        after = [recs[first + i] for i in range(70)]
        done = next(i for i, r in enumerate(after) if r["ph_state"] != GRAPPLING)
        assert done == n, (name, done, n)                       # the Player arrives on frame n of the pull (the press frame is frame 0)
        assert all(r["ph_state"] == GRAPPLING and r["ph_health"] == 50 for r in after[:done]), name
        end = after[done]
        assert end["ph_state"] == GROUNDED, name
        assert (px(end), px(end, "ph_y")) == (lx, ly) and fx(end) == 0 and fx(end, "ph_y") == 0, name
        assert end["ph_flags"] & STANDING and vel(end) == 0 and vel(end, "ph_vy") == 0, name
        assert all((px(r), px(r, "ph_y"), r["ph_state"]) == (lx, ly, GROUNDED) for r in after[done:]), f"{name}: stays on the ledge"
        assert all(r["audio_sfx_req"] == 0 for r in after), name


# ------------------------------------------------------------------------------------------------ no point in reach
OUT = GPV["out_of_range"]
MISS_CASES = {
    "17_px_left_of_the_point": (CX - REACH_X - 1, FLOOR_Y, False),         # engine fix list item 7: one pixel past the reach in x (37 px below the point: in the range)
    "17_px_right_of_the_point_facing_left": (CX + REACH_X + 1, FLOOR_Y, True),
    "a_point_on_the_players_own_platform": (704, 136, False),                                        # standing on the plank of row 10 (top y 160): `tie_a` (704, 160) is at the feet, 8 px from the centre (engine fix list item 10)
    "a_point_above_the_range": (OUT["x"] - 8, FLOOR_Y, False),           # centred under `out_of_range`, 69 px below it
    "a_point_behind_the_player": (290, FLOOR_Y, True),                   # `behind` (304, 160) is level with the hitbox, 6 px right of its centre; facing left it is behind
    "a_point_of_another_ability": (GPV["dynamite_point"]["x"] - 8, FLOOR_Y, False),   # centred under `dynamite_point` (the Dynamite Ability); tie_a (Lasso) is 32 px away in x
    "no_point_at_all": (400, FLOOR_Y, False),                            # the nearest points are 72 and more px away in x
}


def with_before(x, y, frames, **kw):
    """grapple_steps plus a step before the first frame that makes the same writes (operation 8, no press), so that the record before the press frame is the state the press frame starts from."""
    steps, first = grapple_steps(x, y, frames, **kw)
    steps.insert(first, Step(8, list(steps[first].w)))
    return steps, first + 1


def scratch_indices(regs):
    """The indices in the region of the 13 zero-page temporaries of proj.o (pj_ptr to pj_g): scratch bytes that grapple_start also uses (grapple.s header), not state."""
    out, at = set(), 0
    for name, _, count in regs:
        if name == "pj_ptr":
            out.update(range(at, at + count))
        at += count
    return out


@emulator
def test_no_point_in_range_does_nothing_but_the_miss_sound(built):
    """Each case runs twice from the same writes: with the B press and with no press (`first_pad=0`). The press frame must equal the no-press frame in every byte read, except the miss sound
    (audio_sfx_req); the region read is the 219 bytes (244 with a pool of 5; 233 and 258 before Minibosses and homing were removed; 229 and 253 before the Spawn_Grace byte of task 10.8a item 15) of the freeze check (285 before the Enemy projectile cap of 4, task 10.8). The only region bytes that tick on every frame (wpn_since_shot) tick in both runs; the 13 zero-page temporaries of
    proj.o (pj_ptr to pj_g) are scratch that the press uses and are left out. The press frame is also compared with the record before it: position, velocity, Health, Ammo and wpn_sel."""
    steps, firsts = [], {}
    for name, (x, y, left) in MISS_CASES.items():
        for kind, kw in (("press", {}), ("control", dict(first_pad=0))):
            s, first = with_before(x, y, 3, left=left, extra=[("wpn_since_shot", 0, 10, 1)], **kw)       # the fire timer starts the same in both runs
            firsts[name, kind] = len(steps) + first
            steps += s
    recs, _ = play(built, steps, reads(built), timeout_s=250)
    regs = regions(built)
    skip = scratch_indices(regs)
    assert len(skip) == 13 and sum(c for _, _, c in regs) == 219
    keep = lambda r: bytes(v for i, v in enumerate(region(r, regs)) if i not in skip)           # noqa: E731
    for name in MISS_CASES:
        first = firsts[name, "press"]
        before, press, control = recs[first - 1], recs[first], recs[firsts[name, "control"]]
        assert before["audio_sfx_req"] == 0 and before["ph_state"] == GROUNDED, name
        assert press["wp_result"] == UTILITY and control["wp_result"] != UTILITY, name        # the press reached the Lasso
        assert press["ph_state"] == GROUNDED and press["ph_flags"] == before["ph_flags"], name
        assert (press["ph_x"], press["ph_y"], press["ph_vx"], press["ph_vy"]) == (before["ph_x"], before["ph_y"], 0, 0), name
        assert press["ph_health"] == before["ph_health"] == 50 and press["ph_kb"] == before["ph_kb"] == 0 and press["ph_gp_index"] == before["ph_gp_index"], name
        assert press[AMMO[0]] == before[AMMO[0]] and press["wpn_sel"] == before["wpn_sel"] == LASSO_SEL, name
        assert keep(press) == keep(control), f"{name}: the combat region differs from the no-press frame at bytes {[i for i, (a, b) in enumerate(zip(keep(press), keep(control))) if a != b]}"
        assert all(press[k] == control[k] for k in GP_READS_NAMES if k not in ("audio_sfx_req", "wp_result")), name
        assert control["audio_sfx_req"] == 0 and press["audio_sfx_req"] == MISS_SFX + 1, name
        for later in (recs[first + 1], recs[first + 2]):                                       # B held: no second press, nothing more happens
            assert later["wp_result"] != UTILITY and later["audio_sfx_req"] == MISS_SFX + 1 and later["ph_state"] == GROUNDED, name


# ------------------------------------------------------------------------------------------------ input and gravity are ignored while grappling
def pull_start(x=CX, y=140):
    """(prefix steps, the writes of the press frame): an airborne Player at (x, y), 12 px above the floor of the Room, centred under the ledge end `in_range`."""
    steps, first = grapple_steps(x, y, 1, airborne=True, extra=[("ph_paused", 0, 0, 1)])
    return steps[:first], steps[first].w


def pad_runs(built, pads, frames):
    """One play: the press frame (B only) and then `frames` frames of each pad value held, from the same start. Returns {pad: the records of its frames, the press frame first}."""
    prefix, put = pull_start()
    steps, at = list(prefix), {}
    for p in pads:
        at[p] = len(steps)
        steps.append(Step(OP_GRAPPLE, list(put), pad=PAD_B))
        steps += [Step(OP_GRAPPLE, [], pad=p) for _ in range(frames)]
    recs, _ = play(built, steps, GP_READS, timeout_s=280)
    return {p: recs[a:a + 1 + frames] for p, a in at.items()}


def pos(r):
    return (r["ph_x"], r["ph_y"], r["ph_vx"], r["ph_vy"], r["ph_state"])


@emulator
def test_input_and_gravity_are_ignored_while_grappling(built):
    # Start is the pause (R22.13, physics.s before the button mask): it holds the pull, in every state, and is not an input of the Player. It is tested apart below.
    pads = [p for p in range(256) if not p & PAD_START]
    short = pad_runs(built, pads, 7)                                         # the 192 other pad values over the first 8 frames of the pull
    base = short[0]
    assert all(r["ph_state"] == GRAPPLING for r in base)
    for p, rs in short.items():
        assert [pos(r) for r in rs] == [pos(r) for r in base], f"pad {p:#04x} moved the Player differently from pad 0"
    held = pad_runs(built, [PAD_START], 4)[PAD_START]                        # the pause holds the pull where it is, and ph_paused is the only difference
    assert all(pos(r) == pos(held[0]) and r["ph_state"] == GRAPPLING for r in held) and pos(held[0]) == pos(base[0])
    # the whole pull for the 16 d-pad values with A, B, Start and SELECT held and without
    full = pad_runs(built, [d | b for d in range(16) for b in (0, PAD_A | PAD_B | PAD_SELECT)], 24)
    base = full[0]
    done = next(i for i, r in enumerate(base) if r["ph_state"] != GRAPPLING)
    assert 6 <= done <= 12, done                                             # 36 px up at 4 px a frame
    for p, rs in full.items():
        assert [pos(r) for r in rs[:done + 1]] == [pos(r) for r in base[:done + 1]], f"pad {p:#04x}"
        assert rs[done]["ph_state"] == GROUNDED and (px(rs[done]), px(rs[done], "ph_y")) == IN_RANGE["landing"], f"pad {p:#04x}"
    # no gravity: the pull velocity is the same on every frame and the Player never moves toward the floor 12 px below
    pull = base[:done]
    assert len({r["ph_vy"] for r in pull[1:]}) == 1 and vel(pull[1], "ph_vy") < 0 and len({r["ph_vx"] for r in pull[1:]}) == 1
    ys = [px(r, "ph_y") for r in pull]
    assert max(ys) <= 141 and ys == sorted(ys, reverse=True), ys             # the airborne start y 140 (the press frame is the one physics step that has gravity)
    # no button passes in GRAPPLING (the mask byte of the state in the ROM)
    rom = built.rom.read_bytes()
    at = 16 + built.sym["ph_mask"] - 0x8000                                  # code bank 0 is the first 8 KB bank of the ROM, mapped at $8000
    assert 0 <= at < 0x2000 and rom[at + GRAPPLING] == 0 and rom[at + GROUNDED] != 0


# ------------------------------------------------------------------------------------------------ which point is eligible (decision 8)
HB_OFFSET_Y = 2                                                   # Player_Hitbox offset_y of the hero (hitbox top = y + 2)
ABOVE_FEET = 8                                                    # engine fix list item 10: a point less than 8 px above the feet (a point on the Player's own platform or below) is never reached
ABOVE = 8                                                         # a point at least 8 px above the hitbox top counts on either side


def eligible(px_, py_, left, point):
    """Decision 8 and engine fix list item 7 as a model: the hitbox centre (x + 8, y + 13) within REACH_X of the point in x and within RANGE (Chebyshev), and not behind (x test), unless
    the point is at least 8 px above the hitbox top."""
    cx, cy = px_ + 8, py_ + 13
    if point["y"] > py_ + 24 - ABOVE_FEET:                                            # the point must be at least 8 px above the feet (y + 24)
        return False
    if abs(cx - point["x"]) > REACH_X or max(abs(cx - point["x"]), abs(cy - point["y"])) > RANGE:
        return False
    if py_ + HB_OFFSET_Y - point["y"] >= ABOVE:
        return True
    return point["x"] <= px_ + 8 if left else point["x"] >= px_ - 8


def expected_index(px_, py_, left):
    """The nearest eligible Lasso point, ties to the lowest index (the model of decision 8)."""
    best = None
    for g in GPV.values():
        if g["ability"] == LASSO and eligible(px_, py_, left, g):
            d = max(abs(px_ + 8 - g["x"]), abs(py_ + 13 - g["y"]))
            if best is None or d < best[0]:
                best = (d, g["index"])
    return None if best is None else best[1]


# name: (x, y, facing left, airborne, expected index or None). `behind` (304, 160) is level with the hitbox (index 2); in_range (128, 128) is above it (index 1); tie_a (704, 160) and
# tie_b (720, 160) are level (indexes 5 and 6). Facing right, "not behind" (point x >= x - 8 = centre - 16) is the reach limit itself; facing left it is point x <= x + 8 (the centre).
B, IR, TA, TB = GPV["behind"]["index"], GPV["in_range"]["index"], GPV["tie_a"]["index"], GPV["tie_b"]["index"]
ELIGIBLE = {
    "facing_right_a_level_point_ahead": (290, FLOOR_Y, False, False, B),
    "facing_left_refuses_a_level_point_ahead_of_the_centre": (290, FLOOR_Y, True, False, None),
    "facing_left_accepts_a_level_point_left_of_the_centre": (300, FLOOR_Y, True, False, B),
    "facing_right_edge_point_x_equals_player_x_minus_8": (312, FLOOR_Y, False, False, B),
    "facing_right_one_pixel_past_it_is_past_the_reach": (313, FLOOR_Y, False, False, None),
    "facing_left_edge_point_x_equals_player_x_plus_8": (296, FLOOR_Y, True, False, B),
    "facing_left_edge_one_pixel_ahead": (295, FLOOR_Y, True, False, None),
    "above_counts_facing_left_with_the_point_behind": (112, FLOOR_Y, True, False, IR),
    "above_counts_facing_right": (128, FLOOR_Y, False, False, IR),
    "airborne_8_px_above_the_hitbox_top_counts_behind": (112, 134, True, True, IR),      # the y of the press frame is read back below
    "airborne_7_px_above_the_hitbox_top_is_behind": (112, 133, True, True, None),
    "nearest_wins_over_the_lower_index": (708, FLOOR_Y, False, False, TB),             # centre 716: tie_a 12 away, tie_b 5 (the rows: 5 px)
    "nearest_is_the_lower_index": (700, FLOOR_Y, False, False, TA),                    # centre 708: tie_a 5, tie_b 12
    "a_tie_goes_to_the_lowest_index": (704, FLOOR_Y, False, False, TA),               # centre 712: both 8 away
    "facing_left_only_the_point_left_of_the_centre": (704, FLOOR_Y, True, False, TA),  # tie_b is right of the centre: behind
}
@emulator
def test_the_eligibility_rule_facing_mirror_above_nearest_and_ties(built):
    names = list(ELIGIBLE)
    out = run_cases(built, [(x, y, 2, dict(airborne=air, left=left, extra=[("ph_gp_index", 0, SENTINEL, 1)])) for x, y, left, air, _ in ELIGIBLE.values()])
    for name, (recs, first) in zip(names, out):
        x, y, left, air, want = ELIGIBLE[name]
        press = recs[first]
        py = px(press, "ph_y")
        assert px(press) == x and abs(py - y) <= 1, (name, px(press), py)       # an airborne Player has fallen less than a pixel in the press frame
        assert expected_index(x, py, left) == want, f"{name}: the model says {expected_index(x, py, left)} at y {py}"
        if want is None:
            assert press["ph_state"] != GRAPPLING and press["ph_gp_index"] == SENTINEL and press["audio_sfx_req"] == MISS_SFX + 1, name
        else:
            assert press["ph_state"] == GRAPPLING and press["ph_gp_index"] == want and press["audio_sfx_req"] == 0, name


# ------------------------------------------------------------------------------------------------ entry only from GROUNDED and AIRBORNE (decision 7)
@emulator
@pytest.mark.parametrize("state, flags, kb", [(CLIMBING, 0, 0), (KNOCKED_BACK, 0, 30), (FROZEN, 0, 0), (IN_TRANSITION, 0, 0)])
def test_a_press_in_any_other_state_does_nothing(built, state, flags, kb):
    """The same writes with the B press and with no press give the same records on every frame (state, position, velocity, Health, the point index, the sound); the state is never GRAPPLING,
    the point index keeps its sentinel and no miss sound plays. A press in these states is not even a miss."""
    extra = [("ph_state", 0, state, 1), ("ph_resume", 0, GROUNDED, 1), ("ph_flags", 0, flags, 1), ("ph_kb", 0, kb, 1), ("ph_gp_index", 0, SENTINEL, 1)]
    (press, p0), (control, c0) = run_cases(built, [(56, FLOOR_Y, 3, dict(extra=extra)), (56, FLOOR_Y, 3, dict(extra=extra, first_pad=0))])
    for i in range(3):
        a, b = press[p0 + i], control[c0 + i]
        assert a["ph_state"] != GRAPPLING and a["ph_gp_index"] == SENTINEL and a["audio_sfx_req"] == 0, (state, i)
        assert all(a[k] == b[k] for k in GP_READS_NAMES if k != "wp_result"), (state, i, {k: (a[k], b[k]) for k in GP_READS_NAMES if a[k] != b[k]})


# ------------------------------------------------------------------------------------------------ a Doorway overlapped during the pull (decision 7)
WEST_DOORWAY_W, WEST_DOORWAY_Y = 8, (144, 175)                  # grapple.west: x 0 to 7, y 144 to 175 (maps/grapple.json), direction left
IN_TRANSITION_STATE = 8
DOOR_X, DOOR_Y = 2, 146                                         # airborne inside the west Doorway, low in the opening, the feet 8 or more px below the point: hitbox x 5 to 14, y 148 to 169; `doorway` (16, 160) is 6 px right of the centre, 1 above it (the Lasso reaches only points above the feet)
def in_doorway(r):
    x, y = px(r), px(r, "ph_y")
    return x + 3 < WEST_DOORWAY_W and y + 2 <= WEST_DOORWAY_Y[1] and y + 2 + 22 - 1 >= WEST_DOORWAY_Y[0]
@emulator
def test_a_doorway_overlapped_during_the_pull_is_ignored_until_it_ends(built):
    """Engine fix list item 7: a landing is always inside the Room clear of the edge Doorways, so the pull that overlaps a Doorway is one that starts in it (a jump in the Doorway's opening).
    The Player is airborne in the west Doorway facing right and presses B: the pull to `doorway` runs right and up onto the plank. Every later frame holds LEFT, the pad that fires a left
    Doorway (the pull ignores input), and is followed by triggers_test (operation 2) with LEFT held. While GRAPPLING no call fires, though the hitbox overlaps the Doorway on the first frames. The control run, the same
    start without the B press, fires on its first call: the overlap and LEFT were enough."""
    steps, first = grapple_steps(DOOR_X, DOOR_Y, 1, airborne=True)                 # the press frame holds B only: LEFT would turn the Player to face left, and the point would be behind it
    steps = steps[:first + 1]
    for _ in range(20):
        steps += [Step(2, [], pad=PAD_LEFT), Step(OP_GRAPPLE, [], pad=PAD_LEFT)]
    ctl, cfirst = grapple_steps(DOOR_X, DOOR_Y, 1, airborne=True, pad=PAD_LEFT, first_pad=PAD_LEFT)
    cstart = len(steps)
    steps += ctl[:cfirst + 1] + [Step(2, [], pad=PAD_LEFT)]
    recs, _ = play(built, steps, GP_READS + [("tr_kind", 0, 1)], timeout_s=280)
    press = recs[first]
    assert press["ph_state"] == GRAPPLING and press["ph_gp_index"] == GP["doorway"]["index"] and in_doorway(press)
    n = press["ph_kb"]
    lx, ly = GP["doorway"]["landing"]
    assert n == travel(lx - px(press), ly - px(press, "ph_y")) and n >= 2, n
    trig = [recs[first + 1 + 2 * k] for k in range(20)]                   # the record after the triggers_test call that follows frame k (frame 0 is the press frame)
    frames = [recs[first]] + [recs[first + 2 * k] for k in range(1, 20)]   # the record after frame k
    arrived = next(k for k, r in enumerate(frames) if r["ph_state"] != GRAPPLING)
    assert arrived == n and frames[arrived]["ph_state"] == GROUNDED and (px(frames[arrived]), px(frames[arrived], "ph_y")) == (lx, ly)
    inside = [k for k in range(arrived) if in_doorway(trig[k])]
    assert inside and inside[0] == 0, inside                                # the hitbox overlaps the Doorway on the first frames of the pull
    assert all(r["wp_result"] == TR_NONE and r["ph_state"] == GRAPPLING and r["tr_kind"] == TR_NONE for r in trig[:arrived]), "no Doorway fires during the pull"
    assert not in_doorway(frames[arrived])                                  # the landing is clear of the Doorway
    control = recs[cstart + cfirst + 1]
    assert in_doorway(recs[cstart + cfirst]) and control["wp_result"] == TR_DOORWAY and control["ph_state"] == IN_TRANSITION_STATE and control["tr_kind"] == TR_DOORWAY

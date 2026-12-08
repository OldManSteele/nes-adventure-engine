"""Task 8.4: the controller read, the Player state machine and the pause (engine/src/physics.s; R22.1 to R22.13, R31.18; design 5.4; property P12).

The ROM is the view-only ROM of games/template. The probe (engine/src/physics_probe.s) runs `physics_step` in a loop; this file's Lua scripts feed it, as
test_physics_step.py does, and add what 8.4 needs: a read of the controller (`pad_read_stable`), a state request before a step (`request_state`) and the
State_Byte, the pause flag and the resume state after every step.

Part 1 (this part): the controller read and a harness fault that corrupts one read of $4016."""
import pytest
from harness import run_rom
from test_physics_step import REPO, build, normal  # noqa: F401  (`normal` is a fixture: the view-only ROM of the template)

emulator = pytest.mark.emulator

# ------------------------------------------------------------------------------------------------ the controller read

READ_LUA = r"""
local WINDOW = 4                                     -- frames of one buttons value; the first one is skipped (the emulator polls the buttons at the start of a frame)
local HELD, ACTIVE = 0, false
local reads, variant, iter = 0, 0, 0
local intr, t0, cyc = false, 0, 0
local rec = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_pad_read_stable", function() intr = false; t0 = cycles() end)
on_exec("ph_pad_rts", function() cyc = intr and 0 or (cycles() - t0 + 6) end)
at_frame(2, function() wr8("viewer_probe", 2); wr8("pp_read", 1) end)

emu.addEventCallback(function()
  local m = HELD
  emu.setInput({ a = m & 0x80 ~= 0, b = m & 0x40 ~= 0, select = m & 0x20 ~= 0, start = m & 0x10 ~= 0,
                 up = m & 0x08 ~= 0, down = m & 0x04 ~= 0, left = m & 0x02 ~= 0, right = m & 0x01 ~= 0 }, 0)
end, emu.eventType.inputPolled)

-- the fault: the read number `variant` of the iteration (1 = the first read of $4016) has bit 0 flipped; variant 0 = no fault
emu.addMemoryCallback(function(addr, value)
  reads = reads + 1
  if reads == variant then return value ~ 1 end
end, emu.callbackType.read, 0x4016)

local started = nil                                  -- the frame in which the probe first ran (the Room loads first)
on_frame(function(f)
  if started == nil then return end
  local k = f - started
  if k < 0 then return end
  local w, pos = k // WINDOW, k % WINDOW
  if w >= #HELDS then expect_true("the read ran", #rec > 0); info("reads", table.concat(rec, ";")); finish(); return true end
  HELD = HELDS[w + 1]
  ACTIVE = pos ~= 0
end)

on_exec("_pp_before", function()
  if started == nil then started = frame_number() end
  reads = 0; variant = iter % 17; iter = iter + 1
end)
on_exec("_pp_after", function()
  if not ACTIVE then return end
  rec[#rec + 1] = string.format("%02x,%02x,%d,%d,%d", HELD, rd8("pp_pad"), variant, reads, cyc)
end)
"""

HELDS = [0x00, 0xFF, 0xA5, 0x5A, 0x80, 0x01, 0x42, 0x2C, 0x18]


def parse_reads(text):
    out = []
    for item in text.split(";"):
        held, got, variant, reads, cycles = item.split(",")
        out.append((int(held, 16), int(got, 16), int(variant), int(reads), int(cycles)))
    return out


@emulator
def test_the_controller_read_returns_the_buttons_and_survives_one_corrupted_read(normal):
    """R22.12 and the DMC fix: `pad_read_stable` reads the controller again until two reads in a row are equal. The harness fault flips bit 0 of one read of
    $4016, the first to the sixteenth read of one call. Result for every buttons value and every fault: the buttons that are held. Cost: 16 reads with no
    fault; 24 when the fault is in the first read (one more read); 32 when it is in the second (two more: a wrong second read is also outvoted by a
    third and a fourth). The cycles of the clean read and of the worst fault are measured."""
    body = "HELDS = {" + ",".join(str(h) for h in HELDS) + "}\n" + READ_LUA
    result = run_rom(normal.rom, normal.symbols, body, timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    recs = parse_reads(result.info["reads"])
    seen = {}
    for held, got, variant, reads, cycles in recs:
        assert got == held, (hex(held), hex(got), variant)
        want_reads = 16 if variant == 0 else 24 if variant <= 8 else 32
        assert reads == want_reads, (hex(held), variant, reads)
        seen.setdefault(held, set()).add(variant)
    for held in HELDS:
        assert seen.get(held) == set(range(17)), (hex(held), sorted(seen.get(held, ())))
    clean = [c for _, _, v, _, c in recs if v == 0 and c]
    worst = [c for _, _, v, _, c in recs if v > 8 and c]
    assert clean and worst
    print(f"pad_read_stable: {len(recs)} calls; no fault {min(clean)} to {max(clean)} cycles; one corrupted read in the second pass {max(worst)} cycles")
    assert max(clean) < 400 and max(worst) < 800


# ------------------------------------------------------------------------------------------------ the state runs (the probe with requests)

import random
from dataclasses import dataclass

from harness import player_states as ps
from test_physics_step import (COL_EMPTY, EV_JUMP, EV_LANDED, EV_LOST, EV_PRESS, FACING_LEFT, PAD_A, PAD_B, PAD_DOWN, PAD_LEFT, PAD_RIGHT,  # noqa: E402,F401
                               PAD_SELECT, PAD_START, PAD_UP, STANDING, Room, Run, Step, constants, hero_hitbox, index_of, put, random_pads,
                               random_room, random_start, rows13, s16, stand_y, COL_LADDER, COL_PLATFORM, COL_SOLID, PP_MAP_BYTES)

G, A, C, L, S, K, D, F, T, GR = range(10)
NO_REQUEST = 0xFF


@dataclass
class SStep(Step):
    """One step of a run of the state probe: the physics fields of `Step`, and the state machine."""
    state: int = 0
    resume: int = 0
    paused: int = 0
    res: int = NO_REQUEST            # the result of the request made before the step (1 changed, 0 blocked), or NO_REQUEST
    mid: int = 0                     # the Player_State after the request and before the step
    applied: int = 0                 # transitions applied in the whole iteration (the request and the step)
    in_step: int = 0                 # transitions applied inside the step


@dataclass
class SRun(Run):
    state: int = 0
    resume: int = 0
    paused: int = 0
    reqs: list = None                # one entry for each step: None, or the state to request before the step


RECORD = 25


def parse_state_steps(text):
    data = bytes.fromhex(text)
    out = []
    for i in range(0, len(data), RECORD):
        r = data[i:i + RECORD]
        out.append(SStep(x=s16(r[1], r[2]), xf=r[0], y=s16(r[4], r[5]), yf=r[3], vx=s16(r[6], r[7]), vy=s16(r[8], r[9]), flags=r[10], drop=r[11],
                         cycles=r[12] << 8 | r[13], coyote=r[14], buffer=r[15], land=r[16], ev=r[17], state=r[18], resume=r[19], paused=r[20],
                         res=r[21], mid=r[22], applied=r[23], in_step=r[24]))
    return out


STATE_LUA = r"""
local S = {}
for _, n in ipairs({"ph_x", "ph_y", "ph_vx", "ph_vy", "ph_flags", "ph_drop", "ph_prev", "ph_hbx", "ph_hby", "ph_hbw", "ph_hbh",
                    "ph_coyote", "ph_buffer", "ph_land", "ph_ev", "ph_state", "ph_resume", "ph_paused",
                    "pp_pad", "pp_req", "pp_res", "pp_mid", "pp_setup", "pp_width", "pp_rows", "pp_map"}) do S[n] = sym(n) end
local function b(a) return emu.read(a, CPU) end
local function w(a, v) emu.write(a, v % 256, CPU) end
local function w16(a, v) v = v % 65536; w(a, v % 256); w(a + 1, math.floor(v / 256)) end
local run, step, phase = 1, 0, 0
local intr, t0, cyc, in_step, applied, applied_in, req = false, 0, 0, false, 0, 0, 0
local rec = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_physics_step", function() intr = false; t0 = cycles(); in_step = true; applied_in = 0 end)
on_exec("ph_step_rts", function() cyc = intr and 0 or (cycles() - t0 + 6); in_step = false end)
on_exec("ph_applied", function() applied = applied + 1; if in_step then applied_in = applied_in + 1 end end)
at_frame(2, function() wr8("viewer_probe", 2) end)

on_exec("_pp_before", function()
  if run > #RUNS then return end
  local r = RUNS[run]
  if phase == 0 then
    for i = 1, #r.map // 2 do w(S.pp_map + i - 1, tonumber(r.map:sub(2 * i - 1, 2 * i), 16)) end
    w16(S.pp_width, r.w); w(S.pp_rows, r.rows); w(S.pp_setup, 1)
    phase = 1
    return
  end
  if phase == 1 then
    w(S.ph_x, r.xf); w16(S.ph_x + 1, r.x); w(S.ph_y, r.yf); w16(S.ph_y + 1, r.y)
    w16(S.ph_vx, r.vx); w16(S.ph_vy, r.vy); w(S.ph_flags, r.flags); w(S.ph_drop, r.drop); w(S.ph_prev, r.prev); w(S.ph_coyote, r.coyote)
    w(S.ph_buffer, r.buffer); w(S.ph_land, r.land); w(S.ph_state, r.state); w(S.ph_resume, r.resume); w(S.ph_paused, r.paused)
    w(S.ph_hbx, r.hb[1]); w(S.ph_hby, r.hb[2]); w(S.ph_hbw, r.hb[3]); w(S.ph_hbh, r.hb[4])
    phase = 2; step = 0; rec = {}
  end
  w(S.pp_pad, tonumber(r.pads:sub(2 * step + 1, 2 * step + 2), 16))
  req = tonumber(r.reqs:sub(2 * step + 1, 2 * step + 2), 16)           -- 0: none, else the state + 1
  w(S.pp_req, req)
  applied = 0
end)

on_exec("_pp_after", function()
  if run > #RUNS or phase ~= 2 then return end
  rec[#rec + 1] = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%04x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x",
    b(S.ph_x), b(S.ph_x + 1), b(S.ph_x + 2), b(S.ph_y), b(S.ph_y + 1), b(S.ph_y + 2), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1),
    b(S.ph_flags), b(S.ph_drop), cyc, b(S.ph_coyote), b(S.ph_buffer), b(S.ph_land), b(S.ph_ev),
    b(S.ph_state), b(S.ph_resume), b(S.ph_paused), req == 0 and 255 or b(S.pp_res), b(S.pp_mid), applied, applied_in)
  step = step + 1
  if step == RUNS[run].n then
    info("run" .. (run - 1), table.concat(rec))
    run = run + 1; phase = 0
    if run > #RUNS then expect_eq("runs played", run - 1, #RUNS); finish() end
  end
end)
"""


def state_lua_runs(runs, table):
    idx = {t: index_of(table, t) for t in (COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER)}
    items = []
    for r in runs:
        assert len(r.room.types) <= PP_MAP_BYTES
        cells = "".join(f"{idx[t]:02x}" for t in r.room.types)
        pads = "".join(f"{p:02x}" for p in r.pads)
        reqs = "".join("00" if q is None else f"{q + 1:02x}" for q in (r.reqs or [None] * len(r.pads)))
        assert len(reqs) == len(pads)
        ox, oy, hw, hh = r.hb
        items.append(f'{{map="{cells}", w={r.room.width}, rows={r.room.rows}, x={r.x}, xf={r.xf}, y={r.y}, yf={r.yf}, vx={r.vx}, vy={r.vy}, flags={r.flags}, '
                     f'drop={r.drop}, prev={r.prev}, coyote={r.coyote}, buffer={r.buffer}, land={r.land}, state={r.state}, resume={r.resume}, '
                     f'paused={r.paused}, hb={{{ox},{oy},{hw},{hh}}}, pads="{pads}", reqs="{reqs}", n={len(r.pads)}}}')
    return "RUNS = {\n" + ",\n".join(items) + "\n}\n" + STATE_LUA


def play_states(built, runs, timeout_s=250):
    result = run_rom(built.rom, built.symbols, state_lua_runs(runs, built.table), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    for i, r in enumerate(runs):
        r.steps = parse_state_steps(result.info[f"run{i}"])
        assert len(r.steps) == len(r.pads)
    return runs


def standing_run(hb, **kw):
    """A Run that stands on the floor of a plain 16 x 13 Room."""
    kw.setdefault("x", 64)
    return SRun(rows13(), y=stand_y(12, hb), flags=STANDING, **kw)


def air_run(**kw):
    kw.setdefault("x", 64)
    kw.setdefault("y", 40)
    return SRun(rows13(), **kw)


# ------------------------------------------------------------------------------------------------ the table

@emulator
def test_every_move_from_every_state_matches_the_documented_table(normal):
    """R22.3, R22.4, R22.6, R22.7: from each of the 10 states, a request for each of the 10 states, for 6 numbers that are no state (10 to 15) and for 254.
    The request answers 1 and moves the state exactly when the table of `harness/player_states.py` allows the move; a blocked request, the same state
    included, answers 0 and changes nothing (the state, and the resume state of FROZEN). A move to FROZEN keeps the old state."""
    hb = hero_hitbox()
    asked = list(range(16)) + [254]
    runs = [standing_run(hb, state=s, reqs=[t], pads=[0], resume=0xEE) if s == G else air_run(state=s, reqs=[t], pads=[0], resume=0xEE)
            for s in range(ps.COUNT) for t in asked]
    play_states(normal, runs)
    blocked = moved = 0
    for (s, t), r in zip([(s, t) for s in range(ps.COUNT) for t in asked], runs):
        step = r.steps[0]
        allowed = t in ps.ALLOWED[s]
        assert step.res == int(allowed), (ps.STATES[s], t, step.res)
        assert step.mid == (t if allowed else s), (ps.STATES[s], t, step.mid)
        assert step.resume == (s if allowed and t == ps.FROZEN else 0xEE), (ps.STATES[s], t, step.resume)
        assert step.applied - step.in_step == int(allowed) and step.in_step <= 1, (ps.STATES[s], t, step)
        assert step.state < ps.COUNT
        moved += allowed
        blocked += not allowed
    print(f"{moved} moves allowed and {blocked} blocked (the same state, a refused move, or no state) of {len(runs)} requests")
    assert moved == sum(len(v) for v in ps.ALLOWED.values()) == 56                  # 56 allowed moves (50 before task 10.6: GRAPPLING adds 2 entries and 4 exits)
    assert blocked == len(runs) - 56 == 10 * 17 - 56 and ps.ALLOWED[ps.IN_TRANSITION] == {ps.GROUNDED, ps.AIRBORNE, ps.CLIMBING}
    assert set(ps.REASONS) == {(s, t) for s in range(ps.COUNT) for t in range(ps.COUNT) if t not in ps.ALLOWED[s]}


# ------------------------------------------------------------------------------------------------ the dispatch

PHYSICS_FIELDS = ("x", "xf", "y", "yf", "vx", "vy", "flags", "drop", "coyote", "buffer", "land")


def fields(step, names=PHYSICS_FIELDS):
    return tuple(getattr(step, n) for n in names)


@emulator
def test_grounded_and_airborne_follow_the_ground_support_one_transition_at_a_time(normal):
    """R22.6: a Player that walks off a ledge goes GROUNDED -> AIRBORNE on the step that loses support and AIRBORNE -> GROUNDED on the step that lands,
    each with exactly one transition applied inside that step and none outside it."""
    hb = hero_hitbox()
    room = rows13()
    for col in range(0, 6):
        put(room, col, 11, "#")                                       # a block 6 Metatiles wide, one above the floor
    off = SRun(room, x=60, y=stand_y(11, hb), flags=STANDING, pads=[PAD_RIGHT] * 40)
    jump = standing_run(hb, pads=[PAD_A] + [0] * 60)
    fall = air_run(pads=[0] * 40)
    play_states(normal, [off, jump, fall])
    lost = [i for i, s in enumerate(off.steps) if s.ev & EV_LOST]
    landed = [i for i, s in enumerate(off.steps) if s.ev & EV_LANDED]
    assert len(lost) == 1 and len(landed) == 1
    assert [s.state for s in off.steps] == [G] * lost[0] + [A] * (landed[0] - lost[0]) + [G] * (len(off.steps) - landed[0])
    assert [i for i, s in enumerate(off.steps) if s.in_step] == [lost[0], landed[0]]
    assert all(s.applied == s.in_step <= 1 and s.res == NO_REQUEST for s in off.steps)
    assert [s.state for s in jump.steps][:1] == [A] and jump.steps[-1].state == G and sum(s.in_step for s in jump.steps) == 2
    assert fall.steps[0].state == A and fall.steps[-1].state == G and sum(s.in_step for s in fall.steps) == 2          # starts in the air in GROUNDED


@emulator
def test_a_dead_frozen_or_transitioning_player_runs_no_step_and_ignores_the_buttons(normal):
    """R22.9, R14.2, R14.3: in DEAD, FROZEN and IN_TRANSITION nothing changes in a step, whatever the buttons: position, velocity, flags and every timer stay.
    A button that is down when the Player is released is not a new press, so a held jump button does not start a jump (R14.2: no press is remembered)."""
    hb = hero_hitbox()
    busy = [PAD_A | PAD_RIGHT, PAD_A | PAD_LEFT | PAD_DOWN, PAD_B | PAD_UP, PAD_A | PAD_RIGHT, 0, PAD_A, PAD_SELECT]
    runs = [air_run(state=s, x=100, vx=300, vy=-200, drop=3, coyote=2, buffer=3, land=2, pads=busy) for s in (D, F, T)]
    # released in the air with A held since the held steps, and on the floor with A held: no jump; a control with a fresh press jumps
    released = standing_run(hb, state=F, pads=[PAD_A] * 3 + [PAD_A] * 4, reqs=[None] * 3 + [G] + [None] * 3)
    pressed = standing_run(hb, state=F, pads=[0] * 3 + [PAD_A] * 4, reqs=[None] * 3 + [G] + [None] * 3)
    play_states(normal, runs + [released, pressed])
    for s, r in zip((D, F, T), runs):
        assert all(fields(st) == (100, 0, 40, 0, 300, -200, 0, 3, 2, 3, 2) and st.state == s for st in r.steps)
        assert all(st.in_step == 0 and st.res == NO_REQUEST for st in r.steps)
    assert [st.state for st in released.steps] == [F, F, F, G, G, G, G] and not any(st.ev & EV_JUMP for st in released.steps)
    assert [bool(st.ev & EV_JUMP) for st in pressed.steps].index(True) == 3 and pressed.steps[3].state == A
    assert all(st.resume == G for st in released.steps[3:])


@emulator
def test_frozen_remembers_the_state_it_left_and_the_player_resumes_in_it(normal):
    """R22.8 to R22.10: a Player frozen in the air stays frozen and unchanged for as long as the cause lasts, then goes back to the state it left (the
    caller requests ph_resume), and the step of the same frame is a Physics_Step again (the Player falls on)."""
    air = air_run(vy=64, pads=[0] * 7, reqs=[None, F, None, None, A, None, None])
    play_states(normal, [air])
    cfg = constants(normal)
    st = air.steps
    assert [s.state for s in st] == [A, F, F, F, A, A, A]
    assert all(fields(s) == fields(st[0]) for s in st[1:4]) and all(s.resume == A for s in st[1:])
    assert st[4].res == 1 and st[4].vy == st[3].vy + cfg["PHYS_GRAVITY"] and st[4].y > st[3].y


# ------------------------------------------------------------------------------------------------ the input response of each state

@emulator
def test_each_state_lets_through_only_the_buttons_of_its_mask(normal):
    """R18.9, R19.3, R20.4, R22.4: CRAWLING starts no jump and remembers no press; CLIMBING ignores left and right; KNOCKED_BACK ignores directions and
    jump and keeps its own horizontal velocity (only a wall stops it). The controls (GROUNDED, AIRBORNE, SWIMMING) take the same buttons."""
    hb = hero_hitbox()
    jump_and_walk = [PAD_A | PAD_RIGHT] + [PAD_RIGHT] * 5 + [PAD_A | PAD_LEFT] * 3
    crawl = standing_run(hb, state=C, pads=jump_and_walk)
    ground = standing_run(hb, state=G, pads=jump_and_walk)
    swim = standing_run(hb, state=S, pads=jump_and_walk)
    climb = air_run(state=L, pads=[PAD_RIGHT] * 5 + [PAD_LEFT] * 5)
    drift = air_run(state=A, pads=[PAD_RIGHT] * 5 + [PAD_LEFT] * 5)
    knock = standing_run(hb, state=K, vx=384, pads=[PAD_A | PAD_LEFT, PAD_LEFT, PAD_LEFT | PAD_DOWN | PAD_A, PAD_UP, 0, 0])
    knock_air = air_run(state=K, vx=-384, vy=-300, pads=[PAD_RIGHT | PAD_A] * 6)
    play_states(normal, [crawl, ground, swim, climb, drift, knock, knock_air])
    assert not any(s.ev & (EV_JUMP | EV_PRESS) for s in crawl.steps) and all(s.buffer == 0 and s.vy == 0 and s.standing for s in crawl.steps)
    assert crawl.steps[0].vx == 384 and crawl.steps[-1].vx == -384                         # walking works while crawling
    assert ground.steps[0].ev & EV_JUMP and swim.steps[0].ev & EV_JUMP
    assert all(s.vx == 0 and s.x == 64 for s in climb.steps) and any(s.vx for s in drift.steps)
    assert all(s.vx == 384 for s in knock.steps) and not any(s.ev & (EV_JUMP | EV_PRESS) for s in knock.steps)          # not even the decelerating
    cfg = constants(normal)
    vy, want = -300, []
    for _ in knock_air.steps:                                           # the jump button is masked, so the rising part falls with the released-jump Gravity
        vy += cfg["PHYS_RELEASE_GRAVITY"] if vy < 0 else cfg["PHYS_GRAVITY"]
        want.append(vy)
    assert all(s.vx == -384 for s in knock_air.steps) and [s.vy for s in knock_air.steps] == want and not any(s.ev & EV_JUMP for s in knock_air.steps)
    assert [s.x for s in knock.steps] == [65, 67, 68, 70, 71, 73]       # 1.5 pixels a step to the right, whatever the buttons say


@emulator
def test_b_select_and_up_change_nothing_in_the_physics_in_any_state(normal):
    """R22.12: the A button jumps, Start pauses, the directions move; B (attack), Select (cycle the weapon) and Up do nothing in the Physics_Step."""
    hb = hero_hitbox()
    quiet, noisy = [], []
    for s in (G, A, C, L, S, K):
        for build_run in (standing_run, lambda hb_, **kw: air_run(**kw)):
            kw = dict(state=s, vx=0 if s in (G, A, C, L, S) else 128)
            quiet.append(build_run(hb, pads=[0] * 12, **kw))
            noisy.append(build_run(hb, pads=[PAD_B, PAD_SELECT, PAD_UP, PAD_B | PAD_SELECT | PAD_UP] * 3, **kw))
    play_states(normal, quiet + noisy)
    for q, n in zip(quiet, noisy):
        assert [fields(s, PHYSICS_FIELDS + ("ev", "state")) for s in q.steps] == [fields(s, PHYSICS_FIELDS + ("ev", "state")) for s in n.steps]


# ------------------------------------------------------------------------------------------------ the pause

@emulator
def test_start_pauses_and_resumes_and_a_pause_changes_nothing(normal):
    """R22.12, R22.13, R14.7: a new press of Start pauses (no Physics_Step in that frame or after it), a second new press resumes (the first Physics_Step
    is in the frame after it); a held Start does not toggle; counters, position and velocity stay while paused; a button held through the pause is not a
    new press; Start does nothing in DEAD, FROZEN and IN_TRANSITION."""
    hb = hero_hitbox()
    walk = [PAD_RIGHT] * 3 + [PAD_RIGHT | PAD_START] * 3 + [PAD_RIGHT] * 2 + [PAD_RIGHT | PAD_START] + [PAD_RIGHT] * 3
    walking = standing_run(hb, pads=walk)
    # in the air with every timer running; A is held when the pause begins and stays held until after the resume
    pause_pads = [PAD_A | PAD_START, PAD_A, PAD_A | PAD_START] + [PAD_A] * 5
    timers = air_run(vy=-100, drop=5, coyote=3, buffer=0, land=3, prev=0, pads=pause_pads)
    remembered = air_run(vy=-100, drop=5, coyote=0, buffer=4, land=3, prev=0, pads=pause_pads)
    held = [air_run(state=s, pads=[PAD_START, 0, PAD_START]) for s in (D, F, T)]
    play_states(normal, [walking, timers, remembered] + held)
    xs = [s.x for s in walking.steps]
    assert [s.paused for s in walking.steps] == [0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 0]
    assert xs[:3] == [65, 67, 68] and xs[2:8] == [68] * 6 and xs[8] == 68 and xs[9:] == [70, 71, 73]          # 1.5 pixels a step, none while paused or on the resume frame
    for r, want in ((timers, (3, 0, 3)), (remembered, (0, 4, 3))):
        assert [s.paused for s in r.steps] == [1, 1, 0, 0, 0, 0, 0, 0]
        frozen_fields = fields(r.steps[0])
        assert fields(r.steps[1]) == frozen_fields and fields(r.steps[2]) == frozen_fields and frozen_fields[4:6] == (0, -100)
        assert [s.drop for s in r.steps][:3] == [5, 5, 5] and (r.steps[0].coyote, r.steps[0].buffer, r.steps[0].land) == want
        assert not any(s.ev & EV_JUMP for s in r.steps)                                     # A has been down since before the pause: no new press
        assert r.steps[3].y != r.steps[2].y                                                 # and the Player falls on in the frame after the resume
    for r in held:
        assert all(s.paused == 0 for s in r.steps)


# ------------------------------------------------------------------------------------------------ P12

P12_SEQUENCES = 50
P12_STEPS = 3600
SEED = 84
BUDGET_STEP_CYCLES = 3240 - 156           # as in test_physics_step.py


REQUEST_WEIGHTS = [6, 2, 2, 2, 2, 2, 1, 1, 1, 2]       # GROUNDED is asked for more often, so that the Player is out of DEAD, FROZEN and IN_TRANSITION most of the time


def random_requests(rng, steps):
    """None for most steps; now and then a request for a state, mostly a real one (0 to 9), sometimes a number that is no state (10 to 15)."""
    return [None if rng.random() > 0.04 else
            (rng.choices(range(10), REQUEST_WEIGHTS)[0] if rng.random() < 0.9 else rng.randrange(10, 16)) for _ in range(steps)]


def check_p12(run, label, seen):
    """P12 (R22.11, R22.6, R22.7, R22.9, R22.13, R14.2): over every step of a run.
    - the State_Byte is always one of the states; a request moves it exactly when the table allows, and the answer says so;
    - the step applies at most one transition and only those of the table; the state update moves GROUNDED to AIRBORNE when there is no ground support and
      AIRBORNE to GROUNDED when there is, and no other state changes by itself;
    - no Physics_Step runs (nothing but the state changes, by request) in DEAD, FROZEN, IN_TRANSITION, while paused, in the frame of a Start press;
    - Start pauses and resumes exactly as R22.13 says; CRAWLING and KNOCKED_BACK never start a jump."""
    state, resume, paused, prev_pad = run.state, run.resume, run.paused, run.prev
    before = (run.x, run.xf, run.y, run.yf, run.vx, run.vy, run.flags, run.drop, run.coyote, run.buffer, run.land)
    stats = {"stepped": 0, "paused": 0, "held": 0, "derived": 0, "requests": 0}
    for i, s in enumerate(run.steps):
        where = f"{label} step {i} {s}"
        t, pad = run.reqs[i], run.pads[i]
        if t is None:
            assert s.res == NO_REQUEST and s.mid == state, where
        else:
            allowed = t in ps.ALLOWED[state]
            assert s.res == int(allowed) and s.mid == (t if allowed else state), where
            assert s.applied - s.in_step == int(allowed), where
            seen["allowed" if allowed else "blocked"].add((state, t))
            stats["requests"] += 1
            if allowed and t == ps.FROZEN:
                resume = state
        assert s.resume == resume, where
        mid = s.mid
        assert s.state < ps.COUNT and s.in_step <= 1, where
        press = bool(pad & PAD_START) and not prev_pad & PAD_START
        held = mid in ps.HELD
        stepped = not press and not paused and not held
        if press:
            paused_after = 0 if paused else int(not held)
        else:
            paused_after = paused
        assert s.paused == paused_after, where
        if stepped:
            stats["stepped"] += 1
            if mid == G:
                want = A if not s.standing else G
            elif mid == A:
                want = G if s.standing else A
            else:
                want = mid
            assert s.state == want and s.in_step == int(want != mid), where
            stats["derived"] += want != mid
            if want != mid:
                assert want in ps.ALLOWED[mid]
                seen["derived"].add((mid, want))
            if mid in (C, K):
                assert not s.ev & EV_JUMP, where
        else:
            assert s.state == mid and s.in_step == 0 and fields(s) == before, where
            stats["paused" if (paused or paused_after) else "held"] += 1
        state, paused, prev_pad, before = s.state, s.paused, pad, fields(s)
    return stats


@emulator
def test_p12_50_random_sequences_of_3600_steps(normal):
    """P12 over 50 random sequences of 3,600 steps: random Rooms, random buttons (Start included) and, on 4 steps in 100, a request for a random state."""
    rng = random.Random(SEED)
    hb = hero_hitbox()
    runs = []
    for _ in range(P12_SEQUENCES):
        room = random_room(rng, pits=True)
        x, y = random_start(rng, room, hb)
        runs.append(SRun(room, x=x, y=y, xf=rng.randrange(256), yf=rng.randrange(256), pads=random_pads(rng, P12_STEPS, start=True), prev=rng.choice([0, PAD_A]),
                         state=rng.choice([G, A]), reqs=random_requests(rng, P12_STEPS)))
    play_states(normal, runs, timeout_s=1500)
    seen = {"allowed": set(), "blocked": set(), "derived": set()}
    totals = {}
    for i, r in enumerate(runs):
        for k, v in check_p12(r, f"sequence {i}", seen).items():
            totals[k] = totals.get(k, 0) + v
    print(f"P12: {len(runs)} sequences of {P12_STEPS} steps: {totals}; requests allowed {len(seen['allowed'])} of "
          f"{sum(len(v) for v in ps.ALLOWED.values())} moves, refused {len(seen['blocked'])} of {ps.COUNT * 16 - sum(len(v) for v in ps.ALLOWED.values())} (state, request) pairs, "
          f"derived {sorted(seen['derived'])}")
    assert seen["allowed"] == {(s, t) for s in range(ps.COUNT) for t in ps.ALLOWED[s]}, "the random requests missed a move of the table"
    assert {(s, t) for s, t in seen["blocked"] if t < ps.COUNT} == {(s, t) for s in range(ps.COUNT) for t in range(ps.COUNT) if t not in ps.ALLOWED[s]}
    assert seen["derived"] == {(G, A), (A, G)}
    assert totals["stepped"] > 20000 and totals["paused"] > 1000 and totals["held"] > 1000
    cycles = [s.cycles for r in runs for s in r.steps if s.cycles]
    print(f"cycles physics_step with the state machine: max {max(cycles)}, mean {sum(cycles) / len(cycles):.0f}, min {min(cycles)} over {len(cycles)} steps")
    assert max(cycles) <= BUDGET_STEP_CYCLES


# ------------------------------------------------------------------------------------------------ the guide

def test_the_guide_has_the_same_table_and_the_same_blocked_moves_as_the_harness_table():
    """R22.3, R22.4: engine/docs/player-states.md lists the Player_State set, the matrix and every Blocked_Transition with its condition."""
    text = (REPO / "engine" / "docs" / "player-states.md").read_text()
    matrix = {}
    for line in text.splitlines():
        if line.startswith("| **"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            matrix[cells[0].strip("*")] = cells[1:]
    assert list(matrix) == ps.STATES
    for s, name in enumerate(ps.STATES):
        want = ["=" if s == t else ("Y" if t in ps.ALLOWED[s] else "-") for t in range(ps.COUNT)]
        assert matrix[name] == want, name
    listed = set()
    section = text.split("### The Blocked_Transitions and their conditions (R22.4)")[1].split("Blocking conditions that depend on the world")[0]
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("| From") and not line.startswith("|---"):
            frm, to, reason = (c.strip() for c in line.strip("|").split("|"))
            assert reason
            for t in to.split(","):
                listed.add((ps.STATES.index(frm), ps.STATES.index(t.strip())))
    assert listed == {(s, t) for (s, t) in ps.REASONS if s != t}
    for name in ps.STATES:                                      # the set table names every state, once
        assert text.count(f"| {name} |") >= 1

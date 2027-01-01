"""Task 28.8, reworked by task 31.3: the levitate Ability and its Levitate_Charge (engine/src/physics.s ph_lev_step; R57.1 to R57.9; design 5.23; docs/spec-proposals/levitate-bar.md).
The ROM is the view-only ROM of a copy of games/template with an Ability whose effect is `levitate` (20 frames), so it builds with -D LEVITATE. The probe (engine/src/physics_probe.s)
runs `physics_step` in a loop; the Lua script below plays *runs* as test_slide.py does: for each run it writes a Room and the Player, feeds one controller byte per step, makes the
state request and the damage call of the step before it, and records the Player after every step (position, velocity, flags, state, the charge, the extra jumps left, the events,
the number of hover steps in the step (a hook on `ph_lev_hover`) and the cycles of the step). The hover flag is bit 4 of ph_flags.
Scenario tests: the charge drains one per hover frame and the Player falls at once when it is empty, a release stops the hover, it resumes with the charge left, the air does not refill,
the ground refills one per step (exactly FRAMES from empty), a partial refill gives a shorter hover, a hit and a Room_Transition keep the charge, no hover from the ground and none from a
press held since the jump, it comes after the extra jumps, no Ability means no hover. Property test (R57.7): over random input sequences the hover frames since the last ground frame never
exceed FRAMES and the charge stays 0 to FRAMES. The cycles of the hover step and of the same steps without the Ability are asserted against the budget and printed."""
import random
import shutil
from dataclasses import dataclass, field
import pytest
from harness import run_rom
from test_physics_step import (BUDGET_STEP_CYCLES, COL_EMPTY, COL_LADDER, COL_PLATFORM, COL_SOLID, PAD_A, PAD_LEFT, PAD_RIGHT, PP_MAP_BYTES, REPO, STANDING, Room, build,
                               hero_hitbox, index_of, rows13, stand_y)
emulator = pytest.mark.emulator
G, A, K, T = 0, 1, 5, 8                                         # Player_States used here (physics.h)
FRAMES = 20                                                     # the levitate Ability of the ROM
HB = (3, 2, 10, 22)
GRAVITY = 64                                                    # the template's gravity 0.25 in Fixed_Point_8_8
EV_XJUMP = 0x10
HOVER = 0x10                                                    # the hover flag in ph_flags (PH_HOVER)
LEVITATE = f"  - {{name: Levitate, id: 1, effect: levitate, params: {{frames: {FRAMES}}}, message: msg.levitate}}\n"
@pytest.fixture(scope="module")
def lev_rom(tmp_path_factory):
    root = tmp_path_factory.mktemp("levitate")
    project = root / "template"
    shutil.copytree(REPO / "games" / "template", project)
    with (project / "config" / "abilities.yaml").open("a") as f:
        f.write(LEVITATE)
    with (project / "config" / "text.yaml").open("a") as f:
        f.write("  msg.levitate: LEVITATE\n")
    return build(root, project)
@pytest.fixture(scope="module")
def plain_rom(tmp_path_factory):
    """The same template with no levitate Ability: no hover symbols (R57.6) and the step cost without the hover."""
    root = tmp_path_factory.mktemp("levitate_plain")
    project = root / "template"
    shutil.copytree(REPO / "games" / "template", project)
    return build(root, project)
@dataclass
class Rec:
    x: int
    y: int
    vx: int
    vy: int
    flags: int
    state: int
    charge: int
    xleft: int
    ev: int
    hover: int
    health: int
    cycles: int
    @property
    def standing(self):
        return bool(self.flags & STANDING)
    @property
    def hovering(self):
        return bool(self.flags & HOVER)
@dataclass
class LRun:
    room: Room
    x: int
    y: int
    pads: list
    state: int = A
    flags: int = 0
    prev: int = 0
    vy: int = 0
    ok: int = 1
    xmax: int = 0
    xleft: int = 0
    charge: int = FRAMES
    reqs: list = None                # None or a state for each step: request_state before the step
    dmg: list = None                 # None or (amount, kind, source x) for each step
    steps: list = field(default_factory=list)
    def __post_init__(self):
        self.reqs = self.reqs or [None] * len(self.pads)
        self.dmg = self.dmg or [None] * len(self.pads)
LUA = r"""
local S = {}
for _, n in ipairs({"ph_x", "ph_y", "ph_vx", "ph_vy", "ph_flags", "ph_drop", "ph_prev", "ph_hbx", "ph_hby", "ph_hbw", "ph_hbh", "ph_coyote", "ph_buffer", "ph_land", "ph_ev",
                    "ph_state", "ph_resume", "ph_paused", "ph_xmax", "ph_xleft", "ph_inv", "ph_kb", "ph_health",
                    "pp_pad", "pp_req", "pp_setup", "pp_width", "pp_rows", "pp_map", "pp_dreq", "pp_dmg", "pp_dkind", "pp_dsrc"}) do S[n] = sym(n) end
if HAS_HOVER then for _, n in ipairs({"ph_lev_ok", "ph_lev_charge"}) do S[n] = sym(n) end end
local function b(a) return emu.read(a, CPU) end
local function w(a, v) emu.write(a, v % 256, CPU) end
local function w16(a, v) v = v % 65536; w(a, v % 256); w(a + 1, math.floor(v / 256)) end
local run, step, phase = 1, 0, 0
local intr, t0, cyc, hov = false, 0, 0, 0
local rec = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_physics_step", function() intr = false; t0 = cycles(); hov = 0 end)
on_exec("ph_step_rts", function() cyc = intr and 0 or (cycles() - t0 + 6) end)
if HAS_HOVER then on_exec("ph_lev_hover", function() hov = hov + 1 end) end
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
    w(S.ph_x, 0); w16(S.ph_x + 1, r.x); w(S.ph_y, 0); w16(S.ph_y + 1, r.y)
    w16(S.ph_vx, 0); w16(S.ph_vy, r.vy); w(S.ph_flags, r.flags); w(S.ph_drop, 0); w(S.ph_prev, r.prev); w(S.ph_coyote, 0)
    w(S.ph_buffer, 0); w(S.ph_land, 0); w(S.ph_state, r.state); w(S.ph_resume, 0); w(S.ph_paused, 0); w(S.ph_ev, 0)
    w(S.ph_hbx, 3); w(S.ph_hby, 2); w(S.ph_hbw, 10); w(S.ph_hbh, 22)
    w(S.ph_xmax, r.xmax); w(S.ph_xleft, r.xleft); w(S.ph_inv, 0); w(S.ph_kb, 0); w(S.ph_health, 100)
    if HAS_HOVER then w(S.ph_lev_ok, r.ok); w(S.ph_lev_charge, r.t) end
    phase = 2; step = 0; rec = {}
  end
  w(S.pp_pad, tonumber(r.pads:sub(2 * step + 1, 2 * step + 2), 16))
  w(S.pp_req, tonumber(r.reqs:sub(2 * step + 1, 2 * step + 2), 16))
  local d = r.dmg[step + 1]
  if d then w(S.pp_dmg, d[1]); w(S.pp_dkind, d[2]); w16(S.pp_dsrc, d[3]); w(S.pp_dreq, 1) end
end)
on_exec("_pp_after", function()
  if run > #RUNS or phase ~= 2 then return end
  rec[#rec + 1] = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%04x",
    b(S.ph_x + 1), b(S.ph_x + 2), b(S.ph_y + 1), b(S.ph_y + 2), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1), b(S.ph_flags), b(S.ph_state),
    HAS_HOVER and b(S.ph_lev_charge) or 0, b(S.ph_xleft), b(S.ph_ev), hov, b(S.ph_health), cyc)
  step = step + 1
  if step == RUNS[run].n then
    info("run" .. (run - 1), table.concat(rec))
    run = run + 1; phase = 0
    if run > #RUNS then expect_eq("runs played", run - 1, #RUNS); finish() end
  end
end)
"""
def s16(lo, hi):
    v = lo | hi << 8
    return v - 65536 if v >= 32768 else v
SIZE = 17
def parse(text):
    data = bytes.fromhex(text)
    out = []
    for i in range(0, len(data), SIZE):
        r = data[i:i + SIZE]
        out.append(Rec(x=s16(r[0], r[1]), y=s16(r[2], r[3]), vx=s16(r[4], r[5]), vy=s16(r[6], r[7]), flags=r[8], state=r[9], charge=r[10], xleft=r[11], ev=r[12],
                       hover=r[13], health=r[14], cycles=r[15] << 8 | r[16]))
    return out
def lua_runs(runs, table, has_hover):
    idx = {t: index_of(table, t) for t in (COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER)}
    items = []
    for r in runs:
        assert len(r.room.types) <= PP_MAP_BYTES
        cells = "".join(f"{idx[t]:02x}" for t in r.room.types)
        pads = "".join(f"{p:02x}" for p in r.pads)
        reqs = "".join("00" if q is None else f"{q + 1:02x}" for q in r.reqs)
        dmg = ", ".join("false" if d is None else f"{{{d[0]}, {d[1]}, {d[2]}}}" for d in r.dmg)
        items.append(f'{{map="{cells}", w={r.room.width}, rows={r.room.rows}, x={r.x}, y={r.y}, vy={r.vy}, flags={r.flags}, prev={r.prev}, state={r.state}, ok={r.ok}, '
                     f't={r.charge}, xmax={r.xmax}, xleft={r.xleft}, pads="{pads}", reqs="{reqs}", n={len(r.pads)}, dmg={{{dmg}}}}}')
    return f"HAS_HOVER = {'true' if has_hover else 'false'}\nRUNS = {{\n" + ",\n".join(items) + "\n}\n" + LUA
def play(built, runs, has_hover=True, timeout_s=250):
    result = run_rom(built.rom, built.symbols, lua_runs(runs, built.table, has_hover), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    for i, r in enumerate(runs):
        r.steps = parse(result.info[f"run{i}"])
        assert len(r.steps) == len(r.pads)
    return runs
SKY_Y = 60                                                      # high above the floor (row 12 is at y 192): no landing in 40 steps
FLOOR_Y = stand_y(12, HB)
def air(pads, **kw):
    return LRun(rows13(), x=kw.pop("x", 32), y=kw.pop("y", SKY_Y), pads=pads, **kw)
def ground(pads, **kw):
    return LRun(rows13(), x=32, y=FLOOR_Y, pads=pads, **{"state": G, "flags": STANDING, **kw})
def hovers(r):
    return [s.hover for s in r.steps]
def test_the_hero_hitbox_is_the_one_these_tests_assume():
    assert hero_hitbox() == HB
# ------------------------------------------------------------------------------------------------ R57.2, R57.3: start, drain, vy 0, gravity back at once
@emulator
def test_the_hover_drains_the_charge_and_the_player_falls_at_once_when_it_is_empty(lev_rom):
    """A new press in the air with the Ability, no extra jump and the button held: the press step is the first of FRAMES hover steps (vy 0, y unchanged), the charge drains 1 per
    frame to 0, and the step after the last one applies Gravity (vy = GRAVITY) though the button is still held and no new press comes (R57.3, R57.4)."""
    r, = play(lev_rom, [air([PAD_A] * (FRAMES + 6))])
    s = r.steps
    assert hovers(r) == [1] * FRAMES + [0] * 6
    assert all(x.vy == 0 and x.y == SKY_Y and x.hovering for x in s[:FRAMES]), s[:FRAMES]
    assert [x.charge for x in s[:FRAMES]] == list(range(FRAMES - 1, -1, -1))
    assert s[FRAMES].vy == GRAVITY and s[FRAMES].y == SKY_Y and not s[FRAMES].hovering and s[FRAMES].charge == 0
    assert s[FRAMES + 1].vy == 2 * GRAVITY                                       # no second hover: the charge is 0
@emulator
def test_a_new_press_with_an_empty_charge_does_not_hover(lev_rom):
    r, = play(lev_rom, [air([PAD_A, 0, PAD_A, 0, PAD_A], charge=0)])
    assert sum(hovers(r)) == 0 and r.steps[0].vy == GRAVITY and not any(x.hovering for x in r.steps)
@emulator
def test_the_hover_ends_when_the_button_is_released_and_keeps_the_charge(lev_rom):
    r, = play(lev_rom, [air([PAD_A] * 5 + [0] * 4)])
    s = r.steps
    assert hovers(r) == [1] * 5 + [0] * 4
    assert s[4].vy == 0 and s[4].charge == FRAMES - 5 and s[4].hovering
    assert s[5].charge == FRAMES - 5 and s[5].vy == GRAVITY and not s[5].hovering     # gravity resumes in the step of the release; no refill in the air
    assert all(x.charge == FRAMES - 5 for x in s[5:])
@emulator
def test_a_one_frame_press_hovers_for_one_step(lev_rom):
    r, = play(lev_rom, [air([PAD_A, 0, 0])])
    assert hovers(r) == [1, 0, 0] and r.steps[0].vy == 0 and r.steps[1].vy == GRAVITY and r.steps[2].charge == FRAMES - 1
@emulator
def test_horizontal_control_is_normal_in_the_hover(lev_rom):
    """Right held for 10 hover steps moves the Player and left held moves it back; vy stays 0 and y does not change (R57.3)."""
    right, left = play(lev_rom, [air([PAD_A | PAD_RIGHT] * 10), air([PAD_A | PAD_LEFT] * 10, x=100)])
    assert hovers(right) == [1] * 10 and hovers(left) == [1] * 10
    assert right.steps[-1].x > 32 + 10 and left.steps[-1].x < 100 - 10
    assert all(s.vy == 0 and s.y == SKY_Y for s in right.steps + left.steps)
    assert all(b.x >= a.x for a, b in zip(right.steps, right.steps[1:])) and all(b.x <= a.x for a, b in zip(left.steps, left.steps[1:]))
# ------------------------------------------------------------------------------------------------ R57.4: resume, the air does not refill, landing, hit, Room_Transition
@emulator
def test_the_hover_resumes_after_a_release_with_the_charge_left(lev_rom):
    """Jump from the floor, release, press (hover 6 steps), release, press again (hover 4 steps) in the same airtime: 10 hover steps, the charge is FRAMES - 10 after them and the air
    does not refill it."""
    pads = [PAD_A] * 3 + [0] * 2 + [PAD_A] * 6 + [0] * 2 + [PAD_A] * 4 + [0] * 6
    r, = play(lev_rom, [ground(pads)])
    s = r.steps
    assert hovers(r)[5:11] == [1] * 6 and hovers(r)[13:17] == [1] * 4 and sum(hovers(r)) == 10, hovers(r)
    assert not any(x.standing for x in s[3:]), "the airtime must last through the second hover"
    assert s[16].charge == FRAMES - 10 and all(x.charge == FRAMES - 10 for x in s[16:])
@emulator
def test_a_landing_ends_the_hover_and_the_ground_then_refills(lev_rom):
    """Hover 6 steps, release, fall to the floor: the charge stays FRAMES - 6 until the step after the landing, then rises by 1 per step."""
    r, = play(lev_rom, [air([PAD_A] * 6 + [0] * 80)])
    s = r.steps
    land = next(i for i, x in enumerate(s) if x.standing)
    assert s[land].y == FLOOR_Y and s[land].charge == FRAMES - 6 and not s[land].hovering
    assert [x.charge for x in s[land:land + 4]] == [FRAMES - 6, FRAMES - 5, FRAMES - 4, FRAMES - 3]
@emulator
def test_the_ground_refills_one_per_step_and_a_full_charge_takes_exactly_frames_steps(lev_rom):
    r, = play(lev_rom, [ground([0] * (FRAMES + 6), charge=0)])
    assert [x.charge for x in r.steps] == list(range(1, FRAMES + 1)) + [FRAMES] * 6
@emulator
def test_a_partial_refill_gives_a_shorter_hover(lev_rom):
    """8 steps on the ground (8 refilled), then a jump and a press: the hover lasts the charge of that moment (8 or 9 steps with the jump step), then the Player falls at once."""
    pads = [0] * 8 + [PAD_A] * 3 + [0] * 2 + [PAD_A] * 40
    r, = play(lev_rom, [ground(pads, charge=0)])
    s = r.steps
    before = s[12]
    assert 8 <= before.charge < FRAMES and not before.standing
    last = max(i for i, x in enumerate(s) if x.hover)
    assert sum(hovers(r)) == before.charge and s[last].charge == 0, (before.charge, hovers(r))
    assert not s[last + 1].hovering and s[last + 1].vy == GRAVITY and s[last + 1].charge == 0       # the Player falls at once
@emulator
def test_no_refill_on_a_ladder_or_while_hovering(lev_rom):
    """A ladder Room, the Player on the ladder (state CLIMBING 3) with the charge at 5: no refill. A hover step drains, never refills."""
    ladder = LRun(Room(6, 13, [COL_EMPTY] * 78), x=32, y=SKY_Y, pads=[0] * 6, state=3, charge=5)
    hover, = play(lev_rom, [air([PAD_A] * 6, charge=5)])
    assert [x.charge for x in hover.steps] == [4, 3, 2, 1, 0, 0]
    assert all(x.charge <= 5 for x in play(lev_rom, [ladder])[0].steps)
@emulator
def test_a_hit_ends_the_hover_and_keeps_the_charge(lev_rom):
    """Damage in step 4 of a hover: the Player is knocked back (state 5), the hover steps stop, the charge is what was left (FRAMES - 4 or - 5), and the button held does not restart it."""
    dmg = [None] * 4 + [(5, 0, 0)] + [None] * 5
    r, = play(lev_rom, [air([PAD_A] * 10, dmg=dmg)])
    s = r.steps
    assert hovers(r)[:4] == [1] * 4 and sum(hovers(r)) <= 5, hovers(r)
    assert s[-1].state == K and not s[-1].hovering and s[-1].health < 100
    assert s[-1].charge == FRAMES - sum(hovers(r)) and s[-1].charge >= FRAMES - 5
    assert sum(hovers(r)[5:]) == 0
@emulator
def test_a_room_transition_ends_the_hover_and_keeps_the_charge(lev_rom):
    """request_state(IN_TRANSITION) in step 3 of a hover: that step and the following are held, the hover flag is clear, the charge is FRAMES - 3 and no hover step runs."""
    reqs = [None] * 3 + [T] + [None] * 6
    r, = play(lev_rom, [air([PAD_A] * 10, reqs=reqs)])
    s = r.steps
    assert s[3].state == T and all(not x.hovering for x in s[3:]) and all(x.charge == FRAMES - 3 for x in s[3:]), [x.charge for x in s]
    assert sum(hovers(r)[3:]) == 0 and sum(hovers(r)) == 3
# ------------------------------------------------------------------------------------------------ the gates: after the extra jumps, never from the ground, a fresh press
@emulator
def test_the_hover_comes_after_the_extra_jumps_of_a_player_that_holds_both(lev_rom):
    """With 2 extra jumps: the first two presses in the air are extra jumps (EV_XJUMP, no hover); the third press hovers for one step (released in the next), and the fourth, held for
    three steps, hovers again (the charge allows it). With none left each press hovers."""
    pads = [PAD_A, 0] * 3 + [PAD_A] * 3 + [0]
    both, none = play(lev_rom, [air(pads, y=120, xmax=2, xleft=2, vy=0), air(pads, y=120)])
    s = both.steps
    assert hovers(both) == [0, 0, 0, 0, 1, 0, 1, 1, 1, 0], hovers(both)
    assert s[0].ev & EV_XJUMP and s[2].ev & EV_XJUMP and not s[4].ev & EV_XJUMP and s[0].xleft == 1 and s[2].xleft == 0
    assert hovers(none) == [1, 0, 1, 0, 1, 0, 1, 1, 1, 0], hovers(none)
@emulator
def test_no_hover_from_the_ground_and_none_from_a_press_held_since_the_jump(lev_rom):
    """A press on the ground is the jump. A button held from the jump to the apex and down never hovers: no fresh press. The state GROUNDED without ground support never hovers."""
    grounded_press, held_jump, state_g_in_air = play(lev_rom, [ground([PAD_A] * 3), ground([PAD_A] * 60), air([PAD_A] * 3, state=G)])
    assert sum(hovers(grounded_press)) == 0 and grounded_press.steps[0].vy < 0
    assert sum(hovers(held_jump)) == 0 and not any(x.hovering for x in held_jump.steps)
    assert sum(hovers(state_g_in_air)) == 0
@emulator
def test_no_ability_means_no_hover_and_a_held_button_is_not_a_press(lev_rom):
    no_ability, = play(lev_rom, [air([PAD_A] * 6, ok=0)])
    assert sum(hovers(no_ability)) == 0 and no_ability.steps[0].vy == GRAVITY
    held_from_before, = play(lev_rom, [air([PAD_A] * 6, prev=PAD_A)])                    # held from the step before: not a new press
    assert sum(hovers(held_from_before)) == 0
@emulator
def test_the_hover_spends_no_mana_and_no_extra_jump(lev_rom):
    r, = play(lev_rom, [air([PAD_A] * 4, xmax=1, xleft=0)])
    assert all(s.xleft == 0 for s in r.steps) and sum(hovers(r)) == 4
# ------------------------------------------------------------------------------------------------ the cost (R6.1, design 3.4)
@emulator
def test_the_cost_of_the_step_with_and_without_the_hover(lev_rom, plain_rom):
    """The Physics_Step in a hover step, in an airborne step of the ROM that has the hover code but no hover, and in the same airborne step of a ROM without the Ability."""
    hover_run, = play(lev_rom, [air([PAD_A] * 12)])
    air_with, = play(lev_rom, [air([0] * 12, ok=0)])
    air_plain, = play(plain_rom, [air([0] * 12)], has_hover=False)
    presses = [PAD_A, 0] * 6
    used_with, = play(lev_rom, [air(presses, charge=0)])
    used_plain, = play(plain_rom, [air(presses)], has_hover=False)
    ground_with, = play(lev_rom, [ground([0] * 12)])
    ground_plain, = play(plain_rom, [ground([0] * 12)], has_hover=False)
    h = max(s.cycles for s in hover_run.steps[:12])
    aw, ap = max(s.cycles for s in air_with.steps), max(s.cycles for s in air_plain.steps)
    gw, gp = max(s.cycles for s in ground_with.steps), max(s.cycles for s in ground_plain.steps)
    uw, up = max(s.cycles for s in used_with.steps), max(s.cycles for s in used_plain.steps)
    print(f"physics_step cycles: hover step {h}; airborne with the hover code {aw}, without {ap}; airborne with presses, hover used {uw}, without {up}; standing with {gw}, without {gp}")
    assert 0 < h < BUDGET_STEP_CYCLES and aw - ap <= 40 and uw - up <= 50 and gw - gp <= 30      # task 31.3: the refill and the flag clear add 26 cycles to a standing step
@emulator
def test_a_rom_without_the_ability_has_no_hover_symbols(plain_rom, lev_rom):
    assert not any("lev_" in k for k in plain_rom.symbols), [k for k in plain_rom.symbols if "lev_" in k]
    assert all(k in lev_rom.symbols for k in ("ph_lev_ok", "ph_lev_charge", "ph_lev_hover"))
# ------------------------------------------------------------------------------------------------ R57.7
LONG_SEQUENCES, LONG_STEPS, SEED = 40, 400, 5728
def random_pads(rng, n):
    """Button runs: A held for 1 to 40 steps or released for 1 to 30, with left or right now and then, so presses, holds and releases of every length occur."""
    pads = []
    while len(pads) < n:
        a = rng.random() < 0.55
        side = rng.choice([0, 0, PAD_LEFT, PAD_RIGHT])
        pads += [(PAD_A if a else 0) | side] * rng.randint(1, 40 if a else 30)
    return pads[:n]
@emulator
def test_property_the_hover_never_exceeds_the_charge_since_the_last_ground_frame(lev_rom):
    """R57.7: for random input sequences, a random start charge (0 to FRAMES), random extra jumps (0 to 2), a Player on the floor or in the air, and random hit and Room_Transition
    requests, the hover steps since the last standing step are at most FRAMES, and the charge stays 0 to FRAMES. Between two steps in the air the charge falls by exactly the hover
    steps (no refill in the air) and it rises only by 1 after a standing step."""
    rng = random.Random(SEED)
    runs = []
    for _ in range(LONG_SEQUENCES):
        pads = random_pads(rng, LONG_STEPS)
        reqs = [None] * LONG_STEPS
        dmg = [None] * LONG_STEPS
        for _k in range(rng.randint(0, 2)):
            dmg[rng.randrange(LONG_STEPS)] = (3, 0, rng.randrange(0, 200))
        if rng.random() < 0.3:
            i = rng.randrange(LONG_STEPS - 2)
            reqs[i], reqs[i + 1] = T, A                         # a transition and the return to play
        n = rng.randint(0, 2)
        charge = rng.randint(0, FRAMES)
        if rng.random() < 0.5:
            runs.append(LRun(rows13(), x=rng.randint(20, 200), y=FLOOR_Y, state=G, flags=STANDING, pads=pads, xmax=n, xleft=n, reqs=reqs, dmg=dmg, charge=charge))
        else:
            runs.append(LRun(rows13(), x=rng.randint(20, 200), y=rng.randint(20, 150), pads=pads, xmax=n, xleft=rng.randint(0, n), reqs=reqs, dmg=dmg, charge=charge))
    play(lev_rom, runs, timeout_s=280)
    total = 0
    for r in runs:
        count, prev = 0, None
        for s in r.steps:
            if s.standing:
                count = 0
            count += s.hover
            total += s.hover
            assert s.hover <= 1 and 0 <= s.charge <= FRAMES
            assert count <= FRAMES, (count, r.pads[:len(r.steps)])
            if prev is not None:
                if s.charge > prev.charge:
                    assert prev.standing and s.charge == prev.charge + 1, (prev.charge, s.charge)
                elif not prev.standing and not s.standing:
                    assert s.charge == prev.charge - s.hover, (prev.charge, s.charge, s.hover)
            prev = s
    assert total > 100, total                                   # the sequences hover often enough to mean something

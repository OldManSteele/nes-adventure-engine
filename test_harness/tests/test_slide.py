"""Task 13A.9: the slide Ability (engine/src/physics.s ST_SLIDING; docs/spec-proposals/catalog-13b.md "Slide: details", decisions in docs/spec-proposals/slide-13a9.md).
The ROM is the view-only ROM of a copy of games/template with an Ability whose effect is `slide` (16 frames, 2.5 pixels a frame, a hitbox 12 pixels tall), so it builds
with -D SLIDE. The probe (engine/src/physics_probe.s) runs `physics_step` in a loop; the Lua script below plays *runs* as test_player_damage.py does: for each run it
writes a Room and the Player, feeds one controller byte per step, makes the state request and the damage call of the step before it, and records the Player after
every step (position, velocity, flags, state, the four hitbox bytes, the standing copy, the slide timer, Health, invincibility and the cycles of the step).
The template hero's standing hitbox is 10 x 22 at offset (3, 2); the low one is 10 x 12 at offset (3, 12) (the bottom edge stays at row 23 of the sprite)."""
import random
import shutil
from dataclasses import dataclass, field
import pytest
from harness import run_rom
from test_physics_step import (BUDGET_STEP_CYCLES, COL_EMPTY, COL_LADDER, COL_PLATFORM, COL_SOLID, PAD_A, PAD_B, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP, PP_MAP_BYTES,
                               REPO, STANDING, FACING_LEFT, Room, build, hero_hitbox, index_of, put, rows13, stand_y)
emulator = pytest.mark.emulator
G, A, CL, K, D, F, T, GR, SL = 0, 1, 3, 5, 6, 7, 8, 9, 10        # Player_States (physics.h; SLIDING is 10 under -D SLIDE)
ATTACKING = 0x04
DMG_HIT, DMG_HAZARD = 0, 1
FRAMES, SPEED, LOW = 16, 640, 12                                 # the slide Ability of the ROM: frames, Fixed_Point_8_8 speed, low hitbox height
DISTANCE = FRAMES * SPEED // 256                                 # 40 pixels
HB = (3, 2, 10, 22)                                              # (offset x, offset y, width, height) of the template hero (asserted below)
LOW_HB = (3, 2 + 22 - LOW, 10, LOW)
SLIDE_ABILITY = "  - {name: Slide, id: 1, effect: slide, params: {duration: 16, speed: 2.5}, message: msg.slide}\n"
@pytest.fixture(scope="module")
def slide_rom(tmp_path_factory):
    root = tmp_path_factory.mktemp("slide")
    project = root / "template"
    shutil.copytree(REPO / "games" / "template", project)
    with (project / "config" / "abilities.yaml").open("a") as f:         # task 14.1: the template has its own Ability (Canteen) and `strings:`; the Slide is added to them
        f.write(SLIDE_ABILITY)
    with (project / "config" / "text.yaml").open("a") as f:
        f.write("  msg.slide: SLIDE\n")
    return build(root, project)
@dataclass
class Rec:
    x: int
    xf: int
    y: int
    vx: int
    vy: int
    flags: int
    state: int
    hbx: int
    hby: int
    hbw: int
    hbh: int
    sby: int
    sbh: int
    slide_t: int
    health: int
    inv: int
    kb: int
    resume: int
    cycles: int
    @property
    def hitbox(self):
        return (self.hbx, self.hby, self.hbw, self.hbh)
    @property
    def standing(self):
        return bool(self.flags & STANDING)
@dataclass
class SRun:
    room: Room
    x: int
    y: int
    pads: list
    state: int = G
    flags: int = STANDING
    prev: int = 0
    vx: int = 0
    vy: int = 0
    slide_ok: int = 1
    hb: tuple = HB
    sby: int = 0
    sbh: int = 0
    slide_t: int = 0
    reqs: list = None                # None or a state for each step: request_state before the step
    dmg: list = None                 # None or (amount, kind, source x) for each step: damage_player before the step
    steps: list = field(default_factory=list)
    def __post_init__(self):
        self.reqs = self.reqs or [None] * len(self.pads)
        self.dmg = self.dmg or [None] * len(self.pads)
        assert len(self.reqs) == len(self.pads) == len(self.dmg)
LUA = r"""
local S = {}
for _, n in ipairs({"ph_x", "ph_y", "ph_vx", "ph_vy", "ph_flags", "ph_drop", "ph_prev", "ph_hbx", "ph_hby", "ph_hbw", "ph_hbh", "ph_coyote", "ph_buffer", "ph_land",
                    "ph_state", "ph_resume", "ph_paused", "ph_xmax", "ph_xleft", "ph_inv", "ph_kb", "ph_health", "ph_slide_ok", "ph_slide_t", "ph_sby", "ph_sbh",
                    "pp_pad", "pp_req", "pp_setup", "pp_width", "pp_rows", "pp_map", "pp_dreq", "pp_dmg", "pp_dkind", "pp_dsrc"}) do S[n] = sym(n) end
local function b(a) return emu.read(a, CPU) end
local function w(a, v) emu.write(a, v % 256, CPU) end
local function w16(a, v) v = v % 65536; w(a, v % 256); w(a + 1, math.floor(v / 256)) end
local run, step, phase = 1, 0, 0
local intr, t0, cyc = false, 0, 0
local rec = {}
on_exec("nmi", function() intr = true end)
on_exec("irq", function() intr = true end)
on_exec("_physics_step", function() intr = false; t0 = cycles() end)
on_exec("ph_step_rts", function() cyc = intr and 0 or (cycles() - t0 + 6) end)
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
    w16(S.ph_vx, r.vx); w16(S.ph_vy, r.vy); w(S.ph_flags, r.flags); w(S.ph_drop, 0); w(S.ph_prev, r.prev); w(S.ph_coyote, 0)
    w(S.ph_buffer, 0); w(S.ph_land, 0); w(S.ph_state, r.state); w(S.ph_resume, 0); w(S.ph_paused, 0)
    w(S.ph_hbx, r.hb[1]); w(S.ph_hby, r.hb[2]); w(S.ph_hbw, r.hb[3]); w(S.ph_hbh, r.hb[4])
    w(S.ph_xmax, 0); w(S.ph_xleft, 0); w(S.ph_inv, 0); w(S.ph_kb, 0); w(S.ph_health, 100)
    w(S.ph_slide_ok, r.ok); w(S.ph_slide_t, r.st); w(S.ph_sby, r.sby); w(S.ph_sbh, r.sbh)
    phase = 2; step = 0; rec = {}
  end
  w(S.pp_pad, tonumber(r.pads:sub(2 * step + 1, 2 * step + 2), 16))
  w(S.pp_req, tonumber(r.reqs:sub(2 * step + 1, 2 * step + 2), 16))
  local d = r.dmg[step + 1]
  if d then w(S.pp_dmg, d[1]); w(S.pp_dkind, d[2]); w16(S.pp_dsrc, d[3]); w(S.pp_dreq, 1) end
end)
on_exec("_pp_after", function()
  if run > #RUNS or phase ~= 2 then return end
  rec[#rec + 1] = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%04x",
    b(S.ph_x), b(S.ph_x + 1), b(S.ph_x + 2), b(S.ph_y + 1), b(S.ph_y + 2), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1),
    b(S.ph_flags), b(S.ph_state), b(S.ph_hbx), b(S.ph_hby), b(S.ph_hbw), b(S.ph_hbh), b(S.ph_sby), b(S.ph_sbh), b(S.ph_slide_t),
    b(S.ph_health), b(S.ph_inv), b(S.ph_kb), b(S.ph_resume), cyc)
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
def parse(text):
    data = bytes.fromhex(text)
    size = 24
    out = []
    for i in range(0, len(data), size):
        r = data[i:i + size]
        out.append(Rec(x=s16(r[1], r[2]), xf=r[0], y=s16(r[3], r[4]), vx=s16(r[5], r[6]), vy=s16(r[7], r[8]), flags=r[9], state=r[10], hbx=r[11], hby=r[12], hbw=r[13],
                       hbh=r[14], sby=r[15], sbh=r[16], slide_t=r[17], health=r[18], inv=r[19], kb=r[20], resume=r[21], cycles=r[22] << 8 | r[23]))
    return out
def lua_runs(runs, table):
    idx = {t: index_of(table, t) for t in (COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER)}
    items = []
    for r in runs:
        assert len(r.room.types) <= PP_MAP_BYTES
        cells = "".join(f"{idx[t]:02x}" for t in r.room.types)
        pads = "".join(f"{p:02x}" for p in r.pads)
        reqs = "".join("00" if q is None else f"{q + 1:02x}" for q in r.reqs)
        dmg = ", ".join("false" if d is None else f"{{{d[0]}, {d[1]}, {d[2]}}}" for d in r.dmg)
        ox, oy, hw, hh = r.hb
        items.append(f'{{map="{cells}", w={r.room.width}, rows={r.room.rows}, x={r.x}, y={r.y}, vx={r.vx}, vy={r.vy}, flags={r.flags}, prev={r.prev}, state={r.state}, '
                     f'ok={r.slide_ok}, st={r.slide_t}, sby={r.sby}, sbh={r.sbh}, hb={{{ox},{oy},{hw},{hh}}}, pads="{pads}", reqs="{reqs}", n={len(r.pads)}, dmg={{{dmg}}}}}')
    return "RUNS = {\n" + ",\n".join(items) + "\n}\n" + LUA
def play(built, runs, timeout_s=250):
    result = run_rom(built.rom, built.symbols, lua_runs(runs, built.table), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    for i, r in enumerate(runs):
        r.steps = parse(result.info[f"run{i}"])
        assert len(r.steps) == len(r.pads)
    return runs
SLIDE_R = PAD_DOWN | PAD_RIGHT | PAD_B
SLIDE_L = PAD_DOWN | PAD_LEFT | PAD_B
FLOOR_Y = stand_y(12, HB)                                        # 168: the hitbox bottom on the top of row 12
def ground(**kw):
    kw.setdefault("x", 32)
    return SRun(kw.pop("room", rows13()), y=kw.pop("y", FLOOR_Y), **kw)
def overlaps_solid(room, x, y, hb):
    return room.overlaps_solid(x, y, hb)
def test_the_hero_hitbox_is_the_one_these_tests_assume():
    assert hero_hitbox() == HB
# ------------------------------------------------------------------------------------------------ the start conditions and the blocked cases
@emulator
def test_down_a_direction_and_a_new_b_press_start_a_slide_and_every_other_case_does_not(slide_rom):
    """A slide starts only when the Player is GROUNDED and standing, holds the Ability, is not attacking, holds Down and exactly one of Left and Right, and B is a
    new press. The start step is already a slide step: the state is SLIDING, the hitbox is the low one (bottom edge kept), the standing one is kept, the timer
    holds FRAMES - 1 and the Player moved by the slide speed in the direction held (and faces it)."""
    starts = [ground(pads=[SLIDE_R, 0]), ground(x=96, pads=[SLIDE_L, 0])]
    blocked = {
        "no Ability": ground(slide_ok=0, pads=[SLIDE_R, 0]),
        "Down and B, no direction (the normal attack)": ground(pads=[PAD_DOWN | PAD_B, 0]),
        "Down, both directions and B": ground(pads=[PAD_DOWN | PAD_LEFT | PAD_RIGHT | PAD_B, 0]),
        "no Down": ground(pads=[PAD_RIGHT | PAD_B, 0]),
        "no B": ground(pads=[PAD_DOWN | PAD_RIGHT, 0]),
        "B held from the step before": ground(prev=PAD_B, pads=[SLIDE_R, 0]),
        "during an attack": ground(flags=STANDING | ATTACKING, pads=[SLIDE_R, 0]),
        "in the air": SRun(rows13(), x=32, y=100, state=A, flags=0, pads=[SLIDE_R, 0]),
        "on a ladder (CLIMBING)": ground(state=CL, pads=[SLIDE_R, 0]),
        "knocked back": ground(state=K, pads=[SLIDE_R, 0]),
    }
    play(slide_rom, starts + list(blocked.values()))
    for r, sign in zip(starts, (1, -1)):
        s = r.steps[0]
        assert s.state == SL and s.hitbox == LOW_HB and (s.sby, s.sbh) == (HB[1], HB[3]) and s.slide_t == FRAMES - 1, s
        assert s.vx == sign * SPEED and s.x * 256 + s.xf == r.x * 256 + sign * SPEED and s.y == r.y, s
        assert bool(s.flags & FACING_LEFT) == (sign < 0)
        assert r.steps[1].state == SL                            # the slide goes on with no button held
    for why, r in blocked.items():
        assert all(s.state != SL and s.hitbox == HB and s.sbh == 0 for s in r.steps), why
# ------------------------------------------------------------------------------------------------ distance and duration
@emulator
def test_the_slide_lasts_16_steps_and_covers_40_pixels_then_the_player_stands(slide_rom):
    """FRAMES steps in SLIDING at SPEED (the buttons do not steer it), DISTANCE pixels; on the last of them the Player stands again with the standing hitbox."""
    held = ground(pads=[SLIDE_R] + [PAD_DOWN | PAD_RIGHT | PAD_B] * 30)
    let_go = ground(pads=[SLIDE_R] + [PAD_LEFT] * 3 + [0] * 27)          # Left after the start changes nothing during the slide
    play(slide_rom, [held, let_go])
    for r in (held, let_go):
        sliding = [i for i, s in enumerate(r.steps) if s.state == SL]
        assert sliding == list(range(FRAMES - 1)), sliding          # steps 0 to 14 end in SLIDING; step 15 (the 16th) ends GROUNDED
        end = r.steps[FRAMES - 1]
        assert end.state == G and end.hitbox == HB and end.sbh == 0
        assert end.x == r.x + DISTANCE and end.xf == 0, end
        assert all(r.steps[i].x * 256 + r.steps[i].xf == r.x * 256 + (i + 1) * SPEED for i in range(FRAMES))
# ------------------------------------------------------------------------------------------------ the low hitbox passes a one-Metatile gap
def gap_room(cols, ceiling_rows=range(0, 11)):
    """A 16 x 13 Room with a floor at row 12 and solid columns `cols` from the top down to row 10: a gap of one Metatile (row 11) under them."""
    room = rows13()
    for c in cols:
        for row in ceiling_rows:
            put(room, c, row, "#")
    return room
@emulator
def test_the_low_hitbox_passes_a_one_metatile_gap_that_the_standing_hitbox_does_not(slide_rom):
    room = gap_room([6])                                           # x 96 to 111
    walk = ground(room=room, x=60, pads=[PAD_RIGHT] * 40)
    slide = ground(room=room, x=60, pads=[SLIDE_R] + [0] * 40)
    play(slide_rom, [walk, slide])
    assert max(s.x for s in walk.steps) + HB[0] + HB[2] == 96, "the standing hitbox stops flush at the column"
    last = slide.steps[-1]
    assert last.state == G and last.x + HB[0] >= 112, last          # through the gap and standing on the far side
    for s in slide.steps:
        assert not overlaps_solid(room, s.x, s.y, s.hitbox), s
# ------------------------------------------------------------------------------------------------ the slide goes on under a low ceiling
@emulator
def test_the_slide_goes_on_under_a_low_ceiling_until_the_player_can_stand(slide_rom):
    """A slide that starts so that its timed part ends under the ceiling (two columns, 32 pixels) goes on at the slide speed and stands on the first step on which
    the standing hitbox fits; it never overlaps a solid Metatile."""
    room = gap_room([6, 7])                                        # x 96 to 127
    r = ground(room=room, x=82, pads=[SLIDE_R] + [0] * 40)        # the hitbox starts at x 85; the timed part ends with it at x 125 (under the ceiling)
    play(slide_rom, [r])
    states = [s.state for s in r.steps]
    stand = states.index(G)
    assert stand > FRAMES - 1, states                              # longer than the timed part
    for i in range(FRAMES - 1, stand):
        assert r.steps[i].slide_t == 0 and r.steps[i].vx == SPEED
    s = r.steps[stand]
    assert s.hitbox == HB and s.x + HB[0] >= 128 and r.steps[stand - 1].x + HB[0] < 128, s      # the first step clear of the ceiling
    for s in r.steps:
        assert not overlaps_solid(room, s.x, s.y, s.hitbox), s
# ------------------------------------------------------------------------------------------------ a wall while low: only a slide back
@emulator
def test_a_player_stopped_by_a_wall_while_low_stays_low_and_can_only_slide_back(slide_rom):
    """An alcove: a low ceiling over columns 6 and 7 and a wall at column 8 (down to the floor). The slide stops at the wall, the Player stays SLIDING with the
    low hitbox and does not move; Down + the same direction + B does nothing; a new Down + the other direction + B slides back out and the Player stands."""
    room = gap_room([6, 7])
    for row in range(0, 12):
        put(room, 8, row, "#")
    pads = [SLIDE_R] + [0] * 30 + [SLIDE_R, 0, 0, 0] + [PAD_RIGHT] * 4 + [SLIDE_L] + [0] * 30
    r = ground(room=room, x=82, pads=pads)
    play(slide_rom, [r])
    stuck = r.steps[30]
    assert stuck.state == SL and stuck.hitbox == LOW_HB and stuck.x + HB[0] + HB[2] == 128 and stuck.slide_t == 0, stuck
    for i in range(31, 39):                                         # the same direction again, then Right alone: nothing
        assert r.steps[i].state == SL and r.steps[i].x == stuck.x and r.steps[i].slide_t == 0, (i, r.steps[i])
    back = r.steps[39]
    assert back.state == SL and back.flags & FACING_LEFT and back.slide_t == FRAMES - 1 and back.x < stuck.x
    assert r.steps[-1].state == G and r.steps[-1].hitbox == HB and r.steps[-1].x + HB[0] + HB[2] <= 96
    for s in r.steps:
        assert not overlaps_solid(room, s.x, s.y, s.hitbox), s
# ------------------------------------------------------------------------------------------------ a slide off a ledge, no jump, no Knockback
@emulator
def test_a_slide_off_a_ledge_turns_into_a_fall(slide_rom):
    """A ledge (row 9, columns 0 to 3) above the floor: the slide leaves it during its timed part and the state becomes AIRBORNE with the standing hitbox (it fits
    in the open air); the Player then falls and lands."""
    room = rows13()
    for c in range(0, 4):
        put(room, c, 9, "#")
    r = SRun(room, x=30, y=stand_y(9, HB), pads=[SLIDE_R] + [0] * 40)
    play(slide_rom, [r])
    fall = next(i for i, s in enumerate(r.steps) if s.state != SL)
    assert fall < FRAMES - 1 and r.steps[fall].state == A and r.steps[fall].hitbox == HB and r.steps[fall].sbh == 0, r.steps[fall]
    assert r.steps[-1].state == G and r.steps[-1].y == FLOOR_Y
@emulator
def test_a_and_up_are_ignored_during_a_slide(slide_rom):
    """No jump during a slide (A does not pass in SLIDING) and no Drop_Through; the Player stays on the floor."""
    r = ground(pads=[SLIDE_R, PAD_A, 0, PAD_A | PAD_UP, PAD_A, 0, PAD_A] + [0] * 10)
    play(slide_rom, [r])
    assert all(s.vy == 0 and s.y == FLOOR_Y for s in r.steps)
    assert [s.state for s in r.steps[:FRAMES - 1]] == [SL] * (FRAMES - 1)
# ------------------------------------------------------------------------------------------------ damage, hazards and Knockback apply as normal
@emulator
def test_contact_and_hazard_damage_and_knockback_apply_during_a_slide(slide_rom):
    """R18.12: no invincibility from the slide; contact damage, hazards and Knockback as normal. On open floor a hit lowers Health, starts the invincibility frames and
    the Knockback (KNOCKED_BACK, away from the source, with the standing hitbox given back). Under a low ceiling, where the standing hitbox cannot fit, the hit lowers
    Health and starts the invincibility, and the slide goes on with the low hitbox (no Knockback: it would put the standing hitbox into the ceiling). A fatal hit
    makes the Player DEAD with the standing hitbox."""
    hit = ground(pads=[SLIDE_R] + [0] * 20, dmg=[None, None, (10, DMG_HIT, 200)] + [None] * 18)
    hazard = ground(pads=[SLIDE_R] + [0] * 20, dmg=[None, (5, DMG_HAZARD, 0)] + [None] * 19)
    low = ground(room=gap_room([6, 7]), x=82, pads=[SLIDE_R] + [0] * 30, dmg=[None] * 12 + [(10, DMG_HIT, 200)] + [None] * 18)
    death = ground(pads=[SLIDE_R] + [0] * 5, dmg=[None, None, (200, DMG_HIT, 200)] + [None] * 3)
    play(slide_rom, [hit, hazard, low, death])
    for r, at, amount, sign in ((hit, 2, 10, -1), (hazard, 1, 5, 1)):
        s = r.steps[at]
        assert s.health == 100 - amount and s.inv > 0 and s.state == K and s.hitbox == HB and s.sbh == 0 and s.kb > 0, s
        assert (s.vx > 0) == (sign > 0) and s.vx != 0, s                # away from the source (x 200 is right of the Player; the hazard source x 0 is left of it)
    s = low.steps[12]
    assert s.health == 90 and s.inv > 0 and s.state == SL and s.hitbox == LOW_HB and s.vx == SPEED and s.kb == 0, s
    assert not any(overlaps_solid(low.room, t.x, t.y, t.hitbox) for t in low.steps)
    s = death.steps[2]
    assert s.state == D and s.health == 0 and s.hitbox == HB and s.sbh == 0
# ------------------------------------------------------------------------------------------------ freeze, Room_Transition
@emulator
def test_a_freeze_keeps_the_slide_and_a_room_transition_gives_back_the_standing_hitbox(slide_rom):
    """FROZEN (a Message_Screen) from SLIDING keeps the low hitbox and the timer, and the request back to SLIDING resumes the slide; IN_TRANSITION (a Doorway)
    gives back the standing hitbox (the arrival stands the Player, rules.c). SLIDING cannot go to CLIMBING or GRAPPLING (R18.15)."""
    n = 12
    freeze = ground(pads=[SLIDE_R] + [0] * (n - 1), reqs=[None, None, F, None, None, SL] + [None] * (n - 6))
    trans = ground(pads=[SLIDE_R] + [0] * 3, reqs=[None, None, T, None])
    refused = [ground(pads=[SLIDE_R, 0, 0], reqs=[None, None, q]) for q in (CL, GR)]
    play(slide_rom, [freeze, trans, *refused])
    f = freeze.steps
    assert f[2].state == F and f[2].hitbox == LOW_HB and f[2].resume == SL and f[4].slide_t == f[1].slide_t and f[4].x == f[1].x
    assert f[5].state == SL and f[5].hitbox == LOW_HB and f[5].slide_t == f[1].slide_t - 1
    assert trans.steps[2].state == T and trans.steps[2].hitbox == HB and trans.steps[2].sbh == 0
    for r in refused:
        assert r.steps[2].state == SL and r.steps[2].hitbox == LOW_HB
# ------------------------------------------------------------------------------------------------ cycles
@emulator
def test_a_slide_step_stays_inside_the_physics_row_of_the_frame_budget(slide_rom):
    """No lag frame: the slowest step of a slide (the start, the stand-up test under a ceiling of two Metatile rows, the slide back) is inside the
    Player physics row of design 3.4 (the same limit as test_physics_step.py)."""
    room = gap_room([6, 7])
    for row in range(0, 12):
        put(room, 8, row, "#")
    r = ground(room=room, x=82, pads=[SLIDE_R] + [0] * 30 + [SLIDE_L] + [0] * 30)
    play(slide_rom, [r])
    worst = max(s.cycles for s in r.steps)
    assert 0 < worst <= BUDGET_STEP_CYCLES, worst
# ------------------------------------------------------------------------------------------------ property: the hitbox never overlaps a solid Metatile (200 examples)
PROPERTY_EXAMPLES = 200
PROPERTY_STEPS = 300
def random_slide_room(rng):
    """A 16 x 13 Room: a floor at row 12, a few low ceilings (one Metatile gaps, 1 to 2 columns), walls, ledges and platforms. Returns the Room and, when it has a
    ledge under a low ceiling, a start on that ledge (x, y), else None."""
    room = rows13()
    start = None
    for _ in range(rng.randrange(1, 4)):
        c = rng.randrange(1, 14)
        for cc in range(c, min(c + rng.randrange(1, 3), 15)):
            for row in range(rng.randrange(6, 10), 11):
                put(room, cc, row, "#")
    if rng.random() < 0.5:
        c = rng.randrange(1, 15)
        for row in range(rng.randrange(4, 11), 12):
            put(room, c, row, "#")
    if rng.random() < 0.5:
        c = rng.randrange(0, 12)
        for cc in range(c, c + rng.randrange(2, 5)):
            put(room, cc, 9, rng.choice("#="))
    if rng.random() < 0.5:                                         # a ledge whose end is under a low ceiling that reaches past it: the slide leaves it low and falls
        c = rng.randrange(0, 10)
        n = rng.randrange(2, 5)
        for cc in range(c, c + n):
            put(room, cc, 9, "#")
        for cc in range(c + n - 1, min(c + n + 1, 16)):
            put(room, cc, 7, "#")
        start = (c * 16, stand_y(9, HB))
    return room, start
def random_slide_pads(rng, n):
    choices = [SLIDE_R, SLIDE_L, PAD_RIGHT, PAD_LEFT, 0, PAD_A, PAD_A | PAD_RIGHT, PAD_DOWN | PAD_B, PAD_B, PAD_DOWN | PAD_RIGHT]
    out = []
    while len(out) < n:
        p = rng.choice(choices)
        out += [p] * rng.randrange(1, 12)
    return out[:n]
@emulator
def test_property_the_player_hitbox_never_overlaps_a_solid_metatile_after_a_physics_step(slide_rom):
    """200 random Rooms with low ceilings, walls and ledges, and random play heavy with slides (Down + a direction + B), jumps and walking: after every Physics_Step
    the current Player_Hitbox overlaps no solid Metatile (R17.16 with the low hitbox), the hitbox is either the standing one or the low one with the bottom edge of
    the standing one, it is low exactly while the state is SLIDING (FROZEN aside, which no run requests), and every step stays inside the physics row of the frame
    budget (design 3.4, as test_physics_step.py)."""
    rng = random.Random(139)
    runs = []
    for _ in range(PROPERTY_EXAMPLES):
        room, start = random_slide_room(rng)
        pads = random_slide_pads(rng, PROPERTY_STEPS)
        if start and not room.overlaps_solid(*start, HB) and rng.random() < 0.5:
            runs.append(SRun(room, *start, pads=[SLIDE_R] + pads[1:]))
            continue
        x = rng.randrange(0, 200)
        while room.overlaps_solid(x, FLOOR_Y, HB):
            x = rng.randrange(0, 200)
        runs.append(ground(room=room, x=x, pads=pads))
    play(slide_rom, runs, timeout_s=280)
    for k, r in enumerate(runs):
        for i, s in enumerate(r.steps):
            assert not r.room.overlaps_solid(s.x, s.y, s.hitbox), (k, i, s)
            assert (s.state == SL) == (s.hitbox == LOW_HB) and (s.state == SL) == (s.sbh == HB[3]), (k, i, s)
            assert s.hitbox in (HB, LOW_HB), (k, i, s)
            assert s.cycles <= BUDGET_STEP_CYCLES, (k, i, s)       # no lag frame: every step inside the physics row (the worst seen is the step a low slide falls off a ledge)
    slid = sum(any(s.state == SL for s in r.steps) for r in runs)
    held_low = sum(any(s.state == SL and s.slide_t == 0 for s in r.steps) for r in runs)
    fell = sum(any(s.state == SL and not s.standing for s in r.steps) for r in runs)
    assert slid >= PROPERTY_EXAMPLES * 3 // 4 and held_low >= 20 and fell >= 5, (slid, held_low, fell)     # the examples do slide, stay low under ceilings and fall low
# ------------------------------------------------------------------------------------------------ the Camera follows the standing hitbox (R2.14, 13A.1)
@pytest.fixture(scope="module")
def slide_world(tmp_path_factory):
    """The task 9 world ROM (`--world-probe`) of the same template copy: camera_update under -D SLIDE."""
    import test_world
    root = tmp_path_factory.mktemp("slide_world")
    project = root / "src" / "template"
    shutil.copytree(REPO / "games" / "template", project)
    with (project / "config" / "abilities.yaml").open("a") as f:         # task 14.1: the template has its own Ability (Canteen) and `strings:`; the Slide is added to them
        f.write(SLIDE_ABILITY)
    with (project / "config" / "text.yaml").open("a") as f:
        f.write("  msg.slide: SLIDE\n")
    return test_world.Built(project, root)
@emulator
def test_the_vertical_camera_follows_the_standing_hitbox_while_the_player_slides(slide_world):
    """In a Vertical_Scrolling Room the Camera keeps the center of the standing Player_Hitbox on line 104 (R2.14): with the low hitbox and the standing one kept in
    ph_sby and ph_sbh, the same Player_Positions give the same Camera as with the standing hitbox, frame by frame (the screen does not jump when the hitbox shrinks).
    The control run, the low hitbox with no standing copy (ph_sbh 0), gives another Camera, so the test sees the difference."""
    import test_world as tw
    kind, cam_max = tw.VERTICAL, 27 * 16
    cam = (cam_max // 32) * 16
    ys = [cam + 104 - 13 + d for d in (0, 3, 9, 20, 40, 60, 61, 40, 10, -10, -30, -31, -10, 0)]          # Player_Position y values around the centre (13 = hby 2 + hbh 22 / 2)
    def run(hby, hbh, sby, sbh):
        steps = [tw.Step(0, tw.room_setup(kind, cam_max, cam) + [("ph_hby", 0, hby, 1), ("ph_hbh", 0, hbh, 1), ("ph_sby", 0, sby, 1), ("ph_sbh", 0, sbh, 1), ("ph_y", 1, ys[0], 2)])]
        steps += [tw.Step(1, [("ph_y", 1, y, 2)]) for y in ys]
        recs, _ = tw.play(slide_world, steps, tw.CAMERA_READS)
        return [r["rl_cam"] for r in recs[1:]]
    standing = run(HB[1], HB[3], 0, 0)
    sliding = run(LOW_HB[1], LOW_HB[3], HB[1], HB[3])
    control = run(LOW_HB[1], LOW_HB[3], 0, 0)
    assert sliding == standing, (standing, sliding)
    assert control != standing
    assert len(set(standing)) > 3                                  # the Camera moved
# ------------------------------------------------------------------------------------------------ no attack and no item during a slide
@pytest.fixture(scope="module")
def slide_combat(tmp_path_factory):
    """The combat probe ROM (`--combat-probe`) of a copy of games/combat_probe with the slide Ability added: wpn_try_fire under -D SLIDE."""
    import test_combat
    root = tmp_path_factory.mktemp("slide_combat")
    project = root / "src" / "combat_probe"
    shutil.copytree(test_combat.PROJECT, project)
    with (project / "config" / "abilities.yaml").open("a") as f:
        f.write("  - {name: Slide, id: 1, effect: slide, params: {duration: 16, speed: 2.5}, message: msg.slide}\n")
    with (project / "config" / "text.yaml").open("a") as f:
        f.write("  msg.slide: SLIDE\n")
    return test_combat.Built(root, project)
@emulator
def test_the_attack_press_and_a_special_item_do_nothing_during_a_slide(slide_combat):
    """No attack and no item during a slide: wpn_try_fire answers WF_NONE in SLIDING for the Main_Weapon and for a selected Special_Item, and fires again once the
    state is GROUNDED (as CLIMBING does, test_combat.py::test_climbing_ignores_the_attack_press)."""
    import test_combat as tc
    s = tc.Script(state=SL, grants=[tc.AB_DYNAMITE])
    main_slide = s.fire(tc.RIGHT)
    s.special(tc.DYNAMITE)
    s.select()
    special_slide = s.fire(tc.RIGHT)
    s.set_state(G)
    special_ground = s.fire(tc.RIGHT)
    recs = tc.play(slide_combat, s.steps)
    assert recs[main_slide]["cp_r"] == tc.NONE and recs[special_slide]["cp_r"] == tc.NONE
    assert recs[special_ground]["cp_r"] != tc.NONE

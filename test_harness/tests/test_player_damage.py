"""Task 8.5: extra airborne jumps, damage with Knockback and invincibility (engine/src/physics.s; R18.1, R18.2, R19.1 to R19.4; design 5.15).

The ROM is the view-only ROM of games/template (and copies of it with other physics files, built once for each file). The probe
(engine/src/physics_probe.s) runs `physics_step` in a loop; the Lua script below plays *runs* as test_player_state.py does: for each run it writes the Room, the
Player state and the extra RAM that 8.5 adds, feeds one controller byte per step, makes the requests of the step (a state request and a damage request with
a source position, an amount and a kind, as the Enemy code of task 10 will make them) before the step, and records the Player after every step."""
import shutil
from dataclasses import dataclass, field

import pytest
from harness import run_rom
from test_physics_step import (COL_EMPTY, COL_LADDER, COL_PLATFORM, COL_SOLID, EV_JUMP, EV_LANDED, EV_LOST, EV_PRESS, FACING_LEFT, PAD_A, PAD_DOWN,  # noqa: F401
                               PAD_LEFT, PAD_RIGHT, PP_MAP_BYTES, REPO, STANDING, build, constants, hero_hitbox, index_of, normal, rows13, stand_y)  # noqa: F401
from test_player_state import A, C, D, F, G, GR, K, L, NO_REQUEST, S, SRun, SStep, T  # noqa: F401

emulator = pytest.mark.emulator

EV_XJUMP, EV_KBEND = 0x10, 0x20
DMG_HIT, DMG_HAZARD = 0, 1
NONE, HIT, KILLED = 0, 1, 2                     # the results of damage_player
# the bytes that follow the 25 of an SStep in a record, in this order (RAM names of the Engine, ph_*), then the result of the damage call (255: none was made),
# then the Player as the step found it (after the requests and the damage call): state, vx, vy, flags, health, inv, kb, land
EXTRAS = ["ph_xleft", "ph_health", "ph_inv", "ph_kb"]
PRE = ["ph_state", "ph_vx", "ph_vy", "ph_flags", "ph_health", "ph_inv", "ph_kb", "ph_land"]
PRE_SIZES = [1, 2, 2, 1, 1, 1, 1, 1]
POKES = {"ph_xmax": 0, "ph_xleft": 0, "ph_inv": 0, "ph_kb": 0, "ph_health": 100}      # the one byte RAM that a run writes before its first step, and its default
POKES16 = {"ph_xvel": 0}                                                              # the 16 bit RAM
RECORD = 25 + len(EXTRAS) + 1 + sum(PRE_SIZES) + 2


@dataclass
class DStep(SStep):
    xleft: int = 0
    health: int = 0
    inv: int = 0
    kb: int = 0
    dres: int = 255                 # the result of the damage call made before the step, 255 when none was made
    pre_state: int = 0
    pre_vx: int = 0
    pre_vy: int = 0
    pre_flags: int = 0
    pre_health: int = 0
    pre_inv: int = 0
    pre_kb: int = 0
    pre_land: int = 0
    dcycles: int = 0                # the cycles of the damage call, `_damage_player` to its return (0: none, or an interrupt ran inside)


@dataclass
class DRun(SRun):
    poke: dict = field(default_factory=dict)       # one byte of Engine RAM to write before the first step: name -> value
    poke16: dict = field(default_factory=dict)     # the same for 16 bit values, low byte first
    dmg: list = None                               # one entry for each step: None, or (amount, kind, source x): a damage_player call before the step

    def __post_init__(self):
        super().__post_init__()
        # the RAM keeps its value from one run to the next, so a run writes every one of these (0 unless it says otherwise)
        self.poke = {**POKES, **self.poke}
        self.poke16 = {**POKES16, **self.poke16}
        if self.dmg is None:
            self.dmg = [None] * len(self.pads)
        assert len(self.dmg) == len(self.pads)


def parse_d_steps(text):
    data = bytes.fromhex(text)
    out = []
    for i in range(0, len(data), RECORD):
        r = data[i:i + RECORD]
        pre, at = {}, 25 + len(EXTRAS) + 1
        for name, size in zip(PRE, PRE_SIZES):
            pre["pre_" + name[3:]] = r[at] if size == 1 else s16(r[at], r[at + 1])
            at += size
        pre["dcycles"] = r[at] << 8 | r[at + 1]
        out.append(DStep(x=s16(r[1], r[2]), xf=r[0], y=s16(r[4], r[5]), yf=r[3], vx=s16(r[6], r[7]), vy=s16(r[8], r[9]), flags=r[10], drop=r[11],
                         cycles=r[12] << 8 | r[13], coyote=r[14], buffer=r[15], land=r[16], ev=r[17], state=r[18], resume=r[19], paused=r[20],
                         res=r[21], mid=r[22], applied=r[23], in_step=r[24], dres=r[25 + len(EXTRAS)], **pre, **dict(zip((n[3:] for n in EXTRAS), r[25:]))))
    return out


def s16(lo, hi):
    v = lo | hi << 8
    return v - 65536 if v >= 32768 else v


LUA = r"""
local S = {}
for _, n in ipairs({"ph_x", "ph_y", "ph_vx", "ph_vy", "ph_flags", "ph_drop", "ph_prev", "ph_hbx", "ph_hby", "ph_hbw", "ph_hbh",
                    "ph_coyote", "ph_buffer", "ph_land", "ph_ev", "ph_state", "ph_resume", "ph_paused",
                    "pp_pad", "pp_req", "pp_res", "pp_mid", "pp_setup", "pp_width", "pp_rows", "pp_map", "pp_dreq", "pp_dmg", "pp_dkind", "pp_dsrc", "pp_dres",
                    POKE_SYMBOLS, EXTRA_SYMBOLS}) do S[n] = sym(n) end
local function b(a) return emu.read(a, CPU) end
local function w(a, v) emu.write(a, v % 256, CPU) end
local function w16(a, v) v = v % 65536; w(a, v % 256); w(a + 1, math.floor(v / 256)) end
local run, step, phase = 1, 0, 0
local intr, t0, cyc, in_step, applied, applied_in, req, dreq = false, 0, 0, false, 0, 0, 0, false
local rec, pre = {}, ""
local dt0, dintr, dcyc = 0, false, 0
on_exec("nmi", function() intr = true; dintr = true end)
on_exec("irq", function() intr = true; dintr = true end)
on_exec("_damage_player", function() dintr = false; dt0 = cycles() end)
on_exec("pp_damage_done", function() dcyc = dintr and 0 or (cycles() - dt0) end)
on_exec("_physics_step", function()
  intr = false; t0 = cycles(); in_step = true; applied_in = 0
  pre = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x", b(S.ph_state), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1), b(S.ph_flags),
                      b(S.ph_health), b(S.ph_inv), b(S.ph_kb), b(S.ph_land))
end)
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
    for name, v in pairs(r.poke) do w(S[name], v) end
    for name, v in pairs(r.poke16) do w16(S[name], v) end
    phase = 2; step = 0; rec = {}
  end
  w(S.pp_pad, tonumber(r.pads:sub(2 * step + 1, 2 * step + 2), 16))
  req = tonumber(r.reqs:sub(2 * step + 1, 2 * step + 2), 16)           -- 0: none, else the state + 1
  w(S.pp_req, req)
  local d = r.dmg[step + 1]
  dreq = d ~= false
  dcyc = 0
  if d then w(S.pp_dmg, d[1]); w(S.pp_dkind, d[2]); w16(S.pp_dsrc, d[3]); w(S.pp_dreq, 1) end
  applied = 0
end)

on_exec("_pp_after", function()
  if run > #RUNS or phase ~= 2 then return end
  local row = string.format("%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%04x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x%02x",
    b(S.ph_x), b(S.ph_x + 1), b(S.ph_x + 2), b(S.ph_y), b(S.ph_y + 1), b(S.ph_y + 2), b(S.ph_vx), b(S.ph_vx + 1), b(S.ph_vy), b(S.ph_vy + 1),
    b(S.ph_flags), b(S.ph_drop), cyc, b(S.ph_coyote), b(S.ph_buffer), b(S.ph_land), b(S.ph_ev),
    b(S.ph_state), b(S.ph_resume), b(S.ph_paused), req == 0 and 255 or b(S.pp_res), b(S.pp_mid), applied, applied_in)
  for _, n in ipairs({EXTRA_SYMBOLS}) do row = row .. string.format("%02x", b(S[n])) end
  rec[#rec + 1] = row .. string.format("%02x", dreq and b(S.pp_dres) or 255) .. pre .. string.format("%04x", dcyc)
  step = step + 1
  if step == RUNS[run].n then
    info("run" .. (run - 1), table.concat(rec))
    run = run + 1; phase = 0
    if run > #RUNS then expect_eq("runs played", run - 1, #RUNS); finish() end
  end
end)
"""


def lua_text():
    syms = ", ".join(f'"{n}"' for n in EXTRAS)
    pokes = ", ".join(f'"{n}"' for n in [*POKES, *POKES16])
    return LUA.replace("POKE_SYMBOLS", pokes).replace("EXTRA_SYMBOLS", syms)


def lua_table(runs, table):
    idx = {t: index_of(table, t) for t in (COL_EMPTY, COL_SOLID, COL_PLATFORM, COL_LADDER)}
    items = []
    for r in runs:
        assert len(r.room.types) <= PP_MAP_BYTES
        cells = "".join(f"{idx[t]:02x}" for t in r.room.types)
        pads = "".join(f"{p:02x}" for p in r.pads)
        reqs = "".join("00" if q is None else f"{q + 1:02x}" for q in (r.reqs or [None] * len(r.pads)))
        assert len(reqs) == len(pads)
        ox, oy, hw, hh = r.hb
        poke = ", ".join(f"{k}={v}" for k, v in r.poke.items())
        poke16 = ", ".join(f"{k}={v}" for k, v in r.poke16.items())
        dmg = ", ".join("false" if d is None else f"{{{d[0]}, {d[1]}, {d[2]}}}" for d in r.dmg)
        items.append(f'{{map="{cells}", w={r.room.width}, rows={r.room.rows}, x={r.x}, xf={r.xf}, y={r.y}, yf={r.yf}, vx={r.vx}, vy={r.vy}, flags={r.flags}, '
                     f'drop={r.drop}, prev={r.prev}, coyote={r.coyote}, buffer={r.buffer}, land={r.land}, state={r.state}, resume={r.resume}, '
                     f'paused={r.paused}, hb={{{ox},{oy},{hw},{hh}}}, pads="{pads}", reqs="{reqs}", n={len(r.pads)}, poke={{{poke}}}, poke16={{{poke16}}}, dmg={{{dmg}}}}}')
    return "RUNS = {\n" + ",\n".join(items) + "\n}\n"


def play(built, runs, timeout_s=250):
    result = run_rom(built.rom, built.symbols, lua_table(runs, built.table) + lua_text(), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    for i, r in enumerate(runs):
        r.steps = parse_d_steps(result.info[f"run{i}"])
        assert len(r.steps) == len(r.pads)
    return runs


def sky(**kw):
    """A Player in the air, in the AIRBORNE state, in a Room with no floor, so that a flight can be long."""
    kw.setdefault("x", 64)
    kw.setdefault("y", 60)
    kw.setdefault("state", A)
    return DRun(rows13(floor=False), **kw)


def ground(hb, **kw):
    kw.setdefault("x", 64)
    kw.setdefault("flags", STANDING)
    return DRun(rows13(), y=stand_y(12, hb), **kw)


def xjumps(run):
    return [i for i, s in enumerate(run.steps) if s.ev & EV_XJUMP]


# ------------------------------------------------------------------------------------------------ extra airborne jumps (R18.1, R18.2)

@emulator
def test_the_number_of_extra_airborne_jumps_is_the_count_of_the_ability(normal):
    """R18.1: with N extra jumps (1 to 4, the range of the Schema) the Player in the air starts exactly N jumps on N new presses and the press after that
    starts none: it is remembered for the landing (Jump_Buffer 4 of the template). Each extra jump sets vy = -Initial_Jump_Velocity, then Gravity (R16.21: the
    button counts as held on the frame the jump starts), sets EV_JUMP and EV_XJUMP, counts one down and uses up the press (EV_PRESS clear)."""
    cfg = constants(normal)
    first = -cfg["PHYS_INITIAL_JUMP_VELOCITY"] + cfg["PHYS_GRAVITY"]
    pads = ([PAD_A, 0, 0] * 6)                                          # a new press every third step: 6 presses
    runs = [sky(poke={"ph_xmax": n, "ph_xleft": n}, pads=pads) for n in range(0, 5)]
    play(normal, runs)
    for n, r in zip(range(0, 5), runs):
        assert xjumps(r) == [3 * k for k in range(n)], (n, xjumps(r))
        for k in range(n):
            s = r.steps[3 * k]
            assert s.vy == first and s.ev & EV_JUMP and not s.ev & EV_PRESS and s.buffer == 0 and s.xleft == n - k - 1, (n, k, s)
        s = r.steps[3 * n]                                              # the press with none left: no jump, remembered
        assert not s.ev & EV_JUMP and s.ev & EV_PRESS and s.buffer == cfg_buffer(normal) and s.xleft == 0, (n, s)
        assert all(r.steps[i].xleft == max(n - sum(j <= i for j in xjumps(r)), 0) for i in range(len(r.steps)))
        assert not any(s.ev & EV_XJUMP and not s.ev & EV_JUMP for s in r.steps)


def cfg_buffer(built):
    text = (built.out / "generated" / "config_generated.h").read_text()
    return next(int(l.split()[2]) for l in text.splitlines() if l.startswith("#define PHYS_JUMP_BUFFER_FRAMES"))


@emulator
def test_an_extra_jump_uses_the_velocity_of_the_ability_or_the_initial_jump_velocity(normal):
    """R18.2: an Ability that gives a jump velocity (ph_xvel, raw Fixed_Point_8_8) sets vy to minus that velocity, then Gravity; an Ability that omits it
    (ph_xvel = 0) uses the Initial_Jump_Velocity. The press and the Jump_Buffer are used up either way (the buffer was 3 before the press)."""
    cfg = constants(normal)
    own = [sky(buffer=3, poke={"ph_xmax": 1, "ph_xleft": 1}, poke16={"ph_xvel": v}, pads=[PAD_A, 0, 0]) for v in (256, 768, 1000, 2048)]
    none = sky(buffer=3, poke={"ph_xmax": 1, "ph_xleft": 1}, pads=[PAD_A, 0, 0])
    play(normal, own + [none])
    for v, r in zip((256, 768, 1000, 2048), own):
        s = r.steps[0]
        assert s.vy == -v + cfg["PHYS_GRAVITY"] and s.ev & (EV_JUMP | EV_XJUMP) == EV_JUMP | EV_XJUMP and s.buffer == 0 and not s.ev & EV_PRESS, (v, s)
    assert none.steps[0].vy == -cfg["PHYS_INITIAL_JUMP_VELOCITY"] + cfg["PHYS_GRAVITY"] and none.steps[0].xleft == 0
    # the rise that follows is the rise of that velocity (the released-jump Gravity from the second step on)
    assert own[3].steps[0].y < own[0].steps[0].y and own[3].steps[2].vy < own[0].steps[2].vy


@emulator
def test_the_extra_jumps_come_back_on_the_ground_and_a_ground_jump_or_a_coyote_jump_uses_none(normal):
    """R18.1, R16.11: standing refills ph_xleft from ph_xmax (the first step of a Player that stands sets it, a landing sets it again). A jump from the
    ground and a jump through Coyote_Time are ground jumps and use no extra jump; the press that follows in the air is the first extra jump."""
    hb = hero_hitbox()
    room = rows13()
    for col in range(0, 6):
        room.types[11 * room.width + col] = COL_SOLID                   # a block 6 Metatiles wide, one above the floor
    # 1. standing with ph_xleft 0: the first step refills it to 2 (the jump of that step included); a ground jump uses none; two extra jumps; then the Player falls and lands, and is refilled
    full = ground(hb, poke={"ph_xmax": 2, "ph_xleft": 0}, pads=[PAD_A, 0, 0, PAD_A, 0, 0, PAD_A, 0, 0, 0, PAD_A, 0, 0, 0] + [0] * 80)
    # 2. walks off the block and presses in the Coyote_Time (4 steps): a ground jump; the next press is an extra jump
    ledge = DRun(room, x=88, y=stand_y(11, hb), flags=STANDING, poke={"ph_xmax": 1, "ph_xleft": 1},
                 pads=[PAD_RIGHT] * 4 + [PAD_RIGHT | PAD_A, PAD_RIGHT, PAD_RIGHT, PAD_RIGHT, PAD_RIGHT | PAD_A] + [PAD_RIGHT] * 4)
    # 3. the same, with the press after the Coyote_Time has run out: the first press is the extra jump
    late = DRun(room, x=88, y=stand_y(11, hb), flags=STANDING, poke={"ph_xmax": 1, "ph_xleft": 1},
                pads=[PAD_RIGHT] * 4 + [PAD_RIGHT] * 6 + [PAD_RIGHT | PAD_A] + [PAD_RIGHT] * 3)
    play(normal, [full, ledge, late])
    st = full.steps
    assert [s.xleft for s in st[:3]] == [2, 2, 2] and st[0].ev & EV_JUMP and not st[0].ev & EV_XJUMP        # the ground jump
    assert xjumps(full) == [3, 6] and [st[3].xleft, st[6].xleft] == [1, 0]
    assert not st[10].ev & EV_JUMP and st[10].ev & EV_PRESS and st[10].xleft == 0                              # no third: the press is remembered
    land = next(i for i, s in enumerate(st) if s.ev & EV_LANDED)
    assert st[land].xleft == 2 and st[-1].xleft == 2 and all(s.xleft == 2 for s in st[land:])
    jumps = [i for i, s in enumerate(ledge.steps) if s.ev & EV_JUMP]
    lost = next(i for i, s in enumerate(ledge.steps) if s.ev & EV_LOST)
    assert lost < 4 + 1 and jumps[0] == 4 and not ledge.steps[4].ev & EV_XJUMP and ledge.steps[4].xleft == 1
    assert jumps[1] == 8 and ledge.steps[8].ev & EV_XJUMP and ledge.steps[8].xleft == 0
    lost_late = next(i for i, s in enumerate(late.steps) if s.ev & EV_LOST)
    coyote = cfg_value(normal, "PHYS_COYOTE_FRAMES")
    assert 4 + 6 - 1 > lost_late + coyote and [i for i, s in enumerate(late.steps) if s.ev & EV_JUMP] == [10]
    assert late.steps[10].ev & EV_XJUMP and late.steps[10].xleft == 0


def cfg_value(built, name):
    text = (built.out / "generated" / "config_generated.h").read_text()
    return next(int(l.split()[2]) for l in text.splitlines() if l.startswith(f"#define {name} "))


@emulator
def test_an_extra_jump_is_made_only_by_a_player_who_is_grounded_or_airborne(normal):
    """R18.1 with R21.3, R20.7, R19.3: a press in the SWIMMING, CLIMBING or KNOCKED_BACK state (the last one never sees the button) starts no extra
    jump and uses none; a press in the CRAWLING state sees no button at all (R18.9). The AIRBORNE control jumps."""
    runs = [sky(state=s, poke={"ph_xmax": 2, "ph_xleft": 2}, pads=[PAD_A, 0, 0, PAD_A]) for s in (A, S, L, K, C)]
    play(normal, runs)
    assert xjumps(runs[0]) == [0, 3] and runs[0].steps[-1].xleft == 0
    for r in runs[1:]:
        assert xjumps(r) == [] and all(s.xleft == 2 for s in r.steps), r.state
    assert all(s.ev & EV_PRESS for s in (runs[1].steps[0], runs[2].steps[0])) and not any(s.ev & EV_PRESS for r in runs[3:] for s in r.steps)


# ------------------------------------------------------------------------------------------------ damage direction (R19.1, R19.6)

def center_x(run, hb):
    return run.x + hb[0] + hb[2] // 2


def hit(run):
    """The step-0 record of a run whose first step is preceded by a damage call."""
    return run.steps[0]


@emulator
def test_the_knockback_is_away_from_the_source_and_toward_the_other_side_when_the_centers_are_equal(normal):
    """R19.1, R19.6: the Knockback horizontal velocity (1.5 and 2.5 pixels, raw 384 and 640, the defaults of R15.5) points away from the center of the damage
    source, for both kinds of damage; when the centers are equal it points right if the Player faces left and left if it faces right. The vertical velocity is
    upward. The Player leaves the ground without the "support lost" event, so no Coyote_Time starts, and the state is KNOCKED_BACK."""
    hb = hero_hitbox()
    cfg = constants(normal)
    kx, ky = cfg["PHYS_KNOCKBACK_X"], cfg["PHYS_KNOCKBACK_Y"]
    assert (kx, ky) == (384, 640)
    cx = 64 + hb[0] + hb[2] // 2
    cases = []                      # (flags, source x, kind, the direction the Player is knocked: +1 right, -1 left)
    for kind in (DMG_HIT, DMG_HAZARD):
        for flags in (STANDING, STANDING | FACING_LEFT):
            cases += [(flags, cx - 30, kind, +1), (flags, cx + 30, kind, -1), (flags, cx - 1, kind, +1), (flags, cx + 1, kind, -1)]
        cases += [(STANDING | FACING_LEFT, cx, kind, +1), (STANDING, cx, kind, -1)]            # equal centers
    runs = [ground(hb, flags=f, pads=[0], dmg=[(7, kind, src)]) for f, src, kind, _ in cases]
    play(normal, runs)
    for (flags, src, kind, direction), r in zip(cases, runs):
        s = hit(r)
        where = (hex(flags), src, kind, s)
        assert s.dres == HIT and s.pre_state == K and s.mid == K, where
        assert s.pre_vx == direction * kx and s.pre_vy == -ky, where
        assert not s.pre_flags & STANDING and s.pre_flags & FACING_LEFT == flags & FACING_LEFT, where
        assert s.pre_health == 93 and s.pre_land == 0, where
        assert not s.ev & EV_LOST and s.coyote == 0 and s.vx == direction * kx, where        # the step that follows starts no Coyote_Time and keeps the velocity
        assert s.applied - s.in_step == 1 and s.in_step == 0, where                            # one transition, made by the damage call, none by the step


@emulator
def test_the_direction_uses_the_whole_16_bit_source_position(normal):
    """R19.1: the Player's center and the source position are compared as signed 16 bit numbers: a source far to the right (261, high byte 1), at 5 and below
    0 (-5 and -300) is on the side that its sign and size say; the Player at x = 200 has its center near 205."""
    hb = hero_hitbox()
    cx = 200 + hb[0] + hb[2] // 2
    cases = [(261, -1), (5, +1), (-5, +1), (-300, +1), (cx + 256, -1), (cx - 256, +1), (32767, -1), (-32768, +1), (cx + 255, -1), (cx - 255, +1)]
    runs = [ground(hb, x=200, pads=[0], dmg=[(1, DMG_HIT, src)]) for src, _ in cases]
    play(normal, runs)
    for (src, direction), r in zip(cases, runs):
        assert hit(r).pre_vx == direction * 384, (src, hit(r))


# ------------------------------------------------------------------------------------------------ Knockback (R19.1, R19.3)

@pytest.fixture(scope="module")
def damage_rom(tmp_path_factory):
    """A function that builds (once for each argument set) a copy of the template whose physics file has the given Knockback frames and invincibility frames."""
    cache = {}

    def get(kb_frames, inv_frames, kb_x=1.5, kb_y=2.5, fast=False):
        key = (kb_frames, inv_frames, kb_x, kb_y, fast)
        if key not in cache:
            root = tmp_path_factory.mktemp(f"damage_k{kb_frames}_i{inv_frames}{'_fast' if fast else ''}")
            project = root / "template"
            shutil.copytree(REPO / "games" / "template", project)
            base = ("walking_speed: 8.0\nterminal_fall_velocity: 16.0\nlanding_frames: 4\ngravity: 1.0\ninitial_jump_velocity: 8.0\n" if fast else
                    "walking_speed: 1.5\nterminal_fall_velocity: 4.0\nlanding_frames: 4\ngravity: 0.25\ninitial_jump_velocity: 4.5\n")
            (project / "config" / "physics.yaml").write_text(
                base + f"knockback_frames: {kb_frames}\ninvincibility_frames: {inv_frames}\nknockback_x: {kb_x}\nknockback_y: {kb_y}\n")
            cache[key] = build(root, project)
        return cache[key]
    return get


@emulator
def test_knockback_ignores_direction_and_jump_input_for_its_duration_while_gravity_and_collision_go_on(damage_rom):
    """R19.3: while the Knockback timer runs (12 steps in the template) the horizontal direction and the jump button have no effect: the horizontal velocity stays
    the Knockback velocity (3.0 pixels here, so that it differs from the walking speed 1.5), no press is remembered, no jump or extra jump starts. Gravity (the
    released-jump Gravity while rising: the button is masked) and collision resolution go on: the floor lands the Player, a wall stops it flush. The state ends
    on the 12th step (PH_EV_KBEND) and goes to GROUNDED when the Player stands then, else to AIRBORNE; the first step after it takes the buttons again, and a
    button that was held through the Knockback is not a new press."""
    built = damage_rom(12, 0, kb_x=3.0)
    hb = hero_hitbox()
    cfg = constants(built)
    kx, ky = cfg["PHYS_KNOCKBACK_X"], cfg["PHYS_KNOCKBACK_Y"]
    walk = cfg["PHYS_WALKING_SPEED"]
    assert (kx, ky, walk, cfg_value(built, "PHYS_KNOCKBACK_FRAMES")) == (768, 640, 384, 12)
    busy = [PAD_LEFT | PAD_A, PAD_RIGHT | PAD_A, PAD_A | PAD_DOWN, PAD_LEFT, PAD_A, PAD_RIGHT | PAD_A] * 2
    # 1. on the open floor, hit from the left (knocked right); A and Right are held through the end of the Knockback, released, and A pressed again
    open_floor = ground(hb, poke={"ph_xmax": 2, "ph_xleft": 2}, pads=busy[:11] + [PAD_A | PAD_RIGHT] * 4 + [0, PAD_A], dmg=[(5, DMG_HIT, 64 + hb[0] + hb[2] // 2 - 10)] + [None] * 16)
    # 2. knocked into a wall: a wall column in Metatile column 6 (x 96 to 111), the Player 4 pixels from it; Left is held all the time
    wall = rows13()
    for row in range(0, 12):
        wall.types[row * wall.width + 6] = COL_SOLID
    walled = DRun(wall, x=76, y=stand_y(12, hb), flags=STANDING, pads=[PAD_LEFT] * 15, dmg=[(5, DMG_HIT, 76 + hb[0] + hb[2] // 2 - 10)] + [None] * 14)
    # 3. hit in the air with two extra jumps to spare: presses every second step are ignored, the first press after the end is an extra jump
    air = sky(poke={"ph_xmax": 2, "ph_xleft": 2}, pads=[PAD_A, 0] * 6 + [PAD_A, 0], dmg=[(5, DMG_HIT, 64 + hb[0] + hb[2] // 2 + 10)] + [None] * 13)
    play(built, [open_floor, walled, air])

    st = open_floor.steps
    assert [s.pre_state for s in st[:13]] == [K] * 12 + [G] and [bool(s.ev & EV_KBEND) for s in st] == [False] * 11 + [True] + [False] * 5, [s.state for s in st]
    assert [s.state for s in st[:11]] == [K] * 11 and st[11].state == G                                         # (the state after each step: it ends in the 12th)
    assert [s.kb for s in st[:12]] == list(range(11, -1, -1))
    assert not any(s.ev & (EV_JUMP | EV_PRESS | EV_XJUMP) for s in st[:12]) and all(s.buffer == 0 and s.xleft == 2 for s in st[:12])
    assert all(s.vx == kx for s in st[:12]), [s.vx for s in st]
    vy, land = -ky, None
    for i, s in enumerate(st[:12]):
        if s.ev & EV_LANDED:
            land = i
            break
        vy += cfg["PHYS_RELEASE_GRAVITY"] if vy < 0 else cfg["PHYS_GRAVITY"]
        assert s.vy == vy, (i, s)
    assert land is not None and 5 < land < 12, land                             # the Player rose, fell and landed before the timer ran out
    assert all(s.standing and s.vy == 0 for s in st[land:12])
    assert [s.state for s in st[12:]] == [G, G, G, G, A], [s.state for s in st]
    assert not any(s.ev & EV_JUMP for s in st[12:16]), "a button held through the Knockback is not a new press"
    assert [s.vx for s in st[12:16]] == [walk] * 3 + [0]                              # Right held: the walking speed at once (R15.6), the Knockback velocity is gone
    assert st[16].ev & EV_JUMP and not st[16].ev & EV_XJUMP

    w = walled.steps
    flush = 6 * 16 - (hb[0] + hb[2])
    assert [s.pre_state for s in w[:13]] == [K] * 12 + [G] and w[11].ev & EV_KBEND and w[11].state == G
    assert w[0].vx == kx and all(s.x <= flush for s in w) and w[-1].x < flush
    stop = next(i for i, s in enumerate(w) if s.vx == 0)
    assert 0 < stop < 11 and all(s.x == flush and s.xf == 0 and s.vx == 0 for s in w[stop:12]), [(s.x, s.vx) for s in w]       # stopped flush, held there by the wall
    assert w[12].vx == -walk and w[12].x < flush                                # then Left works

    a = air.steps
    assert [s.pre_state for s in a[:13]] == [K] * 12 + [A] and a[11].ev & EV_KBEND and a[11].state == A and all(s.vx == -kx for s in a[:12])
    assert not any(s.ev & (EV_JUMP | EV_XJUMP | EV_PRESS) for s in a[:12]) and all(s.xleft == 2 for s in a[:12])
    assert xjumps(air) == [12] and a[12].xleft == 1 and a[12].vx == -kx + walk   # input is back (the air acceleration, one walking speed a step, takes over from the Knockback velocity): the press after the end is the first extra jump


@emulator
def test_the_knockback_lasts_the_configured_steps(damage_rom):
    """R19.1, R19.3: a Knockback of N steps (1, 5 and 60 here) keeps the Player in KNOCKED_BACK for exactly N steps (the timer is loaded with N, and the step
    in which it reaches 0 ends the state). Left is held all the time: it is ignored for the N steps (the velocity stays the Knockback velocity) and takes
    over on the step after (the velocity goes to the walking speed to the left through zero, as the air acceleration of the template allows 1.5 pixels a step).
    A duration of 0 has its own test below. The end of the state in the air goes to AIRBORNE, and no Coyote_Time starts at any time."""
    runs = {}
    for n in (1, 5, 60):
        runs[n] = sky(pads=[PAD_LEFT] * 64, dmg=[(5, DMG_HIT, 10)] + [None] * 63)
        play(damage_rom(n, 60), [runs[n]])
    for n, r in runs.items():
        st = r.steps
        where = (n, [(s.pre_state, s.vx) for s in st[:n + 3]])
        assert st[0].pre_state == K and st[0].pre_kb == n and st[0].pre_vx == 384 and st[0].pre_vy == -640, where
        assert [s.pre_state for s in st] == [K] * n + [A] * (64 - n), where
        assert [i for i, s in enumerate(st) if s.ev & EV_KBEND] == ([n - 1]), where
        assert [s.kb for s in st] == [max(n - 1 - i, 0) for i in range(64)], where
        assert [s.vx for s in st[:n]] == [384] * n and [s.vx for s in st[n:n + 2]] == [0, -384], where
        assert not any(s.ev & EV_LOST or s.coyote for s in st), where
        assert st[0].pre_flags & 8 and st[0].inv == 59, where


@emulator
def test_a_knockback_duration_of_zero_applies_no_knockback_but_the_damage_and_the_invincibility(damage_rom):
    """R19.1, R19.2: with knockback_frames 0 a hit that leaves Health above 0 lowers Health and starts the invincibility (counter 60, PH_INVINCIBLE) and nothing
    else: the velocity, the standing flag, the landing counter, the Knockback timer and the state stay as they were (no KNOCKED_BACK request, so no transition
    is counted), on the ground and in the air, for both kinds, with the source on either side. A fatal hit still sets Health 0 and the state DEAD."""
    hb = hero_hitbox()
    runs, cases = [], []
    for kind in (DMG_HIT, DMG_HAZARD):
        for src in (10, 400):
            runs.append(ground(hb, vx=200, vy=0, land=2, pads=[0], dmg=[(7, kind, src)]))
            cases.append(("ground", STANDING, G, 200, 0, 2))
            runs.append(sky(vx=-300, vy=-100, pads=[0], dmg=[(7, kind, src)]))
            cases.append(("sky", 0, A, -300, -100, 0))
    n_hit = len(runs)
    for kind in (DMG_HIT, DMG_HAZARD):
        runs.append(ground(hb, vx=200, vy=0, land=2, poke={"ph_health": 7}, pads=[0, 0], dmg=[(7, kind, 10), None]))
    play(damage_rom(0, 60), runs)
    for (where, flags, state, vx, vy, land), r in zip(cases, runs):
        s = r.steps[0]
        assert s.dres == HIT and s.pre_health == 93 and s.pre_inv == 60 and s.pre_kb == 0, (where, s)
        assert s.pre_state == state and s.mid == state, (where, s)
        assert s.pre_vx == vx and s.pre_vy == vy and s.pre_land == land and s.pre_flags == flags | 8, (where, s)
        assert s.applied - s.in_step == 0 and not s.ev & EV_KBEND and s.kb == 0 and s.inv == 59, (where, s)
    for r in runs[n_hit:]:
        s = r.steps[0]
        assert s.dres == KILLED and s.pre_health == 0 and s.pre_state == D and s.pre_inv == 0 and s.pre_kb == 0, s
        assert (s.pre_vx, s.pre_vy, s.pre_flags, s.pre_land) == (200, 0, STANDING, 2), s
@emulator
def test_invincibility_ignores_damage_for_the_configured_steps_and_the_flag_follows_the_counter(damage_rom):
    """R19.2, R19.7: after a hit the Player is invincible for the next N steps, N = 10 here: a damage call before each of the steps 1 to 9 is ignored (DAMAGE_NONE:
    no Health lost, no new velocity, no new timer) and the call before step 10, after ten steps, is taken (the call before step 0 is the hit). The call
    before step j finds the counter at N - j. PH_INVINCIBLE is set exactly while the counter is above 0. A hazard hit (kind 1) is ignored the same way.
    With N = 2 one later call is ignored and the second one is taken; with N = 0 every call is taken and no flag is ever set."""
    calls = [(3, DMG_HIT, 10)] * 3 + [(3, DMG_HAZARD, 10)] * 8 + [(3, DMG_HIT, 10), None]               # before steps 0 to 11
    ten = sky(pads=[0] * 13, dmg=calls)
    play(damage_rom(5, 10), [ten])
    st = ten.steps
    assert [s.dres for s in st[:12]] == [HIT] + [NONE] * 9 + [HIT, NONE], [s.dres for s in st]
    assert [s.health for s in st[:12]] == [97] * 10 + [94, 94]
    assert [s.inv for s in st[:12]] == [9, 8, 7, 6, 5, 4, 3, 2, 1, 0, 9, 8]
    assert [s.pre_inv for s in st[:12]] == [10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 10, 9]
    assert all(bool(s.flags & 8) == bool(s.inv) for s in st)
    for i in range(1, 10):                                                           # an ignored call changes nothing that the step sees
        assert st[i].pre_vx == st[i - 1].vx and st[i].pre_vy == st[i - 1].vy and st[i].pre_kb == st[i - 1].kb and st[i].pre_state == st[i - 1].state, i
    assert st[10].pre_kb == 5 and st[10].pre_vx == 384 and st[10].pre_vy == -640 and st[10].pre_state == K     # the second hit has its own Knockback

    two = sky(pads=[0] * 6, dmg=[(3, DMG_HIT, 10)] * 5 + [None])
    zero = sky(pads=[0] * 6, dmg=[(3, DMG_HIT, 10)] * 5 + [None])
    play(damage_rom(0, 2), [two])
    play(damage_rom(5, 0), [zero])
    assert [s.dres for s in two.steps[:5]] == [HIT, NONE, HIT, NONE, HIT] and [s.health for s in two.steps[:5]] == [97, 97, 94, 94, 91]
    assert [s.dres for s in zero.steps[:5]] == [HIT] * 5 and [s.health for s in zero.steps[:5]] == [97, 94, 91, 88, 85]
    assert not any(s.flags & 8 or s.inv for s in zero.steps)
    assert all(s.pre_state == K for s in zero.steps[:5]) and all(s.pre_kb == 5 for s in zero.steps[:5])           # each hit reloads the Knockback timer


# ------------------------------------------------------------------------------------------------ death at zero Health (R19.1, R19.8)

@emulator
def test_health_at_zero_kills_the_player_with_no_knockback_and_no_invincibility(normal):
    """R19.1, R19.8: damage that takes Health to exactly 0, or past it (the Health does not wrap), sets Health to 0, requests DEAD and applies no Knockback: the
    velocity, the standing flag and the landing counter stay as they were, the Knockback timer and the invincibility stay 0, and the result is DAMAGE_KILLED. A
    dead Player runs no Physics_Step (R22.9), so nothing moves; a later hit does nothing. One point less damage than the Health leaves 1 Health and a Knockback."""
    hb = hero_hitbox()
    kinds = (DMG_HIT, DMG_HAZARD)
    cases = [(7, 7), (7, 8), (7, 200), (1, 1), (255, 255), (100, 255), (8, 7)]                         # (Health, amount)
    runs = []
    for health, amount in cases:
        for kind in kinds:
            runs.append(ground(hb, vx=200, vy=0, land=2, poke={"ph_health": health}, pads=[PAD_A | PAD_RIGHT] * 3, dmg=[(amount, kind, 10), (5, kind, 10), None]))
    play(normal, runs)
    for (health, amount), pair in zip(cases, zip(runs[::2], runs[1::2])):
        for r in pair:
            s0, s1 = r.steps[0], r.steps[1]
            if amount >= health:
                assert s0.dres == KILLED and s0.pre_health == 0 and s0.pre_state == D, (health, amount, s0)
                assert (s0.pre_vx, s0.pre_vy, s0.pre_flags, s0.pre_land, s0.pre_kb, s0.pre_inv) == (200, 0, STANDING, 2, 0, 0), s0
                assert all(s.state == D and s.health == 0 and (s.x, s.xf, s.y, s.yf, s.vx, s.vy, s.flags, s.land) == (64, 0, s0.y, 0, 200, 0, STANDING, 2)
                           for s in r.steps), r.steps
                assert all(s.in_step == 0 for s in r.steps) and s1.dres == NONE and s1.pre_health == 0
            else:
                assert s0.dres == HIT and s0.pre_health == 1 and s0.pre_state == K and s0.pre_kb == 12 and s0.pre_vy == -640, (health, amount, s0)


@emulator
def test_damage_kills_from_every_state_that_may_die_and_does_nothing_in_the_held_states(normal):
    """R19.1, R14.5, R22.9: a lethal hit moves GROUNDED, AIRBORNE, CRAWLING, CLIMBING, SWIMMING and KNOCKED_BACK to DEAD (the table allows it) and a
    non-lethal one moves all but KNOCKED_BACK itself to KNOCKED_BACK (R20.9: off the ladder). In DEAD, FROZEN and IN_TRANSITION no Physics_Step runs and
    no damage is taken: DAMAGE_NONE, Health unchanged, nothing set. An amount of 0 and a kind that is not one of the two do nothing in any state."""
    hb = hero_hitbox()
    live = (G, A, C, L, S, K)
    held = (D, F, T)
    runs = []
    for state in live:
        runs.append(ground(hb, state=state, pads=[0], dmg=[(100, DMG_HIT, 10)]))               # lethal: Health 100
        runs.append(ground(hb, state=state, pads=[0], dmg=[(30, DMG_HIT, 10)]))                # not lethal
    for state in held:
        runs.append(ground(hb, state=state, pads=[0], dmg=[(30, DMG_HIT, 10)]))
    for state in live + held:
        runs.append(ground(hb, state=state, pads=[0], dmg=[(0, DMG_HIT, 10)]))
        runs.append(ground(hb, state=state, pads=[0], dmg=[(30, 2, 10)]))
        runs.append(ground(hb, state=state, pads=[0], dmg=[(30, 255, 10)]))
    play(normal, runs)
    it = iter(runs)
    for state in live:
        dead, wounded = next(it), next(it)
        assert dead.steps[0].dres == KILLED and dead.steps[0].pre_state == D and dead.steps[0].pre_health == 0, state
        assert wounded.steps[0].dres == HIT and wounded.steps[0].pre_state == K and wounded.steps[0].pre_health == 70 and wounded.steps[0].pre_kb == 12, state
        assert wounded.steps[0].resume == 0
    for state in held:
        r = next(it)
        s = r.steps[0]
        assert s.dres == NONE and s.pre_state == state and s.pre_health == 100 and s.pre_kb == 0 and s.pre_inv == 0 and s.pre_vx == 0, state
        assert s.applied - s.in_step == 0
    for state in live + held:
        for _ in range(3):
            s = next(it).steps[0]
            assert s.dres == NONE and s.pre_state == state and s.pre_health == 100 and s.pre_kb == 0 and s.pre_inv == 0 and s.pre_vx == 0, (state, s)
            assert s.applied - s.in_step == 0, (state, s)           # (a step of the live states may make its own GROUNDED / AIRBORNE move)


@emulator
def test_a_lethal_hit_during_invincibility_is_ignored(damage_rom):
    """R19.2, R19.7: damage is ignored while invincibility frames run, a lethal amount included: Health 10, a hit of 9 leaves 1 Health and starts 10 invincible
    steps, a hit of 5 before step 3 changes nothing, and the same hit after the ten steps kills."""
    r = sky(pads=[0] * 12, poke={"ph_health": 10}, dmg=[(9, DMG_HIT, 10), None, None, (5, DMG_HIT, 10)] + [None] * 6 + [(5, DMG_HIT, 10), None])
    play(damage_rom(5, 10), [r])
    st = r.steps
    assert st[0].dres == HIT and st[3].dres == NONE and st[3].pre_health == 1 and st[3].pre_state == K
    assert st[10].dres == KILLED and st[10].pre_health == 0 and st[10].pre_state == D and st[10].pre_kb == 0 and st[10].pre_inv == 0
    assert st[10].pre_vx == st[9].vx and st[10].pre_vy == st[9].vy                      # no Knockback velocity for the lethal hit


# ------------------------------------------------------------------------------------------------ random play: damage, Knockback, invincibility, extra jumps

import random

from harness import player_states as ps
from test_physics_step import BUDGET_STEP_CYCLES, check_p9, random_pads, random_room, random_start

RANDOM_SEQUENCES = 24
RANDOM_STEPS = 2000
SEED = 85
KB_FRAMES, INV_FRAMES, KB_X, KB_Y = 7, 15, 2.0, 2.0
REQUESTABLE = [(G, 12), (F, 1), (T, 1), (D, 1), (S, 1), (L, 1), (C, 1)]


def random_damage_runs(rng, built, count, steps):
    hb = hero_hitbox()
    runs = []
    for _ in range(count):
        room = random_room(rng, pits=True)
        x, y = random_start(rng, room, hb)
        pads = random_pads(rng, steps)
        reqs = [None if rng.random() > 0.03 else rng.choices([s for s, _ in REQUESTABLE], [w for _, w in REQUESTABLE])[0] for _ in range(steps)]
        dmg = [None if rng.random() > 0.06 else (rng.choice([0, 1, 1, 2, 2, 3, 5, 9, 30] * 5 + [255]), rng.choice([0, 0, 1, 2]), rng.randrange(-20, room.width * 16 + 20))
               for _ in range(steps)]
        xmax = rng.randrange(0, 5)
        runs.append(DRun(room, x=x, y=y, xf=rng.randrange(256), yf=rng.randrange(256), pads=pads, prev=rng.choice([0, PAD_A]), state=rng.choice([G, A]), reqs=reqs, dmg=dmg,
                         poke={"ph_health": rng.choice([100, 255, 255]), "ph_xmax": xmax, "ph_xleft": xmax}, poke16={"ph_xvel": rng.choice([0, 0, 1024, 2048])}))
    return runs


def check_damage_run(run, cfg, label, seen, kb_frames=KB_FRAMES, inv_frames=INV_FRAMES):
    """Over every step of a run, with a model of the state, Health, invincibility and Knockback timer (R19.1 to R19.3, R18.1, R22.9, R14.5):
    - the result of every damage call, the state, Health and the two counters the step finds are the model's; the Knockback velocity has the direction of R19.1;
    - the step runs the counters down, sets PH_INVINCIBLE exactly while the invincibility counter is above 0, ends KNOCKED_BACK on the step in which the timer
      reaches 0 (to GROUNDED or AIRBORNE by the ground support) and changes no counter in a held state;
    - KNOCKED_BACK sees no jump and no press; an extra jump is made only by a GROUNDED or AIRBORNE Player and at most ph_xmax times between two times on the ground."""
    hb = run.hb
    state, health, inv, kb = run.state, run.poke["ph_health"], 0, 0
    xmax = run.poke["ph_xmax"]
    count = 0
    px, pvx, pvy, pflags = run.x, run.vx, run.vy, run.flags
    for i, s in enumerate(run.steps):
        where = f"{label} step {i} {s}"
        req, d = run.reqs[i], run.dmg[i]
        if req is not None and req in ps.ALLOWED[state]:
            state = req
        if d is None:
            assert s.dres == 255, where
        else:
            amount, kind, src = d
            if amount == 0 or kind >= 2 or state in ps.HELD or inv > 0:
                want = NONE
            elif amount >= health:
                want, health, state = KILLED, 0, D
            else:
                want, health, inv, kb = HIT, health - amount, inv_frames, kb_frames
                state = K if K in ps.ALLOWED[state] else state
                center, source = px + hb[0] + hb[2] // 2, src
                direction = 1 if center > source else -1 if center < source else (1 if pflags & FACING_LEFT else -1)
                assert s.pre_vx == direction * cfg["PHYS_KNOCKBACK_X"] and s.pre_vy == -cfg["PHYS_KNOCKBACK_Y"], where
                assert not s.pre_flags & STANDING and s.pre_land == 0 and s.pre_flags & 8, where
            assert s.dres == want, where
            seen[want] = seen.get(want, 0) + 1
            if want != HIT:
                assert (s.pre_vx, s.pre_vy) == (pvx, pvy), where                                  # no Knockback: the velocity is what the last step left
        assert (s.pre_state, s.pre_health, s.pre_inv, s.pre_kb) == (state, health, inv, kb), where
        held = state in ps.HELD
        kb_end = False
        if held:
            assert (s.state, s.inv, s.kb) == (state, inv, kb), where
        else:
            inv, kb_after = max(inv - 1, 0), max(kb - 1, 0)
            kb_end = kb > 0 and kb_after == 0
            kb = kb_after
            if state == G:
                state = A if not s.standing else G
            elif state == A:
                state = G if s.standing else A
            elif state == K and kb_end:
                state = G if s.standing else A
            assert bool(s.ev & EV_KBEND) == kb_end, where
            assert s.state == state and s.inv == inv and s.kb == kb and bool(s.flags & 8) == bool(inv), where
            if s.pre_state == K:
                assert not s.ev & (EV_JUMP | EV_PRESS | EV_XJUMP), where
                assert s.vx in (s.pre_vx, 0), where                                                  # only a wall or the Room edge changes it
            seen["kb_end"] = seen.get("kb_end", 0) + kb_end
        assert s.health == health, where
        if s.pre_flags & STANDING:
            count = 0                                                                                # on the ground at the start of the step: refilled
        if not held and s.ev & EV_XJUMP:                                                           # (a held step keeps the events of the last real step)
            assert s.ev & EV_JUMP and s.pre_state in (G, A), where
            count += 1
            assert count <= xmax, where
            seen["xjump"] = seen.get("xjump", 0) + 1
        if not held and s.ev & EV_LANDED:
            count = 0
        px, pvx, pvy, pflags = s.x, s.vx, s.vy, s.flags


@emulator
def test_random_play_with_damage_knockback_invincibility_and_extra_jumps_follows_the_model(damage_rom):
    """24 random sequences of 2,000 steps in random Rooms with random buttons, state requests, damage calls (kinds 0, 1 and 2, amounts 0 to 255, any source
    position) and 0 to 4 extra jumps: every step agrees with the model of `check_damage_run`, the movement invariants of P9 hold (Knockback velocities included:
    no overlap with a solid Metatile, at most 16 pixels a step), and the cycles of the step stay inside the budget."""
    built = damage_rom(KB_FRAMES, INV_FRAMES, KB_X, KB_Y)
    cfg = constants(built)
    runs = random_damage_runs(random.Random(SEED), built, RANDOM_SEQUENCES, RANDOM_STEPS)
    play(built, runs, timeout_s=290)
    seen = {}
    for i, r in enumerate(runs):
        check_damage_run(r, cfg, f"sequence {i}", seen)
        check_p9(r, cfg["PHYS_TERMINAL_FALL_VELOCITY"], f"sequence {i}")
    cycles = [s.cycles for r in runs for s in r.steps if s.cycles]
    print(f"random damage play: {seen}; cycles physics_step max {max(cycles)}, mean {sum(cycles) / len(cycles):.0f}, min {min(cycles)} over {len(cycles)} steps")
    assert seen.get(HIT, 0) > 300 and seen.get(KILLED, 0) > 10 and seen.get(NONE, 0) > 300 and seen.get("kb_end", 0) > 200 and seen.get("xjump", 0) > 200, seen
    assert max(cycles) <= BUDGET_STEP_CYCLES
    by = {"extra jump": [s.cycles for r in runs for s in r.steps if s.cycles and s.ev & EV_XJUMP and s.pre_state in (G, A)],
          "Knockback ends": [s.cycles for r in runs for s in r.steps if s.cycles and s.ev & EV_KBEND and s.pre_state == K],
          "in Knockback": [s.cycles for r in runs for s in r.steps if s.cycles and s.pre_state == K]}
    print({k: (max(v), len(v)) for k, v in by.items() if v})
    dc = {k: [s.dcycles for r in runs for s in r.steps if s.dcycles and s.dres == k] for k in (NONE, HIT, KILLED)}
    print("damage_player cycles (none, hit, killed):", {k: (min(v), max(v), len(v)) for k, v in dc.items() if v})


@emulator
def test_the_worst_cases_of_the_new_paths_fit_the_step_budget(damage_rom):
    """Cycles (budget 3,240 less the 156 of the banked call, 3,084): (1) an extra jump with the most lookups at once, a wall in the way (3 lookups on the column
    of the leading edge, the Player flush against it) and a ceiling above (2 on the top row), compared with the same step with no extra jump; (2) the step
    in which the Knockback ends on a landing against a wall. The random runs of the earlier tests give the largest figures of ordinary play."""
    built = damage_rom(7, 15, 2.0, 2.0)
    hb = hero_hitbox()
    room = rows13()
    for row in range(0, 12):
        room.types[row * room.width + 7] = COL_SOLID                                  # a wall column at x 112 to 127
    for col in range(0, 16):
        room.types[col] = COL_SOLID                                                   # a ceiling: row 0, bottom edge at y 16
    flush_x = 7 * 16 - hb[0] - hb[2]
    top_y = 16 - hb[1] + 2                                                            # the hitbox top edge 2 pixels under the ceiling
    runs = [DRun(room, x=flush_x, y=top_y, state=A, pads=[PAD_A | PAD_RIGHT, 0, PAD_A | PAD_RIGHT], poke={"ph_xmax": x, "ph_xleft": x}, vx=384)
            for x in (1, 0)]
    # the Knockback ends on a landing: knocked right against the wall one step before the floor, standing on the last step
    land = DRun(room, x=flush_x, y=stand_y(12, hb) - 8, state=K, vx=384, vy=64, pads=[PAD_RIGHT] * 4, poke={"ph_kb": 3})
    play(built, runs + [land])
    jump, no_jump = runs[0].steps[0], runs[1].steps[0]
    assert jump.ev & EV_XJUMP and not no_jump.ev & EV_XJUMP
    ends = [s for s in land.steps if s.ev & EV_KBEND]
    print(f"worst new paths: extra jump with a wall and a ceiling {jump.cycles} cycles (the same step without the extra jump {no_jump.cycles}); "
          f"Knockback end {[(s.cycles, bool(s.ev & EV_LANDED)) for s in ends]}")
    assert jump.cycles <= BUDGET_STEP_CYCLES and no_jump.cycles <= BUDGET_STEP_CYCLES and all(s.cycles <= BUDGET_STEP_CYCLES for s in land.steps)
    assert ends and jump.cycles > no_jump.cycles


@emulator
def test_random_play_with_the_largest_speeds_follows_the_model_and_fits_the_budget(damage_rom):
    """The same model at 8 pixels a frame sideways, a fall of 16 pixels a frame and a Knockback of 8 pixels in both directions (the fast ROM of the 8.2 tests
    plus Knockback and invincibility): the cycles of the whole step with the damage code in it, at the speeds where the Collision_System does the most work."""
    built = damage_rom(5, 12, 8.0, 8.0, fast=True)
    cfg = constants(built)
    runs = random_damage_runs(random.Random(SEED + 1), built, 12, RANDOM_STEPS)
    play(built, runs, timeout_s=290)
    seen = {}
    for i, r in enumerate(runs):
        check_damage_run(r, cfg, f"fast sequence {i}", seen, kb_frames=5, inv_frames=12)
        check_p9(r, cfg["PHYS_TERMINAL_FALL_VELOCITY"], f"fast sequence {i}")
    cycles = [s.cycles for r in runs for s in r.steps if s.cycles]
    print(f"random damage play, fast: {seen}; cycles physics_step max {max(cycles)}, mean {sum(cycles) / len(cycles):.0f}, min {min(cycles)} over {len(cycles)} steps")
    assert seen.get(HIT, 0) > 100 and seen.get("kb_end", 0) > 50
    assert max(cycles) <= BUDGET_STEP_CYCLES

# ------------------------------------------------------------------------------------------------ GRAPPLING (task 10.6 part C1)
@emulator
def test_a_grappling_step_only_adds_the_pull_velocity_whatever_the_buttons_and_no_gravity_acts(normal):
    """R23.39, decision 7 of task 10.6: in GRAPPLING the step ignores input, ground support, jump, Coyote_Time and Gravity and adds ph_vx, ph_vy to the position
    (a straight line, no Metatile test); the velocity and the state stay, the steps to arrival (ph_kb) count down by the step itself."""
    pads = [0, 0xEF, 0x80, 0x01, 0x02, 0x04, 0x08, 0xEF, 0x40, 0x80]      # (no Start: it pauses)
    for vx, vy in ((0x0200, -0x0100), (-0x0180, 0x0080), (0, 0)):
        runs = [sky(state=GR, vx=vx, vy=vy, pads=p, poke={"ph_kb": 20}) for p in (pads, [0] * len(pads))]
        play(normal, runs)
        a, b = runs
        for i, (sa, sb) in enumerate(zip(a.steps, b.steps)):
            assert (sa.x, sa.xf, sa.y, sa.yf) == (sb.x, sb.xf, sb.y, sb.yf), (vx, vy, i)
            assert (sa.vx, sa.vy, sa.state) == (vx, vy, GR), (vx, vy, i, sa)
            assert sa.kb == 20 - 1 - i and sa.flags == 0, (i, sa)
        want_x = (a.x * 256 + a.xf + vx * len(pads)) & 0xFFFFFF
        want_y = (a.y * 256 + a.yf + vy * len(pads)) & 0xFFFFFF
        last = a.steps[-1]
        assert (last.x, last.xf) == (want_x >> 8, want_x & 255) and (last.y, last.yf) == (want_y >> 8, want_y & 255), (vx, vy)
@emulator
def test_damage_while_grappling_lowers_health_and_starts_invincibility_with_no_knockback_and_no_state_change(normal):
    """Decision 7 of task 10.6: Health goes down, the invincibility starts, and the velocity, flags, Knockback counter (the steps to arrival) and state are
    untouched; a lethal hit still moves to DEAD (the table allows it); invincibility ignores the next hit."""
    hb = hero_hitbox()
    runs = [ground(hb, state=GR, vx=0x0200, vy=-0x0100, pads=[0, 0], dmg=[(30, DMG_HIT, 10), (30, DMG_HIT, 10)], poke={"ph_kb": 40}),
            ground(hb, state=GR, vx=0x0200, vy=-0x0100, pads=[0], dmg=[(100, DMG_HIT, 10)], poke={"ph_kb": 40}),
            sky(state=GR, vx=0x0100, vy=0x0100, pads=[0], dmg=[(30, DMG_HAZARD, 10)], poke={"ph_kb": 40})]
    play(normal, runs)
    hit, kill, hazard = runs
    s0, s1 = hit.steps
    assert s0.dres == HIT and (s0.pre_state, s0.pre_vx, s0.pre_vy, s0.pre_health, s0.pre_kb, s0.pre_flags & STANDING) == (GR, 0x0200, -0x0100, 70, 40, STANDING)
    assert s0.pre_inv > 0 and s0.pre_flags == STANDING | 0x08, s0
    assert s0.state == GR and s0.kb == 39 and s0.vx == 0x0200 and s0.vy == -0x0100
    assert s1.dres == NONE and s1.pre_health == 70 and s1.state == GR and s1.kb == 38
    k = kill.steps[0]
    assert k.dres == KILLED and k.pre_state == D and k.pre_health == 0
    h = hazard.steps[0]
    assert h.dres == HIT and h.pre_state == GR and h.pre_kb == 40 and (h.pre_vx, h.pre_vy) == (0x0100, 0x0100)

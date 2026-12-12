"""Task 10.1 part B: the weapon runtime state (engine/src/weapon.c; R23.2, R23.3, R23.8, R23.9, R23.13 to R23.17, R23.20 to R23.23, R23.27 to R23.33, R23.41; design 5.5).
The ROM is the combat test ROM of games/combat_probe (`nesbuild build games/combat_probe --combat-probe`): the view-only ROM plus weapon.c in code bank 0 and the probe of
engine/src/combat_probe.c. The Lua script of this file plays *steps*: for each step it writes values into the ROM's RAM, asks the probe for one operation (new game, pickup, SELECT,
aim, attack press, one frame of the timers) and records the weapon state and the cycles of the routine after it. The expected values come from the requirements:
  - the Weapons of games/combat_probe/config/weapons.yaml (the table order is R23.16 and part A: Main_Weapons by name, Special_Items in file order, Temporary_Weapons by name);
  - the aim table of R23.8, the pickup rules of R23.28, the timeline of R23.10 and R23.11, the invariants R23.20, R23.21, R23.23 and R23.33;
  - `Model`, a Python model written from those requirements that does not read the ROM, for the seeded random sequences.
Part B has no projectiles: the number of active projectiles is the probe's stand-in (cp_proj). Part C (the Player projectiles, engine/src/proj.s) adds the second half of this file;
parts D and E add theirs."""
from __future__ import annotations
import random
from dataclasses import dataclass, field
from pathlib import Path
import pytest
import yaml
from harness import load_symbols, run_rom
from nesbuild.build import build_project

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "combat_probe"
emulator = pytest.mark.emulator
# Controller bits (physics.h)
RIGHT, LEFT, DOWN, UP, START, SELECT, B, A = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80
# wpn_try_fire results, Aim_Directions, Swing phases (weapon.h)
NONE, SHOT, SWING, WARNING, UTILITY = 0, 1, 2, 3, 4
FORWARD, UP_FORWARD, UP_AIM, DOWN_FORWARD = 0, 1, 2, 3
IDLE, STARTUP, ACTIVE, RECOVERY = 0, 1, 2, 3
# Player_State values and flags (physics.h)
GROUNDED, CRAWLING, CLIMBING = 0, 2, 3
FACING_LEFT, ATTACKING = 0x02, 0x04
NO_TEMP = 0xFF
FPS = 60

# ------------------------------------------------------------------------------------------------ the Weapons of the project (from its config, not from the ROM)
CFG = yaml.safe_load((PROJECT / "config" / "weapons.yaml").read_text())
ABIL = {a["name"]: a["id"] for a in yaml.safe_load((PROJECT / "config" / "abilities.yaml").read_text())["abilities"]}


def spec(w, ability=None, ammo_max=0, ammo_start=0, utility=False):
    return {"kind": "utility" if utility else w["kind"], "interval": w.get("fire_interval", 15) if not utility else 0, "maxproj": w.get("max_projectiles", 0),
            "startup": w.get("startup_frames", 2), "active": w.get("active_frames", 6), "recovery": w.get("recovery_frames", 8),
            "ability": ability, "ammo_max": ammo_max, "ammo_start": ammo_start, "name": w.get("name")}


MAINS = [spec(w) for w in sorted(CFG["main_weapons"], key=lambda w: w["name"])]
SPECIALS = []
for _s in CFG["special_items"]:
    _w = dict(_s.get("weapon", {}), name=_s["name"])
    SPECIALS.append(spec(_w, ABIL[_s["ability"]], _s.get("item_ammo_max", 0), _s.get("item_ammo_start", 0), utility=_s.get("action") == "utility"))
WROWS = MAINS + SPECIALS
TEMPS = []
for _t in sorted(CFG["temporary_weapons"], key=lambda w: w["name"]):
    _d = spec(_t)
    _d.update(timed="seconds" in _t, max=_t["max"])
    TEMPS.append(_d)
N = len(WROWS)


def wid(name):
    for i, w in enumerate(WROWS):
        if w["name"] == name:
            return i
    for i, t in enumerate(TEMPS):
        if t["name"] == name:
            return N + i
    raise KeyError(name)


def tid(name):
    return wid(name) - N


PISTOL, SWORD, DYNAMITE, PICKAXE, LASSO, FLARE = (wid(n) for n in ("pistol", "sword", "dynamite_blast", "pickaxe", "lasso", "flare"))
BUCKSHOT, RAPID, SPEAR = tid("buckshot"), tid("rapid_fire"), tid("spear")
SPECIAL_ROWS = [DYNAMITE, PICKAXE, LASSO, FLARE]       # cycle positions 1 to 4 (file order, R23.16)
AB_DYNAMITE, AB_PICKAXE, AB_LASSO, AB_FLARE = (ABIL[n] for n in ("Dynamite", "Pickaxe_Skill", "Lasso", "Torch"))


def row_of(wid_):
    return WROWS[wid_] if wid_ < N else TEMPS[wid_ - N]


# ------------------------------------------------------------------------------------------------ the step player (Lua)
STATE = [("wpn_main", 0, 1), ("wpn_sel", 0, 1), ("wpn_tmp_type", 0, 1), ("wpn_tmp_val", 0, 2), ("wpn_ammo", 0, 6), ("wpn_since_shot", 0, 1),
         ("wpn_swing_phase", 0, 1), ("wpn_swing_timer", 0, 1), ("wpn_warn", 0, 1), ("wpn_fire_id", 0, 1), ("cp_aim", 0, 1), ("ph_flags", 0, 1),
         ("ability_mask", 0, 2), ("cp_r", 0, 1), ("cp_sel", 0, 1),
         ("proj_kind", 0, 4), ("proj_age", 0, 4), ("proj_xlo", 0, 4), ("proj_xhi", 0, 4), ("proj_ylo", 0, 4), ("proj_yhi", 0, 4), ("proj_vx", 0, 4), ("proj_vy", 0, 4),
         ("proj_owner", 0, 4), ("cp_n", 0, 1),
         ("enemy_state", 0, 5), ("enemy_flags", 0, 5), ("enemy_health", 0, 5), ("enemy_hit", 0, 5), ("enemy_astate", 0, 40), ("enemy_xl", 0, 5), ("enemy_xyhi", 0, 5), ("enemy_yl", 0, 5),
         ("enemy_xf", 0, 5), ("__deflect", 0, 5), ("__src", 0, 10), ("__sfx", 0, 2),
         ("proj_head", 0, 8), ("proj_tgt", 0, 4), ("oam_buf", 0, 256), ("bank_r7", 0, 1), ("ph_health", 0, 1), ("ph_state", 0, 1), ("ph_inv", 0, 1), ("ph_vx", 0, 2), ("ph_kb", 0, 1)]
LUA = r"""
local t0, cyc, armed, nmi = 0, 0, false, false
-- The feedback of the damage function (combat.s) that has no RAM of its own: the deflected hits per target (pj_b is the target at deflect_done), the Hit_Source of the last reaction per
-- target (cb_srcx at apply_hit_reaction), and the effect requests written to audio_sfx_req (the count and the last value; the NMI's own write of 0 is not counted).
local deflects, srcs, sfx_n, sfx_last = {0, 0, 0, 0, 0}, {0, 0, 0, 0, 0}, 0, 0
on_exec("deflect_done", function() local t = rd8("pj_b") + 1; deflects[t] = deflects[t] + 1 end)
on_exec("apply_hit_reaction", function() srcs[rd8("pj_b") + 1] = rd16("cb_srcx") end)
emu.addMemoryCallback(function(a, v) if v ~= 0 then sfx_n = sfx_n + 1; sfx_last = v end end, emu.callbackType.write, sym("audio_sfx_req"))
local k = 0
local out = {}
-- A call with an NMI inside is not timed (cycles 0); the cycles of a split IRQ inside it (entry 7, the handler, rti 6) are taken out, as in test_world.py.
local irq_t0, irq_sum = 0, 0
on_exec("nmi", function() nmi = true end)
on_exec("irq", function() irq_t0 = cycles() end)
on_exec("irq_exit", function() irq_sum = irq_sum + (cycles() - irq_t0) + 13 end)
for _, name in ipairs(ENTRIES) do
  on_exec(name, function() if not armed then nmi = false; irq_sum = 0; t0 = cycles(); armed = true end end)
end
local function put(s)
  if s[1] == "__reset" then deflects[s[2] + 1] = 0; srcs[s[2] + 1] = 0; return end      -- a new target: no deflected hit and no Hit_Source yet
  local a = sym(s[1]) + s[2]
  local v, n = s[3], s[4]
  v = v % (1 << (8 * n))
  if s[1] == "enemy_table" then            -- the Enemy rows are in the PRG ROM of the fixed bank: the script patches the ROM image (ENEMY_TABLE_PRG: the file offset of the table in the PRG)
    for i = 0, n - 1 do emu.write(ENEMY_TABLE_PRG + s[2] + i, v % 256, emu.memType.nesPrgRom); v = v // 256 end
    return
  end
  for i = 0, n - 1 do emu.write(a + i, v % 256, emu.memType.nesMemory); v = v // 256 end
end
at_frame(2, function() wr8("viewer_probe", 4) end)
on_exec("cp_before", function()
  if k >= #STEPS then return end
  local s = STEPS[k + 1]
  for _, w in ipairs(s.w) do put(w) end
  wr8("cp_a", s.a)
  wr8("cp_b", s.b)
  wr8("cp_op", s.op)
  cyc = 0
  armed = false
end)
on_exec("cp_after", function()
  if k >= #STEPS then return end
  local rec = {}
  for _, r in ipairs(READS) do
    if r[1] == "__deflect" then
      for i = 1, 5 do rec[#rec + 1] = string.format("%02x", deflects[i]) end
    elseif r[1] == "__src" then
      for i = 1, 5 do rec[#rec + 1] = string.format("%02x%02x", srcs[i] % 256, srcs[i] // 256) end
    elseif r[1] == "__sfx" then
      rec[#rec + 1] = string.format("%02x%02x", sfx_n % 256, sfx_last)
    else
      local a = sym(r[1]) + r[2]
      for i = 0, r[3] - 1 do rec[#rec + 1] = string.format("%02x", emu.read(a + i, emu.memType.nesMemory)) end
    end
  end
  if armed then cyc = nmi and 0 or (cycles() - t0 - irq_sum) end
  rec[#rec + 1] = string.format("%04x", cyc)
  out[#out + 1] = table.concat(rec)
  k = k + 1
  if k == #STEPS then
    info("records", table.concat(out, ","))
    info("steps", k)
    expect_eq("steps played", k, #STEPS)
    finish()
  end
end)
"""
ENTRIES = ["_wpn_new_game", "_wpn_death", "_wpn_pickup_temp", "_wpn_pickup_special", "_wpn_select", "_wpn_aim", "_wpn_try_fire", "_wpn_frame", "_ability_grant", "_wpn_seconds",
           "_ability_has", "_wpn_timed", "_proj_init", "_proj_spawn", "_proj_update", "_proj_count", "_apply_player_damage_to_target", "_swing_step", "_proj_hit_targets",
           "_combat_frame", "_proj_draw", "_enemy_frame", "_enemy_walk"]


@dataclass
class Step:
    op: int
    a: int = 0
    b: int = 0
    w: list = field(default_factory=list)       # writes: (symbol, offset, value, bytes)


def lua_steps(steps, table_prg=0):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",{o},{c}}}' for n, o, c in STATE) + "}"
    ents = "{" + ",".join(f'"{e}"' for e in ENTRIES) + "}"
    return f"ENEMY_TABLE_PRG = {table_prg}\n" + "STEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + reads + "\nENTRIES = " + ents + "\n" + LUA


def parse(text):
    size = sum(c for _, _, c in STATE)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row, at = {}, 0
        for name, off, count in STATE:
            raw = data[at:at + count]
            row[name] = list(raw) if (name in ("wpn_ammo", "ability_mask", "oam_buf") or name.startswith(("proj_", "enemy_", "__"))) else int.from_bytes(raw, "little")
            at += count
        # The targets of the 10.1 tests, as the pool Enemies show them (combat.h): flags as the stand-in's TF_* bits, the on-hit calls (astate byte 0 of the test Archetype), the deflected hits
        # and the Hit_Source of the last reaction (the Lua hooks).
        row["tgt_flags"] = [(TF_ACTIVE if 2 <= st >> 5 <= 4 else 0) | (TF_DEAD if st >> 5 == 5 else 0) | (TF_SWUNG if fl & 4 else 0) | (TF_BOSS if fl & 0x10 else 0)
                            for st, fl in zip(row["enemy_state"], row["enemy_flags"])]
        row["tgt_health"] = row["enemy_health"]
        row["tgt_react"] = [row["enemy_astate"][8 * k] for k in range(5)]
        row["tgt_deflect"] = row["__deflect"]
        row["tgt_srclo"] = [row["__src"][2 * k] for k in range(5)]
        row["tgt_srchi"] = [row["__src"][2 * k + 1] for k in range(5)]
        row["sfx_count"], row["sfx_last"] = row["__sfx"]
        row["slots"] = [{"kind": row["proj_kind"][i], "age": row["proj_age"][i], "x": row["proj_xlo"][i] | row["proj_xhi"][i] << 8, "y": row["proj_ylo"][i] | row["proj_yhi"][i] << 8,
                         "vx": row["proj_vx"][i] - 256 * (row["proj_vx"][i] >> 7), "vy": row["proj_vy"][i] - 256 * (row["proj_vy"][i] >> 7), "owner": row["proj_owner"][i]}
                        for i in range(4)]
        row["tmp_timed"] = row["wpn_tmp_val"] >> 15             # weapon.s keeps the time-limit mark in bit 15 and the count in bits 0 to 14
        row["wpn_tmp_val"] &= 0x7FFF
        row["cycles"] = int(rec[2 * size:], 16)
        out.append(row)
    return out


class Built:
    def __init__(self, root: Path, project: Path = PROJECT):
        assert build_project(project, root / "build", combat=True) == 0
        out = root / "build" / f"{project.name}-combat"
        self.rom = out / "combat_probe-combat.nes"
        self.sym = load_symbols(out / "combat_probe-combat.lbl")
        header = self.rom.read_bytes()[:16]
        self.table_prg = (header[4] * 2 - 2) * 8192 + (self.sym["enemy_table"] - 0xC000)     # the PRG offset of enemy_table (fixed bank $C000 to $DFFF, the second last 8 KB bank)
        self.out = out


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    return Built(tmp_path_factory.mktemp("combat"))
@pytest.fixture(scope="module")
def built5(tmp_path_factory):
    """The probe with Max_Active_Enemies 5 explicitly: the tests that use five targets on purpose (the default pool is 4 since decision 40, R29.1; the combat loops run over the pool)."""
    return built_with_pool(tmp_path_factory.mktemp("combat5"), 5)
def built_with_pool(root: Path, n: int) -> Built:
    """The combat probe built with an explicit Max_Active_Enemies = n (a copy of games/combat_probe whose physics.yaml sets it): for a test that needs a pool of more
    (or other) entries than the default, 4 since decision 40 (R29.1)."""
    project = root / "combat_probe"
    shutil.copytree(PROJECT, project)
    with (project / "config" / "physics.yaml").open("a") as f:
        f.write(f"\nmax_active_enemies: {n}\n")
    return Built(root, project)


def play(b, steps, timeout_s=200):
    result = run_rom(b.rom, b.sym, lua_steps(steps, b.table_prg), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])


# ------------------------------------------------------------------------------------------------ building blocks of a script
OP_NEW, OP_DEATH, OP_TEMP, OP_SPECIAL, OP_SELECT, OP_AIM, OP_FIRE, OP_FRAME, OP_GRANT, OP_SECONDS, OP_PLAY, OP_HAS, OP_TIMED = range(1, 14)


class Script:
    """A list of steps; each method returns the index of the step it adds, so a test can look at the record of that step."""

    def __init__(self, main=PISTOL, grants=(), state=GROUNDED):
        self.steps: list[Step] = []
        self.add(OP_NEW, main, w=[("ph_state", 0, state, 1), ("ph_flags", 0, 0, 1), ("ability_mask", 0, 0, 2)])
        for g in grants:
            self.grant(g)

    def add(self, op, a=0, b=0, w=()):
        self.steps.append(Step(op, a, b, list(w)))
        return len(self.steps) - 1

    def grant(self, ability):
        return self.add(OP_GRANT, ability)

    def temp(self, name, amount):
        return self.add(OP_TEMP, tid(name), amount)

    def special(self, row):
        return self.add(OP_SPECIAL, row)

    def select(self):
        return self.add(OP_SELECT)

    def aim(self, pad):
        return self.add(OP_AIM, pad)

    def fire(self, pad=0, w=()):
        return self.add(OP_FIRE, pad, w=w)

    def frames(self, n):
        return [self.add(OP_FRAME) for _ in range(n)]

    def play(self, pad=0, press=True, select=False, w=()):
        """One frame: wpn_frame, then SELECT and the attack press as asked."""
        return self.add(OP_PLAY, pad, (1 if press else 0) | (2 if select else 0), w=w)

    def death(self):
        return self.add(OP_DEATH)

    def seconds(self):
        return self.add(OP_SECONDS)

    def set_state(self, state):
        return self.add(0, w=[("ph_state", 0, state, 1)])

    def set_proj(self, wid_, n):
        return self.add(0, w=[("cp_proj", wid_, n, 1)])


def ceil_div(a, b):
    return -(-a // b)


# ------------------------------------------------------------------------------------------------ R23.8: the aim table
AIM_TABLE = {0: FORWARD, RIGHT: FORWARD, LEFT: FORWARD, DOWN: FORWARD,                       # "left or right alone, or no direction, or down alone: forward"
             UP: UP_AIM, UP | RIGHT: UP_FORWARD, UP | LEFT: UP_FORWARD,                      # "up alone: up"; "up and left or right: up-forward"
             DOWN | RIGHT: DOWN_FORWARD, DOWN | LEFT: DOWN_FORWARD}                          # "down and left or right: down-forward"


@emulator
def test_all_aim_directions_and_the_facing(built):
    s = Script()
    idx = [(pad, s.aim(pad)) for pad in AIM_TABLE]
    # the facing is first updated to the held horizontal side, and kept when no side is held
    f_left, f_right = s.aim(LEFT), s.aim(RIGHT)
    s.aim(LEFT)
    f_keep_after_left = s.aim(UP)
    f_both = s.aim(LEFT | RIGHT)
    recs = play(built, s.steps)
    for pad, i in idx:
        assert recs[i]["cp_r"] == AIM_TABLE[pad], hex(pad)
    assert recs[f_left]["ph_flags"] & FACING_LEFT
    assert not recs[f_right]["ph_flags"] & FACING_LEFT
    assert recs[f_keep_after_left]["ph_flags"] & FACING_LEFT                 # up alone does not change the facing
    assert recs[f_both]["ph_flags"] & FACING_LEFT                            # both sides held: no side, the facing stays


@emulator
def test_a_ranged_weapon_fires_in_each_aim_direction(built):
    """The press with the pistol records the Aim_Direction for the projectile code (R23.2, R23.8)."""
    s = Script()
    idx = []
    for pad, want in AIM_TABLE.items():
        s.frames(15)                                # the fire interval of the pistol
        idx.append((pad, want, s.fire(pad)))
    recs = play(built, s.steps)
    for pad, want, i in idx:
        assert recs[i]["cp_r"] == SHOT and recs[i]["cp_aim"] == want and recs[i]["wpn_fire_id"] == PISTOL, hex(pad)


@emulator
def test_no_aim_direction_is_straight_down_for_any_buttons(built):
    """R23.21 side: whatever the buttons, the aim is one of the four, and down-forward needs exactly one horizontal side held (never straight down)."""
    s = Script()
    idx = [(pad, s.aim(pad)) for pad in range(256)]
    recs = play(built, s.steps)
    for pad, i in idx:
        aim = recs[i]["cp_r"]
        assert aim in (FORWARD, UP_FORWARD, UP_AIM, DOWN_FORWARD), hex(pad)
        sides = (pad & RIGHT != 0) != (pad & LEFT != 0)
        if aim == DOWN_FORWARD:
            assert sides and pad & DOWN and not pad & UP, hex(pad)
        if aim == UP_FORWARD:
            assert sides and pad & UP
        if pad & (UP | DOWN) == DOWN and not sides:
            assert aim == FORWARD, hex(pad)
        if pad & (UP | DOWN) == UP:
            assert aim == (UP_FORWARD if sides else UP_AIM), hex(pad)


@emulator
def test_a_crawling_player_fires_forward_only_and_a_melee_press_is_ignored(built):
    s = Script(grants=[AB_PICKAXE], state=CRAWLING)
    s.frames(15)
    up = s.fire(UP | RIGHT)
    s.frames(15)
    down = s.fire(DOWN | LEFT)
    s.set_state(GROUNDED)
    sel = s.select()                                                # dynamite is not held and skipped: the pickaxe is cycle position 2
    s.set_state(CRAWLING)
    melee = s.fire()
    recs = play(built, s.steps)
    assert recs[up]["cp_r"] == SHOT and recs[up]["cp_aim"] == FORWARD
    assert recs[down]["cp_r"] == SHOT and recs[down]["cp_aim"] == FORWARD and recs[down]["ph_flags"] & FACING_LEFT       # the facing is updated first
    assert recs[sel]["wpn_sel"] == SPECIAL_ROWS.index(PICKAXE) + 1
    assert recs[melee]["cp_r"] == NONE and recs[melee]["wpn_swing_phase"] == IDLE


@emulator
def test_climbing_ignores_the_attack_press(built):
    s = Script(state=CLIMBING)
    i = s.fire(RIGHT)
    s.set_state(GROUNDED)
    j = s.fire(RIGHT)
    recs = play(built, s.steps)
    assert recs[i]["cp_r"] == NONE and recs[i]["wpn_since_shot"] == 255
    assert recs[j]["cp_r"] == SHOT


# ------------------------------------------------------------------------------------------------ R23.3, R23.23: the fire interval and the maximum
@emulator
def test_the_fire_interval_holds_between_shots_of_the_pistol(built):
    """Pressing on every frame: a shot at frame 0, the next at frame 15, then 30 (interval 15, R23.1 default; R23.23)."""
    s = Script()
    idx = [s.play() for _ in range(46)]
    recs = play(built, s.steps)
    shots = [n for n, i in enumerate(idx) if recs[i]["cp_r"] == SHOT]
    assert shots == [0, 15, 30, 45]


@emulator
def test_one_fire_timer_is_shared_so_select_does_not_fire_sooner(built):
    """R23.3: a shot of the pistol, SELECT to the flare (interval 20): the flare waits until 20 frames after the pistol's shot, not 20 after the SELECT."""
    assert WROWS[FLARE]["interval"] == 20 and WROWS[PISTOL]["interval"] == 15
    s = Script(grants=[AB_FLARE])
    first = s.fire()
    # dynamite and the others are not held: one SELECT reaches the flare (cycle position 4)
    sel = s.add(OP_PLAY, 0, 2)                      # frame 1: SELECT only
    idx = [s.play() for _ in range(25)]             # frames 2 to 26: presses on every frame
    recs = play(built, s.steps)
    assert recs[first]["cp_r"] == SHOT
    assert recs[sel]["wpn_sel"] == SPECIAL_ROWS.index(FLARE) + 1
    shots = [n + 2 for n, i in enumerate(idx) if recs[i]["cp_r"] == SHOT]        # frames after the first shot, which was frame 0
    assert shots == [20]
    assert recs[idx[18]]["wpn_fire_id"] == FLARE                                 # the shot at frame 20 is the flare's


@emulator
def test_a_shorter_interval_weapon_waits_for_its_own_interval(built):
    """The timer is checked against the Weapon being fired: the temporary rapid_fire (interval 6) after a flare shot waits for 6 frames, not 20."""
    s = Script(grants=[AB_FLARE])
    s.select()
    shot = s.fire()                                  # the flare
    s.temp("rapid_fire", 5)                          # the pickup equips the Temporary_Weapon
    idx = [s.play() for _ in range(8)]
    recs = play(built, s.steps)
    assert recs[shot]["cp_r"] == SHOT and recs[shot]["wpn_fire_id"] == FLARE
    shots = [n + 1 for n, i in enumerate(idx) if recs[i]["cp_r"] == SHOT]
    assert shots == [6]


@emulator
def test_the_maximum_projectiles_gate_the_press_and_spend_no_ammo(built):
    s = Script(grants=[AB_DYNAMITE])
    s.select()
    s.frames(15)
    s.set_proj(DYNAMITE, 1)                          # max_projectiles 1: one is flying
    blocked = s.fire()
    s.set_proj(DYNAMITE, 0)
    fired = s.fire()
    recs = play(built, s.steps)
    start = WROWS[DYNAMITE]["ammo_start"]
    assert recs[blocked]["cp_r"] == NONE and recs[blocked]["wpn_ammo"][0] == start
    assert recs[fired]["cp_r"] == SHOT and recs[fired]["wpn_ammo"][0] == start - 1


@emulator
def test_the_pistol_is_gated_at_three_projectiles(built):
    s = Script()
    s.frames(15)
    states = []
    for n in range(5):
        s.set_proj(PISTOL, n)
        states.append(s.fire())
        s.frames(15)
    recs = play(built, s.steps)
    assert [recs[i]["cp_r"] for i in states] == [SHOT, SHOT, SHOT, NONE, NONE]


# ------------------------------------------------------------------------------------------------ R23.15, R23.28, R23.29: the Temporary_Weapon
@emulator
def test_a_use_limit_counts_down_and_the_main_weapon_returns_at_zero(built):
    s = Script()
    pick = s.temp("buckshot", 3)
    shots = []
    for _ in range(4):
        s.frames(15)
        shots.append(s.fire())
    recs = play(built, s.steps)
    assert recs[pick]["wpn_tmp_type"] == BUCKSHOT and recs[pick]["wpn_tmp_val"] == 3
    assert [recs[i]["wpn_tmp_val"] for i in shots[:2]] == [2, 1]
    assert [recs[i]["wpn_fire_id"] for i in shots] == [N + BUCKSHOT] * 3 + [PISTOL]
    assert recs[shots[2]]["wpn_tmp_type"] == NO_TEMP                  # the last use is spent: removed at once, the Main_Weapon equipped again
    assert recs[shots[3]]["wpn_tmp_type"] == NO_TEMP and recs[shots[3]]["cp_r"] == SHOT


@emulator
def test_a_time_limit_shows_whole_seconds_rounded_up_and_stops_the_weapon_at_zero(built):
    s = Script()
    s.temp("rapid_fire", 2)                           # 120 frames
    marks = {}
    marks[0] = s.seconds()
    for n in range(1, 122):
        s.add(OP_FRAME)
        if n in (1, 59, 60, 61, 119, 120, 121):
            marks[n] = s.seconds()
    recs = play(built, s.steps)
    for n, i in marks.items():
        remaining = max(0, 2 * FPS - n)
        assert recs[i]["cp_r"] == ceil_div(remaining, FPS), n
    assert recs[marks[119]]["wpn_tmp_type"] == RAPID and recs[marks[120]]["wpn_tmp_type"] == NO_TEMP       # R23.29: gone when the time reaches 0
    assert recs[marks[60]]["wpn_tmp_val"] == 60


@emulator
def test_the_time_runs_while_a_special_item_is_selected_and_only_in_wpn_frame(built):
    s = Script(grants=[AB_DYNAMITE])
    s.temp("rapid_fire", 3)
    held = s.select()                                 # the Temporary_Weapon is stop 0: the first SELECT goes to the dynamite
    before = s.add(0)                                 # a step with no operation: no frame passes, the time does not move (R23.30)
    s.frames(10)
    after = s.add(0)
    final = s.add(OP_FRAME)
    recs = play(built, s.steps)
    assert recs[held]["wpn_sel"] == 1 and recs[held]["wpn_tmp_val"] == 3 * FPS
    assert recs[before]["wpn_tmp_val"] == 3 * FPS
    assert recs[after]["wpn_tmp_val"] == 3 * FPS - 10 and recs[final]["wpn_tmp_val"] == 3 * FPS - 11


@emulator
def test_the_same_pickup_adds_and_a_different_one_replaces(built):
    s = Script()
    a = s.temp("buckshot", 10)
    b = s.temp("buckshot", 10)
    c = s.temp("buckshot", 20)                        # 10 + 10 + 20 = 40, capped at the maximum 30
    d = s.temp("buckshot", 99)                        # an amount above the maximum: capped as well
    e = s.temp("rapid_fire", 5)                       # a different type replaces: 5 seconds
    e_timed = s.add(OP_TIMED)
    s.frames(30)
    f = s.temp("rapid_fire", 5)                       # the same type adds in seconds: 270 + 300 frames
    g = s.temp("rapid_fire", 60)                      # capped at 60 seconds
    h = s.temp("spear", 4)                            # replaces again; a use limit
    h_timed = s.add(OP_TIMED)
    i = s.temp("buckshot", 1)
    recs = play(built, s.steps)
    mx = TEMPS[BUCKSHOT]["max"]
    assert (recs[a]["wpn_tmp_val"], recs[b]["wpn_tmp_val"]) == (10, 20)
    assert recs[c]["wpn_tmp_val"] == mx and recs[d]["wpn_tmp_val"] == mx
    assert recs[e]["wpn_tmp_type"] == RAPID and recs[e]["wpn_tmp_val"] == 5 * FPS and recs[e_timed]["cp_r"] == 1
    assert recs[f]["wpn_tmp_val"] == 5 * FPS - 30 + 5 * FPS
    assert recs[g]["wpn_tmp_val"] == TEMPS[RAPID]["max"] * FPS
    assert recs[h]["wpn_tmp_type"] == SPEAR and recs[h]["wpn_tmp_val"] == 4 and recs[h_timed]["cp_r"] == 0
    assert recs[i]["wpn_tmp_type"] == BUCKSHOT and recs[i]["wpn_tmp_val"] == 1


@emulator
def test_a_pickup_equips_the_temporary_weapon_while_a_special_item_is_selected(built):
    s = Script(grants=[AB_DYNAMITE])
    sel = s.select()
    pick = s.temp("buckshot", 5)
    s.frames(15)
    shot = s.fire()
    recs = play(built, s.steps)
    assert recs[sel]["wpn_sel"] == 1
    assert recs[pick]["wpn_sel"] == 0                                # R23.41
    assert recs[shot]["wpn_fire_id"] == N + BUCKSHOT and recs[shot]["wpn_ammo"][0] == WROWS[DYNAMITE]["ammo_start"]


@emulator
def test_a_melee_temporary_weapon_spends_uses_and_returns_the_main_weapon(built):
    s = Script()
    s.temp("spear", 2)
    first = s.fire()
    s.frames(10)                                       # startup 0, active 3, recovery 2: the Swing ends after 5 frames
    second = s.fire()
    s.frames(10)
    third = s.fire()
    recs = play(built, s.steps)
    assert [recs[i]["cp_r"] for i in (first, second, third)] == [SWING, SWING, SHOT]       # the third press uses the pistol, the Main_Weapon
    assert [recs[i]["wpn_fire_id"] for i in (first, second, third)] == [N + SPEAR, N + SPEAR, PISTOL]
    assert recs[first]["wpn_tmp_val"] == 1 and recs[second]["wpn_tmp_type"] == NO_TEMP


# ------------------------------------------------------------------------------------------------ R23.31, R23.32: death, New Game, Continue, pickup
@emulator
def test_death_clears_the_temporary_weapon_and_keeps_the_special_items(built):
    s = Script(grants=[AB_DYNAMITE])
    s.special(DYNAMITE)
    s.select()
    s.frames(15)
    s.fire()                                          # 3 -> 2
    s.temp("buckshot", 5)
    dead = s.death()
    s.select()
    new = s.add(OP_NEW, PISTOL)
    recs = play(built, s.steps)
    start = WROWS[DYNAMITE]["ammo_start"]
    assert recs[dead]["wpn_tmp_type"] == NO_TEMP and recs[dead]["wpn_tmp_val"] == 0
    assert recs[dead]["wpn_ammo"][0] == start - 1                    # the Item_Ammo stays (R23.31)
    assert recs[dead]["ability_mask"] == recs[dead - 1]["ability_mask"]
    assert recs[new]["wpn_ammo"][0] == start and recs[new]["wpn_tmp_type"] == NO_TEMP and recs[new]["wpn_sel"] == 0       # Continue and New Game: the start value


@emulator
def test_collecting_a_special_item_sets_its_item_ammo_to_the_start_value(built):
    s = Script(grants=[AB_DYNAMITE, AB_PICKAXE])
    s.add(0, w=[("wpn_ammo", 0, 0, 1), ("wpn_ammo", 1, 0, 1)])
    a = s.special(DYNAMITE)
    b = s.special(PICKAXE)
    c = s.special(PISTOL)                             # not a Special_Item: nothing changes
    recs = play(built, s.steps)
    assert recs[a]["wpn_ammo"][:2] == [WROWS[DYNAMITE]["ammo_start"], 0]
    assert recs[b]["wpn_ammo"][:2] == [WROWS[DYNAMITE]["ammo_start"], WROWS[PICKAXE]["ammo_start"]]
    assert recs[c]["wpn_ammo"] == recs[b]["wpn_ammo"]


@emulator
def test_new_game_starts_with_the_main_weapon_and_the_chosen_row(built):
    s = Script(main=SWORD)
    s.add(0, w=[("wpn_tmp_type", 0, 1, 1)])
    new = s.add(OP_NEW, SWORD)
    swing = s.fire()
    recs = play(built, s.steps)
    r = recs[new]
    assert (r["wpn_main"], r["wpn_sel"], r["wpn_tmp_type"], r["wpn_since_shot"], r["wpn_swing_phase"]) == (SWORD, 0, NO_TEMP, 255, IDLE)
    assert r["wpn_ammo"] == [WROWS[w]["ammo_start"] for w in SPECIAL_ROWS] + [0, 0]
    assert recs[swing]["cp_r"] == SWING and recs[swing]["wpn_fire_id"] == SWORD


# ------------------------------------------------------------------------------------------------ R23.9, R23.16: the SELECT cycle
@emulator
def test_the_select_cycle_has_the_main_weapon_as_a_stop_and_skips_unheld_abilities(built):
    s = Script()
    none_held = s.select()                           # no Ability held: nothing in the cycle
    s.grant(AB_PICKAXE)
    s.grant(AB_FLARE)
    seq = [s.select() for _ in range(5)]
    pick = s.temp("buckshot", 4)                     # the Temporary_Weapon is the stop 0 now
    seq_temp = [s.select() for _ in range(3)]
    recs = play(built, s.steps)
    pos = lambda row: SPECIAL_ROWS.index(row) + 1
    assert recs[none_held]["cp_r"] == 0 and recs[none_held]["wpn_sel"] == 0
    assert [recs[i]["wpn_sel"] for i in seq] == [pos(PICKAXE), pos(FLARE), 0, pos(PICKAXE), pos(FLARE)]      # dynamite and lasso are not held (R23.9)
    assert [recs[i]["cp_r"] for i in seq] == [1] * 5
    assert recs[pick]["wpn_sel"] == 0 and recs[pick]["wpn_tmp_type"] == BUCKSHOT
    assert [recs[i]["wpn_sel"] for i in seq_temp] == [pos(PICKAXE), pos(FLARE), 0]


@emulator
def test_the_cycle_visits_every_held_special_item_in_file_order(built):
    s = Script(grants=[AB_DYNAMITE, AB_PICKAXE, AB_LASSO, AB_FLARE])
    seq = [s.select() for _ in range(6)]
    recs = play(built, s.steps)
    assert [recs[i]["wpn_sel"] for i in seq] == [1, 2, 3, 4, 0, 1]


@emulator
def test_select_is_ignored_while_a_swing_is_in_progress(built):
    s = Script(main=SWORD, grants=[AB_DYNAMITE])
    swing = s.fire()
    blocked = s.select()
    s.frames(2 + 6 + 8)                              # startup 2, active 6, recovery 8
    ok = s.select()
    recs = play(built, s.steps)
    assert recs[swing]["cp_r"] == SWING
    assert recs[blocked]["cp_r"] == 0 and recs[blocked]["wpn_sel"] == 0
    assert recs[ok]["cp_r"] == 1 and recs[ok]["wpn_sel"] == 1


@emulator
def test_a_utility_special_item_is_handed_back_with_no_state_change(built):
    s = Script(grants=[AB_LASSO])
    sel = s.select()
    s.frames(20)
    before = s.add(0)
    press = s.fire()
    recs = play(built, s.steps)
    assert recs[sel]["wpn_sel"] == SPECIAL_ROWS.index(LASSO) + 1
    assert recs[press]["cp_r"] == UTILITY
    keys = ("wpn_ammo", "wpn_tmp_type", "wpn_tmp_val", "wpn_since_shot", "wpn_swing_phase", "wpn_sel")
    assert all(recs[press][k] == recs[before][k] for k in keys)


# ------------------------------------------------------------------------------------------------ R23.13, R23.14, R23.20: the Ammo_Warning (P15)
@emulator
def test_an_empty_special_item_gives_the_warning_and_falls_back_with_no_state_change(built):
    s = Script(grants=[AB_DYNAMITE])
    s.select()
    for _ in range(WROWS[DYNAMITE]["ammo_start"]):
        s.frames(15)
        s.fire()
    s.frames(15)
    before = s.add(0)
    press = s.fire(RIGHT | UP)
    s.frames(15)
    next_press = s.fire()
    recs = play(built, s.steps)
    b, r = recs[before], recs[press]
    assert b["wpn_ammo"][0] == 0 and b["wpn_sel"] == 1
    assert r["cp_r"] == WARNING and r["wpn_sel"] == 0 and r["wpn_warn"] > 0
    for key in ("wpn_ammo", "wpn_tmp_type", "wpn_tmp_val", "wpn_swing_phase", "wpn_swing_timer", "wpn_since_shot", "wpn_fire_id"):
        assert r[key] == b[key], key                 # R23.20: ammo, Temporary_Weapon, Swing state and (here) the shot timer and shot are as before
    assert recs[next_press]["cp_r"] == SHOT and recs[next_press]["wpn_fire_id"] == PISTOL        # "the next attack press uses it" (R23.13)


@emulator
def test_the_warning_falls_back_to_the_temporary_weapon(built):
    s = Script(grants=[AB_DYNAMITE])
    s.select()
    for _ in range(WROWS[DYNAMITE]["ammo_start"]):
        s.frames(15)
        s.fire()
    s.frames(15)
    s.add(OP_TEMP, BUCKSHOT, 5)                       # the pickup equips the Temporary_Weapon; select the dynamite again
    s.select()
    press = s.fire()
    s.frames(15)
    nxt = s.fire()
    recs = play(built, s.steps)
    assert recs[press]["cp_r"] == WARNING and recs[press]["wpn_sel"] == 0 and recs[press]["wpn_tmp_val"] == 5
    assert recs[nxt]["wpn_fire_id"] == N + BUCKSHOT


@emulator
def test_a_warning_during_a_swing_is_ignored(built):
    s = Script(main=SWORD, grants=[AB_DYNAMITE])
    s.select()
    s.add(0, w=[("wpn_ammo", 0, 0, 1)])
    swing = s.add(0, w=[("wpn_swing_phase", 0, ACTIVE, 1), ("wpn_swing_timer", 0, 3, 1)])
    press = s.fire()
    recs = play(built, s.steps)
    assert recs[press]["cp_r"] == NONE and recs[press]["wpn_sel"] == 1 and recs[press]["wpn_warn"] == 0


@emulator
def test_the_warning_flash_runs_down(built):
    s = Script(grants=[AB_DYNAMITE])
    s.select()
    s.add(0, w=[("wpn_ammo", 0, 0, 1)])
    press = s.fire()
    marks = [s.add(OP_FRAME) for _ in range(40)]
    recs = play(built, s.steps)
    flash = recs[press]["wpn_warn"]
    assert flash > 0
    assert [recs[i]["wpn_warn"] for i in marks[:flash]] == list(range(flash - 1, -1, -1)) and recs[marks[-1]]["wpn_warn"] == 0


# ------------------------------------------------------------------------------------------------ R23.10, R23.11: the Swing
@emulator
@pytest.mark.parametrize("name,row", [("sword", SWORD), ("pickaxe", PICKAXE), ("spear", N + SPEAR)])
def test_a_swing_runs_startup_active_recovery_then_accepts_a_press(built, name, row):
    r_ = row_of(row)
    s_, a_, r_n = r_["startup"], r_["active"], r_["recovery"]
    s = Script(main=SWORD if name == "sword" else PISTOL, grants=[AB_PICKAXE] if name == "pickaxe" else ())
    if name == "pickaxe":
        s.select()                                   # cycle position 2
    if name == "spear":
        s.temp("spear", 9)
    start = s.fire()
    phases = [s.add(OP_FRAME) for _ in range(s_ + a_ + r_n + 1)]
    recs = play(built, s.steps)
    total = s_ + a_ + r_n
    assert recs[start]["cp_r"] == SWING and recs[start]["wpn_fire_id"] == row
    assert recs[start]["ph_flags"] & ATTACKING
    for n in range(0, total + 1):
        rec = recs[start] if n == 0 else recs[phases[n - 1]]
        want = STARTUP if n < s_ else ACTIVE if n < s_ + a_ else RECOVERY if n < total else IDLE
        assert rec["wpn_swing_phase"] == want, (name, n)
        assert bool(rec["ph_flags"] & ATTACKING) == (want != IDLE), (name, n)


@emulator
def test_no_new_swing_until_the_recovery_ends(built):
    s = Script(main=SWORD)
    total = WROWS[SWORD]["startup"] + WROWS[SWORD]["active"] + WROWS[SWORD]["recovery"]
    idx = [s.play() for _ in range(total + 2)]
    recs = play(built, s.steps)
    starts = [n for n, i in enumerate(idx) if recs[i]["cp_r"] == SWING]
    assert starts == [0, total]


@emulator
def test_a_swing_spends_one_item_ammo_and_a_ranged_shot_none_for_a_main_weapon(built):
    s = Script(grants=[AB_PICKAXE])
    s.select()                                       # cycle position 2
    first = s.fire()
    s.frames(12)
    second = s.fire()
    recs = play(built, s.steps)
    start = WROWS[PICKAXE]["ammo_start"]
    assert recs[first]["wpn_ammo"][1] == start - 1 and recs[second]["wpn_ammo"][1] == start - 2


@emulator
def test_a_main_weapon_and_a_timed_or_infinite_weapon_spend_no_use(built):
    s = Script(grants=[AB_FLARE])
    s.frames(15)
    main = s.fire()
    s.temp("rapid_fire", 10)
    s.frames(6)
    timed = s.fire()
    s.select()
    s.frames(20)
    infinite = s.fire()
    recs = play(built, s.steps)
    assert recs[main]["wpn_tmp_type"] == NO_TEMP
    assert recs[timed]["wpn_tmp_val"] == 10 * FPS - 6        # the time ran 6 frames; the shot cost nothing
    assert recs[infinite]["wpn_fire_id"] == FLARE and recs[infinite]["wpn_ammo"] == recs[timed]["wpn_ammo"]


# ------------------------------------------------------------------------------------------------ the Ability check
@emulator
def test_ability_has_follows_the_16_bit_mask(built):
    s = Script()
    probes = {}
    low = s.grant(200)                                 # an id above 15 sets nothing
    low2 = s.grant(16)
    for ability in range(16):
        probes[ability, "before"] = s.add(OP_HAS, ability)
        s.grant(ability)
        probes[ability, "after"] = s.add(OP_HAS, ability)
    beyond = [s.add(OP_HAS, a) for a in (16, 17, 200, 255)]
    recs = play(built, s.steps)
    assert recs[low]["ability_mask"] == [0, 0] and recs[low2]["ability_mask"] == [0, 0]
    for ability in range(16):
        assert recs[probes[ability, "before"]]["cp_r"] == 0 and recs[probes[ability, "after"]]["cp_r"] == 1, ability
    assert [recs[i]["cp_r"] for i in beyond] == [0, 0, 0, 0]
    assert recs[beyond[-1]]["ability_mask"] == [0xFF, 0xFF]


# ------------------------------------------------------------------------------------------------ a Model written from the requirements, and seeded random sequences
class Model:
    """R23.2, R23.3, R23.9, R23.13, R23.15 to R23.17, R23.20, R23.28, R23.29, R23.31, R23.41 for the Weapons of the probe project. Does not read the ROM."""

    def __init__(self, main=PISTOL):
        self.main, self.mask, self.state = main, 0, GROUNDED
        self.proj, self.last = {}, None             # the stand-in projectile counts and the last Weapon fired are not reset by a new game
        self.new_game()

    def new_game(self):
        self.sel, self.tmp, self.val, self.timed = 0, None, 0, False
        self.ammo = [WROWS[r]["ammo_start"] for r in SPECIAL_ROWS] + [0, 0]
        self.since, self.phase, self.timer, self.warn = 255, IDLE, 0, 0

    def has(self, ability):
        return bool(self.mask >> ability & 1)

    def equipped(self):
        if self.sel:
            return SPECIAL_ROWS[self.sel - 1]
        return N + self.tmp if self.tmp is not None else self.main

    def pickup_temp(self, t, amount):
        row = TEMPS[t]
        unit = FPS if row["timed"] else 1
        if self.tmp == t:
            self.val = min(self.val + amount * unit, row["max"] * unit)
        else:
            self.tmp, self.timed, self.val = t, row["timed"], min(amount, row["max"]) * unit
        self.sel = 0

    def select(self):
        if self.phase != IDLE:
            return 0
        for k in range(self.sel + 1, len(SPECIAL_ROWS) + 1):
            if self.has(WROWS[SPECIAL_ROWS[k - 1]]["ability"]):
                self.sel = k
                return 1
        if self.sel:
            self.sel = 0
            return 1
        return 0

    def spend(self):
        if self.sel:
            if WROWS[SPECIAL_ROWS[self.sel - 1]]["ammo_max"]:
                self.ammo[self.sel - 1] -= 1
        elif self.tmp is not None and not self.timed:
            self.val -= 1
            if self.val == 0:
                self.tmp = None

    def fire(self, pad):
        if self.state == CLIMBING or self.phase != IDLE:
            return NONE
        wid_ = self.equipped()
        row = row_of(wid_)
        if row["kind"] == "utility":
            return UTILITY
        if self.sel and row["ammo_max"] and self.ammo[self.sel - 1] == 0:
            self.sel, self.warn = 0, 30
            return WARNING
        if row["kind"] == "melee":
            if self.state == CRAWLING:
                return NONE
            self.phase = STARTUP if row["startup"] else ACTIVE
            self.timer = row["startup"] or row["active"]
            self.act, self.rec = row["active"], row["recovery"]
            self.last = wid_
            self.spend()
            return SWING
        if self.since < row["interval"] or self.proj.get(wid_, 0) >= row["maxproj"]:
            return NONE
        self.last = wid_
        self.since = 0
        self.spend()
        return SHOT

    def frame(self):
        self.since = min(255, self.since + 1)
        self.warn = max(0, self.warn - 1)
        if self.tmp is not None and self.timed:
            self.val -= 1
            if self.val == 0:
                self.tmp = None
        if self.phase != IDLE:
            self.timer -= 1
            if self.timer == 0:
                if self.phase == STARTUP:
                    self.phase, self.timer = ACTIVE, self.act
                elif self.phase == ACTIVE and self.rec:
                    self.phase, self.timer = RECOVERY, self.rec
                else:
                    self.phase = IDLE

    def death(self):
        self.tmp, self.val, self.timed, self.phase, self.timer = None, 0, False, IDLE, 0


def random_script(seed, length):
    """A seeded random sequence of operations, with the Model's expected state after each one (the step index -> a dict of the values to compare)."""
    rng = random.Random(seed)
    m = Model()
    s = Script()
    expect = {}
    for _ in range(length):
        kind = rng.choices(["play", "play", "play", "select", "temp", "special", "grant", "death", "new", "state", "proj"], [6, 6, 6, 3, 2, 1, 2, 1, 1, 1, 1])[0]
        if kind == "play":
            pad = rng.choice([0, RIGHT, LEFT, UP, DOWN, UP | RIGHT, DOWN | LEFT])
            press, sel = rng.random() < 0.6, rng.random() < 0.1
            i = s.play(pad, press, sel)
            m.frame()
            r_sel = m.select() if sel else 0
            r = m.fire(pad) if press else NONE
            expect[i] = {"cp_r": r, "cp_sel": r_sel}
        elif kind == "select":
            i = s.select()
            expect[i] = {"cp_r": m.select()}
        elif kind == "temp":
            t, amount = rng.randrange(len(TEMPS)), rng.randint(1, 12)
            i = s.add(OP_TEMP, t, amount)
            m.pickup_temp(t, amount)
            expect[i] = {}
        elif kind == "special":
            row = rng.choice(SPECIAL_ROWS)
            i = s.special(row)
            m.ammo[SPECIAL_ROWS.index(row)] = WROWS[row]["ammo_start"]
            expect[i] = {}
        elif kind == "grant":
            ability = rng.choice([AB_DYNAMITE, AB_PICKAXE, AB_LASSO, AB_FLARE])
            i = s.grant(ability)
            m.mask |= 1 << ability
            expect[i] = {}
        elif kind == "death":
            i = s.death()
            m.death()
            expect[i] = {}
        elif kind == "new":
            i = s.add(OP_NEW, PISTOL)
            m.new_game()
            expect[i] = {}
        elif kind == "state":
            st = rng.choice([GROUNDED, GROUNDED, CRAWLING, CLIMBING])
            i = s.set_state(st)
            m.state = st
            expect[i] = {}
        else:
            wid_, n = rng.choice([PISTOL, DYNAMITE, FLARE, N + BUCKSHOT, N + RAPID]), rng.randint(0, 5)
            i = s.set_proj(wid_, n)
            m.proj[wid_] = n
            expect[i] = {}
        expect[i].update(sel=m.sel, tmp=NO_TEMP if m.tmp is None else m.tmp, val=m.val, ammo=list(m.ammo), phase=m.phase, timer=m.timer, since=m.since, warn=m.warn, last=m.last)
    return s, expect


@emulator
@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_random_sequences_follow_the_model_and_keep_the_invariants(built, seed):
    s, expect = random_script(seed, 400)
    recs = play(built, s.steps)
    shots: list[tuple[int, int]] = []
    frame_no = 0
    for i, st in enumerate(s.steps):
        if st.op in (OP_FRAME, OP_PLAY):
            frame_no += 1
        e, r = expect.get(i), recs[i]
        if e is None:
            continue
        where = (seed, i)
        for key, name in (("cp_r", "cp_r"), ("cp_sel", "cp_sel")):
            if key in e:
                assert r[name] == e[key], (where, key)
        assert r["wpn_sel"] == e["sel"] and r["wpn_tmp_type"] == e["tmp"] and r["wpn_tmp_val"] == e["val"], where
        assert r["wpn_ammo"] == e["ammo"] and r["wpn_swing_phase"] == e["phase"] and r["wpn_swing_timer"] == e["timer"], where
        assert r["wpn_since_shot"] == e["since"] and r["wpn_warn"] == e["warn"], where
        # R23.33: never negative (a byte that wrapped would be above the maximum) and never above a maximum
        for k, row in enumerate(SPECIAL_ROWS):
            assert r["wpn_ammo"][k] <= max(WROWS[row]["ammo_max"], 0), where
        if r["wpn_tmp_type"] != NO_TEMP:
            row = TEMPS[r["wpn_tmp_type"]]
            assert 1 <= r["wpn_tmp_val"] <= row["max"] * (FPS if row["timed"] else 1), where
            assert r["tmp_timed"] == int(row["timed"]), where
        else:
            assert r["wpn_tmp_val"] == 0 and r["tmp_timed"] == 0, where
        if e["last"] is not None:
            assert r["wpn_fire_id"] == e["last"], where
        if st.op == OP_NEW:
            shots.clear()                           # a new game resets the fire timer
        if st.op in (OP_FIRE, OP_PLAY) and r["cp_r"] == SHOT:
            shots.append((frame_no, r["wpn_fire_id"]))
    # R23.23: the frames between two consecutive shots are at least the interval of the Weapon fired
    for (f0, _), (f1, w1) in zip(shots, shots[1:]):
        assert f1 - f0 >= row_of(w1)["interval"], (seed, f0, f1, w1)


@emulator
def test_p15_a_press_at_zero_item_ammo_changes_only_the_equipped_weapon(built):
    """R23.20 over many random states: every press with the dynamite selected at zero Item_Ammo leaves the Item_Ammo, the Temporary_Weapon, the Swing state and the
    projectile count (cp_proj, which the Engine never writes) as before; the result is the warning, or nothing during a Swing."""
    rng = random.Random(15)
    s = Script(grants=[AB_DYNAMITE, AB_PICKAXE, AB_FLARE])
    cases = []
    for n in range(60):
        pad = rng.choice([0, RIGHT, UP | LEFT, DOWN | RIGHT])
        temp = rng.choice([None, "buckshot", "rapid_fire", "spear"])
        swing = rng.random() < 0.3
        s.add(OP_NEW, rng.choice([PISTOL, SWORD]))
        if temp:
            s.temp(temp, rng.randint(1, 9))
        pos = SPECIAL_ROWS.index(DYNAMITE) + 1
        s.add(0, w=[("wpn_sel", 0, pos, 1), ("wpn_ammo", 0, 0, 1), ("cp_proj", DYNAMITE, rng.randint(0, 3), 1),
                    ("wpn_swing_phase", 0, ACTIVE if swing else IDLE, 1), ("wpn_swing_timer", 0, 4 if swing else 0, 1), ("wpn_since_shot", 0, rng.randint(0, 255), 1)])
        before = s.add(0)
        press = s.fire(pad)
        cases.append((before, press, swing))
    recs = play(built, s.steps)
    for before, press, swing in cases:
        b, r = recs[before], recs[press]
        for key in ("wpn_ammo", "wpn_tmp_type", "wpn_tmp_val", "wpn_swing_phase", "wpn_swing_timer", "wpn_since_shot"):
            assert r[key] == b[key], key
        assert r["cp_r"] == (NONE if swing else WARNING)
        assert r["wpn_sel"] == (1 if swing else 0)


# ------------------------------------------------------------------------------------------------ cycles (design 3.4 row "Player physics, state and collision")
# Each figure runs from the routine's first instruction to cp_after: the routine, the return half of the bank trampoline and the probe's store of the result. The trampoline part
# is measured with ability_has, whose own body is 35 cycles at most (counted by hand from weapon.s), and taken off; the probe's C code after a fire call (the split of the result)
# stays in, so the figures are upper bounds. The ceilings are the tracked figures of the guide (part B): wpn_frame runs on every frame, wpn_try_fire on a press frame; wpn_select and
# the pickups run on frames of their own. They are not a design 3.4 row: the "Player physics, state and collision" row has 237 cycles spare, and the guide tracks the excess.
ABILITY_HAS_BODY = 35
# Part C: the gate of wpn_try_fire now counts the real projectile slots (proj_count, 4 slots) next to the stand-in count, which adds about 177 cycles to a press frame (650 -> 827 measured),
# so the "fire" ceiling went from 700 to 900. The other three routines are unchanged.
# Task 10.2 part F: "fire" reset to 1,240 (measured 1,176, was 900): the gate now also asks proj_homing_full (the 2 homing projectiles limit); the others are unchanged.
CEILING = {"frame": 200, "fire": 1240, "select": 350, "pickup": 500}


@emulator
def test_cycles_of_the_weapon_code_are_measured_and_tracked(built):
    s = Script(grants=[AB_DYNAMITE, AB_PICKAXE, AB_LASSO, AB_FLARE])
    base = [s.add(OP_HAS, a) for a in (AB_DYNAMITE, AB_FLARE, 0, 15)]
    frames, fires, selects, pickups = [], [], [], []
    for n in range(12):
        s.add(OP_NEW, SWORD if n % 2 else PISTOL)
        pickups.append(s.temp("rapid_fire" if n % 3 else "buckshot", 30))
        pickups.append(s.temp("rapid_fire" if n % 3 else "buckshot", 30))        # the same type: the add and the cap
        pickups.append(s.special(FLARE))
        for k in range(n % 5):
            selects.append(s.select())
        fires.append(s.fire(UP | RIGHT))                                      # a shot or a Swing with a Special_Item, a Temporary_Weapon or the Main_Weapon
        frames += s.frames(3)
        fires.append(s.fire(DOWN | LEFT))
        frames += s.frames(18)                                                # the Swing phase changes and the timed Temporary_Weapon
    recs = play(built, s.steps)
    good = lambda idx: [recs[i]["cycles"] for i in idx if recs[i]["cycles"]]
    tramp = max(good(base)) - ABILITY_HAS_BODY
    worst = {k: max(good(v)) - tramp for k, v in (("frame", frames), ("fire", fires), ("select", selects), ("pickup", pickups))}
    print("cycles: trampoline return and probe", tramp, "routines (net):", worst)
    for k, v in worst.items():
        assert 0 < v <= CEILING[k], (k, v)
TF_ACTIVE, TF_SWUNG, TF_BOSS, TF_DEAD = 0x01, 0x02, 0x08, 0x10      # the stand-in's flags of part D as the tests read them (parse derives them from the pool Enemy)
# ================================================================================================ part C: the Player projectiles (engine/src/proj.s)
# Expected values come from R23.2, R23.3, R23.5, R23.8, R23.21, R23.23, R23.24, R23.25, R23.35 and the configuration of games/combat_probe, and from Python models written from
# them; none is read from a run. The Room of these tests is the probe's own: a 16 x 6 Metatile map in RAM (cp_map, 256 x 96 pixels) that the script writes, so a test can put
# any Metatile anywhere (the map of the real Rooms is in ROM). The Player stands where the script puts it: no Physics_Step runs in the probe.
import math
import shutil
OP_PINIT, OP_SPAWN, OP_UPDATE, OP_PCOUNT, OP_ROOM, OP_PFRAME = 14, 15, 16, 17, 18, 19
ROOM_W, ROOM_H, ROOM_ROWS = 256, 96, 6                  # pixels and Metatile rows of the probe's map
PROJ = {p["name"]: p for p in yaml.safe_load((PROJECT / "config" / "projectiles.yaml").read_text())["projectiles"]}
PIDX = {n: i for i, n in enumerate(sorted(PROJ))}       # the projectile_table order: sorted names (sprites.py)
KIND = {n: i + 1 for n, i in PIDX.items()}              # proj_kind: the index plus 1
SPRITES = {s["name"]: s for s in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"]}
HERO = SPRITES["hero"]["hitbox"]                        # the Player_Hitbox (R3.9): width, height, offset_x, offset_y
SPARK = SPRITES["spark"]["hitbox"]                      # the hitbox of every projectile of the probe (R23.25)
METATILES = yaml.safe_load((PROJECT / "config" / "metatiles.yaml").read_text())["metatiles"]
SOLID_MT = [i for i, m in enumerate(METATILES) if m.get("collision") == "solid"]
NOT_SOLID_MT = [i for i, m in enumerate(METATILES) if m.get("collision") != "solid"]
BULLET_SPEED = PROJ["bullet"]["speed"]
BULLET_LIFE = PROJ["bullet"].get("lifetime", 120)
GRENADE = PROJ["grenade"]
MAXSLOTS = 4
PX, PY = 40, 40                                         # where the Player stands in most scripts (pixels of the Room)
def pl_writes(px=PX, py=PY, left=False, state=GROUNDED):
    """The Player of a script: position, hitbox of the hero Sprite_Definition, facing and state."""
    return [("ph_x", 0, px << 8, 3), ("ph_y", 0, py << 8, 3), ("ph_hbx", 0, HERO["offset_x"], 1), ("ph_hby", 0, HERO["offset_y"], 1), ("ph_hbw", 0, HERO["width"], 1),
            ("ph_hbh", 0, HERO["height"], 1), ("ph_flags", 0, FACING_LEFT if left else 0, 1), ("ph_state", 0, state, 1)]
def spawn_point(px=PX, py=PY, left=False, aim=FORWARD):
    """Design 5.5 and the decision of task 10.1 part D: a shot starts at the edge of the Player_Hitbox that the aim points to, in 1/16 pixel (12.4). Forward and the diagonals: the front
    edge at mid-height. Up: the top edge at the horizontal center of the hitbox."""
    if aim == UP_AIM:
        return (px + HERO["offset_x"] + HERO["width"] // 2) * 16, (py + HERO["offset_y"]) * 16
    x = px + HERO["offset_x"] + (0 if left else HERO["width"])
    y = py + HERO["offset_y"] + HERO["height"] // 2
    return x * 16, y * 16
def ideal(speed, degrees):
    """The velocity (vx, vy) in 1/16 px/frame of a shot at `degrees` above forward (vy up is negative), as exact reals."""
    return speed * math.cos(math.radians(degrees)), -speed * math.sin(math.radians(degrees))
AIM_DEGREES = {FORWARD: 0, UP_FORWARD: 45, UP_AIM: 90, DOWN_FORWARD: -45}
class PScript(Script):
    """Script with the projectile operations (ops 14 to 19 of the probe)."""
    def proj_init(self):
        return self.add(OP_PINIT)
    def spawn(self, weapon_id, aim):
        return self.add(OP_SPAWN, weapon_id, aim)
    def update(self):
        return self.add(OP_UPDATE)
    def count(self, weapon_id):
        return self.add(OP_PCOUNT, weapon_id)
    def pframe(self, pad=0, press=True, w=()):
        """The frame of the main loop: wpn_frame, the attack press (spawning the shot), proj_update."""
        return self.add(OP_PFRAME, pad, 1 if press else 0, w=w)
    def room(self, built, cells=None):
        """The 16 x 6 map in cp_map (cells: {(col, row): Metatile index}, the rest is Metatile 0, sky) and the lookup prepared for it."""
        cells = cells or {}
        w = [("stream_map", 0, built.sym["cp_map"], 2), ("stream_w", 0, 16, 2)]
        w += [("cp_map", r * 16 + c, cells.get((c, r), 0), 1) for r in range(ROOM_ROWS) for c in range(16)]
        return self.add(OP_ROOM, ROOM_ROWS, w=w)
    def slot(self, i, kind, x16, y16, vx=0, vy=0, owner=PISTOL, age=0):
        return self.add(0, w=[("proj_kind", i, kind, 1), ("proj_age", i, age, 1), ("proj_xlo", i, x16 & 255, 1), ("proj_xhi", i, x16 >> 8, 1), ("proj_ylo", i, y16 & 255, 1),
                              ("proj_yhi", i, y16 >> 8, 1), ("proj_vx", i, vx, 1), ("proj_vy", i, vy, 1), ("proj_owner", i, owner, 1)])
def new_game(s, main=PISTOL, **pl):
    return s.add(OP_NEW, main, w=pl_writes(**pl) + [("ability_mask", 0, 0, 2)])
# ------------------------------------------------------------------------------------------------ the four Aim_Directions, spawn point, mirroring (R23.2, R23.8, R23.21)
@emulator
def test_a_shot_starts_at_the_edge_the_aim_points_to_in_each_aim_direction_facing_either_way(built):
    s = PScript()
    s.room(built)
    cases = []
    for left in (False, True):
        for pad in (0, UP, DOWN, UP | (LEFT if left else RIGHT), DOWN | (LEFT if left else RIGHT), LEFT if left else RIGHT):
            new_game(s, left=left)
            s.proj_init()
            press = s.fire(pad)
            aim = AIM_TABLE[pad]
            spawn = s.spawn(PISTOL, aim)
            cases.append((left, pad, aim, press, spawn))
    recs = play(built, s.steps)
    for left, pad, aim, press, spawn in cases:
        where = (left, hex(pad))
        assert recs[press]["cp_r"] == SHOT and recs[press]["cp_aim"] == aim, where
        r = recs[spawn]
        assert r["cp_n"] == 1, where
        x16, y16 = spawn_point(left=left, aim=aim)
        sl = r["slots"][0]
        assert (sl["kind"], sl["age"], sl["owner"], sl["x"], sl["y"]) == (KIND["bullet"], 0, PISTOL, x16, y16), where
        assert all(o["kind"] == 0 for o in r["slots"][1:]), where
        want_x, want_y = ideal(BULLET_SPEED, AIM_DEGREES[aim])
        want_x = -want_x if left else want_x
        assert abs(sl["vx"] - want_x) <= 1 and abs(sl["vy"] - want_y) <= 1, (where, sl["vx"], sl["vy"], want_x, want_y)
        assert abs(math.hypot(sl["vx"], sl["vy"]) - BULLET_SPEED) <= 1, where                   # R23.24: the speed along the direction, within 1/16 px/frame
        if aim in (FORWARD, UP_AIM):                                                              # the axis aligned shots are exact
            assert (sl["vx"], sl["vy"]) == ((-1 if left else 1) * BULLET_SPEED if aim == FORWARD else 0, 0 if aim == FORWARD else -BULLET_SPEED), where
        assert not (sl["vx"] == 0 and sl["vy"] > 0), where                                        # R23.21: never straight down
@emulator
def test_no_shot_of_any_weapon_and_aim_has_a_downward_velocity_with_no_horizontal_one(built):
    """R23.21 over the projectiles the probe's Weapons fire: bullet (single and 3-shot spread), grenade (arc, lift) and seeker, all four aims, both facings."""
    s = PScript()
    s.room(built)
    cases = []
    for left in (False, True):
        for wid_, temp in ((PISTOL, None), (PISTOL, "buckshot"), (DYNAMITE, None), (FLARE, None)):
            for aim in (FORWARD, UP_FORWARD, UP_AIM, DOWN_FORWARD):
                new_game(s, left=left)
                s.proj_init()
                cases.append((left, wid_, temp, aim, s.spawn(wid_ if temp is None else BUCKSHOT + N, aim)))
    recs = play(built, s.steps)
    for left, wid_, temp, aim, i in cases:
        assert recs[i]["cp_n"] >= 1
        for sl in recs[i]["slots"]:
            if sl["kind"]:
                lift = GRENADE.get("lift", 0) if sl["kind"] == KIND["grenade"] else 0
                assert not (sl["vx"] == 0 and sl["vy"] + lift > 0), (left, wid_, temp, aim, sl)   # the start velocity before the lift is subtracted (R23.21)
@emulator
def test_p16_no_ranged_shot_starts_straight_down_and_shots_are_at_least_the_interval_apart(built):
    """P16 over seeded random Weapon, aim and facing sequences with the attack held: R23.21 (no shot of the Weapon that fires starts with a downward vertical component and no
    horizontal one, before the lift is subtracted) and R23.23 (the frames between two consecutive shots are at least the fire interval of the Weapon fired)."""
    rng = random.Random(16)
    setups = [("pistol", PISTOL, None), ("buckshot", N + BUCKSHOT, ("buckshot", 12)), ("rapid_fire", N + RAPID, ("rapid_fire", 12)),
              ("dynamite", DYNAMITE, None), ("flare", FLARE, None)]
    s = PScript()
    s.room(built)
    runs = []
    for _ in range(14):
        name, wid_, temp = rng.choice(setups)
        left = rng.random() < 0.5
        new_game(s, left=left)
        s.proj_init()
        sel = 0
        if temp:
            s.temp(*temp)
        elif name in ("dynamite", "flare"):
            s.grant(AB_DYNAMITE if name == "dynamite" else AB_FLARE)
            s.special(wid_)
            sel = SPECIAL_ROWS.index(wid_) + 1
        steps = []
        for _f in range(rng.randint(30, 50)):
            pad = rng.choice([0, RIGHT, LEFT, UP, DOWN, UP | RIGHT, UP | LEFT, DOWN | RIGHT, DOWN | LEFT])
            w = [("ph_flags", 0, FACING_LEFT if left else 0, 1)]
            if sel:
                w += [("wpn_sel", 0, sel, 1), ("wpn_ammo", sel - 1, 9, 1)]            # the Item_Ammo never runs out, so the Weapon stays the one set up
            play_i = s.play(pad, True, False, w=w)
            spawn_i = s.spawn(wid_, AIM_TABLE[pad])
            s.proj_init()
            steps.append((pad, play_i, spawn_i))
        runs.append((name, wid_, left, steps))
    recs = play(built, s.steps)
    shots_seen = 0
    for name, wid_, left, steps in runs:
        shots = []
        for f, (pad, play_i, spawn_i) in enumerate(steps):
            r = recs[play_i]
            if r["cp_r"] == SHOT:
                shots.append((f, r["wpn_fire_id"]))
            sp = recs[spawn_i]
            assert sp["cp_n"] >= 1, (name, f)
            for sl in sp["slots"]:
                if sl["kind"]:
                    lift = GRENADE.get("lift", 0) if sl["kind"] == KIND["grenade"] else 0
                    assert not (sl["vx"] == 0 and sl["vy"] + lift > 0), (name, left, hex(pad), sl)          # R23.21
        for (f0, _), (f1, w1) in zip(shots, shots[1:]):
            assert f1 - f0 >= row_of(w1)["interval"], (name, f0, f1, w1)                                    # R23.23
        shots_seen += len(shots)
    assert shots_seen >= 14, shots_seen
# ------------------------------------------------------------------------------------------------ fire interval and maximum projectiles (R23.3, R23.23), with real slots
def model_run(frames, interval, maxproj, speed=BULLET_SPEED, lifetime=BULLET_LIFE, px=PX, wid_=PISTOL):
    """The main-loop frame of R23.3, R23.5, R23.23, R23.25 for a forward shot in an empty 256 pixel Room, with the attack button held on every frame. Returns per frame
    (shots made, sorted center x of the live projectiles in 1/16 pixel). Order of a frame: the timer, the press, then the projectiles move."""
    since, live, out = 255, [], []
    for _ in range(frames):
        since = min(255, since + 1)
        made = 0
        if since >= interval and len(live) < maxproj and len(live) < MAXSLOTS:
            since, made = 0, 1
            live.append([(px + HERO["offset_x"] + HERO["width"]) * 16, 0])
        for p in live:
            p[0] += speed
            p[1] += 1
        live = [p for p in live if p[1] < lifetime and (p[0] >> 4) < ROOM_W]
        out.append((made, sorted(p[0] for p in live)))
    return out
def run_frames(built, frames, temp=None, main=PISTOL):
    s = PScript()
    s.room(built)
    new_game(s, main)
    s.proj_init()
    if temp:
        s.temp(*temp)
    idx = [s.pframe(0, True) for _ in range(frames)]
    recs = play(built, s.steps)
    return [(recs[i]["cp_n"], sorted(sl["x"] for sl in recs[i]["slots"] if sl["kind"])) for i in idx], recs, idx
@emulator
def test_the_pistol_fires_every_15_frames_up_to_3_projectiles_and_again_when_one_is_gone(built):
    frames = 140
    got, recs, idx = run_frames(built, frames)
    want = model_run(frames, interval=15, maxproj=3)
    assert got == want
    shots = [f for f, (n, _) in enumerate(got) if n]
    assert shots[:3] == [0, 15, 30]                         # R23.3: the fire interval of 15 frames, and nothing in between
    first_gone = next(f for f, (_, xs) in enumerate(got) if f > 30 and len(xs) < 3)
    assert shots[3] == first_gone + 1 or shots[3] == first_gone, shots   # the maximum of 3 holds the press back until a projectile has left the Room (or expired)
    assert all(len(xs) <= 3 for _, xs in got)
@emulator
def test_rapid_fire_uses_its_own_interval_and_maximum_of_4_and_the_pool_holds_4(built):
    frames = 140
    got, recs, idx = run_frames(built, frames, temp=("rapid_fire", 30))
    want = model_run(frames, interval=6, maxproj=4, wid_=N + RAPID)
    assert got == want
    shots = [f for f, (n, _) in enumerate(got) if n]
    assert shots[:4] == [0, 6, 12, 18]
    assert max(len(xs) for _, xs in got) == 4
    owners = {sl["owner"] for r in recs for sl in r["slots"] if sl["kind"]}
    assert owners == {N + RAPID}                            # the owning Weapon is recorded in each slot
@emulator
def test_the_maximum_is_per_weapon_and_a_blocked_press_spends_nothing(built):
    s = PScript(grants=[AB_DYNAMITE])
    s.room(built)
    new_game(s, PISTOL)
    s.proj_init()
    s.add(OP_SPECIAL, DYNAMITE)
    s.add(0, w=[("wpn_sel", 0, 1, 1)])                       # the dynamite (max_projectiles 1, Item_Ammo 3) is selected
    s.grant(AB_DYNAMITE)
    first = s.pframe(0, True)
    s.frames(1)
    ammo_before = s.add(0)
    second = s.pframe(0, True)                               # the grenade is still flying: blocked by the Weapon's maximum of 1, and no Item_Ammo is spent
    ammo_after = s.add(0)
    cnt = s.count(DYNAMITE)
    recs = play(built, s.steps)
    assert recs[first]["cp_n"] == 1 and recs[first]["slots"][0]["kind"] == KIND["grenade"] and recs[first]["slots"][0]["owner"] == DYNAMITE
    assert recs[second]["cp_n"] == 0 and recs[second]["cp_r"] == NONE
    assert recs[ammo_after]["wpn_ammo"] == recs[ammo_before]["wpn_ammo"] == [2, 2, 0, 0, 0, 0]       # dynamite 3 at the start less the one shot; pickaxe at its start of 2
    assert recs[cnt]["cp_r"] == 1
@emulator
def test_p15_a_press_at_zero_item_ammo_leaves_the_live_projectile_count_unchanged(built):
    """R23.20: with real projectiles live in the pool, a press with the dynamite selected at zero Item_Ammo leaves the live projectile count (counted from the slots, not cp_proj),
    the slots, the Item_Ammo, the Temporary_Weapon and the Swing state as before; the result is the warning, or nothing during a Swing."""
    rng = random.Random(1515)
    s = PScript(grants=[AB_DYNAMITE])
    s.room(built)
    cases = []
    for _ in range(40):
        pad = rng.choice([0, RIGHT, UP | LEFT, DOWN | RIGHT, UP, DOWN])
        temp = rng.choice([None, "buckshot", "rapid_fire", "spear"])
        swing = rng.random() < 0.3
        new_game(s)
        s.add(0, w=[("ability_mask", 0, 1 << AB_DYNAMITE, 2)])
        s.proj_init()
        live = rng.randint(1, 3)
        for _k in range(live):
            s.spawn(PISTOL, rng.choice([FORWARD, UP_FORWARD, UP_AIM, DOWN_FORWARD]))
        if temp:
            s.temp(temp, rng.randint(1, 9))
        pos = SPECIAL_ROWS.index(DYNAMITE) + 1
        s.add(0, w=[("wpn_sel", 0, pos, 1), ("wpn_ammo", 0, 0, 1), ("wpn_swing_phase", 0, ACTIVE if swing else IDLE, 1), ("wpn_swing_timer", 0, 4 if swing else 0, 1),
                    ("wpn_since_shot", 0, rng.randint(0, 255), 1)])
        before = s.add(0)
        press = s.fire(pad)
        cases.append((live, before, press, swing))
    recs = play(built, s.steps)
    for live, before, press, swing in cases:
        b, r = recs[before], recs[press]
        assert sum(1 for sl in b["slots"] if sl["kind"]) == live
        assert sum(1 for sl in r["slots"] if sl["kind"]) == live
        assert r["slots"] == b["slots"]
        for key in ("wpn_ammo", "wpn_tmp_type", "wpn_tmp_val", "wpn_swing_phase", "wpn_swing_timer", "wpn_since_shot"):
            assert r[key] == b[key], key
        assert r["cp_r"] == (NONE if swing else WARNING)
# ------------------------------------------------------------------------------------------------ shot patterns (R23.35)
def spread(aim, count, step_steps, speed=BULLET_SPEED):
    """The (vx, vy) reals of each shot of a pattern of `count` shots `step_steps` steps of the 64-step circle apart, fanned symmetrically around the aim (R23.35); the lowest
    heading first, facing right."""
    return [ideal(speed, AIM_DEGREES[aim] + (i - (count - 1) / 2) * step_steps * 360 / 64) for i in range(count)]
@emulator
def test_buckshot_fires_a_spread_of_three_for_one_use_and_each_counts_against_the_maximum(built):
    s = PScript()
    s.room(built)
    cases = []
    for aim in (FORWARD, UP_FORWARD, UP_AIM, DOWN_FORWARD):
        new_game(s)
        s.proj_init()
        s.temp("buckshot", 10)
        press = s.fire(UP if aim == UP_AIM else UP | RIGHT if aim == UP_FORWARD else DOWN | RIGHT if aim == DOWN_FORWARD else 0)
        spawn = s.spawn(N + BUCKSHOT, aim)
        cases.append((aim, press, spawn))
    recs = play(built, s.steps)
    pat = CFG["temporary_weapons"][[t["name"] for t in CFG["temporary_weapons"]].index("buckshot")]["shot_pattern"]
    for aim, press, spawn in cases:
        r = recs[spawn]
        assert recs[press]["cp_r"] == SHOT and recs[press]["wpn_tmp_val"] == 9      # one use for the whole shot (R23.15, R23.35)
        assert r["cp_n"] == pat["count"] == 3
        live = [sl for sl in r["slots"] if sl["kind"]]
        assert len(live) == 3 and all(sl["owner"] == N + BUCKSHOT and sl["kind"] == KIND["bullet"] for sl in live)
        want = spread(aim, pat["count"], pat["angle_step"])
        x16, y16 = spawn_point(aim=aim)
        for sl, (wx, wy) in zip(live, want):
            assert (sl["x"], sl["y"]) == (x16, y16)                                 # all start at the same point
            assert abs(sl["vx"] - wx) <= 1 and abs(sl["vy"] - wy) <= 1, (aim, sl, wx, wy)
            assert abs(math.hypot(sl["vx"], sl["vy"]) - BULLET_SPEED) <= 1
            assert not (sl["vx"] == 0 and sl["vy"] > 0)
        assert len({(sl["vx"], sl["vy"]) for sl in live}) == 3                      # three different headings: a fan
@emulator
def test_a_pattern_that_does_not_fit_creates_fewer_and_the_maximum_stops_a_new_shot(built):
    s = PScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    s.temp("buckshot", 10)
    a = s.spawn(PISTOL, FORWARD)                  # 1 pistol bullet (maximum 3)
    b = s.spawn(PISTOL, FORWARD)                  # 2
    c = s.spawn(N + BUCKSHOT, FORWARD)            # buckshot, maximum 5: only 2 of 3 fit the 4 slots
    d = s.spawn(N + BUCKSHOT, FORWARD)            # no free slot
    e = s.spawn(PISTOL, FORWARD)                  # the pistol has 2 of 3, but the 4 slots are full
    s.proj_init()
    f = [s.spawn(PISTOL, FORWARD) for _ in range(5)]
    cnt = s.count(PISTOL)
    s.proj_init()
    g = s.spawn(DYNAMITE, FORWARD)
    h = s.spawn(DYNAMITE, FORWARD)                # maximum 1
    recs = play(built, s.steps)
    assert [recs[i]["cp_n"] for i in (a, b, c, d, e)] == [1, 1, 2, 0, 0]
    assert [recs[i]["cp_n"] for i in f] == [1, 1, 1, 0, 0]                          # the pistol's maximum of 3 (R23.3), then 0
    assert recs[cnt]["cp_r"] == 3 and recs[f[-1]]["slots"][3]["kind"] == 0
    assert [recs[i]["cp_n"] for i in (g, h)] == [1, 0]
@emulator
def test_a_press_whose_whole_pattern_does_not_fit_the_free_slots_is_refused(built):
    """Engine fix list item 12: the attack gate refuses a ranged press when the projectiles of one shot would not all fit the 4 Player slots (no spread is clipped): nothing is spent and
    no projectile is created. With 2 live pistol bullets the 3-shot buckshot spread (count 3) is refused; with 1 it fits. The pistol alone is still limited by its own maximum."""
    s = PScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    s.temp("buckshot", 10)
    s.slot(0, KIND["bullet"], 40 * 16, 40 * 16, owner=PISTOL)
    s.slot(1, KIND["bullet"], 40 * 16, 44 * 16, owner=PISTOL)
    refused = s.pframe(0, True)
    s.proj_init()
    s.slot(0, KIND["bullet"], 40 * 16, 40 * 16, owner=PISTOL)
    fits = s.pframe(0, True, w=[("wpn_since_shot", 0, 255, 1)])
    recs = play(built, s.steps)
    r = recs[refused]
    assert r["cp_r"] == NONE and len([sl for sl in r["slots"] if sl["kind"]]) == 2, r["cp_r"]      # refused: the two pistol bullets only
    assert r["wpn_tmp_val"] == 10                                                                 # no use spent
    f = recs[fits]
    assert f["cp_r"] == SHOT and len([sl for sl in f["slots"] if sl["kind"]]) == 4                 # 1 + 3: the whole spread
@emulator
def test_weapons_without_a_projectile_create_none(built):
    s = PScript(grants=[AB_LASSO, AB_PICKAXE])
    s.room(built)
    new_game(s)
    s.proj_init()
    idx = [s.spawn(w, FORWARD) for w in (SWORD, LASSO, PICKAXE, N + SPEAR)]       # melee, utility, a melee with a swing projectile (part D), a melee Temporary_Weapon
    recs = play(built, s.steps)
    for i in idx:
        assert recs[i]["cp_n"] == 0 and all(sl["kind"] == 0 for sl in recs[i]["slots"])
# ------------------------------------------------------------------------------------------------ solid Metatiles (R23.5, R23.25) and the Room edge
def box(cx, cy, w=SPARK["width"], h=SPARK["height"]):
    """The pixels of a hitbox whose center is the pixel (cx, cy): first pixel center - w // 2, w pixels (R23.25's center of the hitbox)."""
    x0, y0 = cx - w // 2, cy - h // 2
    return x0, x0 + w - 1, y0, y0 + h - 1
def overlaps(cx, cy, cell):
    c, r = cell
    x0, x1, y0, y1 = box(cx, cy)
    return x0 <= c * 16 + 15 and x1 >= c * 16 and y0 <= r * 16 + 15 and y1 >= r * 16
SOLID_CELL = (8, 2)                         # pixels x 128 to 143, y 32 to 47
@emulator
def test_a_projectile_one_pixel_into_a_solid_metatile_is_destroyed_and_zero_pixels_is_not(built):
    cases = []
    s = PScript()
    # every center around the solid cell: the hitbox is 4 x 4 (first pixel center - 2, last center + 1)
    for cx in (124, 125, 126, 127, 128, 143, 144, 145, 146, 147):
        cases.append((cx, 40))
    for cy in (28, 29, 30, 31, 32, 47, 48, 49, 50, 51):
        cases.append((136, cy))
    cases += [(126, 30), (125, 30), (146, 49), (147, 50), (145, 49)]              # the corners: both axes decide
    idx = []
    for cx, cy in cases:
        s.room(built, {SOLID_CELL: SOLID_MT[0]})
        s.slot(0, KIND["bullet"], cx * 16 + 9, cy * 16 + 5)                       # a fraction of the pixel does not matter
        idx.append(s.update())
    recs = play(built, s.steps)
    for (cx, cy), i in zip(cases, idx):
        assert recs[i]["slots"][0]["kind"] == (0 if overlaps(cx, cy, SOLID_CELL) else KIND["bullet"]), (cx, cy)
    assert sum(overlaps(cx, cy, SOLID_CELL) for cx, cy in cases) >= 10 and not all(overlaps(cx, cy, SOLID_CELL) for cx, cy in cases)
@emulator
def test_only_solid_metatiles_destroy_a_projectile(built):
    s = PScript()
    idx = []
    for mt in range(len(METATILES)):
        s.room(built, {SOLID_CELL: mt})
        s.slot(0, KIND["bullet"], 136 * 16, 40 * 16)                              # in the middle of the cell
        idx.append((mt, s.update()))
    recs = play(built, s.steps)
    for mt, i in idx:
        solid = METATILES[mt].get("collision") == "solid"
        assert recs[i]["slots"][0]["kind"] == (0 if solid else KIND["bullet"]), (mt, METATILES[mt]["name"])
    assert len(SOLID_MT) >= 2 and len(NOT_SOLID_MT) >= 4
@emulator
def test_a_flying_projectile_is_destroyed_on_the_frame_its_hitbox_first_touches_a_solid_metatile(built):
    s = PScript()
    cells = {SOLID_CELL: SOLID_MT[1]}
    s.room(built, cells)
    cx0, cy = 100, 40
    s.slot(0, KIND["bullet"], cx0 * 16, cy * 16, vx=BULLET_SPEED)
    s.slot(1, KIND["bullet"], cx0 * 16, 70 * 16, vx=BULLET_SPEED)               # the same flight below the solid Metatile: it passes
    steps = []
    for n in range(1, 16):
        steps.append(s.update())
    recs = play(built, s.steps)
    n_hit = next(n for n in range(1, 16) if overlaps((cx0 * 16 + BULLET_SPEED * n) >> 4, cy, SOLID_CELL))
    for n, i in enumerate(steps, 1):
        assert recs[i]["slots"][0]["kind"] == (0 if n >= n_hit else KIND["bullet"]), n
        assert recs[i]["slots"][1]["kind"] == KIND["bullet"], n
    assert n_hit == 9
@emulator
def test_a_projectile_leaving_the_room_is_destroyed_on_every_side(built):
    s = PScript()
    s.room(built)
    cases = [("right", 255 * 16 - BULLET_SPEED + 1, 40 * 16, BULLET_SPEED, 0), ("right edge", 255 * 16 - BULLET_SPEED, 40 * 16, BULLET_SPEED, 0),
             ("left", 20, 40 * 16, -BULLET_SPEED, 0), ("left edge", BULLET_SPEED, 40 * 16, -BULLET_SPEED, 0),
             ("top", 100 * 16, 20, 0, -BULLET_SPEED), ("top edge", 100 * 16, BULLET_SPEED, 0, -BULLET_SPEED),
             ("bottom", 100 * 16, ROOM_H * 16 - BULLET_SPEED + 1, 0, BULLET_SPEED), ("bottom edge", 100 * 16, ROOM_H * 16 - BULLET_SPEED, 0, BULLET_SPEED)]
    idx = []
    for name, x16, y16, vx, vy in cases:
        s.slot(0, KIND["bullet"], x16, y16, vx, vy)
        idx.append((name, x16, y16, vx, vy, s.update()))
    recs = play(built, s.steps)
    for name, x16, y16, vx, vy, i in idx:
        nx, ny = x16 + vx, y16 + vy
        inside = 0 <= nx < ROOM_W * 16 and 0 <= ny < ROOM_H * 16                # the center pixel is in the Room
        assert recs[i]["slots"][0]["kind"] == (KIND["bullet"] if inside else 0), name
        if inside:
            assert (recs[i]["slots"][0]["x"], recs[i]["slots"][0]["y"]) == (nx, ny), name
    assert [name for name, *_ in idx if "edge" in name] == ["right edge", "left edge", "top edge", "bottom edge"]
# ------------------------------------------------------------------------------------------------ lifetime (R23.24, R23.25)
@pytest.fixture(scope="module")
def built_short(tmp_path_factory):
    root = tmp_path_factory.mktemp("combat_short")
    proj = root / "combat_short"
    shutil.copytree(PROJECT, proj)
    cfg = proj / "config" / "projectiles.yaml"
    cfg.write_text(cfg.read_text().replace("{name: bullet, motion: straight, speed: 48, sprite: spark}", "{name: bullet, motion: straight, speed: 48, sprite: spark, lifetime: 30}"))
    assert "lifetime: 30" in cfg.read_text()
    return Built(root, proj)
def lifetime_run(b, life):
    s = PScript()
    s.room(b)
    s.slot(0, KIND["bullet"], 100 * 16, 40 * 16)                                 # stands still in an empty Room
    idx = [s.update() for _ in range(life + 3)]
    recs = play(b, s.steps)
    return [recs[i]["slots"][0] for i in idx]
@emulator
def test_a_projectile_is_destroyed_when_its_lifetime_has_elapsed(built):
    got = lifetime_run(built, BULLET_LIFE)
    for n, sl in enumerate(got, 1):                                              # after the n-th update the projectile has lived n frames
        assert sl["kind"] == (KIND["bullet"] if n < BULLET_LIFE else 0), n
        if n < BULLET_LIFE:
            assert sl["age"] == n
@emulator
def test_a_shorter_lifetime_from_the_config_is_used(built_short):
    got = lifetime_run(built_short, 30)
    assert [sl["kind"] != 0 for sl in got] == [True] * 29 + [False] * 4
@emulator
def test_a_flying_shot_expires_at_its_lifetime_when_the_room_is_wide_enough(built_short):
    # lifetime 30 at 3 pixels a frame: 90 pixels, so a bullet fired at x 53 is still in the 256 pixel Room when it expires
    s = PScript()
    s.room(built_short)
    new_game(s)
    s.proj_init()
    idx = [s.pframe(0, n == 0) for n in range(34)]
    recs = play(built_short, s.steps)
    kinds = [recs[i]["slots"][0]["kind"] for i in idx]
    assert kinds == [KIND["bullet"]] * 29 + [0] * 5
    assert recs[idx[28]]["slots"][0]["x"] == (spawn_point()[0] + 29 * BULLET_SPEED)
# ------------------------------------------------------------------------------------------------ arc motion (R23.24)
def arc_path(x16, y16, vx, vy, gravity, updates):
    """The positions after each update of an arc projectile: move by the velocity, then add the gravity to vy, at most 127 (7.9375 px/frame); freed when the center leaves the Room."""
    out = []
    for _ in range(updates):
        x16, y16 = x16 + vx, y16 + vy
        vy = min(vy + gravity, 127)
        if not (0 <= x16 < ROOM_W * 16 and 0 <= y16 < ROOM_H * 16):
            out.append(None)
            break
        out.append((x16, y16, vx, vy))
    return out
@emulator
def test_an_arc_projectile_follows_gravity_and_lift_and_is_limited_to_7_9375_px_per_frame(built):
    s = PScript(grants=[AB_DYNAMITE])
    s.room(built)
    cases = []
    for aim in (FORWARD, UP_FORWARD):
        for left in (False, True):
            new_game(s, left=left)
            s.proj_init()
            spawn = s.spawn(DYNAMITE, aim)
            ups = [s.update() for _ in range(30)]
            cases.append((aim, left, spawn, ups))
    # the speed limit: a fast fall from the top of the Room
    s.proj_init()
    s.slot(0, KIND["grenade"], 100 * 16, 0, vx=0, vy=125, owner=DYNAMITE)
    fall = [s.update() for _ in range(3)]
    recs = play(built, s.steps)
    for aim, left, spawn, ups in cases:
        sl = recs[spawn]["slots"][0]
        wx, wy = ideal(GRENADE["speed"], AIM_DEGREES[aim])
        wx = -wx if left else wx
        assert abs(sl["vx"] - wx) <= 1 and abs(sl["vy"] - (wy - GRENADE["lift"])) <= 1, (aim, left, sl)    # the lift is subtracted from the vertical start velocity
        path = arc_path(sl["x"], sl["y"], sl["vx"], sl["vy"], GRENADE["gravity"], 30)
        for n, (want, i) in enumerate(zip(path, ups)):
            got = recs[i]["slots"][0]
            if want is None:
                assert got["kind"] == 0, (aim, left, n)
                break
            assert (got["x"], got["y"], got["vx"], got["vy"]) == want, (aim, left, n)
        assert path[-1] is None or len(path) == 30
        assert len([p for p in path if p]) >= 12                                  # it flies a while before it leaves the Room
    vys = [recs[i]["slots"][0]["vy"] for i in fall]
    assert vys == [127, 127, 127]
    assert recs[fall[0]]["slots"][0]["y"] == 125 and recs[fall[2]]["slots"][0]["y"] == 125 + 127 + 127
# ------------------------------------------------------------------------------------------------ cycles (design 3.4 row "Projectiles (4 + 8) and hit tests", 1,500)
# Measured in part C: proj_update with 4 live slots cost 2,471 cycles with every hitbox inside one Metatile (one cell tested each), 4,319 with every hitbox on the corner of 4 Metatiles (every update),
# 3,533 for 4 arc projectiles, 1,242 when all four are freed; proj_spawn of the 3-shot spread 1,338. Part E (the solid Metatile test only in the first update of a slot and when an edge entered another
# Metatile): the second update of 4 bullets 1,576; the FIRST update of 4 hitboxes on the corner of 4 Metatiles (4 cells each) 5,596, which part C's every-update figure of 4,319 no longer has (the
# next updates cost the 1,576); 4 arc projectiles 3,490 (they cross Metatiles often); 4 freed 1,731 (one solid Metatile found in its first update); spawn 1,349. The design 3.4 row "Projectiles (4 + 8)
# and hit tests" is 1,500: tracked, not changed. The ceiling "update" rose from 4,500 to 5,700 for the first-update corner case (reported in the guide, part E).
CEILING_PROJ = {"update": 5700, "spawn": 1500}
@emulator
def test_cycles_of_the_projectile_code_are_measured_and_tracked(built):
    s = PScript(grants=[AB_DYNAMITE])
    s.room(built, {(12, 4): SOLID_MT[0]})
    new_game(s)
    base = [s.add(OP_HAS, a) for a in (AB_DYNAMITE, 0, 15)]
    typical, corner, arcs, frees, spawns = [], [], [], [], []
    for rep in range(6):                                                    # a call that an NMI interrupts is not timed: some repeats are lost
        # 4 live bullets in empty air, the centers inside one Metatile: the second update of the slots (the first one tests every cell)
        for i in range(4):
            s.slot(i, KIND["bullet"], (30 + 8 * i) * 16 + 7, (20 + 8 * i) * 16 + 7, vx=3, vy=1)
        s.update()
        typical.append(s.update())
        # centers on the corner of 4 Metatiles, the first update of the slots: 4 cells each (the part C figure of 4,319 was every update)
        for i in range(4):
            s.slot(i, KIND["bullet"], (32 + 32 * i) * 16, 32 * 16, vx=0, vy=0)
        corner.append(s.update())
        # 4 arc projectiles, the second update
        for i in range(4):
            s.slot(i, KIND["grenade"], (40 + 20 * i) * 16 + 4, 50 * 16, vx=24, vy=-20, owner=DYNAMITE)
        s.update()
        arcs.append(s.update())
        # 4 projectiles that are freed in this update: two on the lifetime, one out of the Room, one in a solid Metatile
        s.slot(0, KIND["bullet"], 100 * 16, 40 * 16, age=BULLET_LIFE - 1)
        s.slot(1, KIND["bullet"], 110 * 16, 40 * 16, age=BULLET_LIFE - 1)
        s.slot(2, KIND["bullet"], 255 * 16 + 8, 40 * 16, vx=BULLET_SPEED)
        s.slot(3, KIND["bullet"], 12 * 16 * 16 + 8 * 16, 4 * 16 * 16 + 8 * 16)
        frees.append(s.update())
        s.proj_init()
        s.spawn(N + BUCKSHOT, FORWARD)
        spawns.append(len(s.steps) - 1)
        s.proj_init()
    recs = play(built, s.steps)
    good = lambda idx: [recs[i]["cycles"] for i in idx if recs[i]["cycles"]]
    tramp = max(good(base)) - ABILITY_HAS_BODY
    worst = {k: max(good(v)) - tramp for k, v in (("typical", typical), ("corner", corner), ("arc", arcs), ("free", frees), ("spawn", spawns))}
    print("cycles of proj_update with 4 live slots (net of the trampoline,", tramp, "):", worst)
    assert all(v > 0 for v in worst.values())
    assert max(worst["typical"], worst["corner"], worst["arc"], worst["free"]) <= CEILING_PROJ["update"]
    assert worst["spawn"] <= CEILING_PROJ["spawn"]
# ================================================================================================ part D: targets, the damage function and melee Swings (engine/src/combat.s)
# Expected values come from R23.4, R23.10 to R23.12, R23.19, R23.25, R23.36, R23.37, R26.10 to R26.13, R26.24, R26.25, R32.8, the configuration of games/combat_probe and Python models
# written from them; none is read from a run. The targets are the probe's five stand-in targets (combat.h): the script writes every field. Geometry assumptions are in the guide, part D:
# the Melee_Hitbox offset is from the center of the Player_Hitbox (decision 8), the box starts at center + offset facing right and is mirrored about the vertical line through the center
# facing left. (Part E: the hit pass is inside proj_update and runs before the solid Metatile test, so a projectile that overlaps a target and a wall in one frame hits the target.)
OP_APPLY, OP_SWING, OP_HITS, OP_DFRAME = 20, 21, 22, 23
TF_INVULN = 0x04        # of target(): the Enemy's Invulnerable_Flag; TF_BOSS: EF_BOSS of enemy_flags
HIT_NONE, HIT_DAMAGE, HIT_DEFLECT, HIT_KILL = 0, 1, 2, 3
NT = 5
def wcfg(name):
    """damage, Armor_Piercing_Level and melee box of a Weapon from weapons.yaml."""
    for w in CFG["main_weapons"] + CFG["temporary_weapons"] + [dict(s["weapon"], name=s["name"]) for s in CFG["special_items"] if "weapon" in s]:
        if w["name"] == name:
            box = w.get("melee_hitbox")
            return {"damage": w["damage"], "pierce": w.get("armor_piercing", 0), "box": box, "startup": w.get("startup_frames", 2), "active": w.get("active_frames", 6),
                    "recovery": w.get("recovery_frames", 8)}
    raise KeyError(name)
class DScript(PScript):
    def target(self, i, x, y, w=1, h=1, armor=0, health=20, flags=TF_ACTIVE, boss_vuln=1, **row):
        """Pool entry i of definition row i (the script patches the row: the hitbox w x h at the origin, the Armor_Level, the Invulnerable_Flag, a Hit_Reaction of none unless `row` says
        otherwise) active at the origin (x, y); `flags` as the stand-in's TF_* bits (TF_ACTIVE, TF_INVULN, TF_BOSS), 0 = a free entry. `row` names enemy_table fields (react, kb_frames,
        kb_speed, stun, sound, dying, solid, ox, oy, gravity) and the pool's (state, eflags, hit, left)."""
        return self.add(0, w=self.enemy(i, x, y, w, h, armor, health, flags, **row) + [("tgt_boss_vuln", 0, boss_vuln, 1)])
    def enemy(self, i, x, y, w=1, h=1, armor=0, health=20, flags=TF_ACTIVE, react=0, kb_frames=0, kb_speed=0, stun=0, sound=255, dying=1, solid=0, ox=0, oy=0, gravity=0,
              state=None, eflags=0, left=False):
        r = lambda off, v, n=1: ("enemy_table", 1 + i * 24 + off, v, n)      # noqa: E731
        st = state if state is not None else ((2 << 5) if flags & TF_ACTIVE else 0)
        ef = eflags | (0x10 if flags & TF_BOSS else 0) | (1 if left else 0)
        return [r(4, w), r(5, h), r(6, ox & 255), r(7, oy & 255), r(8, gravity, 2), r(10, 0x0600 if gravity else 0, 2), r(13, solid), r(14, armor), r(15, 1 if flags & TF_INVULN else 0),
                r(16, react), r(17, kb_frames), r(18, kb_speed, 2), r(20, stun), r(21, sound), r(22, dying), r(23, 0),
                ("enemy_def", i, i, 1), ("enemy_state", i, st, 1), ("enemy_flags", i, ef, 1), ("enemy_health", i, health, 1), ("enemy_hit", i, 0, 1), ("enemy_xf", i, 0, 1),
                ("__reset", i, 0, 0), ("enemy_vyl", i, 0, 1), ("enemy_vyh", i, 0, 1), ("enemy_yf", i, 0, 1), ("enemy_timer", i, 1, 1)] + [("enemy_astate", 8 * i + k, 0, 1) for k in range(8)] + self.move(i, x, y)
    def move(self, i, x, y):
        return [("enemy_xl", i, x & 255, 1), ("enemy_yl", i, y & 255, 1), ("enemy_xyhi", i, ((x >> 8) & 15) | (((y >> 8) & 15) << 4), 1)]
    def apply(self, target, weapon, srcx=0):
        return self.add(OP_APPLY, target, weapon, w=[("cp_src", 0, srcx, 2)])
    def dframe(self, pad=0, press=True, w=()):
        """The frame of the main loop of part D: wpn_frame, the attack press (a shot is spawned), swing_step, proj_update, proj_hit_targets."""
        return self.add(OP_DFRAME, pad, 1 if press else 0, w=w)
    def swing_step(self, w=()):
        return self.add(OP_SWING, w=w)
    def hits(self, w=()):
        return self.add(OP_HITS, w=w)
def equip(s, name, left=False):
    """A new game with the Weapon `name` equipped (a Main_Weapon, a Temporary_Weapon pickup or a Special_Item selected) and the Player at (PX, PY)."""
    if name in ("sword", "pistol"):
        new_game(s, main=SWORD if name == "sword" else PISTOL, left=left)
    elif name == "pickaxe":
        new_game(s, left=left)
        s.grant(AB_PICKAXE)
        s.special(PICKAXE)
        s.select()
    else:
        new_game(s, left=left)
        s.temp(name, 5)
    s.proj_init()
def melee_box(cfg, left, px=PX, py=PY):
    """The Melee_Hitbox in pixels (first x, first y, last x, last y, inclusive): offset from the center of the Player_Hitbox, mirrored about the vertical line through the center."""
    cx = px + HERO["offset_x"] + HERO["width"] // 2
    cy = py + HERO["offset_y"] + HERO["height"] // 2
    b = cfg["box"]
    x0 = cx - b["offset_x"] - b["width"] if left else cx + b["offset_x"]
    y0 = cy + b["offset_y"]
    return x0, y0, x0 + b["width"] - 1, y0 + b["height"] - 1
def boxes_overlap(a, b):
    """Boxes as (x0, y0, x1, y1), inclusive pixels."""
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
def hits_armor(piercing, armor):
    return piercing >= armor                                  # R26.12, R26.13, R23.37
# ------------------------------------------------------------------------------------------------ the damage function (R26.11 to R26.13, R26.25, R32.8)
@emulator
def test_the_damage_function_applies_the_armor_rule_invulnerability_and_the_boss_flag(built):
    s = DScript()
    new_game(s)
    cases = []
    weapons = (("pistol", PISTOL), ("buckshot", N + BUCKSHOT), ("dynamite_blast", DYNAMITE), ("pickaxe", PICKAXE))
    for name, w in weapons:
        for armor in range(4):
            s.target(0, 100, 50, health=20, armor=armor)
            cases.append(("armor", name, armor, s.apply(0, w, srcx=300 + armor), w))
    # Invulnerable_Flag: even the strongest Weapon against armor 0 deals nothing (R26.11, R26.21)
    s.target(1, 100, 50, health=20, armor=0, flags=TF_ACTIVE | TF_INVULN)
    inv = s.apply(1, PICKAXE)
    # a Boss with the Boss_Vulnerable_Flag clear: no damage (R32.8); set: damage; a non-Boss ignores the flag
    s.target(2, 100, 50, health=20, flags=TF_ACTIVE | TF_BOSS, boss_vuln=0)
    boss_clear = s.apply(2, PISTOL)
    s.target(2, 100, 50, health=20, flags=TF_ACTIVE | TF_BOSS, boss_vuln=1)
    boss_set = s.apply(2, PISTOL)
    s.target(2, 100, 50, health=20, flags=TF_ACTIVE, boss_vuln=0)
    plain = s.apply(2, PISTOL)
    # the Health never goes below 0 and a killing hit has no Hit_Reaction (R26.10, R26.25): 2 Health, damage 3 and 4; exactly 3 Health against damage 3
    s.target(3, 100, 50, health=2)
    kill_over = s.apply(3, SWORD)
    s.target(3, 100, 50, health=3)
    kill_exact = s.apply(3, SWORD)
    s.target(3, 100, 50, health=4)
    survive = s.apply(3, SWORD)
    # an inactive target is not hit
    s.target(4, 100, 50, health=20, flags=0)
    none = s.apply(4, PISTOL)
    recs = play(built, s.steps)
    for kind, name, armor, i, w in cases:
        r, c = recs[i], wcfg(name)
        got = hits_armor(c["pierce"], armor)
        assert r["cp_r"] == (HIT_DAMAGE if got else HIT_DEFLECT), (name, armor)
        assert r["tgt_health"][0] == (20 - c["damage"] if got else 20), (name, armor)                 # the full damage or nothing (R26.13)
        assert (r["tgt_react"][0], r["tgt_deflect"][0]) == ((1, 0) if got else (0, 1)), (name, armor)
        assert (r["tgt_srclo"][0] | r["tgt_srchi"][0] << 8) == (300 + armor if got else 0), (name, armor)   # the Hit_Source reaches the reaction
    assert (recs[inv]["cp_r"], recs[inv]["tgt_health"][1], recs[inv]["tgt_react"][1], recs[inv]["tgt_deflect"][1]) == (HIT_DEFLECT, 20, 0, 1)
    assert (recs[boss_clear]["cp_r"], recs[boss_clear]["tgt_health"][2], recs[boss_clear]["tgt_deflect"][2]) == (HIT_DEFLECT, 20, 1)
    assert (recs[boss_set]["cp_r"], recs[boss_set]["tgt_health"][2]) == (HIT_DAMAGE, 20 - wcfg("pistol")["damage"])
    assert (recs[plain]["cp_r"], recs[plain]["tgt_health"][2]) == (HIT_DAMAGE, 20 - wcfg("pistol")["damage"])
    dmg = wcfg("sword")["damage"]
    assert (recs[kill_over]["cp_r"], recs[kill_over]["tgt_health"][3], recs[kill_over]["tgt_react"][3]) == (HIT_KILL, 0, 0)
    assert recs[kill_over]["tgt_flags"][3] == TF_DEAD
    assert (recs[kill_exact]["cp_r"], recs[kill_exact]["tgt_health"][3], recs[kill_exact]["tgt_react"][3]) == (HIT_KILL, 3 - dmg, 0)
    assert (recs[survive]["cp_r"], recs[survive]["tgt_health"][3], recs[survive]["tgt_react"][3]) == (HIT_DAMAGE, 4 - dmg, 1)
    assert (recs[none]["cp_r"], recs[none]["tgt_health"][4], recs[none]["tgt_react"][4], recs[none]["tgt_deflect"][4]) == (HIT_NONE, 20, 0, 0)
# ------------------------------------------------------------------------------------------------ the Melee_Hitbox (R23.10 to R23.12)
@emulator
def test_the_melee_hitbox_is_offset_from_the_hitbox_center_and_mirrored_when_facing_left(built):
    """For the sword, the spear and the pickaxe, both facings: 1 pixel targets on each side of each edge of the box. Only the two inside pixels of an axis are hit (R23.25's rule: any pixel)."""
    s = DScript()
    s.room(built)
    runs = []
    for name in ("sword", "spear", "pickaxe"):
        c = wcfg(name)
        for left in (False, True):
            x0, y0, x1, y1 = melee_box(c, left)
            for axis in ("x", "y"):
                if axis == "x":
                    ty = (y0 + y1) // 2
                    pts = [(x0 - 1, ty), (x0, ty), (x1, ty), (x1 + 1, ty)]
                else:
                    tx = (x0 + x1) // 2
                    pts = [(tx, y0 - 1), (tx, y0), (tx, y1), (tx, y1 + 1)]
                equip(s, name, left)
                for i, (x, y) in enumerate(pts):
                    s.target(i, x, y, health=20)
                idx = [s.dframe(0, True) for _ in range(c["startup"] + 2)]
                runs.append((name, left, axis, c, idx))
    recs = play(built, s.steps)
    for name, left, axis, c, idx in runs:
        last = recs[idx[-1]]
        assert last["tgt_health"][:4] == [20, 20 - c["damage"], 20 - c["damage"], 20], (name, left, axis, last["tgt_health"])
        assert last["tgt_flags"][:4] == [TF_ACTIVE, TF_ACTIVE | TF_SWUNG, TF_ACTIVE | TF_SWUNG, TF_ACTIVE], (name, left, axis)
        first = next(k for k, i in enumerate(idx) if recs[i]["tgt_health"][1] < 20)
        assert first == c["startup"], (name, left, axis)                  # nothing before the active frames (R23.11)
@emulator
def test_a_target_wider_than_a_pixel_is_hit_when_any_pixel_of_it_is_in_the_box(built):
    s = DScript()
    s.room(built)
    c = wcfg("sword")
    x0, y0, x1, y1 = melee_box(c, False)
    equip(s, "sword")
    s.target(0, x0 - 5, y0, w=6, h=1)         # covers x0 - 5 .. x0: one pixel inside
    s.target(1, x0 - 6, y0, w=6, h=1)         # covers x0 - 6 .. x0 - 1: none
    s.target(2, x1, y1, w=9, h=9)             # the last pixel of the box is the first of the target
    s.target(3, x1 + 1, y1, w=9, h=9)         # one pixel past
    s.target(4, x0 - 40, y0 - 40, w=200, h=200)    # a huge hitbox around everything
    idx = [s.dframe(0, True) for _ in range(c["startup"] + 1)]
    recs = play(built, s.steps)
    h = recs[idx[-1]]["tgt_health"]
    assert [v < 20 for v in h] == [True, False, True, False, True], h
# ------------------------------------------------------------------------------------------------ the Swing timeline (R23.11)
@emulator
def test_a_target_in_the_box_is_hit_only_on_an_active_frame(built):
    """The target enters the box for exactly one frame f. It is hit iff f is an active frame: not in the startup frames, not in the recovery frames, not after the Swing."""
    s = DScript()
    s.room(built)
    runs = []
    for name in ("sword", "spear", "pickaxe"):
        c = wcfg(name)
        total = c["startup"] + c["active"] + c["recovery"]
        x0, y0, x1, y1 = melee_box(c, False)
        for f in range(total):
            equip(s, name)
            s.target(0, 200, 5, health=20)
            idx = []
            for k in range(total):
                w = []
                if k == f:
                    w = s.move(0, x0 + 1, y0 + 1)
                elif k == f + 1:
                    w = s.move(0, 200, 5)
                idx.append(s.dframe(0, k == 0, w=w))
            runs.append((name, f, c, idx))
    recs = play(built, s.steps)
    for name, f, c, idx in runs:
        want = c["startup"] <= f < c["startup"] + c["active"]
        got = recs[idx[-1]]["tgt_health"][0]
        assert got == (20 - c["damage"] if want else 20), (name, f, got)
        if want:
            assert recs[idx[f]]["tgt_health"][0] == 20 - c["damage"], (name, f)     # on that very frame
@emulator
def test_the_attacking_flag_is_set_for_the_whole_swing_and_a_second_swing_hits_again(built):
    """R23.11: the Swing holds the attacking qualifier. R23.19: each target loses Health at most once per Swing, and a new Swing may hit it again."""
    s = DScript()
    s.room(built)
    c = wcfg("sword")
    x0, y0, x1, y1 = melee_box(c, False)
    cycle = c["startup"] + c["active"] + c["recovery"]
    equip(s, "sword")
    s.target(0, x0 + 2, y0 + 2, health=100)
    s.target(1, x0 + 5, y0 + 5, w=6, h=6, health=100)
    idx = [s.dframe(0, True) for _ in range(2 * cycle + c["startup"] + 1)]
    recs = play(built, s.steps)
    for k, i in enumerate(idx):
        swings_done = k // cycle
        phase = k % cycle
        in_swing = True                                   # the button is held, so a new Swing starts on the frame the last one ends
        assert recs[i]["ph_flags"] & ATTACKING, k
        want = 100 - c["damage"] * (swings_done + (1 if phase >= c["startup"] else 0))
        assert recs[i]["tgt_health"][:2] == [want, want], (k, recs[i]["tgt_health"])
    assert recs[idx[-1]]["tgt_health"][0] == 100 - 3 * c["damage"]
# ------------------------------------------------------------------------------------------------ hybrid Swing (R23.36)
@emulator
def test_the_hybrid_swing_creates_its_projectile_once_on_the_first_active_frame_and_both_hits_land(built):
    s = DScript()
    s.room(built)
    c = wcfg("pickaxe")
    x0, y0, x1, y1 = melee_box(c, False)
    equip(s, "pickaxe")
    ammo0 = len(s.steps) - 1
    # the target is in the box and in the path of the bullet: the bullet starts at the front edge at mid-height (y 53), 4 x 4, 3 pixels a frame
    tx, ty, tw, th = x1 - 5, 54, 10, 7
    s.target(0, tx, ty, w=tw, h=th, health=30)
    assert boxes_overlap((tx, ty, tx + tw - 1, ty + th - 1), (x0, y0, x1, y1))
    idx = [s.dframe(0, k == 0) for k in range(12)]       # one Swing: the button is pressed on the first frame only
    recs = play(built, s.steps)
    fx, fy = spawn_point()
    first = c["startup"]                                          # the first active frame
    for k, i in enumerate(idx):
        live = [sl for sl in recs[i]["slots"] if sl["kind"]]
        if k < first:
            assert not live, k                                    # nothing in the startup frames
    # the projectile exists on the first active frame, moved once (it is updated in the frame that makes it)
    r = recs[idx[first]]
    live = [sl for sl in r["slots"] if sl["kind"]]
    assert len(live) == 1 and live[0]["owner"] == PICKAXE and live[0]["kind"] == KIND["bullet"], live
    assert (live[0]["x"], live[0]["y"], live[0]["age"]) == (fx + BULLET_SPEED, fy, 1)
    # the melee hit landed on that frame (R23.12), once
    assert r["tgt_health"][0] == 30 - c["damage"]
    # the bullet reaches the target at the first frame k where its box overlaps it; the projectile hit is a separate hit that lands too (R23.36)
    k_hit = next(k for k in range(first, 12) if boxes_overlap((fx // 16 + BULLET_SPEED // 16 * (k - first + 1) - 2, 51, fx // 16 + BULLET_SPEED // 16 * (k - first + 1) + 1, 54),
                                                         (tx, ty, tx + tw - 1, ty + th - 1)))
    assert k_hit > first
    for k in range(first + 1, k_hit):
        assert recs[idx[k]]["tgt_health"][0] == 30 - c["damage"] and len([sl for sl in recs[idx[k]]["slots"] if sl["kind"]]) == 1, k       # one projectile, no second one
    r = recs[idx[k_hit]]
    assert r["tgt_health"][0] == 30 - 2 * c["damage"]                                  # both hits landed
    assert not [sl for sl in r["slots"] if sl["kind"]]                                 # a projectile that hits is destroyed (R23.4, R23.37)
    assert recs[idx[-1]]["tgt_health"][0] == 30 - 2 * c["damage"]                      # and nothing after
    assert recs[idx[-1]]["wpn_ammo"][SPECIAL_ROWS.index(PICKAXE)] == CFG["special_items"][1]["item_ammo_start"] - 1     # one Item_Ammo for the whole Swing (R23.36)
# ------------------------------------------------------------------------------------------------ projectile against target (R23.4, R23.37, R23.25)
def bullet_center(n, fx=None):
    """The center x pixel of the pistol bullet on frame n of the main loop (n = 0 is the frame of the shot): it moves once in the frame that makes it."""
    fx = fx if fx is not None else spawn_point()[0] // 16
    return fx + (BULLET_SPEED // 16) * (n + 1)
def shot_run(built_, targets, frames=14, extra=None):
    """The pistol fires on frame 0; the targets are given as dicts for target(). Returns (records, per frame indices)."""
    s = DScript()
    s.room(built_)
    equip(s, "pistol")
    for i, t in enumerate(targets):
        s.target(i, **t)
    idx = [s.dframe(0, k == 0) for k in range(frames)]
    return play(built_, s.steps), idx
@emulator
def test_a_projectile_that_hits_a_target_damages_it_once_and_is_destroyed(built):
    pistol = wcfg("pistol")
    t0 = dict(x=80, y=50, w=4, h=8, health=20)
    behind = dict(x=100, y=50, w=4, h=8, health=20)
    recs, idx = shot_run(built, [t0, behind])
    hit = next(n for n in range(14) if boxes_overlap((bullet_center(n) - 2, 51, bullet_center(n) + 1, 54), (80, 50, 83, 57)))
    for n, i in enumerate(idx):
        r = recs[i]
        assert r["tgt_health"][0] == (20 - pistol["damage"] if n >= hit else 20), n          # damaged on the frame of the overlap, once, never again
        assert r["tgt_health"][1] == 20, n                                                    # the one behind is protected: the projectile was destroyed (R23.4)
        live = [sl for sl in r["slots"] if sl["kind"]]
        assert len(live) == (1 if n < hit else 0), n
    assert (recs[idx[hit]]["tgt_srclo"][0], recs[idx[hit]]["tgt_srchi"][0]) == (bullet_center(hit), 0)      # R23.25: the center of the projectile is the Hit_Source
    assert recs[idx[hit]]["tgt_react"][0] == 1 and recs[idx[-1]]["tgt_react"][0] == 1
@emulator
def test_an_armored_or_invulnerable_target_still_destroys_the_projectile_without_damage(built):
    pistol = wcfg("pistol")                                                                   # Armor_Piercing_Level 0
    cases = [dict(x=80, y=50, w=4, h=8, armor=1), dict(x=80, y=50, w=4, h=8, flags=TF_ACTIVE | TF_INVULN), dict(x=80, y=50, w=4, h=8, armor=0)]
    out = []
    for t in cases:
        out.append(shot_run(built, [dict(health=20, **t), dict(x=100, y=50, w=4, h=8, health=20)]))
    hit = next(n for n in range(14) if boxes_overlap((bullet_center(n) - 2, 51, bullet_center(n) + 1, 54), (80, 50, 83, 57)))
    for (recs, idx), t in zip(out, cases):
        r = recs[idx[-1]]
        deflected = t.get("armor", 0) > pistol["pierce"] or bool(t.get("flags", 0) & TF_INVULN)
        assert r["tgt_health"][0] == (20 if deflected else 20 - pistol["damage"]), t
        assert (r["tgt_deflect"][0], r["tgt_react"][0]) == ((1, 0) if deflected else (0, 1)), t
        assert r["tgt_health"][1] == 20 and not [sl for sl in r["slots"] if sl["kind"]], t     # destroyed either way (R23.37, R26.11, R26.12)
        assert not [sl for sl in recs[idx[hit - 1]]["slots"] if not sl["kind"]][:0]
@emulator
def test_a_projectile_passes_targets_it_does_not_overlap_and_inactive_targets(built):
    # one target too low (y 55 is below the bullet's last row 54), one too high (y 40..50), one inactive but in the path: the bullet flies on and is not destroyed by them
    recs, idx = shot_run(built, [dict(x=70, y=55, w=8, h=8, health=20), dict(x=70, y=40, w=8, h=11, health=20), dict(x=70, y=50, w=8, h=8, health=20, flags=0)], frames=10)
    for i in idx:
        assert recs[i]["tgt_health"][:3] == [20, 20, 20]
    assert len([sl for sl in recs[idx[-1]]["slots"] if sl["kind"]]) == 1
    # y edges: the bullet occupies rows 51 to 54; a target ending on row 51 or starting on row 54 is hit
    for ty, th, hit in ((45, 7, True), (45, 6, False), (54, 5, True), (55, 5, False)):
        recs, idx = shot_run(built, [dict(x=80, y=ty, w=4, h=th, health=20)], frames=12)
        assert (recs[idx[-1]]["tgt_health"][0] < 20) == hit, (ty, th)
@emulator
def test_a_projectile_hits_the_lowest_indexed_of_two_targets_it_overlaps_on_the_same_frame(built):
    recs, idx = shot_run(built, [dict(x=200, y=10, health=20), dict(x=80, y=50, w=4, h=8, health=20), dict(x=200, y=10, health=20), dict(x=79, y=50, w=6, h=8, health=20)])
    assert recs[idx[-1]]["tgt_health"][:4] == [20, 20 - wcfg("pistol")["damage"], 20, 20]
@emulator
def test_a_projectile_damages_at_the_edge_pixels_of_both_boxes(built):
    # the bullet box is x center-2 to center+1: with the bullet center on 77 the box ends on 78; a target starting on 79 is not hit on that frame
    n = next(n for n in range(14) if bullet_center(n) == 77)
    recs, idx = shot_run(built, [dict(x=79, y=50, w=4, h=8, health=20), dict(x=78, y=50, w=4, h=8, health=20)], frames=n + 1)
    assert recs[idx[n]]["tgt_health"][:2] == [20, 20 - wcfg("pistol")["damage"]]
    assert recs[idx[n - 1]]["tgt_health"][:2] == [20, 20]
# ------------------------------------------------------------------------------------------------ P14 and the armor property, random sequences against a model (R23.19, R26.24, R26.25)
class SwingModel:
    """The Swing and damage rules of R23.10 to R23.12, R23.19, R26.12, R26.13, R26.25 for a Weapon pressed on every frame; no projectile."""
    def __init__(self, cfg, left, targets):
        self.cfg, self.left = cfg, left
        self.t = [dict(t) for t in targets]
        self.cycle = cfg["startup"] + cfg["active"] + cfg["recovery"]
    def frame(self, f, moves):
        for i, (x, y) in moves.items():
            self.t[i]["x"], self.t[i]["y"] = x, y
        k = f % self.cycle
        c = self.cfg
        if c["startup"] <= k < c["startup"] + c["active"]:
            if k == c["startup"]:
                for t in self.t:
                    t["swung"] = False
            box = melee_box(c, self.left)
            for t in self.t:
                if t["health"] > 0 and not t["swung"] and boxes_overlap(box, (t["x"], t["y"], t["x"] + t["w"] - 1, t["y"] + t["h"] - 1)):
                    t["swung"] = True
                    if hits_armor(c["pierce"], t["armor"]):
                        t["health"] = max(0, t["health"] - c["damage"])
        return [t["health"] for t in self.t]
@emulator
def test_each_target_loses_health_at_most_once_per_swing_and_armor_blocks_whole_hits_random_sequences(built5):
    rng = random.Random(14)
    s = DScript()
    s.room(built5)
    runs = []
    for n in range(24):
        name = rng.choice(["sword", "spear"])
        c = wcfg(name)
        left = rng.random() < 0.5
        cycle = c["startup"] + c["active"] + c["recovery"]
        frames = 4 * cycle if name == "sword" else 4 * cycle                  # the spear has 5 uses: 4 Swings fit
        x0, y0, x1, y1 = melee_box(c, left)
        targets = [dict(x=rng.randint(x0 - 14, x1 + 6), y=rng.randint(y0 - 14, y1 + 6), w=rng.randint(1, 12), h=rng.randint(1, 12), armor=rng.choice([0, 0, 1, 2, 3]),
                        health=rng.randint(4, 40), swung=False) for _ in range(NT)]
        equip(s, name, left)
        for i, t in enumerate(targets):
            s.target(i, t["x"], t["y"], t["w"], t["h"], t["armor"], t["health"])
        moves = {f: {rng.randrange(NT): (rng.randint(x0 - 14, x1 + 6), rng.randint(y0 - 14, y1 + 6)) for _ in range(rng.randint(1, 2))} for f in range(frames) if rng.random() < 0.3}
        idx = []
        for f in range(frames):
            w = [x for i, (mx, my) in moves.get(f, {}).items() for x in s.move(i, mx, my)]
            idx.append(s.dframe(0, True, w=w))
        runs.append((name, c, left, targets, moves, idx))
    recs = play(built5, s.steps)
    for name, c, left, targets, moves, idx in runs:
        model = SwingModel(c, left, targets)
        prev = [t["health"] for t in targets]
        loss_in_swing = {}
        for f, i in enumerate(idx):
            want = model.frame(f, moves.get(f, {}))
            got = recs[i]["tgt_health"]
            assert got == want, (name, left, f, got, want)
            swing_no = f // model.cycle
            for t in range(NT):
                if got[t] < prev[t]:
                    loss_in_swing[(swing_no, t)] = loss_in_swing.get((swing_no, t), 0) + 1
                    assert prev[t] - got[t] <= c["damage"]
            prev = got
        assert all(v == 1 for v in loss_in_swing.values()), loss_in_swing               # P14: at most once per Swing
# ------------------------------------------------------------------------------------------------ cycles (design 3.4 row "Projectiles (4 + 8) and hit tests", 1,500)
# Measured (guide part D): swing_step on the first active frame of the pickaxe with 5 targets in the box (clear, swing projectile, 5 hits), on a later active frame with 5 fresh targets and
# with none in range; proj_hit_targets with 4 live projectiles and 5 targets (no overlap, x overlap only, 4 hits). Tracked, not a design row: the ceilings are above the figures of the guide.
# Part E (lazy y box, one ascending pass over the targets): hit pass 2,027 / 3,863 / 3,403 (part D: 2,287 / 4,707 / 4,469); the Swing figures are unchanged. The hit pass of a game frame is the one inside proj_update.
# Task 10.2 part F: the targets are pool Enemies (box built once a pass and cached). Ceilings reset to the measurement plus about 5 percent; before: 3700, 2700, 1000, 2100, 4000, 3500 (part E figures 2,027 / 3,863 / 3,403).
CEILING_D = {"swing_first": 6040, "swing_later": 5020, "swing_idle": 1990, "hits_none": 3350, "hits_x_only": 6530, "hits_four": 5530}
@emulator
def test_cycles_of_the_swing_and_the_hit_pass_are_measured_and_tracked(built5):
    s = DScript(grants=[AB_DYNAMITE])
    s.room(built5)
    c = wcfg("pickaxe")
    x0, y0, x1, y1 = melee_box(c, False)
    new_game(s)
    base = [s.add(OP_HAS, a) for a in (AB_DYNAMITE, 0, 15)]
    first, later, idle, nones, xonly, fours = [], [], [], [], [], []
    for rep in range(3):
        # a Swing of the pickaxe in its first active frame (swing timer = active frames), 5 targets in the box
        equip(s, "pickaxe")
        for i in range(NT):
            s.target(i, x0 + 2 * i, y0 + 2 * i, w=3, h=3, health=250)
        first.append(s.swing_step(w=[("wpn_swing_phase", 0, ACTIVE, 1), ("wpn_swing_timer", 0, c["active"], 1), ("wpn_fire_id", 0, PICKAXE, 1)]))
        # a later active frame, 5 fresh (not yet hit) targets in the box: five hits
        equip(s, "pickaxe")
        for i in range(NT):
            s.target(i, x0 + 2 * i, y0 + 2 * i, w=3, h=3, health=250)
        later.append(s.swing_step(w=[("wpn_swing_phase", 0, ACTIVE, 1), ("wpn_swing_timer", 0, c["active"] - 1, 1), ("wpn_fire_id", 0, PICKAXE, 1)]))
        # a later active frame with nobody in range
        for i in range(NT):
            s.target(i, 200, 5 + 10 * i, w=3, h=3, health=250)
        idle.append(s.swing_step(w=[("wpn_swing_phase", 0, ACTIVE, 1), ("wpn_swing_timer", 0, c["active"] - 1, 1), ("wpn_fire_id", 0, PICKAXE, 1)]))
        # the hit pass: 4 live bullets and 5 targets; no x overlap (far to the right), x overlap only (below the bullets), 4 hits (one target under each bullet)
        s.proj_init()
        for i in range(4):
            s.slot(i, KIND["bullet"], (30 + 30 * i) * 16 + 8, 20 * 16 + 8, owner=PISTOL)
        for i in range(NT):
            s.target(i, 200 + 10 * i, 16, w=8, h=10, health=250)       # beyond every bullet in x: the cheapest case, every target is rejected on the x extent
        nones.append(s.hits())
        for i in range(NT):
            s.target(i, 0, 22, w=250, h=3, health=250)       # x overlaps every bullet, y (22 to 24) does not reach the bullet rows 18 to 21
        xonly.append(s.hits())
        for i in range(NT):
            s.target(i, 30 * i + 25, 16, w=10, h=10, health=250)
        fours.append(s.hits())
    recs = play(built5, s.steps)
    good = lambda idx: [recs[i]["cycles"] for i in idx if recs[i]["cycles"]]
    tramp = max(good(base)) - ABILITY_HAS_BODY
    worst = {k: max(good(v)) - tramp for k, v in (("swing_first", first), ("swing_later", later), ("swing_idle", idle), ("hits_none", nones), ("hits_x_only", xonly), ("hits_four", fours))}
    print("cycles of the Swing and the hit pass (net of the trampoline,", tramp, "):", worst)
    assert recs[first[0]]["tgt_health"][:NT] == [250 - c["damage"]] * NT                      # the cases did what their names say
    assert recs[later[0]]["tgt_health"][:NT] == [250 - c["damage"]] * NT
    assert recs[idle[0]]["tgt_health"][:NT] == [250] * NT
    assert recs[nones[0]]["tgt_health"][:NT] == [250] * NT and len([sl for sl in recs[nones[0]]["slots"] if sl["kind"]]) == 4
    assert recs[xonly[0]]["tgt_health"][:NT] == [250] * NT and len([sl for sl in recs[xonly[0]]["slots"] if sl["kind"]]) == 4
    assert len([sl for sl in recs[fours[0]]["slots"] if sl["kind"]]) == 0 and sum(250 - h for h in recs[fours[0]]["tgt_health"][:NT]) == 4 * wcfg("pistol")["damage"]
    for k, v in worst.items():
        assert 0 < v <= CEILING_D[k], (k, v)
# ================================================================================================ part E: homing, detonation, the OAM draw and combat_frame (engine/src/combat.s, proj.s)
# Expected values come from R23.6, R23.24 to R23.26, R23.34, R23.37, R23.38, R26.23 (each target has its own armor test), the configuration of games/combat_probe and Python models written from
# them; none is read from a run. Decisions of task 10.1 that the tests state: the square of a detonation covers the pixels center - 16 x radius to center + 16 x radius - 1 (the convention of
# the hitbox, first pixel center - half the size); the Camera_View is 256 x 208 pixels at (cam_x, vcam_y); a target in the Camera_View is one whose hitbox overlaps it, its center is its first
# pixel plus half its size; a projectile that overlaps a target and a solid Metatile on the same frame hits the target; a homing projectile turns, then moves.
OP_CFRAME, OP_DRAW = 24, 25
SEEKER, GRENADE_K, BULLET_K = KIND["seeker"], KIND["grenade"], KIND["bullet"]
SEEKER_W = wcfg("flare")                              # damage 1, Armor_Piercing_Level 0
DYN_W = wcfg("dynamite_blast")                        # damage 8, Armor_Piercing_Level 1
SEEKER_TURN = PROJ["seeker"]["turn_rate"]             # 3 steps a frame
SEEKER_SPEED = PROJ["seeker"].get("speed", 32)        # R23.24 default
SEEKER_FUSE = PROJ["seeker"]["detonation"].get("fuse", 60)
GRENADE_FUSE = GRENADE["detonation"]["fuse"]
GRENADE_RADIUS = GRENADE["detonation"]["radius"]
class EScript(DScript):
    def cframe(self, pad=0, press=True, w=()):
        """combat_frame(pad, press): wpn_frame, the attack press, swing_step, proj_update."""
        return self.add(OP_CFRAME, pad, 1 if press else 0, w=w)
    def draw(self, w=()):
        return self.add(OP_DRAW, w=w)
    @staticmethod
    def view(cam_x=0, cam_y=0):
        return [("cam_x", 0, cam_x, 2), ("vcam_y", 0, cam_y, 2)]
    def hslot(self, i, kind, cx, cy, vx=0, vy=0, owner=PISTOL, age=1, head=0, fx=0, fy=0, tgt=0x7F):
        """A live slot whose center is the pixel (cx, cy) plus fx and fy sixteenths, with a valid heading (age 1 or more) and the target it found last (tgt, $7F none; Player slots only)."""
        self.slot(i, kind, cx * 16 + fx, cy * 16 + fy, vx, vy, owner, age)
        return self.add(0, w=[("proj_head", i, head, 1), ("proj_tgt", i, tgt, 1)])
    def nobody(self):
        return [self.add(0, w=[("enemy_state", i, 0, 1)]) for i in range(NT)]
def ideal_step(ex, ey):
    """The heading of the vector (ex, ey), y up, as a step of the 64-step circle (0 right, 16 up)."""
    return round(math.atan2(ey, ex) / (2 * math.pi) * 64) % 64
def turned(h, t, rate):
    """R23.34: the heading h turned toward t the short way by at most rate steps."""
    d = (t - h) % 64
    if d == 0:
        return h
    return (h + min(d, rate)) % 64 if d <= 32 else (h - min(64 - d, rate)) % 64
def circ(a, b):
    d = (a - b) % 64
    return min(d, 64 - d)
def center_px(slot):
    return slot["x"] >> 4, slot["y"] >> 4
def velocity(speed, step):
    """The velocity (1/16 px/frame) of a heading step at a speed, as exact reals (R23.24: the speed along the heading is the configured one)."""
    a = step * 2 * math.pi / 64
    return speed * math.cos(a), -speed * math.sin(a)
# ------------------------------------------------------------------------------------------------ homing (R23.34)
def homing_run(built_, targets, cx=60, cy=60, head=0, frames=12, view=(0, 0), speed=SEEKER_SPEED):
    """A seeker whose heading is `head` and whose velocity is that heading's, updated `frames` times; returns the slot of every frame (the first is the start). It is the only homing
    projectile, so in the round-robin of design 5.5 it searches for the nearest target in every update."""
    s = EScript()
    s.room(built_)
    new_game(s)
    s.proj_init()
    for i, t in enumerate(targets):
        s.target(i, **t)
    vx, vy = velocity(speed, head)
    s.hslot(0, SEEKER, cx, cy, round(vx), round(vy), owner=FLARE, head=head)
    s.add(0, w=EScript.view(*view))
    idx = [s.update() for _ in range(frames)]
    recs = play(built_, s.steps)
    return recs, idx
@emulator
def test_a_homing_projectile_turns_toward_the_target_by_at_most_the_turn_rate_and_then_holds_it(built):
    # target up and to the left: the vector from the start is 20.7 steps from the heading 0, so it takes 7 frames at 3 steps a frame; the target is passed on the way, so the bearing changes
    recs, idx = homing_run(built, [dict(x=40, y=20, w=1, h=1)], frames=16)
    prev_slot = {"x": 60 * 16, "y": 60 * 16}
    prev_head = 0
    deltas = []
    for n, i in enumerate(idx):
        r = recs[i]
        head = r["proj_head"][0]
        ex, ey = 40 - (prev_slot["x"] >> 4), (prev_slot["y"] >> 4) - 20                 # from the position before this frame's move
        ideal = ideal_step(ex, ey)
        # the turn of R23.34: the ideal heading is within one step of what the table finds (the bearing is a 5 bit ratio), the rate is exact
        allowed = {turned(prev_head, t, SEEKER_TURN) for t in (ideal - 1, ideal, ideal + 1)}
        assert head in allowed, (n, prev_head, head, ideal)
        assert circ(head, prev_head) <= SEEKER_TURN, n
        if circ(prev_head, ideal) > SEEKER_TURN + 1:
            assert circ(head, prev_head) == SEEKER_TURN, (n, prev_head, head)          # far from the bearing: the full rate, toward it
        deltas.append(circ(head, prev_head))
        # the velocity follows the heading at the configured speed (within 1/16 px/frame on each axis), and the slot moves by it
        sl = r["slots"][0]
        vx, vy = velocity(SEEKER_SPEED, head)
        if head != prev_head:
            assert abs(sl["vx"] - vx) <= 1 and abs(sl["vy"] - vy) <= 1, (n, head, sl["vx"], sl["vy"])
        assert (sl["x"], sl["y"]) == (prev_slot["x"] + sl["vx"], prev_slot["y"] + sl["vy"]), n
        prev_slot, prev_head = sl, head
    assert deltas[:6] == [SEEKER_TURN] * 6 and circ(prev_head, ideal_step(40 - (prev_slot["x"] >> 4), (prev_slot["y"] >> 4) - 20)) <= 1
@emulator
def test_a_homing_projectile_takes_the_short_way_round_to_each_side(built):
    for head, target, want_first in ((0, dict(x=60, y=20, w=1, h=1), 3), (0, dict(x=60, y=90, w=1, h=1), 61), (60, dict(x=100, y=60, w=1, h=1), 63), (4, dict(x=20, y=60, w=1, h=1), 7),
                                     (30, dict(x=100, y=60, w=1, h=1), 27)):
        recs, idx = homing_run(built, [target], head=head, frames=1)
        # (60 -> the target on the right, heading 0: 4 steps counterclockwise, limited to 3 steps: 63; 30 -> heading 0 is 30 steps clockwise: 27; the fourth heads for 32 from 4: 7)
        assert recs[idx[0]]["proj_head"][0] == want_first, (head, target)
@emulator
def test_a_homing_projectile_keeps_its_heading_when_no_target_is_in_the_camera_view(built):
    cases = {"no target": ([], (0, 0)), "inactive target": ([dict(x=40, y=20, w=1, h=1, flags=0)], (0, 0)),
             "target left of the view": ([dict(x=40, y=20, w=1, h=1)], (41, 0)), "target right of the view": ([dict(x=40, y=20, w=1, h=1)], (0, 0))}
    cases["target right of the view"] = ([dict(x=300, y=20, w=1, h=1)], (0, 0))
    cases["target above the view"] = ([dict(x=40, y=20, w=1, h=1)], (0, 21))
    cases["target below the view"] = ([dict(x=40, y=240, w=1, h=1)], (0, 0))
    for name, (targets, view) in cases.items():
        recs, idx = homing_run(built, targets, head=10, frames=10, view=view)
        x, y = 60 * 16, 60 * 16
        vx, vy = round(velocity(SEEKER_SPEED, 10)[0]), round(velocity(SEEKER_SPEED, 10)[1])
        for n, i in enumerate(idx, 1):
            sl = recs[i]["slots"][0]
            assert recs[i]["proj_head"][0] == 10 and (sl["vx"], sl["vy"]) == (vx, vy), (name, n)      # the heading and the velocity are kept
            assert (sl["x"], sl["y"]) == (x + n * vx, y + n * vy), (name, n)
@emulator
def test_a_target_that_overlaps_the_camera_view_by_one_pixel_is_followed(built):
    # the view is x 100 to 355 and y 20 to 227: a 1 x 1 target on the first and last column and row is in, one pixel further out is not
    inside = [(100, 40), (355, 40), (150, 20), (150, 227)]
    outside = [(99, 40), (356, 40), (150, 19), (150, 228)]
    for pos, want in [(p, True) for p in inside] + [(p, False) for p in outside]:
        x, y = pos
        recs, idx = homing_run(built, [dict(x=x, y=y, w=1, h=1)], cx=130, cy=60, head=0, frames=1, view=(100, 20))
        turned_ = recs[idx[0]]["proj_head"][0] != 0
        assert turned_ == want, pos
    # a wide target that ends on the first column of the view (x 90 to 100, w 11) is in the view and its center is its first pixel plus half its width
    recs, idx = homing_run(built, [dict(x=90, y=20, w=11, h=1)], cx=130, cy=60, head=32, frames=1, view=(100, 20))
    assert recs[idx[0]]["proj_head"][0] != 32
@emulator
def test_the_nearest_target_by_distance_is_followed_and_the_lowest_index_wins_a_tie(built):
    # target 0: 100 px to the right, level (distance 100); target 1: 60 right and 60 up (distance 84.9: nearer, though farther by the sum 120 and nearer by the larger axis 60 than 100)
    recs, idx = homing_run(built, [dict(x=160, y=60, w=1, h=1), dict(x=120, y=0, w=1, h=1)], cx=60, cy=60, head=0, frames=1)
    assert recs[idx[0]]["proj_head"][0] == turned(0, ideal_step(60, 60), SEEKER_TURN)
    # and the other way round: 100 level to the right against 70 right and 70 up (99.0): the nearer is the diagonal; against 72 and 72 (101.8) the level one is nearer
    recs, idx = homing_run(built, [dict(x=130, y=-10 + 0, w=1, h=1) if False else dict(x=130, y=0, w=1, h=1), dict(x=160, y=60, w=1, h=1)], cx=60, cy=60, head=0, frames=1)
    assert recs[idx[0]]["proj_head"][0] == turned(0, ideal_step(70, 60), SEEKER_TURN)
    recs, idx = homing_run(built, [dict(x=132, y=0, w=1, h=1), dict(x=160, y=60, w=1, h=1)], cx=60, cy=60, head=32, frames=1)     # (72, 60): 93.7 against 100: still the diagonal
    assert recs[idx[0]]["proj_head"][0] == turned(32, ideal_step(72, 60), SEEKER_TURN)
    # a tie: one target 40 above, one 40 below the projectile: the lower index is followed (the projectile turns toward it)
    up, down = dict(x=120, y=20, w=1, h=1), dict(x=120, y=100, w=1, h=1)
    for first, second, want in ((down, up, 61), (up, down, 3)):
        recs, idx = homing_run(built, [first, second], cx=60, cy=60, head=0, frames=1)
        assert recs[idx[0]]["proj_head"][0] == want
    # an inactive nearer target and one outside the view are skipped
    recs, idx = homing_run(built, [dict(x=70, y=40, w=1, h=1, flags=0), dict(x=62, y=60, w=1, h=1), dict(x=120, y=100, w=1, h=1)], cx=60, cy=60, head=0, frames=1, view=(65, 0))
    assert recs[idx[0]]["proj_head"][0] == turned(0, ideal_step(60, -40), SEEKER_TURN)         # the third target; the second is left of the view, the first inactive
@emulator
def test_two_homing_projectiles_search_and_steer_every_other_frame_in_turn(built):
    # task 10.2 part F (design 5.5): at most 2 live homing projectiles; the one whose turn it is searches for the nearest target and steers toward it (frame f: slot (f - 1) mod 2 from a new
    # game); the other keeps its heading and its velocity and moves on, and its turn comes in the next frame, so each steers every other frame. The model is run against the recorded
    # positions of every frame. (Before part F four projectiles all steered every frame, the others toward the target they had found last.)
    starts = [(20, 80, 0), (236, 80, 32)]                                         # inside the 256 x 96 Room for the 10 frames (2 pixels a frame)
    targets = [(40, 20), (220, 20), (128, 48)]                                    # none is reached in the 10 frames (an impact would detonate the seeker)
    frames = 10
    s = EScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    for i, (x, y) in enumerate(targets):
        s.target(i, x=x, y=y, w=1, h=1, health=250)
    for i, (x, y, h) in enumerate(starts):
        vx, vy = velocity(SEEKER_SPEED, h)
        s.hslot(i, SEEKER, x, y, round(vx), round(vy), owner=FLARE, head=h)
    s.add(0, w=EScript.view(0, 0))
    idx = [s.update() for _ in range(frames)]
    recs = play(built, s.steps)
    prev = {"slots": [dict(x=x * 16, y=y * 16, vx=round(velocity(SEEKER_SPEED, h)[0]), vy=round(velocity(SEEKER_SPEED, h)[1])) for x, y, h in starts], "heads": [h for _, _, h in starts]}
    found = [None, None]
    steers = [0, 0]
    for f, i in enumerate(idx, 1):
        searcher = (f - 1) % 2
        px, py = prev["slots"][searcher]["x"] >> 4, prev["slots"][searcher]["y"] >> 4
        found[searcher] = min(range(len(targets)), key=lambda t: ((targets[t][0] - px) ** 2 + (targets[t][1] - py) ** 2, t))
        # proj_tgt: bits 0 to 6 the target found last ($7F none), bit 7 on the slot that searched in this update only
        assert recs[i]["proj_tgt"][:2] == [(0x7F if t is None else t) | (0x80 if k == searcher else 0) for k, t in enumerate(found)], (f, recs[i]["proj_tgt"][:2], found)
        other = 1 - searcher
        assert recs[i]["proj_head"][other] == prev["heads"][other], f                  # not its turn: the heading is kept
        sl, before = recs[i]["slots"][other], prev["slots"][other]
        assert (sl["vx"], sl["vy"]) == (before["vx"], before["vy"]) and (sl["x"], sl["y"]) == (before["x"] + before["vx"], before["y"] + before["vy"]), f      # and it moves on at its velocity
        tx, ty = targets[found[searcher]]
        ideal = ideal_step(tx - px, py - ty)
        head, was = recs[i]["proj_head"][searcher], prev["heads"][searcher]
        assert head in {turned(was, t, SEEKER_TURN) for t in (ideal - 1, ideal, ideal + 1)}, (f, searcher, was, head, ideal)
        steers[searcher] += head != was
        prev = {"slots": recs[i]["slots"], "heads": list(recs[i]["proj_head"][:2])}
    assert all(sl["kind"] == SEEKER for i in idx for sl in recs[i]["slots"][:2]), [[(sl["kind"], sl["x"] >> 4, sl["y"] >> 4) for sl in recs[i]["slots"][:2]] for i in idx]
    assert steers[0] >= 4 and steers[1] >= 4, steers                                   # each of the two turned in (about) every other frame of the 10: 5 turns each at most


@emulator
def test_a_press_that_would_leave_more_than_2_live_homing_projectiles_is_refused_with_no_ammo_spent_and_no_state_change(built):
    # the gate refuses it like the projectile maximum: nothing is created, no use is spent, the fire timer and the Player's flags are untouched (P15). One wisp a press: 2 are created, the 3rd
    # press is refused, and a press is allowed again when a wisp is gone.
    s = PScript()
    s.room(built)
    equip(s, "wisp")
    presses = [s.pframe() for _ in range(3)]
    s.add(0, w=[("proj_kind", 0, 0, 1)])                                           # slot 0 is gone: 1 live wisp
    again = s.pframe()
    # wisp_pair makes 2 a press: refused when one wisp is live (1 + 2 > 2), allowed with none
    equip(s, "wisp_pair")
    pair = [s.pframe() for _ in range(2)]
    equip(s, "wisp_pair")
    s.slot(0, SEEKER, 60 * 16, 40 * 16, owner=FLARE)
    one_live = s.pframe()
    # the bullet is not homing: a pistol press is allowed with 2 live wisps
    equip(s, "pistol")
    s.slot(0, SEEKER, 60 * 16, 40 * 16, owner=FLARE)
    s.slot(1, SEEKER, 80 * 16, 40 * 16, owner=FLARE)
    bullet = s.pframe()
    recs = play(built, s.steps)
    uses = [recs[i]["wpn_tmp_val"] for i in presses]
    assert [recs[i]["cp_n"] for i in presses] == [1, 1, 0]
    assert recs[presses[2]]["cp_r"] != SHOT and sum(1 for sl in recs[presses[2]]["slots"][:4] if sl["kind"]) == 2
    assert uses[0] - uses[1] == 1 and uses[1] == uses[2]                              # no use spent by the refused press (a use is one unit of wpn_tmp_val)
    assert recs[presses[2]]["wpn_since_shot"] == recs[presses[1]]["wpn_since_shot"] + 1       # the fire timer kept running: the refused press changed nothing
    assert recs[presses[2]]["ph_flags"] == recs[presses[1]]["ph_flags"]
    assert recs[again]["cp_n"] == 1
    assert [recs[i]["cp_n"] for i in pair] == [2, 0] and recs[pair[1]]["wpn_tmp_val"] == recs[pair[0]]["wpn_tmp_val"]
    assert recs[one_live]["cp_n"] == 0 and sum(1 for sl in recs[one_live]["slots"][:4] if sl["kind"]) == 1
    assert recs[bullet]["cp_n"] == 1
@emulator
def test_the_search_turn_skips_free_slots_and_projectiles_that_do_not_home(built):
    # slot 0 a bullet, slot 2 free, slots 1 and 3 seekers: the searches alternate 1, 3, 1, 3 (the turn goes over the live homing projectiles only); the target moves between frames,
    # so a seeker that did not search keeps the index it found and the one that searched takes the nearest
    s = EScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    s.target(0, x=60, y=20, w=1, h=1, health=250)
    s.target(1, x=200, y=20, w=1, h=1, health=250)
    s.hslot(0, BULLET_K, 20, 70, vx=0, vy=0, owner=PISTOL)
    s.hslot(1, SEEKER, 130, 60, owner=FLARE, head=16)
    s.hslot(3, SEEKER, 140, 60, owner=FLARE, head=16)
    s.add(0, w=EScript.view(0, 0))
    idx = []
    for f in range(4):
        xs = (120, 230) if f % 2 == 0 else (30, 150)                             # even frames: target 0 is the nearer to both seekers; odd frames: target 1 is
        s.add(0, w=s.move(0, xs[0], 20) + s.move(1, xs[1], 20))
        idx.append(s.update())
    recs = play(built, s.steps)
    got = [recs[i]["proj_tgt"][:4] for i in idx]
    # slot 1 searches on the even frames (target 0 nearest) and keeps 0 on the odd ones although target 1 is nearer then; slot 3 searches on the odd frames (target 1) and keeps it
    assert [g[1] for g in got] == [0x80, 0, 0x80, 0] and [g[3] for g in got] == [0x7F, 0x81, 1, 0x81], got       # bit 7: the slot that searched in that update
    assert all(g[0] == 0x7F and g[2] == 0x7F for g in got), got                 # no search for the bullet or the free slot
@emulator
def test_a_spawned_homing_projectile_takes_its_first_heading_from_the_aim(built):
    s = EScript()
    s.room(built)
    cases = []
    for left in (False, True):
        for pad, aim in ((0, FORWARD), (UP | (LEFT if left else RIGHT), UP_FORWARD), (UP, UP_AIM), (DOWN | (LEFT if left else RIGHT), DOWN_FORWARD)):
            new_game(s, left=left)
            s.grant(AB_FLARE)
            s.proj_init()
            s.spawn(FLARE, aim)
            idx = s.update()
            cases.append((left, aim, idx))
    recs = play(built, s.steps)
    base = {FORWARD: 0, UP_FORWARD: 8, UP_AIM: 16, DOWN_FORWARD: 56}
    for left, aim, i in cases:
        want = base[aim] if not left else (32 - base[aim]) % 64              # mirrored about the vertical axis
        assert recs[i]["proj_head"][0] == want, (left, aim)
# ------------------------------------------------------------------------------------------------ detonation (R23.6, R23.26, R23.38, R26.23)
def square(cx, cy, radius):
    """The pixels of the detonation square (R23.26): side 2 x radius Metatiles, first pixel center - 16 x radius."""
    return cx - 16 * radius, cy - 16 * radius, cx + 16 * radius - 1, cy + 16 * radius - 1
def det_run(built_, targets, slot, cells=None, view=(0, 0), updates=1, boss_vuln=1):
    """A grenade (or any slot given as keyword arguments for hslot) and the targets; `updates` calls of proj_update; the records after each."""
    s = EScript()
    s.room(built_, cells)
    new_game(s)
    s.proj_init()
    for i, t in enumerate(targets):
        s.target(i, boss_vuln=boss_vuln, **t)
    s.add(0, w=EScript.view(*view))
    s.hslot(**slot)
    idx = [s.update() for _ in range(updates)]
    return play(built_, s.steps), idx
GRENADE_AT = dict(i=0, kind=GRENADE_K, cx=100, cy=40, owner=DYNAMITE, age=GRENADE_FUSE - 1)
@emulator
def test_a_detonation_after_the_fuse_hurts_exactly_the_targets_that_overlap_the_square(built5):
    x0, y0, x1, y1 = square(100, 40, GRENADE_RADIUS)
    assert (x0, x1, y0, y1) == (68, 131, 8, 71)
    # five 1 x 1 targets on and just outside the edges of the square, on each axis; then a wide target that overlaps the square by one pixel
    scenarios = [[(131, 40, 1, 1), (132, 40, 1, 1), (68, 40, 1, 1), (67, 40, 1, 1), (100, 40, 1, 1)],
                 [(100, 71, 1, 1), (100, 72, 1, 1), (100, 8, 1, 1), (100, 7, 1, 1), (131, 71, 1, 1)],
                 [(60, 40, 9, 1), (59, 40, 9, 1), (100, 71, 1, 9), (100, 62, 1, 9), (131, 72, 1, 1)],
                 [(131, 71, 5, 5), (132, 72, 5, 5), (64, 4, 5, 5), (63, 3, 5, 5), (140, 90, 1, 1)]]
    for sc in scenarios:
        targets = [dict(x=x, y=y, w=w, h=h, health=100) for x, y, w, h in sc]
        recs, idx = det_run(built5, targets, GRENADE_AT)
        r = recs[idx[0]]
        assert r["slots"][0]["kind"] == 0, sc                                           # the projectile is gone
        for t, (x, y, w, h) in enumerate(sc):
            hit = boxes_overlap((x, y, x + w - 1, y + h - 1), (x0, y0, x1, y1))
            assert r["tgt_health"][t] == (100 - DYN_W["damage"] if hit else 100), (sc, t)
            assert r["tgt_react"][t] == (1 if hit else 0), (sc, t)
            if hit:
                assert (r["tgt_srclo"][t], r["tgt_srchi"][t]) == (100, 0), (sc, t)      # R23.25: the center of the projectile is the Hit_Source
    assert sum(boxes_overlap((x, y, x + w - 1, y + h - 1), (x0, y0, x1, y1)) for sc in scenarios for x, y, w, h in sc) >= 10
@emulator
def test_a_detonation_tests_the_armor_of_each_target_with_the_weapons_piercing_level(built5):
    sc = [dict(x=90, y=30, health=100, armor=0), dict(x=95, y=30, health=100, armor=1), dict(x=100, y=30, health=100, armor=2),
          dict(x=105, y=30, health=100, armor=3), dict(x=110, y=30, health=100, armor=0, flags=TF_ACTIVE | TF_INVULN)]
    recs, idx = det_run(built5, sc, GRENADE_AT)
    r = recs[idx[0]]
    for t, spec_ in enumerate(sc):
        hurt = spec_.get("armor", 0) <= DYN_W["pierce"] and not spec_.get("flags", 0) & TF_INVULN
        assert r["tgt_health"][t] == (100 - DYN_W["damage"] if hurt else 100), t
        assert (r["tgt_react"][t], r["tgt_deflect"][t]) == ((1, 0) if hurt else (0, 1)), t
    assert DYN_W["pierce"] == 1
    # a Boss with the Boss_Vulnerable_Flag clear is deflected, with it set it is hurt; a non-Boss ignores the flag (R32.8)
    for vuln in (0, 1):
        sc = [dict(x=95, y=30, health=100, flags=TF_ACTIVE | TF_BOSS), dict(x=105, y=30, health=100)]
        recs, idx = det_run(built5, sc, GRENADE_AT, boss_vuln=vuln)
        r = recs[idx[0]]
        assert r["tgt_health"][:2] == [100 - (DYN_W["damage"] if vuln else 0), 100 - DYN_W["damage"]], vuln
        assert r["tgt_deflect"][0] == (0 if vuln else 1)
    # inactive targets are never hurt, and a target killed by the blast is defeated once
    sc = [dict(x=95, y=30, health=100, flags=0), dict(x=105, y=30, health=DYN_W["damage"]), dict(x=100, y=30, health=DYN_W["damage"] + 1)]
    recs, idx = det_run(built5, sc, GRENADE_AT)
    r = recs[idx[0]]
    assert r["tgt_health"][:3] == [100, 0, 1] and r["tgt_flags"][1] & TF_DEAD and not r["tgt_flags"][1] & TF_ACTIVE
    assert r["tgt_react"][:3] == [0, 0, 1]                                              # a killing hit has no Hit_Reaction (R26.10)
@emulator
def test_a_detonation_damages_no_player(built):
    s = EScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    s.target(0, x=100, y=40, w=1, h=1, health=100)
    s.hslot(**GRENADE_AT)
    before = s.add(0, w=[("ph_health", 0, 77, 1)])
    s.update()
    after = s.update()
    recs = play(built, s.steps)
    assert recs[after]["ph_health"] == 77 and recs[after]["ph_state"] == GROUNDED
    assert recs[after]["tgt_health"][0] == 100 - DYN_W["damage"]                            # the blast happened, around the Player's position (40, 40) too
@emulator
def test_the_fuse_counts_updates_and_the_projectile_flies_until_then(built):
    # a seeker created now (age 0, no target: it keeps its heading) detonates on its 60th update, not before (R23.6); it flies 2 pixels a frame until then
    recs, idx = det_run(built, [], dict(i=0, kind=SEEKER, cx=20, cy=40, vx=SEEKER_SPEED, owner=FLARE, age=0), updates=SEEKER_FUSE + 1)
    for n, i in enumerate(idx, 1):
        sl = recs[i]["slots"][0]
        assert (sl["kind"] != 0) == (n < SEEKER_FUSE), n
        if n < SEEKER_FUSE:
            assert (sl["age"], sl["x"]) == (n, 20 * 16 + n * SEEKER_SPEED), n
    # a grenade (an arc projectile) in the air: the fuse of 60 is counted in updates too
    recs, idx = det_run(built, [], dict(GRENADE_AT, age=GRENADE_FUSE - 2), updates=2)
    assert [recs[i]["slots"][0]["kind"] != 0 for i in idx] == [True, False]
@emulator
def test_a_detonating_projectile_detonates_on_a_target_and_the_area_damage_replaces_the_direct_hit(built):
    x0, y0, x1, y1 = square(100, 40, GRENADE_RADIUS)
    sc = [dict(x=99, y=39, w=4, h=4, health=100), dict(x=70, y=40, w=1, h=1, health=100), dict(x=140, y=40, w=1, h=1, health=100), dict(x=131, y=71, w=1, h=1, health=100)]
    recs, idx = det_run(built, sc, dict(GRENADE_AT, age=3))
    r = recs[idx[0]]
    assert r["slots"][0]["kind"] == 0
    # the target hit by the projectile takes the Weapon's damage once, like the others in the square (not twice: the area damage replaces the direct hit)
    assert r["tgt_health"][:4] == [100 - DYN_W["damage"], 100 - DYN_W["damage"], 100, 100 - DYN_W["damage"]]
    assert r["tgt_react"][0] == 1
    # the same projectile without a detonation (the pistol's bullet) hurts only the target it touches, with its own damage
    recs, idx = det_run(built, sc, dict(i=0, kind=BULLET_K, cx=100, cy=40, owner=PISTOL, age=3))
    r = recs[idx[0]]
    assert r["tgt_health"][:4] == [100 - wcfg("pistol")["damage"], 100, 100, 100] and r["slots"][0]["kind"] == 0
@emulator
def test_a_detonating_projectile_detonates_on_a_solid_metatile_and_a_plain_one_is_just_destroyed(built5):
    cx, cy = 136, 40                                                                     # the middle of the solid cell (8, 2)
    x0, y0, x1, y1 = square(cx, cy, GRENADE_RADIUS)
    sc = [dict(x=x1, y=cy, w=1, h=1, health=100), dict(x=x1 + 1, y=cy, w=1, h=1, health=100), dict(x=cx, y=y0, w=1, h=1, health=100), dict(x=cx, y=y0 - 1, w=1, h=1, health=100),
          dict(x=x0, y=y1, w=1, h=1, health=100)]
    cells = {SOLID_CELL: SOLID_MT[0]}
    recs, idx = det_run(built5, sc, dict(GRENADE_AT, cx=cx, cy=cy, age=0), cells=cells)
    r = recs[idx[0]]
    assert r["slots"][0]["kind"] == 0
    assert r["tgt_health"][:5] == [100 - DYN_W["damage"], 100, 100 - DYN_W["damage"], 100, 100 - DYN_W["damage"]]
    recs, idx = det_run(built5, sc, dict(i=0, kind=BULLET_K, cx=cx, cy=cy, owner=PISTOL, age=0), cells=cells)
    assert recs[idx[0]]["slots"][0]["kind"] == 0 and recs[idx[0]]["tgt_health"][:5] == [100] * 5
@emulator
def test_a_projectile_that_overlaps_a_target_and_a_solid_metatile_in_the_same_frame_hits_the_target(built):
    cells = {SOLID_CELL: SOLID_MT[0]}
    # the bullet's box (4 x 4) at the center (136, 40) lies inside the solid cell and touches the target there
    recs, idx = det_run(built, [dict(x=136, y=40, w=3, h=3, health=100)], dict(i=0, kind=BULLET_K, cx=136, cy=40, owner=PISTOL, age=0), cells=cells)
    r = recs[idx[0]]
    assert r["tgt_health"][0] == 100 - wcfg("pistol")["damage"] and r["slots"][0]["kind"] == 0 and r["tgt_react"][0] == 1
    # the same bullet with the target a pixel away from its box touches only the wall: destroyed, nobody hurt
    recs, idx = det_run(built, [dict(x=138, y=40, w=3, h=3, health=100)], dict(i=0, kind=BULLET_K, cx=136, cy=40, owner=PISTOL, age=0), cells=cells)
    assert recs[idx[0]]["tgt_health"][0] == 100 and recs[idx[0]]["slots"][0]["kind"] == 0
    # a grenade on the target and the wall: one detonation (the target takes the damage once)
    recs, idx = det_run(built, [dict(x=136, y=40, w=3, h=3, health=100)], dict(GRENADE_AT, cx=136, cy=40, age=0), cells=cells)
    assert recs[idx[0]]["tgt_health"][0] == 100 - DYN_W["damage"] and recs[idx[0]]["slots"][0]["kind"] == 0
@emulator
def test_the_screen_radius_hurts_every_target_that_overlaps_the_camera_view_each_with_its_own_armor_test(built5):
    cam_x, cam_y = 100, 20                                                               # the view: x 100 to 355, y 20 to 227
    seeker = dict(i=0, kind=SEEKER, cx=60, cy=60, owner=FLARE, age=SEEKER_FUSE - 1, head=0)
    far = dict(seeker, cx=250)
    d = SEEKER_W["damage"]
    edges = [(100, 40), (355, 40), (150, 20), (150, 227), (99, 40)]
    for sc, outside in ((edges, {4}), ([(356, 40), (150, 19), (150, 228), (255, 60), (100, 20)], {0, 1, 2}), ([(10, 10), (400, 100), (150, 100), (355, 227), (100, 20)], {0, 1})):
        targets = [dict(x=x, y=y, w=1, h=1, health=100) for x, y in sc]
        recs, idx = det_run(built5, targets, seeker, view=(cam_x, cam_y))
        r = recs[idx[0]]
        assert r["slots"][0]["kind"] == 0, sc
        for t, (x, y) in enumerate(sc):
            assert r["tgt_health"][t] == (100 if t in outside else 100 - d), (sc, t)
    # a wide target that starts outside and overlaps the view by one pixel is hurt, however far it is from the projectile
    recs, idx = det_run(built5, [dict(x=50, y=100, w=51, h=2, health=100), dict(x=50, y=100, w=50, h=2, health=100)], far, view=(cam_x, cam_y))
    assert recs[idx[0]]["tgt_health"][:2] == [100 - d, 100]
    # the armor tests (the flare's Armor_Piercing_Level is 0), the Invulnerable_Flag and the Boss_Vulnerable_Flag of each target
    assert SEEKER_W["pierce"] == 0
    for vuln in (0, 1):
        sc = [dict(x=150, y=100, health=100, armor=0), dict(x=160, y=100, health=100, armor=1), dict(x=170, y=100, health=100, flags=TF_ACTIVE | TF_INVULN),
              dict(x=180, y=100, health=100, flags=TF_ACTIVE | TF_BOSS), dict(x=190, y=100, health=100, armor=3)]
        recs, idx = det_run(built5, sc, seeker, view=(cam_x, cam_y), boss_vuln=vuln)
        r = recs[idx[0]]
        assert r["tgt_health"][:5] == [100 - d, 100, 100, 100 - (d if vuln else 0), 100], vuln
        assert r["tgt_deflect"][:5] == [0, 1, 1, 0 if vuln else 1, 1], vuln
# ------------------------------------------------------------------------------------------------ the solid Metatile test only when an edge enters another Metatile (the cycle reduction)
@emulator
@pytest.mark.parametrize("seed", [21, 22, 23])
def test_random_flights_are_destroyed_on_the_frame_their_hitbox_first_touches_a_solid_metatile_or_the_center_leaves_the_room(built, seed):
    # proj_update tests the solid Metatiles only in the first update of a slot and when an edge of the hitbox entered another Metatile; a model that tests every cell every frame must agree
    rng = random.Random(seed)
    s = PScript()
    flights = []
    for _ in range(8):
        solid = {(rng.randrange(16), rng.randrange(ROOM_ROWS)) for _ in range(rng.randrange(6, 20))}
        s.room(built, {c: SOLID_MT[0] for c in solid})
        s.proj_init()
        slots = []
        for i in range(MAXSLOTS):
            cx, cy = rng.randrange(8, ROOM_W - 8), rng.randrange(8, ROOM_H - 8)
            vx, vy = rng.randrange(-100, 101), rng.randrange(-100, 101)
            sub = (rng.randrange(16), rng.randrange(16))
            s.slot(i, KIND["bullet"], cx * 16 + sub[0], cy * 16 + sub[1], vx, vy)
            slots.append([cx * 16 + sub[0], cy * 16 + sub[1], vx, vy, True])
        idx = [s.update() for _ in range(30)]
        flights.append((solid, slots, idx))
    recs = play(built, s.steps)
    checked = 0
    for solid, slots, idx in flights:
        for n, i in enumerate(idx, 1):
            for k, sl in enumerate(slots):
                if not sl[4]:
                    assert recs[i]["slots"][k]["kind"] == 0, (seed, n, k)
                    continue
                sl[0] += sl[2]
                sl[1] += sl[3]
                gone = not (0 <= sl[0] < ROOM_W * 16 and 0 <= sl[1] < ROOM_H * 16)
                if not gone:
                    gone = any(overlaps(sl[0] >> 4, sl[1] >> 4, c) for c in solid)
                sl[4] = not gone
                assert (recs[i]["slots"][k]["kind"] != 0) == sl[4], (seed, n, k, sl)
                checked += gone
    assert checked >= 6                                                         # the flights do end in walls and at the Room's edge
# ------------------------------------------------------------------------------------------------ the OAM draw of the Player projectiles
@emulator
def test_the_draw_writes_one_oam_entry_per_visible_projectile_sprite_at_the_hitbox_center(built):
    from nesbuild.sprites import decode_sprite_table
    sprites = decode_sprite_table((built.out / "data" / "sprite_table.bin").read_bytes())
    names = sorted(s_["name"] for s_ in yaml.safe_load((PROJECT / "config" / "sprites.yaml").read_text())["sprites"])      # the sprite_table is in name order
    spark = sprites[names.index("spark")]
    (tile, dx, dy), = spark.frames[0]                                           # the projectile Sprite_Definition: one Sprite in frame 0
    s = EScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    cam_x, cam_y = 50, 20
    before = s.draw(w=EScript.view(cam_x, cam_y))
    # centers: visible, left of the screen by 1 pixel, on the first column, above the Playfield by 1 pixel, on its first row, a second visible one, and a free slot between
    centers = [(80, 50), (cam_x + 3, 60), (cam_x + 4, 60), (90, cam_y + 3), (90, cam_y + 4)]
    for i, (cx, cy) in enumerate(centers[:4]):
        s.slot(i, KIND["bullet"], cx * 16 + 5, cy * 16 + 9)
    s.slot(3, 0, 0, 0)
    s.slot(2, KIND["bullet"], centers[4][0] * 16, centers[4][1] * 16)
    s.slot(1, KIND["bullet"], centers[2][0] * 16, centers[2][1] * 16)
    s.slot(0, KIND["bullet"], centers[0][0] * 16 + 5, centers[0][1] * 16 + 9)
    s.add(0, w=[("bank_r7", 0, 3, 1)])
    after = s.draw()
    recs = play(built, s.steps)
    oam = recs[after]["oam_buf"]
    hx, hy = SPARK["offset_x"] + SPARK["width"] // 2, SPARK["offset_y"] + SPARK["height"] // 2         # the center of the hitbox from the Sprite's origin: (4, 4)
    def entry(cx, cy):
        x = cx - hx + dx - cam_x
        y = cy - hy + dy - cam_y + 32 - 1                                       # the OAM Y is the scanline minus 1
        return (y, tile, spark.palette & 3, x) if 0 <= x <= 255 and 31 <= y <= 238 else None
    live = [(0, centers[0]), (1, centers[2]), (2, centers[4])]                   # slot 3 is free
    want = [e for e in (entry(*c) for _i, c in live) if e]
    assert (hx, hy, dx, dy, SPRITES["spark"]["palette"]) == (4, 4, 0, 0, 1)
    assert len(want) == 3 and want[0] == (50 - 4 - 20 + 31, tile, 1, 80 - 4 - 50)             # y 57, x 26: the first projectile, center (80, 50), with the Camera at (50, 20)
    first = 8 * 4                                                               # the entries of "Player projectiles and weapons" follow the Player's 8
    for k, e in enumerate(want):
        assert tuple(oam[first + 4 * k:first + 4 * k + 4]) == e, k
    for k in range(len(want), 8):
        assert oam[first + 4 * k] == 0xFF, k                                    # unused entries are hidden
    assert oam[:first] == recs[before]["oam_buf"][:first] and oam[first + 32:] == recs[before]["oam_buf"][first + 32:]       # nothing else is touched
    assert recs[after]["bank_r7"] == 3                                          # the data window is mapped back
@emulator
def test_a_sprite_outside_the_screen_takes_no_entry_and_the_unused_entries_are_hidden_again(built):
    s = EScript()
    s.room(built)
    new_game(s)
    s.proj_init()
    s.slot(0, KIND["bullet"], 100 * 16, 40 * 16)
    s.slot(1, KIND["bullet"], 101 * 16, 41 * 16)
    first = s.draw(w=EScript.view(0, 0))
    s.slot(0, 0, 0, 0)
    second = s.draw()
    s.slot(1, 0, 0, 0)
    third = s.draw()
    recs = play(built, s.steps)
    ys = lambda r: [r["oam_buf"][32 + 4 * k] for k in range(8)]
    assert [y != 0xFF for y in ys(recs[first])] == [True, True] + [False] * 6
    assert [y != 0xFF for y in ys(recs[second])] == [True] + [False] * 7
    assert ys(recs[third]) == [0xFF] * 8
# ------------------------------------------------------------------------------------------------ combat_frame: the whole frame in one call
@emulator
def test_combat_frame_runs_the_weapon_frame_the_press_the_swing_and_the_projectiles_in_order(built):
    pistol = wcfg("pistol")
    s = EScript()
    s.room(built)
    equip(s, "pistol")
    s.target(0, x=80, y=50, w=4, h=8, health=20)
    s.target(1, x=100, y=50, w=4, h=8, health=20)
    idx = [s.cframe(0, k == 0) for k in range(14)]
    recs = play(built, s.steps)
    hit = next(n for n in range(14) if boxes_overlap((bullet_center(n) - 2, 51, bullet_center(n) + 1, 54), (80, 50, 83, 57)))
    for n, i in enumerate(idx):
        r = recs[i]
        assert r["cp_r"] == (SHOT if n == 0 else NONE) and r["cp_aim"] == FORWARD, n          # the press frame returns what wpn_try_fire returned
        assert r["tgt_health"][:2] == [20 - pistol["damage"] if n >= hit else 20, 20], n          # hit on the frame of the overlap, destroyed, the target behind is safe
        assert len([sl for sl in r["slots"] if sl["kind"]]) == (1 if n < hit else 0), n
    assert recs[idx[0]]["wpn_since_shot"] == 0 and recs[idx[1]]["wpn_since_shot"] == 1         # wpn_frame ran after the shot, once a frame
@emulator
def test_combat_frame_runs_a_melee_swing_and_hits_each_target_once(built):
    c = wcfg("sword")
    x0, y0, x1, y1 = melee_box(c, False)
    s = EScript()
    s.room(built)
    equip(s, "sword")
    s.target(0, x=x0 + 2, y=y0 + 2, w=3, h=3, health=50)
    idx = [s.cframe(RIGHT, k == 0) for k in range(c["startup"] + c["active"] + c["recovery"] + 3)]
    recs = play(built, s.steps)
    assert recs[idx[0]]["cp_r"] == SWING
    first_active = c["startup"]                                                        # the Swing starts on frame 0 with the startup phase
    assert [recs[i]["tgt_health"][0] for i in idx[:first_active]] == [50] * first_active
    assert {recs[i]["tgt_health"][0] for i in idx[first_active + 1:]} == {50 - c["damage"]}
    assert recs[idx[-1]]["tgt_react"][0] == 1
@emulator
def test_a_flare_fired_through_combat_frame_homes_in_and_its_screen_blast_hurts_every_target_in_view(built):
    s = EScript()
    s.room(built)
    new_game(s)
    s.grant(AB_FLARE)
    s.special(FLARE)
    s.select()
    s.proj_init()
    s.target(0, x=120, y=30, w=6, h=6, health=50)
    s.target(1, x=20, y=80, w=4, h=4, health=50)
    s.target(2, x=200, y=90, w=4, h=4, health=50, armor=1)
    s.add(0, w=EScript.view(0, 0))
    idx = [s.cframe(RIGHT, k == 0) for k in range(70)]
    recs = play(built, s.steps)
    assert recs[idx[0]]["cp_r"] == SHOT and recs[idx[0]]["slots"][0]["kind"] == SEEKER
    heads = [recs[i]["proj_head"][0] for i in idx[:10]]
    # the first update takes the heading of the shot (right, 0) and turns it toward the nearest target, the one at (22, 82) (distance 42 against 73 and 147): from 0 to step 40 the short way is
    # clockwise, 3 steps at most, so 61; the next frames go on turning
    assert heads[0] == 61 and heads[1] == 58
    gone = next(n for n, i in enumerate(idx) if recs[i]["slots"][0]["kind"] == 0)
    assert 5 < gone <= SEEKER_FUSE
    r = recs[idx[gone]]
    assert r["tgt_health"][:3] == [50 - SEEKER_W["damage"]] * 2 + [50] and r["tgt_deflect"][2] == 1        # all in view, the armored one deflects (the flare's piercing level is 0)
    assert recs[idx[-1]]["tgt_health"][:3] == r["tgt_health"][:3]                    # and nothing happens again
# ------------------------------------------------------------------------------------------------ cycles of combat_frame (design 3.4 row "Projectiles (4 + 8) and hit tests", 1,500)
# Before part E (measured in parts C and D, 4 projectiles and 5 targets): proj_update 2,471 typical + hit pass 2,287 with no x overlap = about 4,760; 4,319 (every hitbox on a Metatile corner) + 4,707
# (every target overlapping on x) = about 9,030. Part E merges them (one pass per projectile that builds the hitbox lazily, tests the targets before the wall, and tests the Metatiles only in the
# first update and when an edge of the hitbox entered another one) and measures the whole combat_frame (wpn_frame, swing_step and any_target included, about 370 with no projectile): "typical" is
# 4 bullets with 5 targets none overlapping on x, "x_overlap" every target overlaps every bullet on x, "walls" the first update of 4 hitboxes on a corner of 4 Metatiles; "homing" 4 seekers
# with 5 targets in the view (one searches, three steer toward a kept target; 14,508 when each searched); "four_hits" 4 bullets that each hit a target; "four_blasts" 4 grenades detonating on the same frame with 5 targets in each square. The row of design 3.4 stays 1,500.
# Task 10.2 part F: reset to the measurement plus about 5 percent; before: typical 3400, x_overlap 5300, walls 7000, homing 11000 (4 seekers; now 2), four_hits 4400, four_blasts 8100, swing_and_shots 3600.
CEILING_E = {"typical": 4680, "x_overlap": 7860, "walls": 8380, "homing": 8370, "four_hits": 6400, "four_blasts": 11780, "swing_and_shots": 5830}
def warm(s, build, measured=None, first=False):
    """Runs one unmeasured frame of combat_frame (the first update of a slot tests everything) and then the measured one; returns the index of the measured step. With first the measured
    frame is the first (the hits and blasts happen in it). Every case starts from a new game with the pistol and empty projectile slots."""
    equip(s, "pistol")
    build()
    if not first:
        s.cframe(0, False)
    if measured:
        s.add(0, w=measured)
    return s.cframe(0, False)
@emulator
def test_cycles_of_combat_frame_are_measured_and_tracked(built):
    s = EScript(grants=[AB_DYNAMITE])
    s.room(built, {(12, 4): SOLID_MT[0]})
    new_game(s)
    base = [s.add(OP_HAS, a) for a in (AB_DYNAMITE, 0, 15)]
    found = {k: [] for k in CEILING_E}
    def bullets(ys=20, xs=lambda i: 30 + 8 * i):
        for i in range(4):
            s.hslot(i, BULLET_K, xs(i), ys + 8 * i, vx=3, vy=1, owner=PISTOL)
    for rep in range(8):                                                                # a call that an NMI interrupts is not timed: some repeats are lost
        # 4 bullets in the air, 5 active targets that none overlaps on x (the usual frame)
        for t in range(NT):
            s.target(t, x=200 + 10 * t, y=16, w=8, h=10, health=250)
        found["typical"].append(warm(s, bullets))
        # the same, every target overlapping every bullet on x and none on y
        for t in range(NT):
            s.target(t, x=0, y=70 + t, w=250, h=1, health=250)
        found["x_overlap"].append(warm(s, bullets))
        # every hitbox on the corner of 4 Metatiles and the keys forced wrong: every cell of every hitbox is tested
        for t in range(NT):
            s.target(t, x=200 + 10 * t, y=16, w=8, h=10, health=250)
        def corners():
            for i in range(4):
                s.hslot(i, BULLET_K, 32 + 32 * i, 32, vx=0, vy=0, owner=PISTOL)
        found["walls"].append(warm(s, corners, measured=[("proj_age", i, 0, 1) for i in range(4)]))
        # 2 homing projectiles (the most there can be, task 10.2 part F) with 5 targets in the Camera_View: the one whose turn it is searches every target and steers, the other moves on
        for t in range(NT):
            s.target(t, x=30 + 45 * t, y=10 + 12 * t, w=6, h=6, health=250)
        def seekers():
            for i in range(2):
                s.hslot(i, SEEKER, 40 + 40 * i, 60, vx=32, vy=0, owner=FLARE, head=0, age=2, tgt=i)
        for _ in range(rep):                                                            # task 10.2: empty steps shift the NMI phase from repeat to repeat (the probe grew; at one phase every
            s.add(0)                                                                    # repeat of this long case was lost to an NMI)
        found["homing"].append(warm(s, seekers))
        # 4 bullets that each hit a target (4 hits in one frame)
        def hitters():
            for i in range(4):
                s.hslot(i, BULLET_K, 30 + 30 * i, 20, vx=0, vy=0, owner=PISTOL)
            for t in range(NT):
                s.target(t, x=30 * t + 25, y=16, w=10, h=10, health=250)
        found["four_hits"].append(warm(s, hitters, first=True))
        # 4 grenades that detonate in the same frame with 5 targets in every square (4 blasts: each does 5 armor tests)
        def blasts():
            for t in range(NT):
                s.target(t, x=20 + 20 * t, y=40, w=8, h=8, health=250)
            for i in range(4):
                s.hslot(i, GRENADE_K, 40 + 15 * i, 40, vx=0, vy=0, owner=DYNAMITE, age=GRENADE_FUSE - 1)
        found["four_blasts"].append(warm(s, blasts, first=True))
        # the melee Swing in its active frames and 3 bullets and 5 targets
        def swing_and_shots():
            equip(s, "sword")
            for t in range(NT):
                s.target(t, x=200 + 10 * t, y=16, w=8, h=10, health=250)
            for i in range(3):
                s.hslot(i, BULLET_K, 30 + 8 * i, 20 + 8 * i, vx=3, vy=1, owner=PISTOL)
        found["swing_and_shots"].append(warm(s, swing_and_shots, measured=[("wpn_swing_phase", 0, ACTIVE, 1), ("wpn_swing_timer", 0, 4, 1), ("wpn_fire_id", 0, SWORD, 1)]))
    recs = play(built, s.steps)
    good = lambda idx: [recs[i]["cycles"] for i in idx if recs[i]["cycles"]]
    tramp = max(good(base)) - ABILITY_HAS_BODY
    assert all(good(v) for v in found.values()), {k: good(v) for k, v in found.items()}
    worst = {k: max(good(v)) - tramp for k, v in found.items()}
    typ = {k: min(good(v)) - tramp for k, v in found.items()}
    print("cycles of combat_frame (net of the trampoline,", tramp, "): worst", worst, "best", typ)
    assert all(v > 0 for v in worst.values())
    for k, v in worst.items():
        assert v <= CEILING_E[k], (k, v)
    assert recs[found["four_hits"][0]]["tgt_health"][:NT] != [250] * NT and not [sl for sl in recs[found["four_blasts"][0]]["slots"] if sl["kind"]]       # the cases did what their names say
    assert sum(250 - h for h in recs[found["four_blasts"][0]]["tgt_health"][:NT]) > 0
@emulator
def test_a_hitbox_that_starts_before_the_room_is_cut_at_pixel_0_and_still_reaches_its_last_pixel(built):
    # the bullet's 4 x 4 hitbox at the center (1, 1) covers the pixels -1 to 2 on each axis, so the Room's pixels 0 to 2 (R23.25); a target on pixel 2 is hit, one on pixel 3 is not
    for hit_x, hit_y, hits in ((2, 1, True), (3, 1, False), (1, 2, True), (1, 3, False), (0, 0, True)):
        recs, idx = det_run(built, [dict(x=hit_x, y=hit_y, w=1, h=1, health=100)], dict(i=0, kind=BULLET_K, cx=1, cy=1, owner=PISTOL, age=3))
        assert (recs[idx[0]]["tgt_health"][0] < 100) == hits, (hit_x, hit_y)
        assert (recs[idx[0]]["slots"][0]["kind"] == 0) == hits, (hit_x, hit_y)

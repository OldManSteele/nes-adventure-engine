"""Task 10.2 part B: the Enemy_Pool and the Lifecycle_State (engine/src/enemy.c; R24.5 to R24.7, R24.21, R24.22, R3.15, R27.3, R27.4, R31.1 to R31.4, R31.6, R31.12, R31.13, R31.26; design 5.6; P13).
The ROM is the combat test ROM of games/combat_probe (`nesbuild build games/combat_probe --combat-probe`); the probe (engine/src/combat_probe.c, ops 26 to 31) spawns Enemies, runs one
pool frame, asks for a Lifecycle_State change, and the script reads the pool arrays back after every step. Expected values come from the requirements, the Enemies of
games/combat_probe/config/enemies.yaml and the table of harness/lifecycle_states.py, and from `Model`, a Python model written from them that does not read the ROM."""
from __future__ import annotations
import json
import random
import re
from pathlib import Path
import pytest
import yaml
from harness import lifecycle_states as ls
from harness import run_rom
from test_combat import LUA, Built, Step, built_with_pool, emulator

HARNESS_DIR = Path(__file__).resolve().parents[1]
REPO = HARNESS_DIR.parent
PROJECT = REPO / "games" / "combat_probe"
CFG = PROJECT / "config"

OP_ROOM, OP_POOL_INIT, OP_SPAWN, OP_FRAME, OP_SET, OP_ON_HIT, OP_BEHAVIOR = 18, 26, 27, 28, 29, 30, 31
N = 5                                       # Max_Active_Enemies of the probe in this file: set to 5 explicitly (the default is 4 since decision 40, R29.1); the tests use 5 Enemies on purpose
ASTATE = 8
NONE = 0xFF
ARRAYS = ["enemy_def", "enemy_state", "enemy_timer", "enemy_xf", "enemy_xl", "enemy_xyhi", "enemy_yf", "enemy_yl", "enemy_vyl", "enemy_vyh", "enemy_health", "enemy_flags",
          "enemy_place", "enemy_hit", "enemy_aphase", "enemy_atimer", "enemy_grace"]
READS = [(a, 0, N) for a in ARRAYS] + [("enemy_astate", 0, N * ASTATE), ("cp_r", 0, 1), ("enemy_trans", 0, 6)]
MARK = 0x5A
SPAWN_GRACE = 25                           # the probe's physics.yaml names no spawn_grace: the default (R29.1)

# ------------------------------------------------------------------------------------------------ the project's data
ENEMIES = {e["name"]: e for e in yaml.safe_load((CFG / "enemies.yaml").read_text())["enemies"]}
DEF = {n: i for i, n in enumerate(sorted(ENEMIES))}
PHYS = yaml.safe_load((CFG / "physics.yaml").read_text())
SPRITES = {s["name"]: s for s in yaml.safe_load((CFG / "sprites.yaml").read_text())["sprites"]}
METATILES = yaml.safe_load((CFG / "metatiles.yaml").read_text())["metatiles"]
MT = {m["name"]: i for i, m in enumerate(METATILES)}
COLLISION = {i: m.get("collision", "empty") for i, m in enumerate(METATILES)}
ARCH_NONE_ROWS = True                      # every Enemy of the probe has an Archetype of the built-in list; enemy.c runs the test Archetype NONE (index 0) for all of them: nothing but init/on-hit marks


def row(name):
    """The Enemy's values the engine reads (R24.5, R24.21, R3.15), from the YAML: health, gravity and terminal fall velocity (8.8), hitbox, flags."""
    e = ENEMIES[name]
    flying = e["archetype"] == "Sine_Flyer"          # the default Movement_Class of the archetype (the probe sets none)
    box = SPRITES[e["sprite"]]["hitbox"]
    fixed = lambda v: round(v * 256)                   # noqa: E731
    return {"health": e["health"], "patrol": e["archetype"] == "Patrol", "speed": e.get("speed", 16) * 16, "gravity": 0 if flying else fixed(e.get("gravity", PHYS["gravity"])),
            "terminal": 0 if flying else fixed(e.get("terminal_fall_velocity", PHYS["terminal_fall_velocity"])),
            "w": box["width"], "h": box["height"], "ox": box["offset_x"], "oy": box["offset_y"], "solid": 0 if flying else int(e.get("solid_collision", True)),
            "dying": 16,                               # no Enemy of the probe has a `death` Animation: 16 frames (R31.11, enemies.py)
            **reaction(e)}
REACTIONS = {"none": 0, "knockback": 1, "stun": 2, "both": 3}
def reaction(e):
    """The Hit_Reaction values of R26.1, R26.2 (the defaults: knockback, distance 8 pixels, speed 32 sixteenths, stun 30 frames) and design 5.17: Knockback frames = ceil(distance / speed)
    and the speed per frame in 8.8, the stun frames only for stun and both."""
    kind = REACTIONS[e.get("hit_reaction", "knockback")]
    dist, speed = e.get("knockback_distance", 8), e.get("knockback_speed", 32)
    return {"react": kind, "kb_frames": -(-dist * 16 // speed) if kind in (1, 3) and dist else 0, "kb_speed": speed * 16, "stun": e.get("stun_frames", 30) if kind in (2, 3) else 0}


ROWS = [row(n) for n in sorted(ENEMIES)]
GRUNT, BAT, SENTRY, GHOST = DEF["grunt"], DEF["bat"], DEF["sentry"], DEF["ghost"]
BRUISER = DEF["bruiser"]                    # a Charger: until its task, enemy.c runs the test Archetype NONE for it (a Patrol Enemy, GRUNT, patrols since task 10.3 part C)
assert ROWS[GRUNT]["gravity"] == 64 and ROWS[GRUNT]["terminal"] == 1024 and ROWS[SENTRY]["gravity"] == 128 and ROWS[SENTRY]["terminal"] == 1536
assert ROWS[BAT]["gravity"] == 0 and not ROWS[BAT]["solid"] and ROWS[GRUNT]["solid"]
assert (ROWS[GRUNT]["w"], ROWS[GRUNT]["h"], ROWS[GRUNT]["ox"], ROWS[GRUNT]["oy"]) == (4, 4, 2, 2)
SINE_DEFS = [d for d, n in enumerate(sorted(ENEMIES)) if ENEMIES[n]["archetype"] in ("Sine_Flyer", "Shooter")]       # the Shooters too since task 10.3 part F (their own tests: test_enemy_shooter.py)
def no_sine():
    """Writes that give the probe's Sine_Flyer and Shooter rows the test Archetype NONE (row byte 23 = 0): the tests of the pool and of the physics of a flying Enemy need one that no Archetype moves (task 10.3 part D)."""
    return [("enemy_table", 1 + 24 * d + 23, 0, 1) for d in SINE_DEFS]
ROOM_ROWS = 6                                          # the probe's map: 16 x 6 Metatiles (256 x 96 pixels)


# ------------------------------------------------------------------------------------------------ the model
def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Model:
    """The pool as design 5.6 and lifecycle.md describe it. Every method does what the same-named routine of enemy.c is specified to do."""

    def __init__(self, cells=None):
        self.a = {n: [0] * N for n in ARRAYS}
        self.ast = [0] * (N * ASTATE)
        self.cells = cells or {}
        self.r = 0

    def lc(self, i):
        return self.a["enemy_state"][i] >> 5

    def spawn(self, d, x, y):
        a = self.a
        if d >= len(ROWS):
            return NONE
        i = next((k for k in range(N) if self.lc(k) == ls.DESPAWNED), None)
        if i is None:
            return NONE
        for n in ARRAYS:
            a[n][i] = 0
        for k in range(ASTATE):
            self.ast[i * ASTATE + k] = 0
        a["enemy_def"][i] = d
        a["enemy_health"][i] = ROWS[d]["health"]
        a["enemy_xl"][i] = x & 255
        a["enemy_yl"][i] = y & 255
        a["enemy_xyhi"][i] = ((x >> 8) & 15) | (((y >> 8) & 15) << 4)
        a["enemy_state"][i] = ls.SPAWNING << 5
        a["enemy_timer"][i] = 1
        a["enemy_grace"][i] = SPAWN_GRACE                    # task 10.8a item 15 (R29.32): the Spawn_Grace of the definition (the probe's physics.yaml names none: the default 25)
        if ROWS[d]["patrol"]:
            a["enemy_flags"][i] = 1                          # R25.2: a Patrol Enemy starts toward the left; it has no Archetype_State
        else:
            self.ast[i * ASTATE + 1] = MARK
        return i

    def set_state(self, i, t):
        s = self.a["enemy_state"][i]
        cur, behavior = s >> 5, s & 31
        if t >= ls.COUNT or t not in ls.ALLOWED[cur]:
            return 0
        if t == ls.ACTIVE and cur == ls.SPAWNING:
            behavior = 0
        elif t == ls.DYING:
            self.a["enemy_timer"][i] = ROWS[self.a["enemy_def"][i]]["dying"] or 1
        elif t == ls.DESPAWNED:
            behavior = 0
        self.a["enemy_state"][i] = (t << 5) | behavior
        return 1

    def behavior(self, i, v):
        if self.lc(i) == ls.ACTIVE:
            self.a["enemy_state"][i] = (self.a["enemy_state"][i] & 0xE0) | (v & 31)
            return 1
        return 0

    def on_hit(self, i):
        if ROWS[self.a["enemy_def"][i]]["patrol"]:
            return                                           # a Patrol Enemy has no on-hit reaction of its own
        self.ast[i * ASTATE] = (self.ast[i * ASTATE] + 1) & 255

    def solid(self, x, y):
        if x < 0 or y < 0 or x >= 256 or y >= ROOM_ROWS * 16:
            return False
        return COLLISION[self.cells.get((x >> 4, y >> 4), 0)] == "solid"

    def solid_row(self, x0, x1, y):
        return any(self.solid(c << 4, y) for c in range((x0 >> 4), (x1 >> 4) + 1))
    def support(self, x, y):
        """Engine fix list item 3: a solid or a platform Metatile carries an Enemy (from above only)."""
        if x < 0 or y < 0 or x >= 256 or y >= ROOM_ROWS * 16:
            return False
        return COLLISION[self.cells.get((x >> 4, y >> 4), 0)] in ("solid", "platform")
    def support_row(self, x0, x1, y):
        return any(self.support(c << 4, y) for c in range((x0 >> 4), (x1 >> 4) + 1))

    def physics(self, i):
        a = self.a
        r = ROWS[a["enemy_def"][i]]
        vy = s16(a["enemy_vyh"][i] << 8 | a["enemy_vyl"][i])
        if r["gravity"]:
            vy += r["gravity"]
            vy = min(vy, s16(r["terminal"]))
        if vy:
            fr = a["enemy_yf"][i] + (vy & 255)
            old_y = a["enemy_yl"][i] + ((a["enemy_xyhi"][i] >> 4) << 8)
            py = a["enemy_yl"][i] + ((a["enemy_xyhi"][i] >> 4) << 8) + (vy >> 8) + (fr >> 8)
            a["enemy_yf"][i] = fr & 255
            if py < 0:
                py, a["enemy_yf"][i], vy = 0, 0, 0
            elif py > 4095:
                py, a["enemy_yf"][i], vy = 4095, 0, 0
            elif r["solid"]:
                x0 = a["enemy_xl"][i] + ((a["enemy_xyhi"][i] & 15) << 8)
                x0 = x0 - r["ox"] - r["w"] if a["enemy_flags"][i] & 1 else x0 + r["ox"]
                y0 = py + r["oy"]
                if vy > 0:
                    last, old_last = y0 + r["h"] - 1, old_y + r["oy"] + r["h"] - 1
                    crossed = (old_last >> 4) < (last >> 4)                       # item 3: the last pixel entered a new Metatile row in this move (it crossed that row's top)
                    if self.solid_row(x0, x0 + r["w"] - 1, last) or (crossed and self.support_row(x0, x0 + r["w"] - 1, last)):
                        py = ((last >> 4) << 4) - r["h"] - r["oy"]
                        a["enemy_yf"][i], vy = 0, 0
                    elif (last & 15) == 15 and self.support_row(x0, x0 + r["w"] - 1, last + 1):     # resting on a solid or a platform Metatile
                        a["enemy_yf"][i], vy = 0, 0
                elif self.solid_row(x0, x0 + r["w"] - 1, y0):
                    py = (((y0 >> 4) + 1) << 4) - r["oy"]
                    a["enemy_yf"][i], vy = 0, 0
            a["enemy_yl"][i] = py & 255
            a["enemy_xyhi"][i] = (a["enemy_xyhi"][i] & 0x0F) | ((py >> 4) & 0xF0)
        a["enemy_vyl"][i] = vy & 255
        a["enemy_vyh"][i] = (vy >> 8) & 255

    def grace(self, i):
        """R29.32: while the counter is above 0 it goes down by 1 on each frame of a live Enemy from the first one inside the Camera_View (a Non_Scrolling Room in the probe: x 0 to 255, y 0 to 207), at the position the Enemy has at
        that moment of the frame (after the Archetype update, before the physics); EF_GRACE (0x20 of enemy_flags) latches the start."""
        a = self.a
        if a["enemy_grace"][i] == 0:
            return
        if not a["enemy_flags"][i] & 0x20:
            x, y = self.pos(i)
            if x > 255 or y > 207:
                return
            a["enemy_flags"][i] |= 0x20
        a["enemy_grace"][i] -= 1
    def frame(self):
        for i in range(N):
            lc = self.lc(i)
            if lc == ls.SPAWNING:
                self.grace(i)
            if lc in (ls.SPAWNING, ls.DYING):
                self.a["enemy_timer"][i] = (self.a["enemy_timer"][i] - 1) & 255
                if self.a["enemy_timer"][i] == 0:
                    self.set_state(i, ls.ACTIVE if lc == ls.SPAWNING else ls.DESPAWNED)
            elif lc == ls.ACTIVE:
                if ROWS[self.a["enemy_def"][i]]["patrol"]:
                    self.patrol(i)
                self.grace(i)
                self.physics(i)
            elif lc in (ls.STUNNED, ls.KNOCKED_BACK):
                self.grace(i)
                self.knock(i)
                self.physics(i)
                a = self.a
                a["enemy_hit"][i] = max(0, a["enemy_hit"][i] - 1)
                if a["enemy_hit"][i] == 0:
                    self.set_state(i, ls.ACTIVE)            # R31.9: the reaction ends, the update resumes on the next frame
    def patrol(self, i):
        """R25.2 to R25.4: one step of the row's speed toward the facing; a step that would end over a cell without support is not taken, a step into a wall stops flush; either flips the direction."""
        a = self.a
        r = ROWS[a["enemy_def"][i]]
        x, y = self.pos(i)
        spec = dict(w=r["w"], h=r["h"], ox=r["ox"], oy=r["oy"], speed=r["speed"], left=bool(a["enemy_flags"][i] & 1), gravity=r["gravity"], solid=r["solid"], y=y)
        nx, nxf, res = walk_model(self, spec, x, a["enemy_xf"][i])
        if not res & EW_EDGE:
            a["enemy_xl"][i] = nx & 255
            a["enemy_xyhi"][i] = (a["enemy_xyhi"][i] & 0xF0) | ((nx >> 8) & 15)
            a["enemy_xf"][i] = nxf
        if res:
            a["enemy_flags"][i] ^= 1
    def solid_col(self, x, y0, y1):
        return any(self.solid(x, r << 4) for r in range(y0 >> 4, (y1 >> 4) + 1))
    def knock(self, i):
        """R26.3, R26.4, R26.8 (in knocked_back, and in stunned for a Hit_Reaction of both): the Knockback moves the Enemy on x at the Knockback speed (EF_KB_RIGHT: to the right) during the first Knockback frames of the reaction (all of the
        reaction for knockback; for both, while more than stun - Knockback frames are left), and stops a solid-colliding Enemy at the boundary of a solid Metatile."""
        a = self.a
        r = ROWS[a["enemy_def"][i]]
        if r["react"] not in (1, 3):
            return
        gate = r["stun"] - r["kb_frames"] if r["react"] == 3 else 0
        if a["enemy_hit"][i] <= gate:
            return
        x = a["enemy_xl"][i] | (a["enemy_xyhi"][i] & 15) << 8
        p = (x << 8 | a["enemy_xf"][i]) + (r["kb_speed"] if a["enemy_flags"][i] & 2 else -r["kb_speed"])
        x, a["enemy_xf"][i] = p >> 8, p & 255
        if x < 0:
            x, a["enemy_xf"][i] = 0, 0
        elif x > 4095:
            x, a["enemy_xf"][i] = 4095, 0
        if r["solid"]:
            left = a["enemy_flags"][i] & 1
            x0 = x - r["ox"] - r["w"] if left else x + r["ox"]
            _, y = self.pos(i)
            y0 = y + r["oy"]
            if a["enemy_flags"][i] & 2:
                edge = x0 + r["w"] - 1
                if self.solid_col(edge, y0, y0 + r["h"] - 1):
                    x0, a["enemy_xf"][i] = ((edge >> 4) << 4) - r["w"], 0
            elif x0 < 0 or self.solid_col(x0, y0, y0 + r["h"] - 1):
                x0, a["enemy_xf"][i] = (0 if x0 < 0 else ((x0 >> 4) + 1) << 4), 0
            x = x0 + r["ox"] + r["w"] if left else x0 - r["ox"]
        if x < 0:
            x, a["enemy_xf"][i] = 0, 0
        a["enemy_xl"][i] = x & 255
        a["enemy_xyhi"][i] = (a["enemy_xyhi"][i] & 0xF0) | ((x >> 8) & 15)

    def pos(self, i):
        return self.a["enemy_xl"][i] | (self.a["enemy_xyhi"][i] & 15) << 8, self.a["enemy_yl"][i] | (self.a["enemy_xyhi"][i] >> 4) << 8


# ------------------------------------------------------------------------------------------------ the step player
def lua_steps(steps):
    def lw(w):
        return "{" + ",".join((f'"{x}"' if isinstance(x, str) else str(x)) for x in w) + "}"
    items = [f"{{op={s.op}, a={s.a}, b={s.b}, w={{" + ",".join(lw(w) for w in s.w) + "}}" for s in steps]
    reads = "{" + ",".join(f'{{"{n}",{o},{c}}}' for n, o, c in READS) + "}"
    return "STEPS = {\n" + ",\n".join(items) + "\n}\nREADS = " + reads + "\nENTRIES = {}\n" + LUA


def parse(text):
    size = sum(c for _, _, c in READS)
    out = []
    for rec in text.split(","):
        data = bytes.fromhex(rec[:2 * size])
        row_, at = {}, 0
        for name, _o, count in READS:
            row_[name] = list(data[at:at + count])
            at += count
        row_["cp_r"] = row_["cp_r"][0]
        out.append(row_)
    return out


def play(b, steps, timeout_s=200):
    result = run_rom(b.rom, b.sym, lua_steps(steps), timeout_s=timeout_s, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])


class Script:
    def __init__(self, cells=None):
        self.steps: list[Step] = []
        self.cells = cells or {}
        self.pool_init()
        self.room(self.cells)

    def add(self, op, a=0, b=0, w=()):
        self.steps.append(Step(op, a, b, list(w)))
        return len(self.steps) - 1

    def room(self, cells):
        w = [("stream_map", 0, self.built_sym("cp_map"), 2), ("stream_w", 0, 16, 2)]
        w += [("cp_map", r * 16 + c, cells.get((c, r), 0), 1) for r in range(ROOM_ROWS) for c in range(16)]
        return self.add(OP_ROOM, ROOM_ROWS, w=w)

    sym: dict = {}

    def built_sym(self, name):
        return Script.sym[name]

    def pool_init(self):
        return self.add(OP_POOL_INIT)

    def spawn(self, d, x, y):
        return self.add(OP_SPAWN, d, 0, w=[("cp_x", 0, x, 2), ("cp_y", 0, y, 2)])

    def frame(self, n=1):
        return [self.add(OP_FRAME) for _ in range(n)]

    def set(self, i, t):
        return self.add(OP_SET, i, t)

    def on_hit(self, i):
        return self.add(OP_ON_HIT, i)

    def behavior(self, i, v):
        return self.add(OP_BEHAVIOR, i, v)

    def poke(self, name, i, v, n=1):
        return self.add(0, w=[(name, i, v, n)])


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    b = built_with_pool(tmp_path_factory.mktemp("enemy"), N)
    Script.sym = b.sym
    return b
@pytest.fixture(scope="module")
def built_default(tmp_path_factory):
    """The probe as it is in games/combat_probe: no max_active_enemies in physics.yaml, so the default pool (4)."""
    return Built(tmp_path_factory.mktemp("enemy_default"))


def y_of(rec, i):
    return rec["enemy_yl"][i] | (rec["enemy_xyhi"][i] >> 4) << 8


def vy_of(rec, i):
    return s16(rec["enemy_vyh"][i] << 8 | rec["enemy_vyl"][i])


def lc_of(rec, i):
    return rec["enemy_state"][i] >> 5


def same_pool(rec, m, where=""):
    for n in ARRAYS:
        assert rec[n] == m.a[n], (where, n, rec[n], m.a[n])
    assert rec["enemy_astate"] == m.ast, (where, "astate")


# ------------------------------------------------------------------------------------------------ the tables
@emulator
def test_the_state_transition_table_of_the_rom_is_the_one_of_the_harness_file_and_answers_every_move_alike(built):
    """R31.3: `enemy_trans` holds the rows of lifecycle_states.py, and enemy_set_state allows exactly the moves of the table (and answers 0 to a move to a state that does not exist)."""
    s = Script()
    s.spawn(GRUNT, 40, 8)
    cases = []
    for frm in range(ls.COUNT):
        for to in range(ls.COUNT + 2):
            s.poke("enemy_state", 0, frm << 5)
            s.poke("enemy_timer", 0, 3)
            cases.append((frm, to, s.set(0, to)))
    recs = play(built, s.steps)
    assert recs[0]["enemy_trans"] == ls.rows()
    for frm, to, k in cases:
        ok = to in ls.ALLOWED[frm]
        assert recs[k]["cp_r"] == int(ok), (ls.STATES[frm], to)
        assert lc_of(recs[k], 0) == (to if ok else frm), (ls.STATES[frm], to)


def test_the_guide_has_the_same_table_and_the_same_blocked_moves_as_the_harness_table():
    """R31.3: engine/docs/lifecycle.md lists the Lifecycle_State set, the matrix and every Blocked_Transition with its condition."""
    text = (REPO / "engine" / "docs" / "lifecycle.md").read_text()
    matrix = {}
    for line in text.splitlines():
        if line.startswith("| **"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            matrix[cells[0].strip("*")] = cells[1:]
    assert list(matrix) == ls.STATES
    for s, name in enumerate(ls.STATES):
        want = ["=" if s == t else ("Y" if t in ls.ALLOWED[s] else "-") for t in range(ls.COUNT)]
        assert matrix[name] == want, name
    listed = set()
    section = text.split("### The Blocked_Transitions and their conditions")[1].split("## What each state does")[0]
    for line in section.splitlines():
        if line.startswith("| ") and not line.startswith("| From") and not line.startswith("|---"):
            frm, to, reason = (c.strip() for c in line.strip("|").split("|"))
            assert reason
            for t in to.split(","):
                listed.add((ls.STATES.index(frm), ls.STATES.index(t.strip())))
    assert listed == set(ls.REASONS)
    for name in ls.STATES:
        assert text.count(f"| {name} |") >= 1
    assert f"{' '.join(f'{r:02x}' for r in ls.rows())}" in text


# ------------------------------------------------------------------------------------------------ spawning (R27.3, R27.4, R31.4)
@emulator
def test_spawn_zeroes_the_entry_and_sets_spawning_with_the_row_values_then_init(built):
    s = Script()
    dirty = [s.poke(n, 0, 0xFF) for n in ARRAYS if n != "enemy_state"] + [s.poke("enemy_astate", k, 0xFF) for k in range(ASTATE)] + [s.poke("enemy_state", 0, 0)]
    k = s.spawn(BRUISER, 0x123, 0x2A5)
    recs = play(built, s.steps)
    r = recs[k]
    assert r["cp_r"] == 0
    assert r["enemy_state"][0] == ls.SPAWNING << 5 and r["enemy_timer"][0] == 1
    assert r["enemy_def"][0] == BRUISER and r["enemy_health"][0] == ENEMIES["bruiser"]["health"]
    assert (r["enemy_xl"][0], r["enemy_yl"][0], r["enemy_xyhi"][0]) == (0x23, 0xA5, 0x21)       # X 0x123, Y 0x2A5: the high nibbles share one byte
    for n in ("enemy_xf", "enemy_yf", "enemy_vyl", "enemy_vyh", "enemy_flags", "enemy_place", "enemy_hit", "enemy_aphase", "enemy_atimer"):
        assert r[n][0] == 0, n
    assert r["enemy_astate"][:ASTATE] == [0, MARK] + [0] * 6                                    # zeroed, then the Archetype's init set byte 1
    assert dirty and all(r[n][1:] == [0] * (N - 1) for n in ARRAYS)                            # the other entries were not touched


@emulator
def test_spawning_lasts_one_frame_then_active_with_behavior_state_0_and_nothing_moves_meanwhile(built):
    s = Script()
    sp = s.spawn(GRUNT, 40, 8)
    f1 = s.frame()[0]
    f2 = s.frame()[0]
    recs = play(built, s.steps)
    assert lc_of(recs[sp], 0) == ls.SPAWNING
    assert lc_of(recs[f1], 0) == ls.ACTIVE and recs[f1]["enemy_state"][0] & 31 == 0
    assert (y_of(recs[f1], 0), vy_of(recs[f1], 0)) == (8, 0)                                      # no gravity in the spawning frame (R31.12)
    assert (y_of(recs[f2], 0), vy_of(recs[f2], 0)) == (8, 64)                                     # gravity 0.25 from the first active frame


@emulator
def test_a_full_pool_and_an_unknown_definition_spawn_nothing(built):
    s = Script()
    ks = [s.spawn(GRUNT, 10 + 20 * i, 8) for i in range(N)]
    full = s.spawn(GRUNT, 200, 8)
    bad = s.spawn(len(ROWS), 200, 8)
    s.frame()
    s.set(2, ls.DESPAWNED)
    again = s.spawn(BAT, 100, 8)
    recs = play(built, s.steps)
    assert [recs[k]["cp_r"] for k in ks] == list(range(N))
    assert recs[full]["cp_r"] == NONE and recs[bad]["cp_r"] == NONE
    assert recs[again]["cp_r"] == 2 and recs[again]["enemy_def"][2] == BAT                       # the freed entry (R31.13) is the first free one


# ------------------------------------------------------------------------------------------------ dying (R31.11, R31.12, R31.13)
@emulator
def test_dying_lasts_the_dying_frames_of_the_row_then_frees_the_entry_and_nothing_moves(built):
    d = ROWS[GRUNT]["dying"]
    s = Script()
    s.spawn(GRUNT, 40, 8)
    s.frame(2)
    k = s.set(0, ls.DYING)
    fr = s.frame(d + 1)
    again = s.spawn(GRUNT, 90, 8)
    recs = play(built, s.steps)
    assert lc_of(recs[k], 0) == ls.DYING and recs[k]["enemy_timer"][0] == d
    y0 = y_of(recs[k], 0)
    for n in range(d - 1):
        assert lc_of(recs[fr[n]], 0) == ls.DYING and recs[fr[n]]["enemy_timer"][0] == d - 1 - n, n
        assert y_of(recs[fr[n]], 0) == y0                                                        # no gravity while dying
    assert lc_of(recs[fr[d - 1]], 0) == ls.DESPAWNED and recs[fr[d - 1]]["enemy_state"][0] == 0
    assert recs[again]["cp_r"] == 0 and lc_of(recs[again], 0) == ls.SPAWNING                      # the entry is free again


@emulator
def test_a_free_entry_does_not_move_and_a_second_frame_after_despawn_changes_nothing(built):
    s = Script()
    s.spawn(BAT, 40, 8)
    s.frame()
    s.set(0, ls.DESPAWNED)
    a = s.frame()[0]
    b = s.frame()[0]
    recs = play(built, s.steps)
    assert recs[a] == recs[b]
    assert recs[b]["enemy_state"] == [0] * N


# ------------------------------------------------------------------------------------------------ gravity and terminal fall velocity (R24.5, R24.21)
def free_fall(g, term, frames, y0=8):
    """The expected (y, vy) after each active frame from rest: vy += g, capped at term, y += vy (8.8), in an empty Room tall enough."""
    y, vy, out = y0 << 8, 0, []
    for _ in range(frames):
        vy = min(vy + g, term)
        y += vy
        out.append((y >> 8, vy))
    return out


@emulator
@pytest.mark.parametrize("name", ["grunt", "sentry"])
def test_a_grounded_enemy_falls_with_its_own_gravity_and_stops_accelerating_at_its_terminal_velocity(built, name):
    d = DEF[name]
    g, term = ROWS[d]["gravity"], ROWS[d]["terminal"]
    frames = 60
    s = Script()
    s.spawn(d, 40, 0)
    s.frame()
    fr = s.frame(frames)
    recs = play(built, s.steps)
    want = free_fall(g, term, frames, 0)
    # the room is 96 pixels tall and empty: the Enemy leaves it at the bottom and goes on falling, which is the free fall (the Collision_System sees an empty Room outside it)
    for n, (y, vy) in enumerate(want):
        assert (y_of(recs[fr[n]], 0), vy_of(recs[fr[n]], 0)) == (y, vy), (name, n)
    assert max(v for _y, v in want) == term and vy_of(recs[fr[-1]], 0) == term
    assert len({vy_of(recs[fr[n]], 0) for n in range(frames) if vy_of(recs[fr[n]], 0) == term}) == 1     # it stays at the terminal velocity


@emulator
def test_a_flying_enemy_has_no_gravity_and_keeps_the_velocity_it_has(built):
    s = Script()
    s.add(0, w=no_sine())
    s.spawn(BAT, 40, 8)
    s.frame()
    fr = s.frame(5)
    s.poke("enemy_vyh", 0, 1)
    fr2 = s.frame(5)
    recs = play_rows(built, s.steps)
    assert all((y_of(recs[k], 0), vy_of(recs[k], 0)) == (8, 0) for k in fr)
    assert [(y_of(recs[k], 0), vy_of(recs[k], 0)) for k in fr2] == [(8 + n, 256) for n in range(1, 6)]


# ------------------------------------------------------------------------------------------------ solid Metatiles (R24.7, R3.15) and water and ladders (R24.22)
GROUND = MT["ground"]
FLOOR_ROW = 4                                              # y 64 to 79


@emulator
def test_a_solid_metatile_stops_a_grounded_enemy_with_its_box_on_top_and_does_not_stop_a_flying_one(built):
    cells = {(c, FLOOR_ROW): GROUND for c in range(16)}
    s = Script(cells)
    s.add(0, w=no_sine())
    s.spawn(GRUNT, 40, 8)
    s.spawn(BAT, 40, 8)
    s.frame()
    s.poke("enemy_vyh", 1, 2)                              # the bat moves down 2 pixels a frame: it has no gravity of its own
    fr = s.frame(60)
    recs = play_rows(built, s.steps)
    box = ROWS[GRUNT]
    top = FLOOR_ROW * 16
    for k in fr:
        gy = y_of(recs[k], 0)
        assert gy + box["oy"] + box["h"] <= top, k                                              # the box never overlaps the solid row
    last = recs[fr[-1]]
    assert y_of(last, 0) == top - box["h"] - box["oy"] and vy_of(last, 0) == 0 and last["enemy_yf"][0] == 0
    landed = next(n for n, k in enumerate(fr) if vy_of(recs[k], 0) == 0 and y_of(recs[k], 0) == y_of(last, 0))
    assert all(vy_of(recs[k], 0) == 0 and recs[k]["enemy_yf"][0] == 0 for k in fr[landed:]) and len(fr) - landed > 10     # it rests: no velocity builds up under it
    assert y_of(recs[fr[0]], 1) == 8 + 2 * 1 and y_of(recs[fr[40]], 1) == 8 + 2 * 41           # the bat's flag is clear: it passes through the floor (R24.7)
    assert y_of(recs[fr[-1]], 1) == 8 + 2 * 60


@emulator
def test_a_solid_metatile_above_stops_a_rising_enemy_with_its_box_under_it(built):
    cells = {(c, 1): GROUND for c in range(16)}              # y 16 to 31
    s = Script(cells)
    s.spawn(SENTRY, 40, 70)
    s.frame()
    s.poke("enemy_vyh", 0, 0xF4)                             # -12 pixels a frame (the sentry's gravity pulls it back by 0.5 each frame)
    fr = s.frame(30)
    recs = play(built, s.steps)
    box = ROWS[SENTRY]
    stop = 32 - box["oy"]
    ys = [y_of(recs[k], 0) for k in fr]
    assert min(ys) == stop and all(y + box["oy"] >= 32 for y in ys)
    hit = next(n for n, y in enumerate(ys) if y == stop)
    assert vy_of(recs[fr[hit]], 0) == 0


@emulator
def test_the_hitbox_is_mirrored_about_the_origin_when_the_enemy_faces_left(built):
    """R3.15: the box is 4 wide at offset 2. At x = 34 facing right it covers pixels 36 to 39 (Metatile column 2), facing left 28 to 31 (column 1)."""
    cells = {(1, FLOOR_ROW): GROUND}
    s = Script(cells)
    s.spawn(BRUISER, 34, 8)
    s.spawn(BRUISER, 34, 8)
    s.poke("enemy_flags", 1, 1)
    s.frame()
    fr = s.frame(40)
    recs = play(built, s.steps)
    last = recs[fr[-1]]
    assert y_of(last, 0) > 90                                                                  # facing right: nothing under column 2, it fell out of the Room
    assert y_of(last, 1) == FLOOR_ROW * 16 - 4 - 2                                             # facing left: it stands on column 1


@emulator
@pytest.mark.parametrize("kind", ["water", "ladder"])
def test_water_and_ladder_metatiles_have_no_effect_on_an_enemy(built, kind):
    """R24.22: an Enemy that falls through a column of water (or a ladder) moves exactly as in an empty Room and stands on the floor below."""
    cells = {(2, r): MT[kind] for r in range(0, 4)}
    cells.update({(c, FLOOR_ROW): GROUND for c in range(16)})
    s = Script(cells)
    s.spawn(GRUNT, 36, 0)                                    # box at pixels 38 to 41: Metatile column 2
    s.frame()
    fr = s.frame(30)
    recs = play(built, s.steps)
    want = free_fall(ROWS[GRUNT]["gravity"], ROWS[GRUNT]["terminal"], 30, 0)
    top = FLOOR_ROW * 16 - 4 - 2
    for n, (y, vy) in enumerate(want):
        if y < top:
            assert (y_of(recs[fr[n]], 0), vy_of(recs[fr[n]], 0)) == (y, vy), (kind, n)         # the same frames as free fall, through the water or the ladder
    assert y_of(recs[fr[-1]], 0) == top and vy_of(recs[fr[-1]], 0) == 0
    assert any(y_of(recs[k], 0) + 2 < 64 and y_of(recs[k], 0) + 2 > 20 for k in fr)             # it was inside the column at some frame


# ------------------------------------------------------------------------------------------------ platforms (engine fix list item 3, R24.22 as changed): one way, from above
PLANK = MT["plank"]
PLANK_ROW = 2                                              # y 32 to 47
@emulator
def test_a_grounded_enemy_lands_on_a_platform_and_stands_on_it_and_a_flying_one_passes_through(built):
    cells = {(c, PLANK_ROW): PLANK for c in range(16)}
    cells.update({(c, FLOOR_ROW): GROUND for c in range(16)})
    s = Script(cells)
    s.add(0, w=no_sine())
    s.spawn(GRUNT, 40, 0)
    s.spawn(BAT, 40, 0)
    s.frame()
    s.poke("enemy_vyh", 1, 2)                              # the bat (no Solid_Collision_Flag) moves down 2 pixels a frame
    fr = s.frame(60)
    recs = play_rows(built, s.steps)
    box = ROWS[GRUNT]
    top = PLANK_ROW * 16
    assert all(y_of(recs[k], 0) + box["oy"] + box["h"] <= top for k in fr)                    # never into the plank
    last = recs[fr[-1]]
    assert y_of(last, 0) == top - box["h"] - box["oy"] and vy_of(last, 0) == 0 and last["enemy_yf"][0] == 0     # it stands on the plank
    assert y_of(recs[fr[-1]], 1) == 2 * 60                                                    # the bat went through the plank and the floor (2 pixels a frame from y 0)
@emulator
def test_a_rising_enemy_passes_up_through_a_platform_and_lands_on_it_when_it_falls_back(built):
    cells = {(c, PLANK_ROW): PLANK for c in range(16)}
    cells.update({(c, FLOOR_ROW): GROUND for c in range(16)})
    s = Script(cells)
    s.add(0, w=no_sine())
    box = ROWS[GRUNT]
    s.spawn(GRUNT, 40, FLOOR_ROW * 16 - box["h"] - box["oy"])   # standing on the floor
    s.frame()
    s.poke("enemy_vyh", 0, 0xF8)                           # -8 pixels a frame: up through the plank row
    fr = s.frame(60)
    recs = play_rows(built, s.steps)
    ys = [y_of(recs[k], 0) for k in fr]
    assert min(ys) + box["oy"] + box["h"] <= PLANK_ROW * 16                                   # the whole box rose above the plank: nothing stopped it
    assert ys[-1] == PLANK_ROW * 16 - box["h"] - box["oy"] and vy_of(recs[fr[-1]], 0) == 0   # then it came down on top of it
@emulator
def test_a_patrol_enemy_walks_on_a_platform_and_turns_at_its_ends(built):
    cells = {(c, PLANK_ROW): PLANK for c in range(2, 7)}  # a plank from x 32 to 111, nothing under it but the floor
    cells.update({(c, FLOOR_ROW): GROUND for c in range(16)})
    s = Script(cells)
    box = ROWS[GRUNT]
    y = PLANK_ROW * 16 - box["h"] - box["oy"]
    s.spawn(GRUNT, 70, y)
    s.frame()
    fr = s.frame(400)
    recs = play_rows(built, s.steps)
    assert all(y_of(recs[k], 0) == y for k in fr)                                              # it never left the plank
    xs = [recs[k]["enemy_xl"][0] for k in fr]
    flips = sum((recs[fr[n]]["enemy_flags"][0] ^ recs[fr[n - 1]]["enemy_flags"][0]) & 1 for n in range(1, len(fr)))
    assert flips >= 2 and min(xs) < 50 and max(xs) > 90, (flips, min(xs), max(xs))            # and walked from end to end, turning at each
# ------------------------------------------------------------------------------------------------ P13 (R31.26): seeded random sequences against the model
def random_script(seed, steps):
    rng = random.Random(seed)
    cells = {(c, FLOOR_ROW): GROUND for c in range(16) if rng.random() < 0.7}
    cells.update({(rng.randrange(16), rng.randrange(0, 4)): rng.choice([GROUND, MT["water"], MT["ladder"], MT["plank"]]) for _ in range(6)})      # planks: engine fix list item 3
    s = Script(cells)
    s.add(0, w=no_sine())
    m = Model(cells)
    log = []
    for _ in range(steps):
        op = rng.choices(["spawn", "frame", "set", "behavior", "on_hit", "poke"], [3, 8, 6, 3, 1, 2])[0]
        if op == "spawn":
            d, x, y = rng.randrange(len(ROWS) + 1), rng.randrange(8, 240), rng.randrange(0, 80)
            k = s.spawn(d, x, y)
            exp = m.spawn(d, x, y)
        elif op == "frame":
            k, exp = s.frame()[0], None
            m.frame()
        elif op == "set":
            i, t = rng.randrange(N), rng.choices(range(ls.COUNT + 1), [1, 1, 2, 2, 2, 2, 1])[0]
            if t in (ls.STUNNED, ls.KNOCKED_BACK):              # the frames of the reaction (what the damage function writes, part C), so that the state lasts some frames
                h = rng.randrange(1, 60)
                k = s.add(OP_SET, i, t, w=[("enemy_hit", i, h, 1)])
                m.a["enemy_hit"][i] = h
                exp = m.set_state(i, t)
            else:
                k, exp = s.set(i, t), m.set_state(i, t)
        elif op == "behavior":
            i, v = rng.randrange(N), rng.randrange(32)
            k, exp = s.behavior(i, v), m.behavior(i, v)
        elif op == "on_hit":
            i = rng.randrange(N)
            k, exp = s.on_hit(i), None
            m.on_hit(i)
        else:
            i, v, n = rng.randrange(N), rng.randrange(-300, 600), rng.choice(["v", "f"])
            if n == "v":
                k = s.add(0, w=[("enemy_vyl", i, v & 255, 1), ("enemy_vyh", i, (v >> 8) & 255, 1)])
                m.a["enemy_vyl"][i], m.a["enemy_vyh"][i] = v & 255, (v >> 8) & 255
            else:
                k = s.add(0, w=[("enemy_flags", i, v & 1, 1)])
                m.a["enemy_flags"][i] = v & 1
            exp = None
        log.append((k, op, exp, [list(m.a[n]) for n in ARRAYS], list(m.ast)))
    return s, log


@emulator
@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_p13_every_lifecycle_change_is_in_the_table_and_the_behavior_state_changes_only_while_active(built, seed):
    """R31.26. A seeded random sequence of spawns, pool frames, Lifecycle_State requests (valid and not), Behavior_State writes by an Archetype, on-hit calls and velocity pokes:
    after every step the whole pool equals the model's; between consecutive steps each entry's Lifecycle_State change is a move of the table (or a spawn into a free entry), and a
    Behavior_State that changed did so only in an entry that was active before the step (a fresh spawn and a freed entry excepted)."""
    s, log = random_script(seed, 260)
    recs = play_rows(built, s.steps)
    seen = set()
    for k, op, exp, arrays, ast in log:
        r = recs[k]
        for n, want in zip(ARRAYS, arrays):
            assert r[n] == want, (seed, k, op, n)
        assert r["enemy_astate"] == ast, (seed, k, op)
        if exp is not None:
            assert r["cp_r"] == exp, (seed, k, op)
        before = recs[k - 1]
        for i in range(N):
            a, b = lc_of(before, i), lc_of(r, i)
            if a != b:
                assert b in ls.ALLOWED[a], (seed, k, i, ls.STATES[a], ls.STATES[b])
                seen.add((a, b))
            elif a != ls.DESPAWNED and before["enemy_state"][i] & 31 != r["enemy_state"][i] & 31:
                assert a == ls.ACTIVE, (seed, k, i, "the Behavior_State changed in " + ls.STATES[a])
            if a != ls.DESPAWNED and b != ls.DESPAWNED and a != b:
                assert before["enemy_state"][i] & 31 == r["enemy_state"][i] & 31 or (a == ls.SPAWNING and b == ls.ACTIVE), (seed, k, i)
    assert (ls.DESPAWNED, ls.SPAWNING) in seen and (ls.SPAWNING, ls.ACTIVE) in seen and (ls.ACTIVE, ls.DYING) in seen


@emulator
def test_the_random_sequences_reach_every_move_of_the_table_between_them(built):
    covered = set()
    for seed in (1, 2, 3, 4, 5, 6):
        s, log = random_script(seed, 260)
        recs = play_rows(built, s.steps)
        for k, *_ in log:
            for i in range(N):
                a, b = lc_of(recs[k - 1], i), lc_of(recs[k], i)
                if a != b:
                    covered.add((a, b))
    allowed = {(a, b) for a in range(ls.COUNT) for b in ls.ALLOWED[a]}
    assert covered == allowed, (sorted(allowed - covered), sorted(covered - allowed))


# ------------------------------------------------------------------------------------------------ the Archetype stub and the RAM
@emulator
def test_the_test_archetype_counts_on_hit_calls_in_its_first_state_byte_and_updates_nothing(built):
    s = Script()
    s.spawn(BRUISER, 40, 8)
    s.frame()
    s.behavior(0, 7)
    hits = [s.on_hit(0) for _ in range(3)]
    k = s.frame()[0]
    recs = play(built, s.steps)
    assert [recs[h]["enemy_astate"][0] for h in hits] == [1, 2, 3]
    assert recs[k]["enemy_state"][0] == (ls.ACTIVE << 5) | 7                                    # the update of NONE leaves the Behavior_State alone
    assert recs[k]["enemy_astate"][1] == MARK


def map_segments(path):
    out, cur = {}, None
    for line in path.read_text().splitlines():
        if re.match(r"^\S+\.o:$", line):
            cur = line[:-1]
            out[cur] = {}
        elif cur and (m := re.match(r"^\s+(\w+)\s+Offs=\w+\s+Size=(\w+)", line)):
            out[cur][m.group(1)] = int(m.group(2), 16)
        elif line.startswith("Modules list") or line.startswith("Segment list"):
            cur = None
    return out


def enemy_bss(built, pool):
    """The BSS of enemy.o: the pool (25 bytes an entry: 17 shared, 8 Archetype_State; 24 before item 15 added the Spawn_Grace counter, R29.32), the Spawn_Queue 8, the window 2 and the armed bits, one bit per placement of the Room with the most placements (the Build_Tool sizes them, R29.29)."""
    most = max(sum(1 for o in layer["objects"] if o["class"] == "Enemy") for p in (PROJECT / "maps").glob("*.json")
               for layer in json.loads(p.read_text())["layers"] if layer["type"] == "objectgroup")
    return 25 * pool + 8 + 2 + max(1, -(-most // 8))
@emulator
def test_the_pool_is_100_bytes_of_engine_ram_and_the_code_is_in_bank_4_only(built_default):
    """ram-budget.md: Enemy_Pool 4 entries x 25 bytes (the default, R29.1, decision 40). enemy.c holds the pool in BSS (Engine RAM), the code in BANK4 and 6 bytes of table in the fixed bank's RODATA."""
    mods = map_segments(built_default.out / "combat_probe-combat.map")
    assert set(mods["enemy.o"]) == {"BSS", "BANK4", "RODATA"}
    assert mods["enemy.o"]["BSS"] == enemy_bss(built_default, 4) and mods["enemy.o"]["RODATA"] == 6 + 1 + 1      # + the spawn state of task 10.4 part C1 (queue 8, armed bits, window 2); RODATA: the 6 bytes of enemy_trans, enemy_pool_size (part C2) and enemy_pool_last (task 10.8: combat.s loops from ENEMY_COUNT - 1 down to 0 instead of a constant 5, so a smaller pool is not overrun)
    assert mods["enemy.o"]["BANK4"] <= 8192
@emulator
def test_the_pool_is_125_bytes_with_max_active_enemies_set_to_5_of_engine_ram_and_the_code_is_in_bank_4_only(built):
    """ram-budget.md: Max_Active_Enemies set to 5 in physics.yaml: 5 entries x 25 bytes. enemy.c holds the pool in BSS (Engine RAM), the code in BANK4 and 6 bytes of table in the fixed bank's RODATA."""
    mods = map_segments(built.out / "combat_probe-combat.map")
    assert set(mods["enemy.o"]) == {"BSS", "BANK4", "RODATA"}
    assert mods["enemy.o"]["BSS"] == enemy_bss(built, 5) and mods["enemy.o"]["RODATA"] == 6 + 1 + 1      # + the spawn state of task 10.4 part C1 (queue 8, armed bits, window 2); RODATA: the 6 bytes of enemy_trans, enemy_pool_size (part C2) and enemy_pool_last (task 10.8: combat.s loops from ENEMY_COUNT - 1 down to 0 instead of a constant 5, so a smaller pool is not overrun)
    assert mods["enemy.o"]["BANK4"] <= 8192
# ================================================================================================ part C: the damage function on pool Enemies and the Hit_Reaction (engine/src/combat.s, enemy.c)
# R26.3 to R26.13, R26.19 to R26.21, R26.23 to R26.25, R31.7 to R31.12; design 5.17. The scripts are those of test_combat.py (DScript): target(i, ...) puts Enemy i of definition row i in the
# pool, active, and patches the row (hitbox, Armor_Level, Invulnerable_Flag, Hit_Reaction, Knockback frames and speed, stun frames, deflect sound, Solid_Collision_Flag; no gravity).
# The expected values come from the requirements and the arguments of each script, never from a run. tgt_react is the on-hit count of the test Archetype (astate byte 0).
import test_combat as tc                                                       # noqa: E402
OP_APPLY, OP_PFRAME, OP_BEH = 20, 28, 31
PISTOL_W = tc.wcfg("pistol")
DMG = PISTOL_W["damage"]
def cscript(cells=None, built_=None):
    s = tc.DScript()
    if cells is not None:
        s.room(built_, cells)
    return s
def ex(rec, i):
    return rec["enemy_xl"][i] | (rec["enemy_xyhi"][i] & 15) << 8
def lc(rec, i):
    return rec["enemy_state"][i] >> 5
@emulator
@pytest.mark.parametrize("stun", [1, 5, 30])
def test_a_stun_suspends_the_archetype_update_for_exactly_the_stun_frames_from_the_frame_after_the_hit(built, stun):
    """R26.5, R26.19, R31.7, R31.9: after the hit the Enemy is stunned for exactly `stun` pool frames (the Archetype may not change the Behavior_State in any of them), then active at the
    unchanged Behavior_State; the on-hit function ran once (R31.8)."""
    s = cscript()
    s.target(0, 100, 40, w=4, h=4, health=50, react=2, stun=stun)
    s.add(0, w=[("enemy_state", 0, (ls.ACTIVE << 5) | 9, 1)])
    hit = s.apply(0, tc.PISTOL, 0)
    tries, frames = [], []
    for _ in range(stun + 2):
        tries.append(s.add(OP_BEH, 0, 3))                                      # what an Archetype update would do: only while active (R31.6)
        frames.append(s.add(OP_PFRAME))
    recs = tc.play(built, s.steps)
    r = recs[hit]
    assert (r["cp_r"], r["tgt_health"][0], lc(r, 0), r["enemy_hit"][0], r["tgt_react"][0]) == (tc.HIT_DAMAGE, 50 - DMG, ls.STUNNED, stun, 1)
    suspended = [n for n, k in enumerate(tries) if recs[k]["cp_r"] == 0]
    assert suspended == list(range(stun)), suspended                             # the frames 1 to stun after the hit: no update
    assert recs[frames[stun - 1]]["enemy_state"][0] == (ls.ACTIVE << 5) | 9      # active again after the last one, the Behavior_State unchanged
    assert recs[tries[stun]]["cp_r"] == 1
@emulator
@pytest.mark.parametrize("src_dx, left, right_expected", [(-5, False, True), (7, False, False), (0, True, True), (0, False, False), (-1, True, True), (1, True, False)])
def test_knockback_moves_away_from_the_hit_source_at_its_speed_for_its_frames(built, src_dx, left, right_expected):
    """R26.3, R26.7: horizontally away from the center of the Hit_Source, to the right when the centers are equal and the Enemy faces left, else to the left; `frames` frames at the
    speed (8.8 pixels per frame), then active (R31.9). The center of the hitbox is its first pixel plus half its width."""
    frames, speed = 4, 0x0180                                                   # 1.5 pixels a frame
    s = cscript()
    s.target(0, 100, 40, w=6, h=4, ox=2, health=50, react=1, kb_frames=frames, kb_speed=speed, left=left)
    first = 100 - 2 - 6 if left else 100 + 2
    center = first + 3
    hit = s.apply(0, tc.PISTOL, center + src_dx)
    fr = [s.add(OP_PFRAME) for _ in range(frames + 2)]
    recs = tc.play(built, s.steps)
    assert lc(recs[hit], 0) == ls.KNOCKED_BACK and recs[hit]["enemy_hit"][0] == frames and bool(recs[hit]["enemy_flags"][0] & 2) == right_expected
    sign = 1 if right_expected else -1
    for n, k in enumerate(fr, 1):
        moved = min(n, frames) * speed
        assert (ex(recs[k], 0) * 256 + recs[k]["enemy_xf"][0]) - 100 * 256 == sign * moved, n
        assert lc(recs[k], 0) == (ls.KNOCKED_BACK if n < frames else ls.ACTIVE), n
@emulator
@pytest.mark.parametrize("to_right", [True, False])
def test_knockback_stops_at_a_solid_metatile_and_the_box_never_overlaps_one(built, to_right):
    """R26.4, R26.20: a solid-colliding Enemy knocked toward a solid column stops with its box against the column on every frame and never inside it; a non-solid one passes."""
    GROUND = MT["ground"]
    cells = {(8 if to_right else 3, r): GROUND for r in range(6)}               # pixels 128 to 143 (right) or 48 to 63 (left)
    for start in (100, 110, 119, 122) if to_right else (70, 75, 66, 68):
        for speed in (0x0100, 0x0280, 0x0733):
            s = cscript(cells, built)
            s.target(0, start, 40, w=5, h=6, ox=1, health=200, react=1, kb_frames=30, kb_speed=speed, solid=1)
            s.target(1, start, 40, w=5, h=6, ox=1, health=200, react=1, kb_frames=30, kb_speed=speed, solid=0)
            src = start - 50 if to_right else start + 50
            s.apply(0, tc.PISTOL, src)
            s.apply(1, tc.PISTOL, src)
            fr = [s.add(OP_PFRAME) for _ in range(30)]
            recs = tc.play(built, s.steps)
            wall0, wall1 = (128, 143) if to_right else (48, 63)
            for n, k in enumerate(fr, 1):
                x0 = ex(recs[k], 0) + 1
                assert x0 + 4 < wall0 or x0 > wall1, (start, speed, n, x0)        # never overlaps the solid column
                want = start * 256 + (1 if to_right else -1) * n * speed
                if to_right:
                    solid_want = want if (want >> 8) <= wall0 - 5 - 1 else (wall0 - 6) * 256        # the box ends on pixel wall0 - 1
                else:
                    solid_want = want if (want >> 8) + 1 >= wall1 + 1 else wall1 * 256             # the box starts on pixel wall1 + 1
                assert ex(recs[k], 0) * 256 + recs[k]["enemy_xf"][0] == solid_want, (start, speed, n)
                want = max(want, 0)
                assert ex(recs[k], 1) * 256 + recs[k]["enemy_xf"][1] == want, (start, speed, n)      # the flag is clear: it passes
@emulator
def test_both_applies_the_knockback_first_and_the_suspension_lasts_exactly_the_stun_frames(built):
    """R26.8: the Knockback and the Stun start on the hit frame; the Enemy moves for the Knockback frames, then holds still, and is active after exactly the stun frames."""
    kb, stun, speed = 3, 10, 0x0200
    s = cscript()
    s.target(0, 100, 40, w=4, h=4, health=50, react=3, kb_frames=kb, kb_speed=speed, stun=stun)
    hit = s.apply(0, tc.PISTOL, 0)                                              # the source is far left: to the right
    tries, fr = [], []
    for _ in range(stun + 1):
        tries.append(s.add(OP_BEH, 0, 4))
        fr.append(s.add(OP_PFRAME))
    recs = tc.play(built, s.steps)
    assert lc(recs[hit], 0) == ls.STUNNED and recs[hit]["enemy_hit"][0] == stun                  # both is stunned for the stun duration (lifecycle.md)
    assert [ex(recs[k], 0) for k in fr] == [100 + 2 * min(n, kb) for n in range(1, stun + 2)]
    assert [n for n, k in enumerate(tries) if recs[k]["cp_r"] == 0] == list(range(stun))
    assert lc(recs[fr[stun - 2]], 0) == ls.STUNNED and lc(recs[fr[stun - 1]], 0) == ls.ACTIVE
@emulator
@pytest.mark.parametrize("react", [1, 2, 3])
def test_a_second_hit_during_the_reaction_deals_damage_and_neither_restarts_nor_extends_it(built, react):
    """R26.9, R31.10: a second hit (from the other side) halfway through: the damage is applied, the frames left and the Knockback direction stay, the reaction ends when the first one
    would have; the on-hit function runs for each hit (R31.8)."""
    kb, stun, speed = 6, 12, 0x0100
    total = kb if react == 1 else stun
    s = cscript()
    s.target(0, 100, 40, w=4, h=4, health=50, react=react, kb_frames=kb, kb_speed=speed, stun=stun)
    s.apply(0, tc.PISTOL, 0)
    fr = [s.add(OP_PFRAME) for _ in range(3)]
    second = s.apply(0, tc.PISTOL, 300)
    fr += [s.add(OP_PFRAME) for _ in range(total)]
    recs = tc.play(built, s.steps)
    r = recs[second]
    assert (r["cp_r"], r["tgt_health"][0], r["enemy_hit"][0], r["tgt_react"][0]) == (tc.HIT_DAMAGE, 50 - 2 * DMG, total - 3, 2)
    assert bool(r["enemy_flags"][0] & 2) == (react != 2)
    states = [lc(recs[k], 0) for k in fr]
    assert states.index(ls.ACTIVE) == total - 1                                    # ended on frame `total` after the first hit
    if react != 2:
        assert ex(recs[fr[-1]], 0) == 100 + kb
@emulator
def test_a_killing_hit_sets_dying_with_no_reaction_and_no_on_hit_call_and_spawning_or_dying_takes_no_damage(built):
    """R26.10, R31.11: Health 0: dying (the dying frames of the row), no Hit_Reaction, no on-hit call. R31.12: a hit on a spawning or dying Enemy is not a hit (HIT_NONE)."""
    s = cscript()
    s.target(0, 100, 40, health=DMG, react=3, kb_frames=4, kb_speed=0x100, stun=10, dying=7)
    kill = s.apply(0, tc.PISTOL, 0)
    again = s.apply(0, tc.PISTOL, 0)
    s.target(1, 120, 40, health=50, react=2, stun=10, state=ls.SPAWNING << 5)
    spawning = s.apply(1, tc.PISTOL, 0)
    recs = tc.play(built, s.steps)
    r = recs[kill]
    assert (r["cp_r"], r["tgt_health"][0], lc(r, 0), r["enemy_hit"][0], r["tgt_react"][0]) == (tc.HIT_KILL, 0, ls.DYING, 0, 0)
    assert recs[again]["cp_r"] == tc.HIT_NONE and recs[again]["tgt_react"][0] == 0
    r = recs[spawning]
    assert (r["cp_r"], r["tgt_health"][1], lc(r, 1), r["tgt_react"][1]) == (tc.HIT_NONE, 50, ls.SPAWNING, 0)
def damage_weapons():
    names = [w["name"] for w in tc.CFG["main_weapons"] + tc.CFG["temporary_weapons"]] + [x["name"] for x in tc.CFG["special_items"] if "weapon" in x]
    return [(tc.wid(n), tc.wcfg(n)) for n in names]
@emulator
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_p17_armor_and_invulnerability_leave_health_unchanged_and_a_pierced_armor_takes_the_full_damage(built, seed):
    """P17 (R26.21, R26.24, R26.25, R26.11 to R26.13): a seeded random sequence of hits with every Weapon on five Enemies (Armor_Level 0 to 3, one invulnerable, random Hit_Reactions);
    the Health of an invulnerable Enemy never changes, nor that of an Enemy hit by a Weapon whose Armor_Piercing_Level is below its Armor_Level, and any other hit takes exactly the
    damage (at least 0). Deflected hits apply no reaction and no on-hit call. Pool frames between the hits end the reactions as the requirements say."""
    rng = random.Random(seed)
    weapons = damage_weapons()
    s = cscript()
    enemies = []
    for i in range(N):
        e = dict(armor=rng.randrange(4), invuln=(i == 4), health=rng.randrange(60, 250), react=rng.randrange(4))
        enemies.append(e)
        s.target(i, 30 + 40 * i, 40, w=4, h=4, armor=e["armor"], health=e["health"], flags=tc.TF_ACTIVE | (TF_INVULN if e["invuln"] else 0), react=e["react"], kb_frames=2,
                 kb_speed=0x80, stun=3)
    health = [e["health"] for e in enemies]
    react = [0] * N
    log = []
    for _ in range(120):
        if rng.random() < 0.3:
            s.add(OP_PFRAME)
            continue
        i = rng.randrange(N)
        wid_, w = rng.choice(weapons)
        k = s.apply(i, wid_, rng.randrange(0, 256))
        e = enemies[i]
        if health[i] == 0:
            want = tc.HIT_NONE
        elif e["invuln"] or w["pierce"] < e["armor"]:
            want = tc.HIT_DEFLECT
        else:
            health[i] = max(0, health[i] - w["damage"])
            want = tc.HIT_KILL if health[i] == 0 else tc.HIT_DAMAGE
            react[i] += want == tc.HIT_DAMAGE
        log.append((k, i, want, list(health), list(react)))
    recs = tc.play(built, s.steps)
    for k, i, want, h, rc in log:
        assert recs[k]["cp_r"] == want, (seed, k, i)
        assert recs[k]["tgt_health"] == h, (seed, k)
        assert recs[k]["tgt_react"] == rc, (seed, k)
    assert recs[log[-1][0]]["tgt_health"][4] == enemies[4]["health"]
TF_INVULN = tc.TF_INVULN
@emulator
def test_a_detonation_applies_each_enemys_own_armor_and_reaction(built):
    """R26.23: the dynamite blast (Armor_Piercing_Level 1) on five Enemies in the square: Armor_Level 0 and 1 take the damage and react (stun, knockback), 2 and 3 and the invulnerable
    one do not (no reaction, no on-hit call, a deflect sound request each for the two that define one)."""
    sc = [dict(x=90, y=30, health=100, armor=0, react=2, stun=9), dict(x=95, y=30, health=100, armor=1, react=1, kb_frames=3, kb_speed=0x100),
          dict(x=100, y=30, health=100, armor=2, react=2, stun=9, sound=4), dict(x=105, y=30, health=100, armor=3, react=1, kb_frames=3, kb_speed=0x100),
          dict(x=110, y=30, health=100, flags=tc.TF_ACTIVE | TF_INVULN, react=2, stun=9, sound=6)]
    recs, idx = tc.det_run(built, sc, tc.GRENADE_AT)
    r = recs[idx[0]]
    d = tc.DYN_W["damage"]
    assert r["tgt_health"] == [100 - d, 100 - d, 100, 100, 100]
    assert [lc(r, i) for i in range(5)] == [ls.STUNNED, ls.KNOCKED_BACK, ls.ACTIVE, ls.ACTIVE, ls.ACTIVE]
    assert r["tgt_react"] == [1, 1, 0, 0, 0] and r["tgt_deflect"] == [0, 0, 1, 1, 1]
    assert r["sfx_count"] == 2 and r["sfx_last"] == 6 + 1
@emulator
def test_a_deflected_hit_requests_the_deflect_sound_of_the_enemy_and_a_damaging_hit_none(built):
    """R26.11, R26.12: an invulnerable or armored Enemy that defines a deflect sound requests it (audio_sfx_req = the effect index + 1, stream 0) on each deflected hit; one with none
    (255) requests nothing, nor does a damaging hit."""
    s = cscript()
    s.target(0, 100, 40, health=50, armor=3, sound=2)
    s.target(1, 120, 40, health=50, flags=tc.TF_ACTIVE | TF_INVULN, sound=5)
    s.target(2, 140, 40, health=50, armor=3)
    s.target(3, 160, 40, health=50, sound=1)
    a = s.apply(0, tc.PISTOL, 0)
    b = s.apply(1, tc.PISTOL, 0)
    c = s.apply(2, tc.PISTOL, 0)
    d = s.apply(3, tc.PISTOL, 0)
    e = s.apply(0, tc.PISTOL, 0)
    recs = tc.play(built, s.steps)
    assert [(recs[k]["cp_r"], recs[k]["sfx_count"], recs[k]["sfx_last"]) for k in (a, b, c, d, e)] == [
        (tc.HIT_DEFLECT, 1, 3), (tc.HIT_DEFLECT, 2, 6), (tc.HIT_DEFLECT, 2, 6), (tc.HIT_DAMAGE, 2, 6), (tc.HIT_DEFLECT, 3, 3)]
    assert recs[e]["tgt_health"][:4] == [50, 50, 50, 50 - DMG]
# ================================================================================================ part D: contact damage (R26.6, R31.7, R31.12, R19.1, R19.2; design 5.6 step 5)
# Expected values come from the requirements and rectangle arithmetic on the Player_Hitbox of the hero Sprite_Definition at (PX, PY) and the 4 x 4 box that DScript.target gives an Enemy
# (offset 0, facing right): the hitbox of an Enemy at origin x spans x to x + 3. The Player's invincibility counter only runs in a Physics_Step, which the probe does not run, so a script ends
# the window by writing ph_inv.
CONTACT, HEALTH0 = 3, 20
def pbox():
    return (tc.PX + tc.HERO["offset_x"], tc.PY + tc.HERO["offset_y"], tc.PX + tc.HERO["offset_x"] + tc.HERO["width"] - 1, tc.PY + tc.HERO["offset_y"] + tc.HERO["height"] - 1)
def contact_script(x, y, contact=CONTACT, inv=0, **row):
    """A new game with the Player at (PX, PY), Health HEALTH0 and no invincibility; Enemy 0 at origin (x, y), its contact damage patched to `contact`."""
    s = cscript()
    tc.new_game(s)
    s.target(0, x, y, w=4, h=4, health=50, **row)
    s.add(0, w=[("enemy_table", 1 + 1, contact, 1), ("ph_health", 0, HEALTH0, 1), ("ph_inv", 0, inv, 1)])
    return s
@emulator
def test_contact_hurts_once_per_invincibility_window_with_the_contact_damage_of_the_row(built):
    """R26.6, R19.2: the first frame of overlap takes the contact damage and starts the window; while it runs, more frames of overlap take nothing; when it ends the next frame hurts again."""
    s = contact_script(44, 50)
    f1 = s.add(OP_PFRAME)
    f2 = s.add(OP_PFRAME)
    f3 = s.add(OP_PFRAME)
    s.add(0, w=[("ph_inv", 0, 0, 1)])
    f4 = s.add(OP_PFRAME)
    recs = tc.play(built, s.steps)
    assert [recs[k]["ph_health"] for k in (f1, f2, f3, f4)] == [HEALTH0 - CONTACT, HEALTH0 - CONTACT, HEALTH0 - CONTACT, HEALTH0 - 2 * CONTACT]
    assert recs[f1]["ph_inv"] == 60 and recs[f4]["ph_inv"] == 60
@emulator
def test_a_spawning_or_dying_enemy_hurts_nothing(built):
    """R31.12: spawning and dying Enemies are not updated beyond their timers: no contact damage, even when they overlap the Player. A spawning one hurts on the frame after it turns active."""
    s = contact_script(44, 50, state=ls.SPAWNING << 5)
    s.add(0, w=[("enemy_timer", 0, 1, 1)])
    sp1 = s.add(OP_PFRAME)
    sp2 = s.add(OP_PFRAME)
    s.target(1, 44, 50, w=4, h=4, health=50, state=ls.DYING << 5)
    s.add(0, w=[("enemy_table", 1 + 24 + 1, CONTACT, 1), ("enemy_timer", 1, 3, 1), ("enemy_state", 0, 0, 1), ("ph_inv", 0, 0, 1)])
    d1 = s.add(OP_PFRAME)
    d2 = s.add(OP_PFRAME)
    d3 = s.add(OP_PFRAME)
    recs = tc.play(built, s.steps)
    assert (lc(recs[sp1], 0), recs[sp1]["ph_health"]) == (ls.ACTIVE, HEALTH0)
    assert recs[sp2]["ph_health"] == HEALTH0 - CONTACT
    assert [(lc(recs[k], 1), recs[k]["ph_health"]) for k in (d1, d2, d3)] == [(ls.DYING, HEALTH0 - CONTACT), (ls.DYING, HEALTH0 - CONTACT), (ls.DESPAWNED, HEALTH0 - CONTACT)]
@emulator
@pytest.mark.parametrize("lifecycle", [ls.STUNNED, ls.KNOCKED_BACK])
def test_a_stunned_or_knocked_back_enemy_still_hurts_on_contact(built, lifecycle):
    """R26.6: contact damage applies in the states active, stunned and knocked_back."""
    s = contact_script(44, 50, state=lifecycle << 5)
    s.add(0, w=[("enemy_hit", 0, 5, 1)])
    f = s.add(OP_PFRAME)
    recs = tc.play(built, s.steps)
    assert (lc(recs[f], 0), recs[f]["ph_health"]) == (lifecycle, HEALTH0 - CONTACT)
@emulator
@pytest.mark.parametrize("x, away_right", [(44, True), (50, False)])
def test_the_player_is_knocked_back_away_from_the_enemy(built, x, away_right):
    """R19.1: the Player's Knockback velocity points away from the center of the Enemy hitbox: the Player center is at 48; an Enemy box at 44 to 47 (center 46) pushes it right, one at 50 to 53 (center 52) left."""
    s = contact_script(x, 50)
    f = s.add(OP_PFRAME)
    recs = tc.play(built, s.steps)
    vx = recs[f]["ph_vx"]
    assert recs[f]["ph_health"] == HEALTH0 - CONTACT and recs[f]["ph_kb"] > 0
    assert (0 < vx < 0x8000) if away_right else (vx >= 0x8000)
@emulator
def test_contact_damage_0_does_nothing(built):
    s = contact_script(44, 50, contact=0)
    f = s.add(OP_PFRAME)
    recs = tc.play(built, s.steps)
    assert (recs[f]["ph_health"], recs[f]["ph_inv"], recs[f]["ph_kb"], recs[f]["ph_vx"]) == (HEALTH0, 0, 0, 0)
@emulator
def test_one_pixel_of_overlap_hurts_and_zero_pixels_does_not(built):
    """R26.6: the boxes are inclusive pixel ranges. The 4 x 4 Enemy box is moved along each axis so that it shares 1 pixel with the Player box, and 1 pixel further so that it shares none."""
    x0, y0, x1, y1 = pbox()
    cases = [(x0 - 3, 50, True), (x0 - 4, 50, False), (x1, 50, True), (x1 + 1, 50, False),
             (44, y0 - 3, True), (44, y0 - 4, False), (44, y1, True), (44, y1 + 1, False)]
    s = cscript()
    frames = []
    for x, y, _ in cases:
        tc.new_game(s)
        s.target(0, x, y, w=4, h=4, health=50)
        s.add(0, w=[("enemy_table", 1 + 1, CONTACT, 1), ("ph_health", 0, HEALTH0, 1), ("ph_inv", 0, 0, 1)])
        frames.append(s.add(OP_PFRAME))
    recs = tc.play(built, s.steps)
    for (x, y, hurts), k in zip(cases, frames):
        assert recs[k]["ph_health"] == (HEALTH0 - CONTACT if hurts else HEALTH0), (x, y)
@emulator
def test_cycles_of_enemy_frame_with_5_enemies_are_measured(built):
    """The figures go to docs/maintainer-notes/task-10/10.2-tables.md. Includes the banked call (trampoline) of the probe."""
    s = cscript()
    tc.new_game(s)
    for i in range(5):
        s.target(i, 100 + 20 * i, 20, w=4, h=4, health=50)
        s.add(0, w=[("enemy_table", 1 + 24 * i + 1, CONTACT, 1)])
    far, hit_inv, hit_dmg = [], [], []
    far = [s.add(OP_PFRAME) for _ in range(12)]                            # consecutive calls: a call with an NMI inside is not timed (0), so some of them are lost
    s.add(0, w=[("ph_inv", 0, 60, 1)] + s.move(0, 44, 50))
    hit_inv = [s.add(OP_PFRAME) for _ in range(12)]
    for rep in range(12):
        s.add(0, w=[("ph_inv", 0, 0, 1), ("ph_health", 0, HEALTH0, 1), ("ph_state", 0, tc.GROUNDED, 1)])
        hit_dmg.append(s.add(OP_PFRAME))
    recs = tc.play(built, s.steps)
    best = {k: max([recs[i]["cycles"] for i in v] + [0]) for k, v in (("none overlapping", far), ("one overlapping, Player invincible", hit_inv), ("one overlapping, damage applied", hit_dmg))}
    print("enemy_frame cycles (largest timed call):", best)
    assert all(v > 0 for v in best.values())
    assert all(recs[i]["ph_health"] == HEALTH0 - CONTACT for i in hit_dmg[:1])
# ------------------------------------------------------------------------------------------------ part F1b: cycles of the whole per-Enemy physics, and the model on physics-heavy sequences
def cycle_script(built, gravity, solid, y, vy, overlap=None, inv=0, n=5, walk=False):
    """A new game and a floor on Metatile row FLOOR_ROW; 5 active Enemies (4 x 4 boxes, contact damage CONTACT, `gravity`, the Solid_Collision_Flag `solid`) far from the Player. Before each of 12
    timed calls the Enemies are put back at y with the velocity vy (8.8); with `overlap`, Enemy 0 is put at that (x, y) instead and the Player's invincibility is `inv`."""
    s = cscript()
    tc.new_game(s)
    s.room(built, {(c, FLOOR_ROW): GROUND for c in range(16)})
    for i in range(5):
        kb = dict(react=1, kb_frames=60, kb_speed=0x100, state=ls.KNOCKED_BACK << 5 if i < n else 0, eflags=2) if walk else {}
        s.target(i, 100 + 20 * i, y, w=4, h=4, health=50, gravity=gravity, solid=solid, flags=tc.TF_ACTIVE if i < n else 0, **kb)
        s.add(0, w=[("enemy_table", 1 + 24 * i + 1, CONTACT, 1)])
    ks = []
    for _ in range(40):
        w = []
        for i in range(5):
            x, yy = overlap if (overlap and i == 0) else (100 + 20 * i, y)
            w += [("enemy_hit", i, 50, 1)] if walk else []
            w += [("enemy_vyl", i, vy & 255, 1), ("enemy_vyh", i, (vy >> 8) & 255, 1), ("enemy_yf", i, 0, 1)] + s.move(i, x, yy)
        s.add(0, w=w + [("ph_inv", 0, inv, 1), ("ph_health", 0, HEALTH0, 1), ("ph_state", 0, tc.GROUNDED, 1)])
        ks.append(s.add(OP_PFRAME))
    return s, ks
CYCLE_CASES = {                                       # name: arguments of cycle_script
    "5 resting (gravity 64, vy 0, on the floor)": dict(gravity=64, solid=1, y=FLOOR_ROW * 16 - 4, vy=0),
    "5 walking (knocked_back, 1 px a frame to the right, gravity 64, on the floor)": dict(gravity=64, solid=1, y=FLOOR_ROW * 16 - 4, vy=0, walk=True),
    "5 falling (gravity 64, vy 2 px a frame, in the air)": dict(gravity=64, solid=1, y=10, vy=0x200),
    "5 flying (gravity 0, vy 1 px a frame, not solid)": dict(gravity=0, solid=0, y=10, vy=0x100),
    "5 flying, one overlapping, Player invincible": dict(gravity=0, solid=0, y=10, vy=0x100, overlap=(44, 50), inv=60),
    "5 resting, one overlapping, damage applied": dict(gravity=64, solid=1, y=FLOOR_ROW * 16 - 4, vy=0, overlap=(44, 40 + 4)),
}
@emulator
def test_cycles_of_enemy_frame_with_gravity_and_velocity_are_measured_and_within_the_budget(built):
    """Part F1b: every case is the largest of 40 timed calls (an NMI inside a call is not timed), including the probe's banked call (about 475 cycles with no Enemy). Figures and the
    budget of design 3.4 (about 700 an Enemy): docs/maintainer-notes/task-10/10.2-tables.md, "enemy_frame cycles". The ceilings are the part F1b figures plus about 3 percent; a contact on an invincible frame must
    add under 500 cycles."""
    best = {}
    for name, kw in CYCLE_CASES.items():
        s, ks = cycle_script(built, **kw)
        recs = tc.play(built, s.steps)
        best[name] = max(recs[k]["cycles"] for k in ks)
    print("enemy_frame cycles (largest timed call):", best)
    assert all(v > 0 for v in best.values()), best
    for (name, v), ceiling in zip(best.items(), CYCLE_CEILINGS):
        assert v <= ceiling, (name, v, ceiling)
    fly, fly_inv = best["5 flying (gravity 0, vy 1 px a frame, not solid)"], best["5 flying, one overlapping, Player invincible"]
    assert fly_inv - fly < 500, best
CYCLE_CEILINGS = (5750, 9450, 5670, 2820, 2750, 8580)       # measured in part F1b: 5,260, 8,673, 5,185, 2,645, 2,280, 7,995; engine fix list item 3 (one-way platforms: the crossing test and the second srow, scolp) measured 5,577, 9,160, 5,502, 2,737, 2,372, 8,329
# The model on physics-heavy sequences (part F1b: enemy_physics and enemy_knock replaced the C functions). Each seed patches the 5 rows of the probe's table to random hitboxes
# (1 to 33 pixels, offsets -20 to 20, so boxes span several Metatiles and leave the Room on the left and the top), gravity, terminal velocities and Hit_Reactions, builds a Room
# with a broken floor, walls and a ceiling block, and plays spawns, frames, Knockbacks to either side (enemy_hit and EF_KB_RIGHT written as the damage function writes them),
# velocity pokes and facing changes (the mirrored hitbox). After every step the whole pool equals the Model's.
class RowModel(Model):
    """The Model, with the rows patched by the script, counting the events the sequences must reach."""
    def __init__(self, cells, rows):
        super().__init__(cells)
        self.rows = rows
        self.seen = set()
    def physics(self, i):
        global ROWS
        keep, ROWS = ROWS, self.rows
        try:
            a = self.a
            vy0 = s16(a["enemy_vyh"][i] << 8 | a["enemy_vyl"][i])
            g = self.rows[a["enemy_def"][i]]["gravity"]
            super().physics(i)
            vy1 = s16(a["enemy_vyh"][i] << 8 | a["enemy_vyl"][i])
            if self.rows[a["enemy_def"][i]]["solid"] and (vy0 + g) != 0 and vy1 == 0:
                self.seen.add("stop down" if vy0 + g > 0 else "stop up")
            if g and vy1 == s16(self.rows[a["enemy_def"][i]]["terminal"]) and vy1 > 0:
                self.seen.add("terminal")
            if g and vy0 > 0 and vy1 > 0:
                self.seen.add("falling")
        finally:
            ROWS = keep
    def patrol(self, i):
        global ROWS
        keep, ROWS = ROWS, self.rows
        try:
            super().patrol(i)
        finally:
            ROWS = keep
    def knock(self, i):
        global ROWS
        keep, ROWS = ROWS, self.rows
        try:
            a = self.a
            r = self.rows[a["enemy_def"][i]]
            x0 = a["enemy_xl"][i] | (a["enemy_xyhi"][i] & 15) << 8
            p = (x0 << 8 | a["enemy_xf"][i]) + (r["kb_speed"] if a["enemy_flags"][i] & 2 else -r["kb_speed"])
            gate = r["stun"] - r["kb_frames"] if r["react"] == 3 else 0
            moving = r["react"] in (1, 3) and a["enemy_hit"][i] > gate
            super().knock(i)
            x1 = a["enemy_xl"][i] | (a["enemy_xyhi"][i] & 15) << 8
            if moving:
                self.seen.add("knock")
                if r["solid"] and 0 <= p >> 8 <= 4095 and x1 != p >> 8:
                    self.seen.add("wall " + ("right" if a["enemy_flags"][i] & 2 else "left") + (" mirrored" if a["enemy_flags"][i] & 1 else ""))
        finally:
            ROWS = keep
def physics_script(seed, steps=220):
    rng = random.Random(seed)
    cells = {(c, FLOOR_ROW): GROUND for c in range(16) if rng.random() < 0.8}
    for c in rng.sample(range(16), 3):                                         # walls, 2 or 3 Metatiles tall, on the floor
        cells.update({(c, r): GROUND for r in range(FLOOR_ROW - rng.choice([2, 3]), FLOOR_ROW)})
    cells[(rng.randrange(16), 0)] = GROUND
    cells[(rng.randrange(16), 1)] = MT["water"]
    rows = [dict(r) for r in ROWS]
    s = Script(cells)
    writes = no_sine()
    for d in range(N):
        g = rng.choice([0, 0, 64, 128, 300])
        new = dict(w=rng.choice([0, 1, 4, 12, 16, 20, 33]), h=rng.choice([1, 4, 15, 16, 20]), ox=rng.randrange(-20, 21), oy=rng.randrange(-20, 21), gravity=g,
                   terminal=rng.choice([0x80, 0x600, 0x7F0]) if g else 0, solid=rng.choice([0, 1, 1, 1]), react=rng.choice([1, 3]), kb_frames=rng.randrange(1, 12),
                   kb_speed=rng.choice([0x80, 0x200, 0x340, 0x500]))
        new["stun"] = new["kb_frames"] + rng.randrange(0, 20) if new["react"] == 3 else 0
        rows[d].update(new)
        for off, key, n in ((4, "w", 1), (5, "h", 1), (6, "ox", 1), (7, "oy", 1), (8, "gravity", 2), (10, "terminal", 2), (13, "solid", 1), (16, "react", 1), (17, "kb_frames", 1),
                            (18, "kb_speed", 2), (20, "stun", 1)):
            writes.append(("enemy_table", 1 + 24 * d + off, new[key] & (0xFF if n == 1 else 0xFFFF), n))
    s.add(0, w=writes)
    m = RowModel(cells, rows)
    log = []
    for _ in range(steps):
        op = rng.choices(["spawn", "frame", "knock", "poke_v", "face"], [2, 12, 3, 2, 2])[0]
        if op == "spawn":
            d, x, y = rng.randrange(N), rng.randrange(0, 260), rng.randrange(0, 80)
            k = s.spawn(d, x, y)
            m.spawn(d, x, y)
        elif op == "frame":
            k = s.frame()[0]
            m.frame()
        elif op == "knock":                                                    # what the damage function does for a Hit_Reaction (part C): the frames, the side, the state
            i = rng.randrange(N)
            r = rows[m.a["enemy_def"][i]]
            h, side = (r["stun"] if r["react"] == 3 else r["kb_frames"]), rng.choice([0, 2])
            t = ls.STUNNED if r["react"] == 3 else ls.KNOCKED_BACK
            f = (m.a["enemy_flags"][i] & ~2) | side
            k = s.add(OP_SET, i, t, w=[("enemy_hit", i, h, 1), ("enemy_flags", i, f, 1)])
            m.a["enemy_hit"][i], m.a["enemy_flags"][i] = h, f
            m.set_state(i, t)
        elif op == "poke_v":
            i, v = rng.randrange(N), rng.randrange(-0x500, 0x500)
            k = s.add(0, w=[("enemy_vyl", i, v & 255, 1), ("enemy_vyh", i, (v >> 8) & 255, 1)])
            m.a["enemy_vyl"][i], m.a["enemy_vyh"][i] = v & 255, (v >> 8) & 255
        else:
            i = rng.randrange(N)
            f = m.a["enemy_flags"][i] ^ 1
            k = s.add(0, w=[("enemy_flags", i, f, 1)])
            m.a["enemy_flags"][i] = f
        log.append((k, op, [list(m.a[n]) for n in ARRAYS]))
    return s, log, m
def play_rows(b, steps):
    """play() for scripts that patch enemy_table (the Lua writes the rows into the PRG ROM image)."""
    result = run_rom(b.rom, b.sym, f"ENEMY_TABLE_PRG = {b.table_prg}\n" + lua_steps(steps), timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    assert int(result.info["steps"]) == len(steps)
    return parse(result.info["records"])
@emulator
@pytest.mark.parametrize("seed", [11, 12, 13, 14, 15, 16])
def test_falling_landing_rising_and_knockback_into_walls_match_the_model_with_any_hitbox_facing_either_way(built, seed):
    s, log, m = physics_script(seed)
    recs = play_rows(built, s.steps)
    for k, op, arrays in log:
        for n, want in zip(ARRAYS, arrays):
            assert recs[k][n] == want, (seed, k, op, n, recs[k][n], want)
    assert {"falling", "stop down", "knock"} <= m.seen, (seed, m.seen)
    PHYSICS_SEEN.update(m.seen)
PHYSICS_SEEN: set = set()
@emulator
def test_the_physics_sequences_reach_terminal_velocity_ceilings_and_wall_stops_on_both_sides_mirrored_or_not(built):
    """Runs after the seeded test (the same seeds, played again when that test was not run)."""
    if not PHYSICS_SEEN:
        for seed in (11, 12, 13, 14, 15, 16):
            PHYSICS_SEEN.update(physics_script(seed)[2].seen)
    want = {"falling", "terminal", "stop down", "stop up", "knock", "wall right", "wall left", "wall right mirrored", "wall left mirrored"}
    assert want <= PHYSICS_SEEN, sorted(want - PHYSICS_SEEN)
# ------------------------------------------------------------------------------------------------ task 10.3 part B: enemy_walk (probe op 32)
# One horizontal step by the row's ER_SPEED (8.8) toward EF_LEFT, the leading-column solid stop of the Knockback, and the edge test of a grounded Enemy (R25.2 to R25.4). `walk_model`
# is written from the requirements and the Knockback rules (R26.4), not from the assembler.
OP_WALK = 32
EW_BLOCKED, EW_EDGE = 1, 2
def walk_model(m, spec, x, xf):
    """One step of an Enemy with spec = dict(w, h, ox, oy, speed, left, gravity, solid, y) at the pixel x and fraction xf; returns (x, xf, result)."""
    left, w, ox = spec["left"], spec["w"], spec["ox"]
    blocked = 0
    p = (x << 8 | xf) + (-spec["speed"] if left else spec["speed"])
    x, xf = p >> 8, p & 255
    if x < 0:
        x, xf, blocked = 0, 0, 1
    elif x > 4095:
        x, xf, blocked = 4095, 0, 1
    if spec["solid"]:
        x0 = x - ox - w if left else x + ox
        y0 = spec["y"] + spec["oy"]
        if not left:
            edge = x0 + w - 1
            if m.solid_col(edge, y0, y0 + spec["h"] - 1):
                x0, xf, blocked = ((edge >> 4) << 4) - w, 0, 1
        elif x0 < 0 or m.solid_col(x0, y0, y0 + spec["h"] - 1):
            x0, xf, blocked = (0 if x0 < 0 else ((x0 >> 4) + 1) << 4), 0, 1
        x = x0 + ox + w if left else x0 - ox
        if x < 0:
            x, xf = 0, 0
    edge = 0
    if spec["gravity"]:
        x0 = x - ox - w if left else x + ox
        lead = x0 if left else x0 + w - 1
        edge = 0 if m.support(lead, spec["y"] + spec["oy"] + spec["h"]) else EW_EDGE                   # a platform carries the foot too (engine fix list item 3)
    return x, xf, blocked | edge
def walk_spec(**kw):
    spec = dict(w=4, h=4, ox=0, oy=0, speed=0x100, left=False, gravity=64, solid=1, x=40)
    spec.update(kw)
    spec["y"] = FLOOR_ROW * 16 - spec["h"] - spec["oy"]            # the box stands on the floor row
    return spec
def run_walks(built, cells, specs, steps):
    """Enemy k of `specs` takes `steps` calls of enemy_walk, one after the other in turn; every result is compared with walk_model. Returns the list of per-step results of each Enemy."""
    s = cscript(cells, built)
    for k, sp in enumerate(specs):
        s.target(k, sp["x"], sp["y"], w=sp["w"], h=sp["h"], ox=sp["ox"], oy=sp["oy"], gravity=sp["gravity"], solid=sp["solid"], left=sp["left"], health=50)
        s.add(0, w=[("enemy_table", 1 + 24 * k + 2, sp["speed"], 2)])
    calls = [[s.add(OP_WALK, k) for _ in range(steps)] for k in range(len(specs))]
    recs = tc.play(built, s.steps)
    m = Model(cells)
    seen = []
    for k, sp in enumerate(specs):
        x, xf, got = sp["x"], 0, []
        for n, idx in enumerate(calls[k]):
            x, xf, res = walk_model(m, sp, x, xf)
            r = recs[idx]
            assert (ex(r, k), r["enemy_xf"][k], r["cp_r"]) == (x, xf, res), (k, n, sp, (ex(r, k), r["enemy_xf"][k], r["cp_r"]), (x, xf, res))
            got.append(res)
        seen.append(got)
    return seen
FLOOR = {(c, FLOOR_ROW): GROUND for c in range(16)}
SPEEDS = (0x0100, 0x0180, 0x0033, 0x0500)
@emulator
def test_walk_moves_by_exactly_the_row_speed_either_way_with_the_fraction_carried_and_reports_nothing_on_flat_floor(built):
    """R25.2: speed from the row's ER_SPEED (8.8), direction from EF_LEFT; hitboxes mirrored when facing left (ox 0, 3 and -2, widths 1, 4, 7)."""
    specs = [walk_spec(left=lf, speed=sp, w=w, ox=ox, x=120) for lf in (False, True) for sp, w, ox in zip(SPEEDS, (4, 1, 7, 4), (0, 3, -2, 0))][:5]
    seen = run_walks(built, FLOOR, specs, 15)
    assert all(r == 0 for g in seen for r in g), seen
    s = cscript(FLOOR, built)
    s.target(0, 120, 60, w=4, h=4, gravity=64, solid=1, health=50)
    s.add(0, w=[("enemy_table", 1 + 2, 0x0180, 2)])
    calls = [s.add(OP_WALK, 0) for _ in range(6)]
    recs = tc.play(built, s.steps)
    assert [(ex(recs[k], 0), recs[k]["enemy_xf"][0]) for k in calls] == [((120 * 256 + 0x180 * n) >> 8, (0x180 * n) & 255) for n in range(1, 7)]
    s = cscript(FLOOR, built)
    s.target(0, 120, 60, w=4, h=4, gravity=64, solid=1, health=50, left=True)
    s.add(0, w=[("enemy_table", 1 + 2, 0x0180, 2)])
    calls = [s.add(OP_WALK, 0) for _ in range(6)]
    recs = tc.play(built, s.steps)
    assert [(ex(recs[k], 0), recs[k]["enemy_xf"][0]) for k in calls] == [(((120 * 256) - 0x180 * n) >> 8, ((120 * 256) - 0x180 * n) & 255) for n in range(1, 7)]
@emulator
@pytest.mark.parametrize("left", [False, True])
def test_walk_stops_flush_against_a_wall_never_overlaps_it_and_reports_blocked(built, left):
    """R25.3, R26.4: a wall column (Metatile column 8 or 3, four rows tall) stops the step with the box against it; the result says blocked on the first stopped step (and on every later step for a speed of a pixel or more)."""
    col = 3 if left else 8
    cells = dict(FLOOR)
    cells.update({(col, r): GROUND for r in range(4)})
    specs = [walk_spec(left=left, speed=sp, w=w, ox=ox, x=(100 if left else 90) + 3 * k) for k, (sp, w, ox) in enumerate(zip(SPEEDS + (0x0240,), (4, 1, 7, 4, 5), (0, 3, -2, 1, 0)))]
    seen = run_walks(built, cells, specs, 260)
    for g, sp in zip(seen, SPEEDS + (0x0240,)):
        assert g[0] == 0 and EW_BLOCKED in g, g
        if sp >= 0x100:                                    # a step of a pixel or more meets the wall again every time; a slower one only when its fraction carries into the next pixel
            assert all(r == EW_BLOCKED for r in g[g.index(EW_BLOCKED):]), g
    s = cscript(cells, built)                      # the box is flush: its last (or first) pixel is the pixel next to the wall
    s.target(0, 90 if not left else 100, 60, w=4, h=4, solid=1, gravity=64, left=left, health=50)
    s.add(0, w=[("enemy_table", 1 + 2, 0x0300, 2)])
    calls = [s.add(OP_WALK, 0) for _ in range(40)]
    recs = tc.play(built, s.steps)
    x = ex(recs[calls[-1]], 0)
    x0 = x - 4 if left else x
    assert (x0 == 4 * 16 if left else x0 + 3 == 8 * 16 - 1) and recs[calls[-1]]["enemy_xf"][0] == 0
@emulator
def test_walk_reports_an_edge_at_a_ledge_and_at_a_one_tile_gap_and_a_flying_enemy_has_none(built):
    """R25.4: a grounded Enemy whose leading foot has no solid Metatile under it gets the edge bit (the step itself is still made); on a flat floor never; gravity 0: never, and it flies on."""
    ledge = {(c, FLOOR_ROW): GROUND for c in range(8)}                    # the floor ends at pixel 127
    gap = {(c, FLOOR_ROW): GROUND for c in range(16) if c != 8}           # a one Tile gap, pixels 128 to 143
    gap_l = {(c, FLOOR_ROW): GROUND for c in range(16) if c != 5}         # a gap on the left, pixels 80 to 95
    for cells, left, x in ((ledge, False, 100), (gap, False, 100), (gap_l, True, 130), (FLOOR, False, 100), (FLOOR, True, 100)):
        specs = [walk_spec(left=left, speed=sp, w=w, ox=ox, x=x + 2 * k) for k, (sp, w, ox) in enumerate(zip(SPEEDS + (0x0240,), (4, 1, 7, 4, 5), (0, 3, -2, 1, 0)))]
        seen = run_walks(built, cells, specs, 15 if cells is FLOOR else 260)
        if cells is FLOOR:
            assert all(r == 0 for g in seen for r in g)
        else:
            assert all(EW_EDGE in g for g in seen), seen
            assert all(g[0] == 0 for g in seen)                     # the first step is still on the floor
    fly = [walk_spec(left=lf, speed=0x0180, gravity=0, solid=0, x=100) for lf in (False, True)]
    seen = run_walks(built, ledge, fly, 30)
    assert all(r == 0 for g in seen for r in g)
@emulator
def test_cycles_of_one_enemy_walk_call_are_measured(built):
    """The figures go to docs/maintainer-notes/task-10/10.2-tables.md under '10.3 cycles': the largest of 12 timed calls (a call with an NMI inside is not timed), including the probe's banked call."""
    cases = {"flat floor": (FLOOR, False, 100), "blocked by a wall": ({**FLOOR, **{(8, r): GROUND for r in range(4)}}, False, 124),
             "edge at a ledge": ({(c, FLOOR_ROW): GROUND for c in range(8)}, False, 124), "flying": (FLOOR, False, 100)}
    best = {}
    for name, (cells, left, x) in cases.items():
        s = cscript(cells, built)
        fly = name == "flying"
        s.target(0, x, 60, w=4, h=4, gravity=0 if fly else 64, solid=0 if fly else 1, left=left, health=50)
        s.add(0, w=[("enemy_table", 1 + 2, 0x0200, 2)])
        ks = [s.add(OP_WALK, 0, w=s.move(0, x, 60) + [("enemy_xf", 0, 0, 1)]) for _ in range(12)]
        recs = tc.play(built, s.steps)
        best[name] = max(recs[k]["cycles"] for k in ks)
    print("enemy_walk cycles (largest of 12, with the banked call):", best)
    assert all(0 < v < 1500 for v in best.values()), best
    assert 0 < best["flying"] < best["flat floor"]
# ------------------------------------------------------------------------------------------------ Patrol (task 10.3 part C; R25.1 to R25.4, R31.7)
# Enemies spawned with enemy_spawn (the probe's Patrol Enemies: grunt 1 px a frame, walker 12/16 px a frame, dazed with a stun reaction) and run with enemy_frame. Expected values come from the
# requirements: start toward the left, one step of the row's speed a frame, reverse at a wall or at a cell without support, never overlap a solid, the box rests on support.
WALKER, DAZED = DEF["walker"], DEF["dazed"]
PY = FLOOR_ROW * 16 - 4 - 2                              # origin y of the 4 x 4 box (offset 2, 2) standing on the floor row
def patrol_run(built, cells, x, d=GRUNT, frames=300, setup=None):
    s = Script(cells)
    s.spawn(d, x, PY)
    s.frame()
    if setup:
        setup(s)
    ks = s.frame(frames)
    recs = play(built, s.steps)
    return [recs[k] for k in ks], Model(cells)
def box_of(rec, d):
    r = ROWS[d]
    x = rec["enemy_xl"][0] | (rec["enemy_xyhi"][0] & 15) << 8
    x0 = x - r["ox"] - r["w"] if rec["enemy_flags"][0] & 1 else x + r["ox"]
    y0 = y_of(rec, 0) + r["oy"]
    return x0, y0, r
def check_resting_and_free(recs, m, d):
    for n, rec in enumerate(recs):
        x0, y0, r = box_of(rec, d)
        assert y0 + r["h"] == FLOOR_ROW * 16, n                                                            # R25.4: the box rests on the floor row
        assert not any(m.solid_col(c, y0, y0 + r["h"] - 1) for c in (x0, x0 + r["w"] - 1)), (n, x0)       # and overlaps no solid
        assert any(m.solid(c, y0 + r["h"]) for c in range(x0, x0 + r["w"])), (n, x0)                      # a supporting Metatile under some part of it
def turns(recs):
    return [n for n in range(1, len(recs)) if (recs[n]["enemy_flags"][0] ^ recs[n - 1]["enemy_flags"][0]) & 1]
@emulator
def test_a_patrol_enemy_spawns_facing_left_and_has_no_archetype_state(built):
    s = Script(FLOOR)
    k = s.spawn(GRUNT, 100, PY)
    recs = play(built, s.steps)
    assert recs[k]["enemy_flags"][0] & 1 == 1 and recs[k]["enemy_astate"][:ASTATE] == [0] * ASTATE
@emulator
@pytest.mark.parametrize("d", [GRUNT, WALKER])
def test_a_patrol_enemy_does_not_reverse_on_flat_floor_and_walks_left_by_the_row_speed(built, d):
    recs, m = patrol_run(built, FLOOR, 120, d, frames=60)
    sp = ROWS[d]["speed"]
    assert not turns(recs)
    for n, rec in enumerate(recs):
        p = (120 * 256) - sp * (n + 1)
        assert (rec["enemy_xl"][0] | (rec["enemy_xyhi"][0] & 15) << 8, rec["enemy_xf"][0]) == (p >> 8, p & 255), n
    check_resting_and_free(recs, m, d)
@emulator
@pytest.mark.parametrize("d", [GRUNT, WALKER])
def test_a_patrol_enemy_reverses_at_a_wall_on_either_side_and_never_overlaps_it(built, d):
    cells = {**FLOOR, **{(c, r): GROUND for c in (3, 12) for r in range(4)}}                  # walls at pixels 48 to 63 and 192 to 207
    recs, m = patrol_run(built, cells, 120, d, frames=700)
    t = turns(recs)
    assert len(t) >= 4, t
    check_resting_and_free(recs, m, d)
    boxes = [box_of(rec, d)[0] for rec in recs]
    r = ROWS[d]
    assert min(boxes) == 64 and max(boxes) + r["w"] - 1 == 191, (min(boxes), max(boxes))          # flush with both walls
    assert [bool(recs[n]["enemy_flags"][0] & 1) for n in t[:3]] == [False, True, False]            # left first, then right, then left
@emulator
@pytest.mark.parametrize("d", [GRUNT, WALKER])
def test_a_patrol_enemy_reverses_at_a_ledge_and_never_steps_over_it(built, d):
    cells = {(c, FLOOR_ROW): GROUND for c in range(8, 16)}                                    # the floor starts at pixel 128 and ends with the Room at 255
    recs, m = patrol_run(built, cells, 160, d, frames=700)
    assert len(turns(recs)) >= 4
    check_resting_and_free(recs, m, d)
    boxes = [box_of(rec, d)[0] for rec in recs]
    assert min(boxes) >= 128 and max(boxes) + ROWS[d]["w"] - 1 <= 255
    assert min(boxes) <= 129                                                                         # it walks up to the ledge
@emulator
@pytest.mark.parametrize("d", [GRUNT, WALKER])
def test_a_patrol_enemy_reverses_at_a_one_tile_gap_and_stays_on_its_side(built, d):
    cells = {(c, FLOOR_ROW): GROUND for c in range(16) if c != 8}                              # a gap at pixels 128 to 143 (the right side is never reached from the left)
    recs, m = patrol_run(built, cells, 60, d, frames=900)
    assert len(turns(recs)) >= 4
    check_resting_and_free(recs, m, d)
    boxes = [box_of(rec, d)[0] for rec in recs]
    assert max(boxes) + ROWS[d]["w"] - 1 <= 127, max(boxes)
@emulator
def test_a_patrol_enemy_walks_the_same_distance_in_both_directions(built):
    cells = {**FLOOR, **{(c, r): GROUND for c in (3, 12) for r in range(4)}}
    recs, _ = patrol_run(built, cells, 120, GRUNT, frames=700)
    t = turns(recs)
    xs = [rec["enemy_xl"][0] | (rec["enemy_xyhi"][0] & 15) << 8 for rec in recs]                # the origin: the box mirrors about it at each turn (R3.15), 64 to 188 left, 70 to 186 as origins
    spans = [(t[k + 1] - t[k], abs(xs[t[k + 1]] - xs[t[k]])) for k in range(len(t) - 1)]
    assert spans[0][1] == spans[1][1] == spans[2][1] == 116, spans                                 # the same 116 pixels left and right
    assert spans[0][0] == spans[1][0] == spans[2][0], spans                                         # in the same number of frames
@emulator
def test_a_patrol_enemy_is_suspended_while_stunned_and_keeps_patrolling_afterwards(built):
    """R31.7, R31.9: the hit reaction (stun, 7 frames, set directly) holds the Enemy still; when it ends the Enemy walks on in the direction it had, at its speed."""
    def setup(s):
        s.frame(5)
        s.set(0, ls.STUNNED)
        s.poke("enemy_hit", 0, 7)
    recs, m = patrol_run(built, FLOOR, 150, DAZED, frames=30, setup=setup)
    xs = [(rec["enemy_xl"][0], rec["enemy_xf"][0]) for rec in recs]
    stunned = [n for n, rec in enumerate(recs) if lc_of(rec, 0) == ls.STUNNED]
    assert len(stunned) == 6 and all(xs[n] == xs[stunned[0]] for n in stunned), stunned          # 7 frames without an update: the 7th ends the reaction (the first record is the 1st)
    after = stunned[-1] + 1
    assert xs[after] == xs[stunned[0]]                                                             # the frame that ends the reaction does not walk either
    sp = ROWS[DAZED]["speed"]
    assert lc_of(recs[after], 0) == ls.ACTIVE
    p0 = xs[stunned[0]][0] * 256 + xs[stunned[0]][1]
    for k in range(1, 6):
        p = p0 - sp * k
        assert xs[after + k] == (p >> 8, p & 255), k
    assert all(rec["enemy_flags"][0] & 1 for rec in recs)
@emulator
@pytest.mark.parametrize("seed", [21, 22])
def test_patrol_sequences_match_the_model_with_walls_ledges_and_gaps(built, seed):
    rng = random.Random(seed)
    cells = {(c, FLOOR_ROW): GROUND for c in range(16) if rng.random() > 0.2}
    cells.update({(c, r): GROUND for c in rng.sample(range(16), 3) for r in range(4)})
    s = Script(cells)
    ds = [GRUNT, WALKER, DAZED, GRUNT, WALKER]
    m = Model(cells)
    for k, d in enumerate(ds):
        x = rng.randrange(8, 240)
        s.spawn(d, x, PY)
        m.spawn(d, x, PY)
    for _ in range(300):
        s.frame()
    recs = play(built, s.steps)
    fr = [n for n, st in enumerate(s.steps) if st.op == OP_FRAME]
    for n in fr:
        m.frame()
        for name in ("enemy_xl", "enemy_xyhi", "enemy_xf", "enemy_flags", "enemy_yl", "enemy_state"):
            assert recs[n][name] == m.a[name], (seed, n, name, recs[n][name], m.a[name])
@emulator
def test_cycles_of_enemy_frame_with_5_patrolling_enemies_are_measured(built):
    """Task 10.3 part C; figures in docs/maintainer-notes/task-10/10.2-tables.md under '10.3 cycles'. 5 active Patrol Enemies (4 x 4 boxes, speed 1 px a frame, gravity 64) on a floor: walking, and with one of them
    at a wall (reverses every frame it is put back). The largest of 40 timed calls, including the probe's banked call."""
    best = {}
    for name, wall in (("5 patrolling on flat floor", False), ("5 patrolling, all at a wall (turn every frame)", True)):
        s = cscript()
        tc.new_game(s)
        cells = {(c, FLOOR_ROW): GROUND for c in range(16)}
        if wall:
            cells.update({(c, r): GROUND for c in (3,) for r in range(4)})
        s.room(built, cells)
        for i in range(5):
            s.target(i, 100 + 20 * i, PY, w=4, h=4, health=50, gravity=64, solid=1, left=True)
            s.add(0, w=[("enemy_table", 1 + 24 * i + 1, 0, 1), ("enemy_table", 1 + 24 * i + 2, 0x100, 2), ("enemy_table", 1 + 24 * i + 6, 2, 1), ("enemy_table", 1 + 24 * i + 7, 2, 1),
                        ("enemy_table", 1 + 24 * i + 23, 1, 1)])
        ks = []
        for _ in range(40):
            w = []
            for i in range(5):
                w += [("enemy_vyl", i, 0, 1), ("enemy_vyh", i, 0, 1), ("enemy_yf", i, 0, 1), ("enemy_xf", i, 0, 1), ("enemy_flags", i, 1, 1)] + s.move(i, 70 if wall else 100 + 20 * i, PY)
            s.add(0, w=w + [("ph_inv", 0, 60, 1), ("ph_health", 0, HEALTH0, 1), ("ph_state", 0, tc.GROUNDED, 1)])
            ks.append(s.add(OP_PFRAME))
        recs = tc.play(built, s.steps)
        best[name] = max(recs[k]["cycles"] for k in ks)
    print("enemy_frame cycles with 5 Patrol Enemies (largest timed call):", best)
    assert all(0 < v < 14000 for v in best.values()), best

# ------------------------------------------------------------------------------------------------ Sine_Flyer (task 10.3 part D; R25.10 to R25.12, R31.7)
# The probe's `wave` (a Sine_Flyer, speed 20/16 px a frame) with its parameter row patched per test: amplitude, period and the phase step (the Build_Tool's rounding). The model is the requirement text:
# the offset is amplitude x sin(2 pi t / period) within 1 pixel (the ideal sine, not the Engine's table), t counting the Archetype updates since spawn; the Engine's integer model (`sine_offset`) must also
# match exactly, because R25.12 asks the offset to repeat after each period.
import math                                                                    # noqa: E402
import sys                                                                     # noqa: E402
sys.path.insert(0, str(REPO / "build_tool"))
from nesbuild.enemies import phase_step, sine_offset, sine_table              # noqa: E402
WAVE = DEF["wave"]
WAVE_SPEED = ROWS[WAVE]["speed"]
SINE_Y = 100                                                                   # the placement y: the centre line, in the middle of nowhere (the Room is 96 pixels tall and empty, outside it nothing is solid)
def param_writes(b, d, amplitude, period):
    at = b.sym["enemy_param_table"] - b.sym["enemy_table"] + 1 + 8 * d
    step = phase_step(period)
    return [("enemy_table", at + 0, amplitude, 1), ("enemy_table", at + 1, period, 1), ("enemy_table", at + 5, step & 255, 1), ("enemy_table", at + 6, step >> 8, 1)]
def player_x(x):
    return [("ph_x", 1, x & 255, 1), ("ph_x", 2, x >> 8, 1)]
def sine_run(b, amplitude, period, frames, x=100, y=SINE_Y, cells=None, rows=(), setup=None, px=None, moves=()):
    """Spawns a `wave` at (x, y) with the Player at px (default x), runs the spawning frame and `frames` more. `moves`: {frame number: new Player x}. Returns the records of the update frames."""
    s = Script(cells)
    s.add(0, w=param_writes(b, WAVE, amplitude, period) + list(rows) + player_x(x if px is None else px))
    s.spawn(WAVE, x, y)
    s.frame()
    if setup:
        setup(s)
    ks = []
    for n in range(frames):
        if n in moves:
            s.add(0, w=player_x(moves[n]))
        ks += s.frame()
    recs = play_rows(b, s.steps)
    return [recs[k] for k in ks], recs, ks
def sine_y(rec):
    return y_of(rec, 0)
PAIRS = [(16, 64), (24, 100), (64, 16)]
@emulator
@pytest.mark.parametrize("amplitude,period", PAIRS)
def test_a_sine_flyer_stays_within_1_pixel_of_the_ideal_sine_for_several_periods_and_repeats_each_period(built, amplitude, period):
    frames = 4 * period
    recs, _, _ = sine_run(built, amplitude, period, frames)
    table, step = sine_table(), phase_step(period)
    for n, rec in enumerate(recs):                                              # update n (0 on the first active frame): offset of t = n
        ideal = amplitude * math.sin(2 * math.pi * n / period)
        assert abs(sine_y(rec) - SINE_Y - ideal) <= 1.0 + 1e-9, (n, sine_y(rec), ideal)                                # R25.11: 1 pixel
        assert sine_y(rec) - SINE_Y == sine_offset(amplitude, step, n % period, table), n                              # and the Engine's own model
        assert abs(sine_y(rec) - SINE_Y) <= amplitude + 1, n                                                           # R25.12
        assert rec["enemy_atimer"][0] == (n + 1) % period, n                                                           # the frame count wraps at the period
    assert [sine_y(r) for r in recs[:period]] == [sine_y(r) for r in recs[period:2 * period]] == [sine_y(r) for r in recs[3 * period:]]   # R25.12: repeats after each period
    assert max(sine_y(r) for r in recs) - SINE_Y >= amplitude - 1 and SINE_Y - min(sine_y(r) for r in recs) >= amplitude - 1       # it reaches the crests
@emulator
def test_a_sine_flyer_spawns_at_phase_0_with_the_placement_y_as_the_centre_line_and_keeps_the_state_in_the_archetype_bytes(built):
    s = Script()
    s.add(0, w=param_writes(built, WAVE, 24, 100) + player_x(150))
    k = s.spawn(WAVE, 100, 77)
    f = s.frame()[0]                                                             # spawning -> active: no Archetype update yet
    u = s.frame()[0]                                                             # the first update
    recs = play_rows(built, s.steps)
    a = recs[k]["enemy_astate"][:ASTATE]
    assert a == [77, 0, 0, 0, 0, 0, 0, 0] and recs[k]["enemy_atimer"][0] == 0, a           # spawn y, the phase 0, the count 0 (no Player x since engine fix list item 2)
    assert recs[k]["enemy_flags"][0] & 1 == 0                                         # it starts toward the Player's side: the Player (x 150) is to the right
    assert (y_of(recs[f], 0), recs[f]["enemy_atimer"][0]) == (77, 0)
    assert (y_of(recs[u], 0), recs[u]["enemy_atimer"][0]) == (77, 1)               # offset 0 at phase 0
    assert recs[u]["enemy_astate"][4] | recs[u]["enemy_astate"][5] << 8 == phase_step(100)
    assert vy_of(recs[u], 0) == 0 and recs[u]["enemy_yf"][0] == 0
@emulator
def test_a_stun_suspends_a_sine_flyer_and_the_phase_continues_where_it_stopped(built):
    def setup(s):
        s.frame(10)
        s.set(0, ls.STUNNED)
        s.poke("enemy_hit", 0, 7)
    _, allrecs, ks = sine_run(built, 24, 100, 40, setup=setup, rows=[("enemy_table", 1 + 24 * WAVE + 16, 0, 1)])      # Hit_Reaction none: the stun alone (no Knockback motion)
    step, table = phase_step(100), sine_table()
    updates, skipped = 10, 0                                                      # the 10 frames of the setup are updates too
    for k in ks:
        pre = lc_of(allrecs[k - 1], 0)
        if pre == ls.ACTIVE:                                                      # an update: the next offset of the sequence, whatever happened before
            assert sine_y(allrecs[k]) - SINE_Y == sine_offset(24, step, updates % 100, table), (k, updates)
            assert allrecs[k]["enemy_atimer"][0] == (updates + 1) % 100, (k, updates)
            updates += 1
        else:                                                                     # stunned: nothing moves, the count and the phase stay
            assert pre == ls.STUNNED, pre
            assert sine_y(allrecs[k]) == sine_y(allrecs[k - 1]) and allrecs[k]["enemy_atimer"][0] == allrecs[k - 1]["enemy_atimer"][0], k
            assert allrecs[k]["enemy_astate"][4:6] == allrecs[k - 1]["enemy_astate"][4:6], k
            skipped += 1
    assert (updates, skipped) == (43, 7), (updates, skipped)                      # 6 stunned records and the frame that ends the reaction (R31.9)
ROOM_END = 16 * 16                                                              # the probe's Room is 16 Metatiles wide: its right end is pixel 256 ((col_wlim + 1) * 16)
WAVE_W, WAVE_OX = 4, 2                                                          # the probe's `wave` uses the `spark` Sprite: hitbox 4 x 4 at offset 2, 2
def bounce_model(x, left, speed, frames, w=WAVE_W, ox=WAVE_OX, end=ROOM_END):
    """Engine fix list item 2 (R25.11 as changed): each update steps by speed (8.8) in the facing direction, never toward the Player; when the hitbox (mirrored facing left) reaches an end
    of the Room the direction flips and the box of the new facing is put flush with that end, the fraction 0. Returns the (x, xf, left) after each update."""
    out, p = [], x << 8
    for _ in range(frames):
        p += -speed if left else speed
        x = p >> 8
        if left and x - ox - w <= 0:                                            # turned around, then the box of the new facing (x + ox) put flush with the end
            p, left = max(0, -ox) << 8, False
        elif not left and x + ox + w >= end:                                    # facing left the box is x - ox - w
            p, left = min(4095, end + ox) << 8, True
        out.append((p >> 8, p & 255, left))
    return out
@emulator
def test_a_sine_flyer_flies_its_own_way_turns_around_at_both_ends_of_the_room_and_ignores_the_player(built):
    """Engine fix list item 2: the Sine_Flyer starts toward the Player's side, then keeps flying in that direction until its hitbox reaches an end of the Room, turns around there and goes on;
    a Player that moves (left, right, above, below) changes neither its x nor its y: the y is always the spawn y plus the sine offset."""
    speed, frames = 0x300, 200                                                     # 3 px a frame: both ends of the 256 pixel Room within 200 frames
    table, step = sine_table(), phase_step(100)
    for px, left in ((180, False), (20, True)):
        s = Script()
        s.add(0, w=param_writes(built, WAVE, 24, 100) + [("enemy_table", 1 + 24 * WAVE + 2, speed, 2)] + player_x(px))
        s.spawn(WAVE, 100, SINE_Y)
        s.frame()
        ks = []
        for n in range(frames):
            if n % 20 == 0:                                                        # the Player jumps about: its x and y never pull the Enemy
                s.add(0, w=player_x((n * 37) % 240) + [("ph_y", 1, (n * 13) % 200, 1), ("ph_y", 2, 0, 1)])
            ks += s.frame()
        allrecs = play_rows(built, s.steps)
        recs = [allrecs[k] for k in ks]
        want = bounce_model(100, left, speed, frames)
        got = [(r["enemy_xl"][0] | (r["enemy_xyhi"][0] & 15) << 8, r["enemy_xf"][0], bool(r["enemy_flags"][0] & 1)) for r in recs]
        assert got == want, next(n for n in range(frames) if got[n] != want[n])
        boxes = [x - WAVE_OX - WAVE_W if lf else x + WAVE_OX for x, _, lf in got]
        turns = [n for n in range(1, frames) if got[n][2] != got[n - 1][2]]
        assert {got[n][2] for n in turns} == {False, True}                                # it turned at both ends
        for n in turns:                                                                   # at the right end the new (left) box is flush with pixel 255; at the left end x is 0 (the box at offset 2 starts at 2)
            assert (boxes[n] + WAVE_W == ROOM_END) if got[n][2] else (got[n][0] == 0 and boxes[n] == WAVE_OX), (n, got[n])
        assert [sine_y(r) for r in recs] == [SINE_Y + sine_offset(24, step, n % 100, table) for n in range(frames)]   # the y is the wave alone
@emulator
def test_a_sine_flyer_with_the_solid_flag_stops_flush_at_a_wall_and_turns_around(built):
    cells = {(8, r): GROUND for r in range(ROOM_ROWS)}                            # a wall at pixels 128 to 143 over the whole Room height
    solid = [("enemy_table", 1 + 24 * WAVE + 13, 1, 1), ("enemy_table", 1 + 24 * WAVE + 4, 4, 1), ("enemy_table", 1 + 24 * WAVE + 5, 4, 1), ("enemy_table", 1 + 24 * WAVE + 6, 2, 1),
             ("enemy_table", 1 + 24 * WAVE + 7, 2, 1)]
    recs, _, _ = sine_run(built, 24, 100, 120, x=60, y=40, px=220, cells=cells, rows=solid)
    boxes = []
    for r in recs:
        x = r["enemy_xl"][0] | (r["enemy_xyhi"][0] & 15) << 8
        x0 = x - 2 - 4 if r["enemy_flags"][0] & 1 else x + 2                       # the 4 x 4 box at offset 2, 2 (mirrored facing left)
        boxes.append(x0)
        assert x0 + 3 < 128, x0                                                    # never into the wall
    top = boxes.index(127 - 3)                                                     # flush against it
    assert recs[top]["enemy_flags"][0] & 1 == 0 and recs[top + 1]["enemy_flags"][0] & 1 == 1      # it turned around there
    assert all(boxes[n] < boxes[n - 1] for n in range(top + 2, len(boxes)))         # and flies away from it
@emulator
def test_a_sine_flyer_with_the_solid_flag_stops_at_a_floor_and_one_without_passes_through(built):
    cells = {(c, FLOOR_ROW): GROUND for c in range(16)}                           # the floor at y 64 to 79
    solid = [("enemy_table", 1 + 24 * WAVE + 13, 1, 1), ("enemy_table", 1 + 24 * WAVE + 4, 4, 1), ("enemy_table", 1 + 24 * WAVE + 5, 4, 1), ("enemy_table", 1 + 24 * WAVE + 6, 2, 1),
             ("enemy_table", 1 + 24 * WAVE + 7, 2, 1)]
    recs, _, _ = sine_run(built, 24, 100, 200, y=50, cells=cells, rows=solid)       # the lowest point 74 is inside the floor
    ys = [sine_y(r) for r in recs]
    assert max(ys) + 2 + 4 == 64 and min(ys) == 50 - 24, (max(ys), min(ys))        # the box rests on the floor row (y + oy + h = 64), the crest is unaffected
    assert all(vy_of(r, 0) == 0 for r in recs)
    free, _, _ = sine_run(built, 24, 100, 200, y=50, cells=cells)                    # the flag clear (the Sine_Flyer default): through the floor
    table, step = sine_table(), phase_step(100)
    assert [sine_y(r) for r in free] == [50 + sine_offset(24, step, n % 100, table) for n in range(200)]
@emulator
def test_a_sine_flyer_at_the_top_of_the_world_follows_the_sine_where_it_can_and_never_goes_above_0(built):
    recs, _, _ = sine_run(built, 24, 100, 100, y=10)
    table, step = sine_table(), phase_step(100)
    assert [sine_y(r) for r in recs] == [max(0, 10 + sine_offset(24, step, n, table)) for n in range(100)]
@emulator
def test_cycles_of_enemy_frame_with_5_sine_flyers_are_measured(built):
    """Task 10.3 part D; figures in docs/maintainer-notes/task-10/10.2-tables.md under '10.3 cycles'. 5 active Sine_Flyers (4 x 4 boxes, amplitude 24, period 100), flying, and put back at x 100 every
    frame (since engine fix list item 2 a Sine_Flyer never follows the Player; the Player x writes are left over and do nothing). The largest of 40 timed calls, including the probe's banked call."""
    best = {}
    at = built.sym["enemy_param_table"] - built.sym["enemy_table"] + 1
    for name, hold, solid in (("5 flying toward a far Player", False, 0), ("5 holding over the Player", True, 0), ("5 flying toward a far Player, Solid_Collision_Flag set", False, 1)):
        s = cscript()
        tc.new_game(s)
        s.room(built, {(c, FLOOR_ROW): GROUND for c in range(16)} if solid else {})
        for i in range(5):
            s.target(i, 100 if hold else 100 + 20 * i, 20, w=4, h=4, health=50, solid=solid)
            s.add(0, w=[("enemy_table", 1 + 24 * i + 1, 0, 1), ("enemy_table", 1 + 24 * i + 2, 0x140, 2), ("enemy_table", 1 + 24 * i + 23, 3, 1)] + param_writes(built, i, 24, 100)
                  + [("enemy_astate", 8 * i, 20, 1), ("enemy_astate", 8 * i + 2, 100 if hold else 2000 & 255, 1), ("enemy_astate", 8 * i + 3, 0 if hold else 2000 >> 8, 1)])
        s.add(0, w=player_x(100 if hold else 2000))
        ks = []
        for _ in range(40):
            s.add(0, w=[("ph_inv", 0, 60, 1), ("ph_health", 0, HEALTH0, 1), ("ph_state", 0, tc.GROUNDED, 1)] + ([w for i in range(5) for w in s.move(i, 100, 20)] if hold else []))
            ks.append(s.add(OP_PFRAME))
        recs = tc.play(built, s.steps)
        best[name] = max(recs[k]["cycles"] for k in ks)
    print("enemy_frame cycles with 5 Sine_Flyers (largest timed call):", best)
    assert all(0 < v < 20000 for v in best.values()), best
# ------------------------------------------------------------------------------------------------ task 10.8: enemy_spawn in assembler (enemy_a.s) equals the C version it replaced
# The fixture test_harness/fixtures/enemy/spawn_c_outputs.json holds the inputs and every pool byte that the C `enemy_spawn` (and `arch_init`) of enemy.c produced for them on the probe ROM, recorded before
# the rewrite (`.venv/bin/python test_harness/tests/test_enemy.py record`). Cases: every Enemy definition of the probe and three that do not exist, random positions (16 bit, so the masking of the
# high bits is covered), pools of 5 with random free entries (random Behavior bits in the free ones), garbage in every byte of every array, a random Player x for the Sine_Flyer's side, and for the Shooters
# a random fire interval (to 255, so the stagger cap shows) and patrol flag written into the parameter table.
SPAWN_FIXTURE = HARNESS_DIR / "fixtures" / "enemy" / "spawn_c_outputs.json"
def spawn_cases(shooter_defs=None):
    rnd = random.Random(1008)
    shooters = [d for d, n in enumerate(sorted(ENEMIES)) if ENEMIES[n]["archetype"] == "Shooter"]
    cases = []
    for d in list(range(len(ROWS))) + [len(ROWS), len(ROWS) + 1, 255]:
        for k in range(10):
            free = [rnd.random() < 0.45 for _ in range(N)]
            if k == 0:
                free = [False] * N                                   # a full pool
            elif k == 1:
                free = [True] * N
            elif k == 2:
                free = [i == N - 1 for i in range(N)]               # only the last entry free
            state = [(rnd.randrange(32) if f else rnd.randrange(1, 6) << 5 | rnd.randrange(32)) for f in free]
            garbage = {n: [rnd.randrange(256) for _ in range(N)] for n in ARRAYS if n not in ("enemy_state", "enemy_grace")}       # the recorded cases are those of the C version: no Spawn_Grace byte
            garbage["enemy_state"] = state
            garbage["enemy_astate"] = [rnd.randrange(256) for _ in range(N * ASTATE)]
            x = rnd.choice([rnd.randrange(65536), rnd.randrange(4096), rnd.randrange(256)])
            y = rnd.choice([rnd.randrange(65536), rnd.randrange(4096), rnd.randrange(256)])
            case = {"def": d, "x": x, "y": y, "px": rnd.choice([rnd.randrange(65536), x, x + 1, x - 1 & 0xFFFF, rnd.randrange(4096)]), "garbage": garbage}
            if d in shooters:
                case["interval"] = rnd.choice([rnd.randrange(256), 255, 250, 227, 226, 225, 30, 0])
                case["patrol"] = rnd.randrange(2)
            cases.append(case)
    return cases
def spawn_script(b, cases):
    s = Script()
    ks = []
    at = b.sym["enemy_param_table"] - b.sym["enemy_table"] + 1
    for c in cases:
        w = [(n, i, v, 1) for n, vals in c["garbage"].items() for i, v in enumerate(vals)]
        w += [("ph_x", 1, c["px"] & 255, 1), ("ph_x", 2, c["px"] >> 8, 1)]
        if "interval" in c:
            w += [("enemy_table", at + 8 * c["def"] + 1, c["interval"], 1), ("enemy_table", at + 8 * c["def"] + 2, c["patrol"], 1)]
        s.add(0, w=w)
        ks.append(s.spawn(c["def"], c["x"], c["y"]))
    return s, ks
def play_timed(b, steps):
    """play_rows with the cycles of the largest timed call of enemy_spawn (from its first instruction to the probe's cp_after: the trampoline is not included)."""
    lua = f"ENEMY_TABLE_PRG = {b.table_prg}\n" + lua_steps(steps).replace("ENTRIES = {}", 'ENTRIES = {"_enemy_spawn"}')
    result = run_rom(b.rom, b.sym, lua, timeout_s=200, allow_lag=True)
    assert result.ok, (result.failed, result.output[-800:])
    size = sum(c for _, _, c in READS)
    recs = parse(result.info["records"])
    for r, rec in zip(recs, result.info["records"].split(",")):
        r["cycles"] = int(rec[2 * size:], 16)
    return recs
def spawn_outputs(b, cases):
    s, ks = spawn_script(b, cases)
    recs = play_timed(b, s.steps)
    out = []
    for k in ks:
        r = recs[k]
        out.append({"ret": r["cp_r"], "arrays": {n: r[n] for n in ARRAYS + ["enemy_astate"] if n != "enemy_grace"}, "grace": r["enemy_grace"], "cycles": r["cycles"]})
    return out
@emulator
def test_enemy_spawn_in_assembler_writes_every_pool_byte_as_the_c_version_did(built):
    fixture = json.loads(SPAWN_FIXTURE.read_text())
    cases = spawn_cases()
    assert fixture["cases"] == json.loads(json.dumps(cases)), "the generator changed: record the fixture again from the C version"
    got = spawn_outputs(built, cases)
    bad = [(i, cases[i]["def"]) for i, (g, w) in enumerate(zip(got, fixture["outputs"])) if (g["ret"], g["arrays"]) != (w["ret"], w["arrays"])]
    assert not bad, bad[:5]
    assert all(g["grace"][g["ret"]] == SPAWN_GRACE for g in got if g["ret"] != NONE)        # task 10.8a item 15: the spawn loads the Spawn_Grace of the definition (the byte is not in the recorded C outputs)
    assert len({c["ret"] for c in got}) > 3 and any(c["ret"] == NONE for c in got)
    done = [g["cycles"] for g, c in zip(got, cases) if g["ret"] != NONE and g["cycles"]]
    print("enemy_spawn cycles (from its first instruction to the probe's return): min", min(done), "max", max(done), "old C: max", max(o["cycles"] for o, c in zip(fixture["outputs"], cases) if o["ret"] != NONE))
if __name__ == "__main__":
    import sys
    import tempfile
    if sys.argv[1:] == ["record"]:
        b = Built(Path(tempfile.mkdtemp()))
        Script.sym = b.sym
        cs = spawn_cases()
        outs = spawn_outputs(b, cs)
        SPAWN_FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        SPAWN_FIXTURE.write_text(json.dumps({"cases": cs, "outputs": outs}, separators=(",", ":")))
        print("recorded", len(cs), "cases; old C max cycles", max(o["cycles"] for o in outs if o["ret"] != NONE))
